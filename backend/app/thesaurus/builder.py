"""Construção do tesauro (offline): termos-cabeça, variantes, prefixados, aliases, sinônimos e siglas."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from . import config as cfg
from .. import radicais
from .corpus_stats import CorpusStats
from .equivalencia import DUVIDA, EQUIVALENTE, NAO_SERVE, Par
from .propor import MIN_FREQUENTE
from .text import is_stopword, normalize, normalize_for_match
from .thesaurus import sort_forms

_SUFFIX_RE = re.compile(r"^(" + "|".join(sorted(cfg.KNOWN_SUFFIXES, key=len, reverse=True)) + r")$")
_NUMBERING = re.compile(r"^\d+\.\s*")
_VOWELS = "aeiou"


# ---------------------------------------------------------------- termos-cabeça
def valid_head(norm: str) -> bool:
    words = norm.split()
    return (
        len(norm) >= cfg.MIN_TERM_CHARS
        and 0 < len(words) <= cfg.MAX_TERM_WORDS
        and norm not in cfg.STOPWORDS
        and not norm.replace(" ", "").isdigit()
    )


def read_glossary(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def add_head(heads: dict[str, dict[str, Any]], raw: str, origin: str) -> None:
    norm = normalize_for_match(_NUMBERING.sub("", raw or ""))
    if not valid_head(norm):
        return
    h = heads.setdefault(norm, {"term": _NUMBERING.sub("", raw).strip(), "origins": set()})
    h["origins"].add(origin)


# ---------------------------------------------------------------- variantes
def suffix_kind(stem: str, word: str) -> str | None:
    """Classifica `word` (que começa com `stem`): 'variant', 'compound' ou None."""
    if not word.startswith(stem):
        return None
    rest = word[len(stem):]
    if not rest:
        return "variant"
    if rest[0] == stem[-1] and _SUFFIX_RE.match(rest[1:]):   # consoante dobrada: tenepes + sista
        return "variant"
    if _SUFFIX_RE.match(rest):
        return "variant"
    if len(rest) >= 4:
        return "compound"
    return None


def _strip_prefixes(word: str, prefixes: tuple[str, ...], depth: int = 2) -> list[tuple[str, bool]]:
    """Devoluções (resto, elidido) após remover 1 ou 2 prefixos (ordem: prefixos plenos antes de elisão vocálica).
    Suporta r/s dobrados após vogal («autorrecin», «holossoma») e elisão de vogal final diante de vogal («autofiex»)."""
    out: list[tuple[str, bool]] = []
    seen: set[tuple[str, bool]] = set()

    def walk(cur: str, left: int, elided_used: bool) -> None:
        if cur != word and (cur, elided_used) not in seen:
            seen.add((cur, elided_used))
            out.append((cur, elided_used))
        if left <= 0:
            return
        # 1) prefixos plenos + consoante dobrada r/s após vogal
        for p in prefixes:
            if cur.startswith(p) and len(cur) > len(p):
                rest = cur[len(p):]
                walk(rest, left - 1, elided_used)
                if p[-1] in _VOWELS and len(rest) > 2 and rest[0] in "rs" and rest[1] == rest[0]:
                    walk(rest[1:], left - 1, elided_used)
        # 2) elisão de vogal final do prefixo diante de radical iniciado por vogal (ex.: auto + ofiex -> autofiex)
        for p in prefixes:
            if p[-1] in _VOWELS and len(p) > 2:
                cut = p[:-1]
                if cur.startswith(cut) and len(cur) > len(cut):
                    rest = cur[len(cut):]
                    if rest[0] in _VOWELS:
                        walk(rest, left - 1, True)

    walk(word, depth, False)
    return out


def preserve_semantic(data: dict[str, Any], old_path: Path) -> int:
    """Preserva marcas semânticas (`semantic`: flexao/derivado/ruido) e metadado de classificação de um tesauro prévio."""
    if not old_path.exists():
        return 0
    try:
        old = json.loads(old_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return 0
    old_terms = old.get("terms") or {}
    kept = 0
    for head, entry in (data.get("terms") or {}).items():
        prev_forms = {f.get("form"): f.get("semantic") for f in (old_terms.get(head) or {}).get("forms") or []
                      if f.get("kind") == "variant" and f.get("semantic")}
        for f in entry.get("forms") or []:
            if f.get("kind") == "variant" and f.get("form") in prev_forms:
                f["semantic"] = prev_forms[f["form"]]
                kept += 1
    ts = (old.get("meta") or {}).get("variant_semantic_classified_at")
    if ts and kept:
        data.setdefault("meta", {})["variant_semantic_classified_at"] = ts
    return kept


def phrase_plural(phrase: str) -> str:
    out = []
    for w in phrase.split():
        if is_stopword(w) or w.endswith("s"):
            out.append(w)
        elif w.endswith("ao"):
            out.append(w[:-2] + "oes")
        elif w[-2:] in ("al", "el", "ol"):
            out.append(w[:-1] + "is")
        elif w.endswith("m"):
            out.append(w[:-1] + "ns")
        elif w[-1] in "rz":
            out.append(w + "es")
        else:
            out.append(w + "s")
    return " ".join(out)


# ---------------------------------------------------------------- sinônimos
_SYN_HEAD = re.compile(r"\*\*\s*(?:Sinon[íi]mia|Sinonimologia)\b", re.IGNORECASE)
_SYN_HEAD_FULL = re.compile(r"^\*\*\s*(?:Sinon[íi]mia|Sinonimologia)[^*]*\*\*[\s.:;–—-]*", re.IGNORECASE)
_SYN_NEXT = re.compile(r"\*\*[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][\wáàâãéêíóôõúç ]{2,30}\*\*")
_SYN_OPEN = re.compile(r"^([^:]{0,250}?(?:express|sin[oô]nim|equivalent|termos|eis )[^:]{0,250}?):", re.IGNORECASE)
_SYN_TARGET = re.compile(r"\b(?:d[aeo]s?|a|à|ao)\s+((?:\S+\s+){0,3}\S+)\s*$", re.IGNORECASE)
_SYN_SPLIT = re.compile(r"[;|]|\b\d{1,3}[.)]\s+|\b[A-Z]\.\s+")


def parse_synonym_block(title: str, text: str) -> tuple[str, list[str]] | None:
    """(termo-alvo normalizado, itens normalizados) de uma seção "Sinonímia", ou None."""
    m = _SYN_HEAD.search(text or "")
    if not m:
        return None
    body = text[m.start():]
    stripped = _SYN_HEAD_FULL.sub("", body, count=1)
    if stripped == body:
        stripped = body[m.end() - m.start():].lstrip("*.:; ")
    body = stripped
    nxt = _SYN_NEXT.search(body)
    if nxt:
        body = body[:nxt.start()]
    target_raw = re.split(r"\s+ou\s+", _NUMBERING.sub("", title or ""), maxsplit=1)[0]
    opening = _SYN_OPEN.match(body)
    if opening:
        t = _SYN_TARGET.search(opening.group(1).strip())
        if t:
            target_raw = t.group(1)
            body = body[opening.end():]
    target = normalize_for_match(target_raw)
    if not target or len(target.split()) > cfg.MAX_TERM_WORDS:
        return None
    body = _unemphasize(re.sub(r"\([^)]*\)", " ", body))
    items: list[str] = []
    for part in _SYN_SPLIT.split(body):
        item = normalize_for_match(part)
        if (
            len(item) < 3
            or len(item.split()) > cfg.MAX_TERM_WORDS
            or item in items
            or item == target
            or item.startswith(cfg.SYNONYM_REJECT_PREFIXES)
            or "ordem funcional" in item
        ):
            continue
        items.append(item)
        if len(items) >= cfg.MAX_SYNONYM_ITEMS:
            break
    return (target, items) if items else None


# ---------------------------------------------------------------- siglas
_PAT_FULL_FIRST = re.compile(r"((?:[a-z]+ ){0,6}[a-z]+) ?\(([a-z]{2,12})\)")
_PAT_ACR_FIRST = re.compile(r"\b([a-z]{2,12}) ?\(((?:[a-z]+ ){1,6}[a-z]+)\)")
_NON_ACR = re.compile(r"[^a-z() ]")


def _chunk_fits(chunk: str, word: str) -> bool:
    it = iter(word)
    return all(c in it for c in chunk)   # subsequência, em ordem


def _fits(sigla: str, words: list[str], first: bool) -> bool:
    if not words:
        return not sigla
    if not sigla:
        return False
    w, rest = words[0], words[1:]
    for k in range(1, min(len(sigla) - len(rest), 4) + 1):
        chunk = sigla[:k]
        if first and chunk[0] != w[0]:
            return False
        if _chunk_fits(chunk, w) and _fits(sigla[k:], rest, False):
            return True
    return False


def _acronym_fits(sigla: str, words: list[str]) -> bool:
    """A sigla é formada por letras (da inicial adiante) de cada palavra de conteúdo, na ordem."""
    content = [w for w in words if not is_stopword(w)]
    if not content or len(content) > cfg.ACRONYM_MAX_CONTENT_WORDS:
        return False
    return _fits(sigla, content, True)


def _plausible_acronym(sigla: str, words: list[str]) -> bool:
    if is_stopword(sigla):
        return False
    content = "".join(w for w in words if not is_stopword(w))
    return len(sigla) <= 0.6 * len(content)


def _unemphasize(text: str) -> str:
    """Tira os asteriscos do Markdown sem separar a palavra: o corpus grifa as letras da sigla dentro dela
    («*reci*clagem *in*traconsciencial (recin)»), e trocá-los por espaço dava «reci clagem in traconsciencial»."""
    return text.replace("*", "")


def _clean_for_acronyms(text: str) -> str:
    return re.sub(r" +", " ", _NON_ACR.sub(" ", normalize(_unemphasize(text))))


def mine_acronyms(text: str) -> list[tuple[str, str]]:
    """Pares (sigla, expansão) nos dois formatos: «nome completo (sigla)» e «sigla (nome completo)»."""
    s = _clean_for_acronyms(text)
    found: list[tuple[str, str]] = []
    for m in _PAT_FULL_FIRST.finditer(s):
        words, sigla = m.group(1).split(), m.group(2)
        for start in range(len(words) - 2, -1, -1):          # sufixos da frase, do menor ao maior
            cand = words[start:]
            if is_stopword(cand[0]):
                continue
            if _acronym_fits(sigla, cand) and _plausible_acronym(sigla, cand):
                found.append((sigla, " ".join(cand)))
                break
    for m in _PAT_ACR_FIRST.finditer(s):
        sigla, words = m.group(1), m.group(2).split()
        if len(words) >= 2 and _acronym_fits(sigla, words) and _plausible_acronym(sigla, words):
            found.append((sigla, " ".join(words)))
    return found


def acronym_threshold(sigla: str) -> int:
    return cfg.ACRONYM_MIN_COUNT_SHORT if len(sigla) <= 2 else cfg.ACRONYM_MIN_COUNT


# ---------------------------------------------------------------- equivalências inline
_LEAD_EDGE = re.compile(r"^(?:(?:o|a|os|as|um|uma|uns|umas|d[aeo]s?|n[aeo]s?|a[os]?|pelo|pela|pelos|pelas|em|com)\s+)+")
_TAIL_EDGE = re.compile(r"(?:\s+(?:o|a|os|as|d[aeo]s?|n[aeo]s?|em|e|ou))+$")
_PAT_EQ_PAREN = re.compile(r"([A-Za-zÀ-ÿ0-9-]{3,}(?:\s+[A-Za-zÀ-ÿ0-9-]{2,}){0,3})\s*\(([A-Za-zÀ-ÿ0-9-]{3,}(?:\s+[A-Za-zÀ-ÿ0-9-]{2,}){0,3})\)")
_PAT_EQ_DASH = re.compile(
    r"([A-Za-zÀ-ÿ0-9-]{3,}(?:\s+[A-Za-zÀ-ÿ0-9-]{2,}){0,3})\s*[-–—]\s*,\s*(?:o|a|os|as)?\s*"
    r"([A-Za-zÀ-ÿ0-9-]{3,}(?:\s+[A-Za-zÀ-ÿ0-9-]{2,}){0,3}?)(?=\s+(?:d[aeo]s?|em|n[aeo]s?)\b|\s*[-–—,.;])",
    re.IGNORECASE,
)
_PAT_EQ_OU = re.compile(
    r"([A-Za-zÀ-ÿ0-9-]{3,}(?:\s+[A-Za-zÀ-ÿ0-9-]{2,}){0,3})\s*,?\s*\bou(?:\s+seja,?)?\s+"
    r"([A-Za-zÀ-ÿ0-9-]{3,}(?:\s+[A-Za-zÀ-ÿ0-9-]{2,}){0,3}?)(?=\s+(?:d[aeo]s?|em|n[aeo]s?)\b|[,.;:\s]|$)",
    re.IGNORECASE,
)

def _clean_eq_side(raw: str) -> str:
    s = normalize_for_match(raw)
    s = _LEAD_EDGE.sub("", s)
    s = _TAIL_EDGE.sub("", s).strip()
    return s


def _valid_eq_pair(a: str, b: str) -> bool:
    if not a or not b or a == b:
        return False
    if len(a) < 3 or len(b) < 3 or len(a.split()) > cfg.MAX_TERM_WORDS or len(b.split()) > cfg.MAX_TERM_WORDS:
        return False
    if is_stopword(a) or is_stopword(b):
        return False
    if a.startswith(cfg.SYNONYM_REJECT_PREFIXES) or b.startswith(cfg.SYNONYM_REJECT_PREFIXES):
        return False
    if a in b or b in a:
        return False
    return True


_PREP_SPLIT = re.compile(r"\b(?:d[aeo]s?|n[aeo]s?|em|para|com|o|a|os|as|um|uma|uns|umas)\s+")


def _left_candidates(raw: str) -> list[str]:
    s = _clean_eq_side(raw)
    if not s:
        return []
    out = [s]
    for m in _PREP_SPLIT.finditer(s):
        tail = _clean_eq_side(s[m.end():])
        if tail and tail not in out:
            out.append(tail)
    return out


def mine_inline_equivalences(text: str) -> list[tuple[str, str, bool]]:
    """Extrai pares candidatos (termo_a, termo_b, marcador_forte) de equivalências apositivas/disjuntivas inline."""
    s = _unemphasize(text or "")
    out: list[tuple[str, str, bool]] = []
    for pat, strong in ((_PAT_EQ_DASH, True), (_PAT_EQ_PAREN, False), (_PAT_EQ_OU, False)):
        for m in pat.finditer(s):
            b = _clean_eq_side(m.group(2))
            if not b:
                continue
            is_strong = strong or (", ou " in m.group(0).lower()) or ("ou seja" in m.group(0).lower())
            for a in _left_candidates(m.group(1)):
                if _valid_eq_pair(a, b):
                    pair = (a, b) if a < b else (b, a)
                    out.append((pair[0], pair[1], is_strong))
    return out


_DETERMINANTES = frozenset("seu sua seus suas proprio propria proprios proprias atual por".split())


def pedaco(form: str) -> bool:
    """A forma começa ou termina por palavra de ligação ou possessivo («seu corpo humano», «por uma consciência»)."""
    words = form.split()
    if not words or is_stopword(words[-1]) or words[-1] in _DETERMINANTES:
        return True
    return words[0] != "ser" and (is_stopword(words[0]) or words[0] in _DETERMINANTES)  # «ser intrafísico» é um nome


# ---------------------------------------------------------------- construção
# somar uma forma frequente muda muito a busca: abaixo desta nota, ela espera a pessoa («homem ou mulher» para «conscin»)
FREQUENTE_DOCS, FREQUENTE_MIN = 300, 0.60
MAX_MINERADAS = 1200  # equivalências do meio dos textos por construção, das mais frequentes às menos


def build(stats: CorpusStats, glossary: Iterable[dict[str, Any]], glossary_label: str = "",
          log=print, *, minerar: bool = False, julgar: Callable[[list[Par]], dict[Par, dict[str, Any]]] | None = None,
          vereditos: dict[Par, dict[str, Any]] | None = None, candidatos: Iterable[tuple[str, str, str]] = (),
          dono: dict[Par, bool] | None = None) -> dict[str, Any]:
    """Um sinônimo só entra com o veredito «equivalente» (`equivalencia.py`) ou a decisão da pessoa (`dono`). As seções de
    sinonímia dos livros, as equivalências do meio dos textos (`minerar`) e os `candidatos` (termo, forma, origem) só
    propõem pares. `vereditos`: os já guardados, completados aqui por `julgar` (None: não pergunta)."""
    vereditos = {} if vereditos is None else vereditos
    dono = dono or {}
    corpus = stats.fingerprint()  # antes da leitura: o tesauro vale para a revisão em que foi lido
    vocab = stats.vocab()
    log(f"vocabulário: {len(vocab)} palavras, {stats.total_docs} parágrafos")

    # 1) cabeças + 2) coleta de parágrafos numa só passada
    heads: dict[str, dict[str, Any]] = {}
    glossary = list(glossary)
    for g in glossary:
        add_head(heads, g.get("termo", ""), "glossary")
    syn_blocks: list[tuple[str, list[str]]] = []
    acr_counter: Counter[tuple[str, str]] = Counter()
    eq_counter: Counter[tuple[str, str]] = Counter()
    eq_strong: set[tuple[str, str]] = set()
    n = 0
    for source, title, text in stats.iter_texts():
        n += 1
        if source in cfg.TITLE_SOURCES and title:
            add_head(heads, title, source)
        if source in cfg.SYNONYM_SOURCES:
            parsed = parse_synonym_block(title, text)
            if parsed:
                syn_blocks.append(parsed)
        if "(" in text:
            acr_counter.update(set(mine_acronyms(text)))
        if minerar:
            if "(" in text or " ou " in text.lower() or "-," in text or "–," in text or "—," in text:
                seen_in_doc: set[tuple[str, str]] = set()
                for a, b, strong in mine_inline_equivalences(text):
                    pair = (a, b)
                    if pair not in seen_in_doc:
                        seen_in_doc.add(pair)
                        eq_counter[pair] += 1
                    if strong:
                        eq_strong.add(pair)
    log(f"{n} parágrafos lidos; {len(heads)} candidatos a termo-cabeça; {len(syn_blocks)} blocos de sinonímia")

    # descarta cabeças ausentes do corpus
    counts = stats.doc_counts(heads)
    heads = {k: v for k, v in heads.items() if counts[k] > 0}
    log(f"{len(heads)} termos-cabeça presentes no corpus")

    forms: dict[str, dict[str, dict[str, Any]]] = {h: {} for h in heads}

    def add_form(head: str, form: str, kind: str, docs: int, **extra: Any) -> None:
        if form == head or docs <= 0:
            return
        if any(c.isdigit() for c in form):   # erros de OCR como "tenepes11"
            return
        cur = forms[head].get(form)
        if cur and cfg.KIND_ORDER.index(cur["kind"]) <= cfg.KIND_ORDER.index(kind):
            return
        forms[head][form] = {"form": form, "docs": docs, "kind": kind, **extra}

    # variantes por raiz e plural de frase
    stem_index: dict[str, list[str]] = {}
    phrase_candidates: dict[str, str] = {}
    for h in heads:
        if " " in h:
            plural = phrase_plural(h)
            if plural != h:
                phrase_candidates[h] = plural
            continue
        if len(h) < cfg.MIN_STEM:
            continue
        compounds = []
        for stem in radicais.temas(h, cfg.MIN_STEM):
            stem_index.setdefault(stem, []).append(h)
            for w in stats.words_with_prefix(stem):
                kind = suffix_kind(stem, w)
                if kind == "variant":
                    add_form(h, w, "variant", vocab[w])
                elif kind == "compound" and w not in heads and w != h:
                    compounds.append(w)
        for w in sorted(set(compounds), key=lambda x: -vocab[x])[:cfg.MAX_COMPOUNDS_PER_TERM]:
            add_form(h, w, "compound", vocab[w])
    pc = stats.doc_counts(phrase_candidates.values())
    for h, plural in phrase_candidates.items():
        add_form(h, plural, "variant", pc[plural])

    # prefixados: uma varredura do vocabulário inteiro (inclusive termos que também são cabeças no tesauro)
    prefixes = tuple(sorted(cfg.PREFIXES, key=len, reverse=True))
    short_heads = {h for h in heads if " " not in h and cfg.MIN_PREFIXED_WHOLE_HEAD <= len(h) < cfg.MIN_STEM}
    for w, docs in vocab.items():
        if len(w) <= cfg.MIN_PREFIXED_WHOLE_HEAD or " " in w:
            continue
        matched_heads: set[str] = set()
        for rest, elided in _strip_prefixes(w, prefixes):
            if len(rest) >= cfg.MIN_STEM:
                for cut in range(len(rest), cfg.MIN_STEM - 1, -1):
                    for h in stem_index.get(rest[:cut], ()):
                        if h not in matched_heads and suffix_kind(rest[:cut], rest) == "variant":
                            add_form(h, w, "prefixed", docs)
                            matched_heads.add(h)
            elif not elided and len(rest) >= cfg.MIN_PREFIXED_WHOLE_HEAD:
                base = rest[:-1] if rest.endswith("s") and rest[:-1] in short_heads else rest
                if base in short_heads and base not in matched_heads:
                    add_form(base, w, "prefixed", docs)
                    matched_heads.add(base)

    # aliases do glossário
    alias_pairs = []
    for g in glossary:
        head = normalize_for_match(g.get("termo", ""))
        if head not in heads:
            continue
        for a in g.get("aliases") or []:
            alias = normalize_for_match(a)
            if len(alias) >= cfg.MIN_TERM_CHARS and not alias.startswith(cfg.ALIAS_REJECT_PREFIXES):
                alias_pairs.append((head, alias))
    ac = stats.doc_counts(a for _, a in alias_pairs)
    for head, alias in alias_pairs:
        add_form(head, alias, "alias", ac[alias])

    # sinônimos: os pares propostos por qualquer origem, um veredito para cada
    propostos: dict[Par, str] = {par: v.get("o") or "" for par, v in vereditos.items()}
    propostos.update({par: "dono" for par in dono if par not in propostos})
    for target, items in syn_blocks:
        for i in items:
            propostos.setdefault((target, i), "secao")
    for a, b, origem in candidatos:
        propostos.setdefault((a, b), origem)
    if minerar:
        eq_cands = sorted((p for p, cnt in eq_counter.items() if cnt >= 2 or p in eq_strong), key=lambda p: -eq_counter[p])
        for a, b in [p for p in eq_cands if p[0] in heads or p[1] in heads][:MAX_MINERADAS]:
            propostos.setdefault((a, b) if a in heads else (b, a), "texto")
    sc = stats.doc_counts({x for par in propostos for x in par})
    pares = [(a, b) for a, b in propostos if (a in heads or b in heads) and a != b and sc[a] > 0 and sc[b] > 0
             and ((a, b) in dono or not (pedaco(a) or pedaco(b)))]
    faltam = [p for p in pares if p not in vereditos and p not in dono]
    if faltam and julgar is not None:
        for par, v in julgar(faltam).items():
            vereditos[par] = {**v, "o": propostos[par]}
    related: dict[str, dict[str, dict[str, Any]]] = {}
    contagem: Counter[str] = Counter()
    for a, b in pares:
        v = vereditos.get((a, b))
        rel = {True: EQUIVALENTE, False: "relacionado"}.get(dono.get((a, b)), v["r"] if v else "sem_veredito")
        contagem[rel] += 1
        fraco = (a, b) not in dono and v is not None and v["p"] < (
            MIN_FREQUENTE if v.get("o") == "ia" else FREQUENTE_MIN)
        if rel == EQUIVALENTE:  # vale nos dois sentidos
            for x, y in ((a, b), (b, a)):
                if x not in heads or dono.get((x, y)) is False:
                    continue
                if fraco and sc[y] >= FREQUENTE_DOCS and (x, y) not in dono:
                    related.setdefault(x, {})[y] = {"form": y, "docs": sc[y], "r": DUVIDA}
                else:
                    add_form(x, y, "synonym", sc[y])
        elif rel not in (NAO_SERVE, "sem_veredito") and a in heads:
            related.setdefault(a, {})[b] = {"form": b, "docs": sc[b], "r": rel}
    log(f"{len(pares)} pares propostos: " + ", ".join(f"{k} {n}" for k, n in contagem.most_common()))

    # siglas
    pairs = {p: c for p, c in acr_counter.items() if c >= acronym_threshold(p[0])}
    for sigla, exp in cfg.ACRONYM_SEEDS.items():
        pairs[(sigla, exp)] = max(pairs.get((sigla, exp), 0), acronym_threshold(sigla))
    kept = 0
    ec = stats.doc_counts([x for pair in pairs for x in pair])
    for (sigla, exp), evidence in pairs.items():
        for src, dst in ((sigla, exp), (exp, sigla)):
            if src in heads:
                add_form(src, dst, "expansion", ec[dst], evidence=evidence)
        if sigla in heads or exp in heads:
            kept += 1
    log(f"{kept} pares de siglas ligados a termos-cabeça ({len(pairs)} minerados)")

    terms = {}
    for h, info in heads.items():
        fl = sort_forms(list(forms[h].values()))
        terms[h] = {"term": info["term"], "docs": counts[h], "origins": sorted(info["origins"]), "forms": fl}
        kept_forms = {f["form"] for f in fl}
        rel_forms = sorted((r for f, r in related.get(h, {}).items() if f not in kept_forms), key=lambda r: (-r["docs"], r["form"]))
        if rel_forms:  # fora de `forms`: a busca não as lê; a porteira as mostra desmarcadas
            terms[h]["related"] = rel_forms[:cfg.MAX_RELATED]
    return {
        "meta": {
            "corpus_db": stats.base,
            "corpus_paragraphs": stats.total_docs,
            "corpusFingerprint": corpus,
            "head_terms": len(terms),
            "acronyms": kept,
            "glossary": glossary_label,
            "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "terms": terms,
    }


def save(data: dict[str, Any], path: Path) -> int:
    from ..storage import write_text_atomic  # o backend relê o arquivo quando ele muda: nunca pela metade

    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    write_text_atomic(path, raw)
    return len(raw.encode("utf-8"))
