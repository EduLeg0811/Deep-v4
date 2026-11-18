"""A ficha do trecho e os blocos de cada conceito (ADR 0004 e 0005): candidatos, as duas etapas, o resumo e o registro no result,
sem rede (a Decisions e o LLM de mentira)."""
import json
import re
from concurrent.futures import ThreadPoolExecutor

from app import ficha as fc
from app import mainserver as ms
from app import blocos_run


def _e(text, row, score, via=None, pinned=False):
    return {"source": "LO", "indexId": "lo",
            "item": {"row": row, "text": text, "relevance": score / 10, "via": via, **({"pinned": True} if pinned else {})}}


def _fake(monkeypatch):
    seen = {"decide": [], "llm": []}

    def decide(inp, qs, *, timeout=30, cache_key=None):
        seen["decide"].append(qs)
        out = []
        for q in qs:
            n = int(re.match(r"[a-z](\d+)", q["name"]).group(1))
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


def test_candidatos_sao_so_a_canonica_sem_repetir():
    a, b, c = _e("um", 1, 9), _e("dois", 2, 3), _e("três", 3, 7)
    got = blocos_run.candidates([a, c, a], ["T1", "T2", "T1"])
    assert [x["_ref"]["row"] for x in got] == [1, 3]  # o resto da base de entrada (b) não entra
    assert [x["_ref"]["T"] for x in got] == ["T1", "T2"]
    assert len(blocos_run.candidates([a, b, c], ["T1", "T2", "T3"], limit=2)) == 2


def test_duas_etapas_e_resumo(monkeypatch):
    seen = _fake(monkeypatch)
    es = [_e(f"trecho {i}", i, 10 - i) for i in range(1, 7)]
    trechos = blocos_run.candidates(es, [f"T{i}" for i in range(1, 7)])
    out = blocos_run.run_ficha("termo", "sentido", trechos)
    # 1ª etapa: só relevância e definição; 2ª: só os de relevância ≥ 2,5 (os ímpares)
    assert all(q["name"][0] in "rd" for qs in seen["decide"] for q in qs)
    sent = sorted(int(x.split("]")[0]) for u in seen["llm"] for x in u.split("[n=")[1:])
    assert sent == [1, 3, 5]
    rows = {r["n"]: r for r in out["trechos"]}
    assert rows[1]["blocos"] == ["efeitologia", "relacoes"] and rows[2]["blocos"] is None
    res = out["resumo"]
    assert res["lidos"] == 6 and res["canonica"] == 6 and res["canonicaRelMenor2"] == 3 and "foraRel3" not in res
    assert res["bases"]["efeitologia"] == 3 and "taxologia" in res["blocosVazios"] and res["definicoes"] == 1
    assert out["etapa1"]["blocos"] is False and out["etapa2"]["trechos"] == 3


class _Run:
    def __init__(self, st):
        self.st, self.term, self.r = st, "termo", {}
        self.pool = ThreadPoolExecutor(2)

    def sense_text(self):
        return "sentido"


def test_grava_a_ficha_no_result(monkeypatch):
    _fake(monkeypatch)
    es = [_e("um", 1, 9), _e("dois", 2, 8)]
    run = _Run({})
    blocos_run.start(run, "termo", es, ["T1", "T2"])
    blocos_run.collect(run)
    assert run.r["ficha"]["versao"] == fc.VERSAO
    assert run.r["ficha"]["conceitos"]["termo"]["resumo"]["lidos"] == 2


def test_falha_da_ficha_vira_registro_de_erro(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setattr(blocos_run, "run_ficha", lambda *a: (_ for _ in ()).throw(RuntimeError("caiu")))
    run = _Run({})
    blocos_run.start(run, "termo", [_e("um", 1, 9)], ["T1"])
    blocos_run.collect(run)
    assert "caiu" in run.r["ficha"]["conceitos"]["termo"]["erro"]


def test_migracao_das_pesquisas_antigas():
    from app import schema

    data = {"result": {"sombra": {"ficha": {"t": {"x": 1}}, "versao": "v"}, "blocosNovos": {"t": {"custoUsd": 1}}}}
    schema.migrar(data)
    assert data["result"]["ficha"] == {"conceitos": {"t": {"x": 1}}, "versao": "v"}
    assert data["result"]["blocosProducao"] == {"t": {"custoUsd": 1}} and data["result"]["schema"] == schema.VERSAO
    assert "sombra" not in data["result"] and "blocosNovos" not in data["result"]


def test_migracao_do_esquema_3_ids_de_aba_etapa_e_card():
    from app import schema

    data = {"steps": [{"id": "dossie", "label": "Base canônica"}, {"id": "lexica"}],
            "settings": {"tabs": ["cosmo", "mapa"], "focusTab": "aprof", "cardsBlocos": ["dossie_blocos", "valores"]},
            "result": {"schema": 2, "sinteses": {"t": {"dossie_blocos": {"texto": "S [T1]."}}}}}
    schema.migrar(data)
    assert [s["id"] for s in data["steps"]] == ["canonica", "lexica"]
    assert data["settings"] == {"tabs": ["terminologia", "mapa"], "focusTab": "compreensao",
                                "cardsBlocos": ["sintese", "valores"]}
    assert data["result"]["sinteses"] == {"t": {"sintese": {"texto": "S [T1]."}}} and data["result"]["schema"] == 3
    novo = {"steps": [{"id": "dossie"}], "result": {"schema": 3}}  # já no esquema de hoje: intacto
    assert schema.migrar(novo)["steps"] == [{"id": "dossie"}]


def test_nucleo_espera_os_blocos_e_nao_espera_sem_canonica():
    import threading
    import time

    from app import bases
    from app.handoff import Handoffs

    run = _Run({})
    run.handoffs = Handoffs()
    run.handoffs.put(bases.CANONICA, "a", {"entries": []})
    blocos = {"definologia": {"sintese": "x"}}
    threading.Timer(0.05, lambda: blocos_run._publica(run, "a", blocos)).start()
    assert blocos_run.nucleo(run, "a", timeout=5) is blocos
    blocos_run._publica(run, "a", {"outro": 1})  # só a primeira entrega vale
    assert blocos_run.nucleo(run, "a") is blocos
    run.handoffs.put(bases.CANONICA, "b", None)  # sem canônica: os blocos não vêm
    t0 = time.monotonic()
    assert blocos_run.nucleo(run, "b", timeout=5) is None and time.monotonic() - t0 < 1


def test_falha_da_ficha_libera_quem_espera_o_nucleo(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setattr(blocos_run, "run_ficha", lambda *a: (_ for _ in ()).throw(RuntimeError("caiu")))
    run = _Run({})
    blocos_run.start(run, "termo", [_e("um", 1, 9)], ["T1"])
    blocos_run.collect(run)
    assert blocos_run.nucleo(run, "termo", timeout=5) is None


def test_texto_do_nucleo_e_relacoes_para_o_grafo():
    b = {"definologia": {"sintese": "O *x* é y [T1] [T2].", "itens": [{"texto": "a [T3]"}]},
         "caracterologia": {"itens": [{"titulo": "Lúcido", "texto": "diz [T4]"}]},
         "relacoes": {"itens": [{"titulo": "Tenepes · pré-requisito", "texto": "vem antes [T5]", "rotulo": "pré-requisito"},
                                {"titulo": "Recin", "texto": "sem tipo", "rotulo": "afim"}]}}
    assert blocos_run.nucleo_texto(b) == "O *x* é y."
    full = blocos_run.nucleo_texto(b, completo=True)
    assert "Características:\n- Lúcido: diz" in full and "Relações:\n- Tenepes · pré-requisito: vem antes" in full
    assert blocos_run.nucleo_texto({"definologia": {"itens": [{"texto": "a [T3]"}, {"texto": "b"}]}}) == "a\n\nb"
    assert blocos_run.nucleo_texto(None) == ""
    md = blocos_run.relacoes_md(b)
    assert md == "### Relações conceituais\n- **Tenepes:** **pré-requisito** — vem antes"
    assert blocos_run.relacoes_md({"relacoes": {"itens": [{"titulo": "Recin", "rotulo": "afim"}]}}) == ""
