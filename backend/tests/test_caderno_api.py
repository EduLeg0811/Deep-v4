"""Aba Caderno: escolha das seções salva na pesquisa e troca do template."""
import io
import json

import docx
import pytest
from fastapi.testclient import TestClient

from app import config, main, pipeline, routes_research, routes_template
from app.report_docx import build_report, initial_plan
from app.report_docx_sections import catalog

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


def test_caderno_secoes_de_estudo_e_escolha_salva(tmp_path, monkeypatch):
    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    pasta = tmp_path / JOB
    pasta.mkdir()
    snap = _data()
    trecho = {"id": "T1", "source": "Obra A", "indexId": "dac", "text": "Texto do corpus.", "row": 1}
    snap["result"].update({
        "canon": {"items": [trecho]}, "citations": [trecho],
        "sense": {"base": "Sentido consolidado", "natureza": "fenomeno", "polaridade": "homeostatico",
                  "notes": [{"label": "Uso", "text": "Nota de sentido"}]},
        "neologia": {"derived": [{"form": "Autoproéxis", "gloss": "Glosa do derivado",
                                  "polarity": "homeostatico", "hits": ["T1", "r1"]}]},
        "taxonomia": {"criterioGeral": "Critério taxonômico", "grupos": [{
            "titulo": "Grupo proexológico", "items": ["T1"], "subgrupos": [
                {"titulo": "Subgrupo temático", "descricao": "Descrição do subgrupo", "items": ["T1"]},
            ], "itemNotes": {"T1": {"epigrafe": "Epígrafe", "sintese": "Nota sintética"}},
        }], "singulares": [{"id": "T1", "rotulo": "Traço raro", "nota": "Aporte documentado"}]},
        "blocos": {"Proéxis": {"atributologia": {"itens": [{
            "titulo": "Atributo", "rotulo": "exige", "texto": "Aspecto transversal [T1].", "citacoes": ["T1"],
        }]}}},
        "lexical": {
            "sources": [{"indexId": "dac", "label": "Obra A", "items": [trecho], "shown": 1, "total": 1}],
            "alsoRead": [{"indexId": "lo", "label": "Obra B", "items": [trecho]}],
        },
        "semantic": {"items": [trecho]},
        "orchestration": {"tipo": "pergunta"},
        "llm": {"models": []},
    })
    (pasta / "result.json").write_text(json.dumps(snap), encoding="utf-8")
    client = TestClient(main.app)
    endpoint = f"/api/research/{JOB}/caderno"
    marcado = {"sentido@Proéxis", "taxonomia", "neo:derivados@Proéxis", "base", "citados"}
    opcionais = {"dimensoes@Proéxis", "lex:dac", "lexexp:lo", "semantica", "orquestracao", "relatorio"}
    resultado = client.get(endpoint).json()
    assert marcado <= set(resultado["sections"])
    assert opcionais <= {i["id"] for i in resultado["catalog"] if i.get("optional")}
    assert not opcionais.intersection(resultado["defaultSections"])

    secoes = [*resultado["sections"], "dimensoes@Proéxis"]
    assert client.put(endpoint, json={"sections": secoes}).json() == {"ok": True, "docxStale": False}
    texto = "\n".join(p.text for p in docx.Document(pasta / "Proéxis.docx").paragraphs)
    for parte in ("Sentido consolidado", "fenômeno", "homeostática", "Nota de sentido", "Critério taxonômico",
                  "Grupo proexológico", "Subgrupo temático", "Nota sintética", "Aportes Singulares",
                  "Aporte documentado", "Dimensões", "Aspecto transversal", "Autoproéxis", "Glosa do derivado"):
        assert parte in texto
    assert client.get(endpoint).json()["sections"] == secoes

    snap["caderno"] = {"sections": []}
    vazio = build_report(snap, pasta / "vazio.docx")
    assert "Taxonomia" not in "\n".join(p.text for p in docx.Document(vazio).paragraphs)

    snap["settings"]["researchMode"] = "corpus"
    assert {"lex:dac", "semantica"} <= set(initial_plan(snap, catalog(snap)))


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
