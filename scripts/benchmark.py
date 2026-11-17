"""Banco de comparação: roda uma lista fixa de termos pela API do DeepResearch e mede a qualidade.

Cada rodada grava, em benchmarks/<rótulo>/, o result.json de cada termo e um summary.json com as métricas;
`--compare` monta um relatório Markdown de antes e depois. O cache do LLM fica desligado (cada rodada pede
tudo de novo) e as pesquisas são apagadas do histórico depois de copiadas (use --keep para mantê-las).

    python scripts/benchmark.py run base                 # linha de base
    python scripts/benchmark.py run esforco-medio        # depois de uma mudança
    python scripts/benchmark.py compare base esforco-medio
    python scripts/benchmark.py run p-todos --only Proéxis Cosmoética Holomemória --porteira todos
    python scripts/benchmark.py run p-triagem --only Proéxis Cosmoética Holomemória --porteira triagem

Precisa do backend (8020) e do MainServer no ar. Cada termo custa uma pesquisa real (~25 s, ~45 mil tokens).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks"
API = os.environ.get("DEEPRESEARCH_BENCH_API", "http://127.0.0.1:8020/api")  # outra instância do backend, se preciso
# cards sobre o conceito que citam a base (blocos ideativos, docs/BLOCOS_IDEATIVOS.md)
CONCEPT_CARDS = ("sinonimia", "desambiguacao", "especialidades", "analogias_campos", "analogias_parafatos",
                 "analogias_atributos", "analogias_antagonicos")

# (termo, ajustes próprios): termos simples, uma expressão composta e uma consulta de dois conceitos
TERMS: list[tuple[str, dict[str, Any]]] = [
    ("Paradireito", {}),
    ("Proéxis", {}),
    ("Tenepes", {}),
    ("Cosmoética", {}),
    ("Autopesquisa", {}),
    ("Holomemória", {}),
    ("Comunex de Paraprocedência", {}),
    ("Paradireito e Cosmoética", {"multiMode": "each"}),
]
BASE_SETTINGS = {"llmCache": False}
PARALLEL = 2  # o backend roda 2 pesquisas por vez; as demais esperariam na fila
TIMEOUT = 900


def slug(term: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", term.lower().encode("ascii", "ignore").decode()).strip("-") or "termo"


def porteira(term: str, mode: str, sources: list[str], dest: Path) -> dict[str, Any]:
    """O que a porteira mandaria à pesquisa (ADR 0003, etapa 2). O campo vem do `term-field` com a IA e o cache
    ligado, para as duas rodadas lerem os mesmos candidatos; a diferença fica só na triagem.
    «todos»: todos os sinônimos da IA marcados, nada desmarcado. «triagem»: as formas «fora» desmarcadas."""
    got = requests.post(f"{API}/term-field", json={"term": term, "sources": sources, "llmCache": True, "ai": True},
                        timeout=300)
    got.raise_for_status()
    prev = got.json()
    tri = prev.get("triage") or {}
    (dest / f"{slug(term)}.porteira.json").write_text(json.dumps(prev, ensure_ascii=False, indent=1), encoding="utf-8")
    syn = [x["form"] for x in prev.get("synonyms") or [] if x.get("form")]
    if mode == "triagem" and "triage" not in prev:  # backend anterior à triagem (1.5.031): a rodada sairia igual
        raise RuntimeError(f"{term}: o term-field de {API} não devolveu a triagem; reinicie o backend")
    if mode == "todos":
        return {"fieldForms": syn}
    off = sorted(f for f, c in (tri.get("classes") or {}).items() if c == "fora")
    return {"fieldForms": [f for f in syn if f not in off], "fieldOff": off}


def run_one(term: str, extra: dict[str, Any], dest: Path, keep: bool, overrides: dict[str, Any],
            gate: str = "", sources: list[str] | None = None) -> dict[str, Any]:
    chosen = porteira(term, gate, sources or [], dest) if gate else {}
    job = requests.post(f"{API}/research", json={"term": term, **BASE_SETTINGS, **overrides, **chosen, **extra},
                        timeout=30)
    job.raise_for_status()
    jid = job.json()["id"]
    t0 = time.time()
    while True:
        time.sleep(3)
        data = requests.get(f"{API}/research/{jid}", timeout=30).json()
        if data.get("status") != "running":
            break
        if time.time() - t0 > TIMEOUT:
            raise TimeoutError(f"{term}: passou de {TIMEOUT} s")
    (dest / f"{slug(term)}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    if not keep:
        requests.delete(f"{API}/research/{jid}", timeout=30)
    print(f"  {term}: {data.get('status')}", flush=True)
    row = metrics(data)
    if gate:
        row.update(gate=gate, fieldForms=len(chosen.get("fieldForms") or []), fieldOff=chosen.get("fieldOff") or [])
    return row


def _first_para(md: str, heading: str) -> str:
    m = re.search(rf"###\s*{heading}\s*\n+(.+?)(?:\n\s*\n|\n###|$)", md or "", re.S)
    return re.sub(r"\s*\[T[\d,\sT]+\]", "", m.group(1)).strip() if m else ""


def metrics(data: dict[str, Any]) -> dict[str, Any]:
    r = data.get("result") or {}
    mods = dict(r.get("modules") or {})
    for part in r.get("parts") or []:  # vários conceitos: as seções de cada um
        mods.update({f"{part['term']}/{k}": v for k, v in (part.get("modules") or {}).items()})
    cites = r.get("citations") or []
    llm = r.get("llm") or {}
    reading = r.get("reading") or {}
    dossie = r.get("dossie") or " ".join(p.get("dossie") or "" for p in r.get("parts") or [])
    # repetição e cobertura entre os cards sobre o conceito: quantos trechos cada um cita, e em quantos cards
    by_card = {k: set(m.get("citations") or []) for k, m in mods.items() if k.split("/")[-1] in CONCEPT_CARDS}
    seen: dict[str, int] = {}
    for got in by_card.values():
        for c in got:
            seen[c] = seen.get(c, 0) + 1
    items = sum(len(re.findall(r"^\s*(?:-|\*\*\d+\.\*\*|\d+\.)\s", m.get("content") or "", re.M))
                for k, m in mods.items() if k.split("/")[-1] in CONCEPT_CARDS)
    t0, t1 = data.get("createdAt"), data.get("finishedAt")
    secs = None
    if t0 and t1:
        from datetime import datetime
        secs = (datetime.fromisoformat(t1) - datetime.fromisoformat(t0)).total_seconds()
    return {
        "term": data.get("term"),
        "status": data.get("status"),
        "seconds": secs,
        "lexicalFound": (r.get("lexical") or {}).get("totalFound"),
        "candidates": reading.get("candidates") or sum((p.get("reading") or {}).get("candidates", 0) for p in r.get("parts") or []),
        "rated": reading.get("rated") or sum((p.get("reading") or {}).get("rated", 0) for p in r.get("parts") or []),
        "dossieRead": reading.get("dossie") or sum((p.get("reading") or {}).get("dossie", 0) for p in r.get("parts") or []),
        "thesaurusExtra": reading.get("thesaurusExtra") or 0,
        "thesaurusExtraRead": reading.get("thesaurusExtraRead") or 0,
        "beyondTopRead": reading.get("beyondTopRead") or 0,
        "citedPassages": len(cites),
        "citedSources": sorted({c.get("source") for c in cites if c.get("source")}),
        # toda a pesquisa (dossiê incluído) quando houver o registro; antes dele, só as seções
        "citationsRemoved": (r.get("citationStats") or {}).get("removed",
                                                               sum(int(m.get("citationsRemoved") or 0) for m in mods.values())),
        "citationsWeak": (r.get("citationStats") or {}).get("weak",
                                                            sum(int(m.get("citationsWeak") or 0) for m in mods.values())),
        "cardCited": len(seen),
        "cardOverlap": sum(1 for n in seen.values() if n > 1),
        "cardItems": items,
        "cardEmpty": sorted(k for k, m in mods.items() if k.split("/")[-1] in CONCEPT_CARDS and not m.get("content")),
        "moduleErrors": [k for k, m in mods.items() if m.get("error")],
        "llmCalls": llm.get("calls"),
        "inputTokens": llm.get("inputTokens"),
        "outputTokens": llm.get("outputTokens"),
        "efforts": llm.get("efforts"),
        "warnings": r.get("warnings") or [],
        "dossieChars": len(dossie),
        "dossieNote": r.get("dossieNote") or "",
        "definicaoNuclear": _first_para(dossie, "Definição nuclear"),
    }


def parse_overrides(pairs: list[str] | None) -> dict[str, Any]:
    """«aiPool=400 aiCanon=150» → ajustes da rodada (JSON quando der: números, booleanos)."""
    out: dict[str, Any] = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def cmd_run(label: str, keep: bool, only: list[str] | None, overrides: dict[str, Any], gate: str = "") -> None:
    dest = OUT / label
    dest.mkdir(parents=True, exist_ok=True)
    try:
        requests.get(f"{API}/health", timeout=10).raise_for_status()
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"Backend indisponível em {API}: {exc}")
    opts = requests.get(f"{API}/options", timeout=30).json()
    known = set(opts.get("settingsKeys") or [])
    sources = list(((opts.get("defaults") or {}).get("sources")) or [])
    unknown = sorted(k for k in overrides if known and k not in known)
    if unknown:  # Ajuste retirado ou com erro de digitação: o backend o ignoraria em silêncio
        print(f"Aviso: o backend não conhece {', '.join(unknown)}; a rodada segue sem esses ajustes.", flush=True)
    terms = [t for t in TERMS if not only or t[0] in only]
    print(f"Rodada «{label}»: {len(terms)} termos" + (f" · ajustes {overrides}" if overrides else ""), flush=True)
    with ThreadPoolExecutor(PARALLEL) as ex:
        rows = list(ex.map(lambda t: run_one(t[0], t[1], dest, keep, overrides, gate, sources), terms))
    (dest / "summary.json").write_text(json.dumps({"label": label, "when": time.strftime("%Y-%m-%d %H:%M"),
                                                   "overrides": overrides, "gate": gate, "rows": rows},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Gravado em {dest}")


def _num(v: Any) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.0f}"
    return str(v)


def cmd_compare(a: str, b: str) -> None:
    A = {r["term"]: r for r in json.loads((OUT / a / "summary.json").read_text(encoding="utf-8"))["rows"]}
    B = {r["term"]: r for r in json.loads((OUT / b / "summary.json").read_text(encoding="utf-8"))["rows"]}
    cols = [("seconds", "tempo (s)"), ("candidates", "candidatos"), ("dossieRead", "lidos"),
            ("thesaurusExtraRead", "lidos via tesauro"), ("beyondTopRead", "lidos além do top"),
            ("citedPassages", "trechos citados"), ("citationsRemoved", "citações retiradas"),
            ("citationsWeak", "citações fracas"), ("cardCited", "trechos citados nos cards"),
            ("cardOverlap", "citados em 2+ cards"), ("cardItems", "itens nos cards"), ("llmCalls", "chamadas"), ("inputTokens", "tokens entrada"),
            ("outputTokens", "tokens saída"), ("dossieChars", "dossiê (car.)")]
    lines = [f"# Comparação: {a} → {b}", "", f"Cada célula: {a} → {b}.", ""]
    lines.append("| termo | " + " | ".join(c[1] for c in cols) + " | obras citadas |")
    lines.append("|" + "---|" * (len(cols) + 2))
    for term in [t for t, _ in TERMS if t in A or t in B]:
        ra, rb = A.get(term, {}), B.get(term, {})
        cells = [f"{_num(ra.get(k))} → {_num(rb.get(k))}" for k, _ in cols]
        srcs = f"{len(ra.get('citedSources') or [])} → {len(rb.get('citedSources') or [])}"
        lines.append(f"| {term} | " + " | ".join(cells) + f" | {srcs} |")
    lines += ["", "## Definição nuclear", ""]
    for term in [t for t, _ in TERMS if t in A or t in B]:
        ra, rb = A.get(term, {}), B.get(term, {})
        lines += [f"### {term}", "", f"**{a}:** {ra.get('definicaoNuclear') or ra.get('dossieNote') or '—'}", "",
                  f"**{b}:** {rb.get('definicaoNuclear') or rb.get('dossieNote') or '—'}", ""]
        for side, r in ((a, ra), (b, rb)):
            if r.get("moduleErrors") or r.get("warnings"):
                lines.append(f"- {side}: erros {r.get('moduleErrors') or '—'} · avisos {len(r.get('warnings') or [])}")
            if r.get("cardEmpty"):
                lines.append(f"- {side}: cards vazios {', '.join(r['cardEmpty'])}")
        lines.append("")
    out = OUT / f"comparacao_{a}__{b}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("label")
    r.add_argument("--keep", action="store_true", help="mantém as pesquisas no histórico do app")
    r.add_argument("--only", nargs="*", help="só estes termos")
    r.add_argument("--porteira", choices=("todos", "triagem"), default="",
                   help="passa pela porteira antes (ADR 0003): todos os sinônimos, ou sem as formas «fora» da triagem")
    r.add_argument("--set", nargs="*", dest="overrides", metavar="CHAVE=VALOR", help="ajustes desta rodada")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    args = p.parse_args()
    if args.cmd == "run":
        cmd_run(args.label, args.keep, args.only, parse_overrides(args.overrides), args.porteira)
    else:
        cmd_compare(args.a, args.b)


if __name__ == "__main__":
    main()
