"""Itens repetidos entre listas e entre a compreensão e os blocos irmãos."""
from app.prompts import DOSSIE_SECTION_NAMES, DOSSIE_SECTIONS, DOSSIE_TASK, dossie_part_user
from app.steps import dedupe_dossie, dedupe_items



def test_partes_sao_as_secoes_do_dossie():
    assert "\n\n".join(DOSSIE_SECTIONS) in DOSSIE_TASK
    assert DOSSIE_SECTION_NAMES == ["Definição nuclear", "Características", "Contextos de uso no corpus",
                                    "Relações conceituais"]  # 1.4.223: as Distinções foram para a Desambiguação
    nuclear = dossie_part_user("Tenepes", 0)
    assert "### Definição nuclear" in nuclear and "### Características" not in nuclear and "TETO DE ITENS" not in nuclear
    lista = dossie_part_user("Tenepes", 3, "**Definição.** A *tenepes* é X.", items=9)
    assert "### Relações conceituais" in lista and "### Características" not in lista
    assert "A *tenepes* é X." in lista and "TETO DE ITENS POR LISTA: 9" in lista


def test_item_repetido_fica_na_primeira_lista():
    texts, n = dedupe_items(["### A\n- **Assistência:** um [T1]\n- **Energia:** dois", "### B\n- **assistencia:** de novo\n- **Outro:** três"])
    assert n == 1 and "de novo" not in texts[1] and "Outro" in texts[1]


def test_compreensao_cede_o_item_ao_bloco_irmao():
    dossie = ("### Definição nuclear\n**Definição.** X.\n\n### Relações conceituais\n- **Cosmoética:** parte de\n"
              "- **Proéxis:** condição\n\n### Distinções importantes\n- **Direito Humano e ética:** não é\n- **Lei:** outro")
    modules = {"desambiguacao": {"content": "- **Direito Humano:** contraste"},
               "analogias_campos": {"content": "- **Cosmoética:** especialidade"},
               "especialidades": {"content": "**01.** **Filosofia:** estuda"}}
    out, n = dedupe_dossie(dossie, modules)
    assert n == 2 and "Cosmoética" not in out and "Direito Humano" not in out
    assert "Proéxis" in out and "**Lei:**" in out and "### Distinções importantes" in out


def test_compreensao_cede_aos_cards_vizinhos_de_escopo():
    """1.4.57: Características × Atributos, Contextos × Parafatos e Distinções × Antagônicos (casos de «Autocrítica»)."""
    dossie = ("### Características\n- **Realismo sobre si:** a\n- **Autodiscernimento ampliado:** b\n\n"
              "### Contextos de uso no corpus\n- **Teleguiamento:** c\n- **Tenepes:** d\n- **Autoincorrupção:** g\n\n"
              "### Distinções importantes\n- **Autocomplacência:** e\n- **Heterocrítica:** f")
    modules = {"analogias_atributos": {"content": "- **Autodiscernimento ampliado:** Decorre: x\n- **Autoincorrupção:** y"},
               "analogias_parafatos": {"content": "- **Teleguiamento:** y"},
               "analogias_antagonicos": {"content": "- **Autocomplacência:** z"},
               "desambiguacao": {"content": "### 1. Sentido\n\n**Termos próximos:** a, b\n\n- **Heterocrítica:** w"}}
    out, n = dedupe_dossie(dossie, modules)
    assert n == 5 and "Realismo sobre si" in out and "Tenepes" in out
    assert not any(x in out for x in ("Autodiscernimento", "Teleguiamento", "Autocomplacência", "Heterocrítica",
                                      "Autoincorrupção"))


def test_bloco_so_le_as_camadas_que_aceita():
    from app import blocks

    def e(layer=None):
        return {"item": {"text": "x", **({"layer": layer} if layer else {})}}

    entries = [e(), e("familia"), e("vizinhanca")]
    got, _ = blocks.thematic(entries, [9, 9, 9], "especialidades")  # só o núcleo
    assert got == [entries[0]]
    got, _ = blocks.thematic(entries, [9, 9, 9], "analogias_campos")  # núcleo e família
    assert got == [entries[0], entries[1]]


def test_compreensao_em_json_vira_o_markdown_de_sempre():
    """1.4.60: a compreensão sai em JSON; o código monta o Markdown, com o tipo da relação (lista fechada) em negrito."""
    import json

    from app.prompts import DOSSIE_MAX_ITEMS, RELATION_TYPES, dossie_markdown, dossie_nuclear, dossie_schema, dossie_to_data
    from app.steps import _dossie_text, dedupe_dossie_internal

    schema = dossie_schema()
    assert schema["required"] == ["definicao", "papel_teatico", "caracteristicas", "contextos", "relacoes"]
    assert DOSSIE_MAX_ITEMS == 8
    tipo = schema["properties"]["relacoes"]["items"]["properties"]["tipo"]
    assert tipo["enum"] == RELATION_TYPES and "veículo/instrumento" in RELATION_TYPES
    assert dossie_schema(["relacoes"])["required"] == ["relacoes"]
    assert dossie_schema(["definicao"])["required"] == ["definicao", "papel_teatico"]
    data = {"definicao": "A *autocrítica* é o exame de si. [T1]",
            "papel_teatico": "Qualifica a autopesquisa e acelera reciclagens íntimas. [T2]",
            "caracteristicas": [{"sintese": "realismo sobre si:", "texto": "desfaz a imagem idealizada. [T2]"}],
            "contextos": [],
            "relacoes": [{"termo": "Autavaliação", "tipo": "veículo/instrumento",
                          "explicacao": "a autocrítica sustenta a análise dos próprios atos. [T10]"},
                         {"termo": "Heterocrítica", "tipo": "pré-requisito", "explicacao": "antecede. [T4]"}]}
    md = _dossie_text(json.dumps(data), 1)
    assert md == ("### Definição nuclear\n**Definição.** A *autocrítica* é o exame de si. [T1]\n\n"
                  "**Síntese teática.** Qualifica a autopesquisa e acelera reciclagens íntimas. [T2]\n\n"
                  "### Características\n- **Realismo sobre si:** desfaz a imagem idealizada. [T2]\n\n"
                  "### Relações conceituais\n- **Autavaliação:** **veículo/instrumento** — a autocrítica sustenta a "
                  "análise dos próprios atos. [T10]")
    assert "**Síntese teática.**" in dossie_nuclear(md)
    parsed = dossie_to_data(md)
    assert parsed["papel_teatico"] == "Qualifica a autopesquisa e acelera reciclagens íntimas. [T2]"
    assert parsed["relacoes"][0]["termo"] == "Autavaliação" and parsed["relacoes"][0]["tipo"] == "veículo/instrumento"
    d_esp = ("### Contextos de uso no corpus\n"
             "- **Estudo da Paracerebrologia:** insere-se na ciência. [T1]\n"
             "- **Estado projetado:** ocorre na projeção. [T2]")
    cleaned, rem = dedupe_dossie_internal(d_esp, {"especialidades": {"content": "- **Paracerebrologia:** ciência. [T1]"}})
    assert rem == 1 and "Paracerebrologia" not in cleaned and "Estado projetado" in cleaned
    assert dossie_markdown(data).count("\n- ") == 3  # sem teto, as duas relações
    assert _dossie_text("### Definição nuclear\nTexto.", 5) == "### Definição nuclear\nTexto."  # sem JSON, como veio
    # o texto continua a frase depois do termo: minúscula no artigo ou preposição, nunca no nome próprio
    lists = {"contextos": [{"sintese": "Estudo", "texto": "No *Léxico de Ortopensatas*, aparece. [T1]"},
                           {"sintese": "Obra", "texto": "Homo sapiens pacificus traz o termo. [T2]"}]}
    md = dossie_markdown(lists)
    assert "- **Estudo:** no *Léxico de Ortopensatas*, aparece." in md and "- **Obra:** Homo sapiens" in md
