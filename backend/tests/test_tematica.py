"""Bases temáticas (sem rede): a triagem, a base temática e os itens repetidos entre as analogias."""
from app import tematica


def _e(i):
    return {"source": "LO", "indexId": "lo", "item": {"row": i, "text": f"trecho {i}"}}


def test_base_tematica_pelo_corte_e_teto():
    entries = [_e(i) for i in range(20)]
    scores = [10.0 if i < 18 else 2.0 for i in range(20)]
    chosen, weak = tematica.thematic(entries, scores, "especialidades")  # teto 10
    assert len(chosen) == 10 and not weak


def test_base_fraca_completa_o_minimo_logo_abaixo_do_corte(tematicas_de_teste):
    entries = [_e(i) for i in range(6)]
    scores = [7.5, 4.0, 3.5, 2.5, None, 1.0]  # corte 5, mínimo 3: completa com 4 e 3,5 (nunca abaixo de 3)
    chosen, weak = tematica.thematic(entries, scores, "antonimologia")
    assert [e["item"]["row"] for e in chosen] == [0, 1, 2] and weak
    chosen, weak = tematica.thematic(entries, [1.0] * 6, "antonimologia")
    assert chosen == [] and not weak


def test_triagem_vale_a_maior_nota_e_falha_devolve_none(monkeypatch, tematicas_de_teste):
    def decide(_input, questions, **k):
        # desambiguação: a 1ª pergunta dá nível 1, a 2ª nível 4 (vale a maior)
        return [{"name": q["name"], "type": "score", "score": 3 if q["name"].split("|")[1] == "1" else 0}
                for q in questions]

    monkeypatch.setattr(tematica.ms, "decide", decide)
    got = tematica.triagem("x", "Proéxis", [_e(0), _e(1)], ["desambiguacao", "especialidades"])
    assert got == {"desambiguacao": [7.5, 7.5], "especialidades": [0.0, 0.0]}

    def boom(*a, **k):
        raise RuntimeError("fora do ar")

    monkeypatch.setattr(tematica.ms, "decide", boom)
    assert tematica.triagem("x", "Proéxis", [_e(0)]) is None




def test_registro_cobre_todos_os_cards():
    from app import cards
    from app.prompts_cards import MODULE_ORDER, MODULES

    produz = [k for k in MODULE_ORDER if k in cards.CARDS]  # a ordem lista também os que saíram (pesquisas antigas)
    assert set(produz) <= set(tematica.CARDS)
    assert tematica.card_units(produz) == produz  # 1.6.000: sem grupos (as analogias saíram)
    for k, c in tematica.CARDS.items():  # quem cita lê a base (temática ou inteira); quem não cita, o termo ou o corpus
        if k in MODULES and not c.get("group"):
            assert (c["reads"] in ("thematic", "base")) == bool(MODULES[k].get("cite")), k
        if c["reads"] == "thematic" and not c.get("group"):
            assert k in tematica.TEMATICAS, k
