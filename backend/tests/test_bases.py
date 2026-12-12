"""As três bases (app/bases.py; docs/DECISOES.md, 0001), sem rede."""
import re

from app import bases, citations, funnel, pipeline, steps
from app.citations import CitationBank

from .test_funnel import ManyMS
from .test_pipeline_offline import FakeMS, _run


def test_compreensao_le_a_tematica_geral_e_a_sinonimologia_a_sua(tmp_path, monkeypatch):
    """A canônica fica com o seu teto; a Compreensão lê a temática geral (GERAL_MAX); a Sinonimologia, a sua base
    temática por formas (ADR 0002, decisão 5), com os números da canônica."""
    monkeypatch.setattr(bases, "GERAL_MAX", 5)
    calls: list[tuple[str, str]] = []
    fake = ManyMS()
    real_llm = fake.llm
    fake.llm = lambda system, user, **k: (calls.append((system, user)), real_llm(system, user, **k))[1]
    job = _run(tmp_path, monkeypatch, fake, aiCanon=12)
    assert job.status == "done", job.error
    r = pipeline.load_saved(job.id)["result"]
    canon = r["canon"]
    assert len(canon["items"]) == 12 and canon["geral"] == 5
    syn = [s for s, u in calls if "sinônimos ou equivalentes" in u]
    assert syn and not [s for s, u in calls if "DOSSIÊ CONCEITUAL" in u]  # 1.6.000: o Dossiê sai dos blocos
    assert "BASE TEMÁTICA" in syn[0]
    ids = {x["id"] for x in canon["items"]}
    assert set(re.findall(r"\[(T\d+)", syn[0])) <= ids
    assert r["modules"]["sinonimologia"]["selection"] == "formas"


def test_entregas_da_base_de_entrada_e_da_canonica(tmp_path, monkeypatch):
    from app.run_concept import ConceptSteps

    seen = {}
    real = ConceptSteps.canon

    def spy(self, term, entries, pinned):
        out = real(self, term, entries, pinned)
        seen["entrada"] = self.handoffs.get(bases.ENTRADA, term)
        seen["keyed"] = bases.keyed_of(self, term)
        return out

    monkeypatch.setattr(ConceptSteps, "canon", spy)
    job = _run(tmp_path, monkeypatch, ManyMS(), aiCanon=12)
    assert job.status == "done", job.error
    assert isinstance(seen["entrada"], bases.Entrada) and len(seen["entrada"].entries) == 60
    # ([T#], texto): só os trechos da canônica (1.4.197)
    keys = [k for k, _t in seen["keyed"]]
    assert len(keys) == 12 and all(k.startswith("T") for k in keys)


def test_a_canonica_so_calcula(monkeypatch):
    """`bases.canonica` sem pesquisa: numera no banco que recebe, corta pela nota e não entrega nem sela nada."""
    monkeypatch.setattr(funnel, "tag_aspects", lambda *a, **k: None)
    monkeypatch.setattr(funnel, "same_idea", lambda *a, **k: set())
    entries = [{"source": "LO", "indexId": "lo",
                "item": {"rank": i, "row": i, "text": f"A proéxis número {i} tem um traço próprio de número {i}.",
                         "relevance": 0.9 if i < 6 else 0.1, "aspects": {"definicao": 0.8}}} for i in range(10)]
    bank = CitationBank()
    out = bases.canonica(bases.Entrada("proéxis", entries, []), {"aiCanon": 4}, bank)
    assert len(out["ids"]) == len(out["entries"]) == 4 and all(i.startswith("T") for i in out["ids"])
    assert [x["id"] for x in out["public"]["items"]] == out["ids"]
    assert all(e["item"]["relevance"] == 0.9 for e in out["entries"])
    assert not bank._sealed and set(out["ids"]) <= bank.ids()


def test_bases_nao_importa_as_etapas():
    import ast
    from pathlib import Path

    src = (Path(bases.__file__)).read_text(encoding="utf-8")
    alvos = {n.module for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom) and n.level and n.module}
    alvos |= {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom) and n.level and not n.module
              for a in n.names}
    assert not alvos & {"run_concept", "blocos_run", "steps"}, alvos


def test_banco_selado_recusa_os_de_fora():
    bank = CitationBank()
    t1 = bank.add("LO", {"row": 1, "text": "um trecho da canônica"})
    bank.seal()
    assert bank.add("LO", {"row": 1, "text": "um trecho da canônica"}) == t1  # o mesmo trecho: o mesmo número
    assert bank.find("LO", {"row": 1, "text": "um trecho da canônica"}) == t1
    assert bank.add("DAC", {"row": 9, "text": "trecho de fora"}) is None  # sem número
    assert bank.find("DAC", {"row": 9, "text": "trecho de fora"}) is None
    out, cited, removed = bank.check(f"Frase [{t1}]. Outra [T2].")
    assert cited == [t1] and removed == 1 and "[T2]" not in out
    assert bank.stats["outsideCanon"] == 1
    # o texto que o modelo lê não traz o trecho de fora
    text = citations.entries_text([{"source": "DAC", "indexId": "", "item": {"row": 9, "text": "trecho de fora"}},
                                {"source": "LO", "indexId": "", "item": {"row": 1, "text": "um trecho da canônica"}}],
                               bank, ids_out=(ids := []))
    assert ids == ["", t1] and "trecho de fora" not in text


def test_semantica_tem_a_nota_e_o_aspecto_da_lexica(monkeypatch):
    """Trecho semântico: a mesma pergunta e escala da léxica (EXPLAIN_Q), com aspecto; a base de entrada recebe todos
    os avaliados, e o corte da aba só vale para a lista exibida."""
    asked = {}

    def rate(input_text, question, texts, **k):
        asked["q"] = question
        return [{"relevance": 0.9 if i % 2 == 0 else 0.1, "aspects": {"definicao": 0.8}} for i in range(len(texts))]

    monkeypatch.setattr(funnel, "rate_and_tag", rate)
    sem = {"groups": [{"matches": [
        {"text": f"Trecho semântico número {i} que fala do conceito com outras palavras e algum contexto.",
         "score": 1 - i / 10, "index_id": "lo", "metadata": {"number": i}} for i in range(6)]}]}
    got = steps.semantic_items(sem, [], [], 2, {"lo": "LO"}, "entrada", "proéxis", min_relevance=0.4,
                                cand_factor=3, pool_max=10)
    assert asked["q"] == steps.EXPLAIN_Q.format(term="proéxis")
    assert len(got["pool"]) == 6 and all(it["aspects"] == {"definicao": 0.8} for it in got["pool"])
    assert got["discardedByAI"] == 3 and all(it["relevance"] >= 0.4 for it in got["items"] + got["more"])


class CountingMS(FakeMS):
    """Conta as buscas por (termo, obra) e as perguntas de nota por (pergunta, trecho)."""

    def __init__(self):
        super().__init__()
        self.searches: list[tuple[str, str]] = []
        self.rated: list[str] = []

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        with self.lock:
            self.searches.append((term, sid))
        return super().occurrences(term, sid, size, ordering, whole)

    def decide(self, input_text, questions, **k):
        with self.lock:
            self.rated += [q["instructions"] for q in questions if q["type"] == "score"]
        return super().decide(input_text, questions, **k)


def test_cada_um_le_a_base_de_entrada_sem_buscar_nem_avaliar_de_novo(tmp_path, monkeypatch):
    fake = CountingMS()
    job = _run(tmp_path, monkeypatch, fake, term="Paradireito e Cosmoética", multiMode="each")
    assert job.status == "done", job.error
    parts = [p["term"] for p in job.result["parts"]]
    for p in parts:  # cada conceito é buscado uma vez por obra (a busca léxica), não de novo no conceito
        by_src = [sid for t, sid in fake.searches if t == p and sid != "ec"]  # ec: o verbete pelo título
        assert by_src and len(by_src) == len(set(by_src)), (p, by_src)
        verbete = [sid for t, sid in fake.searches if sid == "ec" and t.lower() == p.lower()]
        assert len(verbete) <= 2, (p, verbete)  # a busca léxica e o verbete (procurado uma vez)
    explain = [x for x in fake.rated if x.startswith("Quanto este trecho ACRESCENTA")]
    assert explain and len(explain) == len(set(explain))  # nenhum trecho avaliado duas vezes pela mesma pergunta
    for slot in job.result["parts"]:
        assert slot["canon"]["items"], slot["term"]


def test_cada_um_numera_na_ordem_dos_conceitos(tmp_path, monkeypatch):
    def ids(sub):
        job = _run(tmp_path / sub, monkeypatch, FakeMS(), term="Paradireito e Cosmoética", multiMode="each")
        assert job.status == "done", job.error
        return ([[x["id"] for x in slot["canon"]["items"]] for slot in job.result["parts"]],
                [x["id"] for x in job.result["relation"]["canon"]["items"]])

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    first, second = ids("a"), ids("b")
    assert first == second  # a mesma pesquisa, a mesma numeração
    assert first[0][0][0] == "T1"  # o 1º conceito numera primeiro (o verbete ou o 1º trecho dele)


def test_cada_um_forma_a_entrada_como_o_termo_sozinho(tmp_path, monkeypatch):
    """Lote 4 (A02): cada conceito tem na base de entrada as camadas do Thesaurus (Família, Vizinhança) e a busca
    semântica dele, como o termo sozinho; a relação lê a mesma base (formada uma vez por conceito)."""
    from app import rare, research, run_multi
    from app.run_common import LAYER_KINDS

    kinds = {v: k for k, v in LAYER_KINDS.items()}
    monkeypatch.setattr(run_multi, "thesaurus_funnel_forms",
                        lambda term, ids, *a: [f"{term.lower()}{kinds[a[0]]}"] if a else [])
    sem: list[str] = []
    monkeypatch.setattr(rare, "semantic", lambda concept, *a, **k: sem.append(concept) or [])
    layers: list[tuple[str, tuple[str, ...]]] = []
    orig = research.ResearchRun.form_rows

    def spy(self, src, layer, forms, take, seen):
        if forms:
            layers.append((layer, tuple(forms)))
        return orig(self, src, layer, forms, take, seen)

    monkeypatch.setattr(research.ResearchRun, "form_rows", spy)
    made: list[str] = []
    orig_form = research.ResearchRun.form_entrada
    monkeypatch.setattr(research.ResearchRun, "form_entrada", lambda self, p: made.append(p) or orig_form(self, p))
    job = _run(tmp_path, monkeypatch, FakeMS(), term="Paradireito e Cosmoética", multiMode="each")
    assert job.status == "done", job.error
    parts = [p["term"] for p in job.result["parts"]]
    assert sorted(made) == sorted(parts)  # uma base de entrada por conceito, que o conceito e a relação leem
    assert sorted(sem) == sorted(parts)  # a busca semântica de cada conceito, uma vez
    for p in parts:
        for x in LAYER_KINDS:
            assert (x, (f"{p.lower()}{x}",)) in layers, (p, x, layers)


def test_trecho_de_dois_conceitos_tem_um_numero_e_as_duas_marcas():
    from app.run_multi import shared_canon

    slots = [{"term": "A", "canon": {"items": [{"id": "T1"}, {"id": "T2"}], "stats": {}}},
             {"term": "B", "canon": {"items": [{"id": "T2"}, {"id": "T3"}], "stats": {}}}]
    shared_canon(slots)
    a, b = (s["canon"] for s in slots)
    assert a["items"][1]["concepts"] == b["items"][0]["concepts"] == ["A", "B"]
    assert "concepts" not in a["items"][0] and "concepts" not in b["items"][1]
    assert a["stats"]["shared"] == b["stats"]["shared"] == 1


def test_escopo_de_obras_e_o_mesmo_em_todas_as_etapas():
    """A18: semântica, Sentido pelo corpus, Grafo e Sistematização leem as obras de `selected` (uma Enciclopédia só),
    como a léxica; sem escolha do usuário, todas ([])."""
    from types import SimpleNamespace

    from app.encyclopedia import EC_AUTHORS, EC_WV
    from app.run_common import one_encyclopedia
    from app.run_context import ContextSteps

    chosen = [EC_WV, "proj", EC_AUTHORS]
    run = SimpleNamespace(st={"sources": chosen}, selected=one_encyclopedia(chosen))
    assert ContextSteps.works(run) == ["ec", "proj"]
    run = SimpleNamespace(st={}, selected=["ec", "proj"])
    assert ContextSteps.works(run) == []


def test_relacao_le_a_sua_base_tematica_na_canonica(tmp_path, monkeypatch):
    """Lote 3 (ADR 0002, decisão 6): em «cada um», a canônica da relação traz todos os parágrafos conjuntos que
    passam no corte; o card da Relação lê ali a sua base temática (o máximo vem do registro), e a definição de cada
    conceito sai da canônica dele, com os mesmos números."""
    import dataclasses

    from app import cards

    monkeypatch.setitem(cards.CARDS, "relacao", dataclasses.replace(cards.CARDS["relacao"], maximo=1))
    class JointMS(FakeMS):  # só o 1º parágrafo de cada obra reúne os conceitos; os outros têm um só
        def boolean_search(self, q, sid, limit):
            out = self.occurrences(q, sid, limit)
            return {"totalFound": 1, "results": out["results"][:1]} if "&" in q else out

    job = _run(tmp_path, monkeypatch, JointMS(), term="Paradireito e Cosmoética", multiMode="each")
    assert job.status == "done", job.error
    rel = job.result["relation"]["canon"]
    card = rel["card"]
    assert card["key"] == "relacao" and card["max"] == 1 and card["defs"] == cards.RELACAO_DEFS
    mine = [x for x in rel["items"] if "relacao" in (x.get("blocks") or [])]
    assert len(mine) == card["read"] and len(rel["items"]) >= len(mine)
    joint = [x for x in rel["items"] if x.get("layer") == "relacao"]
    assert sum(1 for x in joint if x in mine) <= 1  # até o máximo do card; o resto fica na canônica
    assert rel["stats"]["relationCanon"] == len(joint)
    canon_ids = {slot["term"]: {x["id"] for x in slot["canon"]["items"]} for slot in job.result["parts"]}
    defs = [x for x in rel["items"] if x.get("layer") == "definicao"]
    assert defs and all(x["id"] in canon_ids[x["concept"]] for x in defs)  # o mesmo [T#] da aba do conceito
    assert "relacao" in job.result["cardRuns"]  # o card pelo executor
