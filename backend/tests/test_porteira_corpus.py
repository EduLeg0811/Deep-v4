"""A Busca Corpus aplica o que a porteira confirmou: o campo de cada conceito e a precedência sobre o prefixo."""
import pytest

from app import compound, pipeline, rare, research, run_lexical
from app.config import DEFAULTS
from app.routes_research import ResearchRequest

from tests.test_pipeline_offline import FakeMS, _run

FORMAS = {"Proéxis": {"variant": ["proéxises"], "alias": ["PEX"], "prefixed": ["maxiproéxis", "miniproéxis"]},
          "Tenepes": {"variant": ["tenepessar"], "synonym": ["tarefa energética"]}}


def _thesaurus(term, ids, kinds=("variant", "alias", "expansion"), limit=8):
    return [f for k in kinds for f in FORMAS.get(term, {}).get(k, [])][:limit]


@pytest.fixture(autouse=True)
def formas(monkeypatch):
    for mod in (research, run_lexical):
        monkeypatch.setattr(mod, "thesaurus_funnel_forms", _thesaurus)
        monkeypatch.setattr(mod, "is_inflection", lambda a, b: b == "proéxises")
    monkeypatch.setattr(research, "compound_reading", lambda *a, **k: {})
    monkeypatch.setattr(compound, "reading", lambda *a, **k: {})
    monkeypatch.setattr(rare, "counts", lambda forms, ids: {f: 5 for f in forms})


def _busca(term="Proéxis e Tenepes", **st):
    """A pesquisa com a consulta léxica montada, sem ir às obras."""
    run = research.ResearchRun(pipeline.Job(term, {
        **DEFAULTS, "researchMode": "corpus", "searchType": "lexical", "sources": ["lo"], "termScope": "campo",
        "porteiraMode": "variantes", **st}))
    run.sources, run.selected = [{"indexId": "lo", "label": "LO"}], {"lo"}

    class Pool:
        def submit(self, *a, **k):
            return type("F", (), {"result": lambda s, timeout=None: None, "add_done_callback": lambda s, f: None})()

    run.pool = Pool()
    run.start_lexical()
    return run


CONFIRMADO = [{"termo": "Proéxis", "acepcao": "", "apoio": ["programação existencial"], "familia": ["maxiproéxis"],
               "fora": ["proéxises", "miniproéxis"]}]


@pytest.mark.parametrize("modo", ["each", "relation"])
def test_unificados_somam_as_formas_de_cada_conceito(modo):
    run = _busca(multiMode=modo, concepts=CONFIRMADO)
    for forma in ("PEX", "maxiproéxis", "programação existencial", "tenepessar", "tarefa energética"):
        assert forma in run.lex_query
    for fora in ("proéxises", "miniproéxis"):
        assert fora not in run.lex_query
    assert (" & " in run.lex_query) == (modo == "relation")
    if modo == "each":
        assert "PEX" in run.part_query["Proéxis"] and "PEX" not in run.part_query["Tenepes"]


@pytest.mark.parametrize("modo", ["each", "relation"])
def test_separados_deixam_as_formas_fora_da_consulta(modo):
    run = _busca(multiMode=modo, concepts=CONFIRMADO, corpusExpandView="separated")
    assert "PEX" not in run.lex_query and "maxiproéxis" not in run.lex_query
    assert {"PEX", "maxiproéxis", "programação existencial"} <= set(run._corpus_expanded["all"])


def test_so_os_termos_literais_nao_tem_formas_e_respeita_a_flexao_de_fora():
    run = _busca(multiMode="each", termScope="literal", concepts=CONFIRMADO)
    assert run._corpus_expanded is None
    assert not any(f in run.lex_query for f in ("PEX", "maxiproéxis", "proéxises"))
    assert "proéxises" in _busca(multiMode="each", termScope="literal").lex_query


def test_sem_ajuste_a_familia_e_a_do_thesaurus():
    assert "miniproéxis" in _busca(multiMode="each").lex_query


def test_a_porteira_vale_sobre_o_prefixo_ao_estudar_a_ideia():
    run = _busca("Proéxis", lexicalStem=True, fieldForms=["programação existencial"], familyForms=["maxiproéxis"])
    assert "*" not in run.lex_query
    assert "maxiproéxis" in run.lex_query and "programação existencial" in run.lex_query
    assert any("Prefixo das palavras" in w for w in run.warnings.list())
    assert run.job.settings["lexicalStem"] is True  # o Ajuste gravado não muda


@pytest.mark.parametrize("st", [{"termScope": "literal"}, {"porteiraMode": "off"}])
def test_o_prefixo_vale_no_literal_e_sem_porteira(st):
    run = _busca("Proéxis", lexicalStem=True, **st)
    assert "*" in run.lex_query and not run.stem_ignored


@pytest.mark.parametrize("modo", ["each", "relation"])
def test_separados_levam_os_trechos_a_lexica_expandida(tmp_path, monkeypatch, modo):
    class DuasListas(FakeMS):
        def linhas(self, query):
            if "PEX" in query:
                rows = [{"row": 40, "text": "A PEX e a Tenepes andam juntas.", "title": "B"}]
                if " & " not in query:
                    rows.append({"row": 41, "text": "A PEX orienta a vida.", "title": "C"})
                return {"totalFound": len(rows), "results": rows}
            return {"totalFound": 1, "results": [{"row": 1, "text": "A Proéxis e a Tenepes.", "title": "A"}]}

        def boolean_search(self, q, sid, limit):
            return self.linhas(q)

        def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
            return self.linhas(" | ".join([term, *(variants or [])]))

    job = _run(tmp_path, monkeypatch, DuasListas(), term="Proéxis e Tenepes", researchMode="corpus",
               searchType="lexical", termScope="campo", multiMode=modo, corpusExpandView="separated")
    assert job.status == "done", job.error
    lex = job.result["lexical"]
    achados = [it["row"] for s in lex.get("alsoRead") or [] for it in s["items"]]
    # em «cada um», o parágrafo 40 já traz «Tenepes»: é da lista principal
    assert set(achados) == ({40} if modo == "relation" else {41})
    assert "PEX" not in lex["query"]


def test_a_rota_aceita_a_familia_de_cada_conceito():
    req = ResearchRequest(term="Proéxis e Tenepes", concepts=[CONFIRMADO[0], {"termo": "Tenepes"}])
    assert req.concepts[0].familia == ["maxiproéxis"] and req.concepts[1].familia is None


def test_a_nota_le_o_sentido_confirmado_de_cada_conceito():
    run = _busca(multiMode="each", concepts=[{"termo": "Proéxis", "acepcao": "programação de vida", "apoio": [], "fora": []}])
    assert "programação de vida" in run.concept_rate_input("Proéxis")
    assert "programação de vida" not in run.concept_rate_input("Tenepes")


def test_sem_ajuste_a_forma_comum_demais_fica_fora(monkeypatch):
    monkeypatch.setattr(rare, "counts", lambda forms, ids: {f: 9000 if f == "tarefa energética" else 50 for f in forms})
    assert "tarefa energética" not in _busca(multiMode="each").lex_query
    confirmado = [{"termo": "Tenepes", "acepcao": "", "apoio": [], "fora": []}]
    assert "tarefa energética" in _busca(multiMode="each", concepts=confirmado).lex_query
