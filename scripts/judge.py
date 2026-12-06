"""Juiz cego: compara, termo a termo, os textos de duas rodadas do banco de comparação (scripts/benchmark.py).

Para cada termo, o juiz (config.REFERENCIA_MODEL, esforço alto) recebe os trechos da base canônica e os dois textos, sem saber de
que rodada vem cada um, e dá nota de 1 a 10 a cada critério. Cada par é julgado duas vezes, com a ordem trocada, para
anular a preferência pela posição; vale a média. `--what cards` julga os cards sobre o conceito juntos, não a
compreensão.

    python scripts/judge.py r-a r-c              # a compreensão
    python scripts/judge.py r-c r-d --what cards  # os cards sobre o conceito

Grava benchmarks/juiz_<a>__<b>_<what>.md. Precisa do MainServer no ar.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import mainserver as ms  # noqa: E402
from app.config import REFERENCIA_MODEL  # noqa: E402

OUT = ROOT / "benchmarks"
CARDS = ("sinonimia", "desambiguacao", "especialidades", "analogias_campos", "analogias_parafatos",
         "analogias_atributos", "analogias_antagonicos")
CRITERIA = {
    "fidelidade": "tudo o que afirma é sustentado pelos trechos citados; nada inventado",
    "profundidade": "capta o sentido técnico do termo no corpus, com nuance e precisão",
    "cobertura": "aproveita os aspectos relevantes da base, sem lacunas importantes",
    "concisao": "sem repetição entre itens nem itens vagos ou forçados",
    "coerencia": "as partes formam um todo coeso, com o mesmo eixo conceitual",
}
SYSTEM = ("Você é avaliador rigoroso de textos técnicos da Conscienciologia. Compara dois textos sobre o mesmo termo, "
          "cada qual com sua própria base de trechos do corpus, e responde só em JSON.")


def load(label: str) -> dict[str, dict[str, Any]]:
    out = {}
    for f in (OUT / label).glob("*.json"):
        if f.name == "summary.json" or f.name.endswith(".porteira.json"):
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        out[d["term"]] = d["result"]
    return out


def text_of(r: dict[str, Any], what: str) -> str:
    if r.get("blocos"):
        if what in ("sintese", "dossie"):
            summaries = [f"## {term}\n{s['texto']}" for term, cards in (r.get("sinteses") or {}).items()
                         if (s := cards.get("sintese") or {}).get("texto")]
            if summaries:
                return "\n\n".join(summaries)
        return "\n\n".join(f"## {term} · {b.get('nome') or bid}\n" + "\n".join(
            f"- {it['titulo']}: {it['texto']}" for it in b["itens"])
            for term, blocks in r["blocos"].items() for bid, b in blocks.items() if b.get("itens"))
    if what in ("sintese", "dossie"):
        return r.get("dossie") or ""
    mods = r.get("modules") or {}
    return "\n\n".join(f"## {mods[k].get('label') or k}\n{mods[k].get('content') or ''}" for k in CARDS if k in mods)


def base_of(r: dict[str, Any], limit: int = 400000) -> str:
    concepts = [r, *(r.get("parts") or []), r.get("relation") or {}]
    items = {x["id"]: x for c in concepts for x in (c.get("canon") or {}).get("items") or [] if x.get("id")}
    items.update({x["id"]: x for x in r.get("citations") or [] if x.get("id")})
    text = "\n\n".join(f"[{cid}] {x.get('source', '')}: {x.get('text', '')}" for cid, x in items.items())
    return text[:limit]


def ask(term: str, base1: str, first: str, base2: str, second: str) -> dict[str, Any]:
    crit = "\n".join(f"- {k}: {v}" for k, v in CRITERIA.items())
    user = (f"TERMO: {term}\n\nBASE DO TEXTO 1:\n{base1}\n\n=== TEXTO 1 ===\n{first}\n\n"
            f"BASE DO TEXTO 2:\n{base2}\n\n=== TEXTO 2 ===\n{second}\n\nCRITÉRIOS (nota de 1 a 10 para cada texto):\n{crit}\n\n"
            'Responda só com JSON: {"texto1": {"<critério>": nota, ...}, "texto2": {...}, "melhor": "1" | "2" | '
            '"empate", "motivo": "<uma ou duas frases>"}')
    raw = ms.llm(SYSTEM, user, model=REFERENCIA_MODEL, effort="high", rag=False, hedge_after=None, cache="refresh")
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0)) if m else {}


def judge_term(term: str, ra: dict[str, Any], rb: dict[str, Any], what: str) -> dict[str, Any]:
    a, b = text_of(ra, what), text_of(rb, what)
    base_a, base_b = base_of(ra), base_of(rb)
    with ThreadPoolExecutor(2) as ex:
        ab, ba = ex.submit(ask, term, base_a, a, base_b, b), ex.submit(ask, term, base_b, b, base_a, a)
        ab, ba = ab.result(), ba.result()
    score = {}
    for side, (x1, x2) in {"a": (ab.get("texto1", {}), ba.get("texto2", {})),
                           "b": (ab.get("texto2", {}), ba.get("texto1", {}))}.items():
        score[side] = {k: round((float(x1.get(k, 0)) + float(x2.get(k, 0))) / 2, 1) for k in CRITERIA}
    wins = {"a": 0, "b": 0, "empate": 0}
    for res, flip in ((ab, False), (ba, True)):
        w = str(res.get("melhor", "empate"))
        wins["empate" if w not in ("1", "2") else ("a" if (w == "1") != flip else "b")] += 1
    return {"term": term, "score": score, "wins": wins, "motivos": [ab.get("motivo", ""), ba.get("motivo", "")],
            "chars": [len(a), len(b)]}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--what", choices=["sintese", "blocos", "dossie", "cards"], default="sintese")
    args = p.parse_args()
    A, B = load(args.a), load(args.b)
    terms = [t for t in A if t in B]
    with ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(lambda t: judge_term(t, A[t], B[t], args.what), terms))
    what = {"sintese": "síntese", "blocos": "blocos", "dossie": "dossiê", "cards": "cards"}[args.what]
    lines = [f"# Juiz cego: {args.a} × {args.b} ({what})", "",
             "Notas de 1 a 10 (média das duas ordens); «vitórias» conta as duas ordens.", "",
             "| termo | " + " | ".join(CRITERIA) + " | média | vitórias a/b/empate | caracteres |",
             "|" + "---|" * (len(CRITERIA) + 4)]
    tot = {"a": [], "b": []}
    for r in rows:
        ma = sum(r["score"]["a"].values()) / len(CRITERIA)
        mb = sum(r["score"]["b"].values()) / len(CRITERIA)
        tot["a"].append(ma)
        tot["b"].append(mb)
        cells = [f"{r['score']['a'][k]} → {r['score']['b'][k]}" for k in CRITERIA]
        lines.append(f"| {r['term']} | " + " | ".join(cells) + f" | {ma:.1f} → {mb:.1f} | "
                     f"{r['wins']['a']}/{r['wins']['b']}/{r['wins']['empate']} | {r['chars'][0]} → {r['chars'][1]} |")
    if rows:
        lines += ["", f"**Média geral:** {args.a} {sum(tot['a']) / len(rows):.2f} · {args.b} {sum(tot['b']) / len(rows):.2f}", ""]
    lines += ["## Motivos", ""]
    for r in rows:
        lines += [f"**{r['term']}**", ""] + [f"- {m}" for m in r["motivos"] if m] + [""]
    out = OUT / f"juiz_{args.a}__{args.b}_{args.what}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
