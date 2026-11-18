"""Modo sombra da ficha do trecho (ADR 0004, fase 3): candidatos, as duas etapas, o resumo e o registro no result,
sem rede (a Decisions e o LLM de mentira)."""
import json
from concurrent.futures import ThreadPoolExecutor

from app import ficha as fc
from app import mainserver as ms
from app import sombra


def _e(text, row, score, via=None, pinned=False):
    return {"source": "LO", "indexId": "lo",
            "item": {"row": row, "text": text, "relevance": score / 10, "via": via, **({"pinned": True} if pinned else {})}}


def _fake(monkeypatch):
    seen = {"decide": [], "llm": []}

    def decide(inp, qs, *, timeout=30, cache_key=None):
        seen["decide"].append(qs)
        out = []
        for q in qs:
            n = int(q["name"][1:])
            if q["type"] == "score":
                out.append({"name": q["name"], "type": "score", "score": 4.0 if n % 2 else 1.0})
            else:
                out.append({"name": q["name"], "type": "predicate", "probability": 0.9 if n == 1 else 0.1})
        return out

    def llm(system, user, **kw):
        seen["llm"].append(user)
        ns = [int(x.split("]")[0]) for x in user.split("[n=")[1:]]
        return json.dumps({"itens": [{"n": n, "blocos": ["efeitologia", "relacoes"], "tipo": "descricao"} for n in ns]})

    monkeypatch.setattr(ms, "decide", decide)
    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "embed", lambda texts: (_ for _ in ()).throw(AssertionError("sem vetores na 1ª etapa")))
    return seen


def test_candidatos_poem_a_canonica_primeiro_sem_repetir():
    a, b, c = _e("um", 1, 9), _e("dois", 2, 3), _e("três", 3, 7)
    fate = {id(b): ("abaixo", None)}
    got = sombra.candidates([a, b, c], [a], ["T1"], fate)
    assert [x["_ref"]["row"] for x in got] == [1, 3, 2]
    assert got[0]["_ref"]["T"] == "T1" and got[0]["_ref"]["destino"] == "canonica"
    assert got[2]["_ref"]["destino"] == "abaixo"
    assert len(sombra.candidates([a, b, c], [a], ["T1"], fate, limit=2)) == 2


def test_duas_etapas_e_resumo(monkeypatch):
    seen = _fake(monkeypatch)
    es = [_e(f"trecho {i}", i, 10 - i) for i in range(1, 7)]
    trechos = sombra.candidates(es, es[:3], ["T1", "T2", "T3"], {id(e): ("abaixo", None) for e in es[3:]})
    out = sombra.run_shadow("termo", "sentido", trechos)
    # 1ª etapa: só relevância e definição; 2ª: só os de relevância ≥ 2,5 (os ímpares)
    assert all(q["name"][0] in "rd" for qs in seen["decide"] for q in qs)
    sent = sorted(int(x.split("]")[0]) for u in seen["llm"] for x in u.split("[n=")[1:])
    assert sent == [1, 3, 5]
    rows = {r["n"]: r for r in out["trechos"]}
    assert rows[1]["blocos"] == ["efeitologia", "relacoes"] and rows[2]["blocos"] is None
    res = out["resumo"]
    assert res["lidos"] == 6 and res["canonica"] == 3 and res["canonicaRelMenor2"] == 1 and res["foraRel3"] == 1
    assert res["bases"]["efeitologia"] == 3 and "taxologia" in res["blocosVazios"] and res["definicoes"] == 1
    assert out["etapa1"]["blocos"] is False and out["etapa2"]["trechos"] == 3


class _Run:
    def __init__(self, st):
        self.st, self.term, self.r = st, "termo", {}
        self.pool = ThreadPoolExecutor(2)

    def sense_text(self):
        return "sentido"


def test_desligado_nao_faz_nada_e_ligado_grava_no_result(monkeypatch):
    _fake(monkeypatch)
    es = [_e("um", 1, 9), _e("dois", 2, 8)]
    off = _Run({})
    sombra.start(off, "termo", es, es, ["T1", "T2"], {})
    sombra.collect(off)
    assert "sombra" not in off.r
    run = _Run({"fichaSombra": True})
    sombra.start(run, "termo", es, es, ["T1", "T2"], {})
    sombra.collect(run)
    assert run.r["sombra"]["versao"] == fc.VERSAO
    assert run.r["sombra"]["ficha"]["termo"]["resumo"]["lidos"] == 2


def test_falha_da_sombra_vira_registro_de_erro(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setattr(sombra, "run_shadow", lambda *a: (_ for _ in ()).throw(RuntimeError("caiu")))
    run = _Run({"fichaSombra": True})
    sombra.start(run, "termo", [_e("um", 1, 9)], [], [], {})
    sombra.collect(run)
    assert "caiu" in run.r["sombra"]["ficha"]["termo"]["erro"]
