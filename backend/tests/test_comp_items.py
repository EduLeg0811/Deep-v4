from app.prompts import analogias_task, dossie_user
from app.steps import comp_items


def test_teto_de_itens_vai_ao_dossie_e_as_analogias():
    assert comp_items({}) == 12 and comp_items({"compItems": 20}) == 20
    assert "TETO DE ITENS POR LISTA: 20" in dossie_user("Proéxis", items=20)
    assert "Até 7 itens por bloco" in analogias_task("Proéxis", items=7)
    assert "COBERTURA DA BASE" in dossie_user("Proéxis") and "COBERTURA DA BASE" in analogias_task("Proéxis")


