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


def test_exemplos_do_termo_sao_longos_e_de_varias_obras():
    from app import semantic_query as sq

    longo = "O Transmentor acompanha os alunos do curso. " * 5
    rows = [{"sourceId": "mini-edu", "row": n, "text": f"Transmentor: irmão {n}"} for n in range(1, 9)]
    rows += [{"sourceId": "mini-edu", "row": n, "text": longo} for n in range(10, 14)]
    rows += [{"sourceId": s, "row": "7:1", "text": longo} for s in ("dac", "hsr", "pc", "tnp")]
    rows += [{"sourceId": "ne", "row": 3, "text": longo * 9}]
    refs = [ref for ref, _ in sq.pick_examples(rows)]
    assert refs == [("mini-edu", 10), ("mini-edu", 11), ("dac", 7), ("hsr", 7), ("pc", 7), ("tnp", 7)]


def test_exemplos_curtos_so_entram_quando_faltam_longos():
    from app import semantic_query as sq

    rows = [{"sourceId": "mini-edu", "row": 1, "text": "Transmentor: irmão"},
            {"sourceId": "dac", "row": 2, "text": "O Transmentor acompanha os alunos do curso. " * 5}]
    assert [ref for ref, _ in sq.pick_examples(rows)] == [("dac", 2), ("mini-edu", 1)]


def test_nota_da_ia_recebe_a_definicao_e_os_exemplos(monkeypatch):
    from app import semantic_query as sq

    exemplo = "O Transmentor acompanha os alunos do curso intermissivo na minitertúlia."
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **k: {
        "results": [{"sourceId": "dac", "row": 2, "text": exemplo}]})
    monkeypatch.setattr(ms, "vectors", lambda *a, **k: {})
    monkeypatch.setattr(ms, "embed", lambda texts: [np.array([1.0, 0.0], dtype=np.float32) for _ in texts])
    spec = sq.build_semantic_query("Transmentor", "Transmentor", ["dac"], glossary_text="Evoluciólogo do grupo. " * 100)
    assert "Evoluciólogo do grupo" in spec["rateInput"] and exemplo in spec["rateInput"]


def test_aba_semantica_da_busca_corpus_usa_o_minimo_dela_e_nao_o_corte_da_canonica(monkeypatch):
    from types import SimpleNamespace

    from app import run_side

    cortes = []
    monkeypatch.setattr(run_side, "semantic_items", lambda *a, min_relevance, **k: cortes.append(min_relevance) or {"items": []})

    def run(corpus_only: bool, cut: int) -> None:
        feito: Future = Future()
        feito.set_result({"groups": [], "_rateInput": "x"})

        def submit(fn):
            fn()
            return feito

        side = SideSteps.__new__(SideSteps)
        side.__dict__.update(
            st={"aiCanonCut": cut}, corpus_only=corpus_only, sem_raw_future=feito, term="Transmentor", dedupe=True,
            drop_literal=True, lex_sources=[], lex_query="", m_total=10, label_by_index={}, cand_factor=2, sem_want=10,
            warnings=SimpleNamespace(add=None), pool=SimpleNamespace(submit=submit),
            handoffs=SimpleNamespace(put=lambda *a: None), focused=lambda t: t, sense_ready=lambda: "",
            semantic_finished=lambda fut: None)
        side.start_semantic_finish()

    run(True, 2)
    run(True, 6)
    run(False, 2)
    assert cortes == [0.4, 0.6, 0.2]
