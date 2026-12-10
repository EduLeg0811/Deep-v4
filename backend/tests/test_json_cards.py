"""1.4.63: cards em JSON (Desambiguação, Relações Interdisciplinares, Tradução, Cognatos, a relação entre conceitos e
os itens da Sistematização). A IA preenche os campos; o código monta o Markdown no formato do card, o mesmo de antes."""
import json

from app import mainserver as ms
from app.prompts_cards import JSON_CARDS, module_task
from app.prompts_multi import blocos_markdown, relacao_blocos
from app.steps import module_payload


def test_card_em_json_pede_o_esquema_e_grava_o_markdown(monkeypatch):
    seen = {}

    def llm(system, user, **k):
        seen.update(k, system=system)
        return json.dumps({"cognatos": [{"vocabulo": "crítico", "nota": "do mesmo radical"},
                                        {"vocabulo": "", "nota": "vazio sai"}]})

    monkeypatch.setattr(ms, "llm", llm)
    out = module_payload("cognatos", "autocrítica", {"model": "m"}, [])
    assert seen["response_schema"] is JSON_CARDS["cognatos"]["schema"] and "Campos da resposta (JSON)" in seen["system"]
    assert out["content"] == "**01.** **Crítico:** do mesmo radical"


def test_traducao_na_ordem_e_com_transliteracao():
    md = JSON_CARDS["traducao"]["render"]({
        "ingles": {"traducao": "self-criticism", "transliteracao": ""},
        "chines": {"traducao": "自我批评", "transliteracao": "zìwǒ pīpíng"},
        "russo": {"traducao": "самокритика", "transliteracao": "samokritika"}})  # só chinês, grego e sânscrito
    assert md.splitlines() == ["**01.** **Inglês:** self-criticism", "**02.** **Russo:** самокритика",
                               "**03.** **Chinês:** 自我批评 (zìwǒ pīpíng)"]


def test_especialidades_e_desambiguacao_no_formato_do_card():
    md = JSON_CARDS["especialidades"]["render"]({"areas": [
        {"area": "Psicologia", "explicacao": "a autocrítica é estudada [T2].", "autor": "A. Bandura", "obra": "*Self-Efficacy*"}]})
    assert md == "**01.** **Psicologia:** a autocrítica é estudada [T2]. **Exemplo:** A. Bandura - *Self-Efficacy*."


def test_card_em_json_pede_os_campos():
    assert "Campos da resposta (JSON)" in module_task("especialidades", "x")


def test_relacao_em_blocos_a_partir_do_json():
    """1.6.005: a relação é gravada em blocos (o formato da Compreensão), na ordem de leitura; o vazio não entra."""
    b = relacao_blocos({"natureza": {"sintese": "complementaridade", "texto": "os dois se apoiam [T1]"},
                        "contatos": [{"sintese": "reciclagem", "texto": "ambos pedem revisão [T1, T2] [T3]"}],
                        "distincoes": [{"conceito": "**Paradireito**", "texto": "a lei extrafísica"}], "estudo": []},
                       check=lambda t: t.replace("[T3]", "").strip(), base=["T1", "T2"])
    assert list(b) == ["natureza", "contatos"]
    assert b["natureza"]["itens"] == [{"titulo": "Complementaridade", "texto": "os dois se apoiam [T1]",
                                       "tipo": "interpretacao", "citacoes": ["T1"], "origem": "relacao"}]
    assert b["contatos"]["itens"][0]["citacoes"] == ["T1", "T2"]  # a citação que a conferência tirou não fica
    assert b["contatos"]["base"] == ["T1", "T2"]
    assert blocos_markdown(b).split("\n\n")[0] == "### Natureza da relação\n- **Complementaridade:** os dois se apoiam [T1]"


def test_relacao_abre_com_a_definicao():
    from app.prompts_multi import RELACAO_SCHEMA, relacao_definition
    assert RELACAO_SCHEMA["required"][0] == "definologia"
    d = relacao_definition({"definologia": {"relacao": "a interação recin–recéxis é o encadeamento [T7]",
                                            "conceitos": [{"conceito": "**Recin**", "texto": "a reciclagem íntima [T9]"},
                                                          {"conceito": "Recéxis", "texto": ""}]}})
    assert d == {"text": "A interação recin–recéxis é o encadeamento [T7]",
                 "parts": [{"term": "Recin", "text": "A reciclagem íntima [T9]"}]}
    assert relacao_definition({"natureza": {}}) is None
    # estrita: só a primeira frase (o resto é comentário); os nomes do corpus à parte
    d = relacao_definition({"definologia": {"relacao": "A interação é a articulação, cf. o par. [T7, T8] O corpus a "
                                                        "apresenta como ciclo. [T7] Trata-se de influência.",
                                            "nomes": "*ciclo recéxis-recin*", "conceitos": []}})
    assert d["text"] == "A interação é a articulação, cf. o par. [T7, T8]" and d["names"] == "*ciclo recéxis-recin*"




def test_relacao_preserva_estado_e_separa_bases(monkeypatch):
    from app.relation_helpers import relacao_verificada

    calls = []

    def decide(rules, questions):
        calls.append((rules, questions))
        return [{"name": q["name"], "type": "choice",
                 "probabilities": [{"value": "integral", "probability": 0.95}]}
                for q in questions]

    monkeypatch.setattr(ms, "decide", decide)
    texts = {"T1": "Traço de A", "T2": "Traço de B", "T3": "Relação explícita entre A e B"}
    data = {"estado": "documentada",
            "definologia": {"relacao": "A relação é explícita [T3]", "nomes": "Nome sem base",
                            "conceitos": [{"conceito": "A", "texto": "A tem um traço [T1]"}]},
            "contatos": [{"sintese": "Escopo errado", "texto": "A ligação é explícita [T1]"}]}
    state, blocks, definitions = relacao_verificada(data, ["T3"], {"T1", "T2"}, texts)
    assert state == "documentada" and not blocks
    assert definitions["text"].endswith("[T3]") and definitions["parts"][0]["text"].endswith("[T1]")
    assert "names" not in definitions

    data.update(estado="inferida", contatos=[{"sintese": "Hipótese", "texto": "Pode haver relação [T1, T2]"}])
    state, blocks, definitions = relacao_verificada(data, [], {"T1", "T2"}, texts)
    assert state == "inferida" and not definitions["text"]
    assert blocks["contatos"]["itens"][0]["citacoes"] == ["T1", "T2"]
    assert "hipótese" in calls[-1][0]
    data["contatos"][0]["texto"] = "Pode haver relação [T1]"
    state, blocks, _ = relacao_verificada(data, [], {"T1", "T2"}, texts)
    assert state == "insuficiente" and not blocks


def test_as_distincoes_citam_os_dois_conceitos(monkeypatch):
    """STATUS, item 66: «Tenepes e Proéxis» saiu com a distinção só da Tenepes (na auditoria e em uma de duas rodadas
    de 09/12). A que falta, porque o modelo não a escreveu ou porque a conferência a cortou, vem da definição nuclear
    do conceito, já conferida nos blocos dele, se ela cita trechos do conceito."""
    from app.relation_helpers import relacao_verificada

    monkeypatch.setattr(ms, "decide", lambda rules, qs: [
        {"name": q["name"], "type": "choice", "probabilities": [
            {"value": "sem_evidencia" if "Sem apoio" in q["instructions"] else "integral", "probability": 0.95}]}
        for q in qs])
    texts = {"T1": "Tenepes é tarefa energética", "T2": "Proéxis é programação existencial", "T3": "A e B"}
    nucleos = {"Tenepes": "A tenepes é a tarefa energética pessoal [T1].",
               "Proéxis": "A proéxis é a programação existencial [T2];"}
    for distincoes in ([{"conceito": "Tenepes", "texto": "Distingue-se como tarefa energética [T1]"}],
                       [{"conceito": "Tenepes", "texto": "Distingue-se como tarefa energética [T1]"},
                        {"conceito": "Proéxis", "texto": "Sem apoio [T2]"}]):
        data = {"estado": "documentada", "natureza": {"sintese": "Ligação", "texto": "A e B se ligam [T3]"},
                "distincoes": distincoes}
        _, blocks, _ = relacao_verificada(data, ["T3"], {"T1", "T2"}, texts, nucleos=nucleos)
        itens = blocks["distincoes"]["itens"]
        assert [it["titulo"] for it in itens] == ["Tenepes", "Proéxis"]
        assert itens[0]["texto"] == "Distingue-se como tarefa energética [T1]"
        assert itens[1]["texto"] == "A proéxis é a programação existencial [T2]." and itens[1]["citacoes"] == ["T2"]
        meta = blocks["distincoes"]["meta"]  # STATUS, item 69: o diagnóstico da distinção que faltou
        assert meta["escritas"] == len(distincoes) and meta["daDefinicaoNuclear"] == ["Proéxis"]
        assert [c["conceito"] for c in meta["cortadas"]] == (["Proéxis"] if len(distincoes) == 2 else [])

    data = {"estado": "documentada", "distincoes": []}  # a definição que cita fora dos trechos do conceito não entra
    _, blocks, _ = relacao_verificada(data, ["T3"], {"T1"}, texts, nucleos=nucleos)
    assert [it["titulo"] for it in blocks["distincoes"]["itens"]] == ["Tenepes"]
