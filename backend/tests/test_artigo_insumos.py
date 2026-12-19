"""O download preserva a numeração da pesquisa, inclusive quando há várias bases."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import main, pipeline
from app.citations import ids_in

JOB = "20261218-120000-abcdef"


@pytest.mark.parametrize("varios", [False, True], ids=["conceito", "relacao"])
def test_insumos_encontram_as_fontes_no_catalogo(tmp_path, monkeypatch, varios):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    t1 = {"id": "T1", "source": "Obra A", "title": "Capítulo A", "page": "12", "text": "Primeiro parágrafo."}
    t2 = {"id": "T2", "source": "Obra B", "text": "Segunda fonte.\nCom a última linha."}
    t3 = {"id": "T3", "source": "Obra C", "text": "Fonte consultada na relação."}
    t4 = {"id": "T4", "source": "Obra D", "text": "Fonte adicional do inventário."}
    longo = "Uma análise integral. " * 40 + "Fim da análise."
    res = {
        "schema": 4,
        "canon": {"items": [t1, t2], "rated": [{"text": "Trecho rejeitado"}]},
        "citations": [{**t1, "text": "Texto abreviado."}, t4],
        "sense": {"base": "Sentido delimitado [T1]."},
        "neologia": {"derived": [{"form": "Autoproéxis", "gloss": "Glosa", "hits": ["T2", "T99", "r3", "T4"]}]},
        "taxonomia": {"grupos": [{"titulo": "Grupo de estudo", "items": ["T1", "T2"]}]},
        "blocos": {"Proéxis": {
            "atributologia": {"itens": [{"titulo": "Atributo", "rotulo": "exige",
                                       "texto": longo + " [T1, 99].", "citacoes": ["T1"]}]},
            "relacoes": {"meta": {"portao": 1.5}, "itens": [
                {"titulo": "Bloco fraco", "texto": "Não entra [T1].", "citacoes": ["T1"]},
            ]},
        }},
        "inventarios": {"Proéxis": {"itens": [
            {"nome": "Técnica de estudo", "vinculo": "Vínculo", "evidencias": [{"citation": "T4"}]},
        ]}},
    }
    if varios:
        res["multi"] = {"mode": "each", "parts": ["Proéxis", "Tenepes"]}
        res["parts"] = [
            {"term": "Proéxis", "canon": {"items": [t1]}, "sense": res.pop("sense"),
             "neologia": res.pop("neologia")},
            {"term": "Tenepes", "canon": {"items": [t2]}},
        ]
        res.pop("canon")
        res["relation"] = {"canon": {"items": [t1, t3]}, "tabelas": [{
            "titulo": "Quadro", "linhas": [{"criterio": "Uso", "celulas": ["Uso A [T1].", "Uso B [T3]."]}],
        }]}
    pasta = tmp_path / JOB
    pasta.mkdir()
    arquivo = pasta / "result.json"
    original = json.dumps({"id": JOB, "term": "Proéxis", "status": "done", "settings": {}, "result": res})
    arquivo.write_text(original, encoding="utf-8")

    response = TestClient(main.app).get(f"/api/research/{JOB}/artigo/insumos.md")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/markdown; charset=utf-8"
    assert response.headers["content-disposition"].endswith(".md")
    assert arquivo.read_text(encoding="utf-8") == original
    texto = response.text
    analises, catalogo = texto.split("## Catálogo da Base canônica", 1)
    ids = re.findall(r"^### \[(T\d+)\]$", catalogo, re.M)
    assert ids == (["T1", "T2", "T3", "T4"] if varios else ["T1", "T2", "T4"])
    assert ids_in(analises) == set(ids)
    assert "T99" not in texto and "r3" not in texto
    assert "Glosa [T2]" in analises and "Vínculo [T4]" in analises
    assert "Bloco fraco" not in texto and "Trecho rejeitado" not in texto
    assert longo in analises and "### Exige" in analises
    assert "### [T1]\n\nObra A · Capítulo A · p. 12\n\n> Primeiro parágrafo." in catalogo
    assert "> Segunda fonte.\n> Com a última linha." in catalogo
    assert "## Outros trechos citados na pesquisa\n\n### [T4]" in catalogo


def test_insumos_sem_pesquisa_ou_sem_base(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    client = TestClient(main.app)
    url = f"/api/research/{JOB}/artigo/insumos.md"
    assert client.get(url).status_code == 404
    pasta = tmp_path / JOB
    pasta.mkdir()
    (pasta / "result.json").write_text(json.dumps({"status": "done", "result": {"schema": 4}}), encoding="utf-8")
    assert client.get(url).status_code == 422
