"""Etapa 3 da leitura da consulta: o card «Foco da pesquisa» (área, contexto, pergunta) num conceito só. Sem rede."""
import json

from app import interpret
from app.prompts_multi import FOCO_SCHEMA
from app.run_focus import render_focus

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
        self.focus_ref = "T1"
        self.focus_q: list[str] = []
        self.inputs: list[str] = []

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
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
        if questions and "Afirmação candidata:" in questions[0]["instructions"]:
            return [{**a, "probability": 0.05} for a in out]
        return out

    def llm(self, system, user, **k):
        if k.get("response_schema") is FOCO_SCHEMA:
            self.focus_user = user
            return json.dumps({"sintese": [{"texto": "A recin é renovação íntima.", "fontes": [self.focus_ref]}],
                               "respostas": [{"id": "q1", "afirmacoes": [
                                   {"texto": "Os trechos falam em reeducação.", "fontes": [self.focus_ref]}]},
                                             {"id": "q2", "afirmacoes": []}]})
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
    job = _run(tmp_path, monkeypatch, fake, term="Recin", queryPlan=PLAN, porteiraTyped="recin segundo a Psicologia",
               cardsBlocos=["nenhum"])
    assert job.status == "done", job.error
    f = job.result["focus"]
    assert f["done"] and f["recorte"] == "Psicologia" and f["reading"] == {"blocos": 1, "citacoes": 1}
    assert f["content"].startswith("### Síntese\nA recin é renovação íntima")
    assert [x["estado"] for x in f["respostas"]] == ["respondida", "insuficiente"]
    assert f"### {PLAN['perguntas'][1]}\nOs trechos não respondem a esta pergunta." in f["content"]
    assert "FOCO DA PESQUISA (consulta digitada: «recin segundo a Psicologia»)" in fake.focus_user
    assert "Recorte: Psicologia" in fake.focus_user and "ITENS DOS BLOCOS DO CONCEITO" in fake.focus_user
    assert "## Definologia\n- Definição: A recin é renovação íntima [T1]." in fake.focus_user
    assert not fake.focus_q  # não relê a canônica: sem notas pelo foco


def test_foco_rejeita_citacao_fora_dos_blocos_e_da_selecao(tmp_path, monkeypatch):
    _com_blocos(monkeypatch, [{"titulo": "Definição", "texto": "A recin é renovação íntima [T2].", "citacoes": ["T2"]}])
    fake = FocusMS()
    fake.focus_ref = "T9999"
    job = _run(tmp_path, monkeypatch, fake, term="Recin", queryPlan={**PLAN, "termos_foco": []})
    f = job.result["focus"]
    assert "[T9999]" not in f["content"] and f["citacoesRemovidas"] == 2


def test_foco_sem_blocos_pode_usar_a_definicao_fixa(monkeypatch):
    from app import mainserver as ms

    def llm(system, user, **kwargs):
        assert "TRECHOS FIXOS DA BASE CANÔNICA" in user
        return json.dumps({"sintese": [], "respostas": [{"id": "q1", "afirmacoes": [
            {"texto": "A recin é renovação íntima.", "fontes": ["T1"]},
        ]}]})

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", lambda _, qs: [
        {"name": q["name"], "type": "choice", "probabilities": [{"value": "integral", "probability": 0.98}]}
        for q in qs if q["type"] == "choice"
    ])
    plan = {"intencao": "Definir a recin.", "perguntas": ["O que é a recin?"]}
    f = render_focus("Recin", "", plan, {}, {}, [], {"T1": "A recin é renovação íntima."},
                     canon=[{"id": "T1", "pinned": True}])
    assert f["reading"]["blocos"] == 0 and "[T1]" in f["content"]
    assert f["respostas"][0]["estado"] == "respondida"


def test_foco_sem_blocos_ou_fonte_canonica_se_abstem(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("Foco sem evidência não deve redigir")

    monkeypatch.setattr("app.run_focus.ms.llm", unexpected)
    f = render_focus("Recin", "", PLAN, {}, {}, [], {})
    assert "Sem blocos da Compreensão" in f["note"] and "error" not in f
    assert all(x["estado"] == "insuficiente" for x in f["respostas"])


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


def test_foco_rejeita_ids_trocados_duplicados_e_texto_sem_fonte(monkeypatch):
    payload = {"sintese": [], "respostas": [
        {"id": "q3", "afirmacoes": [{"texto": "Pergunta fabricada", "fontes": ["T1"]}]},
        {"id": "q2", "afirmacoes": [{"texto": "Primeira versão", "fontes": ["T1"]}]},
        {"id": "q2", "afirmacoes": [{"texto": "Segunda versão", "fontes": ["T1"]}]},
        {"id": "q1", "afirmacoes": [{"texto": "Alegação sem fonte", "fontes": ["T99"]}]},
    ]}
    monkeypatch.setattr("app.run_focus.ms.llm", lambda *a, **kw: json.dumps(payload))
    blocks = {"definologia": {"itens": [{"texto": "Trecho [T1, T2]"}]}}
    out = render_focus("Recin", "", PLAN, {}, blocks, [], {"T1": "Trecho", "T2": "Trecho 2"})
    assert [row["pergunta"] for row in out["respostas"]] == PLAN["perguntas"]
    assert all(row["estado"] == "insuficiente" for row in out["respostas"])
    assert out["citacoesRemovidas"] == 1 and out["reading"]["citacoes"] == 2
    assert "Alegação" not in out["content"] and "fabricada" not in out["content"]


def test_foco_recupera_distincao_em_trecho_canonico_do_recorte(monkeypatch):
    from app import mainserver as ms

    def llm(system, user, **kwargs):
        assert "[T2] Devoluções" in user and "[T3] Empréstimos" not in user
        return json.dumps({"sintese": [], "respostas": [{"id": "q1", "afirmacoes": [
            {"texto": "Devoluções podem ser feitas por correio.", "fontes": ["T2"]},
        ]}]})

    def decide(_, questions):
        return [{"name": q["name"], "type": "choice", "probabilities": [
            {"value": "integral", "probability": 0.95}]} for q in questions]

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", decide)
    plan = {"intencao": "Verificar a devolução.", "perguntas": ["Como devolver?"], "termos_foco": ["correio"]}
    blocks = {"definologia": {"itens": [{"texto": "O regulamento é público. [T1]"}]}}
    texts = {"T1": "O regulamento é público.", "T2": "Devoluções podem ser feitas por correio.", "T3": "Empréstimos."}
    out = render_focus("Regulamento", "", plan, {}, blocks, [], texts, canon=[{"id": "T2"}, {"id": "T3"}])
    assert out["respostas"][0]["estado"] == "respondida"
    assert "correio [T2]." in out["content"]


def test_foco_reserva_definicao_literal_e_trecho_para_cada_pergunta():
    from app.run_focus import _focus_sources

    texts = {"T1": "Definição literal sem as palavras do recorte.",
             "T2": "Gratuidade dos empréstimos.",
             "T3": "Validade anual da credencial."}
    texts.update({f"T{i}": "Gratuidade dos empréstimos e dos empréstimos." for i in range(4, 14)})
    canon = [{"id": cid, "pinned": cid == "T1"} for cid in texts]
    sources = _focus_sources(canon, ["empréstimos"], texts,
                             {"q1": "Há gratuidade?", "q2": "Qual é a validade da credencial?"})
    assert list(sources)[:3] == ["T1", "T2", "T3"]
    assert len(sources) == 8


def test_foco_revisa_apenas_resposta_com_verificacao_falha(monkeypatch):
    from app import mainserver as ms
    from app.run_focus import REVIEW_SYSTEM

    texts = {"T1": "O empréstimo dura sete dias e pode ser renovado uma vez."}
    plan = {"intencao": "Entender o prazo e a renovação.",
            "perguntas": ["Qual o prazo do empréstimo?", "Qual o valor da multa?"]}
    review_calls = []

    def llm(system, user, **kwargs):
        if system == REVIEW_SYSTEM:
            review_calls.append(user)
            claim = "O empréstimo dura sete dias."
        else:
            claim = "O empréstimo dura sete dias úteis."
        claims = [{"texto": claim, "fontes": ["T1"]}]
        if system == REVIEW_SYSTEM:
            claims.append({"texto": "O prazo pode ser renovado por sete dias úteis.", "fontes": ["T1"]})
        return json.dumps({"sintese": [], "respostas": [
            {"id": "q1", "afirmacoes": claims},
            {"id": "q2", "afirmacoes": []},
        ]})

    def decide(_, questions):
        return [
            {"name": q["name"], "type": "predicate", "probability": 0.95 if q["name"] == "q1" else 0.02}
            if q["type"] == "predicate" else
            {"name": q["name"], "type": "choice",
             "probabilities": [{"value": "parcial" if "sete dias úteis" in q["instructions"] else "integral",
                                "probability": 0.98}]}
            for q in questions
        ]

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", decide)
    out = render_focus("Empréstimo", "", plan, {}, {}, [], texts, canon=[{"id": "T1", "pinned": True}])
    assert len(review_calls) == 1 and "Qual o valor da multa?" not in review_calls[0]
    assert out["revisao"] == {"perguntas": ["q1"], "confirmadas": ["q1"]}
    assert out["respostas"][0]["texto"] == "O empréstimo dura sete dias [T1]."
    assert [row["estado"] for row in out["respostas"]] == ["respondida", "insuficiente"]


def test_word_traz_o_foco(tmp_path, monkeypatch):
    import docx

    _com_blocos(monkeypatch, [{"titulo": "Definição", "texto": "A recin é renovação íntima [T1].", "citacoes": ["T1"]}])
    job = _run(tmp_path, monkeypatch, FocusMS(), term="Recin", queryPlan=PLAN)
    texts = [p.text for p in docx.Document(str(tmp_path / job.id / job.result["docx"])).paragraphs]
    i = texts.index("Foco da Pesquisa")
    assert PLAN["intencao"] in texts[i:i + 4] and "Síntese" in texts


def test_foco_publica_unidades_confirmadas_de_resposta_parcial(monkeypatch):
    payload = {"sintese": [], "respostas": [{"id": "q1", "afirmacoes": [
        {"texto": "A recin envolve reeducação.", "fontes": ["T1"]},
        {"texto": "A recin exige isolamento.", "fontes": ["T2"]},
    ]}]}
    monkeypatch.setattr("app.run_focus.ms.llm", lambda *a, **kw: json.dumps(payload))

    def decide(_, questions):
        return [{"name": q["name"], "type": "choice", "probabilities": [
            {"value": "integral" if "reeducação" in q["instructions"] else "parcial", "probability": 0.95}
        ]} for q in questions]

    monkeypatch.setattr("app.run_focus.ms.decide", decide)
    result = render_focus("Recin", "", PLAN, {}, {"definologia": {"itens": [{"texto": "Base [T1, T2]"}]}}, [],
                          {"T1": "A recin envolve reeducação.", "T2": "A recin envolve reflexão."})
    assert [row["estado"] for row in result["respostas"]] == ["parcial", "insuficiente"]
    assert "reeducação [T1]." in result["content"]
    assert "sem confirmação" in result["content"] and "isolamento" not in result["content"]


def test_foco_distingue_fontes_insuficientes_de_falha_da_verificacao(monkeypatch):
    from app import mainserver as ms

    block = {"definologia": {"itens": [{"texto": "A biblioteca empresta livros por sete dias. [T1]"}]}}
    texts = {"T1": "A biblioteca empresta livros por sete dias."}
    plan = {"intencao": "Verificar o regulamento.", "perguntas": ["Qual é o prazo?", "Qual é a multa?"]}
    responses = {"sintese": [], "respostas": [{"id": "q1", "afirmacoes": [
        {"texto": "A biblioteca empresta livros por sete dias.", "fontes": ["T1"]}
    ]}, {"id": "q2", "afirmacoes": []}]}
    monkeypatch.setattr(ms, "llm", lambda *args, **kwargs: json.dumps(responses))
    monkeypatch.setattr(ms, "decide", lambda _, qs: [{"name": q["name"], "type": "unavailable"} for q in qs])
    out = render_focus("Regulamento", "", plan, {}, block, [], texts)
    assert [q["estado"] for q in out["respostas"]] == ["indisponivel", "insuficiente"]
    assert "não pôde ser confirmada" in out["content"]

    def broken(*args, **kwargs):
        raise ConnectionError("MainServer indisponível")

    monkeypatch.setattr(ms, "llm", broken)
    out = render_focus("Regulamento", "", plan, {}, block, [], texts)
    assert all(q["estado"] == "indisponivel" for q in out["respostas"])


def test_foco_recupera_aspecto_central_omitido_no_rascunho(monkeypatch):
    from app import mainserver as ms

    raw = {"sintese": [], "respostas": [{"id": "q1", "afirmacoes": [
        {"texto": "O acesso ao acervo é gratuito.", "fontes": ["T1"]}
    ]}, {"id": "q2", "afirmacoes": []}]}
    monkeypatch.setattr(ms, "llm", lambda *args, **kwargs: json.dumps(raw))

    def decide(_, questions):
        return [
            {"name": q["name"], "type": "predicate",
             "probability": 0.97 if "condições de acesso" in q["instructions"] and "credencial" in q["instructions"] else 0.02}
            if q["type"] == "predicate" else
            {"name": q["name"], "type": "choice", "probabilities": [{"value": "integral", "probability": 0.99}]}
            for q in questions
        ]

    monkeypatch.setattr(ms, "decide", decide)
    texts = {"T1": "O acesso ao acervo é gratuito.", "T2": "A consulta ao acervo exige credencial."}
    blocks = {"caracterologia": {"itens": [
        {"texto": f"{text} [{ref}]", "sustentacao": "conferida"} for ref, text in texts.items()
    ]}}
    plan = {"intencao": "Entender as regras da biblioteca",
            "perguntas": ["Quais são as condições de acesso ao acervo?", "Qual é o valor da multa?"]}
    result = render_focus("Biblioteca", "", plan, {}, blocks, [], texts)
    assert "exige credencial" in result["respostas"][0]["texto"]
    assert result["respostas"][1]["estado"] == "insuficiente"
    assert result["cobertura"]["q1"]["incluidas"] == 1
