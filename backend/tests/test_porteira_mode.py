"""Tipo de porteira (Ajustes › Busca nas obras): grafia, variantes, auto; e a consulta com o conjunto escolhido."""
from app import speller
from app.steps import chosen_query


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


def test_auto_lists_heads_and_thesaurus_forms(monkeypatch):
    calls: list[str] = []
    _no_ai(monkeypatch, calls)
    from app.thesaurus import service

    def lookup(term, sources=None):
        if term == "Comunex":
            return {"found": True, "docs": 40, "groups": [
                {"kind": "variant", "forms": [{"form": "comunexes", "docs": 5}]},
                {"kind": "synonym", "forms": [{"form": "colônia extrafísica", "docs": 3}]},
                {"kind": "prefixed", "forms": [{"form": "paracomunex", "docs": 2}, {"form": "minicomunex", "docs": 1}]},
                {"kind": "compound", "forms": [{"form": "comunexologos", "docs": 4}, {"form": "comunexextrafisicadetransicao", "docs": 9}]}]}
        return {"found": False}

    monkeypatch.setattr(service, "lookup", lookup)
    monkeypatch.setattr(service, "_corpus", lambda: type("C", (), {"scoped_counts": lambda self, f, s: {x: 9 for x in f}})())
    monkeypatch.setattr(speller, "_root_heads", lambda head, sources: [])  # cabeças da mesma raiz: teste à parte
    out = speller.check_with_glossary("Comunex", porteira="auto", sources=["lo"])
    auto = out["auto"]
    by = {r["term"]: r for r in auto["terms"]}
    assert auto["head"] == "Comunidade Extrafísica"  # a opção recomendada vem como cabeça
    # Família: os prefixados e derivados com 2 parágrafos ou mais, sem a junção de palavras
    assert set(by) == {"Comunex", "comunexes", "colônia extrafísica", "Comunidade Extrafísica", "paracomunex", "comunexologos"}
    assert by["paracomunex"]["kind"] == "family" and not by["paracomunex"]["checked"]
    assert by["Comunex"]["docs"] == 40 and by["Comunidade Extrafísica"]["docs"] == 9
    assert by["Comunidade Extrafísica"]["checked"]
    assert by["Comunex"]["checked"] and by["comunexes"]["checked"]  # o digitado segue marcado com outra cabeça
    assert not by["colônia extrafísica"]["checked"]  # sinônimo de outra raiz: desmarcado


def test_auto_without_alternatives_does_not_ask(monkeypatch):
    from app.thesaurus import service

    monkeypatch.setattr(service, "lookup", lambda t, s=None: {"found": False})
    monkeypatch.setattr(service, "_corpus", lambda: type("C", (), {"scoped_counts": lambda self, f, s: {}})())
    assert speller.auto_terms("Tenepes", None, []) is None


def test_auto_respects_family_max(monkeypatch):
    from app.thesaurus import service

    calls: list[str] = []
    _no_ai(monkeypatch, calls)
    monkeypatch.setattr(service, "lookup", lambda term, sources=None: {
        "found": True, "docs": 50,
        "groups": [{"kind": "prefixed", "forms": [{"form": f"p{chr(97 + i)}comunex", "docs": 30 - i} for i in range(20)]}],
    })
    monkeypatch.setattr(speller, "_root_heads", lambda head, sources: [])
    out = speller.check_with_glossary("Comunex", porteira="auto", sources=["lo"], st={"familyMax": 16})
    fam = [r for r in out["auto"]["terms"] if r["kind"] == "family"]
    assert len(fam) == 16
    out_small = speller.check_with_glossary("Comunex", porteira="auto", sources=["lo"], st={"familyMax": 4})
    assert len([r for r in out_small["auto"]["terms"] if r["kind"] == "family"]) == 4


def test_chosen_query_replaces_thesaurus_forms():
    st = {"searchTerms": ["comunexes", "Comunex", "Comunidade Extrafísica", "comunexes"]}
    q, forms = chosen_query("Comunex", "Comunex", st)
    assert forms == ["comunexes", "Comunidade Extrafísica"]
    assert q == 'Comunex | comunexes | "Comunidade Extrafísica"'
    assert chosen_query("Comunex", "Comunex", {"searchTerms": []}) == ("Comunex", [])


def test_family_includes_same_root_heads(monkeypatch):
    """Interassistência é um verbete próprio no tesauro (não forma de Assistência): entra na Família, desmarcada."""
    from app.thesaurus import service
    from app.thesaurus.thesaurus import Thesaurus

    th = Thesaurus({
        "assistencia": {"term": "Assistência", "docs": 900, "origins": ["titulo"], "forms": []},
        "interassistencia": {"term": "Interassistência", "docs": 234, "origins": ["titulo"], "forms": []},
        "interassistenciologia": {"term": "Interassistenciologia", "docs": 617, "origins": ["titulo"], "forms": []},
        "assistencia extrafisica": {"term": "Assistência extrafísica", "docs": 50, "origins": ["titulo"], "forms": []},
        "consistencia": {"term": "Consistência", "docs": 80, "origins": ["titulo"], "forms": []},
    })
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(service, "lookup", lambda t, s=None: {"found": True, "head": "assistencia", "docs": 500, "groups": []})
    monkeypatch.setattr(service, "_corpus", lambda: type("C", (), {
        "scoped_counts": lambda self, f, s: {"interassistencia": 41, "interassistenciologia": 1}})())
    out = speller.auto_terms("Assistência", None, ["lo"])
    fam = {r["term"]: r for r in out["terms"] if r["kind"] == "family"}
    assert set(fam) == {"Interassistência"}  # 1 parágrafo fica de fora; frase e outra raiz também
    assert fam["Interassistência"]["docs"] == 41 and not fam["Interassistência"]["checked"]
