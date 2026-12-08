"""Aba Caderno: escolha das seções salva na pesquisa e troca do template."""
import io
import json

import docx
import pytest
from fastapi.testclient import TestClient

from app import config, main, pipeline, routes_research, routes_template

JOB = "20261023-120000-abcdef"


def _data():
    return {"id": JOB, "term": "Proéxis", "query": "Proéxis", "status": "done", "settings": {},
            "createdAt": "2026-10-23T12:00:00", "finishedAt": "2026-10-23T12:01:00", "steps": [],
            "result": {"schema": 4, "modules": {"etimologia": {"content": "Origem A"}, "traducao": {"content": "Língua B"}},
                       "lexical": {"sources": [], "totalFound": 0}, "docx": "Proéxis.docx"}}


def test_caderno_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    (tmp_path / JOB).mkdir()
    (tmp_path / JOB / "result.json").write_text(json.dumps(_data()), encoding="utf-8")
    c = TestClient(main.app)
    got = c.get(f"/api/research/{JOB}/caderno").json()
    assert got["saved"] is False and "mod:traducao" in got["sections"]
    assert c.put(f"/api/research/{JOB}/caderno", json={"sections": ["mod:traducao", "mod:traducao"]}).json()["ok"]
    assert c.get(f"/api/research/{JOB}/caderno").json()["sections"] == ["mod:traducao"]
    text = "\n".join(p.text for p in docx.Document(str(tmp_path / JOB / "Proéxis.docx")).paragraphs)
    assert "Língua B" in text and "Origem A" not in text


def test_template_upload_and_reset(tmp_path, monkeypatch):
    custom = tmp_path / "custom" / "t.docx"
    monkeypatch.setattr(config, "CUSTOM_TEMPLATE", custom)
    c = TestClient(main.app)
    assert c.get("/api/template").json()["custom"] is False
    bad = c.post("/api/template", files={"file": ("x.docx", b"nada", "application/octet-stream")})
    assert bad.status_code == 400
    buf = io.BytesIO()
    docx.Document(str(config.TEMPLATE_DOCX)).save(buf)
    ok = c.post("/api/template", files={"file": ("meu.docx", buf.getvalue(), "application/octet-stream")}).json()
    assert ok["custom"] is True and ok["name"] == "meu.docx" and config.active_template() == custom
    assert c.delete("/api/template").json()["custom"] is False and not custom.exists()


def test_template_mantem_nome_anterior_se_a_troca_falhar(tmp_path, monkeypatch):
    custom = tmp_path / "t.docx"
    monkeypatch.setattr(config, "CUSTOM_TEMPLATE", custom)
    document = docx.Document(str(config.TEMPLATE_DOCX))
    old = io.BytesIO()
    document.save(old)
    assert routes_template.publish_template("caderno", old.getvalue(), "anterior.docx")["name"] == "anterior.docx"
    document.add_paragraph("Conteúdo novo")
    new = io.BytesIO()
    document.save(new)

    def blocked(tmp, path):
        raise PermissionError("template em uso")

    monkeypatch.setattr(routes_template, "replace_atomic", blocked)
    with pytest.raises(PermissionError):
        routes_template.publish_template("caderno", new.getvalue(), "novo.docx")
    assert custom.read_bytes() == old.getvalue()
    assert routes_template.template_info()["name"] == "anterior.docx"
    assert not list(tmp_path.glob(".*.tmp"))


def test_caderno_inclui_lexexp_e_verbetes_do_par(tmp_path, monkeypatch):
    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    (tmp_path / JOB).mkdir()
    snap = {
        "id": JOB, "term": "Proéxis", "query": "Proéxis", "status": "done", "settings": {},
        "createdAt": "2026-10-23T12:00:00", "finishedAt": "2026-10-23T12:01:00", "steps": [],
        "result": {
            "schema": 4, "modules": {}, "docx": "Proéxis.docx",
            "lexical": {
                "sources": [], "totalFound": 0,
                "alsoRead": [{
                    "indexId": "lo", "label": "Léxico de Ortopensatas", "code": "LO", "total": 2, "shown": 1,
                    "items": [{"row": 10, "rank": 0, "title": "Autoproéxis", "text": "Trecho expandido 1", "meta": []}],
                    "more": [{"row": 11, "rank": 1, "title": "Proéxis Grupal", "text": "Trecho expandido 2", "meta": []}],
                }],
            },
        },
    }
    (tmp_path / JOB / "result.json").write_text(json.dumps(snap), encoding="utf-8")
    c = TestClient(main.app)
    got = c.get(f"/api/research/{JOB}/caderno").json()
    ids = [it["id"] for it in got["catalog"]]
    assert "lexexp:lo" in ids
    assert c.put(
        f"/api/research/{JOB}/caderno",
        json={"sections": ["lexexp:lo"], "counts": {"lexexp:lo": 2}},
    ).json()["ok"]
    text = "\n".join(p.text for p in docx.Document(str(tmp_path / JOB / "Proéxis.docx")).paragraphs)
    assert "Trecho expandido 1" in text and "Trecho expandido 2" in text
