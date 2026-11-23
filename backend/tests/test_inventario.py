"""Inventário de Técnicas com serviços gravados e Caderno real."""
import json
from pathlib import Path

from docx import Document

from app import inventario, mainserver as ms, report_docx


def test_tecnicas_retoma_e_exporta_o_mesmo_inventario(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(inventario, "MAX_EXCERPT_BYTES", 700)
    a = "A Técnica da Vigília pode favorecer a lucidez em condições de repouso."
    b = "O texto apenas menciona a Técnica da Fita."
    data = {"id": "fixture", "term": "Consciência", "query": "Consciência",
            "settings": {"sources": ["obra"], "acepcao": "lucidez"},
            "result": {"lexical": {"sources": [{
                "indexId": "obra", "label": "Obra",
                "items": [{"row": 1, "text": a, "title": "Método", "relevance": 0},
                          {"row": 2, "text": b, "title": "Menções"}],
            }]}, "canon": {"items": []}}}
    monkeypatch.setattr(inventario, "BATCH_BYTES", 260)
    original = inventario.candidates
    monkeypatch.setattr(inventario, "candidates", lambda d, term: original(d, term, budget=260))
    calls = 0

    def llm(_system, user, **_kw):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("interrompido")
        if "P1" in user:
            return json.dumps({"leituras": [{"id": "P1", "itens": [
                {"nome": "Técnica da Vigília", "vinculo": "pode favorecer a lucidez em repouso", "procedimento": "",
                 "excerto": a, "tec": [{"funcao": "causalidade", "excerto": a, "incerto": True}]},
            ]}]})
        return json.dumps({"leituras": [{"id": "P2", "itens": [
            {"nome": "Técnica da Fita", "vinculo": "desperta lucidez", "procedimento": "", "excerto": b, "tec": []},
        ]}]})

    def decide(_rules, questions):
        return [{"name": q["name"], "probabilities": [{"value": "integral" if a in q["instructions"] else
                                                         "sem_evidencia", "probability": 1}]}
                for q in questions]

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", decide)
    inv, new = inventario.advance(data, "Consciência", tec=True)
    assert inv["state"] == "parcial" and inv["examined"] == 1 and inv["pending"] == 1
    assert new[0]["id"] == "T1" and inv["itens"][0]["evidencias"][0]["tec"][0]["incerto"]
    inv, new = inventario.advance(data, "Consciência", tec=True)
    assert inv["state"] == "parcial" and inv["pending"] == 1 and not new
    inv, new = inventario.advance(data, "Consciência", tec=True)
    assert inv["state"] == "concluido" and inv["examined"] == 2 and not new
    assert [i["nome"] for i in inv["itens"]] == ["Técnica da Vigília"]
    assert len(data["result"]["citations"]) == 1
    report = tmp_path / "caderno.docx"
    report_docx.build_report(data, report, plan=["inventario:tecnicas@Consciência"])
    doc = Document(report)
    assert any(p.text == a for p in doc.paragraphs)
    anchors = [link.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}anchor")
               for link in doc.element.xpath(".//w:hyperlink")]
    bookmarks = [b.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}name")
                 for b in doc.element.xpath(".//w:bookmarkStart")]
    assert anchors and all(anchor in bookmarks for anchor in anchors)
