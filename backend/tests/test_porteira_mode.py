"""Tipo de porteira (Ajustes › Busca nas obras): grafia e variantes; «auto» (a porteira em Auto, tirada na 1.5.038,
ADR 0003) vale como variantes."""
from app import speller


def _no_ai(monkeypatch, calls):
    monkeypatch.setattr(speller, "check", lambda t, st=None: {"term": t, "original": t, "changed": False, "reason": ""})
    monkeypatch.setattr(speller, "corpus_synonyms", lambda t, v="active", st=None: calls.append("syn") or ["Comunidade Extrafísica"])
    monkeypatch.setattr(speller, "glossary_choice", lambda t, syn, m, v: calls.append("glossary") or {
        "original": t, "options": [{"term": s, "note": "", "recommended": i == 0, "kind": "synonym"} for i, s in enumerate(syn)]})
    monkeypatch.setattr(speller, "rank_choice", lambda c: c)
    monkeypatch.setattr(speller, "multi_concepts", lambda t, v="active": None)
    monkeypatch.setattr(speller, "cohesion_of", lambda t, s, p: None)
    monkeypatch.setattr(speller, "corpus_spellings", lambda forms, sources: {})


def test_grafia_only_corrects(monkeypatch):
    calls: list[str] = []
    _no_ai(monkeypatch, calls)
    out = speller.check_with_glossary("Comunex", porteira="grafia")
    assert out["glossary"] is None and out["multi"] is None and "auto" not in out and calls == []


def test_variantes_is_the_current_flow(monkeypatch):
    calls: list[str] = []
    _no_ai(monkeypatch, calls)
    out = speller.check_with_glossary("Comunex", porteira="variantes")
    assert out["glossary"]["options"][0]["term"] == "Comunidade Extrafísica" and "auto" not in out
    assert calls == ["syn", "glossary"]


def test_auto_antigo_vale_como_variantes(monkeypatch):
    calls: list[str] = []
    _no_ai(monkeypatch, calls)
    out = speller.check_with_glossary("Comunex", porteira="auto")
    assert out["glossary"]["options"][0]["term"] == "Comunidade Extrafísica" and "auto" not in out
