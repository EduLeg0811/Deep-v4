"""Conferência dos blocos e portão da revisão (ADR 0004, fase 7), sem rede."""
import json

import numpy as np

from app import conferencia as cf
from app import mainserver as ms


def _it(titulo, texto, cit, origem="novo"):
    return {"titulo": titulo, "texto": texto, "tipo": "descricao", "citacoes": cit, "origem": origem}


def _store():
    return {
        "definologia": {"bloco": "definologia", "itens": [_it("Memória causal", "é a memória causal [T1]", ["T1"]),
                                                          _it("Eterna", "é eterna [T2, T3]", ["T2", "T3"])],
                        "origens": ["novo"], "meta": {}},
        "caracterologia": {"bloco": "caracterologia", "itens": [_it("Causal", "memória causal [T1]", ["T1"]),
                                                                _it("Oposto", "o avesso [T4]", ["T4"])],
                           "origens": ["descritores"], "meta": {}},
    }


def _decide(inp, qs, **k):
    out = []
    for q in qs:
        ins = q["instructions"]
        if q["type"] == "predicate" and q["name"].startswith("s"):  # sustentação: o T3 não sustenta
            out.append({"name": q["name"], "probability": 0.05 if "trecho três" in ins else 0.9})
        elif q["type"] == "predicate":  # repetição
            out.append({"name": q["name"], "probability": 0.95})
        elif q["type"] == "choice":
            top = "antonimologia" if "avesso" in ins else None
            out.append({"name": q["name"], "probabilities": [{"value": top, "probability": 0.9}] if top else []})
        else:  # portão: a Caracterologia reprovada
            out.append({"name": q["name"], "score": 1 if "Caracterologia" in ins else 3})
    return out


def test_as_quatro_etapas(monkeypatch):
    monkeypatch.setattr(ms, "decide", _decide)
    vec = {"Memória causal": [1, 0], "Causal": [0.99, 0.05], "Eterna": [0, 1], "Oposto": [0.5, -0.5]}
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array(vec[t.split(":")[0]], dtype=np.float32) for t in ts])
    store = _store()
    texts = {"T1": "trecho um", "T2": "trecho dois", "T3": "trecho três", "T4": "trecho quatro"}
    reg = cf.conferir("holomemória", "", store, texts, {}, rows=None)
    eterna = store["definologia"]["itens"][1]
    assert eterna["citacoes"] == ["T2"] and "T3" not in eterna["texto"]  # sustentação
    assert reg["repeticao"] == {"pares": 1, "removidos": 1}
    assert [i["titulo"] for i in store["caracterologia"]["itens"]] == ["Oposto"]  # o repetido sai do bloco de depois
    assert store["caracterologia"]["itens"][0]["fronteira"] == "antonimologia"
    assert reg["reprovados"] == ["caracterologia"] and store["caracterologia"]["meta"]["reprovado"] is True
    assert reg["refeitos"] == []  # veio de card: só marcado


def test_bloco_de_lote_reprovado_e_refeito_uma_vez(monkeypatch):
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **k: [
        {"name": q["name"], "score": 0} if q["type"] == "score" else {"name": q["name"], "probability": 0.9}
        for q in qs])
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array([i, 1], dtype=np.float32) for i, _ in enumerate(ts)])
    systems = []

    def llm(system, user, **kw):
        systems.append(system)
        return json.dumps({b: {"itens": [{"titulo": "Novo", "texto": "diz [T5]", "tipo": "descricao", "rotulo": ""}],
                               "sintese": ""} for b in kw["response_schema"]["required"]})

    monkeypatch.setattr(ms, "llm", llm)
    store = {"efeitologia": {"bloco": "efeitologia", "itens": [_it("Velho", "x [T5]", ["T5"])], "origens": ["novo"],
                             "meta": {}}}
    rows = [{"T": "T5", "rel": 3.0, "nota": 1, "blocos": ["efeitologia"]}]
    reg = cf.conferir("t", "", store, {"T5": "texto"}, {}, rows=rows)
    assert reg["refeitos"] == ["efeitologia"] and "REVISÃO" in systems[0]
    assert [i["titulo"] for i in store["efeitologia"]["itens"]] == ["Novo"]
    assert store["efeitologia"]["meta"]["refeito"] == "portão"


def test_sem_decisions_nada_muda(monkeypatch):
    monkeypatch.setattr(ms, "decide", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("fora")))
    monkeypatch.setattr(ms, "embed", lambda ts: (_ for _ in ()).throw(RuntimeError("fora")))
    store = _store()
    before = json.dumps(store, sort_keys=True)
    cf.conferir("t", "", store, {"T1": "a"}, {}, refazer=False)
    assert json.dumps(store, sort_keys=True) == before
