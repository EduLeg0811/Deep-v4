"""Gera data/thesaurus.json a partir do corpus (lido pelo MainServer) e do glossário.

Uso (Python global, só biblioteca padrão + `requests`, que o backend já usa):
    python scripts/build_thesaurus.py [--glossary CAMINHO] [--corpus URL_MAINSERVER] [--out ARQUIVO]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import config as app_config  # noqa: E402
from app.thesaurus import builder, config  # noqa: E402
from app.thesaurus.corpus_stats import CorpusStats  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glossary", type=Path, default=app_config.THESAURUS_GLOSSARY, help="glossário NDJSON (opcional)")
    ap.add_argument("--corpus", default=config.MAINSERVER_URL, help="URL do MainServer que serve o corpus")
    ap.add_argument("--out", type=Path, default=config.THESAURUS_PATH)
    ap.add_argument("--no-decisions", action="store_true", help="pula validação de equivalências inline pela Decisions API")
    args = ap.parse_args()

    t0 = time.time()
    stats = CorpusStats(args.corpus)
    glossary = builder.read_glossary(args.glossary)
    data = builder.build(stats, glossary, str(args.glossary) if glossary else "",
                         use_decisions=not args.no_decisions)
    kept_sem = builder.preserve_semantic(data, args.out)
    size = builder.save(data, args.out)
    print(f"termos: {data['meta']['head_terms']} | siglas: {data['meta']['acronyms']} | "
          f"semantic preservados: {kept_sem} | {size / 1e6:.1f} MB em {args.out} | {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
