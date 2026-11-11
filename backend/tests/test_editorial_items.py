"""Card sem base: só o aviso, sem chamada à IA (1.4.179: sem a interpretação editorial pelo acervo CONSTECA); o Word
ainda mostra a interpretação das pesquisas antigas que a têm."""
from app import report_docx
from app import steps as steps_mod
from app.prompts import ANALOGIAS_FIELDS
from app.steps import NO_EVIDENCE_NOTE, _analogias_payload, _module_payload


def _no_llm(*a, **k):
    raise AssertionError("o card sem base não chama a IA")


def test_card_sem_evidencia_fica_so_com_o_aviso(monkeypatch):
    monkeypatch.setattr(steps_mod.ms, "llm", _no_llm)
    out = _module_payload("sinonimologia", "Proéxis", {"model": "m"}, [], no_evidence=True, sense="Programação existencial.")
    assert out["note"] == NO_EVIDENCE_NOTE and out["content"] == "" and "editorial" not in out and not out["error"]


def test_as_quatro_analogias_sem_evidencia(monkeypatch):
    monkeypatch.setattr(steps_mod.ms, "llm", _no_llm)
    out = _analogias_payload("x", {"model": "m"}, [], canon="", no_evidence=True)
    assert set(out) == set(ANALOGIAS_FIELDS)
    assert all(m["note"] == NO_EVIDENCE_NOTE and "editorial" not in m for m in out.values())


def test_word_mostra_a_interpretacao_abaixo_do_aviso(tmp_path):
    import docx

    mod = {"label": "Sinonímia", "content": "", "note": NO_EVIDENCE_NOTE, "error": None, "editorial": "01. Item um"}
    snap = {"term": "X", "settings": {}, "createdAt": "2026-10-27T10:00:00", "result": {"modules": {"sinonimologia": mod}},
            "caderno": {"sections": ["mod:sinonimologia"]}}
    paras = [p.text for p in docx.Document(str(report_docx.build_report(snap, tmp_path / "r.docx"))).paragraphs]
    i = paras.index(NO_EVIDENCE_NOTE)
    assert paras[i + 1] == "" and paras[i + 2] == "Interpretação editorial:" and "Item um" in paras[i + 3]
