"""Consulta com vários conceitos («Paradireito e Cosmoética») e a trava contra dossiê sem evidência."""
from app import pipeline, speller


def test_split_concepts_by_connector():
    assert speller.split_concepts("Paradireito e Cosmoética") == ["Paradireito", "Cosmoética"]
    assert speller.split_concepts("ev, tenepes") == ["ev", "tenepes"]
    assert speller.split_concepts("Proéxis x Moréxis") == ["Proéxis", "Moréxis"]
    assert speller.split_concepts("Proéxis") == ["Proéxis"]
    assert speller.split_concepts("a & b") == ["a & b"]  # expressão booleana não se separa
    assert speller.split_concepts("holossoma e holossoma") == ["holossoma e holossoma"]  # partes iguais
    assert speller.split_concepts("a e b e c e d e f") == ["a e b e c e d e f"]  # conceitos demais


def test_multi_only_when_each_part_is_known_and_whole_is_not(monkeypatch):
    known = {"Paradireito", "Cosmoética", "Homo sapiens", "Serenão"}
    monkeypatch.setattr(speller, "_is_concept", lambda t, version="active": t in known or t == "Serenão e Homo sapiens")
    assert speller.multi_concepts("Paradireito e Cosmoética") == ["Paradireito", "Cosmoética"]
    assert speller.multi_concepts("Serenão e blablabla") is None  # uma parte desconhecida
    assert speller.multi_concepts("Serenão e Homo sapiens") is None  # a frase inteira é, ela mesma, um termo
    assert speller.multi_concepts("Cosmoética") is None


def test_multi_query_modes():
    st = {}
    assert pipeline._multi_query(["Paradireito", "Cosmoética"], st, "each")[0] == "Paradireito | Cosmoética"
    assert pipeline._multi_query(["Paradireito", "Cosmoética"], st, "relation")[0] == "Paradireito & Cosmoética"
    assert pipeline._multi_query(["projeção consciente", "ev"], st, "each")[0] == '"projeção consciente" | ev'






def test_comparison_tables_normalised(monkeypatch):
    import json
    raw = json.dumps({"tabelas": [
        {"titulo": "Natureza", "linhas": [
            {"criterio": "Campo", "celulas": ["Direito", "Ética", "sobra"]},
            {"criterio": "Curta", "celulas": ["só um"]},
            {"criterio": "Vazia", "celulas": ["—", "—"]},
        ]},
        {"titulo": "Sem linhas", "linhas": []},
    ]})
    monkeypatch.setattr(pipeline.ms, "llm", lambda *a, **k: raw)
    r = {"parts": [{"term": "A", "dossie": "texto A"}, {"term": "B", "dossie": "texto B"}], "relation": {"dossie": "rel"}}
    out = pipeline._comparison_tables(["A", "B"], r, "trechos", {"model": "m"}, [])
    assert [t["titulo"] for t in out["tabelas"]] == ["Natureza"]
    assert out["tabelas"][0]["linhas"] == [
        {"criterio": "Campo", "celulas": ["Direito", "Ética"]},
        {"criterio": "Curta", "celulas": ["só um", "—"]},
    ]


def test_tabelas_com_blocos_lado_a_lado_pelo_codigo_e_comparacao_pela_ia(monkeypatch):
    import json
    seen = {}

    def llm(system, user, **k):
        seen["system"], seen["user"] = system, user
        return json.dumps({"tabelas": [{"titulo": "Semelhanças e diferenças",
                                        "linhas": [{"criterio": "Base", "celulas": ["íntima", "existencial"]}]}]})

    monkeypatch.setattr(pipeline.ms, "llm", llm)
    nuc = {"A": {"definologia": {"sintese": "A é renovação íntima [T1].", "itens": []},
                 "caracterologia": {"itens": [{"titulo": "Íntima", "texto": "x [T2]", "citacoes": ["T2"]}]}},
           "B": {"definologia": {"itens": [{"titulo": "Def", "texto": "B é a reciclagem existencial [T3].",
                                            "citacoes": ["T3"]}]}}}
    r = {"parts": [{"term": "A", "dossie": "velho A"}, {"term": "B"}], "relation": {"dossie": "rel"}}
    out = pipeline._comparison_tables(["A", "B"], r, "trechos", {"model": "m"}, [], nucleos=nuc)
    lado, comp = out["tabelas"]
    assert lado == {"titulo": "Os conceitos lado a lado", "origem": "blocos", "linhas": [
        {"criterio": "Definição", "celulas": ["A é renovação íntima [T1].", "B é a reciclagem existencial [T3]."]},
        {"criterio": "Características", "celulas": ["Íntima [T2]", "—"]}]}
    assert comp["titulo"] == "Semelhanças e diferenças"
    assert "já foi montada a partir dos blocos" in seen["system"]
    assert "Síntese: A é renovação íntima [T1]." in seen["user"] and "velho A" not in seen["user"]


def test_comparison_tables_in_word(tmp_path):
    from app import report_docx
    snap = {"term": "A e B", "settings": {}, "result": {
        "multi": {"mode": "relation", "parts": ["A", "B"]}, "modules": {}, "lexical": {"sources": [], "totalFound": 0},
        "relation": {"dossie": "texto", "tabelas": [{"titulo": "Natureza", "linhas": [{"criterio": "Campo", "celulas": ["x", "y"]}]}]}}}
    out = report_docx.build_report(snap, tmp_path / "r.docx")
    import docx
    d = docx.Document(str(out))
    # a 1ª tabela é o quadro de dados gerais da abertura; depois vem a comparativa
    comp = [t for t in d.tables if len(t.columns) == 3]
    assert len(comp) == 1 and comp[0].rows[1].cells[2].text == "y"


def test_caderno_plan_order_and_selection(tmp_path):
    """Só as seções escolhidas entram, na ordem pedida; a abertura vem sempre."""
    from app import report_docx
    import docx
    snap = {"term": "Proéxis", "settings": {}, "createdAt": "2026-10-23T10:00:00", "result": {
        "dossie": "### Definição nuclear\nTexto A.\n### Características\nTexto B.",
        "modules": {"etimologia": {"content": "Do latim."}},
        "lexical": {"sources": [], "totalFound": 0},
        "pensatas": [{"text": "Uma pensata.", "page": "1", "number": "2", "title": ""}]}}
    ids = [c["id"] for c in report_docx.catalog(snap)]
    assert {"dossie:1", "mod:etimologia", "pensatas", "definologia"} <= set(ids)
    assert "dossie:0" in ids  # 1.4.224: a Definição nuclear abre o bloco Dossiê (antes, ia dentro da Definologia)
    out = report_docx.build_report(snap, tmp_path / "r.docx", ["pensatas", "dossie:1", "naoexiste"])
    text = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    assert "Proéxis" in text and "Termo de entrada: Proéxis" in text  # a abertura é lista, não tabela
    assert text.index("Pensatas Selecionadas") < text.index("Características")
    assert "Definição nuclear" not in text and "Do latim." not in text


def test_caderno_blocks_headings_and_counts(tmp_path, monkeypatch):
    """Cada aba (e cada obra da léxica) é um bloco: Heading 1, seção nova; seções em Heading 2; quantidades do caderno."""
    from app import report_docx
    import docx
    from docx.oxml.ns import qn

    def item(row, title):
        return {"row": row, "rank": row, "title": title, "text": f"Texto {row}.", "meta": [], "trimmed": False}

    src = {"indexId": "dac", "code": "DAC", "label": "Dicionário de Argumentos", "total": 40, "shown": 2,
           "items": [item(1, "Um"), item(2, "Dois")], "more": [item(3, "Três")]}
    snap = {"term": "Proéxis", "settings": {}, "createdAt": "2026-10-23T10:00:00", "result": {
        "dossie": "### Definição nuclear\nTexto A.", "modules": {"etimologia": {"content": "Do latim."}},
        "lexical": {"sources": [src], "totalFound": 40, "query": "proéxis"},
        "verbetes": [{"title": f"V{i}"} for i in range(3)], "verbetesMore": [{"title": "V3"}]},
        "caderno": {"counts": {"lex:dac": "all", "verbetes": 1}}}
    cat = {c["id"]: c for c in report_docx.catalog(snap)}
    assert cat["lex:dac"]["count"] == {"default": 2, "available": 3, "total": 3}  # sem busca extra (1.4.197)
    assert cat["lex:dac"]["tabLabel"] == "Busca léxica" and cat["verbetes"]["count"]["total"] == 4
    d = docx.Document(str(report_docx.build_report(snap, tmp_path / "r.docx")))
    heads = [(p.style.name, p.text) for p in d.paragraphs if p.style.name in ("Title", "Heading 1", "Heading 2")]
    assert heads[0] == ("Title", "Proéxis")
    h1 = [t for s, t in heads if s == "Heading 1"]
    assert h1 == ["Visão Geral", "Dossiê", "Compreensão", "Terminologia", "Dicionário de Argumentos",
                  "Verbetes Sugeridos"]
    assert ("Heading 2", "Etimologia:") in heads and ("Heading 2", "Três") in heads
    assert ("Heading 2", "Nove") not in heads  # nada buscado no corpus na hora
    text = [p.text for p in d.paragraphs]
    assert "V0" in "".join(text) and "V1" not in "".join(text)  # verbetes: só 1
    # cada bloco fecha uma seção do Word (página nova), e todas trazem o cabeçalho do template
    assert len(d.sections) == 7 and all(s._sectPr.find(qn("w:headerReference")) is not None for s in d.sections[1:])


def test_caderno_follows_app_tabs_order():
    """O caderno segue as abas do app: a Definologia (com a Definição nuclear) abre a Compreensão, os módulos vêm
    intercalados (Atributos antes de Parafatos; Desambiguação › Distinções; a Sinonimologia e a Antonimologia, na
    Neologia), as relações vão para a Interrelações, a Terminologia é só linguística e a Canônica vem logo antes
    do Relatório."""
    from app import report_docx

    dossie = "\n".join(f"### {t}\nTexto." for t in (
        "Definição nuclear", "Características", "Contextos de uso no corpus", "Relações conceituais",
        "Distinções importantes"))
    mods = {k: {"content": "x"} for k in ("desambiguacao", "analogias_antagonicos", "analogias_atributos",
                                           "analogias_parafatos", "analogias_campos", "especialidades", "etimologia",
                                           "sinonimologia", "sinonimia")}
    snap = {"term": "Cosmoética", "settings": {}, "result": {
        "dossie": dossie, "modules": mods, "definologia": {"text": "Def."}, "llm": {"calls": 1},
        "canon": {"items": [{"id": "T1", "text": "Trecho."}]}}}
    cat = report_docx.catalog(snap)
    # 1.4.224: o Dossiê é um bloco próprio, logo após a Visão geral, com todas as seções; a Compreensão fica com a
    # Definologia e os cards especializados
    assert [c["id"] for c in cat if c["tab"] == "dossie"] == [f"dossie:{i}" for i in range(5)]
    assert [c["id"] for c in cat if c["tab"] == "compreensao"] == [
        "definologia", "mod:analogias_atributos", "mod:analogias_parafatos", "mod:desambiguacao"]
    tabs = [c["tab"] for c in cat]
    assert tabs.index("dossie") > tabs.index("geral") and tabs.index("dossie") < tabs.index("compreensao")
    assert "dossie" not in [c["id"].split(":")[0] for c in cat if c["tab"] == "interrelacoes"]
    # a Sinonimologia e a Antonimologia foram para a Neologia (1.4.135), logo depois da Terminologia
    assert [c["id"] for c in cat if c["tab"] == "neo"] == ["mod:sinonimologia", "mod:analogias_antagonicos"]
    tabs0 = [c["tab"] for c in cat]
    assert tabs0.index("neo") > max(i for i, t in enumerate(tabs0) if t == "terminologia")
    # a Interrelações, como no app: os campos e as especialidades (as Relações conceituais estão no Dossiê)
    assert [c["id"] for c in cat if c["tab"] == "interrelacoes"] == ["mod:analogias_campos", "mod:especialidades"]
    assert [c["tab"] for c in cat].index("interrelacoes") > max(i for i, c in enumerate(cat) if c["tab"] == "compreensao")
    assert [c["id"] for c in cat if c["tab"] == "geral"] == ["sumario"]
    assert [c["id"] for c in cat if c["tab"] == "terminologia"] == ["mod:etimologia", "mod:sinonimia"]
    tabs = [c["tab"] for c in cat]
    assert tabs[-2:] == ["base", "relatorio"]


def test_caderno_thesaurus_two_concepts_and_glossary_entry_title(tmp_path):
    """Dois conceitos no Thesaurus não quebram o .docx; o título é o termo pesquisado, não outra entrada do glossário."""
    from app import report_docx
    import docx

    def concept(term):
        return {"term": term, "known": True, "layers": [],
                "relations": {"related": [{"term": f"{term} X", "together": 3}, {"term": f"{term} Y", "together": 1}]}}

    snap = {"term": "liderança interassistencial", "settings": {}, "createdAt": "2026-10-23T10:00:00", "result": {
        "glossary": {"found": True, "matchedTerm": "Assunção da Liderança Interassistencial", "context": "Sentido."},
        "thesaurus": {"expand": {"concepts": [concept("Liderança"), concept("Interassistência")]}}},
        "caderno": {"counts": {"thesaurus": 1}}}
    d = docx.Document(str(report_docx.build_report(snap, tmp_path / "r.docx")))
    text = "\n".join(p.text for p in d.paragraphs)
    assert d.paragraphs[0].text == "Liderança interassistencial" or "Liderança interassistencial" in text.split("\n")[:5]
    assert "Assunção da Liderança Interassistencial" not in text
    assert "Liderança X" in text and "Liderança Y" not in text and "Interassistência X" in text


def test_panorama_docx_lists_zero_sources(tmp_path):
    """Obras selecionadas sem ocorrência entram na Estatística das Fontes com 0."""
    from app import report_docx
    import docx

    src = {"indexId": "dac", "code": "DAC", "label": "Dicionário", "total": 2, "shown": 1, "items": [], "more": []}
    snap = {"term": "Autolucidez", "settings": {}, "createdAt": "2026-10-23T10:00:00", "result": {
        "lexical": {"sources": [src], "totalFound": 2, "zeroSources": [{"indexId": "lo", "label": "Léxico"}]}},
        "caderno": {"sections": ["panorama"]}}
    text = "\n".join(p.text for p in docx.Document(str(report_docx.build_report(snap, tmp_path / "r.docx"))).paragraphs)
    assert "Léxico: 0" in text and "(de 2 selecionadas)" in text


def test_docx_appendix_lists_canonical_base(tmp_path):
    """Apêndice Canônica: todos os trechos lidos pelos cards, com nota e os citados marcados."""
    from app import report_docx
    import docx

    items = [{"id": "T1", "source": "Enciclopédia", "title": "Proéxis", "text": "Definição do verbete.", "via": "verbete",
              "pinned": True},
             {"id": "T2", "source": "Léxico", "title": "", "text": "Trecho explicativo.", "level": 4, "aspect": "definicao"}]
    snap = {"term": "Proéxis", "settings": {}, "createdAt": "2026-10-24T10:00:00", "result": {
        "canon": {"items": items, "stats": {"candidates": 50, "belowMin": 20, "duplicates": 3}, "minLevel": 3},
        "citations": [{"id": "T2", "source": "Léxico", "text": "Trecho explicativo."}]}}
    assert any(c["id"] == "base" for c in report_docx.catalog(snap))
    snap["caderno"] = {"sections": ["base"]}
    text = "\n".join(p.text for p in docx.Document(str(report_docx.build_report(snap, tmp_path / "r.docx"))).paragraphs)
    assert "Canônica" in text and "entre 50 parágrafos" in text
    assert "2*. Trecho explicativo." in text and "1. Definição do verbete." in text and "1*." not in text
    assert "nota 4/5" in text and "verbete (fixo)" in text


def test_tipo_da_relacao_em_negrito_nas_pesquisas_antigas():
    """1.4.60: nas Relações conceituais gravadas antes, o tipo da relação («veículo/instrumento — …») sai em negrito."""
    from app.report_docx import bold_relation_types

    dossie = ("### Características\n- **Realismo:** ajuda — muito\n\n### Relações conceituais\n"
              "- **Autavaliação:** veículo/instrumento — a autocrítica sustenta a análise. [T10]\n"
              "- **Heterocrítica:** **pré-requisito** — já em negrito.\n"
              "- **X:** uma frase longa demais com muitas palavras — fica como está")
    out = bold_relation_types(dossie)
    assert "- **Autavaliação:** **veículo/instrumento** — a autocrítica" in out
    assert "**pré-requisito** — já" in out and "****" not in out
    assert "- **Realismo:** ajuda — muito" in out and "uma frase longa demais com muitas palavras — fica" in out
