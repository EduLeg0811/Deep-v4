"""Exportação Word (.docx) dedicada ao Artigo Conscienciológico.

Constrói um documento editorial limpo com Styles reais do Word (`Title`, `Subtitle`, `Heading 1`, `Heading 2`,
`Normal`, `Artigo Definologia`, `Artigo Bibliografia`, `Artigo Epigrafe` e `Artigo Citacao`) e paleta clássica:
- Azul escuro (`#1B3A6B`): título principal, subtítulos de seções e citações bibliográficas no corpo;
- Vermelho escuro / bordô (`#7B1E26`): especialidade conscienciológica (`Subtitle`), numeração das seções e
  cabeçalho das referências;
- Verde escuro (`#1E4D3B`): moldura lateral e rótulo da `Definologia.` e epígrafes conscienciológicas (`Palavra-síntese.`)
  que iniciam todos os parágrafos.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import docx
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .citations import CITE_RE
from .storage import replace_atomic, temp_beside
from .textutil import inline_runs
from .usage import safe_filename

AZUL_ESCURO = RGBColor(0x1B, 0x3A, 0x6B)
AZUL_CITACAO = RGBColor(0x2B, 0x4C, 0x7E)
VERDE_ESCURO = RGBColor(0x1E, 0x4D, 0x3B)
VERMELHO_ESCURO = RGBColor(0x7B, 0x1E, 0x26)
TINTA = RGBColor(0x1F, 0x23, 0x28)
CINZA_SUAVE = RGBColor(0x64, 0x6A, 0x73)

HEX_AZUL_BORDA = "C7D4E8"
HEX_VERDE = "1E4D3B"
HEX_VERDE_FUNDO = "F3F8F5"
HEX_VERMELHO = "7B1E26"
HEX_LINHA = "D8DCE3"

FONT_EDITORIAL = "Georgia"
_ID_NUM_RE = re.compile(r"T?(\d+)")


def nome_arquivo_artigo(titulo: str) -> str:
    """Nome amigável do arquivo .docx baixado pelo navegador."""
    return f"Artigo Conscienciológico ({safe_filename(titulo)}).docx"


def caminho_artigo_docx(folder: Path) -> Path:
    """Caminho persistido do .docx do artigo dentro da pasta da pesquisa."""
    return folder / "artigo.docx"


def _set_font_family(style: Any, family: str = FONT_EDITORIAL) -> None:
    style.font.name = family
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        rfonts.set(qn(attr), family)


def _set_paragraph_borders(
    p_or_style: Any,
    *,
    bottom: tuple[str, int, int] | None = None,
    left: tuple[str, int, int] | None = None,
    top: tuple[str, int, int] | None = None,
) -> None:
    """Define bordas XML (`(cor_hex, sz_oitavos_pt, space_pt)`) num parágrafo ou estilo."""
    target = p_or_style._p.get_or_add_pPr() if hasattr(p_or_style, "_p") else p_or_style.element.get_or_add_pPr()
    pbdr = target.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        target.append(pbdr)
    for side, spec in (("top", top), ("left", left), ("bottom", bottom)):
        if spec is None:
            continue
        color_hex, sz, space = spec
        old = pbdr.find(qn(f"w:{side}"))
        if old is not None:
            pbdr.remove(old)
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), str(space))
        el.set(qn("w:color"), color_hex)
        pbdr.append(el)


def _set_paragraph_shading(p_or_style: Any, fill_hex: str) -> None:
    target = p_or_style._p.get_or_add_pPr() if hasattr(p_or_style, "_p") else p_or_style.element.get_or_add_pPr()
    old = target.find(qn("w:shd"))
    if old is not None:
        target.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    target.append(shd)


def _add_page_number_field(run: Any) -> None:
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def _get_or_create_style(styles: Any, name: str, style_type: Any, base_name: str | None = None) -> Any:
    existing = {s.name for s in styles}
    style = styles[name] if name in existing else styles.add_style(name, style_type)
    if base_name and base_name in existing:
        style.base_style = styles[base_name]
    return style


def _configurar_estilos(doc: Any) -> None:
    styles = doc.styles

    # Normal (corpo do artigo)
    normal = styles["Normal"]
    _set_font_family(normal)
    normal.font.size = Pt(11)
    normal.font.color.rgb = TINTA
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.line_spacing = 1.28
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(7.5)

    # Title (Título do artigo — Azul escuro)
    title_st = _get_or_create_style(styles, "Title", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(title_st)
    title_st.font.size = Pt(21)
    title_st.font.bold = True
    title_st.font.color.rgb = AZUL_ESCURO
    title_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    title_st.paragraph_format.line_spacing = 1.15
    title_st.paragraph_format.space_before = Pt(2)
    title_st.paragraph_format.space_after = Pt(3)
    title_st.paragraph_format.keep_with_next = True

    # Subtitle (Especialidade conscienciológica — Vermelho escuro / bordô)
    sub_st = _get_or_create_style(styles, "Subtitle", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(sub_st)
    sub_st.font.size = Pt(12)
    sub_st.font.bold = True
    sub_st.font.italic = True
    sub_st.font.color.rgb = VERMELHO_ESCURO
    sub_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    sub_st.paragraph_format.space_before = Pt(0)
    sub_st.paragraph_format.space_after = Pt(14)
    sub_st.paragraph_format.keep_with_next = True
    _set_paragraph_borders(sub_st, bottom=(HEX_VERMELHO, 10, 6))

    # Heading 1 (Subtítulos de seções temáticas — Azul escuro com filete sutil)
    h1 = _get_or_create_style(styles, "Heading 1", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(h1)
    h1.font.size = Pt(13.5)
    h1.font.bold = True
    h1.font.color.rgb = AZUL_ESCURO
    h1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h1.paragraph_format.line_spacing = 1.2
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(7)
    h1.paragraph_format.keep_with_next = True
    _set_paragraph_borders(h1, bottom=(HEX_AZUL_BORDA, 6, 3))

    # Heading 2 (Seção de Referências do Corpus — Vermelho escuro)
    h2 = _get_or_create_style(styles, "Heading 2", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(h2)
    h2.font.size = Pt(12.5)
    h2.font.bold = True
    h2.font.color.rgb = VERMELHO_ESCURO
    h2.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h2.paragraph_format.space_before = Pt(18)
    h2.paragraph_format.space_after = Pt(7)
    h2.paragraph_format.keep_with_next = True
    _set_paragraph_borders(h2, bottom=(HEX_VERMELHO, 6, 3))

    # Artigo Definologia (Caixa de abertura com borda esquerda Verde escuro)
    def_st = _get_or_create_style(styles, "Artigo Definologia", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(def_st)
    def_st.font.size = Pt(11)
    def_st.font.color.rgb = TINTA
    def_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    def_st.paragraph_format.line_spacing = 1.3
    def_st.paragraph_format.left_indent = Cm(0.35)
    def_st.paragraph_format.right_indent = Cm(0.2)
    def_st.paragraph_format.space_before = Pt(2)
    def_st.paragraph_format.space_after = Pt(12)
    _set_paragraph_borders(def_st, left=(HEX_VERDE, 20, 8))
    _set_paragraph_shading(def_st, HEX_VERDE_FUNDO)

    # Artigo Bibliografia (Recuo deslocado acadêmico)
    bib_st = _get_or_create_style(styles, "Artigo Bibliografia", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(bib_st)
    bib_st.font.size = Pt(10)
    bib_st.font.color.rgb = TINTA
    bib_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    bib_st.paragraph_format.line_spacing = 1.22
    bib_st.paragraph_format.left_indent = Cm(0.8)
    bib_st.paragraph_format.first_line_indent = Cm(-0.8)
    bib_st.paragraph_format.space_after = Pt(4.5)

    # Estilos de caractere para Epígrafe (Verde escuro) e Citação Bibliográfica (Azul)
    ep_st = _get_or_create_style(styles, "Artigo Epigrafe", WD_STYLE_TYPE.CHARACTER)
    _set_font_family(ep_st)
    ep_st.font.bold = True
    ep_st.font.color.rgb = VERDE_ESCURO

    cit_st = _get_or_create_style(styles, "Artigo Citacao", WD_STYLE_TYPE.CHARACTER)
    _set_font_family(cit_st)
    cit_st.font.size = Pt(10)
    cit_st.font.color.rgb = AZUL_CITACAO


def _configurar_pagina_e_cabecalho(doc: Any, titulo: str, especialidade: str) -> None:
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.4)
    sec.bottom_margin = Cm(2.4)
    sec.left_margin = Cm(2.7)
    sec.right_margin = Cm(2.7)
    sec.different_first_page_header_footer = True

    # Cabeçalho a partir da 2ª página
    hdr = sec.header
    hp = hdr.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.paragraph_format.space_after = Pt(4)
    _set_paragraph_borders(hp, bottom=(HEX_LINHA, 4, 3))
    r_title = hp.add_run(titulo)
    r_title.font.name = FONT_EDITORIAL
    r_title.font.size = Pt(8.5)
    r_title.font.bold = True
    r_title.font.color.rgb = AZUL_ESCURO
    if especialidade:
        r_sep = hp.add_run("  •  ")
        r_sep.font.name = FONT_EDITORIAL
        r_sep.font.size = Pt(8.5)
        r_sep.font.color.rgb = CINZA_SUAVE
        r_esp = hp.add_run(especialidade)
        r_esp.font.name = FONT_EDITORIAL
        r_esp.font.size = Pt(8.5)
        r_esp.font.italic = True
        r_esp.font.color.rgb = VERMELHO_ESCURO

    # Rodapé (1ª página e seguintes)
    for footer in (sec.first_page_footer, sec.footer):
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        fp.paragraph_format.space_before = Pt(4)
        _set_paragraph_borders(fp, top=(HEX_LINHA, 4, 3))
        r_left = fp.add_run("Corpus da Conscienciologia  •  Página ")
        r_left.font.name = FONT_EDITORIAL
        r_left.font.size = Pt(8.5)
        r_left.font.color.rgb = CINZA_SUAVE
        r_pg = fp.add_run()
        r_pg.font.name = FONT_EDITORIAL
        r_pg.font.size = Pt(8.5)
        r_pg.font.bold = True
        r_pg.font.color.rgb = AZUL_ESCURO
        _add_page_number_field(r_pg)


def expandir_citacao_grupo(
    raw_group: str,
    bib_map: dict[str, dict[str, str]],
    *,
    num_map: dict[str, int] | None = None,
) -> str:
    """Converte `[T3, T7]` em `(Livro, capítulo, seção, p. X; ...)` ou em `[1, 2]` quando `num_map` é fornecido."""
    ids = [f"T{n}" for n in _ID_NUM_RE.findall(raw_group)]
    if num_map is not None:
        nums: list[int] = []
        for cid in ids:
            rotulo = (bib_map.get(cid) or {}).get("rotulo") or cid
            n = num_map.get(rotulo)
            if n is not None and n not in nums:
                nums.append(n)
        return f"[{', '.join(str(n) for n in nums)}]" if nums else ""
    labels: list[str] = []
    for cid in ids:
        info = bib_map.get(cid)
        rotulo = (info or {}).get("rotulo") or cid
        if rotulo and rotulo not in labels:
            labels.append(rotulo)
    return f"({'; '.join(labels)})" if labels else ""


def _coletar_bibliografia_numerada(
    artigo: dict[str, Any],
    bib_map: dict[str, dict[str, str]],
) -> tuple[dict[str, int], list[tuple[int, dict[str, str]]]]:
    """Atribui números sequenciais `1, 2, 3…` na ordem de primeira aparição no texto do artigo."""
    texts: list[str] = [str((artigo.get("definologia") or {}).get("texto") or "")]
    for sec in artigo.get("secoes") or []:
        for par in sec.get("paragrafos") or []:
            texts.append(str(par.get("texto") or ""))

    num_map: dict[str, int] = {}
    entries: list[tuple[int, dict[str, str]]] = []
    for txt in texts:
        for match in CITE_RE.finditer(txt):
            for n_str in _ID_NUM_RE.findall(match.group(1)):
                cid = f"T{n_str}"
                info = bib_map.get(cid) or {"id": cid, "obra": "", "capitulo": "", "secao": "", "pagina": "", "rotulo": cid}
                rotulo = info.get("rotulo") or cid
                if rotulo not in num_map:
                    seq = len(entries) + 1
                    num_map[rotulo] = seq
                    entries.append((seq, info))
    return num_map, entries


def _render_texto_com_citacoes(
    doc: Any,
    p: Any,
    text: str,
    bib_map: dict[str, dict[str, str]],
    *,
    num_map: dict[str, int] | None = None,
) -> None:
    """Escreve um corpo Markdown preservando itálicos/negritos e formatando cada `[T#]` no estilo `Artigo Citacao`."""
    cit_style = doc.styles["Artigo Citacao"]
    pos = 0
    for match in CITE_RE.finditer(text):
        before = text[pos:match.start()]
        if before:
            for chunk, bold, italic in inline_runs(before):
                run = p.add_run(chunk)
                run.bold = bold
                run.italic = italic
        bib_str = expandir_citacao_grupo(match.group(1), bib_map, num_map=num_map)
        if bib_str:
            prefix_space = "" if (not before or before.endswith((" ", "\u00a0", "("))) else " "
            if prefix_space:
                p.add_run(" ")
            c_run = p.add_run(bib_str)
            c_run.style = cit_style
        pos = match.end()
    tail = text[pos:]
    if tail:
        for chunk, bold, italic in inline_runs(tail):
            run = p.add_run(chunk)
            run.bold = bold
            run.italic = italic


def construir_docx(artigo: dict[str, Any], destino: Path, *, estilo: str | None = None) -> Path:
    """Gera e grava atomicamente o arquivo `.docx` do artigo conscienciológico em `destino`.
    `estilo`: `"bibliografico"` `(Livro, capítulo, seção, página)` ou `"numerado"` `[1]` + Bibliografia numerada."""
    doc = docx.Document()
    _configurar_estilos(doc)

    titulo = str(artigo.get("titulo") or "Artigo Conscienciológico").strip()
    especialidade = str(artigo.get("especialidade") or "Conscienciologia").strip()
    bib_map: dict[str, dict[str, str]] = artigo.get("citacoesBibliografia") or {}
    modo = estilo or str((artigo.get("params") or {}).get("citacaoWord") or "bibliografico")
    numerado = modo == "numerado"
    num_map, bib_numerada = _coletar_bibliografia_numerada(artigo, bib_map) if numerado else (None, [])

    _configurar_pagina_e_cabecalho(doc, titulo, especialidade)

    # Cabeçalho editorial na 1ª página
    p_title = doc.add_paragraph(style="Title")
    p_title.add_run(titulo)

    p_sub = doc.add_paragraph(style="Subtitle")
    p_sub.add_run(especialidade)

    # 1º Parágrafo: Definologia com destaque lateral Verde escuro
    definologia = artigo.get("definologia") or {}
    def_texto = str(definologia.get("texto") or "").strip()
    if def_texto:
        p_def = doc.add_paragraph(style="Artigo Definologia")
        r_def_ep = p_def.add_run("Definologia.")
        r_def_ep.style = doc.styles["Artigo Epigrafe"]
        p_def.add_run(" ")
        _render_texto_com_citacoes(doc, p_def, def_texto, bib_map, num_map=num_map)

    # Seções numeradas e parágrafos epigrafados
    for idx, sec in enumerate(artigo.get("secoes") or [], 1):
        subtitulo = str(sec.get("subtitulo") or "").strip()
        if subtitulo:
            p_h1 = doc.add_paragraph(style="Heading 1")
            r_num = p_h1.add_run(f"{idx}. ")
            r_num.font.color.rgb = VERMELHO_ESCURO
            r_num.bold = True
            p_h1.add_run(subtitulo)

        for par in sec.get("paragrafos") or []:
            epigrafe = str(par.get("epigrafe") or "Síntese").strip().rstrip(".")
            texto = str(par.get("texto") or "").strip()
            if not texto:
                continue
            p_body = doc.add_paragraph(style="Normal")
            r_ep = p_body.add_run(f"{epigrafe}.")
            r_ep.style = doc.styles["Artigo Epigrafe"]
            p_body.add_run(" ")
            _render_texto_com_citacoes(doc, p_body, texto, bib_map, num_map=num_map)

    # Seção final: Bibliografia numerada OU Referências do Corpus por obra
    if numerado and bib_numerada:
        p_ref_head = doc.add_paragraph(style="Heading 2")
        p_ref_head.add_run("Bibliografia")
        for seq, info in bib_numerada:
            p_ref = doc.add_paragraph(style="Artigo Bibliografia")
            r_num = p_ref.add_run(f"{seq}. ")
            r_num.font.color.rgb = AZUL_ESCURO
            r_num.bold = True
            obra = str(info.get("obra") or "").strip()
            resto = [x for x in (info.get("capitulo"), info.get("secao"), info.get("pagina")) if x]
            if obra:
                r_obra = p_ref.add_run(obra)
                r_obra.italic = True
                if resto:
                    p_ref.add_run(f", {', '.join(resto)}.")
                else:
                    p_ref.add_run(".")
            else:
                p_ref.add_run(f"{info.get('rotulo') or ''}.")
    else:
        referencias: list[str] = artigo.get("referencias") or []
        if referencias:
            p_ref_head = doc.add_paragraph(style="Heading 2")
            p_ref_head.add_run("Referências do Corpus")
            for ref_md in referencias:
                p_ref = doc.add_paragraph(style="Artigo Bibliografia")
                r_mark = p_ref.add_run("▪  ")
                r_mark.font.color.rgb = AZUL_ESCURO
                r_mark.bold = True
                for chunk, bold, italic in inline_runs(ref_md):
                    run = p_ref.add_run(chunk)
                    run.bold = bold
                    run.italic = italic

    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_beside(destino)
    try:
        doc.save(str(tmp))
        replace_atomic(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)
    return destino
