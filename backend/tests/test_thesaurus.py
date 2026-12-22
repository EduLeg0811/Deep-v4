"""Funções puras do tesauro (sem MainServer)."""
from app.thesaurus import builder as b
from app.thesaurus.text import contains_form, normalize_for_match
from app.thesaurus.thesaurus import Thesaurus, sort_forms


def test_normalize_for_match():
    assert normalize_for_match("Cosmoética, Proéxis!") == "cosmoetica proexis"
    assert normalize_for_match("Ano-Base") == "ano base"


def test_contains_form_whole_word():
    assert contains_form("o estado vibracional forte", "estado vibracional")
    assert not contains_form("autoproexis", "proexis")
    assert contains_form("a proexis grupal", "proexis")


def test_acronym_fits_and_plausible():
    assert b._acronym_fits("ev", ["estado", "vibracional"])
    assert not b._acronym_fits("ev", ["vibracional", "estado"])
    assert b._acronym_fits("tenepes", ["tarefa", "energetica", "pessoal"])
    assert not b._plausible_acronym("proexis", ["pro", "exis"])
    assert b._plausible_acronym("ev", ["estado", "vibracional"])


def test_mine_acronyms_both_formats():
    assert ("ev", "estado vibracional") in b.mine_acronyms("O estado vibracional (EV) é útil.")
    assert ("ev", "estado vibracional") in b.mine_acronyms("A técnica do EV (estado vibracional) é útil.")


def test_suffix_kind():
    assert b.suffix_kind("tenepes", "tenepessista") == "variant"
    assert b.suffix_kind("tenepes", "tenepessografologia") == "compound"
    assert b.suffix_kind("tenepes", "tenepesx") is None
    assert b.suffix_kind("tenepes", "tenepes") == "variant"


def test_phrase_plural():
    assert b.phrase_plural("estado vibracional") == "estados vibracionais"
    assert b.phrase_plural("projecao do corpo") == "projecoes do corpos"


def test_parse_synonym_block_with_opening_phrase():
    text = "**Fatologia**. x. **Sinonímia**: Expressões equivalentes ao Estado Vibracional: 1. EV; 2. Vibração (Waldo); 3. Eis a lista."
    target, items = b.parse_synonym_block("12. Estado Vibracional", text)
    assert target == "estado vibracional"
    assert items == ["vibracao"]  # "ev" tem < 3 letras


def test_parse_synonym_block_plain_title():
    text = "**Sinonímia**. 1. Autoconsciência; 2. Lucidez."
    assert b.parse_synonym_block("Cosmoética ou Moral", text) == ("cosmoetica", ["autoconsciencia", "lucidez"])
    assert b.parse_synonym_block("X", "sem seção") is None


def test_thesaurus_head_of_and_order():
    forms = [{"form": "b", "docs": 1, "kind": "variant"}, {"form": "a", "docs": 5, "kind": "expansion"},
             {"form": "c", "docs": 9, "kind": "variant"}]
    assert [f["form"] for f in sort_forms(forms)] == ["a", "c", "b"]
    t = Thesaurus({"amparador": {"term": "Amparador", "origins": ["ec"],
                                 "forms": [{"form": "amparadores", "docs": 3, "kind": "variant"}]}})
    assert t.resolve("amparadores") == "amparador" and t.resolve("zzz") is None and t.is_field_term("amparador")
    assert len(Thesaurus.load("/nao/existe.json")) == 0


def test_service_lookup(tmp_path, monkeypatch):
    import json

    from app.thesaurus import service

    path = tmp_path / "t.json"
    path.write_text(json.dumps({"meta": {"built_at": "x"}, "terms": {"tenepes": {
        "term": "Tenepes", "docs": 9, "origins": ["glossary"],
        "forms": [{"form": "tenepessista", "docs": 3, "kind": "variant"},
                  {"form": "tarefa energetica pessoal", "docs": 5, "kind": "expansion"}]}}}), encoding="utf-8")
    monkeypatch.setattr(service, "THESAURUS_PATH", path)
    monkeypatch.setattr(service, "_cache", None)
    res = service.lookup("Tenepes!")
    assert res["found"] and [g["kind"] for g in res["groups"]] == ["expansion", "variant"]
    miss = service.lookup("tene")
    assert not miss["found"] and miss["suggestions"][0]["term"] == "Tenepes"
    monkeypatch.setattr(service, "THESAURUS_PATH", tmp_path / "nao.json")
    assert service.lookup("x")["available"] is False


def _th():
    t = lambda term, docs, forms=(), origins=("ec",): {"term": term, "docs": docs, "origins": list(origins), "forms": list(forms)}  # noqa: E731
    return Thesaurus({
        "estado vibracional": t("Estado Vibracional", 504, [{"form": "ev", "docs": 411, "kind": "expansion"},
                                                          {"form": "ev99", "docs": 1, "kind": "variant"}]),
        "tenepes": t("Tenepes", 1411, [{"form": "tenepessista", "docs": 365, "kind": "variant"},
                                       {"form": "tenepessografologia", "docs": 2, "kind": "compound"}]),
        "assistencia": t("Assistência", 3000, origins=("lo",)),
        "amparador": t("Amparador", 1134, origins=("ec",)),
    })


def test_find_concepts_and_classify():
    from app.thesaurus import expand as ex

    th = _th()
    assert ex.find_concepts("estado vibracional", th) == (["estado vibracional"], [])
    concepts, free = ex.find_concepts("o que é o estado vibracional e a tenepes", th)
    assert concepts == ["estado vibracional", "tenepes"] and free == []
    assert ex.find_concepts("tenepessista", th)[0] == ["tenepes"]  # flexão resolve para a cabeça
    assert ex.find_concepts("zzzkk", th) == (["zzzkk"], [])
    assert ex.classify('"estado vibracional"', 1) == "phrase"
    assert ex.classify("o que é tenepes?", 1) == "question"
    assert ex.classify("tenepes e amparador", 2) == "relation"
    assert ex.classify("tenepes", 1) == "term"


def test_expand_layers_and_defaults():
    from app.thesaurus import expand as ex

    out = ex.expand_query("tenepes", _th())
    layers = {l["kind"]: l for l in out["concepts"][0]["layers"]}
    assert layers["exact"]["forms"][0]["on"] and layers["variant"]["weight"] == 0.9
    assert not layers["compound"]["forms"][0]["on"]          # desligada por padrão
    forms = dict(ex.active_forms(out))
    assert forms == {"tenepes": 1.0, "tenepessista": 0.9}
    ev = ex.expand_query("estado vibracional", _th())["concepts"][0]
    assert [f["form"] for l in ev["layers"] if l["kind"] == "expansion" for f in l["forms"]] == ["ev"]
    assert all("ev99" != f["form"] for l in ev["layers"] for f in l["forms"])   # dígitos ignorados


def test_relation_map_lift_and_filters():
    from app.thesaurus import relations as rel

    th = _th()
    th.terms["amparador"]["docs"] = 100
    texts = ["O tenepes conta com o amparador.", "tenepes e amparador juntos", "a tenepes com amparador e assistencia"] + \
            ["tenepes sozinha"] * 5
    out = rel.relation_map(["tenepes"], texts, th, total_docs=10000)
    terms = [r["term"] for r in out["related"]]
    assert terms == ["amparador"]                 # assistencia é origem fraca; o próprio conceito é excluído
    assert out["related"][0]["lift"] == round((3 / 8) / (100 / 10000), 2)
    assert rel.relation_map(["tenepes"], texts[:2], th, 10000)["related"] == []   # co < 3


def test_paragraphs_pair_filter(monkeypatch):
    from app import mainserver as ms
    from app.thesaurus import service

    rows = [{"sourceId": "lo", "sourceLabel": "LO", "title": "t", "page": "1", "text": "O tenepes e o Ofiéx."},
            {"sourceId": "lo", "sourceLabel": "LO", "title": "t", "page": "2", "text": "Só tenepes aqui."}]
    seen: list = []
    monkeypatch.setattr(ms, "occurrences_forms", lambda term, variants, size, cursor="", source_ids=None: seen.append(source_ids) or {"totalFound": 2, "results": rows})
    both = service.paragraphs(["tenepes"], ["ofiex"], 10)
    assert both["total"] == 1 and both["results"][0]["page"] == "1"
    plain = service.paragraphs(["tenepes"], [], 10)
    assert plain["total"] == 2 and len(plain["results"]) == 2
    # o termo com os dois conceitos da relação: os dois grupos precisam estar no parágrafo
    rows.append({"sourceId": "lo", "sourceLabel": "LO", "title": "t", "page": "3", "text": "Tenepes, Ofiéx e amparador."})
    trio = service.paragraphs(["tenepes"], ["ofiex"], 10, None, ["amparador"])
    assert [r["page"] for r in trio["results"]] == ["3"]
    service.paragraphs(["tenepes"], [], 10, ["lo", "dac"])
    assert seen[-1] == ["lo", "dac"]


def test_paragraphs_preserva_identidade_do_ec_all_quando_disponivel(monkeypatch):
    from app import mainserver as ms
    from app.thesaurus import service

    rows = [{"id": "ec-all:v1680:argumentologia:p2", "sourceId": "ec-all", "text": "Ciência. Eis um exemplo."},
            {"sourceId": "ec-all", "text": "Trecho antigo."},
            {"id": "lo:1", "sourceId": "lo-tab", "text": "Outra obra."}]
    monkeypatch.setattr(ms, "occurrences_forms", lambda *args: {"totalFound": len(rows), "results": rows})
    original, antigo, outro = service.paragraphs(["ciência"])["results"]
    assert original["recordId"] == rows[0]["id"] and original["text"] == rows[0]["text"]
    assert "recordId" not in antigo and "recordId" not in outro


def test_lexical_query_match_modes():
    from app.steps import lexical_query

    assert lexical_query("projeção astral", "projeção astral", {})[0] == "projeção astral"
    assert lexical_query("projeção astral", "projeção astral", {"lexicalMatch": "all"})[0] == "projeção & astral"
    assert lexical_query("projeção astral", "projeção astral", {"lexicalMatch": "any"})[0] == "projeção | astral"
    assert lexical_query("projeção astral", "projeção astral", {"lexicalMatch": "phrase"})[0] == '"projeção astral"'
    # expressão digitada à mão não é alterada
    st = {"lexicalMatch": "any", "lexicalQuery": "a & b"}
    assert lexical_query("x y", "a & b", st) == ("a & b", [])


def test_lexical_query_stem():
    from app.steps import lexical_query

    assert lexical_query("projeção astral", "projeção astral", {"lexicalStem": True})[0] == "projeção* & astral*"
    assert lexical_query("projeção astral", "projeção astral", {"lexicalStem": True, "lexicalMatch": "any"})[0] == "projeção* | astral*"
    assert lexical_query("projeção", "projeção", {"lexicalStem": True})[0] == "projeção*"


def test_scope_concept_hides_forms_without_occurrence(monkeypatch):
    from app.thesaurus import service

    class FakeStats:
        def scoped_counts(self, forms, scope):
            return {f: (3 if f in ("a", "b") else 0) for f in forms}

    monkeypatch.setattr(service, "corpus_stats", lambda: FakeStats())
    c = {"known": True, "layers": [
        {"kind": "exact", "default": True, "weight": 1, "forms": [{"form": "a", "docs": 99, "on": True}]},
        {"kind": "variant", "default": True, "weight": 1, "forms": [{"form": "b", "docs": 50, "on": True}, {"form": "z", "docs": 40, "on": True}]},
        {"kind": "alias", "default": False, "weight": 1, "forms": [{"form": "y", "docs": 10, "on": False}]},
        {"kind": "related", "default": False, "weight": 1, "forms": [{"form": "r", "docs": 7, "on": False}]},
    ]}
    service._scope_concept(c, ["lo"])
    kinds = [l["kind"] for l in c["layers"]]
    assert kinds == ["exact", "variant", "related"]  # alias ficou sem formas e sumiu
    assert [f["form"] for f in c["layers"][1]["forms"]] == ["b"] and c["layers"][1]["forms"][0]["docs"] == 3
    assert c["hiddenForms"] == 2 and c["inScope"] == 3
    assert c["layers"][2]["forms"][0]["docs"] == 7  # relacionadas já vêm contadas nas obras


def test_scope_concept_reorders_by_scoped_counts(monkeypatch):
    """A ordem dos chips segue as contagens nas obras escolhidas, não as do corpus inteiro."""
    from app.thesaurus import service

    scoped = {"cosmoética": 40, "Cosmoética": 90, "renúncia": 13, "paradireito": 18, "impacto": 17}

    class FakeStats:
        def scoped_counts(self, forms, scope):
            return {f: scoped.get(f, 0) for f in forms}

    monkeypatch.setattr(service, "corpus_stats", lambda: FakeStats())
    c = {"known": True, "layers": [
        {"kind": "exact", "default": True, "weight": 1,
         "forms": [{"form": "cosmoética", "docs": 900, "on": True}, {"form": "Cosmoética", "docs": 100, "on": True}]},
        {"kind": "related", "default": False, "weight": 1, "forms": [{"form": "x", "docs": 2, "on": False}]},
        {"kind": "synonym", "default": True, "weight": 1, "forms": [
            {"form": "renúncia", "docs": 120, "on": True}, {"form": "paradireito", "docs": 95, "on": True},
            {"form": "impacto", "docs": 80, "on": True}]},
    ]}
    service._scope_concept(c, ["lo"])
    assert [f["docs"] for f in c["layers"][2]["forms"]] == [18, 17, 13]
    assert [f["form"] for f in c["layers"][0]["forms"]] == ["Cosmoética", "cosmoética"]
    assert c["inScope"] == 40  # o próprio termo, mesmo que outra grafia passe à frente


def test_verbete_pela_sigla_e_pela_forma_por_extenso(monkeypatch):
    from app import steps
    from app.thesaurus import service

    th = Thesaurus({
        "estado vibracional": {"term": "Estado Vibracional", "origins": ["ec"],
                               "forms": [{"form": "ev", "docs": 9, "kind": "expansion"}]},
        "proexis": {"term": "Proéxis", "origins": ["ec"],
                    "forms": [{"form": "programacao existencial", "docs": 450, "kind": "expansion"}]},
        "cpc": {"term": "CPC", "origins": ["ec"],
                "forms": [{"form": "codigo pessoal de cosmoetica", "docs": 9, "kind": "expansion"}]},
        "codigo pessoal de cosmoetica": {"term": "Código Pessoal de Cosmoética", "origins": ["ec"], "forms": []},
    })
    monkeypatch.setattr(service, "current", lambda: th)
    assert steps._definologia_titles("EV") == ["EV", "Estado Vibracional"]
    assert steps._definologia_titles("Programação Existencial") == ["Programação Existencial", "Proéxis"]
    assert steps._definologia_titles("CPC") == ["CPC", "Código Pessoal de Cosmoética"]


def test_italico_dentro_da_palavra_nao_a_separa():
    # o corpus grifa as letras da sigla dentro da palavra: o asterisco sai sem virar espaço
    assert b.mine_acronyms("Gera a *reci*clagem *in*traconsciencial (recin).") == [("recin", "reciclagem intraconsciencial")]
    _, items = b.parse_synonym_block("Recin", "**Sinonímia:** 1. Reciclagem interior; *reci*clagem *in*traconsciencial.")
    assert "reciclagem intraconsciencial" in items and not any("reci clagem" in i for i in items)


def test_mine_inline_equivalences_e_build_com_decisions():
    eq1 = b.mine_inline_equivalences("Com a recuperação de megacons -, os cons magnos da Autolucidologia -.")
    assert ("cons magnos", "megacons", True) in eq1
    eq2 = b.mine_inline_equivalences("Recuperar os cons magnos, ou megacons, da Autolucidologia.")
    assert ("cons magnos", "megacons", True) in eq2
    eq3 = b.mine_inline_equivalences("Acervo de cons magnos (megacons).")
    assert ("cons magnos", "megacons", False) in eq3

    class FakeStats:
        base = "fake"
        total_docs = 2
        def fingerprint(self):
            return "fp-teste"

        def vocab(self):
            return {"megacons": 2, "cons": 2, "magnos": 2}
        def iter_texts(self):
            yield ("dac", "Autor", "Com a recuperação de megacons -, os cons magnos da Autolucidologia -.")
            yield ("lo", "Cons", "Acervo de cons magnos (megacons).")
        def doc_counts(self, terms):
            return {t: 2 for t in terms}
        def words_with_prefix(self, prefix):
            return []

    data = b.build(
        FakeStats(),
        [{"termo": "Megacons"}],
        minerar=True,
        julgar=lambda pares: {p: {"r": "equivalente", "p": 0.95} for p in pares},
    )
    forms = {f["form"]: f["kind"] for f in data["terms"]["megacons"]["forms"]}
    assert forms.get("cons magnos") == "synonym"


def test_secao_de_sinonimia_so_propoe_e_a_decisao_da_pessoa_prevalece(tmp_path):
    from app.thesaurus import equivalencia

    class Stats:
        base = "fake"
        total_docs = 1

        def fingerprint(self):
            return "fp-x"

        def vocab(self):
            return {"dessoma": 2}

        def iter_texts(self):
            yield ("dac", "Dessoma", "**Sinonímia:** 1. Morte biológica. 2. Funeral. 3. Desativação somática. 4. Seu fim.")

        def doc_counts(self, terms):
            return {t: 2 for t in terms}

        def words_with_prefix(self, prefix):
            return []

    lista = tmp_path / "dono.txt"
    lista.write_text("# comentário\n- Dessoma = Desativação somática  # nota\n# ? dessoma = funeral\n", encoding="utf-8")
    dono = equivalencia.ler_dono(lista)
    assert dono == {("dessoma", "desativacao somatica"): False}
    pedidos: list = []

    def julgar(pares):
        pedidos.extend(pares)
        return {p: {"r": "relacionado" if p[1] == "funeral" else "equivalente", "p": 0.5} for p in pares}

    vereditos: dict = {}
    glossario = [{"termo": "Dessoma"}]
    data = b.build(Stats(), glossario, log=lambda _m: None, julgar=julgar, vereditos=vereditos, dono=dono)
    entrada = data["terms"]["dessoma"]
    assert [f["form"] for f in entrada["forms"]] == ["morte biologica"]
    assert {r["form"]: r["r"] for r in entrada["related"]} == {"funeral": "relacionado", "desativacao somatica": "relacionado"}
    assert sorted(pedidos) == [("dessoma", "funeral"), ("dessoma", "morte biologica")]  # nem o decidido, nem o pedaço

    # guardados, os vereditos evitam a pergunta; sem veredito e sem IA, a forma da seção não entra
    arquivo = tmp_path / "relacoes.json"
    equivalencia.gravar(arquivo, vereditos)
    assert equivalencia.ler(arquivo) == vereditos
    pedidos.clear()
    b.build(Stats(), glossario, log=lambda _m: None, julgar=julgar, vereditos=equivalencia.ler(arquivo), dono=dono)
    assert pedidos == []
    assert b.build(Stats(), glossario, log=lambda _m: None)["terms"]["dessoma"]["forms"] == []


def test_forma_frequente_com_nota_baixa_espera_a_pessoa():
    class Stats:
        base = "fake"
        total_docs = 1

        def fingerprint(self):
            return "fp-x"

        def vocab(self):
            return {"conscin": 9000}

        def iter_texts(self):
            return iter([])

        def doc_counts(self, terms):
            return {t: 9000 if t in ("conscin", "homem ou mulher") else 5 for t in terms}

        def words_with_prefix(self, prefix):
            return []

    vereditos = {("conscin", f): {"r": "equivalente", "p": 0.52, "o": "texto"} for f in ("homem ou mulher", "ser intrafisico")}
    vereditos[("conscin", "por uma conscin")] = {"r": "equivalente", "p": 0.9, "o": "texto"}  # pedaço de frase
    glossario = [{"termo": "Conscin"}]
    entrada = b.build(Stats(), glossario, log=lambda _m: None, vereditos=vereditos)["terms"]["conscin"]
    assert [f["form"] for f in entrada["forms"]] == ["ser intrafisico"]  # rara: não muda a busca
    assert [(r["form"], r["r"]) for r in entrada["related"]] == [("homem ou mulher", "duvida")]
    # a proposta da IA exige nota maior da forma frequente, também no sentido inverso
    da_ia = {("conscin", "homem ou mulher"): {"r": "equivalente", "p": 0.7, "o": "ia"}}
    assert b.build(Stats(), glossario, log=lambda _m: None, vereditos=da_ia)["terms"]["conscin"]["forms"] == []
    da_ia = {("ser intrafisico", "conscin"): {"r": "equivalente", "p": 0.7, "o": "ia"}}
    termos = b.build(Stats(), [*glossario, {"termo": "Ser intrafísico"}], log=lambda _m: None, vereditos=da_ia)["terms"]
    sinonimos = {t: [f["form"] for f in e["forms"] if f["kind"] == "synonym"] for t, e in termos.items()}
    assert sinonimos == {"conscin": ["ser intrafisico"], "ser intrafisico": []}
    dono = {("conscin", "homem ou mulher"): True}
    entrada = b.build(Stats(), glossario, log=lambda _m: None, vereditos=vereditos, dono=dono)["terms"]["conscin"]
    assert {f["form"] for f in entrada["forms"]} == {"ser intrafisico", "homem ou mulher"}


def test_julgar_faz_a_media_dos_dois_sentidos_e_separa_a_duvida():
    from app.thesaurus import equivalencia

    notas = {"boa": (0.9, 0.7), "meia": (0.6, 0.3), "ruim": (0.6, 0.0)}

    def decide(_entrada, perguntas, timeout):
        out = []
        for q in perguntas:
            forma = next(f for f in notas if f"«{f}»" in q["instructions"])
            p = notas[forma][0 if q["name"].startswith("d") else 1]
            out.append({"type": "choice", "probabilities": [{"value": "equivalente", "probability": p},
                                                            {"value": "relacionado", "probability": 1 - p}]})
        return out

    got = equivalencia.julgar([("termo", f) for f in notas], decide=decide)
    assert {f: v["r"] for (_t, f), v in got.items()} == {"boa": "equivalente", "meia": "duvida", "ruim": "relacionado"}
    falhou = equivalencia.julgar([("termo", "boa")], decide=lambda _e, qs, timeout: [{"type": "refusal"} for _ in qs])
    assert falhou == {}


def test_propor_le_as_secoes_do_verbete_e_so_devolve_candidatos_da_ia():
    from app.thesaurus import propor

    paragrafos = [("ecwv", "Dessoma", "**Sinonimologia:**"), ("ecwv", "Dessoma", "1. Morte biológica. 2. Funeral."),
                  ("ecwv", "Dessoma", "**Antonimologia:** 1. Ressoma."), ("ecwv", "Dessoma", "**Definologia.** A dessoma é…"),
                  ("ecwv", "Outro", "1. Item solto.")]
    listas = propor.secoes(paragrafos)
    assert listas == {"dessoma": {"relacionadas": ["morte biologica", "funeral"], "divergentes": ["ressoma"]}}
    pedidos = []

    def llm(_sistema, texto):
        pedidos.append(texto)
        return '{"nomes": ["Morte Biológica", "dessoma"]}'

    got = propor.propor(["dessoma"], llm=llm, mapear=lambda f, xs: [f(x) for x in xs], trechos=lambda _t: [], grafia=str,
                        definicoes={}, listas=listas)
    assert got == [("dessoma", "morte biologica", "ia")]
    assert "EXPRESSÕES RELACIONADAS: morte biologica; funeral" in pedidos[0] and "TERMOS DIVERGENTES: ressoma" in pedidos[0]


def test_tesauro_de_outra_revisao_segue_em_uso_com_aviso(tmp_path, monkeypatch, tesauro_conferido):
    """Sem assinatura ou com outra revisão: em uso, com o motivo em `meta` e o aviso da pesquisa. Na mesma revisão, sem
    aviso. Sem como conferir a atual: em uso, sem aviso. Mudar a revisão invalida o cache, mesmo com o arquivo igual."""
    import json

    from app import mainserver as ms
    from app.thesaurus import service

    path = tmp_path / "t.json"
    termos = {"tenepes": {"term": "Tenepes", "docs": 9, "origins": ["glossary"],
                          "forms": [{"form": "tenepessista", "docs": 3, "kind": "variant"}]}}
    monkeypatch.setattr(service, "THESAURUS_PATH", path)
    monkeypatch.setattr(service, "_cache", None)
    atual = ms.corpus_fingerprint()

    def gravar(meta):
        path.write_text(json.dumps({"meta": meta, "terms": termos}), encoding="utf-8")
        monkeypatch.setattr(service, "_cache", None)

    for meta, motivo in (({"built_at": "x"}, service.SEM_ASSINATURA),
                         ({"corpusFingerprint": "revisao-antiga"}, service.OUTRA_REVISAO)):
        gravar(meta)
        res = service.lookup("Tenepes")
        assert res["available"] and [f["form"] for g in res["groups"] for f in g["forms"]] == ["tenepessista"]
        assert service.current().meta["outdated"] == motivo
        assert "desatualizado" in service.aviso()

    gravar({"corpusFingerprint": atual})
    res = service.lookup("Tenepes")
    assert res["available"] and res["found"] and res["origins"] == ["glossary"]
    assert service.aviso() is None

    # a revisão do corpus muda, o arquivo não: o cache cai e o aviso aparece
    monkeypatch.setattr(ms, "corpus_fingerprint", lambda: "revisao-nova")
    assert service.lookup("Tenepes")["available"] and service.aviso()

    # o MainServer fora: não há como conferir
    def fora():
        raise ms.SERVICE_ERRORS[0]("fora")
    monkeypatch.setattr(ms, "corpus_fingerprint", fora)
    monkeypatch.setattr(service, "_cache", None)
    assert service.current().meta["outdated"] == service.SEM_REVISAO
    assert service.lookup("Tenepes")["available"] and service.aviso() is None


def test_build_assina_a_revisao_do_corpus():
    from app.thesaurus.builder import build

    class Stats:
        base = "fake"
        total_docs = 1

        def fingerprint(self):
            return "fp-x"

        def vocab(self):
            return {"tenepes": 1}

        def iter_texts(self):
            yield ("dac", "Tenepes", "A tenepes.")

        def doc_counts(self, terms):
            return {t: 1 for t in terms}

        def words_with_prefix(self, prefix):
            return []

    data = build(Stats(), [{"termo": "Tenepes"}], log=lambda _m: None)
    assert data["meta"]["corpusFingerprint"] == "fp-x"


def test_o_aviso_do_tesauro_nao_espera_o_cache_comum_do_catalogo(
        tmp_path, monkeypatch, tesauro_conferido, revisao_no_mainserver):
    """O cache comum do catálogo ainda diz `rev-antiga` (dentro do prazo dele), o MainServer já está em `rev-nova`: o
    tesauro assinado por `rev-antiga` passa a avisar sem limpar cache algum."""
    import json
    import time

    from app import mainserver as ms
    from app.thesaurus import service
    from tests.test_corpus_context import _cache_com, _Servidor

    path = tmp_path / "t.json"
    termos = {"tenepes": {"term": "Tenepes", "docs": 9, "origins": ["glossary"], "forms": []}}
    path.write_text(json.dumps({"meta": {"corpusFingerprint": "rev-antiga"}, "terms": termos}), encoding="utf-8")
    monkeypatch.setattr(service, "THESAURUS_PATH", path)
    monkeypatch.setattr(service, "_cache", None)

    _cache_com(monkeypatch, "rev-antiga")
    servidor = _Servidor(monkeypatch, "rev-antiga")
    assert service.aviso() is None  # confirmado agora há pouco: ainda é a revisão atual

    servidor.revisao = "rev-nova"
    _cache_com(monkeypatch, "rev-antiga")
    monkeypatch.setattr(ms, "_catalog", {**ms._catalog, "at": time.monotonic() - ms.FINGERPRINT_MAX_AGE - 1})
    res = service.lookup("Tenepes")
    assert res["available"] and service.current().meta["outdated"] == service.OUTRA_REVISAO and service.aviso()

    servidor.revisao = None  # sem o MainServer: não confere
    monkeypatch.setattr(ms, "_catalog", {**ms._catalog, "at": 0.0})
    monkeypatch.setattr(service, "_cache", None)
    assert service.current().meta["outdated"] == service.SEM_REVISAO


def test_proposta_da_ia_exige_nota_alta_e_o_segundo_modelo():
    from app.thesaurus import propor

    def v(r, p):
        return {"r": r, "p": p}

    notas = {("exito", "sucesso"): v("equivalente", 0.9), ("exito", "preferencia"): v("equivalente", 0.8),
             ("exito", "vitoria"): v("equivalente", 0.55), ("exito", "ganho"): v("duvida", 0.45),
             ("exito", "falha"): v("nao_serve", 0.0), ("exito", "calado"): v("equivalente", 0.9),
             ("exito", "resultado"): v("equivalente", 0.7)}
    pedidos = []

    def llm(_sistema, texto):
        pedidos.append(texto)
        return '{"pares": [{"i": 0, "mesmo": "sim"}, {"i": 1, "mesmo": "nao"}]}'

    got = propor.conferir(notas, llm=llm, mapear=lambda f, xs: [f(x) for x in xs], grafia=str, definicoes={},
                          docs={"resultado": 3000, "sucesso": 500})
    assert {f: x["r"] for (_t, f), x in got.items()} == {
        "sucesso": "equivalente", "preferencia": "relacionado", "vitoria": "relacionado", "ganho": "relacionado",
        "falha": "nao_serve", "resultado": "relacionado"}  # «calado», sem resposta, fica para a próxima
    assert "vitoria" not in pedidos[0]
