"""Relação sem parágrafos em comum e conceito raro (1.4.119)."""
import json


def test_conceito_raro_pelo_limiar(monkeypatch):
    from app import rare

    monkeypatch.setattr(rare, "counts", lambda forms, sources: {f: 4 for f in forms})
    assert rare.is_rare(["leveza", "levezas"], ["lo"]) == (True, 8)
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {f: 40 for f in forms})
    assert rare.is_rare(["recin"], ["lo"]) == (False, 40)
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {})  # sem contagem: segue como antes
    assert rare.is_rare(["recin"], ["lo"])[0] is False


def test_sinonimos_so_os_que_existem_nas_obras(monkeypatch):
    from app import rare

    answer = {"termos": [{"termo": "Descontração", "motivo": ""}, {"termo": "leveza", "motivo": "o próprio"},
                         {"termo": "jovialidade", "motivo": ""}, {"termo": "palavra inexistente", "motivo": ""}]}
    monkeypatch.setattr(rare.ms, "llm", lambda *a, **k: json.dumps(answer))
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {"descontração": 3, "jovialidade": 2})
    got = rare.synonyms("Leveza", "", ["dac"], ["Leveza"])
    assert [(x["form"], x["docs"]) for x in got] == [("descontração", 3), ("jovialidade", 2)]

    def boom(*a, **k):
        raise rare.ms.MainServerError("fora do ar")

    monkeypatch.setattr(rare.ms, "llm", boom)
    assert rare.synonyms("Leveza", "", ["dac"], []) == []


def test_lista_de_cada_conceito_por_obra():
    from app.run_multi import concept_sources

    es = [{"source": "DAC", "indexId": "dac", "item": {"text": "a", "relevance": 0.2}},
          {"source": "DAC", "indexId": "dac", "item": {"text": "b", "relevance": 0.8}},
          {"source": "LO", "indexId": "lo", "item": {"text": "c", "relevance": None}}]
    got = concept_sources(es, 1)
    assert [s["indexId"] for s in got] == ["dac", "lo"]
    assert [it["text"] for it in got[0]["items"]] == ["b"] and [it["text"] for it in got[0]["more"]] == ["a"]
    assert got[0]["total"] == 2 and got[0]["shown"] == 1


def test_relacao_inferida_no_pedido():
    from app.prompts_multi import RELACAO_SYSTEM, relacao_user

    txt = relacao_user(["Seriedade", "Leveza"], "", "", definitions="[T1] …", inferred=True)
    assert "inferência sustentada" in txt and "estado insuficiente" in txt
    assert "os conceitos juntos" not in txt
    assert "Use inferida se" in RELACAO_SYSTEM
    assert "os conceitos juntos" in relacao_user(["A", "B"], "", "[T2] …")


def test_presenca_nas_obras_e_no_corpus(monkeypatch):
    from app import rare, speller

    monkeypatch.setattr(speller, "form_counts", lambda forms, sources: {f: (3, 10) for f in forms})
    assert rare.presence(["leveza", "levezas"], ["lo"]) == (6, 20)


def test_sinonimos_valem_onde_vale_a_familia(tematicas_de_teste):
    from app import tematica

    es = [{"source": "LO", "indexId": "lo", "item": {"text": "x", "layer": "sinonimos"}}]
    assert tematica.thematic(es, [8.0], "desambiguacao")[0] == es  # aceita núcleo e família: aceita os sinônimos
    assert tematica.thematic(es, [8.0], "especialidades")[0] == []  # só o núcleo


