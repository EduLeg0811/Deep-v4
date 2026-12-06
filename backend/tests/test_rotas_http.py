"""Rotas HTTP que nenhum teste chamava (docs/STATUS.md, item 14): o caminho, a validação e o mapa de erros.

O serviço por trás de cada rota é simulado: o que se confere aqui é a rota (parâmetros que chegam ao serviço, 422 na
entrada inválida, 502 quando o MainServer falha, 404 quando falta a pesquisa), não o serviço, que tem testes próprios.
"""
import pytest
from fastapi.testclient import TestClient

from app import clusters, family, graph, main, mainserver as ms, pipeline
from app import corpus_context
from app.thesaurus import hyphen, service

JOB = "20261206-120000-abcdef"
OTHER = "20261206-130000-fedcba"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(hyphen, "display_map", lambda data: {})
    return TestClient(main.app)


def test_thesaurus_passa_termo_e_obras(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(service, "lookup", lambda term, srcs: seen.update(term=term, srcs=srcs) or {"term": term})
    got = client.get("/api/thesaurus", params={"term": "proéxis", "sources": "ec,lo, "}).json()
    assert got["term"] == "proéxis" and got["formDisplay"] == {}
    assert seen == {"term": "proéxis", "srcs": ["ec", "lo"]}


def test_thesaurus_indisponivel_vira_502(client, monkeypatch):
    def falha(*_a):
        raise RuntimeError("sem corpus")

    monkeypatch.setattr(service, "lookup", falha)
    r = client.get("/api/thesaurus", params={"term": "x"})
    assert r.status_code == 502 and "sem corpus" in r.json()["detail"]


def test_familia(client, monkeypatch):
    monkeypatch.setattr(family, "build", lambda term, srcs: {"term": term, "sources": srcs})
    assert client.get("/api/family", params={"term": "recin", "sources": "ec"}).json() == {"term": "recin", "sources": ["ec"]}


def test_paragrafos_do_thesaurus_validam_a_entrada(client, monkeypatch):
    monkeypatch.setattr(service, "paragraphs", lambda forms, withf, limit, srcs, also: {"forms": forms, "limit": limit})
    assert client.post("/api/thesaurus/paragraphs", json={"forms": []}).status_code == 422
    assert client.post("/api/thesaurus/paragraphs", json={"forms": ["a"], "limit": 500}).status_code == 422
    assert client.post("/api/thesaurus/paragraphs", json={"forms": ["a"], "limit": 7}).json() == {"forms": ["a"], "limit": 7}


def test_expansao_do_thesaurus_limita_o_tamanho(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(service, "expand", lambda q, related, srcs, limit: seen.update(limit=limit) or {"q": q})
    client.get("/api/thesaurus/expand", params={"q": "x", "limit": 9999})
    assert seen["limit"] == 200
    client.get("/api/thesaurus/expand", params={"q": "x", "limit": 1})
    assert seen["limit"] == 10


def test_contexto_do_corpus_mapeia_falha_do_mainserver(client, monkeypatch):
    def falha(*_a, **_k):
        raise ms.MainServerError("fora do ar")

    monkeypatch.setattr(corpus_context, "context", falha)
    assert client.get("/api/corpus-context", params={"source": "ec", "row": "3"}).status_code == 502
    monkeypatch.setattr(corpus_context, "context", lambda s, r, n, extra=None: {"source": s, "extra": extra})
    got = client.get("/api/corpus-context", params={"source": "ec", "row": "3", "extra": "4,x,5"}).json()
    assert got == {"source": "ec", "extra": [4, 5]}


def test_integridade_de_obra_desconhecida_e_404(client, monkeypatch):
    monkeypatch.setattr(ms, "lexical_sources", lambda: [{"indexId": "lo"}])
    assert client.get("/api/corpus/integridade", params={"source": "ec"}).status_code == 404


def test_integridade_de_pesquisa_inexistente_e_404(client, monkeypatch):
    monkeypatch.setattr(ms, "lexical_sources", lambda: [{"indexId": "ec"}])
    monkeypatch.setattr(ms, "semantic_indexes", lambda: [])
    monkeypatch.setattr(corpus_context, "integrity_sample", lambda s, a, n: [])
    monkeypatch.setattr(pipeline, "load_saved", lambda _id: None)
    assert client.get("/api/corpus/integridade", params={"source": "ec", "researchId": JOB}).status_code == 404


def test_clusters_construir_e_cancelar(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(clusters.builder, "start", lambda srcs, rebuild: seen.update(srcs=srcs, rebuild=rebuild) or {"ok": 1})
    monkeypatch.setattr(clusters.builder, "cancel", lambda: {"cancelado": True})
    assert client.post("/api/clusters/build", json={"sources": ["ec"], "rebuild": False}).json() == {"ok": 1}
    assert seen == {"srcs": ["ec"], "rebuild": False}
    client.post("/api/clusters/build")
    assert seen == {"srcs": None, "rebuild": True}
    assert client.post("/api/clusters/cancel").json() == {"cancelado": True}


def test_revisao_do_glossario_vazia(client):
    assert client.get("/api/glossary/review").json() == {"items": []}
    r = client.get("/api/glossary/review.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")


def test_expandir_no_do_grafo_sem_pesquisa(client, monkeypatch):
    seen = {}

    def expand(label, existing, sources, **kw):
        seen.update(label=label, canon=kw["canon"])
        return {"nodes": []}

    monkeypatch.setattr(graph, "expand_node", expand)
    assert client.post("/api/graph/expand", json={"label": ""}).status_code == 422
    assert client.post("/api/graph/expand", json={"label": "  recin  "}).json() == {"nodes": []}
    assert seen == {"label": "recin", "canon": []}


def test_comparar_pede_duas_pesquisas_concluidas(client, monkeypatch):
    monkeypatch.setattr(pipeline, "load_saved", lambda _id: {"status": "done"} if _id == JOB else None)
    assert client.get(f"/api/research/{JOB}/comparar/{OTHER}").status_code == 404
    assert client.get(f"/api/research/{JOB}/comparar/nao-e-id").status_code == 422
