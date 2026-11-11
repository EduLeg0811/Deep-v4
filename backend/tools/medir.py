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
from pathlib import Path
from typing import Any

API = "http://127.0.0.1:8021"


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
            "sistematizacao": bool(slot.get("sistematizacao"))}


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
    a = ap.parse_args()
    folder = Path(a.folder)
    folder.mkdir(parents=True, exist_ok=True)
    for q in a.queries:
        term, _, mode = q.partition("|")
        for k in range(1, a.repeat + 1):
            body: dict[str, Any] = {"term": term, "llmCache": a.cache}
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
            label = re.sub(r"[^\w]+", "_", q).strip("_") + (f"_{k}" if a.repeat > 1 else "")
            (folder / f"{label}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  {s['status']} · US$ {s['custo']['total']} · {s['wallSeconds']} s", flush=True)


if __name__ == "__main__":
    sys.exit(main())
