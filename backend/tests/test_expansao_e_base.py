"""A forma por extenso pelo Thesaurus (1.4.209) e a base temática ampliada na primeira redação (1.4.210), sem rede."""
from app import bases, blocks, bridge


def test_abreviacao_pelo_comeco_de_cada_palavra():
    assert bridge.abbreviates("recin", "reciclagem intraconsciencial")
    assert bridge.abbreviates("tenepes", "tarefa energética pessoal")
    assert bridge.abbreviates("proéxis", "programação existencial")
    assert bridge.abbreviates("EV", "estado vibracional")
    assert not bridge.abbreviates("recin", "recinologia")  # derivado, não forma por extenso
    assert not bridge.abbreviates("consciência", "consciência humana")
    assert not bridge.abbreviates("cosmoética", "ética cósmica")  # fora de ordem


def test_ponte_ganha_a_forma_por_extenso_do_thesaurus():
    neo = {"nature": "neologismo", "expansion": "", "bridge": "renovação pessoal", "sense": "s"}
    got = bridge.with_expansion(neo, "recin", ["recins", "reciclagem intraconsciencial"])
    assert got["expansion"] == "reciclagem intraconsciencial" and got["bridge"] == "renovação pessoal"
    line = bridge.line("cognatos", got, "recin")
    assert "abreviação de «reciclagem intraconsciencial»" in line and "Liste os cognatos" in line
    assert bridge.shown("cognatos", got) == {"read": "reciclagem intraconsciencial", "nature": "neologismo",
                                             "kind": "expansion"}
    # sem ponte da IA (falhou ou leu como palavra comum), a forma por extenso basta
    assert bridge.with_expansion(None, "recin", ["reciclagem intraconsciencial"])["expansion"]
    # a sigla da IA fica como veio
    sig = {**neo, "nature": "sigla", "expansion": "Estado Vibracional"}
    assert bridge.with_expansion(sig, "EV", ["estado vibracional"]) is sig
    assert bridge.with_expansion(neo, "recin", ["recinologia"]) is neo


def _entry(n, layer="nucleo"):
    return {"source": "LO", "indexId": "lo", "item": {"row": n, "text": f"trecho {n}", "layer": layer}}


def test_bloco_abaixo_do_minimo_desce_ao_corte_da_canonica():
    entries = [_entry(n) for n in range(8)]
    scores = [6.0, 4.5, 4.0, 3.5, 3.2, 2.0, 1.0, None]  # um só no corte 5
    strict, weak = blocks.thematic(entries, scores, "analogias_antagonicos")
    assert weak and len(strict) == blocks.BLOCKS["analogias_antagonicos"]["min"]  # completada até o mínimo
    wide, wide_weak = blocks.thematic(entries, scores, "analogias_antagonicos", cut=bases.cut({}))
    assert not wide_weak and [e["item"]["row"] for e in wide] == [0, 1, 2, 3, 4, 5]  # todos os de nota ≥ 2 (corte padrão)


def test_acepcao_proposta_e_lida_pelos_cards(tmp_path, monkeypatch):
    """1.4.211: a porteira propõe a acepção; a escolhida vai aos cards e ao dossiê, não à nota da base."""
    import json

    from app import acepcao
    from app import mainserver as ms

    assert acepcao.clean({"acepcoes": [{"rotulo": "o ser", "descricao": "a conscin ou consciex"}], "estudada": 0}) is None
    got = acepcao.clean({"acepcoes": [{"rotulo": "o ser", "descricao": "a conscin ou consciex"},
                                      {"rotulo": "a lucidez", "descricao": "o estado de estar consciente"}], "estudada": 7})
    assert got == {"lista": [{"rotulo": "o ser", "descricao": "a conscin ou consciex"},
                             {"rotulo": "a lucidez", "descricao": "o estado de estar consciente"}], "estudada": 0}
    monkeypatch.setattr(ms, "llm", lambda *a, **k: json.dumps({"acepcoes": [], "estudada": 0}))
    assert acepcao.propose("tenepes", ["um trecho"]) is None
    assert acepcao.line({}) == ""
    line = acepcao.line({"acepcao": "o ser: a conscin ou consciex", "acepcaoOutras": ["a lucidez"]})
    assert "ACEPÇÃO ESTUDADA" in line and "a lucidez" in line

    from .test_pipeline_offline import FakeMS, _run

    fake = FakeMS()
    calls = []
    real = fake.llm
    fake.llm = lambda system, user, **k: (calls.append(system + "\n" + user), real(system, user, **k))[1]
    rated = []
    real_decide = fake.decide
    fake.decide = lambda input_text, questions, **k: (rated.append(input_text), real_decide(input_text, questions, **k))[1]
    job = _run(tmp_path, monkeypatch, fake, acepcao="o ser: a conscin ou consciex", acepcaoOutras=["a lucidez"])
    assert job.status == "done", job.error
    with_acep = [c for c in calls if "ACEPÇÃO ESTUDADA" in c]
    assert any("DOSSIÊ CONCEITUAL" in c for c in with_acep)  # o dossiê
    assert len(with_acep) >= 4  # e os cards de conteúdo
    assert not any("ACEPÇÃO ESTUDADA" in x for x in rated)  # a nota (Decisions) não muda
