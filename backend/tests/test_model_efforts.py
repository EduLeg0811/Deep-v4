import pytest
from fastapi import HTTPException

from app.config import DEFAULTS, MODEL_EFFORTS, MODELS, PRICES, effort_for
from app.routes_research import check_models


def test_cada_modelo_tem_esforcos_e_preco():
    assert set(MODEL_EFFORTS) == set(MODELS) == set(PRICES)
    assert "none" not in MODEL_EFFORTS["gpt-6.1-sol"]
    assert "none" in MODEL_EFFORTS["gpt-6-luna"] and "none" in MODEL_EFFORTS["gpt-6.1-terra"]


def test_esforco_mais_proximo():
    assert effort_for("gpt-6.1-sol", "none") == "low"
    assert effort_for("gpt-6.1-sol", "high") == "high"
    assert effort_for("gpt-6-luna", "none") == "none"


def test_validacao_por_modelo():
    check_models([(DEFAULTS["reasoningModel"], DEFAULTS["dossieEffort"]), ("gpt-6-luna", "none")])
    with pytest.raises(HTTPException):
        check_models([("gpt-6.1-sol", "none")])
    with pytest.raises(HTTPException):
        check_models([("gpt-7", "low")])


def test_papeis_de_ia_seguem_os_ajustes():
    from app.config import AI_ROLES, PAPEIS, role_model

    for mk, ek in AI_ROLES.values():  # todo nível tem padrão válido
        assert DEFAULTS[mk] in MODELS and DEFAULTS[ek] in MODEL_EFFORTS[DEFAULTS[mk]]
    assert set(n for n, _ in PAPEIS.values()) == set(AI_ROLES)
    # 1.6.006: o papel segue o modelo do nível; o esforço próprio dele (o do custo de antes) fica
    assert role_model({}, "orquestrador") == (DEFAULTS["reasoningModel"], "low")
    assert role_model({"reasoningModel": "gpt-6.1-sol", "dossieEffort": "high"}, "orquestrador") == ("gpt-6.1-sol", "low")
    assert role_model({"interModel": "gpt-6.1-terra", "interEffort": "high"}, "interdisciplinar") == ("gpt-6.1-terra", "high")
    assert role_model({"model": "gpt-6.1-sol"}, "corretor") == ("gpt-6.1-sol", "low")  # o sol não aceita «none»
    assert role_model({"model": "gpt-6-luna", "effort": "medium"}, "grafo") == ("gpt-6-luna", "medium")


def test_pesquisa_recusa_modelo_invalido_em_qualquer_papel():
    from app.routes_research import check_roles

    check_roles(dict(DEFAULTS))
    with pytest.raises(HTTPException):
        check_roles({**DEFAULTS, "model": "gpt-inexistente"})
    with pytest.raises(HTTPException):
        check_roles({**DEFAULTS, "reasoningModel": "gpt-6.1-sol", "dossieEffort": "none"})


def test_o_mesmo_do_raciocinio_e_o_modelo_das_secoes():
    """1.4.187: «o mesmo» (reasoningModel vazio, das versões antigas) segue o modelo das seções, não o padrão terra."""
    from app.config import role_model

    assert role_model({"model": "gpt-6-luna", "reasoningModel": "", "dossieEffort": "low"}, "raciocinio") == ("gpt-6-luna", "low")
    assert role_model({"reasoningModel": ""}, "raciocinio")[0] == DEFAULTS["model"]
