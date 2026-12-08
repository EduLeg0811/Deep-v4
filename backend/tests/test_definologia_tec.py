"""Testes de regressão da Etapa 3: Definologia (enquadramento/complementares) e Inventário TEC (tec/2)."""
from __future__ import annotations

import json
from pathlib import Path

from docx import Document

from app import arranjos, conferencia, receitas, inventario, mainserver as ms, report_docx


def test_definologia_percepcao_cosmoetica_move_ou_complementar_e_apoio_indisponivel(tmp_path: Path, monkeypatch):
    texts = {
        "T1": "Consciência é o ser, o princípio inteligente que se manifesta nos veículos.",
        "T2": "A percepção cosmoética demonstra a aplicação do senso cosmoético pela consciência.",
        "T3": "A consciência apresenta atributo de autolucidez em evolução.",
    }
    store = {
        "definologia": {
            "bloco": "definologia",
            "nome": "Definologia",
            "sintese": "A consciência é o ser que se manifesta nos veículos [T1].",
            "itens": [
                {"titulo": "O ser", "texto": "é o princípio inteligente que se manifesta nos veículos [T1]",
                 "tipo": "definicao", "citacoes": ["T1"], "origem": "novo"},
                {"titulo": "Percepção Cosmoética", "texto": "demonstra a aplicação do senso cosmoético [T2]",
                 "tipo": "descricao", "citacoes": ["T2"], "origem": "novo"},
                {"titulo": "Autolucidez", "texto": "apresenta atributo de autolucidez [T3]",
                 "tipo": "descricao", "citacoes": ["T3"], "origem": "novo"},
            ],
            "base": ["T1", "T2", "T3"],
            "fraca": False,
            "origens": ["novo"],
            "meta": {},
        },
        "atributologia": {
            "bloco": "atributologia",
            "nome": "Atributologia",
            "itens": [],
            "base": ["T2"],
            "fraca": False,
            "origens": ["novo"],
            "meta": {},
        },
    }

    def decide(_inp, qs):
        out = []
        for q in qs:
            name = q["name"]
            inst = q["instructions"]
            if q["type"] == "choice" and name.startswith("f"):
                # Percepção Cosmoética -> atributologia (high prob); Autolucidez -> atributologia (unavailable support)
                if "Percepção Cosmoética" in inst:
                    out.append({"name": name, "probabilities": [
                        {"value": "atributologia", "probability": 0.9},
                        {"value": "definologia", "probability": 0.05},
                    ]})
                elif "Autolucidez" in inst:
                    out.append({"name": name, "probabilities": [
                        {"value": "atributologia", "probability": 0.8},
                        {"value": "definologia", "probability": 0.1},
                    ]})
                else:
                    out.append({"name": name, "probabilities": [
                        {"value": "definologia", "probability": 0.95},
                        {"value": "atributologia", "probability": 0.02},
                    ]})
            elif q["type"] == "predicate" and name.startswith("m"):
                # Confirm move for Percepção Cosmoética to Atributologia
                out.append({"name": name, "type": "predicate", "probability": 0.92})
            elif q["type"] == "score":
                out.append({"name": name, "score": 4.0})
            else:
                # Sustentação: T1 e T2 integral; T3 indisponível
                if "autolucidez" in inst.lower():
                    out.append({"name": name, "type": "unavailable"})
                else:
                    out.append({"name": name, "probabilities": [{"value": "integral", "probability": 1.0}]})
        return out

    monkeypatch.setattr(ms, "decide", decide)
    monkeypatch.setattr(ms, "embed", lambda xs: [[1.0, 0.0] if i == 0 else [0.0, 1.0] for i, _ in enumerate(xs)])

    reg = conferencia.conferir(
        "Consciência", "o ser", store, texts, {"blocosConferencia": True},
        refazer=False, canon_ids={"T1", "T2", "T3"},
    )
    assert reg["movidos"] == 1
    # Percepção Cosmoética saiu da Definologia e foi para Atributologia com T2
    assert [it["titulo"] for it in store["atributologia"]["itens"]] == ["Percepção Cosmoética"]
    assert store["atributologia"]["itens"][0]["citacoes"] == ["T2"]
    # Autolucidez (apoio indisponível) permanece na Definologia sob enquadramento complementar
    def_items = {it["titulo"]: it for it in store["definologia"]["itens"]}
    assert "Percepção Cosmoética" not in def_items
    assert def_items["O ser"].get("enquadramento") is None
    assert def_items["Autolucidez"]["sustentacao"] == "indisponivel"
    assert def_items["Autolucidez"]["enquadramento"] == "complementar"

    # Markdown / Word preserva subtítulo Aspectos complementares e estado de apoio indisponível
    md = arranjos.markdown(receitas.POR_CARD["sintese"], store)
    assert "#### Aspectos complementares" in md
    assert "Autolucidez" in md and "apoio indisponível" in md
    assert "O ser" in md

    # Caso sem destino disponível: Percepção Cosmoética fica em Aspectos complementares sem perder T2
    store_no_dest = {
        "definologia": {
            "bloco": "definologia",
            "nome": "Definologia",
            "itens": [
                {"titulo": "Percepção Cosmoética", "texto": "demonstra o senso cosmoético [T2]",
                 "tipo": "descricao", "citacoes": ["T2"], "origem": "novo",
                 "fronteira": "atributologia", "sustentacao": "conferida"},
            ],
            "base": ["T2"], "fraca": False, "origens": ["novo"], "meta": {},
        }
    }
    assert conferencia.enquadrar_definologia(store_no_dest) == 1
    md2 = arranjos.markdown(receitas.POR_CARD["sintese"], store_no_dest)
    assert "#### Aspectos complementares" in md2 and "[T2]" in md2

    # Ausência legítima de definição: bloco vazio não quebra markdown nem Word
    store_empty = {"definologia": {"bloco": "definologia", "nome": "Definologia", "itens": [], "base": [], "fraca": False, "origens": ["novo"], "meta": {}}}
    assert arranjos.markdown(receitas.POR_CARD["sintese"], store_empty) == ""


def test_inventario_tec_v2_verificacao_por_ocorrencia_estados_e_word(tmp_path: Path, monkeypatch):
    t1 = "A Técnica da Vigília é o método de manter atenção contínua e consiste em observar o foco."
    t2 = "A Técnica do Estado Vibracional aparece associada à calma, mas sem causalidade explícita."
    data = {
        "id": "composta-tec",
        "term": "Consciência e Energia",
        "query": "Consciência e Energia",
        "settings": {
            "sources": ["obra"],
            "concepts": [
                {"termo": "Consciência", "acepcao": "a lucidez"},
                {"termo": "Energia", "acepcao": "energia consciencial"},
            ],
        },
        "result": {
            "multi": {"parts": ["Consciência", "Energia"], "mode": "each"},
            "parts": [
                {"term": "Consciência", "lexical": {"sources": [{"indexId": "obra", "label": "Obra", "items": [
                    {"row": 10, "text": t1},
                    {"row": 11, "text": t2},
                ]}]}},
                {"term": "Energia", "lexical": {"sources": [{"indexId": "obra", "label": "Obra", "items": []}]}},
            ],
            "provenance": {"corpusRevision": "rev-tec-2", "sources": [{"indexId": "obra"}]},
        },
    }

    def llm(_system, _user, **_kw):
        return json.dumps({"leituras": [
            {"id": "P1", "itens": [{
                "nome": "Técnica da Vigília", "vinculo": "mantém atenção contínua",
                "procedimento": "observar o foco", "excerto": t1,
                "tec": [
                    {"funcao": "definição", "excerto": t1, "incerto": False},
                    {"funcao": "processo", "excerto": t1, "incerto": True},
                ],
            }]},
            {"id": "P2", "itens": [{
                "nome": "Técnica do Estado Vibracional", "vinculo": "aparece associada à calma",
                "procedimento": "", "excerto": t2,
                "tec": [
                    {"funcao": "causalidade", "excerto": t2, "incerto": False},  # deve ser rejeitada
                    {"funcao": "relação", "excerto": t2, "incerto": False},       # verificação indisponível
                ],
            }]},
        ]})

    def decide(_rules, questions):
        out = []
        for q in questions:
            inst = q["instructions"]
            if "função TEC: causalidade" in inst:
                out.append({"name": q["name"], "probabilities": [{"value": "sem_evidencia", "probability": 1.0}]})
            elif "função TEC: relação" in inst:
                out.append({"name": q["name"], "type": "unavailable"})
            else:
                out.append({"name": q["name"], "probabilities": [{"value": "integral", "probability": 1.0}]})
        return out

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", decide)

    inv, _ = inventario.advance(data, "Consciência", tec=True)
    assert inv["tecVersion"] == "tec/2"
    assert len(inv["itens"]) == 2
    by_name = {it["nome"]: it["evidencias"][0]["tec"] for it in inv["itens"]}
    # Multirrótulo: definição conferida + processo incerto
    assert [(x["funcao"], x["estado"]) for x in by_name["Técnica da Vigília"]] == [
        ("definição", "conferida"),
        ("processo", "incerta"),
    ]
    # Associação sem causalidade: causalidade rejeitada vai para auditoria; relação indisponível preservada
    assert [(x["funcao"], x["estado"]) for x in by_name["Técnica do Estado Vibracional"]] == [
        ("relação", "indisponivel"),
    ]
    assert inv["attempts"][-1]["tecRejeitadas"][0]["funcao"] == "causalidade"

    # Word espelha exatamente os mesmos estados e excertos
    out_docx = tmp_path / "tec_v2.docx"
    report_docx.build_report(data, out_docx, plan=["inventario:tecnicas@Consciência"])
    text = "\n".join(p.text for p in Document(out_docx).paragraphs)
    assert f"definição · {t1}" in text
    assert f"processo (incerta) · {t1}" in text
    assert f"relação (verificação indisponível) · {t2}" in text
    assert "causalidade ·" not in text and "causalidade (" not in text
