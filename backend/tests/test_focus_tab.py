"""Ajuste «Aba em foco» (focusTab, 1.4.218): só a aba escolhida e as que não dependem da IA são produzidas."""
from app import cards
from app.main import ResearchRequest
from app.prompts import MODULE_ORDER


def test_sem_foco_todas_as_abas():
    assert all(cards.tab_on(c.aba, {}) for c in cards.CARDS.values())
    assert cards.active_order(MODULE_ORDER, {"focusTab": ""}) == MODULE_ORDER


def test_foco_em_aprof_mantem_as_abas_sempre_ativas():
    st = {"focusTab": "aprof"}
    for aba in ("geral", "lexica", "lexexp", "semantica", "base", "aprof"):
        assert cards.tab_on(aba, st)
    for aba in ("dossie", "inter", "cosmo", "neo", "sist", "verbetes", "pensatas", "grafo"):
        assert not cards.tab_on(aba, st)


def test_foco_em_dossie_isola_o_dossie():
    st = {"focusTab": "dossie"}
    assert cards.tab_on("dossie", st)
    assert not cards.tab_on("aprof", st)
    assert ResearchRequest(term="x", focusTab="dossie").focusTab == "dossie"


def test_ordem_ativa_so_traz_os_cards_da_aba_em_foco():
    order = cards.active_order(MODULE_ORDER, {"focusTab": "aprof"})
    assert order and all(cards.CARDS[k].aba == "aprof" for k in order)
    assert {"analogias_parafatos", "analogias_atributos", "desambiguacao"} <= set(order)
    assert "sinonimologia" not in order and "etimologia" not in order and "analogias_campos" not in order


def test_enabled_respeita_a_aba_e_o_ajuste():
    assert not cards.enabled("grafo", {"focusTab": "aprof", "graphPrefetch": True})
    assert cards.enabled("grafo", {"graphPrefetch": True})
    assert not cards.enabled("sistematizacao", {"focusTab": "aprof", "sistematizacao": True})
    assert cards.enabled("tabelas_comparativas", {"focusTab": "aprof", "comparisonTables": True})


def test_ajuste_aceita_so_abas_conhecidas():
    assert ResearchRequest(term="x").focusTab == ""
    assert ResearchRequest(term="x", focusTab="aprof").focusTab == "aprof"


def test_ajuste_interdisciplinar_desabilita_especialidades():
    assert ResearchRequest(term="x").interdisciplinar is True
    assert ResearchRequest(term="x", interdisciplinar=False).interdisciplinar is False
    assert cards.enabled("especialidades", {})
    assert not cards.enabled("especialidades", {"interdisciplinar": False})
    assert "especialidades" in cards.active_order(MODULE_ORDER, {})
    assert "especialidades" not in cards.active_order(MODULE_ORDER, {"interdisciplinar": False})


# 1.5.039: Ajuste «Abas» — várias abas marcadas, além das essenciais
def test_abas_marcadas_e_essenciais():
    st = {"tabs": ["dossie", "neo"]}
    for aba in cards.ABAS_SEMPRE + ("dossie", "neo"):
        assert cards.tab_on(aba, st)
    for aba in ("aprof", "inter", "cosmo", "sist", "verbetes", "pensatas", "grafo", "mapa", "caderno"):
        assert not cards.tab_on(aba, st)
    # `tabs` vale sobre o antigo focusTab; vazio = só as essenciais
    assert not cards.tab_on("aprof", {"tabs": [], "focusTab": "aprof"})
    assert cards.tab_on("lexica", {"tabs": []})


def test_abas_padrao_dossie_mapa_caderno():
    assert ResearchRequest(term="x").tabs == ["dossie", "mapa", "caderno"]
    assert ResearchRequest(term="x", tabs=[]).tabs == []
    order = cards.active_order(MODULE_ORDER, {"tabs": ["dossie"]})
    assert not any(cards.CARDS[k].aba in ("aprof", "cosmo", "neo", "inter") for k in order if k in cards.CARDS)


def test_relacao_e_tabelas_seguem_sem_a_compreensao():
    st = {"tabs": [], "comparisonTables": True}
    assert cards.enabled("tabelas_comparativas", st)


def test_caderno_desligado_nao_monta_o_word(monkeypatch):
    from app import pipeline

    built = []
    monkeypatch.setattr(pipeline, "ResearchRun", lambda job: type("R", (), {"run": lambda self: None})())
    monkeypatch.setattr("app.report_docx.build_report", lambda *a: built.append(a))
    job = pipeline.Job("x", {"tabs": ["dossie"]})
    pipeline._pipeline(job)
    rel = next(s for s in job.steps if s["id"] == "relatorio")
    assert rel["status"] == "done" and "sob demanda" in rel["detail"] and not built and "docx" not in job.result
