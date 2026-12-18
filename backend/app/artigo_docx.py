"""Exportação Word (.docx) dedicada ao Artigo Conscienciológico.

Constrói um documento editorial limpo em fonte `Calibri`, espaçamento entre linhas simples (`1.0`), parágrafos de
texto em `11 pt`, números de citação em sobrescrito com o estilo nativo `Footnote Reference` (sem colchetes) e Styles
reais do Word (`Title`, `Subtitle`, `Heading 1`, `Heading 2`, `Normal`, `Artigo Definologia`, `Artigo Abertura`,
`Artigo Enumeracao`, `Artigo Bibliografia`, `Artigo Bibliografia Trecho`, `Artigo Epigrafe`, `Artigo Citacao` e
`Footnote Reference`):
- Azul escuro (`#1B3A6B`): título principal, subtítulos de seções, quadros comparativos e citações no corpo;
- Vermelho escuro / bordô (`#7B1E26`): especialidade conscienciológica (`Subtitle`), numeração das seções, numeração
  dos itens das enumerações (`1.`..`9.` / `01.`..`NN.`) e cabeçalho das referências;
- Verde escuro (`#1E4D3B`): moldura lateral e rótulos da `Definologia.`, faixas de abertura (`Etimologia.`,
  `Sinonimologia.`, `Antonimologia.`) e epígrafes conscienciológicas (`Palavra-síntese.`) dos parágrafos.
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

from .artigo import formatar_numero_item
from .citations import CITE_RE
from .storage import replace_atomic, temp_beside
from .textutil import inline_runs, norm
from .usage import safe_filename

AZUL_ESCURO = RGBColor(0x1B, 0x3A, 0x6B)
AZUL_CITACAO = RGBColor(0x2B, 0x4C, 0x7E)
VERDE_ESCURO = RGBColor(0x1E, 0x4D, 0x3B)
VERMELHO_ESCURO = RGBColor(0x7B, 0x1E, 0x26)
TINTA = RGBColor(0x1F, 0x23, 0x28)
TINTA_TRECHO = RGBColor(0x3B, 0x40, 0x48)
CINZA_SUAVE = RGBColor(0x64, 0x6A, 0x73)

HEX_AZUL_BORDA = "C7D4E8"
HEX_AZUL_CABECALHO = "EBF1FA"
HEX_CINZA_CELULA = "F6F8FB"
HEX_VERDE = "1E4D3B"
HEX_VERDE_BORDA_SUAVE = "9BBDB0"
HEX_VERDE_FUNDO = "F3F8F5"
HEX_VERMELHO = "7B1E26"
HEX_LINHA = "D8DCE3"

FONT_EDITORIAL = "Calibri"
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
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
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


def _set_cell_shading(cell: Any, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    old = tc_pr.find(qn("w:shd"))
    if old is not None:
        tc_pr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def _set_table_borders(table: Any, color_hex: str = HEX_AZUL_BORDA) -> None:
    tbl_pr = table._tbl.tblPr
    old = tbl_pr.find(qn("w:tblBorders"))
    if old is not None:
        tbl_pr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6" if edge in ("top", "bottom") else "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color_hex)
        borders.append(el)
    tbl_pr.append(borders)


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

    # Normal (corpo do artigo — Calibri 11 pt, espaçamento simples)
    normal = styles["Normal"]
    _set_font_family(normal)
    normal.font.size = Pt(11)
    normal.font.color.rgb = TINTA
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.line_spacing = 1.0
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)

    # Title (Título do artigo — Azul escuro, Calibri, espaçamento simples)
    title_st = _get_or_create_style(styles, "Title", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(title_st)
    title_st.font.size = Pt(20)
    title_st.font.bold = True
    title_st.font.color.rgb = AZUL_ESCURO
    title_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    title_st.paragraph_format.line_spacing = 1.0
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
    sub_st.paragraph_format.line_spacing = 1.0
    sub_st.paragraph_format.space_before = Pt(0)
    sub_st.paragraph_format.space_after = Pt(12)
    sub_st.paragraph_format.keep_with_next = True
    _set_paragraph_borders(sub_st, bottom=(HEX_VERMELHO, 10, 6))

    # Heading 1 (Subtítulos de seções temáticas — Azul escuro com filete sutil)
    h1 = _get_or_create_style(styles, "Heading 1", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(h1)
    h1.font.size = Pt(13.5)
    h1.font.bold = True
    h1.font.color.rgb = AZUL_ESCURO
    h1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h1.paragraph_format.line_spacing = 1.0
    h1.paragraph_format.space_before = Pt(14)
    h1.paragraph_format.space_after = Pt(6)
    h1.paragraph_format.keep_with_next = True
    _set_paragraph_borders(h1, bottom=(HEX_AZUL_BORDA, 6, 3))

    # Heading 2 (Seção de Referências do Corpus / Bibliografia — Vermelho escuro)
    h2 = _get_or_create_style(styles, "Heading 2", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(h2)
    h2.font.size = Pt(12.5)
    h2.font.bold = True
    h2.font.color.rgb = VERMELHO_ESCURO
    h2.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h2.paragraph_format.line_spacing = 1.0
    h2.paragraph_format.space_before = Pt(16)
    h2.paragraph_format.space_after = Pt(6)
    h2.paragraph_format.keep_with_next = True
    _set_paragraph_borders(h2, bottom=(HEX_VERMELHO, 6, 3))

    # Artigo Definologia (Caixa de abertura com borda esquerda Verde escuro — Calibri 11 pt)
    def_st = _get_or_create_style(styles, "Artigo Definologia", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(def_st)
    def_st.font.size = Pt(11)
    def_st.font.color.rgb = TINTA
    def_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    def_st.paragraph_format.line_spacing = 1.0
    def_st.paragraph_format.left_indent = Cm(0.35)
    def_st.paragraph_format.right_indent = Cm(0.2)
    def_st.paragraph_format.space_before = Pt(2)
    def_st.paragraph_format.space_after = Pt(8)
    _set_paragraph_borders(def_st, left=(HEX_VERDE, 20, 8))
    _set_paragraph_shading(def_st, HEX_VERDE_FUNDO)

    # Artigo Abertura (Faixas Etimologia / Sinonimologia / Antonimologia — Calibri 11 pt)
    ab_st = _get_or_create_style(styles, "Artigo Abertura", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(ab_st)
    ab_st.font.size = Pt(11)
    ab_st.font.color.rgb = TINTA
    ab_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    ab_st.paragraph_format.line_spacing = 1.0
    ab_st.paragraph_format.left_indent = Cm(0.35)
    ab_st.paragraph_format.right_indent = Cm(0.2)
    ab_st.paragraph_format.space_before = Pt(0)
    ab_st.paragraph_format.space_after = Pt(5.5)
    _set_paragraph_borders(ab_st, left=(HEX_VERDE_BORDA_SUAVE, 12, 8))

    # Artigo Enumeracao (Itens numerados 1..9 / 01..NN com recuo deslocado — Calibri 11 pt)
    enum_st = _get_or_create_style(styles, "Artigo Enumeracao", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(enum_st)
    enum_st.font.size = Pt(11)
    enum_st.font.color.rgb = TINTA
    enum_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    enum_st.paragraph_format.line_spacing = 1.0
    enum_st.paragraph_format.left_indent = Cm(0.95)
    enum_st.paragraph_format.first_line_indent = Cm(-0.65)
    enum_st.paragraph_format.space_before = Pt(0)
    enum_st.paragraph_format.space_after = Pt(4)

    # Artigo Bibliografia (Recuo deslocado acadêmico — Calibri 10 pt, espaçamento simples)
    bib_st = _get_or_create_style(styles, "Artigo Bibliografia", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(bib_st)
    bib_st.font.size = Pt(10)
    bib_st.font.color.rgb = TINTA
    bib_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    bib_st.paragraph_format.line_spacing = 1.0
    bib_st.paragraph_format.left_indent = Cm(0.8)
    bib_st.paragraph_format.first_line_indent = Cm(-0.8)
    bib_st.paragraph_format.space_before = Pt(0)
    bib_st.paragraph_format.space_after = Pt(4)

    # Artigo Bibliografia Trecho (Parágrafo completo do trecho citado, recuado abaixo — Calibri 9 pt, simples)
    bib_txt_st = _get_or_create_style(styles, "Artigo Bibliografia Trecho", WD_STYLE_TYPE.PARAGRAPH, "Normal")
    _set_font_family(bib_txt_st)
    bib_txt_st.font.size = Pt(9)
    bib_txt_st.font.color.rgb = TINTA_TRECHO
    bib_txt_st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    bib_txt_st.paragraph_format.line_spacing = 1.0
    bib_txt_st.paragraph_format.left_indent = Cm(1.0)
    bib_txt_st.paragraph_format.first_line_indent = Cm(0)
    bib_txt_st.paragraph_format.space_before = Pt(0)
    bib_txt_st.paragraph_format.space_after = Pt(5.5)

    # Estilos de caractere: Epígrafe (Verde escuro), Citação por obra (Azul) e Footnote Reference (Sobrescrito nativo)
    ep_st = _get_or_create_style(styles, "Artigo Epigrafe", WD_STYLE_TYPE.CHARACTER)
    _set_font_family(ep_st)
    ep_st.font.bold = True
    ep_st.font.color.rgb = VERDE_ESCURO

    cit_st = _get_or_create_style(styles, "Artigo Citacao", WD_STYLE_TYPE.CHARACTER)
    _set_font_family(cit_st)
    cit_st.font.size = Pt(10)
    cit_st.font.color.rgb = AZUL_CITACAO

    fn_ref_st = _get_or_create_style(styles, "Footnote Reference", WD_STYLE_TYPE.CHARACTER)
    _set_font_family(fn_ref_st)
    fn_ref_st.font.superscript = True
    fn_ref_st.font.color.rgb = AZUL_CITACAO


def _configurar_pagina_e_cabecalho(doc: Any, titulo: str, especialidade: str) -> None:
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.4)
    sec.bottom_margin = Cm(2.4)
    sec.left_margin = Cm(2.7)
    sec.right_margin = Cm(2.7)
    sec.different_first_page_header_footer = True

    hdr = sec.header
    hp = hdr.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.paragraph_format.line_spacing = 1.0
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

    for footer in (sec.first_page_footer, sec.footer):
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        fp.paragraph_format.line_spacing = 1.0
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
    """Converte `[T3, T7]` em `(Livro, capítulo, seção, p. X; ...)` ou em `1, 2` (sem colchetes) quando `num_map` é fornecido."""
    ids = [f"T{n}" for n in _ID_NUM_RE.findall(raw_group)]
    if num_map is not None:
        nums: list[int] = []
        for cid in ids:
            rotulo = (bib_map.get(cid) or {}).get("rotulo") or cid
            n = num_map.get(rotulo)
            if n is not None and n not in nums:
                nums.append(n)
        return ", ".join(str(n) for n in nums) if nums else ""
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
    """Atribui números sequenciais `1, 2, 3…` na ordem exata de primeira aparição em todo o artigo."""
    texts: list[str] = [str((artigo.get("definologia") or {}).get("texto") or "")]
    for ab in artigo.get("abertura") or []:
        texts.append(str(ab.get("texto") or ""))
    for sec in artigo.get("secoes") or []:
        for par in sec.get("paragrafos") or []:
            texts.append(str(par.get("texto") or ""))
            for it_e in par.get("enumeracao") or []:
                texts.append(str(it_e.get("texto") or ""))
        tb = sec.get("tabela")
        if isinstance(tb, dict):
            for row in tb.get("linhas") or []:
                for col in row.get("colunas") or []:
                    texts.append(str(col or ""))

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
    font_size: Any = None,
) -> None:
    """Escreve um corpo Markdown preservando itálicos/negritos e formatando cada `[T#]` em `Footnote Reference`
    (modo numerado, sobrescrito sem colchetes) ou `Artigo Citacao` (modo por obra)."""
    cit_style = doc.styles["Footnote Reference"] if num_map is not None else doc.styles["Artigo Citacao"]
    pos = 0
    for match in CITE_RE.finditer(text):
        before = text[pos:match.start()]
        bib_str = expandir_citacao_grupo(match.group(1), bib_map, num_map=num_map)
        if num_map is not None and bib_str:
            # Remove espaço solto antes do número sobrescrito para colá-lo à palavra anterior
            before = before.rstrip(" \u00a0")
        if before:
            for chunk, bold, italic in inline_runs(before):
                run = p.add_run(chunk)
                run.bold = bold
                run.italic = italic
                if font_size is not None:
                    run.font.size = font_size
        if bib_str:
            if num_map is None:
                prefix_space = "" if (not before or before.endswith((" ", "\u00a0", "("))) else " "
                if prefix_space:
                    r_sp = p.add_run(" ")
                    if font_size is not None:
                        r_sp.font.size = font_size
            c_run = p.add_run(bib_str)
            c_run.style = cit_style
            if num_map is None and font_size is not None:
                c_run.font.size = Pt(9.2)
        pos = match.end()
    tail = text[pos:]
    if tail:
        for chunk, bold, italic in inline_runs(tail):
            run = p.add_run(chunk)
            run.bold = bold
            run.italic = italic
            if font_size is not None:
                run.font.size = font_size


def _render_quadro_comparativo(
    doc: Any,
    tabela: dict[str, Any],
    bib_map: dict[str, dict[str, str]],
    *,
    num_map: dict[str, int] | None = None,
) -> None:
    """Renderiza um quadro sinótico/comparativo no Word com cabeçalho sombreado, Calibri e espaçamento simples."""
    cabs = [str(c).strip() for c in (tabela.get("cabecalhos") or []) if str(c).strip()]
    linhas = [r for r in (tabela.get("linhas") or []) if isinstance(r, dict)]
    if len(cabs) < 3 or not linhas:
        return

    titulo_tb = str(tabela.get("titulo") or "Quadro Comparativo").strip()
    p_cap = doc.add_paragraph(style="Normal")
    p_cap.paragraph_format.space_before = Pt(8)
    p_cap.paragraph_format.space_after = Pt(4)
    p_cap.paragraph_format.line_spacing = 1.0
    p_cap.paragraph_format.keep_with_next = True
    p_cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r_cap = p_cap.add_run(titulo_tb)
    r_cap.bold = True
    r_cap.font.size = Pt(10.5)
    r_cap.font.color.rgb = AZUL_ESCURO

    tbl = doc.add_table(rows=1, cols=len(cabs))
    _set_table_borders(tbl, HEX_AZUL_BORDA)

    for idx_c, cab_txt in enumerate(cabs):
        cell = tbl.rows[0].cells[idx_c]
        _set_cell_shading(cell, HEX_AZUL_CABECALHO)
        cp = cell.paragraphs[0]
        cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
        cp.paragraph_format.space_before = Pt(3)
        cp.paragraph_format.space_after = Pt(3)
        cp.paragraph_format.line_spacing = 1.0
        rh = cp.add_run(cab_txt)
        rh.font.name = FONT_EDITORIAL
        rh.font.size = Pt(9.5)
        rh.font.bold = True
        rh.font.color.rgb = AZUL_ESCURO

    n_data_cols = len(cabs) - 1
    for row_obj in linhas:
        cells = tbl.add_row().cells
        _set_cell_shading(cells[0], HEX_CINZA_CELULA)
        p0 = cells[0].paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p0.paragraph_format.space_before = Pt(2.5)
        p0.paragraph_format.space_after = Pt(2.5)
        p0.paragraph_format.line_spacing = 1.0
        r_crit = p0.add_run(str(row_obj.get("criterio") or ""))
        r_crit.font.name = FONT_EDITORIAL
        r_crit.font.size = Pt(9.5)
        r_crit.font.bold = True
        r_crit.font.color.rgb = TINTA

        cols = [str(x) for x in (row_obj.get("colunas") or [])]
        for idx_col in range(n_data_cols):
            cp = cells[idx_col + 1].paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            cp.paragraph_format.space_before = Pt(2.5)
            cp.paragraph_format.space_after = Pt(2.5)
            cp.paragraph_format.line_spacing = 1.0
            val_txt = cols[idx_col] if idx_col < len(cols) else "—"
            _render_texto_com_citacoes(doc, cp, val_txt, bib_map, num_map=num_map, font_size=Pt(9.5))

    p_spacer = doc.add_paragraph(style="Normal")
    p_spacer.paragraph_format.space_before = Pt(0)
    p_spacer.paragraph_format.space_after = Pt(5)


def _render_trecho_referencia(doc: Any, texto: str, *, localizador: str = "") -> None:
    """Adiciona parágrafo recuado em Calibri 9 pt com o texto integral do trecho citado na referência."""
    clean_txt = str(texto or "").strip()
    if not clean_txt:
        return
    p_txt = doc.add_paragraph(style="Artigo Bibliografia Trecho")
    if localizador:
        r_loc = p_txt.add_run(f"{localizador}: ")
        r_loc.bold = True
        r_loc.font.color.rgb = AZUL_ESCURO
    for chunk, bold, italic in inline_runs(clean_txt):
        run = p_txt.add_run(chunk)
        run.bold = bold
        run.italic = italic


def construir_docx(
    artigo: dict[str, Any],
    destino: Path,
    *,
    estilo: str | None = None,
    incluir_trechos: bool | None = None,
) -> Path:
    """Gera e grava atomicamente o arquivo `.docx` do artigo conscienciológico em `destino`.
    `estilo`: `"bibliografico"` `(Livro, capítulo, seção, página)` ou `"numerado"` (sobrescrito `Footnote Reference`
    sem colchetes + Bibliografia numerada). `incluir_trechos`: inclui o texto completo dos parágrafos citados em
    Calibri 9 pt recuado logo abaixo de cada entrada da lista de referências."""
    doc = docx.Document()
    _configurar_estilos(doc)

    titulo = str(artigo.get("titulo") or "Artigo Conscienciológico").strip()
    especialidade = str(artigo.get("especialidade") or "Conscienciologia").strip()
    bib_map: dict[str, dict[str, str]] = artigo.get("citacoesBibliografia") or {}
    params = artigo.get("params") or {}
    modo = estilo or str(params.get("citacaoWord") or "bibliografico")
    numerado = modo == "numerado"
    mostrar_trechos = bool(params.get("incluirTrechosRef", True)) if incluir_trechos is None else bool(incluir_trechos)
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
    abertura_items = [a for a in (artigo.get("abertura") or []) if isinstance(a, dict) and str(a.get("texto") or "").strip()]
    if def_texto:
        p_def = doc.add_paragraph(style="Artigo Definologia")
        if abertura_items:
            p_def.paragraph_format.space_after = Pt(5)
        r_def_ep = p_def.add_run("Definologia.")
        r_def_ep.style = doc.styles["Artigo Epigrafe"]
        p_def.add_run(" ")
        _render_texto_com_citacoes(doc, p_def, def_texto, bib_map, num_map=num_map)

    # Faixas complementares da abertura (Etimologia, Sinonimologia, Antonimologia)
    for idx_ab, ab in enumerate(abertura_items):
        rotulo = str(ab.get("rotulo") or "Nota").strip().rstrip(".")
        txt_ab = str(ab.get("texto") or "").strip()
        p_ab = doc.add_paragraph(style="Artigo Abertura")
        if idx_ab == len(abertura_items) - 1:
            p_ab.paragraph_format.space_after = Pt(10)
        r_ab_ep = p_ab.add_run(f"{rotulo}.")
        r_ab_ep.style = doc.styles["Artigo Epigrafe"]
        p_ab.add_run(" ")
        _render_texto_com_citacoes(doc, p_ab, txt_ab, bib_map, num_map=num_map)

    # Seções numeradas, parágrafos curtos epigrafados, enumerações conscienciológicas e quadros comparativos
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
            enum_items = [x for x in (par.get("enumeracao") or []) if isinstance(x, dict) and str(x.get("texto") or "").strip()]
            if not texto and not enum_items:
                continue

            p_body = doc.add_paragraph(style="Normal")
            if enum_items:
                p_body.paragraph_format.space_after = Pt(3)
                p_body.paragraph_format.keep_with_next = True
            r_ep = p_body.add_run(f"{epigrafe}.")
            r_ep.style = doc.styles["Artigo Epigrafe"]
            if texto:
                p_body.add_run(" ")
                _render_texto_com_citacoes(doc, p_body, texto, bib_map, num_map=num_map)

            if enum_items:
                total_e = len(enum_items)
                for e_idx, it_e in enumerate(enum_items, 1):
                    p_enum = doc.add_paragraph(style="Artigo Enumeracao")
                    if e_idx == total_e:
                        p_enum.paragraph_format.space_after = Pt(7)
                    num_lbl = formatar_numero_item(e_idx, total_e)
                    r_enum_num = p_enum.add_run(f"{num_lbl} ")
                    r_enum_num.bold = True
                    r_enum_num.font.color.rgb = VERMELHO_ESCURO

                    tit_e = str(it_e.get("titulo") or f"Item {e_idx}").strip().rstrip(":")
                    sep = " " if tit_e.endswith(("?", "!")) else ": "
                    r_enum_tit = p_enum.add_run(f"{tit_e}{sep}")
                    r_enum_tit.bold = True
                    r_enum_tit.font.color.rgb = TINTA

                    _render_texto_com_citacoes(doc, p_enum, str(it_e.get("texto") or "").strip(), bib_map, num_map=num_map)

        tb = sec.get("tabela")
        if isinstance(tb, dict) and (tb.get("linhas") or []):
            _render_quadro_comparativo(doc, tb, bib_map, num_map=num_map)

    # Seção final: Bibliografia numerada OU Referências do Corpus por obra
    if numerado and bib_numerada:
        p_ref_head = doc.add_paragraph(style="Heading 2")
        p_ref_head.add_run("Bibliografia")
        for seq, info in bib_numerada:
            trecho_txt = str(info.get("texto") or "").strip() if mostrar_trechos else ""
            p_ref = doc.add_paragraph(style="Artigo Bibliografia")
            if trecho_txt:
                p_ref.paragraph_format.space_after = Pt(1.5)
                p_ref.paragraph_format.keep_with_next = True
            r_num = p_ref.add_run(f"{seq}. ")
            r_num.font.color.rgb = AZUL_ESCURO
            r_num.bold = True
            autor = str(info.get("autor") or "").strip()
            ano = str(info.get("ano") or "").strip()
            obra = str(info.get("obra") or "").strip()
            resto = [x for x in (info.get("capitulo"), info.get("secao"), info.get("pagina")) if x]
            if autor:
                p_ref.add_run(f"{autor}. ")
            if obra:
                r_obra = p_ref.add_run(obra)
                r_obra.italic = True
                ano_part = f" ({ano})" if ano else ""
                if resto:
                    p_ref.add_run(f"{ano_part}, {', '.join(resto)}.")
                else:
                    p_ref.add_run(f"{ano_part}.")
            else:
                p_ref.add_run(f"{info.get('rotulo') or ''}.")
            if trecho_txt:
                _render_trecho_referencia(doc, trecho_txt)
    else:
        referencias: list[str] = artigo.get("referencias") or []
        if referencias:
            p_ref_head = doc.add_paragraph(style="Heading 2")
            p_ref_head.add_run("Referências do Corpus")

            # Agrupa trechos citados por obra (na ordem das citações do artigo) quando `mostrar_trechos` está ativo
            trechos_por_obra: dict[str, list[dict[str, str]]] = {}
            if mostrar_trechos:
                seen_obra_txt: set[tuple[str, str]] = set()
                for cid in artigo.get("citacoes") or list(bib_map):
                    info = bib_map.get(cid)
                    if not info:
                        continue
                    obra_k = norm(str(info.get("obra") or ""))
                    txt_c = str(info.get("texto") or "").strip()
                    if not obra_k or not txt_c:
                        continue
                    dedup_key = (obra_k, txt_c)
                    if dedup_key in seen_obra_txt:
                        continue
                    seen_obra_txt.add(dedup_key)
                    trechos_por_obra.setdefault(obra_k, []).append(info)

            for ref_md in referencias:
                # Extrai o nome da obra em itálico (`*Obra*`) para vincular seus trechos citados
                m_obra = re.search(r"\*([^*]+)\*", ref_md)
                obra_key = norm(m_obra.group(1)) if m_obra else ""
                trechos_obra = trechos_por_obra.get(obra_key) or [] if mostrar_trechos else []

                p_ref = doc.add_paragraph(style="Artigo Bibliografia")
                if trechos_obra:
                    p_ref.paragraph_format.space_after = Pt(1.5)
                    p_ref.paragraph_format.keep_with_next = True
                r_mark = p_ref.add_run("▪  ")
                r_mark.font.color.rgb = AZUL_ESCURO
                r_mark.bold = True
                for chunk, bold, italic in inline_runs(ref_md):
                    run = p_ref.add_run(chunk)
                    run.bold = bold
                    run.italic = italic

                for info_t in trechos_obra:
                    loc = ", ".join(x for x in (info_t.get("capitulo"), info_t.get("secao"), info_t.get("pagina")) if x)
                    _render_trecho_referencia(doc, str(info_t.get("texto") or ""), localizador=loc)

    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_beside(destino)
    try:
        doc.save(str(tmp))
        replace_atomic(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)
    return destino
