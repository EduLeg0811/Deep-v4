"""Testes de continuidade entre parágrafos (clusters.py, corpus_context.py, bases.py, citations.py)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app import citations, clusters, config, corpus_context as cc, corpus_gate, main


def test_fontes_atomicas_e_fronteira_de_capitulo_nao_expandem(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    clusters.invalidate_cache()

    lo_items = [{"row": 3, "title": "Abastança", "text": "**Abastança**. Isso exige lucidez."}]
    out_lo = clusters.enrich_items("lo", lo_items, fetcher=lambda *_a: (_ for _ in ()).throw(AssertionError("não deve buscar LO")))
    assert "contextRows" not in out_lo[0]

    # Troca de título de capítulo bloqueia vizinho mesmo com conectivo explícito
    win = {
        147: {"paragraph": 147, "title": "08. FUNDAMENTOS", "text": "**Razão.** Fim do capítulo anterior."},
        148: {"paragraph": 148, "title": "09. PROCEDIMENTOS", "text": "**Definição.** Nesse sentido, começa novo capítulo."},
    }
    proj_items = [{"row": 148, "title": "09. PROCEDIMENTOS", "text": win[148]["text"]}]
    clusters.enrich_items("proj", proj_items, fetcher=lambda _s, _r: win)
    assert "contextRows" not in proj_items[0]


def test_listagem_multiparagrafo_une_apenas_enunciado_e_itens_da_busca(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    monkeypatch.setattr(clusters.ms, "continuity", lambda _s, _r: {"marked": False, "blocks": []})
    monkeypatch.setattr(clusters, "is_current", lambda _store: True)
    clusters.invalidate_cache()

    rows = [
        {"paragraph": 100, "title": "10. SENSAÇÕES", "text": "**Sensações.** Eis 4 sinais na tenepes:"},
        {"paragraph": 101, "title": "10. SENSAÇÕES", "text": "**A. Sexochacra.** Calor intenso."},
        {"paragraph": 102, "title": "10. SENSAÇÕES", "text": "**B. Umbilicochacra.** Pressão leve."},
        {"paragraph": 103, "title": "10. SENSAÇÕES", "text": "**C. Frontochacra.** Clareza e depuração energética."},
        {"paragraph": 104, "title": "10. SENSAÇÕES", "text": "**D. Coronochacra.** Dissolução e depuração mental."},
    ]
    links, summary = clusters.analyze_source("tnp", rows, clusters.update_config({"useAi": False}, tmp_path / "links.json"))
    assert summary["listItems"] == 4
    assert links["103"]["l"] == 100 and links["104"]["l"] == 100

    store = clusters.load_store(tmp_path / "links.json")
    store["links"]["tnp"] = links
    store["meta"]["sources"]["tnp"] = summary
    clusters.save_store(store, tmp_path / "links.json")

    by_p = {r["paragraph"]: r for r in rows}
    # Só o item C veio na busca -> traz APENAS enunciado (100) + C (103), sem A, B nem D
    item_c = {"row": 103, "title": "10. SENSAÇÕES", "text": rows[3]["text"]}
    clusters.enrich_items("tnp", [item_c], fetcher=lambda _s, _r: by_p)
    assert item_c["contextRows"] == [100, 103]
    assert item_c["leadRow"] == 100
    assert "Sexochacra" not in item_c["contextText"]
    assert "Frontochacra" in item_c["contextText"] and "Eis 4 sinais" in item_c["contextText"]
    # Parágrafo principal mantido limpo
    assert item_c["text"] == rows[3]["text"]

    # Quando C e D vêm na busca e entram na canônica, `consolidate_entries` une num único bloco [100, 103, 104]
    item_d = {"row": 104, "title": "10. SENSAÇÕES", "text": rows[4]["text"]}
    clusters.enrich_items("tnp", [item_d], fetcher=lambda _s, _r: by_p)
    merged = clusters.consolidate_entries([
        {"indexId": "tnp", "source": "Manual da Tenepes", "item": item_c},
        {"indexId": "tnp", "source": "Manual da Tenepes", "item": item_d},
    ])
    assert len(merged) == 1
    assert merged[0]["item"]["contextRows"] == [100, 103, 104]
    assert merged[0]["item"]["contextText"].count("Eis 4 sinais") == 1

    # Consolidação dentro de `build_canon` + `public_base` atualiza `fate` sem causar `KeyError(id(e))`
    from app import bases, funnel
    c1 = {"indexId": "tnp", "source": "Manual da Tenepes", "item": {**item_c, "relevance": 0.9, "aspects": {"definicao": 0.9}}}
    c2 = {"indexId": "tnp", "source": "Manual da Tenepes", "item": {**item_d, "relevance": 0.8, "aspects": {"contextos": 0.9}}}
    fate: dict[int, tuple[str, dict | None]] = {}
    chosen, stats = funnel.build_canon([c1, c2], 10, 2, [], "depuração", fate)
    chosen = clusters.consolidate_entries(chosen, fate=fate)
    pub = bases.public_base("depuração", chosen, [f"T{i + 1}" for i in range(len(chosen))], [c1, c2], fate, set(), set(), stats, 10, True, 2)
    assert len(pub["items"]) == 1
    assert [r["status"] for r in pub["rated"]] == ["base", "repetido"]
    assert pub["rated"][1]["twin"] == "T1"


def test_capitulo_inteiro_nao_vira_megabloco_e_pula_divisor_e_biblio(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    monkeypatch.setattr(clusters.ms, "continuity", lambda _s, _r: {"marked": False, "blocks": []})
    monkeypatch.setattr(clusters, "is_current", lambda _store: True)
    clusters.invalidate_cache()

    rows = [
        {"paragraph": 10, "title": "12. SEA", "text": "**Abertura.** Mecanismo inicial da energia."},
        {"paragraph": 11, "title": "12. SEA", "text": "NÃO PODEMOS ESQUECER A IMPORTÂNCIA DA AUTOCONSCIÊNCIA."},  # epígrafe CAIXA ALTA
        {"paragraph": 12, "title": "12. SEA", "text": "**Consequência.** Nesse contexto, o efeito aparece rápido."},
        {"paragraph": 13, "title": "12. SEA", "text": "**Autonomia.** Parágrafo independente sobre o mesmo capítulo."},
        {"paragraph": 14, "title": "12. SEA", "text": "***Bibiiografia:*** Vieira (2003, p. 12)."},
    ]
    links, _ = clusters.analyze_source("hsp", rows, {**clusters.DEFAULT_CONFIG, "useAi": False})
    # p=12 pula a epígrafe 11 e aponta para p=10; p=13 independente não entra em bola de neve; bibliografia ignorada
    assert links["12"]["pr"] == 10
    assert "13" not in links and "14" not in links

    store = clusters.load_store(tmp_path / "links.json")
    store["links"]["hsp"] = links
    store["meta"]["sources"]["hsp"] = {"records": 5, "links": 1, "listItems": 0, "pairsEvaluated": 0}
    clusters.save_store(store, tmp_path / "links.json")

    by_p = {r["paragraph"]: r for r in rows}
    items = [
        {"row": 12, "title": "12. SEA", "text": rows[2]["text"]},
        {"row": 13, "title": "12. SEA", "text": rows[3]["text"]},
    ]
    clusters.enrich_items("hsp", items, fetcher=lambda _s, _r: by_p)
    assert items[0]["contextRows"] == [10, 12]
    assert "contextRows" not in items[1]


def test_clusters_propaga_contexto_para_decisions(monkeypatch):
    from contextvars import ContextVar

    marker = ContextVar("cluster_context", default=None)
    marker.set("pesquisa")
    rows = [
        {"paragraph": 1, "title": "01. CAP", "text": "**Premissa.** Texto A completo."},
        {"paragraph": 2, "title": "01. CAP", "text": "**Desdobramento.** Texto B continua o raciocínio."},
    ]
    values = []

    def decide(inp, questions, **kwargs):
        values.append(marker.get())
        return [{"name": q["name"], "probability": 0.8} for q in questions]

    monkeypatch.setattr(clusters.ms, "decide", decide)
    clusters.analyze_source("hsp", rows, {**clusters.DEFAULT_CONFIG, "useAi": True, "aiMode": "all"})
    assert values == ["pesquisa"]


def test_decisions_api_build_citacao_e_rotas_api(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    clusters.invalidate_cache()

    rows = [
        {"paragraph": 1, "title": "01. CAP", "text": "**Premissa.** Texto A completo."},
        {"paragraph": 2, "title": "01. CAP", "text": "**Desdobramento.** Texto B continua o raciocínio sem conectivo óbvio."},
    ]
    asked = []

    def fake_decide(_inp, qs):
        asked.extend(qs)
        return [
            {"name": q["name"], "probability": 0.85 if q["name"].startswith("p") else 0.10}
            for q in qs
        ]

    links, summary = clusters.analyze_source("hsp", rows, {**clusters.DEFAULT_CONFIG, "useAi": True, "aiMode": "all"}, decide_fn=fake_decide)
    assert len(asked) == 2 and links["2"]["pr"] == 1 and summary["pairsEvaluated"] == 1

    # Caminho real sem decide_fn: valida chamada a clusters.ms.decide sem erro de atributo (ex.: timeout válido)
    monkeypatch.setattr(clusters.ms, "decide", lambda inp, qs, timeout=30: fake_decide(inp, qs))
    links2, _ = clusters.analyze_source("hsp", rows, {**clusters.DEFAULT_CONFIG, "useAi": True, "aiMode": "all"})
    assert links2["2"]["pr"] == 1

    # CitationBank grava `contextRows` e formata cabeçalho com §§
    bank = citations.CitationBank()
    cid = bank.add("HSP", {"row": 2, "title": "01. CAP", "text": "Texto B.", "contextText": "Texto A.\n\nTexto B.", "contextRows": [1, 2]}, "hsp")
    assert cid == "T1"
    exported = bank.get("T1")
    assert exported is not None and exported["contextRows"] == [1, 2]
    assert "§§ 1–2" in citations.head(exported)

    # `corpus_context` inclui parágrafo `extra` distante (ex.: leadRow=1 quando citado é 8)
    cc._first.clear()
    paras = [{"id": 100 + i, "sourceId": "tnp", "paragraph": i, "title": "10. SENSAÇÕES", "text": f"p{i}"} for i in range(1, 15)]
    monkeypatch.setattr(corpus_gate.ms, "paragraphs", lambda sid, after, limit: [p for p in paras if p["id"] > after][:limit])
    ctx = cc.context("tnp", 8, 1, extra=[1], revision=corpus_gate.ms.corpus_fingerprint())
    assert ctx["available"] and [p["paragraph"] for p in ctx["paragraphs"]] == [1, 7, 8, 9]

    # Rotas da nova aba Corpus (/api/clusters/*)
    client = TestClient(main.app)
    r1 = client.get("/api/clusters/status")
    assert r1.status_code == 200 and r1.json()["config"]["enabled"] is True
    r2 = client.put("/api/clusters/config", json={"maxMergedChars": 2000, "aiMode": "hybrid"})
    assert r2.status_code == 200 and r2.json()["config"]["maxMergedChars"] == 2000 and r2.json()["config"]["aiMode"] == "hybrid"





def test_marcacoes_do_corpus_dao_o_contexto_em_qualquer_obra(tmp_path, monkeypatch):
    """Com marcações, o contexto vem delas (também fora das obras sequenciais e entre títulos), sem mapa nem heurística."""
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    clusters.invalidate_cache()
    by_p = {p: {"paragraph": p, "title": f"T{p}", "text": f"Parágrafo {p}. " + "x" * 300} for p in range(1, 9)}
    blocks = [{"row": 4, "rows": [1, 2, 3, 4, 5], "leadRow": None}, {"row": 8, "rows": [6, 8], "leadRow": 6}]
    monkeypatch.setattr(clusters.ms, "continuity", lambda _s, _r: {"marked": True, "blocks": blocks})

    def itens():
        return [{"row": r, "title": f"T{r}", "text": by_p[r]["text"]} for r in (4, 7, 8)]

    bloco, solto, item = clusters.enrich_items("blog-tertulias", itens(), fetcher=lambda _s, _r: by_p)
    assert bloco["contextRows"] == [1, 2, 3, 4, 5] and "leadRow" not in bloco
    assert bloco["text"] == by_p[4]["text"] and bloco["contextText"].count("Parágrafo") == 5
    assert "contextRows" not in solto
    assert item["contextRows"] == [6, 8] and item["leadRow"] == 6

    # acima do limite de tamanho, ficam os mais próximos, sem buraco no meio do bloco
    by_p[3]["text"] = "y" * 900
    curto = clusters.enrich_items("blog-tertulias", itens(), st={"clusters": {"maxMergedChars": 1000}},
                                  fetcher=lambda _s, _r: by_p)[0]
    assert curto["contextRows"] == [4, 5]


def test_sem_resposta_das_marcacoes_segue_o_mapa(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    clusters.invalidate_cache()

    def fora(_s, _r):
        raise clusters.ms.MainServerError("HTTP 404")

    monkeypatch.setattr(clusters.ms, "continuity", fora)
    by_p = {1: {"paragraph": 1, "title": "C", "text": "**Sinais.** Eis 2 sinais na tenepes:"},
            2: {"paragraph": 2, "title": "C", "text": "**A. Primeiro.** Calor intenso."}}
    item = {"row": 2, "title": "C", "text": by_p[2]["text"]}
    clusters.enrich_items("tnp", [item], st={"clusters": {"heuristicFallback": True}}, fetcher=lambda _s, _r: by_p)
    assert item["contextRows"] == [1, 2]


def _bloco(by_p, *rows):
    """Resultado semântico que reúne vários parágrafos, como o índice o devolve."""
    return {"row": rows[0], "title": "C", "text": "\n\n".join(by_p[r]["text"] for r in rows),
            "unitSpans": [{"row": r, "start": 0, "end": len(by_p[r]["text"])} for r in rows]}


def test_bloco_semantico_nao_repete_paragrafo_nem_traz_irmao(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    clusters.invalidate_cache()
    by_p = {p: {"paragraph": p, "title": "C", "text": f"Parágrafo {p}."} for p in range(1, 10)}
    blocks = [{"row": 1, "rows": [1, 2, 3, 4], "leadRow": None}, {"row": 3, "rows": [1, 3, 4], "leadRow": None}]
    monkeypatch.setattr(clusters.ms, "continuity", lambda _s, _r: {"marked": True, "blocks": blocks})
    inteiro, meio, solto = clusters.enrich_items(
        "blog-tertulias", [_bloco(by_p, 1, 3), _bloco(by_p, 3, 4), _bloco(by_p, 8, 9)], fetcher=lambda _s, _r: by_p)
    assert inteiro["contextRows"] == [1, 3] and inteiro["contextText"] == "Parágrafo 1.\n\nParágrafo 3."
    # o bloco que parte do meio da sequência recebe só o começo que falta
    assert meio["contextRows"] == [1, 3, 4] and meio["contextText"] == "Parágrafo 1.\n\nParágrafo 3.\n\nParágrafo 4."
    assert solto["contextRows"] == [8, 9] and solto["contextText"] == solto["text"]


def test_consolidar_bloco_que_nao_se_separa_por_paragrafo_nao_repete(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    clusters.invalidate_cache()

    def entrada(rows, text):
        return {"indexId": "blog-tertulias", "item": {"row": rows[0], "title": "C", "text": text,
                                                      "contextRows": rows, "contextText": text}}
    bloco = "Parágrafo 1,\n\ncom linha vazia.\n\nParágrafo 2."
    contido = clusters.consolidate_entries([entrada([2], "Parágrafo 2."), entrada([1, 2], bloco)])
    assert len(contido) == 1 and contido[0]["item"]["contextText"] == bloco
    assert len(clusters.consolidate_entries([entrada([1, 2], bloco), entrada([2, 3], "Parágrafo 2.\n\nParágrafo 3.")])) == 2


def test_bot_leva_os_paragrafos_do_bloco_semantico():
    from app.bot.mini_funnel import _normalize_row
    raw = {"indexId": "dac", "row": 5, "text": "A\n\nB",
           "citations": [{"row": 5, "start": 0, "end": 1}, {"row": 6, "start": 0, "end": 1}]}
    assert [s["row"] for s in _normalize_row(raw, via="semantica")["unitSpans"]] == [5, 6]


def test_bot_usa_as_marcacoes_em_obra_fora_da_lista_sequencial(tmp_path, monkeypatch):
    from app.bot.mini_funnel import _expand_continuity
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    clusters.invalidate_cache()
    assert "ecwv" not in clusters.SOURCE_SET
    by_p = {p: {"paragraph": p, "title": "C", "text": f"Parágrafo {p}."} for p in (1, 2)}
    marcas = {"ecwv": {"marked": True, "blocks": [{"row": 2, "rows": [1, 2], "leadRow": 1}]}}
    monkeypatch.setattr(clusters.ms, "continuity", lambda s, _r: marcas.get(s, {"marked": False, "blocks": []}))
    monkeypatch.setattr(clusters.cc, "fetch_paragraphs", lambda _s, _r: by_p)
    marcada, sem_marcas = ({"indexId": s, "row": 2, "title": "C", "text": "Parágrafo 2."} for s in ("ecwv", "quest"))
    result, expandidos = _expand_continuity([marcada, sem_marcas])
    assert expandidos == 1 and result[0]["contextText"] == "Parágrafo 1.\n\nParágrafo 2."
    assert "contextText" not in result[1]


def test_lexical_item_extrai_continuidade_dependencia_enunciado_e_pergunta():
    from app.steps import lexical_item

    item = lexical_item({
        "row": 140, "title": "Cap. 2", "score": 3.5, "text": "3. Item da lista.",
        "metadata": {
            "id": "hsp:p:1", "continuity": "from_previous", "dependency": "depends",
            "paragraph_role": "list_item", "list_intro_text": "Eis os 10 princípios:",
            "question": "Qual o princípio central?",
        },
    }, 1, [])
    assert item["continuity"] == "from_previous"
    assert item["dependency"] == "depends"
    assert item["paragraphRole"] == "list_item"
    assert item["leadText"] == "Eis os 10 princípios:"
    assert item["question"] == "Qual o princípio central?"

    # Não duplica `question` quando o texto já começa com a própria pergunta (ex.: obra `quest`)
    qa = lexical_item({
        "row": 52, "title": "Q", "score": 2.0, "text": "O que é proéxis?\nÉ a programação existencial.",
        "metadata": {"question": "O que é proéxis?", "paragraph_role": "list_intro", "list_intro_text": "Ignorar"},
    }, 1, [])
    assert "question" not in qa
    assert "leadText" not in qa


def test_enrich_items_seletivo_em_develops_longo_e_preserva_lead_text(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLUSTERS_PATH", tmp_path / "links.json")
    clusters.invalidate_cache()
    anchor_long = "A" * 260
    by_p = {p: {"paragraph": p, "title": "C", "text": f"Parágrafo {p}."} for p in (1, 2, 3, 4, 5)}
    marcas = {"tnp": {"marked": True, "blocks": [
        {"row": 3, "rows": [1, 2, 3, 4, 5], "leadRow": None},
        {"row": 5, "rows": [1, 5], "leadRow": 1},
    ]}}
    monkeypatch.setattr(clusters.ms, "continuity", lambda _s, _r: marcas["tnp"])
    monkeypatch.setattr(clusters.cc, "fetch_paragraphs", lambda _s, _r: by_p)

    it_dev = {"row": 3, "title": "C", "text": anchor_long, "dependency": "develops"}
    it_list = {"row": 5, "title": "C", "text": "Item 5.", "leadText": "Enunciado já vindo do metadata."}
    clusters.enrich_items("tnp", [it_dev, it_list])
    # Em `develops` com âncora longo, limita a 1 anterior + 1 seguinte (não puxa a cadeia inteira 1..5)
    assert it_dev["contextRows"] == [2, 3, 4]
    # Preserva `leadText` já preenchido a partir de `metadata.list_intro_text`
    assert it_list["leadText"] == "Enunciado já vindo do metadata."
