import threading


from app import graph, graph_multi, pipeline


def test_snapshot_survives_concurrent_writes():
    job = pipeline.Job("x", {})
    stop = threading.Event()

    def writer():
        i = 0
        while not stop.is_set():
            job.result["modules"][f"m{i % 500}"] = {"content": "y" * 50}
            if i % 3 == 0:
                job.result["modules"].pop(f"m{(i + 250) % 500}", None)
            i += 1

    t = threading.Thread(target=writer)
    t.start()
    try:
        for _ in range(300):
            assert "modules" in job.snapshot()["result"]
    finally:
        stop.set()
        t.join()


def test_paragraphs_le_a_base_canonica_sem_buscar(monkeypatch):
    """1.4.198 (ADR 0001): os parágrafos do grafo são os trechos da base canônica com o termo, sem o MainServer."""
    monkeypatch.setattr(graph.ms, "occurrences", lambda *a, **k: (_ for _ in ()).throw(AssertionError("buscou")))
    canon = [{"text": "A recin muda a vida.", "ref": {"sourceId": "lo"}},
             {"text": "Outro assunto.", "ref": {"sourceId": "lo"}},
             {"text": "Recin e reurbex.", "ref": {"sourceId": "dac"}}]
    tok = graph.CANON.set(canon)
    try:
        assert len(graph.term_paragraphs("recin")) == 2
        assert len(graph.term_paragraphs("recin", ["dac"])) == 1
        assert graph.term_paragraphs("proéxis") == []
        assert len(graph_multi.joint_paragraphs({}, ["recin", "reurbex"], [])) == 1
    finally:
        graph.CANON.reset(tok)
