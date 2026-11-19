"""1.6.007: um conceito tem o mesmo formato no topo do resultado (um termo) e em `parts[i]` (vários conceitos)."""
import re
from inspect import getsource

from app import run_concept, run_context, run_multi, schema


def _escritas(fonte: str, alvo: str) -> set[str]:
    return set(re.findall(alvo + r'\["(\w+)"\](?:\[\w+\])?\s*=', fonte))  # também r["modules"][key] = …


def test_os_dois_escritores_gravam_as_mesmas_chaves_do_conceito():
    um = _escritas(getsource(run_concept) + getsource(run_context), r"\br")
    varios = _escritas(getsource(run_multi.MultiSteps.part_job), "slot")
    contrato = set(schema.CHAVES_CONCEITO) - {"neologia", "aviso"}  # a Neologia (run_neology) e o aviso, à parte
    assert contrato <= um, sorted(contrato - um)
    assert contrato <= varios, sorted(contrato - varios)


def test_conceito_acha_a_parte_ou_o_proprio_resultado():
    um = {"term": "x", "canon": {"items": [1]}}
    assert schema.conceito(um, "x") is um and schema.conceitos(um, "x") == [("x", um)]
    a, b = {"term": "a", "canon": {}}, {"term": "b", "canon": {}}
    varios = {"parts": [a, b]}
    assert schema.conceito(varios, "b") is b and schema.conceitos(varios, "") == [("a", a), ("b", b)]
