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
    monkeypatch.setattr(compound, "_all_ids", lambda: ["lo"])
    monkeypatch.setattr(compound, "unit_forms", lambda t: [])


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


def test_a_locucao_conta_com_as_suas_formas_e_no_corpus_todo(monkeypatch):
    """«recuperação de cons»: o corpus escreve mais «recuperação dos cons»; nas obras marcadas a frase digitada é rara
    (18 de 182), mas a coesão da locução, contadas as formas no corpus todo, é de unidade."""
    _fake(monkeypatch)
    monkeypatch.setattr(compound, "_all_ids", lambda: ["lo", "dac"])
    monkeypatch.setattr(compound, "unit_forms", lambda t: ["recuperação dos cons", "recuperações de cons"])
    frase = '"recuperação de cons" | "recuperação dos cons" | "recuperações de cons"'
    nas_obras = {frase: 138, "Recuperação & Cons": 182, '"recuperação de cons"': 18}
    no_corpus = {frase: 301, "Recuperação & Cons": 362}
    monkeypatch.setattr(compound, "count", lambda q, sid: (nas_obras if sid == "lo" else no_corpus).get(q, 0)
                        - (nas_obras.get(q, 0) if sid == "dac" else 0))
    out = compound._cohesion("recuperação de cons", ["Recuperação", "Cons"], ["lo"])
    assert out["kind"] == "locution" and not out.get("borderline")
    assert (out["phrase"], out["together"]) == (138, 182)  # as obras marcadas, para a tela
    assert out["corpus"] == {"phrase": 301, "together": 362} and out["cohesion"] == 0.831
    assert out["forms"] == ["recuperação dos cons", "recuperações de cons"]


def test_flexoes_da_locucao_trocam_a_preposicao(monkeypatch):
    texts = ["A recuperação dos cons magnos.", "Recuperação de cons.", "As recuperações de cons.", "Recuperar os cons."]
    monkeypatch.setattr(compound.ms, "boolean_search", lambda q, sid, n: {"results": [{"text": t} for t in texts]})
    monkeypatch.setattr(compound, "count", lambda q, sid: 5)
    got = compound.locution_forms("recuperação de cons", ["lo"])
    assert "recuperação dos cons" in got and "recuperações de cons" in got
    assert all("recuperar" not in f for f in got)


def test_flexao_da_locucao_aceita_a_preposicao_com_artigo():
    from app.textutil import is_inflection

    assert is_inflection("recuperação de cons", "recuperação dos cons")
    assert is_inflection("livro dos credores", "livros de credores")
    assert not is_inflection("de", "dos")  # palavra solta não é locução
    assert not is_inflection("recuperação de cons", "recuperação com cons")


def test_presuncao_de_unidade(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setitem(COUNTS, '"tenepes ofiex"', 5)
    monkeypatch.setitem(COUNTS, "Tenepes & Ofiex", 20)  # 0,25: faixa do meio
    assert compound.classify("tenepes ofiex", ["lo"])["kind"] == "ambiguous"
    # um termo do glossário contém a frase inteira: é nome no corpus
    monkeypatch.setattr(compound.ms, "term_context", lambda t: {"matched_term": "Efeito da Tenepes Ofiex"})
    out = compound.classify("tenepes ofiex", ["lo"])
    assert out["kind"] == "locution" and out["attested"] == "Efeito da Tenepes Ofiex" and not out.get("borderline")
    monkeypatch.setattr(compound.ms, "term_context", lambda t: {"matched_term": "Tenepes"})
    monkeypatch.setitem(COUNTS, '"tenepes ofiex"', 45)
    monkeypatch.setitem(COUNTS, "Tenepes & Ofiex", 180)  # 45 parágrafos: uso corrente
    assert compound.classify("tenepes ofiex", ["lo"])["kind"] == "locution"


def test_fragmentos_e_unidade_da_locucao():
    t = "recuperação de cons"
    assert compound.is_fragment(t, "recuperados") and compound.is_fragment(t, "cons")
    assert not compound.is_fragment(t, "retrocognição")  # outro conceito: a triagem decide
    assert not compound.is_fragment(t, "recuperação da lucidez")  # expressão, não pedaço
    assert compound.contains_unit(t, "recuperar os megacons")
    assert not compound.contains_unit(t, "período de recuperação")
    assert compound.unit_only(t, ["recupera", "recuperação dos cons", "retomada da lucidez"]) == [
        "recuperação dos cons", "retomada da lucidez"]
    assert not compound.is_fragment("tenepes", "tenepes")  # uma palavra só não é locução


def test_familia_da_locucao_por_expressoes(monkeypatch):
    texts = ["A recuperação dos cons magnos.", "Recuperar os cons exige esforço.", "A recuperação dos megacons.",
             "Recuperados pela exteriorização de energias.", "O período de recuperação dos cons magnos.",
             "Recuperar os cons é possível.", "A recuperação de cons."]
    monkeypatch.setattr(compound, "concept_forms", lambda w: ["cons", "megacons"] if w == "cons" else [])
    monkeypatch.setattr(compound.ms, "boolean_search", lambda q, sid, n: {"results": [{"text": t} for t in texts]})
    monkeypatch.setattr(compound, "count", lambda q, sid: 3)
    got = [x["form"] for x in compound.locution_family("recuperação de cons", ["lo"])]
    assert "recuperação dos cons magnos" in got and "recuperar os cons" in got and "recuperação dos megacons" in got
    assert all(" " in f for f in got)  # nenhuma palavra solta («recuperados»)
    assert "recuperação de cons" not in got and "recuperação dos cons" not in got  # a própria e as flexões: o núcleo


def test_pesquisa_da_locucao_sem_pedacos():
    from app.run_lexical import LexicalSteps

    class Run(LexicalSteps):
        def __init__(self, locution):
            self.term, self.locution = "recuperação de cons", locution

    forms = ["recuperar os cons", "recuperados", "período de recuperação", "retomada da lucidez"]
    assert Run(True).unit_filter(forms) == ["recuperar os cons", "período de recuperação", "retomada da lucidez"]
    assert Run(True).unit_filter(forms, "familia") == ["recuperar os cons"]
    assert Run(False).unit_filter(forms) == forms


def test_sinonimos_da_locucao_leem_os_vizinhos(monkeypatch):
    import json

    from app import rare

    seen = {}

    def llm(system, user, **kw):
        seen["user"] = user
        return json.dumps({"termos": [{"termo": "retomada da lucidez", "motivo": "x"},
                                      {"termo": "recuperados", "motivo": "x"}]})

    monkeypatch.setattr(rare.ms, "llm", llm)
    monkeypatch.setattr(rare, "counts", lambda fs, s: {f: 3 for f in fs})
    got = rare.synonyms("recuperação de cons", "", ["lo"], [], neighbours=["A retomada da lucidez extrafísica."])
    assert "TRECHOS AFINS" in seen["user"] and "retomada da lucidez extrafísica" in seen["user"]
    assert [x["form"] for x in got] == ["retomada da lucidez"]  # o pedaço da locução sai


def test_termo_do_thesaurus_de_varias_palavras_e_locucao(monkeypatch):
    _fake(monkeypatch)
    monkeypatch.setattr(Th, "terms", {**Th.terms, "bagulho energetico": {"term": "Bagulho Energético"}})
    got = compound.reading("bagulho energético", ["lo"])
    assert got["locution"] and got["parts"] is None and got["cohesion"] is None
    assert not compound.reading("Tenepes", ["lo"])["locution"]
