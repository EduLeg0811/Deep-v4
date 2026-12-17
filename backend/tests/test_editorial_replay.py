"""Portão editorial com respostas da rodada de aceite e serviços sem rede."""
import json
import socket
from pathlib import Path

import pytest
from docx import Document

from app import funnel, interpret, mainserver as ms, pipeline, report_docx
from app.citations import CITE_RE, ids_in, normalize_cite_punctuation
from app.routes_research import ResearchRequest
from app.prompts_multi import FOCO_SCHEMA
from app.prompts_multi import TABELAS_SCHEMA
from app.run_focus import REVIEW_SYSTEM, render_focus
from app.relation_helpers import question_queries, relacao_verificada
from app.tabelas import comparison_tables
from app.textutil import norm, plain
from app import mainserver_cache as ms_cache

FIXTURES = Path(__file__).parent / "fixtures" / "editorial"
STRESS = "consciencia-distincao-explicita"
COMPARISON = "codigo-pessoal-grupal"
GAP = "reserva-maxiproexis"
RECORDED_DECISIONS_MODEL = "gpt-6-luna"


@pytest.fixture(autouse=True)
def sem_rede(monkeypatch):
    from app.thesaurus import service as th_service
    from app.thesaurus.thesaurus import Thesaurus

    # Failed deriva de BaseException. As recuperações do app não escondem uma tentativa de rede.
    def forbidden(*args, **kwargs):
        pytest.fail("O replay editorial tentou acessar a rede.")

    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(ms._session, "request", forbidden)
    # O replay editorial não depende do tesauro local em disco (pode variar entre revisões do corpus).
    monkeypatch.setattr(th_service, "current", lambda: Thesaurus())


class Replay:
    def __init__(self, data):
        self.data = data
        self.texts = {row["id"]: row["text"] for row in data["citacoes"]}

    def llm(self, system, user, *, response_schema, **kwargs):
        if response_schema is interpret.SCHEMA:
            assert self.data["consulta"] in user
            payload = self.data["leitura"]
        elif response_schema is FOCO_SCHEMA:
            payload = self.data["revisao"] if system == REVIEW_SYSTEM else self.data["rascunho"]
            units = (payload.get("sintese") or []) + [
                claim for answer in payload["respostas"] for claim in answer["afirmacoes"]
            ]
            assert {ref for claim in units for ref in claim["fontes"]} <= ids_in(user)
        elif response_schema is TABELAS_SCHEMA:
            payload = self.data["tabelas"]
            assert ids_in(user) == set(self.data["escopo_tabelas"])
        else:
            pytest.fail("O replay recebeu uma etapa de geração sem resposta gravada.")
        return json.dumps(payload, ensure_ascii=False)

    def decide(self, input_text, questions):
        answers = self.data["decisoes"]
        results = []
        for question in questions:
            key = ms_cache.decision_key(input_text, question, RECORDED_DECISIONS_MODEL)
            if key not in answers:
                pytest.fail(f"Decisão sem gravação na etapa {ms._decision_stage.get()}: "
                            f"{question['instructions'][:180]}")
            results.append({**answers[key], "name": question["name"]})
        return results

    def prepare(self):
        typed = self.data["consulta"]
        plan = interpret.plan(interpret.read(typed), typed)
        assert plan is not None
        return ResearchRequest(term=plan["term"], multiMode=plan["mode"], queryPlan=plan,
                               porteiraTyped=typed).model_dump(exclude_none=True)

    def verify_relation(self, plan, *, draft=None, revise=True):
        case = self.data
        questions = {f"q{i}": q for i, q in enumerate(plan["perguntas"], 1)}
        scoped = {cid: set(ids) for cid, ids in case["fontes_por_pergunta"].items()}

        def review(missing, _):
            revised = (case["revisao"] or {}).get("respostas", [])
            return [row for row in revised if row["id"] in missing] if revise else []

        status, blocks, definitions = relacao_verificada(
            case["rascunho"] if draft is None else draft, case["conjuntas"], set(case["individuais"]),
            self.texts, questions, scoped=scoped, review=review)
        return {"estado": status, "blocos": blocks, "definologia": definitions, "done": True}

    def build_word(self, path, settings, section, **result):
        snapshot = {"term": settings["term"], "query": settings["porteiraTyped"], "settings": settings,
                    "result": {"citations": self.data["citacoes"], **result}}
        return Document(report_docx.build_report(snapshot, path, plan=[section]))

    def ids(self):
        return set(self.texts)

    def export(self, only):
        return [row for row in self.data["citacoes"] if row["id"] in only]


def load_replay(case, monkeypatch):
    data = json.loads((FIXTURES / f"{case}.json").read_text(encoding="utf-8"))
    replay = Replay(data)
    monkeypatch.setattr(ms, "llm", replay.llm)
    monkeypatch.setattr(ms, "decide", replay.decide)
    return replay


def word_text(text):
    return " ".join(plain(CITE_RE.sub(lambda m: m.group(1).replace("T", "").replace(", ", ","), text)).split())


def expected_with_current_punctuation(items):
    return [{**item, "texto": normalize_cite_punctuation(item["texto"])} for item in items]


def assert_word_answers(document, expected):
    paragraphs = [word_text(p.text) for p in document.paragraphs]
    for item in expected:
        title = word_text(item.get("titulo") or item["pergunta"])
        body = word_text(item["texto"])
        assert any(title in paragraph and body in " ".join(paragraphs[i:i + 4])
                   for i, paragraph in enumerate(paragraphs)), title


def test_cinco_alvos_e_fontes_por_subpergunta(monkeypatch, tmp_path):
    replay = load_replay(STRESS, monkeypatch)
    settings = replay.prepare()
    plan = settings["queryPlan"]
    assert plan["conceitos"] == ["Consciência", "Soma", "Energossoma", "Conscin", "Consciex"]
    assert [group["alvos"] for group in plan["escopos"].values()] == [
        ["Consciência", "Soma", "Energossoma"], ["Conscin", "Consciex"], ["Consciência", "Conscin", "Consciex"],
    ]
    run = pipeline.ResearchRun(pipeline.Job(settings["term"], settings))
    assert run.parts == plan["conceitos"] and " | " in run.lex_query
    anchors = tuple(plan["escopos"]["q3"]["alvos"])
    variants = question_queries(anchors, plan["perguntas"][2], {term: norm(term) for term in anchors})
    assert any("classi* & dimens*" in variant for variant in variants)

    relation = replay.verify_relation(plan)
    answers = relation["blocos"]["perguntas"]["itens"]
    assert answers == expected_with_current_punctuation(replay.data["esperado"])
    assert len(answers) == 3 and {row["estado"] for row in answers} == {"respondida"}
    assert "veículos e as dimensões existenciais" in answers[2]["texto"]
    assert {"Conscininologia"} <= {row["title"] for row in replay.export(set(answers[2]["citacoes"]))}
    assert_word_answers(replay.build_word(tmp_path / "cinco-alvos.docx", settings, "relacao",
                                          relation=relation, multi={"parts": run.parts}), answers)


def test_mapa_de_perguntas_reaplica_as_notas_dentro_de_cada_grupo(monkeypatch):
    replay = load_replay(STRESS, monkeypatch)
    questions = replay.prepare()["queryPlan"]["perguntas"]
    scope = replay.data["fontes_por_pergunta"]
    scores = replay.data["notas_por_trecho"]
    ids = list(scores)
    entries = [{"item": {"text": replay.texts[cid]}} for cid in ids]
    eligible = {i: set(scope[f"q{i + 1}"]) for i in range(len(questions))}

    def rerank(_, batch, **kwargs):
        answers = []
        for question in batch:
            qi, ei = (int(value) for value in question["name"][1:].split("|"))
            cid = ids[ei]
            key = f"p{qi + 1}"
            assert cid in eligible[qi]
            note = scores[cid].get(key)
            if note is not None:
                answers.append({"name": question["name"], "type": "score",
                                "score": note * (len(funnel.LEVELS) - 1) / 10})
        return answers

    monkeypatch.setattr(ms, "decide", rerank)
    result = funnel.question_map("Consciência e suas condições", questions, entries, ids, eligible=eligible)
    assert result is not None
    assert [row["pergunta"] for row in result] == questions
    assert all(set(row["ids"]) <= eligible[i] for i, row in enumerate(result))
    taxonomy = next(row["id"] for row in replay.data["citacoes"] if row.get("title") == "Conscininologia")
    assert result[2]["ids"][0] == taxonomy
    assert taxonomy not in result[0]["ids"]


def test_fonte_de_outra_pergunta_e_lacuna_na_revisao(monkeypatch, tmp_path):
    replay = load_replay(STRESS, monkeypatch)
    settings = replay.prepare()
    plan = settings["queryPlan"]
    draft = replay.data["rascunho"]
    scopes = replay.data["fontes_por_pergunta"]
    foreign = sorted(set(scopes["q1"]) - set(scopes["q3"]))[0]
    third = next(row for row in draft["respostas"] if row["id"] == "q3")
    third["afirmacoes"] = [
        *third["afirmacoes"][:2],
        {"texto": "Afirmação inserida para testar a separação das fontes.", "fontes": [foreign]},
    ]
    relation = replay.verify_relation(plan, draft=draft, revise=False)
    third_result = relation["blocos"]["perguntas"]["itens"][2]
    assert foreign not in third_result["citacoes"]
    assert "Afirmação inserida" not in third_result["texto"]
    assert third_result["estado"] == "parcial" and "parte da resposta" in third_result["texto"]
    document = replay.build_word(tmp_path / "parcial.docx", settings, "relacao",
                                 relation=relation, multi={"parts": plan["conceitos"]})
    assert_word_answers(document, [third_result])


def test_comparacao_explicita_e_tabelas_no_word(monkeypatch, tmp_path):
    replay = load_replay(COMPARISON, monkeypatch)
    settings = replay.prepare()
    plan = settings["queryPlan"]
    parts = ["Código Pessoal de Cosmoética", "Código Grupal de Cosmoética"]
    assert plan["conceitos"] == parts and plan["mode"] == "relation"
    assert not interpret.scoped_only(plan)
    relation = replay.verify_relation(plan)
    assert relation["estado"] == "documentada"
    assert relation["blocos"]["perguntas"]["itens"] == expected_with_current_punctuation(replay.data["esperado"])
    excerpts = "\n".join(f"[{cid}] {replay.texts[cid]}" for cid in replay.data["escopo_tabelas"])
    relation.update(comparison_tables(parts, {"relation": relation}, excerpts, settings, [], replay))
    expected = [
        {**table, "linhas": [{**row, "celulas": [normalize_cite_punctuation(cell) for cell in row["celulas"]]}
                             for row in table["linhas"]]}
        for table in replay.data["tabelas_esperadas"]
    ]
    assert relation["tabelas"] == expected and len(expected) == 2
    document = replay.build_word(tmp_path / "comparacao.docx", settings, "relacao", relation=relation, multi={"parts": parts})
    actual = [[[word_text(cell.text) for cell in row.cells] for row in table.rows] for table in document.tables]
    assert actual == [[["Critério", *parts], *[[word_text(row["criterio"]), *map(word_text, row["celulas"])]
                                               for row in table["linhas"]]] for table in expected]


def test_estudo_ficticio_preserva_a_resposta_e_a_lacuna(monkeypatch, tmp_path):
    replay = load_replay(GAP, monkeypatch)
    settings = replay.prepare()
    data = replay.data
    focus = render_focus(settings["term"], data["sentido"], settings["queryPlan"], settings,
                         data["blocos"], [], replay.texts, canon=data["canon"])
    answers = focus["respostas"]
    assert answers == expected_with_current_punctuation(data["esperado"])
    assert [row["estado"] for row in answers] == ["respondida", "insuficiente"]
    assert "bem da coletividade" in answers[0]["texto"] and "tarefa do esclarecimento" in answers[0]["texto"]
    assert "MX-261120" in answers[1]["pergunta"] and not ids_in(answers[1]["texto"])
    document = replay.build_word(tmp_path / "lacuna.docx", settings, "foco", focus=focus)
    assert_word_answers(document, answers)
