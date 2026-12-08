"""O contrato do resultado (app/contrato.py; STATUS, item 9): a tela lê os tipos gerados dele, e a pesquisa grava o
que ele declara."""
from pathlib import Path

import pytest

from app import contrato

FRONT = Path(__file__).resolve().parents[2]


def test_o_contrato_da_tela_esta_em_dia():
    """Se falhar, rode python -m tools.exportar_registro (na pasta backend)."""
    assert (FRONT / contrato.RESULTADO_TS).read_text(encoding="utf-8") == contrato.resultado_ts()


def test_a_conferencia_acusa_chave_nova_tipo_trocado_e_ausencia():
    assert contrato.conferir({"modules": {}}) == []
    assert contrato.conferir({"modules": {}, "novidade": 1}) == ["result.novidade: chave fora do contrato (ResearchResult)"]
    assert contrato.conferir({}) == ["result.modules: chave obrigatória ausente (ResearchResult)"]
    assert contrato.conferir({"modules": {}, "warnings": [1]}) == ["result.warnings[0]: esperado str, veio int"]
    assert contrato.conferir({"modules": {}, "multi": {"mode": "single", "parts": []}})  # «single» não é modo de partes
    meta = {"bloco": "b", "nome": "n", "itens": [], "base": [], "fraca": False, "origens": [], "meta": {"livre": 1}}
    assert contrato.conferir(meta, contrato.Bloco) == []  # BlocoMeta é aberto


@pytest.mark.parametrize("kw", [{}, {"multiMode": "each"}, {"multiMode": "relation"}], ids=["um", "each", "relation"])
def test_a_pesquisa_grava_o_que_o_contrato_declara(tmp_path, monkeypatch, kw):
    from tests.test_pipeline_offline import FakeMS, _run

    term = "Paradireito e Cosmoética" if kw else "Proéxis"
    job = _run(tmp_path, monkeypatch, FakeMS(), term=term, **kw)
    assert job.status == "done", job.error
    erros = contrato.conferir(job.result)
    assert not erros, "\n".join(erros)


def _ms_hibrido():
    from app import pipeline
    from tests.test_pipeline_offline import FakeMS

    class HibridoMS(FakeMS):
        def install(self, mp):
            super().install(mp)
            mp.setattr(pipeline.ms, "semantic_overview", self.semantic)

        def semantic(self, *_a, **_kw):
            trecho = {"text": "Um trecho recuperado pela proximidade semântica da consulta nas obras do corpus.",
                      "index_id": "lo", "row": 10, "lexical_row": 10, "score": 0.8, "metadata": {"number": 10}}
            return {"groups": [{"matches": [trecho]}]}

    return HibridoMS()


def test_a_pesquisa_hibrida_grava_o_que_o_contrato_declara(tmp_path, monkeypatch):
    from tests.test_pipeline_offline import _run

    job = _run(tmp_path, monkeypatch, _ms_hibrido(), term="Proéxis", searchType="hybrid")
    assert job.status == "done", job.error
    assert job.result["semantic"]["items"], "o caso híbrido confere trechos semânticos de verdade"
    erros = contrato.conferir(job.result)
    assert not erros, "\n".join(erros)
    job.result["semantic"]["items"][0]["novidade"] = 1
    assert any("semantic.items[0].novidade" in e for e in contrato.conferir(job.result))
