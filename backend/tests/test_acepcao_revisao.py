"""Testes de regressão das Etapas 1 e 2: acepção, escopo, retomada de inventário e revisão das fontes."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from docx import Document

from app import (
    acepcao,
    bloco,
    corpus_integrity,
    inventario,
    mainserver as ms,
    report_docx,
    research_compare,
)
from app.citations import CitationBank
from app.run_context import ContextSteps


def test_resolve_sense_precedence_and_absence():
    st = {
        "acepcao": "global",
        "acepcaoOutras": ["outra-global"],
        "concepts": [
            {"termo": "Consciência", "acepcao": "o ser", "acepcaoOutras": ["a lucidez"]},
            {"termo": "Energossoma", "acepcao": "veículo energético"},
        ],
    }
    # 1. concepts[] wins over global
    assert acepcao.resolve_sense("consciencia", st, main_term="Consciência") == ("o ser", ["a lucidez"])
    # 2. second concept resolves its own sense even when not main_term
    assert acepcao.resolve_sense("Energossoma", st, main_term="Consciência") == ("veículo energético", [])
    # 3. global applies only to main_term
    st_global = {"acepcao": "a lucidez", "acepcaoOutras": ["o ser"]}
    assert acepcao.resolve_sense("Consciência", st_global, main_term="Consciência") == ("a lucidez", ["o ser"])
    assert acepcao.resolve_sense("Energossoma", st_global, main_term="Consciência") == (None, [])
    # 4. absent stays None (not fabricated)
    assert acepcao.resolve_sense("Consciência", {}, main_term="Consciência") == (None, [])
    # 5. bloco.sentido_da_redacao uses per-concept sense in multi-concept queries
    red = bloco.sentido_da_redacao("def base", st, principal=False, term="Energossoma", main_term="Consciência")
    assert "ACEPÇÃO ESTUDADA (confirmada na porteira): veículo energético." in red


def test_resolve_scope_explicit_empty_vs_missing_and_post_edit():
    # Explicit empty [] or ["__none__"] must stay empty, never fall back to defaults
    assert acepcao.resolve_scope({"sources": []}, default_sources=["ecwv", "lo-tab"]) == {
        "sources": [], "explicitEmpty": True, "origin": "settings.empty"
    }
    assert acepcao.resolve_scope({"sources": ["__none__"]}, default_sources=["ecwv", "lo-tab"]) == {
        "sources": [], "explicitEmpty": True, "origin": "settings.empty"
    }
    # Missing sources in old file falls back
    assert acepcao.resolve_scope({}, default_sources=["ecwv", "lo-tab"]) == {
        "sources": ["ecwv", "lo-tab"], "explicitEmpty": False, "origin": "fallback"
    }
    # Post-edit gives precedence to recorded provenance/scope over settings
    res = {"provenance": {"sources": [{"indexId": "lo-tab"}]}, "scope": {"sources": ["lo-tab"], "explicitEmpty": False}}
    assert acepcao.resolve_scope({"sources": ["ecwv"]}, result=res)["sources"] == ["lo-tab"]
    # Explicit empty saved in result.scope stays empty
    res_empty = {"scope": {"sources": [], "explicitEmpty": True}}
    assert acepcao.resolve_scope({"sources": ["ecwv"]}, result=res_empty) == {
        "sources": [], "explicitEmpty": True, "origin": "result.scope"
    }


def test_inventario_composta_preserva_acepcoes_e_exige_confirmacao_em_conflito(tmp_path: Path, monkeypatch):
    a = "A Técnica da Vigília amplia a lucidez do praticante."
    b = "A Técnica da Mobilização Básica de Energias atua no energossoma."
    data = {
        "id": "multi-1",
        "term": "Consciência e Energossoma",
        "query": "Consciência e Energossoma",
        "settings": {
            "sources": ["obra"],
            "concepts": [
                {"termo": "Consciência", "acepcao": "o ser"},
                {"termo": "Energossoma", "acepcao": "veículo energético"},
            ],
        },
        "result": {
            "multi": {"parts": ["Consciência", "Energossoma"], "mode": "each"},
            "parts": [
                {"term": "Consciência", "lexical": {"sources": [{"indexId": "obra", "label": "Obra", "items": [{"row": 1, "text": a}]}]}},
                {"term": "Energossoma", "lexical": {"sources": [{"indexId": "obra", "label": "Obra", "items": [{"row": 2, "text": b}]}]}},
            ],
            "provenance": {"sources": [{"indexId": "obra", "sourceRevision": "rev-2026-11"}]},
        },
    }

    def llm(_system, user, **_kw):
        if "Entrada: Consciência" in user:
            assert "Acepção: o ser" in user
            return json.dumps({"leituras": [{"id": "P1", "itens": [
                {"nome": "Técnica da Vigília", "vinculo": "amplia lucidez", "procedimento": "", "excerto": a, "tec": []}
            ]}]})
        assert "Entrada: Energossoma" in user
        assert "Acepção: veículo energético" in user
        return json.dumps({"leituras": [{"id": "P1", "itens": [
            {"nome": "Técnica da Mobilização Básica de Energias", "vinculo": "atua no energossoma",
             "procedimento": "", "excerto": b, "tec": []}
        ]}]})

    def decide(_rules, questions):
        return [{"name": q["name"], "probabilities": [{"value": "integral", "probability": 1.0}]} for q in questions]

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", decide)

    inv1, cits1 = inventario.advance(data, "Consciência", tec=False)
    inv2, cits2 = inventario.advance(data, "Energossoma", tec=False)
    assert inv1["acepcao"] == "o ser"
    assert inv2["acepcao"] == "veículo energético"
    assert inv1["corpusRevision"] == "rev-2026-11"
    assert cits1[0]["id"] == "T1" and cits2[0]["id"] == "T2"

    # Changing acepção triggers conflict without overwriting existing inventory
    data["settings"]["concepts"][0]["acepcao"] = "a lucidez"
    with pytest.raises(inventario.InventoryIdentityConflict) as exc_info:
        inventario.advance(data, "Consciência", tec=False)
    assert exc_info.value.details["code"] == "inventory_identity_conflict"
    assert data["result"]["inventarios"]["Consciência"]["acepcao"] == "o ser"

    # Explicit restart archives previous inventory and starts new one
    monkeypatch.setattr(ms, "llm", lambda _s, _u, **_kw: json.dumps({"leituras": [{"id": "P1", "itens": []}]}))
    restarted, _ = inventario.advance(data, "Consciência", tec=False, restart=True)
    assert restarted["acepcao"] == "a lucidez"
    assert len(data["result"]["inventariosHistorico"]["Consciência"]) == 1
    assert data["result"]["inventariosHistorico"]["Consciência"][0]["acepcao"] == "o ser"

    # Word renders both per-concept senses and corpus revision
    out_docx = tmp_path / "composta.docx"
    report_docx.build_report(data, out_docx, plan=["inventario:tecnicas@Energossoma"])
    full_text = "\n".join(p.text for p in Document(out_docx).paragraphs)
    assert "Energossoma: veículo energético" in full_text
    assert "rev-2026-11" in full_text


def test_revisao_das_fontes_conhecida_ausente_multipla_e_divergente(monkeypatch):
    # 1. Conhecida + múltipla (revisões distintas em obras diferentes)
    class FakeJob:
        def step(self, *_a, **_kw):
            pass

    class FakePool:
        def submit(self, fn, *a, **kw):
            class _F:
                def result(self):
                    return fn(*a, **kw)
            return _F()

    class DummyRun(ContextSteps):
        def __init__(self, st):
            self.job = FakeJob()
            self.r = {}
            self.term = "Consciência"
            self.query = "Consciência"
            self.st = st
            self.parts = []
            self.corpus_only = True
            self.gl_mode = "off"
            self.pool = FakePool()
            self.bank = CitationBank()

    monkeypatch.setattr(ms, "health", lambda: {"version": "2.0"})
    monkeypatch.setattr(ms, "lexical_sources", lambda: [
        {"indexId": "ecwv", "label": "EC", "fileStem": "ecwv", "recordCount": 100, "sourceRevision": "ec-rev-2"},
        {"indexId": "lo-tab", "label": "LO", "fileStem": "lo-tab", "recordCount": 50, "sourceRevision": "lo-rev-1"},
    ])
    monkeypatch.setattr(ms, "semantic_indexes", lambda: [
        {"indexId": "ecwv", "sourceRevision": "ec-rev-2", "fingerprint": "fp-ec", "sourceRows": 100},
    ])
    run = DummyRun({"sources": ["ecwv", "lo-tab"], "acepcao": "o ser"})
    run.start_context()
    prov = run.r["provenance"]
    assert prov["corpusRevisions"] == ["ec-rev-2", "lo-rev-1"]
    assert len(prov["semanticIndexes"]) == 1
    assert "ecwv=ec-rev-2" in corpus_integrity.format_revision(run.r)
    assert "lo-tab=lo-rev-1" in corpus_integrity.format_revision(run.r)
    assert run.r["acepcoes"]["Consciência"]["acepcao"] == "o ser"

    # 2. Ausente -> revisão desconhecida
    assert corpus_integrity.format_revision({"provenance": {"sources": [{"indexId": "ecwv"}]}}) == "revisão desconhecida"

    # 3. Índice atualizado após pesquisa -> diagnóstico preserva excerto salvo e detecta divergência
    diag = corpus_integrity.diagnosis(
        {"indexId": "ecwv", "recordCount": 2, "sourceRevision": "ec-rev-3"},
        {"sourceRevision": "ec-rev-2", "sourceRows": 2, "fingerprint": "fp-old"},
        [{"paragraph": 10, "text": "Parágrafo reescrito após atualização."}],
        [{"id": "T3", "row": 10, "text": "Texto original salvo na pesquisa."}],
    )
    assert diag["vector"] == "indice_vetorial_desatualizado"
    assert diag["citations"][0]["status"] == "divergente_ou_fora_da_amostra"
    assert diag["citations"][0]["savedExcerpt"] == "Texto original salvo na pesquisa."
    assert diag["citations"][0]["excerptHash"]

    # 4. research_compare usa identidade de passagem (T1 vs T9 no mesmo trecho) e reporta revisões
    snap_a = {
        "id": "a", "term": "Consciência", "query": "Consciência",
        "settings": {"acepcao": "o ser", "sources": ["ecwv"]},
        "result": {
            "provenance": {"corpusRevision": "rev-1", "sources": [{"indexId": "ecwv"}]},
            "citations": [{"id": "T1", "indexId": "ecwv", "row": 5, "text": "Definição X."}],
            "blocos": {"Consciência": {"definologia": {"itens": [
                {"titulo": "Ser", "texto": "é o ser [T1]", "citacoes": ["T1"], "sustentacao": "conferida"}
            ]}}},
        },
    }
    snap_b = {
        "id": "b", "term": "Consciência", "query": "Consciência",
        "settings": {"acepcao": "o ser", "sources": ["ecwv"]},
        "result": {
            "provenance": {"sources": [{"indexId": "ecwv"}]},
            "citations": [{"id": "T9", "indexId": "ecwv", "row": 5, "text": "Definição X."}],
            "blocos": {"Consciência": {"definologia": {"itens": [
                {"titulo": "Ser", "texto": "é o ser [T9]", "citacoes": ["T9"], "sustentacao": "conferida"}
            ]}}},
        },
    }
    diff = research_compare.compare(snap_a, snap_b)
    assert diff["events"] == []  # mesma passagem apesar de T1 != T9
    assert diff["beforeRevision"] == "rev-1"
    assert diff["afterRevision"] == "revisão desconhecida"
