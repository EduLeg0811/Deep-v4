"""Orquestrador (orchestrator.py): a tabela de cada aba, a conferência do diretor e a pesquisa seguindo-os. Sem rede."""
import json

from app import interpret, orchestrator

from .test_focus_card import PLAN as AREA, FocusMS
from .test_pipeline_offline import _run
from .test_query_plan_research import PLAN as REL


def test_tabela_por_tipo():
    rel = orchestrator.table(REL, "Recin e Recéxis", ["Recin", "Recéxis"])["abas"]
    assert rel["terminologia"]["termos"] == ["Recin", "Recéxis"] and rel["compreensao"]["escopo"] == "a relação"
    assert rel["interrelacoes"]["escopo"] == "o par" and rel["semantica"]["consulta"].startswith("Recin e Recéxis. ")
    area = orchestrator.table(AREA, "Recin", [])["abas"]
    assert area["terminologia"]["termos"] == ["Recin"] and "Recorte: Psicologia" in area["compreensao"]["objetivo"]
    assert area["interrelacoes"]["prioridades"] == AREA["termos_foco"]
    # toda consulta abre com a definição: na relação, a relação inteira e cada conceito
    assert rel["compreensao"]["definicao"].startswith("Definir a relação entre «Recin» e «Recéxis»")
    assert orchestrator.table(None, "Recin", [])["abas"]["compreensao"]["definicao"] == "Definir «Recin» pelo corpus, antes de estudá-lo."
    plain = orchestrator.table(None, "Recin", [])["abas"]
    assert plain["semantica"]["consulta"] == "Recin" and not plain["compreensao"]["objetivo"]
    assert all(v["origem"] == "tabela" for v in plain.values())


def test_conferencia_do_diretor(monkeypatch):
    monkeypatch.setattr(interpret, "_canonical", lambda c: c)
    base = orchestrator.table(REL, "Recin e Recéxis", ["Recin", "Recéxis"])
    data = {"compreensao": {"objetivo": "Mostrar como a recin sustenta a recéxis e vice-versa.", "porque": "a moldura"},
            "interrelacoes": {"prioridades": ["Interação", "Recin", "Proéxis", "Começo", "Inexistente"], "porque": "x"},
            "semantica": {"consulta": "influência mútua entre os dois", "porque": "sem o conceito"},
            "vitrines": {"foco": "Selecionar verbetes sobre mudança íntima em geral.", "porque": "sem o conceito"}}
    near = {"Recin": ["Proéxis", "Cosmoética"], "Recéxis": ["Proéxis", "Interação"]}
    out = orchestrator.review(data, base, REL, near, ["Recin", "Recéxis"])
    t = out["abas"]
    assert out["fonte"] == "diretor"
    assert t["terminologia"]["origem"] == t["familia"]["origem"] == "tabela"  # fora do diretor
    assert t["compreensao"]["origem"] == "diretor" and t["compreensao"]["definicao"]  # o diretor não tira a definição
    assert t["interrelacoes"]["prioridades"] == ["Proéxis"]  # sem a moldura, o conceito e o que não é vizinho
    assert t["semantica"]["origem"] == "tabela" and t["vitrines"]["origem"] == "tabela"  # não citam nenhum conceito
    assert orchestrator.review(None, base, REL, {}, [])["fonte"] == "tabela"


def test_objetivo_sempre_rotulado():
    assert orchestrator.objective_line("Selecionar trechos sobre a recin.") == "Objetivo da pesquisa: Selecionar trechos sobre a recin."
    assert orchestrator.objective_line("Objetivo da pesquisa: x") == "Objetivo da pesquisa: x"
    assert orchestrator.objective_line("") == ""


class DirectorMS(FocusMS):
    """A IA do diretor responde com uma orquestração; a busca semântica grava a frase pedida."""

    def __init__(self, reply=None):
        super().__init__()
        self.reply = reply
        self.semantic: list[str] = []

    def install(self, mp):
        super().install(mp)
        from app import pipeline
        mp.setattr(pipeline.ms, "semantic_overview",
                   lambda q, *a, **k: (self.semantic.append(q) if k.get("use_rag", True) else None) or {"groups": []})

    def llm(self, system, user, **k):
        if k.get("response_schema") is orchestrator.SCHEMA:
            return json.dumps(self.reply)
        return super().llm(system, user, **k)


REPLY = {"compreensao": {"objetivo": "Trechos que mostrem a recin como processo psicológico de mudança.", "porque": "o recorte"},
         "interrelacoes": {"prioridades": [], "porque": "-"},
         "semantica": {"consulta": "recin como mudança psicológica íntima", "porque": "o recorte"},
         "vitrines": {"foco": "Verbetes e pensatas sobre a recin vista pela Psicologia.", "porque": "o recorte"}}


def test_pesquisa_segue_o_diretor(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator, "neighbors", lambda c: {"Recin": ["Recexologia"]})
    fake = DirectorMS(REPLY)
    job = _run(tmp_path, monkeypatch, fake, term="Recin", queryPlan=AREA, porteiraTyped="recin segundo a Psicologia",
               searchType="hybrid")
    assert job.status == "done", job.error
    o = job.result["orchestration"]
    assert o["fonte"] == "diretor" and o["abas"]["semantica"]["origem"] == "diretor"
    assert fake.semantic[0] == "recin como mudança psicológica íntima"  # a busca pelo sentido (as demais são das bases)
    # o objetivo do diretor nas notas, rotulado
    assert any("Objetivo da pesquisa: Trechos que mostrem a recin como processo" in x for x in fake.inputs)


def test_word_traz_a_organizacao(tmp_path, monkeypatch):
    import docx

    from app.report_docx import build_report

    monkeypatch.setattr(orchestrator, "neighbors", lambda c: {})
    job = _run(tmp_path, monkeypatch, DirectorMS(REPLY), term="Recin", queryPlan=AREA)
    texts = [p.text for p in docx.Document(str(tmp_path / job.id / job.result["docx"])).paragraphs]
    assert "Como a Pesquisa foi Organizada" not in texts
    docx_path = build_report(job.snapshot(), tmp_path / job.id / "organizacao.docx", plan=["orquestracao"])
    texts = [p.text for p in docx.Document(docx_path).paragraphs]
    i = texts.index("Como a Pesquisa foi Organizada")
    assert any(t.startswith("Orquestrador (IA, gpt-6.1-terra)") for t in texts[i:i + 3])
    assert any(t.startswith("Busca semântica: recin como mudança psicológica íntima (IA)") for t in texts[i:i + 20])


def test_perguntas_e_lentes_do_diretor(monkeypatch):
    monkeypatch.setattr(interpret, "_canonical", lambda c: c)
    rel_base = orchestrator.table(REL, "Recin e Recéxis", ["Recin", "Recéxis"])
    assert rel_base["abas"]["perguntas"]["lista"] == REL["perguntas"]  # a tabela: as perguntas da leitura
    assert rel_base["abas"]["blocos"]["lentes"] == {}
    data = {"perguntas": {"lista": ["Como a recin antecede a recéxis?", "Qual é a sua opinião?",
                                    "Como a recin antecede a recéxis?", "A recéxis consolida a recin?"], "porque": "afinadas"},
            "blocos": {"especialidades": "a ligação com a Psicologia", "desambiguacao": "", "porque": "x"}}
    t = orchestrator.review(data, rel_base, REL, {}, ["Recin", "Recéxis"])["abas"]
    # sem o conceito («opinião») e repetida saem; na relação, as lentes não valem (não há triagem das bases temáticas)
    assert t["perguntas"]["lista"] == ["Como a recin antecede a recéxis?", "A recéxis consolida a recin?"]
    assert t["perguntas"]["origem"] == "diretor" and t["blocos"]["origem"] == "tabela"
    area_base = orchestrator.table(AREA, "Recin", [])
    t = orchestrator.review(data, area_base, AREA, {}, [])["abas"]
    assert t["blocos"]["lentes"] == {"especialidades": "a ligação com a Psicologia"} and t["blocos"]["origem"] == "diretor"
    one = {"perguntas": {"lista": ["Como a recin começa?"]}}  # uma só não basta: ficam as da leitura
    assert orchestrator.review(one, area_base, AREA, {}, [])["abas"]["perguntas"]["origem"] == "tabela"
