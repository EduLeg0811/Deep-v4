"""Rotas HTTP que nenhum teste chamava (docs/STATUS.md, item 14): o caminho, a validação e o mapa de erros.

O serviço por trás de cada rota é simulado: o que se confere aqui é a rota (parâmetros que chegam ao serviço, 422 na
entrada inválida, 502 quando o MainServer falha, 404 quando falta a pesquisa), não o serviço, que tem testes próprios.
"""
import pytest
import requests
from fastapi.testclient import TestClient

from app import clusters, family, graph, main, mainserver as ms, pipeline
from app import corpus_context, schema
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
    got = client.get("/api/thesaurus", params={"term": "proéxis", "sources": "ecwv,lo-tab, "}).json()
    assert got["term"] == "proéxis" and got["formDisplay"] == {}
    assert seen == {"term": "proéxis", "srcs": ["ecwv", "lo-tab"]}


def test_thesaurus_indisponivel_vira_502(client, monkeypatch):
    def falha(*_a):
        raise RuntimeError("sem corpus")

    monkeypatch.setattr(service, "lookup", falha)
    r = client.get("/api/thesaurus", params={"term": "x"})
    assert r.status_code == 502 and "sem corpus" in r.json()["detail"]


def test_familia(client, monkeypatch):
    monkeypatch.setattr(family, "build", lambda term, srcs: {"term": term, "sources": srcs})
    assert client.get("/api/family", params={"term": "recin", "sources": "ecwv"}).json() == {"term": "recin", "sources": ["ecwv"]}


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

    def tempo(*_a, **_k):
        raise requests.ConnectTimeout("tempo esgotado")

    monkeypatch.setattr(corpus_context, "context", tempo)
    assert client.get("/api/corpus-context", params={"source": "ec", "row": "3"}).status_code == 502
    monkeypatch.setattr(corpus_context, "context", lambda s, r, n, extra=None, **_k: {"source": s, "extra": extra})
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
    assert client.post("/api/clusters/build", json={"sources": ["tnp"], "rebuild": False}).json() == {"ok": 1}
    assert seen == {"srcs": ["tnp"], "rebuild": False}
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


def test_busca_gravada_separa_ocorrencia_no_corpo_de_match_so_no_titulo(client, monkeypatch):
    source = {"indexId": "ec-all", "code": "EC-ALL", "label": "Enciclopédia", "total": 3, "shown": 2,
              "items": [{"title": "Autonomia lúcida", "text": "Controle.", "row": 10},
                        {"title": "Outra entrada", "text": "Cultivar a autonomia lúcida.", "row": 20}],
              "more": [{"title": "Autonomia lúcida", "text": "Emancipação consciente.", "row": 30}]}
    saved = {"status": "done", "settings": {"researchMode": "corpus"}, "result": {
        "lexical": {"query": '"autonomia lúcida" | "emancipação consciente"', "sources": [source], "totalFound": 3},
        "stats": [{"code": "EC-ALL", "total": 3, "shown": 2}],
    }}
    monkeypatch.setattr(pipeline, "load_saved", lambda _id: saved)
    result = client.get(f"/api/research/{JOB}").json()["result"]
    lexical = result["lexical"]
    assert lexical["totalFound"] == lexical["sources"][0]["total"] == 2
    assert [item["row"] for item in lexical["sources"][0]["items"]] == [20, 30]
    assert lexical["sources"][0]["more"] == []
    assert result["stats"][0]["total"] == 2
    assert saved["result"]["lexical"]["totalFound"] == source["total"] == 3
    assert [item["row"] for item in source["items"]] == [10, 20]


def _inventario(monkeypatch, *, tec_enabled):
    """A rota do inventário com a pesquisa, o serviço e a gravação simulados; devolve o que cada um recebeu."""
    from app import config, inventario, tec

    seen = {"saved": [], "ingest": []}
    data = {"id": JOB, "term": "recin", "status": "done", "revision": 3, "settings": {},
            "result": {"schema": schema.VERSAO}, "caderno": {"sections": ["visao"]}}
    monkeypatch.setattr(pipeline, "read_snapshot", lambda _id: data if _id == JOB else None)

    class Store:
        def save(self, job_id, payload, expected=None):
            seen["saved"].append((job_id, expected, list(payload["caderno"]["sections"])))

    monkeypatch.setattr(pipeline, "research_store", lambda: Store())

    def advance(d, term, *, tec, restart, scope):
        seen.update(term=term, tec=tec, restart=restart, scope=scope)
        return {"itens": []}, [{"id": "T1"}]

    monkeypatch.setattr(inventario, "advance", advance)
    monkeypatch.setattr(config, "TEC_ENABLED", tec_enabled)
    monkeypatch.setattr(tec, "ingest_after_done", lambda job_id: seen["ingest"].append(job_id))
    return seen


def test_inventario_de_tecnicas_avanca_e_grava_a_secao_do_caderno(client, monkeypatch):
    seen = _inventario(monkeypatch, tec_enabled=True)
    url = f"/api/research/{JOB}/inventario/tecnicas"
    got = client.post(url, json={"term": "recin", "tec": True, "scope": "canon"}).json()
    assert got == {"inventory": {"itens": []}, "citations": [{"id": "T1"}]}
    assert (seen["term"], seen["tec"], seen["restart"], seen["scope"]) == ("recin", True, False, "canon")
    assert seen["saved"] == [(JOB, 3, ["visao", "inventario:tecnicas@recin"])]
    assert seen["ingest"] == [JOB]


def test_inventario_de_tecnicas_sem_catalogo_tec_nao_o_alimenta(client, monkeypatch):
    seen = _inventario(monkeypatch, tec_enabled=False)
    assert client.post(f"/api/research/{JOB}/inventario/tecnicas", json={"term": "recin"}).status_code == 200
    assert seen["ingest"] == []


def test_inventario_de_tecnicas_valida_a_entrada(client, monkeypatch):
    _inventario(monkeypatch, tec_enabled=False)
    url = f"/api/research/{JOB}/inventario/tecnicas"
    assert client.post(url, json={"term": "outro"}).status_code == 400
    assert client.post(url, json={"term": "recin", "scope": "tudo"}).status_code == 422
    assert client.post(f"/api/research/{OTHER}/inventario/tecnicas", json={"term": "recin"}).status_code == 404


def test_inventario_de_tecnicas_em_conflito_de_identidade_e_409(client, monkeypatch):
    from app import inventario

    _inventario(monkeypatch, tec_enabled=False)

    def conflito(*_a, **_k):
        raise inventario.InventoryIdentityConflict("acepção mudou", {"campo": "acepcao"})

    monkeypatch.setattr(inventario, "advance", conflito)
    r = client.post(f"/api/research/{JOB}/inventario/tecnicas", json={"term": "recin"})
    assert r.status_code == 409 and r.json()["detail"] == {"message": "acepção mudou", "campo": "acepcao"}


def test_fonte_fora_do_catalogo_ou_retirada_e_422_com_o_motivo(client, monkeypatch):
    monkeypatch.setattr(family, "build", lambda term, srcs: {"term": term, "sources": srcs})
    r = client.get("/api/family", params={"term": "recin", "sources": "ec"})
    assert r.status_code == 422 and r.json()["detail"]["motivo"] == "retirada"
    r = client.get("/api/family", params={"term": "recin", "sources": "tnp,inexistente"})
    assert r.status_code == 422 and r.json()["detail"] == {
        "motivo": "invalida", "mensagem": "Fonte fora do catálogo do corpus: inexistente.", "ids": ["inexistente"]}
    assert client.get("/api/family", params={"term": "recin"}).json() == {"term": "recin", "sources": []}
    r = client.post("/api/clusters/build", json={"sources": ["lo"]})
    assert r.status_code == 422 and r.json()["detail"]["ids"] == ["lo"]
