"""Funil de leitura: escolhe, entre muitos trechos do corpus, o que cada card da pesquisa lê.

1. A Decisions API (sem gerar texto, ~1 s por 100 trechos) dá a cada candidato uma nota de poder explicativo
   e o aspecto do conceito que ele aborda (com a probabilidade de cada aspecto: um trecho pode servir a mais
   de um).
2. Quase duplicatas saem (pensatas repetidas, o mesmo parágrafo em duas obras).
3. O dossiê recebe os melhores no geral, com um mínimo por obra e a numeração intercalada entre as obras;
   cada seção recebe os melhores do(s) seu(s) aspecto(s), mais alguns de definição como base.

Tudo é refinamento: sem a Decisions API, a ordem do BM25 decide e todas as seções recebem os primeiros.
"""
from __future__ import annotations

import logging
import re
from typing import Any

import numpy as np

from . import mainserver as ms
from .clusters import item_text, same_chapter
from .rerank import CONTRIB_LEVELS, LEVELS, PASSAGE_CHARS, passage_excerpt, input_term
from .textutil import NAMED_TECHNIQUE, name_mentions, norm, plain

log = logging.getLogger("deepresearch.funnel")

# aspecto → descrição (vai na pergunta de escolha)
ASPECTS: dict[str, str] = {
    "definicao": "o que é, natureza, definição",
    "caracteristicas": "traços, estrutura, funcionamento, critérios, condições, requisitos e veículos do holossoma",
    "taxologia": "tipos, modalidades, categorias, classificações, tipologias, escalas, níveis, graus ou fases",
    "contextos": "aplicação, prática, técnicas, procedimentos, exemplos, onde e como se manifesta",
    "relacoes": "ligação com outros conceitos (causa, efeito, parte, pré-requisito, decorrência)",
    "contrapontos": "oposições, desvios, bloqueios, patologias, profilaxia, terapêutica, erros, o que o conceito não é",
    "fenomenos": "parafatos, fenômenos, manifestações e efeitos percebidos",
    "atributos": "posturas, trafores, qualidades e atitudes da consciência",
}
ASPECT_MIN = 0.2  # probabilidade mínima para o trecho contar como daquele aspecto

# seção → aspectos que ela busca nos trechos
SECTION_ASPECTS: dict[str, tuple[str, ...]] = {
    "sinonimologia": ("definicao",),
    "especialidades": ("contextos", "relacoes"),
}
SECTION_BASE = 5  # trechos de definição que toda seção recebe, como base

Entry = dict[str, Any]  # {"source": rótulo da obra, "indexId": str, "item": item léxico (com relevance/aspects)}


@ms.decision_stage("busca.relevancia")
def rate_and_tag(input_text: str, question: str | list[str], texts: list[str], *, aspects: bool = True,
                 levels: list[dict[str, str]] | None = None, term: str = "") -> list[dict[str, Any]] | None:
    """Para cada trecho: {"relevance": 0–1 | None, "aspects": {aspecto: prob}}. None se a API falhar. `question`: a
    mesma para todos, ou uma por trecho (1.5.008: a do trecho que veio por um sinônimo diz a palavra dele).
    Trechos repetidos na chamada (mesma pergunta e mesmo trecho normalizado) são perguntados uma única vez."""
    if not texts:
        return []
    lv = levels or CONTRIB_LEVELS
    anchor = term or input_term(input_text)
    guide = "Qual aspecto do conceito este trecho aborda PRINCIPALMENTE? " + "; ".join(f"{k} = {v}" for k, v in ASPECTS.items()) + "."
    questions: list[dict[str, Any]] = []
    uniq_idx: dict[tuple[str, str], int] = {}
    map_idx: list[int] = []
    for i, t in enumerate(texts):
        ex = passage_excerpt(t, anchor)
        q = question[i] if isinstance(question, list) else question
        key = (q, norm(ex) or ex)
        u = uniq_idx.get(key)
        if u is None:
            u = len(uniq_idx)
            uniq_idx[key] = u
            questions.append({"type": "score", "name": f"s{u}", "levels": lv, "instructions": f"{q}\nTrecho: «{ex}»"})
            if aspects:
                questions.append({"type": "choice", "name": f"a{u}", "instructions": f"{guide}\nTrecho: «{ex}»",
                                  "choices": [{"value": k} for k in ASPECTS]})
        map_idx.append(u)
    try:
        answers = ms.decide(input_text, questions, timeout=ms.DECISIONS_FAST)  # no pico, a ordem BM25 decide
    except ms.SERVICE_ERRORS:
        log.warning("Funil: notas e aspectos indisponíveis; mantida a ordem original.", exc_info=True)
        return None
    by_name = {a.get("name"): a for a in answers if isinstance(a, dict)}
    top = len(lv) - 1
    uniq_out = []
    for u in range(len(uniq_idx)):
        s = by_name.get(f"s{u}") or {}
        a = by_name.get(f"a{u}") or {}
        score = s.get("score")
        uniq_out.append({
            "relevance": round(float(score) / top, 3) if isinstance(score, (int, float)) else None,
            "ratingStatus": ("avaliado" if isinstance(score, (int, float)) else
                             "recusado" if s.get("type") == "refusal" else "indisponivel"),
            "aspects": {p["value"]: round(float(p["probability"]), 3) for p in a.get("probabilities") or []
                        if p.get("value") in ASPECTS and isinstance(p.get("probability"), (int, float))},
        })
    return [dict(uniq_out[u], aspects=dict(uniq_out[u]["aspects"])) for u in map_idx]


def apply(items: list[dict[str, Any]], ratings: list[dict[str, Any]] | None) -> None:
    """Grava nota e aspectos nos itens (a nota só se veio)."""
    if ratings is None:
        for it in items:
            it.setdefault("ratingStatus", "indisponivel")
        return
    for it, rt in zip(items, ratings):
        if rt.get("ratingStatus"):
            it["ratingStatus"] = rt["ratingStatus"]
        if rt.get("relevance") is not None:
            it["relevance"] = rt["relevance"]
        if rt.get("aspects"):
            it["aspects"] = rt["aspects"]


def available_candidates(entries: list[Entry]) -> list[Entry]:
    """Quando há notas, a falha de um lote não concorre com trechos avaliados."""
    any_rated = any(score10(e) is not None for e in entries)
    blocked = {"recusado", "indisponivel"} if any_rated else {"recusado"}
    return [e for e in entries if e["item"].get("ratingStatus") not in blocked]


@ms.decision_stage("canonica.aspectos")
def tag_aspects(input_text: str, entries: list[Entry], term: str = "") -> None:
    """Classifica o aspecto principal apenas dos trechos que ainda não o têm (ex.: os aprovados para a Base Canônica,
    evitando cobrar a pergunta de aspecto sobre os candidatos reprovados no corte da Base de Entrada)."""
    pending = [e for e in entries if not e["item"].get("aspects") and item_text(e["item"]).strip()]
    if not pending:
        return
    anchor = term or input_term(input_text)
    guide = "Qual aspecto do conceito este trecho aborda PRINCIPALMENTE? " + "; ".join(f"{k} = {v}" for k, v in ASPECTS.items()) + "."
    questions: list[dict[str, Any]] = []
    uniq_idx: dict[str, int] = {}
    map_idx: list[int] = []
    for e in pending:
        ex = passage_excerpt(item_text(e["item"]), anchor)
        key = norm(ex)[:300] or ex
        u = uniq_idx.get(key)
        if u is None:
            u = len(uniq_idx)
            uniq_idx[key] = u
            questions.append({"type": "choice", "name": f"a{u}", "instructions": f"{guide}\nTrecho: «{ex}»",
                              "choices": [{"value": k} for k in ASPECTS]})
        map_idx.append(u)
    try:
        answers = ms.decide(input_text, questions, timeout=ms.DECISIONS_FAST)
    except ms.SERVICE_ERRORS:
        log.warning("Funil: aspectos da base canônica indisponíveis.", exc_info=True)
        return
    by_name = {a.get("name"): a for a in answers if isinstance(a, dict)}
    uniq_asp = [
        {p["value"]: round(float(p["probability"]), 3) for p in (by_name.get(f"a{u}") or {}).get("probabilities") or []
         if p.get("value") in ASPECTS and isinstance(p.get("probability"), (int, float))}
        for u in range(len(uniq_idx))
    ]
    for e, u in zip(pending, map_idx):
        if uniq_asp[u]:
            e["item"]["aspects"] = dict(uniq_asp[u])


_WORD = re.compile(r"\w+")

MENTION_FLOOR = 1.5  # nota contínua (0–10) abaixo da qual o trecho só menciona o termo: fica fora, qualquer que seja o corte
# vagas mínimas de cada aspecto na base, quando o teto aperta (se houver trechos dele): uma parte do teto, para que a
# ordem pela nota (que põe a definição na frente) não deixe sem material os cards dos outros aspectos
ASPECT_SHARE = 0.08  # 8 vagas por aspecto num teto de 100 (com os 7 aspectos, até ~metade da base)
ASPECT_QUOTA = 3  # mínimo de vagas por aspecto, em tetos pequenos
# mesma ideia com outra redação: as palavras de conteúdo só apontam os pares suspeitos (parafisiologia × parapatologia
# têm 0,76 em comum e dizem coisas diferentes; a mesma definição com hifenização diferente fica em 0,5); quem confirma
# é a Decisions API, numa chamada só
IDEA_JACCARD = 0.5  # parte das palavras de conteúdo (radicais) em comum para o par ser suspeito
IDEA_MIN_WORDS = 10  # trechos com menos palavras de conteúdo não entram nessa comparação (pouco texto, falso positivo)
IDEA_MAX_PAIRS = 40  # pares suspeitos levados à Decisions (os mais parecidos)
IDEA_SAME_MIN = 0.7  # probabilidade de «dizem o mesmo» para tirar o segundo
IDEA_Q = ("Os dois trechos dizem essencialmente a MESMA coisa sobre «{term}» — um repete o outro, mesmo com outra "
          "redação —, sem que o Trecho B traga informação nova relevante?")
_STOP = frozenset(
    "a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela pelos pelas para com sem sob sobre "
    "entre ate até e ou nem mas que se quem qual quais cujo cuja como quando onde porque pois ja já nao não sim mais "
    "menos muito muita muitos muitas pouco tambem também so só ser estar ter haver ha há foi era sao são esta está "
    "este esta isto esse essa isso aquele aquela aquilo seu sua seus suas meu minha nosso nossa lhe lhes ele ela eles "
    "elas voce você ao aos à às num numa pode podem deve devem todo toda todos todas outro outra outros outras".split())


def _shingles(text: str) -> set[str]:
    words = _WORD.findall(norm(plain(text)))
    return {" ".join(words[i:i + 3]) for i in range(max(1, len(words) - 2))}


def _idea_words(text: str, skip: frozenset[str]) -> set[str]:
    """Palavras de conteúdo do trecho, reduzidas ao radical (5 letras), com a hifenização de fim de linha desfeita
    («multiexis- tencial»): a mesma ideia reescrita repete boa parte delas."""
    t = re.sub(r"(\w)- (\w)", r"\1\2", norm(plain(text)))
    return {w[:5] for w in _WORD.findall(t) if len(w) > 2 and w not in _STOP and w not in skip}


def _term_words(term: str) -> frozenset[str]:
    """Radicais das palavras do termo: todos os trechos as têm, não contam na semelhança de ideias."""
    return frozenset(w[:5] for w in _WORD.findall(norm(term)))


def idea_pairs(entries: list[Entry], term: str) -> list[tuple[Entry, Entry]]:
    """Pares suspeitos de dizer o mesmo com outra redação: mesmo aspecto e boa parte das palavras de conteúdo (sem as
    do termo) em comum. Os mais parecidos primeiro, até IDEA_MAX_PAIRS; o primeiro de cada par vem antes na ordem."""
    skip = _term_words(term)
    words = [(e, _idea_words(item_text(e["item"]), skip)) for e in entries]
    words = [(e, w) for e, w in words if len(w) >= IDEA_MIN_WORDS]
    found = []
    for i, (a, wa) in enumerate(words):
        for b, wb in words[i + 1:]:
            if main_aspect(a) == main_aspect(b):
                j = len(wa & wb) / len(wa | wb)
                if j >= IDEA_JACCARD:
                    found.append((j, a, b))
    found.sort(key=lambda x: -x[0])
    return [(a, b) for _, a, b in found[:IDEA_MAX_PAIRS]]


@ms.decision_stage("canonica.repeticao")
def same_idea(input_text: str, term: str, pairs: list[tuple[Entry, Entry]]) -> set[frozenset[int]]:
    """Os pares (por id) que a Decisions API confirma dizerem o mesmo. Fora do ar: nenhum (fica só a remoção de
    quase duplicatas do texto)."""
    if not pairs:
        return set()
    questions = [{"type": "predicate", "name": f"i{n}",
                  "instructions": f"{IDEA_Q.format(term=term)}\nTrecho A: «{passage_excerpt(item_text(a['item']), term)}»\n"
                                  f"Trecho B: «{passage_excerpt(item_text(b['item']), term)}»"}
                 for n, (a, b) in enumerate(pairs)]
    try:
        answers = {x.get("name"): x for x in ms.decide(input_text, questions, timeout=ms.DECISIONS_FAST) if isinstance(x, dict)}
    except ms.SERVICE_ERRORS:
        log.warning("Funil: conferência de mesma ideia indisponível; ficam só os repetidos de texto.", exc_info=True)
        return set()
    same = set()
    for n, (a, b) in enumerate(pairs):
        p = (answers.get(f"i{n}") or {}).get("probability")
        if isinstance(p, (int, float)) and p >= IDEA_SAME_MIN:
            same.add(frozenset((id(a), id(b))))
    return same


def dedupe(entries: list[Entry], threshold: float = 0.8, twins: dict[int, Entry] | None = None,
           same: set[frozenset[int]] | None = None) -> list[Entry]:
    """Tira quase duplicatas (mantém a primeira, que deve vir na ordem de preferência). `twins` recebe, para cada
    tirada (por id), a que ficou no lugar dela. `same`: pares (por id) que dizem o mesmo com outra redação
    (same_idea); deles, também sai o segundo."""
    kept: list[tuple[Entry, set[str]]] = []
    for e in entries:
        sh = _shingles(item_text(e["item"]))
        twin = next((k for k, s2 in kept if len(sh & s2) / max(1, min(len(sh), len(s2))) >= threshold
                     or (same and frozenset((id(e), id(k))) in same)), None)
        if twin is not None:
            if twins is not None:
                twins[id(e)] = twin
            continue
        kept.append((e, sh))
    return [e for e, _ in kept]


def _rel(e: Entry) -> float:
    r = e["item"].get("relevance")
    return float(r) if isinstance(r, (int, float)) else 0.0


def _order(entries: list[Entry]) -> list[Entry]:
    """Melhor primeiro: nota da IA e, no empate (ou sem nota), a posição na busca."""
    return sorted(entries, key=lambda e: (-_rel(e), e["item"].get("rank") or 0))


def interleave(entries: list[Entry]) -> list[Entry]:
    """Alterna as obras (1ª de cada, depois a 2ª de cada…), mantendo a ordem dentro de cada uma."""
    groups: dict[str, list[Entry]] = {}
    for e in entries:
        groups.setdefault(e["indexId"] or e["source"], []).append(e)
    out: list[Entry] = []
    lists = list(groups.values())
    for i in range(max((len(g) for g in lists), default=0)):
        out += [g[i] for g in lists if i < len(g)]
    return out


HEAD_FACTOR = 3  # folga para os repetidos que saem


def _head(ordered: list[Entry], k: int, min_per_source: int = 3) -> list[Entry]:
    """Os candidatos que podem entrar numa escolha de `k` (os k×3 melhores e os primeiros de cada obra), na ordem.
    A remoção de repetidos compara pares: sobre milhares de candidatos (todas as obras) levava dezenas de segundos."""
    keep = {id(e) for e in ordered[:k * HEAD_FACTOR]}
    count: dict[str, int] = {}
    for e in ordered:
        g = e["indexId"] or e["source"]
        if count.get(g, 0) < min_per_source * HEAD_FACTOR:
            keep.add(id(e))
        count[g] = count.get(g, 0) + 1
    return [e for e in ordered if id(e) in keep]


MMR_LAMBDA = 0.5  # quanto a semelhança de ideias com os já escolhidos desconta da nota (0–1)
MMR_VEC_FLOOR = 0.60  # piso de anisotropia do corpus homogêneo: abaixo disso não há penalidade vetorial


def _entry_vectors(entries: list[Entry]) -> dict[int, np.ndarray]:
    """Vetores pré-computados via `/api/semantic/vectors` (custo zero); vazio se indisponível."""
    refs: list[tuple[int, tuple[str, int]]] = []
    for e in entries:
        idx = str(e.get("indexId") or "").strip()
        row = (e.get("item") or {}).get("row")
        if idx and isinstance(row, int):
            refs.append((id(e), (idx, row)))
    if not refs:
        return {}
    try:
        got = ms.vectors([r for _, r in refs], row_base="lexical")
    except ms.SERVICE_ERRORS:  # sem os vetores, o MMR fica só léxico
        log.warning("Funil: vetores indisponíveis; diversidade só pelo texto.", exc_info=True)
        return {}
    out: dict[int, np.ndarray] = {}
    if not isinstance(got, dict):
        return out
    for eid, (src, row) in refs:
        vec = got.get((src.lower(), row))
        if vec is None:
            continue
        norm_v = float(np.linalg.norm(vec))
        if norm_v > 0:
            out[eid] = vec / norm_v
    return out


def _mmr(cands: list[Entry], k: int, seed: list[Entry] | tuple[Entry, ...] = (), term: str = "",
         lam: float = MMR_LAMBDA) -> list[Entry]:
    """Até `k` de `cands` (já na ordem de preferência), um a um: combina radicais das palavras de conteúdo com
    vetores pré-computados do MainServer (quando disponíveis, acima do piso de anisotropia), favorecendo trechos
    que acrescentam ideias novas sobre paráfrases de trechos já selecionados. Abaixo de `k`, nada é descartado."""
    if k <= 0 or not cands:
        return []
    if len(cands) <= k or lam <= 0 or not any(isinstance(e["item"].get("relevance"), (int, float)) for e in cands):
        return list(cands[:k])
    skip = _term_words(term)
    words: dict[int, set[str]] = {}
    all_entries = list(seed) + list(cands)
    for e in all_entries:
        w = _idea_words(item_text(e["item"]), skip)
        words[id(e)] = w if len(w) >= IDEA_MIN_WORDS else set()  # pouco texto: sem comparação (falso positivo)
    vecs = _entry_vectors(all_entries)

    def sim(a: Entry, b: Entry) -> float:
        wa, wb = words[id(a)], words[id(b)]
        lex_s = len(wa & wb) / len(wa | wb) if wa and wb else 0.0
        va, vb = vecs.get(id(a)), vecs.get(id(b))
        if va is not None and vb is not None:
            cos = float(np.dot(va, vb))
            sem_s = max(0.0, (cos - MMR_VEC_FLOOR) / (1.0 - MMR_VEC_FLOOR))
            return max(lex_s, sem_s)
        return lex_s

    near = [max((sim(e, s) for s in seed), default=0.0) for e in cands]
    left = list(range(len(cands)))
    out: list[Entry] = []
    while left and len(out) < k:
        best = max(left, key=lambda i: _rel(cands[i]) - lam * near[i])  # no empate, o primeiro na ordem
        left.remove(best)
        out.append(cands[best])
        for i in left:
            near[i] = max(near[i], sim(cands[i], cands[best]))
    return out


def pick_top(entries: list[Entry], k: int, min_per_source: int = 3, term: str = "",
             seed: list[Entry] | None = None, lam: float = MMR_LAMBDA) -> list[Entry]:
    """Os `k` melhores, com pelo menos `min_per_source` de cada obra (quando ela os tem), intercalados. Depois do
    mínimo por obra, a escolha favorece o trecho original (_mmr; `seed`: os já escolhidos fora daqui)."""
    ordered = _order(dedupe(_head(_order(entries), k, min_per_source)))
    groups: dict[str, list[Entry]] = {}
    for e in ordered:
        groups.setdefault(e["indexId"] or e["source"], []).append(e)
    chosen: list[Entry] = []
    seen: set[int] = set()
    for g in groups.values():
        for e in g[:min_per_source]:
            if len(chosen) < k:
                chosen.append(e)
                seen.add(id(e))
    chosen += _mmr([e for e in ordered if id(e) not in seen], k - len(chosen), list(seed or []) + chosen, term, lam)
    return interleave(_order(chosen))


def aspect_quota(k: int) -> int:
    """Vagas reservadas a cada aspecto numa escolha de `k`: ASPECT_SHARE do teto, com mínimo de ASPECT_QUOTA."""
    return max(ASPECT_QUOTA, round(ASPECT_SHARE * k))


def pick_balanced(entries: list[Entry], k: int, term: str = "", seed: list[Entry] | None = None,
                  lam: float = MMR_LAMBDA) -> list[Entry]:
    """Como pick_top, mas, quando o teto aperta, cada aspecto tem antes as suas vagas (aspect_quota: os seus melhores,
    se os houver): a ordem pela nota sozinha encheria a base com os trechos de definição e deixaria sem material os cards
    de contextos, fenômenos, contrastes e atributos. Nas vagas e no resto, o trecho original vence a paráfrase (_mmr;
    `seed`: os que já estão na base, como o verbete)."""
    if len(entries) <= k:
        return pick_top(entries, k, term=term, seed=seed, lam=lam)
    ordered = _order(entries)
    reserved: list[Entry] = []
    quota = aspect_quota(k)
    for a in ASPECTS:
        reserved += _mmr([e for e in ordered if main_aspect(e) == a], quota, list(seed or []) + reserved, term, lam)
    reserved = _order(reserved)[:k]
    taken = {id(e) for e in reserved}
    rest = pick_top([e for e in entries if id(e) not in taken], k - len(reserved), term=term,
                    seed=list(seed or []) + reserved, lam=lam)
    return interleave(_order(reserved + rest))


def pick_for_section(entries: list[Entry], key: str, k: int) -> list[Entry]:
    """Trechos de uma seção: os do(s) seu(s) aspecto(s) (nota do aspecto e poder explicativo), mais alguns de
    definição como base. Sem aspectos (API indisponível), os melhores no geral."""
    wanted = SECTION_ASPECTS.get(key)
    ordered = _order(dedupe(_order(entries)))
    if not wanted or not any(e["item"].get("aspects") for e in ordered):
        return interleave(ordered[:k])

    def fit(e: Entry) -> float:
        return max((e["item"].get("aspects") or {}).get(a, 0.0) for a in wanted)

    on_topic = sorted((e for e in ordered if fit(e) >= ASPECT_MIN), key=lambda e: -(0.6 * fit(e) + 0.4 * _rel(e)))
    base = [e for e in ordered if (e["item"].get("aspects") or {}).get("definicao", 0.0) >= ASPECT_MIN][:SECTION_BASE]
    chosen: list[Entry] = []
    seen: set[int] = set()
    for e in on_topic[:max(0, k - SECTION_BASE)] + base + on_topic[max(0, k - SECTION_BASE):] + ordered:
        if len(chosen) >= k:
            break
        if id(e) not in seen:
            chosen.append(e)
            seen.add(id(e))
    return chosen


def level(e: Entry) -> int | None:
    """Nota da IA na escala 1–5 (arredondada), ou None sem nota."""
    r = e["item"].get("relevance")
    return round(float(r) * (len(LEVELS) - 1)) + 1 if isinstance(r, (int, float)) else None


FORMULA_MAX = 10     # fórmulas «Termo: …» com vaga reservada na base
FORMULA_CHARS = 300  # acima disso é parágrafo, não fórmula
NAMED_TECHNIQUE_MAX = 6
_STAGE_ORDINALS = ("primeir[ao]", "segund[ao]", "terceir[ao]", "quart[ao]", "quint[ao]")


def is_formula(text: str, term: str) -> bool:
    """«Termo: predicado» (ex.: «Tenepes: seguro evolutivo.»): a definição curta do Léxico de Ortopensatas, com o
    termo pesquisado como sujeito. A escala da nota pune a brevidade, e a fórmula ficava abaixo do corte."""
    t = re.sub(r"\s+", " ", plain(text)).strip()
    key = norm(term)
    if not key or len(t) > FORMULA_CHARS:
        return False
    for s in (t, t.split(". ", 1)[1] if ". " in t else ""):  # com ou sem o cabeçalho «Tenepes.»
        head, sep, _ = s.partition(":")
        if sep and norm(head) in (key, key + "s"):
            return True
    return False


def score10(e: Entry) -> float | None:
    """Nota contínua da IA de 0 a 10 (o valor esperado da escala de 5 níveis), ou None sem nota."""
    r = e["item"].get("relevance")
    return float(r) * 10 if isinstance(r, (int, float)) else None


def unscored_techniques(entries: list[Entry], term: str) -> list[Entry]:
    """Reserva para nomes documentados no trecho de entrada cuja nota não chegou."""
    found: list[Entry] = []
    seen: set[str] = set()
    for entry in _order([e for e in entries if e["item"].get("ratingStatus") == "indisponivel"
                         and score10(e) is None]):
        names = {norm(name) for name in NAMED_TECHNIQUE.findall(entry["item"].get("text") or "")
                 if name_mentions(name, term)}
        if names - seen:
            found.append(entry)
            seen.update(names)
            if len(found) == NAMED_TECHNIQUE_MAX:
                break
    return found


def join_technique_steps(chosen: list[Entry], entries: list[Entry], term: str, cut: float) -> None:
    """Reúne etapas consecutivas que a própria obra numera após apresentar a técnica."""
    def key(entry: Entry) -> tuple[str, int | None]:
        return entry.get("indexId") or entry["source"], entry["item"].get("row")

    positions = {key(e): e for e in entries if isinstance(e["item"].get("row"), int)}
    joined: set[tuple[str, int]] = set()
    for entry in chosen:
        item = entry["item"]
        source, row = key(entry)
        if not isinstance(row, int):
            continue
        candidates = [(pos, positions[(source, pos)]["item"]) for pos in item.get("contextRows") or [row]
                      if (source, pos) in positions]
        anchor = next(((pos, candidate.get("text") or "") for pos, candidate in candidates
                       if same_chapter(item, candidate)
                       and any(name_mentions(name, term)
                               for name in NAMED_TECHNIQUE.findall(candidate.get("text") or ""))), None)
        if not anchor:
            continue
        start, raw = anchor
        if (source, start) in joined:
            continue
        parts = [raw]
        for n, ordinal in enumerate(_STAGE_ORDINALS, 1):
            neighbor = positions.get((source, start + n))
            if not neighbor:
                break
            nxt = neighbor["item"]
            score = score10(neighbor)
            paragraph = nxt.get("text") or ""
            if (not same_chapter(item, nxt) or nxt.get("ratingStatus") == "recusado"
                    or (score is not None and score < cut) or NAMED_TECHNIQUE.search(paragraph)):
                break
            opening = norm(paragraph[:420])
            labels = re.findall(rf"\b{ordinal}\s+((?:[\w-]+\s*){{1,{max(1, len(term.split()))}}})", opening)
            if not (re.search(rf"\b(?:etapa|fase|passo)\s+{n}\b", opening)
                    or any(norm(label) in ("etapa", "fase", "passo") or name_mentions(label, term) for label in labels)):
                break
            parts.append(paragraph)
        if len(parts) < 3:
            continue
        budget = (PASSAGE_CHARS - 2 * (len(parts) - 1)) // len(parts)
        clipped = [p if len(p) <= budget else p[:budget - 4].rsplit(" ", 1)[0] + " […]" for p in parts]
        entry["item"] = {**item, "contextRows": list(range(start, start + len(parts))),
                         "contextText": "\n\n".join(clipped)}
        joined.add((source, start))


def build_canon(entries: list[Entry], k: int, cut: float = 3, pinned: list[Entry] | None = None,
                term: str = "", fate: dict[int, tuple[str, Entry | None]] | None = None,
                same: set[frozenset[int]] | None = None,
                layer_caps: dict[str, int] | None = None,
                lam: float = MMR_LAMBDA) -> tuple[list[Entry], dict[str, int]]:
    """Base canônica: os trechos fixos (verbete, definições literais do glossário), as fórmulas «Termo: …» do
    termo (até FORMULA_MAX, com qualquer nota) e, depois deles, os melhores candidatos com nota contínua de pelo
    menos `cut` (0–10), sem quase duplicatas, até `k` no total e com um mínimo por obra. Abaixo do corte o
    trecho sai mesmo que a base fique menor: menos e bons, em vez de completar com ruído. Sem nota (Decisions API
    fora), o trecho fica, na ordem da busca. `fate` recebe o destino de cada candidato (por id): «base»,
    «abaixo» (nota abaixo do corte), «repetido» (com o trecho que ficou no lugar) ou «fora» (cabia na nota, mas
    não na base). `same`: pares que dizem o mesmo com outra redação (same_idea), tirados como repetidos.
    `layer_caps`: vagas máximas de cada camada do léxico além do núcleo (item["layer"]); a sobra fica «fora».
    `lam`: quanto a semelhança com os já escolhidos desconta da nota (_mmr; 0 = só a nota)."""
    pinned = list(pinned or [])
    usable = available_candidates(entries)
    is_form = {id(e) for e in usable if term and is_formula(e["item"].get("text") or "", term)}
    forms = _order([e for e in usable if id(e) in is_form])
    rated = [e for e in entries if level(e) is not None]
    floor = max(cut, MENTION_FLOOR)  # quem só menciona o termo fica fora mesmo com corte baixo
    below = [e for e in rated if (score10(e) or 0) < floor and id(e) not in is_form]
    low = {id(e) for e in below}
    keep = [e for e in usable if id(e) not in low and id(e) not in is_form]
    for name, cap in (layer_caps or {}).items():  # as melhores de cada camada, até a sua parte do teto
        over = {id(e) for e in _order([e for e in keep if e["item"].get("layer") == name])[cap:]}
        keep = [e for e in keep if id(e) not in over]
    head = _head(_order(keep), k)
    twins: dict[int, Entry] = {}
    named = unscored_techniques(entries, term) if term else []
    named_ids = {id(e) for e in named}
    regular = {id(e) for e in forms + head}
    candidates = pinned + forms + head + [e for e in named if id(e) not in regular]
    pool = dedupe(candidates, twins=twins, same=same)
    fixed = [e for e in pool if any(e is p for p in pinned)]
    form = [e for e in pool if id(e) in is_form and not any(e is p for p in pinned)][:FORMULA_MAX]
    # as fórmulas além da reserva disputam a vaga como os demais (com a nota mínima)
    form = form[:max(0, k - len(fixed))]
    taken = {id(e) for e in fixed + form}
    reserve = [e for e in pool if id(e) in named_ids and id(e) not in taken][:max(0, k - len(taken))]
    taken.update(map(id, reserve))
    rest = [e for e in pool if id(e) not in taken and (id(e) not in is_form or (score10(e) if score10(e) is not None else cut) >= cut)]
    seed = fixed + form + reserve
    chosen = seed + pick_balanced(rest, max(0, k - len(seed)), term, seed, lam)
    if fate is not None:
        inside = {id(e) for e in chosen}
        for e in entries:
            fate[id(e)] = (("base", None) if id(e) in inside else ("abaixo", None) if id(e) in low
                           else ("repetido", twins[id(e)]) if id(e) in twins else ("fora", None))
    return chosen, {"candidates": len(entries), "rated": len(rated), "belowMin": len(below),
                    "duplicates": len(candidates) - len(pool), "canon": len(chosen),
                    "pinned": len(fixed), "formulas": len(form)}


QUESTION_Q = "Quanto este trecho ajuda a responder à pergunta «{q}», com o que ele mesmo diz?"
QUESTION_CUT = 5.0  # nota (0–10) mínima para o trecho contar como resposta à pergunta
QUESTION_MAX = 8  # trechos apontados a cada pergunta (os de maior nota)


@ms.decision_stage("relacao.perguntas")
def question_map(input_text: str, questions: list[str], entries: list[Entry], ids: list[str],
                 cut: float = QUESTION_CUT, k: int = QUESTION_MAX, *,
                 eligible: dict[int, set[str]] | None = None) -> list[dict[str, Any]] | None:
    """Para cada pergunta da pesquisa (do Orquestrador), os trechos da base que a respondem: envia todas as perguntas
    em lote único (deduplicando excertos repetidos) à Decisions API, sem abrir pools paralelos extras por pergunta.
    Ficam os `k` de maior nota com pelo menos `cut`, mais as notas de todos ({"pergunta", "ids", "scores": {id: nota}}).
    None se a API falhar."""
    if not questions:
        return []
    if not entries:
        return [{"pergunta": q, "ids": [], "scores": {}} for q in questions]
    anchor = input_term(input_text)
    excerpts = [passage_excerpt(item_text(e["item"]), anchor) for e in entries]
    norm_keys = [norm(ex)[:300] or ex for ex in excerpts]
    batch: list[dict[str, Any]] = []
    uniq_name: dict[tuple[int, str], str] = {}
    ref_name: dict[tuple[int, int], str] = {}
    for qi, q in enumerate(questions):
        ask = QUESTION_Q.format(q=q)
        allowed = (eligible or {}).get(qi)
        for ei, ex in enumerate(excerpts):
            if allowed is not None and ids[ei] not in allowed:
                continue
            uk = (qi, norm_keys[ei])
            qname = uniq_name.get(uk)
            if qname is None:
                qname = f"q{qi}|{ei}"
                uniq_name[uk] = qname
                batch.append({"type": "score", "name": qname, "levels": LEVELS, "instructions": f"{ask}\nTrecho: «{ex}»"})
            ref_name[(qi, ei)] = qname
    try:
        answers = ms.decide(input_text, batch, timeout=ms.DECISIONS_FAST)
    except ms.SERVICE_ERRORS:
        log.warning("Mapa de perguntas indisponível.", exc_info=True)
        return None
    by_name = {a.get("name"): a for a in answers if isinstance(a, dict)}
    top_level = len(LEVELS) - 1
    scores_by_q: list[list[tuple[int, float]]] = [[] for _ in questions]
    any_score = False
    for (qi, ei), name in ref_name.items():
        a = by_name.get(name) or {}
        sc = a.get("score")
        if isinstance(sc, (int, float)):
            any_score = True
            scores_by_q[qi].append((ei, round((float(sc) / top_level) * 10, 1)))
    if not any_score:
        return None
    out = []
    for qi, q in enumerate(questions):
        sc = scores_by_q[qi]
        top = sorted((x for x in sc if x[1] >= cut), key=lambda x: -x[1])[:k]
        out.append({"pergunta": q, "ids": [ids[i] for i, _ in top], "scores": {ids[i]: v for i, v in sc}})
    return out


def questions_text(qmap: list[dict[str, Any]]) -> str:
    """O bloco que o card lê: cada pergunta com os números [T#] dos trechos que a respondem (ou a falta deles)."""
    if not qmap:
        return ""
    lines = [f"{n}. {x['pergunta']} — " + (", ".join(f"[{i}]" for i in x["ids"]) if x["ids"]
                                            else "nenhum trecho da base responde a esta pergunta")
             for n, x in enumerate(qmap, start=1)]
    return ("PERGUNTAS DA PESQUISA E OS TRECHOS QUE AS RESPONDEM (escolhidos pela IA, do mais ao menos pertinente):\n"
            + "\n".join(lines))


def mark_questions(public: dict[str, Any], qmap: list[dict[str, Any]]) -> None:
    """Aba Canônica: cada pergunta vira um leitor da base (como as bases temáticas): `questions` na base e, em cada trecho,
    as perguntas que ele responde (`blocks`: p1, p2…) com a nota de cada uma (`blockScores`)."""
    if not qmap:
        return
    public["questions"] = [{"key": f"p{n}", "text": x["pergunta"], "n": len(x["ids"])}
                           for n, x in enumerate(qmap, start=1)]
    for i, it in enumerate(public["items"]):
        keys = [f"p{n}" for n, x in enumerate(qmap, start=1) if it["id"] in x["ids"]]
        scores = {f"p{n}": x["scores"][it["id"]] for n, x in enumerate(qmap, start=1) if it["id"] in x["scores"]}
        if keys or scores:
            public["items"][i] = {**it, "blocks": [*(it.get("blocks") or []), *keys],
                                  "blockScores": {**(it.get("blockScores") or {}), **scores}}


def main_aspect(e: Entry) -> str:
    """O aspecto mais provável do trecho ("" sem aspectos)."""
    asp = e["item"].get("aspects") or {}
    return max(asp, key=asp.get) if asp else ""
