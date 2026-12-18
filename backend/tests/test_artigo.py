"""Testes unitários e de integração do Artigo Conscienciológico (`artigo.py`, `artigo_docx.py` e rotas HTTP)."""
from __future__ import annotations

import inspect
import io
import json
from pathlib import Path
from typing import Any

import docx
from docx.shared import RGBColor
from fastapi.testclient import TestClient

from app import artigo, artigo_docx, config, contrato, main, mainserver as ms, pipeline, routes_research, schema
from app.storage import write_json_atomic


def _sample_research(binomio: bool = False) -> dict[str, Any]:
    canon_items = [
        {
            "id": "T1",
            "source": "Enciclopédia da Conscienciologia",
            "indexId": "ecwv",
            "title": "TENEPES",
            "page": "",
            "number": "1042",
            "text": "**Definologia.** A *tenepes* é a tarefa energética pessoal, diária, multidimensional e interassistencial realizada pela conscin lúcida.",
            "score": 9.8,
            "aspect": "definicao",
            "pinned": True,
        },
        {
            "id": "T2",
            "source": "Manual da Tenepes",
            "indexId": "tnp",
            "title": "05. HORÁRIO E ISOLAMENTO",
            "page": "24",
            "number": "188",
            "text": "**Regularidade.** A prática diária no mesmo horário consolida o campo energético assistencial no tenepessário.",
            "score": 8.9,
            "aspect": "contextos",
        },
        {
            "id": "T3",
            "source": "Homo sapiens reurbanisatus",
            "indexId": "hsr",
            "title": "467. RACIOCÍNIO · Subseção Mentalsomática",
            "page": "1105",
            "number": "28439",
            "text": "**Discernimento.** O autodiscernimento cosmoético qualifica a exteriorização de energias em favor das consciexes assistidas.",
            "score": 8.5,
            "aspect": "atributos",
        },
        {
            "id": "T4",
            "source": "Manual da Proéxis",
            "indexId": "prox",
            "title": "05. LEIS RACIONAIS DA PROÉXIS",
            "page": "21",
            "number": "122",
            "text": "**Convergência.** A tenepes funciona como pilar interassistencial de sustentação e completismo da programação existencial.",
            "score": 9.2,
            "aspect": "relacoes",
        },
    ]
    canon_stats = {"candidates": 4, "rated": 4, "belowMin": 0, "duplicates": 0, "canon": 4, "pinned": 1}
    res: dict[str, Any] = {
        "schema": schema.VERSAO,
        "modules": {},
        "definologia": {
            "fonte": "Enciclopédia da Conscienciologia",
            "verbete": "Tenepes",
            "especialidade": "Tenepessologia",
            "tema": "Homeostático",
            "autor": "Waldo Vieira",
            "numero": "1042",
            "data": "2006",
            "link": "",
            "text": canon_items[0]["text"],
        },
        "canon": {"term": "Tenepes", "items": canon_items, "stats": canon_stats, "max": 400, "numbered": True},
        "citations": [{k: canon_items[0][k] for k in ("id", "source", "indexId", "title", "page", "number", "text")}],
        "verbetes": [
            {
                "id": "v1",
                "title": "Tenepes",
                "definition": canon_items[0]["text"],
                "area": "Tenepessologia",
                "theme": "Homeostático",
                "author": "Waldo Vieira",
                "date": "2006",
                "number": "1042",
                "link": "",
                "exemplologia": "",
                "emphatic": "",
                "questionologia": "",
                "fatologia": "",
                "parafatologia": "",
                "argumentologia": "",
                "score": 0.98,
                "by": ["lexical"],
            }
        ],
    }
    if binomio:
        res["multi"] = {"parts": ["Tenepes", "Proéxis"], "mode": "relation"}
        res["parts"] = [
            {
                "term": "Tenepes",
                "modules": {},
                "canon": {"term": "Tenepes", "items": canon_items[:2], "stats": canon_stats, "max": 400, "numbered": True},
            },
            {
                "term": "Proéxis",
                "modules": {},
                "canon": {"term": "Proéxis", "items": canon_items[2:], "stats": canon_stats, "max": 400, "numbered": True},
            },
        ]
    return {
        "id": "20261217-190000-a1b2c3",
        "term": "Tenepes e Proéxis" if binomio else "Tenepes",
        "query": "tenepes",
        "status": "done",
        "revision": 1,
        "createdAt": "2026-12-17T19:00:00",
        "finishedAt": "2026-12-17T19:01:00",
        "settings": {**config.DEFAULTS, "researchMode": "deep"},
        "steps": [],
        "result": res,
    }


def test_formatacao_bibliografica_livro_capitulo_secao_pagina():
    b1 = artigo.formatar_citacao_bibliografica({
        "id": "T2",
        "source": "Manual da Tenepes",
        "indexId": "tnp",
        "title": "05. HORÁRIO E ISOLAMENTO",
        "page": "24",
        "text": "**Regularidade.** A prática diária no mesmo horário consolida o campo energético.",
    })
    assert b1["obra"] == "Manual da Tenepes"
    assert b1["capitulo"] == "05. Horário e Isolamento"
    assert b1["secao"] == "Regularidade"
    assert b1["pagina"] == "p. 24"
    assert b1["rotulo"] == "Manual da Tenepes, 05. Horário e Isolamento, Regularidade, p. 24"

    b2 = artigo.formatar_citacao_bibliografica({
        "id": "T3",
        "source": "Homo sapiens reurbanisatus",
        "indexId": "hsr",
        "title": "467. RACIOCÍNIO · Subseção Mentalsomática",
        "page": "1105",
        "text": "Texto sem epígrafe inicial.",
    })
    assert b2["capitulo"] == "467. Raciocínio"
    assert b2["secao"] == "Subseção Mentalsomática"
    assert b2["pagina"] == "p. 1105"

    # Evita duplicar seção quando a entrada em negrito repete o próprio título (caso do Léxico de Ortopensatas)
    b3 = artigo.formatar_citacao_bibliografica({
        "id": "T9",
        "source": "Léxico de Ortopensatas",
        "indexId": "lo-tab",
        "title": "Praticidade",
        "page": "1597",
        "text": "**Praticidade.** O início do estágio da praticidade da consciência.",
    })
    assert b3["rotulo"] == "Léxico de Ortopensatas, Praticidade, p. 1597"


def test_validar_plano_barra_especialidade_inventada_e_epigrafes_repetidas_ou_escolares():
    data = _sample_research()
    pool = {it["id"]: it for it in data["result"]["canon"]["items"]}
    candidatas = artigo.especialidades_disponiveis(data["result"])
    assert candidatas[0] == "Tenepessologia"

    plano_sujo = {
        "especialidade": "NeolucidologiaInventada",
        "definologia_refs": ["T1", "T999"],
        "secoes": [
            {"subtitulo": "Introdução", "paragrafos": [{"epigrafe": "Introdução", "foco": "x", "refs": ["T1"]}]},
            {
                "subtitulo": "1. Dinâmica Energética e Regularidade",
                "paragrafos": [
                    {"epigrafe": "**Definologia.**", "foco": "f1", "refs": ["T2"]},
                    {"epigrafe": "Regularidade.", "foco": "f2", "refs": ["T2", "T3"]},
                    {"epigrafe": "Regularidade", "foco": "f3", "refs": ["T4"]},
                ],
            },
        ],
    }
    limpo = artigo.validar_plano(
        plano_sujo,
        pool=pool,
        selected_ids=list(pool),
        def_ids=["T1"],
        candidatas=candidatas,
        especialidade_fixa="",
        n_secoes=4,
        pars_max=3,
    )
    assert limpo["especialidade"] == "Tenepessologia"
    assert limpo["definologia_refs"] == ["T1"]
    assert len(limpo["secoes"]) == 1
    assert limpo["secoes"][0]["subtitulo"] == "Dinâmica Energética e Regularidade"
    epigrafes = [p["epigrafe"].lower() for p in limpo["secoes"][0]["paragrafos"]]
    assert len(epigrafes) == len(set(epigrafes))
    assert "definologia" not in epigrafes and "introdução" not in epigrafes


def test_gerar_artigo_prosa_fluida_conferida_contrato_e_docx(tmp_path: Path, monkeypatch):
    data = _sample_research(binomio=True)

    real_llm_sig = inspect.signature(ms.llm)

    def fake_llm(system: str, user: str, **kw: Any) -> str:
        real_llm_sig.bind(system, user, **kw)
        schema = kw.get("response_schema")
        if schema is artigo.PLAN_SCHEMA:
            assert "BINÔMIO / RELAÇÃO" in user
            return json.dumps({
                "especialidade": "Tenepessologia",
                "definologia_refs": ["T1", "T4"],
                "secoes": [
                    {
                        "subtitulo": "Fundamentos Energéticos e Sinergia Proéxica",
                        "paragrafos": [
                            {"epigrafe": "Regularidade", "foco": "Horário diário.", "refs": ["T2"]},
                            {"epigrafe": "Completismo", "foco": "Sustentação da proéxis.", "refs": ["T3", "T4"]},
                        ],
                    }
                ],
            })
        if schema is artigo.WRITE_SCHEMA:
            return json.dumps({
                "definologia": (
                    "O binômio *Tenepes–Proéxis* expressa a convergência entre a tarefa energética pessoal diária "
                    "e o completismo interassistencial da programação existencial [T1, T4]."
                ),
                "secoes": [
                    {
                        "subtitulo": "Fundamentos Energéticos e Sinergia Proéxica",
                        "paragrafos": [
                            {
                                "epigrafe": "Regularidade",
                                "texto": (
                                    "A prática diária no mesmo horário consolida o campo energético assistencial no tenepessário [T2]. "
                                    "Essa constância favorece a estabilidade operacional da rotina interassistencial. "
                                    "A tenepes elimina instantaneamente todo o carma planetário em três dias [T2]."
                                ),
                            },
                            {
                                "epigrafe": "Completismo",
                                "texto": (
                                    "O autodiscernimento cosmoético qualifica a exteriorização de energias às consciexes [T3]. "
                                    "Nesse fluxo, a tenepes atua como pilar de sustentação da programação existencial [T4]."
                                ),
                            },
                        ],
                    }
                ],
            })
        if schema is artigo.REPAIR_SCHEMA:
            return json.dumps({
                "itens": [
                    {
                        "idx": 1,
                        "texto": (
                            "A prática diária no mesmo horário consolida o campo energético assistencial no tenepessário, "
                            "favorecendo a estabilidade da rotina interassistencial [T2]."
                        ),
                    }
                ]
            })
        raise AssertionError("schema inesperado")

    def fake_decide(_rules: str, questions: list[dict[str, Any]], **_kw: Any) -> list[dict[str, Any]]:
        out = []
        for q in questions:
            instr = q.get("instructions") or ""
            if "carma planetário em três dias" in instr:
                probs = [{"value": "contradicao", "probability": 0.92}, {"value": "integral", "probability": 0.02}]
            else:
                probs = [{"value": "integral", "probability": 0.88}, {"value": "contradicao", "probability": 0.02}]
            out.append({"name": q["name"], "probabilities": probs})
        return out

    monkeypatch.setattr(ms, "llm", fake_llm)
    monkeypatch.setattr(ms, "decide", fake_decide)
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)

    job_dir = tmp_path / data["id"]
    job_dir.mkdir(parents=True)
    write_json_atomic(job_dir / "result.json", data)

    client = TestClient(main.app)
    resp = client.post(
        f"/api/research/{data['id']}/artigo",
        json={
            "model": config.MODELS[-1],
            "effort": "high",
            "extensao": "conciso",
            "enfoque": "assistencial",
            "especialidade": "",
            "direcionamento": "Enfatizar a sinergia entre tenepes e proéxis.",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    art = body["artigo"]
    assert art["binomio"] is True
    assert art["especialidade"] == "Tenepessologia"
    assert art["params"]["model"] == config.MODELS[-1]
    assert art["params"]["effort"] == "high"
    assert "carma planetário" not in art["markdown"]
    assert art["stats"]["frasesCortadas"] >= 1
    assert set(art["citacoes"]) == {"T1", "T2", "T3", "T4"}
    # Novas citações da canônica entram no banco da pesquisa para abrir no painel lateral
    assert {c["id"] for c in body["citations"]} == {"T2", "T3", "T4"}

    # Valida o resultado salvo contra o contrato tipado completo
    saved = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
    assert contrato.conferir(saved["result"]) == []

    # Baixa o .docx e inspeciona estilos nativos, paleta de cores e citações bibliográficas
    docx_resp = client.get(f"/api/research/{data['id']}/artigo.docx")
    assert docx_resp.status_code == 200
    doc = docx.Document(io.BytesIO(docx_resp.content))
    style_names = {s.name for s in doc.styles}
    for required_style in ("Title", "Subtitle", "Heading 1", "Heading 2", "Artigo Definologia", "Artigo Epigrafe", "Artigo Citacao", "Artigo Bibliografia"):
        assert required_style in style_names

    assert doc.styles["Title"].font.color.rgb == RGBColor(0x1B, 0x3A, 0x6B)
    assert doc.styles["Subtitle"].font.color.rgb == RGBColor(0x7B, 0x1E, 0x26)
    assert doc.styles["Artigo Epigrafe"].font.color.rgb == RGBColor(0x1E, 0x4D, 0x3B)

    full_docx_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Definologia." in full_docx_text
    assert "Regularidade." in full_docx_text
    assert "(Manual da Tenepes, 05. Horário e Isolamento, Regularidade, p. 24)" in full_docx_text
    assert "[T2]" not in full_docx_text
    assert "Referências do Corpus" in full_docx_text
    assert artigo_docx.caminho_artigo_docx(job_dir).is_file()

    # Baixa o .docx no modo numerado: [1], [2] no texto + Bibliografia numerada ao final
    docx_num_resp = client.get(f"/api/research/{data['id']}/artigo.docx?estilo=numerado")
    assert docx_num_resp.status_code == 200
    doc_num = docx.Document(io.BytesIO(docx_num_resp.content))
    full_num_text = "\n".join(p.text for p in doc_num.paragraphs)
    assert "[1, 2]" in full_num_text
    assert "[3]" in full_num_text
    assert "(Manual da Tenepes," not in full_num_text
    assert "Bibliografia" in full_num_text
    assert "1. Enciclopédia da Conscienciologia" in full_num_text
    assert "3. Manual da Tenepes, 05. Horário e Isolamento, Regularidade, p. 24." in full_num_text

    # Verifica também o endpoint SSE /artigo/stream com extensão "completo" e citacaoWord="numerado"
    stream_resp = client.post(
        f"/api/research/{data['id']}/artigo/stream",
        json={
            "model": config.MODELS[-1],
            "effort": "medium",
            "extensao": "completo",
            "enfoque": "teatico",
            "especialidade": "",
            "direcionamento": "",
            "citacaoWord": "numerado",
        },
    )
    assert stream_resp.status_code == 200
    events = [
        json.loads(line[5:].strip())
        for line in stream_resp.text.splitlines()
        if line.startswith("data:")
    ]
    stage_names = [e["stage"] for e in events if e.get("type") == "stage"]
    for expected_stage in ("insumos", "plano", "redacao", "conferencia", "reparo", "bibliografia", "docx"):
        assert expected_stage in stage_names
    plano_done = next(e for e in events if e.get("type") == "stage" and e.get("stage") == "plano" and e.get("status") == "done")
    assert plano_done["details"]["especialidade"] == "Tenepessologia"
    assert any(e.get("type") == "done" and e.get("artigo", {}).get("titulo") for e in events)
