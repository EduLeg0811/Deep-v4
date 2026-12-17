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


CATALOGO = Path(__file__).resolve().parent / "fixtures" / "catalogo_lexico.json"


@pytest.fixture(autouse=True)
def catalogo_oficial(request, monkeypatch):
    """O catálogo léxico gravado (as 39 fontes do corpus oficial, `documents[].metadata` e `corpusFingerprint`) e um
    inventário semântico com um índice: a validação dos IDs não vai à rede, nem quando renova o catálogo. Os testes que usam o MainServer de
    verdade (`mainserver`) leem o catálogo dele. Um teste muda o inventário com `ms._sem_inventory`."""
    import json
    import time

    from app import mainserver as ms

    if "mainserver" in request.fixturenames:
        monkeypatch.setattr(ms, "_catalog", {"at": 0.0, "data": None})
        monkeypatch.setattr(ms, "_sem_inventory", {"at": 0.0, "indexes": None})
        return
    raw = json.loads(CATALOGO.read_text(encoding="utf-8"))
    data = {"sources": raw["sources"], "documents": raw["documents"], "corpusFingerprint": raw["corpusFingerprint"],
            "ids": frozenset(s["indexId"] for s in raw["sources"])}
    monkeypatch.setattr(ms, "CATALOG_TTL", 1e12)
    monkeypatch.setattr(ms, "continuity", lambda _source, _rows: {"marked": False, "blocks": []})
    monkeypatch.setattr(ms, "_catalog", {"at": time.monotonic(), "data": data})
    monkeypatch.setattr(ms, "_sem_inventory", {"at": time.monotonic(), "indexes": [{"id": "teste"}]})
    get_real = ms._session.get

    class _Catalogo:  # a renovação do catálogo lê o gravado: nenhum teste offline sai à rede por ele
        ok, status_code = True, 200

        def json(self):
            return raw

    def get(url, *a, **k):
        return _Catalogo() if str(url).endswith("/api/lexical/sources") else get_real(url, *a, **k)
    monkeypatch.setattr(ms._session, "get", get)
    if "revisao_no_mainserver" not in request.fixturenames:  # a revisão confirmada é a do catálogo gravado
        monkeypatch.setattr(ms, "confirmed_fingerprint", lambda max_age=0.0: ms.corpus_fingerprint())


@pytest.fixture
def revisao_no_mainserver():
    """Mantém `confirmed_fingerprint` de verdade, para o teste simular o MainServer (ver `catalogo_oficial`)."""


@pytest.fixture(autouse=True)
def tesauro_sem_revisao(request, monkeypatch):
    """O `data/thesaurus.json` serve de dado de língua nos testes, construído numa revisão qualquer do corpus: aqui o
    tesauro não é conferido com a revisão atual. Os testes da conferência pedem `tesauro_conferido`."""
    if "tesauro_conferido" in request.fixturenames:
        return
    from app.thesaurus import service

    monkeypatch.setattr(service, "compativel", lambda th, _revisao: th)


@pytest.fixture
def tesauro_conferido():
    """Mantém a conferência da revisão do corpus no carregamento do tesauro (ver `tesauro_sem_revisao`)."""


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
