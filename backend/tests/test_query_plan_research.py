"""Etapa 2 da leitura da consulta: a pesquisa usa o plano confirmado na porteira (funil e texto da relação, busca
semântica) e lê primeiro os verbetes da Enciclopédia cujo título reúne os conceitos. Sem rede."""
from app import pipeline
from app.prompts_multi import plan_focus, plan_objective

from .test_pipeline_offline import SOURCES, FakeMS, _row, _run

PLAN = {"tipo": "relacao", "conceitos": ["Recin", "Recéxis"], "moldura": "interação",
        "sentido": "influência mútua, nos dois sentidos", "recorte": "",
        "intencao": "Estudar como a recin e a recéxis se influenciam mutuamente.",
        "perguntas": ["Como a recin influi na recéxis?", "Como a recéxis influi na recin?"],
        "term": "Recin e Recéxis", "mode": "relation"}
EC = {"indexId": "ec", "id": "ec", "label": "Enciclopedia da Conscienciologia"}


class PairMS(FakeMS):
    """A Enciclopédia entre as obras: o par hifenizado acha «Ciclo Recéxis-Recin»; os pedidos à IA ficam gravados."""

    def __init__(self):
        super().__init__()
        self.users: list[tuple[str, str]] = []
        self.inputs: list[str] = []
        self.semantic: list[str] = []

    def install(self, mp):
        super().install(mp)
        ms = pipeline.ms
        mp.setattr(ms, "lexical_sources", lambda: SOURCES + [EC])
        mp.setattr(ms, "semantic_overview", lambda q, *a, **k: self.semantic.append(q) or {"groups": []})

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        if sid == "ec":
            if term == "Recéxis-Recin":
                row = _row("ec", 77, "recéxis")
                return {"totalFound": 1, "results": [{**row, "title": "Ciclo Recéxis-Recin",
                                                      "text": "**Definologia**. O ciclo recéxis-recin é a retroalimentação."}]}
            return {"totalFound": 1, "results": [{**_row("ec", 5, term), "title": "Recin"}]}  # título sem o par
        return super().occurrences(term, sid, size, ordering, whole)

    def decide(self, input_text, questions, **k):
        with self.lock:
            self.inputs.append(input_text)
        return super().decide(input_text, questions, **k)

    def llm(self, system, user, **k):
        with self.lock:
            self.users.append((system, user))
        return super().llm(system, user, **k)

    def relation_user(self) -> str:
        return next(u for s, u in self.users if "RELAÇÃO entre os conceitos" in s)


def _go(tmp_path, monkeypatch, fake, **extra):
    return _run(tmp_path, monkeypatch, fake, term="Recin e Recéxis", multiMode="relation",
                sources=["lo", "dac", "ec"], porteiraTyped="interação recin-recéxis", **extra)


def test_relacao_le_o_foco_e_os_verbetes_do_par(tmp_path, monkeypatch):
    fake = PairMS()
    job = _go(tmp_path, monkeypatch, fake, queryPlan=PLAN)
    assert job.status == "done", job.error
    rel = job.result["relation"]
    assert [v["title"] for v in rel["pairVerbetes"]] == ["Ciclo Recéxis-Recin"] and rel["reading"]["pair"] == 1
    user = fake.relation_user()
    assert "FOCO DA PESQUISA (consulta digitada: «interação recin-recéxis»)" in user
    assert "Moldura: interação — influência mútua" in user and "- Como a recéxis influi na recin?" in user
    assert "VERBETES DA ENCICLOPÉDIA SOBRE O PAR (as definições estão entre os trechos): Ciclo Recéxis-Recin" in user
    trechos = user.split("TRECHOS DO CORPUS SOBRE A RELAÇÃO (os conceitos juntos):")[1]
    assert trechos.index("Ciclo Recéxis-Recin") < trechos.index("Título")  # o verbete do par abre a leitura
    assert any("Objetivo da pesquisa: Estudar como a recin" in x for x in fake.inputs)  # as notas pesam o objetivo


def test_sem_leitura_a_relacao_segue_como_antes(tmp_path, monkeypatch):
    fake = PairMS()
    job = _go(tmp_path, monkeypatch, fake)
    assert job.status == "done", job.error
    user = fake.relation_user()
    assert "FOCO DA PESQUISA" not in user and "Ciclo Recéxis-Recin" in user  # os verbetes do par valem sempre
    assert not any("Objetivo da pesquisa" in x for x in fake.inputs)


def test_leitura_de_outro_termo_nao_vale(tmp_path, monkeypatch):
    fake = PairMS()
    job = _go(tmp_path, monkeypatch, fake, queryPlan={**PLAN, "term": "Tenepes e Ofiex"})
    assert job.status == "done", job.error
    assert "FOCO DA PESQUISA" not in fake.relation_user()


def test_semantica_busca_pelo_objetivo(tmp_path, monkeypatch):
    fake = PairMS()
    job = _go(tmp_path, monkeypatch, fake, queryPlan=PLAN, searchType="hybrid")
    assert job.status == "done", job.error
    # as buscas de cada conceito correm em paralelo à do objetivo: vale a presença, não a ordem
    assert "Recin e Recéxis. " + PLAN["intencao"] in fake.semantic


def test_textos_do_foco():
    assert plan_objective(None) == "" and plan_focus({"intencao": ""}) == ""
    assert plan_objective(PLAN) == ("Objetivo da pesquisa: Estudar como a recin e a recéxis se influenciam mutuamente. "
                                    "Moldura: interação (influência mútua, nos dois sentidos).")
    area = {**PLAN, "tipo": "area", "moldura": "", "sentido": "", "recorte": "Psicologia", "perguntas": []}
    assert plan_focus(area).splitlines() == ["FOCO DA PESQUISA:", f"Intenção: {PLAN['intencao']}", "Recorte: Psicologia"]


def test_relacao_traz_a_terminologia_de_cada_conceito(tmp_path, monkeypatch):
    import docx

    job = _go(tmp_path, monkeypatch, PairMS(), queryPlan=PLAN)
    assert job.status == "done", job.error
    parts = job.result["parts"]
    assert [p["term"] for p in parts] == ["Recin", "Recéxis"]
    for p in parts:  # só as seções que leem a palavra (sem o corpus): nada da Compreensão
        assert set(p["modules"]) == {"definicao_lexicografica", "etimologia", "sinonimia", "traducao", "cognatos"}
    texts = [x.text for x in docx.Document(str(tmp_path / job.id / job.result["docx"])).paragraphs]
    assert "Recin: Terminologia" in texts and "Recéxis: Terminologia" in texts


def test_uma_enciclopedia_so():
    from app.research import one_encyclopedia

    assert one_encyclopedia(["lo", "ec_wv", "ec", "ec_authors"]) == ["lo", "ec"]
    assert one_encyclopedia(["ec_authors", "lo", "ec_wv"]) == ["ec", "lo"]
    assert one_encyclopedia(["lo", "ec_wv"]) == ["lo", "ec_wv"]


def test_vitrines_da_relacao_leem_os_encontrados_do_par(tmp_path, monkeypatch):
    """Na relação os conceitos não têm base própria: as vitrines leem os encontrados da relação (1.4.184)."""
    job = _go(tmp_path, monkeypatch, PairMS(), showcaseTotal=3)
    assert job.status == "done", job.error
    assert job.result["pensatas"], "a vitrine de pensatas não pode ficar vazia com o Léxico entre as obras"
