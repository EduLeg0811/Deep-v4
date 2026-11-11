"""Etapa 3 da leitura da consulta: o card «Foco da pesquisa» (área, contexto, pergunta) num conceito só. Sem rede."""
import json

from app import interpret
from app.prompts import FOCO_SCHEMA, foco_markdown

from .test_pipeline_offline import FakeMS, _run

PLAN = {"tipo": "area", "conceitos": ["Recin"], "moldura": "", "sentido": "", "recorte": "Psicologia",
        "intencao": "Estudar a recin sob a perspectiva da Psicologia.",
        "perguntas": ["Como a Psicologia compreende a recin?", "Que processos psicológicos a recin envolve?"],
        "termos_foco": ["psicologia", "psicológico", "terceira idade"], "term": "Recin", "mode": "single"}


class FocusMS(FakeMS):
    def __init__(self, score=3):
        super().__init__()
        self.score = score
        self.queries: list[str] = []
        self.focus_user = ""
        self.focus_q: list[str] = []

    def occurrences(self, term, sid, size, ordering="bm25", whole=0):
        out = super().occurrences(term, sid, size, ordering, whole)
        if out["results"]:  # um dos Encontrados de cada obra traz um termo do foco
            out["results"][0] = {**out["results"][0], "text": out["results"][0]["text"] + " Na terceira idade, também."}
        return out

    def boolean_search(self, q, sid, limit):
        with self.lock:
            self.queries.append(q)
        return super().boolean_search(q, sid, limit)

    def decide(self, input_text, questions, **k):
        out = super().decide(input_text, questions, **k)
        if questions and "foco desta pesquisa" in questions[0].get("instructions", ""):
            with self.lock:
                self.focus_q.append(input_text)
            return [{**a, "score": self.score} if a.get("type") == "score" else a for a in out]
        return out

    def llm(self, system, user, **k):
        if k.get("response_schema") is FOCO_SCHEMA:
            self.focus_user = user
            return json.dumps({"sintese": {"sintese": "pouca base", "texto": "A recin é renovação íntima [T1]."},
                               "respostas": [{"pergunta": "Como a Psicologia compreende a recin?", "sintese": "renovação",
                                              "texto": "Os trechos falam em reeducação [T1]."}],
                               "lacunas": ["a Psicologia convencional quase não aparece."]})
        return super().llm(system, user, **k)


def test_foco_busca_da_nota_e_redige(tmp_path, monkeypatch):
    fake = FocusMS()
    job = _run(tmp_path, monkeypatch, fake, term="Recin", queryPlan=PLAN, porteiraTyped="recin segundo a Psicologia")
    assert job.status == "done", job.error
    f = job.result["focus"]
    assert f["done"] and f["recorte"] == "Psicologia" and f["reading"]["literal"] > 0 and f["reading"]["chosen"] > 0
    assert f["content"].startswith("### Síntese\n**Pouca base:** a recin é renovação íntima")
    assert "### O que o corpus não cobre\n- A Psicologia convencional" in f["content"]
    # desde a 1.4.145 o foco filtra os Encontrados que trazem um termo do foco: sem busca própria no MainServer
    assert not any(" & (" in q for q in fake.queries)
    assert "FOCO DA PESQUISA (consulta digitada: «recin segundo a Psicologia»)" in fake.focus_user
    assert "Recorte: Psicologia" in fake.focus_user and "TRECHOS DO CORPUS SOBRE O FOCO" in fake.focus_user
    assert fake.focus_q and "Objetivo da pesquisa: Estudar a recin" in fake.focus_q[0]


def test_foco_sem_trechos_com_nota_nao_redige(tmp_path, monkeypatch):
    fake = FocusMS(score=0)
    job = _run(tmp_path, monkeypatch, fake, term="Recin", queryPlan=PLAN)
    assert job.status == "done", job.error
    f = job.result["focus"]
    assert not f["content"] and "Nenhum trecho da base canônica" in f["note"] and not fake.focus_user


def test_sem_foco_nao_ha_card(tmp_path, monkeypatch):
    for extra in ({}, {"queryPlan": {**PLAN, "tipo": "conceito"}}, {"queryPlan": {**PLAN, "term": "Proéxis"}}):
        job = _run(tmp_path, monkeypatch, FocusMS(), term="Recin", **extra)
        assert job.status == "done", job.error
        assert "focus" not in job.result


def test_termos_do_foco_na_leitura():
    plan = interpret.plan({"tipo": "area", "conceitos": ["Recin"], "moldura": "", "sentido": "", "recorte": "Psicologia",
                           "intencao": "Estudar a recin.", "perguntas": [],
                           "termos_foco": ["Psicologia", " psicológico. ", "recin", "psicologia", "x", "um termo longo demais aqui"]},
                          "recin segundo a Psicologia")
    assert plan["termos_foco"] == ["psicologia", "psicológico"]  # sem o conceito, repetidos, curtos e longos
    rel = interpret.plan({"tipo": "relacao", "conceitos": ["Recin", "Recéxis"], "moldura": "", "sentido": "",
                          "recorte": "", "intencao": "x", "perguntas": [], "termos_foco": ["algo"]}, "recin e recéxis")
    assert rel["termos_foco"] == []  # só área, contexto e pergunta


def test_markdown_do_foco():
    md = foco_markdown({"sintese": {"sintese": "s", "texto": "t"}, "respostas": [], "lacunas": []})
    assert md == "### Síntese\n**S:** t"


def test_word_traz_o_foco(tmp_path, monkeypatch):
    import docx

    job = _run(tmp_path, monkeypatch, FocusMS(), term="Recin", queryPlan=PLAN)
    texts = [p.text for p in docx.Document(str(tmp_path / job.id / job.result["docx"])).paragraphs]
    i = texts.index("Foco da Pesquisa")
    assert PLAN["intencao"] in texts[i:i + 4] and "Síntese" in texts
