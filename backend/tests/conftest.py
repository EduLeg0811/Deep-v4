"""Torna o pacote `app` importável e marca os testes que dependem do MainServer."""
import os
import sys
from pathlib import Path

import pytest

# o Modo BOT sai desligado no padrão do app; os testes o ligam para que as rotas /api/bot continuem cobertas
os.environ.setdefault("DEEPRESEARCH_BOT_ENABLED", "1")
# o Catálogo TEC também sai desligado no padrão (ADR 0007); os testes o ligam pelo mesmo motivo
os.environ.setdefault("DEEPRESEARCH_TEC_ENABLED", "1")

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
    from app import mainserver_cache as ms_cache

    monkeypatch.setattr(ms_cache, "LLM_CACHE_DIR", tmp_path / "llm-cache")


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
    """Os testes das etapas rodam com todas as abas (o padrão do app, desde a 1.5.039, liga só Mapa e Caderno;
    test_focus_tab confere esse padrão)."""
    from app import cards
    from app.config import DEFAULTS

    monkeypatch.setitem(DEFAULTS, "tabs", list(cards.ABAS_ESCOLHA))


# As bases temáticas dos relacionais saíram da triagem na 1.6.003 (as perguntas deles estão na ficha); os testes do
# mecanismo da triagem (corte, mínimo, camadas, aspectos) usam estas, iguais às de antes.
def _niveis(*descs):
    return [{"label": str(i), "description": d} for i, d in enumerate(descs, start=1)]


TEMATICAS_DE_TESTE = {
    "desambiguacao": {"questions": ["Este trecho DISTINGUE «{term}» de outro termo?",
                                    "Este trecho separa o sentido técnico de «{term}» do comum?",
                                    "Este trecho aproxima «{term}» de um vizinho e diz o que os separa?"],
                      "levels": _niveis("a", "b", "c", "d", "e"),
                      "aspects": ("contrapontos", "relacoes", "definicao", "caracteristicas", "taxologia"),
                      "layers": ("nucleo", "familia"), "cut": 5, "min": 3, "max": 40},
    "antonimologia": {"questions": ["Este trecho aponta o OPOSTO de «{term}»?"], "levels": _niveis("a", "b", "c", "d", "e"),
                      "aspects": ("contrapontos",), "layers": ("nucleo", "familia"), "cut": 5, "min": 3, "max": 40},
    "autopesquisa": {"questions": ["Este trecho apresenta PERGUNTA DE AUTOPESQUISA sobre «{term}»?"],
                     "levels": _niveis("a", "b", "c", "d", "e"),
                     "aspects": ("atributos", "contextos", "caracteristicas", "taxologia"),
                     "layers": ("nucleo", "familia"), "cut": 5, "min": 0, "max": 25},
}


@pytest.fixture
def tematicas_de_teste(monkeypatch):
    from app import tematica

    for k, v in TEMATICAS_DE_TESTE.items():
        monkeypatch.setitem(tematica.TEMATICAS, k, v)
