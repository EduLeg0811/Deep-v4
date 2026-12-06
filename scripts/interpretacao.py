"""Leitura da consulta pela IA (backend/app/interpret.py) num conjunto de entradas variadas, com o corpus real.

Para cada entrada: o tipo e a busca esperados, o que a Luna leu e o plano conferido. Grava benchmarks/interpretacao.md.
Uso: python scripts/interpretacao.py   (MainServer no ar)
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import interpret, speller  # noqa: E402

# (consulta, tipo esperado, busca esperada); busca None = sem plano (a porteira segue como antes); «|» separa as
# buscas aceitas
CASES: list[tuple[str, str, str | None]] = [
    # relação, com moldura da Enciclopédia ou em frase
    ("interação recin-recéxis", "relacao", "Recin e Recéxis"),
    ("binômio admiração-discordância", "conceito", None),  # verbete da Enciclopédia: termo do Thesaurus
    ("crescendo recéxis-recin", "relacao", "Recéxis e Recin"),
    ("sinergismo tenepes-ofiex", "relacao", "Tenepes e Ofiex"),
    ("trinômio motivação-trabalho-lazer", "conceito", None),  # o corpus usa a frase como locução
    ("relação entre tenepes e ofiex", "relacao", "Tenepes e Ofiex"),
    ("recin-recéxis", "relacao", "Recin e Recéxis"),
    ("como a cosmoética se relaciona com o paradireito", "relacao", "Cosmoética e Paradireito"),
    # contraponto
    ("recin × recéxis", "contraponto", "Recin e Recéxis"),
    ("diferença entre tenepes e ofiex", "contraponto", "Tenepes e Ofiex"),
    ("assistência versus assistencialismo", "contraponto", "Assistência e Assistencialismo"),
    ("antagonismo lucidez-robotização", "contraponto", "Lucidez e Robotização"),
    # área
    ("recin segundo a Psicologia", "area", "Recin"),
    ("a tenepes na Experimentologia", "area", "Tenepes"),
    ("autocrítica sob o enfoque da Cosmoeticologia", "area", "Autocrítica"),
    # contexto
    ("recin na dupla evolutiva", "contexto", "Recin e Dupla Evolutiva"),
    ("tenepes na terceira idade", "contexto", "Tenepes"),
    ("proéxis do pesquisador", "contexto", "Proéxis|Proéxis e Pesquisador"),
    # pergunta
    ("como começar a recin?", "pergunta", "Recin"),
    ("por que a recéxis falha?", "pergunta", "Recéxis"),
    ("o que é a tenepes", "pergunta", "Tenepes"),
    ("como a tenepes leva à ofiex?", "pergunta", "Tenepes e Ofiex"),
    # um conceito só: não pode ser quebrado (sem plano)
    ("personalidade antigargalo", "conceito", None),
    ("livro dos credores", "conceito", None),
    ("Comunex de Paraprocedência", "conceito", None),
    ("conscin lúcida", "conceito", None),
    ("código pessoal de cosmoética", "conceito", None),
    ("Público-Alvo", "conceito", None),
]


def one(case: tuple[str, str, str | None]) -> dict:
    q, kind, term = case
    t0 = time.perf_counter()
    raw = interpret.read(q) if interpret.wants(q) else None
    secs = time.perf_counter() - t0
    try:
        coh = speller.cohesion_of(q, [], None)
    except Exception:  # noqa: BLE001
        coh = None
    p = interpret.plan(raw, q, coh)
    got = p["term"] if p else None
    ok_term = (got or "").casefold() in term.casefold().split("|") if term else got is None
    ok_kind = (p["tipo"] if p else (raw or {}).get("tipo", "conceito")) == kind or (term is None and p is None)
    return {"q": q, "kind": kind, "term": term, "raw": raw, "plan": p, "coh": (coh or {}).get("kind"),
            "secs": secs, "ok": ok_term, "okKind": ok_kind, "asked": interpret.wants(q)}


def main() -> None:
    with ThreadPoolExecutor(max_workers=3) as ex:
        rows = list(ex.map(one, CASES))
    hits, kinds = sum(r["ok"] for r in rows), sum(r["okKind"] for r in rows)
    asked = [r["secs"] for r in rows if r["asked"]]
    lines = [
        f"# Leitura da consulta pela IA ({time.strftime('%d/%m/%Y')})", "",
        f"`interpret.read` ({interpret.MODEL}, esforço {interpret.EFFORT}, JSON) e `interpret.plan` (conferência no Thesaurus e na consulta,",
        "coesão do corpus) em entradas variadas. «Busca» é o que a pesquisa procura; «—» = sem plano (porteira de antes).", "",
        f"**Busca certa: {hits} de {len(rows)}** · tipo certo: {kinds} de {len(rows)} · "
        f"tempo da IA: média {sum(asked) / max(1, len(asked)):.1f} s, máximo {max(asked or [0]):.1f} s", "",
        "| consulta | esperado | busca | tipo lido | conceitos da IA | coesão | ok |", "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        raw = r["raw"] or {}
        lines.append(f"| {r['q']} | {r['kind']} · {r['term'] or '—'} | {(r['plan'] or {}).get('term') or '—'} | "
                     f"{raw.get('tipo', '—' if not r['asked'] else 'falhou')} | {', '.join(raw.get('conceitos') or []) or '—'} | "
                     f"{r['coh'] or '—'} | {'✓' if r['ok'] else '✗'} |")
    lines += ["", "## Leituras", ""]
    for r in rows:
        p = r["plan"]
        if p:
            lines.append(f"- **{r['q']}** → {p['intencao']}" + (f" *Moldura:* {p['moldura']} ({p['sentido']})." if p["moldura"] else "")
                         + (f" *Recorte:* {p['recorte']}." if p["recorte"] else ""))
    out = ROOT / "benchmarks" / "interpretacao.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:8 + len(rows)]))


if __name__ == "__main__":
    main()
