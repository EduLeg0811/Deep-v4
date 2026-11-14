"""Aba Caderno: escolha das seções salva na pesquisa e troca do template."""
import io
import json

import docx
from fastapi.testclient import TestClient

from app import config, main, pipeline

JOB = "20261023-120000-abcdef"


def _data():
    return {"id": JOB, "term": "Proéxis", "query": "Proéxis", "status": "done", "settings": {},
            "createdAt": "2026-10-23T12:00:00", "finishedAt": "2026-10-23T12:01:00", "steps": [],
            "result": {"dossie": "### A\nx\n### B\ny", "modules": {}, "lexical": {"sources": [], "totalFound": 0},
                       "docx": "Proéxis.docx"}}


def test_caderno_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "load_saved", lambda jid: json.loads((tmp_path / jid / "result.json").read_text(encoding="utf-8")))
    (tmp_path / JOB).mkdir()
    (tmp_path / JOB / "result.json").write_text(json.dumps(_data()), encoding="utf-8")
    c = TestClient(main.app)
    got = c.get(f"/api/research/{JOB}/caderno").json()
    assert got["saved"] is False and "dossie:1" in got["sections"]
    assert c.put(f"/api/research/{JOB}/caderno", json={"sections": ["dossie:1", "dossie:1"]}).json()["ok"]
    assert c.get(f"/api/research/{JOB}/caderno").json()["sections"] == ["dossie:1"]
    text = "\n".join(p.text for p in docx.Document(str(tmp_path / JOB / "Proéxis.docx")).paragraphs)
    assert "B" in text.split("\n") and "A" not in text.split("\n")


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


def test_caderno_inclui_lexexp_sistematizacao_e_verbetes_do_par(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "load_saved", lambda jid: json.loads((tmp_path / jid / "result.json").read_text(encoding="utf-8")))
    (tmp_path / JOB).mkdir()
    snap = {
        "id": JOB, "term": "Proéxis", "query": "Proéxis", "status": "done", "settings": {},
        "createdAt": "2026-10-23T12:00:00", "finishedAt": "2026-10-23T12:01:00", "steps": [],
        "result": {
            "dossie": "", "modules": {}, "docx": "Proéxis.docx",
            "lexical": {
                "sources": [], "totalFound": 0,
                "alsoRead": [{
                    "indexId": "lo", "label": "Léxico de Ortopensatas", "code": "LO", "total": 2, "shown": 1,
                    "items": [{"row": 10, "rank": 0, "title": "Autoproéxis", "text": "Trecho expandido 1", "meta": []}],
                    "more": [{"row": 11, "rank": 1, "title": "Proéxis Grupal", "text": "Trecho expandido 2", "meta": []}],
                }],
            },
            "sistematizacao": {
                "sections": [
                    {"key": "definologia", "label": "Definologia", "focus": "Definir o termo.",
                     "items": [{"kind": "definicao", "head": "Essência", "text": "Conceito técnico."}]},
                    {"key": "remissiologia", "label": "Remissiologia", "focus": "Ver também.",
                     "items": [{"kind": "verbetes", "title": "Maxiproéxis (WV)", "text": "afinidade direta"}]},
                ],
            },
        },
    }
    (tmp_path / JOB / "result.json").write_text(json.dumps(snap), encoding="utf-8")
    c = TestClient(main.app)
    got = c.get(f"/api/research/{JOB}/caderno").json()
    ids = [it["id"] for it in got["catalog"]]
    assert "lexexp:lo" in ids
    assert "sist:definologia" in ids
    assert "sist:remissiologia" in ids
    assert c.put(
        f"/api/research/{JOB}/caderno",
        json={"sections": ["sist:definologia", "sist:remissiologia", "lexexp:lo"], "counts": {"lexexp:lo": 2}},
    ).json()["ok"]
    text = "\n".join(p.text for p in docx.Document(str(tmp_path / JOB / "Proéxis.docx")).paragraphs)
    assert "Conceito técnico." in text
    assert "Maxiproéxis (WV)" in text
    assert "Trecho expandido 1" in text and "Trecho expandido 2" in text
