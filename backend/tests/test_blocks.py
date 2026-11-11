"""Blocos ideativos (sem rede): triagem por bloco, base temática e itens repetidos entre as analogias."""
from app import blocks
from app.steps import dedupe_analogias


def _e(i):
    return {"source": "LO", "indexId": "lo", "item": {"row": i, "text": f"trecho {i}"}}


def test_base_tematica_pelo_corte_e_teto():
    entries = [_e(i) for i in range(20)]
    scores = [10.0 if i < 18 else 2.0 for i in range(20)]
    chosen, weak = blocks.thematic(entries, scores, "analogias_campos")  # teto 12
    assert len(chosen) == 12 and not weak


def test_base_fraca_completa_o_minimo_logo_abaixo_do_corte():
    entries = [_e(i) for i in range(6)]
    scores = [7.5, 4.0, 3.5, 2.5, None, 1.0]  # corte 5, mínimo 3: completa com 4 e 3,5 (nunca abaixo de 3)
    chosen, weak = blocks.thematic(entries, scores, "analogias_parafatos")
    assert [e["item"]["row"] for e in chosen] == [0, 1, 2] and weak
    chosen, weak = blocks.thematic(entries, [1.0] * 6, "analogias_parafatos")
    assert chosen == [] and not weak


def test_triagem_vale_a_maior_nota_e_falha_devolve_none(monkeypatch):
    def decide(_input, questions, **k):
        # desambiguação: a 1ª pergunta dá nível 1, a 2ª nível 4 (vale a maior)
        return [{"name": q["name"], "type": "score", "score": 3 if q["name"].split("|")[1] == "1" else 0}
                for q in questions]

    monkeypatch.setattr(blocks.ms, "decide", decide)
    got = blocks.triage("x", "Proéxis", [_e(0), _e(1)], ["desambiguacao", "especialidades"])
    assert got == {"desambiguacao": [7.5, 7.5], "especialidades": [0.0, 0.0]}

    def boom(*a, **k):
        raise RuntimeError("fora do ar")

    monkeypatch.setattr(blocks.ms, "decide", boom)
    assert blocks.triage("x", "Proéxis", [_e(0)]) is None


def test_analogias_sem_item_repetido_entre_blocos():
    out = {"analogias_campos": {"content": "- **Mentalsomatologia:** a.\n- **Proéxis:** o próprio termo."},
           "analogias_parafatos": {"content": "- **Projeção lúcida:** b."},
           "analogias_atributos": {"content": "- **mentalsomatologia:** repetido.\n- **Lucidez:** c."},
           "analogias_antagonicos": {"content": ""}}
    assert dedupe_analogias(out, "Proéxis") == 2
    assert out["analogias_campos"]["content"] == "- **Mentalsomatologia:** a."
    assert out["analogias_atributos"]["content"] == "- **Lucidez:** c."


def test_registro_cobre_todos_os_cards():
    from app.prompts import ANALOGIAS_FIELDS, MODULE_ORDER, MODULES

    assert set(MODULE_ORDER) <= set(blocks.CARDS)
    assert blocks.group_members("analogias", MODULE_ORDER) == [k for k in MODULE_ORDER if k in ANALOGIAS_FIELDS]
    units = blocks.card_units(MODULE_ORDER)
    assert units.count("analogias") == 1 and not set(ANALOGIAS_FIELDS) & set(units)
    for k, c in blocks.CARDS.items():  # quem cita lê a base (temática ou inteira); quem não cita, o termo ou o corpus
        if k in MODULES and not c.get("group"):
            assert (c["reads"] in ("thematic", "base")) == bool(MODULES[k].get("cite")), k
        if c["reads"] == "thematic" and not c.get("group"):
            assert k in blocks.BLOCKS, k
