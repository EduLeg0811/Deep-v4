"""O corpus oficial do MainServer: catálogo de fontes, validação dos IDs, paginação léxica, IDs nativos, totais no
recorte da seleção e o índice semântico vazio.

Os testes offline simulam a sessão HTTP do cliente e conferem o pedido que sai; os marcados com `mainserver` rodam
contra o MainServer no ar e não fixam números do corpus (só a forma e as relações entre os totais)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import config, fontes, main, mainserver as ms, neology, pipeline, semantic_query
from app import mainserver_cache as ms_cache
from app.thesaurus.corpus_stats import CorpusStats


class _Resposta:
    def __init__(self, dado: Any, status: int = 200):
        self.dado, self.status_code = dado, status
        self.ok = status < 400
        self.text = str(dado)[:300]

    def json(self) -> Any:
        return self.dado

    def raise_for_status(self) -> None:
        if not self.ok:
            raise ms.MainServerError(f"HTTP {self.status_code}")


class _Sessao:
    """Grava cada pedido (rota e corpo) e responde com `responder(caminho, corpo)`."""

    def __init__(self, responder):
        self.responder = responder
        self.pedidos: list[tuple[str, dict[str, Any]]] = []

    def _vai(self, url: str, corpo: dict[str, Any] | None) -> _Resposta:
        caminho = url.split("://", 1)[-1].split("/", 1)[-1]
        caminho = "/" + caminho.split("?", 1)[0]
        self.pedidos.append((caminho, dict(corpo or {})))
        return _Resposta(self.responder(caminho, corpo or {}))

    def post(self, url: str, json: dict[str, Any] | None = None, **_kw: Any) -> _Resposta:
        return self._vai(url, json)

    def get(self, url: str, params: dict[str, Any] | None = None, **_kw: Any) -> _Resposta:
        return self._vai(url, params)


def _sem_indice(monkeypatch) -> None:
    monkeypatch.setattr(ms, "_sem_inventory", {"at": time.monotonic(), "indexes": []})


# ---------------------------------------------------------------- catálogo e seleção


def test_o_catalogo_tem_as_fontes_pesquisaveis_e_deixa_o_inventario_de_fora():
    ids = fontes.todas()
    assert {"ecwv", "ec-all", "lo-tab", "lo-intro", "tnp", "dac"} <= set(ids)
    docs = {d["index_id"] for d in ms.lexical_catalog()["documents"]}
    so_inventario = docs - set(ids)
    assert so_inventario, "o catálogo gravado perdeu os documentos só de inventário"
    assert not so_inventario & set(fontes.rotulos())  # o seletor lê os rótulos: o inventário não aparece nele
    assert fontes.rotulo("lo-intro") != fontes.rotulo("lo-tab")


def test_tres_casos_de_selecao_todas_nenhuma_e_invalida():
    assert fontes.conferir([]) == []  # todas, de propósito (contagens e tesauro: o corpus inteiro)
    assert fontes.selecao_pesquisa(["__none__"]) == ["__none__"]  # nenhuma obra, de propósito
    with pytest.raises(fontes.SelecaoFontes) as exc:
        fontes.validar([])
    assert exc.value.motivo == "vazia"
    with pytest.raises(fontes.SelecaoFontes) as exc:
        fontes.validar(["ecwv", "lo"])  # ID antigo: inválido fora da migração
    assert exc.value.motivo == "invalida" and exc.value.ids == ["lo"]
    with pytest.raises(fontes.SelecaoFontes) as exc:
        fontes.validar(["ec_authors"])
    assert exc.value.motivo == "retirada"
    mista = ["ecwv", "lo-tab", "lo-intro", "tnp"]
    assert fontes.validar(mista) == mista
    assert fontes.validar(["ec-all", "lo-tab"]) == ["ec-all", "lo-tab"]
    with pytest.raises(fontes.SelecaoFontes) as exc:
        fontes.validar(["ecwv", "ec-all", "lo-tab"])
    assert exc.value.motivo == "enciclopedia" and exc.value.ids == ["ecwv", "ec-all"]


def test_a_migracao_dos_ids_antigos_e_uma_so_e_mantem_lo_intro_e_lo_tab():
    antigos = ["200teat", "700exp", "ec_wv", "lo", "mini_arlindo", "proexis", "proj", "temas", "zefiro", "lo-intro"]
    novos, retiradas = fontes.migrar([*antigos, "ec"])
    assert novos == ["tea", "book-700-exp", "ecwv", "lo-tab", "mini-arlindo", "prox", "projeciologia", "tc", "zf",
                     "lo-intro"]
    assert retiradas == ["ec"]
    assert fontes.migrar(novos) == (novos, [])  # o ID oficial não muda
    assert fontes.validar(novos) == novos


def test_id_desconhecido_nao_chega_ao_mainserver(monkeypatch):
    """O MainServer aceita em silêncio um ID desconhecido nas ocorrências (o `ec` antigo dava 0 trechos com o total
    do corpus inteiro e um cursor): o cliente recusa antes de pedir."""
    sess = _Sessao(lambda caminho, corpo: {"sources": [], "documents": []})
    monkeypatch.setattr(ms, "_session", sess)
    for chamar in (lambda: ms.occurrences("recin", "ec", 5),
                   lambda: ms.occurrences_multi("recin", ["ecwv", "ec"]),
                   lambda: ms.occurrences_forms("recin", [], source_ids=["ec"]),
                   lambda: ms.boolean_search("recin", "ec", 5),
                   lambda: ms.paragraphs("ec", 0, 5)):
        with pytest.raises(ms.FonteInvalida):
            chamar()
    assert all(caminho == "/api/lexical/sources" for caminho, _ in sess.pedidos)  # só a renovação do catálogo


def test_payload_com_as_fontes_todas_cabe_nas_rotas(monkeypatch, tmp_path: Path):
    todas = [source for source in fontes.todas() if source != "ec-all"]
    assert len(todas) >= 39
    client = TestClient(main.app)
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")
    r = client.post("/api/bot/sessions", json={"sources": todas})
    assert r.status_code == 200, r.text
    from app.routes_research import ResearchRequest

    assert ResearchRequest(term="x", sources=todas).sources == todas


# ---------------------------------------------------------------- chamadas léxicas


def test_bm25_com_variantes_pede_a_pagina_2_pelo_cursor_com_as_mesmas_formas(monkeypatch):
    def responder(caminho, corpo):
        inicio = int(corpo.get("cursor") or 0)
        linhas = [{"row": i, "id": f"lo:tab:{i:08X}", "text": "t"} for i in range(inicio, min(inicio + corpo["pageSize"], 260))]
        prox = str(inicio + len(linhas)) if inicio + len(linhas) < 260 else None
        return {"totalFound": 260, "results": linhas, "nextCursor": prox, "corpusFingerprint": "fp"}

    sess = _Sessao(responder)
    monkeypatch.setattr(ms, "_session", sess)
    got = ms.occurrences("recin", "lo-tab", 250, variants=["recins", "reciclagem intraconsciencial"])
    assert len(got["results"]) == 250 and got["totalFound"] == 260
    p1, p2 = (c for _, c in sess.pedidos)
    assert p1["ordering"] == p2["ordering"] == "bm25" and p1["sourceIds"] == p2["sourceIds"] == ["lo-tab"]
    assert p1["variants"] == p2["variants"] == ["recins", "reciclagem intraconsciencial"]
    assert "cursor" not in p1 and p2["cursor"] == "200" and p2["pageSize"] == 50


def test_busca_booleana_devolve_o_id_nativo_do_registro(monkeypatch):
    sess = _Sessao(lambda caminho, corpo: {"totalFound": 2, "results": [
        {"row": 341, "title": "Afastamento", "text": "t", "data": {"id": "lo:tab:20720662", "text": "t"}},
        {"row": 342, "title": "Outro", "text": "t", "data": {}},
    ]})
    monkeypatch.setattr(ms, "_session", sess)
    got = ms.boolean_search("proéxis & casamento", "lo-tab", 5)
    assert sess.pedidos[0][1] == {"book": "lo-tab", "term": "proéxis & casamento", "limit": 5}
    assert [r["id"] for r in got["results"]] == ["lo:tab:20720662", "lo-tab:342"]  # sem ID nativo: a posição


def test_totais_ficam_no_recorte_da_selecao(monkeypatch):
    sess = _Sessao(lambda caminho, corpo: {"counts": {f: 3 for f in corpo["forms"]}})
    stats = CorpusStats()
    stats._session = sess
    assert stats.scoped_counts(["proéxis"], ["ecwv", "tnp"]) == {"proéxis": 3}
    assert sess.pedidos[0] == ("/api/lexical/counts", {"forms": ["proéxis"], "sourceIds": ["ecwv", "tnp"]})


def test_edicao_pesquisada_vem_do_catalogo_e_o_ano_da_1a_publicacao_do_config():
    assert neology.source_edition("projeciologia") == fontes.descricao("projeciologia").get("edition", "")
    assert neology.source_edition("projeciologia")  # o catálogo gravado traz a edição
    assert neology.source_year("projeciologia") == 1986  # a 1ª publicação, não a edição pesquisada
    assert neology.source_order("lo-intro") == neology.source_order("lo-tab")
    assert neology.source_year("zf") == 2014 and neology.source_order("zf") > neology.source_order("lo-tab")
    assert neology.source_order("inexistente") == 999


# ---------------------------------------------------------------- índice semântico vazio


def test_sem_indice_semantico_nenhuma_chamada_semantica_sai(monkeypatch):
    _sem_indice(monkeypatch)
    sess = _Sessao(lambda caminho, corpo: pytest.fail(f"chamada ao MainServer sem índice: {caminho}"))
    monkeypatch.setattr(ms, "_session", sess)
    with ms_cache.cache_decisions("off"):
        assert ms.semantic_overview("recin", 10, 0.3, source_ids=["ecwv"])["semanticUnavailable"] is True
        assert ms.vectors([("ecwv", 1), ("lo-tab", 2)]) == {("ecwv", 1): None, ("lo-tab", 2): None}
    monkeypatch.setattr(semantic_query, "corpus_centroid", lambda *a, **k: pytest.fail("centróide sem índice"))
    monkeypatch.setattr(ms, "embed", lambda texts: pytest.fail(f"embed sem índice: {texts}"))
    spec = semantic_query.build_semantic_query("recin", "recin", ["ecwv"], acepcao="reciclagem intraconsciencial",
                                               use_corpus_centroid=False)
    assert spec["semanticUnavailable"] is True and spec["vector"] is None
    assert sess.pedidos == []


def test_pesquisa_hibrida_sem_indice_termina_e_marca_a_indisponibilidade(tmp_path, monkeypatch):
    from .test_pipeline_offline import FakeMS, _run

    pedidos: list[str] = []
    overview_real, vectors_real = ms.semantic_overview, ms.vectors

    class SemIndice(FakeMS):
        """O FakeMS com a busca semântica e os vetores do cliente de verdade, sobre uma sessão que só grava."""

        def install(self, mp):
            super().install(mp)
            mp.setattr(ms, "semantic_overview", overview_real)
            mp.setattr(ms, "vectors", vectors_real)
            mp.setattr(ms, "_session", _Sessao(lambda caminho, corpo: pedidos.append(caminho) or {}))

    _sem_indice(monkeypatch)
    job = _run(tmp_path, monkeypatch, SemIndice(), searchType="hybrid")
    assert job.status == "done", job.error
    assert job.result["provenance"]["semanticUnavailable"] is True
    assert not [p for p in pedidos if p.startswith("/api/semantic/overview") or p.startswith("/api/semantic/vectors")]


def test_rotas_recusam_selecao_invalida_e_semantica_sem_indice(monkeypatch, tmp_path: Path):
    client = TestClient(main.app)
    monkeypatch.setattr(pipeline, "start_job", lambda *a, **k: pytest.fail("a pesquisa não podia começar"))
    r = client.post("/api/research", json={"term": "recin", "sources": ["ec"]})
    assert r.status_code == 422 and r.json()["detail"]["motivo"] == "retirada"
    r = client.post("/api/research", json={"term": "recin", "sources": ["lo-tab", "xyz"]})
    assert r.status_code == 422 and r.json()["detail"]["ids"] == ["xyz"]
    _sem_indice(monkeypatch)
    r = client.post("/api/research", json={"term": "recin", "sources": ["lo-tab"], "searchType": "semantic"})
    assert r.status_code == 409
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")
    r = client.post("/api/bot/sessions", json={"sources": ["ec_wv"]})
    assert r.status_code == 422 and r.json()["detail"]["ids"] == ["ec_wv"]


def test_bot_so_semantico_sem_indice_avisa_e_nao_busca(monkeypatch):
    from app.bot import mini_funnel, planejamento

    _sem_indice(monkeypatch)
    monkeypatch.setattr(planejamento, "planejar", lambda q: {"tipo": "conceito", "conceitos": ["Recin"]})
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [{"name": q["name"], "score": 4} for q in qs])
    monkeypatch.setattr(ms, "term_context", lambda _t: {})
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **k: pytest.fail("busca no modo só semântico"))
    res = mini_funnel.run_mini_funnel("O que é recin?", sources=["ecwv"], has_history=False, retrieval="semantica")
    assert res["semanticUnavailable"] is True and res["excerpts"] == []


# ---------------------------------------------------------------- contra o MainServer no ar


@pytest.fixture
def ao_vivo(mainserver):
    return mainserver


@pytest.mark.parametrize("fonte", ["ecwv", "lo-tab", "lo-intro", "tnp"])
def test_ao_vivo_cada_fonte_responde_no_proprio_recorte(ao_vivo, fonte):
    got = ms.occurrences("consciência", fonte, 3)
    assert got["results"], f"{fonte}: nenhum trecho"
    assert {r.get("sourceId") or r.get("book") for r in got["results"]} == {fonte}
    assert got["totalFound"] >= len(got["results"])
    assert got.get("corpusFingerprint") == ms.corpus_fingerprint()


def test_ao_vivo_selecao_mista_bm25_variantes_e_pagina_2(ao_vivo):
    mista = ["ecwv", "lo-tab", "lo-intro", "tnp"]
    multi = ms.occurrences_forms("consciência", ["consciencial"], page_size=5, source_ids=mista)
    assert multi["results"] and {r["sourceId"] for r in multi["results"]} <= set(mista)
    so = ms.occurrences_forms("consciência", ["consciencial"], page_size=5, source_ids=["tnp"])
    assert 0 < so["totalFound"] < multi["totalFound"]  # o total é o do recorte, não o do corpus
    assert multi.get("nextCursor")
    p2 = ms.occurrences_forms("consciência", ["consciencial"], page_size=5, cursor=multi["nextCursor"],
                              source_ids=mista)
    assert p2["results"] and not {r["id"] for r in p2["results"]} & {r["id"] for r in multi["results"]}


def test_ao_vivo_busca_booleana_com_id_nativo_e_paragrafo_com_record_id(ao_vivo):
    got = ms.boolean_search("proéxis", "lo-tab", 3)
    assert got["results"] and all(r["id"].startswith("lo:tab:") for r in got["results"])
    par = ms.paragraphs("lo-tab", 0, 2)
    assert par and all(p.get("recordId") for p in par)


def test_ao_vivo_id_desconhecido_e_recusado_pelos_dois_lados(ao_vivo):
    with pytest.raises(ms.FonteInvalida):
        ms.occurrences("recin", "ec", 5)
    res = ms._session.post(config.MAINSERVER_URL + "/api/lexical/search", json={"book": "ec", "term": "recin",
                                                                                "limit": 1}, timeout=30)
    assert res.status_code == 404
