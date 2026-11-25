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
from .citations import CITE_RE, normalize_cite_punctuation, verify
from .config import usage_cost
from .textutil import norm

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
- Um parágrafo de três a cinco frases completas (menos se a evidência for escassa), até {max} palavras.
- Abra pela definição nuclear se estiver documentada. Senão, delimite aos usos encontrados nas fontes consultadas
  e comece pelo achado mais importante para a consulta. Priorize técnicas e funções documentadas sobre exemplos
  incidentais. Não afirme que o corpus inteiro carece de definição.
- Construa uma progressão de ideias. Una fontes quando elas sustentarem juntas uma relação ou comparação.
  Evite inventariar atributos. Dê sujeito identificável a cada frase, de modo que possa ser conferida isoladamente.
- Só diga o que os itens dizem; cada frase termina com as citações [T#] dos itens em que se apoia. Não use [T#] que
  não esteja nos itens.
- Sem título, sem lista, sem repetir o nome dos blocos."""
SINTESE_MAX_PALAVRAS = 160
SINTESE_USOS = ("tecnicas_conscienciologia", "paratecnologia")


def _itens_do_card(blocos: dict[str, Any], card: CardReceita) -> list[tuple[str, dict[str, Any]]]:
    return [(b, it) for b in card.blocos for it in (blocos.get(b) or {}).get("itens") or []]


def _blocos_da_sintese(blocos: dict[str, Any], card: CardReceita) -> tuple[str, ...]:
    if card.id == "sintese" and not any((blocos.get(b) or {}).get("sintese") or (blocos.get(b) or {}).get("itens")
                                       for b in ("definologia", "caracterologia")):
        return (*SINTESE_USOS, *card.blocos)
    return card.blocos


def citacoes_do_card(blocos: dict[str, Any], card: CardReceita) -> set[str]:
    """Citações permitidas para os blocos que entram na síntese."""
    out = set()
    for b in _blocos_da_sintese(blocos, card):
        slot = blocos.get(b) or {}
        out.update(t for it in slot.get("itens") or [] for t in it.get("citacoes") or [])
        out.update(bloco._CITE.findall(str(slot.get("sintese") or "")))
    return out


def _texto_comparavel(text: str, refs: list[str]) -> str:
    text, _, _ = verify(text, set(refs))
    return " ".join(normalize_cite_punctuation(text).split())


def _frases_autonomas(approved: str, refs: list[str], texts: dict[str, str]) -> tuple[str, list[str]]:
    from . import evidence

    # A conferência anterior pode ter deixado uma oração que dependia de uma frase removida.
    inputs = []
    for fragment in evidence.split_claims(approved):
        fragment = fragment.strip()
        first = fragment.lstrip('*_ "“«')[:1]
        _, cited, _ = verify(fragment, set(refs))
        if cited and (first.isupper() or first.isdigit()):
            inputs.append((fragment, cited))
    checks = evidence.check_texts(inputs, texts, joint=True, whole=True) if inputs else []
    kept = [check for check in checks if check["text"] and set(check["claims"]) == {"integral"}]
    return " ".join(check["text"] for check in kept), list(dict.fromkeys(cid for check in kept for cid in check["citations"]))


def _preserva_afirmacoes(approved: str, rewritten: str) -> bool:
    """Confere no outro sentido: cada afirmação aprovada continua presente na reescrita."""
    from .evidence import check_texts, split_claims

    claims = [(CITE_RE.sub("", fragment).strip(), ["T1"]) for fragment in split_claims(approved)]
    checks = check_texts(claims, {"T1": CITE_RE.sub("", rewritten)}, implicit=True, joint=True, whole=True)
    return bool(checks) and all(set(check["claims"]) == {"integral"} for check in checks)


def _itens_do_foco(blocos: dict[str, Any], ids: tuple[str, ...], plan: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Seleciona itens conferidos que tratam nominalmente de aspectos pedidos na consulta."""
    tags = {norm(tag) for tag in plan.get("termos_foco") or []} - {""}
    found = []
    for bid in ids:
        for it in (blocos.get(bid) or {}).get("itens") or []:
            title = f" {norm(it['titulo'])} "
            hits = {tag for tag in tags if f" {tag} " in title}
            if hits and it.get("sustentacao") == "conferida" and it.get("citacoes"):
                sentence = it["texto"].strip()
                if sentence:
                    sentence = sentence[:1].upper() + sentence[1:]
                    found.append((sentence, it["citacoes"]))
                    tags -= hits
                    if len(found) == 3:
                        return found
    return found


def _completa_foco(text: str, cited: list[str], items: list[tuple[str, list[str]]], texts: dict[str, str],
                   questions: list[str]) -> tuple[str, list[str], int]:
    """Acrescenta somente respostas verificadas à consulta, quando ela ainda não está coberta."""
    from .evidence import check_texts

    text = text if cited else ""
    source = {"T1": CITE_RE.sub("", text)}
    claims = [(CITE_RE.sub("", sentence).strip(), ["T1"]) for sentence, _ in items]
    existing = check_texts(claims, source, implicit=True, whole=True) if cited else []
    missing = [it for i, it in enumerate(items) if not cited
               or bool({"sem_evidencia", "parcial"} & existing[i]["claims"].keys())]
    if not missing:
        return text, cited, 0
    query = " / ".join(questions)
    checked = check_texts(missing, texts, joint=True, whole=True, prompts=[query] * len(missing),
                          stage="sintese.foco")
    added = 0
    for check in checked:
        if not check["text"] or set(check["claims"]) != {"integral"}:
            continue
        extra = check["text"].strip()
        if extra[-1] not in ".!?":
            extra += "."
        combined = f"{text} {extra}".strip()
        if len(CITE_RE.sub("", combined).split()) <= SINTESE_MAX_PALAVRAS:
            text = combined
            cited = list(dict.fromkeys([*cited, *check["citations"]]))
            added += 1
    return text, cited, added


def sintese(term: str, blocos: dict[str, Any], card: CardReceita, st: dict[str, Any], *,
            texts: dict[str, str] | None = None, principal: bool = True) -> dict[str, Any] | None:
    """A síntese de um card (None se os blocos dele não têm item). Só cita [T#] dos itens do card."""
    from .steps import _cache_mode

    if texts is not None:
        blocos = {b: {**value, "itens": [it for it in value.get("itens") or []
                                         if it.get("sustentacao") in ("conferida", "parcial")]}
                  for b, value in blocos.items()}
    ids = _blocos_da_sintese(blocos, card)
    parts = []
    valid = citacoes_do_card(blocos, card)
    for b in ids:
        blk = blocos.get(b) or {}
        its = blk.get("itens") or []
        if not its and not blk.get("sintese"):
            continue
        nome = POR_ID[b].nome if b in POR_ID else b
        lines = [f"Definição nuclear: {blk['sintese']}"] if blk.get("sintese") else []
        lines += [f"- {it['titulo']}: {it['texto']}" for it in its]
        parts.append(f"## {nome}\n" + "\n".join(lines))
    if not parts:
        return None
    t0 = time.perf_counter()
    trace: list[dict[str, Any]] = ms.LocalTrace("sintese")
    system = SINTESE_SYSTEM.replace("{termo}", term).replace("{max}", str(SINTESE_MAX_PALAVRAS))
    plan = (st.get("queryPlan") or {}) if principal and card.id == "sintese" else {}
    questions = plan.get("perguntas") or []
    intent = plan.get("intencao") or ""
    if questions or intent:
        system += ("\n- Priorize as respostas diretas às perguntas da consulta que os itens sustentam. "
                   "Cubra cada parte sustentada da consulta, inclusive seus atributos específicos. "
                   "Use a definição como ponto de partida; reserve exemplos e generalidades para quando "
                   "não tomarem o espaço de uma resposta documentada.")
        parts.insert(0, "\n".join(["## Foco da consulta", intent, *(f"- {q}" for q in questions)]))
    focus_items = _itens_do_foco(blocos, ids, plan) if questions and texts is not None else []
    if focus_items:
        parts.insert(1, "## Evidência a priorizar se responder à consulta\n" + "\n".join(text for text, _ in focus_items))
    cache_key = f"sintese:{VERSAO}:{norm(term)[:36]}"[:64]
    raw = ms.llm(system, "\n\n".join(parts), model=SINTESE_MODEL, effort="low", verbosity="medium", rag=False,
                 trace=trace, cache=_cache_mode(st), prompt_cache_key=cache_key)
    text, cited, removed = verify(str(raw or "").strip(), valid)
    support = {}
    if cited and texts is not None:
        from .evidence import check_texts

        original = text
        checked = check_texts([(text, cited)], texts, joint=True)[0]
        removed += len(set(cited) - set(checked["citations"]))
        text, cited = checked["text"], checked["citations"]
        support = {"sustentacao": checked["claims"], "sustentacaoVersao": 3}
        if cited and (_texto_comparavel(text, cited) != _texto_comparavel(original, cited) or removed
                      or set(checked["claims"]) != {"integral"}):
            support["reescrita"] = True
            approved = text
            try:
                raw = ms.llm(system + "\nReescreva somente as afirmações aprovadas abaixo em frases completas, "
                             "restaurando os sujeitos e a fluidez. Preserve cada afirmação aprovada. "
                             "Não acrescente fatos e não recupere afirmações ausentes.",
                             approved, model=SINTESE_MODEL, effort="low", verbosity="medium", rag=False,
                             trace=trace, cache=_cache_mode(st), prompt_cache_key=cache_key)
            except Exception:  # noqa: BLE001 — uma revisão editorial indisponível omite só a síntese
                ms.check_cancelled()
                log.warning("Reescrita da síntese de %s indisponível", term, exc_info=True)
                raw = ""
            repaired, refs, invalid = verify(str(raw or "").strip(), set(cited))
            repaired_ok = False
            if refs and not invalid:
                checked = check_texts([(repaired, refs)], texts, joint=True)[0]
                if (_texto_comparavel(checked["text"], refs) == _texto_comparavel(repaired, refs)
                    and set(checked["claims"]) == {"integral"}):
                    ref = refs[0]
                    whole = check_texts([(repaired, [ref])], {ref: approved}, joint=True, whole=True)[0]
                    if (whole["text"] and set(whole["claims"]) == {"integral"}
                            and (not questions or _preserva_afirmacoes(approved, repaired))):
                        text, cited = repaired, refs
                        support["sustentacao"] = checked["claims"]
                        repaired_ok = True
            if not repaired_ok:
                text, cited = _frases_autonomas(approved, cited, texts)
                support["fallbackFrasesAprovadas"] = bool(cited)
    if focus_items and texts is not None:
        text, cited, added = _completa_foco(text, cited, focus_items, texts, questions)
        if added:
            support["afirmacoesDeFocoRecuperadas"] = added
    if not cited:
        return {"texto": "", "citacoes": [], "removidas": removed, **support,
                "nota": "a síntese ficou sem uma afirmação com apoio verificável"}
    tok = {k: sum(int(t.get(k) or 0) for t in trace)
           for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens")}
    return {"texto": normalize_cite_punctuation(text), "citacoes": cited, "removidas": removed, "modelo": SINTESE_MODEL, **support,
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
            principal = term == getattr(run, "term", term) and not getattr(run, "parts", [])
            return term, c.id, sintese(term, todos[term], c, run.st, texts=texts, principal=principal)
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
def markdown(card: CardReceita, blocos: dict[str, Any], sint: dict[str, Any] | None = None, *,
             res: dict[str, Any] | None = None, term: str = "") -> str:
    """O card em Markdown (para o Word): a síntese, e cada bloco com itens como subseção. Bloco vazio não entra.
    Quando `res` é fornecido, lê fallback direto de `modules`/`neologia`/`verbetes`/`pensatas` caso o bloco Markdown
    não esteja duplicado em `result.blocos`."""
    out: list[str] = []
    if sint and sint.get("texto"):
        out.append(sint["texto"])
    concept_slot = schema.conceito(res, term) if isinstance(res, dict) and term else (res or {})
    mods = (concept_slot.get("modules") or {}) if isinstance(concept_slot, dict) else {}
    for b in card.blocos:
        blk = blocos.get(b) or {}
        its = blk.get("itens") or []
        md_text = str(blk.get("markdown") or "").strip()
        if not md_text and isinstance(res, dict):
            if b in mods and not (mods[b] or {}).get("error"):
                md_text = str((mods[b] or {}).get("content") or "").strip()
            elif b == "etimologia_cons" and isinstance(concept_slot, dict):
                from .neology import split_etymology
                md_text = split_etymology(str(((concept_slot.get("neologia") or {}).get("etymology") or {}).get("content") or ""))[0].strip()
            elif b == "verbetes_afins" and res.get("verbetes"):
                md_text = bloco._verbetes_md(res["verbetes"])
            elif b == "pensatas_afins" and res.get("pensatas"):
                md_text = bloco._pensatas_md(res["pensatas"])
        if not its and not blk.get("sintese") and not md_text:
            continue
        out.append(f"### {POR_ID[b].nome if b in POR_ID else bloco.EXTRA.get(b, (b,))[0]}")
        if faltam := (blk.get("meta") or {}).get("conferenciaIncompleta"):
            out.append(f"*Conferência incompleta ({', '.join(faltam)}).*")
        if md_text:
            out.append(md_text)
            continue
        if blk.get("sintese") and not (sint and sint.get("texto")):
            out.append(blk["sintese"])

        def _fmt_item(it: dict[str, Any]) -> str:
            rot = f" ({it['rotulo']})" if it.get("rotulo") and it["rotulo"].lower() != it["titulo"].lower() else ""
            unavail = " *(apoio indisponível)*" if it.get("sustentacao") == "indisponivel" else ""
            return f"- **{it['titulo']}**{rot}: {it['texto']}{unavail}"

        if b == "definologia":
            nucleares = [it for it in its if it.get("enquadramento") != "complementar" and not it.get("fronteira")]
            complementares = [it for it in its if it not in nucleares]
            for it in nucleares:
                out.append(_fmt_item(it))
            if complementares:
                out.append("#### Aspectos complementares")
                for it in complementares:
                    out.append(_fmt_item(it))
        else:
            for it in its:
                out.append(_fmt_item(it))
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
    retained = [x for x in cur.get("itens") or [] if x.get("origem") != "novo" or x.get("movidoDe")]
    cur["itens"] = [*retained, *novo.get("itens", [])]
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
    parts_terms = {str(p.get("term") or "") for p in (res.get("parts") or []) if isinstance(p, dict)}
    lenses = ((((res.get("orchestration") or {}).get("abas") or {}).get("blocos") or {}).get("lentes") or {}) if (principal or term in parts_terms) else {}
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
                            lentes=lenses, principal=principal, main_term=data.get("term"))
    for bid, b in out["blocos"].items():
        merge_bloco(store, bid, b)
    from . import conferencia  # fase 7: os blocos gerados agora passam pela mesma conferência

    conf = conferencia.conferir(term, sense, store, texts, st, rows=rows, ids=ids, lentes=lenses, principal=principal,
                                canon_ids={c["id"] for c in canon if c.get("id")})
    if conf:
        res.setdefault("conferencia", {}).setdefault(term, {}).setdefault("sobDemanda", []).append(conf)
    sints = res.setdefault("sinteses", {}).setdefault(term, {})
    refeitas = []
    for c in CARDS:
        if c.sintese and set((*c.blocos, *SINTESE_USOS) if c.id == "sintese" else c.blocos) & set(ids):
            got = sintese(term, store, c, st, texts=texts if st.get("blocosConferencia", True) else None,
                         principal=principal)
            if got is not None:
                sints[c.id] = got
                refeitas.append(c.id)
            else:
                sints.pop(c.id, None)
    plan = st.get("queryPlan") or {}
    if res.get("focus") and plan.get("intencao"):
        from .run_focus import merge_multi_focus_inputs, render_focus

        if principal and not (res.get("parts") or []):
            res["focus"] = render_focus(term, sense, plan, st, store, ms.LocalTrace("foco"), texts, canon=canon)
        elif term in parts_terms or principal:
            f_term, f_sense, f_blocks, f_texts, f_canon = merge_multi_focus_inputs(data)
            res["focus"] = render_focus(f_term, f_sense, plan, st, f_blocks, ms.LocalTrace("foco"), f_texts, canon=f_canon)
    reg = {**out["stats"], "sintesesRefeitas": refeitas,
           "custoUsd": round(out["stats"]["custoUsd"] + sum(float(sints[c].get("custoUsd") or 0) for c in refeitas), 5)}
    res.setdefault("blocosProducao", {}).setdefault(term, {}).setdefault("sobDemanda", []).append(reg)
    return reg
