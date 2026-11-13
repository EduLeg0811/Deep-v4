"""Orquestrador: o que cada aba da pesquisa estuda, a partir da leitura da consulta confirmada na porteira (interpret.py).

Duas camadas. A tabela (código, sempre) dá, para cada tipo de leitura, o alcance e o que cada aba recebe; é a rede de
segurança. O diretor (IA, gpt-6.1-terra) detalha por cima dela as abas em que a escolha pede julgamento, numa saída de
esquema fixo que o código confere: o que não passa (vizinho fora do mapa de relações e do recorte, texto curto ou sem o
conceito) volta ao valor da tabela. A pesquisa (research.py) só executa o que sai daqui.

Abas e o que a pesquisa faz com cada instrução:
- terminologia: `termos`, as palavras analisadas (na relação, uma Terminologia por termo; num conceito, o próprio).
- familia: `termos`, as famílias léxicas mostradas.
- compreensao: `objetivo`, a lente das notas do funil que escolhe a base canônica (e, na relação, do texto dela), e
  `definicao`, o que a aba define antes de tudo (regra fixa da tabela: toda consulta abre com a sua definição).
- interrelacoes: `prioridades`, os conceitos vizinhos a considerar primeiro (nas seções que situam o conceito; no par,
  em destaque entre os termos comuns).
- semantica: `consulta`, a frase da busca pelo sentido.
- vitrines: `foco`, a lente das notas dos verbetes sugeridos e das pensatas.
- perguntas: `lista`, as perguntas que a pesquisa responde: a Decisions dá a cada trecho da base uma nota por pergunta,
  e o card da relação (ou o do foco) recebe, para cada uma, os trechos que a respondem.
- blocos: `lentes`, uma frase por bloco ideativo (Desambiguação, Especialidades, Analogias), que orienta a triagem por
  bloco num conceito visto por uma área, num contexto ou numa pergunta (a pergunta do bloco segue a mesma).
Terminologia e Família ficam só com a tabela: no benchmark o diretor as deixava sempre iguais.
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from . import interpret
from .interpret import _clean
from . import mainserver as ms
from .config import DEFAULTS
from .prompts import _obj, plan_objective
from .textutil import norm

log = logging.getLogger("deepresearch.orchestrator")

MODEL, EFFORT = DEFAULTS["orchestratorModel"], DEFAULTS["orchestratorEffort"]
DEADLINE = 30.0  # s: as abas que dependem do diretor não esperam além disso (seguem com a tabela); no benchmark, até 27 s
MAX_PRIORITIES = 8
MAX_NEIGHBORS = 30  # vizinhos de cada conceito mostrados ao diretor
MIN_LIFT = 3.0  # ligação mínima (vezes acima do acaso): abaixo, palavras gerais («técnica», «efeito»)
MAX_QUESTIONS = 4
LENS_BLOCKS = ("desambiguacao", "especialidades", "analogias_campos", "analogias_parafatos", "analogias_atributos",
               "analogias_antagonicos")  # os blocos da triagem (blocks.BLOCKS)
LENS_KINDS = ("area", "contexto", "pergunta")  # leituras em que as lentes valem (um conceito com recorte)
OBJECTIVE_LABEL = "Objetivo da pesquisa:"
TABS = ("terminologia", "neologia", "familia", "compreensao", "interrelacoes", "semantica", "vitrines", "perguntas", "blocos",
        "cards")
# os cards de conteúdo que o diretor pode pular, com o motivo (ADR 0002, decisão 9); nunca o dossiê, a Relação, o Foco
SKIPPABLE = ("sinonimologia", "desambiguacao", "especialidades", "analogias_campos", "analogias_parafatos",
             "analogias_atributos", "analogias_antagonicos")
MAX_SKIP = 4
TAB_LABELS = {"terminologia": "Terminologia", "neologia": "Neologia", "familia": "Família Léxica", "compreensao": "Compreensão",
              "interrelacoes": "Interrelações", "semantica": "Busca semântica", "vitrines": "Verbetes e Pensatas",
              "perguntas": "Perguntas", "blocos": "Lentes dos blocos", "cards": "Cards pulados"}


def table(plan: dict[str, Any] | None, term: str, parts: list[str]) -> dict[str, Any]:
    """A tabela: o que cada aba estuda, só por regras (sem IA). Sem leitura (ou um conceito só), tudo é o termo."""
    kind = (plan or {}).get("tipo") or "conceito"
    intent = (plan or {}).get("intencao") or ""
    objective = plan_objective(plan)
    pair = len(parts) >= 2  # a pesquisa da relação (relação, contraponto, um contexto que é outro conceito…)
    concepts = parts if pair else [term]
    # os termos do recorte (área, contexto) são vizinhos a considerar; os de uma pergunta são só palavras de busca
    focus = list((plan or {}).get("termos_foco") or []) if kind in ("area", "contexto") else []
    recorte = (plan or {}).get("recorte") or ""
    names = " e ".join(f"«{c}»" for c in concepts)
    frame = (plan or {}).get("moldura") or ""
    questions = [q for q in (_clean(x, 300) for x in (plan or {}).get("perguntas") or []) if len(q) >= 8][:MAX_QUESTIONS]
    t = {
        "terminologia": {"escopo": "cada conceito" if pair else "o conceito", "termos": concepts,
                         "porque": "A Terminologia analisa a palavra: no par, a de cada conceito." if pair
                         else "A Terminologia analisa a palavra do conceito."},
        "neologia": {"escopo": "cada conceito" if pair else "o conceito", "termos": concepts,
                     "porque": "A Neologia estuda a palavra dentro do corpus (definições, origem, nomes, oposições e "
                               "locuções): no par, a de cada conceito." if pair
                     else "A Neologia estuda a palavra do conceito dentro do corpus."},
        "familia": {"escopo": "cada conceito" if pair else "o conceito", "termos": concepts,
                    "porque": "Cada conceito tem a sua família léxica."},
        "compreensao": {"escopo": "a relação" if pair else "o conceito", "objetivo": objective,
                        "definicao": definition_line(names, pair, frame),
                        "porque": ("A Compreensão estuda a relação pedida, pelos parágrafos em que os conceitos aparecem "
                                   "juntos." if pair else
                                   "A base da Compreensão é escolhida pelo objetivo da consulta." if objective
                                   else "A Compreensão estuda o conceito pelo que o corpus diz dele.")},
        "interrelacoes": {"escopo": "o par" if pair else "o conceito", "prioridades": [] if pair else focus,
                          "porque": ("Os verbetes sobre o par e os conceitos ligados a todos eles." if pair else
                                     f"Os vizinhos do conceito, com os do recorte ({recorte}) primeiro." if focus
                                     else "Os conceitos com que este se liga no corpus.")},
        "semantica": {"consulta": f"{term}. {intent}" if intent else term,
                      "porque": "A busca pelo sentido procura pelo objetivo, não só pelo termo." if intent
                      else "A busca pelo sentido procura pelo conceito."},
        "vitrines": {"foco": objective,
                     "porque": "Os verbetes e as pensatas são escolhidos pelo objetivo da consulta." if objective
                     else "Os verbetes e as pensatas afins ao conceito."},
        "perguntas": {"lista": questions,
                      "porque": "As perguntas da leitura da consulta: cada uma recebe os trechos da base que a respondem."
                      if questions else "Sem perguntas na leitura da consulta."},
        "blocos": {"lentes": {}, "porque": "Os blocos fazem as suas perguntas de sempre à base."},
        "cards": {"pular": [], "porque": "Todos os cards de conteúdo rodam."},
    }
    for v in t.values():
        v["origem"] = "tabela"
    return {"tipo": kind, "fonte": "tabela", "abas": t}


def definition_line(names: str, pair: bool, frame: str = "") -> str:
    """O que a Compreensão define primeiro. Não depende da leitura nem do diretor: sem definição, o pesquisador não sabe
    o que está estudando (na relação, a relação por inteiro e, junto, cada conceito)."""
    if pair:
        return (f"Definir a relação entre {names} como o corpus a apresenta"
                + (f" (a moldura pedida: {frame})" if frame else "") + ", e o sentido de cada conceito, antes de estudá-la.")
    return f"Definir {names} pelo corpus, antes de estudá-lo."


def objective_line(text: str) -> str:
    """O objetivo como entra no texto-base das notas da IA: sempre rotulado (o do diretor vem como ordem, «Selecionar
    trechos que…», e colado cru parecia parte do sentido do termo)."""
    text = (text or "").strip()
    if not text or text.startswith(OBJECTIVE_LABEL):
        return text
    return f"{OBJECTIVE_LABEL} {text}"


# ---------------------------------------------------------------------------
# Diretor (IA)
# ---------------------------------------------------------------------------
SYSTEM = """Você é o orquestrador de uma pesquisa no corpus da Conscienciologia (obra de Waldo Vieira e demais autores).
A consulta já foi lida e confirmada pela pessoa (LEITURA). Decida o que as abas abaixo devem estudar para que o conjunto
responda ao que a pessoa quer. Você recebe a proposta da TABELA (regras fixas): melhore-a onde a leitura pede, mantenha-a
onde ela já serve. Não invente conceitos.

Abas:
- compreensao.objetivo: uma ou duas frases que dizem o que um trecho do corpus deve mostrar para servir à Compreensão,
  citando o conceito (ou os conceitos), com a moldura e o recorte quando houver.
- interrelacoes.prioridades: vizinhos a considerar primeiro ao situar o conceito entre outros. Só da lista VIZINHOS NO
  CORPUS ou do recorte (área, contexto). Nunca os próprios conceitos, a moldura («interação», «crescendo») nem palavras
  da pergunta («começo», «falha»). Pode ficar vazio. No máximo 8.
- semantica.consulta: a frase da busca pelo sentido (embeddings): curta, com o conceito e o que se quer dele.
- vitrines.foco: uma frase, com o conceito, que guia a escolha dos verbetes sugeridos e das pensatas.
- perguntas.lista: 2 a 4 perguntas que a pesquisa deve responder, cada uma citando o conceito (ou os conceitos). Parta
  das perguntas da LEITURA: mantenha as boas, afine as vagas, junte as repetidas. Cada pergunta escolhe, entre os trechos
  da base, os que a respondem: prefira perguntas que o corpus possa responder com trechos (o que é, como se ligam, o que
  muda, em que ordem), não opiniões.
- blocos: só quando a LEITURA é de área, contexto ou pergunta (um conceito com recorte); senão, deixe todos vazios.
  Para cada bloco que o recorte muda, uma frase curta que diz o que, NESTA pesquisa, o bloco deve procurar nos trechos
  (ex.: área Psicologia, especialidades: «a ligação do conceito com a Psicologia e os conceitos psicológicos»); vazio
  onde o bloco segue como sempre. Blocos: desambiguacao (o que o conceito não é, com o que se confunde),
  especialidades (áreas de fora da Conscienciologia), analogias_campos (especialidades da Conscienciologia),
  analogias_parafatos (fenômenos), analogias_atributos (trafores e posturas: pré-requisito ou efeito),
  analogias_antagonicos (o que se opõe ao conceito).
- cards.pular: os cards que não servem a ESTA consulta e só gastariam a chamada, cada um com o motivo (uma frase).
  Quase sempre vazio: pule só o que a leitura torna claramente irrelevante. Só destes: sinonimologia (outros nomes do
  conceito), desambiguacao, especialidades e os blocos acima das analogias. Nunca pule 'especialidades' só porque o termo
  é neologismo da Conscienciologia (conceitos conscienciológicos têm diálogos interdisciplinares férteis fora do corpus);
  só pule 'especialidades' se a própria consulta já restringiu toda a pesquisa a uma única área externa específica. No máximo 4. A pessoa pode gerá-lo depois.
Em cada aba, `porque`: uma frase curta, em português, dizendo por que essa escolha serve à consulta.
A Compreensão sempre abre com a definição da consulta (regra fixa, decidida fora daqui): o objetivo trata do que ela
estuda depois da definição, sem excluí-la.
Responda só o JSON do esquema."""

_TAB = {"porque": {"type": "string"}}
SCHEMA = _obj({
    "compreensao": _obj({"objetivo": {"type": "string"}, **_TAB}),
    "interrelacoes": _obj({"prioridades": {"type": "array", "items": {"type": "string"}}, **_TAB}),
    "semantica": _obj({"consulta": {"type": "string"}, **_TAB}),
    "vitrines": _obj({"foco": {"type": "string"}, **_TAB}),
    "perguntas": _obj({"lista": {"type": "array", "items": {"type": "string"}}, **_TAB}),
    "blocos": _obj({**{k: {"type": "string"} for k in LENS_BLOCKS}, **_TAB}),
    "cards": _obj({"pular": {"type": "array", "items": _obj({"card": {"type": "string"}, "motivo": {"type": "string"}})},
                   **_TAB}),
})
DIRECTED = tuple(SCHEMA["properties"])  # as abas em que o diretor decide


def wanted(plan: dict[str, Any] | None) -> bool:
    """O diretor só entra com uma leitura que muda algo (relação, contraponto, área, contexto, pergunta)."""
    return bool(plan) and (plan or {}).get("tipo") != "conceito"


def neighbors(concepts: list[str]) -> dict[str, list[str]]:
    """Os vizinhos de cada conceito no corpus (mapa de relações do Thesaurus, 1–2 s por conceito, em paralelo): os
    mais fortes, com ligação de pelo menos MIN_LIFT. Vazio se o Thesaurus faltar."""
    from concurrent.futures import ThreadPoolExecutor

    from .thesaurus import service
    from .thesaurus.text import normalize_for_match

    th = service.current()
    if not len(th) or not concepts:
        return {}

    def one(c: str) -> list[str]:
        head = th.resolve(normalize_for_match(c)) or th.resolve_expansion(normalize_for_match(c))
        if not head:
            return []
        try:
            rows = service.related_for(head)["related"]
        except Exception:  # noqa: BLE001
            log.warning("Vizinhos de %r indisponíveis", c, exc_info=True)
            return []
        return [r["display"] for r in rows if r.get("lift", 0) >= MIN_LIFT][:MAX_NEIGHBORS]

    with ThreadPoolExecutor(max_workers=len(concepts)) as ex:
        return dict(zip(concepts, ex.map(one, concepts)))


def _user(typed: str, plan: dict[str, Any], base: dict[str, Any], near: dict[str, list[str]]) -> str:
    proposal = {k: {x: y for x, y in v.items() if x != "origem"} for k, v in base["abas"].items() if k in DIRECTED}
    lines = "\n".join(f"- {c}: {', '.join(rows) or '(nenhum)'}" for c, rows in near.items()) or "(indisponíveis)"
    return (f"CONSULTA DIGITADA: «{typed}»\n\nLEITURA (confirmada):\n"
            + json.dumps({k: plan.get(k) for k in ("tipo", "conceitos", "moldura", "sentido", "recorte", "intencao",
                                                   "perguntas", "termos_foco")}, ensure_ascii=False)
            + "\n\nVIZINHOS NO CORPUS (termos que andam com cada conceito nos mesmos parágrafos, do mais forte ao mais "
              "fraco):\n" + lines
            + "\n\nPROPOSTA DA TABELA:\n" + json.dumps(proposal, ensure_ascii=False))


def _terms(raw: Any, allowed: list[str], limit: int) -> list[str]:
    """Os termos que estão entre os permitidos (na grafia deles), sem repetir, até `limit`."""
    by_key = {norm(a): a for a in allowed}
    out: list[str] = []
    for x in raw if isinstance(raw, list) else []:
        hit = by_key.get(norm(_clean(x, 80))) or by_key.get(norm(interpret._canonical(_clean(x, 80))))
        if hit and hit not in out:
            out.append(hit)
    return out[:limit]


def _mentions(text: str, concepts: list[str]) -> bool:
    """O texto cita algum dos conceitos (pelo começo de cada palavra: tolera flexão)."""
    words = [norm(w) for w in re.findall(r"[^\W\d_]+", text)]
    for c in concepts:
        for cw in re.findall(r"[^\W\d_]+", c):
            k = norm(cw)[:5]
            if len(k) >= 3 and any(w.startswith(k) for w in words):
                return True
    return False


def review(data: dict[str, Any] | None, base: dict[str, Any], plan: dict[str, Any], near: dict[str, list[str]],
           pair_parts: list[str]) -> dict[str, Any]:
    """A saída do diretor conferida: o que passa entra com origem «diretor»; o resto fica com o valor da tabela."""
    out = {"tipo": base["tipo"], "fonte": "tabela", "abas": {k: dict(v) for k, v in base["abas"].items()}}
    if not isinstance(data, dict):
        return out
    concepts = list(plan.get("conceitos") or []) or pair_parts
    accepted = 0

    def take(tab: str, field: str, value: Any, ok: bool) -> None:
        nonlocal accepted
        if not ok:
            return
        why = _clean((data.get(tab) or {}).get("porque"), 240)
        out["abas"][tab].update({field: value, "origem": "diretor", **({"porque": why} if why else {})})
        accepted += 1

    # os textos têm que citar um conceito: um objetivo genérico guiaria o funil para qualquer coisa
    obj = _clean((data.get("compreensao") or {}).get("objetivo"), 500)
    take("compreensao", "objetivo", obj, len(obj) >= 20 and _mentions(obj, concepts))
    # vizinhos: só os do mapa de relações e os do recorte (área, contexto); nunca os conceitos nem a moldura
    pool = [x for rows in near.values() for x in rows]
    if plan.get("tipo") in ("area", "contexto"):
        pool += list(plan.get("termos_foco") or [])
    own = {norm(x) for x in concepts + pair_parts + [plan.get("moldura") or ""]}
    pri = [x for x in _terms((data.get("interrelacoes") or {}).get("prioridades"), pool, MAX_PRIORITIES + 4)
           if norm(x) not in own][:MAX_PRIORITIES]
    take("interrelacoes", "prioridades", pri, bool(pri))
    q = _clean((data.get("semantica") or {}).get("consulta"), 300)
    take("semantica", "consulta", q, len(q) >= 3 and _mentions(q, concepts))
    foco = _clean((data.get("vitrines") or {}).get("foco"), 400)
    take("vitrines", "foco", foco, len(foco) >= 20 and _mentions(foco, concepts))
    # perguntas: de 2 a 4, cada uma com um conceito (uma pergunta genérica escolheria qualquer trecho)
    raw_q = (data.get("perguntas") or {}).get("lista")
    qs = [q for q in (_clean(x, 300) for x in (raw_q if isinstance(raw_q, list) else [])) if len(q) >= 12
          and _mentions(q, concepts)]
    qs = list(dict.fromkeys(qs))[:MAX_QUESTIONS]
    take("perguntas", "lista", qs, len(qs) >= 2)
    # lentes: só num conceito com recorte (área, contexto, pergunta); vazias, os blocos seguem como sempre
    if plan.get("tipo") in LENS_KINDS and not pair_parts:
        raw_b = data.get("blocos") or {}
        lenses = {k: v for k in LENS_BLOCKS if 15 <= len(v := _clean(raw_b.get(k), 300))}
        take("blocos", "lentes", lenses, bool(lenses))
    # cards pulados: só os de SKIPPABLE, cada um com o motivo
    raw_s = (data.get("cards") or {}).get("pular")
    skip = [{"card": x["card"], "motivo": m} for x in (raw_s if isinstance(raw_s, list) else [])
            if isinstance(x, dict) and x.get("card") in SKIPPABLE and len(m := _clean(x.get("motivo"), 240)) >= 10]
    skip = list({x["card"]: x for x in skip}.values())[:MAX_SKIP]
    take("cards", "pular", skip, bool(skip))
    if accepted:
        out["fonte"] = "diretor"
    return out


def direct(plan: dict[str, Any], typed: str, base: dict[str, Any], pair_parts: list[str], *,
           trace: list[dict[str, Any]] | None = None, cache: str = "use", model: str = MODEL,
           effort: str = EFFORT) -> dict[str, Any]:
    """O diretor por cima da tabela, com os vizinhos reais de cada conceito; com falha da IA, a tabela (com `erro`)."""
    t0 = time.perf_counter()
    near = neighbors(list(plan.get("conceitos") or []) or pair_parts)
    near_ms = round(1000 * (time.perf_counter() - t0))
    try:
        raw = ms.llm(SYSTEM, _user(typed, plan, base, near), model=model, effort=effort, verbosity="low",
                     rag=False, trace=trace, hedge_after=15, response_schema=SCHEMA, cache=cache)
        out = review(json.loads(raw), base, plan, near, pair_parts)
    except Exception as exc:  # noqa: BLE001 — sem o diretor, valem as regras
        log.warning("Orquestrador: diretor indisponível", exc_info=True)
        out = {**base, "erro": str(exc)[:200]}
    out["modelo"], out["vizinhosMs"] = model, near_ms
    return out
