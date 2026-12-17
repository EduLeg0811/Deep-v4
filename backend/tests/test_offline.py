"""Testes sem rede: normalização, mineração de candidatos, recorte de parágrafos, sintaxe booleana."""
from app.associations import _balanced, inflection_key, mine
from app import synonyms
from app.synonyms import _is_derivation, paren_pairs
from app.textutil import contains_term, is_boolean, norm, plain, term_and_inflections, term_regexes, to_engine_syntax, trim_list_paragraph


def key(text: str) -> str:
    return inflection_key(norm(text))


def test_flexoes_agrupadas():
    assert key("holopensene") == key("holopensenes")
    assert key("Proéxis Grupal") == key("proéxis grupais")
    assert key("evoluciólogo") == key("evoluciólogos")
    assert key("proéxis") != key("compléxis")


def test_derivacao_nunca_e_sinonimo():
    assert _is_derivation("autoproéxis", "proéxis")
    assert _is_derivation("evoluciólogo extrafísico", "Evoluciólogo")
    assert not _is_derivation("Proéxis", "programação existencial")
    assert not _is_derivation("proéxis", "proéxis")  # mesma chave: flexão, não derivação


def test_pares_entre_parenteses():
    texts = ["O **Serenão** (Homo sapiens serenissimus) é o ápice.", "A ofiex (oficina extrafísica, ou ofiex pessoal)."]
    pairs = paren_pairs(texts, ["Serenão", "Homo sapiens serenissimus", "ofiex", "oficina extrafísica", "tenepes"])
    assert ("Homo sapiens serenissimus", "Serenão") in pairs
    assert ("oficina extrafísica", "ofiex") in pairs
    assert not any("tenepes" in p for p in pairs)


def test_evidencia_prefere_o_trecho_entre_parenteses(monkeypatch):
    """A linha de tabela vem primeiro no BM25, mas a IA vê o trecho «A (B)», em qualquer ordem dos termos."""
    respostas = {
        "Evoluciólogo Homo sapiens evolutiologus": {"totalFound": 4, "results": [
            {"text": "12. | Evoluciólogo | Homo sapiens evolutiologus | 75% do Serenão"}]},
        "Homo sapiens evolutiologus Evoluciólogo": {"totalFound": 1, "results": [
            {"text": "a hiperparapercuciência do *Homo sapiens evolutiologus* (Evoluciólogo), por exemplo."}]},
    }
    monkeypatch.setattr(synonyms.corpus_gate.lingua, "occurrences_multi", lambda q, _s, _n: respostas[q])
    total, trecho = synonyms._evidence("Evoluciólogo", "Homo sapiens evolutiologus")
    assert total == 5
    assert "Homo sapiens evolutiologus (Evoluciólogo)" in trecho
    respostas["Homo sapiens evolutiologus Evoluciólogo"]["results"] = []
    assert "75% do Serenão" in synonyms._evidence("Evoluciólogo", "Homo sapiens evolutiologus")[1]


def test_mineracao_tipos():
    paras = [
        "A *maxiproéxis* amplia a proéxis grupal da conscin.",
        "Toda proéxis grupal exige maxiproéxis e **recéxis**.",
        "A proéxis deve ser cumprida; a recéxis ajuda.",
    ]
    df, forms, kinds, _snips = mine(paras, "proéxis")
    assert df[key("maxiproéxis")] == 2 and "família" in kinds[key("maxiproéxis")]
    assert df[key("proéxis grupal")] == 2 and "locução" in kinds[key("proéxis grupal")]
    assert "ênfase" in kinds[key("recéxis")]
    assert key("proéxis deve") not in df  # verbo não forma locução


def test_lista_balanceada_por_tipo():
    ranked = [{"kinds": ["família"], "score": 10 - i, "n": i} for i in range(6)] + [
        {"kinds": ["locução"], "score": 1, "n": 99}]
    out = _balanced(ranked, 4)
    assert any(c["n"] == 99 for c in out)


def test_sintaxe_booleana():
    assert not is_boolean("proéxis")
    assert not is_boolean("proéxis grupal")
    assert is_boolean('"proéxis grupal" | tenepes')
    assert to_engine_syntax("proéxis AND tenepes") == "proéxis & tenepes"
    assert to_engine_syntax("proéxis OR tenepes NOT ofiex") == "proéxis | tenepes !ofiex"


def test_o_termo_e_as_suas_flexoes_por_ou():
    assert term_and_inflections("Consciência | consciencias") == ["Consciência", "consciencias"]
    for q in ("proéxis", "a & b", '"ser consciencial" | ego', "(a | b) & c", "a* | b", "a | !b",
              "proéxis | tenepes", "conscin | lúcida"):  # palavras diferentes não são um termo só
        assert term_and_inflections(q) is None, q


def test_a_busca_com_variantes_manda_as_formas_em_todas_as_paginas(monkeypatch):
    from app import mainserver as ms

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
        return Res({"results": [{"row": page * 200 + k} for k in range(200)], "totalFound": 500,
                    "nextCursor": str(page + 1) if page < 2 else ""})

    monkeypatch.setattr(ms._session, "post", post)
    out = ms.occurrences("Consciência", "dac", 400, "bm25", variants=["consciencias"])
    assert len(out["results"]) == 400 and len(pedidos) == 2
    assert all(p["variants"] == ["consciencias"] and p["term"] == "Consciência" for p in pedidos)
    pedidos.clear()
    ms.occurrences("Proéxis", "dac", 10)
    assert "variants" not in pedidos[0]


def test_termo_literal():
    pats = term_regexes("proéxis")
    assert contains_term("A **Proexis** grupal.", pats)
    assert not contains_term("A maxiproéxis apenas.", pats)


def test_recorte_de_lista_mantem_o_termo():
    items = [f"{i}. Item genérico número {i} sem relação, com texto longo de preenchimento." for i in range(1, 60)]
    items[30] = "31. A proéxis é o item que interessa."
    text, trimmed = trim_list_paragraph(" | ".join(items), term_regexes("proéxis"))
    assert trimmed and "proéxis" in plain(text) and len(text) < len(" | ".join(items))
