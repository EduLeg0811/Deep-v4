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


class _Obra(_Run):
    """Uma obra com um parágrafo da Família; a coleta é a de verdade."""

    def __init__(self):
        super().__init__()
        self.st = {}

    def form_rows(self, src, layer, forms, take, seen):
        return [{"row": 10, "text": "Megarrecin é a reflexão magna.", "layer": layer}] if forms else []

    collect_source_extras = LexicalSteps.collect_source_extras


def test_a_semantica_do_conceito_e_lida_por_obra_sem_repetir_texto(monkeypatch):
    monkeypatch.setattr("app.run_lexical.clusters.enrich_items", lambda *a, **k: None)
    run = _Obra()
    sem = [{"sourceId": "LO", "row": 11, "text": "Megarrecin é a reflexão magna."},  # o mesmo texto noutra linha
           {"sourceId": "lo", "row": 12, "text": "A recin muda a vida."},
           {"sourceId": "lo", "row": 5, "text": "Já lido pelo termo."},  # a linha já é da léxica
           {"sourceId": "dac", "row": 13, "text": "Outra obra."}]
    plano = PlanoEntrada([], {"familia": ["megarrecin"]}, semantica=sem)
    out = LexicalSteps.extras_da_obra(run, {"indexId": "lo"}, "Recin", plano, {5}, None)
    assert [(it["row"], it.get("via")) for it in out] == [(10, None), (12, "semantic")]
    assert out[1]["form"] == "Recin" and all("relevance" in it for it in out)


def test_o_conceito_usa_os_padroes_da_consulta_dele(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    FakeMS().install(monkeypatch)
    feitos = []  # (padrões, consulta): a lista mantém os objetos vivos
    real = run_multi.term_regexes

    def regexes(q):
        pats = real(q)
        feitos.append((pats, q))
        return pats

    monkeypatch.setattr(run_multi, "term_regexes", regexes)
    vistos = {}
    original = LexicalSteps.extras_da_obra

    def espia(self, src, t, plano, seen, pats):
        vistos[t] = next((q for p, q in feitos if p is pats), "")
        return original(self, src, t, plano, seen, pats)

    monkeypatch.setattr(LexicalSteps, "extras_da_obra", espia)
    monkeypatch.setattr(run_multi, "thesaurus_funnel_forms", lambda t, ids, *a: [f"{t}-forma"])
    job = pipeline.Job("Paradireito e Cosmoética", {**SETTINGS, "multiMode": "each"})
    pipeline._run(job)
    assert job.status == "done", job.error
    for conceito in ("Paradireito", "Cosmoética"):
        assert conceito in vistos[conceito] and " e " not in vistos[conceito]  # a consulta dele, não a inteira


def test_o_conceito_so_com_a_semantica_le_as_obras(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    FakeMS().install(monkeypatch)
    monkeypatch.setattr(run_multi, "thesaurus_funnel_forms", lambda t, ids, *a: [])
    monkeypatch.setattr(run_multi.MultiSteps, "concept_synonyms", lambda self, part, wait=None: [])
    obra = SETTINGS["sources"][0]
    monkeypatch.setattr(run_multi.rare_mod, "semantic",
                        lambda c, sense, ids, *a, **k: [{"sourceId": obra, "row": 900, "text": f"{c}: trecho semântico."},
                                                        {"sourceId": "fora", "row": 901, "text": f"{c}: outra obra."}])
    vistos = {}
    original = LexicalSteps.extras_da_obra

    def espia(self, src, t, plano, seen, pats):
        # só a semântica: sem ela, a guarda não deixaria ler as obras
        assert not (plano.nucleo or any(plano.camadas.values()) or plano.sinonimos or plano.irmas)
        out = original(self, src, t, plano, seen, pats)
        vistos.setdefault(t, []).extend((src["indexId"], it["row"], it.get("via")) for it in out)
        return out

    monkeypatch.setattr(LexicalSteps, "extras_da_obra", espia)
    job = pipeline.Job("Paradireito e Cosmoética", {**SETTINGS, "multiMode": "each", "termScope": "ideia"})
    pipeline._run(job)
    assert job.status == "done", job.error
    for conceito in ("Paradireito", "Cosmoética"):
        assert vistos[conceito] == [(obra, 900, "semantic")]  # só a obra dele, uma vez
