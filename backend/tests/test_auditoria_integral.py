"""Testes de regressão cobrindo os ajustes do Plano Mestre da Auditoria Integral."""
from __future__ import annotations

import base64
import numpy as np

from app import bloco, conferencia, corpus_context, mainserver as ms
from app.bot import engine as bot_engine
from app import mainserver_cache as ms_cache


def _b64_vec(vals: list[float]) -> str:
    return base64.b64encode(np.asarray(vals, dtype="<f2").tobytes()).decode("ascii")


def test_cache_decisions_bool_normalization_and_context_reset():
    before = ms_cache.decisions_cache.get()
    with ms_cache.cache_decisions(True):
        assert ms_cache.decisions_cache.get() == "use"
    assert ms_cache.decisions_cache.get() == before
    with ms_cache.cache_decisions(False):
        assert ms_cache.decisions_cache.get() == "refresh"
    assert ms_cache.decisions_cache.get() == before


def test_vectors_le_os_ids_oficiais_sem_remapear(monkeypatch):
    seen_payloads: list[dict] = []

    class FakeResp:
        ok = True
        status_code = 200

        def json(self):
            return {
                "items": [
                    {"vector": _b64_vec([1.0, 0.0])},
                    {"vector": _b64_vec([0.0, 1.0])},
                ]
            }

    def fake_post(url, json=None, timeout=None):
        seen_payloads.append(json)
        return FakeResp()

    monkeypatch.setattr(ms._session, "post", fake_post)
    with ms_cache.cache_decisions("off"):
        out = ms.vectors([("ecwv", 10), ("lo-tab", 20)], row_base="lexical")

    assert seen_payloads[0]["items"] == [
        {"sourceId": "ecwv", "row": 10},
        {"sourceId": "lo-tab", "row": 20},
    ]
    assert out[("ecwv", 10)] is not None
    assert out[("lo-tab", 20)] is not None


def test_corpus_context_le_a_seleta_pelo_id_oficial(monkeypatch):
    monkeypatch.setattr(
        ms,
        "paragraphs",
        lambda src, after_id, limit: [
            {"id": 100, "paragraph": 10, "sourceId": "ecwv", "title": "Verbete", "text": "Texto do verbete."}
        ] if src == "ecwv" else [],
    )
    corpus_context._first.clear()
    rows = corpus_context.fetch_paragraphs("ecwv", [10])
    assert len(rows) == 1
    assert rows[10]["paragraph"] == 10
    assert rows[10]["text"] == "Texto do verbete."


def test_bot_verify_drops_sentence_with_only_hallucinated_citation():
    presented = {"T1": "A recin é a reciclagem intraconsciencial."}
    by_id = {"T1": {"id": "T1", "indexId": "ecwv", "row": 1, "text": presented["T1"]}}
    draft = "Afirmação inventada sem base real [T999]."
    text, published, cited, state, _claims, removed = bot_engine._verify_bot_draft(draft, presented, by_id)
    assert removed == 1
    assert cited == []
    assert published == []
    assert "Afirmação inventada" not in text
    assert state == "insuficiente"


def test_conferencia_marks_reprovado_when_rewritten_portao_unavailable(monkeypatch):
    store = {
        "caracterologia": {
            "bloco": "caracterologia",
            "nome": "Caracterologia",
            "origens": ["novo"],
            "itens": [{"titulo": "Traço", "texto": "texto inicial [T1]", "tipo": "descricao", "citacoes": ["T1"], "origem": "novo"}],
            "base": ["T1"],
            "meta": {},
        }
    }
    texts = {"T1": "Trecho canônico."}
    monkeypatch.setattr(conferencia, "sustentacao", lambda *a, **k: {"ok": 1})
    monkeypatch.setattr(conferencia, "fronteira", lambda *a, **k: {})
    monkeypatch.setattr(conferencia, "mover_fronteiras", lambda *a, **k: 0)
    monkeypatch.setattr(conferencia, "enquadrar_definologia", lambda *a, **k: 0)
    monkeypatch.setattr(conferencia, "repeticao", lambda *a, **k: {})

    portao_calls = {"n": 0}

    def fake_portao(*a, **k):
        portao_calls["n"] += 1
        return {"caracterologia": 1.0} if portao_calls["n"] == 1 else {}

    monkeypatch.setattr(conferencia, "portao", fake_portao)
    monkeypatch.setattr(
        bloco,
        "produce_new",
        lambda *a, **k: {
            "blocos": {
                "caracterologia": {
                    "bloco": "caracterologia",
                    "nome": "Caracterologia",
                    "origens": ["novo"],
                    "itens": [{"titulo": "Novo", "texto": "texto refeito [T1]", "tipo": "descricao", "citacoes": ["T1"], "origem": "novo"}],
                    "base": ["T1"],
                    "meta": {},
                }
            },
            "stats": {"custoUsd": 0.001},
        },
    )

    conferencia.conferir(
        "Recin",
        "Sentido",
        store,
        texts,
        {},
        rows=[{"n": 1, "T": "T1", "rel": 4.0, "blocos": ["caracterologia"]}],
        ids=["caracterologia"],
    )
    assert store["caracterologia"]["meta"].get("reprovado") is True


def test_bases_da_ficha_mmr_preserves_top_and_diversifies():
    rows = [
        {"T": f"T{i}", "rel": 4.0 if i <= 25 else 3.0, "nota": 9.0 if i <= 25 else 8.0, "blocos": ["campos"]}
        for i in range(1, 30)
    ]
    repeated = (
        "A reciclagem intraconsciencial pertence à especialidade reciclologia e à autopesquisologia básica "
        "com foco em renovação mental, mudança comportamental contínua, lucidez evolutiva e autoorganização pessoal."
    )
    texts = {
        **{f"T{i}": repeated for i in range(1, 26)},
        "T26": "A recin dialoga diretamente com a proexologia aplicada à programação existencial individual, planejamento de vida humana e cumprimento de cláusulas evolutivas prioritárias.",
        "T27": "A recin articula-se fortemente com a tenepessologia diária, a interassistenciologia multidimensional e o atendimento energético esclarecedor às consciências necessitadas.",
        "T28": "A recin aparece na cosmoeticologia técnica e na conscienciometrologia rigorosa mediante autavaliação ética de valores, intenções, condutas e posturas evolutivas.",
        "T29": "A recin conecta-se com a desassediologia clínica avançada, profilaxia energética sistemática, autodefesa parapsíquica e superação definitiva de bloqueios patológicos.",
    }
    bases = bloco.bases_da_ficha(rows, texts=texts, term="recin")
    assert len(bases["campos"]) == 12
    assert bases["campos"][0] == "T1"
    # Pelo menos um trecho diverso (T26..T29) deve superar paráfrases idênticas de T2..T25
    assert any(t in bases["campos"] for t in ("T26", "T27", "T28", "T29"))


def test_bot_verify_nao_deixa_ponto_e_virgula_pendurado(monkeypatch):
    presented = {"T1": "A recin é a reciclagem intraconsciencial."}
    by_id = {"T1": {"id": "T1", "indexId": "ecwv", "row": 1, "text": presented["T1"]}}

    def fake_check(jobs, _presented, **_kw):
        return [
            {"claims": {"contradicao": 1}, "text": "", "citations": []}
            if "inútil" in text
            else {"claims": {"integral": 1}, "text": text, "citations": ["T1"]}
            for text, _refs in jobs
        ]

    monkeypatch.setattr(bot_engine.evidence, "check_texts", fake_check)
    draft = "A recin é a reciclagem intraconsciencial [T1]. Isso pertence ao paradigma; a recin é inútil [T1]."
    text, *_ = bot_engine._verify_bot_draft(draft, presented, by_id)
    assert text == "A recin é a reciclagem intraconsciencial [T1]. Isso pertence ao paradigma."


def test_bot_verify_frase_sem_citacao_herda_a_seguinte_e_so_cai_se_contradiz(monkeypatch):
    presented = {"T1": "A recin é a reciclagem intraconsciencial."}
    by_id = {"T1": {"id": "T1", "indexId": "ecwv", "row": 1, "text": presented["T1"]}}
    seen: list[str] = []

    def fake_check(jobs, _presented, **_kw):
        out = []
        for text, refs in jobs:
            seen.append(text)
            if "inútil" in text:
                out.append({"claims": {"contradicao": 1}, "text": "", "citations": []})
            elif "renovação" in text:
                out.append({"claims": {"sem_evidencia": 1}, "text": "", "citations": []})
            else:
                out.append({"claims": {"integral": 1}, "text": text, "citations": refs})
        return out

    monkeypatch.setattr(bot_engine.evidence, "check_texts", fake_check)
    draft = ("Os trechos indicam o seguinte:\n"
             "A recin é inútil para a evolução. Ela traz renovação contínua à pessoa. "
             "A recin é a reciclagem intraconsciencial [T1].")
    text, published, _cited, state, claims, _removed = bot_engine._verify_bot_draft(draft, presented, by_id)
    assert "inútil" not in text and claims["contradicao"] == 1 and state == "parcial"
    assert "Ela traz renovação contínua à pessoa." in text  # sem evidência, mas sem contradição: fica
    assert text.startswith("Os trechos indicam o seguinte:")
    assert not any(t.startswith("Os trechos indicam") for t in seen)  # abertura de lista não é conferida
    assert [c["citations"] for c in published] == [["T1"]]
