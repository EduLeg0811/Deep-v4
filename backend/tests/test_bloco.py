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


def test_bases_pela_ficha_so_com_T_e_relevancia_e_no_teto():
    rows = [{"T": f"T{i}", "rel": 3.0, "nota": i, "blocos": ["campos"]} for i in range(1, 20)]
    rows += [{"T": None, "rel": 4.0, "blocos": ["taxologia"]}, {"T": "T99", "rel": 2.0, "blocos": ["taxologia"]}]
    bases = bloco.bases_da_ficha(rows)
    assert len(bases["campos"]) == POR_ID["campos"].teto and bases["campos"][0] == "T19"  # empate: a nota de hoje
    assert bases["taxologia"] == ["T99"]  # a relevância 2 completa a base que não chegou ao mínimo


def test_base_fraca_completada_so_ate_o_minimo():
    mn = POR_ID["caracterologia"].minimo
    rows = [{"T": "T1", "rel": 3.0, "blocos": ["caracterologia"]}]
    rows += [{"T": f"T{i}", "rel": 2.0, "nota": i, "blocos": ["caracterologia"]} for i in range(2, 12)]
    rows += [{"T": "T50", "rel": 1.5, "blocos": ["caracterologia"]}]
    b = bloco.bases_da_ficha(rows)["caracterologia"]
    assert b[0] == "T1" and len(b) == mn and "T50" not in b
    forte = [{"T": f"T{i}", "rel": 3.0, "blocos": ["caracterologia"]} for i in range(1, mn + 1)]
    assert bloco.bases_da_ficha(forte + rows[1:])["caracterologia"] == [f"T{i}" for i in range(1, mn + 1)]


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


def test_lente_do_orquestrador_vai_ao_bloco_no_lote(monkeypatch):
    users = []
    monkeypatch.setattr(ms, "llm", lambda s, u, **kw: users.append(u) or json.dumps(
        {b: {"itens": [], "sintese": ""} for b in kw["response_schema"]["required"]}))
    rows = [{"T": "T1", "rel": 4.0, "nota": 9, "blocos": ["definologia"]}]
    bloco.produce_new("t", "s", rows, {"T1": "x"}, {}, ids=["definologia", "desambiguacao"], pertinente=False,
                      bases_extra={"desambiguacao": ["T1"]}, lentes={"desambiguacao": "a confusão com a Psicologia"})
    desamb = next(u for u in users if "BLOCO desambiguacao" in u)
    assert "Nesta pesquisa: a confusão com a Psicologia" in desamb
    assert not any("Nesta pesquisa" in u for u in users if "BLOCO definologia" in u)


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


def test_o_nucleo_sai_assim_que_o_lote_dele_volta(monkeypatch):
    """1.6.002: a Relação, as Tabelas e o Grafo leem o núcleo durante a pesquisa (on_nucleo), antes dos outros lotes."""
    seen = []

    def llm(system, user, **kw):
        ids = kw["response_schema"]["required"]
        seen.append(("lote", ids))
        return json.dumps({b: {"itens": [{"titulo": "x", "texto": "diz [T1]", "tipo": "descricao", "rotulo": ""}],
                               "sintese": "o que é [T1]" if b == "definologia" else ""} for b in ids})

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **k: [{"name": q["name"], "probability": 0.9} for q in qs])
    rows = [{"T": "T1", "rel": 4.0, "nota": 9, "blocos": ["definologia", "efeitologia"]}]
    bloco.produce_new("t", "s", rows, {"T1": "x"}, {"llmCache": False}, ids=["definologia", "efeitologia"],
                      on_nucleo=lambda b: seen.append(("nucleo", sorted(b))))
    assert seen == [("lote", ["definologia"]), ("nucleo", ["definologia"]), ("lote", ["efeitologia"])]
    # quem lê o núcleo e falha não derruba os blocos
    out = bloco.produce_new("t", "s", rows, {"T1": "x"}, {"llmCache": False}, ids=["definologia"],
                            on_nucleo=lambda b: 1 / 0)
    assert out["blocos"]["definologia"]["itens"]


def test_ficha_pontua_os_relacionais_na_primeira_etapa(monkeypatch):
    """1.6.003: as perguntas dos relacionais vão na 1ª etapa, só nos trechos das camadas que eles aceitam; vale a maior."""
    from app import ficha

    asked = []

    def decide(inp, qs, **k):
        asked.extend(q["name"] for q in qs)
        return [{"name": q["name"], "type": "score", "score": 3.0 if q["name"].endswith("_1") else 1.0}
                if q["type"] == "score" else {"name": q["name"], "probability": 0.2} for q in qs]

    monkeypatch.setattr(ms, "decide", decide)
    assert ficha.relacionais_do_trecho("vizinhanca", ["desambiguacao"]) == []
    assert ficha.relacionais_do_trecho(None, ["desambiguacao", "efeitologia"]) == ["desambiguacao"]
    out = ficha.ficha("t", "s", [{"n": 1, "text": "a"}, {"n": 2, "text": "b"}], blocos=False,
                      relac={1: ["desambiguacao", "antonimologia"]}, lentes={"desambiguacao": "na área X"})
    assert out["fichas"][1]["relac"] == {"desambiguacao": 3.0, "antonimologia": 1.0}
    assert "relac" not in out["fichas"][2] and not any(x.startswith("x2_") for x in asked)


def test_rotulo_so_nos_blocos_que_o_catalogo_pede(monkeypatch):
    """1.6.010: fora do catálogo, a IA copiava a pergunta do bloco («Com que técnicas?») para o rótulo."""
    def llm(system, user, **kw):
        return json.dumps({b: {"itens": [{"titulo": "Item", "texto": "diz [T1]", "tipo": "descricao",
                                          "rotulo": "exige" if b == "atributologia" else "Com que técnicas?"}],
                               "sintese": ""} for b in kw["response_schema"]["required"]})

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **k: [{"name": q["name"], "probability": 0.9} for q in qs])
    ids = ["definologia", "atributologia", "paratecnologia"]
    rows = [{"T": f"T{i}", "rel": 3.0, "nota": i, "blocos": ids} for i in range(1, 5)]
    out = bloco.produce_new("t", "s", rows, {f"T{i}": "x" for i in range(1, 5)}, {"llmCache": False}, ids=ids)
    assert out["blocos"]["atributologia"]["itens"][0]["rotulo"] == "exige"
    assert "rotulo" not in out["blocos"]["paratecnologia"]["itens"][0]
