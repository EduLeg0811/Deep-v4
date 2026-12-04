"""1.5.000: a família pelo radical na porteira (memorial seção 7.21; caso «decantação» × «decantar»), sem rede."""
from app import family, neology, radical, rare
from app.thesaurus import service
from app.thesaurus.thesaurus import Thesaurus


def _term(term, docs, forms=()):
    return {"term": term, "docs": docs, "origins": ["titulo"], "forms": [
        {"form": f, "kind": k, "docs": d} for k, f, d in forms]}


def test_radical_pelo_sufixo_de_derivacao():
    assert family.root_of("decantacao", []) == "decant"  # antes, «decantac»: «decantar» ficava fora
    assert family.root_of("projecao", []) == "proje"  # o mínimo de letras: «proj» pegaria demais
    assert family.root_of("amparador", []) == "ampar"
    assert family.root_of("assedio", ["assedios", "assediologia"]) == "assed"  # como antes
    assert family.root_of("proexis", ["proexologia", "proexista"]) == "proex"
    assert family.derivational_root("mental") == ""  # «ment» é curto demais


def test_familia_le_o_vocabulario_do_corpus(monkeypatch):
    th = Thesaurus({"decantacao": _term("Decantação", 4, [("prefixed", "autodecantacao", 1)])})
    family._cache.clear()
    family._words = None
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(family, "_corpus_words", lambda root, word: [("decantar", 3), ("decantada", 6)])
    monkeypatch.setattr(family, "_vocab", lambda: (set(), set()))
    from app import contagens

    monkeypatch.setattr(contagens, "scoped_counts", lambda forms, srcs: {f: {"decantacao": 4, "decantar": 3,
                                                                             "decantada": 6, "autodecantacao": 1}.get(f, 0)
                                                                         for f in forms})
    from app.thesaurus import hyphen

    monkeypatch.setattr(hyphen, "rejoin", lambda forms, th: {})
    monkeypatch.setattr(hyphen, "table", lambda th: {})
    f = family.build("decantação", ["lo"])
    assert f["root"] == "decant"
    got = {m["form"]: m for m in f["members"]}
    assert got["decantar"]["fromCorpus"] and got["decantar"]["kind"] == "sufixo"
    assert "fromCorpus" not in got["autodecantacao"]
    # a Neologia não chama a palavra comum de neologismo; a prefixada que só o corpus conhece, sim
    fam = {"members": [{"form": "decantar", "kind": "sufixo", "docs": 3, "fromCorpus": True},
                       {"form": "interparacerebralidade", "kind": "prefixo", "docs": 1, "fromCorpus": True},
                       {"form": "autodecantacao", "kind": "prefixo", "docs": 1}]}
    assert [d["form"] for d in neology.derived("decantação", fam, {})] == ["interparacerebralidade", "autodecantacao"]


def test_lemas_juntam_as_flexoes_e_nao_o_latim():
    members = [{"form": "decantacao", "head": True, "docs": 4}, {"form": "decantada", "docs": 6, "fromCorpus": True},
               {"form": "decantados", "docs": 1, "fromCorpus": True}, {"form": "decantar", "docs": 3, "fromCorpus": True},
               {"form": "decantare", "docs": 1, "fromCorpus": True}, {"form": "decantacoes", "docs": 1},
               {"form": "autodecantacao", "docs": 1, "kind": "prefixo"}]
    got = {g["key"]: g for g in radical.lemmas("decantação", members)}
    assert got["decantada"]["variants"] == ["decantados"] and got["decantada"]["docs"] == 7
    assert "decantare" in got and got["decantar"]["variants"] == []  # latim: grupo próprio
    assert "decantacoes" not in got  # flexão do próprio termo: é do núcleo
    assert not got["autodecantacao"]["fromCorpus"]


def test_sentido_conferido_separa_o_homonimo(monkeypatch):
    groups = [{"form": "decantar", "key": "decantar", "fromCorpus": True},
              {"form": "decantada", "key": "decantada", "fromCorpus": True},
              {"form": "autodecantação", "key": "autodecantacao", "fromCorpus": False},
              {"form": "decantare", "key": "decantare", "fromCorpus": True}]
    snippets = {"decantar": ["Evoluir é decantar o paracérebro."], "decantada": ["a tão decantada maternidade"],
                "decantare": []}
    monkeypatch.setattr(radical, "_snippets", lambda form, term, srcs: snippets[form])
    asked = {}

    def decide(base, qs, **k):
        asked["base"], asked["qs"] = base, qs
        return [{"probability": 0.86}, {"probability": 0.0}]

    monkeypatch.setattr(radical.ms, "decide", decide)
    radical.check_sense("decantação", groups, ["lo"], "a decantação das parapatologias")
    assert [g["sense"] for g in groups] == ["same", "other", "same", "unknown"]
    assert "MESMO CAMPO DE IDEIA" in asked["qs"][0]["instructions"] and "homônimo" in asked["qs"][0]["instructions"] and "trecho de referência" in asked["base"]
    assert len(asked["qs"]) == 2  # o do tesauro não pergunta; o sem trecho fica «não conferido»
    assert groups[1]["snippet"] == "a tão decantada maternidade"  # o 1º trecho vai à porteira


def test_conferencia_le_dois_trechos_com_o_termo_junto_primeiro(monkeypatch):
    """1.5.033: um trecho só enganava a conferência; o que traz o termo junto vem primeiro."""
    rows = [{"text": "O cosmoetificador X de outro assunto."}, {"text": "Outro uso."},
            {"text": "A cosmoética pede o cosmoetificador lúcido."}]
    monkeypatch.setattr(radical.ms, "occurrences_multi", lambda form, srcs, n, order: {"results": rows})
    asked = {}

    def decide(base, qs, **k):
        asked["qs"] = qs
        return [{"probability": 0.9}]

    monkeypatch.setattr(radical.ms, "decide", decide)
    groups = [{"form": "cosmoetificador", "key": "cosmoetificador", "fromCorpus": True}]
    radical.check_sense("cosmoética", groups, ["lo"])
    text = asked["qs"][0]["instructions"]
    assert "1. «A cosmoética pede o cosmoetificador lúcido.»" in text and "2. «O cosmoetificador X" in text
    assert groups[0]["sense"] == "same"


def test_porteira_recebe_a_familia_pelo_radical(monkeypatch):
    monkeypatch.setattr(radical, "options", lambda term, srcs: {"root": "decant", "rootDisplay": "decant", "groups": [
        {"form": "decantar", "key": "decantar", "variants": [], "docs": 3, "sense": "same"},
        {"form": "decantada", "key": "decantada", "variants": ["decantados"], "docs": 7, "sense": "other",
         "snippet": "a tão decantada"},
        {"form": "autodecantação", "key": "autodecantacao", "variants": [], "docs": 1, "sense": "same"}]})
    forms = [{"form": "autodecantacao", "layer": "familia"}]
    got = rare._radical("decantação", ["lo"], {"decantacao", "autodecantacao"}, forms)
    assert got == {"radical": {"root": "decant", "rootDisplay": "decant"}}
    rad = [f for f in forms if f["layer"] == "radical"]
    assert [f["form"] for f in rad] == ["decantar", "decantada"]  # o que o Thesaurus já trouxe fica com ele
    assert rad[1]["sense"] == "other" and rad[1]["variants"] == ["decantados"] and rad[1]["snippet"]


def test_nota_das_formas_da_familia_na_base(monkeypatch):
    """1.5.001 (memorial seção 7.23): os cards ficam sabendo que «decantar» é a mesma ideia; a prefixada, da família."""
    import inspect

    from app import run_concept, run_multi

    monkeypatch.setattr(family, "_known_words", lambda: {})
    entries = [{"item": {"form": "decantar", "layer": "familia"}}, {"item": {"form": "decantar", "layer": "familia"}},
               {"item": {"form": "autodecantacao", "layer": "familia"}}, {"item": {"form": "decantação"}},
               {"item": {"form": "depuração", "layer": "sinonimos"}}]
    note = radical.family_note("decantação", entries)
    assert note.startswith("\n\nFORMAS DA MESMA FAMÍLIA NA BASE: «decantar» (2 parágrafos): a mesma ideia")
    assert "(1 parágrafo): da mesma família, com um prefixo" in note and "depuração" not in note
    assert radical.family_note("decantação", [{"item": {"form": "decantação"}}]) == ""
    assert "radical.family_note(term, chosen)" in inspect.getsource(run_concept)
    assert "self.concept_sense(" in inspect.getsource(run_multi)  # 1.6.006: o mesmo núcleo do sentido


def test_sentido_vai_ao_card_da_canonica():
    """1.5.003: o Sentido que os cards leram, as notas e quem o lê, gravados para a aba Canônica."""
    import inspect

    from app import run_concept, run_multi, sentido

    got = sentido.payload("A decantação…", ["corpus", "glossario"], [("irmas", ""), ("locucoes", "\n\nLOCUÇÕES…")])
    assert [o["label"] for o in got["origins"]] == ["dos parágrafos do corpus que definem o termo", "do glossário"]
    assert got["notes"] == [{"key": "locucoes", "label": "Locuções do termo", "text": "LOCUÇÕES…"}]
    assert {g["group"] for g in got["readers"]} == {"completo", "base", "nao"}
    assert "card = sentido.payload(" in inspect.getsource(run_concept)
    assert 'slot["sense"] = self.concept_sense(' in inspect.getsource(run_multi)


def test_lemmas_prioritizes_same_prefix_for_prefixed_term():
    members = [
        {"form": "autorganizacao", "term": "Autorganização", "head": True, "prefixes": ["auto"], "docs": 30},
        {"form": "autorganizaciologia", "term": "autorganizaciologia", "prefixes": ["auto"], "kind": "prefixo", "docs": 5},
        {"form": "autorganizada", "term": "autorganizada", "prefixes": ["auto"], "kind": "prefixo", "docs": 4, "fromCorpus": True},
        {"form": "organizador", "term": "organizador", "prefixes": [], "kind": "sufixo", "docs": 250},
        *[{"form": f"organizad{i}", "term": f"organizad{i}", "prefixes": [], "kind": "sufixo", "docs": 200 - i}
          for i in range(16)],
    ]
    got = radical.lemmas("Autorganização", members)
    keys = [g["key"] for g in got]
    assert keys[:2] == ["autorganizaciologia", "autorganizada"]


def test_nota_para_termo_prefixado(monkeypatch):
    th = Thesaurus({
        "organizacao": _term("Organização", 500),
        "autorganizacao": _term("Autorganização", 40),
    })
    family._rev_pref_cache = None
    monkeypatch.setattr(service, "current", lambda: th)
    monkeypatch.setattr(family, "_known_words", lambda: {})
    entries = [
        {"item": {"form": "autorganizada", "layer": "familia"}},
        {"item": {"form": "organizacao", "layer": "familia"}},
    ]
    note = radical.family_note("Autorganização", entries)
    assert "«autorganizada» (1 parágrafo): a mesma ideia de «Autorganização»" in note
    assert "«organização» (1 parágrafo): da mesma família" in note


def test_trecho_sem_a_forma_no_texto_nao_conta(monkeypatch):
    """1.5.033: a busca acha a forma também pelos metadados; o parágrafo sem ela no texto não é evidência."""
    rows = [{"text": "primeiro sentido."}, {"text": "Serenão: diamante polido."}]
    monkeypatch.setattr(radical.ms, "occurrences_multi", lambda form, srcs, n, order: {"results": rows})
    monkeypatch.setattr(radical.ms, "decide", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sem trecho, sem pergunta")))
    groups = [{"form": "autoconscienciometrológico", "key": "autoconscienciometrologico", "fromCorpus": True}]
    radical.check_sense("consciência", groups, ["lo"])
    assert groups[0]["sense"] == "unknown" and groups[0]["snippet"] == ""


def test_nota_das_locucoes_do_termo_na_base():
    """1.5.002 (memorial seção 7.26): a definição de «decantação de saberes» não é a de «decantação»."""
    import inspect

    from app import run_concept, run_multi

    keyed = [("T1", "**Definologia**. A *decantação de saberes* é o ato ou efeito de depurar, extrair ou selecionar "
                    "informações úteis."),
             ("T4", "**Decantação**. A teática é o caminho para a **decantação das parapatologias** da consciência."),
             ("T5", "Evoluir é, resumidamente, *decantar o paracérebro*."),
             ("T6", "A Projeciologia é subsidiada por outras Ciências *(decantação de saberes).*"),
             ("T9", "A teática é o caminho para a *decantação das parapatologias.*")]
    note = neology.locutions_note("decantação", keyed)
    assert note.startswith("\n\nLOCUÇÕES DO TERMO NA BASE: «decantação de saberes» (T1, T6); "
                           "«decantação das parapatologias» (T4, T9).")
    assert "não o termo sozinho" in note
    assert neology.locutions_note("decantação", [("T5", "Evoluir é decantar o paracérebro.")]) == ""
    assert neology.locutions_note("decantação de saberes", keyed) == ""
    assert "neology.locutions_note(term" in inspect.getsource(run_concept)
    assert "self.concept_sense(" in inspect.getsource(run_multi)


def test_prefixo_latino_opaco_exige_conferencia_de_sentido():
    # falsos cognatos latinos (re-curso, dis-curso, pre-cursor em raiz curta, con-curso) nunca ganham passe livre
    assert radical._needs_sense_check({"form": "recurso", "fromCorpus": False, "prefixes": ["re"]}, "curs") is True
    assert radical._needs_sense_check({"form": "discurso", "fromCorpus": False, "prefixes": ["dis"]}, "curs") is True
    assert radical._needs_sense_check({"form": "precursor", "fromCorpus": False, "prefixes": ["pre"]}, "curs") is True
    assert radical._needs_sense_check({"form": "concurso", "fromCorpus": False, "prefixes": ["con"]}, "curs") is True
    # prefixos neológicos transparentes sobre raiz específica seguem com passe livre no tesauro
    assert radical._needs_sense_check({"form": "autoproéxis", "fromCorpus": False, "prefixes": ["auto"]}, "proex") is False
    assert radical._needs_sense_check({"form": "intermissivista", "fromCorpus": False, "prefixes": []}, "intermiss") is False
    assert radical._needs_sense_check({"form": "preintermissiologia", "fromCorpus": False, "prefixes": ["pre"]}, "intermiss") is False
