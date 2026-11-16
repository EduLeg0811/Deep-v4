"""A revisão do Orquestrador (ADR 0002, decisões 8, 10, 11 e 12): no fim dos cards de um conceito (ou da Relação),
uma chamada lê o resumo de cada card de conteúdo e aprova ou manda refazer, com o motivo e uma instrução. Uma rodada,
até MAX_REDO cards; o refeito volta pelo executor e pelas conferências. O card que não pode ser refeito (o Foco, a
Sistematização, os Termos Associados, as tabelas) recebe o apontamento no verso."""
from __future__ import annotations

import json
import logging
import re
import time
from typing import TYPE_CHECKING, Any, Callable

from . import cards as cards_mod
from . import mainserver as ms
from .config import DEFAULTS, role_model
from .prompts import DOSSIE_SECTION_NAMES, _obj

if TYPE_CHECKING:
    from .research import ResearchRun

log = logging.getLogger(__name__)

MAX_REDO = 3  # cards refeitos por revisão (uma rodada)
# 1.4.219: a revisão lê o card inteiro (antes, os 800 primeiros caracteres) e o texto dos trechos que ele cita, para
# conferir a fidelidade à base e a repetição entre cards (na auditoria de «Paracérebro» ela aprovava tudo sem vê-los)
SHOWN = 12000  # caracteres do conteúdo de cada card que a revisão lê
PASSAGE_CHARS = 1800  # caracteres de cada trecho citado que vai à revisão (cobre clusters unidos de até maxMergedChars)
PASSAGES_MAX = 120  # trechos citados (distintos) que vão à revisão, no total
VERDICTS = ("aprovado", "refazer")

SYSTEM = """Você revisa os cards de uma pesquisa no corpus da Conscienciologia, como o orquestrador dela. Cada card tem
um objetivo próprio e lê a sua base de trechos do corpus, citados como [T#]. Você recebe o OBJETIVO DA PESQUISA e, de
cada card: o objetivo dele, o conteúdo, quantos trechos leu e citou, as conferências automáticas (vazio, sem citação,
base insuficiente, repete outro card) e os trechos que ele cita em comum com outros cards. Depois dos cards vêm os
TRECHOS CITADOS, com o texto de cada [T#].

Julgue cada card pelo objetivo DELE (o campo «objetivo», tirado do pedido que o card recebeu), não por uma ideia
própria do que ele deveria ser: um item que o objetivo do card admite não é defeito. Quando o card traz a
«naturezaDoConceito» (ser, qualidade, processo, fenômeno), julgue os tipos de item por ela: num ser, os Atributos só
listam o que o ser manifesta («Decorre:») e os Antagônicos só o oposto («Opõe:»).

Confira, em cada card:
- a FIDELIDADE: cada item diz o que o trecho citado diz? Item que afirma o contrário do trecho, que lhe atribui o que
  ele não diz ou que cita um trecho que não trata do assunto é defeito. Leia os textos como a Conscienciologia os
  escreve: «A, ou seja, B» ou «A é B» entre a essência e um atributo ou veículo dela é analogia, continência ou
  metáfora, não sinonímia estrita; a distinção que respeita isso não é contradição;
- a REPETIÇÃO: o mesmo trecho usado para dizer a mesma coisa em dois cards (ou duas vezes no mesmo card) é defeito do
  card em que o item está fora do lugar; a definição fixa no topo da base, que todos citam, não conta. Conceitos e
  fenômenos PRÓXIMOS não são repetição: na Conscienciologia, nomes vizinhos da mesma família costumam guardar nuances
  que se preservam. Não peça para uni-los, salvo quando o próprio trecho os iguala («em geral chamada de…»); se um
  item não diz a nuance, peça que a diga;
- o TIPO de cada item, pelo objetivo do card. Nos Atributos, o item é um traço da consciência que o trecho diz que o
  conceito favorece («Predispõe:») ou que a consciência manifesta ou desenvolve por meio dele («Decorre:»); o que age
  sobre o conceito, ou a relação vaga («é associado a»), é defeito de tipo;
- o ESCOPO do dossiê: ele é a visão ampla (o que o conceito é e como se liga); o item que aprofunda o que é de um
  card especializado (um traço da consciência, um parafato, uma distinção ou nuance frente a um vizinho, um oposto) é
  defeito do dossiê, na seção em que está, e não do card. A visão ampla também é larga: o dossiê que deixa de fora
  relações, produtos ou contextos que os trechos trazem (e que nenhum card trata) é estreito, e isso é defeito;
  ao pedir para tirar um item repetido, diga onde ele fica, e não peça para cortar o que só o dossiê diz;
- o TEXTO: o card fala do conceito; comentário sobre a base («a base não fornece…») ou narração das fontes é defeito.

Para cada card, decida:
- «aprovado»: o card cumpre o seu objetivo para esta pesquisa, mesmo curto, quando o corpus tem pouco;
- «refazer»: o card falha no objetivo de um jeito que outra redação resolveria (item infiel ao trecho, repetiu o que
  outro card já diz, fugiu do tema, ficou genérico, ignorou o objetivo da pesquisa, listou itens de outro tipo, deixou
  de fora o que os trechos claramente trazem). Dê o motivo (uma frase) e a instrução para a nova redação (uma a três
  frases, concretas: qual item mudar ou tirar, o que acrescentar, o que evitar, com os [T#]). A instrução não pede
  ao card que diga o que um item não é («sem ser sinônimo de…»: isso é da Desambiguação), nem que troque o nome curto
  de um item por uma paráfrase longa quando o trecho sustenta o nome.
No dossiê, diga em «secoes» só as seções que têm o defeito (as outras ficam como estão); nos demais cards, «secoes»
fica vazio. A Definição nuclear traz «**Definição.**» (parágrafo técnico denso) e «**Síntese teática.**» (síntese
teática apoiada nos trechos; tê-la nessa seção é o formato correto, não defeito): não peça para pôr nela o que as listas
já dizem (características, relações), nem o que o conceito não é: as distinções frente às noções vizinhas são da
Desambiguação, que tem, em cada termo próximo, o que o termo não é, a nuance e o viés (o dossiê não tem seção de
distinções).
Não peça para refazer o que só a falta de trechos explica: vazio com base insuficiente é o corpus, não a redação.
Peça «refazer» só onde a nova redação vale a chamada: no máximo 3, os mais importantes primeiro.
Responda só o JSON do esquema."""

# 1.4.220: no dossiê, as seções a refazer (só elas são redigidas de novo; vazio: a compreensão inteira)
SCHEMA = _obj({"cards": {"type": "array", "items": _obj({
    "card": {"type": "string"}, "veredito": {"type": "string", "enum": list(VERDICTS)},
    "motivo": {"type": "string"}, "instrucao": {"type": "string"},
    "secoes": {"type": "array", "items": {"type": "string", "enum": DOSSIE_SECTION_NAMES}}})}})

_CITE = re.compile(r"\bT\d+\b")
GOAL_MAX = 1300  # caracteres do objetivo de cada card que a revisão lê

# o objetivo dos cards que não estão em MODULES (os demais saem do próprio pedido do card)
GOALS = {
    "dossie": "O dossiê conceitual pela base canônica: a seção Definição nuclear (composta por «**Definição.**» e "
              "«**Síntese teática.**»), as características, os "
              "contextos de uso e as relações conceituais, cada afirmação com o trecho [T#] que a sustenta (as "
              "distinções frente às noções vizinhas são do card Desambiguação, não do dossiê). "
              "O tipo de cada relação é um da lista fechada (parte de, inclui, hiperônimo, hipônimo, causa, efeito, "
              "pré-requisito, condição, veículo/instrumento, derivado conceitual, aplicação); "
              "«derivado conceitual» é o que nasce ou é produzido pelo conceito (não peça outro tipo fora da lista). "
              "Conceitos próximos não são sinônimos nem antônimos: relações conceituais exigem vínculo estrutural "
              "(causa, efeito, instrumento, etc.), nunca «sinônimo» (Sinonimologia), «antônimo» (Antonimologia) nem "
              "«contexto» (já coberto em Contextos de uso). "
              "Os traços da consciência que o conceito amplia ou desenvolve (autocognição, discernimento) são do "
              "card Atributos, não das Características nem das Relações.",
    "especialidades": "Relações interdisciplinares do conceito com áreas externas do conhecimento (Psicologia, "
                      "Filosofia, Neurociência, Direito, Sociologia, etc.): como cada área externa nomeia e trata o "
                      "fenômeno ou equivalente próximo, o paralelo e a diferença frente à abordagem da "
                      "Conscienciologia, e obras/autores de referência da área externa. Este card foca apenas nas "
                      "áreas externas em diálogo com o conceito (não exige bloco isolado da Conscienciologia nem "
                      "citações [T#] do corpus).",
    "foco": "O que o corpus responde à intenção da pesquisa (o foco), pelos trechos de maior nota para ela.",
    "sistematizacao": "O tema nas seções técnicas da Conscienciologia (Definologia, Caracterologia, Taxologia… "
                      "Remissiologia), cada seção com os trechos que mais lhe servem.",
    "relacao": "Como os conceitos se articulam (decorre, condiciona, complementa, opõe…), a definição da relação e os "
               "pontos de contato, pelos parágrafos em que aparecem juntos e pelos de cada um; sem trecho comum, a "
               "relação é inferida e dita como tal.",
    "tabelas_comparativas": "O cotejo entre os conceitos, ponto a ponto, pelos mesmos trechos da Relação.",
    "casuistica": "Os exemplos concretos, fatos históricos, casos práticos intrafísicos e ilustrações da vivência do "
                  "conceito no corpus, cada item com uma frase objetiva e a citação [T#] (parafenos parapsíquicos "
                  "ficam no card Parafatos).",
    "autopesquisa": "As perguntas norteadoras de autopesquisa, critérios diagnósticos e indicadores práticos de "
                    "autavaliação conscienciométrica ligados ao conceito no corpus, cada item com citação [T#].",
    "descritores": "Os descritores conceituais atribuídos ao termo nos trechos da base (epítetos técnicos, sintagmas "
                   "qualificadores, predicados definicionais curtos e fórmulas caracterizadoras, classificados como "
                   "Definicional, Qualificador, Funcional ou Axiológico), cada um com uma frase concisa e a citação [T#]. "
                   "Sinônimos nominais estritos/siglas são da Sinonimologia; conceitos autônomos que só coocorrem são "
                   "dos Termos Associados.",
    "termos_associados": "Os termos que coocorrem estatisticamente com o conceito nos trechos da base (escolhidos "
                         "de uma lista fechada de candidatos levantados no corpus), com uma descrição breve de cada "
                         "um. Os trechos de cada item vão no pill da tela (trechosPorItem), não no texto; associado "
                         "é outro conceito que anda junto nos trechos, não outro nome ou sinônimo do termo (sinônimos "
                         "e equivalentes pertencem à Sinonimologia; não peça para incluir candidatos fora da lista).",
}


def goal_of(key: str) -> str:
    """O objetivo do card como o próprio pedido o diz (ADR 0002, decisão 8): a revisão julga cada card pelo que ele
    deve fazer, não por uma ideia própria do que ele seria (1.4.207)."""
    if key in GOALS:
        return GOALS[key]
    from .prompts import ANALOGIAS_BLOCKS, MODULES

    if key in ANALOGIAS_BLOCKS:
        label, scope = ANALOGIAS_BLOCKS[key]
        return f"{label}: listar {scope}."[:GOAL_MAX]
    system = str((MODULES.get(key) or {}).get("system") or "")
    # sem a persona da primeira linha, nos pedidos que ainda a têm (os cards do conceito não têm desde a 1.4.216)
    body = system.split("\n", 1)[1].strip() if system.startswith("Você é") and "\n" in system else system.strip()
    return body[:GOAL_MAX] + ("…" if len(body) > GOAL_MAX else "")


_ALLOW_EMPTY_RE = re.compile(
    r"\b(?:deixe\s+o\s+card\s+vazio|ficar\s+vazio|esvazie|remova\s+tod[oa]s|retire\s+tod[oa]s)\b", re.I
)


def allows_empty_redo(instr: str, fresh: dict[str, Any] | None) -> bool:
    """True quando a revisão mandou explicitamente esvaziar/remover todos os itens do card ou quando o card traz nota
    de domínio específica (diferente do EMPTY_NOTE padrão)."""
    if not isinstance(fresh, dict):
        return False
    note = str(fresh.get("note") or "").strip()
    if note and note != cards_mod.EMPTY_NOTE:
        return True
    if fresh.get("clearedByReview"):
        return True
    return bool(_ALLOW_EMPTY_RE.search(instr or ""))


def on(st: dict[str, Any]) -> bool:
    return bool(st.get("orchestratorReview", DEFAULTS["orchestratorReview"]))


def cited(content: str) -> list[str]:
    """Os [T#] citados num conteúdo, na ordem, sem repetir."""
    return list(dict.fromkeys(_CITE.findall(content or "")))


def shared(cards: dict[str, dict[str, Any]], fixed: set[str]) -> dict[str, dict[str, list[str]]]:
    """{card: {outro card: [T# citados pelos dois]}}, sem os trechos fixos (as definições que todos citam)."""
    cites = {k: set(cited(str(p.get("content") or ""))) - fixed for k, p in cards.items()}
    out: dict[str, dict[str, list[str]]] = {}
    for a, ca in cites.items():
        for b, cb in cites.items():
            if a != b and (both := sorted(ca & cb, key=lambda t: int(t[1:]))):
                out.setdefault(a, {})[b] = both
    return out


def _shown_hits(payload: dict[str, Any]) -> dict[str, list[str]]:
    """Os trechos por item dos itens efetivamente exibidos no card principal (`items`), sem a reserva (`contentMore`)."""
    hits = payload.get("hits")
    if not isinstance(hits, dict):
        return {}
    items = payload.get("items")
    shown = {str(it.get("term") or "") for it in items if isinstance(it, dict) and it.get("term")} if isinstance(items, list) and items else None
    return {t: list(h)[:4] for t, h in hits.items() if h and (shown is None or t in shown)}


def _item_hits(payload: dict[str, Any]) -> list[str]:
    """1.4.226: os trechos de cada item que o card mostra no pill (Termos Associados), até 4 por item."""
    return [h for hs in _shown_hits(payload).values() for h in hs]


def passages_block(cards: dict[str, dict[str, Any]], passages: dict[str, str]) -> str:
    """O texto dos trechos citados pelos cards (até PASSAGES_MAX, cada um até PASSAGE_CHARS)."""
    ids = list(dict.fromkeys(t for p in cards.values() for t in cited(str(p.get("content") or "")) + _item_hits(p)
                             if t in passages))
    rows = []
    for t in ids[:PASSAGES_MAX]:
        text = " ".join(str(passages[t]).split())
        rows.append(f"[{t}] {text[:PASSAGE_CHARS]}{'…' if len(text) > PASSAGE_CHARS else ''}")
    return "\n".join(rows)


def summary(key: str, payload: dict[str, Any], goal: str, redo: bool,
            common: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """O que a revisão lê de um card: o objetivo, o conteúdo, os trechos lidos e citados, os alertas e os trechos
    citados em comum com outros cards."""
    content = str(payload.get("content") or "")
    focus = payload.get("focus")
    # 1.4.226: os Termos Associados levam os trechos de cada item no pill (`hits`), não no texto
    per_item = _shown_hits(payload)
    cites = set(_CITE.findall(content)) | set(_item_hits(payload))
    return {"card": key, "titulo": cards_mod.card(key).titulo, "objetivo": goal,
            "conteudo": content[:SHOWN] + ("…" if len(content) > SHOWN else ""),
            "caracteres": len(content), "aviso": payload.get("note") or "",
            "trechosLidos": len(focus) if isinstance(focus, list) else None,
            "trechosCitados": len(cites), "alertas": payload.get("alerts") or [],
            **({"trechosPorItem": per_item} if per_item else {}),
            **({"naturezaDoConceito": payload["natureza"]} if payload.get("natureza") else {}),
            **({"trechosEmComum": common} if common else {}),
            "podeRefazer": redo}


def verdict_line(info: dict[str, Any], part: str = "") -> str:
    """O resumo da revisão no Painel: «revisão: 4 cards, 1 refeito, 1 apontado»."""
    if not info.get("cards"):
        return ""
    if info.get("error"):
        return f"{part + ': ' if part else ''}revisão indisponível"
    bits = [f"{info['cards']} cards"]
    if n := len(info.get("redone") or []):
        bits.append(f"{n} refeito{'s' if n > 1 else ''}")
    if n := len(info.get("pointed") or []):
        bits.append(f"{n} apontado{'s' if n > 1 else ''}")
    if len(bits) == 1:
        bits.append("todos aprovados")
    return f"{part + ': ' if part else ''}revisão: " + ", ".join(bits)


CURRENT_CARD_RULE = (
    "VERSÃO ATUAL DESTE CARD (a revisão apontou defeitos nela): mude só o que a instrução da revisão pede. "
    "Os demais itens que já estavam corretos ficam, com os mesmos trechos [T#]; um item só sai se a instrução mandar tirá-lo."
)


def instruction(text: str, current: str = "") -> str:
    """A instrução do Orquestrador, como vai ao pedido do card refeito (com a versão atual quando informada, para não
    cortar itens válidos que a revisão não apontou)."""
    if not text.strip():
        return ""
    out = f"\n\nREVISÃO DO ORQUESTRADOR (refaça seguindo esta instrução): {text.strip()}\n"
    if current.strip():
        out += f"\n{CURRENT_CARD_RULE}\n{current.strip()}\n"
    return out


def ask(run: "ResearchRun", scope: str, rows: list[dict[str, Any]], objective: str,
        quoted: str = "") -> list[dict[str, Any]]:
    """A chamada da revisão: um veredito por card (os desconhecidos saem; sem veredito, o card fica aprovado)."""
    model, effort = role_model(run.st, "orquestrador")
    user = (f"PESQUISA: {run.term}\nCONJUNTO REVISADO: {scope}\nOBJETIVO DA PESQUISA: {objective or '(o conceito em si)'}\n\n"
            "CARDS:\n" + json.dumps(rows, ensure_ascii=False, indent=1)
            + (f"\n\nTRECHOS CITADOS:\n{quoted}" if quoted else ""))
    from .steps import _cache_mode

    raw = ms.llm(SYSTEM, user, model=model, effort=effort, verbosity="low", rag=False,
                 trace=run.tagged("revisao", f"revisao:{scope}"), hedge_after=60, response_schema=SCHEMA,
                 cache=_cache_mode(run.st))
    known = {r["card"] for r in rows}
    out = [x for x in (json.loads(raw).get("cards") or []) if x.get("card") in known and x.get("veredito") in VERDICTS]
    return list({x["card"]: x for x in out}.values())


def run_review(run: "ResearchRun", scope: str, part: str, cards: dict[str, dict[str, Any]],
               redo: dict[str, Callable[[str], dict[str, Any] | None]], objective: str,
               goals: dict[str, str] | None = None, passages: dict[str, str] | None = None,
               fixed: set[str] | None = None, on_stage: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Revisa os `cards` ({chave: o que a conferência lê}); `redo[chave](instrução)` refaz o card e devolve o novo
    resultado (ou None, quando o produtor guarda o resultado em outro lugar). `passages` ({T#: texto}) dá à revisão o
    texto dos trechos citados; `fixed`, os trechos fixos (citados por todos, fora da conferência de repetição). Marca o
    veredito em cada card (`review`) e no registro (`cardRuns`). Devolve o resumo da revisão (em `result.reviews`)."""
    t0 = time.perf_counter()
    live = {k: p for k, p in cards.items() if cards_mod.CARDS[k].categoria == "conteudo" and not p.get("skipped")}
    common = shared(live, fixed or set())
    rows = [summary(k, p, (goals or {}).get(k) or goal_of(k), k in redo, common.get(k)) for k, p in live.items()]
    info: dict[str, Any] = {"scope": scope, "cards": len(rows), "redone": [], "pointed": []}
    if not rows:
        return info
    try:
        verdicts = ask(run, scope, rows, objective, passages_block(live, passages or {}))
    except Exception as exc:  # noqa: BLE001 — sem a revisão, os cards ficam como saíram
        log.warning("Revisão do Orquestrador (%s) indisponível", scope, exc_info=True)
        run.warnings.add(f"Revisão do Orquestrador{f' de «{part}»' if part else ''} indisponível — os cards ficaram como saíram.")
        info.update(error=str(exc)[:200], ms=round(1000 * (time.perf_counter() - t0)))
        return info
    by_card = {v["card"]: v for v in verdicts}
    wanted = [v for v in verdicts if v["veredito"] == "refazer"]
    todo = [v for v in wanted if v["card"] in redo][:MAX_REDO]
    todo_keys = {v["card"] for v in todo}
    marks: dict[str, dict[str, Any]] = {}
    for r in rows:
        k = r["card"]
        v = by_card.get(k)
        if v is None or v["veredito"] == "aprovado":
            marks[k] = {"status": "aprovado", **({"motivo": v["motivo"]} if v and v.get("motivo") else {})}
        elif k not in todo_keys:  # pediu refazer, mas o card não pode ser refeito (ou passou do limite)
            marks[k] = {"status": "apontado", "motivo": v.get("motivo") or "", "instrucao": v.get("instrucao") or ""}
            info["pointed"].append(k)
    def _redo_one(v: dict[str, Any]) -> tuple[str, dict[str, Any], dict[str, Any] | None, Exception | None]:
        k = v["card"]
        mark = {"motivo": v.get("motivo") or "", "instrucao": v.get("instrucao") or ""}
        instr = v.get("instrucao") or v.get("motivo") or ""
        secs = [s for s in v.get("secoes") or [] if s in DOSSIE_SECTION_NAMES]
        if secs:
            mark["secoes"] = secs
        try:
            # o produtor que refaz por partes (o dossiê) recebe as seções apontadas
            fresh = cards_mod.execute(run, k, lambda k=k: (redo[k](instr, secs) if getattr(redo[k], "by_section", False)
                                                           else redo[k](instr)), part=part)
            return k, mark, fresh, None
        except Exception as exc:  # noqa: BLE001 — fica a versão anterior, com o aviso
            log.warning("Card %s não foi refeito", k, exc_info=True)
            return k, mark, None, exc

    if todo:
        if on_stage is not None:
            titles = ", ".join(cards_mod.card(v["card"]).titulo for v in todo[:3])
            suffix = f" (+{len(todo) - 3})" if len(todo) > 3 else ""
            on_stage(f"Refazendo {len(todo)}: {titles}{suffix}…")
        with ms.ContextPool(max_workers=len(todo), thread_name_prefix="dr-redo") as ex:
            futs = []
            for idx, v in enumerate(todo):
                if idx:
                    time.sleep(0.002)
                futs.append(ex.submit(_redo_one, v))
            results = [f.result() for f in futs]
        for k, mark, fresh, exc in results:
            if exc is not None:
                marks[k] = {"status": "falhou", **mark, "error": str(exc)[:200]}
                continue
            old_card = cards.get(k) if isinstance(cards.get(k), dict) else {}
            old_has = bool(str(old_card.get("content") or "").strip())
            instr_txt = f"{mark.get('motivo') or ''} {mark.get('instrucao') or ''}"
            # Se a refação removeu os itens impróprios a pedido da revisão (ou trouxe nota de domínio específica),
            # aceita o novo estado vazio; se regrediu a vazio por acidente numa refação parcial, preserva a 1ª versão.
            fresh_empty = isinstance(fresh, dict) and (
                fresh.get("error")
                or ("vazio" in (fresh.get("alerts") or []) and old_has and not allows_empty_redo(instr_txt, fresh))
            )
            marks[k] = {"status": "refeito", **mark}
            info["redone"].append(k)
            if isinstance(fresh, dict) and not fresh_empty:
                cards[k] = fresh
    with run.feed_lock:
        runs = run.r.setdefault("cardRuns", {})
        for k, m in marks.items():
            if isinstance(cards.get(k), dict) and cards[k].get("label") is not None:
                cards[k]["review"] = m
            runs.setdefault(f"{part}::{k}" if part else k, {"categoria": "conteudo"})["review"] = m
    info["ms"] = round(1000 * (time.perf_counter() - t0))
    return info
