"""Família léxica (aba Família Léxica): radical, prefixos com elisão, sufixos, árvore de derivação e locuções."""
from types import SimpleNamespace

from app import family, radicais
from app.thesaurus import hyphen, service
from app.thesaurus.thesaurus import Thesaurus


def _term(term, docs, forms=()):
    return {"term": term, "docs": docs, "origins": ["titulo"], "forms": [
        {"form": f, "kind": k, "docs": d} for k, f, d in forms]}


def _setup(monkeypatch):
    th = Thesaurus({
        "assedio": _term("Assédio", 400, [("variant", "assedios", 300), ("variant", "assediologia", 70),
                                          ("prefixed", "autoassedio", 30), ("compound", "assediadoras", 200),
                                          ("compound", "assedioextrafisico", 18)]),
        "assedialidade": _term("Assedialidade", 130),
        "desassedialidade": _term("Desassedialidade", 70),
        "autodesassedialidade": _term("Autodesassedialidade", 50),
        "megassediador": _term("Megassediador", 190),
        "assediador": _term("Assediador", 500),
        "assedio interconsciencial": _term("Assédio interconsciencial", 90),
        "consistencia": _term("Consistência", 80),
        "extrafisico": _term("Extrafísico", 900),  # a outra palavra da junção assédio + extrafísico
    })
    family._cache.clear()
    family._words = None
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(family, "_corpus_words", lambda root, word: [])  # sem o vocabulário do MainServer


def test_prefixes_with_elision():
    assert family.parse_prefixes("meg") == ["mega"]
    assert family.parse_prefixes("autodes") == ["auto", "des"]
    assert family.parse_prefixes("quadrinter") == ["quadri", "inter"]
    assert family.parse_prefixes("xyz") is None


def test_prefixes_with_doubled_consonant():
    # prefixo terminado em vogal + r/s: a consoante dobra (autorrecin, autossacrifício, megarrecexologia)
    assert family.parse_prefixes("autor", "recin") == ["auto"]
    assert family.parse_prefixes("autos", "sacrific") == ["auto"]
    assert family.parse_prefixes("automegar", "recex") == ["auto", "mega"]
    assert family.parse_prefixes("autor", "assed") is None  # sem r no radical, «autor» não é auto- (outra palavra)
    assert family.parse_prefixes("g", "recex") is None      # grecex: sigla de grupo + recéxis, segue composto


def test_doubled_consonant_family(monkeypatch):
    th = Thesaurus({
        "recin": _term("Recin", 275, [("variant", "recins", 108), ("variant", "recinologia", 81)]),
        "autorrecin": _term("Autorrecin", 19),
        "autorrecinologia": _term("Autorrecinologia", 39),
    })
    vocab = {"recin": 275, "recins": 108, "autorrecin": 19, "megarrecin": 12}
    stats = SimpleNamespace(
        vocab=lambda: vocab,
        words_with_prefix=lambda prefix: [word for word in vocab if word.startswith(prefix)],
    )
    monkeypatch.setattr(family, "_cache", {})
    monkeypatch.setattr(family, "_words", None)
    monkeypatch.setattr(family, "_vocab_cache", None)
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(service, "corpus_stats", lambda: stats)
    monkeypatch.setattr(hyphen, "table", lambda _th: {})
    by = {m["form"]: m for m in family.build("recin")["members"]}
    assert by["autorrecin"]["kind"] == "prefixo" and by["autorrecin"]["prefixes"] == ["auto"]
    assert by["autorrecinologia"]["prefixes"] == ["auto"] and by["autorrecinologia"]["suffix"] == "ologia"
    assert by["autorrecinologia"]["parent"] == "recinologia"
    assert by["megarrecin"]["fromCorpus"] and by["megarrecin"]["prefixes"] == ["mega"]
    assert not any(m["kind"] == "composto" for m in by.values())


def test_chained_suffixes_and_new_prefixes():
    base = {"is", "i", "iss", ""}
    assert family.classify_suffix("ibilidade", base) == "idade"            # recex-ibil-idade
    assert family.classify_suffix("aticologico", base) == "ologico"        # ressom-átic-ológico
    assert family.classify_suffix("iometrica", base) == "ico"              # consciênci-o-métr-ica
    assert family.classify_suffix("ificacao", base) == "cao"               # exempl-ific-a-ção
    assert family.classify_suffix("ocarmica", base) == "+"                 # grup-o-cármica: junção, não derivado
    assert family.parse_prefixes("in", "consc") == ["in"]
    assert family.parse_prefixes("ir", "real") == ["i"]                    # i + rr: irrealidade
    assert family.parse_prefixes("i", "matur") == ["i"]
    assert family.parse_prefixes("i", "dent") is None                      # «i» só diante de l, m, n, r
    assert family.parse_prefixes("sobre", "viv") == ["sobre"]


def test_compound_needs_another_word():
    vocab = ({"carma", "arbitrio", "somatica", "mental", "fisica"}, {"carm", "arbitri", "somatic", "fisic"})
    assert family.joins_word("", "ocarmica", vocab)                        # grup-o-cármica (de carma)
    assert family.joins_word("", "afisicamente", vocab)                    # extr-a-fisicamente (de física)
    assert family.joins_word("", "earbitrio", vocab)                       # livr-e-arbítrio
    assert family.joins_word("mental", "", vocab)                          # mental + soma
    assert not family.joins_word("", "eramento", vocab, "temperamento", "tempo")  # temperamento em Tempo
    assert family.joins_word("", "ocarmicas", ({"x"}, set()), "grupocarmicas", "grupo")  # começa por «grupo»
    assert family.joins_word("", "ossomatica", vocab)                      # energ-o-ssomática: s dobrado
    assert not family.joins_word("es", "", vocab)                          # estudo: «es» não é palavra


def test_root_and_suffixes():
    assert radicais.comum("assedio", ["assedios", "assediologia"]) == "assed"
    assert radicais.comum("proexis", ["proexologia", "proexista"]) == "proex"
    base = {"io", "i", "ios", ""}
    assert family.classify_suffix("ios", base) is None
    assert family.classify_suffix("ialidade", base) == "idade"
    assert family.classify_suffix("iadoras", base) == "dor"
    assert family.classify_suffix("ioextrafisico", base) == "+"


def test_build_family(monkeypatch):
    _setup(monkeypatch)
    out = family.build("assedio")
    by = {m["form"]: m for m in out["members"]}
    assert out["root"] == "assed" and out["rootDisplay"] == "asséd"
    assert by["assedio"]["head"] and by["assedio"]["term"] == "Assédio"
    assert by["megassediador"]["prefixes"] == ["mega"] and by["megassediador"]["parent"] == "assediador"
    assert by["autodesassedialidade"]["parent"] == "desassedialidade"
    assert by["desassedialidade"]["parent"] == "assedialidade"
    assert by["autoassedio"]["term"] == "autoassédio"  # o acento da cabeça depois do prefixo
    assert "assedioextrafisico" in by and by["assedioextrafisico"]["kind"] == "composto"
    assert "consistencia" not in by
    assert out["lineage"] == ["assedio", "assedialidade", "desassedialidade", "autodesassedialidade"]
    assert [p["term"] for p in out["phrases"]] == ["Assédio interconsciencial"]
    assert {b["label"] for b in out["prefixes"]} >= {"mega-", "auto-", "des-"}
    assert out["heat"] is None  # sem obras escolhidas


def test_unknown_term(monkeypatch):
    _setup(monkeypatch)
    assert family.build("xyzzy")["found"] is False


def test_prefixed_head_resolves_true_root(monkeypatch):
    th = Thesaurus({
        "organizacao": _term("Organização", 600, [("variant", "organizacoes", 250), ("prefixed", "autorganizacao", 20)]),
        "autorganizacao": _term("Autorganização", 30),
        "organizador": _term("Organizador", 180),
        "organizacional": _term("Organizacional", 90),
        "desorganizacao": _term("Desorganização", 80),
        "autoorganizacao": _term("Autoorganização", 25),
        "autorganizaciologia": _term("Autorganizaciologia", 12),
        "assedio": _term("Assédio", 400),
        "desassedio": _term("Desassédio", 120),
        "autodesassedio": _term("Autodesassédio", 25),
    })
    family._cache.clear()
    family._words = None
    family._rev_pref_cache = None
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(family, "_corpus_words", lambda root, word: [])
    monkeypatch.setattr(family, "_vocab", lambda: (set(), set()))

    out = family.build("Autorganização")
    by = {m["form"]: m for m in out["members"]}
    assert out["root"] == "organiz"
    assert out["word"] == "organizacao"
    assert out["baseTerm"] == "Organização"
    assert by["autorganizacao"]["head"] and by["autorganizacao"]["prefixes"] == ["auto"]
    assert by["autorganizacao"]["parent"] == "organizacao"
    assert by["organizacao"]["parent"] is None
    assert {"organizador", "organizacional", "desorganizacao", "autoorganizacao"} <= set(by)
    assert {b["label"] for b in out["prefixes"]} >= {"auto-", "des-"}
    assert out["lineage"][0] == "organizacao"

    # prefixos empilhados: autodesassédio → desassédio → assédio
    out2 = family.build("Autodesassédio")
    assert out2["word"] == "assedio" and out2["root"] == "assed"
    assert {m["form"]: m["parent"] for m in out2["members"]}["autodesassedio"] == "desassedio"


def test_morph_base_avoids_opaque_false_positives(monkeypatch):
    th = Thesaurus({
        "contudo": _term("Contudo", 300), "tudo": _term("Tudo", 500),
        "contexto": _term("Contexto", 400), "texto": _term("Texto", 350),
        "procura": _term("Procura", 200), "cura": _term("Cura", 150),
        "projecao": _term("Projeção", 400),
        "paradigma": _term("Paradigma", 600),
        "unidade": _term("Unidade", 300), "idade": _term("Idade", 200),
        "interacao": _term("Interação", 250), "acao": _term("Ação", 450),
        "influencia": _term("Influência", 500), "fluencia": _term("Fluência", 8),
        "impacto": _term("Impacto", 300), "pacto": _term("Pacto", 12),
    })
    family._rev_pref_cache = None
    for w in ("contudo", "contexto", "procura", "projecao", "paradigma", "unidade", "interacao", "influencia", "impacto"):
        assert family.morph_base(w, th) == w


def test_morph_base_secondary_fallback(monkeypatch):
    th = Thesaurus({
        "autorganizada": _term("Autorganizada", 20),
        "organizacao": _term("Organização", 150),
    })
    family._cache.clear()
    family._words = None
    family._rev_pref_cache = None
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(family, "_corpus_words", lambda root, word: [])
    monkeypatch.setattr(family, "_vocab", lambda: (set(), set()))

    out = family.build("autorganizada")
    assert out["word"] == "organizacao" and out["root"] == "organiz"


def test_locucao_escolhe_palavra_especifica_e_evita_substantivo_generico(monkeypatch):
    th = Thesaurus({
        "curso intermissivo": _term("Curso Intermissivo", 444),
        "curso": _term("Curso", 2100, [("prefixed", "recurso", 1900), ("prefixed", "discurso", 800)]),
        "intermissivo": _term("Intermissivo", 900),
        "intermissivista": _term("Intermissivista", 949),
        "intermissiologia": _term("Intermissiologia", 167),
        "comunidade extrafisica": _term("Comunidade Extrafísica", 320),
        "comunidade": _term("Comunidade", 600),
        "extrafisica": _term("Extrafísica", 4500),
        "dupla evolutiva": _term("Dupla Evolutiva", 510),
        "dupla": _term("Dupla", 1200),
        "evolutiva": _term("Evolutiva", 5200),
    })
    family._cache.clear()
    family._words = None
    family._rev_pref_cache = None
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(family, "_corpus_words", lambda root, word: [])
    monkeypatch.setattr(family, "_vocab", lambda: (set(), set()))

    ci = family.build("Curso Intermissivo")
    assert ci["found"] is True
    assert ci["word"] == "intermissivo" and ci["root"] == "intermiss"
    forms = {m["form"] for m in ci["members"]}
    assert {"intermissivista", "intermissiologia"} <= forms
    assert forms.isdisjoint({"recurso", "discurso"})

    com = family.build("Comunidade Extrafísica")
    assert com["word"] == "comunidade"

    dupla = family.build("Dupla Evolutiva")
    assert dupla["found"] is True
    assert dupla["members"] == []
