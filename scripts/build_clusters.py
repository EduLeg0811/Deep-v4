"""Gera data/paragraph_links.json (mapa de continuidade entre parágrafos) a partir do MainServer.

Uso:
    python scripts/build_clusters.py [--sources proj,hsp,...] [--mode all|hybrid|heuristic] [--rebuild]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import clusters, mainserver as ms  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", default="", help="Lista separada por vírgula (padrão: 12 obras sequenciais)")
    ap.add_argument("--mode", choices=("all", "hybrid", "heuristic"), default=None)
    ap.add_argument("--rebuild", action="store_true", help="Reavaliar mesmo as obras já mapeadas")
    args = ap.parse_args()

    cfg = clusters.get_config()
    if args.mode:
        cfg = clusters.update_config({"aiMode": args.mode, "useAi": args.mode != "heuristic"})
    wanted = [s.strip() for s in args.sources.split(",") if s.strip()] or list(cfg["sources"])
    t0 = time.time()
    store = dict(clusters.load_store())
    links_map, mapped = clusters.current_links(store)
    store["links"] = links_map
    store["meta"] = {**(store.get("meta") or {}), "sources": mapped, "corpus": ms.corpus_fingerprint()}
    if not args.rebuild:
        wanted = [s for s in wanted if s not in mapped]
    for sid in wanted:
        rows = clusters._read_all_paragraphs(sid)
        links, summary = clusters.analyze_source(sid, rows, cfg)
        links_map[sid] = links
        mapped[sid] = summary
        clusters.save_store(store)
        print(f"{sid:10s} | reg={summary['records']:5d} | vinculos={summary['links']:4d} | listas={summary['listItems']:4d} | pares={summary['pairsEvaluated']:5d}")
    print(f"Concluído em {time.time() - t0:.1f}s -> {clusters.clusters_path()}")


if __name__ == "__main__":
    main()
