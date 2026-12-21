"""As respostas gravadas do MainServer (tests/fixtures/mainserver_respostas, de `python -m tools.gravar_respostas`)
passam pela função do cliente que as lê. Sem rede: a sessão HTTP devolve a resposta gravada da rota. Uma mudança na
forma das respostas aparece aqui quando o arquivo é regravado, não numa pesquisa de abas vazias."""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

import numpy as np
import pytest

from app import config
from app import mainserver as ms
from app.thesaurus.corpus_stats import CorpusStats
from tools.gravar_respostas import CONTRATO, RESPOSTAS, arquivo
from app import mainserver_cache as ms_cache

ENDPOINTS: dict[str, dict[str, Any]] = json.loads(CONTRATO.read_text(encoding="utf-8"))["endpoints"]


def _gravada(endpoint: str) -> Any:
    return json.loads(arquivo(endpoint).read_text(encoding="utf-8"))["resposta"]


class _Resposta:
    def __init__(self, dado: Any):
        self.dado, self.ok, self.status_code, self.text = dado, True, 200, json.dumps(dado)[:300]

    def json(self) -> Any:
        return self.dado

    def raise_for_status(self) -> None:
        return None


class _Sessao:
    """Responde cada rota com a resposta gravada dela; o vocabulário termina na segunda página."""

    def __init__(self):
        self.chamadas: list[str] = []

    def _responde(self, metodo: str, url: str, params: dict[str, Any] | None) -> _Resposta:
        endpoint = f"{metodo} {urlsplit(url).path}"
        self.chamadas.append(endpoint)
        if endpoint == "GET /api/lexical/vocab" and (params or {}).get("after"):
            return _Resposta({"words": [], "nextAfter": None})
        return _Resposta(_gravada(endpoint))

    def get(self, url: str, params: dict[str, Any] | None = None, **_kw: Any) -> _Resposta:
        return self._responde("GET", url, params)

    def post(self, url: str, **_kw: Any) -> _Resposta:
        return self._responde("POST", url, None)


def _stats(sess: _Sessao) -> CorpusStats:
    stats = CorpusStats()
    stats._session = sess
    return stats


def _nao_vazio(x: Any) -> bool:
    return bool(x) if not isinstance(x, np.ndarray) else x.size > 0


_continuity = ms.continuity  # o conftest troca a do módulo em cada teste

# A rota e a leitura dela pelo cliente: devolve o que o app usa da resposta.
LEITURAS: dict[str, Callable[[_Sessao], Any]] = {
    "GET /api/health": lambda _s: ms.health()["ok"],
    "GET /api/semantic/indexes": lambda _s: ms.semantic_indexes(),
    "GET /api/lexical/sources": lambda _s: [c for c in [ms.lexical_catalog(refresh=True)]
                                           if c["sources"] and c["documents"] and c["corpusFingerprint"]],
    "GET /api/cons/termo_contexto": lambda _s: ms.term_context("Proéxis").get("definitions"),
    "POST /api/lexical/occurrences": lambda _s: ms.occurrences("Proéxis", "lo-tab", 2)["results"],
    "POST /api/lexical/search": lambda _s: ms.boolean_search("proéxis", "lo-tab", 2)["results"],
    "GET /api/lexical/paragraphs": lambda _s: ms.verbete_full("Subjetividade Objetiva Parapsíquica", "ec-all", entry_id="ec-all:v1680"),
    "POST /api/lexical/continuity": lambda _s: _continuity("tnp", [7])["blocks"],
    "GET /api/lexical/vocab": lambda s: _stats(s).vocab(),
    "POST /api/lexical/counts": lambda s: _stats(s).scoped_counts(["proéxis"], ["lo-tab"])["proéxis"],
    "POST /api/semantic/overview": lambda _s: [m for g in ms.semantic_overview("Proéxis", 2, 0.3, use_rag=False,
                                                                               source_ids=["lo-tab"])["groups"]
                                               for m in g["matches"]],
    "POST /api/semantic/vectors": lambda _s: ms.vectors([("lo", 20024)])[("lo", 20024)],
    "POST /api/semantic/embed": lambda _s: ms.embed(["proéxis"])[0],
    "POST /api/decisions": lambda _s: ms.decide("Proéxis é a programação existencial.",
                                                ENDPOINTS["POST /api/decisions"]["pedido"]["questions"]),
    "POST /api/llm": lambda _s: ms.llm("Responda só: ok", "ok?", model=config.DECISIONS_MODEL, cache="off",
                                       hedge_after=None),
}


def test_toda_rota_do_contrato_tem_leitura_e_resposta_gravada():
    assert set(LEITURAS) == set(ENDPOINTS)
    sem = [e for e, spec in ENDPOINTS.items() if not spec.get("pago") and not arquivo(e).is_file()]
    assert not sem, f"rotas sem resposta gravada (python -m tools.gravar_respostas): {sem}"
    assert {p.name for p in RESPOSTAS.glob("*.json")} <= {arquivo(e).name for e in ENDPOINTS}, "resposta de rota fora do contrato"


def test_verbete_descarta_resposta_de_outra_identidade(monkeypatch):
    monkeypatch.setattr(ms, "_session", _Sessao())
    assert ms.verbete_full("Subjetividade Objetiva Parapsíquica", "ec-all", entry_id="ec-all:v1680")
    assert ms.verbete_full("Outro título", "ec-all") is None
    assert ms.verbete_full("Subjetividade Objetiva Parapsíquica", "ec-all", entry_id="ec-all:v1") is None
    assert ms.verbete_full("Subjetividade Objetiva Parapsíquica", "ecwv") is None


@pytest.mark.parametrize("endpoint", sorted(ENDPOINTS))
def test_a_resposta_gravada_passa_pelo_cliente(endpoint, monkeypatch, tmp_path):
    if not arquivo(endpoint).is_file():
        pytest.skip("rota paga sem resposta gravada: DEEPRESEARCH_CONTRATO_PAGO=1 python -m tools.gravar_respostas")
    sess = _Sessao()
    monkeypatch.setattr(ms, "_session", sess)
    monkeypatch.chdir(tmp_path)
    with ms_cache.cache_decisions("off"):
        lido = LEITURAS[endpoint](sess)
    assert endpoint in sess.chamadas, f"{endpoint}: o cliente não chamou a rota"
    assert _nao_vazio(lido), f"{endpoint}: o cliente não leu nada da resposta gravada"
