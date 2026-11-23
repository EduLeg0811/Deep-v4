"""Conceito raro nas obras lidas (poucos parágrafos ou fora do Thesaurus): a busca dele se amplia com os sinônimos que
o corpus usa para o mesmo sentido (IA com busca nos arquivos, cada forma contada nas obras) e com a busca semântica do
conceito. A Decisions API dá a nota de cada parágrafo novo como a dos demais: quem não trata do conceito fica fora."""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from . import mainserver as ms
from .config import role_model
from .textutil import is_inflection, norm

log = logging.getLogger(__name__)

RARE_MIN = 30  # abaixo de tantos parágrafos (somadas as formas, nas obras lidas), o conceito é raro
SYN_MAX = 6  # sinônimos que entram na busca (os que existem nas obras, na ordem da IA: do mais próximo ao menos)
SEM_POOL = 40  # trechos da busca semântica do conceito raro
SEM_MIN = 0.35  # similaridade mínima deles (a nota da IA filtra depois)

SYN_SYSTEM = """Você é lexicógrafo da Conscienciologia e conhece o vocabulário das obras de Waldo Vieira.
Dado um conceito (e, quando vier, o sentido em que a pesquisa o toma), liste as palavras ou expressões curtas que as
obras da Conscienciologia usam para o MESMO sentido: sinônimos, quase-sinônimos e a forma adjetiva ou substantiva do
mesmo conceito (ex.: «seriedade» → «sisudez», «circunspecção», «sobriedade»; «leveza» → «descontração»,
«jovialidade»). Use a busca nos arquivos para conferir o uso no corpus.

Regras:
- Só formas que o corpus usa de fato, no sentido pedido. Nada de antônimos nem de conceitos vizinhos (o que só anda
  junto não é sinônimo).
- Evite a palavra ambígua cujo sentido mais comum é outro (ex.: «gravidade» para seriedade, que no corpus é sobretudo a
  da física e a de doença).
- Se vierem TRECHOS DO CORPUS com o conceito, leia-os: o que o autor equipara ao conceito («a recéxis, ou reciclagem
  existencial»; «também chamada de…») vale como sinônimo. Num conceito de várias palavras («técnica da recéxis»), a
  forma curta que o corpus usa para ele («recéxis») também vale.
- De 3 a 8 itens, do mais próximo ao menos; cada um com 1 a 3 palavras, em minúsculas, sem o próprio conceito nem as
  flexões dele."""

SYN_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["termos"],
    "properties": {"termos": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["termo", "motivo"],
        "properties": {"termo": {"type": "string"}, "motivo": {"type": "string"}}}}},
}


def counts(forms: list[str], sources: list[str]) -> dict[str, int]:
    """Parágrafos de cada forma nas obras dadas (contagem do Thesaurus, sem acento nem caixa); {} se falhar."""
    from .speller import _counts

    try:
        return {f: c[0] for f, c in _counts(forms, sources).items()}
    except Exception:  # noqa: BLE001
        log.warning("Contagem das formas %r indisponível", forms, exc_info=True)
        return {}


def presence(forms: list[str], sources: list[str]) -> tuple[int, int] | None:
    """(parágrafos nas obras dadas, no corpus todo), somadas as formas; None se a contagem falhar."""
    from .speller import _counts

    try:
        got = _counts(forms, sources)
    except Exception:  # noqa: BLE001
        log.warning("Contagem das formas %r indisponível", forms, exc_info=True)
        return None
    return sum(c[0] for c in got.values()), sum(c[1] for c in got.values())


def is_rare(forms: list[str], sources: list[str]) -> tuple[bool, int]:
    """(raro?, parágrafos somadas as formas): a soma pode contar duas vezes o parágrafo com duas formas (é só o
    limiar). Sem contagem, não é raro (a busca segue como antes)."""
    got = counts(forms, sources)
    n = sum(got.values())
    return bool(got) and n < RARE_MIN, n


_EQUIV_CUE = re.compile(
    r"(?:,\s*ou\b|\bou\s+seja\b|\bisto\s+[eé]\b|\btamb[eé]m\s+chamad|\bsinon[ií]m|\bequivalent|"
    r"\bdefinologia\.|-\s*,\s*(?:o|a|os|as)\s+|\([^)]{2,60}\))",
    re.I,
)
_OR_CUE = re.compile(r"\bou\b", re.I)


def _excerpt_score(text: str, rank: int) -> tuple[int, int, int, int]:
    """Prioriza trechos com marcadores de equivalência/definição e corpo substancial sem perder os melhores do BM25."""
    has_equiv = 1 if _EQUIV_CUE.search(text) else 0
    has_or = 1 if _OR_CUE.search(text) else 0
    substantive = 1 if len(text) >= 120 else 0
    return (has_equiv, substantive, has_or, -rank)


def corpus_excerpts(term: str, sources: list[str], n: int = 20, chars: int = 420, pool: int = 80) -> list[str]:
    """Trechos do corpus com o termo para a IA identificar sinônimos e equivalentes explícitos.
    Busca um pool amplo no BM25 para não ficar preso às pensatas curtas do topo e prioriza parágrafos com
    marcadores de definição/equivalência (ex.: «X, ou Y», «Definologia», parênteses, travessões)."""
    from .textutil import plain

    fetch = max(n, pool)
    try:
        rows = ms.occurrences_multi(term, sources, fetch, "bm25").get("results") or []
    except Exception:  # noqa: BLE001
        log.warning("Trechos de %r indisponíveis para os sinônimos", term, exc_info=True)
        return []
    cleaned: list[tuple[int, str, str]] = []
    seen_txt: set[str] = set()
    for i, r in enumerate(rows):
        txt = plain(r.get("text") or "")
        if not txt:
            continue
        key = txt[:120]
        if key in seen_txt:
            continue
        seen_txt.add(key)
        src = str(r.get("indexId") or r.get("source") or "")
        cleaned.append((i, src, txt))
    if not cleaned:
        return []
    ranked = sorted(cleaned, key=lambda item: _excerpt_score(item[2], item[0]), reverse=True)
    chosen: list[str] = []
    per_src: dict[str, int] = {}
    cap_per_src = max(4, n // 3)
    overflow: list[str] = []
    for _, src, txt in ranked:
        snippet = txt[:chars]
        if src and per_src.get(src, 0) >= cap_per_src:
            overflow.append(snippet)
            continue
        if src:
            per_src[src] = per_src.get(src, 0) + 1
        chosen.append(snippet)
        if len(chosen) >= n:
            break
    if len(chosen) < n:
        chosen.extend(overflow[: n - len(chosen)])
    return chosen[:n]


def synonyms(concept: str, sense: str, sources: list[str], have: list[str], *, trace: Any = None,
             cache: Any = "use", excerpts: list[str] | None = None, st: dict[str, Any] | None = None,
             errors: list[str] | None = None) -> list[dict[str, Any]]:
    """Os sinônimos do conceito que o corpus usa, contados nas obras: [{form, docs, reason}], só os que existem nelas
    (até SYN_MAX). `have`: as formas que a busca já tem (não se repetem)."""
    user = f"CONCEITO: {concept}" + (f"\nSENTIDO NA PESQUISA: {sense}" if sense else "")
    if excerpts:
        user += "\n\nTRECHOS DO CORPUS COM O CONCEITO:\n" + "\n".join(f"- {x}" for x in excerpts)
    model, effort = role_model(st or {}, "raro")
    try:
        # 1.4.197 (ADR 0001): sem a busca nos arquivos (vector store): a IA lê só os trechos do corpus dados acima
        out = json.loads(ms.llm(SYN_SYSTEM, user, model=model, effort=effort, verbosity="low", rag=False,
                                max_output_tokens=600, response_schema=SYN_SCHEMA, trace=trace, cache=cache))
    except Exception as exc:  # noqa: BLE001 — sem os sinônimos, a busca segue com o conceito e as formas do Thesaurus
        log.warning("Sinônimos de %r indisponíveis", concept, exc_info=True)
        if errors is not None:
            errors.append(str(exc))
        return []
    seen = {norm(x) for x in [concept, *have]}
    cands: list[dict[str, str]] = []
    for t in out.get("termos") or []:
        term = str(t.get("termo") or "").strip().strip("\"'“”.«»").lower()
        if term and len(term) <= 40 and len(term.split()) <= 3 and norm(term) not in seen:
            seen.add(norm(term))
            cands.append({"form": term, "reason": str(t.get("motivo") or "").strip()})
    got = counts([c["form"] for c in cands], sources)
    return [{**c, "docs": got[c["form"]]} for c in cands if got.get(c["form"])][:SYN_MAX]


def semantic(concept: str, sense: str, sources: list[str], n: int = SEM_POOL, min_score: float = SEM_MIN) -> list[dict[str, Any]]:
    """Os trechos da busca semântica do conceito (as linhas cruas do MainServer, da mais parecida à menos)."""
    query = f"{concept}: {sense}" if sense else concept
    try:
        sem = ms.semantic_overview(query, n, min_score, use_rag=False, source_ids=sources, exclude_lexical=False)
    except Exception:  # noqa: BLE001
        log.warning("Busca semântica de %r indisponível", concept, exc_info=True)
        return []
    rows = [m for g in sem.get("groups") or [] for m in (g.get("matches") or g.get("results") or [])]
    return sorted(rows, key=lambda m: -float(m.get("score") or 0))


def field_on(st: dict[str, Any]) -> bool:
    """A pesquisa estuda a ideia (o campo semântico do termo), não só a expressão literal."""
    from .config import DEFAULTS

    return (st.get("termScope") or DEFAULTS["termScope"]) != "literal"


def off_forms(st: dict[str, Any]) -> set[str]:
    """As formas desmarcadas na porteira (fora da busca), normalizadas."""
    return {norm(f) for f in st.get("fieldOff") or [] if f}


def picked(st: dict[str, Any], sources: list[str]) -> list[dict[str, Any]] | None:
    """Os sinônimos marcados na porteira, contados nas obras (None: a porteira não os conferiu; a pesquisa os pede)."""
    chosen = st.get("fieldForms")
    if chosen is None:
        return None
    off = off_forms(st)
    forms = [f.strip() for f in chosen if f and f.strip() and norm(f) not in off]
    got = counts(forms, sources)
    return [{"form": f, "docs": got[f], "reason": "marcado na porteira"} for f in forms if got.get(f)]


def field_synonyms(term: str, sense: str, sources: list[str], have: list[str], st: dict[str, Any], *,
                   trace: Any = None, cache: Any = "use") -> list[dict[str, Any]]:
    """Os sinônimos do campo semântico: os da porteira, se ela os conferiu; senão, os da IA (sem os desmarcados)."""
    got = picked(st, sources)
    if got is not None:
        return got
    off = off_forms(st)
    return [x for x in synonyms(term, sense, sources, have, trace=trace, cache=cache, st=st) if norm(x["form"]) not in off]


def _head_keys() -> dict[str, Any]:
    from .thesaurus import service

    try:
        return service.current().terms
    except Exception:  # noqa: BLE001
        return {}


def field_preview(term: str, sources: list[str], cache: Any = "use", ai: bool = True,
                  st: dict[str, Any] | None = None) -> dict[str, Any]:
    """O campo semântico do termo para a porteira: [{form, origin, docs}] do Thesaurus e os sinônimos da IA."""
    from .run_common import FUNNEL_KINDS, LAYER_FORMS, LAYER_KINDS, thesaurus_funnel_forms
    from .thesaurus import service

    kinds: dict[str, str] = {}
    try:
        for g in service.lookup(term, sources).get("groups") or []:
            for f in g["forms"]:
                kinds.setdefault(norm(f["form"]), f.get("kind") or g["kind"])
    except Exception:  # noqa: BLE001 — sem o Thesaurus, só a IA
        log.warning("Thesaurus indisponível para o campo de %r", term, exc_info=True)
    groups = [("nucleo", thesaurus_funnel_forms(term, sources, FUNNEL_KINDS))]
    groups += [(k, thesaurus_funnel_forms(term, sources, v, LAYER_FORMS)) for k, v in LAYER_KINDS.items()]
    seen = {norm(term)}
    forms: list[dict[str, Any]] = []
    for layer, fs in groups:
        for f in fs:
            if norm(f) not in seen:
                seen.add(norm(f))
                forms.append({"form": f, "layer": layer, "origin": kinds.get(norm(f), "thesaurus")})
    got = counts([term, *(x["form"] for x in forms)], sources)
    heads = _head_keys()
    for x in forms:
        x["docs"] = got.get(x["form"], 0)
        if is_inflection(term, x["form"]):  # plural, gênero, grau: entram até na busca literal
            x["inflection"] = True
        if x["layer"] == "familia" and norm(x["form"]) in heads:
            x["isHead"] = True
    shown = _accented(term, forms)
    if not ai:  # a chamada rápida (o Thesaurus): a família pelo radical vem na chamada da IA, com o sentido conferido
        return {"term": term, "docs": got.get(term, 0), "forms": forms, "synonyms": [], "formDisplay": shown}
    from . import acepcao

    sense = (st or {}).get("sense", "")
    choose_sense = (st or {}).get("chooseSense", False)
    excerpts = corpus_excerpts(term, sources)
    acep = None
    if choose_sense and not sense:
        acep = acepcao.propose(term, acepcao.sample(term, sources) or excerpts, st, cache)
        if acep:
            return {"term": term, "docs": got.get(term, 0), "forms": forms, "synonyms": [],
                    "formDisplay": shown, "acepcoes": acep}

    have_base = [term, *(x["form"] for x in forms)]
    syn_err: list[str] = []
    with ms.ContextPool(max_workers=3, thread_name_prefix="dr-field-") as ex:
        rad_f = ex.submit(_radical, term, sources, seen, forms)
        syn_f = ex.submit(synonyms, term, sense, sources, have_base, cache=cache, excerpts=excerpts, st=st, errors=syn_err)
        if not choose_sense and not sense:
            acep_f = ex.submit(lambda: acepcao.propose(term, acepcao.sample(term, sources) or excerpts, st, cache))
            acep = acep_f.result()
        rad, syn = rad_f.result(), syn_f.result()
    if choose_sense and not syn:
        syn = _field_equivalents(term, sense, sources, have_base)
    out = {"term": term, "docs": got.get(term, 0), "forms": forms, "synonyms": syn, "formDisplay": shown, **rad,
           **({"acepcoes": acep} if acep else {}),
           **({"aiError": "Ampliação por IA indisponível; exibindo as alternativas disponíveis."} if syn_err else {})}
    out["triage"] = _triage(term, out, sources, acep, [sense] if sense else excerpts)
    return out


def _field_equivalents(term: str, sense: str, sources: list[str], have: list[str]) -> list[dict[str, Any]]:
    """Candidatos conferidos manualmente, disponíveis para a triagem quando a IA não sugere formas."""
    if norm(term) != "cadeira":
        return []
    label = set(norm(sense.partition(":")[0]).split())
    if label & {"disciplina", "materia", "catedra"}:
        groups = [("disciplina",), ("matéria",)]
    elif not sense or label & {"assento", "movel", "sentar", "mobiliario", "objeto", "fisica"}:
        # O Léxico aproxima cadeira e poltrona pelo uso como assento; a triagem pode deixá-las de fora.
        groups = [("poltrona", "poltronas"), ("assento", "assentos")]
    else:
        return []

    seen = {norm(form) for form in have}
    available = counts([form for group in groups for form in group if norm(form) not in seen], sources)
    picks = [next((form for form in group if available.get(form, 0) > 0), None) for group in groups]
    return [{"form": form, "docs": available[form], "origin": "lexical"}
            for form in picks if form is not None]


def _triage(term: str, preview: dict[str, Any], sources: list[str], acep: dict[str, Any] | None,
            excerpts: list[str]) -> dict[str, Any] | None:
    """ADR 0003: a triagem dos candidatos (mesmo, vizinho ou fora), que a porteira mostra e a busca segue.
    O sentido de referência é a acepção que a IA propõe, ou o primeiro trecho do corpus com o termo."""
    from . import triagem

    if acep:
        a = acep["lista"][acep.get("estudada") or 0]
        sense = f"{a['rotulo']}: {a['descricao']}"
    else:
        sense = excerpts[0] if excerpts else ""
    try:
        return triagem.triage(term, triagem.candidates_of(preview), sources, sense=sense, term_docs=preview.get("docs"))
    except Exception:  # noqa: BLE001 — a triagem nunca derruba a porteira
        log.warning("Triagem da porteira falhou para %r", term, exc_info=True)
        return None


def _radical(term: str, sources: list[str], seen: set[str], forms: list[dict[str, Any]]) -> dict[str, Any]:
    """1.5.000: a família pelo radical (radical.py) entra nas formas da porteira, na camada «radical», depois das do
    Thesaurus (a forma que ele já trouxe fica com ele). Cada lema leva as flexões (`variants`, que vão à busca junto),
    o sentido conferido (`sense`) e o trecho da conferência. Devolve {"radical": {root, rootDisplay}} ou {}."""
    from . import radical

    try:
        rad = radical.options(term, sources)
    except Exception:  # noqa: BLE001
        log.warning("Família pelo radical indisponível para %r", term, exc_info=True)
        return {}
    heads = _head_keys()
    for g in rad.get("groups") or []:
        k = norm(g["key"])
        if k in seen or norm(g["form"]) in seen:
            continue
        seen.add(k)
        is_head = k in heads or norm(g["form"]) in heads
        forms.append({"form": g["form"], "layer": "radical", "origin": "radical", "docs": g["docs"],
                      "variants": g.get("variants") or [], "sense": g.get("sense") or "unknown",
                      **({"isHead": True} if is_head else {}),
                      **({"snippet": g["snippet"]} if g.get("snippet") else {})})
    return {"radical": {"root": rad["root"], "rootDisplay": rad.get("rootDisplay") or rad["root"]}} if rad.get("root") else {}


def _accented(term: str, forms: list[dict[str, Any]]) -> dict[str, str]:
    """{forma do Thesaurus (sem acento): grafia com acento} das formas da porteira (1.4.219: «paracerebrologica» →
    «paracerebrológica», «paracerebros» → «paracérebros»): a do tesauro, a da flexão do termo ou a de um final comum."""
    from . import family

    try:
        known = family._known_words()
    except Exception:  # noqa: BLE001 — sem o tesauro, as formas aparecem como vieram
        return {}
    own, head = norm(term), term.lower()
    out: dict[str, str] = {}
    for x in forms:
        f = str(x["form"])
        if " " in f or "-" in f:
            continue
        shown = family.display(f, own, head, known)
        if x.get("inflection") and f.startswith(own) and len(f) - len(own) <= 2 and len(head) == len(own):
            shown = head + f[len(own):]
        if shown != f:
            out[f] = shown
    return out


def row_index(row: dict[str, Any]) -> str:
    """A obra (indexId) de uma linha da busca semântica."""
    return str(row.get("sourceId") or row.get("index_id") or row.get("indexId") or "").lower()


def text_key(text: str) -> str:
    """Chave de repetição de um parágrafo (o mesmo texto vindo da léxica e da semântica)."""
    from .textutil import plain

    return norm(plain(text or ""))[:200]
