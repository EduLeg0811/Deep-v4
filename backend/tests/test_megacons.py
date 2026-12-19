"""MEGACONS (botão da aba Caderno): o template próprio, os blocos e as quantidades, sem rede."""
from datetime import date

import docx
from docx.enum.section import WD_SECTION

from app import corpus_gate, megacons, report_docx


def _item(sid: str, i: int, *, rel=None, title=None, text=None):
    return {"id": f"{sid}:{i}", "rank": i, "row": i, "title": title or f"{sid.upper()} título {i}",
            "text": text or f"Trecho {i} da obra {sid}.", "trimmed": False, "score": 1.0,
            "meta": [{"key": "area", "label": "Especialidade", "value": f"Área {sid}"},
                     {"key": "argumento", "label": "Argumento", "value": "Confrontológico"},
                     {"key": "page", "label": "Pág.", "value": str(i * 10)}],
            **({"relevance": rel} if rel is not None else {})}


def _source(sid: str, label: str, items, code=""):
    return {"indexId": sid, "label": label, "code": code, "items": items, "more": [], "total": len(items), "shown": len(items)}


def _snapshot():
    ec = [_item("ec", 1, title="Holopensene"), _item("ec", 2, title="Holopensene"),
          _item("ec", 3, title="Assistência"), _item("ec", 4, title="Cosmoética"), _item("ec", 5, title="Tenepes")]
    dac = [_item("dac", i, text=f"**Argumento {i}.** Trecho {i} da obra dac.") for i in range(1, 13)]
    lo = [_item("lo", i, text=f"**Entrada {i}.** A pensata **número** {i}.") for i in range(1, 56)]
    teat = [_item("200teat", i, rel=i / 100) for i in range(1, 8)]  # notas 0,01…0,07
    proj = [_item("proj", i, rel=0.5 + i / 100) for i in range(1, 8)]  # notas 0,51…0,57: as melhores
    sources = [_source("ec", "Enciclopédia da Conscienciologia", ec), _source("dac", "Dicionário de Argumentos", dac),
               _source("lo", "Léxico de Ortopensatas", lo, "LO"), _source("200teat", "200 Teáticas", teat),
               _source("proj", "Projeciologia", proj)]
    plan = ["definologia", "panorama"] + [f"lex:{s['indexId']}" for s in sources]
    return {"term": "holopensene", "settings": {}, "createdAt": "2026-10-27T10:00:00",
            "result": {"lexical": {"query": "", "totalFound": 86, "sources": sources}},
            "caderno": {"sections": plan, "counts": {}, "megacons": True}}


def _fake_ms(monkeypatch):
    def verbete_full(title, *args, **kwargs):
        return {"data": {"area": "Holopensenologia", "author": "Waldo Vieira", "numverb": "1234", "date": "12/03/2010",
                         "argumentologia": "Exemplologia: holopensene sadio.", "frase_enfatica": "Viva o holopensene."}}

    def occurrences(term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        return {"results": [{"title": term, "text": "**Definologia.** O holopensene é o pensene grupal."},
                            {"title": term, "text": "**Argumentologia.** No âmbito da Holopensenologia."},
                            {"title": "Outro", "text": "**Definologia.** Outro verbete."}]}

    monkeypatch.setattr(corpus_gate.ms, "verbete_full", verbete_full)
    monkeypatch.setattr(corpus_gate.ms, "occurrences", occurrences)


def test_megacons_monta_os_blocos_do_template(tmp_path, monkeypatch):
    _fake_ms(monkeypatch)
    out = report_docx.build_report(_snapshot(), tmp_path / "Caderno de Estudos (holopensene).docx")
    d = docx.Document(str(out))
    paras = [p for p in d.paragraphs if p.text.strip()]
    assert paras[0].style.name == "Heading 1" and paras[0].text == "Holopensene"
    cells = [c.text for c in d.tables[0].rows[0].cells]
    assert date.today().strftime("%d/%m/%Y") in cells[0] and "MEGACONS" in cells[0] and cells[1] == "Pesquisador"
    heads = [p.text for p in paras if p.style.name == "Heading 2"]
    blocks = ["Definologia Conscienciológica", "Estatística das Fontes", "Enciclopédia da Conscienciologia",
              "Fontes Diversas", "Dicionário de Argumentos da Conscienciologia", "Léxico de Ortopensatas"]
    assert heads == blocks
    # cada bloco, salvo a Definologia (logo após o quadro) e a Estatística (logo após a Definologia), em seção nova que
    # começa em página nova; só a primeira seção mantém a primeira página diferente do template
    assert len(d.sections) == 5 and d.sections[0].different_first_page_header_footer
    assert not any(s.different_first_page_header_footer for s in d.sections[1:])
    assert all(s.start_type == WD_SECTION.NEW_PAGE for s in d.sections[1:])
    body = [p for p in d.paragraphs]
    defin = next(i for i, p in enumerate(body) if p.text == "Definologia Conscienciológica")
    assert [p.text for p in body[defin - 3:defin]] == ["", "", ""] and d.sections[0].start_type is not None
    stats = next(i for i, p in enumerate(body) if p.text == "Estatística das Fontes")
    assert [p.text for p in body[stats - 3:stats]] == ["", "", ""]
    assert not any(p._p.pPr is not None and p._p.pPr.sectPr is not None for p in body[:stats])
    assert not any(p._p.pPr is not None and p._p.pPr.sectPr is not None for p in body[:defin])
    # o termo fica no indicador «Título», que o cabeçalho repete (REF Título)
    xml = paras[0]._p.xml
    assert 'w:name="Título"' in xml and "bookmarkEnd" in xml
    # o logotipo do template, ancorado no título, com a imagem no documento
    rid = paras[0]._p.xpath(".//a:blip/@r:embed")
    assert "<wp:anchor" in xml and len(rid) == 1 and d.part.related_parts[rid[0]].content_type.startswith("image/")
    # Enciclopédia: 3 verbetes distintos (o repetido conta uma vez), em Heading 3, cada um com os quatro parágrafos
    verbetes = [p.text for p in paras if p.style.name == "Heading 3"]
    assert verbetes == [f"{t} (Holopensenologia ● Waldo Vieira ● nº 1234 ● 12/03/2010)"
                        for t in ("Holopensene", "Assistência", "Cosmoética")]
    texts = [p.text for p in paras]
    i = texts.index(verbetes[0])
    assert texts[i + 1:i + 5] == ["Definologia. O holopensene é o pensene grupal.", "Exemplologia: holopensene sadio.",
                                  "Argumentologia. No âmbito da Holopensenologia.", "Frase enfática. Viva o holopensene."]
    title_run = next(p for p in paras if p.text == verbetes[0]).runs
    # **Título** (*especialidade* ● …): só o título em negrito; os metadados sem o negrito do Heading 3
    assert title_run[0].bold and title_run[2].italic and all(r.bold is False for r in title_run[1:])
    # Fontes Diversas: as 10 melhores pela nota, somadas as obras (as 7 de Projeciologia e as 3 melhores das Teáticas)
    fd = texts[texts.index("Fontes Diversas") + 1:texts.index("Dicionário de Argumentos da Conscienciologia")]
    assert len(fd) == 10 and fd[0] == "Trecho 7 da obra proj. (Projeciologia: PROJ título 7, p. 70)"
    assert sum("(200 Teáticas:" in t for t in fd) == 3 and "Trecho 7 da obra 200teat." in fd[7]
    dac = texts[texts.index("Dicionário de Argumentos da Conscienciologia") + 1:texts.index("Léxico de Ortopensatas")]
    assert len(dac) == 10 and dac[0] == "Argumento 1. Trecho 1 da obra dac. (DAC título 1; Confrontológico)"
    # (***Fonte:*** *capítulo, p.*) e (***Título;*** *argumento*): a cabeça em negrito-itálico, o resto em itálico
    for start, head, rest in ((fd[0], "Projeciologia:", " PROJ título 7, p. 70"), (dac[0], "DAC título 1;", " Confrontológico")):
        runs = next(p for p in paras if p.text == start).runs
        h = next(r for r in runs if r.text == head)
        t = next(r for r in runs if r.text == rest)
        assert h.bold and h.italic and t.italic and not t.bold
        meta = runs[runs.index(h) - 1:]  # « (» … «)»: tamanho 9, em cinza
        assert all(r.font.size.pt == 9 and str(r.font.color.rgb) == "808080" for r in meta)
    # Fontes Diversas, DAC e Léxico: itens numerados do Edu_Bullets, cada bloco recomeçando em 01
    bullets = [p for p in paras if p.style.name == "Edu_Bullets"]
    assert len(bullets) == 70
    nums = [p._p.pPr.numPr.numId.val for p in bullets]
    assert [len(set(nums[a:b])) for a, b in ((0, 10), (10, 20), (20, 70))] == [1, 1, 1] and len(set(nums)) == 3
    numbering = d.part.numbering_part.element
    assert all(numbering.num_having_numId(n).xpath("./w:lvlOverride/w:startOverride/@w:val") == ["1"] for n in set(nums))
    assert str(bullets[10].runs[0].font.color.rgb) == "385623"  # a entrada do trecho (DAC) em verde, como a da pensata
    lo = bullets[20:]
    assert lo[0].text == "Entrada 1. A pensata número 1."
    assert lo[0].runs[0].bold and str(lo[0].runs[0].font.color.rgb) == "385623"
    assert not any(r.italic for r in lo[0].runs) and any(r.bold for r in lo[0].runs[2:])  # o negrito do corpus fica
    assert not any("Léxico de Ortopensatas" in t for t in texts[texts.index("Léxico de Ortopensatas") + 1:])


def test_megacons_usa_as_vitrines(tmp_path, monkeypatch):
    """Verbetes e Pensatas marcados: a Enciclopédia e o Léxico vêm das vitrines (exibidos e «Mostrar mais», na ordem
    da afinidade), mesmo sem a EC e o LO entre as obras da busca; a Estatística as conta à parte."""
    monkeypatch.setattr(corpus_gate.ms, "verbete_full", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("sem rede")))
    monkeypatch.setattr(corpus_gate.ms, "occurrences", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sem rede")))
    snap = _snapshot()
    res = snap["result"]
    res["lexical"]["sources"] = [s for s in res["lexical"]["sources"] if s["indexId"] not in ("ec", "lo")]
    entry = {"area": "Assistenciologia", "author": "Waldo Vieira", "number": "77", "date": "01/02/2003",
             "exemplologia": "assistência lúcida.", "argumentologia": "", "emphatic": "Assista."}
    res["verbetes"] = [dict(entry, title="Assistência", definition="A assistência é o amparo.")]
    res["verbetesMore"] = [dict(entry, title="Assistência", definition="Repetido."),
                           dict(entry, title="Tenepes", definition="A tenepes."), dict(entry, title="Ofiex", definition="O ofiex."),
                           dict(entry, title="Quarto", definition="Sobra.")]
    res["pensatas"] = [{"title": f"Entrada {i}", "text": f"**Entrada {i}.** Pensata {i}."} for i in range(1, 13)]
    res["pensatasMore"] = [{"title": f"Entrada {i}", "text": f"**Entrada {i}.** Pensata {i}."} for i in range(13, 61)]
    snap["caderno"]["sections"] = ["definologia", "panorama", "verbetes", "pensatas", "lex:dac", "lex:proj"]
    d = docx.Document(str(report_docx.build_report(snap, tmp_path / "c.docx")))
    texts = [p.text for p in d.paragraphs if p.text.strip()]
    heads = [p.text for p in d.paragraphs if p.style.name == "Heading 2"]
    assert heads == ["Definologia Conscienciológica", "Estatística das Fontes", "Enciclopédia da Conscienciologia",
                     "Fontes Diversas", "Dicionário de Argumentos da Conscienciologia", "Léxico de Ortopensatas"]
    assert [p.text for p in d.paragraphs if p.style.name == "Heading 3"] == [
        f"{t} (Assistenciologia ● Waldo Vieira ● nº 77 ● 01/02/2003)" for t in ("Assistência", "Tenepes", "Ofiex")]
    i = texts.index("Assistência (Assistenciologia ● Waldo Vieira ● nº 77 ● 01/02/2003)")
    assert texts[i + 1:i + 4] == ["Definologia. A assistência é o amparo.", "Exemplologia: assistência lúcida.",
                                  "Frase enfática. Assista."]
    assert "Verbetes Sugeridos: 3 listados" in texts and "Pensatas Selecionadas: 50 listadas" in texts
    lo = texts[texts.index("Léxico de Ortopensatas") + 1:]
    assert len(lo) == 50 and lo[0] == "Entrada 1. Pensata 1." and lo[-1] == "Entrada 50. Pensata 50."


def test_sem_megacons_o_caderno_segue_o_comum(tmp_path, monkeypatch):
    _fake_ms(monkeypatch)
    snap = _snapshot()
    snap["caderno"]["megacons"] = False
    d = docx.Document(str(report_docx.build_report(snap, tmp_path / "c.docx")))
    assert not any(p.style.name == "Edu_Bullets" for p in d.paragraphs)
    assert megacons.file_name("Caderno de Estudos (holopensene).docx") == "MEGACONS (holopensene).docx"


def test_megacons_inclui_as_demais_secoes_e_as_quantidades(tmp_path, monkeypatch):
    _fake_ms(monkeypatch)
    snap = _snapshot()
    snap["result"]["modules"] = {"etimologia": {"content": "Do grego *holos*, inteiro."}}
    ids = [c["id"] for c in report_docx.catalog(snap, tmp_path)]
    extra = next(i for i in ids if i.startswith("mod:"))
    snap["caderno"]["sections"] = [*snap["caderno"]["sections"], extra]
    snap["caderno"]["counts"] = {"lex:dac": 4}
    d = docx.Document(str(report_docx.build_report(snap, tmp_path / "c.docx")))
    text = "\n".join(p.text for p in d.paragraphs)
    assert "Do grego holos, inteiro." in text  # a seção marcada entra, depois dos blocos do MEGACONS
    assert text.index("Do grego") > text.rindex("Léxico de Ortopensatas")
    dac = text[text.rindex("Dicionário de Argumentos da Conscienciologia"):text.rindex("Léxico de Ortopensatas")]
    assert dac.count("Argumento ") == 4  # a quantidade mudada na aba vale


def test_megacons_com_template_enviado_sem_os_estilos_proprios(tmp_path, monkeypatch):
    from app import config

    _fake_ms(monkeypatch)
    plain_tpl = tmp_path / "custom" / "megacons_template.docx"
    plain_tpl.parent.mkdir(parents=True, exist_ok=True)
    docx.Document().save(str(plain_tpl))  # só os estilos do Word: sem Edu_Bullets, sem quadro, sem logotipo
    monkeypatch.setattr(config, "CUSTOM_MEGACONS_TEMPLATE", plain_tpl)
    d = docx.Document(str(report_docx.build_report(_snapshot(), tmp_path / "c.docx")))
    assert "MEGACONS" in d.tables[0].rows[0].cells[0].text  # o quadro vem do template padrão
    assert any("Entrada 1." in p.text for p in d.paragraphs)
