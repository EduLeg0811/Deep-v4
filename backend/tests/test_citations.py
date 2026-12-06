"""Citações [T#]: conferência contra o banco de trechos e o caminho inteiro na pesquisa (sem rede)."""
import json
from app import pipeline
from app.citations import CitationBank, verify

from .test_pipeline_offline import FakeMS, _run


def test_verify_tira_numeros_inexistentes():
    valid = {"T1", "T2", "T3"}
    out, cited, removed = verify("A ideia [T1]. Outra [T2, T9]. Falsa [T99]. Lista [T3][T1]; fim [T2; 3].", valid)
    assert out == "A ideia [T1]. Outra [T2]. Falsa. Lista [T3, T1]; fim [T2, T3]."
    assert cited == ["T1", "T2", "T3"] and removed == 2


def test_verify_sem_citacoes_nao_altera():
    text = "Texto com [link](x) e [nota] e espaço , ok."
    assert verify(text, {"T1"}) == (text, [], 0)


def test_banco_numera_uma_vez_cada_trecho():
    bank = CitationBank()
    it = {"row": 7, "title": "**Título**", "text": "Um *trecho*.", "meta": [{"label": "Pág.", "value": "12"}]}
    assert bank.add("LO", it, "lo") == "T1"
    assert bank.add("LO", it, "lo") == "T1"  # o mesmo parágrafo, por outro caminho
    assert bank.add("DAC", {**it, "row": 8}, "dac") == "T2"
    x = bank.get("T1")
    assert x["title"] == "Título" and x["page"] == "12" and x["text"] == "Um *trecho*."  # o Markdown fica: tela e Word o formatam
    out, _, _ = bank.check("Diz [T2] e [T5].")
    assert out == "Diz [T2] e." and bank.cited == {"T2"}
    assert [c["id"] for c in bank.export(bank.cited)] == ["T2"]


def _bank_with(texts: list[str]) -> CitationBank:
    bank = CitationBank(check_support=True)
    for i, t in enumerate(texts, start=1):
        bank.add("LO", {"row": i, "title": f"T{i}", "text": t})
    return bank


def test_apoio_tira_so_o_numero_que_nao_sustenta(monkeypatch):
    from app import mainserver as ms

    bank = _bank_with(["A tenepes é diária.", "Assunto alheio sobre jardinagem."])
    asked = []

    def decide(_inp, questions, **k):
        asked.extend(questions)
        return [{"name": q["name"], "probability": 0.1 if "jardinagem" in q["instructions"] else 0.9} for q in questions]

    monkeypatch.setattr(ms, "decide", decide)
    out, weak = bank.support("A tenepes é uma prática diária de assistência [T1, T2]. Fim sem citação.")
    assert out == "A tenepes é uma prática diária de assistência [T1]. Fim sem citação." and weak == 1
    assert len(asked) == 2 and "Afirmação: «A tenepes é uma prática diária de assistência»" in asked[0]["instructions"]


def test_apoio_grupo_inteiro_fraco_some(monkeypatch):
    from app import mainserver as ms

    bank = _bank_with(["Outro assunto."])
    monkeypatch.setattr(ms, "decide", lambda _i, qs, **k: [{"name": q["name"], "probability": 0.05} for q in qs])
    out, weak = bank.support("- **Item:** afirmação qualquer sobre o conceito [T1].")
    assert out == "- **Item:** afirmação qualquer sobre o conceito." and weak == 1


def test_afirmacao_ignora_a_obra_em_italico_no_fim():
    from app.citations import _claim

    text = "- **Evolução:** O Paradireito liga-se à Lei de Causa e Efeito. *Léxico de Ortopensatas*; *Dicionário*. [T2]"
    assert _claim(text, text.index("[T2]"), 0) == "Evolução: O Paradireito liga-se à Lei de Causa e Efeito."


def test_apoio_sem_api_mantem_tudo(monkeypatch):
    from app import mainserver as ms

    def down(*a, **k):
        raise RuntimeError("fora do ar")

    monkeypatch.setattr(ms, "decide", down)
    bank = _bank_with(["Trecho."])
    text = "Frase longa o bastante para ser a afirmação conferida [T1]."
    assert bank.support(text) == (text, 0)


def test_pesquisa_registra_citacoes_fracas(tmp_path, monkeypatch):
    class WeakMS(CitingMS):
        def decide(self, input_text, questions, **k):
            out = super().decide(input_text, questions, **k)
            return [{**a, "probability": 0.1} if a.get("type") == "predicate" else a for a in out]

    job = _run(tmp_path, monkeypatch, WeakMS())
    assert job.status == "done", job.error
    r = pipeline.load_saved(job.id)["result"]
    syn = r["modules"]["sinonimologia"]["content"]
    assert "[T1]" not in syn and r["citationStats"]["weak"] >= 1 and r["citationStats"]["supportChecked"]


class CitingMS(FakeMS):
    def llm(self, system, user, **k):
        super().llm(system, user, **k)
        cites = "CITAÇÕES DO CORPUS" in system
        if "definicao" in ((k.get("response_schema") or {}).get("properties") or {}):  # a compreensão, em JSON
            return json.dumps({"definicao": "Afirmação [T1]. Inventada [T99]." if cites else "Sem citações.",
                               "caracteristicas": [], "contextos": [], "relacoes": [], "distincoes": []})
        if k.get("response_schema"):
            return '{"tabelas": [{"titulo": "Natureza", "linhas": [{"criterio": "Campo", "celulas": ["x [T1]", "y [T77]"]}]}]}'
        return "### Definição nuclear\nAfirmação [T1]. Inventada [T99]." if cites else "Sem citações."


def test_pesquisa_cita_e_confere(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, CitingMS())
    assert job.status == "done", job.error
    r = pipeline.load_saved(job.id)["result"]
    syn = r["modules"]["sinonimologia"]["content"]
    assert "[T99]" not in syn and "[T1]" in syn
    assert "definicao_editorial" not in r["modules"]  # não é mais gerada
    defin = r["modules"]["sinonimologia"]
    assert defin["citations"] == ["T1"] and defin["citationsRemoved"] == 1
    assert "citations" not in r["modules"]["traducao"]  # tradução não cita o corpus
    # além do T1, só os trechos que a aba Neologia mostra (definições e primeiros parágrafos) e cita
    neo = r.get("neologia") or {}
    shown = {d["cid"] for d in neo.get("definitions") or [] if d.get("cid")} | {
        x["cid"] for x in neo.get("chronology") or [] if x.get("cid")} | set((neo.get("etymology") or {}).get("citations") or [])
    assert {c["id"] for c in r["citations"]} == {"T1"} | shown and r["citations"][0]["source"]


def test_tabelas_conferem_citacoes(tmp_path, monkeypatch):
    from app.citations import prompt_ids

    class TableMS(CitingMS):
        table_ref = ""

        def llm(self, system, user, **kw):
            if "tabelas" in ((kw.get("response_schema") or {}).get("properties") or {}):
                self.table_ref = min(prompt_ids(user))
                return json.dumps({"tabelas": [{"titulo": "Natureza", "linhas": [
                    {"criterio": "Campo", "celulas": [f"x [{self.table_ref}]", "y [T999]"]}
                ]}]})
            return super().llm(system, user, **kw)

    fake = TableMS()
    job = _run(tmp_path, monkeypatch, fake, term="Paradireito e Cosmoética", multiMode="each", comparisonTables=True)
    assert job.status == "done", job.error
    relation = job.result["relation"]
    assert all(table["titulo"] != "Natureza" for table in relation["tabelas"])
    assert relation["tabelasCelulasSemApoio"] == 1 and relation["tabelasLinhasIncompletas"] == 1


def test_word_traz_citacoes_e_trechos(tmp_path, monkeypatch):
    import docx

    job = _run(tmp_path, monkeypatch, CitingMS())
    d = docx.Document(str(tmp_path / job.id / job.result["docx"]))
    sups = [r.text for p in d.paragraphs for r in p.runs if r.font.superscript]
    assert "1" in sups and "T1" not in sups  # só o número, sem o T
    texts = [p.text for p in d.paragraphs]
    assert "Trechos Citados" in texts
    assert any(t.startswith("1. ") for t in texts)
    assert not any("[T1]" in t or "[T99]" in t for t in texts)


def test_pedido_dos_cards_lembra_a_citacao_so_com_citacoes():
    from app.prompts_common import CITE_REMINDER, CITE_REMINDER_JSON
    from app.prompts_cards import module_task

    assert CITE_REMINDER in module_task("sinonimologia", "moréxis", cite=True)
    assert CITE_REMINDER not in module_task("sinonimologia", "moréxis")
    for key in ("especialidades", "traducao"):  # em JSON: o lembrete fala dos campos
        assert CITE_REMINDER_JSON in module_task(key, "moréxis", cite=True)
        assert CITE_REMINDER_JSON not in module_task(key, "moréxis")
    # o lembrete vem antes dos trechos em foco, logo depois da tarefa
    task = module_task("sinonimologia", "moréxis", focus=["T3"], cite=True)
    assert task.index(CITE_REMINDER) < task.index("T3")


def test_mesmo_paragrafo_com_posicoes_diferentes_tem_um_numero():
    # o glossário grava o pedaço citado («2187:0-353»); o Sentido pelo corpus, só o parágrafo (2187)
    from app.citations import CitationBank

    bank = CitationBank()
    text = "**Definição.** A *reurbex,* ou *reurb*anização *ex*trafísica, é a mudança para melhor dos ambientes."
    a = bank.add("Homo sapiens reurbanisatus — Waldo Vieira", {"text": text, "row": "2187:0-353"}, "hsr")
    b = bank.add("Homo sapiens reurbanisatus", {"text": text, "row": 2187}, "hsr")
    assert a == b == "T1"
    # parte do parágrafo (outro texto) e o mesmo texto em outra obra seguem separados
    assert bank.add("HSR", {"text": "A *reurbex* é a mudança para melhor.", "row": "2187:0-40"}, "hsr") == "T2"
    assert bank.add("Outra", {"text": text, "row": 2187}, "dac") == "T3"
    assert bank.add("HSR", {"text": "outro", "row": 2187}, "hsr") == "T1"  # a mesma posição continua valendo


def test_recortes_do_mesmo_paragrafo_preservam_texto_do_prompt_e_da_fonte():
    from app.steps import _entries_text

    bank = CitationBank()
    entries = [{"source": "Manual", "indexId": "ob", "item": {"row": 15, "text": text}}
               for text in ("Introdução. […] A oficina fecha aos sábados. […]",
                            "Introdução. […] A biblioteca abre aos sábados. […]")]
    ids = []
    prompt = _entries_text(entries, bank, ids_out=ids)
    assert ids == ["T1", "T2"]
    assert [ref["text"] for ref in bank.export()] == [entry["item"]["text"] for entry in entries]
    assert "fecha aos sábados" in prompt and "abre aos sábados" in prompt
    bank.seal()
    assert bank.find("Manual", entries[1]["item"], "ob") == "T2"
    reused = {**entries[1], "item": {**entries[1]["item"], "cid": "T1"}}
    assert "fecha aos sábados" in _entries_text([reused], bank)
    assert "abre aos sábados" not in _entries_text([reused], bank)


def test_teto_e_limite_e_citacao_so_do_que_vem_da_base():
    """1.4.214 (auditoria dos prompts, achados 1 e 2): nenhum pedido manda chegar ao teto, e o lembrete de citação
    deixa sem citação o que vem do conhecimento geral."""
    from app import prompts_cards, prompts_common

    texts = [prompts_common.CANON_SYSTEM, prompts_common.COVERAGE_RULE,
             *(prompts_cards.task_text(k, k in prompts_cards.JSON_CARDS) for k in prompts_cards.MODULES if prompts_cards.MODULES[k].get("system"))]
    assert not any("chegue perto" in t or "o ideal são" in t or "deve render um item" in t for t in texts)
    assert "limites, não metas" in prompts_common.CANON_SYSTEM
    for rem in (prompts_common.CITE_REMINDER, prompts_common.CITE_REMINDER_JSON):
        assert "que vem da base" in rem and "fica sem citação" in rem
    assert "1 a 10 itens" in prompts_cards.JSON_CARDS["especialidades"]["fields"]


def test_snapshot_exporta_os_trechos_citados_so_pelos_blocos():
    """1.6.013: os blocos conferem as citações fora do banco; o trecho citado só por eles abre na tela."""
    from app.citations import ids_in
    job = pipeline.Job("x", {})
    job.bank = CitationBank()
    for i in range(1, 4):
        job.bank.add("LO", {"row": i, "title": f"t{i}", "text": f"texto {i}"}, "lo")
    job.bank.check("dito [T1]")  # pelo banco (Foco, Neologia…)
    job.result["blocos"] = {"x": {"definologia": {"itens": [{"texto": "é [T2]", "citacoes": ["T2"]}]}}}
    job.result["sinteses"] = {"x": {"sintese": {"texto": "card [T3, T9]"}}}  # T9: fora do banco, não sai
    assert {c["id"] for c in job.snapshot()["result"]["citations"]} == {"T1", "T2", "T3"}
    assert ids_in({"citations": [{"id": "T5"}], "a": ["T6", "não T7"]}) == {"T6"}


def test_word_exporta_fonte_externa_como_hiperlink(tmp_path):
    from zipfile import ZipFile
    from app.report_docx import build_report

    target = tmp_path / "res.docx"
    url = "https://example.org/obra?q=texto&cap=2"
    snap = {"term": "Exemplo", "settings": {}, "result": {"modules": {
        "especialidades": {"content": f"Comparação [T1]. [Fonte externa](<{url}>)"}
    }}}
    build_report(snap, target)
    with ZipFile(target) as doc:
        relationships = doc.read("word/_rels/document.xml.rels").decode()
        document = doc.read("word/document.xml").decode()
    assert 'Target="https://example.org/obra?q=texto&amp;cap=2"' in relationships
    assert "w:hyperlink" in document and "[Fonte externa]" not in document


def test_word_reconstroi_links_bibliograficos_de_pesquisa_salva(tmp_path):
    from docx import Document
    from app.report_docx import build_report

    author = "https://example.org/autor"
    book = "https://example.org/obra"
    claim = "https://example.org/comparacao"
    snap = {"term": "Exemplo", "settings": {}, "result": {"modules": {
        "especialidades": {"content": "Conteúdo salvo sem os hiperlinks bibliográficos", "interAreas": [{
            "area": "Filosofia", "distincoes": f"Comparação. [Fonte externa](<{claim}>)",
            "autores": [{"nome": "Pesquisadora", "fonte": author}],
            "obras": [{"titulo": "Estudo", "ano": "2020", "fonte": book}],
            "citacoes": [{"texto": "Texto", "autor": "Pesquisadora", "obra_ano": "Estudo", "fonte": book}],
        }]},
    }}}
    word = Document(build_report(snap, tmp_path / "caderno.docx"))
    assert {rel.target_ref for rel in word.part.rels.values() if rel.is_external} == {author, book, claim}
def test_pontuacao_das_citacoes_conserva_sentencas_e_referencias():
    from app.citations import normalize_cite_punctuation

    raw = "O método é aplicado. [T1, T2] Isso vale aqui; [T3]. Outra afirmação [T4]."
    expected = "O método é aplicado [T1, T2]. Isso vale aqui [T3]. Outra afirmação [T4]."
    assert normalize_cite_punctuation(raw) == expected
    assert normalize_cite_punctuation(expected) == expected
    assert normalize_cite_punctuation("Inclui livros, artigos etc. [T1].") == "Inclui livros, artigos etc. [T1]."
