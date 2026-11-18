"""Torna o pacote `app` importável e marca os testes que dependem do MainServer."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="session")
def mainserver():
    """Pula o teste se o MainServer (porta 8000) não estiver no ar."""
    from app import mainserver as ms

    try:
        ms.health()
    except Exception:  # noqa: BLE001
        pytest.skip("MainServer indisponível")
    return ms


@pytest.fixture(autouse=True)
def isolated_llm_cache(monkeypatch, tmp_path):
    """Cada teste tem o seu cache do LLM: respostas simuladas não vazam para outros testes nem para o app."""
    from app import mainserver

    monkeypatch.setattr(mainserver, "LLM_CACHE_DIR", tmp_path / "llm-cache")


@pytest.fixture(autouse=True)
def no_graph_prefetch(monkeypatch):
    """Os testes não disparam o grafo em segundo plano (chamadas reais, em thread, depois do teste)."""
    from app import pipeline

    monkeypatch.setattr(pipeline, "AFTER_DONE", [])


@pytest.fixture(autouse=True)
def isolated_glossary_review(monkeypatch, tmp_path):
    """A lista de revisão do glossário de cada teste fica no tmp (não suja a do app)."""
    from app import glossary

    monkeypatch.setattr(glossary, "REVIEW_PATH", tmp_path / "glossary_review.json")


@pytest.fixture(autouse=True)
def isolated_durations(monkeypatch, tmp_path):
    """As durações típicas aprendidas de cada teste ficam no tmp (pesquisas simuladas não ensinam o app)."""
    from app import durations

    monkeypatch.setattr(durations, "PATH", tmp_path / "durations.json")
    monkeypatch.setattr(durations, "_cache", None)


@pytest.fixture(autouse=True)
def default_templates(monkeypatch, tmp_path):
    """Os testes usam os templates do projeto, não os enviados na aba Caderno (templates/custom)."""
    from app import config

    monkeypatch.setattr(config, "CUSTOM_TEMPLATE", tmp_path / "custom" / "caderno_template.docx")
    monkeypatch.setattr(config, "CUSTOM_MEGACONS_TEMPLATE", tmp_path / "custom" / "megacons_template.docx")


@pytest.fixture(autouse=True)
def all_tabs(monkeypatch):
    """Os testes das etapas rodam com todas as abas (o padrão do app, desde a 1.5.039, liga só Dossiê, Mapa e Caderno;
    test_focus_tab confere esse padrão)."""
    from app import cards
    from app.config import DEFAULTS

    # sem a «Compreensão (blocos)»: com ela, os blocos substituem os cards de hoje (ADR 0004, fase 8; test_arranjos)
    monkeypatch.setitem(DEFAULTS, "tabs", [t for t in cards.ABAS_ESCOLHA if t != "blocos"])
