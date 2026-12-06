"""1.6.007: um conceito tem o mesmo formato no topo do resultado (um termo) e em `parts[i]` (vários conceitos); os
dois escritores são conferidos rodando a pesquisa em `test_fiacao_comportamento.py`."""

from app import schema


def test_conceito_acha_a_parte_ou_o_proprio_resultado():
    um = {"term": "x", "canon": {"items": [1]}}
    assert schema.conceito(um, "x") is um and schema.conceitos(um, "x") == [("x", um)]
    a, b = {"term": "a", "canon": {}}, {"term": "b", "canon": {}}
    varios = {"parts": [a, b]}
    assert schema.conceito(varios, "b") is b and schema.conceitos(varios, "") == [("a", a), ("b", b)]
