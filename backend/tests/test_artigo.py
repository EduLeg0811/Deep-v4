"""Testes unitários e de integração do Artigo Conscienciológico (`artigo.py`, `artigo_docx.py` e rotas HTTP)."""
from __future__ import annotations

import inspect
import io
import json
from pathlib import Path
from typing import Any

import docx
from docx.shared import Pt, RGBColor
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


def test_numeracao_enumeracao_e_sincronizacao_enunciado():
    assert [artigo.formatar_numero_item(i, 9) for i in (1, 9)] == ["1.", "9."]
    assert [artigo.formatar_numero_item(i, 10) for i in (1, 9, 10)] == ["01.", "09.", "10."]
    assert [artigo.formatar_numero_item(i, 12) for i in (1, 12)] == ["01.", "12."]

    s1 = artigo.sincronizar_enunciado_enumeracao(
        "**Efeitologia.** Sob a ótica da Proexologia, eis, em ordem funcional, 5 efeitos evolutivos",
        4,
        "Efeitologia",
    )
    assert s1 == "Sob a ótica da Proexologia, eis, em ordem funcional, 4 efeitos evolutivos:"

    s2 = artigo.sincronizar_enunciado_enumeracao(
        "Na autopesquisa conscienciométrica, destacam-se sete questões diagnósticas.",
        6,
        "Questionologia",
    )
    assert s2 == "Na autopesquisa conscienciométrica, destacam-se 6 questões diagnósticas:"


def test_compilar_insumos_le_taxonomia_em_portugues_blocos_dimensoes_neologia_e_foco():
    data = _sample_research()
    res = data["result"]
    res["sense"] = {
        "base": "Tarefa energética assistencial diária praticada pela conscin lúcida.",
        "natureza": "Paratecnologia",
        "polaridade": "Homeostática",
        "origins": [],
        "notes": [],
        "readers": [],
    }
    res["focus"] = {
        "intencao": "Compreender os requisitos diários da tenepes.",
        "recorte": "Requisitos operacionais",
        "perguntas": ["Como sustentar a regularidade?"],
        "respostas": [
            {
                "id": "p1",
                "pergunta": "Como sustentar a regularidade?",
                "estado": "respondida",
                "texto": "Mantendo horário diário fixo e isolamento no tenepessário [T2].",
            }
        ],
        "content": "",
        "note": "",
        "done": True,
    }
    res["blocos"] = {
        "Tenepes": {
            "criteriologia": {
                "bloco": "criteriologia",
                "nome": "Criteriologia",
                "itens": [
                    {
                        "titulo": "Horário fixo",
                        "texto": "Exige prática diária no mesmo horário.",
                        "tipo": "descricao",
                        "rotulo": "exige",
                        "citacoes": ["T2"],
                        "origem": "bloco",
                    },
                    {
                        "titulo": "Isolamento físico",
                        "texto": "Exige local reservado como tenepessário.",
                        "tipo": "descricao",
                        "rotulo": "exige",
                        "citacoes": ["T2"],
                        "origem": "bloco",
                    },
                ],
                "base": ["T2"],
                "fraca": False,
                "origens": [],
                "meta": {"portao": 3.6},
            },
            "autopesquisa": {
                "bloco": "autopesquisa",
                "nome": "Autopesquisa",
                "itens": [
                    {
                        "titulo": "Aferição da assiduidade",
                        "texto": "A conscin mantém a sessão diária sem falhas?",
                        "tipo": "orientacao",
                        "citacoes": ["T2"],
                        "origem": "bloco",
                    }
                ],
                "base": ["T2"],
                "fraca": False,
                "origens": [],
            },
            "bloco_fraco_reprovado": {
                "bloco": "parafatologia",
                "nome": "Parafatologia",
                "itens": [
                    {
                        "titulo": "Item reprovado no portão",
                        "texto": "Não deve entrar no mapa temático.",
                        "tipo": "descricao",
                        "citacoes": ["T3"],
                        "origem": "bloco",
                    }
                ],
                "base": ["T3"],
                "fraca": True,
                "origens": [],
                "meta": {"portao": 1.4},
            },
        }
    }
    res["taxonomia"] = {
        "term": "Tenepes",
        "totalItems": 4,
        "criterioGeral": "Estratificação funcional da prática tenepessista.",
        "grupos": [
            {
                "id": "g1",
                "titulo": "Disciplina Operacional do Tenepessário",
                "criterio": "Condições físicas e temporais.",
                "sintese": "Reúne o horário fixo e a consolidação do campo assistencial [T2].",
                "items": ["T2"],
                "subgrupos": [
                    {"titulo": "Ritmo Diário", "descricao": "Constância horária.", "items": ["T2"]}
                ],
            }
        ],
        "singulares": [
            {"id": "T4", "rotulo": "Pilar Proéxico", "nota": "Conexão direta entre tenepes e completismo [T4]."}
        ],
    }
    res["neologia"] = {
        "term": "Tenepes",
        "etymology": {"content": "Acrônimo de *tarefa energética pessoal* [T1].", "citations": ["T1"]},
        "locutions": {
            "groups": [
                {
                    "key": "pratica",
                    "label": "Prática",
                    "items": [
                        {"form": "campo energético assistencial", "docs": 4, "via": ["corpus"], "group": "pratica", "hits": ["T2"], "gloss": "Atmosfera do tenepessário"}
                    ],
                }
            ],
            "scanned": 4,
            "total": 1,
        },
    }

    pool = artigo._canon_pool(res)
    texto_mapa, selected_ids, _def_ids = artigo.compilar_insumos(data, pool, budget=60)
    assert "Disciplina Operacional do Tenepessário" in texto_mapa
    assert "Subgrupo «Ritmo Diário»" in texto_mapa
    assert "Aportes Singulares da Canônica" in texto_mapa
    assert "Pilar Proéxico" in texto_mapa
    assert "Exige (requisitos e atributos)" in texto_mapa
    assert "Aferição da assiduidade" in texto_mapa
    assert "Etimologia conscienciológica" in texto_mapa
    assert "campo energético assistencial" in texto_mapa
    assert "Como sustentar a regularidade?" in texto_mapa
    assert "Item reprovado no portão" not in texto_mapa
    assert set(selected_ids) == {"T1", "T2", "T3", "T4"}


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
        resp_schema = kw.get("response_schema")
        if resp_schema is artigo.PLAN_SCHEMA:
            assert "BINÔMIO / RELAÇÃO" in user
            return json.dumps({
                "especialidade": "Tenepessologia",
                "definologia_refs": ["T1", "T4"],
                "abertura": [{"rotulo": "Sinonimologia", "refs": ["T1"]}],
                "secoes": [
                    {
                        "subtitulo": "Fundamentos Energéticos e Sinergia Proéxica",
                        "paragrafos": [
                            {"epigrafe": "Regularidade", "tipo": "paragrafo", "foco": "Horário diário.", "blocos_fonte": [], "refs": ["T2"]},
                            {"epigrafe": "Pilares", "tipo": "enumeracao", "foco": "Pilares operacionais.", "blocos_fonte": [], "refs": ["T2", "T3", "T4"]},
                        ],
                        "incluir_quadro": True,
                        "quadro_foco": "Cotejo entre Tenepes e Proéxis.",
                        "quadro_refs": ["T1", "T4"],
                    }
                ],
            })
        if resp_schema is artigo.WRITE_SCHEMA:
            return json.dumps({
                "definologia": (
                    "O binômio *Tenepes–Proéxis* expressa a convergência entre a tarefa energética pessoal diária "
                    "e o completismo interassistencial da programação existencial [T1, T4]."
                ),
                "abertura": [
                    {"rotulo": "Sinonimologia", "texto": "1. *tarefa energética pessoal* [T1]."}
                ],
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
                                "enumeracao": [],
                            },
                            {
                                "epigrafe": "Pilares",
                                "texto": "Sob a ótica da Tenepessologia, destacam-se 4 pilares operacionais:",
                                "enumeracao": [
                                    {"titulo": "Assiduidade horária", "texto": "Manutenção diária no mesmo horário no tenepessário [T2]."},
                                    {"titulo": "Autodiscernimento", "texto": "Qualificação cosmoética da exteriorização energética às consciexes [T3]."},
                                    {"titulo": "Sustentação proéxica", "texto": "Atuação como pilar interassistencial do completismo existencial [T4]."},
                                    {"titulo": "Milagre instantâneo", "texto": "Eliminação do carma planetário em três dias [T2]."},
                                ],
                            },
                        ],
                        "tabela_titulo": "Cotejo Funcional: Tenepes × Proéxis",
                        "tabela_cabecalhos": ["Critério", "Tenepes", "Proéxis"],
                        "tabela_linhas": [
                            {"criterio": "Escopo operacional", "colunas": ["Tarefa energética pessoal diária [T1].", "Programação existencial sustentada [T4]."]},
                            {"criterio": "Convergência", "colunas": ["Campo energético assistencial [T2].", "Completismo interassistencial [T4]."]},
                        ],
                    }
                ],
            })
        if resp_schema is artigo.REPAIR_SCHEMA:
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
    assert "**Sinonimologia.**" in art["markdown"]
    # O item contradito da enumeração caiu e a contagem do enunciado sincronizou automaticamente de 4 para 3
    assert "destacam-se 3 pilares operacionais:" in art["markdown"]
    assert "1. **Assiduidade horária:**" in art["markdown"]
    assert "3. **Sustentação proéxica:**" in art["markdown"]
    assert "### Cotejo Funcional: Tenepes × Proéxis" in art["markdown"]
    assert art["stats"]["enumeracoes"] == 1
    assert art["stats"]["itensEnumerados"] == 3
    assert art["stats"]["tabelas"] == 1
    assert art["stats"]["frasesCortadas"] >= 2
    assert set(art["citacoes"]) == {"T1", "T2", "T3", "T4"}
    assert {c["id"] for c in body["citations"]} == {"T2", "T3", "T4"}

    # Valida o resultado salvo contra o contrato tipado completo
    saved = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
    assert contrato.conferir(saved["result"]) == []

    # Baixa o .docx e inspeciona estilos nativos, enumeração, abertura, quadro comparativo e citações bibliográficas
    docx_resp = client.get(f"/api/research/{data['id']}/artigo.docx")
    assert docx_resp.status_code == 200
    doc = docx.Document(io.BytesIO(docx_resp.content))
    style_names = {s.name for s in doc.styles}
    for required_style in (
        "Title",
        "Subtitle",
        "Heading 1",
        "Heading 2",
        "Artigo Definologia",
        "Artigo Abertura",
        "Artigo Enumeracao",
        "Artigo Epigrafe",
        "Artigo Citacao",
        "Artigo Bibliografia",
        "Artigo Bibliografia Trecho",
        "Footnote Reference",
    ):
        assert required_style in style_names
        assert doc.styles[required_style].font.name == "Calibri"

    assert doc.styles["Normal"].font.name == "Calibri"
    assert doc.styles["Normal"].font.size == Pt(11)
    assert doc.styles["Artigo Definologia"].font.size == Pt(11)
    assert doc.styles["Artigo Abertura"].font.size == Pt(11)
    assert doc.styles["Artigo Enumeracao"].font.size == Pt(11)
    assert doc.styles["Artigo Bibliografia Trecho"].font.size == Pt(9)
    for par_st in ("Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Artigo Definologia", "Artigo Abertura", "Artigo Enumeracao", "Artigo Bibliografia", "Artigo Bibliografia Trecho"):
        assert doc.styles[par_st].paragraph_format.line_spacing == 1.0
    assert doc.styles["Footnote Reference"].font.superscript is True

    assert doc.styles["Title"].font.color.rgb == RGBColor(0x1B, 0x3A, 0x6B)
    assert doc.styles["Subtitle"].font.color.rgb == RGBColor(0x7B, 0x1E, 0x26)
    assert doc.styles["Artigo Epigrafe"].font.color.rgb == RGBColor(0x1E, 0x4D, 0x3B)

    full_docx_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Definologia." in full_docx_text
    assert "Sinonimologia." in full_docx_text
    assert "Regularidade." in full_docx_text
    assert "1. Assiduidade horária:" in full_docx_text
    assert "(Manual da Tenepes, 05. Horário e Isolamento, Regularidade, p. 24)" in full_docx_text
    assert "[T2]" not in full_docx_text
    assert "Referências do Corpus" in full_docx_text
    # Com incluirTrechosRef=True (padrão), inclui o texto completo do trecho citado em Calibri 9 recuado
    trecho_pars = [p for p in doc.paragraphs if p.style.name == "Artigo Bibliografia Trecho"]
    assert len(trecho_pars) >= 4
    assert any("consolida o campo energético assistencial no tenepessário" in p.text for p in trecho_pars)
    assert len(doc.tables) == 1
    assert doc.tables[0].rows[0].cells[1].text == "Tenepes"
    assert artigo_docx.caminho_artigo_docx(job_dir).is_file()

    # Baixa o .docx no modo bibliográfico com incluirTrechos=false: omite os parágrafos de texto na lista
    docx_sem_txt = client.get(f"/api/research/{data['id']}/artigo.docx?estilo=bibliografico&incluirTrechos=false")
    assert docx_sem_txt.status_code == 200
    doc_sem_txt = docx.Document(io.BytesIO(docx_sem_txt.content))
    assert not [p for p in doc_sem_txt.paragraphs if p.style.name == "Artigo Bibliografia Trecho"]

    # Baixa o .docx no modo numerado: sobrescrito Footnote Reference sem colchetes + Bibliografia com autor, obra e texto
    docx_num_resp = client.get(f"/api/research/{data['id']}/artigo.docx?estilo=numerado")
    assert docx_num_resp.status_code == 200
    doc_num = docx.Document(io.BytesIO(docx_num_resp.content))
    full_num_text = "\n".join(p.text for p in doc_num.paragraphs)
    assert "[1, 2]" not in full_num_text
    assert "[3]" not in full_num_text
    fn_runs = [r for p in doc_num.paragraphs for r in p.runs if r.style and r.style.name == "Footnote Reference"]
    assert any(r.text == "1, 2" for r in fn_runs)
    assert any(r.text == "3" for r in fn_runs)
    assert "(Manual da Tenepes," not in full_num_text
    assert "Bibliografia" in full_num_text
    assert "1. VIEIRA, Waldo (Ed.). Enciclopédia da Conscienciologia" in full_num_text
    assert "3. VIEIRA, Waldo. Manual da Tenepes (1995), 05. Horário e Isolamento, Regularidade, p. 24." in full_num_text
    trecho_num_pars = [p for p in doc_num.paragraphs if p.style.name == "Artigo Bibliografia Trecho"]
    assert len(trecho_num_pars) >= 4
    assert any("pilar interassistencial de sustentação e completismo" in p.text for p in trecho_num_pars)

    # Modo numerado com incluirTrechos=false omite o texto completo na Bibliografia
    docx_num_sem_txt = client.get(f"/api/research/{data['id']}/artigo.docx?estilo=numerado&incluirTrechos=false")
    assert docx_num_sem_txt.status_code == 200
    doc_num_sem_txt = docx.Document(io.BytesIO(docx_num_sem_txt.content))
    assert not [p for p in doc_num_sem_txt.paragraphs if p.style.name == "Artigo Bibliografia Trecho"]

    # Verifica também o endpoint SSE /artigo/stream com múltiplos lotes (WRITE_SCHEMA + WRITE_BATCH_SCHEMA) e enumeração ≥10 itens
    saved_for_multi = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
    extra_items = [
        {
            "id": "T5",
            "source": "700 Experimentos da Conscienciologia",
            "indexId": "exp",
            "title": "TESTE DA ASSIDUIDADE",
            "page": "410",
            "number": "410",
            "text": "**Autopesquisa.** A conscin avalia diariamente a qualidade homeostática da sessão tenepessista.",
            "score": 8.4,
            "aspect": "contextos",
        },
        {
            "id": "T6",
            "source": "Léxico de Ortopensatas",
            "indexId": "lo-tab",
            "title": "Tenepessista",
            "page": "1820",
            "number": "21900",
            "text": "**Tenepessista.** A regularidade vitalícia sustenta a interassistência multidimensional.",
            "score": 8.7,
            "aspect": "relacoes",
        },
    ]
    saved_for_multi["result"]["parts"][0]["canon"]["items"].extend(extra_items)
    write_json_atomic(job_dir / "result.json", saved_for_multi)

    def fake_llm_multilote(system: str, user: str, **kw: Any) -> str:
        real_llm_sig.bind(system, user, **kw)
        resp_schema = kw.get("response_schema")
        if resp_schema is artigo.PLAN_SCHEMA:
            return json.dumps({
                "especialidade": "Tenepessologia",
                "definologia_refs": ["T1"],
                "abertura": [],
                "secoes": [
                    {
                        "subtitulo": "Natureza Energética",
                        "paragrafos": [{"epigrafe": "Natureza", "tipo": "paragrafo", "foco": "f1", "blocos_fonte": [], "refs": ["T1"]}],
                        "incluir_quadro": False,
                        "quadro_foco": "",
                        "quadro_refs": [],
                    },
                    {
                        "subtitulo": "Disciplina do Tenepessário",
                        "paragrafos": [{"epigrafe": "Horário", "tipo": "paragrafo", "foco": "f2", "blocos_fonte": [], "refs": ["T2"]}],
                        "incluir_quadro": False,
                        "quadro_foco": "",
                        "quadro_refs": [],
                    },
                    {
                        "subtitulo": "Questionologia e Decálogo Operacional",
                        "paragrafos": [{"epigrafe": "Questionologia", "tipo": "enumeracao", "foco": "10 itens", "blocos_fonte": [], "refs": ["T2", "T3", "T4"]}],
                        "incluir_quadro": False,
                        "quadro_foco": "",
                        "quadro_refs": [],
                    },
                ],
            })
        if resp_schema is artigo.WRITE_SCHEMA:
            return json.dumps({
                "definologia": "A *tenepes* é a tarefa energética pessoal diária [T1].",
                "abertura": [],
                "secoes": [
                    {
                        "subtitulo": "Natureza Energética",
                        "paragrafos": [{"epigrafe": "Natureza", "texto": "Constitui assistência multidimensional diária [T1].", "enumeracao": []}],
                        "tabela_titulo": "",
                        "tabela_cabecalhos": [],
                        "tabela_linhas": [],
                    },
                    {
                        "subtitulo": "Disciplina do Tenepessário",
                        "paragrafos": [{"epigrafe": "Horário", "texto": "Consolida o campo energético no mesmo horário [T2].", "enumeracao": []}],
                        "tabela_titulo": "",
                        "tabela_cabecalhos": [],
                        "tabela_linhas": [],
                    },
                ],
            })
        if resp_schema is artigo.WRITE_BATCH_SCHEMA:
            assert "MEMÓRIA EDITORIAL ACUMULADA" in user
            return json.dumps({
                "secoes": [
                    {
                        "subtitulo": "Questionologia e Decálogo Operacional",
                        "paragrafos": [
                            {
                                "epigrafe": "Questionologia",
                                "texto": "Na autopesquisa tenepessista, destacam-se 10 indicadores diagnósticos:",
                                "enumeracao": [
                                    {"titulo": f"Indicador {i}", "texto": "A prática mantém constância diária e discernimento [T2, T3]."}
                                    for i in range(1, 11)
                                ],
                            }
                        ],
                        "tabela_titulo": "",
                        "tabela_cabecalhos": [],
                        "tabela_linhas": [],
                    }
                ]
            })
        raise AssertionError("schema inesperado no multilote")

    monkeypatch.setattr(ms, "llm", fake_llm_multilote)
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
    done_ev = next(e for e in events if e.get("type") == "done")
    art_multi = done_ev["artigo"]
    assert art_multi["stats"]["lotesRedacao"] == 2
    assert art_multi["stats"]["itensEnumerados"] == 10
    # A partir de 10 itens, numera com dois dígitos (01. a 10.)
    assert "01. **Indicador 1:**" in art_multi["markdown"]
    assert "10. **Indicador 10:**" in art_multi["markdown"]
