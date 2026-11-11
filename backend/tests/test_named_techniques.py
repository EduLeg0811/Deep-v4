"""1.4.161: locuções com numeral («técnica das 3 cadeiras») na Neologia e as técnicas nomeadas na Paratecnologia."""
from app import neology, sistematizacao

T45 = "resolvo redigir, no momento, a *técnica das 3 cadeiras* que emprego com frequência."
T7 = "Sento na *primeira cadeira,* ou seja, recosto-me no sofá e relaxo, empregando as 3 cadeiras."
FORMS = ["cadeira", "cadeiras"]


def test_locution_keeps_the_numeral():
    loc = neology.extract_locutions([T45], FORMS)
    assert "tecnica das 3 cadeiras" in loc
    assert "tecnica das cadeiras" not in loc


def test_locution_found_in_the_texts_and_numeral_words_merge():
    texts = [T45, "a técnica das três cadeiras organiza a escrita."]
    hits = neology.hits_index([("T1", texts[0]), ("T2", texts[1])])
    out = neology.locutions("cadeira", FORMS, None, [], texts, hits)
    items = [i for g in out["groups"] for i in g["items"]]
    assert [(i["form"], i["hits"], i["group"]) for i in items] == [("técnica das 3 cadeiras", ["T1", "T2"], "tecnicas")]


def test_digits_are_not_content_words():
    loc = neology.extract_locutions(["Os 2023 registros da cadeira elétrica"], FORMS)
    assert not any("2023" in k for k in loc)


def test_num_variants():
    assert neology.num_variants("técnica das 3 cadeiras") == ["técnica das 3 cadeiras", "técnica das três cadeiras"]
    assert neology.num_variants("cadeira elétrica") == ["cadeira elétrica"]


def _e(i, text, number, title="Grafopensenologia", score=5.0):
    return {"item": {"id": f"T{i}", "text": text, "indexId": "dac", "title": title, "number": str(number)}, "score": score}


def test_named_techniques_with_neighbors():
    ents = [_e(1, T45, 2264), _e(2, "Sento-me na segunda cadeira, à mesa.", 2266), _e(3, T7, 2265),
            _e(4, "Cadeira giratória no laboratório.", 2266, title="Outro"), _e(5, "A cadeira fica no canto.", 9000)]
    techs = sistematizacao.named_techniques("cadeira", ents)
    assert [(f, [e["item"]["id"] for e in es]) for f, es in techs] == [("técnica das 3 cadeiras", ["T1", "T3", "T2"])]


def test_with_techniques_puts_them_first_without_repeating():
    ents = [_e(i, f"texto {i}", i) for i in range(1, 25)]
    group = ents[2:22]
    out = sistematizacao.with_techniques(group, [("técnica x", [ents[20], ents[0]])])
    assert out[:2] == [ents[20], ents[0]]
    assert len(out) == sistematizacao.SECTION_MAX
    assert len({id(e) for e in out}) == len(out)


def test_multiword_term_has_no_named_techniques():
    assert sistematizacao.named_techniques("cadeira elétrica", [_e(1, T45, 1)]) == []


def test_write_technique_item(monkeypatch):
    import json
    seen = []
    monkeypatch.setattr(sistematizacao.ms, "llm", lambda s, u, **k: seen.append(u) or json.dumps(
        {"tipo": "orientacao", "sintese": "técnica das 3 cadeiras.", "texto": "Senta-se em três cadeiras."}))
    ents = [{**_e(1, T45, 2264), "source": "Projeciologia"}, {**_e(2, "Sento-me na segunda cadeira, à mesa.", 2266), "source": "Projeciologia"}]
    it = sistematizacao.write_technique("técnica das 3 cadeiras", ents, "cadeira", "", {}, [], None, "off")
    assert it == {"kind": "orientacao", "text": "Senta-se em três cadeiras.", "head": "Técnica das 3 cadeiras"}
    assert "«técnica das 3 cadeiras»" in seen[0] and "segunda cadeira" in seen[0]
    assert sistematizacao.write_technique("x", [], "cadeira", "", {}, [], None, "off") is None


def test_dossie_prompts_carry_the_named_techniques():
    from app.prompts import dossie_part_user, dossie_user
    t = ["técnica das 3 cadeiras"]
    assert "«técnica das 3 cadeiras»" in dossie_user("cadeira", techs=t)
    assert "«técnica das 3 cadeiras»" in dossie_part_user("cadeira", 2, "x", techs=t)  # Contextos
    assert "técnica das 3 cadeiras" not in dossie_part_user("cadeira", 1, "x", techs=t)
    assert "TÉCNICAS NOMEADAS" not in dossie_user("cadeira")


def test_synonyms_read_corpus_excerpts(monkeypatch):
    import json
    from app import rare
    seen = []
    monkeypatch.setattr(rare.ms, "llm", lambda s, u, **k: seen.append(u) or json.dumps(
        {"termos": [{"termo": "recéxis", "motivo": "forma curta"}]}))
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {f: 5 for f in forms})
    out = rare.synonyms("técnica da recéxis", "", ["ec"], ["técnica da recéxis"], excerpts=["A recéxis, ou reciclagem existencial."])
    assert out == [{"form": "recéxis", "reason": "forma curta", "docs": 5}]
    assert "TRECHOS DO CORPUS" in seen[0] and "ou reciclagem existencial" in seen[0]
