"""Definologia (1.4.57): a definição literal; sem ela, o aviso explícito."""
from app import report_docx


def test_word_definologia(tmp_path):
    import docx

    def text_of(result: dict) -> str:
        snap = {"term": "Monja", "settings": {}, "createdAt": "2026-10-25T10:00:00", "result": result,
                "caderno": {"sections": ["definologia"]}}
        return "\n".join(p.text for p in docx.Document(str(report_docx.build_report(snap, tmp_path / "r.docx"))).paragraphs)

    no_canon = text_of({"schema": 4})
    assert "Não foi encontrada definição literal no corpus." in no_canon and "Definição editorial" not in no_canon
    with_corpus = text_of({"schema": 4, "corpusSense": {"items": [
        {"text": "A monja é a Serenona X.", "source": "Léxico", "title": "", "page": ""}]}})
    assert "Não foi encontrada definição literal" not in with_corpus and "A monja é a Serenona X." in with_corpus
