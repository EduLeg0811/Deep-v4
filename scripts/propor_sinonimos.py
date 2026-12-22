"""Propõe sinônimos, pela IA, aos termos técnicos do Thesaurus que não têm nenhum, e julga cada um duas vezes: a
Decisions API e um segundo modelo (`config.REFERENCIA_MODEL`).

Uso: python scripts/propor_sinonimos.py [--termos 100] [--semente 2026] [--min-docs 2] [--gravar]

Sem --gravar, só escreve a lista para leitura em benchmarks/sinonimos/amostra.tsv. Com --gravar, os vereditos vão a
data/thesaurus_relacoes.json a cada lote, a lista vai a ampliacao.tsv, e a próxima `python scripts/build_thesaurus.py --sem-ia` os aplica. Requer o MainServer.
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import config as app_config  # noqa: E402
from app import mainserver as ms  # noqa: E402
from app.thesaurus import builder, config, equivalencia, propor, service  # noqa: E402
from app.thesaurus.corpus_stats import CorpusStats  # noqa: E402

PASTA = ROOT / "benchmarks" / "sinonimos"
LOTE = 250  # termos entre uma gravação e outra
TECNICAS = {"ecwv", "dac", "glossary"}


def _tokens(trace: list) -> str:
    return " + ".join(str(sum(t.get(k) or 0 for t in trace)) for k in ("inputTokens", "outputTokens"))


def main() -> None:
    ap = argparse.ArgumentParser(description="Propõe e julga sinônimos dos termos técnicos sem sinônimo")
    ap.add_argument("--termos", type=int, default=100, help="quantos termos, sorteados sempre na mesma ordem")
    ap.add_argument("--semente", type=int, default=2026, help="outra semente sorteia outros termos")
    ap.add_argument("--min-docs", type=int, default=2, help="parágrafos do corpus em que a forma precisa aparecer")
    ap.add_argument("--gravar", action="store_true", help="guarda os vereditos para a próxima reconstrução")
    args = ap.parse_args()
    inicio, stats = time.time(), CorpusStats()
    vereditos = equivalencia.ler(config.RELACOES_PATH)
    feitos = {a for (a, _b), v in vereditos.items() if v["o"] == "ia"}
    sem = sorted(h for h, e in service.current().terms.items() if TECNICAS & set(e["origins"]) and h not in feitos
                 and not any(f["kind"] in ("synonym", "expansion", "alias") for f in e["forms"]))
    termos = random.Random(args.semente).sample(sem, min(args.termos, len(sem)))
    definicoes = equivalencia.definicoes_do_glossario(builder.read_glossary(app_config.THESAURUS_GLOSSARY))
    model, effort = app_config.role_model({}, "raro")
    listas = propor.secoes(stats.iter_texts(propor.VERBETES))
    grafia = equivalencia.grafia_do_corpus
    trace: list = []
    segundo: list = []
    falhas: list[str] = []
    novos: dict = {}
    docs: dict[str, int] = {}
    propostas = 0

    def proposta(system: str, user: str) -> str:
        try:
            return ms.llm(system, user, model=model, effort=effort, verbosity="low", trace=trace,
                          response_schema=propor.ESQUEMA, max_output_tokens=2000)
        except ms.SERVICE_ERRORS as exc:
            falhas.append(str(exc)[:120])
            return '{"nomes": []}'

    for i in range(0, len(termos), LOTE):
        candidatos = propor.propor(
            termos[i:i + LOTE], llm=proposta, mapear=ms.map_io, grafia=grafia, definicoes=definicoes, listas=listas,
            trechos=lambda t: stats.matching_texts([t], limit=propor.TRECHOS))
        propostas += len(candidatos)
        docs.update(stats.doc_counts({f for _t, f, _o in candidatos}))
        origem = {(t, f): o for t, f, o in candidatos if docs[f] >= args.min_docs and not builder.pedaco(f)}
        notas = equivalencia.julgar([p for p in origem if p not in vereditos], grafia=grafia, definicoes=definicoes)
        conferidos = propor.conferir(
            notas, llm=lambda s, u: ms.llm(s, u, model=app_config.REFERENCIA_MODEL, effort="medium", trace=segundo,
                                           response_schema=propor.ESQUEMA_CONFERENCIA, max_output_tokens=6000),
            mapear=ms.map_io, grafia=grafia, definicoes=definicoes, docs=docs)
        novos.update({par: {**v, "o": origem[par]} for par, v in conferidos.items()})
        if args.gravar:
            equivalencia.gravar(config.RELACOES_PATH, {**vereditos, **novos})
        print(f"{min(i + LOTE, len(termos))}/{len(termos)} termos, {len(novos)} pares, {len(falhas)} falhas, "
              f"{time.time() - inicio:.0f} s", flush=True)
    saida = PASTA / ("ampliacao.tsv" if args.gravar else "amostra.tsv")
    PASTA.mkdir(parents=True, exist_ok=True)
    saida.write_text("termo\tforma\trelacao\tprobabilidade\tparagrafos\n" + "".join(
        f"{a}\t{b}\t{v['r']}\t{v['p']}\t{docs[b]}\n" for (a, b), v in sorted(novos.items(), key=lambda x: (x[1]["r"], x[0]))),
        encoding="utf-8", newline="\n")
    bons = [p for p, v in novos.items() if v["r"] == equivalencia.EQUIVALENTE]
    print(f"{len(termos)} de {len(sem)} termos sem sinônimo; {propostas} propostas; {len(novos)} julgadas; "
          f"{len(bons)} sinônimos em {len({a for a, _b in bons})} termos; "
          f"tokens (entrada + saída): proposta {_tokens(trace)}, segundo modelo {_tokens(segundo)}; {saida}")
    if falhas:
        print(f"{len(falhas)} termos sem proposta por falha do serviço (rode de novo): {falhas[0]}")


if __name__ == "__main__":
    main()
