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
        elif q["name"].startswith("r"):  # repetição (choice de subsunção)
            out.append({"name": q["name"], "probabilities": [{"value": "equivalentes", "probability": 0.95}]})
        elif q["type"] == "choice":
            top = "antonimologia" if "avesso" in ins else None
            out.append({"name": q["name"], "probabilities": [{"value": top, "probability": 0.9}] if top else []})
        else:  # portão: a Caracterologia reprovada
            out.append({"name": q["name"], "score": 1 if "Caracterologia" in ins else 3})
    return out


def test_as_quatro_etapas(monkeypatch):
    monkeypatch.setattr(ms, "decide", _decide)
    vec = {"é a memória causal": [1, 0], "memória causal": [0.99, 0.05], "é eterna": [0, 1], "o avesso": [0.5, -0.5]}
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array(vec[t], dtype=np.float32) for t in ts])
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
    scores = iter([0, 1.5])
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **k: [
        {"name": q["name"], "score": next(scores, 1.5)} if q["type"] == "score" else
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
                {"name": q["name"], "probabilities": [{"value": "equivalentes", "probability": 0.95}]} if q["name"].startswith("r") else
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
    monkeypatch.setattr(ms, "decide", lambda inp, qs: [
        {"name": q["name"], "probabilities": [{"value": "equivalentes", "probability": 0.95}]} for q in qs])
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
        {"name": q["name"], "probabilities": [{"value": "distintas", "probability": 0.95}]} if q["name"].startswith("r") else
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
        return [{"name": q["name"], "probabilities": [
            {"value": "equivalentes" if "novas" in q["instructions"] else "distintas", "probability": 0.95}
        ]} for q in qs]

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


def test_a_repeticao_remove_item_composto_t150_e_preserva_pares_distintos(monkeypatch):
    """STATUS, item 68: o item da Definologia «Medida e norma» (T150) junta duas afirmações da Caracterologia,
    com cosseno individual abaixo de 0,86; a soma vetorial detecta a composição e remove o item composto,
    sem levar à pergunta os pares distintos do mesmo trecho."""
    asked = []

    def decide(inp, qs):
        asked.extend((q["name"], q["instructions"]) for q in qs)
        out = []
        for q in qs:
            if q["name"].startswith("c"):
                out.append({"name": q["name"], "type": "predicate", "probability": 0.92})
            else:
                val = "a_contem_b" if "autoincorrupção e norma" in q["instructions"] else "distintas"
                out.append({"name": q["name"], "type": "choice",
                            "probabilities": [{"value": val, "probability": 0.98}]})
        return out

    # Vetores controlados: B1=(1,0,0), B2=(0,1,0), A=(0.71,0.71,0) -> cos(A,B1)=cos(A,B2)=0.71 (<0.86),
    # mas cos(A, norm(B1+B2))=1.00 (>=0.86, ganho +0.29). D=(0,0,1) é distinto no mesmo T150 (cos=0).
    vecs = {
        "a Cosmoética é unidade de medida da autoincorrupção e norma de discernimento.": [0.707, 0.707, 0.0],
        "a Cosmoética funciona como unidade de medida da autoincorrupção.": [1.0, 0.0, 0.0],
        "a Cosmoética funciona como norma de discernimento.": [0.0, 1.0, 0.0],
        "a Cosmoética supera a ética humana convencional.": [0.0, 0.0, 1.0],
    }
    monkeypatch.setattr(ms, "decide", decide)
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array(vecs[t], dtype=np.float32) for t in ts])
    store = {
        "definologia": {"meta": {}, "itens": [
            _it("Medida e norma", "a Cosmoética é unidade de medida da autoincorrupção e norma de discernimento. [T150]", ["T150"]),
        ]},
        "caracterologia": {"meta": {}, "itens": [
            _it("Medida da Autoincorrupção", "a Cosmoética funciona como unidade de medida da autoincorrupção. [T150]", ["T150"]),
            _it("Norma de Discernimento", "a Cosmoética funciona como norma de discernimento. [T150]", ["T150"]),
        ]},
        "desambiguacao": {"meta": {}, "itens": [
            _it("Ética humana", "a Cosmoética supera a ética humana convencional. [T150]", ["T150"]),
        ]},
    }
    reg = cf.repeticao(store, ["definologia", "caracterologia", "desambiguacao"], "")
    assert reg["compostos"] == 1 and reg["removidos"] == 1
    assert store["definologia"]["itens"] == []  # o item composto saiu
    assert [it["titulo"] for it in store["caracterologia"]["itens"]] == ["Medida da Autoincorrupção", "Norma de Discernimento"]
    assert [it["titulo"] for it in store["desambiguacao"]["itens"]] == ["Ética humana"]
    assert not any("ética humana" in ins for _, ins in asked)  # par distinto do mesmo T150 não foi perguntado


def test_a_repeticao_remove_subconjunto_em_inclusao_um_para_um(monkeypatch):
    """STATUS, item 68: quando B contém A com informação adicional (b_contem_a), sai o subconjunto A mesmo em bloco anterior."""
    monkeypatch.setattr(ms, "decide", lambda inp, qs: [
        {"name": q["name"], "type": "choice", "probabilities": [{"value": "b_contem_a", "probability": 0.99}]}
        for q in qs
    ])
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array([1.0, 0.0], dtype=np.float32) for _ in ts])
    store = {
        "efeitologia": {"meta": {}, "itens": [_it("Parestufa", "funciona como parestufa evolutiva [T29].", ["T29"])]},
        "cosmoeticologia": {"meta": {}, "itens": [
            _it("Parestufa", "funciona como parestufa evolutiva e há pessoas que carecem dele [T29].", ["T29"]),
        ]},
    }
    reg = cf.repeticao(store, ["efeitologia", "cosmoeticologia"], "")
    assert reg == {"pares": 1, "removidos": 1}
    assert store["efeitologia"]["itens"] == []
    assert len(store["cosmoeticologia"]["itens"]) == 1


def test_sustentacao_nao_trata_incerto_como_indisponivel(monkeypatch):
    """STATUS, item 71: distribuição válida com apoio insuficiente ('incerto') remove o item em vez de publicá-lo
    como indisponível ou marcar conferência incompleta."""
    def decide(inp, qs):
        return [{"name": q["name"], "type": "choice", "probabilities": [
            {"value": "contradicao", "probability": 0.64},
            {"value": "parcial", "probability": 0.29},
            {"value": "integral", "probability": 0.06},
            {"value": "sem_evidencia", "probability": 0.01},
        ]} for q in qs]

    monkeypatch.setattr(ms, "decide", decide)
    store = {"holossomatologia": {"meta": {}, "itens": [_it("Psicossoma", "a vontade atua só pelo psicossoma [T1].", ["T1"])]}}
    reg = cf.sustentacao(store, ["holossomatologia"], {"T1": "A vontade atua através da Paragenética pelo psicossoma."}, term="Consciência")
    assert reg["itensSemApoio"] == 1
    assert store["holossomatologia"]["itens"] == []
    assert store["holossomatologia"]["meta"]["sustentacao"] == "conferida"


def test_faixa_de_duvida_recupera_afirmacao_fiel_e_rejeita_ressalva_omitida(monkeypatch):
    """STATUS, item 70 (DECISOES, regra 26): afirmação em [0,50; 0,70) com contradição < 0,20 vai à 2ª opinião com
    o conceito como metadado; afirmação com contradição >= 0,20 não entra na faixa."""
    from app import evidence

    stages = []

    def decide(inp, qs):
        stages.append(ms._decision_stage.get())
        out = []
        for q in qs:
            if q["type"] == "choice":
                if "ressalva" in q["instructions"]:
                    out.append({"name": q["name"], "type": "choice", "probabilities": [
                        {"value": "integral", "probability": 0.63}, {"value": "contradicao", "probability": 0.27},
                        {"value": "parcial", "probability": 0.09}, {"value": "sem_evidencia", "probability": 0.01},
                    ]})
                else:
                    out.append({"name": q["name"], "type": "choice", "probabilities": [
                        {"value": "integral", "probability": 0.69}, {"value": "parcial", "probability": 0.25},
                        {"value": "contradicao", "probability": 0.05}, {"value": "sem_evidencia", "probability": 0.01},
                    ]})
            else:
                assert "Conceito estudado: «Proéxis»" in q["instructions"]
                out.append({"name": q["name"], "type": "predicate", "probability": 0.96})
        return out

    monkeypatch.setattr(ms, "decide", decide)
    res = evidence.check_texts(
        [("Distingue-se como programação existencial [T1].", ["T1"]),
         ("Afirmação que omite ressalva importante [T2].", ["T2"])],
        {"T1": "A proéxis é a programação existencial pessoal.", "T2": "Constitui apenas um caso."},
        subjects=["Proéxis", "Proéxis"],
    )
    assert res[0]["text"] and res[0]["claims"] == {"integral": 1}
    assert res[0]["doubt"] == {"faixa": 1, "confirmadas": 1}
    assert res[1]["text"] == "" and "doubt" not in res[1]
    assert any(s.endswith(".duvida") for s in stages)


def test_avaliacao_conjunta_condicionada_reune_citacoes_complementares_sem_carona(monkeypatch):
    """STATUS, item 72: duas citações parciais complementares são avaliadas em conjunto; uma terceira com
    sem_evidencia fica de fora do conjunto."""
    from app import evidence

    asked_joint = []

    def decide(inp, qs):
        out = []
        for q in qs:
            ins = q["instructions"]
            if q["name"].startswith("j"):
                asked_joint.append(ins)
                out.append({"name": q["name"], "type": "choice",
                            "probabilities": [{"value": "integral", "probability": 0.92}]})
            elif "[T3]" in ins:
                out.append({"name": q["name"], "type": "choice",
                            "probabilities": [{"value": "sem_evidencia", "probability": 0.95}]})
            else:
                out.append({"name": q["name"], "type": "choice", "probabilities": [
                    {"value": "parcial", "probability": 0.75}, {"value": "integral", "probability": 0.15},
                    {"value": "contradicao", "probability": 0.05}, {"value": "sem_evidencia", "probability": 0.05},
                ]})
        return out

    monkeypatch.setattr(ms, "decide", decide)
    res = evidence.check_texts(
        [("É a condição extrafísica livre do corpo humano [T1, T2, T3].", ["T1", "T2", "T3"])],
        {"T1": "Consciex é a consciência extrafísica.", "T2": "Livre do corpo humano.", "T3": "Trecho alheio."},
    )[0]
    assert len(asked_joint) == 1 and "[T1]" in asked_joint[0] and "[T2]" in asked_joint[0] and "[T3]" not in asked_joint[0]
    assert res["citations"] == ["T1", "T2"] and res["claims"] == {"integral": 1}


def test_passage_excerpt_escolhe_janela_com_maior_cobertura_lexical():
    """STATUS, item 73: em trecho > 1.500 caracteres com palavra longa genérica no início, o recorte preserva o fim
    onde estão as palavras específicas da afirmação."""
    from app.rerank import passage_excerpt

    intro = "Taxologia. A partir das abordagens conscienciológicas e interassistenciais, listamos dezenas de itens. "
    filler = "Item genérico sobre estudos diversos e observações amplas do cotidiano evolutivo. " * 22
    target = "O Interlúdio foi criado pela assistência de consciexes derivadas do Pombal sob orientação do Serenão."
    full = intro + filler + target
    claim = "o Interlúdio foi criado pela assistência de consciexes derivadas do Pombal sob orientação do Serenão."
    exc = passage_excerpt(full, claim)
    assert "Interlúdio" in exc and "Pombal" in exc and "Serenão" in exc


def test_mover_fronteiras_admite_referencia_canonica_mesmo_com_base_no_teto(monkeypatch):
    """STATUS, item 75: quando dest['base'] já atingiu o teto do catálogo, mover_fronteiras permuta um trecho não
    citado da base em vez de bloquear a mudança de um item conferido."""
    item = {**_it("Efeito", "produz resultado [T26]", ["T26"]), "fronteira": "efeitologia", "sustentacao": "conferida"}
    teto = cf.POR_ID["efeitologia"].teto
    base = [f"T{i}" for i in range(1, teto + 1)]
    store = {
        "parafatologia": {"itens": [item], "meta": {}},
        "efeitologia": {"itens": [_it("Existente", "efeito já citado [T1]", ["T1"])], "base": base, "meta": {}},
    }
    monkeypatch.setattr(ms, "decide", lambda inp, qs: [{"name": q["name"], "probability": 0.95} for q in qs])
    moved = cf.mover_fronteiras("t", store, [("parafatologia", "efeitologia", item)],
                                {"T26": "texto"}, None, 12, canon_ids={"T26"})
    assert moved == 1
    assert store["parafatologia"]["itens"] == []
    assert item in store["efeitologia"]["itens"]
    assert "T26" in store["efeitologia"]["base"] and "T1" in store["efeitologia"]["base"]
    assert len(store["efeitologia"]["base"]) == teto


def test_repeticao_desempata_por_fronteira_e_cruza_store_no_sob_demanda(monkeypatch):
    """STATUS, item 76: em equivalentes, sai o item marcado com fronteira (mesmo em bloco anterior); na conferência
    sob demanda (`only_remove`), cruza com os demais blocos do store removendo apenas itens dos blocos novos."""
    monkeypatch.setattr(ms, "decide", lambda inp, qs: [
        {"name": q["name"], "type": "choice", "probabilities": [{"value": "equivalentes", "probability": 0.95}]}
        for q in qs
    ])
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array([1.0, 0.0], dtype=np.float32) for _ in ts])

    # 1) Item com fronteira no bloco anterior perde para o item bem enquadrado no bloco posterior
    store = {
        "caracterologia": {"meta": {}, "itens": [{**_it("X", "mesma ideia [T1].", ["T1"]), "fronteira": "efeitologia"}]},
        "efeitologia": {"meta": {}, "itens": [_it("X", "mesma ideia [T1].", ["T1"])]},
    }
    reg = cf.repeticao(store, ["caracterologia", "efeitologia"], "")
    assert reg["removidos"] == 1
    assert store["caracterologia"]["itens"] == [] and len(store["efeitologia"]["itens"]) == 1

    # 2) Sob demanda: paratecnologia repete definologia; só paratecnologia perde o item
    store2 = {
        "definologia": {"meta": {}, "itens": [_it("Def", "ideia já publicada [T1].", ["T1"])]},
        "paratecnologia": {"meta": {}, "itens": [_it("Novo", "ideia já publicada [T1].", ["T1"])]},
    }
    reg2 = cf.repeticao(store2, ["definologia", "paratecnologia"], "", only_remove={"paratecnologia"})
    assert reg2["removidos"] == 1
    assert len(store2["definologia"]["itens"]) == 1 and store2["paratecnologia"]["itens"] == []


def test_sustentacao_descarta_frase_anaforica_orfa_apos_corte_parcial(monkeypatch):
    """STATUS, item 77: se a 1ª frase de um item multi-frase é cortada e a 2ª abre com sujeito anafórico órfão
    ('esse quadro...'), o item não é publicado sem referente."""
    def decide(inp, qs):
        return [{"name": q["name"], "type": "choice", "probabilities": [
            {"value": "sem_evidencia" if "desvio" in q["instructions"] else "integral", "probability": 0.95}
        ]} for q in qs]

    monkeypatch.setattr(ms, "decide", decide)
    store = {"terapeuticologia": {"meta": {}, "itens": [
        _it("Desvios", "o desvio ocorre sem base [T1]. Esse quadro é apontado como razão da Reurbex [T2].", ["T1", "T2"]),
    ]}}
    reg = cf.sustentacao(store, ["terapeuticologia"], {"T1": "outro assunto", "T2": "razão da Reurbex"}, term="Reurbex")
    assert reg["itensSemApoio"] == 1
    assert store["terapeuticologia"]["itens"] == []


def test_bloco_reprovado_muito_baixo_e_esvaziado_e_moderado_fica_fora_da_sintese(monkeypatch):
    """STATUS, item 78: bloco que segue com portão < 1,0 após refazer é esvaziado com motivo_vazio; bloco entre 1,0
    e 2,0 fica fora da Síntese e do Foco e mostra aviso no Markdown do Word."""
    from app import arranjos, bloco, receitas, run_focus

    monkeypatch.setattr(ms, "decide", lambda inp, qs: [
        {"name": q["name"], "score": 0.4} if q["type"] == "score" else
        {"name": q["name"], "probabilities": [{"value": "integral", "probability": 0.95}]}
        for q in qs
    ])
    monkeypatch.setattr(ms, "embed", lambda ts: [np.array([1.0, 0.0], dtype=np.float32) for _ in ts])
    new = {"bloco": "terapeuticologia", "itens": [_it("Fraco", "algo fraco [T1]", ["T1"])], "origens": ["novo"], "meta": {}}
    monkeypatch.setattr(bloco, "produce_new", lambda *a, **kw: {"blocos": {"terapeuticologia": new}, "stats": {}})
    store = {"terapeuticologia": {"bloco": "terapeuticologia", "origens": ["novo"], "meta": {},
                                  "itens": [_it("Antes", "antes [T1]", ["T1"])]}}
    cf.conferir("Reurbex", "", store, {"T1": "texto"}, {}, rows=[{"T": "T1"}])
    assert store["terapeuticologia"]["itens"] == []
    assert store["terapeuticologia"]["meta"]["vazio"] == "reprovado na nota do bloco, também depois de refeito"

    # Bloco moderadamente reprovado (1,0 <= nota < 2,0): fora do Foco e com aviso no Markdown do Word
    mod_store = {"caracterologia": {"bloco": "caracterologia", "origens": ["novo"],
                                    "meta": {"reprovado": True, "portao": 1.4},
                                    "itens": [_it("Traço", "traço válido [T1]", ["T1"])]}}
    assert run_focus._focus_items(mod_store)["caracterologia"] == []
    md = arranjos.markdown(receitas.POR_CARD["sintese"], mod_store)
    assert "Bloco reprovado na nota de pertinência editorial." in md


def test_publish_core_confere_definologia_antes_de_entregar_nucleo(monkeypatch):
    """STATUS, item 74: `blocos_run.start` confere a sustentação da Definologia (incluindo a síntese) antes de
    publicar `ENTREGA_NUCLEO`, impedindo que uma definição nuclear sem apoio chegue à Relação."""
    from concurrent.futures import ThreadPoolExecutor
    from app import blocos_run, bloco
    from app.handoff import Handoffs, CANONICA

    monkeypatch.setattr(blocos_run, "run_ficha", lambda *a, **kw: {"trechos": [{"T": "T1", "rel": 4}], "stats": {}})

    def fake_produce(term, sense, rows, texts, st, **kw):
        core = {"definologia": {"bloco": "definologia", "itens": [_it("Def", "definição sem apoio [T1]", ["T1"])],
                                "sintese": "Síntese sem apoio [T1].", "origens": ["novo"], "meta": {}}}
        kw["on_nucleo"](core)
        return {"blocos": core, "stats": {}}

    monkeypatch.setattr(bloco, "produce_new", fake_produce)
    monkeypatch.setattr(ms, "decide", lambda inp, qs: [
        {"name": q["name"], "type": "choice", "probabilities": [{"value": "sem_evidencia", "probability": 0.95}]}
        for q in qs
    ])

    class FakeRun:
        term = "Proéxis"
        parts = ()
        st = {"cardsBlocos": ["sintese"], "blocosConferencia": True, "earlyCore": False}
        r = {}
        handoffs = Handoffs()
        blocos_futures = []
        warnings = set()
        job = object()
        def sense_text(self): return ""
        def tab(self, _): return {}

    run = FakeRun()
    run.handoffs.put(CANONICA, "Proéxis", ["T1"])
    with ThreadPoolExecutor(2) as pool:
        run.pool = pool
        blocos_run.start(run, "Proéxis", [{"source": "EC", "indexId": "ec", "item": {"text": "outro assunto", "row": 1}}], ["T1"])
        got = blocos_run.nucleo(run, "Proéxis", timeout=5)
        for _, f in run.blocos_futures:
            f.result(timeout=5)
    assert got is not None
    assert got["definologia"]["itens"] == []
    assert "sintese" not in got["definologia"]
