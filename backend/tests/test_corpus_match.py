"""Porteira: presença do termo nas obras e equivalentes literais do corpus (variações sem IA e IA com file search)."""
from app import speller

COUNTS = {"personalidade antigargalo": (6, 12), "antigargalo": (7, 15), "gargalo cronico": (0, 3)}


def _fake(monkeypatch, answers, calls):
    monkeypatch.setattr(speller, "form_counts", lambda forms, sources: {f: COUNTS.get(f.lower().replace("ô", "o"), (0, 0)) for f in forms})
    monkeypatch.setattr(speller, "_head_spelling", lambda f: f)
    monkeypatch.setattr(speller, "_ai_equivalents", lambda raw, m, effort="low": calls.append(m) or [{"term": t, "reason": ""} for t in answers.get(m, [])])


def test_presence_counts_scope_and_corpus(monkeypatch):
    _fake(monkeypatch, {}, [])
    assert speller.presence("Personalidade Antigargalo", ["lo"]) == {"docs": 6, "corpus": 12}
    assert speller.presence("conscin anti-gargalo", ["lo"]) == {"docs": 0, "corpus": 0}
    assert speller.presence("a & b", ["lo"]) is None  # expressão booleana: sem aviso


def test_ai_suggestion_checked_against_the_corpus(monkeypatch):
    calls: list[str] = []
    _fake(monkeypatch, {"gpt-6-luna": ["personalidade antigargalo", "conscin antigargalista"]}, calls)
    out = speller.corpus_match("conscin anti-gargalo", ["lo"])
    terms = [o["term"] for o in out["options"]]
    # a sugestão inventada sai; a frase da IA vem antes da palavra isolada da consulta
    assert terms == ["personalidade antigargalo", "antigargalo"]
    assert out["options"][0]["recommended"] and out["options"][0]["docs"] == 6
    assert calls == ["gpt-6-luna"]  # achou nas obras: não chama o modelo maior


def test_fallback_model_when_nothing_in_the_works(monkeypatch):
    calls: list[str] = []
    # 1.6.006: a 2ª tentativa é o nível «raciocínio» (gpt-6.1-terra no padrão; antes, o gpt-6.1-sol à parte)
    _fake(monkeypatch, {"gpt-6-luna": ["gargalo crônico"], "gpt-6.1-terra": ["personalidade antigargalo"]}, calls)
    out = speller.corpus_match("pessoa que destrava os outros", ["lo"])
    assert calls == ["gpt-6-luna", "gpt-6.1-terra"]
    assert [o["term"] for o in out["options"]] == ["personalidade antigargalo", "gargalo crônico"]  # só no corpus: por último
    assert not out["options"][1]["recommended"]


def test_without_ai_only_lexical_variants(monkeypatch):
    calls: list[str] = []
    _fake(monkeypatch, {}, calls)
    out = speller.corpus_match("anti-gargalo", ["lo"], use_ai=False)
    assert [o["term"] for o in out["options"]] == ["antigargalo"] and calls == []
