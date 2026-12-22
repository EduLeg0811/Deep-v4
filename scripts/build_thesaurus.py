"""Gera data/thesaurus.json a partir do corpus (lido pelo MainServer) e do glossário.

Uso (Python global, só biblioteca padrão + `requests`, que o backend já usa):
    python scripts/build_thesaurus.py [--glossary CAMINHO] [--corpus URL_MAINSERVER] [--out ARQUIVO] [--minerar] [--sem-ia]

Um sinônimo só entra com o veredito da Decisions API sobre o par (thesaurus/equivalencia.py) ou com a decisão da pessoa
em data/thesaurus_decisoes_dono.txt. As seções de sinonímia dos livros só propõem pares. Os vereditos ficam em
data/thesaurus_relacoes.json: a reconstrução pergunta só sobre os pares novos. --minerar procura também equivalências no
meio dos textos; --sem-ia não pergunta nada (o par novo espera a próxima).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import config as app_config  # noqa: E402
from app.thesaurus import builder, config, equivalencia  # noqa: E402
from app.thesaurus.corpus_stats import CorpusStats  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glossary", type=Path, default=app_config.THESAURUS_GLOSSARY, help="glossário NDJSON (opcional)")
    ap.add_argument("--corpus", default=config.MAINSERVER_URL, help="URL do MainServer que serve o corpus")
    ap.add_argument("--out", type=Path, default=config.THESAURUS_PATH)
    ap.add_argument("--minerar", action="store_true", help="procura equivalências no meio dos textos («A (B)», «A, ou B»)")
    ap.add_argument("--sem-ia", action="store_true", help="usa só os vereditos guardados")
    args = ap.parse_args()

    t0 = time.time()
    stats = CorpusStats(args.corpus)
    glossary = builder.read_glossary(args.glossary)
    vereditos = equivalencia.ler(config.RELACOES_PATH)
    definicoes = equivalencia.definicoes_do_glossario(glossary)
    data = builder.build(
        stats, glossary, str(args.glossary) if glossary else "", minerar=args.minerar, vereditos=vereditos,
        julgar=None if args.sem_ia else lambda pares: equivalencia.julgar(
            pares, grafia=equivalencia.grafia_do_corpus, definicoes=definicoes),
        dono=equivalencia.ler_dono(config.DONO_PATH))
    equivalencia.gravar(config.RELACOES_PATH, vereditos)
    kept_sem = builder.preserve_semantic(data, args.out)
    size = builder.save(data, args.out)
    print(f"termos: {data['meta']['head_terms']} | siglas: {data['meta']['acronyms']} | "
          f"semantic preservados: {kept_sem} | {size / 1e6:.1f} MB em {args.out} | {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
