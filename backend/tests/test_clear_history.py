"""Limpar todas as pesquisas: apaga só pastas de pesquisa, preserva as em andamento."""
from types import SimpleNamespace

from app import pipeline


def test_apaga_salvas_e_preserva_em_andamento(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    for jid in ("20260101-120000-aaaaaa", "20260102-120000-bbbbbb", "20260103-120000-cccccc"):
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "result.json").write_text("{}", encoding="utf-8")
    (tmp_path / "outra-pasta").mkdir()  # fora do formato de id: não é tocada
    monkeypatch.setattr(pipeline, "JOBS", {"20260103-120000-cccccc": SimpleNamespace(status="running")})

    res = pipeline.delete_all_saved()

    assert res == {"deleted": 2, "failed": 0, "running": 1}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["20260103-120000-cccccc", "outra-pasta"]
