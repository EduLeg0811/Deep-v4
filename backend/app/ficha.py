"""Ficha do trecho (ADR 0004, seção 8a; ADR 0005): uma passada na Decisions no lugar de cinco.

A entrada tem duas mensagens: `developer`, a parte fixa da pesquisa (régua, catálogo com as fronteiras e o sentido do
conceito, acima dos 1.024 tokens que a OpenAI guarda em cache, sob a mesma `prompt_cache_key`), e `user`, o trecho (ou
um grupo pequeno, `por_req`). As perguntas são as mesmas para todo trecho:

- `r` relevância (`score` 0–4, a régua de `backend/tools/rotular_ia.py`);
- `d` define o PRÓPRIO conceito (`predicate`);
- `b` a que bloco serve principalmente (`choice` entre os blocos e «nenhum»: a distribuição inteira);
- `t` o tipo de item (`choice`);
- `s` a nota de 0 a 10 nos blocos escolhidos de antemão (`k_vet` mais próximos pelos vetores, U10; ou todos);
- `x` (1.6.003, na 1ª etapa) a nota de 0 a 4 em cada bloco relacional pedido (Desambiguação, Antonimologia,
  Autopesquisa): a ficha é a única leitura da canônica, e a base desses blocos sai destas notas (`bloco.bases_relacionais`).

Os blocos a pontuar não podem depender da escolha `b` (decisões dependentes exigem outra requisição): vêm dos vetores
— o do trecho contra o da frase de escopo de cada bloco. O cosseno do trecho com o sentido (`simSentido`) vai junto,
como sinal (U7). Nada aqui muda a pesquisa: quem chama só registra.
"""
from __future__ import annotations

import contextvars
import json
import re
import time
from typing import Any

import numpy as np

from . import mainserver as ms
from .catalogo import BLOCOS, VERSAO
from .config import usage_cost
from .rerank import _excerpt

REL_LEVELS = [
    {"label": "0", "description": "não fala do conceito"},
    {"label": "1", "description": "só cita o termo de passagem, ou trata de outro conceito de nome parecido"},
    {"label": "2", "description": "relação clara com o conceito (um vizinho, uma parte, um efeito), sem dizer nada próprio dele"},
    {"label": "3", "description": "diz algo substantivo sobre o conceito, embora o assunto principal seja outro"},
    {"label": "4", "description": "o trecho é sobre o conceito (o conceito é o assunto principal)"},
]
BLOCK_LEVELS = [
    {"label": "0", "description": "nada deste aspecto"},
    {"label": "1", "description": "toca o aspecto de passagem"},
    {"label": "2", "description": "sugere algo do aspecto sobre o conceito"},
    {"label": "3", "description": "diz algo deste aspecto sobre o conceito"},
    {"label": "4", "description": "diz e explica algo deste aspecto sobre o conceito"},
]
TIPOS = ("definicao", "descricao", "orientacao", "interpretacao", "nenhum")
NENHUM = "nenhum"
K_VET = 4
SENSE_CHARS = 2500
EMBED_CHARS = 1800

FIXA = """Você avalia trechos do corpus da Conscienciologia para uma pesquisa sobre o CONCEITO «{termo}». Seja estrito e
fiel ao que o trecho DIZ sobre o conceito, não ao que ele só sugere. Cada pergunta indica o trecho pelo número [n].

SENTIDO DE REFERÊNCIA (definições do próprio corpus; com mais de uma acepção, vale qualquer uma):
{sentido}

RELEVÂNCIA — o trecho trata do CONCEITO?
4 = o trecho é sobre o conceito (o conceito é o assunto principal);
3 = diz algo substantivo sobre o conceito, embora o assunto principal seja outro;
2 = tem relação clara com o conceito (um vizinho, uma parte, um efeito), mas não diz nada próprio dele;
1 = só cita o termo de passagem, ou trata de um conceito diferente com nome parecido;
0 = não fala do conceito.
Um trecho que define OUTRO conceito só passa de 2 se disser algo substantivo do conceito estudado.

DEFINIÇÃO — o trecho define o PRÓPRIO conceito (diz o que ele é). Definir um derivado, uma locução ou um vizinho não conta.

BLOCOS — cada bloco é uma seção da pesquisa; um trecho serve a um bloco quando diz algo específico daquele aspecto
SOBRE O CONCEITO. «nenhum» quando não serve a bloco algum. Catálogo (id — pergunta: fronteira):
{catalogo}

TIPO DE ITEM que o trecho sustenta: definicao (diz o que é), descricao (como é, como funciona), orientacao (o que fazer,
como aplicar), interpretacao (exige inferência além do que o trecho diz), nenhum (não serve à pesquisa)."""


def _niveis(*descs: str) -> list[dict[str, str]]:
    return [{"label": str(i), "description": d} for i, d in enumerate(descs)]


# Os blocos relacionais: a ficha quase não os marca pela pergunta «a que bloco serve», então cada um tem perguntas
# próprias (vale a maior nota), feitas na 1ª etapa a todos os trechos das camadas que ele aceita. Até a 1.6.002, numa
# segunda passada da Decisions (a triagem temática), com escala de 0 a 10.
RELACIONAIS: dict[str, dict[str, Any]] = {
    "desambiguacao": {
        "perguntas": ["o trecho DISTINGUE «{termo}» de outro termo ou noção com que se confunde (diz a diferença, o que "
                      "não é, ou compara os dois)?",
                      "o trecho separa o sentido técnico de «{termo}» no corpus do sentido comum da palavra?",
                      "o trecho aproxima «{termo}» de um conceito ou fenômeno vizinho (o veículo que o contém, a "
                      "faculdade que exerce, o fenômeno que produz, a condição em que aparece) e diz o que os separa?"],
        "niveis": _niveis("nenhum contraste", "menciona outro termo, sem comparar", "contraste implícito",
                          "diferença dita", "critério de distinção explícito"),
        "camadas": ("nucleo", "familia", "sinonimos"),
    },
    "antonimologia": {
        "perguntas": ["o trecho aponta o OPOSTO de «{termo}» (a noção contrária, o avesso) ou algo que o BLOQUEIA "
                      "(impede, atrasa, desvia ou combate: trafar, erro, condição, força)?"],
        "niveis": _niveis("nenhum", "oposição só sugerida", "contraponto implícito", "oposição dita",
                          "antagonismo nomeado e explicado"),
        "camadas": ("nucleo", "familia", "sinonimos"),
    },
    "autopesquisa": {
        "perguntas": ["o trecho apresenta PERGUNTA DE AUTOPESQUISA, critério diagnóstico, indicador de autavaliação, "
                      "questionamento conscienciométrico ou parâmetro prático para a conscin aferir a própria vivência "
                      "quanto a «{termo}»?"],
        "niveis": _niveis("nenhum indicador", "conselho genérico", "critério implícito",
                          "indicador ou critério diagnóstico explícito", "pergunta ou parâmetro de autopesquisa claro"),
        "camadas": ("nucleo", "familia", "sinonimos"),
    },
}


def relacionais_do_trecho(layer: str | None, pedidos: list[str]) -> list[str]:
    """Os blocos relacionais pedidos que aceitam a camada do trecho (sem camada: o núcleo)."""
    return [b for b in pedidos if b in RELACIONAIS and (layer or "nucleo") in RELACIONAIS[b]["camadas"]]


def _slug(text: str) -> str:
    return re.sub(r"[^\w]+", "-", text.lower()).strip("-")[:40]


def parte_fixa(termo: str, sentido: str) -> str:
    cat = "\n".join(f"- {b.id} — {b.responde} {b.fronteira}" for b in BLOCOS)
    return (FIXA.replace("{termo}", termo).replace("{sentido}", (sentido or "(não informado)").strip()[:SENSE_CHARS])
            .replace("{catalogo}", cat))


def cache_key(termo: str) -> str:
    return f"ficha:{VERSAO}:{_slug(termo)}"[:64]


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


def prototipos(termo: str, sentido: str) -> tuple[np.ndarray, np.ndarray]:
    """O vetor do sentido (o centro do conceito, U7) e o de cada bloco (a frase de escopo), na ordem de BLOCOS."""
    vecs = ms.embed([(sentido or termo).strip()[:EMBED_CHARS]] + [b.escopo_de(termo) for b in BLOCOS])
    return _unit(vecs[0]), np.stack([_unit(v) for v in vecs[1:]])


def vetores(textos: list[str], termo: str = "", refs: list[tuple[str, int] | None] | None = None) -> np.ndarray:
    """O vetor de cada trecho: reaproveita `/api/semantic/vectors` (custo zero) quando `refs` traz `(indexId, row)`,
    com fallback em `ms.embed` apenas para os trechos sem vetor pré-computado."""
    out: list[np.ndarray | None] = [None] * len(textos)
    if refs:
        valid = [(i, r) for i, r in enumerate(refs[:len(textos)]) if r and r[0] and r[1] is not None]
        if valid:
            try:
                got = ms.vectors([r for _, r in valid], row_base="lexical")
                for i, (src, row) in valid:
                    vec = got.get((str(src).lower(), int(row))) if isinstance(got, dict) else None
                    if vec is not None:
                        out[i] = _unit(vec)
            except Exception:  # noqa: BLE001 — fallback transparente para embed
                pass
    missing = [i for i, v in enumerate(out) if v is None]
    if missing:
        embedded = ms.embed([_excerpt(textos[i], termo)[:EMBED_CHARS] or "." for i in missing])
        for i, v in zip(missing, embedded):
            out[i] = _unit(v)
    return np.stack([v for v in out if v is not None])


def _perguntas(n: int, blocos: list[str] | None, relac: list[str] | tuple[str, ...] = (), termo: str = "",
               lentes: dict[str, str] | None = None, *, definicao: bool = True,
               incluir_rel: bool = True) -> list[dict[str, Any]]:
    """As perguntas de um trecho; `blocos=None`: só relevância e definição (a 1ª etapa, ADR 0004 fase 3), mais as dos
    blocos relacionais `relac` (com a lente da pesquisa, quando há)."""
    p = f"Trecho [n={n}]: "
    qs: list[dict[str, Any]] = []
    if incluir_rel:
        qs.append({"type": "score", "name": f"r{n}", "levels": REL_LEVELS, "instructions": p + "o trecho trata do CONCEITO?"})
    if definicao:
        qs.append({"type": "predicate", "name": f"d{n}",
                   "instructions": p + "o trecho define o PRÓPRIO conceito (diz o que ele é)? Definir um derivado, uma locução ou "
                                       "um vizinho não conta."})
    for bid in relac:
        spec = RELACIONAIS[bid]
        lente = ((lentes or {}).get(bid) or "").strip()
        for i, q in enumerate(spec["perguntas"]):
            qs.append({"type": "score", "name": f"x{n}_{bid}_{i}", "levels": spec["niveis"],
                       "instructions": p + q.replace("{termo}", termo or "o conceito")
                       + (f" Nesta pesquisa: {lente}" if lente else "")})
    if blocos is None:
        return qs
    qs += [
        {"type": "choice", "name": f"b{n}",
         "instructions": p + "a que bloco o trecho serve PRINCIPALMENTE, por dizer algo específico daquele aspecto "
                             "sobre o conceito? «nenhum» se não serve a bloco algum.",
         "choices": [{"value": b.id} for b in BLOCOS] + [{"value": NENHUM}]},
        {"type": "choice", "name": f"t{n}", "instructions": p + "que tipo de item o trecho sustenta?",
         "choices": [{"value": t} for t in TIPOS]},
    ]
    by_id = {b.id: b for b in BLOCOS}
    for bid in blocos:
        qs.append({"type": "score", "name": f"s{n}_{bid}", "levels": BLOCK_LEVELS,
                   "instructions": p + f"bloco {bid}. {by_id[bid].pergunta}"})
    return qs


def _dist(ans: dict[str, Any]) -> dict[str, float]:
    return {str(p["value"]): round(float(p["probability"]), 4) for p in ans.get("probabilities") or []
            if isinstance(p.get("probability"), (int, float))}


def _score(ans: dict[str, Any], top: int) -> float | None:
    s = ans.get("score")
    return float(s) if isinstance(s, (int, float)) and 0 <= s <= top else None


@ms.decision_stage("ficha", budget=30)
def ficha(termo: str, sentido: str, trechos: list[dict[str, Any]], *, por_req: int = 5, k_vet: int | None = K_VET,
          vecs: np.ndarray | None = None, timeout: float = 30, workers: int = 8, blocos: bool = True,
          relac: dict[Any, list[str]] | None = None, lentes: dict[str, str] | None = None,
          definicao: bool = True, entrada_estavel: bool = False,
          sem_rel: set[Any] | None = None) -> dict[str, Any]:
    """`trechos`: [{"n", "text", "source"?, "title"?}]. `k_vet=None`: nota em todos os blocos (sem o pré-filtro).
    `blocos=False`: só relevância e definição, sem vetores (a 1ª etapa; os blocos vão a `blocos_llm`). `relac`: n → os
    blocos relacionais a pontuar naquele trecho (a nota, de 0 a 4, vai em `relac` da ficha; vale a maior das perguntas).
    `sem_rel`: conjunto de `n` cuja relevância já veio avaliada da Entrada (E2: pede só relacionais/definição).
    Devolve {"fichas": {n: {...}}, "stats": {...}}; um grupo que falha fica de fora (vai em `stats.falhas`)."""
    t0 = time.perf_counter()
    ids = [b.id for b in BLOCOS]
    escolhidos: dict[Any, list[str] | None] = {t["n"]: None for t in trechos}
    skip_rel = sem_rel or set()
    sims = sim_sent = None
    if blocos:
        centro, protos = prototipos(termo, sentido)
        if vecs is None:
            refs = [(str(t["indexId"]), int(t["row"]))
                    if t.get("indexId") and isinstance(t.get("row"), int) else None for t in trechos]
            vecs = vetores([str(t.get("text") or "") for t in trechos], termo, refs=refs)
        sims = vecs @ protos.T  # trecho × bloco
        sim_sent = vecs @ centro
        for i, t in enumerate(trechos):
            order = np.argsort(-sims[i])
            escolhidos[t["n"]] = [ids[j] for j in (order[:k_vet] if k_vet else order)]
    fixa = parte_fixa(termo, sentido)
    if entrada_estavel:
        fixa = fixa.replace("Cada pergunta indica o trecho pelo número [n].", "Cada pergunta indica o seu material [P#].")
    key = cache_key(termo)
    grupos = [trechos[i:i + max(1, por_req)] for i in range(0, len(trechos), max(1, por_req))]
    calls: list[dict[str, Any]] = []

    def um(grupo: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        user = "\n\n".join(
            f"TRECHO [n={t['n']}]" + (f" ({' · '.join(str(x) for x in (t.get('source'), t.get('title')) if x)})"
                                      if t.get("source") or t.get("title") else "")
            + f"\n{_excerpt(str(t.get('text') or ''), termo)}" for t in grupo)
        qs = []
        passages = {}
        for t in grupo:
            local = _perguntas(t["n"], escolhidos[t["n"]], (relac or {}).get(t["n"]) or (),
                               termo, lentes, definicao=definicao, incluir_rel=t["n"] not in skip_rel)
            if entrada_estavel:
                extract = _excerpt(str(t.get("text") or ""), termo)
                for q in local:
                    q["instructions"] = q["instructions"].partition(": ")[2]
                    passages[q["name"]] = extract
            qs.extend(local)
        if not qs:
            return []
        messages = [{"role": "developer", "content": fixa}]
        if not entrada_estavel:
            messages.append({"role": "user", "content": user})
        try:
            return ms.decide(messages, qs, timeout=timeout, cache_key=key, **({"passages": passages} if passages else {}))
        except Exception:  # noqa: BLE001 — um grupo que falha só fica de fora
            return None

    def run() -> list[list[dict[str, Any]] | None]:
        ms.track_decisions(calls)
        # a primeira sozinha grava a parte fixa no cache da OpenAI; as outras, em paralelo, já a leem de lá
        first = [um(grupos[0])] if grupos else []
        with ms.ContextPool(max(1, workers)) as pool:
            return first + list(pool.map(um, grupos[1:]))

    got = contextvars.copy_context().run(run)
    outer = ms.decisions_log()
    if outer is not None:  # a Decisions da ficha também entra no custo da pesquisa (até a 1.5.049, só aqui)
        outer.extend(calls)
    pos = {t["n"]: i for i, t in enumerate(trechos)}
    fichas: dict[Any, dict[str, Any]] = {}
    falhas = 0
    for grupo, answers in zip(grupos, got):
        if answers is None:
            falhas += len(grupo)
            continue
        by = {a.get("name"): a for a in answers if isinstance(a, dict)}
        for t in grupo:
            n = t["n"]
            i = pos[n]
            rel_score = _score(by.get(f"r{n}") or {}, 4)
            if rel_score is None and n not in skip_rel:
                falhas += 1
            fichas[n] = {"rel": rel_score, "def": (by.get(f"d{n}") or {}).get("probability")}
            notas_x = {}
            for bid in (relac or {}).get(n) or ():
                xs = [s for i in range(len(RELACIONAIS[bid]["perguntas"]))
                      if (s := _score(by.get(f"x{n}_{bid}_{i}") or {}, 4)) is not None]
                if xs:
                    notas_x[bid] = max(xs)
            if notas_x:
                fichas[n]["relac"] = notas_x
            if sims is not None and sim_sent is not None:
                fichas[n].update(
                    blocos=_dist(by.get(f"b{n}") or {}), tipo=_dist(by.get(f"t{n}") or {}),
                    notas={bid: (None if (s := _score(by.get(f"s{n}_{bid}") or {}, 4)) is None else round(s * 2.5, 2))
                           for bid in escolhidos[n] or []},
                    vet={ids[j]: round(float(sims[i, j]), 4) for j in range(len(ids))},
                    simSentido=round(float(sim_sent[i]), 4))
    tok = {"inputTokens": 0, "cachedTokens": 0, "cacheWriteTokens": 0}
    for c in calls:
        for k in tok:
            tok[k] += int((c.get("tokens") or {}).get(k) or 0)
    stats = {"trechos": len(trechos), "porReq": por_req, "kVet": k_vet if blocos else None, "blocos": blocos, "requisicoes": len(grupos), "falhas": falhas,
             "perguntas": sum(c.get("n") or 0 for c in calls), "ms": round((time.perf_counter() - t0) * 1000),
             "maiorEsperaMs": max((c.get("ms") or 0 for c in calls), default=0), **tok,
             "cacheRate": round(tok["cachedTokens"] / tok["inputTokens"], 3) if tok["inputTokens"] else 0.0,
             "custoUsd": round(usage_cost("gpt-6-luna", tok), 5),
             "versao": VERSAO}
    return {"fichas": fichas, "stats": stats}


# -- 2ª etapa: os blocos por um LLM com a régua escrita (a Decisions não os separa bem: reports/ficha_sombra_2026-11) --
BLOCOS_MODEL = "gpt-6.1-terra"
BLOCOS_EFFORT = "low"
BLOCOS_LOTE = 10
BLOCOS_SYSTEM = """Você classifica trechos do corpus da Conscienciologia nos blocos de uma pesquisa sobre o CONCEITO
«{termo}». Os trechos já foram julgados relevantes para o conceito. Seja estrito e fiel ao que o trecho DIZ.

SENTIDO DE REFERÊNCIA:
{sentido}

Para cada trecho:
1. "blocos" (0 a 3, do mais ao menos forte): em que bloco você poria o trecho, porque ele diz algo específico daquele
   aspecto SOBRE O CONCEITO. Lista vazia se não serve a nenhum. Catálogo (id: fronteira):
{catalogo}
   Se o trecho nomeia uma estrutura (técnica, protocolo ou classificação), priorize o bloco que explica o todo
   e sua ligação com o conceito. Uma etapa, instrumento ou tipo é evidência da estrutura que a fonte lhe atribui.
2. "tipo": o item que o trecho sustenta no bloco principal: "definicao" (diz o que é), "descricao" (como é, como
   funciona), "orientacao" (o que fazer, como aplicar), "interpretacao" (exige inferência além do que o trecho diz) ou
   "nenhum".

Responda só o JSON pedido, um item por trecho, na ordem dada, com o mesmo "n"."""


def _blocos_schema(ids: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["itens"],
            "properties": {"itens": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["n", "blocos", "tipo"],
                "properties": {"n": {"type": "integer"},
                               "blocos": {"type": "array", "maxItems": 3,
                                          "items": {"type": "string", "enum": ids or [b.id for b in BLOCOS]}},
                               "tipo": {"type": "string", "enum": list(TIPOS)}}}}}}


def blocos_llm(termo: str, sentido: str, trechos: list[dict[str, Any]], *, model: str = BLOCOS_MODEL,
               effort: str = BLOCOS_EFFORT, lote: int = BLOCOS_LOTE, workers: int = 6,
               ids: list[str] | None = None, cache: str = "use") -> dict[str, Any]:
    """A 2ª etapa: os blocos (até 3) e o tipo de cada trecho, por um LLM com a régua do juiz e o catálogo.
    Devolve {"blocos": {n: {"blocos", "tipo"}}, "stats": {...}}; um lote que falha fica de fora."""
    t0 = time.perf_counter()
    cat_blocos = [b for b in BLOCOS if not ids or b.id in ids]  # fase 6: só os blocos que o planejador pede
    cat = "\n".join(f"   - {b.id}: {b.responde} {b.fronteira}" for b in cat_blocos)
    system = (BLOCOS_SYSTEM.replace("{termo}", termo).replace("{catalogo}", cat)
              .replace("{sentido}", (sentido or "(não informado)").strip()[:SENSE_CHARS]))
    schema = _blocos_schema([b.id for b in cat_blocos])
    lotes = [trechos[i:i + max(1, lote)] for i in range(0, len(trechos), max(1, lote))]
    trace: list[dict[str, Any]] = ms.LocalTrace("ficha")

    def um(grupo: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        user = "\n\n".join(f"[n={t['n']}]\n{_excerpt(str(t.get('text') or ''), termo)}" for t in grupo)
        try:
            raw = ms.llm(system, f"CONCEITO: «{termo}»\n\nTRECHOS:\n\n{user}", model=model, effort=effort,
                         response_schema=schema, trace=trace, max_output_tokens=4000, cache=cache,
                         prompt_cache_key=f"blocos_llm:{VERSAO}:{_slug(termo)}"[:64])
            want = {t["n"] for t in grupo}
            return [x for x in json.loads(raw).get("itens") or [] if x.get("n") in want]
        except Exception:  # noqa: BLE001 — um lote que falha só fica de fora
            return None

    with ms.ContextPool(max(1, workers)) as pool:
        got = list(pool.map(um, lotes))
    out = {x["n"]: {"blocos": list(x.get("blocos") or []), "tipo": x.get("tipo")}
           for rows in got if rows for x in rows}
    tok = {k: sum(int(t.get(k) or 0) for t in trace)
           for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens")}
    stats = {"trechos": len(trechos), "lote": lote, "model": model, "catalogo": len(cat_blocos), "effort": effort, "chamadas": len(lotes),
             "falhas": sum(len(g) for g, r in zip(lotes, got) if r is None),
             "ms": round((time.perf_counter() - t0) * 1000), **tok, "custoUsd": round(usage_cost(model, tok), 5),
             "versao": VERSAO}
    return {"blocos": out, "stats": stats}
