"""1.5.005 (memorial seção 7.31): os trechos pelos sinônimos e o artigo do termo no dossiê, sem rede."""
import inspect
import json

from app import prompts, run_concept, run_multi, sentido, steps


def test_nota_dos_trechos_pelos_sinonimos():
    entries = [{"item": {"layer": None, "form": "decantação"}}, {"item": {"layer": "sinonimos", "form": "extração"}},
               {"item": {"layer": "sinonimos", "form": "depuração"}}, {"item": {"layer": "vizinhanca", "form": "depuração"}},
               {"item": {"layer": "sinonimos", "form": "depuração", "via": "semantic"}},
               {"item": {"layer": "familia", "form": "decantar"}}]
    note = sentido.synonym_note("decantação", entries, ["T1", "T2", "T3", "T10", "T11", "T5"])
    assert note.startswith("\n\nTRECHOS PELOS SINÔNIMOS NA BASE: «depuração» (T3, T10); «extração» (T2).")
    assert "não são contextos de uso" in note and "T11" not in note
    assert sentido.synonym_note("decantação", entries[:1], ["T1"]) == ""
    assert 'sentido.synonym_note(term' in inspect.getsource(run_concept)
    assert 'sentido.synonym_note(part' in inspect.getsource(run_multi)
    assert "o trecho trazido por um sinônimo" in prompts.DOSSIE_TASK


def test_artigo_pelo_corpus_e_pela_terminacao():
    assert prompts.article_from("decantação", []) == "A"
    assert prompts.article_from("paracérebro", []) == "O"
    assert prompts.article_from("proéxis", ["a proéxis", "da proéxis", "o tema"]) == "A"  # a terminação diria «O»
    assert prompts.article_from("tenepes", ["na tenepes", "pela tenepes"]) == "A"
    prompts.remember_article("decantação", ["a decantação das parapatologias", "da decantação de saberes"])
    assert "começa assim: A *decantação* é" in prompts.dossie_user("decantação")
    assert "começa assim: A *decantação* é" in prompts.dossie_part_user("decantação", 0)


def test_correcao_final_do_artigo():
    prompts.remember_article("decantação", ["a decantação", "da decantação"])
    assert prompts.fix_article("O *decantação* é o ato", "decantação") == "A *decantação* é o ato"
    assert prompts.fix_article("Os *decantação* são", "decantação") == "As *decantação* são"
    assert prompts.fix_article("O *paracérebro* é", "paracérebro") == "O *paracérebro* é"
    raw = json.dumps({"definicao": "O *decantação* é o ato de depurar [T1]", "caracteristicas": [], "contextos": [],
                      "relacoes": []})
    assert steps._dossie_text(raw, 12, "decantação").startswith("### Definição nuclear\n**Definição.** A *decantação* é")


def test_trecho_com_o_termo_vai_ao_nucleo_e_o_titulo_sobe_ao_corte():
    """1.5.006 (memorial seção 7.33): «depuração» vinda pela busca dos sinônimos é do núcleo; o título pesa."""
    from app import bases, rerank
    from app.run_common import own_term, titled_by

    items = [{"text": "O duplismo é a depuração das relações do passadão.", "layer": "sinonimos", "via": "sinonimo",
              "form": "purificação"},
             {"text": "A purificação do holopensene.", "layer": "sinonimos", "via": "sinonimo", "form": "purificação"},
             {"text": "A autodepuração íntima.", "layer": "familia", "via": "thesaurus", "form": "autodepuração"},
             {"text": "A depuração semântica.", "via": "semantic", "form": "depuração"}]
    own_term(items, "depuração")
    assert items[0] == {"text": items[0]["text"], "form": "depuração"}
    assert items[1]["layer"] == "sinonimos" and items[2]["layer"] == "familia" and items[3]["via"] == "semantic"
    assert titled_by({"text": "**Depuração**. A segunda dessoma constitui a depuração…"}, "depuração")
    assert titled_by({"title": "Depuração", "text": "…"}, "depuração")
    assert not titled_by({"text": "Holopensene. A depuração do holopensene…"}, "depuração")
    entries = [{"item": {"text": "Depuração. A segunda dessoma…", "relevance": 0.28}},
               {"item": {"text": "Holopensene. A depuração…", "relevance": 0.29}}]
    bases.title_floor(entries, "depuração", 3)
    assert entries[0]["item"]["relevance"] == 0.3 and entries[0]["item"]["relevanceRaw"] == 0.28
    assert entries[1]["item"]["relevance"] == 0.29 and "relevanceRaw" not in entries[1]["item"]
    assert "aplica o conceito a um caso" in rerank.CONTRIB_LEVELS[2]["description"]


def test_titulo_flexionado_e_lista_de_sinonimia_sobem_ao_corte():
    """1.5.007 (memorial seção 7.35): «Depurações.» e «Sinonímia: … Depuração holossomática…»."""
    from app import bases
    from app.run_common import listed_in_synonymy, titled_by

    assert titled_by({"text": "Depurações. Mesmo após a maior depuração…"}, "depuração")
    assert not titled_by({"text": "Autodepuração. A teática…"}, "depuração")
    syn = {"text": "Sinonímia: 1. Medidas de para-higiene. 3. Depuração holossomática; varredura energética."}
    assert listed_in_synonymy(syn, "depuração")
    assert listed_in_synonymy({"text": "**Antonímia:** 1. Depurações forçadas."}, "depuração")
    assert not listed_in_synonymy({"text": "Sinonímia: 1. Autodepuração. 2. Purificação."}, "depuração")
    assert not listed_in_synonymy({"text": "Assistência. Eis 100 condições: depuração…"}, "depuração")
    entries = [{"item": dict(syn, relevance=0.25)}, {"item": {"text": "Depurações. Mesmo…", "relevance": 0.29}}]
    bases.title_floor(entries, "depuração", 3)
    assert [e["item"]["relevance"] for e in entries] == [0.3, 0.3]


def test_pergunta_do_sinonimo_diz_a_palavra(monkeypatch):
    """1.5.008 (memorial seção 7.36): o trecho de «depuração» em «decantação» é perguntado pela palavra dele."""
    import inspect

    from app import funnel, run_lexical, run_multi
    from app.steps import explain_questions

    items = [{"form": "depuração", "layer": "sinonimos", "via": "sinonimo"}, {"form": "decantação"},
             {"form": "autodecantação", "layer": "familia"}]
    qs = explain_questions("decantação", items)
    assert qs[0].startswith("O trecho usa «depuração», que nesta pesquisa vale como outro nome de «decantação»")
    assert "outro sentido" in qs[0] and qs[1] == qs[2] and "conceito «decantação»" in qs[1]
    sent = {}
    monkeypatch.setattr(funnel.ms, "decide", lambda base, q, **k: sent.setdefault("q", q) and [])
    funnel.rate_and_tag("base", qs[:2], ["A depuração da Lógica.", "A decantação."], aspects=False)
    assert "«depuração»" in sent["q"][0]["instructions"] and "«depuração»" not in sent["q"][1]["instructions"]
    assert "explain_questions(self.term, items)" in inspect.getsource(run_lexical)
    assert "explain_questions(part" in inspect.getsource(run_multi)


def test_polaridade_e_fallback_ontologico():
    # Polaridade axiológica
    assert sentido.infer_polaridade("Autevolução", "Prática homeostática sadia e traforal.") == "homeostatico"
    assert sentido.infer_polaridade("Assedialidade", "Condição patológica nosográfica e trafaral.") == "nosografico"
    assert sentido.infer_polaridade("Holossoma", "Conjunto de veículos de manifestação da consciência.") == ""
    assert "HOMEOSTÁTICA" in sentido.polaridade_note("Autevolução", "homeostatico")
    assert "NOSOGRÁFICA" in sentido.polaridade_note("Assedialidade", "nosografico")

    # Fallback na bridge
    from app import bridge
    data = {"natureza": "neologismo", "ontologia": "processo", "expansao": "", "ponte": "reciclagem", "sentido": "mudar traço"}
    parsed = bridge.parse(data)
    assert parsed["ontologia"] == "processo"


def test_corte_janela_taxologia_e_cabecalho_estruturado():
    from app import bases, blocks, funnel, rerank
    from app.run_common import structured_about

    # Janela ampliada e recorte ancorado no termo quando aparece no fim do parágrafo
    assert rerank.PASSAGE_CHARS == 1500
    long_text = "Cabeçalho do parágrafo. " + ("Contexto introdutório irrelevante. " * 55) + "Na taxologia da depuração energética, distinguem-se 3 tipos essenciais."
    assert len(long_text) > rerank.PASSAGE_CHARS
    ex = rerank._excerpt(long_text, "depuração")
    assert "Cabeçalho do parágrafo." in ex
    assert "[…]" in ex
    assert "depuração energética" in ex

    # Aspecto taxologia e critérios nos níveis de contribuição
    assert "taxologia" in funnel.ASPECTS
    assert "taxologia" in blocks.BLOCKS["desambiguacao"]["aspects"]
    assert "taxologia" in blocks.BLOCKS["analogias_campos"]["aspects"]
    assert any("escala" in lv["description"] and "tipo" in lv["description"] for lv in rerank.CONTRIB_LEVELS)

    # Cabeçalhos estruturados sobre o termo sobem ao corte; parágrafos alheios não sobem
    assert structured_about({"text": "Taxologia da depuração: 1. Física; 2. Energética."}, "depuração")
    assert structured_about({"text": "Escala evolutiva de lucidez. Varia em 5 níveis crescentes."}, "lucidez")
    assert not structured_about({"text": "Holopensene. A depuração ajuda muito."}, "depuração")
    assert not structured_about({"text": "Assistência. Eis 100 condições: depuração…"}, "depuração")
    entries = [
        {"item": {"text": "Taxologia da depuração: 1. Físico; 2. Extrafísico.", "relevance": 0.12}},
        {"item": {"text": "Holopensene. A depuração ajuda muito.", "relevance": 0.12}},
    ]
    bases.title_floor(entries, "depuração", 2)
    assert entries[0]["item"]["relevance"] == 0.2
    assert entries[1]["item"]["relevance"] == 0.12
