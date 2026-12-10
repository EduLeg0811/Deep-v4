"""O Relatório com a Cronologia cujo primeiro parágrafo está fora da base canônica (ADR 0001, lote 3a)."""
from app.report_docx_base import Report
from app.report_docx_renders import render_neo


def test_cronologia_sem_texto_do_mais_antigo():
    neo = {"chronology": [{"source": "Projeciologia", "year": 1986, "docs": 3, "outsideCanon": True},
                          {"source": "700 Experimentos", "year": 1994, "docs": 2, "text": "O reurbex…", "cid": "T4"}]}
    rep = Report()
    render_neo(rep, "cronologia", neo)  # antes: KeyError 'text'
    render_neo(rep, "defcrono", {"defChronology": neo["chronology"]})
    texts = [p.text for p in rep.doc.paragraphs]
    assert any("não está na base canônica" in t for t in texts)
