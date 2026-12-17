import json

import pytest

from app import speller


@pytest.fixture(autouse=True)
def vocab(monkeypatch):
    """O vocabulário do corpus (palavra → parágrafos), sem rede."""
    words: dict[str, int] = {}
    monkeypatch.setattr(speller, "_vocab", lambda: words)
    return words


def _ai(monkeypatch, termo, corrigido=True):
    """A IA que vê erro em tudo e responde `termo`; devolve as mensagens que recebeu."""
    seen: list[str] = []
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: [{"probability": 0.95}])
    monkeypatch.setattr(speller.ms, "llm", lambda _s, inp, **k: seen.append(inp) or json.dumps(
        {"termo": termo, "corrigido": corrigido, "motivo": ""}))
    return seen


@pytest.mark.parametrize("corrigido", [True, False])
def test_palavra_usada_no_corpus_nao_vira_outra_parecida(monkeypatch, vocab, corrigido):
    """«Transmentor» (393 parágrafos, fora dos títulos do Thesaurus) virava «Transviamento» mesmo com a IA dizendo
    que não havia erro."""
    from app.thesaurus import service
    from app.thesaurus.thesaurus import Thesaurus

    th = Thesaurus({"transviamento": {"term": "Transviamento", "docs": 22, "origins": ["ec"], "forms": []}})
    monkeypatch.setattr(service, "current", lambda: th)
    vocab.update(transmentor=393, transviamento=22)
    seen = _ai(monkeypatch, "Transviamento" if corrigido else "Transmentor", corrigido)
    assert speller.check("Transmentor")["term"] == "Transmentor"
    assert "Transviamento" not in seen[0]  # nem sugerido à IA
    _ai(monkeypatch, "técnica do Transviamento")
    assert not speller.check("técnica do Transmentor")["changed"]
    vocab.clear()  # sem o vocabulário, a distância entre as palavras ainda barra a troca
    assert not speller.check("Transmentor")["changed"]


def test_erro_de_digitacao_se_corrige_pelo_vocabulario(monkeypatch, vocab):
    from app.thesaurus import service
    from app.thesaurus.thesaurus import Thesaurus

    monkeypatch.setattr(service, "current", lambda: Thesaurus({}))
    vocab.update(transmentor=393, transviamento=22, desoma=13, dessoma=1988)
    seen = _ai(monkeypatch, "Transmentor")
    assert speller.check("Tranzmentor")["term"] == "Transmentor" and "transmentor" in seen[0]
    _ai(monkeypatch, "dessoma")
    assert speller.check("desoma")["term"] == "dessoma"  # a grafia errada também está no corpus, mas é rara
    _ai(monkeypatch, "recuperação de cons")
    assert speller.check("recuperacao cons")["term"] == "recuperação de cons"


def test_boolean_and_long_phrases_pass_through(monkeypatch):
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não deve chamar")))
    assert not speller.check('projeção AND "tenepes"')["changed"]
    assert not speller.check("uma frase com mais de oito palavras para não ser corrigida aqui")["changed"]


def test_well_spelled_skips_llm(monkeypatch):
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: [{"probability": 0.1}])
    monkeypatch.setattr(speller.ms, "llm", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não deve gerar")))
    assert speller.check("holopensene")["term"] == "holopensene"


def test_corrects_and_survives_failure(monkeypatch):
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: [{"probability": 0.9}])
    monkeypatch.setattr(speller.ms, "llm", lambda *a, **k: json.dumps({"termo": "moréxis", "corrigido": True, "motivo": "Acrônimo"}))
    r = speller.check("morex")
    assert r["changed"] and r["term"] == "moréxis" and r["original"] == "morex"
    monkeypatch.setattr(speller.ms, "llm", lambda *a, **k: (_ for _ in ()).throw(speller.ms.MainServerError("fora do ar")))
    assert speller.check("morex") == {"term": "morex", "original": "morex", "changed": False, "reason": ""}


def test_unrelated_replacement_is_discarded(monkeypatch):
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: [{"probability": 0.9}])
    monkeypatch.setattr(speller.ms, "llm", lambda *a, **k: json.dumps({"termo": "projeciologia", "corrigido": True, "motivo": "x"}))
    assert not speller.check("amparador")["changed"]  # troca de termo, não correção de grafia
    monkeypatch.setattr(speller.ms, "llm", lambda *a, **k: json.dumps({"termo": "cosmoética", "corrigido": True, "motivo": "acento"}))
    assert speller.check("cosmoetica")["term"] == "cosmoética"


def test_slow_ai_does_not_hold_the_search(monkeypatch):
    import threading

    monkeypatch.setattr(speller, "DEADLINE", 0.2)
    release, answered = threading.Event(), threading.Event()

    def slow(*a, **k):
        release.wait(30)  # só responde depois do fim do teste
        answered.set()
        return [{"probability": 0.1}]  # "bem grafado": não segue para o LLM real

    monkeypatch.setattr(speller.ms, "decide", slow)
    try:
        r = speller.check("morex")
        assert not answered.is_set() and r["term"] == "morex" and not r["changed"]
    finally:
        release.set()


def test_canonical_head_skips_ai(monkeypatch):
    from app.thesaurus import service
    from app.thesaurus.thesaurus import Thesaurus

    th = Thesaurus({"cosmoetica": {"term": "cosmoética", "docs": 9, "origins": ["ec"], "forms": []},
                    "tenepes": {"term": "tenepes", "docs": 9, "origins": ["ec"], "forms": []}})
    monkeypatch.setattr(service, "current", lambda: th)
    def boom(*a, **k):
        raise AssertionError("não deve chamar a IA")

    monkeypatch.setattr(speller.ms, "decide", boom)
    assert not speller.check("cosmoética")["changed"]  # escrito como o termo-cabeça
    assert not speller.check("tenepes de cosmoética")["changed"]  # cada palavra canônica ou vazia de sentido
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: [{"probability": 0.9}])
    monkeypatch.setattr(speller.ms, "llm", lambda *a, **k: json.dumps({"termo": "cosmoética", "corrigido": True, "motivo": "acento"}))
    assert speller.check("cosmoetica")["term"] == "cosmoética"  # sem acento ≠ canônico: a IA corrige


def test_corpus_spelling_fixes_accents_without_ai(monkeypatch):
    from app.thesaurus import service
    from app.thesaurus.thesaurus import Thesaurus

    th = Thesaurus({"assedio": {"term": "Assédio", "docs": 9, "origins": ["ec"], "forms": []},
                    "ev": {"term": "EV", "docs": 9, "origins": ["ec"], "forms": []}})
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sem IA")))
    r = speller.check("Assedio")
    assert r["changed"] and r["term"] == "Assédio" and r["original"] == "Assedio"
    assert speller.check("assedio")["term"] == "assédio"  # a caixa do digitado fica
    assert speller.check("assedio de ev")["term"] == "assédio de EV"  # sigla fica como no corpus
    assert not speller.check("ev")["changed"] and not speller.check("Assédio")["changed"]


def test_glossary_choice_drops_numbered_chapter_titles(monkeypatch):
    """Título numerado de capítulo («288. TÉCNICA…») é o mesmo termo de outra opção: não vira opção à parte."""
    monkeypatch.setattr(speller.ms, "term_context", _ctx("Circulação fechada de energias", [
        "Circulação fechada de energias", "Técnica da Circulação Fechada de Energias",
        "288. TÉCNICA DA CIRCULAÇÃO FECHADA DE ENERGIAS", "12) PROJEÇÃO CONSCIENTE ASSISTIDA", "EV"]))
    terms = [o["term"] for o in speller.glossary_choice("circulação fechada")["options"]]
    assert terms == ["Circulação fechada de energias", "Técnica da Circulação Fechada de Energias",
                     "Projeção consciente assistida", "EV"]
    assert speller._tidy("288. TÉCNICA DA CIRCULAÇÃO") == "Técnica da circulação"


def _ctx(matched, related=(), has=True, context=""):
    """Entrada literal (conferida no corpus): a única que o modo canônico, o padrão da porteira, aceita."""
    text = context or f"{matched}: definição."
    return lambda term, **kw: {"has_cons_meaning": has, "matched_term": matched, "related_terms": list(related),
                               "context": text, "kind": "canonica", "verification": "exact",
                               "definitions": [{"id": "d", "text": text, "citation": "Obra · p. 1",
                                                "source": {"work_title": "Obra"}}]}


def test_glossary_asks_when_matched_term_differs(monkeypatch):
    monkeypatch.setattr(speller.ms, "term_context", _ctx("Sursum Conscientia", ["Sursum Conscientia"], context="Saudação extrafísica."))
    g = speller.glossary_choice("sursum")
    assert g["original"] == "sursum"
    assert [o["term"] for o in g["options"]] == ["Sursum Conscientia"]
    assert g["options"][0]["recommended"] and g["options"][0]["note"]


def test_glossary_offers_other_entries(monkeypatch):
    monkeypatch.setattr(speller.ms, "term_context", _ctx("EV Tríplice", ["EV Tr\u00ad\u00edplice", "EV Instantâneo", "ev", "Laboratório do EV", "Quarta", "Quinta"]))
    terms = [o["term"] for o in speller.glossary_choice("ev")["options"]]
    assert terms[:2] == ["EV Tríplice", "EV Instantâneo"] and "ev" not in terms and len(terms) <= 4


def test_fuzzy_candidates_and_fallback_when_llm_refuses_typo(monkeypatch):
    from app.thesaurus import service
    from app.thesaurus.thesaurus import Thesaurus

    th = Thesaurus({
        "autoparaprocedencia cursista": {"term": "Autoparaprocedência Cursista", "docs": 12, "origins": ["ec"], "forms": []},
        "curso intermissivo": {"term": "Curso Intermissivo", "docs": 100, "origins": ["ec"], "forms": []},
    })
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: [{"probability": 0.95}])
    seen_inputs: list[str] = []

    def fake_llm(sys, inp, **kw):
        seen_inputs.append(inp)
        assert kw["effort"] == "low"
        return json.dumps({"termo": "autoparaprcedencia cursista", "corrigido": False, "motivo": ""})

    monkeypatch.setattr(speller.ms, "llm", fake_llm)
    r = speller.check("autoparaprcedencia cursista")
    assert r["changed"] and r["term"] == "Autoparaprocedência Cursista"
    assert "Autoparaprocedência Cursista" in seen_inputs[0]


def test_check_with_glossary_short_circuits_nonexistent_word(monkeypatch):
    monkeypatch.setattr(speller, "check", lambda t, st=None: {"term": t, "original": t, "changed": False, "reason": ""})
    monkeypatch.setattr(speller, "presence", lambda t, s: {"docs": 0, "corpus": 0})
    monkeypatch.setattr(speller, "form_counts", lambda words, s: {w: (0, 0) for w in words})
    monkeypatch.setattr(speller, "corpus_synonyms", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não deve chamar")))
    out = speller.check_with_glossary("xyzqwert inexistente", "canonical", porteira="variantes", sources=["dac"])
    assert out["glossary"] is None and out["multi"] is None and out["plan"] is None



def test_glossary_silent_when_same_term_or_unknown(monkeypatch):
    monkeypatch.setattr(speller.ms, "term_context", _ctx("Proéxis"))
    assert speller.glossary_choice("proexis") is None  # só acento
    monkeypatch.setattr(speller.ms, "term_context", _ctx("", has=False))
    assert speller.glossary_choice("xyz") is None
    monkeypatch.setattr(speller.ms, "term_context", lambda t, **k: (_ for _ in ()).throw(speller.ms.MainServerError("fora")))
    assert speller.glossary_choice("sursum") is None
    assert speller.glossary_choice('a AND "b"') is None


def test_corpus_synonyms_keep_only_terms_found_in_corpus(monkeypatch):
    monkeypatch.setattr(speller.ms, "llm", lambda *a, **k: json.dumps(
        {"sinonimos": ["Comunidade Extrafísica", "comunex", "Cidade Inventada", "Comunidade Extrafísica"]}))
    monkeypatch.setattr(speller, "_in_corpus", lambda c, version="active": c == "Comunidade Extrafísica")
    assert speller.corpus_synonyms("Comunex") == ["Comunidade Extrafísica"]


def test_corpus_synonyms_fail_quiet(monkeypatch):
    monkeypatch.setattr(speller.ms, "llm", lambda *a, **k: (_ for _ in ()).throw(speller.ms.MainServerError("fora")))
    assert speller.corpus_synonyms("comunex") == []
    assert speller.corpus_synonyms('a AND "b"') == []


def test_choice_offers_synonyms_even_without_glossary_entry(monkeypatch):
    monkeypatch.setattr(speller.ms, "term_context", _ctx("", has=False))
    g = speller.glossary_choice("Comunex", ["Comunidade Extrafísica"])
    assert [(o["term"], o["kind"], o["recommended"]) for o in g["options"]] == [("Comunidade Extrafísica", "synonym", True)]


def test_choice_mixes_glossary_and_synonyms(monkeypatch):
    monkeypatch.setattr(speller.ms, "term_context", _ctx("Comunex", ["Comunex"]))
    g = speller.glossary_choice("comunexx", ["Comunidade Extrafísica", "comunex"])
    assert [o["kind"] for o in g["options"]] == ["glossary", "synonym"]


def test_synonym_goes_before_lookalike_glossary_entry(monkeypatch):
    monkeypatch.setattr(speller.ms, "term_context", _ctx("Comunexologia", ["Comunexologia"]))
    g = speller.glossary_choice("Comunex", ["Comunidade Extrafísica"], mode="full")  # Comunexologia: entrada da IA
    assert [o["term"] for o in g["options"]] == ["Comunidade Extrafísica", "Comunexologia"]
    assert g["options"][0]["recommended"] and not g["options"][1]["recommended"]
