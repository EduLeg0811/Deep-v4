"""Testes sem rede: normalização, mineração de candidatos, recorte de parágrafos, sintaxe booleana."""
from app.associations import _balanced, inflection_key, mine
from app.synonyms import _is_derivation, paren_pairs
from app.textutil import contains_term, is_boolean, norm, or_of_words, plain, term_regexes, to_engine_syntax, trim_list_paragraph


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


def test_o_termo_com_as_suas_formas_e_so_palavras_por_ou():
    assert or_of_words("Consciência | consciencias") == ["Consciência", "consciencias"]
    for q in ("proéxis", "a & b", '"ser consciencial" | ego', "(a | b) & c", "a* | b", "a | !b"):
        assert or_of_words(q) is None, q


def test_termo_literal():
    pats = term_regexes("proéxis")
    assert contains_term("A **Proexis** grupal.", pats)
    assert not contains_term("A maxiproéxis apenas.", pats)


def test_recorte_de_lista_mantem_o_termo():
    items = [f"{i}. Item genérico número {i} sem relação, com texto longo de preenchimento." for i in range(1, 60)]
    items[30] = "31. A proéxis é o item que interessa."
    text, trimmed = trim_list_paragraph(" | ".join(items), term_regexes("proéxis"))
    assert trimmed and "proéxis" in plain(text) and len(text) < len(" | ".join(items))
