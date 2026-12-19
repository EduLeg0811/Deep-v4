"""A Enciclopédia no corpus oficial: a Seleta (`ecwv`), uma fonte só, com os verbetes em blocos agrupados por
`metadata.entry_id` e a Definologia marcada em `metadata.kind`."""
from app import graph, showcase, steps
from app.encyclopedia import EC, EC_LABEL, ec_index, entry_key, is_definologia


def _bloco(entry, kind, text, row):
    return {"id": f"ecwv:p:{row}", "sourceId": EC, "row": row, "title": entry.title(), "text": text,
            "metadata": {"id": f"ecwv:p:{row}", "entry_id": entry, "kind": kind, "title": entry.title(),
                         "author": "", "number": 7}}


def test_a_enciclopedia_e_a_seleta():
    assert ec_index(["lo-tab", "dac"]) == EC == "ecwv"
    assert EC_LABEL == "Enciclopédia - Seleta WV"
    assert ec_index(["dac", "ec-all"]) == "ec-all"


def test_bloco_agrupa_pelo_verbete_e_a_definologia_vem_do_kind():
    defi = _bloco("recin", "definologia", "A recin é a reciclagem intraconsciencial.", 10)
    fato = _bloco("recin", "fatologia", "Definologia citada no meio, não no começo.", 11)
    assert entry_key(defi) == entry_key(fato) == "recin"
    assert is_definologia(defi) and not is_definologia(fato)
    sem_kind = {"text": "**Definologia.** A recin…", "metadata": {"title": "Recin"}}
    assert is_definologia(sem_kind) and entry_key(sem_kind) == "Recin"


def test_vitrine_um_verbete_por_entry_id_com_a_definologia(monkeypatch):
    def f(bloco, rel):
        item = steps.lexical_item(bloco, 1, [])
        item["relevance"] = rel
        return {"indexId": EC, "item": item}

    found = [f(_bloco("recin", "fatologia", "Fato.", 11), 9), f(_bloco("recin", "definologia", "A recin é.", 10), 5),
             f(_bloco("proexis", "definologia", "A proéxis é.", 20), 7)]
    slots = showcase.from_found(found, EC)
    assert [s["row"]["metadata"]["entry_id"] for s in slots] == ["recin", "proexis"]
    assert slots[0]["definologia"]["text"] == "A recin é."
    assert slots[0]["row"]["metadata"]["kind"] == "fatologia"


def test_item_lexico_guarda_o_id_nativo_o_verbete_e_a_secao():
    item = steps.lexical_item(_bloco("recin", "definologia", "A recin é.", 10), 1, [])
    assert (item["recordId"], item["entryId"], item["kind"]) == ("ecwv:p:10", "recin", "definologia")


def test_grafo_le_os_verbetes_da_seleta(monkeypatch):
    """Os verbetes do grafo saem dos trechos que ele já tem (a base canônica), sem buscar a Enciclopédia."""
    monkeypatch.setattr(graph.ms, "occurrences", lambda *a, **k: (_ for _ in ()).throw(AssertionError("buscou")))
    para = {"ref": {"sourceId": "ecwv", "title": "Recin"}, "text": "recin"}
    assert [v["title"] for v in graph.term_verbetes("recin", [para], ["ecwv", "lo-tab"])] == ["Recin"]
    assert graph.term_verbetes("recin", [], ["lo-tab"]) == []
