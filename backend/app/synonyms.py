"""Detecção de sinônimos estritos entre termos (para não duplicar conceitos no grafo
e nos Termos Associados): «Serenão» = «Homo sapiens serenissimus», «Proéxis» =
«programação existencial», «ofiex» = «oficina extrafísica».

Usa a OpenAI Decisions API (via MainServer), que responde perguntas fechadas sem
gerar texto — ~1 s por lote e sem tokens de saída:

1. Candidatos — para cada termo, uma pergunta de escolha: "qual destes é sinônimo
   estrito?" (opções: os demais termos + "nenhum").
2. Evidência — no corpus, quantas vezes os dois termos aparecem lado a lado
   (o autor costuma escrever "Serenão (Homo sapiens serenissimus)"), com o trecho.
3. Verificação — pergunta de predicado com critério estrito e a evidência. Limite conforme a
   evidência: ≥ 0,75 com 3+ ocorrências lado a lado, ≥ 0,85 com 1–2, ≥ 0,97 sem nenhuma.
   Recusas (sem base para decidir) contam como "não".
4. Contraprova — "um é parte, componente, subtipo ou instância do outro?"; ≥ 0,5 veta a fusão
   (ex.: "integrada ao Maximecanismo… (minipeça lúcida)"). Termo que contém o outro inteiro
   (autoproéxis ⊃ proéxis) é derivação e nem chega a ser perguntado.

Na dúvida, mantém separado: é melhor dois nós do que fundir conceitos distintos.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from . import corpus_gate, mainserver as ms
from .associations import inflection_key
from .textutil import norm, plain

log = logging.getLogger("deepresearch.synonyms")

NONE = "(nenhum)"
CANDIDATE_MIN = 0.25
ACCEPT_MIN = 0.85
ACCEPT_NO_EVIDENCE = 0.97
VETO_MIN = 0.5
ACCEPT_STRONG = 0.75   # com STRONG_EVIDENCE+ ocorrências lado a lado no corpus
STRONG_EVIDENCE = 3

STAGE1_INPUT = (
    "Deduplicação de termos de um mapa conceitual da Conscienciologia (obra de Waldo Vieira). "
    "Sinônimo estrito = mesmo conceito ou entidade, apenas em outra forma (sinônimo consagrado, sigla ou "
    "acrônimo e sua forma por extenso, forma latina, variante gráfica ou de número)."
)
STAGE2_INPUT = (
    "Verificação de sinonímia estrita na terminologia da Conscienciologia, com evidências do corpus de "
    "Waldo Vieira. Um termo seguido de outro entre parênteses costuma indicar equivalência (sigla, forma "
    "latina ou sinônimo), mas pode ser apenas exemplo ou explicação."
)


def _stage1(labels: list[str], targets: list[str] | None = None) -> set[tuple[str, str]]:
    """Pares candidatos. `targets`: só esses termos recebem pergunta (os demais são opções)."""
    asks = targets if targets is not None else labels
    questions, names = [], []
    for i, lab in enumerate(asks):
        options = [x for x in labels if x != lab][:254]
        if not options:
            continue
        questions.append({
            "type": "choice",
            "name": f"t{i}",
            "instructions": (
                f"Qual destes termos é SINÔNIMO ESTRITO de «{lab}» na Conscienciologia? Termos relacionados, "
                "derivados, especialidades, subtipos, graus ou patamares diferentes NÃO são sinônimos. "
                f"Se nenhum for, escolha {NONE}."
            ),
            "choices": [{"value": NONE}] + [{"value": o} for o in options],
        })
        names.append(lab)
    if not questions:
        return set()
    pairs: set[tuple[str, str]] = set()
    for lab, ans in zip(names, ms.decide(STAGE1_INPUT, questions)):
        choice = ans.get("choice")
        if not choice or choice == NONE:
            continue
        prob = next((p["probability"] for p in ans.get("probabilities") or [] if p.get("value") == choice), 0)
        if prob >= CANDIDATE_MIN:
            pairs.add(tuple(sorted((lab, choice))))  # type: ignore[arg-type]
    return pairs


def _is_derivation(a: str, b: str) -> bool:
    """Um termo contém o outro inteiro (autoproéxis ⊃ proéxis, evoluciólogo extrafísico ⊃ evoluciólogo):
    é derivação ou especificação, nunca sinônimo. Plural e caixa já foram tratados pelo agrupamento."""
    fa, fb = inflection_key(norm(a)), inflection_key(norm(b))
    return fa != fb and (fa in fb or fb in fa)


EVIDENCE_ROWS = 10  # parágrafos lidos de cada ordem para escolher o trecho mostrado à IA


def _paren_at(text: str, x: str, y: str) -> int:
    """A posição de «x (y…)» no texto (o termo seguido do outro entre parênteses), ou -1."""
    fx, fy = norm(x), norm(y)
    for m in _PAREN.finditer(text):
        if norm(text[max(0, m.start() - 90):m.start()]).endswith(fx) and norm(m.group(1)).startswith(fy):
            return max(0, m.start() - len(x) - 1)
    return -1


def _evidence(a: str, b: str) -> tuple[int, str]:
    """Ocorrências dos dois termos lado a lado no corpus (em qualquer ordem) e um trecho. O trecho é, de preferência,
    um em que um termo vem seguido do outro entre parênteses, a forma que o autor usa para a equivalência; sem ele,
    o primeiro pelo BM25, que tende a ser uma linha curta de tabela e diz pouco sobre a relação."""
    total, first, paren = 0, "", ""

    def cut(text: str, i: int) -> str:
        return text[max(0, i - 70): i + 170].strip()

    for x, y in ((a, b), (b, a)):
        try:
            data = corpus_gate.lingua.occurrences_multi(f"{x} {y}", [], EVIDENCE_ROWS)
        except Exception:  # noqa: BLE001
            log.warning("Coocorrência de %r e %r indisponível", x, y, exc_info=True)
            continue
        total += int(data.get("totalFound") or 0)
        for row in data.get("results") or []:
            text = plain(row.get("text") or "").replace(" | ", " ")
            if not first:
                first = cut(text, max(0, norm(text).find(norm(x)[:6])))
            if not paren and (i := max(_paren_at(text, x, y), _paren_at(text, y, x))) >= 0:
                paren = cut(text, i)
    return total, paren or first


def _stage2(pairs: list[tuple[str, str]]) -> list[tuple[str, str, float, str]]:
    if not pairs:
        return []
    evidence = ms.map_io(lambda p: _evidence(*p), pairs)
    questions = []
    for i, ((a, b), (n, snip)) in enumerate(zip(pairs, evidence)):
        ev = (f" Evidência do corpus ({n} ocorrências dos dois termos lado a lado): «{snip}»" if snip
              else " Não há ocorrência dos dois termos lado a lado no corpus.")
        questions.append({
            "type": "predicate",
            "name": f"p{i}",
            "instructions": (
                f"Na Conscienciologia, «{a}» e «{b}» são SINÔNIMOS ESTRITOS (mesmo conceito; apenas outra forma: "
                "sinônimo consagrado, sigla, forma latina, variante). FALSO se um for subtipo, grau, patamar, "
                "especialidade, atributo, agente, local, parte, componente, membro, instância, exemplo ou derivado "
                "do outro, ou se forem apenas relacionados." + ev
            ),
        })
    # contraprova: relação parte/todo ou gênero/espécie disfarçada de equivalência
    # (ex.: "integrada ao Maximecanismo… (minipeça lúcida)") — veta a fusão.
    for i, (a, b) in enumerate(pairs):
        questions.append({
            "type": "predicate",
            "name": f"q{i}",
            "instructions": (
                f"Na Conscienciologia, um dos termos «{a}» e «{b}» designa PARTE, COMPONENTE, MEMBRO, PEÇA, "
                "SUBTIPO, INSTÂNCIA ou ELEMENTO do outro (em vez de ser o mesmo conceito)?"
            ),
        })
    answers = ms.decide(STAGE2_INPUT, questions)
    vetoes = answers[len(pairs):]
    out = []
    for (a, b), (n, snip), ans, veto in zip(pairs, evidence, answers[:len(pairs)], vetoes):
        if (veto.get("probability") or 0) >= VETO_MIN:
            log.info("Sinônimo vetado (parte/todo): %s ~ %s (%.2f)", a, b, veto.get("probability") or 0)
            continue
        # quanto mais o corpus põe os dois lado a lado, menos certeza do modelo é exigida
        need = ACCEPT_STRONG if n >= STRONG_EVIDENCE else ACCEPT_MIN if n > 0 else ACCEPT_NO_EVIDENCE
        prob = ans.get("probability")
        if isinstance(prob, (int, float)) and prob >= need:
            out.append((a, b, float(prob), snip))
    return out


_PAREN = re.compile(r"\(([^()]{2,90})\)")


def paren_pairs(texts: list[str], labels: list[str]) -> set[tuple[str, str]]:
    """Pares "A (B)" do próprio corpus entre os rótulos dados — ex.: "Serenão (Homo sapiens
    serenissimus)", "ofiex (oficina extrafísica)". São só candidatos: a verificação decide."""
    folded = [(lab, norm(lab)) for lab in labels if len(norm(lab)) >= 3]
    pairs: set[tuple[str, str]] = set()
    for text in texts:
        t = plain(text)
        for m in _PAREN.finditer(t):
            before = norm(t[max(0, m.start() - 90):m.start()])
            left = [lab for lab, f in folded if before.endswith(f)]
            if not left:
                continue
            parts = [norm(x) for x in re.split(r"[,;]| ou ", m.group(1))]
            for lab2, f2 in folded:
                if any(p == f2 or p.startswith(f2 + " ") for p in parts):
                    for lab in left:
                        if lab != lab2:
                            pairs.add(tuple(sorted((lab, lab2))))  # type: ignore[arg-type]
    return pairs


def find_synonyms(labels: list[str], *, root: str | None = None, weight: dict[str, float] | None = None,
                  targets: list[str] | None = None, texts: list[str] | None = None) -> dict[str, Any]:
    """Agrupa sinônimos estritos entre `labels`.

    Devolve {"canonical": {rótulo: rótulo canônico}, "aliases": {canônico: [variantes]},
    "evidence": [...]}, com "failed": True se a verificação não pôde ser feita (nada é fundido). O termo-raiz é sempre o canônico do seu grupo; nos demais, vence o de
    maior `weight` (ex.: frequência no corpus).
    """
    uniq = list(dict.fromkeys(x for x in labels if x and x.strip()))
    empty = {"canonical": {x: x for x in uniq}, "aliases": {}, "evidence": []}
    if len(uniq) < 2:
        return empty
    try:
        candidates = _stage1(uniq, targets)
        if texts:
            candidates |= paren_pairs(texts, uniq)
        accepted = _stage2(sorted(p for p in candidates if not _is_derivation(*p)))
    except Exception:  # noqa: BLE001
        log.warning("Verificação de sinônimos indisponível; termos mantidos como estão.", exc_info=True)
        return {**empty, "failed": True}

    parent = {x: x for x in uniq}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, _p, _s in accepted:
        parent[find(a)] = find(b)
    groups: dict[str, list[str]] = {}
    for x in uniq:
        groups.setdefault(find(x), []).append(x)
    # a transitividade pode reintroduzir derivações (autoproéxis = programação existencial = proéxis):
    # quem for derivação de outro membro do grupo sai dele e fica sozinho
    for gid, members in list(groups.items()):
        derived = [m for m in members if any(_is_derivation(m, o) for o in members if o != m)
                   and any(inflection_key(norm(o)) in inflection_key(norm(m)) for o in members if o != m)]
        if derived:
            groups[gid] = [m for m in members if m not in derived]
            for m in derived:
                groups[f"solo:{m}"] = [m]

    w = weight or {}
    rk = inflection_key(norm(root)) if root else None
    canonical, aliases = {}, {}
    for members in groups.values():
        if len(members) == 1:
            canonical[members[0]] = members[0]
            continue
        rooted = [m for m in members if rk and inflection_key(norm(m)) == rk]
        head = rooted[0] if rooted else max(members, key=lambda m: (w.get(m, 0), -len(m)))
        for m in members:
            canonical[m] = head
        seen = {norm(head)}
        aliases[head] = [m for m in members if not (norm(m) in seen or seen.add(norm(m)))]  # sem repetir só por caixa
    return {
        "canonical": canonical,
        "aliases": aliases,
        "evidence": [{"a": a, "b": b, "probability": round(p, 2), "snippet": s} for a, b, p, s in accepted],
    }


# ---------------------------------------------------------------- card Sinonimologia
# o item sai só com veto claro de que é OUTRO conceito: a pergunta direta («é o mesmo?») dava 0,1–0,2 também aos nomes
# certos (Direito Cósmico, Direito Multidimensional), e a invertida separa: 0,83–0,94 nos errados, 0,5 nos certos
CARD_VETO = 0.75
CARD_VETO_ATTESTED = 0.85  # equivalente registrado no tesauro/porteira e atestado na base exige veto ainda mais forte
_CARD_LINE = re.compile(r"^(\s*\**\s*)(\d{1,3})([.)]\s*\**\s*)(.+)$")
_CITES = re.compile(r"\s*\[T\d+(?:\s*[,;]\s*T?\d+)*\]")
_NEO_TAG = re.compile(r"\s*\(?\s*\**\(?neossin[oô]nimo\)?\**\s*\)?", re.IGNORECASE)


# a equivalência que o autor declara (1.4.215, auditoria dos prompts, achado 5): «X ou Y», «X (Y)»,
# «X, também chamada Y», nos dois sentidos; o nome assim ligado ao termo num trecho da base não passa pelo veto
# 1.4.226: «ou seja» e «isto é» entre a essência e um atributo são analogia ou continência (hermenêutica), e passam
# pela pergunta como os demais; a forma qualificada («o mentalsoma, ou o paracérebro isolado») é um estado, não o termo
_DECLARE = (r"(?:\s*,?\s*(?:ou(?! seja)|tambem chamad[oa]s?(?: de)?|chamad[oa]s? tambem(?: de)?),?\s+"
            r"(?:(?:o|a|os|as)\s+)?|\s*\(\s*)")
_QUALIFIED = r"(?!\s+\w+(?:ad[oa]s?|id[oa]s?|al|ais|ic[oa]s?|iv[oa]s?|os[oa]s?)\b)"


def _flat(text: str) -> str:
    """Minúsculas, sem acentos nem Markdown, com a pontuação (o parêntese e a vírgula dizem a equivalência)."""
    from .textutil import strip_accents

    return re.sub(r"\s+", " ", strip_accents(plain(text or "").lower()).replace("*", "")).strip()


def declared(term: str, name: str, base: str) -> bool:
    """O trecho da base liga `name` ao termo como outro nome dele (o «ou» de equivalência, o parêntese, o aposto,
    ou uma seção explícita «Sinonimologia.» na base)."""
    t, n, text = _flat(term), _flat(name), _flat(base)
    if not t or not n or not text:
        return False
    def w(x: str) -> str:
        return r"\b" + re.escape(x) + r"\w{0,2}\b"  # o plural e o feminino
    if re.search(w(t) + _DECLARE + w(n) + _QUALIFIED, text) or re.search(w(n) + _DECLARE + w(t) + _QUALIFIED, text):
        return True
    # Seção explícita «Sinonimologia.» / «Sinonimologia:» da Enciclopédia na base
    for m in re.finditer(r"\bsinonimologia[.:]\s*(.{0,1200})", text):
        if re.search(w(n), m.group(1)):
            return True
    return False


_DEF_WORDS = 14  # palavras lidas depois de «o termo é o…» na Definologia
_GLUE = {"de", "da", "do", "das", "dos", "o", "a", "os", "as", "e", "em", "no", "na"}


def in_base(form: str, base: str) -> bool:
    """1.4.229: a forma aparece inteira num trecho da base (com o plural e o feminino); «cérebro do psicossoma» não está
    em «cérebro extrafísico do psicossoma»."""
    f = _flat(form)
    return bool(f) and bool(re.search(r"\b" + re.escape(f) + r"\w{0,2}\b", _flat(base)))


def definition_piece(term: str, name: str, base: str, registered: list[str] | tuple[str, ...] = ()) -> bool:
    """1.4.227: `name` é pedaço da definição canônica do termo (o gênero com a diferença: «cérebro do psicossoma» de
    «Definição. O paracérebro é o cérebro extrafísico do psicossoma…»), não outro nome dele. Lê as definições da
    `base` (os parágrafos «Definição.»/«Definologia.»); o equivalente que o tesauro registra (`registered`) fica."""
    t, n = _flat(term), _flat(name)
    words = [w for w in re.findall(r"\w+", n) if w not in _GLUE]
    if not t or len(words) < 2 or any(_flat(r) == n for r in registered):
        return False
    pat = (r"\bdefini(?:cao|ologia)\b[^\[]{0,60}?\b" + re.escape(t) + r"\w{0,2}\b[^.\[]{0,80}?(?:\be (?:o|a)\b|:)\s+((?:\S+\s+){0,"
           + str(_DEF_WORDS) + r"})")
    for m in re.finditer(pat, _flat(base)):
        span = set(re.findall(r"\w+", m.group(1)))
        if all(w in span for w in words):
            return True
    return False


def check_card(term: str, content: str, base: str = "",
               registered: list[str] | tuple[str, ...] = (),
               warn: Any = None) -> tuple[str, list[str]]:
    """Card Sinonimologia: de cada item, a pergunta «designa um conceito diferente?»; o vetado com clareza sai (o
    vizinho, a especialidade, o caso particular) e, na dúvida, fica; a lista é renumerada. O nome que o autor declara
    equivalente ao termo num trecho da `base` fica sem a pergunta. Devolve (conteúdo, itens retirados); sem a Decisions
    API, o card fica como veio. 1.4.227: o pedaço da definição (`definition_piece`) sai antes da pergunta, salvo o
    registrado no tesauro (`registered`) que um trecho da base usa (1.4.229) e o que o autor declara equivalente; o
    registrado sem trecho também sai."""
    rows = [(ln, m) for ln in content.splitlines() if ln.strip() for m in [_CARD_LINE.match(ln)]]
    items = [(ln, m, _NEO_TAG.sub("", plain(_CITES.sub("", m.group(4)))).strip().strip("*").strip()) for ln, m in rows if m]
    if not items:
        return content, []
    # 1.4.229: o tesauro aponta, o trecho confirma. O equivalente registrado só livra o item quando a forma está na
    # base; o registrado que nenhum trecho usa sai sem a pergunta
    attested = [r for r in registered if in_base(r, base)]
    reg = {_flat(r) for r in registered}
    pieces = [name for _, _, name in items if not declared(term, name, base) and (
        (_flat(name) in reg and not in_base(name, base)) or definition_piece(term, name, base, attested))]
    if pieces:
        log.info("Sinonimologia de %r: pedaços da definição fora %s", term, pieces)
        items = [x for x in items if x[2] not in pieces]
        if not items:
            return "", pieces
    def _snippet_for(name: str) -> str:
        if not base:
            return ""
        pat_sn = re.compile(r"\b" + re.escape(_flat(name)) + r"\w{0,2}\b")
        flat_b = _flat(base)
        m_sn = pat_sn.search(flat_b)
        if not m_sn:
            return ""
        a = max(0, m_sn.start() - 120)
        b = min(len(flat_b), m_sn.end() + 120)
        return flat_b[a:b].strip()

    kept_by_author = {name for _, _, name in items if declared(term, name, base)}
    questions = []
    for i, (_, _, name) in enumerate(items):
        sn = _snippet_for(name)
        ctx_hint = f" Contexto na base: «{sn}»." if sn else ""
        questions.append({"type": "predicate", "name": f"s{i}", "instructions": (
            f"Na Conscienciologia, «{name}» designa um conceito DIFERENTE de «{term}» (a especialidade que o estuda, a "
            "área-mãe, um conceito vizinho ou irmão, um mecanismo psicológico correlato, uma parte, um tipo, um caso particular, "
            "um código, uma instituição, uma técnica, uma causa, um efeito, um atributo dele ou um substantivo moral genérico "
            "como «respeito»/«fraternidade»), e não outro nome técnico do mesmo conceito? (Nota: expressões nominais que apenas "
            f"explicitam o alcance cósmico, multidimensional ou extrafísico do prefixo «para-» são o MESMO conceito → responda FALSO).{ctx_hint}")})
    # sem a definição do termo: com ela, o vizinho que a definição cita («megafraternidade») escapava do veto
    from .bridge import abbreviates

    def _clean_tail(name: str, tail: str) -> str:
        # A forma por extenso de uma sigla/amálgama («Oficina Extrafísica» para «Ofiex») é composição transparente
        # da língua comum, não neossinônimo.
        if " " in name and abbreviates(term, name):
            return re.sub(r"[ \t]{2,}", " ", _NEO_TAG.sub(" ", tail)).strip()
        return tail

    try:
        answers = ms.decide(STAGE2_INPUT, questions, timeout=ms.DECISIONS_FAST)
    except Exception:  # noqa: BLE001
        log.warning("Conferência da Sinonimologia indisponível; o card fica como veio.", exc_info=True)
        if warn:
            warn("Sinonimologia: conferência automática (Decisions API) indisponível — o card seguiu sem filtro de conceitos distintos.")
        answers = [{} for _ in items]  # sem a API, só os pedaços da definição saem
    attested_flat = {_flat(r) for r in attested}
    kept, removed = [], []
    for (_, m, name), ans in zip(items, answers):
        prob = ans.get("probability") if isinstance(ans, dict) else None
        limit = CARD_VETO_ATTESTED if _flat(name) in attested_flat else CARD_VETO
        if name not in kept_by_author and isinstance(prob, (int, float)) and prob >= limit:
            removed.append(name)
            continue
        kept.append(f"{m.group(1)}{len(kept) + 1:02d}{m.group(3)}{_clean_tail(name, m.group(4))}")
    if removed:
        log.info("Sinonimologia de %r: fora %s", term, removed)
    return "\n".join(kept), pieces + removed
