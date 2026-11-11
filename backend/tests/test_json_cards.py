"""1.4.63: cards em JSON (Desambiguação, Relações Interdisciplinares, Tradução, Cognatos, a relação entre conceitos e
os itens da Sistematização). A IA preenche os campos; o código monta o Markdown no formato do card, o mesmo de antes."""
import json

from app import mainserver as ms
from app import sistematizacao as si
from app.prompts import JSON_CARDS, module_task, relacao_markdown
from app.steps import _module_payload


def test_card_em_json_pede_o_esquema_e_grava_o_markdown(monkeypatch):
    seen = {}

    def llm(system, user, **k):
        seen.update(k, system=system)
        return json.dumps({"cognatos": [{"vocabulo": "crítico", "nota": "do mesmo radical"},
                                        {"vocabulo": "", "nota": "vazio sai"}]})

    monkeypatch.setattr(ms, "llm", llm)
    out = _module_payload("cognatos", "autocrítica", {"model": "m"}, [])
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
    md = JSON_CARDS["desambiguacao"]["render"]({"acepcoes": [{"descricao": "sentido técnico", "contraste": "corrige × pune",
        "termos": [{"termo": "autocrítica", "diferenca": "exame de si"}, {"termo": "autoflagelação", "diferenca": "punição"}]}]})
    # 1.4.219: «Termos próximos» lista só os afins (o primeiro é o termo consultado)
    assert md.startswith("### 1. Sentido técnico\n\n**Termos próximos:** autoflagelação\n\n- **Autocrítica:**")
    assert md.endswith("**Contraste essencial:** corrige × pune")
    alone = JSON_CARDS["desambiguacao"]["render"]({"acepcoes": [{"descricao": "sentido técnico", "contraste": "",
        "termos": [{"termo": "autocrítica", "diferenca": "exame de si"}]}]})
    assert "Termos próximos" not in alone


def test_card_em_json_pede_os_campos():
    assert "Campos da resposta (JSON)" in module_task("especialidades", "x")


def test_relacao_montada_a_partir_do_json():
    md = relacao_markdown({"natureza": {"sintese": "complementaridade", "texto": "Os dois se apoiam [T1]"},
                           "contatos": [{"sintese": "reciclagem", "texto": "ambos pedem revisão"}],
                           "distincoes": [{"conceito": "Paradireito", "texto": "a lei extrafísica"}], "estudo": []})
    assert md.split("\n\n") == ["### Natureza da relação\n**Complementaridade:** os dois se apoiam [T1]",
                                "### Pontos de contato nos trechos\n- **Reciclagem:** ambos pedem revisão",
                                "### Distinções entre os conceitos\n- **Paradireito:** a lei extrafísica"]


def test_relacao_abre_com_a_definicao():
    from app.prompts import RELACAO_SCHEMA, relacao_definition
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


def test_item_da_sistematizacao_traz_a_sintese():
    assert si._head({"sintese": " **registro diário.** "}) == {"head": "Registro diário"}
    assert si._head({}) == {}
    assert "sintese" in si.SECTION_SCHEMA["properties"]["itens"]["items"]["required"]
