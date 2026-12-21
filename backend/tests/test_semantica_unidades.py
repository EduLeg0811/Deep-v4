"""Os trechos da busca semântica levam à tela o que o índice diz da unidade achada (a camada, os parágrafos dela e o
contexto: enunciado, Definologia, pergunta); a resposta sem esses campos dá o item de sempre."""
from app import steps

ITEM = "**Proexologia**. O item da lista descreve a condição frágil da programação existencial, com exemplo."
SEGUNDO = "**Proexologia**. O parágrafo seguinte do mesmo bloco continua a descrição da programação existencial."


def _sem(*matches: dict) -> dict:
    return {"groups": [{"matches": list(matches)}]}


def _match(text: str, row: int, **extra) -> dict:
    return {"text": text, "index_id": "lo", "score": 0.7, "metadata": {"number": str(row)}, **extra}


def test_os_campos_da_unidade_chegam_ao_item():
    lista = _match(ITEM, 120, layer="L1", unitKind="list_item", unitId="u1",
                   citations=[{"recordKey": "k120", "row": 120, "start": 0, "end": len(ITEM)}],
                   context={"intro": {"row": 118, "text": "As **3 condições**:"}, "group": {"row": 119, "text": " "},
                            "definition": {"row": 100, "text": "A **proéxis** é a programação existencial."}})
    bloco = _match(f"{ITEM}\n\n{SEGUNDO}", 130, layer="L2", unitKind="block",
                   citations=[{"recordKey": "a", "row": 130, "start": 0, "end": 99},
                              {"recordKey": "b", "row": 131, "start": 0, "end": 101}], context={})
    items = steps.semantic_items(_sem(lista, bloco), [], "", 10, {"lo": "LO"})["items"]
    um, dois = items
    assert um["unitLayer"] == "L1"
    assert um["unitSpans"] == [{"row": 120, "start": 0, "end": len(ITEM)}]
    # o grupo sem texto fica de fora; a ordem da tela é a dela, não a da resposta
    assert um["unitContext"] == {"definition": {"row": 100, "text": "A **proéxis** é a programação existencial."},
                                 "intro": {"row": 118, "text": "As **3 condições**:"}}
    assert dois["unitLayer"] == "L2" and [s["row"] for s in dois["unitSpans"]] == [130, 131]
    assert "unitContext" not in dois  # o contexto vazio não vai à tela
    assert "layer" not in um  # a camada do léxico é outra coisa



def test_ec_all_entrega_o_id_do_paragrafo_exibido_sem_mudar_os_recortes():
    citations = [{"recordKey": "ec-all:v7:parafatologia", "row": 35, "start": 0, "end": 50},
                 {"recordKey": "ec-all:v7:questionologia", "row": 36, "start": 2, "end": 60}]
    raw = _match(ITEM, 7, lexical_row=36, layer="L2", citations=citations)
    raw["index_id"] = "ec-all"
    item = steps.semantic_items(_sem(raw), [], "", 10, {"ec-all": "EC-ALL"})["items"][0]
    assert item["recordId"] == "ec-all:v7:questionologia"
    assert item["text"] == ITEM
    assert item["unitSpans"] == [{"row": 35, "start": 0, "end": 50}, {"row": 36, "start": 2, "end": 60}]


def test_sem_os_campos_novos_o_item_fica_como_antes():
    item = steps.semantic_items(_sem(_match(ITEM, 120)), [], "", 10, {"lo": "LO"})["items"][0]
    assert not {"unitLayer", "unitSpans", "unitContext"} & set(item)
    assert item["row"] == 120


def test_a_posicao_e_o_paragrafo_da_lexica_nao_a_numeracao_da_obra():
    """No índice R3, `metadata.number` é o § do livro (ou o nº do verbete); o parágrafo no corpus é `lexical_row`."""
    hsr = _match(ITEM, 27156, lexical_row=22344)
    item = steps.semantic_items(_sem(hsr), [], "", 10, {"lo": "LO"})["items"][0]
    assert item["row"] == 22344
    assert {"key": "number", "label": "Nº", "value": "27156"} in item["meta"]  # o Nº exibido segue o da obra
    # o mesmo parágrafo na léxica (pela posição) sai da semântica
    lex = [{"indexId": "lo", "items": [{"row": 22344, "text": "outro texto do parágrafo"}]}]
    assert not steps.semantic_items(_sem(hsr), lex, "", 10, {"lo": "LO"})["items"]
