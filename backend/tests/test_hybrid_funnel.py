"""Busca híbrida: os trechos semânticos (sem o termo literal, já com nota da IA) também concorrem no funil."""
from app import pipeline, rare

from .test_pipeline_offline import FakeMS, _run


class HybridMS(FakeMS):
    def install(self, mp):
        super().install(mp)
        mp.setattr(pipeline.ms, "semantic_overview", self.semantic_overview)
        # o campo semântico do termo (rare.semantic) tem os próprios testes; aqui só a busca da aba Semântica
        mp.setattr(rare, "semantic", lambda *a, **k: [])

    def semantic_overview(self, term, n, min_score, rag=False, model="", effort="", **k):
        texts = ["Programação de vida planejada antes do renascimento, com metas evolutivas definidas no curso.",
                 "O planejamento intermissivo orienta as escolhas da conscin ao longo de toda a vida humana atual.",
                 "Completismo existencial depende de cumprir as tarefas assumidas antes de ressomar nesta dimensão."]
        matches = [{"text": t, "score": 0.8 - i / 100, "metadata": {"title": f"Semântico {i}", "number": 900 + i},
                    "index_id": "lo"} for i, t in enumerate(texts)]
        return {"groups": [{"matches": matches}], "ragContext": {}}


def test_hibrida_leva_a_semantica_ao_dossie(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, HybridMS(), searchType="hybrid")
    assert job.status == "done", job.error
    r = job.result
    assert len(r["semantic"]["items"]) >= 1
    # todos os aprovados pela IA concorrem à base, não só os exibidos na lista
    assert r["reading"]["candidates"] == 6 + 3
    assert r["reading"]["semanticRead"] == 3
    assert not any("via" in it for it in r["semantic"]["items"])  # a aba semântica não recebe a marca do funil
    assert "pool" not in r["semantic"]  # o resultado guarda só a lista e a reserva


def test_so_semantica_le_os_paragrafos_do_termo_sem_lista(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, HybridMS(), searchType="semantic")
    assert job.status == "done", job.error
    r = job.result
    lex = r["lexical"]
    assert lex["skipped"] and lex["sources"] == [] and lex["totalFound"] == 0  # sem lista léxica (nem no Word)
    assert lex["literal"]["totalFound"] > 0 and lex["literal"]["sources"]  # a contagem literal, para o Panorama
    assert r["reading"]["candidates"] == 6 + 3  # a base leu os parágrafos com o termo e os semânticos
    step = next(s for s in job.steps if s["id"] == "lexica")
    assert step["status"] == "done" and "sem lista" in step["detail"]


def test_lexica_nao_muda(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, HybridMS())
    assert job.status == "done", job.error
    assert job.result["reading"]["candidates"] == 6 and "semanticRead" not in job.result["reading"]


def test_varios_conceitos_so_semantica_tambem_le_o_termo(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, HybridMS(), term="Paradireito e Cosmoética", multiMode="each", searchType="semantic")
    assert job.status == "done", job.error
    r = job.result
    assert r["lexical"]["skipped"] and r["lexical"]["sources"] == [] and r["lexical"]["literal"]["totalFound"] > 0
    assert all(not p.get("error") for p in r["parts"]) and r["relation"]["done"]


def test_word_traz_a_estatistica_da_semantica(tmp_path):
    """Só semântica: a Estatística das Fontes do Word conta os trechos dela por obra e cita o termo literal."""
    import docx

    from app import report_docx

    item = lambda src: {"indexId": src.lower(), "source": src, "title": "T", "text": "trecho", "meta": [], "score": 0.7}  # noqa: E731
    snap = {"term": "Antigargalo", "settings": {"searchType": "semantic"}, "result": {
        "modules": {}, "definologia": None,
        "lexical": {"sources": [], "totalFound": 0, "skipped": True, "zeroSources": [],
                    "literal": {"totalFound": 6, "sources": [{"indexId": "lo", "label": "LO", "total": 6}]}},
        "semantic": {"items": [item("LO"), item("LO"), item("DAC")], "more": [item("EC")]}}}
    assert any(c["id"] == "panorama" for c in report_docx.catalog(snap))
    out = report_docx.build_report(snap, tmp_path / "r.docx")
    text = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    assert "4 trechos da busca semântica em 3 obras" in text
    assert "Com o termo literal: 6 parágrafos" in text
