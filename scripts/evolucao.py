"""Auditoria local da evolução do Deep-v3 sobre pesquisas ou capturas previamente guardadas."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import config, pipeline, proposition_pilot  # noqa: E402
from app.bot import ontology  # noqa: E402


def memory(reports: Path) -> dict:
    with TemporaryDirectory(prefix="deep-v3-audit-") as directory:
        db = Path(directory) / "memory.sqlite3"
        runs = []
        for _ in range(2):
            counts = ontology.rebuild_all(reports_dir=reports, db_path=db)
            state = ontology.stats(db_path=db)
            state.pop("updatedAt", None)
            runs.append({"importacao": counts, "indice": state})
        if runs[0] != runs[1]:
            raise RuntimeError("As duas importações produziram contagens diferentes.")
        researches = {}
        for folder in sorted(reports.iterdir()):
            path = folder / "result.json"
            if not pipeline._valid_id(folder.name) or not path.is_file():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("status") != "done":
                continue
            row = ontology.ingest_research(folder.name, data, db_path=db)
            if row["assertions"]:
                provenance = data["result"].get("provenance") or {}
                researches[folder.name] = {"estados": row["states"], "exclusoes": row["exclusions"],
                                           "proveniencia": provenance}
        return {"execucoes": runs, "pesquisas": researches, "defaults": {
            k: config.DEFAULTS[k] for k in ("sources", "model", "reasoningModel", "semanticMinScore",
                                           "aiPool", "aiTotal", "aiCanon", "llmCache")
        }}


def retrieval(cases: list[dict]) -> dict:
    """Mede capturas anotadas. Os IDs estáveis têm o formato obra:parágrafo."""
    results = []
    aggregate: dict[tuple[str, str, str, str, str], list[dict]] = {}
    partitions: dict[str, str] = {}
    passage_partitions: dict[str, str] = {}
    for case in cases:
        annotated = {idea: set(acceptable) for idea, acceptable in case["ideas"].items()}
        relevant = set().union(*annotated.values())
        if not case.get("sources"):
            raise ValueError(f"Escopo ausente: {case['id']}")
        for concept in case["concepts"]:
            if partitions.setdefault(concept, case["split"]) != case["split"]:
                raise ValueError(f"Conceito compartilhado entre partições: {concept}")
        for paragraph in relevant:
            if passage_partitions.setdefault(paragraph, case["split"]) != case["split"]:
                raise ValueError(f"Passagem compartilhada entre partições: {paragraph}")
        budgets = {(r["candidateLimit"], r["finalLimit"]) for runs in case["runs"].values() for r in runs}
        if len(budgets) > 1:
            raise ValueError(f"Orçamentos divergentes no caso {case['id']}")
        for variant, runs in case["runs"].items():
            for run in runs:
                rankings = run["retrieval"]
                source_hits = {origin: {idea for idea, ids in annotated.items() if ids.intersection(rows)}
                               for origin, rows in rankings.items()}
                screened, written = set(run["screened"]), set(run["written"])
                fused = set(run["fusion"]) | screened
                stages = {"recuperacao": set().union(*(set(rows) for rows in rankings.values()), fused),
                          "fusao": fused, "triagem": screened, "redacao": written}
                top = list(dict.fromkeys(run["screened"]))[:10]
                in_top = set(top)
                losses = {}
                for idea, ids in annotated.items():
                    for stage, present in stages.items():
                        if not ids.intersection(present):
                            losses[idea] = stage
                            break
                result = {"caso": case["id"], "tipo": case["type"], "particao": case["split"], "variante": variant,
                          "modalidade": case["modality"], "cache": run["cache"],
                          "ideiasNoTop10": sum(bool(ids & in_top) for ids in annotated.values()),
                          "ideiasAnotadas": len(annotated), "precisaoNoTop10": len(in_top & relevant) / 10,
                          "resultadosExibidos": len(top),
                          "exclusivasPorOrigem": {
                              origin: sorted(hits.difference(*(other for k, other in source_hits.items() if k != origin)))
                              for origin, hits in source_hits.items()
                          },
                          "perdas": losses, "ms": run["ms"], "chamadas": run["calls"],
                          "tokens": run["tokens"], "custoUsd": run["costUsd"]}
                results.append(result)
                for kind in ("todos", case["type"]):
                    key = (case["modality"], case["split"], variant, run["cache"], kind)
                    aggregate.setdefault(key, []).append(result)
    groups = []
    for (mode, split, variant, cache, kind), rows in sorted(aggregate.items()):
        times = sorted(r["ms"] for r in rows)
        expected = sum(r["ideiasAnotadas"] for r in rows)
        hits = sum(r["ideiasNoTop10"] for r in rows)
        groups.append({"modalidade": mode, "particao": split, "variante": variant, "cache": cache, "tipo": kind,
                       "amostra": len(rows), "ideiasNoTop10": hits, "ideiasAnotadas": expected,
                       "coberturaAnotada": hits / expected if expected else None,
                       "precisaoNoTop10": statistics.mean(r["precisaoNoTop10"] for r in rows),
                       "medianaMs": statistics.median(times), "p95Ms": times[(95 * len(times) + 99) // 100 - 1],
                       "perdas": dict(Counter(stage for r in rows for stage in r["perdas"].values()))})
    return {"porPergunta": results, "agregados": groups}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    audit = actions.add_parser("memoria", help="Reconstrói duas vezes em SQLite temporário")
    audit.add_argument("--reports", type=Path, default=ROOT / "reports")
    metrics = actions.add_parser("recuperacao", help="Mede capturas offline por pergunta e variante")
    metrics.add_argument("capture", type=Path)
    ideas = actions.add_parser("proposicoes", help="Compara um índice piloto com a fusão de referência")
    ideas.add_argument("capture", type=Path)
    args = parser.parse_args()
    if args.action == "memoria":
        result = memory(args.reports)
    else:
        capture = json.loads(args.capture.read_text(encoding="utf-8"))
        result = retrieval(capture) if args.action == "recuperacao" else proposition_pilot.rank(capture)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
