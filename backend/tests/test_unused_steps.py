from app import pipeline


def _steps(settings):
    return {s["id"]: s for s in pipeline.Job("cosmoética", settings).steps}


def test_ajustes_desligados_nascem_pulados_com_motivo():
    st = _steps({"searchType": "lexical", "graphPrefetch": False, "showcaseTotal": 0, "sistematizacao": False,
                 "orchestratorReview": False})
    for sid in ("semantica", "grafo", "vitrines", "sistema", "revisao"):
        assert st[sid]["status"] == "skipped" and st[sid]["detail"].startswith("Não será processada:")
    assert st["lexica"]["status"] == "pending"


def test_semantica_mantem_a_lexica_para_a_base_e_hibrida_nada():
    st = _steps({"searchType": "semantic"})  # a léxica corre sem lista: a base lê os parágrafos com o termo
    assert st["lexica"]["status"] == "pending" and st["semantica"]["status"] == "pending"
    assert all(s["status"] == "pending" for s in _steps({"searchType": "hybrid", "graphPrefetch": True, "showcaseTotal": 5}).values())


def test_pular_de_novo_mantem_o_motivo_inicial():
    job = pipeline.Job("x", {"searchType": "lexical"})
    job.step("semantica", "skipped", "Tipo de pesquisa: léxica")
    sem = next(s for s in job.steps if s["id"] == "semantica")
    assert sem["detail"] == "Não será processada: tipo de pesquisa léxica"
