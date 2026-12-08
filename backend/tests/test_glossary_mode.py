"""Glossário sob controle (Desligado / Só canônicas / Completo) e o sentido pelo corpus (Decisions API)."""
from app import corpus_sense, glossary, speller


def _ctx(matched, context="Definição.", has=True, kind="canonica"):
    return {"has_cons_meaning": has, "matched_term": matched, "context": context, "related_terms": [],
            "kind": kind, "verification": "exact" if kind == "canonica" else "unverified",
            "definitions": [{"id": "test", "text": context, "citation": "Autora · Obra · p. 1",
                             "source": {"work_title": "Obra", "author": "Autora", "page": "1"}}] if kind == "canonica" else []}


def test_admit_by_mode(monkeypatch):
    assert glossary.admit(_ctx("Proéxis"), "off") == {}
    assert glossary.usable(glossary.admit(_ctx("Proéxis"), "canonical"))
    assert not glossary.usable(glossary.admit(_ctx("Comunexologia", kind="ia"), "canonical"))
    assert glossary.usable(glossary.admit(_ctx("Comunexologia", kind="ia"), "full"))
    marked = _ctx("Outro", "Texto. > Nota de proveniência: definição editorial.", kind="ia")
    assert glossary.kind(marked) == "ia" and not glossary.usable(glossary.admit(marked, "canonical"))


def test_porteira_respects_mode(monkeypatch):
    monkeypatch.setattr(speller.ms, "term_context", lambda t, **kw: _ctx("Comunexologia", kind="ia"))
    assert speller.glossary_choice("Comunex", mode="canonical") is None
    assert speller.glossary_choice("Comunex", mode="full")["options"][0]["term"] == "Comunexologia"
    monkeypatch.setattr(speller.ms, "term_context", lambda t, **kw: _ctx("Sursum Conscientia"))
    assert speller.glossary_choice("sursum", mode="off") is None
    assert speller.glossary_choice("sursum", mode="canonical")["options"][0]["term"] == "Sursum Conscientia"


def test_rank_choice_puts_same_concept_first(monkeypatch):
    choice = {"original": "energia", "options": [
        {"term": "Energia Consciencial Gasta", "note": "", "recommended": True, "kind": "glossary"},
        {"term": "Energia Consciencial", "note": "", "recommended": False, "kind": "glossary"}]}
    probs = [0.1, 0.7]
    monkeypatch.setattr(speller.ms, "decide", lambda inp, qs, **k: [
        {"name": q["name"], "probability": probs[int(q["name"][1:])]} for q in qs])
    out = speller.rank_choice(choice)
    assert [o["term"] for o in out["options"]] == ["Energia Consciencial", "Energia Consciencial Gasta"]
    assert out["options"][0]["recommended"] and not out.get("typedFirst")
    probs[:] = [0.1, 0.2]  # nenhuma é o mesmo conceito: o digitado vem primeiro
    assert speller.rank_choice(choice)["typedFirst"]
    monkeypatch.setattr(speller.ms, "decide", lambda *a, **k: (_ for _ in ()).throw(speller.ms.MainServerError("fora")))
    assert speller.rank_choice(choice) is choice  # falha: a ordem fica


def _fake_decide(defines, supports):
    """d{i}/e{i}: define e nível; g{i}: confirma o glossário."""
    def decide(input_text, questions, **k):
        out = []
        for q in questions:
            i = int(q["name"][1:])
            if q["name"][0] == "d":
                out.append({"name": q["name"], "probability": 0.9 if i in defines else 0.1})
            elif q["name"][0] == "e":
                out.append({"name": q["name"], "score": 4 if i in defines else 1})
            else:
                out.append({"name": q["name"], "probability": 0.9 if i in supports else 0.1})
        return out
    return decide


def _items(n):
    return [{"indexId": "lo", "source": "LO", "title": "", "page": str(i), "row": i, "via": "lexical",
             "text": f"Parágrafo {i} sobre o conceito, com texto suficiente para contar como trecho."} for i in range(n)]


def test_corpus_sense_picks_definers_and_checks_glossary(monkeypatch):
    monkeypatch.setattr(corpus_sense.ms, "decide", _fake_decide({3, 7, 1, 9}, {3, 7}))
    cs = corpus_sense.build("Proéxis", _items(12), "Definição do glossário.")
    assert cs["evaluated"] == 12 and cs["definers"] == 4 and len(cs["items"]) == corpus_sense.TAKE
    assert {it["page"] for it in cs["items"]} <= {"1", "3", "7", "9"}
    assert cs["glossaryCheck"] == {"status": "confirmed", "checked": 12, "support": 2}
    monkeypatch.setattr(corpus_sense.ms, "decide", _fake_decide({3, 5}, set()))
    assert corpus_sense.build("Proéxis", _items(12), "Def.")["glossaryCheck"]["status"] == "rejected"
    monkeypatch.setattr(corpus_sense.ms, "decide", _fake_decide({3}, set()))  # o corpus mal define o termo
    assert corpus_sense.build("Proéxis", _items(12), "Def.")["glossaryCheck"]["status"] == "unchecked"
    assert "glossaryCheck" not in corpus_sense.build("Proéxis", _items(12))
    assert corpus_sense.sense_text(cs).startswith("[LO, p. ")


def test_corpus_sense_asks_for_canonical_definition_and_puts_heading_first(monkeypatch):
    """A pergunta exclui as associações («X é a essência de Y»); a abertura «Definição.» vem primeiro."""
    q = corpus_sense._def_q("Cosmoética")
    assert "DEFINIÇÃO CANÔNICA" in q and "essência da Higiene Consciencial" in q and "CARACTERIZA" not in q
    items = _items(10)
    items[6]["text"] = "**Definição.** O conceito é a especialidade que estuda o tema, com texto suficiente."
    monkeypatch.setattr(corpus_sense.ms, "decide", _fake_decide({2, 6, 8}, set()))
    cs = corpus_sense.build("Proéxis", items)
    assert cs["items"][0]["page"] == "6" and cs["definers"] == 3
    assert not corpus_sense._def_head("**Cosmoética.** A Cosmoética é a essência da Higiene Consciencial.")


def test_card_shows_only_the_primary_glossary_definition():
    from app.research import glossary_primary

    ctx = glossary.admit(_ctx("Termo", "Definição principal."), "canonical")
    ctx["definitions"].append({"id": "alt", "text": "Definição alternativa.", "citation": "Outro · p. 2",
                               "source": {"work_title": "Outra obra", "page": "2"}})
    assert glossary_primary(ctx) == {"text": "Definição principal.", "source": "Obra — Autora",
                                     "citation": "Autora · Obra · p. 1"}
    assert "Definição alternativa." in glossary.cited_context(ctx)  # a alternativa segue para a base
    full = glossary.admit(_ctx("Termo", "Texto da entrada.", kind="ia"), "full")
    assert glossary_primary(full)["text"] == "Texto da entrada."
    assert glossary_primary({}) is None


def test_corpus_sense_candidates_cap_and_semantic_fill(monkeypatch):
    """Lê a base de entrada (sem busca própria, 1.4.197); a semântica da pesquisa só completa o termo raro."""
    rows = [{"sourceId": "lo", "row": i, "page": str(i), "title": "", "score": 1, "text": f"Texto diferente número {i} " * 3}
            for i in range(250)]
    monkeypatch.setattr(corpus_sense.ms, "occurrences_multi", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    called = []
    out = corpus_sense.candidates("x", ["lo"], {"lo": "LO"}, lambda: called.append(1) or {}, found=rows)
    assert len(out) == corpus_sense.POOL and not called  # léxica farta: a semântica não é chamada
    sem = {"groups": [{"matches": [{"index_id": "dac", "text": f"Semântico {i} " * 6, "score": 0.5} for i in range(3)]}]}
    out = corpus_sense.candidates("x", ["lo"], {"lo": "LO"}, lambda: sem, found=rows[:5])
    assert len(out) == 8 and out[-1]["via"] == "semantic"
    assert len(corpus_sense.candidates("x", ["lo"], {"lo": "LO"}, lambda: sem)) == 3  # sem a léxica: só a semântica


def test_review_list(tmp_path, monkeypatch):
    monkeypatch.setattr(glossary, "REVIEW_PATH", tmp_path / "r.json")
    glossary.review_add({"term": "a", "matchedTerm": "A", "kind": "ia", "context": "def", "checked": 9, "support": 0})
    glossary.review_add({"term": "a2", "matchedTerm": "A", "kind": "ia", "context": "def2", "checked": 9, "support": 1})
    items = glossary.review_list()
    assert len(items) == 1 and items[0]["context"] == "def2"
    assert "entrada do glossário" in glossary.review_csv()


def test_canonical_requires_literal_proof_even_for_old_canonical_label(monkeypatch):
    ctx = {"has_cons_meaning": True, "matched_term": "Termo", "context": "Síntese antiga"}
    assert not glossary.usable(glossary.admit(ctx, "canonical"))
    assert glossary.usable(glossary.admit(ctx, "full"))
    forged = _ctx("Termo")
    forged["context"] = "Outro texto"
    assert not glossary.literal_verified(forged)


def test_literal_context_is_citable_with_authorship():
    from app.citations import CitationBank
    bank = CitationBank()
    ctx = glossary.admit(_ctx("Termo"), "canonical")
    text = glossary.cited_context(ctx, bank)
    assert "[T1]" in text and "Autora" in text
    assert bank.get("T1")["provenance"]["author"] == "Autora"


def test_distinct_ec_fields_and_quote_spans_do_not_share_a_citation():
    from app.citations import CitationBank
    from copy import deepcopy
    bank = CitationBank()
    first = _ctx('Termo', 'Primeiro texto.')
    first['definitions'][0]['source'].update(source_id='ec', record_index=10,
        storage='sqlite_field', unit_id='ec-supp:10:frase_enfatica', field='frase_enfatica')
    second = deepcopy(first)
    second.update(context='Segundo texto.')
    second['definitions'][0].update(id='second', text='Segundo texto.')
    second['definitions'][0]['source'].update(unit_id='ec-supp:10:argumentologia', field='argumentologia')
    assert '[T1]' in glossary.cited_context(first, bank)
    assert '[T2]' in glossary.cited_context(second, bank)
    assert bank.get('T1')['text']=='Primeiro texto.' and bank.get('T2')['text']=='Segundo texto.'
    assert '[T1]' in glossary.cited_context(first, bank)


def test_distinct_excerpts_of_same_ndjson_record_keep_their_own_text():
    from app.citations import CitationBank
    from copy import deepcopy
    bank=CitationBank()
    first=_ctx('Termo', 'Primeira frase.')
    first['definitions'][0].update(source_passage='Primeira frase. Segunda frase.',quote_start=0,quote_end=15)
    first['definitions'][0]['source'].update(source_id='lo',record_index=5)
    second=deepcopy(first)
    second.update(context='Segunda frase.')
    second['definitions'][0].update(text='Segunda frase.',quote_start=16,quote_end=30)
    assert '[T1]' in glossary.cited_context(first,bank)
    assert '[T2]' in glossary.cited_context(second,bank)
    assert bank.get('T2')['text']=='Segunda frase.'


def test_porteira_suggests_contextual_names_with_typed_first(monkeypatch):
    """No modo canônico, a entrada contextual (não conferida no corpus) aparece só como sugestão, sem a definição;
    o termo digitado segue como padrão. O sentido usado na pesquisa não muda."""
    ctx = _ctx("Sursum Conscientia", "Saudação extrafísica.", kind="contextual")
    monkeypatch.setattr(speller.ms, "term_context", lambda t, **kw: ctx)
    g = speller.glossary_choice("sursum", mode="canonical")
    assert g["options"][0] == {"term": "Sursum Conscientia", "note": "", "recommended": True, "kind": "glossary",
                               "contextual": True}
    assert speller.glossary_choice("sursum", mode="full")["options"][0]["note"] == "Saudação extrafísica."
    monkeypatch.setattr(speller, "check", lambda t, st=None: {"term": t, "changed": False})
    monkeypatch.setattr(speller, "corpus_synonyms", lambda t, version="active", st=None: [])
    monkeypatch.setattr(speller, "multi_concepts", lambda t, version="active": None)
    monkeypatch.setattr(speller, "rank_choice", lambda c: c)
    out = speller.check_with_glossary("sursum", "canonical")
    assert out["glossary"]["typedFirst"] and out["glossary"]["typedReason"] == "contextual"
    assert not speller.check_with_glossary("sursum", "full")["glossary"].get("typedFirst")


def test_corpus_sense_candidates_skip_unscored_found(monkeypatch):
    """A busca booleana (nota 0, ordem do livro): as obras se alternam, sem busca própria (1.4.197)."""
    monkeypatch.setattr(corpus_sense.ms, "occurrences_multi", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    flat = ([{"sourceId": "lo", "score": 0, "text": f"Parágrafo {i} com cosmoética, texto suficiente para contar."}
             for i in range(5)]
            + [{"sourceId": "proj", "score": 0, "text": f"Projeciologia {i}: cosmoética, texto suficiente para contar."}
               for i in range(2)])
    items = corpus_sense.candidates("cosmoética", ["lo", "proj"], {}, found=flat)
    assert [it["indexId"] for it in items[:4]] == ["lo", "proj", "lo", "proj"] and len(items) == 7


def test_corpus_sense_candidates_nao_dependem_da_ordem_de_chegada_das_obras():
    """As buscas das obras chegam em qualquer ordem; os candidatos (e os empates de nota) seguem a ordem das obras."""
    def linhas(obra: str, nota: float) -> list[dict]:
        return [{"sourceId": obra, "score": nota, "row": k, "text": f"Parágrafo {k} da obra {obra}, com texto suficiente."}
                for k in range(3)]

    obras, rotulos = ["lo", "dac"], {"lo": "LO", "dac": "DAC"}
    for nota in (1.0, 0.0):  # empate de BM25 e a busca booleana (nota 0, revezamento das obras)
        a = corpus_sense.candidates("x", obras, rotulos, found=linhas("lo", nota) + linhas("dac", nota))
        b = corpus_sense.candidates("x", obras, rotulos, found=linhas("dac", nota) + linhas("lo", nota))
        assert [it["text"] for it in a] == [it["text"] for it in b]
        assert a[0]["indexId"] == "lo"
