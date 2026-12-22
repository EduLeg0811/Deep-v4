"""Conceito raro nas obras lidas (poucos parágrafos ou fora do Thesaurus): a busca dele se amplia com os sinônimos que
o corpus usa para o mesmo sentido (IA com busca nos arquivos, cada forma contada nas obras) e com a busca semântica do
conceito. A Decisions API dá a nota de cada parágrafo novo como a dos demais: quem não trata do conceito fica fora."""
from __future__ import annotations

import json
import logging
import re
import threading
from typing import Any

from . import compound, corpus_gate, mainserver as ms
from .config import role_model
from .textutil import is_inflection, norm

log = logging.getLogger(__name__)

RARE_MIN = 30  # abaixo de tantos parágrafos (somadas as formas, nas obras lidas), o conceito é raro
SYN_MAX = 12  # sinônimos que entram na busca (os que existem nas obras, na ordem da IA: do mais próximo ao menos)
SEM_POOL = 40  # trechos da busca semântica do conceito raro
SEM_MIN = 0.35  # similaridade mínima deles (a nota da IA filtra depois)

SYN_SYSTEM = """Você é lexicógrafo da Conscienciologia e conhece o vocabulário das obras de Waldo Vieira.
Dado um conceito (e, quando vier, o sentido em que a pesquisa o toma), liste as palavras ou expressões curtas que as
obras da Conscienciologia usam para o MESMO sentido: sinônimos, quase-sinônimos e equivalentes práticos
(ex.: «seriedade» → «sisudez», «circunspecção», «sobriedade»). A ocorrência nas obras será conferida depois.

Regras:
- Só formas que o corpus usa de fato, no sentido pedido. Nada de antônimos nem de conceitos vizinhos (o que só anda
  junto não é sinônimo).
- Evite a palavra ambígua cujo sentido mais comum é outro (ex.: «gravidade» para seriedade, que no corpus é sobretudo a
  da física e a de doença).
- Se vierem TRECHOS DO CORPUS com o conceito, leia-os: o que o autor equipara ao conceito («a recéxis, ou reciclagem
  existencial»; «também chamada de…») vale como sinônimo. Num conceito de várias palavras («técnica da recéxis»), a
  forma curta que o corpus usa para ele («recéxis») também vale.
- Com acepção explícita, inclua equivalentes naturais para aquela acepção, ainda que os trechos de exemplo não
  tragam ambos os nomes lado a lado. Não inclua palavras que apenas nomeiem um objeto associado ao conceito.
- Até 12 itens, do mais próximo ao menos; cada um com 1 a 5 palavras, em minúsculas, sem o próprio conceito nem as
  flexões dele. A seção «Sinonímia» ou
  «Sinonimologia» de um livro lista expressões relacionadas, nem todas sinônimas: dela, só o que nomeia o mesmo conceito. Devolva uma lista vazia se não houver nenhum candidato plausível."""

SYN_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["termos"],
    "properties": {"termos": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["termo", "motivo"],
        "properties": {"termo": {"type": "string"}, "motivo": {"type": "string"}}}}},
}


def counts(forms: list[str], sources: list[str]) -> dict[str, int]:
    """Parágrafos de cada forma nas obras dadas (contagem do Thesaurus, sem acento nem caixa); {} se falhar."""
    from .speller import form_counts

    try:
        return {f: c[0] for f, c in form_counts(forms, sources).items()}
    except ms.SERVICE_ERRORS:
        log.warning("Contagem das formas %r indisponível", forms, exc_info=True)
        return {}


def presence(forms: list[str], sources: list[str]) -> tuple[int, int] | None:
    """(parágrafos nas obras dadas, no corpus todo), somadas as formas; None se a contagem falhar."""
    from .speller import form_counts

    try:
        got = form_counts(forms, sources)
    except ms.SERVICE_ERRORS:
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
        rows = corpus_gate.conteudo.occurrences_multi(term, sources, fetch, "bm25").get("results") or []
    except ms.SERVICE_ERRORS:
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
        src = str(r.get("sourceId") or r.get("indexId") or r.get("source") or "")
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


def _resolve_counted_forms(cands: list[dict[str, Any]], sources: list[str], seen: set[str]) -> list[dict[str, Any]]:
    """Conta candidatos nas obras selecionadas, aceitando também variante hifenizada/aglutinada quando a forma literal
    difere apenas pelo hífen (ex.: «auto-evolutivo» ↔ «autoevolutivo»)."""
    if not cands:
        return []
    query_forms: list[str] = []
    alts_of: dict[str, str] = {}
    for c in cands:
        f = c["form"]
        query_forms.append(f)
        if "-" in f:
            alt = re.sub(r"\s*-\s*", "", f)
            if alt != f and norm(alt) not in seen:
                alts_of[f] = alt
                query_forms.append(alt)
    got = counts(list(dict.fromkeys(query_forms)), sources)
    resolved: list[dict[str, Any]] = []
    used: set[str] = set()
    for c in cands:
        f = c["form"]
        n = got.get(f, 0)
        chosen = f
        if not n and f in alts_of and got.get(alts_of[f], 0):
            chosen = alts_of[f]
            n = got[chosen]
        if n and norm(chosen) not in used:
            used.add(norm(chosen))
            resolved.append({**c, "form": chosen, "docs": n})
    return resolved


def synonyms(concept: str, sense: str, sources: list[str], have: list[str], *, trace: Any = None,
             cache: Any = "use", excerpts: list[str] | None = None, st: dict[str, Any] | None = None,
             errors: list[str] | None = None, neighbours: list[str] | None = None) -> list[dict[str, Any]]:
    """Os sinônimos do conceito que o corpus usa, contados nas obras: [{form, docs, reason}], só os que existem nelas
    (até SYN_MAX). `have`: as formas que a busca já tem (não se repetem). `neighbours`: os trechos mais próximos pela
    busca vetorial, sem a expressão (para a locução: o que o corpus diz do mesmo com outras palavras)."""
    user = f"CONCEITO: {concept}" + (f"\nSENTIDO NA PESQUISA: {sense}" if sense else "")
    if excerpts:
        user += "\n\nTRECHOS DO CORPUS COM O CONCEITO:\n" + "\n".join(f"- {x}" for x in excerpts)
    if neighbours:
        user += ("\n\nTRECHOS AFINS (os mais próximos pela busca vetorial, sem a expressão): o conceito é uma locução; "
                 "procure neles as expressões que dizem o mesmo com outras palavras e copie-as como estão no trecho. "
                 "Valem também as que trocam uma palavra da locução pelo equivalente que o corpus dá a ela (se os "
                 "trechos definem «cons» como «unidades de lucidez», «recuperação de unidades de lucidez» e "
                 "«recuperação da lucidez»): a ocorrência de cada uma será conferida. Não devolva palavras soltas da "
                 "locução nem derivados delas.\n"
                 + "\n".join(f"- {x}" for x in neighbours))
    model, effort = role_model(st or {}, "raro")
    try:
        # 1.4.197 (ADR 0001): sem a busca nos arquivos (vector store): a IA lê só os trechos do corpus dados acima
        out = json.loads(ms.llm(SYN_SYSTEM, user, model=model, effort=effort, verbosity="low", rag=False,
                                max_output_tokens=2200, response_schema=SYN_SCHEMA, trace=trace, cache=cache))
    except ms.SERVICE_ERRORS as exc:  # sem os sinônimos, a busca segue com o conceito e as formas do Thesaurus
        log.warning("Sinônimos de %r indisponíveis", concept, exc_info=True)
        if errors is not None:
            errors.append(str(exc))
        return []
    seen = {norm(x) for x in [concept, *have]}
    cands: list[dict[str, str]] = []
    for t in out.get("termos") or []:
        term = str(t.get("termo") or "").strip().strip("\"'“”.«»").lower()
        if term and len(term) <= 60 and len(term.split()) <= 5 and norm(term) not in seen:
            seen.add(norm(term))
            cands.append({"form": term, "reason": str(t.get("motivo") or "").strip()})
    if neighbours:
        from .compound import is_fragment

        cands = [c for c in cands if not is_fragment(concept, c["form"])]
    resolved = _resolve_counted_forms(cands, sources, seen)
    return [c for c in resolved if c["docs"] >= 2 or len(c["form"].split()) <= 3][:SYN_MAX]


def semantic(concept: str, sense: str, sources: list[str], n: int = SEM_POOL, min_score: float = SEM_MIN) -> list[dict[str, Any]]:
    """Os trechos da busca semântica do conceito (as linhas cruas do MainServer, da mais parecida à menos),
    ancorados no motor unificado (centróide real do corpus + sentido quando disponível)."""
    from . import semantic_query as sq

    query = f"{concept}: {sense}" if sense else concept
    try:
        spec = sq.build_semantic_query(query, concept, sources, user_sense=sense)
        kw: dict[str, Any] = {"use_rag": False, "source_ids": sources, "exclude_lexical": False}
        if spec["vector"] is not None:
            kw["vector"] = spec["vector"]
        sem = corpus_gate.conteudo.semantic_overview(query, n, min_score, **kw)
    except ms.SERVICE_ERRORS:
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
    except ms.SERVICE_ERRORS:
        return {}


_sin_lock = threading.Lock()
_sin_cache: list[dict[str, Any]] | None = None
_CHAPTER_NUM_RE = re.compile(r"^\s*\d+\s*[\.\-–—)]*\s*")
_SIN_HEAD_RE = re.compile(r"^\s*Sinon[ií]mi(?:a|ologia)[\.:]*\s*", re.I)
_SIN_TARGET_RE = re.compile(
    r"(?:sin[ôo]nimos?\s+d[aeo]s?|equivalentes?\s+para|caracterizar(?:\s+o\s+desempenho\s+d[aeo])?)\s+([^:;.,]{2,60}):",
    re.I,
)
_SIN_TYPES_RE = re.compile(r"\btipos?\s+d[aeo]\b|\bprogress[ãa]o\s+sinon[íi]mica\b", re.I)
_SIN_INTRO_RE = re.compile(r"^(?:Eis\b|Express(?:[ãa]o|[õo]es)\b|Sin[ôo]nimos?\b)[^:]{0,160}:\s*", re.I)
_SIN_SPLIT_RE = re.compile(r"\s*[;|]\s*|(?:^|[\s|])(?:\d+|[A-Z])[\.\)]\s+|(?<=[^\dA-Z])\.\s+")
_ITEM_NUM_RE = re.compile(r"^(?:\d+|[a-zA-Z])[\.\)\-–—]+\s*")


def _sinonimia_rows() -> list[dict[str, Any]]:
    """Carrega uma única vez por processo os parágrafos de **Sinonímia** dos tratados e manuais do corpus."""
    global _sin_cache
    with _sin_lock:
        if _sin_cache is not None:
            return _sin_cache
    items: list[dict[str, Any]] = []
    cur = ""
    seen_cur: set[str] = set()
    from .semantic_query import sinonimia_page

    try:
        for _ in range(16):
            data = sinonimia_page(cur)
            rs = data.get("results") or []
            for r in rs:
                items.append({
                    "sourceId": str(r.get("sourceId") or r.get("indexId") or r.get("source") or ""),
                    "row": r.get("row"),
                    "title": str(r.get("title") or ""),
                    "text": str(r.get("text") or ""),
                })
            cur = str(data.get("nextCursor") or "")
            if not cur or not rs or cur in seen_cur:
                break
            seen_cur.add(cur)
    except ms.SERVICE_ERRORS:  # sem MainServer (ex.: testes offline), segue vazio sem quebrar
        return []
    with _sin_lock:
        if _sin_cache is None:
            _sin_cache = items
        return _sin_cache


def _parse_sinonimia_items(body: str, term: str, seen: set[str]) -> list[str]:
    """Extrai expressões curtas (1 a 4 palavras) de um bloco de Sinonímia já validado para `term`."""
    cleaned = _SIN_HEAD_RE.sub("", body).strip()
    cleaned = _SIN_INTRO_RE.sub("", cleaned).strip()
    out: list[str] = []
    local = set(seen)
    t_norm = norm(term)
    for raw in _SIN_SPLIT_RE.split(cleaned):
        cand = re.sub(r"\([^)]*\)", "", raw)
        cand = _ITEM_NUM_RE.sub("", cand.strip(" .,:;\"'“”«»*—–-"))
        cand = cand.replace('"', "").replace("“", "").replace("”", "").replace("«", "").replace("»", "")
        cand = re.sub(r"\s+", " ", cand).strip(" .,:;*—–-").lower()
        if not cand or len(cand) < 2 or len(cand) > 55 or cand.isdigit():
            continue
        words = cand.split()
        if len(words) > 4:
            continue
        k = norm(cand)
        if not k or k in local or is_inflection(term, cand) or f" {t_norm} " in f" {k} ":
            continue
        local.add(k)
        out.append(cand)
    return out


def _inline_def_equivalents(term: str, def_txt: str, seen: set[str]) -> list[str]:
    """Extrai equivalentes/siglas declarados logo na abertura da definição («Tenepes (tarefa energética pessoal) é…»,
    «O Curso Intermissivo (CI) é…»). Ignora etimologias com «+» e etiquetas de especialidade (-logia)."""
    head = def_txt[:180]
    for sep in (" é ", " constitui ", " consiste ", " designa ", " significa "):
        idx = head.lower().find(sep)
        if idx > 0:
            head = head[:idx]
            break
    out: list[str] = []
    t_norm = norm(term)
    for m in re.finditer(r"([A-Za-zÀ-ÿ0-9][\wÀ-ÿ\s-]{1,50}?)\s*\(([^()+]{2,55})\)", head):
        lhs, rhs = m.group(1).strip(), m.group(2).strip(" .,:;\"'“”«»*")
        if not lhs or not rhs:
            continue
        lhs_tail = " ".join(lhs.split()[-len(term.split()):])
        if norm(lhs_tail) != t_norm and not is_inflection(term, lhs_tail):
            continue
        if rhs.lower().endswith("logia") or "," in rhs or ";" in rhs:
            continue
        cand = re.sub(r"\s+", " ", rhs).strip().lower()
        if 1 <= len(cand.split()) <= 5 and norm(cand) not in seen and not is_inflection(term, cand):
            out.append(cand)
    return out


def canonical_sinonimia(term: str, sources: list[str], have: list[str] | tuple[str, ...] = ()) -> tuple[list[dict[str, Any]], list[str]]:
    """Extrai determinística e diretamente do corpus:
    1. Os equivalentes da seção **Sinonímia** de tratados/manuais (validando título do capítulo e parágrafo vizinho de
       Definição/Neologística para nunca misturar subentradas distintas do mesmo capítulo, como eventex vs curso intermissivo)
       e equivalentes entre parênteses na abertura da Definologia;
    2. Os trechos canônicos de Sinonímia e Parafatologia do verbete para enriquecer os `excerpts` do lexicógrafo IA."""
    from . import corpus_context as cc
    from .textutil import plain

    t_norm = norm(term)
    if not t_norm or len(t_norm) < 2:
        return [], []
    seen = {norm(x) for x in [term, *have] if x}
    targets = {t_norm, *(norm(x) for x in have if x and len(norm(x)) >= 4)}
    raw_cands: list[str] = []
    extra_texts: list[str] = []

    # 1. Verbete da Enciclopédia (Definologia + Parafatologia) e definição do glossário
    for getter in (
        lambda: __import__("app.semantic_query", fromlist=["homonymous_verbete"]).homonymous_verbete(term),
        lambda: __import__("app.thesaurus.service", fromlist=["definition"]).definition(term),
    ):
        try:
            obj = getter()
        except ms.SERVICE_ERRORS:
            obj = None
        if not isinstance(obj, dict):
            continue
        data = obj.get("data") if isinstance(obj.get("data"), dict) else {}
        def_raw = data.get("definicao") or obj.get("text") or obj.get("context") or ""
        def_txt = plain(str(def_raw)).strip()
        if def_txt:
            for eq in _inline_def_equivalents(term, def_txt, seen):
                seen.add(norm(eq))
                raw_cands.append(eq)
        para = plain(str(data.get("parafatologia") or "")).strip()
        if para and t_norm in norm(para):
            extra_texts.append(f"Parafatologia ({term}): {para[:420]}")

    # 2. Blocos explícitos de **Sinonímia** nos tratados e manuais
    tech_titles = {f"tecnica {p} {t}" for t in targets for p in ("de", "da", "do", "das", "dos")}
    logia_roots = {f"{t[:-2]}ologia" for t in targets if len(t) >= 6 and t.endswith("is")}
    for r in _sinonimia_rows():
        ptxt = plain(r["text"]).strip()
        if not _SIN_HEAD_RE.match(ptxt) or _SIN_TYPES_RE.search(ptxt[:180]):
            continue
        # Caso A: o próprio enunciado declara «sinônimos de X:» / «equivalente para X:»
        m_target = _SIN_TARGET_RE.search(ptxt[:200])
        if m_target:
            named = norm(m_target.group(1).strip(" *\"'“”«»"))
            if not any(named == t or named.endswith(f" {t}") for t in targets):
                continue
            matched = True
        else:
            # Caso B: título do capítulo corresponde ao conceito; valida parágrafo vizinho (Definição / Neologística)
            clean_title = _CHAPTER_NUM_RE.sub("", r["title"]).strip(" .")
            ct = norm(clean_title)
            if not (ct in targets or is_inflection(term, clean_title) or ct in tech_titles or ct in logia_roots):
                continue
            matched = ct in targets or is_inflection(term, clean_title) or ct in tech_titles
            src, row_num = r["sourceId"], r["row"]
            if src and row_num:
                try:
                    ctx = cc.context(src, row_num, n=1, revision=ms.corpus_fingerprint(),  # a busca de agora
                                     confirm_within=ms.FINGERPRINT_MAX_AGE)
                    pars = {int(p["paragraph"]): plain(str(p.get("text") or "")).strip() for p in (ctx.get("paragraphs") or [])}
                    rn = int(str(row_num).split(":")[0])
                    p_prev, p_next = pars.get(rn - 1, ""), pars.get(rn + 1, "")
                    if re.match(r"^Neolog[íi]stica\b", p_next, re.I):
                        n_next = f" {norm(p_next)} "
                        matched = any(f" {t} " in n_next for t in targets) or any(
                            is_inflection(term, w) for w in re.findall(r"[a-zà-ÿ-]+(?:\s+[a-zà-ÿ-]+)?", p_next.lower())
                        )
                    elif re.match(r"^Defini(?:[çc][ãa]o|ologia)\b", p_prev, re.I):
                        n_prev = f" {norm(p_prev[:160])} "
                        matched = any(f" {t} " in n_prev for t in targets)
                except ms.SERVICE_ERRORS:
                    pass
        if not matched:
            continue
        extra_texts.append(ptxt[:450])
        for item in _parse_sinonimia_items(ptxt, term, seen):
            seen.add(norm(item))
            raw_cands.append(item)

    if not raw_cands:
        return [], list(dict.fromkeys(extra_texts))[:4]
    cand_dicts = [{"form": f, "reason": "seção de sinonímia do corpus", "origin": "sinonimia"} for f in raw_cands
                  if f.count("(") == f.count(")")]
    counted = [
        c for c in _resolve_counted_forms(cand_dicts, sources, {t_norm})
        if c["docs"] >= 2 or len(c["form"].split()) <= 3
    ]
    counted.sort(key=lambda x: (-x["docs"], len(x["form"])))
    return counted[:SYN_MAX], list(dict.fromkeys(extra_texts))[:4]


def _canonical_definition(term: str) -> str:
    """Busca a Definologia canônica do verbete homônimo (Enciclopédia) ou a definição do glossário para ancorar
    sinônimos, família e triagem na Porteira."""
    from .textutil import plain

    try:
        from .semantic_query import homonymous_verbete
        vb = homonymous_verbete(term)
        if isinstance(vb, dict):
            d = (vb.get("data") or {}).get("definicao") or vb.get("text") or ""
            txt = plain(str(d)).strip()
            if txt:
                return txt[:600]
    except ms.SERVICE_ERRORS:
        pass
    try:
        from .thesaurus import service

        gl = service.definition(term)
        if gl and gl.get("context"):
            return plain(str(gl["context"])).strip()[:600]
    except ms.SERVICE_ERRORS:
        pass
    return ""


def _is_initialism(form: str, term: str) -> bool:
    """Detecta siglas curtas formadas pelas iniciais do termo («ci» ← «Curso Intermissivo», «ev» ← «Estado Vibracional»)."""
    from .thesaurus.text import is_stopword, normalize_for_match

    f = normalize_for_match(form)
    if not (2 <= len(f) <= 5) or " " in f or "-" in f:
        return False
    words = [normalize_for_match(w) for w in term.split() if normalize_for_match(w) and not is_stopword(normalize_for_match(w))]
    if len(words) >= 2:
        initials = "".join(w[0] for w in words)
        if f == initials:
            return True
    return len(f) <= 3 and not any(ch in "aeiou" for ch in f)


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
    except ms.SERVICE_ERRORS:  # sem o Thesaurus, só a IA
        log.warning("Thesaurus indisponível para o campo de %r", term, exc_info=True)
    locution = _is_locution(term, sources)
    keep = (lambda fs: compound.unit_only(term, fs)) if locution else (lambda fs: fs)
    groups = [("nucleo", keep(thesaurus_funnel_forms(term, sources, FUNNEL_KINDS)))]
    groups += [(k, keep(thesaurus_funnel_forms(term, sources, v, LAYER_FORMS))) for k, v in LAYER_KINDS.items()]
    seen = {norm(term)}
    forms: list[dict[str, Any]] = []
    for layer, fs in groups:
        for f in fs:
            if norm(f) not in seen:
                seen.add(norm(f))
                forms.append({"form": f, "layer": layer, "origin": kinds.get(norm(f), "thesaurus")})
    if len(term.split()) > 1 and not any(is_inflection(term, x["form"]) for x in forms):
        from .compound import locution_forms

        for f in locution_forms(term, sources):
            if norm(f) not in seen and is_inflection(term, f):
                seen.add(norm(f))
                forms.append({"form": f, "layer": "nucleo", "origin": "lexical"})
    if locution:  # a família da locução são expressões do corpus, sem IA: vem já na chamada rápida
        _locution_family(term, sources, seen, forms)
    got = counts([term, *(x["form"] for x in forms if x.get("origin") != "locucao")], sources)
    heads = _head_keys()
    for x in forms:
        x["docs"] = x["docs"] if x.get("origin") == "locucao" else got.get(x["form"], 0)
        if is_inflection(term, x["form"]):  # plural, gênero, grau: entram até na busca literal
            x["inflection"] = True
            x["layer"] = "nucleo"
        if x["layer"] == "familia" and norm(x["form"]) in heads:
            x["isHead"] = True
    shown = _accented(term, forms)
    for x in forms:
        f_str = str(x["form"])
        if x.get("origin") in ("alias", "expansion") and _is_initialism(f_str, term):
            shown[f_str] = f_str.upper()
    unit = {"locution": True} if locution else {}
    if not ai:  # a chamada rápida (o Thesaurus): a família pelo radical vem na chamada da IA, com o sentido conferido
        return {"term": term, "docs": got.get(term, 0), "forms": forms, "synonyms": [], "formDisplay": shown, **unit}
    from . import acepcao

    sense = (st or {}).get("sense", "")
    choose_sense = (st or {}).get("chooseSense", False)
    have_base = [term, *(x["form"] for x in forms)]
    canon_def = _canonical_definition(term)
    canon_syns, canon_texts = canonical_sinonimia(term, sources, have_base)
    for cs in canon_syns:
        if _is_initialism(str(cs["form"]), term):
            shown[str(cs["form"])] = str(cs["form"]).upper()
    raw_excerpts = corpus_excerpts(term, sources)
    lead_excerpts = [*( [canon_def] if canon_def else [] ), *canon_texts]
    excerpts = [*lead_excerpts, *raw_excerpts][:20]
    acep = None
    if choose_sense and not sense:
        acep = acepcao.propose(term, acepcao.sample(term, sources) or excerpts, st, cache)
        if acep:
            return {"term": term, "docs": got.get(term, 0), "forms": forms, "synonyms": [],
                    "formDisplay": shown, "acepcoes": acep, **unit, **({"definition": canon_def} if canon_def else {})}

    have_for_llm = [*have_base, *(c["form"] for c in canon_syns)]
    syn_err: list[str] = []
    sense_ref = sense or canon_def
    with ms.ContextPool(max_workers=4, thread_name_prefix="dr-field-") as ex:
        # a locução: a família (expressões com ela inteira) já veio acima, não o radical do núcleo; os sinônimos saem
        # também dos trechos vizinhos pela busca vetorial
        rad_f = ex.submit(lambda: {}) if locution else ex.submit(_radical, term, sources, seen, forms, sense_ref)
        syn_f = ex.submit(lambda: synonyms(term, sense, sources, have_for_llm, cache=cache, excerpts=excerpts, st=st,
                                           errors=syn_err,
                                           neighbours=_neighbour_texts(term, sense_ref, sources) if locution else None))
        sis_f = ex.submit(_sister_locutions, term, sources) if " " in term.strip() and not locution else None
        if not choose_sense and not sense:
            acep_f = ex.submit(lambda: acepcao.propose(term, acepcao.sample(term, sources) or excerpts, st, cache))
            acep = acep_f.result()
        rad, syn = rad_f.result(), syn_f.result()
        if sis_f is not None:
            for s in sis_f.result():
                sk = norm(s["form"])
                if sk not in seen:
                    seen.add(sk)
                    forms.append(s)
    canon_keys = {norm(c["form"]) for c in canon_syns}
    merged_syn = [*canon_syns, *(x for x in syn if norm(x["form"]) not in canon_keys)][:SYN_MAX + 4]
    if locution:
        have_forms = {norm(str(x["form"])) for x in forms}
        merged_syn = [x for x in merged_syn
                      if not compound.is_fragment(term, str(x["form"])) and norm(str(x["form"])) not in have_forms]
    merged_syn += _related(term, sources, {norm(str(x["form"])) for x in [*forms, *merged_syn]})
    out = {"term": term, "docs": got.get(term, 0), "forms": forms, "synonyms": merged_syn, "formDisplay": shown, **rad,
           **unit,
           **({"definition": canon_def} if canon_def else {}),
           **({"acepcoes": acep} if acep else {}),
           **({"aiError": "Sem sugestões da IA agora. Usando as formas disponíveis no corpus."} if syn_err and not canon_syns else {})}
    out["triage"] = _triage(term, out, sources, acep, [sense_ref] if sense_ref else excerpts)
    return out


RELATED_MAX = 12  # expressões relacionadas que a porteira mostra, desmarcadas


def _related(term: str, sources: list[str], have: set[str]) -> list[dict[str, Any]]:
    """As expressões relacionadas do Thesaurus que ocorrem nas obras: a porteira as mostra fora da busca."""
    from .thesaurus import service

    forms = [f for f in service.relacionadas(term) if norm(f) not in have]
    got = counts(forms, sources) if forms else {}
    rows = [{"form": f, "docs": got[f], "reason": "expressão relacionada", "origin": "relacionada"} for f in forms if got.get(f)]
    return sorted(rows, key=lambda x: -x["docs"])[:RELATED_MAX]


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
    except Exception:  # a triagem nunca derruba a porteira
        log.exception("Triagem da porteira falhou para %r", term)
        return None


NEIGHBOURS = 16  # trechos vizinhos pela busca vetorial que a IA lê para os sinônimos da locução
NEIGHBOURS_POOL = 150  # os mais próximos trazem quase sempre a própria locução: a busca vai mais fundo


def _is_locution(term: str, sources: list[str]) -> bool:
    """A frase de várias palavras que o corpus usa como unidade (compound.reading)."""
    if len(compound._content(term)) < 2:
        return False
    return bool(compound.reading(term, sources).get("locution"))


def _locution_family(term: str, sources: list[str], seen: set[str], forms: list[dict[str, Any]]) -> dict[str, Any]:
    """A família da locução (compound.locution_family) entra nas formas da porteira, na camada da Família."""
    for x in compound.locution_family(term, sources):
        k = norm(x["form"])
        if k not in seen:
            seen.add(k)
            forms.append({"form": x["form"], "layer": "familia", "origin": "locucao", "docs": x["docs"]})
    return {}


def _neighbour_texts(term: str, sense: str, sources: list[str]) -> list[str]:
    """Os trechos mais próximos da locução pela busca vetorial que não a trazem: onde o corpus diz o mesmo com
    outras palavras."""
    from .textutil import plain

    out: list[str] = []
    for row in semantic(term, sense, sources, n=NEIGHBOURS_POOL):
        txt = plain(str(row.get("text") or ""))
        if txt and not compound.contains_unit(term, txt):
            out.append(txt[:420])
        if len(out) >= NEIGHBOURS:
            break
    return out


def _sister_locutions(term: str, sources: list[str]) -> list[dict[str, Any]]:
    """Expressões irmãs estritas do corpus para conceitos compostos («escola dos credores», etc.)."""
    from . import compound

    try:
        got = compound.sister_phrases(term, sources)
    except ms.SERVICE_ERRORS:
        return []
    return [{"form": x["term"], "layer": "familia", "origin": "irma", "docs": x["docs"]}
            for x in got if x.get("kind") == "sister" and x.get("docs", 0) >= compound.SISTER_MIN][:6]


def _radical(term: str, sources: list[str], seen: set[str], forms: list[dict[str, Any]], sense: str = "") -> dict[str, Any]:
    """1.5.000: a família pelo radical (radical.py) entra nas formas da porteira, na camada «radical», depois das do
    Thesaurus (a forma que ele já trouxe fica com ele). Cada lema leva as flexões (`variants`, que vão à busca junto),
    o sentido conferido (`sense`) e o trecho da conferência. Devolve {"radical": {root, rootDisplay}} ou {}."""
    from . import radical

    try:
        rad = radical.options(term, sources, sense=sense) if sense else radical.options(term, sources)
    except ms.SERVICE_ERRORS:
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
    compact_seen = {re.sub(r"[\s-]+", "", s) for s in seen}
    for p in rad.get("phrases") or []:
        pk = norm(p["form"])
        pk_compact = re.sub(r"[\s-]+", "", pk)
        if pk not in seen and pk_compact not in compact_seen:
            seen.add(pk)
            compact_seen.add(pk_compact)
            forms.append({"form": p["term"], "layer": "familia", "origin": "locucao", "docs": p["docs"]})
    return {"radical": {"root": rad["root"], "rootDisplay": rad.get("rootDisplay") or rad["root"]}} if rad.get("root") else {}


def _accented(term: str, forms: list[dict[str, Any]]) -> dict[str, str]:
    """{forma do Thesaurus (sem acento): grafia com acento} das formas da porteira (1.4.219: «paracerebrologica» →
    «paracerebrológica», «paracerebros» → «paracérebros»): a do tesauro, a da flexão do termo ou a de um final comum."""
    from . import family

    try:
        known = family.known_words()
    except ms.SERVICE_ERRORS:  # sem o tesauro, as formas aparecem como vieram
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
