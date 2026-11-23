"""Cards como receitas e arranjos (ADR 0004, fase 5).

Card: os blocos que reúne (na ordem), o título e se tem síntese própria — a síntese lê só os itens dos blocos do card e
só cita [T#] que eles citam. Arranjo: uma lista de cards (uma aba, o Caderno, o MEGACONS). A tela lê a declaração
por `GET /api/arranjos` e monta cada card com o componente genérico a partir de `result.blocos`.

Desde a 1.6.000 (ADR 0005), o arranjo `compreensao_blocos` é a aba Compreensão; o MEGACONS fica só declarado (as
seções dele são vitrines e busca, não blocos). O custo da síntese fica à parte, em `result.sinteses[conceito][card]`.
"""
from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from . import bloco, schema
from . import mainserver as ms
from .catalogo import POR_ID
from .citations import verify
from .config import usage_cost

if TYPE_CHECKING:
    from .research import ResearchRun

log = logging.getLogger("deepresearch.arranjos")

VERSAO = "2026-11-22.1"


@dataclass(frozen=True)
class CardReceita:
    id: str
    titulo: str
    blocos: tuple[str, ...]
    sintese: bool = False
    extras: tuple[str, ...] = ()  # o que a tela junta ao card fora dos blocos («areas_externas»: as áreas do E1)


@dataclass(frozen=True)
class Arranjo:
    id: str
    titulo: str
    cards: tuple[str, ...]
    tipo: str = "aba"  # aba, caderno, megacons


CARDS: tuple[CardReceita, ...] = (
    CardReceita("sintese", "Síntese", ("definologia", "caracterologia", "relacoes"), sintese=True),
    CardReceita("tipos_limites", "Tipos e limites", ("taxologia", "desambiguacao", "antonimologia")),
    CardReceita("funcionamento", "Como funciona", ("criteriologia", "efeitologia")),
    CardReceita("manifestacao", "Manifestação", ("holossomatologia", "parafatologia")),
    CardReceita("consciencia", "A consciência", ("atributologia",)),
    CardReceita("pratica", "Prática", ("tecnicas_conscienciologia", "paratecnologia", "exemplologia", "autopesquisa")),
    CardReceita("valores", "Valores", ("terapeuticologia", "cosmoeticologia", "interassistenciologia")),
    CardReceita("campos_blocos", "Campos", ("campos",), extras=("areas_externas",)),
    # fase 6d: língua e apoio (o texto dos cards de hoje)
    CardReceita("etimologia_blocos", "Etimologia", ("etimologia", "etimologia_cons")),
    CardReceita("sinonimos_blocos", "Sinônimos", ("sinonimia", "sinonimologia")),
    CardReceita("terminologia_blocos", "Terminologia", ("definicao_lexicografica", "traducao", "cognatos")),
    CardReceita("remissiologia", "Remissiologia", ("verbetes_afins", "pensatas_afins")),
)
# os cards que leem só o que a pesquisa já tem (nenhum lote, nenhum plano)
SEM_PRODUCAO = frozenset({"etimologia_blocos", "sinonimos_blocos", "terminologia_blocos", "remissiologia"})
POR_CARD: dict[str, CardReceita] = {c.id: c for c in CARDS}
_TODOS = tuple(c.id for c in CARDS)

ARRANJOS: tuple[Arranjo, ...] = (
    Arranjo("compreensao_blocos", "Compreensão", _TODOS),
    Arranjo("caderno_blocos", "Caderno: os blocos", _TODOS, tipo="caderno"),
    # o MEGACONS de hoje (CadernoView/megacons.py): vitrines e busca; só declarado nesta fase
    Arranjo("megacons", "MEGACONS", ("vitrine_verbetes", "vitrine_pensatas", "busca_lexica"), tipo="megacons"),
)
POR_ARRANJO: dict[str, Arranjo] = {a.id: a for a in ARRANJOS}


def declaracao() -> dict[str, Any]:
    """O que a tela lê: os cards, os arranjos e o nome de cada bloco."""
    return {"versao": VERSAO, "cards": [asdict(c) for c in CARDS], "arranjos": [asdict(a) for a in ARRANJOS],
            "blocos": {b: ({"nome": POR_ID[b].nome, "responde": POR_ID[b].responde} if b in POR_ID
                           else {"nome": bloco.EXTRA[b][0], "responde": "", "tipo": bloco.EXTRA[b][1]})
                       for c in CARDS for b in c.blocos}}


# -- a síntese do card ---------------------------------------------------------------------------------------------
SINTESE_MODEL = "gpt-6-luna"
SINTESE_SYSTEM = """Você escreve a síntese de um card sobre o CONCEITO «{termo}» da Conscienciologia. A síntese lê só
os itens dos blocos abaixo (cada um já com as citações [T#] do corpus) e os junta num texto corrido.

Regras:
- Um parágrafo (até {max} palavras), em português, começando pelo que o conceito é.
- Uma afirmação verificável por frase.
- Só diga o que os itens dizem; cada frase termina com as citações [T#] dos itens em que se apoia. Não use [T#] que
  não esteja nos itens.
- Sem título, sem lista, sem repetir o nome dos blocos."""
SINTESE_MAX_PALAVRAS = 160


def _itens_do_card(blocos: dict[str, Any], card: CardReceita) -> list[tuple[str, dict[str, Any]]]:
    return [(b, it) for b in card.blocos for it in (blocos.get(b) or {}).get("itens") or []]


def citacoes_do_card(blocos: dict[str, Any], card: CardReceita) -> set[str]:
    """Os [T#] que a síntese pode citar: os dos itens e as sínteses dos blocos do card."""
    out = {t for _, it in _itens_do_card(blocos, card) for t in it.get("citacoes") or []}
    for b in card.blocos:
        out |= set(bloco._CITE.findall(str((blocos.get(b) or {}).get("sintese") or "")))
    return out


def sintese(term: str, blocos: dict[str, Any], card: CardReceita, st: dict[str, Any], *,
            texts: dict[str, str] | None = None) -> dict[str, Any] | None:
    """A síntese de um card (None se os blocos dele não têm item). Só cita [T#] dos itens do card."""
    from .steps import _cache_mode

    if texts is not None:
        blocos = {b: {**value, "itens": [it for it in value.get("itens") or []
                                         if it.get("sustentacao") in ("conferida", "parcial")]}
                  for b, value in blocos.items()}
    rows = _itens_do_card(blocos, card)
    if not rows:
        return None
    valid = citacoes_do_card(blocos, card)
    parts = []
    for b in card.blocos:
        blk = blocos.get(b) or {}
        its = blk.get("itens") or []
        if not its and not blk.get("sintese"):
            continue
        nome = POR_ID[b].nome if b in POR_ID else b
        lines = [f"Definição nuclear: {blk['sintese']}"] if blk.get("sintese") else []
        lines += [f"- {it['titulo']}: {it['texto']}" for it in its]
        parts.append(f"## {nome}\n" + "\n".join(lines))
    t0 = time.perf_counter()
    trace: list[dict[str, Any]] = ms.LocalTrace("sintese")
    system = SINTESE_SYSTEM.replace("{termo}", term).replace("{max}", str(SINTESE_MAX_PALAVRAS))
    raw = ms.llm(system, "\n\n".join(parts), model=SINTESE_MODEL, effort="low", verbosity="medium", rag=False,
                 trace=trace, cache=_cache_mode(st))
    text, cited, removed = verify(str(raw or "").strip(), valid)
    support = {}
    if cited and texts is not None:
        from .evidence import check_texts

        checked = check_texts([(text, cited)], texts)[0]
        removed += len(set(cited) - set(checked["citations"]))
        text, cited = checked["text"], checked["citations"]
        support = {"sustentacao": checked["claims"], "sustentacaoVersao": 2}
    if not cited:
        return {"texto": "", "citacoes": [], "removidas": removed, **support,
                "nota": "a síntese ficou sem uma afirmação com apoio verificável"}
    tok = {k: sum(int(t.get(k) or 0) for t in trace)
           for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens")}
    return {"texto": text, "citacoes": cited, "removidas": removed, "modelo": SINTESE_MODEL, **support,
            "ms": round((time.perf_counter() - t0) * 1000), "custoUsd": round(usage_cost(SINTESE_MODEL, tok), 5)}


def sintetizar(run: "ResearchRun") -> None:
    """No fim da pesquisa (com `blocosNovos`): a síntese dos cards que a pedem, por conceito, em `result.sinteses`."""
    if not bloco.on(run.st) or run.pool is None:
        return
    todos = run.r.get("blocos") or {}
    jobs = [(term, c) for term in todos for c in CARDS if c.sintese]
    if not jobs:
        return
    from . import conferencia

    texts = conferencia.textos(run) if run.st.get("blocosConferencia", True) and getattr(run, "bank", None) else None

    def one(job: tuple[str, CardReceita]) -> tuple[str, str, dict[str, Any] | None]:
        term, c = job
        try:
            return term, c.id, sintese(term, todos[term], c, run.st, texts=texts) if texts is not None else sintese(term, todos[term], c, run.st)
        except Exception as exc:  # noqa: BLE001 — a síntese nunca derruba a pesquisa
            log.warning("Síntese de %s (%s) indisponível", c.id, term, exc_info=True)
            return term, c.id, {"texto": "", "citacoes": [], "erro": str(exc)[:300]}

    out: dict[str, dict[str, Any]] = {}
    for term, cid, res in run.pool.map(one, jobs):
        if res is not None:
            out.setdefault(term, {})[cid] = res
    if out:
        run.r["sinteses"] = out


# -- o Caderno -----------------------------------------------------------------------------------------------------
def markdown(card: CardReceita, blocos: dict[str, Any], sint: dict[str, Any] | None = None) -> str:
    """O card em Markdown (para o Word): a síntese, e cada bloco com itens como subseção. Bloco vazio não entra."""
    out: list[str] = []
    if sint and sint.get("texto"):
        out.append(sint["texto"])
    for b in card.blocos:
        blk = blocos.get(b) or {}
        its = blk.get("itens") or []
        if not its and not blk.get("sintese") and not blk.get("markdown"):
            continue
        out.append(f"### {POR_ID[b].nome if b in POR_ID else bloco.EXTRA.get(b, (b,))[0]}")
        if faltam := (blk.get("meta") or {}).get("conferenciaIncompleta"):
            out.append(f"*Conferência incompleta ({', '.join(faltam)}).*")
        if blk.get("markdown"):
            out.append(blk["markdown"])
            continue
        if blk.get("sintese") and not (sint and sint.get("texto")):
            out.append(blk["sintese"])
        for it in its:
            rot = f" ({it['rotulo']})" if it.get("rotulo") and it["rotulo"].lower() != it["titulo"].lower() else ""
            out.append(f"- **{it['titulo']}**{rot}: {it['texto']}")
    return "\n\n".join(out).strip()


def tem_itens(card: CardReceita, blocos: dict[str, Any]) -> int:
    """Os itens do card (um bloco em Markdown conta como um)."""
    return sum(len((blocos.get(b) or {}).get("itens") or []) + (1 if (blocos.get(b) or {}).get("markdown") else 0)
               for b in card.blocos)


# -- fase 6c: produção sob demanda, depois da pesquisa --------------------------------------------------------------
class SemFicha(ValueError):
    """A pesquisa não guardou a ficha do trecho deste conceito (sem ela, não há base para os blocos)."""


def merge_bloco(store: dict[str, Any], bid: str, novo: dict[str, Any]) -> None:
    """O bloco redigido agora no lugar do que os lotes deram antes (os itens vindos dos cards ficam)."""
    cur = store.get(bid)
    if cur is None:
        store[bid] = novo
        return
    cur["itens"] = [*(x for x in cur.get("itens") or [] if x.get("origem") != "novo"), *novo.get("itens", [])]
    cur["origens"] = list(dict.fromkeys([*cur.get("origens", []), "novo"]))
    cur["base"] = list(dict.fromkeys([*cur.get("base", []), *novo.get("base", [])]))
    cur["fraca"] = novo.get("fraca", False)
    cur["meta"] = {**{k: v for k, v in cur.get("meta", {}).items() if k != "vazio"}, **novo.get("meta", {})}
    cur.pop("sintese", None)
    if novo.get("sintese"):
        cur["sintese"] = novo["sintese"]


def citacoes_novas(res: dict[str, Any], term: str) -> list[dict[str, Any]]:
    """1.6.013: os trechos da canônica do conceito que os blocos e as sínteses dele citam e ainda não estão em
    `result.citations` (o «Gerar» sob demanda redige fora do banco da pesquisa): sem eles, a marca não abre."""
    from .citations import ids_in

    have = {c.get("id") for c in res.get("citations") or []}
    need = ids_in([(res.get("blocos") or {}).get(term), (res.get("sinteses") or {}).get(term)]) - have
    canon = (schema.conceito(res, term).get("canon") or {}).get("items") or []
    return [dict(c) for c in canon if c.get("id") in need]


def gerar(data: dict[str, Any], term: str, ids: list[str]) -> dict[str, Any]:
    """Redige `ids` do conceito com a ficha guardada (sem a pergunta de pertinência: quem pede já decidiu), funde em
    `result.blocos[term]` e refaz a síntese dos cards que usam esses blocos. Muda `data` no lugar; devolve o registro.
    O que custou entra no Relatório da pesquisa (`result.llm`, etapa «sobDemanda»)."""
    import contextvars

    from .usage import add_step_usage

    trace: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []

    def run() -> dict[str, Any]:
        ms.sink_llm(trace)
        ms.track_decisions(decisions)
        return _gerar(data, term, ids)

    reg = contextvars.copy_context().run(run)
    if trace or decisions:
        llm = data["result"].setdefault("llm", {})
        add_step_usage(llm, "sobDemanda", trace, decisions)
    return reg


def _gerar(data: dict[str, Any], term: str, ids: list[str]) -> dict[str, Any]:
    res = data.setdefault("result", {})
    ficha = ((res.get("ficha") or {}).get("conceitos") or {}).get(term) or {}
    rows = ficha.get("trechos")
    if not rows:
        raise SemFicha(term)
    st = dict(data.get("settings") or {})
    # os textos de toda a canônica (não só os citados); na consulta de vários conceitos, a do conceito
    concept = schema.conceito(res, term)
    canon = (concept.get("canon") or {}).get("items") or []
    texts = {c["id"]: str(c.get("text") or "") for c in [*canon, *(res.get("citations") or [])] if c.get("id")}
    sense = str((concept.get("sense") or {}).get("base") or "")
    principal = term == data.get("term")
    lenses = ((((res.get("orchestration") or {}).get("abas") or {}).get("blocos") or {}).get("lentes") or {}) if principal else {}
    if plan := ficha.get("plano"):
        classified = set(plan.get("blocos") or []) | set(ficha.get("classificados") or [])
        pending = [b for b in ids if b not in classified]
        if pending:
            from .blocos_run import run_ficha
            from .steps import _cache_mode

            by_id = {c["id"]: c for c in canon if c.get("id")}
            candidates = [{"source": c.get("source"), "title": c.get("title"), "n": row["n"],
                           "text": texts[c["id"]], "_ref": row}
                          for row in rows if (c := by_id.get(row.get("T"))) and texts.get(c["id"])]
            extra = run_ficha(term, sense, candidates, [b for b in pending if b not in bloco.RELACIONAIS],
                              [b for b in pending if b in bloco.RELACIONAIS], lenses, cache=_cache_mode(st))
            by_number = {row["n"]: row for row in extra["trechos"]}
            for row in rows:
                new = by_number.get(row["n"], {})
                if new.get("blocos"):
                    row["blocos"] = list(dict.fromkeys([*(row.get("blocos") or []), *new["blocos"]]))
                if new.get("relac"):
                    row.setdefault("relac", {}).update(new["relac"])
            ficha["classificados"] = sorted(classified | set(pending))
    store = res.setdefault("blocos", {}).setdefault(term, {})
    lente = str((store.get("definologia") or {}).get("sintese") or "")
    out = bloco.produce_new(term, sense, rows, texts, st, ids=ids, pertinente=False, lente=lente,
                            lentes=lenses, principal=principal)
    for bid, b in out["blocos"].items():
        merge_bloco(store, bid, b)
    from . import conferencia  # fase 7: os blocos gerados agora passam pela mesma conferência

    conf = conferencia.conferir(term, sense, store, texts, st, rows=rows, ids=ids, lentes=lenses, principal=principal)
    if conf:
        res.setdefault("conferencia", {}).setdefault(term, {}).setdefault("sobDemanda", []).append(conf)
    sints = res.setdefault("sinteses", {}).setdefault(term, {})
    refeitas = []
    for c in CARDS:
        if c.sintese and set(c.blocos) & set(ids):
            got = sintese(term, store, c, st, texts=texts if st.get("blocosConferencia", True) else None)
            if got is not None:
                sints[c.id] = got
                refeitas.append(c.id)
            else:
                sints.pop(c.id, None)
    plan = st.get("queryPlan") or {}
    if term == data.get("term") and res.get("focus") and plan.get("intencao"):
        from .run_focus import render_focus

        res["focus"] = render_focus(term, sense, plan, st, store, ms.LocalTrace("foco"), texts)
    reg = {**out["stats"], "sintesesRefeitas": refeitas,
           "custoUsd": round(out["stats"]["custoUsd"] + sum(float(sints[c].get("custoUsd") or 0) for c in refeitas), 5)}
    res.setdefault("blocosProducao", {}).setdefault(term, {}).setdefault("sobDemanda", []).append(reg)
    return reg
