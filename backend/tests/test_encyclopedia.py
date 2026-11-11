"""A divisão da Enciclopédia escolhida nas obras vale também para quem busca verbetes por conta própria."""
from app import graph, showcase, sistematizacao, steps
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


def test_verbete_do_termo_par_e_remissiologia_seguem_a_divisao(monkeypatch):
    calls = []

    def occ(q, sid, n, mode):
        calls.append(sid)
        return {"results": [_v("Recin", "Waldo Vieira", sid)]}

    monkeypatch.setattr(steps.ms, "occurrences", occ)
    monkeypatch.setattr(steps.ms, "boolean_search", lambda q, sid, n: calls.append(sid) or {"results": []})
    monkeypatch.setattr(steps, "_definologia_titles", lambda t: [t])
    assert steps._find_definologia("Recin", "Recin", "ec_wv")["verbete"] == "Recin"
    steps.pair_verbetes(["recin", "recéxis"], "ec_wv")
    assert set(calls) - {"lo"} == {"ec_wv"}
    n_before = len(calls)
    # a Remissiologia lê os encontrados (sem busca própria), também na divisão
    found = [{"indexId": "ec_wv", "item": {"title": "Recin", "text": "x", "relevance": 0.9,
                                           "meta": [{"key": "author", "value": "Waldo Vieira"}]}},
             {"indexId": "ec", "item": {"title": "Recin Grupal", "text": "y", "relevance": 1.0,
                                        "meta": [{"key": "author", "value": "Marta Ramiro"}]}},
             {"indexId": "lo", "item": {"title": "Recin", "text": "z", "relevance": 0.5}}]
    cands = sistematizacao.remiss_candidates(found, "ec_wv")
    assert [c["title"] for c in cands["verbetes"]] == ["Recin"] and [c["title"] for c in cands["pensatas"]] == ["Recin"]
    assert len(calls) == n_before  # nenhuma busca nova


def test_grafo_le_os_verbetes_da_divisao(monkeypatch):
    """Os verbetes do grafo saem dos trechos que ele já tem (a base canônica), sem buscar a Enciclopédia (1.4.198)."""
    monkeypatch.setattr(graph.ms, "occurrences", lambda *a, **k: (_ for _ in ()).throw(AssertionError("buscou")))
    para = {"ref": {"sourceId": "ec_wv", "title": "Recin"}, "text": "recin"}
    assert [v["title"] for v in graph._verbetes("recin", [para], ["ec_wv", "lo"])] == ["Recin"]
    assert graph._verbetes("recin", [para], ["lo"]) == []  # a Enciclopédia fora das obras: nada a buscar
