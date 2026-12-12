"""Testes da Fase 1 da Base Semântica: reutilização de `/api/semantic/vectors` e vetor composto local."""
from __future__ import annotations

from concurrent.futures import Future

import numpy as np

from app import mainserver as ms
from app.run_side import SideSteps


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
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **k: {"results": []})
    monkeypatch.setattr(ms, "vectors", lambda *a, **k: {})

    class _DummyJob:
        def check(self):
            return None

    class _DummyRun(SideSteps):
        def __init__(self):
            self.term = "consciência"
            self.sem_lex_filter = ""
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
    assert vec[1] > vec[0] > 0  # 65% contexto semântico, 35% termo bruto


def test_semantic_query_usa_centroide_real_sem_verbete_nem_glossario(monkeypatch):
    from app import semantic_query as sq

    monkeypatch.setattr(ms, "occurrences_multi", lambda term, srcs, n, order: {
        "results": [
            {"sourceId": "lo", "row": 10, "text": "A paraprocedência pré-ressomática revela a comunex de origem."},
            {"sourceId": "hsr", "row": 20, "text": "A paraprocedência cursista liga o intermissivista ao curso intermissivo."},
        ]
    })
    monkeypatch.setattr(ms, "vectors", lambda refs, row_base="lexical": {
        ("lo", 10): np.array([0.0, 1.0], dtype=np.float32),
        ("hsr", 20): np.array([0.0, 1.0], dtype=np.float32),
    })
    monkeypatch.setattr(ms, "embed", lambda texts: [np.array([1.0, 0.0], dtype=np.float32) for _ in texts])

    spec = sq.build_semantic_query("Paraprocedência cursista", "Paraprocedência cursista", ["lo", "hsr"])
    assert spec["contextSources"] == ["centróide do corpus"]
    assert spec["vector"] is not None and spec["vector"][1] > spec["vector"][0] > 0  # 75% centróide real do corpus
    assert "comunex de origem" in spec["anchorText"]
    assert "Paraprocedência cursista" in spec["rateInput"]
