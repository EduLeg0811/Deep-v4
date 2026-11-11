"""1.4.152: o card Definologia em itens: a síntese e só o trecho que define o termo."""
from app import neology


def _data():
    return {"definitions": [
        {"text": "**Definologia.** A *Cosmoética Formal* é a moral cósmica, multidimensional. Outra frase."},
        {"text": "**Cosmoética.** A Cosmoética é o conjunto de valores que regulam a conduta. Segunda frase."},
    ]}


def test_ai_excerpt_must_be_literal():
    d = _data()
    neology.apply_glosses(d, {"items": {}, "defs": {
        "D1": {"sintese": "moral cósmica formal", "trecho": "A Cosmoética Formal é a moral cósmica, multidimensional"},
        "D2": {"sintese": "Conjunto de valores", "trecho": "A Cosmoética é um código inventado pela IA"}}}, ["cosmoética"])
    a, b = d["definitions"]
    assert a["synth"] == "Moral cósmica formal" and a["excerpt"].startswith("A Cosmoética Formal é a moral")
    # o trecho que não está no parágrafo é trocado pela primeira frase com o termo (sem o título «Cosmoética.»)
    assert b["synth"] == "Conjunto de valores" and b["excerpt"] == "A Cosmoética é o conjunto de valores que regulam a conduta."


def test_without_ai_only_the_excerpt():
    d = _data()
    neology.apply_defs(d, {}, ["cosmoética"])
    assert all("synth" not in x for x in d["definitions"])
    assert d["definitions"][0]["excerpt"].startswith("A Cosmoética Formal é")


def test_legacy_gloss_dict_still_applies():
    d = {"spellings": [{"form": "cosmoéticas"}]}
    neology.apply_glosses(d, {"cosmoeticas": "plural de cosmoética"})
    assert d["spellings"][0]["gloss"] == "plural de cosmoética"


def test_associated_terms_skip_what_neologia_shows(monkeypatch):
    """1.4.155: os derivados, as locuções e as formas da Neologia saem dos candidatos antes da IA."""
    import json
    from app import associations, rerank
    cands = [{"key": k, "term": k, "cooccurrences": 9, "corpusTotal": 50, "kinds": ["família"], "snippet": "", "score": s}
             for k, s in (("anticosmoetica", 9), ("etica", 8), ("cosmoeticologia", 7))]
    monkeypatch.setattr(associations, "rank_candidates", lambda *a, **k: {
        "scope": "base canônica da pesquisa", "paragraphs": 10, "candidates": list(cands), "hitRefs": {}})
    monkeypatch.setattr(rerank, "parallel", lambda *fs: ({"canonical": {}, "aliases": {}}, {}))
    seen = {}

    def llm(system, user, **k):
        seen["user"] = user
        return json.dumps({"itens": [{"termo": "etica", "descricao": "reflexão sobre a moral"}]})
    monkeypatch.setattr(associations.ms, "llm", llm)
    out = associations.associated_terms("cosmoética", [], [], model="m", effort="low",
                                        exclude={"anticosmoetica", "cosmoeticologia"})
    assert "anticosmoetica" not in seen["user"] and "cosmoeticologia" not in seen["user"] and "etica" in seen["user"]
    assert "cosmoeticologia" not in (out.get("contentMore") or out.get("more") or "")
