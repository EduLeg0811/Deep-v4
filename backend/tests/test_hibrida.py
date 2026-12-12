"""A base híbrida da Busca Corpus no caderno: a fusão por posição (a mesma da aba «Híbrida») e a seção do .docx."""
import docx

from app import hibrida, report_docx


def _lex(sid: str, row: int, score: float, text: str | None = None):
    return {"id": f"{sid}:{row}", "rank": row, "row": row, "title": "", "text": text or f"Léxico {sid} {row}.",
            "trimmed": False, "score": score, "form": "holopensenes", "meta": []}


def _sem(sid: str, row, score: float, text: str | None = None):
    return {"indexId": sid, "source": f"Obra {sid}", "title": "", "text": text or f"Sentido {sid} {row}.",
            "score": score, "meta": [], "row": row}


def _src(sid: str, items):
    return {"indexId": sid, "label": f"Obra {sid}", "code": "", "items": items, "more": [], "total": len(items),
            "shown": len(items)}


def _res():
    return {"lexical": {"totalFound": 5, "sources": [_src("a", [_lex("a", 1, 30), _lex("a", 2, 10)]),
                                                      _src("b", [_lex("b", 5, 4), _lex("b", 6, 3)])]},
            "semantic": {"items": [_sem("c", 40, 0.8), _sem("a", 2, 0.7)], "more": [_sem("c", 40, 0.6)]}}


def test_a_fusao_intercala_e_nao_repete():
    out = hibrida.fuse(_res())
    # léxica das obras juntas pela nota relativa: a1 (1), b5 (1), b6 (0,75), a2 (0,33); a2 também na semântica
    assert [(x["indexId"], x.get("lexPos"), x.get("semPos")) for x in out] == [
        ("a", 4, 2), ("a", 1, None), ("c", None, 1), ("b", 2, None), ("b", 3, None)]
    assert out[0]["similarity"] == 0.7 and len(out) == 5  # o parágrafo repetido na reserva da semântica não volta


def test_sem_o_numero_o_mesmo_texto_e_o_mesmo_trecho():
    res = {"lexical": {"sources": [_src("a", [_lex("a", 1, 5, "O mesmo texto.")])]},
           "semantic": {"items": [_sem("a", None, 0.9, "o  mesmo texto.")]}}
    assert len(hibrida.fuse(res)) == 1


def _snapshot(search_type="hybrid"):
    return {"term": "holopensene", "createdAt": "2026-12-12T10:00:00",
            "settings": {"researchMode": "corpus", "searchType": search_type}, "result": _res(),
            "caderno": {"megacons": False}}


def test_a_secao_so_existe_na_busca_hibrida(tmp_path):
    assert "hibrida" in [c["id"] for c in report_docx.catalog(_snapshot(), tmp_path)]
    assert "hibrida" not in [c["id"] for c in report_docx.catalog(_snapshot("lexical"), tmp_path)]


def test_o_caderno_traz_a_base_hibrida_na_ordem_da_fusao(tmp_path):
    out = report_docx.build_report(_snapshot(), tmp_path / "c.docx")
    text = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    part = text[text.index("Base Híbrida"):]
    assert part.index("Léxico a 2.") < part.index("Léxico a 1.") < part.index("Sentido c 40.")
    assert "léxica e semântica" in part and "léxica · holopensenes" in part


def test_no_megacons_a_base_hibrida_entra_como_bloco(tmp_path):
    snap = _snapshot()
    snap["caderno"] = {}  # o formato inicial da Busca Corpus é o MEGACONS
    out = report_docx.build_report(snap, tmp_path / "c.docx")
    heads = [p.text for p in docx.Document(str(out)).paragraphs if p.style.name.startswith("Heading")]
    assert "Base Híbrida" in heads
