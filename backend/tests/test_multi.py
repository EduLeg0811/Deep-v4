"""Consulta com vários conceitos («Paradireito e Cosmoética») e a trava contra dossiê sem evidência."""
from app import pipeline, speller, steps, tabelas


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
    assert steps.multi_query(["Paradireito", "Cosmoética"], st, "each")[0] == "Paradireito | Cosmoética"
    assert steps.multi_query(["Paradireito", "Cosmoética"], st, "relation")[0] == "Paradireito & Cosmoética"
    assert steps.multi_query(["projeção consciente", "ev"], st, "each")[0] == '"projeção consciente" | ev'






def _comparison_bank(monkeypatch):
    from app.citations import CitationBank

    bank = CitationBank()
    for i, text in enumerate(("A é renovação íntima.", "A tem natureza íntima.", "B é a reciclagem existencial."), 1):
        bank.add("Fonte", {"text": text, "row": i}, "s")

    def decide(_, questions):
        return [{"name": question["name"], "type": "choice", "probabilities": [
            {"value": "contradicao" if "inverte a relação" in question["instructions"] else "integral", "probability": 0.95}
        ]} for question in questions]

    monkeypatch.setattr(pipeline.ms, "decide", decide)
    return bank


def test_comparison_tables_normalised(monkeypatch):
    import json
    raw = json.dumps({"tabelas": [
        {"titulo": "Natureza", "linhas": [
            {"criterio": "Campo", "celulas": ["Direito [T1]", "Ética [T2]", "sobra"]},
            {"criterio": "Sem fonte", "celulas": ["Direito [T1]", "Ética sem fonte"]},
            {"criterio": "Curta", "celulas": ["Curta [T2]"]},
            {"criterio": "Inversão", "celulas": ["O trecho inverte a relação [T1]", "Fora da base [T3]"]},
            {"criterio": "Vazia", "celulas": ["—", "—"]},
        ]},
        {"titulo": "Sem linhas", "linhas": []},
    ]})
    monkeypatch.setattr(pipeline.ms, "llm", lambda *a, **k: raw)
    r = {"parts": [{"term": "A"}, {"term": "B"}], "relation": {"blocos": {"natureza": {"nome": "Natureza da relação", "itens": [{"titulo": "Ligação", "texto": "rel"}]}}}}
    out = tabelas.comparison_tables(["A", "B"], r, "trechos [T1, T2]", {"model": "m"}, [], bank=_comparison_bank(monkeypatch))
    assert [t["titulo"] for t in out["tabelas"]] == ["Natureza"]
    assert out["tabelas"][0]["linhas"] == [
        {"criterio": "Campo", "celulas": ["Direito [T1]", "Ética [T2]"]},
    ]
    assert out["tabelasLinhasIncompletas"] == 2


def test_tabelas_com_blocos_lado_a_lado_pelo_codigo_e_comparacao_pela_ia(monkeypatch):
    import json
    seen = {}

    def llm(system, user, **k):
        seen["system"], seen["user"] = system, user
        return json.dumps({"tabelas": [{"titulo": "Semelhanças e diferenças",
                                        "linhas": [{"criterio": "Base", "celulas": ["íntima [T1]", "existencial [T3]"]}]}]})

    monkeypatch.setattr(pipeline.ms, "llm", llm)
    nuc = {"A": {"definologia": {"sintese": "A é renovação íntima [T1].", "itens": []},
                 "caracterologia": {"itens": [{"titulo": "Íntima", "texto": "x [T2]", "citacoes": ["T2"]}]}},
           "B": {"definologia": {"itens": [{"titulo": "Def", "texto": "B é a reciclagem existencial [T3].",
                                            "citacoes": ["T3"]}]}}}
    r = {"parts": [{"term": "A", "definologia": {"text": "velho A"}}, {"term": "B"}], "relation": {"blocos": {"natureza": {"nome": "Natureza da relação", "itens": [{"titulo": "Ligação", "texto": "rel"}]}}}}
    out = tabelas.comparison_tables(["A", "B"], r, "trechos", {"model": "m"}, [],
                                      bank=_comparison_bank(monkeypatch), nucleos=nuc)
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
        "relation": {"blocos": {"natureza": {"nome": "Natureza da relação", "itens": [{"titulo": "Ligação", "texto": "texto"}]}}, "tabelas": [{"titulo": "Natureza", "linhas": [{"criterio": "Campo", "celulas": ["x", "y"]}]}]}}}
    out = report_docx.build_report(snap, tmp_path / "r.docx")
    import docx
    d = docx.Document(str(out))
    # a 1ª tabela é o quadro de dados gerais da abertura; depois vem a comparativa
    comp = [t for t in d.tables if len(t.columns) == 3]
    assert len(comp) == 1 and comp[0].rows[1].cells[2].text == "y"


def test_tabela_reutiliza_texto_conferido_da_relacao_em_ordem(monkeypatch):
    bank = _comparison_bank(monkeypatch)
    monkeypatch.setattr(pipeline.ms, "llm", lambda *args, **kwargs: '{"tabelas": []}')
    relation = {"definologia": {"parts": [{"term": "B", "text": "B é a reciclagem existencial [T3]."},
                                          {"term": "A", "text": "A é renovação íntima [T1]."}]},
                "blocos": {"distincoes": {"itens": [{"titulo": "A", "texto": "A tem natureza íntima [T2]."},
                                                     {"titulo": "B", "texto": "B atua na existência [T3]."}]}}}
    out = tabelas.comparison_tables(["A", "B"], {"relation": relation}, "", {}, [], bank=bank)
    assert out["tabelas"][0]["linhas"] == [
        {"criterio": "Definição", "celulas": ["A é renovação íntima [T1].", "B é a reciclagem existencial [T3]."]},
        {"criterio": "Papel distintivo", "celulas": ["A tem natureza íntima [T2].", "B atua na existência [T3]."]},
    ]


def test_relacao_cobre_ids_originais_e_expoe_lacunas(monkeypatch):
    from app.relation_helpers import relacao_verificada

    def decide(_, questions):
        return [{"name": question["name"], "type": "choice", "probabilities": [
            {"value": "integral", "probability": 0.95}]} for question in questions]

    monkeypatch.setattr(pipeline.ms, "decide", decide)
    questions = {"q1": "Uma condição impede a outra?", "q2": "Qual é a duração?", "q3": "Qual é a origem?"}
    data = {"respostas": [
        {"id": "q1", "afirmacoes": [{"texto": "A condição inicial pode coexistir com a outra.", "fontes": ["T1"]},
                                     {"texto": "A duração é de oito dias.", "fontes": ["T9"]}]},
        {"id": "q2", "afirmacoes": [{"texto": "Duração inventada", "fontes": ["T9"]}]},
        {"id": "q3", "afirmacoes": [{"texto": "Resposta repetida", "fontes": ["T1"]}]},
        {"id": "q3", "afirmacoes": [{"texto": "Outra resposta repetida", "fontes": ["T1"]}]},
        {"id": "q4", "afirmacoes": [{"texto": "Pergunta inventada", "fontes": ["T1"]}]},
    ]}
    _, blocks, _ = relacao_verificada(data, ["T1"], set(), {"T1": "A condição inicial pode coexistir com a outra."}, questions)
    rows = blocks["perguntas"]["itens"]
    assert [row["titulo"] for row in rows] == list(questions.values())
    assert rows[0]["citacoes"] == ["T1"] and "coexistir" in rows[0]["texto"]
    assert "parte da resposta" in rows[0]["texto"] and "oito dias" not in rows[0]["texto"]
    assert all("não pôde ser confirmada" in row["texto"] and not row["citacoes"] for row in rows[1:])


def test_respostas_restringem_as_fontes_e_sinalizam_cobertura_parcial(monkeypatch):
    from app.relation_helpers import relacao_verificada

    def decide(_, questions):
        return [{"name": q["name"], "type": "predicate", "probability": 0.04}
                if q["type"] == "predicate" else {"name": q["name"], "type": "choice",
                "probabilities": [{"value": "integral", "probability": 0.96}]} for q in questions]

    monkeypatch.setattr(pipeline.ms, "decide", decide)
    data = {"respostas": [
        {"id": "q1", "afirmacoes": [{"texto": "O evento ocorre em maio.", "fontes": ["T1"]},
                                   {"texto": "A taxa é anual.", "fontes": ["T2"]}]},
        {"id": "q2", "afirmacoes": [{"texto": "A taxa é anual.", "fontes": ["T2"]}]},
    ]}
    _, blocks, _ = relacao_verificada(
        data, [], set(), {"T1": "O evento ocorre em maio.", "T2": "A taxa é anual."},
        {"q1": "Quando e onde ocorre?", "q2": "Qual a periodicidade?"},
        scoped={"q1": {"T1"}, "q2": {"T2"}}, omitted={"q2": ["Taxa extraordinária"]},
    )
    first, second = blocks["perguntas"]["itens"]
    assert first["estado"] == "parcial" and first["citacoes"] == ["T1"] and "taxa" not in first["texto"].lower()
    assert second["estado"] == "parcial" and second["citacoes"] == ["T2"]
    assert "Alvos fora do limite desta pergunta: Taxa extraordinária." in second["texto"]


def test_revisao_da_relacao_completa_sem_trocar_fontes_entre_perguntas(monkeypatch):
    from app.relation_helpers import relacao_verificada

    def decide(_, questions):
        return [{"name": q["name"], "type": "predicate",
                 "probability": 0.96 if "maio" in q["instructions"] and "Recife" in q["instructions"] else 0.03}
                if q["type"] == "predicate" else {"name": q["name"], "type": "choice",
                "probabilities": [{"value": "integral", "probability": 0.96}]} for q in questions]

    def review(questions, previous):
        assert list(questions) == ["q1"] and "maio" in previous["q1"]
        return [{"id": "q1", "afirmacoes": [{"texto": "O evento ocorre no Recife.", "fontes": ["T2"]},
                                            {"texto": "A taxa é anual.", "fontes": ["T3"]}]}]

    monkeypatch.setattr(pipeline.ms, "decide", decide)
    _, blocks, _ = relacao_verificada(
        {"respostas": [{"id": "q1", "afirmacoes": [{"texto": "O evento ocorre em maio.", "fontes": ["T1"]}]}]},
        [], set(), {"T1": "O evento ocorre em maio.", "T2": "O evento ocorre no Recife.", "T3": "A taxa é anual."},
        {"q1": "Quando e onde ocorre o evento?"}, scoped={"q1": {"T1", "T2"}}, review=review,
    )
    row = blocks["perguntas"]["itens"][0]
    assert row["estado"] == "respondida" and row["citacoes"] == ["T1", "T2"]
    assert "Recife" in row["texto"] and "maio" in row["texto"] and "taxa" not in row["texto"]


def test_busca_da_pergunta_conserva_grupo_e_qualificadores():
    from app.relation_helpers import question_queries

    queries = question_queries(("Conscin", "Consciex"), "Distinção entre conscin e consciex por dimensão ou lucidez?",
                                {"Conscin": "(conscin | conscins)", "Consciex": "(consciex)"})
    assert all(q.startswith("(conscin | conscins) & (consciex) & ") for q in queries)
    assert any(q.endswith("dimens* & lucide*") for q in queries[:-1])
    assert "dimens*" in queries[-1] and "lucide*" in queries[-1] and "consci*" not in queries[-1]


def test_caderno_plan_order_and_selection(tmp_path):
    """Só as seções escolhidas entram, na ordem pedida; a abertura vem sempre."""
    from app import report_docx
    import docx
    snap = {"term": "Proéxis", "settings": {}, "createdAt": "2026-10-23T10:00:00", "result": {
        "schema": 4, "modules": {"etimologia": {"content": "Do latim."}, "traducao": {"content": "Em inglês."}},
        "lexical": {"sources": [], "totalFound": 0},
        "pensatas": [{"text": "Uma pensata.", "page": "1", "number": "2", "title": ""}]}}
    ids = [c["id"] for c in report_docx.catalog(snap)]
    assert {"mod:etimologia", "mod:traducao", "pensatas"} <= set(ids)
    out = report_docx.build_report(snap, tmp_path / "r.docx", ["pensatas", "mod:traducao", "naoexiste"])
    text = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    assert "Proéxis" in text and "Termo de entrada: Proéxis" in text  # a abertura é lista, não tabela
    assert "Em inglês." in text and "Uma pensata." in text
    assert "Do latim." not in text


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
        "schema": 4, "aviso": "Sem trechos.", "modules": {"etimologia": {"content": "Do latim."}},
        "lexical": {"sources": [src], "totalFound": 40, "query": "proéxis"},
        "verbetes": [{"title": f"V{i}"} for i in range(3)], "verbetesMore": [{"title": "V3"}]},
        "caderno": {"counts": {"lex:dac": "all", "verbetes": 1}}}
    cat = {c["id"]: c for c in report_docx.catalog(snap)}
    assert cat["lex:dac"]["count"] == {"default": 2, "available": 3, "total": 3}  # sem busca extra (1.4.197)
    assert cat["lex:dac"]["tabLabel"] == "Busca léxica" and cat["verbetes"]["count"]["total"] == 4
    assert "lex:dac" not in report_docx.initial_plan(snap, list(cat.values()))
    snap["caderno"]["sections"] = [sid for sid, c in cat.items() if sid == "lex:dac" or not c.get("optional")]
    d = docx.Document(str(report_docx.build_report(snap, tmp_path / "r.docx")))
    heads = [(p.style.name, p.text) for p in d.paragraphs if p.style.name in ("Title", "Heading 1", "Heading 2")]
    assert heads[0] == ("Title", "Proéxis")
    h1 = [t for s, t in heads if s == "Heading 1"]
    assert h1 == ["Visão Geral", "Compreensão", "Terminologia", "Dicionário de Argumentos", "Verbetes Sugeridos"]
    assert ("Heading 2", "Etimologia:") in heads and ("Heading 2", "Três") in heads
    assert ("Heading 2", "Nove") not in heads  # nada buscado no corpus na hora
    text = [p.text for p in d.paragraphs]
    assert "V0" in "".join(text) and "V1" not in "".join(text)  # verbetes: só 1
    # cada bloco fecha uma seção do Word (página nova), e todas trazem o cabeçalho do template
    assert len(d.sections) == 6 and all(s._sectPr.find(qn("w:headerReference")) is not None for s in d.sections[1:])


def test_caderno_follows_app_tabs_order():
    """O caderno segue as abas do app: a Compreensão (aviso e Definologia), a Interrelações (especialidades), a
    Terminologia só linguística, a Sinonimologia na Neologia e a Canônica logo antes do Relatório."""
    from app import report_docx

    mods = {k: {"content": "x"} for k in ("especialidades", "etimologia", "sinonimologia", "sinonimia", "traducao")}
    snap = {"term": "Cosmoética", "settings": {}, "result": {
        "schema": 4, "aviso": "Sem trechos.", "modules": mods, "definologia": {"text": "Def."},
        "llm": {"calls": 1}, "canon": {"items": [{"id": "T1", "text": "Trecho."}]}}}
    cat = report_docx.catalog(snap)
    assert [c["id"] for c in cat if c["tab"] == "geral"] == ["sumario"]
    assert [c["id"] for c in cat if c["tab"] == "compreensao"] == ["aviso", "definologia"]
    assert [c["id"] for c in cat if c["tab"] == "interrelacoes"] == ["mod:especialidades"]
    assert [c["id"] for c in cat if c["tab"] == "terminologia"] == ["mod:etimologia", "mod:sinonimia", "mod:traducao"]
    assert [c["id"] for c in cat if c["tab"] == "neo"] == ["mod:sinonimologia"]
    tabs = [c["tab"] for c in cat]
    assert tabs.index("interrelacoes") > max(i for i, t in enumerate(tabs) if t == "compreensao")
    assert tabs.index("neo") > max(i for i, t in enumerate(tabs) if t == "terminologia")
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


def test_tabelas_leem_blocos_depois_da_conferencia(tmp_path, monkeypatch):
    from app import conferencia, run_multi
    from .test_pipeline_offline import FakeMS, _run

    def conference(run):
        run.r["blocos"] = {"Paradireito": {"relacoes": {"itens": [
            {"titulo": "Relação", "texto": "Bloco final conferido."},
        ]}}}

    def tables(parts, result, excerpts, st, trace, bank, nucleos):
        assert nucleos["Paradireito"]["relacoes"]["itens"][0]["texto"] == "Bloco final conferido."
        return {"tabelas": [{"titulo": "Verificado", "linhas": []}], "tabelasMs": 1}

    monkeypatch.setattr(conferencia, "rodar", conference)
    monkeypatch.setattr(run_multi, "comparison_tables", tables)
    job = _run(tmp_path, monkeypatch, FakeMS(), term="Paradireito e Cosmoética", multiMode="each",
                comparisonTables=True)
    assert job.status == "done", job.error
    assert job.result["relation"]["tabelas"][0]["titulo"] == "Verificado"
