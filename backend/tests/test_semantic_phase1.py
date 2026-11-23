"""Testes da Fase 1 da Base Semântica: reutilização de `/api/semantic/vectors` e vetor composto local."""
from __future__ import annotations

from concurrent.futures import Future

import numpy as np

from app import ficha, mainserver as ms
from app.run_side import SideSteps


def test_ficha_vetores_reaproveita_vectors_e_fallback_embed(monkeypatch):
    embed_calls: list[list[str]] = []

    def fake_vectors(items, row_base="lexical"):
        assert row_base == "lexical"
        assert items == [("ec", 10), ("dac", 20)]
        return {("ec", 10): np.array([3.0, 4.0], dtype=np.float32), ("dac", 20): None}

    def fake_embed(texts):
        embed_calls.append(list(texts))
        return [np.array([0.0, 2.0], dtype=np.float32) for _ in texts]

    monkeypatch.setattr(ms, "vectors", fake_vectors)
    monkeypatch.setattr(ms, "embed", fake_embed)

    mat = ficha.vetores(
        ["texto 1", "texto 2", "texto 3"],
        "consciência",
        refs=[("ec", 10), ("dac", 20), None],
    )
    assert mat.shape == (3, 2)
    assert np.allclose(mat[0], [0.6, 0.8])
    assert np.allclose(mat[1], [0.0, 1.0])
    assert np.allclose(mat[2], [0.0, 1.0])
    assert embed_calls == [["texto 2", "texto 3"]]


def test_ficha_vetores_zero_embed_quando_todos_estao_no_indice(monkeypatch):
    monkeypatch.setattr(
        ms, "vectors",
        lambda items, row_base="lexical": {(s.lower(), int(r)): np.array([1.0, 0.0], dtype=np.float32) for s, r in items},
    )
    monkeypatch.setattr(ms, "embed", lambda _texts: (_ for _ in ()).throw(AssertionError("não deveria chamar embed")))

    mat = ficha.vetores(["texto 1", "texto 2"], "proéxis", refs=[("ec", 1), ("lo", 2)])
    assert mat.shape == (2, 2)
    assert np.allclose(mat[0], [1.0, 0.0])


def test_deep_semantic_query_usa_vetor_composto_sem_rag(monkeypatch):
    seen: dict = {}

    def fake_embed(texts):
        seen["embed"] = list(texts)
        return [np.array([1.0, 0.0], dtype=np.float32), np.array([0.0, 1.0], dtype=np.float32)]

    def fake_overview(query, limit, min_score, use_rag, model, effort, **kw):
        seen["overview"] = {
            "query": query, "limit": limit, "min_score": min_score,
            "use_rag": use_rag, "model": model, "effort": effort, **kw,
        }
        return {"groups": []}

    monkeypatch.setattr(ms, "embed", fake_embed)
    monkeypatch.setattr(ms, "semantic_overview", fake_overview)

    class _DummyJob:
        def check(self):
            return None

    class _DummyRun(SideSteps):
        def __init__(self):
            self.st = {"semanticMinScore": 0.45, "model": "gpt-6-luna", "effort": "low", "acepcao": "o ser inteligente"}
            self.dedupe = True
            self.job = _DummyJob()
            self.ctx_future = Future()
            self.ctx_future.set_result("**Consciência**: entidade pensante.")

        def works(self):
            return ["ec", "dac"]

    run = _DummyRun()
    run.deep_semantic_query("consciência", 40)

    assert seen["overview"]["use_rag"] is False
    assert seen["overview"]["source_ids"] == ["ec", "dac"]
    assert seen["overview"]["exclude_lexical"] is True
    assert "o ser inteligente" in seen["embed"][1]
    assert "entidade pensante" in seen["embed"][1]
    vec = seen["overview"]["vector"]
    assert vec is not None and np.isclose(np.linalg.norm(vec), 1.0)
    assert vec[0] > vec[1] > 0  # 70% query, 30% contexto
