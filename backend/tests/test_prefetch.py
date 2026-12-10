from app import main, pipeline, routes_research


def _data(prefetch):
    return {"status": "done", "term": "x", "settings": {"tabs": ["grafo"] if prefetch else ["mapa"]}}


def test_prefetch_starts_graph_when_enabled(monkeypatch, tmp_path):
    from app import graph

    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "load_saved", lambda _id: _data(True))
    started = []
    monkeypatch.setattr(graph, "start_graph_job", lambda *a, **k: started.append(a[0]))
    main._prefetch_graph("abc")
    assert started == ["abc"]


def test_prefetch_skips_when_disabled_or_already_built(monkeypatch, tmp_path):
    from app import graph

    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    started = []
    monkeypatch.setattr(graph, "start_graph_job", lambda *a, **k: started.append(a[0]))
    monkeypatch.setattr(pipeline, "load_saved", lambda _id: _data(False))
    main._prefetch_graph("abc")
    monkeypatch.setattr(pipeline, "load_saved", lambda _id: _data(True))
    (tmp_path / "abc").mkdir()
    (tmp_path / "abc" / "graph.json").write_text("{}")
    main._prefetch_graph("abc")
    assert started == []


def _setup(monkeypatch, tmp_path, with_result=True):
    monkeypatch.setattr(routes_research, "REPORTS_DIR", tmp_path)
    (tmp_path / "abc").mkdir()
    if with_result:
        (tmp_path / "abc" / "result.json").write_text("{}")
    return main._graph_saver("abc", {"old": True})


def test_saver_does_not_recreate_deleted_research(monkeypatch, tmp_path):
    save = _setup(monkeypatch, tmp_path, with_result=False)
    monkeypatch.setattr(routes_research, "refresh_outputs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não deve regerar")))
    save({"nodes": []})
    assert not (tmp_path / "abc" / "graph.json").exists()


def test_saver_keeps_graph_when_report_fails(monkeypatch, tmp_path):
    save = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(routes_research, "refresh_outputs", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("docx quebrou")))
    save({"nodes": []})  # não levanta: o grafo não vira "erro"
    assert (tmp_path / "abc" / "graph.json").is_file() and (tmp_path / "abc" / routes_research.DOCX_STALE).exists()


def test_saver_rebuilds_report_from_fresh_data(monkeypatch, tmp_path):
    save = _setup(monkeypatch, tmp_path)
    seen = {}
    monkeypatch.setattr(routes_research, "refresh_outputs", lambda jid, data, graph, **k: seen.update(k))
    save({"nodes": []})
    assert seen == {"reload": True}


def test_graph_job_libera_concluidos_e_retencao_de_erro_expira(monkeypatch):
    from app import graph

    monkeypatch.setattr(graph, "GRAPH_JOBS", {})
    state = {"status": "running"}
    graph.GRAPH_JOBS["ok"] = state
    graph._finish_graph_job("ok", state)
    assert graph.graph_job_status("ok") is None

    graph.GRAPH_JOBS["falha"] = state = {"status": "running"}
    graph._finish_graph_job("falha", state, ValueError("sem dados"))
    assert graph.graph_job_status("falha") == {"status": "error", "error": "sem dados"}
    state["_expires"] = graph.time.monotonic() - 1
    assert graph.graph_job_status("falha") is None
