"""1.4.177: o termo digitado todo em maiúsculas é normalizado; siglas e a caixa escolhida pela pessoa ficam."""
import pytest

from app.casing import normalize_term


@pytest.mark.parametrize("typed,expected", [
    ("PROÉXIS", "Proéxis"),
    ("ESTADO MUNDIAL", "Estado mundial"),
    ("TÉCNICA DA RECÉXIS", "Técnica da recéxis"),
    ("EV", "EV"),            # sigla do Thesaurus (Estado Vibracional)
    ("CEAEC", "CEAEC"),      # termo-cabeça escrito em maiúsculas
    ("proéxis", "proéxis"),  # a caixa escolhida pela pessoa fica
    ("Waldo Vieira", "Waldo Vieira"),
    ("WALDO VIEIRA", "Waldo vieira"),  # palavra desconhecida numa frase não vira sigla
    ("proexis & EV", "proexis & EV"),  # consulta booleana não se mexe
    ("  PROÉXIS ", "Proéxis"),
])
def test_normalize_term(typed, expected):
    assert normalize_term(typed) == expected


def test_requests_normalize_the_term():
    from app.routes_research import CheckTermRequest, FieldRequest, ResearchRequest

    assert CheckTermRequest(term="PROÉXIS").term == "Proéxis"
    assert FieldRequest(term="ESTADO MUNDIAL").term == "Estado mundial"
    assert ResearchRequest(term="EV").term == "EV"
