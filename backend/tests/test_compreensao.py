"""A ordem da Compreensão depois da canônica (`compreensao.finalizar`): cada passo lê o que o anterior gravou."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import arranjos, bloco, blocos_run, compreensao, conferencia


class _Job:
    def __init__(self) -> None:
        self.steps: list[dict] = []

    def step(self, sid: str, status: str, _msg: str = "") -> None:
        self.steps.append({"id": sid, "status": status})


@pytest.fixture
def ordem(monkeypatch):
    feito: list[str] = []

    def grava(nome):
        def f(run_or_r):
            r = run_or_r if isinstance(run_or_r, dict) else run_or_r.r
            feito.append(nome)
            r.setdefault("visto", []).append(nome)
        return f

    def coleta(run):
        feito.append("blocos")
        run.r["blocos"] = {"termo": {"b1": {"markdown": "texto"}}}

    monkeypatch.setattr(blocos_run, "collect", coleta)
    monkeypatch.setattr(conferencia, "rodar", grava("conferencia"))
    monkeypatch.setattr(arranjos, "sintetizar", grava("sintese"))
    monkeypatch.setattr(bloco, "capture_finais", grava("captura"))
    monkeypatch.setattr(bloco, "scrub", grava("scrub"))
    return feito


def _run(feito: list[str], parts=None):
    return SimpleNamespace(
        r={}, st={}, parts=parts, job=_Job(), blocos_futures=[("termo", None)],
        tables_job=lambda: feito.append("tabelas"), focus_job=lambda: feito.append("foco"),
        collect_taxonomia=lambda: feito.append("taxonomia"))


def test_a_ordem_dos_passos_no_termo_so(ordem):
    run = _run(ordem)
    compreensao.finalizar(run)
    assert ordem == ["blocos", "conferencia", "sintese", "foco", "taxonomia", "captura", "scrub"]
    assert [s["status"] for s in run.job.steps if s["id"] == "blocos"] == ["running", "done"]


def test_com_varios_conceitos_as_tabelas_vem_antes_do_foco(ordem):
    compreensao.finalizar(_run(ordem, parts=["a", "b"]))
    assert ordem == ["blocos", "conferencia", "sintese", "tabelas", "foco", "taxonomia", "captura", "scrub"]


def test_sem_blocos_o_passo_sai_pulado_com_o_motivo(ordem, monkeypatch):
    run = _run(ordem)
    run.blocos_futures = []
    monkeypatch.setattr(blocos_run, "collect", lambda _run: ordem.append("blocos"))
    compreensao.finalizar(run)
    assert run.job.steps == [{"id": "blocos", "status": "skipped"}]
