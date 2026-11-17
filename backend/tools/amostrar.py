"""Conjunto de referência (ADR 0004, fase 0): sorteia trechos de uma pesquisa guardada para o usuário rotular.

Uso:

    python backend/tools/amostrar.py reports/referencia_2026-11 <id da pesquisa> [--n 75] [--seed 17]

Lê reports/<id>/result.json (termo isolado: `result.canon`; «cada um»: a canônica de cada conceito) e grava
<pasta>/<conceito>.json com os trechos sorteados, em ordem embaralhada e sem a nota (para não influenciar o rótulo).
A nota, a origem e as notas por bloco ficam guardadas à parte, em `meta`, para a comparação depois.

Estratos (do total `n`): os três terços da canônica pela nota (alta, média, perto do corte) e os abaixo do corte;
os fixos (verbete, glossário) e os repetidos ficam de fora. Dentro de cada um, a busca semântica tem pelo menos um quarto das vagas quando há trechos dela.
"""
from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SHARES = (("alta", 0.27), ("media", 0.33), ("corte", 0.18), ("abaixo", 0.22))
SEM_SHARE = 0.25


def _slug(text: str) -> str:
    return re.sub(r"[^\w]+", "_", text.lower()).strip("_")


def _terciles(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """A canônica (sem os fixos) em três faixas pela nota: o terço de cima, o do meio e o perto do corte."""
    ranked = sorted((x for x in items if not x.get("pinned")), key=lambda x: -float(x.get("score") or 0))
    third = max(1, len(ranked) // 3)
    return {"alta": ranked[:third], "media": ranked[third:2 * third], "corte": ranked[2 * third:]}


def _pick(pool: list[dict[str, Any]], k: int, rnd: random.Random) -> list[dict[str, Any]]:
    sem = [x for x in pool if x.get("via") == "semantic"]
    rest = [x for x in pool if x.get("via") != "semantic"]
    k_sem = min(len(sem), max(round(k * SEM_SHARE), 0)) if sem else 0
    out = rnd.sample(sem, k_sem)
    out += rnd.sample(rest, min(len(rest), k - len(out)))
    if len(out) < k:  # completa com o que sobrou da semântica
        left = [x for x in sem if x not in out]
        out += rnd.sample(left, min(len(left), k - len(out)))
    return out


def sample(canon: dict[str, Any], n: int, rnd: random.Random) -> list[dict[str, Any]]:
    pool = _terciles(canon.get("items") or [])
    pool["abaixo"] = [x for x in canon.get("rated") or [] if x.get("status") == "abaixo"]
    picked: list[tuple[str, dict[str, Any]]] = []
    for name, share in SHARES:
        picked += [(name, x) for x in _pick(pool[name], round(n * share), rnd)]
    rnd.shuffle(picked)
    out = []
    for i, (name, x) in enumerate(picked, start=1):
        out.append({"n": i, "source": x.get("source"), "title": x.get("title"), "page": x.get("page"),
                    "text": x.get("text") or "",
                    "meta": {"estrato": name, "ref": x.get("id") or x.get("ref"), "via": x.get("via"),
                             "layer": x.get("layer"), "score": x.get("score"), "level": x.get("level"),
                             "aspect": x.get("aspect"), "blockScores": x.get("blockScores"),
                             "indexId": x.get("indexId"), "number": x.get("number")}})
    return out


def _sense(r: dict[str, Any]) -> str:
    """O sentido de referência que a pesquisa usou, para o rótulo ler o trecho na mesma acepção."""
    sense = r.get("sense")
    if isinstance(sense, dict):
        sense = sense.get("base") or ""
    return str(sense or "")[:2500]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("research")
    ap.add_argument("--n", type=int, default=75)
    ap.add_argument("--seed", type=int, default=17)
    a = ap.parse_args()
    job = json.loads((ROOT / "reports" / a.research / "result.json").read_text(encoding="utf-8"))
    r = job.get("result") or {}
    parts = r.get("parts") or [{**r, "term": job.get("term")}]
    folder = Path(a.folder)
    folder.mkdir(parents=True, exist_ok=True)
    for p in parts:
        term = str(p.get("term") or job.get("term"))
        canon = p.get("canon") or {}
        rnd = random.Random(f"{a.seed}:{term}")
        items = sample(canon, a.n, rnd)
        out = {"term": term, "research": a.research, "version": job.get("version"), "sense": _sense(p),
               "cut": canon.get("cut"), "items": items}
        path = folder / f"{_slug(term)}.json"
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{term}: {len(items)} trechos → {path}")


if __name__ == "__main__":
    main()
