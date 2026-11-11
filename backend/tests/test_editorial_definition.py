"""Definologia (1.4.57): a definição literal e, abaixo, a Definição nuclear; sem definição literal, o aviso explícito."""
from app import report_docx

DOSSIE = ("### Definição nuclear\n**Definição.** A *monja* é o epíteto de uma Serenona, p. ex. a da lista. [T3] "
          "Sua atuação é íntima. [T1, T3]\n### Características\n- x")


def test_word_definologia_with_nuclear(tmp_path):
    import docx

    def text_of(result: dict) -> str:
        snap = {"term": "Monja", "settings": {}, "createdAt": "2026-10-25T10:00:00", "result": result,
                "caderno": {"sections": ["definologia", "dossie:0"]}}
        return "\n".join(p.text for p in docx.Document(str(report_docx.build_report(snap, tmp_path / "r.docx"))).paragraphs)

    no_canon = text_of({"dossie": DOSSIE})
    assert "Não foi encontrada definição literal no corpus." in no_canon and "Definição editorial" not in no_canon
    # 1.4.224: a Definição nuclear é a primeira seção do bloco Dossiê, não mais parte da Definologia
    assert "Definição Nuclear (síntese da IA)" not in no_canon
    assert no_canon.count("A monja é o epíteto de uma Serenona") == 1
    assert no_canon.index("Dossiê") < no_canon.index("A monja é o epíteto")  # no bloco Dossiê
    with_corpus = text_of({"dossie": DOSSIE, "corpusSense": {"items": [
        {"text": "A monja é a Serenona X.", "source": "Léxico", "title": "", "page": ""}]}})
    assert "Não foi encontrada definição literal" not in with_corpus and "A monja é a Serenona X." in with_corpus
