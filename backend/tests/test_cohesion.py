"""Várias palavras: o corpus diz se são uma locução, conceitos que só andam juntos ou caso ambíguo (compound.classify)."""
from app import compound, speller

from .test_compound import FakeTh

# parágrafos por consulta, nas obras pedidas (números do LO e do DAC)
COUNTS = {
    '"personalidade antigargalo"': 6, "personalidade & antigargalo": 6,
    '"tenepes ofiex"': 3, "Tenepes & Ofiex": 25, "tenepes & ofiex": 25, "Tenepes": 304, "Ofiex": 122,
    '"amparador assédio"': 0, "Amparador & Assédio": 1,
    '"consciência evolutiva"': 2, "consciência & evolutiva": 5,
}


class Th(FakeTh):
    terms = {"tenepes": {"term": "Tenepes"}, "ofiex": {"term": "Ofiex"}, "amparador": {"term": "Amparador"},
             "assedio": {"term": "Assédio"}, "conscienceses": {"term": "Consciençês"}}

    def resolve(self, k):
        return "conscienceses" if k == "consciencial" else k if k in self.terms else None


def _fake(monkeypatch):
    from app.thesaurus import service

    monkeypatch.setattr(service, "current", lambda: Th())
    monkeypatch.setattr(compound.ms, "term_context", lambda t: {"has_cons_meaning": False})
    monkeypatch.setattr(compound, "count", lambda q, sid: COUNTS.get(q, 0))


def test_locucao_conceitos_e_ambiguo(monkeypatch):
    _fake(monkeypatch)
    loc = compound.classify("personalidade antigargalo", ["lo"])
    assert loc["kind"] == "locution" and loc["cohesion"] == 1.0 and not loc["concepts"]
    two = compound.classify("tenepes ofiex", ["lo"])
    assert two["kind"] == "concepts" and two["concepts"] and two["phrase"] == 3 and two["together"] == 25
    assert [p["docs"] for p in two["parts"]] == [304, 122]
    rare = compound.classify("amparador assédio", ["lo"])
    assert rare["kind"] == "concepts" and rare["sparse"]  # 1 parágrafo: pouca base para a relação
    mid = compound.classify("consciência evolutiva", ["lo"])
    assert mid["kind"] == "ambiguous"  # 2 de 5: a porteira pergunta
    assert compound.classify("Tenepes", ["lo"]) is None  # uma palavra só


def test_conceito_precisa_estar_escrito_na_frase(monkeypatch):
    _fake(monkeypatch)
    # «consciencial» resolve para a cabeça «Consciençês», que não está na frase: não vira composta
    assert compound._thesaurus_parts("tenepes consciencial") is None
    assert compound._thesaurus_parts("tenepes ofiex") == ["Tenepes", "Ofiex"]


def test_locucao_nao_vira_composta(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setattr(Th, "terms", {**Th.terms, "personalidade": {"term": "Personalidade"},
                                      "antigargalo": {"term": "Antigargalo"}})
    monkeypatch.setitem(COUNTS, "Personalidade & Antigargalo", 6)
    assert compound.compound_parts("personalidade antigargalo", ["lo"]) is None  # a frase é o conceito
    assert compound.compound_parts("tenepes ofiex", ["lo"]) == ["Tenepes", "Ofiex"]


def test_porteira_pergunta_sem_conector(monkeypatch):
    monkeypatch.setattr(speller, "check", lambda t, st=None: {"term": t, "original": t, "changed": False, "reason": ""})
    monkeypatch.setattr(speller, "presence", lambda t, s: {"docs": 3, "corpus": 3})
    monkeypatch.setattr(speller, "corpus_synonyms", lambda t, v="active", st=None: [])
    monkeypatch.setattr(speller, "glossary_choice", lambda *a: None)
    monkeypatch.setattr(speller, "multi_concepts", lambda t, v="active": None)
    coh = {"kind": "concepts", "concepts": True, "phrase": 3, "together": 25, "cohesion": 0.12, "sparse": False,
           "parts": [{"term": "Tenepes", "docs": 304}, {"term": "Ofiex", "docs": 122}]}
    monkeypatch.setattr(speller, "cohesion_of", lambda t, s, p: coh)
    out = speller.check_with_glossary("tenepes ofiex", sources=["lo"])
    assert out["multi"] == {"parts": ["Tenepes", "Ofiex"], "cohesion": coh, "joined": True}
    monkeypatch.setattr(speller, "cohesion_of", lambda t, s, p: {**coh, "kind": "locution"})
    assert speller.check_with_glossary("tenepes ofiex", sources=["lo"])["multi"] is None  # locução: um termo só


def test_flexoes_da_locucao_vem_do_corpus(monkeypatch):
    texts = ["As conscins lúcidas sabem.", "A conscin lúcida age.", "Conscins lucidas também.", "A lucidez da conscin."]
    monkeypatch.setattr(compound.ms, "boolean_search", lambda q, sid, n: {"results": [{"text": t} for t in texts]})
    monkeypatch.setattr(compound, "count", lambda q, sid: 57 if "conscins" in q else 0)
    # a forma do próprio termo sai; a grafia sem acento junta-se à acentuada; «lucidez» não é flexão de «lúcida»
    assert compound.locution_forms("conscin lúcida", ["lo"]) == ["conscins lúcidas"]
    assert compound.locution_forms("Tenepes", ["lo"]) == []


def test_entrada_mista_vira_unidades(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setattr(Th, "terms", {**Th.terms, "projecao consciente": {"term": "Projeção Consciente"}})
    assert compound._segment("projeção consciente tenepes", ["lo"]) == ["projeção consciente", "tenepes"]
    assert compound._segment("tenepes ofiex amparador", ["lo"]) == ["tenepes", "ofiex", "amparador"]
    assert compound._segment("tenepes ofiex", ["lo"]) is None  # duas palavras: não é caso de divisão


def test_grafia_do_corpus_na_lista_do_auto(monkeypatch):
    rows = [{"text": "Os assédios cessam."}, {"text": "Muitos assédios."}]
    monkeypatch.setattr(speller.ms, "occurrences", lambda form, sid, n, o: {"results": rows if form == "assedios" else []})
    assert speller.corpus_spellings(["assedios", "assediologia"], ["lo"]) == {"assedios": "assédios"}


def test_locucao_pela_estrutura_de_preposicao(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setitem(COUNTS, '"livro dos credores"', 13)
    monkeypatch.setitem(COUNTS, "livro & credores", 29)
    # 13 de 29 (0,448) ficava «ambíguo» pelo corte de 0,45; com «X dos Y», a estrutura já é de locução
    out = compound.classify("livro dos credores", ["lo"])
    assert out["kind"] == "locution" and out.get("linked") and not out.get("borderline")
    assert compound._linked("código pessoal de cosmoética") and not compound._linked("tenepes e ofiex")


def test_fronteira_marca_borderline(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setitem(COUNTS, '"tenepes ofiex"', 13)
    monkeypatch.setitem(COUNTS, "Tenepes & Ofiex", 28)  # 0,464: locução por pouco
    out = compound.classify("tenepes ofiex", ["lo"])
    assert out["kind"] == "locution" and out["borderline"]


def test_expressoes_irmas_do_corpus(monkeypatch):
    texts = ["A Enciclopédia dos Credores e o livro dos credores.", "Enciclopédia dos Credores Pessoais.",
             "Fiz a Enciclopédia dos Credores.", "A lista de credores evolutivos.", "Os credores evolutivos.",
             "Credores evolutivos.", "Uma lista de credores.", "Na lista de credores."]
    monkeypatch.setattr(compound, "count", lambda q, sid: {"livro": 800, "credores": 120}.get(q, 0))
    monkeypatch.setattr(compound.ms, "boolean_search", lambda q, sid, n: {"results": [{"text": t} for t in texts]})
    got = compound.sister_phrases("livro dos credores", ["lo"])
    assert got[0] == {"term": "Enciclopédia dos Credores", "kind": "sister", "docs": 3}
    assert {"term": "lista de credores", "kind": "sister", "docs": 3} in got
    assert any(x["kind"] == "qualified" and x["term"].lower() == "credores evolutivos" for x in got)
    assert all(x["term"].lower() != "livro dos credores" for x in got)  # a própria locução fica fora
