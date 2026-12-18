"""Ajuste «Abas» (1.5.039) com a estrutura de blocos (1.6.000, ADR 0005): a Compreensão (os blocos) sai sempre; as
Interrelações, com o Ajuste `interdisciplinar` ou na consulta «A e B» (1.6.003); as demais abas, se marcadas (sem
`tabs`, as do padrão)."""
import pytest
from pydantic import ValidationError

from app import cards
from app.routes_research import ResearchRequest
from app.prompts_cards import MODULE_ORDER


def test_sem_tabs_valem_as_do_padrao():
    assert all(cards.tab_on(a, {}) for a in cards.ABAS_ESCOLHA)  # nos testes, o padrão liga todas (conftest)
    assert not cards.tab_on("neo", {"tabs": ["mapa"]})


def test_ordem_ativa_so_traz_cards_do_registro():
    order = cards.active_order(MODULE_ORDER, {"tabs": ["neo", "terminologia"], "interdisciplinar": True})
    assert order and all(k in cards.CARDS for k in order)
    gone = {"analogias_parafatos", "analogias_atributos", "analogias_campos", "analogias_antagonicos", "descritores",
            "casuistica", "autopesquisa", "desambiguacao"}
    assert not gone & set(order) and not gone & set(cards.CARDS)  # saíram (os blocos tomaram o lugar)
    assert {"sinonimologia", "etimologia", "especialidades"} <= set(order)


def test_enabled_respeita_a_aba_e_o_ajuste():
    assert not cards.enabled("grafo", {"tabs": ["neo"]})
    assert cards.enabled("grafo", {"tabs": ["grafo"]})
    assert cards.enabled("tabelas_comparativas", {"tabs": [], "comparisonTables": True})


def test_interdisciplinar_desligado_no_padrao():
    assert ResearchRequest(term="x").interdisciplinar is False
    assert ResearchRequest(term="x", interdisciplinar=True).interdisciplinar is True
    assert not cards.enabled("especialidades", {})
    assert cards.enabled("especialidades", {"interdisciplinar": True, "tabs": []})  # e com ele a aba Interrelações


def test_interrelacoes_so_com_o_interdisciplinar_ou_varios_conceitos():
    assert not cards.tab_on("interrelacoes", {"tabs": []})
    assert cards.tab_on("interrelacoes", {"interdisciplinar": True})
    assert cards.tab_on("interrelacoes", {"multiMode": "relation"}) and cards.tab_on("interrelacoes", {"multiMode": "each"})


def test_abas_marcadas_e_essenciais():
    st = {"tabs": ["neo"]}
    for aba in cards.ABAS_SEMPRE + ("neo",):
        assert cards.tab_on(aba, st)
    for aba in ("terminologia", "verbetes", "pensatas", "grafo", "mapa", "caderno"):
        assert not cards.tab_on(aba, st)
    assert "compreensao" in cards.ABAS_SEMPRE and "interrelacoes" not in cards.ABAS_SEMPRE


def test_abas_padrao_mapa_e_caderno():
    assert ResearchRequest(term="x").tabs == ["mapa", "caderno", "taxonomia", "neo", "verbetes", "pensatas"]
    assert ResearchRequest(term="x", tabs=[]).tabs == []
    with pytest.raises(ValidationError):  # ids que não existem mais (antes da 1.6.003)
        ResearchRequest(term="x", tabs=["cosmo"])


def test_caderno_desligado_nao_monta_o_word(monkeypatch):
    from app import pipeline

    built = []
    monkeypatch.setattr(pipeline, "ResearchRun", lambda job: type("R", (), {"run": lambda self: None})())
    monkeypatch.setattr("app.report_docx.build_report", lambda *a: built.append(a))
    job = pipeline.Job("x", {"tabs": ["neo"]})
    pipeline._pipeline(job)
    rel = next(s for s in job.steps if s["id"] == "relatorio")
    assert rel["status"] == "done" and "sob demanda" in rel["detail"] and not built and "docx" not in job.result
