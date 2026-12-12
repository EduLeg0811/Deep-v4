"""A divisão da Enciclopédia escolhida nas obras vale também para quem busca verbetes por conta própria."""
from app import graph, showcase
from app.encyclopedia import ec_index, in_division


def _v(title, author, sid="ec"):
    return {"id": f"{sid}:{title}", "sourceId": sid, "row": 1, "title": title, "text": "**Definologia**. x" * 3,
            "metadata": {"title": title, "author": author, "number": 1}}


def test_divisao_entre_as_obras():
    assert ec_index(["lo", "ec_wv"]) == "ec_wv"
    assert ec_index(["ec_authors", "dac"]) == "ec_authors"
    assert ec_index(["lo", "dac"]) == "ec"  # sem a Enciclopédia: a inteira
    wv, other = _v("Recin", "Waldo Vieira"), _v("Recin Grupal", "Marta Ramiro")
    assert in_division(wv, "ec_wv") and not in_division(other, "ec_wv")
    assert in_division(other, "ec_authors") and not in_division(wv, "ec_authors")
    assert in_division(other, "ec")


def test_vitrine_le_so_a_divisao_entre_os_encontrados():
    def f(title, author, sid="ec"):
        meta = [{"key": "author", "label": "Autor", "value": author}]
        return {"indexId": sid, "item": {"row": len(title), "title": title, "text": "x", "relevance": 1.0, "meta": meta}}

    found = [f("Recin", "Waldo Vieira", "ec_wv"), f("Recin Grupal", "Marta Ramiro")]  # a semântica traz a inteira
    assert [s["row"]["title"] for s in showcase.from_found(found, "ec", "ec_wv")] == ["Recin"]
    assert {s["row"]["title"] for s in showcase.from_found(found, "ec")} == {"Recin", "Recin Grupal"}




def test_grafo_le_os_verbetes_da_divisao(monkeypatch):
    """Os verbetes do grafo saem dos trechos que ele já tem (a base canônica), sem buscar a Enciclopédia (1.4.198)."""
    monkeypatch.setattr(graph.ms, "occurrences", lambda *a, **k: (_ for _ in ()).throw(AssertionError("buscou")))
    para = {"ref": {"sourceId": "ec_wv", "title": "Recin"}, "text": "recin"}
    assert [v["title"] for v in graph.term_verbetes("recin", [para], ["ec_wv", "lo"])] == ["Recin"]
    assert graph.term_verbetes("recin", [para], ["lo"]) == []  # a Enciclopédia fora das obras: nada a buscar


def test_o_total_da_divisao_e_o_do_autor_mesmo_com_o_limite_cheio(monkeypatch):
    """STATUS, item 99: `ec_wv` pede a Enciclopédia inteira e filtra pelo autor; o total é o do autor, também quando
    o limite enche antes de o cursor acabar."""
    from app import mainserver as ms

    pages = [[{"row": p * 200 + i, "text": "t", "metadata": {"author": "Waldo Vieira" if i % 4 == 0 else "Outro"}}
              for i in range(200)] for p in range(3)]
    pedidos = []

    class Res:
        ok = True

        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

    def post(url, json=None, timeout=None):
        pedidos.append(json)
        page = int(json.get("cursor") or 0)
        return Res({"results": pages[page], "totalFound": 600, "nextCursor": str(page + 1) if page < 2 else ""})

    monkeypatch.setattr(ms._session, "post", post)
    out = ms.occurrences("Consciência", "ec_wv", 20)
    assert len(out["results"]) == 20 and out["totalFound"] == 150
    assert all(p["sourceIds"] == ["ec"] for p in pedidos) and len(pedidos) == 3
    outros = ms.occurrences("Consciência", "ec_authors", 500)
    assert outros["totalFound"] == 450 and len(outros["results"]) == 450
    assert all(r["metadata"]["author"] == "Outro" for r in outros["results"])
    assert "totalIsLowerBound" not in outros

    def falha_na_contagem(url, json=None, timeout=None):
        if json.get("cursor") == "2":
            raise ms.requests.ConnectionError("caiu")
        return post(url, json, timeout)

    monkeypatch.setattr(ms._session, "post", falha_na_contagem)
    parcial = ms.occurrences("Consciência", "ec_wv", 20)
    assert len(parcial["results"]) == 20 and parcial["totalFound"] == 100 and parcial["totalIsLowerBound"]

    monkeypatch.setattr(ms, "EC_COUNT_PAGES", 1)
    monkeypatch.setattr(ms._session, "post", post)
    pedidos.clear()
    teto = ms.occurrences("Consciência", "ec_wv", 20)
    assert len(pedidos) == 2 and teto["totalFound"] == 100 and teto["totalIsLowerBound"]


def test_a_pagina_que_falha_antes_de_encher_o_limite_ainda_e_erro(monkeypatch):
    import pytest

    from app import mainserver as ms

    class Res:
        ok = True

        def json(self):
            return {"results": [{"row": 1, "text": "t", "metadata": {"author": "Outro"}}], "totalFound": 9,
                    "nextCursor": "1"}

    def post(url, json=None, timeout=None):
        if json.get("cursor"):
            raise ms.requests.ConnectionError("caiu")
        return Res()

    monkeypatch.setattr(ms._session, "post", post)
    with pytest.raises(ms.requests.ConnectionError):
        ms.occurrences("Consciência", "ec_wv", 20)
