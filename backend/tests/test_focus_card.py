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
        self.inputs: list[str] = []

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
        with self.lock:
            self.inputs.append(input_text)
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


def _com_blocos(monkeypatch, itens):
    """Os blocos do conceito no fim da pesquisa (o fake não redige blocos)."""
    from app import blocos_run

    orig = blocos_run.collect

    def collect(run):
        orig(run)
        run.r.setdefault("blocos", {}).setdefault("Recin", {})["definologia"] = {"itens": itens}

    monkeypatch.setattr(blocos_run, "collect", collect)


def test_foco_e_uma_sintese_dos_blocos(tmp_path, monkeypatch):
    _com_blocos(monkeypatch, [{"titulo": "Definição", "texto": "A recin é renovação íntima [T1].", "citacoes": ["T1"]}])
    fake = FocusMS()
    job = _run(tmp_path, monkeypatch, fake, term="Recin", queryPlan=PLAN, porteiraTyped="recin segundo a Psicologia")
    assert job.status == "done", job.error
    f = job.result["focus"]
    assert f["done"] and f["recorte"] == "Psicologia" and f["reading"] == {"blocos": 1, "citacoes": 1}
    assert f["content"].startswith("### Síntese\n**Pouca base:** a recin é renovação íntima")
    assert "### O que o corpus não cobre\n- A Psicologia convencional" in f["content"]
    assert "FOCO DA PESQUISA (consulta digitada: «recin segundo a Psicologia»)" in fake.focus_user
    assert "Recorte: Psicologia" in fake.focus_user and "ITENS DOS BLOCOS DO CONCEITO" in fake.focus_user
    assert "## Definologia\n- Definição: A recin é renovação íntima [T1]." in fake.focus_user
    assert not fake.focus_q  # não relê a canônica: sem notas pelo foco


def test_foco_so_cita_os_T_dos_blocos(tmp_path, monkeypatch):
    _com_blocos(monkeypatch, [{"titulo": "Definição", "texto": "A recin é renovação íntima [T2].", "citacoes": ["T2"]}])
    job = _run(tmp_path, monkeypatch, FocusMS(), term="Recin", queryPlan=PLAN)
    f = job.result["focus"]
    assert "[T1]" not in f["content"] and f["citacoesRemovidas"] == 2


def test_foco_sem_blocos_nao_redige(tmp_path, monkeypatch):
    fake = FocusMS()
    job = _run(tmp_path, monkeypatch, fake, term="Recin", queryPlan=PLAN)
    assert job.status == "done", job.error
    f = job.result["focus"]
    assert not f["content"] and "Sem blocos da Compreensão" in f["note"] and not fake.focus_user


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

    _com_blocos(monkeypatch, [{"titulo": "Definição", "texto": "A recin é renovação íntima [T1].", "citacoes": ["T1"]}])
    job = _run(tmp_path, monkeypatch, FocusMS(), term="Recin", queryPlan=PLAN)
    texts = [p.text for p in docx.Document(str(tmp_path / job.id / job.result["docx"])).paragraphs]
    i = texts.index("Foco da Pesquisa")
    assert PLAN["intencao"] in texts[i:i + 4] and "Síntese" in texts
