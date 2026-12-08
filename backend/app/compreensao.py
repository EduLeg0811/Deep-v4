"""A Compreensão depois da canônica: os blocos, a conferência, a síntese, as tabelas, o Foco e a captura final.

A ordem é a desta função, e só ela a declara: cada passo lê o que o anterior gravou em `run.r` (a conferência lê os
blocos; a síntese, os blocos conferidos; o Foco, os blocos sintetizados; a captura e a limpeza, tudo).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from . import arranjos, bloco, blocos_run, conferencia, planejador

if TYPE_CHECKING:
    from .research import ResearchRun


def finalizar(run: ResearchRun) -> None:
    if run.r.get("blocos") is not None or run.blocos_futures:
        run.job.step("blocos", "running", "Redigindo e conferindo os blocos…")
    blocos_run.collect(run)  # a ficha do trecho e os blocos de cada conceito (ADR 0004, 0005)
    conferencia.rodar(run)  # sustentação, repetição, fronteira e portão dos blocos
    arranjos.sintetizar(run)  # a síntese dos cards que a pedem
    if run.parts:
        run.tables_job()
    run.focus_job()  # o Foco da pesquisa: uma síntese sobre os blocos (1.6.003)
    run.collect_taxonomia()
    _marca_blocos(run)
    bloco.capture_finais(run)  # a Etimologia conscienciológica e o apoio (vitrines) como blocos
    bloco.scrub(run.r)  # o JSON dos cards fica só em result.blocos


def _marca_blocos(run: ResearchRun) -> None:
    """O passo «blocos» do Painel: feito com a contagem, ou pulado com o motivo."""
    if run.blocos_futures:
        cheios = sum(1 for bs in (run.r.get("blocos") or {}).values() for b in bs.values()
                     if b.get("itens") or b.get("markdown"))
        run.job.step("blocos", "done", f"{cheios} blocos com conteúdo")
    elif not any(s["id"] == "blocos" and s["status"] != "pending" for s in run.job.steps):
        run.job.step("blocos", "skipped", "Desligados nos Ajustes (Blocos › Nenhum)" if not planejador.plano(run.st)["blocos"]
                     else "Sem base canônica para os blocos")
