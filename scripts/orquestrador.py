"""Orquestrador (backend/app/orchestrator.py): a tabela de regras × o diretor de IA, nas consultas do benchmark da
porteira (scripts/interpretacao.py), com o corpus real.

Para cada consulta com leitura: o que a tabela daria a cada aba, o que o diretor decidiu (e o que a conferência
aceitou), o tempo e os tokens do diretor. Grava benchmarks/orquestrador.md.
Uso: python scripts/orquestrador.py   (MainServer no ar)
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from app import interpret, orchestrator, speller  # noqa: E402
from app.config import PRICES  # noqa: E402
from interpretacao import CASES  # noqa: E402


def _parts(plan: dict) -> list[str]:
    return list(plan["conceitos"]) if plan["mode"] == "relation" else []


_review = orchestrator.review
_proposals: dict[str, dict] = {}


def _capture(data, base, plan, near, pair_parts):
    """Guarda o que o diretor propôs (antes da conferência), para separar o recusado do não proposto."""
    _proposals[plan["intencao"]] = {"data": data or {}, "near": near}
    return _review(data, base, plan, near, pair_parts)


orchestrator.review = _capture


def _verdict(key: str, b: dict, g: dict, prop: dict) -> str:
    """✓ o diretor mudou e passou; = igual à tabela; ✗ propôs e a conferência recusou; · não propôs."""
    if g.get("origem") == "diretor":
        return "=" if _what(b) == _what(g) else "✓"
    sent = (prop.get("data") or {}).get(key) or {}
    return "✗" if any(v for k, v in sent.items() if k != "porque") else "·"


def one(q: str) -> dict | None:
    raw = interpret.read(q) if interpret.wants(q) else None
    try:
        coh = speller.cohesion_of(q, [], None)
    except Exception:  # noqa: BLE001
        coh = None
    plan = interpret.plan(raw, q, coh)
    if not plan:
        return None
    parts = _parts(plan)
    base = orchestrator.table(plan, plan["term"], parts)
    trace: list[dict] = []
    t0 = time.perf_counter()
    got = (orchestrator.direct(plan, q, base, parts, trace=trace, cache="refresh") if orchestrator.wanted(plan)
           else base)
    secs = time.perf_counter() - t0
    tin = sum(int(t.get("inputTokens") or 0) for t in trace)
    tout = sum(int(t.get("outputTokens") or 0) for t in trace)
    return {"q": q, "plan": plan, "base": base, "got": got, "secs": secs, "in": tin, "out": tout,
            "ran": orchestrator.wanted(plan)}


def _what(t: dict) -> str:
    return (", ".join(t.get("termos") or []) or t.get("objetivo") or t.get("consulta") or t.get("foco")
            or ", ".join(t.get("prioridades") or []) or "—")


def main() -> None:
    with ThreadPoolExecutor(max_workers=3) as ex:
        rows = [r for r in ex.map(one, [c[0] for c in CASES]) if r]
    ran = [r for r in rows if r["ran"]]
    price = PRICES.get(orchestrator.MODEL, {"input": 0, "output": 0})
    cost = sum(r["in"] * price["input"] + r["out"] * price["output"] for r in ran) / 1e6
    marks = [_verdict(k, r["base"]["abas"][k], r["got"]["abas"][k], _proposals.get(r["plan"]["intencao"], {}))
             for r in ran for k in orchestrator.DIRECTED]
    count = {m: marks.count(m) for m in "✓=✗·"}
    secs = [r["secs"] for r in ran]
    lines = [
        f"# Orquestrador: tabela × diretor de IA ({time.strftime('%d/%m/%Y')})", "",
        f"Diretor: `{orchestrator.MODEL}`, esforço {orchestrator.EFFORT}, sem cache. Consultas com leitura da porteira "
        f"(benchmarks/interpretacao.md): {len(rows)}; com diretor: {len(ran)}.", "",
        f"**{len(marks)} instruções do diretor ({len(orchestrator.DIRECTED)} abas × {len(ran)} consultas): "
        f"{count['✓']} mudaram e passaram, {count['=']} iguais à tabela, {count['✗']} recusadas pela conferência, "
        f"{count['·']} não propostas** · "
        f"tempo: média {sum(secs) / max(1, len(secs)):.1f} s, máximo {max(secs or [0]):.1f} s · "
        f"custo: US$ {cost:.3f} no total (US$ {cost / max(1, len(ran)):.4f} por pesquisa)", "",
        "Em cada aba: a tabela → o diretor (✓ mudou e passou; «=» igual à tabela; ✗ recusado pela conferência, valeu a "
        "tabela; · não proposto). Terminologia e Família são só da tabela.", "",
    ]
    for r in rows:
        lines.append(f"## {r['q']}")
        lines.append(f"*Leitura:* {r['plan']['tipo']} · busca «{r['plan']['term']}» · {r['plan']['intencao']}"
                     + (f" · diretor {r['secs']:.1f} s, {r['in']}+{r['out']} tokens" if r["ran"] else " · sem diretor"))
        if r["got"].get("erro"):
            lines.append(f"*Erro do diretor:* {r['got']['erro']}")
        lines += ["", "| aba | tabela | diretor | |", "|---|---|---|---|"]
        prop = _proposals.get(r["plan"]["intencao"], {})
        if prop.get("near"):
            lines.append("*Vizinhos no corpus:* " + " · ".join(f"{c}: {', '.join(v[:8])}" for c, v in prop["near"].items())
                         + f" ({r['got'].get('vizinhosMs', 0)} ms)")
        rejected = ((prop.get("data") or {}).get("interrelacoes") or {}).get("prioridades")
        if rejected:
            lines.append("*Prioridades propostas:* " + ", ".join(rejected))
        for key in orchestrator.TABS:
            b, g = r["base"]["abas"][key], r["got"]["abas"][key]
            mark = "—" if not r["ran"] or key not in orchestrator.DIRECTED else _verdict(key, b, g, prop)
            lines.append(f"| {orchestrator.TAB_LABELS[key]} | {_what(b)} | {_what(g) if r['ran'] else '—'} | {mark} |")
        lines.append("")
    out = ROOT / "benchmarks" / "orquestrador.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:6]))


if __name__ == "__main__":
    main()
