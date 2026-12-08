"""Cache das respostas da Decisions (D3 da auditoria de 08/11): por pergunta, desligável pelo Ajuste llmCache."""
import contextvars

from app import mainserver as ms
from app import mainserver_telemetria as telemetria
from app import mainserver_cache as ms_cache


def _fake(monkeypatch):
    """Decisions de mentira: responde cada pergunta com a nota = tamanho da instrução; registra o que foi perguntado."""
    asked: list[list[str]] = []

    def hedged(call, after, label, backup=None, **_):
        return call()

    def post(chunk):
        asked.append([q["instructions"] for q in chunk])
        return {"answers": [{"name": q["name"], "type": "score", "score": len(q["instructions"])} for q in chunk]}

    monkeypatch.setattr(ms, "_hedged", hedged)
    monkeypatch.setattr(ms, "_check", lambda res, label: res)
    monkeypatch.setattr(ms._session, "post", lambda url, json, timeout: post(json["questions"]))
    return asked


def _q(name: str, text: str) -> dict:
    return {"type": "score", "name": name, "instructions": text, "levels": [{"label": str(n)} for n in range(5)]}


def _in_mode(mode: str, fn):
    def run():
        ms_cache.cache_decisions(mode)
        return fn()
    return contextvars.copy_context().run(run)


def test_repete_so_o_que_falta_e_devolve_na_ordem_com_o_nome_novo(monkeypatch):
    asked = _fake(monkeypatch)
    first = ms.decide("termo", [_q("s0", "a"), _q("s1", "bb")])
    assert [a["score"] for a in first] == [1, 2]
    # outro lote: o trecho «bb» em outra posição (outro nome) vem do cache; só «ccc» é perguntado
    again = ms.decide("termo", [_q("s0", "ccc"), _q("s1", "bb")])
    assert asked == [["a", "bb"], ["ccc"]]
    assert again == [{"name": "s0", "type": "score", "score": 3}, {"name": "s1", "type": "score", "score": 2}]


def test_tudo_do_cache_nao_chama_a_api_e_registra(monkeypatch):
    asked = _fake(monkeypatch)
    ms.decide("termo", [_q("s0", "a")])
    calls: list[dict] = []

    def run():
        ms.track_decisions(calls)
        return ms.decide("termo", [_q("x", "a")])

    assert contextvars.copy_context().run(run) == [{"name": "x", "type": "score", "score": 1}]
    assert len(asked) == 1
    assert calls[0]["cached"] == 1 and calls[0]["tokens"]["paid"] == 0
    assert telemetria.decisions_summary(calls)["cached"] == 1


def test_entrada_diferente_nao_reaproveita(monkeypatch):
    asked = _fake(monkeypatch)
    ms.decide("termo A", [_q("s0", "a")])
    ms.decide("termo B", [_q("s0", "a")])
    assert len(asked) == 2


def test_refresh_pergunta_de_novo_e_off_nem_grava(monkeypatch):
    asked = _fake(monkeypatch)
    ms.decide("termo", [_q("s0", "a")])
    _in_mode("refresh", lambda: ms.decide("termo", [_q("s0", "a")]))
    assert len(asked) == 2
    _in_mode("off", lambda: ms.decide("termo", [_q("s0", "zz")]))
    ms.decide("termo", [_q("s0", "zz")])  # «off» não gravou: pergunta de novo
    assert len(asked) == 4


def test_recusa_nao_fica_guardada_e_resposta_faltando_outro_estado(monkeypatch):
    asked: list[int] = []
    monkeypatch.setattr(ms, "_hedged", lambda call, after, label, backup=None, **_: call())
    monkeypatch.setattr(ms, "_check", lambda res, label: res)

    def post(url, json, timeout):
        asked.append(len(json["questions"]))
        return {"answers": [{"name": json["questions"][0]["name"], "type": "refusal"}]}  # e a 2ª não vem

    monkeypatch.setattr(ms._session, "post", post)
    out = ms.decide("termo", [_q("s0", "a"), _q("s1", "b")])
    assert out == [{"name": "s0", "type": "refusal"}, {"name": "s1", "type": "unavailable"}]
    ms.decide("termo", [_q("s0", "a"), _q("s1", "b")])
    assert asked == [2, 2]


def test_porteira_com_cache_desligado_pergunta_de_novo(monkeypatch):
    """1.4.187: o Ajuste llmCache vale também para a Decisions fora da pesquisa (check-term, pelo pool da porteira)."""
    from fastapi.testclient import TestClient

    from app import speller
    from app.main import app

    asked = _fake(monkeypatch)
    ms.decide("Pesquisa terminológica no corpus da Conscienciologia, considerando todos os autores.",
              [_q("o0", "x")])  # uma resposta já guardada
    modes: list[str] = []
    monkeypatch.setattr(speller, "check_with_glossary", lambda *a, **k: speller._pool.submit(
        lambda: modes.append(ms_cache.decisions_cache.get()) or {}).result())
    TestClient(app).post("/api/check-term", json={"term": "recin", "llmCache": False})
    TestClient(app).post("/api/check-term", json={"term": "recin"})
    assert modes == ["refresh", "use"]  # o modo chega à thread do pool da porteira
    assert len(asked) == 1


def test_vitrine_desiste_quando_a_pesquisa_termina_com_erro():
    """1.4.187: sem o evento dos encontrados e com a pesquisa encerrada por erro, a vitrine não espera para sempre."""
    import types

    import pytest

    from app.handoff import Handoffs
    from app.research import ResearchRun
    from app.run_side import SideSteps

    run = types.SimpleNamespace(job=types.SimpleNamespace(status="error", check=lambda: None))
    run.handoffs = Handoffs(lambda: ResearchRun.alive(run))
    with pytest.raises(RuntimeError):
        SideSteps.found_of(run, ["Recin"])


def test_modelo_novo_do_mainserver_invalida_as_respostas_guardadas(monkeypatch):
    """1.4.188: a chave leva o modelo que o MainServer informa; se ele trocar, as respostas antigas não valem."""
    model = {"now": "gpt-6-luna"}
    asked: list[str] = []
    monkeypatch.setattr(ms, "_hedged", lambda call, after, label, backup=None, **_: call())
    monkeypatch.setattr(ms, "_check", lambda res, label: res)

    def post(url, json, timeout):
        asked.extend(q["instructions"] for q in json["questions"])
        return {"model": model["now"], "answers": [{"name": q["name"], "type": "score", "score": 1} for q in json["questions"]]}

    monkeypatch.setattr(ms._session, "post", post)
    ms.decide("termo", [_q("s0", "a")])
    ms.decide("termo", [_q("s0", "a")])
    assert asked == ["a"]
    model["now"] = "gpt-7"
    ms.decide("termo", [_q("s0", "b")])  # a 1ª resposta do modelo novo troca a chave
    ms.decide("termo", [_q("s0", "a")])  # a resposta antiga de «a» não vale mais
    ms.decide("termo", [_q("s0", "a")])  # e a nova fica guardada
    assert asked == ["a", "b", "a"]
    ms_cache.ready.clear()  # outro processo: o modelo visto vem do arquivo
    ms_cache.dmodel.clear()
    assert ms_cache.decisions_model() == "gpt-7"


def test_respostas_vencidas_sao_apagadas_e_o_relatorio_nao_conta_chamada_so_do_cache(monkeypatch):
    import time as _time

    _fake(monkeypatch)
    ms.decide("termo", [_q("s0", "a")])
    con = ms_cache.connection()
    with con:
        con.execute("UPDATE answers SET ts = ?", (_time.time() - (ms_cache.LLM_CACHE_TTL_DAYS + 1) * 86400,))
    ms_cache.ready.clear()  # ao abrir de novo, o vencido sai
    ms_cache.connection()
    assert con.execute("SELECT COUNT(*) FROM answers").fetchone()[0] == 0
    calls: list[dict] = []

    def run():
        ms.track_decisions(calls)
        ms.decide("termo", [_q("s0", "b")])
        ms.decide("termo", [_q("s0", "b")])  # só do cache

    contextvars.copy_context().run(run)
    assert telemetria.decisions_summary(calls)["calls"] == 1 and telemetria.decisions_summary(calls)["cached"] == 1


def test_materiais_compartilhados_respeitam_cache_por_pergunta(monkeypatch):
    payloads = []

    def post(url, json, timeout):
        payloads.append(json)
        return {"answers": [{"name": q["name"], "type": "score", "score": 2} for q in json["questions"]]}

    monkeypatch.setattr(ms._session, "post", post)
    monkeypatch.setattr(ms, "_check", lambda reply, _: reply)
    first = "Texto único da primeira fonte"
    other = "Texto da outra fonte"
    ms.decide("rubrica", [_q("a", "Relevância"), _q("b", "Definição"), _q("c", "Relevância")],
              passages={"a": first, "b": first, "c": other})
    wire = payloads[0]
    assert wire["input"].count(first) == 1 and wire["input"].count(other) == 1
    assert [q["instructions"].split(". ")[0] for q in wire["questions"]] == [
        "Material [P1]", "Material [P1]", "Material [P2]"]
    result = ms.decide("rubrica", [_q("outra_posicao", "Definição")], passages={"outra_posicao": first})
    assert len(payloads) == 1
    assert result == [{"name": "outra_posicao", "type": "score", "score": 2}]
    ms.decide("rubrica", [_q("a", "Definição")], passages={"a": other})
    assert len(payloads) == 2


def test_cache_aguarda_um_escritor_externo(monkeypatch):
    import sqlite3
    from concurrent.futures import ThreadPoolExecutor

    import pytest

    ms_cache.connection()
    payload = {"messages": [{"role": "user", "content": "Teste de concorrência"}]}
    holder = sqlite3.connect(ms_cache.dcache_path())
    try:
        holder.execute("BEGIN IMMEDIATE")
        with ThreadPoolExecutor(1) as pool:
            queued = pool.submit(ms_cache.json_put, payload, {"content": "Gravado"})
            try:
                with pytest.raises(TimeoutError):
                    queued.result(timeout=0.2)
            finally:
                holder.commit()
            queued.result(timeout=2)
    finally:
        holder.close()
    assert ms_cache.json_get(payload) == {"content": "Gravado"}


def test_cache_off_nao_atualiza_modelo_nem_abre_sqlite(monkeypatch):
    monkeypatch.setattr(ms, "_check", lambda reply, _: reply)
    monkeypatch.setattr(ms._session, "post", lambda url, json, timeout: {
        "model": "outro-modelo", "answers": [{"name": json["questions"][0]["name"], "type": "score", "score": 2}]
    })
    opened = []
    monkeypatch.setattr(ms_cache, "connection", lambda: opened.append(True))
    answer = _in_mode("off", lambda: ms.decide("termo", [_q("s0", "teste")]))
    assert answer[0]["type"] == "score" and not opened
