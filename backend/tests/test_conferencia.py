"""Conferência dos blocos e portão da revisão (ADR 0004, fase 7), sem rede."""
import json

import numpy as np

from app import conferencia as cf
from app import mainserver as ms


def _it(titulo, texto, cit, origem="novo"):
    return {"titulo": titulo, "texto": texto, "tipo": "descricao", "citacoes": cit, "origem": origem}


def _store():
    return {
        "definologia": {"bloco": "definologia", "itens": [_it("Memória causal", "é a memória causal [T1]", ["T1"]),
                                                          _it("Eterna", "é eterna [T2, T3]", ["T2", "T3"])],
                        "origens": ["novo"], "meta": {}},
        "caracterologia": {"bloco": "caracterologia", "itens": [_it("Causal", "memória causal [T1]", ["T1"]),
                                                                _it("Oposto", "o avesso [T4]", ["T4"])],
                           "origens": ["descritores"], "meta": {}},
    }


def _decide(inp, qs, **k):
    out = []
    for q in qs:
        ins = q["instructions"]
        if q["name"].startswith("s"):
            top = "sem_evidencia" if "trecho três" in ins else "integral"
            out.append({"name": q["name"], "probabilities": [{"value": top, "probability": .95}]})
        elif q["type"] == "predicate":  # repetição
            out.append({"name": q["name"], "probability": 0.95})
        elif q["type"] == "choice":
            top = "antonimologia" if "avesso" in ins else None
            out.append({"name": q["name"], "probabilities": [{"value": top, "probability": 0.9}] if top else []})
        else:  # portão: a Caracterologia reprovada
            out.append({"name": q["name"], "score": 1 if "Caracterologia" in ins else 3})
    return out


def test_as_quatro_etapas(monkeypatch):
    monkeypatch.setattr(ms, "decide", _decide)
    vec = {"Memória causal": [1, 0], "Causal": [0.99, 0.05], "Eterna": [0, 1], "Oposto": [0.5, -0.5]}
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array(vec[t.split(":")[0]], dtype=np.float32) for t in ts])
    store = _store()
    texts = {"T1": "trecho um", "T2": "trecho dois", "T3": "trecho três", "T4": "trecho quatro"}
    reg = cf.conferir("holomemória", "", store, texts, {}, rows=None)
    eterna = store["definologia"]["itens"][1]
    assert eterna["citacoes"] == ["T2"] and "T3" not in eterna["texto"]  # sustentação
    assert reg["repeticao"] == {"pares": 1, "removidos": 1}
    assert [i["titulo"] for i in store["caracterologia"]["itens"]] == ["Oposto"]  # o repetido sai do bloco de depois
    assert store["caracterologia"]["itens"][0]["fronteira"] == "antonimologia"
    assert reg["reprovados"] == ["caracterologia"] and store["caracterologia"]["meta"]["reprovado"] is True
    assert reg["refeitos"] == []  # veio de card: só marcado


def test_fronteira_move_apenas_com_base_vaga_e_confirmacao(monkeypatch):
    accepted = {**_it("Efeito", "produz resultado [T1]", ["T1"]), "fronteira": "efeitologia",
                "sustentacao": "conferida", "rotulo": "instrumento"}
    outside = {**_it("Outro", "produz algo [T2]", ["T2"]), "fronteira": "efeitologia", "sustentacao": "conferida"}
    absent = {**_it("Sem destino", "tem efeito [T1]", ["T1"]), "sustentacao": "conferida"}
    source = {"itens": [accepted, outside, absent]}
    dest = {"itens": [], "base": ["T1"]}
    store = {"terapeuticologia": source, "efeitologia": dest}
    answers = []

    def decide(inp, qs):
        answers.extend(qs)
        return [{"name": q["name"], "probability": .9} for q in qs]

    monkeypatch.setattr(ms, "decide", decide)
    choices = [("terapeuticologia", "efeitologia", accepted), ("terapeuticologia", "efeitologia", outside),
               ("terapeuticologia", "criteriologia", absent)]
    assert cf.mover_fronteiras("t", store, choices, {"T1": "efeito", "T2": "outro"}, None, 1) == 1
    assert len(answers) == 1 and source["itens"] == [outside, absent]
    assert dest["itens"] == [accepted] and accepted["movidoDe"] == "terapeuticologia"
    assert "fronteira" not in accepted and "rotulo" not in accepted


def test_fronteira_admite_apenas_novas_citacoes_da_canônica_do_conceito(monkeypatch):
    a = {**_it("Efeito", "produz efeito [T2]", ["T2"]), "sustentacao": "conferida"}
    b = {**_it("Outro conceito", "produz algo [T9]", ["T9"]), "sustentacao": "conferida"}
    store = {"terapeuticologia": {"itens": [a, b]}, "efeitologia": {"itens": [], "base": ["T1"]}}
    monkeypatch.setattr(ms, "decide", lambda inp, qs: [{"name": q["name"], "probability": .95} for q in qs])
    choices = [("terapeuticologia", "efeitologia", item) for item in (a, b)]
    assert cf.mover_fronteiras("t", store, choices, {"T2": "efeito", "T9": "outro"}, None, 10, canon_ids={"T1", "T2"}) == 1
    assert store["efeitologia"]["base"] == ["T1", "T2"]
    assert store["efeitologia"]["meta"]["referenciasAdmitidas"] == ["T2"]
    assert store["terapeuticologia"]["itens"] == [b]


def test_bloco_de_lote_reprovado_e_refeito_uma_vez(monkeypatch):
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **k: [
        {"name": q["name"], "score": 0} if q["type"] == "score" else
        {"name": q["name"], "probabilities": [{"value": "integral", "probability": .95}]}
        for q in qs])
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array([i, 1], dtype=np.float32) for i, _ in enumerate(ts)])
    systems = []

    def llm(system, user, **kw):
        systems.append(system)
        return json.dumps({b: {"itens": [{"titulo": "Novo", "texto": "diz [T5]", "tipo": "descricao", "rotulo": ""}],
                               "sintese": ""} for b in kw["response_schema"]["required"]})

    monkeypatch.setattr(ms, "llm", llm)
    store = {"efeitologia": {"bloco": "efeitologia", "itens": [_it("Velho", "x [T5]", ["T5"])], "origens": ["novo"],
                             "meta": {}}}
    rows = [{"T": "T5", "rel": 3.0, "nota": 1, "blocos": ["efeitologia"]}]
    reg = cf.conferir("t", "", store, {"T5": "texto"}, {}, rows=rows)
    assert reg["refeitos"] == ["efeitologia"] and "REVISÃO" in systems[0]
    assert [i["titulo"] for i in store["efeitologia"]["itens"]] == ["Novo"]
    assert store["efeitologia"]["meta"]["refeito"] == "portão"


def test_sem_decisions_preserva_conteudo_e_marca_apoio_indisponivel(monkeypatch):
    monkeypatch.setattr(ms, "decide", lambda *a, **k: (_ for _ in ()).throw(ms.MainServerError("fora")))
    monkeypatch.setattr(ms, "embed", lambda ts: (_ for _ in ()).throw(ms.MainServerError("fora")))
    store = _store()
    before = [[it["texto"] for it in b["itens"]] for b in store.values()]
    reg = cf.conferir("t", "", store, {"T1": "a"}, {}, refazer=False)
    assert [[it["texto"] for it in b["itens"]] for b in store.values()] == before
    assert reg["sustentacao"]["avaliadas"] == 0
    assert all(b["meta"]["sustentacao"] == "indisponivel" for b in store.values())
    assert reg["repeticao"]["indisponivel"]
    assert all(set(b["meta"]["conferenciaIncompleta"]) == {"sustentação", "repetição", "fronteira", "nota do bloco"}
               for b in store.values())


def test_removes_unsupported_items_from_second_draft(monkeypatch):
    from app import bloco

    def decide(inp, questions):
        return [{"name": q["name"], "score": 0} if q["type"] == "score" else
                {"name": q["name"], "probabilities": [{"value": "sem_evidencia" if "nova" in q["instructions"].lower()
                                                         else "integral", "probability": .95}]}
                for q in questions]

    monkeypatch.setattr(ms, "decide", decide)
    new = {"bloco": "definologia", "itens": [_it("Novo", "nova definição [T1]", ["T1"])], "sintese": "Nova [T1]"}
    monkeypatch.setattr(bloco, "produce_new", lambda *a, **kw: {"blocos": {"definologia": new}, "stats": {}})
    store = {"definologia": {"bloco": "definologia", "origens": ["novo"], "itens": [_it("Antes", "antes [T1]", ["T1"])]}}
    reg = cf.conferir("t", "", store, {"T1": "texto"}, {}, rows=[{"T": "T1"}])
    assert reg["novaSustentacao"]["itensSemApoio"] == 1
    assert store["definologia"]["itens"] == []
    assert "sintese" not in store["definologia"]
    assert store["definologia"]["meta"]["vazio"] == "conferência: sem apoio nos trechos citados (1)"


def test_o_bloco_que_a_conferencia_esvazia_diz_por_que(monkeypatch):
    """STATUS, item 63: a Antonimologia de Cosmoética saiu vazia, com 15 trechos na base, sem `meta.vazio`."""
    def decide(inp, questions):
        return [{"name": q["name"], "score": 3} if q["type"] == "score" else
                {"name": q["name"], "probability": 0.95} if q["type"] == "predicate" else
                {"name": q["name"], "probabilities": [{"value": "sem_evidencia" if "avesso" in q["instructions"]
                                                         else "integral", "probability": .95}]}
                for q in questions]

    monkeypatch.setattr(ms, "decide", decide)
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array([1, 0], dtype=np.float32) for _ in ts])
    store = {
        "definologia": {"bloco": "definologia", "origens": ["novo"], "meta": {},
                        "itens": [_it("Causal", "é a memória causal [T1]", ["T1"])]},
        "antonimologia": {"bloco": "antonimologia", "origens": ["novo"], "meta": {"vazio": "antigo"},
                          "itens": [_it("Avesso", "o avesso [T2]", ["T2"])]},
        "caracterologia": {"bloco": "caracterologia", "origens": ["novo"], "meta": {},
                           "itens": [_it("Causal", "é a memória causal [T1]", ["T1"])]},
    }
    cf.conferir("holomemória", "", store, {"T1": "trecho um", "T2": "trecho dois"}, {}, rows=None)
    assert store["antonimologia"]["meta"]["vazio"] == "conferência: sem apoio nos trechos citados (1)"
    assert store["caracterologia"]["meta"]["vazio"] == "conferência: repetia outro bloco (1)"
    assert "vazio" not in store["definologia"]["meta"]

def test_afirmacao_parcial_nao_conta_como_apoio_integral(monkeypatch):
    from app.evidence import check_texts

    def decide(inp, qs):
        return [{"name": q["name"], "probabilities": [
            {"value": "parcial" if "também" in q["instructions"].lower() else "integral", "probability": .92}
        ]} for q in qs]

    monkeypatch.setattr(ms, "decide", decide)
    checked = check_texts([("O conceito tem A. [T1] Também produz B. [T1]", ["T1"])],
                          {"T1": "O conceito tem A."})[0]
    assert checked["text"] == "O conceito tem A. [T1]"
    assert checked["claims"] == {"integral": 1, "parcial": 1}


def test_a_repeticao_tenta_de_novo_quando_os_vetores_falham(monkeypatch):
    """STATUS, item 67: uma falha passageira nos vetores não deixa o repetido publicado."""
    monkeypatch.setattr(ms, "decide", lambda inp, qs: [{"name": q["name"], "probability": 0.95} for q in qs])
    for falha in (ms.SERVICE_ERRORS[0]("embed fora do ar"), "vetores a menos"):
        calls = []

        def embed(ts, falha=falha, calls=calls):
            calls.append(len(ts))
            if len(calls) == 1:
                if isinstance(falha, str):
                    return [np.array([1, 0], dtype=np.float32)]
                raise falha
            return [np.array([1, 0], dtype=np.float32) for _ in ts]

        monkeypatch.setattr(ms, "embed", embed)
        store = {"definologia": {"itens": [_it("Causal", "é a memória causal [T1]", ["T1"])], "meta": {}},
                 "caracterologia": {"itens": [_it("Causal", "a memória causal [T1]", ["T1"])], "meta": {}}}
        reg = cf.repeticao(store, ["definologia", "caracterologia"], "")
        assert reg == {"pares": 1, "removidos": 1} and len(calls) == 2, falha
        assert store["caracterologia"]["itens"] == []

    monkeypatch.setattr(ms, "embed", lambda ts: (_ for _ in ()).throw(ms.SERVICE_ERRORS[0]("fora")))
    store = {"definologia": {"itens": [_it("A", "a [T1]", ["T1"])], "meta": {}},
             "caracterologia": {"itens": [_it("B", "b [T1]", ["T1"])], "meta": {}}}
    assert cf.repeticao(store, ["definologia", "caracterologia"], "")["indisponivel"] is True  # falhou duas vezes


def test_a_definologia_nao_repete_a_propria_sintese_como_item(monkeypatch):
    """STATUS, item 64: Paradireito e Reurbex abriam a Definologia com a síntese do bloco copiada; em Consciência o
    1º item era a primeira oração da síntese. O item que diz o mesmo sai; o que acrescenta fica."""
    monkeypatch.setattr(ms, "decide", lambda inp, qs: [
        {"name": q["name"], "score": 3} if q["type"] == "score" else
        {"name": q["name"], "probability": 0.0} if q["type"] == "predicate" else
        {"name": q["name"], "probabilities": [{"value": "integral", "probability": .95}]} for q in qs])
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array([i, 1], dtype=np.float32) for i, _ in enumerate(ts)])
    sintese = ("A consciência é a pessoa, um dos dois componentes básicos do Cosmos, sendo o outro a energia [T2]; "
               "está em constante evolução [T2].")
    store = {"definologia": {"bloco": "definologia", "origens": ["novo"], "meta": {}, "sintese": sintese, "itens": [
        _it("Definição Nuclear", "a consciência é a pessoa, um dos dois componentes básicos do Cosmos, sendo o outro "
                                 "a energia [T2].", ["T2"]),
        _it("Copiada", "A consciência é a pessoa, um dos dois componentes básicos do Cosmos, sendo o outro a energia; "
                       "está em constante evolução [T2].", ["T2"]),
        _it("Veículos", "a consciência usa veículos para se manifestar em diversas dimensões [T2].", ["T2"]),
    ]}}
    reg = cf.conferir("consciência", "", store, {"T2": "trecho"}, {}, rows=None)
    d = store["definologia"]
    assert [it["titulo"] for it in d["itens"]] == ["Veículos"]
    assert d["sintese"].startswith("A consciência é a pessoa")
    assert reg["definologiaEcos"] == 2 and d["meta"]["repetidosRemovidos"] == 2


def test_a_repeticao_pergunta_pelo_par_do_mesmo_bloco_que_cita_o_mesmo_trecho(monkeypatch):
    """STATUS, item 65: «Busca de Novidade» × «Busca por novidades» (Recuperação de Cons, T10) ficaram no mesmo bloco,
    com cosseno 0,75, abaixo do limiar. O par do T150 em Cosmoética tem cosseno igual (0,75) e diz coisas distintas: o
    vetor não separa os dois casos, a Decisions sim."""
    asked = []

    def decide(inp, qs):
        asked.extend(q["instructions"] for q in qs)
        return [{"name": q["name"], "probability": 0.95 if "novas" in q["instructions"] else 0.05} for q in qs]

    monkeypatch.setattr(ms, "decide", decide)
    monkeypatch.setattr(ms, "embed", lambda ts: list(np.eye(len(ts), dtype=np.float32)))  # cosseno 0 em todo par
    store = {
        "definologia": {"meta": {}, "itens": [
            _it("Padrão ético", "a Cosmoética é um padrão de comportamento evolutivo [T150]", ["T150"]),
            _it("Medida e norma", "a Cosmoética é medida da autoincorrupção [T150]", ["T150"])]},
        "criteriologia": {"meta": {}, "itens": [
            _it("Busca de Novidade", "a recuperação depende de buscar ideias novas [T10]", ["T10"]),
            _it("Busca por novidades", "buscar ideias novas é condição para recuperar [T10]", ["T10"]),
            _it("Outro", "outra condição [T11]", ["T11"])]},
    }
    reg = cf.repeticao(store, ["definologia", "criteriologia"], "")
    assert reg == {"pares": 2, "removidos": 1} and len(asked) == 2
    assert [it["titulo"] for it in store["criteriologia"]["itens"]] == ["Busca de Novidade", "Outro"]
    assert len(store["definologia"]["itens"]) == 2
