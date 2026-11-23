"""Campo semântico (1.4.123): a pesquisa estuda a ideia do termo, com os sinônimos conferidos na porteira."""


def test_padrao_estuda_a_ideia():
    from app import rare

    assert rare.field_on({}) is True  # «ask» sem resposta: a ideia
    assert rare.field_on({"termScope": "campo"}) is True
    assert rare.field_on({"termScope": "literal"}) is False


def test_sinonimos_da_porteira_valem(monkeypatch):
    from app import rare

    monkeypatch.setattr(rare, "counts", lambda forms, sources: {f: 5 for f in forms if f != "inexistente"})
    monkeypatch.setattr(rare, "synonyms", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não chama a IA")))
    st = {"fieldForms": ["descontração", "inexistente", "soltura"], "fieldOff": ["Soltura"]}
    got = rare.field_synonyms("Leveza", "", ["lo"], [], st)
    assert [x["form"] for x in got] == ["descontração"]  # a desmarcada sai; a sem ocorrência também


def test_sem_porteira_a_ia_sugere_sem_os_desmarcados(monkeypatch):
    from app import rare

    monkeypatch.setattr(rare, "synonyms", lambda *a, **k: [{"form": "alívio", "docs": 3}, {"form": "liberdade", "docs": 40}])
    got = rare.field_synonyms("Leveza", "", ["lo"], [], {"fieldOff": ["liberdade"]})
    assert [x["form"] for x in got] == ["alívio"]


def test_previa_do_campo_sem_ia(monkeypatch):
    from app import rare, run_common
    from app.thesaurus import service

    monkeypatch.setattr(service, "lookup", lambda term, sources: {"groups": [
        {"kind": "variant", "forms": [{"form": "recins", "docs": 9}]}]})
    monkeypatch.setattr(run_common, "thesaurus_funnel_forms",
                        lambda term, sources, kinds=run_common.FUNNEL_KINDS, limit=8: ["recins"] if "variant" in kinds else [])
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {f: 9 for f in forms})
    monkeypatch.setattr(rare, "synonyms", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sem IA")))
    got = rare.field_preview("Recin", ["lo"], ai=False)
    assert got["forms"] == [{"form": "recins", "layer": "nucleo", "origin": "variant", "docs": 9, "inflection": True}]
    assert got["synonyms"] == [] and got["docs"] == 9


def test_flexao_vai_para_a_busca_lexica_e_derivado_nao():
    from app.textutil import is_inflection

    assert all(is_inflection(a, b) for a, b in [("Seriedade", "seriedades"), ("Recin", "recins"), ("projeção", "projeções"),
                                                ("lúcido", "lúcida"), ("papel", "papéis"), ("livro", "livrinho")])
    assert not any(is_inflection(a, b) for a, b in [("Recin", "recinologia"), ("Proéxis", "proexologia"), ("Recin", "recin")])


def test_alternativas_de_cadeira_respeitam_sentido_e_obras(monkeypatch):
    from app import rare
    from app.textutil import is_inflection

    def counts(forms, sources):
        assert sources == ["dac", "lo"]
        available = {"poltrona": 8, "assentos": 3, "disciplina": 31}
        return {form: available.get(form, 0) for form in forms}

    monkeypatch.setattr(rare, "counts", counts)
    assert [x["form"] for x in rare._field_equivalents("cadeira", "", ["dac", "lo"], [])] == ["poltrona", "assentos"]
    assert [x["form"] for x in rare._field_equivalents("cadeira", "Disciplina: matéria curricular", ["dac", "lo"], [])] == ["disciplina"]
    assert rare._field_equivalents("cadeira", "Cargo: função exercida", ["dac", "lo"], []) == []
    assert not is_inflection("cadeira", "cadeirante")


def test_porteira_aguarda_acepcao_e_recalcula_campo(monkeypatch):
    from app import acepcao, rare, run_common, triagem
    from app.thesaurus import service

    senses = {"lista": [{"rotulo": "Assento", "descricao": "Móvel para sentar"},
                       {"rotulo": "Disciplina", "descricao": "Matéria de um curso"}], "estudada": 0}
    calls = []
    monkeypatch.setattr(service, "lookup", lambda *a: {"groups": []})
    monkeypatch.setattr(run_common, "thesaurus_funnel_forms", lambda *a: [])
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {form: 3 for form in forms})
    monkeypatch.setattr(rare, "corpus_excerpts", lambda *a: ["Trecho do corpus"])
    monkeypatch.setattr(rare, "_radical", lambda *a: {})
    monkeypatch.setattr(acepcao, "sample", lambda *a: [])
    monkeypatch.setattr(acepcao, "propose", lambda *a: senses)

    def suggest(term, sense, *args, **kwargs):
        calls.append(("sinônimos", sense))
        return [{"form": "matéria" if sense.startswith("Disciplina") else "poltrona", "docs": 3}]

    def classify(term, candidates, sources, *, sense, term_docs):
        calls.append(("triagem", sense))
        return {}

    monkeypatch.setattr(rare, "synonyms", suggest)
    monkeypatch.setattr(triagem, "triage", classify)

    discovery = rare.field_preview("cadeira", ["lo"], st={"chooseSense": True})
    assert discovery["acepcoes"] == senses and discovery["synonyms"] == [] and calls == []

    for sense, expected in [("Assento: Móvel para sentar", "poltrona"), ("Disciplina: Matéria de um curso", "matéria")]:
        field = rare.field_preview("cadeira", ["lo"], st={"chooseSense": True, "sense": sense})
        assert field["synonyms"] == [{"form": expected, "docs": 3}]
        assert calls[-2:] == [("sinônimos", sense), ("triagem", sense)]
        assert "acepcoes" not in field

    monkeypatch.setattr(rare, "synonyms", lambda *a, **kw: [])
    field = rare.field_preview("cadeira", ["lo"], st={"chooseSense": True, "sense": "Assento: Móvel para sentar"})
    assert [x["form"] for x in field["synonyms"]] == ["poltrona", "assento"]
    assert calls[-1] == ("triagem", "Assento: Móvel para sentar")


def test_sinonimos_de_cada_conceito_uma_vez_para_todos(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from app import rare, run_multi
    from app.run_multi import MultiSteps
    from app.run_side import SideSteps

    calls = []

    def syn(p, sense, ids, have, st, **k):
        calls.append((p, sense))
        return [{"form": {"Cadeira": "poltrona", "Mesa": "bancada"}[p], "docs": 3}]

    monkeypatch.setattr(rare, "field_synonyms", syn)
    monkeypatch.setattr(run_multi, "thesaurus_funnel_forms", lambda *a, **k: [])
    monkeypatch.setattr(rare, "is_rare", lambda forms, ids: (False, 0))
    from app import triagem  # 1.5.037: a triagem do conceito (testada em test_triagem) deixa tudo passar aqui

    monkeypatch.setattr(triagem, "concept_field",
                        lambda p, syn, ids, **k: {"synonyms": syn, "off": set(), "info": {"from": "triagem"}})

    class Run(MultiSteps, SideSteps):
        st, parts, plan = {}, ["Cadeira", "Mesa"], {"intencao": "móveis"}
        search_ids = [{"indexId": "lo"}]
        pool = ThreadPoolExecutor(4)
        warnings = set()

        def tagged(self, step, card=None):
            return None

    run = Run()
    run.start_concept_synonyms()
    assert [x["form"] for x in run.concept_synonyms("Cadeira")] == ["poltrona"]
    syns, _ = run.rare_concepts({"Cadeira": ["Cadeira"], "Mesa": ["Mesa"]}, ["lo"])
    assert [[x["form"] for x in run.concept_synonyms(p)] for p in run.parts] == [["poltrona"], ["bancada"]]
    assert sorted(calls) == [("Cadeira", "móveis"), ("Mesa", "móveis")]  # uma chamada por conceito, com a intenção
    assert syns["Mesa"][0]["form"] == "bancada"


def test_porteira_pede_os_sinonimos_com_o_modelo_dos_ajustes(monkeypatch):
    """1.4.187: a porteira (/api/term-field) usa o papel «Sinônimos do conceito» dos Ajustes, não o padrão."""
    from fastapi.testclient import TestClient

    from app import mainserver as ms
    from app import rare, run_common
    from app.main import app
    from app.thesaurus import service

    monkeypatch.setattr(service, "lookup", lambda term, sources: {"groups": []})
    monkeypatch.setattr(run_common, "thesaurus_funnel_forms", lambda *a, **k: [])
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {f: 1 for f in forms})
    monkeypatch.setattr(rare, "corpus_excerpts", lambda term, sources: [])
    seen: dict = {}

    def llm(system, user, **k):
        seen.update(model=k["model"], effort=k["effort"])
        return '{"sinonimos": []}'

    monkeypatch.setattr(ms, "llm", llm)
    res = TestClient(app).post("/api/term-field", json={"term": "Recin", "sources": ["lo"], "ai": True,
                                                        "model": "gpt-6.1-sol", "effort": "medium"})
    assert res.status_code == 200
    assert seen == {"model": "gpt-6.1-sol", "effort": "medium"}
    bad = TestClient(app).post("/api/term-field", json={"term": "Recin", "model": "gpt-6.1-sol", "effort": "none"})
    assert bad.status_code == 400  # o sol não aceita none


def test_corpus_excerpts_prioriza_equivalencias_acima_de_pensatas_curtas(monkeypatch):
    from app import mainserver as ms
    from app import rare

    rows = [{"indexId": "lo", "text": f"**Megacons**. Frase curta {i}."} for i in range(15)]
    rows.append({
        "indexId": "dac",
        "text": "A pessoa predisposta à concepção de neoverpons, com a recuperação de megacons -, os cons magnos da Autolucidologia -, amplia as soluções evolutivas.",
    })
    monkeypatch.setattr(ms, "occurrences_multi", lambda term, sources, limit, mode: {"results": rows[:limit]})
    got = rare.corpus_excerpts("megacons", ["lo", "dac"], n=6, pool=20)
    assert len(got) == 6
    assert any("cons magnos" in g for g in got)
