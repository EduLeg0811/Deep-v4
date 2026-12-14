"""Rastreabilidade: os trechos do corpus lidos pelo modelo ganham um número (T1, T2…) único na pesquisa,
o texto gerado cita esses números entre colchetes e, antes de exibir, cada citação é conferida contra o banco
de trechos — número inexistente sai do texto."""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from typing import Any

from .clusters import item_text
from .rerank import passage_excerpt
from .textutil import norm, plain

log = logging.getLogger("deepresearch.citations")

# [T3] · [T3, T7] · [T3; T7] · [T3, 7] · [T3][T7]
CITE_RE = re.compile(r"\[\s*(T\d+(?:\s*[,;]\s*T?\d+)*)\s*\]")
_PUNCT_CITES = re.compile(rf"[ \t]*([.!?;])[ \t]*((?:{CITE_RE.pattern}[ \t]*)+)([.!?;])?")
_ABBR_BEFORE_CITE = re.compile(r"\b(?:etc|págs?|pp?|vols?|eds?|arts?|dr(?:a)?|sr(?:a)?|prof(?:a)?|figs?)$",
                              re.IGNORECASE)
_ID_RE = re.compile(r"T?(\d+)")
TEXT_MAX = 2200  # texto guardado de cada trecho (alinhado com `_entries_text`, inclusive para clusters unidos)

# Conferência de apoio (Decisions API): o trecho citado sustenta a frase?
SUPPORT_INPUT = "Conferência de citações numa pesquisa terminológica do corpus da Conscienciologia, preservando todos os autores."
SUPPORT_Q = ("O trecho sustenta ao menos uma parte da afirmação, isto é, diz algo do que ela afirma ou que o implica "
             "diretamente? Paráfrase e síntese valem, e outros trechos podem sustentar o resto. Responda não só se o "
             "trecho trata de outro assunto, não diz nada do que se afirma ou a contradiz.")
WEAK_MAX = 0.2  # probabilidade de apoio abaixo da qual o número sai
CLAIM_MAX = 400
_SENT_END = re.compile(r"(?<=[.!?:])\s+")
_ATTRIBUTION = re.compile(r"(?:\s*\*[^*\n]+\*[.;,]?)+\s*$")  # obras em itálico no fim da frase


def normalize_cite_punctuation(text: str) -> str:
    """Coloca a pontuação depois das citações que encerram o segmento, sem alterar referências."""
    def replace(match: re.Match[str]) -> str:
        before, citations, after = match.group(1, 2, 4)
        if before == "." and _ABBR_BEFORE_CITE.search(text, max(0, match.start() - 8), match.start()):
            return match.group()
        trailing = citations[len(citations.rstrip(" \t")):] if after is None else ""
        return f" {citations.rstrip()}{after or before}{trailing}"

    return _PUNCT_CITES.sub(replace, text)


def _claim(text: str, at: int, floor: int) -> str:
    """A afirmação que a marca em `at` sustenta: a frase (ou o item de lista) que termina nela."""
    start = max(text.rfind("\n", 0, at) + 1, floor)
    seg = _ATTRIBUTION.sub("", text[start:at])  # «… *Léxico de Ortopensatas*. [T3]»: a obra não é a afirmação
    sents = [s for s in _SENT_END.split(seg) if s.strip()]
    claim = sents[-1] if sents else seg
    if len(plain(claim)) < 40 and len(sents) > 1:  # frase curta demais: leva a anterior junto
        claim = " ".join(sents[-2:])
    claim = plain(CITE_RE.sub("", claim)).strip(" -*:;,")
    return claim[-CLAIM_MAX:]


class CitationBank:
    """Trechos numerados de uma pesquisa. Thread-safe: conceitos e relação montam os seus em paralelo."""

    def __init__(self, check_support: bool = False) -> None:
        self._items: list[dict[str, Any]] = []
        self._by_key: dict[tuple[str, str], str] = {}
        self._lock = threading.Lock()
        self._support_cache: dict[tuple[str, str], float] = {}  # (norm(claim), cid) -> probabilidade de apoio
        self.cited: set[str] = set()  # números citados em algum texto da pesquisa (só esses vão ao resultado)
        self.check_support = check_support  # também confere se o trecho sustenta a frase (ver `support`)
        self.corpus: str | None = None  # a revisão do corpus da pesquisa (`corpusFingerprint`), gravada em cada trecho
        self.stats = {"removed": 0, "weak": 0}  # números retirados em toda a pesquisa: inexistentes e sem apoio
        # 1.4.197 (ADR 0001): selado depois das bases canônicas, o banco não dá número a trecho de fora delas: `add`
        # devolve None e conta a recusa (outsideCanon)
        self._sealed = False

    def seal(self) -> None:
        """Todas as bases canônicas estão numeradas: daqui em diante, número novo fica marcado como de fora delas."""
        with self._lock:
            self._sealed = True

    def tally(self, removed: int, weak: int) -> None:
        with self._lock:
            self.stats["removed"] += removed
            self.stats["weak"] += weak

    def support(self, text: str) -> tuple[str, int]:
        """Tira do texto os números cujo trecho não sustenta a frase em que estão (nota da IA abaixo de
        `WEAK_MAX`). Deduplica pares (afirmação, trecho) na chamada e entre chamadas no mesmo banco. Devolve
        (texto, quantos saíram). Sem a Decisions API, o texto fica como veio."""
        pairs: list[tuple[int, str, str, tuple[str, str]]] = []  # (marca, número, afirmação, chave cache)
        marks = list(CITE_RE.finditer(text or ""))
        for k, m in enumerate(marks):
            claim = _claim(text, m.start(), marks[k - 1].end() if k else 0)
            for cid in dict.fromkeys(f"T{n}" for n in _ID_RE.findall(m.group(1))):
                if claim and self.get(cid):
                    pairs.append((k, cid, claim, (norm(claim), cid)))
        if not pairs:
            return text, 0
        with self._lock:
            cached = dict(self._support_cache)
        questions: list[dict[str, Any]] = []
        pending_keys: list[tuple[str, str]] = []
        seen_q: set[tuple[str, str]] = set()
        for _k, cid, claim, ckey in pairs:
            if ckey in cached or ckey in seen_q:
                continue
            seen_q.add(ckey)
            i = len(questions)
            pending_keys.append(ckey)
            questions.append({
                "type": "predicate", "name": f"c{i}",
                "instructions": f"{SUPPORT_Q}\nAfirmação: «{claim}»\nTrecho: «{passage_excerpt(self.get(cid)['text'], claim)}»",
            })
        if questions:
            from . import mainserver as ms  # tardio: o banco não depende do servidor para numerar

            try:
                with ms.decision_stage("conferencia.citacoes"):
                    answers = {a.get("name"): a for a in ms.decide(SUPPORT_INPUT, questions) if isinstance(a, dict)}
            except Exception:  # noqa: BLE001
                log.warning("Conferência de apoio das citações indisponível; citações mantidas", exc_info=True)
                return text, 0
            fresh: dict[tuple[str, str], float] = {}
            for i, ckey in enumerate(pending_keys):
                p = (answers.get(f"c{i}") or {}).get("probability")
                if isinstance(p, (int, float)):
                    fresh[ckey] = float(p)
            if fresh:
                with self._lock:
                    self._support_cache.update(fresh)
                cached.update(fresh)
        weak = {(k, cid) for k, cid, _claim_text, ckey in pairs
                if ckey in cached and cached[ckey] < WEAK_MAX}
        if not weak:
            return text, 0
        counter = iter(range(len(marks)))

        def fix(m: re.Match[str]) -> str:
            k = next(counter)
            ids = [f"T{n}" for n in _ID_RE.findall(m.group(1))]
            ok = [i for i in dict.fromkeys(ids) if (k, i) not in weak]
            return f"[{', '.join(ok)}]" if ok else ""

        out = CITE_RE.sub(fix, text)
        out = re.sub(r"[ \t]+([.,;:!?])", r"\1", out)
        return re.sub(r"[ \t]{2,}", " ", out), len(weak)

    def check(self, text: str) -> tuple[str, list[str], int]:
        """`verify` contra os trechos deste banco, registrando os citados."""
        out, cited, removed = verify(text, self.ids())
        with self._lock:
            self.cited.update(cited)
        return out, cited, removed

    @staticmethod
    def _keys(source: str, item: dict[str, Any], index_id: str) -> tuple[tuple[str, str], tuple[str, str] | None]:
        """As chaves de um trecho: (obra, posição) e (obra, texto). O mesmo texto na mesma obra é o mesmo trecho,
        qualquer que seja a posição: o glossário a grava com o pedaço citado («2187:0-353») e o Sentido pelo corpus só
        com o parágrafo («2187») (1.4.192)."""
        text = item_text(item).strip()
        raw_pos = str(item.get("row") or item.get("id") or plain(text)[:80])
        crows = item.get("contextRows")
        pos_key = f"{raw_pos}+{'_'.join(str(x) for x in crows)}" if isinstance(crows, list) and len(crows) > 1 else raw_pos
        # Listas longas podem ser recortadas de modos distintos para cada conceito. A mesma posição
        # física não torna dois recortes intercambiáveis na conferência de uma afirmação.
        if "[…]" in text or "[...]" in text:
            digest = hashlib.blake2s(" ".join(plain(text).split()).encode(), digest_size=12).hexdigest()
            pos_key += f"|recorte:{digest}"
        key = (index_id or source, pos_key)
        same = (index_id or source, "txt:" + " ".join(plain(text).lower().split())) if text else None
        return key, same

    def find(self, source: str, item: dict[str, Any], index_id: str = "") -> str | None:
        """O número do trecho, se ele já está no banco (na base canônica, depois de selado); None se não está.
        1.4.197: quem mostra trechos depois das canônicas (Neologia, Foco, Sistematização) usa só os que elas têm."""
        key, same = self._keys(source, item, index_id)
        with self._lock:
            for k in (key, same):
                if k is not None and k in self._by_key:
                    return self._by_key[k]
        return None

    def add(self, source: str, item: dict[str, Any], index_id: str = "") -> str | None:
        """Número do trecho (o mesmo, se ele já entrou por outro caminho: conceito e relação, por exemplo). Depois de
        selado, None para o trecho que não está nas bases canônicas."""
        # com o Markdown do corpus (negrito, itálico): a interface e o Word o formatam
        text = item_text(item).strip()
        key, same = self._keys(source, item, index_id)
        with self._lock:
            for k in (key, same):
                if k is not None and k in self._by_key:
                    self._by_key[key] = self._by_key[k]
                    if same is not None:
                        self._by_key[same] = self._by_key[k]
                    return self._by_key[k]
            if self._sealed:
                self.stats["outsideCanon"] = self.stats.get("outsideCanon", 0) + 1
                log.warning("Trecho de fora da base canônica recusado: %s %s", source, key[1][:40])
                return None
            cid = f"T{len(self._items) + 1}"
            meta = {m.get("label"): m.get("value") for m in item.get("meta") or []}
            crows = item.get("contextRows")
            self._items.append({
                "id": cid, "source": source, "indexId": index_id, "row": item.get("row"),
                "title": plain(str(item.get("title") or "")), "page": meta.get("Pág.") or "",
                "number": meta.get("Nº") or "", "text": text[:TEXT_MAX], "trimmed": len(text) > TEXT_MAX,
                **({"contextRows": [int(x) for x in crows]} if isinstance(crows, list) and len(crows) > 1 else {}),
                **({"leadRow": int(item["leadRow"])} if item.get("leadRow") is not None else {}),
                **({"provenance": item["provenance"]} if item.get("provenance") else {}),
                **({"recordId": str(item["recordId"])} if item.get("recordId") else {}),
                **({"corpusRevision": self.corpus} if self.corpus else {}),
            })
            self._by_key[key] = cid
            if same is not None:
                self._by_key[same] = cid
            return cid

    def ids(self) -> set[str]:
        with self._lock:
            return {x["id"] for x in self._items}

    def get(self, cid: str) -> dict[str, Any] | None:
        with self._lock:
            return self._get(cid)

    def _get(self, cid: str) -> dict[str, Any] | None:
        n = int(cid[1:]) if cid[1:].isdigit() else 0
        return self._items[n - 1] if 0 < n <= len(self._items) else None

    def export(self, only: set[str] | None = None) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(x) for x in self._items if only is None or x["id"] in only]

_LONE_ID = re.compile(r"T\d+")


def ids_in(obj: Any) -> set[str]:
    """1.6.013: todo [T#] citado em qualquer texto do resultado (e as listas «citacoes»). Os blocos e as sínteses dos
    cards conferem as citações contra a base deles (`verify`), fora do banco: sem isto, os trechos só deles ficavam
    fora de `result.citations`, e a marca na tela não abria (texto, não botão)."""
    out: set[str] = set()
    stack = [obj]
    while stack:
        x = stack.pop()
        if isinstance(x, str):
            if _LONE_ID.fullmatch(x):
                out.add(x)
            elif "[" in x:
                for m in CITE_RE.finditer(x):
                    out.update(f"T{n}" for n in _ID_RE.findall(m.group(1)))
        elif isinstance(x, dict):
            stack.extend(v for k, v in x.items() if k != "citations")
        elif isinstance(x, (list, tuple)):
            stack.extend(x)
    return out


_PASSAGE_HEADER = re.compile(r"(?m)^[ \t]*\[(T\d+) · ")


def prompt_ids(text: str) -> set[str]:
    """Referências comuns e cabeçalhos numerados dos trechos fornecidos em um prompt."""
    return ids_in(text) | set(_PASSAGE_HEADER.findall(text))


def head(x: dict[str, Any]) -> str:
    crows = x.get("contextRows")
    span_note = ""
    if isinstance(crows, list) and len(crows) > 1:
        contiguous = crows[-1] - crows[0] == len(crows) - 1
        span_note = f"§§ {crows[0]}–{crows[-1]}" if contiguous else f"§§ {', '.join(str(r) for r in crows)}"
    loc = ", ".join(v for v in (
        f"Pág. {x['page']}" if x.get("page") else "",
        f"Nº {x['number']}" if x.get("number") else "",
        span_note,
    ) if v)
    return f"[{x['id']} · {x['source']} — {x['title']}{(' — ' + loc) if loc else ''}]"


def verify(text: str, valid: set[str]) -> tuple[str, list[str], int]:
    """Confere as citações do texto: (texto só com citações válidas, números citados na ordem, quantos saíram)."""
    if not text:
        return text, [], 0
    cited: list[str] = []
    removed = 0

    def fix(m: re.Match[str]) -> str:
        nonlocal removed
        ids = [f"T{n}" for n in _ID_RE.findall(m.group(1))]
        ok = [i for i in dict.fromkeys(ids) if i in valid]
        removed += len(ids) - len(ok)
        for i in ok:
            if i not in cited:
                cited.append(i)
        return f"[{', '.join(ok)}]" if ok else ""

    out = CITE_RE.sub(fix, text)
    out = re.sub(r"\]\s*\[(?=T\d)", ", ", out)  # [T3][T7] → [T3, T7]
    out = re.sub(r"[ \t]+([.,;:!?])", r"\1", out) if removed else out  # espaço que sobrou antes da pontuação
    out = re.sub(r"[ \t]{2,}", " ", out) if removed else out
    return out, cited, removed


def entries_text(entries: list[dict[str, Any]], bank: CitationBank | None, chars: int = 2200,
                  ids_out: list[str] | None = None) -> str:
    """Trechos escolhidos pelo funil (funnel.Entry) no formato que o modelo lê; com `bank`, numerados [T#]."""
    chunks: list[str] = []
    for e in entries:
        it = e["item"]
        body = item_text(it)
        if bank is not None:
            # trecho já numerado (definição literal do glossário): o mesmo número, qualquer que seja a chave do banco
            cid = it["cid"] if it.get("cid") and bank.get(it["cid"]) else bank.add(e["source"], it, e.get("indexId") or "")
            if ids_out is not None:
                ids_out.append(cid or "")  # "" mantém o alinhamento com `entries`
            if not cid:  # depois das canônicas, trecho de fora delas não tem número nem vai ao modelo (ADR 0001)
                continue
            source = bank.get(cid)
            assert source is not None
            label = head(source)
            body = source["text"]
        else:
            loc = ", ".join(f"{m['label']} {m['value']}" for m in it.get("meta") or [] if m["label"] in ("Pág.", "Nº"))
            label = f"[{e['source']} — {plain(it.get('title') or '')}{(' — ' + loc) if loc else ''}]"
        body = plain(body).replace(" | ", " / ")
        if len(body) > chars:
            body = body[:chars].rsplit(" ", 1)[0] + " […]"
        chunks.append(f"{label}\n{body}")
    return "\n\n".join(chunks)
