"""Testes unitários do motor de Taxonomia emergente (backend/app/taxonomia.py)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import mainserver as ms
from app import taxonomia as tax


def _make_items(n: int) -> list[dict]:
    return [
        {
            "id": f"T{i}",
            "source": "EC",
            "title": f"Verbete {i}",
            "page": str(10 + i),
            "text": f"Trecho técnico {i} sobre o conceito em análise na Base Canônica.",
        }
        for i in range(1, n + 1)
    ]


def test_taxonomia_base_pequena_retorna_nota_sem_chamar_ia(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ms, "llm", lambda *a, **k: chamadas.append("llm"))
    monkeypatch.setattr(ms, "decide", lambda *a, **k: chamadas.append("decide"))

    out = tax.build("Proéxis", _make_items(3))
    assert out["grupos"] == []
    assert out["singulares"] == []
    assert "insuficiente" in out["note"].lower()
    assert chamadas == []


def test_taxonomia_tres_etapas_dissolucao_subgrupos_e_singulares(monkeypatch):
    items = _make_items(10)

    def fake_llm(system, user, *, response_schema=None, **kwargs):
        if response_schema is tax.DISCOVER_SCHEMA:
            return json.dumps({
                "criterio_geral": "Organização por fases e desvios do fenômeno.",
                "categorias": [
                    {"id": "mecanismos", "titulo": "Mecanismos de Atuação", "criterio": "Como opera energeticamente."},
                    {"id": "efeitos", "titulo": "Efeitos Evolutivos", "criterio": "Resultados observáveis."},
                    {"id": "isolada", "titulo": "Categoria Isolada", "criterio": "Apenas um trecho cai aqui."},
                    {"id": "outros", "titulo": "Outros", "criterio": "Deve ser descartada por ser genérica."},
                ],
            })
        if response_schema is tax.SYNTHESIS_SCHEMA:
            if "Mecanismos de Atuação" in user:
                return json.dumps({
                    "sintese": "Os mecanismos atuam por ressonância [T1, T2] e acoplamento [T3, T99].",
                    "subgrupos": [
                        {"titulo": "Ressonância Inicial", "descricao": "Ativação inicial [T1].", "items": ["T1", "T2", "T3"]},
                        {"titulo": "Acoplamento Direto", "descricao": "Manutenção [T4].", "items": ["T4", "T5", "T99"]},
                    ],
                    "itens": [
                        {"id": "T1", "epigrafe": "Ressonância.", "sintese": "A ressonância inicia o processo."},
                        {"id": "T2", "epigrafe": "Sintonia", "sintese": "Mantém o padrão pensênico."},
                    ],
                })
            return json.dumps({
                "sintese": "Os efeitos ampliam a lucidez [T6, T7].",
                "subgrupos": [],
                "itens": [
                    {"id": "T6", "epigrafe": "Lucidez", "sintese": "Amplia a discernibilidade."},
                ],
            })
        if response_schema is tax.SINGULAR_SCHEMA:
            assert "Aporte Singular" in system
            return json.dumps({
                "itens": [
                    {"id": "T8", "rotulo": "Ângulo Paragenético", "nota": "Relaciona o tema à paragenética."},
                    {"id": "T9", "rotulo": "Exceção Histórica", "nota": "Cita um caso histórico isolado."},
                    {"id": "T10", "rotulo": "Fronteira Semântica", "nota": "Distingue o termo de um análogo."},
                ],
            })
        raise AssertionError(f"Schema inesperado: {response_schema}")

    # T1..T5 -> mecanismos (5/10 = 50% >= 35% -> pede subgrupos)
    # T6..T7 -> efeitos (2 trechos)
    # T8 -> isolada (apenas 1 trecho -> deve ser dissolvida em Aportes Singulares!)
    # T9..T10 -> singular
    mapping = {
        0: "mecanismos", 1: "mecanismos", 2: "mecanismos", 3: "mecanismos", 4: "mecanismos",
        5: "efeitos", 6: "efeitos",
        7: "isolada",
        8: tax.SINGULAR_ID, 9: tax.SINGULAR_ID,
    }

    def fake_decide(input_text, questions, **kwargs):
        choice_ids = {c["value"] for c in questions[0]["choices"]}
        assert "outros" not in choice_ids
        assert tax.SINGULAR_ID in choice_ids
        return [{"choice": mapping[i], "probabilities": [{"value": mapping[i], "probability": 0.9}]} for i in range(len(questions))]

    monkeypatch.setattr(ms, "llm", fake_llm)
    monkeypatch.setattr(ms, "decide", fake_decide)

    out = tax.build("Proéxis", items)
    assert out["totalItems"] == 10
    assert out["criterioGeral"] == "Organização por fases e desvios do fenômeno."

    # Apenas 2 grupos ativos (mecanismos e efeitos); isolada foi absorvida em singulares
    assert [g["id"] for g in out["grupos"]] == ["mecanismos", "efeitos"]

    mec = out["grupos"][0]
    assert mec["items"] == ["T1", "T2", "T3", "T4", "T5"]
    # T99 não pertence ao grupo e deve ter sido removido da síntese e dos subgrupos
    assert "T99" not in mec["sintese"]
    assert "[T1, T2]" in mec["sintese"]
    assert "[T3]" in mec["sintese"]
    assert len(mec["subgrupos"]) == 2
    assert all("T99" not in sg["items"] for sg in mec["subgrupos"])
    assert mec["itemNotes"]["T1"]["epigrafe"] == "Ressonância"
    assert mec["itemNotes"]["T1"]["sintese"] == "A ressonância inicia o processo."

    efe = out["grupos"][1]
    assert efe["items"] == ["T6", "T7"]
    assert "subgrupos" not in efe

    # T8 (da categoria dissolvida) + T9 + T10 em Aportes Singulares
    assert {s["id"] for s in out["singulares"]} == {"T8", "T9", "T10"}
    rotulos = {s["id"]: s["rotulo"] for s in out["singulares"]}
    assert rotulos["T8"] == "Ângulo Paragenético"
    assert rotulos["T9"] == "Exceção Histórica"


def test_taxonomia_termometro_saude_promove_bloco_de_singulares(monkeypatch):
    items = _make_items(12)
    promote_called = []

    def fake_llm(system, user, *, response_schema=None, **kwargs):
        if response_schema is tax.DISCOVER_SCHEMA and "CATEGORIAS JÁ EXISTENTES" not in user:
            return json.dumps({
                "criterio_geral": "Separação por núcleo e aplicação.",
                "categorias": [
                    {"id": "nucleo", "titulo": "Núcleo Conceitual", "criterio": "Definições centrais."},
                ],
            })
        if response_schema is tax.DISCOVER_SCHEMA and "CATEGORIAS JÁ EXISTENTES" in user:
            promote_called.append(True)
            return json.dumps({
                "criterio_geral": "",
                "categorias": [
                    {"id": "bloqueios", "titulo": "Bloqueios e Desvios", "criterio": "Obstáculos recorrentes."},
                ],
            })
        if response_schema is tax.SYNTHESIS_SCHEMA:
            return json.dumps({"sintese": "Síntese do bloco.", "subgrupos": [], "itens": []})
        if response_schema is tax.SINGULAR_SCHEMA:
            return json.dumps({
                "itens": [{"id": "T11", "rotulo": "Nota Isolada", "nota": "Detalhe único."}],
            })
        raise AssertionError(f"Chamada inesperada: {system}")

    decide_call = {"n": 0}

    def fake_decide(input_text, questions, **kwargs):
        decide_call["n"] += 1
        if decide_call["n"] == 1:
            # 4 em nucleo, 8 em singular (66% > 25% e >= 6) -> dispara promoção!
            return [
                {"choice": "nucleo" if i < 4 else tax.SINGULAR_ID, "probabilities": [{"value": "nucleo" if i < 4 else tax.SINGULAR_ID, "probability": 0.85}]}
                for i in range(len(questions))
            ]
        # Segunda passagem sobre os 8 singulares (T5..T12): índice 6 é T11 -> fica singular
        return [
            {"choice": "bloqueios" if i != 6 else tax.SINGULAR_ID, "probabilities": [{"value": "bloqueios" if i != 6 else tax.SINGULAR_ID, "probability": 0.88}]}
            for i in range(len(questions))
        ]

    monkeypatch.setattr(ms, "llm", fake_llm)
    monkeypatch.setattr(ms, "decide", fake_decide)

    out = tax.build("Autopesquisa", items)
    assert promote_called == [True]
    assert {g["id"] for g in out["grupos"]} == {"nucleo", "bloqueios"}
    assert len(out["singulares"]) == 1
    assert out["singulares"][0]["id"] == "T11"


def test_extract_epigraph_detecta_padrao_conscienciologico():
    assert tax._extract_epigraph("**Autopesquisa.** A conscin investiga a si mesma.") == "Autopesquisa"
    assert tax._extract_epigraph("1. Cosmovisão ampliada. O pesquisador amplia o horizonte.") == "Cosmovisão ampliada"
    assert tax._extract_epigraph("Ex. Este texto começa com abreviação.") == ""
    assert tax._extract_epigraph("O texto comum sem epígrafe inicial continua normalmente.") == ""
