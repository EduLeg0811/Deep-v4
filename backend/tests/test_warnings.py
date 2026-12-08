"""Falhas da IA não podem ser silenciosas (auditoria M5): cada etapa segue sem o refinamento e
registra um aviso. Sem rede: a Decisions API e o LLM são substituídos por versões que falham."""
import pytest

from app import associations, graph, mainserver as ms, rerank, steps, synonyms
from app.rerank import Warnings


def boom(*_args, **_kwargs):
    raise ms.MainServerError("Decisions API: HTTP 502 — indisponível")


@pytest.fixture()
def no_ai(monkeypatch):
    monkeypatch.setattr(ms, "decide", boom)
    monkeypatch.setattr(ms, "llm", boom)


def test_notas_de_trechos_falham_com_none(no_ai):
    assert rerank.rate_passages("x", "q", ["trecho"]) is None
    assert rerank.rate_passages("x", "q", []) == []  # nada a avaliar não é falha


def test_relevancia_falha_com_none_e_avisa(no_ai):
    assert rerank.relevant_terms("Proéxis", ["rotinas"]) is None
    w = Warnings()
    cands = [{"term": "rotinas"}, {"term": "maxiproéxis"}]
    assert rerank.keep_relevant("Proéxis", cands, warn=w.add) == cands
    assert w.list() == [rerank.NOISE_FILTER_OFF]


def test_sinonimos_sinalizam_falha(no_ai):
    res = synonyms.find_synonyms(["Proéxis", "programação existencial"])
    assert res["failed"] is True
    assert res["canonical"] == {"Proéxis": "Proéxis", "programação existencial": "programação existencial"}


def test_semantica_sem_filtro_avisa(no_ai):
    sem = {"groups": [{"matches": [{"text": "Texto longo o bastante sobre programação existencial e tarefas "
                                            "evolutivas da conscin.", "score": 0.6, "index_id": "lo",
                                    "metadata": {"title": "T"}}]}]}
    w = Warnings()
    out = steps.semantic_items(sem, [], [], 10, {}, rate_input="ctx", term="Proéxis", warn=w.add)
    assert len(out["items"]) == 1 and out["discardedByAI"] == 0
    assert any("Busca semântica" in m for m in w.list())


def test_termos_associados_avisam(no_ai, monkeypatch):
    cand = {"key": "maxiproexi", "term": "maxiproéxis", "cooccurrences": 5, "corpusTotal": 40,
            "kinds": ["família"], "score": 1.0, "snippet": ""}
    monkeypatch.setattr(associations, "rank_candidates",
                        lambda *_a: {"scope": "corpus inteiro", "paragraphs": 10, "candidates": [cand]})
    w = Warnings()
    with pytest.raises(ms.MainServerError):  # a seção em si depende do LLM: vira erro visível da seção
        associations.associated_terms("Proéxis", [], [], model="m", effort="low", warn=w.add)
    assert any("sinônimos" in m for m in w.list())
    assert any("ruído" in m for m in w.list())


def test_temas_e_descricoes_do_grafo_avisam(no_ai):
    nodes = [{"id": "a", "label": "maxiproéxis", "kind": "família"}, {"id": "b", "label": "tenepes", "kind": "ênfase"}]
    w = Warnings()
    clusters, descr = graph.themes_and_descriptions("Proéxis", nodes, "m", "low", w.add)
    assert clusters and set(descr) == {"a", "b"}  # agrupados por tipo
    assert any("temas" in m for m in w.list())
    assert any("descrições" in m for m in w.list())


def test_sem_falha_sem_aviso(monkeypatch):
    monkeypatch.setattr(ms, "decide", lambda _input, qs: [{"probability": 0.9} for _ in qs])
    w = Warnings()
    rerank.keep_relevant("Proéxis", [{"term": "maxiproéxis"}], warn=w.add)
    assert w.list() == []


def test_avisos_sem_repeticao():
    w = Warnings()
    for _ in range(3):
        w.add("igual")
    assert w.list() == ["igual"]
