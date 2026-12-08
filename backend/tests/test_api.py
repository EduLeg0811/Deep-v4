"""Proteções da API (sem rede): origem local, id de pesquisa validado, Word aberto e gravações em série."""
import threading
import time
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import main, mainserver as ms, routes_research

client = TestClient(main.app)
JOB = "20261020-120000-abcdef"


@pytest.mark.parametrize("job_id", ["..%5Creports%5Cx", "..%5C..%5Cwindows", "abc"])
def test_id_fora_do_formato_e_recusado(job_id):
    assert client.get(f"/api/research/{job_id}").status_code == 422


def test_id_valido_inexistente_da_404():
    assert client.get(f"/api/research/{JOB}").status_code == 404


def test_old_research_can_be_read_but_not_regenerated(tmp_path, monkeypatch):
    from app import pipeline

    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    folder = tmp_path / JOB
    folder.mkdir()
    data = {"id": JOB, "term": "Proéxis", "status": "done", "createdAt": "2026-10-20",
            "result": {"schema": 3, "dossie": "Pesquisa histórica."}}
    path = folder / "result.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert client.get("/api/research").json()["items"][0]["archived"]
    archived = client.get(f"/api/research/{JOB}").json()
    assert archived["archive"]["sections"][0]["text"] == "Pesquisa histórica."
    assert client.get(f"/api/research/{JOB}/archive").json() == data
    assert client.post(f"/api/research/{JOB}/blocos", json={"term": "Proéxis", "blocos": ["definologia"]}).status_code == 404
    assert json.loads(path.read_text(encoding="utf-8")) == data


def test_regeneration_serializes_snapshot_updates(tmp_path, monkeypatch):
    from app import arranjos, pipeline, schema

    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    folder = tmp_path / JOB
    folder.mkdir()
    path = folder / "result.json"
    data = {"status": "done", "result": {"schema": schema.VERSAO, "blocos": {"t": {}}, "llm": {"calls": 0}}}
    path.write_text(json.dumps(data), encoding="utf-8")

    def generate(snapshot, term, ids):
        time.sleep(0.02)
        res = snapshot["result"]
        res["blocos"][term][ids[0]] = {"itens": []}
        res["llm"]["calls"] += 1
        return {}

    monkeypatch.setattr(arranjos, "gerar", generate)
    with ThreadPoolExecutor(2) as pool:
        responses = [pool.submit(routes_research.blocos_gerar, JOB, routes_research.BlocosRequest(term="t", blocos=[bid]))
                     for bid in ("definologia", "caracterologia")]
        for response in responses:
            response.result(timeout=5)
    res = json.loads(path.read_text(encoding="utf-8"))["result"]
    assert set(res["blocos"]["t"]) == {"definologia", "caracterologia"}
    assert res["llm"]["calls"] == 2


def test_origem_de_outro_site_e_bloqueada():
    # POST "simples" (sem corpo JSON) não passa por preflight de CORS: o bloqueio tem de ser no servidor
    r = client.post(f"/api/research/{JOB}/open", headers={"Origin": "https://exemplo-qualquer.com"})
    assert r.status_code == 403


@pytest.mark.parametrize("origin", ["http://localhost:5190", "http://127.0.0.1:5190"])
def test_origem_local_passa(origin):
    assert client.get(f"/api/research/{JOB}", headers={"Origin": origin}).status_code == 404


@pytest.fixture()
def report_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    (tmp_path / JOB).mkdir()
    return tmp_path / JOB


DATA = {"result": {"docx": "Caderno.docx"}}


def test_word_aberto_adia_e_depois_atualiza(report_dir, monkeypatch):
    import app.report_docx as rd

    def locked(_data, _path):
        raise PermissionError(13, "arquivo em uso")

    monkeypatch.setattr(rd, "build_report", locked)
    assert routes_research.refresh_outputs(JOB, DATA) is False
    assert (report_dir / routes_research.DOCX_STALE).exists()

    monkeypatch.setattr(rd, "build_report", lambda _data, path: path.write_bytes(b"ok"))
    assert routes_research.refresh_outputs(JOB, DATA) is True
    assert not (report_dir / routes_research.DOCX_STALE).exists()
    assert (report_dir / "Caderno.docx").read_bytes() == b"ok"


def test_gravacoes_da_mesma_pesquisa_em_serie(report_dir, monkeypatch):
    import app.report_docx as rd

    active, peak = [0], [0]

    def slow(_data, _path):
        active[0] += 1
        peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        active[0] -= 1

    monkeypatch.setattr(rd, "build_report", slow)
    threads = [threading.Thread(target=routes_research.refresh_outputs, args=(JOB, DATA)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak[0] == 1


def test_foreign_host_is_rejected():
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    assert c.get("/api/health", headers={"host": "evil.example:8020"}).status_code == 403
    assert c.get("/api/health", headers={"host": "localhost:8020"}).status_code != 403


def test_termos_associados_nao_apaga_gravacao_concorrente(tmp_path, monkeypatch):
    """1.5.030: o que outra rota grava durante a chamada à IA (ex.: o grafo fechando a etapa) fica."""
    import json

    from app import associations, pipeline

    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    (tmp_path / JOB).mkdir()
    path = tmp_path / JOB / "result.json"
    base = {"id": JOB, "term": "proéxis", "status": "done", "createdAt": "x", "settings": {"sources": ["a"]},
            "steps": [{"id": "grafo", "status": "running"}], "result": {"modules": {}, "schema": 4}}
    path.write_text(json.dumps(base), encoding="utf-8")

    def fake_terms(*a, **k):  # enquanto a IA responde, o grafo termina e grava a etapa
        data = json.loads(path.read_text(encoding="utf-8"))
        data["steps"][0]["status"] = "done"
        path.write_text(json.dumps(data), encoding="utf-8")
        return {"content": "novo", "items": []}

    monkeypatch.setattr(associations, "associated_terms", fake_terms)
    monkeypatch.setattr(ms, "lexical_sources", lambda: [{"indexId": "a"}])
    monkeypatch.setattr(routes_research, "refresh_outputs", lambda *a, **k: True)
    assert client.post(f"/api/research/{JOB}/associated").status_code == 200
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["steps"][0]["status"] == "done"
    assert saved["result"]["modules"]["termos_associados"]["content"] == "novo"


def test_exclusao_durante_recalculo_nao_recria_pesquisa(tmp_path, monkeypatch):
    from app import associations, pipeline, schema
    from app.storage import write_json_atomic

    jid = "20261119-220000-abcd12"
    target = tmp_path / jid / "result.json"
    write_json_atomic(target, {"id": jid, "term": "Exemplo", "status": "done", "settings": {},
                               "result": {"schema": schema.VERSAO, "modules": {}}})
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(ms, "lexical_sources", lambda: [])

    def generate(*args, **kwargs):
        assert pipeline.delete_saved(jid)
        return {"content": "Resultado do recálculo."}

    monkeypatch.setattr(associations, "associated_terms", generate)
    assert client.post(f"/api/research/{jid}/associated").status_code == 404
    assert not target.parent.exists()
