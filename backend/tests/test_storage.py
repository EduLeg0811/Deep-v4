"""Gravação atômica e histórico em cache (só relê o result.json que mudou)."""
import json

import pytest

from app import pipeline, storage


def test_gravacao_atomica_nao_deixa_temporario(tmp_path):
    path = tmp_path / "sub" / "x.json"
    storage.write_json_atomic(path, {"a": "é"})
    storage.write_json_atomic(path, {"a": 2}, indent=1)
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 2}
    assert [p.name for p in path.parent.iterdir()] == ["x.json"]


def test_falha_na_gravacao_preserva_o_original(tmp_path, monkeypatch):
    path = tmp_path / "x.json"
    storage.write_json_atomic(path, {"ok": 1})

    def boom(*a, **k):
        raise OSError("disco cheio")

    monkeypatch.setattr(storage.Path, "write_text", boom)
    with pytest.raises(OSError):
        storage.write_json_atomic(path, {"ok": 2})
    monkeypatch.undo()
    assert json.loads(path.read_text(encoding="utf-8")) == {"ok": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["x.json"]


def _save(tmp_path, jid, term):
    storage.write_json_atomic(tmp_path / jid / "result.json", {
        "id": jid, "term": term, "status": "done", "createdAt": jid, "result": {"schema": 4}})


def test_historico_so_rele_o_que_mudou(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "_HISTORY_CACHE", {})
    _save(tmp_path, "20260101-000000-aaaaaa", "A")
    _save(tmp_path, "20260101-000001-bbbbbb", "B")
    assert [x["term"] for x in pipeline.list_history()] == ["B", "A"]

    reads = []
    real = pipeline.Path.read_text
    monkeypatch.setattr(pipeline.Path, "read_text", lambda self, *a, **k: reads.append(self.parent.name) or real(self, *a, **k))
    assert [x["term"] for x in pipeline.list_history()] == ["B", "A"]
    assert reads == []  # nada mudou: nada relido

    _save(tmp_path, "20260101-000001-bbbbbb", "B2")
    pipeline.delete_saved("20260101-000000-aaaaaa")
    assert [x["term"] for x in pipeline.list_history()] == ["B2"]
    assert reads == ["20260101-000001-bbbbbb"]
    assert len(pipeline._HISTORY_CACHE) == 1
