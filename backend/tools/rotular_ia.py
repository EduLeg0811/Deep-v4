"""Conjunto de referência rotulado por LLM (ADR 0004, fase 0): a régua escrita, o modelo mais forte, sem a nota.

Uso (com o MainServer de pé):

    python -X utf8 backend/tools/rotular_ia.py reports/referencia_2026-11 [--model MODELO] [--effort medium]

Para cada <conceito>.json da pasta (backend/tools/amostrar.py), grava <conceito>.ia.json com um rótulo por trecho:
relevância (0–4), definição, até 3 blocos, tipo de item e uma justificativa curta. O modelo vê o trecho inteiro, o
sentido de referência da pesquisa e o catálogo da ADR 0004, nunca a nota nem a origem do trecho. Os rótulos humanos
(<conceito>.labels.json) não são tocados. Lotes de BATCH trechos por chamada, em paralelo; o cache local do LLM faz
uma nova execução sair de graça.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import mainserver as ms  # noqa: E402
from app.config import PRICES, REFERENCIA_MODEL  # noqa: E402

BATCH = 5
WORKERS = 6

BLOCOS: list[tuple[str, str]] = [
    ("definologia", "o que o conceito é e para que serve (definição nuclear, papel teático)"),
    ("caracterologia", "traços próprios do conceito: qualificadores e funções constitutivas (permanentes)"),
    ("taxologia", "tipos, variantes, modalidades do conceito"),
    ("sinonimologia", "outros nomes do mesmo conceito"),
    ("desambiguacao", "noções vizinhas com que o conceito se confunde e o critério que as separa"),
    ("antonimologia", "o contrário, o avesso do conceito"),
    ("criteriologia", "condições e requisitos objetivos do conceito; bloqueios que não são traço da consciência"),
    ("efeitologia", "resultados e consequências do conceito (não o desenvolvimento de um traço da consciência)"),
    ("holossomatologia", "manifestação do conceito nos veículos: soma, energossoma, psicossoma, mentalsoma"),
    ("parafatologia", "fenômenos parapsíquicos e multidimensionais ligados ao conceito"),
    ("atributologia", "faculdades e traços da consciência que o conceito exige, mobiliza, desenvolve ou compromete "
                      "(inclusive o trafar que o bloqueia)"),
    ("paratecnologia", "técnicas e procedimentos ligados ao conceito"),
    ("exemplologia", "casos, fatos, personalidades e contextos concretos do conceito"),
    ("autopesquisa", "indicadores para a pessoa avaliar a si mesma quanto ao conceito"),
    ("terapeuticologia", "desvios, patologias, profilaxia e autoterapia ligados ao conceito"),
    ("cosmoeticologia", "valores, limites e qualificação cosmoética do conceito"),
    ("interassistenciologia", "assistência, tenepes e grupocarma ligados ao conceito"),
    ("relacoes", "rede do conceito com outros conceitos: parte de, causa, inclui, efeito de…"),
    ("campos", "especialidades da Conscienciologia (ou áreas externas) em que o conceito se situa"),
    ("historiologia", "como o termo nasceu e evoluiu no corpus"),
]
TIPOS = ("definicao", "descricao", "orientacao", "interpretacao", "nenhum")

SYSTEM = """Você rotula trechos do corpus da Conscienciologia para um conjunto de referência. Os rótulos calibram a
triagem automática de um sistema de pesquisa: seja estrito, consistente e fiel ao que o trecho DIZ.

O CONCEITO estudado é dado com o seu SENTIDO DE REFERÊNCIA (definições do próprio corpus). Quando o sentido traz mais
de uma acepção, vale qualquer uma delas.

Para cada trecho, responda:

1. "relevancia" (0 a 4): o trecho trata do CONCEITO?
   4 = o trecho é sobre o conceito (o conceito é o assunto principal);
   3 = diz algo substantivo sobre o conceito, embora o assunto principal seja outro;
   2 = tem relação clara com o conceito (um vizinho, uma parte, um efeito), mas não diz nada próprio dele;
   1 = só cita o termo de passagem, ou trata de um conceito diferente com nome parecido;
   0 = não fala do conceito.
   Um trecho que define OUTRO conceito (outro verbete) só passa de 2 se disser algo substantivo do conceito estudado.

2. "definicao" (true/false): o trecho define o PRÓPRIO conceito (diz o que ele é). Definir um derivado, uma locução
   ou um vizinho é false.

3. "blocos" (0 a 3, os principais, do mais ao menos forte): em que bloco você poria este trecho, porque ele diz algo
   específico daquele aspecto SOBRE O CONCEITO. Com relevância 0 ou 1, lista vazia. Catálogo (id: fronteira):
{catalogo}

4. "tipo": o item que o trecho sustenta no bloco principal: "definicao" (diz o que é), "descricao" (como é, como
   funciona), "orientacao" (o que fazer, como aplicar), "interpretacao" (exige inferência além do que o trecho diz) ou
   "nenhum" (relevância 0 ou 1).

5. "justificativa": até 25 palavras, o porquê da relevância e dos blocos.

Responda só o JSON pedido, um item por trecho, na ordem dada, com o mesmo "n"."""

SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["itens"],
    "properties": {"itens": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["n", "relevancia", "definicao", "blocos", "tipo", "justificativa"],
        "properties": {
            "n": {"type": "integer"},
            "relevancia": {"type": "integer", "enum": [0, 1, 2, 3, 4]},
            "definicao": {"type": "boolean"},
            "blocos": {"type": "array", "maxItems": 3, "items": {"type": "string", "enum": [k for k, _ in BLOCOS]}},
            "tipo": {"type": "string", "enum": list(TIPOS)},
            "justificativa": {"type": "string"},
        }}}},
}


def _blocos_novos() -> list[tuple[str, str]]:
    """--catalogo novo: as fronteiras do catálogo declarado (app/catalogo.py, fase 3); grava <conceito>.ia2.json."""
    from app.catalogo import BLOCOS as NOVOS
    return [(b.id, f"{b.responde} {b.fronteira}") for b in NOVOS]


def schema(blocos: list[tuple[str, str]]) -> dict[str, Any]:
    out = json.loads(json.dumps(SCHEMA))
    out["properties"]["itens"]["items"]["properties"]["blocos"]["items"]["enum"] = [k for k, _ in blocos]
    return out


def system_prompt(blocos: list[tuple[str, str]] | None = None) -> str:
    return SYSTEM.replace("{catalogo}", "\n".join(f"   - {k}: {d}" for k, d in (blocos or BLOCOS)))


def user_prompt(term: str, sense: str, items: list[dict[str, Any]]) -> str:
    parts = [f"CONCEITO: «{term}»", f"SENTIDO DE REFERÊNCIA:\n{sense or '(não informado)'}", "TRECHOS:"]
    for it in items:
        head = " · ".join(str(x) for x in (it.get("source"), it.get("title"), it.get("page") and f"p. {it['page']}")
                          if x)
        parts.append(f"[n={it['n']}] ({head})\n{it.get('text') or ''}")
    return "\n\n".join(parts)


def label_set(path: Path, model: str, effort: str, novo: bool = False, saida: str = "") -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items") or []
    batches = [items[i:i + BATCH] for i in range(0, len(items), BATCH)]
    trace: list[dict[str, Any]] = []
    blocos = _blocos_novos() if novo else BLOCOS
    system = system_prompt(blocos)
    sch = schema(blocos)

    def run(batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
        raw = ms.llm(system, user_prompt(data["term"], data.get("sense") or "", batch), model=model, effort=effort,
                     response_schema=sch, trace=trace, max_output_tokens=12000)
        got = json.loads(raw).get("itens") or []
        want = {it["n"] for it in batch}
        return [g for g in got if g.get("n") in want]

    with ThreadPoolExecutor(WORKERS) as pool:
        results = [r for rows in pool.map(run, batches) for r in rows]
    labels = {str(r["n"]): {"rel": r["relevancia"], "def": r["definicao"], "blocos": r["blocos"] or ["nenhum"],
                            "tipo": r["tipo"], "nota": r["justificativa"]} for r in results}
    price = PRICES.get(model, {})
    cost = sum((t.get("inputTokens") or 0) * price.get("input", 0) / 1e6
               + (t.get("outputTokens") or 0) * price.get("output", 0) / 1e6 for t in trace)
    out = {"term": data["term"], "model": model, "effort": effort, "costUsd": round(cost, 4),
           "missing": sorted({str(it["n"]) for it in items} - set(labels), key=int), "labels": labels}
    target = path.with_name(f"{path.stem}.{saida or ('ia2' if novo else 'ia')}.json")
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{data['term']}: {len(labels)}/{len(items)} rótulos · US$ {out['costUsd']} → {target}", flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--model", default=REFERENCIA_MODEL)
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--only", help="só este conceito (o nome do arquivo, sem .json)")
    ap.add_argument("--catalogo", choices=("antigo", "novo"), default="antigo")
    ap.add_argument("--saida", default="", help="sufixo do arquivo gravado (padrão: ia, ou ia2 com --catalogo novo)")
    a = ap.parse_args()
    for f in sorted(Path(a.folder).glob("*.json")):
        if f.name.count(".") > 1 or (a.only and f.stem != a.only):  # só <conceito>.json, nunca os rótulos
            continue
        label_set(f, a.model, a.effort, a.catalogo == "novo", a.saida)


if __name__ == "__main__":
    main()
