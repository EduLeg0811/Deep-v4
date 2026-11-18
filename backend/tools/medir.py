"""Medição de cards (ADR 0002, lote 0): roda pesquisas reais sem o cache e resume custo, tempo, bases e cards.

Uso (com o backend em http://127.0.0.1:8021 e o MainServer de pé):

    python backend/tools/medir.py reports/linha_base_2026-11-09 reurbex "consciência" "reurbex e recin|each"

Cada consulta gera <pasta>/<rótulo>.json com o resumo; os textos inteiros ficam em reports/<id da pesquisa>/result.json
(o resumo aponta o id). `--repeat N` roda cada consulta N vezes (a variação entre execuções).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

API = "http://127.0.0.1:8021"
# as abas escolhíveis (app.cards.ABAS_ESCOLHA), copiadas para a ferramenta não importar o backend
ABAS_ESCOLHA = ("dossie", "mapa", "caderno", "aprof", "inter", "sist", "neo", "cosmo", "verbetes", "pensatas", "grafo",
                "blocos")


def call(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"},
                                 method="POST" if body is not None else "GET")
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def card(m: dict[str, Any]) -> dict[str, Any]:
    text = m.get("content") or ""
    cites = sorted(set(re.findall(r"T\d+", " ".join(re.findall(r"\[(T\d+(?:,\s*T\d+)*)\]", text)))))
    return {"chars": len(text), "cited": len(cites), "note": m.get("note") or None, "error": m.get("error") or None,
            "weak": bool(m.get("thematicWeak")), "focus": len(m.get("focus") or []),
            **({"removed": m["synonymsRemoved"]} if m.get("synonymsRemoved") else {})}


_T = re.compile(r"\bT\d+\b")


def cites_in(obj: Any) -> set[str]:
    """Os [T#] citados em qualquer texto dentro de `obj` (o card, o dossiê, a Sistematização inteira)."""
    if isinstance(obj, str):
        return set(_T.findall(obj))
    if isinstance(obj, dict):
        return set().union(*(cites_in(v) for k, v in obj.items() if k not in ("focus", "citations")), set())
    if isinstance(obj, list):
        return set().union(*(cites_in(v) for v in obj), set())
    return set()


def origins(slot: dict[str, Any], canon: dict[str, Any]) -> dict[str, Any]:
    """ADR 0004, fase 0: os trechos citados por card de conteúdo, a sobreposição entre eles (comuns ÷ menor) e a
    origem (via) dos trechos na canônica e entre os citados."""
    via = {str(it.get("id")): str(it.get("via") or "?") for it in canon.get("items") or []}
    content: dict[str, set[str]] = {k: cites_in(v.get("content") or "") for k, v in (slot.get("modules") or {}).items()
                                    if isinstance(v, dict)}
    content["dossie"] = cites_in(slot.get("dossie") or "")
    content["sistematizacao"] = cites_in(slot.get("sistematizacao") or {})
    content = {k: v for k, v in content.items() if v}
    keys = sorted(content)
    overlap = {f"{a}~{b}": round(len(content[a] & content[b]) / min(len(content[a]), len(content[b])), 2)
               for i, a in enumerate(keys) for b in keys[i + 1:] if content[a] & content[b]}
    cited = set().union(*content.values(), set())
    count = lambda ids: dict(sorted(Counter(via.get(t, "?") for t in ids).items()))  # noqa: E731
    return {"citadosPorCard": {k: sorted(v, key=lambda t: int(t[1:])) for k, v in content.items()},
            "sobreposicao": dict(sorted(overlap.items(), key=lambda x: -x[1])),
            "origemCanonica": count(via), "origemCitados": count(cited)}


def blocos_summary(r: dict[str, Any]) -> dict[str, Any]:
    """ADR 0004, fase 4: por conceito e bloco, itens, [T#] citados, base, origens."""
    out: dict[str, Any] = {}
    for term, blocks in (r.get("blocos") or {}).items():
        out[term] = {bid: {"itens": len(b.get("itens") or []),
                           "citados": len({c for i in b.get("itens") or [] for c in i.get("citacoes") or []}),
                           "base": len(b.get("baseNova") or b.get("base") or []), "fraca": bool(b.get("fraca")),
                           "origens": b.get("origens"),
                           **({"vazio": b["meta"]["vazio"]} if (b.get("meta") or {}).get("vazio") else {})}
                     for bid, b in sorted(blocks.items())}
    return out


def concept(slot: dict[str, Any]) -> dict[str, Any]:
    canon = slot.get("canon") or {}
    st = canon.get("stats") or {}
    dossie = slot.get("dossie") or ""
    return {"bases": {"entrada": st.get("candidates"), "avaliados": st.get("rated"), "abaixoDoCorte": st.get("belowMin"),
                      "canonica": len(canon.get("items") or []), "geral": canon.get("geral"),
                      "compartilhados": st.get("shared")},
            "dossie": {"chars": len(dossie), "cited": len(set(re.findall(r"T\d+", dossie))),
                       "note": slot.get("dossieNote") or None},
            "cards": {k: card(v) for k, v in (slot.get("modules") or {}).items()},
            "sistematizacao": bool(slot.get("sistematizacao")),
            "cardRuns": slot.get("cardRuns"),
            **origins(slot, canon)}


def summary(job: dict[str, Any], wall: float) -> dict[str, Any]:
    r = job.get("result") or {}
    llm = r.get("llm") or {}
    out: dict[str, Any] = {
        "id": job["id"], "term": job["term"], "version": job.get("version"), "status": job.get("status"),
        "error": job.get("error"), "wallSeconds": round(wall),
        "steps": {s["id"]: {"status": s.get("status"), "ms": s.get("ms")} for s in job.get("steps") or []},
        "custo": {"total": llm.get("cost"), "porEtapa": {k: round(v.get("cost") or 0, 4)
                                                         for k, v in (llm.get("byStep") or {}).items()},
                  "chamadas": llm.get("calls"), "doCache": llm.get("cachedCalls")},
        "decisions": r.get("decisions"), "citacoes": r.get("citationStats"),
        "avisos": r.get("warnings"),
        # ADR 0004, fase 3: a ficha do trecho em sombra (resumo e custo por conceito; os trechos ficam no result)
        "blocos": blocos_summary(r) or None, "blocosNovos": r.get("blocosNovos"),
        "sinteses": {t: {c: {k: v.get(k) for k in ("citacoes", "removidas", "custoUsd", "ms", "nota", "erro")}
                         for c, v in cs.items()} for t, cs in (r.get("sinteses") or {}).items()} or None,
        "sombra": {t: ({k: v for k, v in x.items() if k != "trechos"} if isinstance(x, dict) else x)
                   for t, x in ((r.get("sombra") or {}).get("ficha") or {}).items()} or None,
    }
    if r.get("parts"):
        out["conceitos"] = {p["term"]: concept(p) for p in r["parts"]}
        rel = r.get("relation") or {}
        out["relacao"] = {"canonica": len((rel.get("canon") or {}).get("items") or []),
                          "dossie": len(rel.get("dossie") or "")}
    else:
        out["conceitos"] = {job["term"]: concept({**r, "term": job["term"]})}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("queries", nargs="+", help='consulta, ou "consulta|each" / "consulta|relation"')
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--cache", action="store_true", help="usar o cache do LLM e da Decisions (custo e tempo irreais)")
    ap.add_argument("--sem-sombra", action="store_true", help="sem a ficha do trecho em sombra (ADR 0004, fase 3)")
    ap.add_argument("--cards", default="", help="cards de blocos, separados por vírgula (ADR 0004, fase 6)")
    ap.add_argument("--rotulo", default="", help="sufixo do rótulo de cada consulta")
    a = ap.parse_args()
    folder = Path(a.folder)
    folder.mkdir(parents=True, exist_ok=True)
    for q in a.queries:
        term, _, mode = q.partition("|")
        for k in range(1, a.repeat + 1):
            # todas as abas (1.5.039: o padrão deixa a Compreensão, as Interrelações e outras de fora)
            body: dict[str, Any] = {"term": term, "llmCache": a.cache, "tabs": list(ABAS_ESCOLHA),
                                    "fichaSombra": not a.sem_sombra, "blocosNovos": not a.sem_sombra}
            if a.cards:
                body["cardsBlocos"] = a.cards.split(",")
            if mode:
                body["multiMode"] = mode
            t0 = time.time()
            jid = call("/api/research", body).get("id")
            print(f"{q} #{k}: {jid}", flush=True)
            while True:
                time.sleep(10)
                job = call(f"/api/research/{jid}")
                if job.get("status") in ("done", "error", "cancelled"):
                    break
            s = summary(job, time.time() - t0)
            label = re.sub(r"[^\w]+", "_", q).strip("_") + (f"_{k}" if a.repeat > 1 else "") + a.rotulo
            (folder / f"{label}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
            if (job.get("result") or {}).get("sombra"):  # os trechos da sombra, à parte (o resumo vai no arquivo acima)
                (folder / f"{label}.sombra.json").write_text(
                    json.dumps(job["result"]["sombra"], ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  {s['status']} · US$ {s['custo']['total']} · {s['wallSeconds']} s", flush=True)


if __name__ == "__main__":
    sys.exit(main())
