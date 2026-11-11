"""1.4.226: as correções da auditoria da aba Neologia («Paracérebro», memorial seção 7.11), sem rede."""
from app import neology, review, synonyms
from app.associations import SYSTEM as ASSOC_SYSTEM
from app.prompts import MODULES


def test_termos_associados_nao_fazem_sinonimia():
    assert "Associado não é sinônimo" in ASSOC_SYSTEM and "mais tecnicamente" in ASSOC_SYSTEM


def test_revisao_le_os_trechos_de_cada_item_dos_associados():
    payload = {"content": "**01.** **Mentalsoma** — x", "hits": {"Mentalsoma": ["T7", "T47"], "Holossoma": []}}
    row = review.summary("termos_associados", payload, "g", True)
    assert row["trechosCitados"] == 2 and row["trechosPorItem"] == {"Mentalsoma": ["T7", "T47"]}
    block = review.passages_block({"termos_associados": payload}, {"T7": "centralização no paracérebro", "T9": "outro"})
    assert "[T7]" in block and "[T9]" not in block
    assert "trechosPorItem" not in review.summary("sinonimologia", {"content": "01. A [T1]"}, "g", True)


def test_associados_tem_refacao():
    import inspect

    from app import run_concept, run_side

    assert "redo_assoc" in inspect.getsource(run_concept.ConceptSteps.cards)
    assert "extra" in inspect.signature(run_side.SideSteps.run_associated).parameters


def test_cronologia_das_definicoes_prefere_a_definicao_ao_traco():
    defs = [{"indexId": "dac", "source": "DAC", "row": 523, "text": "Paracérebro: parapsicoteca pessoal.", "trait": True,
             "cid": "T32"},
            {"indexId": "dac", "source": "DAC", "row": 3107, "text": "O paracérebro é o cérebro extrafísico.", "cid": "T2"},
            {"indexId": "lo", "source": "LO", "row": 17172, "text": "O paracérebro é o princípio organizador.",
             "trait": True, "cid": "T21"}]
    rows = {r["indexId"]: r for r in neology.def_chronology(defs)}
    assert rows["dac"]["cid"] == "T2" and rows["dac"]["docs"] == 1 and "trait" not in rows["dac"]
    assert rows["lo"]["cid"] == "T21" and rows["lo"]["trait"] is True  # a obra só com traços entra, marcada


def test_etimologia_sem_bastidor_e_com_os_prefixos_do_corpus():
    assert "diga que o corpus não a explica" not in neology.ETYM_SYSTEM
    assert "para- (além do físico, extrafísico" in neology.ETYM_SYSTEM
    assert "Não comente a base" in neology.ETYM_SYSTEM


def test_sinonimologia_hermeneutica_e_pedaco_da_definicao():
    sys = MODULES["sinonimologia"]["system"]
    assert "«consciência ou inteligência»" in sys  # 1.4.215 continua
    assert "ou seja, B" in sys and "ESTADO do termo" in sys and "«cérebro do psicossoma»" in sys
    assert synonyms.declared("consciência", "Inteligência", "A consciência, ou inteligência, é o princípio")
    assert synonyms.declared("recin", "reciclagem intraconsciencial", "a recin (reciclagem intraconsciencial)")
    assert not synonyms.declared("paracérebro", "mentalsoma", "somente com o mentalsoma, ou o paracérebro isolado, em")
    assert not synonyms.declared("paracérebro", "holomemória", "a holomemória, ou seja, o paracérebro")


def test_locucoes_destacadas_pelo_autor_e_sem_a_partir_de():
    texts = ["A Consciex Livre (CL) é o *paracérebro purificado,* permanentemente sem psicossoma.",
             "A maior esfera de ação é a manifestação do **paracérebro solto** da *Consciex Livre* (CL).",
             "mede 4,5 metros de raio, a partir do paracérebro da pessoa.",
             "**Paracérebro**. *Paracérebro: acervo automnemônico.* *o paracérebro é a consciência*"]
    got = neology.extract_locutions(texts, ["paracérebro"])
    assert got["paracerebro purificado"]["emph"] and got["paracerebro solto"]["emph"]
    assert not any("partir" in k for k in got)
    assert not any(k.startswith("paracerebro e") or k == "paracerebro" for k in got)
    def hits(_f: str) -> list[str]:
        return ["T1"]
    locs = neology.locutions("paracérebro", ["paracérebro"], None, [], texts, hits)
    forms = {x["form"] for g in locs["groups"] for x in g["items"]}
    assert {"paracérebro purificado", "paracérebro solto"} <= forms  # num parágrafo só, pelo destaque


def test_flexao_do_derivado_junta_se_a_ele():
    items = [{"form": "paracerebral", "docs": 2, "hits": ["T1", "T2"]},
             {"form": "paracerebrologia", "docs": 3, "hits": ["T3", "T4", "T5"]},
             {"form": "paracerebrais", "docs": 2, "hits": ["T2", "T6"]}]
    got = neology.merge_inflections(items)
    assert [d["form"] for d in got] == ["paracerebral", "paracerebrologia"]
    assert got[0]["hits"] == ["T1", "T2", "T6"] and got[0]["docs"] == 3 and got[0]["variants"] == ["paracerebrais"]


# --- 1.4.227: a medição da 1.4.226 (memorial seção 7.13) ---------------------------------------------------------

def test_destaque_so_nos_formatos_de_locucao():
    texts = ["*paracérebros potencializam paracérebros*", "*produtos diretos do paracérebro*",
             "a *utilização evoluída do paracérebro*", "a *depuração do paracérebro*", "os *paracérebros conjugados*"]
    got = neology.extract_locutions(texts, ["paracérebro", "paracérebros"])
    assert "depuracao do paracerebro" in got and "paracerebros conjugados" in got
    assert not any(k.startswith(("paracerebros potencializam", "produtos", "utilizacao")) for k in got)


def test_sinonimologia_tira_o_pedaco_da_definicao(monkeypatch):
    base = ("[T1] **Definição.** O paracérebro é o cérebro extrafísico do psicossoma da consciência. "
            "[T3] **Definição.** Paracérebro: cérebro extrafísico do psicossoma tanto da consciência")
    assert synonyms.definition_piece("Paracérebro", "Cérebro do psicossoma", base)
    assert not synonyms.definition_piece("Paracérebro", "Cérebro extrafísico", base, ["cerebro extrafisico"])
    assert not synonyms.definition_piece("Paracérebro", "Mentalsoma", base)
    monkeypatch.setattr(synonyms.ms, "decide", lambda _i, qs, **k: [{"probability": 0.1} for _ in qs])
    out, gone = synonyms.check_card("Paracérebro", "01. Cérebro extrafísico [T3]\n02. Cérebro do psicossoma [T3]", base,
                                    registered=["cerebro extrafisico"])
    assert out == "01. Cérebro extrafísico [T3]" and gone == ["Cérebro do psicossoma"]

    def boom(*a, **k):
        raise RuntimeError("fora do ar")

    monkeypatch.setattr(synonyms.ms, "decide", boom)  # sem a API, o pedaço da definição sai do mesmo jeito
    out, gone = synonyms.check_card("Paracérebro", "01. Cérebro extrafísico [T3]\n02. Cérebro do psicossoma [T3]", base,
                                    registered=["cerebro extrafisico"])
    assert out == "01. Cérebro extrafísico [T3]" and gone == ["Cérebro do psicossoma"]


def test_antonimologia_e_revisao_sem_o_que_o_item_nao_e():
    from app.prompts import ANALOGIAS_BLOCKS

    assert "não o que o item não é" in ANALOGIAS_BLOCKS["analogias_antagonicos"][1]
    assert "nome curto" in review.SYSTEM and "sem ser sinônimo de" in review.SYSTEM


def test_pedaco_da_definicao_lido_no_sentido():
    """1.4.228: a definição vem no sentido do card (o bloco antes da base), no formato da Fonte."""
    import inspect

    from app import run_concept

    sense = ("Fonte: [T2] Waldo Vieira · DAC\n\n**Definição.** Paracérebro: cérebro extrafísico do psicossoma tanto da "
             "consciência que esteja dessomada")
    assert synonyms.definition_piece("Paracérebro", "Cérebro do psicossoma", "[T9] outro trecho\n\n" + sense)
    assert '(sense or "")' in inspect.getsource(run_concept.ConceptSteps.cards)


# --- 1.4.228: Termos Associados sem nome nem narração (memorial seção 7.15, R1 a R3) -------------------------------

def test_associados_conferem_nome_e_narracao(monkeypatch):
    import json

    from app import associations as a, rerank
    from app import synonyms as syn_mod

    assert a.flawed("termina no mentalsoma, mais apropriadamente denominado paracérebro")
    assert a.flawed("o trecho apresenta a centralização neste") and a.flawed("Parafenômeno, segundo o trecho, raro")
    assert not a.flawed("Ocorre de paracérebro a paracérebro.") and "sem narrar a fonte" in a.SYSTEM

    cands = [{"term": t, "key": a._key(t.lower()), "cooccurrences": 3, "corpusTotal": 9, "score": s, "kinds": ["ênfase"],
              "snippet": "", "hits": ["T1"]} for t, s in (("holossoma", 2.0), ("mentalsoma", 1.5), ("paratelepatia", 1.0))]
    monkeypatch.setattr(a, "rank_candidates", lambda *x, **k: {"scope": "s", "paragraphs": 9, "candidates": list(cands),
                                                                 "hitRefs": {c["key"]: ["T1"] for c in cands}})
    monkeypatch.setattr(syn_mod, "find_synonyms", lambda *x, **k: {"canonical": {}, "aliases": {}})
    monkeypatch.setattr(rerank, "relevant_terms", lambda *x, **k: {})
    calls = []

    def llm(system, user, **k):
        calls.append(user)
        if len(calls) == 1:
            return json.dumps({"itens": [
                {"termo": "holossoma", "descricao": "Termina no mentalsoma, mais apropriadamente denominado paracérebro."},
                {"termo": "mentalsoma", "descricao": "Segundo o trecho, é o mesmo veículo."},
                {"termo": "paratelepatia", "descricao": "Ocorre de paracérebro a paracérebro."}]})
        return json.dumps({"itens": [{"termo": "holossoma", "descricao": "Conjunto dos veículos, que abriga o paracérebro."},
                                     {"termo": "mentalsoma", "descricao": "Outro nome do paracérebro."}]})

    monkeypatch.setattr(a.ms, "llm", llm)
    got = a.associated_terms("paracérebro", [], [], model="m", effort="low")
    assert len(calls) == 2 and "REESCREVA" in calls[1] and "paratelepatia" not in calls[1]
    descr = {it["term"]: it["description"] for it in got["items"]}
    assert descr == {"holossoma": "Conjunto dos veículos, que abriga o paracérebro.",
                     "paratelepatia": "Ocorre de paracérebro a paracérebro."}
    assert "mentalsoma" in got["contentMore"]  # insistiu no defeito: fica sem descrição, no «Mostrar mais»


def test_tesauro_aponta_o_trecho_confirma(monkeypatch):
    """1.4.229 (memorial seção 7.17, decisão do usuário): o equivalente do tesauro só fica se um trecho da base usar a
    forma inteira; o registrado sem trecho sai sem a pergunta."""
    from app.prompts import MODULES

    base = ("[T1] **Definição.** O paracérebro é o cérebro extrafísico do psicossoma da consciência. "
            "[T3] **Definição.** Paracérebro: cérebro extrafísico do psicossoma tanto da consciência")
    assert synonyms.in_base("cerebro extrafisico", base) and not synonyms.in_base("cerebro do psicossoma", base)
    reg = ["cerebro extrafisico", "cerebro do psicossoma", "emocionalizador", "segundo cerebro"]
    monkeypatch.setattr(synonyms.ms, "decide", lambda _i, qs, **k: [{"probability": 0.1} for _ in qs])
    out, gone = synonyms.check_card(
        "Paracérebro", "01. Cérebro extrafísico [T3]\n02. Cérebro do psicossoma [T3]\n03. Emocionalizador\n04. Segundo cérebro",
        base, registered=reg)
    assert out == "01. Cérebro extrafísico [T3]" and gone == ["Cérebro do psicossoma", "Emocionalizador", "Segundo cérebro"]
    assert "o tesauro aponta, o trecho confirma" in MODULES["sinonimologia"]["system"]


# --- 1.4.230: o sentido nos Termos Associados e no Grafo (memorial seção 7.19, S1 a S3) ----------------------------

SENSE = "[DAC, p. 954] Definologia. O paracérebro é o cérebro extrafísico do psicossoma da consciex."


def test_associados_recebem_o_sentido(monkeypatch):
    import json

    from app import associations as a, rerank
    from app import synonyms as syn_mod

    cands = [{"term": "holossoma", "key": a._key("holossoma"), "cooccurrences": 3, "corpusTotal": 9, "score": 1.0,
              "kinds": ["ênfase"], "snippet": "", "hits": ["T1"]}]
    monkeypatch.setattr(a, "rank_candidates", lambda *x, **k: {"scope": "s", "paragraphs": 9, "candidates": list(cands),
                                                                 "hitRefs": {cands[0]["key"]: ["T1"]}})
    monkeypatch.setattr(syn_mod, "find_synonyms", lambda *x, **k: {"canonical": {}, "aliases": {}})
    seen = {}
    monkeypatch.setattr(rerank, "relevant_terms", lambda t, pool, sense="": seen.setdefault("filtro", sense) and {})
    users = []
    monkeypatch.setattr(a.ms, "llm", lambda s, u, **k: (users.append(u), json.dumps(
        {"itens": [{"termo": "holossoma", "descricao": "Conjunto dos veículos."}]}))[1])
    a.associated_terms("paracérebro", [], [], model="m", effort="low", sense=SENSE)
    assert "SENTIDO DE «paracérebro»" in users[0] and "cérebro extrafísico do psicossoma" in users[0]
    assert users[0].index("SENTIDO") < users[0].index("CANDIDATOS")
    assert seen["filtro"] == SENSE  # o filtro de ruído também
    assert a.sense_block("x", "") == ""


def test_grafo_descreve_e_agrupa_com_o_sentido(monkeypatch):
    import json

    from app import graph

    users = []

    def llm(system, user, **k):
        users.append((system, user))
        return json.dumps({"termos": [{"termo": "holossoma", "descricao": "Culmina no mentalsoma, mais precisamente no paracérebro."},
                                      {"termo": "psicossoma", "descricao": "Veículo extrafísico que abriga o paracérebro."}]})

    monkeypatch.setattr(graph.ms, "llm", llm)
    nodes = [{"label": "holossoma", "snippet": "acaba no mentalsoma"}, {"label": "psicossoma"}]
    graph._describe("paracérebro", nodes, "m", "low", sense=SENSE)
    system, user = users[0]
    assert "SENTIDO DE «paracérebro»" in user and "O vizinho é OUTRO conceito" in system
    assert nodes[0]["description"] == "" and nodes[1]["description"].startswith("Veículo extrafísico")
    import inspect
    assert "sense_block(term, sense)" in inspect.getsource(graph._assign_themes)
