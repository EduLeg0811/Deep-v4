"""Painel de citações: o entorno do trecho citado na ordem do corpus (corpus_context)."""
from app import corpus_context as cc, corpus_gate

# obra «lo» com ids globais a partir de 101 (parágrafo 1 = id 101)
PARAS = [{"id": 100 + i, "sourceId": "lo", "paragraph": i, "title": f"T{i}", "text": f"texto {i}"} for i in range(1, 21)]


def _fake(monkeypatch, paras=PARAS):
    cc._first.clear()
    monkeypatch.setattr(corpus_gate.ms, "paragraphs", lambda sid, after, limit: [p for p in paras if p["id"] > after][:limit])


def test_row_formats():
    assert cc.parse_row(6610) == (6610, None)
    assert cc.parse_row("402:0-398") == (402, (0, 398))
    assert cc.parse_row("15") == (15, None)
    assert cc.parse_row("verbete:402") is None and cc.parse_row(None) is None and cc.parse_row(0) is None


def test_entorno_nos_dois_lados(monkeypatch):
    _fake(monkeypatch)
    out = cc.context("lo", 10, 2)
    assert out["available"] and [p["paragraph"] for p in out["paragraphs"]] == [8, 9, 10, 11, 12]
    assert [p["cited"] for p in out["paragraphs"]] == [False, False, True, False, False]
    assert [p["paragraph"] for p in cc.context("lo", 1, 3)["paragraphs"]] == [1, 2, 3, 4]  # início da obra
    assert cc.context("lo", "5:3-9", 0)["span"] == [3, 9]


def test_sem_posicao_ou_numero_que_nao_bate(monkeypatch):
    _fake(monkeypatch)
    assert not cc.context("lo", "verbete:3")["available"]
    _fake(monkeypatch, [{**p, "paragraph": p["paragraph"] + 10} if p["paragraph"] > 5 else p for p in PARAS])
    assert not cc.context("lo", 10, 1)["available"]  # numeração com buraco: não mostra um entorno errado
