"""1.4.161: a ponte da Terminologia (neologismo ou sigla → o português comum)."""
import json

from app import bridge
from app.prompts_cards import module_user


def test_common_word_has_no_bridge():
    assert bridge.parse({"natureza": "comum", "expansao": "", "ponte": "assento", "sentido": "móvel"}) is None
    assert bridge.parse({"natureza": "locucao_comum", "expansao": "", "ponte": "x", "sentido": ""}) is None


def test_neologism_bridge_goes_to_synonyms_and_translation_only():
    b = bridge.parse({"natureza": "neologismo", "expansao": "ignorada", "ponte": "«missão de vida»", "sentido": "o plano"})
    assert b == {"nature": "neologismo", "expansion": "", "bridge": "missão de vida", "sense": "o plano"}
    assert "«missão de vida»" in bridge.line("sinonimia", b, "proéxis")
    assert "Traduza" in bridge.line("traducao", b, "proéxis")
    assert "acepções" in bridge.line("definicao_lexicografica", b, "proéxis")
    assert bridge.line("etimologia", b, "proéxis") == ""  # a etimologia é do próprio termo
    assert bridge.line("cognatos", b, "proéxis") == ""
    assert bridge.line("desambiguacao", b, "proéxis") == ""
    assert bridge.shown("sinonimia", b) == {"read": "missão de vida", "nature": "neologismo", "kind": "bridge"}
    assert bridge.shown("etimologia", b) is None


def test_acronym_uses_the_expansion_for_etymology():
    b = bridge.parse({"natureza": "sigla", "expansao": "estado vibracional", "ponte": "vibração energética", "sentido": ""})
    assert "«estado vibracional»" in bridge.line("etimologia", b, "EV")
    assert "«estado vibracional»" in bridge.line("cognatos", b, "EV")
    assert bridge.shown("etimologia", b)["kind"] == "expansion"


def test_find_falls_back_to_none(monkeypatch):
    monkeypatch.setattr(bridge.ms, "llm", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("fora")))
    assert bridge.find("proéxis", "programação existencial", {}) is None
    monkeypatch.setattr(bridge.ms, "llm", lambda *a, **k: json.dumps(
        {"natureza": "neologismo", "expansao": "", "ponte": "missão de vida", "sentido": "s"}))
    assert bridge.find("proéxis", "programação existencial", {})["bridge"] == "missão de vida"


def test_word_cards_receive_the_bridge_line():
    assert module_user("sinonimia", "proéxis", "") == "Termo: proéxis"
    assert module_user("sinonimia", "proéxis", "ATENÇÃO: x") == "Termo: proéxis\n\nATENÇÃO: x"
    assert module_user("etimologia", "EV", "ATENÇÃO: y").endswith("\n\nATENÇÃO: y")
