"""A revisão do Orquestrador e os cards pulados (ADR 0002, lote 4: decisões 8 a 14), sem rede."""
import json
import threading
from types import SimpleNamespace

from app import mainserver as ms
from app import orchestrator, research, review

from .test_pipeline_offline import FakeMS, _run


class Warn:
    def __init__(self):
        self.items = []

    def add(self, x):
        self.items.append(x)


def _fake_run():
    return SimpleNamespace(st={}, term="Reurbex", r={}, feed_lock=threading.Lock(), warnings=Warn(),
                           tagged=lambda *a, **k: None)


def _card(text="Um item [T1]", **k):
    return {"label": "x", "content": text, "error": None, "ms": 0, **k}


def test_aprova_refaz_ate_tres_e_aponta_o_resto(monkeypatch):
    keys = ["sinonimologia", "desambiguacao", "especialidades", "analogias_campos", "analogias_parafatos", "foco"]
    verdicts = [{"card": k, "veredito": "refazer", "motivo": f"fraco {k}", "instrucao": f"faça {k}"} for k in keys]
    verdicts.append({"card": "inexistente", "veredito": "refazer", "motivo": "?", "instrucao": "?"})
    asked = {}

    def llm(system, user, **k):
        asked["user"] = user
        return json.dumps({"cards": verdicts})

    monkeypatch.setattr(ms, "llm", llm)
    run = _fake_run()
    cards = {k: _card() for k in keys}
    cards["analogias_atributos"] = _card()  # sem veredito: aprovado
    got = []

    def redo_of(k):
        def redo(instr):
            got.append((k, instr))
            return _card(f"Novo {k} [T2]")
        return redo

    redo = {k: redo_of(k) for k in keys if k != "foco"}
    stages = []
    info = review.run_review(run, "Reurbex", "", cards, redo, "o objetivo", on_stage=stages.append)
    assert stages and stages[0].startswith("Refazendo ")
    assert "o objetivo" in asked["user"] and '"podeRefazer": false' in asked["user"]  # o Foco não pode ser refeito
    can = [k for k in keys if k in redo]
    assert [k for k, _ in got] == can[:review.MAX_REDO]  # na ordem da revisão, até MAX_REDO (5 desde a 1.4.219)
    assert got[0][1] == "faça sinonimologia"
    assert info["redone"] == can[:review.MAX_REDO]
    assert set(info["pointed"]) == {"foco", *can[review.MAX_REDO:]}
    assert cards["sinonimologia"]["content"] == "Novo sinonimologia [T2]"
    assert cards["sinonimologia"]["review"]["status"] == "refeito"
    assert cards["foco"]["review"] == {"status": "apontado", "motivo": "fraco foco", "instrucao": "faça foco"}
    assert cards["analogias_atributos"]["review"]["status"] == "aprovado"
    assert run.r["cardRuns"]["desambiguacao"]["review"]["status"] == "refeito"
    assert run.r["cardRuns"]["desambiguacao"]["status"] == "done"  # o refeito passou pelo executor


def test_falha_da_revisao_mantem_os_cards(monkeypatch):
    def llm(*a, **k):
        raise TimeoutError("sem resposta")

    monkeypatch.setattr(ms, "llm", llm)
    run = _fake_run()
    cards = {"sinonimologia": _card("Antes [T1]")}
    info = review.run_review(run, "Reurbex", "", cards, {"sinonimologia": lambda i: _card("Depois")}, "")
    assert info["error"] and cards["sinonimologia"]["content"] == "Antes [T1]" and "review" not in cards["sinonimologia"]
    assert any("Revisão do Orquestrador" in w for w in run.warnings.items)


def test_refazer_que_falha_fica_com_a_versao_anterior(monkeypatch):
    monkeypatch.setattr(ms, "llm", lambda *a, **k: json.dumps(
        {"cards": [{"card": "sinonimologia", "veredito": "refazer", "motivo": "m", "instrucao": "i"}]}))
    run = _fake_run()
    cards = {"sinonimologia": _card("Antes [T1]")}

    def boom(instr):
        raise RuntimeError("caiu")

    review.run_review(run, "Reurbex", "", cards, {"sinonimologia": boom}, "")
    assert cards["sinonimologia"]["content"] == "Antes [T1]" and cards["sinonimologia"]["review"]["status"] == "falhou"


def test_diretor_so_pula_os_cards_permitidos():
    plan = {"tipo": "area", "conceitos": ["Reurbex"], "termos_foco": []}
    base = orchestrator.table(plan, "Reurbex", [])
    assert base["abas"]["cards"]["pular"] == []
    data = {"cards": {"pular": [{"card": "especialidades", "motivo": "a área já é a pesquisa inteira"},
                                {"card": "dossie", "motivo": "nunca se pula a compreensão"},
                                {"card": "sinonimologia", "motivo": "curto"}], "porque": "p"}}
    out = orchestrator.review(data, base, plan, {}, [])
    assert out["abas"]["cards"]["pular"] == [{"card": "especialidades", "motivo": "a área já é a pesquisa inteira"}]


def _with_skip(monkeypatch):
    orig = research.ResearchRun.tab

    def tab(self, name):
        if name == "cards":
            return {"pular": [{"card": "desambiguacao", "motivo": "a consulta não pede distinções"}]}
        return orig(self, name)

    monkeypatch.setattr(research.ResearchRun, "tab", tab)


def test_card_pulado_e_gerado_mesmo_assim(tmp_path, monkeypatch):
    _with_skip(monkeypatch)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    job = _run(tmp_path / "a", monkeypatch, FakeMS())
    assert job.status == "done", job.error
    mod = job.result["modules"]["desambiguacao"]
    assert mod["skipped"] == {"motivo": "a consulta não pede distinções"} and not mod["content"]
    forced = _run(tmp_path / "b", monkeypatch, FakeMS(), forceCards=["desambiguacao"])
    assert forced.status == "done", forced.error
    assert not forced.result["modules"]["desambiguacao"].get("skipped")
    assert forced.result["modules"]["desambiguacao"]["content"]


def test_ajuste_desligado_nao_revisa(tmp_path, monkeypatch):
    calls = []
    orig = review.run_review
    monkeypatch.setattr(review, "run_review", lambda *a, **k: calls.append(a[1]) or orig(*a, **k))
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    job = _run(tmp_path / "a", monkeypatch, FakeMS(), orchestratorReview=False)
    assert job.status == "done", job.error
    assert not calls and "reviews" not in job.result
    rev_off = next(s for s in job.steps if s["id"] == "revisao")
    assert rev_off["status"] == "skipped"
    job = _run(tmp_path / "b", monkeypatch, FakeMS())
    assert job.status == "done", job.error
    assert calls and job.result["reviews"]
    rev_on = next(s for s in job.steps if s["id"] == "revisao")
    mod_on = next(s for s in job.steps if s["id"] == "modulos")
    assert rev_on["status"] == "done" and "revisão:" in rev_on["detail"]
    assert "revisão:" not in mod_on["detail"]


def test_revisao_le_o_objetivo_de_cada_card(monkeypatch):
    """1.4.207: a revisão julga o card pelo próprio pedido dele (antes, o objetivo ia vazio)."""
    asked = {}
    monkeypatch.setattr(ms, "llm", lambda system, user, **k: (asked.update(user=user, system=system),
                                                              json.dumps({"cards": []}))[1])
    run = _fake_run()
    review.run_review(run, "Reurbex", "", {"analogias_antagonicos": _card(), "dossie": {"content": "Texto [T1]"}}, {}, "")
    rows = {r["card"]: r for r in json.loads(asked["user"].split("CARDS:\n", 1)[1])}
    assert "Opõe:" in rows["analogias_antagonicos"]["objetivo"] and "Bloqueia:" in rows["analogias_antagonicos"]["objetivo"]
    assert rows["analogias_antagonicos"]["objetivo"].endswith("(card \"Desambiguação\").")  # inteiro, sem corte
    assert rows["dossie"]["objetivo"].startswith("O dossiê conceitual")
    assert "pelo objetivo DELE" in asked["system"]
    assert "TRAÇO DA CONSCIÊNCIA" in review.goal_of("analogias_atributos")
    assert review.goal_of("sinonimologia").startswith("Tarefa:")


def test_tipo_do_item_e_natureza_do_conceito():
    """1.4.212: o tipo de cada item vem num campo da resposta; o código põe o rótulo e a ordem, e num ser só fica o
    tipo que cabe a ele."""
    from app.prompts import JSON_CARDS, MODULES, task_text

    assert "{termo ou expressão-síntese}:** {explicação breve}" in MODULES["analogias_campos"]["system"]
    ant = JSON_CARDS["analogias_antagonicos"]
    assert ant["schema"]["properties"]["itens"]["items"]["properties"]["tipo"]["enum"] == ["opoe", "bloqueia"]
    assert '"natureza"' in task_text("analogias_antagonicos", True) and "SEM o rótulo" in task_text("analogias_atributos", True)
    data = {"natureza": "processo", "itens": [
        {"termo": "obscurantismo", "tipo": "bloqueia", "explicacao": "Bloqueia: é combatido pela reurbex. [T11]"},
        {"termo": "Degradação extrafísica", "tipo": "opoe", "explicacao": "o avesso da reurbex. [T1]"}]}
    assert ant["render"](data) == ("- **Degradação extrafísica:** Opõe: o avesso da reurbex. [T1]\n"
                                   "- **Obscurantismo:** Bloqueia: é combatido pela reurbex. [T11]")
    assert ant["meta"](data) == {"natureza": "processo"}
    ser = {"natureza": "ser", "itens": [{"termo": "Energia", "tipo": "opoe", "explicacao": "x [T1]"},
                                         {"termo": "Extravios", "tipo": "bloqueia", "explicacao": "y [T2]"}]}
    assert ant["render"](ser) == "- **Energia:** Opõe: x [T1]"
    assert ant["meta"](ser) == {"natureza": "ser", "tipoRemoved": 1}
    atr = JSON_CARDS["analogias_atributos"]
    only_pre = {"natureza": "ser", "itens": [{"termo": "Lucidez", "tipo": "predispoe", "explicacao": "z"}]}
    assert atr["render"](only_pre) == "" and atr["meta"](only_pre)["note"].startswith("O conceito é um ser")


def test_revisao_le_o_card_inteiro_e_os_trechos_citados(monkeypatch):
    """1.4.219: a revisão lê o conteúdo inteiro, o texto dos trechos citados e os trechos que dois cards citam em
    comum (sem os fixos); antes, os 800 primeiros caracteres, sem os trechos, e aprovava tudo."""
    asked = {}
    monkeypatch.setattr(ms, "llm", lambda system, user, **k: (asked.update(user=user, system=system),
                                                              json.dumps({"cards": []}))[1])
    long = "Item [T1] [T33]. " + "x" * 3000 + " fim [T7]"
    cards = {"dossie": {"content": long, "focus": ["T1", "T7", "T33", "T40"]},
             "analogias_atributos": _card("- **Autocognição:** Decorre: amplia [T1, T33]")}
    review.run_review(_fake_run(), "Paracérebro", "", cards, {}, "",
                      passages={"T1": "Definição fixa.", "T7": "Centralização no mentalsoma.", "T33": "O paracérebro, "
                                "quando expandido, aumenta a autocognição."}, fixed={"T1"})
    head, quoted = asked["user"].split("\n\nTRECHOS CITADOS:\n", 1)
    rows = {r["card"]: r for r in json.loads(head.split("CARDS:\n", 1)[1])}
    assert rows["dossie"]["conteudo"].endswith("fim [T7]") and rows["dossie"]["trechosLidos"] == 4
    assert rows["dossie"]["trechosEmComum"] == {"analogias_atributos": ["T33"]}  # o fixo T1 não conta
    assert "[T33] O paracérebro, quando expandido" in quoted and "[T7] Centralização" in quoted
    assert "FIDELIDADE" in asked["system"] and "não sinonímia estrita" in asked["system"]


def test_resumo_da_revisao_no_painel():
    assert review.verdict_line({"cards": 4, "redone": [], "pointed": []}) == "revisão: 4 cards, todos aprovados"
    assert review.verdict_line({"cards": 4, "redone": ["a"], "pointed": ["b", "c"]}, "A") == \
        "A: revisão: 4 cards, 1 refeito, 2 apontados"
    assert review.verdict_line({"cards": 0}) == ""


def test_revisao_recebe_a_natureza_do_conceito(monkeypatch):
    asked = {}
    monkeypatch.setattr(ms, "llm", lambda system, user, **k: (asked.update(user=user, system=system),
                                                              json.dumps({"cards": []}))[1])
    review.run_review(_fake_run(), "consciência", "", {"analogias_atributos": {**_card(), "natureza": "ser"}}, {}, "")
    rows = {r["card"]: r for r in json.loads(asked["user"].split("CARDS:\n", 1)[1])}
    assert rows["analogias_atributos"]["naturezaDoConceito"] == "ser" and "naturezaDoConceito" in asked["system"]
