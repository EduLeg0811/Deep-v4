"""Blocos em JSON (ADR 0004, fase 4): adaptadores dos cards de hoje (4a), bases pela ficha e o produtor dos blocos
novos em lotes (4b), sem rede."""
import json
import threading

from app import bloco
from app import mainserver as ms
from app.catalogo import POR_ID


class _Bank:
    def ids(self):
        return {"T1", "T2", "T3"}


class _Run:
    def __init__(self):
        self.r, self.bank, self.feed_lock = {}, _Bank(), threading.Lock()


def test_adaptadores_levam_cada_card_ao_seu_bloco_e_conferem_as_citacoes():
    run = _Run()
    bloco.capture(run, "termo", "descritores", {"_json": {"itens": [
        {"descritor": "lúcido", "tipo": "Qualificador", "explicacao": "é lúcido [T1]"},
        {"descritor": "ético", "tipo": "Axiológico", "explicacao": "é ético [T2]"},
        {"descritor": "inventado", "tipo": "Funcional", "explicacao": "sem base [T9]"}]}})
    bloco.capture(run, "termo", "analogias_antagonicos", {"_json": {"itens": [
        {"termo": "oposto", "tipo": "opoe", "explicacao": "o avesso [T3]"},
        {"termo": "trava", "tipo": "bloqueia", "explicacao": "impede [T1]"}]}, "focus": ["T3"]})
    bloco.capture(run, "termo", "casuistica", {"_json": {"itens": [{"caso": "caso", "explicacao": "x [T2]"}]},
                                               "error": "falhou"})
    b = run.r["blocos"]["termo"]
    assert b["caracterologia"]["itens"][0]["rotulo"] == "qualificador"
    assert len(b["caracterologia"]["itens"]) == 1  # o [T9] não existe: o item sai
    assert b["cosmoeticologia"]["itens"][0]["citacoes"] == ["T2"]
    assert b["antonimologia"]["itens"][0]["titulo"] == "Oposto" and b["antonimologia"]["base"] == ["T3"]
    assert b["criteriologia"]["itens"][0]["rotulo"] == "impede"  # o que bloqueia sai da Antonimologia
    assert "exemplologia" not in b  # card com erro não vira bloco


def test_card_refeito_substitui_os_itens_que_deu():
    run = _Run()
    for txt in ("primeira [T1]", "refeita [T2]"):
        bloco.capture(run, "t", "autopesquisa", {"_json": {"itens": [{"criterio": "c", "pergunta": txt}]}})
    its = run.r["blocos"]["t"]["autopesquisa"]["itens"]
    assert [i["texto"] for i in its] == ["refeita [T2]"] and its[0]["tipo"] == "orientacao"


def test_desambiguacao_pula_o_proprio_termo():
    rows = bloco._from_card("desambiguacao", {"acepcoes": [{"termos": [
        {"termo": "termo", "diferenca": "o próprio [T1]"},
        {"termo": "vizinho", "nao_e": "não é o vizinho", "diferenca": "difere em X [T2]"}]}]}, {"T1", "T2"})
    assert [(b, i["titulo"], i["rotulo"]) for b, i in rows] == [("desambiguacao", "Vizinho", "vizinho")]


def test_bases_pela_ficha_so_com_T_e_relevancia_e_no_teto():
    rows = [{"T": f"T{i}", "rel": 3.0, "nota": i, "blocos": ["campos"]} for i in range(1, 20)]
    rows += [{"T": None, "rel": 4.0, "blocos": ["taxologia"]}, {"T": "T99", "rel": 2.0, "blocos": ["taxologia"]}]
    bases = bloco.bases_from_shadow(rows)
    assert len(bases["campos"]) == POR_ID["campos"].teto and bases["campos"][0] == "T19"  # empate: a nota de hoje
    assert bases["taxologia"] == ["T99"]  # a relevância 2 completa a base que não chegou ao mínimo


def test_base_fraca_completada_so_ate_o_minimo():
    mn = POR_ID["caracterologia"].minimo
    rows = [{"T": "T1", "rel": 3.0, "blocos": ["caracterologia"]}]
    rows += [{"T": f"T{i}", "rel": 2.0, "nota": i, "blocos": ["caracterologia"]} for i in range(2, 12)]
    rows += [{"T": "T50", "rel": 1.5, "blocos": ["caracterologia"]}]
    b = bloco.bases_from_shadow(rows)["caracterologia"]
    assert b[0] == "T1" and len(b) == mn and "T50" not in b
    forte = [{"T": f"T{i}", "rel": 3.0, "blocos": ["caracterologia"]} for i in range(1, mn + 1)]
    assert bloco.bases_from_shadow(forte + rows[1:])["caracterologia"] == [f"T{i}" for i in range(1, mn + 1)]


def test_bloco_que_volta_vazio_e_pedido_de_novo_sozinho(monkeypatch):
    calls = []

    def llm(system, user, **kw):
        ids = kw["response_schema"]["required"]
        calls.append((ids, "ATENÇÃO" in system))
        cheio = ids == ["efeitologia"] and "ATENÇÃO" in system
        return json.dumps({b: {"itens": [{"titulo": "x", "texto": "diz [T1]", "tipo": "descricao", "rotulo": ""}]
                               if cheio or b == "definologia" else [], "sintese": ""} for b in ids})

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **k: [{"name": q["name"], "probability": 0.9} for q in qs])
    rows = [{"T": f"T{i}", "rel": 3.0, "nota": i, "blocos": ["definologia", "efeitologia"]} for i in range(1, 5)]
    out = bloco.produce_new("t", "s", rows, {f"T{i}": "x" for i in range(1, 5)}, {"llmCache": False},
                            ids=["definologia", "efeitologia"])
    assert calls[-1] == (["efeitologia"], True) and len(calls) == 3
    e = out["blocos"]["efeitologia"]
    assert e["itens"] and e["meta"]["deNovo"] is True and e["meta"]["lote"] == "de novo:efeitologia"


def test_produtor_redige_so_os_lotes_com_base_e_marca_a_fraca(monkeypatch):
    calls, systems = [], []

    def llm(system, user, **kw):
        calls.append(kw["response_schema"]["required"])
        systems.append(system)
        ids = kw["response_schema"]["required"]
        return json.dumps({b: {"itens": [{"titulo": "x", "texto": "diz [T1] e [T7]", "tipo": "descricao",
                                          "rotulo": ""}] + [{"titulo": f"i{k}", "texto": "i [T1]",
                                                             "tipo": "interpretacao", "rotulo": ""} for k in range(3)],
                               "sintese": "o que é [T1]" if b == "definologia" else ""} for b in ids})

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **k: [{"name": q["name"], "probability": 0.9} for q in qs])
    rows = [{"T": "T1", "rel": 4.0, "nota": 9, "blocos": ["definologia", "efeitologia"]}]
    out = bloco.produce_new("termo", "sentido", rows, {"T1": "texto um"}, {"llmCache": False, "tabs": ["blocos"]})
    assert calls == [["definologia"], ["efeitologia"]]  # o núcleo antes
    assert "DEFINIÇÃO NUCLEAR" not in systems[0] and "o que é [T1]" in systems[1]  # a lente nos outros lotes
    assert out["blocos"]["efeitologia"]["meta"]["pertinencia"] == 0.9
    d = out["blocos"]["definologia"]
    assert d["sintese"] == "o que é [T1]" and d["fraca"] is False and d["base"] == ["T1"]
    assert d["itens"][0]["citacoes"] == ["T1"]  # o [T7] não é da base do bloco
    assert sum(i["tipo"] == "interpretacao" for i in d["itens"]) == bloco.INTERPRETACAO_MAX
    assert out["blocos"]["taxologia"]["meta"]["vazio"] == "sem base"
    assert out["blocos"]["caracterologia"]["meta"]["vazio"] == "sem base"


def test_bloco_nao_pertinente_nao_e_redigido(monkeypatch):
    calls = []
    monkeypatch.setattr(ms, "llm", lambda s, u, **kw: calls.append(1) or json.dumps(
        {b: {"itens": [], "sintese": ""} for b in kw["response_schema"]["required"]}))
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **k: [{"name": q["name"], "probability": 0.1} for q in qs])
    rows = [{"T": "T1", "rel": 4.0, "nota": 9, "blocos": ["definologia", "efeitologia"]}]
    out = bloco.produce_new("t", "s", rows, {"T1": "x"}, {}, ids=["definologia", "efeitologia"])
    assert out["blocos"]["efeitologia"]["meta"]["vazio"] == "não pertinente" and len(calls) == 1  # a Definologia vale sempre
    assert out["stats"]["pertinencia"] == {"efeitologia": 0.1}


def test_cards_de_lingua_e_o_apoio_viram_blocos_em_markdown():
    run = _Run()
    run.term = "t"
    bloco.capture(run, "t", "etimologia", {"content": "**Formação:** grego"})
    bloco.capture(run, "t", "traducao", {"content": "", "error": None})
    run.r.update({"neologia": {"etymology": {"content": "**Natureza:** neologismo"}},
                  "verbetes": [{"title": "Holomemória", "area": "Mnemossomatologia", "definition": "A  *holo*"}],
                  "pensatas": [{"text": "Pensata.", "page": "248"}]})
    bloco.capture_finais(run)
    b = run.r["blocos"]["t"]
    assert b["etimologia"]["markdown"] == "**Formação:** grego" and b["etimologia"]["tipo"] == "lingua"
    assert "traducao" not in b and "neologismo" in b["etimologia_cons"]["markdown"]
    assert b["verbetes_afins"]["markdown"] == "- **Holomemória** (Mnemossomatologia): A *holo*"
    assert b["pensatas_afins"]["markdown"] == "- Pensata. (LO, p. 248)" and b["pensatas_afins"]["tipo"] == "apoio"


def test_scrub_tira_o_json_que_sobrou():
    r = {"modules": {"a": {"_json": {}, "content": "x"}}, "parts": [{"modules": {"b": {"_json": {}}}}]}
    bloco.scrub(r)
    assert "_json" not in r["modules"]["a"] and "_json" not in r["parts"][0]["modules"]["b"]


def test_cards_em_markdown_viram_bloco_pelas_linhas():
    run = _Run()
    bloco.capture(run, "t", "analogias_parafatos",
                  {"content": "- **Projeção lúcida:** acompanha o conceito [T1]\n- **Sem citação:** nada"})
    its = run.r["blocos"]["t"]["parafatologia"]["itens"]
    assert [(i["titulo"], i["citacoes"]) for i in its] == [("Projeção lúcida", ["T1"])]
