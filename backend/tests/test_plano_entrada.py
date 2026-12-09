"""Um construtor da base de entrada (STATUS, item 50): o termo sozinho e cada conceito de «cada um» montam o seu
`PlanoEntrada` e leem cada obra pelo mesmo `extras_da_obra`."""
from __future__ import annotations

import pytest

from app import pipeline, run_multi
from app.run_lexical import LexicalSteps, PlanoEntrada

from .test_pipeline_offline import SETTINGS, FakeMS


class _Run:
    st: dict = {}
    pats = None

    def __init__(self):
        self.calls = []

    def form_groups(self, *a):
        return LexicalSteps.form_groups(*a)

    def collect_source_extras(self, src, term, groups, seen, *, sem_rows=None, pats=None):
        self.calls.append((term, groups, sem_rows, pats))
        return [{"row": 1}]

    def rate_concept_items(self, term, items):
        for it in items:
            it["relevance"] = 0.5


def test_o_plano_vira_os_grupos_e_a_semantica_de_cada_obra():
    run = _Run()
    plano = PlanoEntrada(["proéxis"], {"familia": ["proexologia"]}, ["programação existencial"], ["irmã"],
                         [{"sourceId": "lo", "text": "x"}])
    out = LexicalSteps.extras_da_obra(run, {"indexId": "lo"}, "Proéxis", plano, set(), "pats")
    assert out == [{"row": 1, "relevance": 0.5}]  # já com nota
    term, groups, sem, pats = run.calls[0]
    assert term == "Proéxis" and sem == plano.semantica and pats == "pats"
    # as irmãs entram na camada da Família, depois das formas dela
    assert [(name, forms) for name, forms, _ in groups] == [
        ("nucleo", ["proéxis"]), ("familia", ["proexologia"]), ("familia", ["irmã"]),
        ("sinonimos", ["programação existencial"])]


@pytest.mark.parametrize("term,kw,esperados", [("Proéxis", {}, {"Proéxis"}),
                                               ("Paradireito e Cosmoética", {"multiMode": "each"},
                                                {"Paradireito", "Cosmoética"})], ids=["termo", "cada-um"])
def test_o_termo_e_cada_conceito_passam_pelo_mesmo_construtor(tmp_path, monkeypatch, term, kw, esperados):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    FakeMS().install(monkeypatch)
    vistos: set[str] = set()
    original = LexicalSteps.extras_da_obra

    def espia(self, src, t, plano, seen, pats):
        vistos.add(t)
        return original(self, src, t, plano, seen, pats)

    monkeypatch.setattr(LexicalSteps, "extras_da_obra", espia)
    # o termo e cada conceito sempre têm uma forma a ler
    monkeypatch.setattr(LexicalSteps, "plano_do_termo", lambda self: PlanoEntrada(["forma"]))
    monkeypatch.setattr(run_multi, "thesaurus_funnel_forms", lambda t, ids, *a: [f"{t}-forma"])
    job = pipeline.Job(term, {**SETTINGS, **kw})
    pipeline._run(job)
    assert job.status == "done", job.error
    assert esperados <= vistos
