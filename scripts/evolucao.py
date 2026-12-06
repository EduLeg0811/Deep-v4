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

from app import config, pipeline  # noqa: E402
from tools import proposition_pilot  # noqa: E402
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


EDITORIAL_COUNTERS = (
    "afirmacoes", "foraAcepcao", "errosModalidade", "blocoErrado",
    "tecnicasIndevidas", "tecIncorretas", "estadosIndisponiveis", "citacoesOrfas",
)


def retrieval(cases: list[dict]) -> dict:
    """Mede capturas anotadas. Os IDs estáveis têm o formato obra:parágrafo."""
    results = []
    aggregate: dict[tuple[str, str, str, str, str], list[dict]] = {}
    partitions: dict[str, str] = {}
    passage_partitions: dict[str, str] = {}
    excluded_cases: list[dict] = []
    reviewer_divergences: list[dict] = []
    for case in cases:
        if case.get("excluded"):
            excluded_cases.append({"caso": case["id"], "motivo": case.get("excludedReason") or "excluído"})
            continue
        if case.get("reviewerDivergences"):
            reviewer_divergences.append({"caso": case["id"], "divergencias": case["reviewerDivergences"]})
        annotated = {idea: set(acceptable) for idea, acceptable in case["ideas"].items()}
        relevant = set().union(*annotated.values()) if annotated else set()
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
                stages: dict[str, set[str]] = {
                    "recuperacao": set().union(*(set(rows) for rows in rankings.values()), fused) if rankings else set(fused),
                    "fusao": fused,
                }
                if "canonica" in run:
                    stages["canonica"] = set(run["canonica"])
                if "baseTematica" in run:
                    stages["base_tematica"] = set(run["baseTematica"])
                stages["triagem"] = screened
                stages["redacao"] = written
                top = list(dict.fromkeys(run["screened"]))[:10]
                in_top = set(top)
                covered_written = sorted(idea for idea, ids in annotated.items() if ids & written)
                losses = {}
                for idea, ids in annotated.items():
                    for stage, present in stages.items():
                        if not ids.intersection(present):
                            losses[idea] = stage
                            break
                pub = run.get("published") or {}
                editorial = {k: int(pub.get(k) or 0) for k in EDITORIAL_COUNTERS}
                result = {
                    "caso": case["id"], "tipo": case["type"], "particao": case["split"], "variante": variant,
                    "modalidade": case["modality"], "cache": run["cache"],
                    "acepcao": case.get("acepcao"), "revisaoCorpus": case.get("corpusRevision"),
                    "modelo": run.get("model"), "versao": run.get("version"),
                    "ideiasNoTop10": sum(bool(ids & in_top) for ids in annotated.values()),
                    "ideiasCobertas": len(covered_written),
                    "ideiasCobertasLista": covered_written,
                    "ideiasAnotadas": len(annotated), "precisaoNoTop10": len(in_top & relevant) / 10,
                    "resultadosExibidos": len(top),
                    "exclusivasPorOrigem": {
                        origin: sorted(hits.difference(*(other for k, other in source_hits.items() if k != origin)))
                        for origin, hits in source_hits.items()
                    },
                    "perdas": losses, "editorial": editorial,
                    "ms": run["ms"], "chamadas": run["calls"],
                    "tokens": run["tokens"], "custoUsd": run["costUsd"],
                }
                results.append(result)
                for kind in ("todos", case["type"]):
                    key = (case["modality"], case["split"], variant, run["cache"], kind)
                    aggregate.setdefault(key, []).append(result)
    groups = []
    for (mode, split, variant, cache, kind), rows in sorted(aggregate.items()):
        times = sorted(r["ms"] for r in rows)
        expected = sum(r["ideiasAnotadas"] for r in rows)
        hits = sum(r["ideiasNoTop10"] for r in rows)
        covered = sum(r["ideiasCobertas"] for r in rows)
        ed_totals = {k: sum(r["editorial"][k] for r in rows) for k in EDITORIAL_COUNTERS}
        groups.append({
            "modalidade": mode, "particao": split, "variante": variant, "cache": cache, "tipo": kind,
            "amostra": len(rows), "ideiasNoTop10": hits, "ideiasCobertas": covered, "ideiasAnotadas": expected,
            "coberturaAnotada": hits / expected if expected else None,
            "coberturaPublicada": covered / expected if expected else None,
            "precisaoNoTop10": statistics.mean(r["precisaoNoTop10"] for r in rows),
            "medianaMs": statistics.median(times), "p95Ms": times[(95 * len(times) + 99) // 100 - 1],
            "custoTotalUsd": round(sum(r["custoUsd"] for r in rows), 6),
            "perdas": dict(Counter(stage for r in rows for stage in r["perdas"].values())),
            "editorial": ed_totals,
        })
    return {
        "porPergunta": results, "agregados": groups,
        "casosExcluidos": excluded_cases, "divergenciasRevisores": reviewer_divergences,
    }


def compare_variants(cases: list[dict], *, baseline: str = "baseline", variant: str = "variante") -> dict:
    """Compara linha de base e variante na mesma pergunta, revisão, escopo e orçamento, separando cache frio e quente."""
    measured = retrieval(cases)
    by_case: dict[tuple[str, str], dict[str, dict]] = {}
    for row in measured["porPergunta"]:
        by_case.setdefault((row["caso"], row["cache"]), {})[row["variante"]] = row
    case_meta = {c["id"]: c for c in cases}
    comparisons = []
    orphan_citations = 0
    critical_sense_errors = 0
    critical_ideas_lost = 0
    for (cid, cache), pair in sorted(by_case.items()):
        if baseline not in pair or variant not in pair:
            continue
        b, v = pair[baseline], pair[variant]
        b_cov, v_cov = set(b["ideiasCobertasLista"]), set(v["ideiasCobertasLista"])
        gained = sorted(v_cov - b_cov)
        lost = sorted(b_cov - v_cov)
        meta = case_meta.get(cid) or {}
        crit_ideas = set(meta.get("criticalIdeas") or [])
        lost_crit = sorted(set(lost) & crit_ideas)
        orphan_citations += v["editorial"]["citacoesOrfas"]
        if meta.get("critical"):
            critical_sense_errors += v["editorial"]["foraAcepcao"]
        critical_ideas_lost += len(lost_crit)
        comparisons.append({
            "caso": cid, "modalidade": v["modalidade"], "particao": v["particao"], "tipo": v["tipo"],
            "cache": cache, "revisaoCorpus": v["revisaoCorpus"],
            "ideiasGanhas": gained, "ideiasPerdidas": lost, "ideiasCriticasPerdidas": lost_crit,
            "deltaMs": v["ms"] - b["ms"],
            "deltaCustoUsd": round(v["custoUsd"] - b["custoUsd"], 6),
            "editorialBaseline": b["editorial"], "editorialVariante": v["editorial"],
        })
    gates = {
        "zeroCitacaoOrfa": orphan_citations == 0,
        "zeroTrocaAcepcaoCritica": critical_sense_errors == 0,
        "zeroPerdaIdeiaCritica": critical_ideas_lost == 0,
    }
    return {
        "baseline": baseline, "variante": variant,
        "porPergunta": comparisons,
        "agregados": measured["agregados"],
        "criteriosMinimos": gates,
        "validacaoTecnicaOffline": "aprovada" if all(gates.values()) else "reprovada",
        "avaliacaoEditorialIndependente": "pendente",
        "casosExcluidos": measured["casosExcluidos"],
        "divergenciasRevisores": measured["divergenciasRevisores"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    audit = actions.add_parser("memoria", help="Reconstrói duas vezes em SQLite temporário")
    audit.add_argument("--reports", type=Path, default=ROOT / "reports")
    metrics = actions.add_parser("recuperacao", help="Mede capturas offline por pergunta e variante")
    metrics.add_argument("capture", type=Path)
    comp = actions.add_parser("comparacao", help="Compara linha de base e variante com o mesmo orçamento")
    comp.add_argument("capture", type=Path)
    ideas = actions.add_parser("proposicoes", help="Compara um índice piloto com a fusão de referência")
    ideas.add_argument("capture", type=Path)
    args = parser.parse_args()
    if args.action == "memoria":
        result = memory(args.reports)
    else:
        capture = json.loads(args.capture.read_text(encoding="utf-8"))
        if args.action == "recuperacao":
            result = retrieval(capture)
        elif args.action == "comparacao":
            result = compare_variants(capture)
        else:
            result = proposition_pilot.rank(capture)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
