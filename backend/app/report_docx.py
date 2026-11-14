"""Gera o "Caderno de Estudos" a partir do template Word fornecido.

O template é aberto como base: estilos (Title, Heading 1–2, List Paragraph), cabeçalhos
com STYLEREF/PAGE, margens e as propriedades de seção são preservados; o corpo de
exemplo é removido e reconstruído com os resultados da pesquisa.

Estrutura (a do template): o termo em Title na capa; cada aba do app (e cada obra da
busca léxica) começa numa seção nova, com o título em Heading 1 e 3 linhas em branco;
as seções e os títulos dos itens de cada obra vão em Heading 2, com 2 linhas em branco
antes. O cabeçalho do template repete o Heading 1 corrente e o número da página.
"""
from __future__ import annotations

import copy
import json
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .config import active_template
from .neology import def_chronology, split_etymology
from .prompts import MODULE_ORDER, legacy_modules
from .citations import CITE_RE
from .storage import replace_atomic, temp_beside
from .textutil import inline_runs, norm

log = logging.getLogger("deepresearch.report_docx")

BLUE = RGBColor(0x00, 0x70, 0xC0)
GRAY = RGBColor(0x80, 0x80, 0x80)
SMALL = Pt(9)
META = Pt(8)
BULLET_SEP = "  •  "

COSMO_LABELS = {
    "definicao_editorial": "Definição Editorial",
    "definicao_lexicografica": "Definição Lexicográfica",
    "etimologia": "Etimologia",
    "sinonimia": "Sinonímia",
    "sinonimologia": "Sinonimologia",
    "analogias": "Analogias",  # pesquisas antigas (um módulo só)
    "analogias_campos": "Especialidades Conscienciológicas",
    "analogias_parafatos": "Parafatos e Fenômenos Correlatos",
    "analogias_atributos": "Atributos Conscienciais e Posturas",
    "analogias_antagonicos": "Antonimologia",
    "termos_associados": "Termos Associados",
    "desambiguacao": "Desambiguação",
    "especialidades": "Relações Interdisciplinares",
    "traducao": "Tradução",
    "cognatos": "Cognatos",
}


class Report:
    def __init__(self, template: Path | None = None) -> None:
        self.doc = docx.Document(str(template or active_template()))
        body = self.doc.element.body
        paragraphs = list(body.iterchildren(qn("w:p")))
        # Propriedades das seções do template: a 1ª é a capa; as do conteúdo vêm da 1ª seção com cabeçalho
        # próprio (o STYLEREF do Heading 1 e a página). O parágrafo que as carrega no template não é copiado:
        # ele pode ter estilo de título e entraria vazio no sumário.
        props = [p.find("./" + qn("w:pPr") + "/" + qn("w:sectPr")) for p in paragraphs]
        props = [copy.deepcopy(x) for x in props if x is not None]
        final = body.find(qn("w:sectPr"))
        if final is not None:
            props.append(copy.deepcopy(final))
        self.cover_props = props[0] if len(props) > 1 else None
        self.block_props = next((x for x in props[1:] if x.find(qn("w:headerReference")) is not None),
                                props[-1] if len(props) > 1 else None)
        if final is not None and self.block_props is not None:
            # a última seção do documento (o fim do corpo) também recebe o cabeçalho do conteúdo
            for child in list(final):
                final.remove(child)
            for child in self.block_props:
                final.append(copy.deepcopy(child))
        # Formatação de item de lista (estatística) do template.
        self.list_ppr = None
        for p in paragraphs:
            ppr = p.find(qn("w:pPr"))
            if ppr is not None and ppr.find(qn("w:numPr")) is not None:
                self.list_ppr = copy.deepcopy(ppr)
                break
        for child in list(body):
            if child.tag != qn("w:sectPr"):
                body.remove(child)
        self._enable_update_fields()

    # -- primitivas --------------------------------------------------------
    def par(self, style: str | None = None, align=None):
        p = self.doc.add_paragraph(style=style) if style else self.doc.add_paragraph()
        if align is not None:
            p.alignment = align
        return p

    def blank(self, n: int = 1) -> None:
        for _ in range(n):
            self.doc.add_paragraph()

    def heading(self, text: str, level: int):
        p = self.par(f"Heading {level}")
        self.md_runs(p, text)
        return p

    def title(self, text: str):
        """O termo na capa: estilo Title do template (sem ele, Heading 1)."""
        names = {s.name for s in self.doc.styles}
        p = self.par("Title" if "Title" in names else "Heading 1")
        self.md_runs(p, text)
        return p

    def subhead(self, text: str):
        """Subtítulo dentro de uma seção (negrito azul, preso ao parágrafo seguinte), fora do sumário."""
        p = self.par()
        p.paragraph_format.keep_with_next = True
        self.run(p, text, bold=True, size=Pt(10.5), color=BLUE)
        return p

    def trim(self) -> None:
        """Tira as linhas em branco do fim do corpo (o espaçamento entre blocos é posto por quem monta)."""
        body = self.doc.element.body
        while True:
            last = body[-1]
            if last.tag == qn("w:sectPr"):
                last = last.getprevious()
            if (last is None or last.tag != qn("w:p") or "".join(last.itertext()).strip()
                    or last.find(".//" + qn("w:drawing")) is not None or last.find(".//" + qn("w:br")) is not None
                    or last.find(".//" + qn("w:fldChar")) is not None
                    or last.find("./" + qn("w:pPr") + "/" + qn("w:sectPr")) is not None):
                return
            body.remove(last)

    def run(self, p, text: str, *, bold=False, italic=False, size=None, color=None, superscript=False):
        r = p.add_run(text)
        if bold:
            r.bold = True
        if italic:
            r.italic = True
        if superscript:
            r.font.superscript = True
        if size:
            r.font.size = size
        if color is not None:
            r.font.color.rgb = color
        return r

    def md_runs(self, p, text: str, *, size=None, color=None, lead_color=None, base_bold=False):
        """Markdown inline → runs. `lead_color` pinta o primeiro trecho em negrito (título do verbete)."""
        first_bold_done = False
        pos = 0
        pieces: list[tuple[str, bool]] = []  # (texto, é citação [T#])
        for m in CITE_RE.finditer(text):
            pieces += [(text[pos:m.start()], False), (m.group(1), True)]
            pos = m.end()
        pieces.append((text[pos:], False))
        for piece, is_cite in pieces:
            if is_cite:  # [T3, T7] → sobrescrito «3,7»; a lista "Trechos Citados" no fim traz cada um
                self.run(p, piece.replace(" ", "").replace("T", ""), size=Pt(6), color=BLUE, superscript=True)
                continue
            for chunk, bold, italic in inline_runs(piece):
                col = color
                if lead_color is not None and bold and not first_bold_done:
                    col = lead_color
                if not bold and chunk.strip():
                    first_bold_done = True
                self.run(p, chunk, bold=bold or base_bold, italic=italic, size=size, color=col)

    def section_break(self, cover: bool = False) -> None:
        """Fecha a seção corrente (a capa ou um bloco): o que vem depois começa em página nova."""
        props = self.cover_props if cover else self.block_props
        if props is None:
            self.par().add_run().add_break(WD_BREAK.PAGE)
            return
        p = self.par()
        p._p.get_or_add_pPr().append(copy.deepcopy(props))

    def list_item(self, label: str, value: str):
        p = self.par("List Paragraph")
        if self.list_ppr is not None:
            old = p._p.find(qn("w:pPr"))
            if old is not None:
                p._p.remove(old)
            p._p.insert(0, copy.deepcopy(self.list_ppr))
        self.run(p, label, bold=True, size=SMALL)
        self.run(p, value, size=SMALL)
        return p

    def toc(self) -> None:
        p = self.par("TOC 1") if "TOC 1" in [s.name for s in self.doc.styles] else self.par()
        r = p.add_run()
        for tag, attrs, text in (
            ("w:fldChar", {"w:fldCharType": "begin"}, None),
            ("w:instrText", {"xml:space": "preserve"}, ' TOC \\o "1-2" \\h \\z \\u '),
            ("w:fldChar", {"w:fldCharType": "separate"}, None),
        ):
            el = OxmlElement(tag)
            for k, v in attrs.items():
                el.set(qn(k), v)
            if text:
                el.text = text
            r._r.append(el)
        hint = p.add_run("Sumário — será atualizado ao abrir o documento (ou clique com o botão direito › Atualizar campo).")
        hint.italic = True
        hint.font.size = SMALL
        hint.font.color.rgb = GRAY
        end = OxmlElement("w:fldChar")
        end.set(qn("w:fldCharType"), "end")
        p.add_run()._r.append(end)

    def _enable_update_fields(self) -> None:
        settings = self.doc.settings.element
        el = settings.find(qn("w:updateFields"))
        if el is None:
            el = OxmlElement("w:updateFields")
            settings.append(el)
        el.set(qn("w:val"), "true")

    # -- blocos ----------------------------------------------------------
    def label_value(self, label: str, value: str, *, italic_value=False) -> None:
        p = self.par()
        self.run(p, f"{label}: ", bold=True, size=SMALL)
        self.run(p, value, italic=italic_value, size=SMALL)

    def label_only(self, label: str) -> None:
        p = self.par()
        self.run(p, f"{label}:", bold=True, size=SMALL)

    def markdown_block(self, text: str, size=SMALL) -> None:
        """Markdown de bloco simples (títulos ###, listas, linhas numeradas) → parágrafos."""
        for raw in (text or "").splitlines():
            line = raw.rstrip()
            if not line.strip():
                continue
            m = re.match(r"^\s*#{1,6}\s+(.*)$", line)
            if m:
                p = self.par()
                p.paragraph_format.space_before = Pt(4)
                self.md_runs(p, m.group(1), size=size, base_bold=True, color=BLUE)
                continue
            m = re.match(r"^(\s*)[-*•]\s+(.*)$", line)
            if m:
                p = self.par()
                p.paragraph_format.left_indent = Pt(12 + 6 * (len(m.group(1)) // 2))
                p.paragraph_format.first_line_indent = Pt(-8)
                self.run(p, "• ", size=size)
                self.md_runs(p, m.group(2), size=size)
                continue
            p = self.par()
            self.md_runs(p, line.strip(), size=size)

    def corpus_paragraph(self, text: str, *, lead_color=None, space=None) -> None:
        """Parágrafo do corpus; ' | ' separa itens de lista internos e '\\n' separa linhas de transcrição."""
        if " | " in text:
            parts, indent, size = [x.strip() for x in text.split(" | ")], Pt(14), SMALL
        else:
            parts, indent, size = [x.strip() for x in text.split("\n") if x.strip()], None, None
        p = self.par()
        if space is not None:
            p.paragraph_format.space_before = space
        if parts[0] == "[…]":
            self.run(p, "[…]", color=GRAY)
        else:
            self.md_runs(p, parts[0], lead_color=lead_color)
        for item in parts[1:]:
            q = self.par()
            if indent:
                q.paragraph_format.left_indent = indent
            if item == "[…]":
                self.run(q, "[…]", size=size, color=GRAY)
            else:
                self.md_runs(q, item, size=size)

    def meta_line(self, parts: list[str]):
        p = self.par()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(2)
        self.run(p, BULLET_SEP.join(x for x in parts if x), size=META, color=GRAY)
        return p

    def save(self, path: Path) -> None:
        """Grava num temporário e troca: o .docx nunca fica pela metade. Com o Word aberto nele, a troca
        levanta PermissionError (como a gravação direta fazia)."""
        path = Path(path)
        tmp = temp_beside(path)
        try:
            self.doc.save(str(tmp))
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        replace_atomic(tmp, path)


def _meta_parts(source: str, title: str, meta: list[dict[str, str]], extra: list[str] | None = None) -> list[str]:
    parts = [source]
    if title:
        parts.append(re.sub(r"\*+", "", title))
    parts += [f"{m['label']} {m['value']}" if m["label"] in ("Pág.", "Nº", "§") else f"{m['label']}: {m['value']}"
              for m in meta]
    return parts + (extra or [])


def _graph_section(rep: Report, graph: dict[str, Any], png: Path) -> None:
    """Imagem do grafo + temas com seus termos e descrições (o título vem de quem chama)."""
    from .graph_image import TONES

    meta = graph.get("meta") or {}
    root_aliases = next((n.get("aliases") or [] for n in graph.get("nodes") or [] if n.get("level") == 0), [])
    cap = rep.par()
    rep.run(
        cap,
        f"Termos do corpus relacionados a «{graph.get('term')}»: anel interno com os mais associados, anel externo "
        f"com os vizinhos destes; ligações curvas indicam coocorrência entre termos. "
        f"{len(graph.get('nodes') or [])} termos · {len(graph.get('links') or [])} ligações · "
        f"{meta.get('paragraphs', 0)} parágrafos analisados."
        + (f" Sinônimos do termo central, fundidos nele: {', '.join(root_aliases)}." if root_aliases else "")
        + " Termos sinônimos entre si aparecem uma única vez, com as variantes indicadas por «também».",
        italic=True, size=SMALL, color=GRAY,
    )
    pic = rep.par(align=WD_ALIGN_PARAGRAPH.CENTER)
    pic.add_run().add_picture(str(png), width=Cm(15))

    nodes = [n for n in graph.get("nodes") or [] if (n.get("level") or 0) > 0]
    for c in graph.get("clusters") or []:
        members = sorted((n for n in nodes if n.get("cluster") == c["id"]),
                         key=lambda n: (n.get("level") or 0, -(n.get("degree") or 0)))
        if not members:
            continue
        rep.blank()
        h = rep.par()
        rep.run(h, f"● {c['name']}", bold=True, size=Pt(10),
                color=RGBColor.from_string(TONES[c["id"] % len(TONES)][0].lstrip("#").upper()))
        if c.get("description"):
            rep.run(h, f"  —  {c['description']}", italic=True, size=SMALL, color=GRAY)
        for n in members:
            q = rep.par()
            q.paragraph_format.left_indent = Pt(12)
            rep.run(q, n["label"], bold=True, size=SMALL)
            if n.get("aliases"):
                rep.run(q, f" (também: {', '.join(n['aliases'])})", italic=True, size=SMALL)
            if n.get("description"):
                rep.run(q, f" — {n['description']}", size=SMALL)
            stats = [f"{n['corpusTotal']} no corpus" if n.get("corpusTotal") else "",
                     f"{n.get('degree') or 0} conexões"]
            rep.run(q, "  (" + " · ".join(x for x in stats if x) + ")", size=META, color=GRAY)


def _display_term(snapshot: dict[str, Any]) -> str:
    res = snapshot.get("result") or {}
    defin = res.get("definologia") or {}
    gl = res.get("glossary") or {}
    entry = gl.get("matchedTerm") or ""
    # o nome da entrada do glossário só vale quando é o próprio termo (outra grafia)
    term = defin.get("verbete") or (entry if norm(entry) == norm(snapshot["term"]) else "") or snapshot["term"]
    return term[:1].upper() + term[1:]


def _concept_block(rep: "Report", snapshot: dict[str, Any], res: dict[str, Any], term: str) -> None:
    """Um conceito no caderno: definologia, síntese conceitual e Terminologia."""
    # O termo no corpus -----------------------------------------------------
    rep.heading(f"{term} no Corpus da Conscienciologia", 2)
    rep.blank()

    rep.subhead("Definologia Conscienciológica")
    defin = res.get("definologia")
    if defin:
        rep.label_value("Verbete", defin.get("verbete") or term)
        if defin.get("especialidade"):
            rep.label_value("Especialidade", defin["especialidade"])
        if defin.get("tema"):
            rep.label_value("Tema", defin["tema"])
        if defin.get("autor"):
            rep.label_value("Autor", defin["autor"], italic_value=True)
        if defin.get("numero"):
            rep.label_value("Número", str(defin["numero"]))
        if defin.get("data"):
            rep.label_value("Data", defin["data"])
        rep.blank()
        rep.label_only("Definição Literal")
        p = rep.par()
        rep.md_runs(p, f"«{defin['text']}»", size=SMALL)
        rep.blank()
        rep.label_value("Fonte", defin.get("fonte") or "Enciclopédia da Conscienciologia")  # depois da definição
    else:
        _one_definition(rep, res, "Não há verbete homônimo na Enciclopédia da Conscienciologia.", SMALL)
    rep.blank(2)

    if res.get("dossie"):
        rep.subhead("Síntese Conceitual")
        if res.get("dossieComposite"):  # expressão composta: o leitor sabe de onde veio a definição
            p = rep.par()
            rep.run(p, res["dossieComposite"]["note"], italic=True, size=SMALL, color=GRAY)
            rep.blank()
        rep.markdown_block(bold_relation_types(res["dossie"]))
        rep.blank(2)
    elif res.get("dossieNote"):
        rep.subhead("Síntese Conceitual")
        p = rep.par()
        rep.run(p, res["dossieNote"], italic=True, size=SMALL, color=GRAY)
        rep.blank(2)

    rep.subhead("Terminologia")
    rep.label_value("Termo de busca", f" {snapshot['term']}")
    if snapshot.get("query") and snapshot["query"] != snapshot["term"]:
        rep.label_value("Expressão léxica", f" {snapshot['query']}")
    # a Terminologia é análise linguística: a Definologia (corpus) fica só no começo do conceito
    modules = legacy_modules(res.get("modules") or {})
    order = list(MODULE_ORDER)
    if modules.get("analogias") and not any(k in modules for k in order if k.startswith("analogias_")):
        order.insert(order.index("analogias_campos"), "analogias")  # pesquisa antiga: bloco único
    for key in order:
        if key.startswith("analogias_") and key not in modules and "analogias" in order:
            continue
        if key == "definicao_editorial" and defin:
            continue  # a Definologia da Enciclopédia tem prioridade e já abre o conceito
        if key in ("definicao_lexicografica", "sinonimologia") and key not in modules:
            continue  # pesquisas anteriores à 1.4.56
        rep.blank()
        rep.label_only(COSMO_LABELS[key])
        mod = modules.get(key) or {}
        if mod.get("content"):
            rep.markdown_block(mod["content"])
        elif mod.get("note"):  # seção não redigida por falta de evidência
            p = rep.par()
            rep.run(p, mod["note"], italic=True, size=SMALL, color=GRAY)
            _render_editorial(rep, mod)
        else:
            p = rep.par()
            rep.run(p, f"(indisponível{': ' + mod['error'] if mod.get('error') else ''})", italic=True, size=SMALL, color=GRAY)


def _terms_block(rep: "Report", part: dict[str, Any]) -> None:
    """Pesquisa só da relação: a Terminologia de um conceito (as seções que leem só a palavra)."""
    term = part["term"][:1].upper() + part["term"][1:]
    rep.heading(f"{term}: Terminologia", 2)
    modules = part.get("modules") or {}
    for key in MODULE_ORDER:
        mod = modules.get(key) or {}
        if not mod.get("content"):
            continue
        rep.blank()
        rep.label_only(COSMO_LABELS[key])
        rep.markdown_block(mod["content"])


def _shade(cell, fill: str) -> None:
    pr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), fill)
    pr.append(sh)


def _borders(table, color: str = "D5DAE3") -> None:
    pr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "4")
        e.set(qn("w:space"), "0")
        e.set(qn("w:color"), color)
        b.append(e)
    pr.append(b)


def _comparison_table(rep: "Report", parts: list[str], table: dict[str, Any]) -> None:
    """Tabela comparativa: critério na 1ª coluna, um conceito por coluna."""
    p = rep.par()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.keep_with_next = True
    rep.run(p, table["titulo"], bold=True, size=SMALL, color=BLUE)
    t = rep.doc.add_table(rows=1, cols=len(parts) + 1)
    _borders(t)
    heads = ["Critério", *parts]
    for i, text in enumerate(heads):
        c = t.rows[0].cells[i]
        _shade(c, "E8EEF7")
        cp = c.paragraphs[0]
        rep.run(cp, text[:1].upper() + text[1:], bold=True, size=SMALL)
    for row in table["linhas"]:
        cells = t.add_row().cells
        _shade(cells[0], "F5F7FA")
        rep.run(cells[0].paragraphs[0], row["criterio"], bold=True, size=SMALL)
        for i, text in enumerate(row["celulas"]):
            rep.md_runs(cells[i + 1].paragraphs[0], text, size=SMALL)
    rep.blank()


def _relation_block(rep: "Report", parts: list[str], relation: dict[str, Any]) -> None:
    """Consulta com vários conceitos: a relação entre eles, a partir dos parágrafos em que aparecem juntos."""
    rep.heading("Relação entre " + " e ".join(parts), 2)
    rep.blank()
    if relation.get("totalFound"):
        p = rep.par()
        rep.run(p, f"{relation['totalFound']} parágrafos reúnem os conceitos", size=SMALL, color=GRAY)
    if relation.get("dossie"):
        rep.blank()
        rep.markdown_block(relation["dossie"])
    else:
        p = rep.par()
        rep.run(p, relation.get("dossieNote") or relation.get("error") or "(indisponível)", italic=True, size=SMALL, color=GRAY)
    for tb in relation.get("tabelas") or []:
        _comparison_table(rep, parts, tb)


def _focus_block(rep: "Report", focus: dict[str, Any]) -> None:
    """O card «Foco da pesquisa»: a intenção da consulta e a resposta pelo corpus."""
    rep.heading("Foco da Pesquisa", 2)
    rep.blank()
    p = rep.par()
    rep.run(p, focus.get("intencao") or "", italic=True, size=SMALL, color=GRAY)
    rep.blank()
    rep.markdown_block(focus.get("content") or "")


def orchestration_lines(orch: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(aba, o que ela estudou, por quê) de cada instrução do orquestrador, na ordem das abas."""
    from .orchestrator import TAB_LABELS, TABS

    out = []
    for key in TABS:
        t = (orch.get("abas") or {}).get(key) or {}
        what = (", ".join(t.get("termos") or []) or t.get("objetivo") or t.get("consulta") or t.get("foco")
                or ", ".join(t.get("prioridades") or []) or "")
        scope = t.get("escopo") or ""
        line = f"{scope}: {what}" if scope and what else scope or what
        out.append((TAB_LABELS[key], line + (" (diretor)" if t.get("origem") == "diretor" else ""), t.get("porque") or ""))
    return out


def _orchestration_block(rep: "Report", orch: dict[str, Any]) -> None:
    """O card «Como a pesquisa foi organizada»: o que cada aba estudou, e se foi o diretor de IA ou a tabela."""
    rep.heading("Como a Pesquisa foi Organizada", 2)
    rep.blank()
    p = rep.par()
    src = (f"Diretor de IA ({orch.get('modelo') or 'gpt-6.1-sol'}) sobre a tabela de regras" if orch.get("fonte") == "diretor"
           else "Tabela de regras do orquestrador")
    rep.run(p, src + (f" — {orch['erro']}" if orch.get("erro") else "") + ".", italic=True, size=SMALL, color=GRAY)
    for label, what, why in orchestration_lines(orch):
        rep.label_value(label, what)
        if why:
            q = rep.par()
            rep.run(q, why, italic=True, size=SMALL, color=GRAY)


# -- Caderno: seções escolhidas pelo usuário, na ordem dele ----------------------------------------------
# Cada seção tem um id estável (o que a aba Caderno guarda em `caderno.sections`), um rótulo e a aba do app
# a que pertence. No .docx, cada aba (e cada obra da busca léxica) é um bloco: seção nova do Word, título em
# Heading 1. As seções com quantidade ajustável trazem `count` (o padrão, o que a pesquisa guardou e o máximo).

GROUP_COLORS = {
    "sintese": "B5553A",    # Visão geral
    "selecoes": "9A6A12",   # verbetes e pensatas
    "explorar": "4553A3",   # Thesaurus, Termos Associados, grafo
    "relatorio": "2F7C72",  # uso e custo
}
TAB_LABELS = {
    "geral": "Visão geral", "dossie": "Dossiê", "aprof": "Compreensão", "inter": "Interrelações", "cosmo": "Terminologia",
    "neo": "Neologia", "sist": "Sistematização", "lexica": "Busca léxica", "lexexp": "Léxica expandida",
    "semantica": "Busca semântica", "citados": "Trechos citados", "verbetes": "Verbetes", "pensatas": "Pensatas",
    "thesaurus": "Thesaurus", "grafo": "Grafos", "relatorio": "Relatório", "base": "Canônica",
}
# título (Heading 1) do bloco de cada aba no .docx; na léxica (e na léxica expandida), o bloco é a obra
BLOCK_TITLES = {
    "geral": "Visão Geral", "dossie": "Dossiê", "aprof": "Compreensão", "inter": "Interrelações", "cosmo": "Terminologia",
    "neo": "Neologia", "sist": "Sistematização", "lexexp": "Léxica Expandida", "semantica": "Busca Semântica",
    "citados": "Trechos Citados", "verbetes": "Verbetes Sugeridos", "pensatas": "Pensatas Selecionadas",
    "thesaurus": "Thesaurus", "grafo": "Grafo Relacional", "relatorio": "Relatório da Pesquisa", "base": "Canônica",
}
# blocos de uma seção só: o conteúdo vem logo abaixo do Heading 1, sem Heading 2
SOLO_TABS = {"lexica", "lexexp", "semantica", "citados", "verbetes", "pensatas", "grafo", "relatorio", "base"}
SIST_KINDS = {"definicao": "Definição", "descricao": "Descrição", "orientacao": "Orientação"}
# Dossiê (1.4.224): as seções na ordem de leitura. Compreensão (antes, Aprofundamento): a Definologia e os cards
# especializados, na ordem do app (aplicar, do intrafísico ao extrafísico › delimitar); ampliar fica na Interrelações.
DOSSIE_ORDER = ("definicao", "atributos", "contextos", "relacoes", "distincoes", "outro")
APROF_BEFORE = {
    "distincoes": ("desambiguacao",),
}
APROF_AFTER = {
    "contextos": ("analogias_atributos", "analogias_parafatos"),
}
# Neologia (1.4.135): a palavra dentro do corpus, na ordem do app; a Sinonimologia e a Antonimologia vieram da
# Compreensão, os Termos Associados do Thesaurus
NEO_MODULES = ("sinonimologia", "analogias_antagonicos")
# Interrelações, como no app: os campos e as especialidades (as Relações conceituais ficam no Dossiê, 1.4.224)
INTER_MODULES = ("analogias_campos", "especialidades")
APROF_MODULES = tuple(k for d in (APROF_BEFORE, APROF_AFTER) for keys in d.values() for k in keys) + INTER_MODULES + NEO_MODULES
STEP_LABELS = {
    "dossie": "Dossiê", "associados": "Termos Associados", "neologia": "Neologia (etimologia)", "relacao": "Relação entre os conceitos",
    "tabelas": "Tabelas comparativas", "semantica": "Busca semântica (expansão)", "outros": "Outras chamadas",
    "decisoes": "Decisions API (notas e conferências)", "grafo": "Grafo relacional",
}
EFFORT_PT = {"none": "nenhum", "low": "baixo", "medium": "médio", "high": "alto"}
SEARCH_PT = {"lexical": "léxica", "semantic": "semântica", "hybrid": "híbrida (léxica e semântica)"}


def _dossie_parts(text: str) -> list[tuple[str, str]]:
    """O dossiê em seções (### Título): [(título, corpo)]. Texto antes do primeiro título vira «Abertura»."""
    out: list[tuple[str, list[str]]] = []
    for line in (text or "").splitlines():
        m = re.match(r"^\s*#{1,6}\s+(.*)$", line)
        if m:
            out.append((m.group(1).strip().strip("*"), []))
        elif line.strip():
            if not out:
                out.append(("Abertura", []))
            out[-1][1].append(line)
    return [(t, "\n".join(body)) for t, body in out]


def _dossie_kind(title: str) -> str:
    """O tipo da seção do dossiê pelo título (o mesmo critério da aba Compreensão)."""
    t = unicodedata.normalize("NFD", title).encode("ascii", "ignore").decode().lower()
    if "definic" in t:
        return "definicao"
    if "caracter" in t or "atribut" in t:
        return "atributos"
    if "contexto" in t or "uso" in t:
        return "contextos"
    if "relac" in t:
        return "relacoes"
    if "distinc" in t or "confund" in t:
        return "distincoes"
    return "outro"


def catalog(snapshot: dict[str, Any], folder: Path | None = None) -> list[dict[str, Any]]:
    """As seções que esta pesquisa realmente tem, na ordem padrão do caderno."""
    res = snapshot.get("result") or {}
    items: list[dict[str, Any]] = []

    def add(sid: str, label: str, tab: str, hint: str = "", count: tuple[int, int, int] | None = None) -> None:
        it = {"id": sid, "label": label, "tab": tab, "tabLabel": TAB_LABELS[tab], "hint": hint}
        if count and count[2] > 0:
            it["count"] = {"default": max(1, min(count[0], count[2])), "available": count[1], "total": count[2]}
        items.append(it)

    add("sumario", "Sumário", "geral", "índice automático do Word")
    multi = res.get("multi") or {}
    lexical = res.get("lexical") or {}

    def panorama() -> None:  # a Visão geral do app: a estatística das fontes
        if lexical.get("sources") or lexical.get("zeroSources"):
            add("panorama", "Estatística das Fontes", "geral", f"{lexical.get('totalFound', 0)} parágrafos")
        elif lexical.get("skipped") and _sem_by_source(res):  # só semântica: os trechos dela por obra
            add("panorama", "Estatística das Fontes", "geral",
                f"{sum(n for _l, n in _sem_by_source(res))} trechos da busca semântica")

    orch = res.get("orchestration") or {}
    if orch.get("tipo") not in (None, "conceito"):  # o que cada aba estudou, quando a leitura da consulta muda algo
        add("orquestracao", "Como a Pesquisa foi Organizada", "geral", "diretor de IA" if orch.get("fonte") == "diretor" else "tabela")
    if multi.get("parts"):
        panorama()
        if multi.get("mode") == "each":
            for i, part in enumerate(res.get("parts") or []):
                add(f"parte:{i}", f"{part['term']}: definologia, síntese e Terminologia", "aprof")
        else:  # só a relação: de cada conceito, a Terminologia (a partir da 1.4.70)
            for i, part in enumerate(res.get("parts") or []):
                if any((m or {}).get("content") for m in (part.get("modules") or {}).values()):
                    add(f"termos:{i}", f"{part['term']}: Terminologia", "aprof")
        add("relacao", "Relação entre " + " e ".join(multi["parts"]), "aprof",
            "com as tabelas comparativas" if (res.get("relation") or {}).get("tabelas") else "")
        pair_v = (res.get("relation") or {}).get("pairVerbetes") or []
        if pair_v:
            add("rel:verbetes", "Verbetes cujo título reúne os conceitos", "inter", f"{len(pair_v)} verbetes")
        if multi.get("mode") == "each":
            for i, part in enumerate(res.get("parts") or []):
                for sec in (part.get("sistematizacao") or {}).get("sections") or []:
                    if sec.get("items") or sec.get("error"):
                        n_it = len(sec.get("items") or [])
                        add(f"sist:{i}:{sec['key']}", f"{part['term']}: {sec['label']}", "sist",
                            f"{n_it} itens" if n_it else "erro")
    else:
        panorama()
        focus = res.get("focus") or {}
        if focus.get("content"):  # a resposta ao foco da consulta (área, contexto, pergunta), logo após a visão geral
            add("foco", "Foco da Pesquisa", "geral", focus.get("recorte") or "")
        # 1.4.224: o Dossiê é um bloco próprio, logo após a Visão geral, com todas as seções (a Definição nuclear
        # também); antes, ele ia repartido entre a Compreensão e as Interrelações
        modules = legacy_modules(res.get("modules") or {})
        if not res.get("dossie") and res.get("dossieNote"):
            add("dossie", "Síntese Conceitual", "dossie", "aviso: sem evidência")
        parts = _dossie_parts(res.get("dossie") or "")
        for kind in DOSSIE_ORDER:
            for i, (title, _body) in enumerate(parts):
                if _dossie_kind(title) == kind:
                    add(f"dossie:{i}", title, "dossie", "dossiê")
        # a Definologia (o verbete) abre a Compreensão, como no app, seguida dos cards especializados
        add("definologia", "Definologia Conscienciológica", "aprof")

        def mod_items(keys: tuple[str, ...], tab: str = "aprof") -> None:
            for key in keys:
                mod = modules.get(key) or {}
                if mod.get("content") or mod.get("note"):
                    add(f"mod:{key}", COSMO_LABELS[key], tab)

        for kind in DOSSIE_ORDER:
            mod_items(APROF_BEFORE.get(kind, ()))
            mod_items(APROF_AFTER.get(kind, ()))
        if modules.get("analogias", {}).get("content"):  # pesquisa antiga: bloco único
            add("mod:analogias", COSMO_LABELS["analogias"], "aprof")
        mod_items(INTER_MODULES, "inter")
        for key in MODULE_ORDER:
            if key in APROF_MODULES or key == "termos_associados":
                continue
            if key == "definicao_editorial" and res.get("definologia"):
                continue
            mod = modules.get(key) or {}
            if mod.get("content") or mod.get("note"):
                add(f"mod:{key}", COSMO_LABELS.get(key, key), "cosmo")
        neo = res.get("neologia") or {}
        if neo.get("definitions"):
            add("neo:definicoes", "Definologia Conscienciológica: os trechos do corpus", "neo",
                f"{len(neo['definitions'])} definições")
        if split_etymology((neo.get("etymology") or {}).get("content") or "")[0]:
            add("neo:etimologia", "Etimologia Conscienciológica", "neo")
        if neo.get("chronology"):
            add("neo:cronologia", "Cronologia do Termo", "neo", f"{len(neo['chronology'])} obras")
        dcr = neo.get("defChronology") or def_chronology(neo.get("definitions") or [])  # antes da 1.4.144: pelas do card
        if dcr:
            add("neo:defcrono", "Cronologia das Definições", "neo", f"{len(dcr)} obras")
        mod_items(NEO_MODULES, "neo")
        if (neo.get("locutions") or {}).get("total"):
            add("neo:locucoes", "Locuções Conscienciológicas", "neo", f"{neo['locutions']['total']} locuções")
        if neo.get("derived"):
            add("neo:derivados", "Neologismos Derivados", "neo", f"{len(neo['derived'])} formas")
        if len(neo.get("spellings") or []) > 1:
            add("neo:formas", "Formas, Grafias e Siglas", "neo", f"{len(neo['spellings'])} formas")
        assoc = modules.get("termos_associados") or {}
        if assoc.get("content"):
            n = len(_assoc_lines(assoc))
            add("mod:termos_associados", "Termos Associados", "neo", "", (20, n, n))
        for sec in (res.get("sistematizacao") or {}).get("sections") or []:
            if sec.get("items") or sec.get("error"):
                n_it = len(sec.get("items") or [])
                add(f"sist:{sec['key']}", sec["label"], "sist", f"{n_it} itens" if n_it else "erro")
    for s in lexical.get("sources") or []:
        shown, stored = len(s.get("items") or []), len(s.get("items") or []) + len(s.get("more") or [])
        add(f"lex:{s['indexId']}", s["label"], "lexica", f"{s.get('total', shown)} parágrafos na obra",
            (shown, stored, stored))  # 1.4.197: só os guardados pela pesquisa (sem busca extra no corpus)
    for s in lexical.get("alsoRead") or []:
        shown, stored = len(s.get("items") or []), len(s.get("items") or []) + len(s.get("more") or [])
        add(f"lexexp:{s['indexId']}", s["label"], "lexexp", f"{s.get('total', shown)} parágrafos expandidos",
            (shown, stored, stored))
    sem = res.get("semantic") or {}
    if sem.get("items"):
        n = len(sem["items"]) + len(sem.get("more") or [])
        add("semantica", "Busca Semântica", "semantica", f"{n} trechos guardados", (len(sem["items"]), n, n))
    if res.get("citations"):
        add("citados", "Trechos Citados", "citados", f"{len(res['citations'])} trechos")
    for key, label in (("verbetes", "Verbetes Sugeridos"), ("pensatas", "Pensatas Selecionadas")):
        if res.get(key):
            n = len(res[key]) + len(res.get(key + "More") or [])
            add(key, label, key, f"{n} guardados", (len(res[key]), n, n))
    concepts = [c for c in ((res.get("thesaurus") or {}).get("expand") or {}).get("concepts") or [] if c.get("known")]
    if concepts:
        n = max(len((c.get("relations") or {}).get("related") or []) for c in concepts)
        add("thesaurus", "Formas e Termos Relacionados", "thesaurus", "termos que andam com o conceito" if n else "",
            (n, n, n) if n else None)
    if folder is not None and (folder / "graph.png").is_file() and (folder / "graph.json").is_file():
        add("grafo", "Grafo Relacional", "grafo", "imagem e temas")
    bases = _canon_bases(res)
    if bases:
        add("base", "Canônica", "base", f"{sum(len(b['items']) for _, b in bases)} trechos lidos pelos cards")
    if res.get("llm"):
        add("relatorio", "Relatório da Pesquisa", "relatorio", "tempo, tokens e custo")
    return items


def _assoc_lines(mod: dict[str, Any]) -> list[str]:
    """Termos Associados: os itens numerados (os descritos pela IA e, depois, os candidatos seguintes)."""
    lines = [x.strip() for x in f"{mod.get('content') or ''}\n{mod.get('contentMore') or ''}".splitlines()]
    return [x for x in lines if re.match(r"^\**\s*\d", x)]


def resolve_count(info: dict[str, Any] | None, value: Any) -> int | None:
    """Quantidade de uma seção no .docx: a escolhida na aba Caderno («all» = todos) ou o padrão."""
    if not info:
        return None
    if value == "all":
        return int(info["total"])
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return min(value, int(info["total"]))
    return int(info["default"])


def _cover(rep: Report, snapshot: dict[str, Any], term: str) -> None:
    """Abertura: o termo, a data do caderno e os dados gerais da pesquisa, em lista."""
    from datetime import datetime

    res = snapshot.get("result") or {}
    st = snapshot.get("settings") or {}
    comp_effort = st.get("compEffort") or st.get("dossieEffort") or ""  # pesquisas antigas: o dos cards de raciocínio
    rep.title(term)
    p = rep.par()
    rep.run(p, "CADERNO DE ESTUDOS · COSMOVISÃO", bold=True, size=Pt(8), color=RGBColor.from_string(GROUP_COLORS["sintese"]))
    rep.blank()
    created = snapshot.get("createdAt") or ""
    try:
        created = datetime.fromisoformat(created).strftime("%d/%m/%Y, %H:%M")
    except ValueError:
        pass
    lexical = res.get("lexical") or {}
    sources = [s["label"] for s in lexical.get("sources") or []]
    llm = res.get("llm") or {}
    multi = res.get("multi") or {}
    rows = [
        ("Termo de entrada", snapshot.get("term") or term),
        ("Consulta léxica", lexical.get("query") or snapshot.get("query") or ""),
        ("Conceitos", " e ".join(multi["parts"]) + (" (cada um e a relação)" if multi.get("mode") == "each" else " (só a relação)"))
        if multi.get("parts") else None,
        ("Pesquisa feita em", created),
        ("Caderno gerado em", datetime.now().strftime("%d/%m/%Y, %H:%M")),
        ("Tipo de pesquisa", SEARCH_PT.get(st.get("searchType") or "", st.get("searchType") or "")),
        ("Modelo e raciocínio", f"{', '.join(llm.get('models') or [st.get('model') or ''])} · "
                                f"{EFFORT_PT.get(st.get('effort') or '', st.get('effort') or '')}, compreensão "
                                f"{EFFORT_PT.get(comp_effort, comp_effort)}"),
        ("Obras com achados", f"{len(sources)}: " + "; ".join(sources) if sources else "—"),
        ("Parágrafos encontrados", str(lexical.get("totalFound", 0))),
    ]
    for row in rows:  # em lista (marcadores), não em quadro
        if row and row[1]:
            rep.list_item(f"{row[0]}: ", row[1])
    rep.blank(2)


def _render_definologia(rep: Report, res: dict[str, Any], term: str) -> None:
    defin = res.get("definologia")
    if defin:
        for label, key in (("Verbete", "verbete"), ("Especialidade", "especialidade"),
                           ("Tema", "tema"), ("Autor", "autor"), ("Número", "numero"), ("Data", "data")):
            if defin.get(key):
                rep.label_value(label, str(defin[key]), italic_value=key == "autor")
        rep.blank()
        p = rep.par()
        rep.md_runs(p, f"«{defin['text']}»")
        if defin.get("fonte"):  # a fonte vem depois da definição
            rep.blank()
            rep.label_value("Fonte", str(defin["fonte"]))
        return
    _one_definition(rep, res, f"Não há verbete homônimo de «{term}» na Enciclopédia da Conscienciologia.")


_REL_TYPE = re.compile(r"(?m)^(\s*-\s*\*\*[^*\n]+\*\*\s*)([^*\n—–,.;:]{2,40}?)\s+([—–])\s+")


def bold_relation_types(text: str) -> str:
    """Relações conceituais gravadas antes da 1.4.60 («- **Termo:** veículo/instrumento — …»): o tipo da relação em
    negrito, como nas novas. Só na seção Relações conceituais; um começo de até 4 palavras antes do travessão."""

    def fix(m: re.Match[str]) -> str:
        return f"{m[1]}**{m[2].strip()}** {m[3]} " if len(m[2].split()) <= 4 else m[0]

    chunks = re.split(r"(?m)^(?=#{1,6}\s)", text or "")
    if len(chunks) == 1:  # o corpo de uma seção só (o chamador já sabe que é a das relações)
        return _REL_TYPE.sub(fix, chunks[0])
    return "".join(_REL_TYPE.sub(fix, c) if _dossie_kind(c.split("\n", 1)[0].lstrip("# ")) == "relacoes" else c
                   for c in chunks)


def _one_definition(rep: Report, res: dict[str, Any], no_verbete: str, size: Any = None) -> None:
    """Sem verbete, uma definição só: a principal do glossário ou, sem ele, o parágrafo do corpus que melhor
    define o termo (sentido pelo corpus)."""
    gl = res.get("glossary") or {}
    # pesquisas antigas não têm `primary`: vale o texto da entrada
    prim = gl.get("primary") or ({"text": gl["context"], "source": gl.get("source") or ""} if gl.get("context") else None)
    p = rep.par()
    if prim:
        rep.run(p, "Fonte: ", bold=True, size=SMALL)
        rep.run(p, prim.get("citation") or prim.get("source") or "Glossário da Conscienciologia", size=SMALL)
        rep.md_runs(rep.par(), f"«{prim['text']}»", size=size)
        return
    rep.run(p, no_verbete, italic=True, size=SMALL, color=GRAY)
    items = (res.get("corpusSense") or {}).get("items") or []
    if not items:
        rep.blank()
        rep.run(rep.par(), "Não foi encontrada definição literal no corpus.", italic=True, size=SMALL, color=GRAY)
        return
    it = items[0]
    rep.blank()
    rep.label_only("Definição pelo Corpus")
    rep.md_runs(rep.par(), f"«{it['text']}»", size=SMALL)
    where = " · ".join(x for x in (it.get("source"), it.get("title"), it.get("page") and f"p. {it['page']}") if x)
    rep.run(rep.par(), where, size=META, color=GRAY)


def _render_editorial(rep: Report, mod: dict[str, Any]) -> None:
    """Card sem base: a interpretação editorial, uma linha em branco abaixo do aviso."""
    if mod.get("editorial"):
        rep.blank()
        rep.run(rep.par(), "Interpretação editorial:", bold=True, italic=True, size=SMALL)  # como a «Definição editorial»
        rep.markdown_block(mod["editorial"])


def _neo_where(x: dict[str, Any]) -> str:
    return " · ".join(v for v in (x.get("source"), x.get("title") if x.get("title") != x.get("source") else "",
                                  f"nº {x['number']}" if x.get("number") else "", f"p. {x['page']}" if x.get("page") else "",
                                  x.get("date") or "") if v)


def _render_neo(rep: Report, what: str, neo: dict[str, Any]) -> None:
    """Os cards da aba Neologia: definições do corpus, etimologia, cronologia do termo, locuções e derivados."""
    if what == "definicoes":
        for i, d in enumerate(neo.get("definitions") or [], 1):
            text = re.sub(r"^\s*\*\*(Definição|Definologia)\.?\*\*\s*\.?\s*", "", d.get("text") or "")
            rep.markdown_block(f"**{i:02d}.** {text}" + (f" [{d['cid']}]" if d.get("cid") else ""))
            p = rep.par()
            rep.run(p, ("verbete da Enciclopédia · " if d.get("verbete") else "formulação por traço · " if d.get("trait") else "")
                    + _neo_where(d), italic=True,
                    size=META, color=GRAY)
    elif what == "etimologia":
        etym = split_etymology((neo.get("etymology") or {}).get("content") or "")[0]
        if etym:
            rep.markdown_block(etym)
    elif what in ("cronologia", "defcrono"):  # a ordem do card: o registro mais antigo e a lista das obras
        dc = what == "defcrono"
        rows = (neo.get("defChronology") or def_chronology(neo.get("definitions") or [])) if dc else neo.get("chronology") or []
        oldest = next((r for r in rows if r.get("year")), None)
        if oldest:
            rep.label_only("A definição mais antiga nas obras indexadas" if dc else "O registro mais antigo nas obras indexadas")
            raw = oldest.get("text") or ""
            if raw:
                text = re.sub(r"^\s*\*\*(Definição|Definologia)\.?\*\*\s*\.?\s*", "", raw) if dc else raw
                rep.markdown_block(text + (f" [{oldest['cid']}]" if oldest.get("cid") else ""))
            else:  # 1.4.197 (ADR 0001): o primeiro parágrafo fora da canônica vem sem o texto (só obra, ano e total)
                rep.markdown_block("*O primeiro parágrafo desta obra não está na base canônica.*")
            p = rep.par()
            rep.run(p, _neo_where(oldest) + (f" · texto da {oldest['edition']}" if oldest.get("edition") else ""),
                    italic=True, size=META, color=GRAY)
        if rows:
            rep.label_only("Nas obras, pela 1ª publicação (" + ("parágrafos que definem o termo)" if dc else "parágrafos com o termo)"))
        for i, r in enumerate(rows, 1):
            ed = f" (no corpus: {r['edition']})" if r.get("edition") else ""
            n = (f"{r['docs']} {'definição' if r['docs'] == 1 else 'definições'}" if dc
                 else f"{r['docs']} {'parágrafo' if r['docs'] == 1 else 'parágrafos'}")
            rep.markdown_block(f"**{i:02d}.** {r.get('year') or 's/ano'} · {r['source']}{ed}: {n}"
                               + (f" [{r['cid']}]" if r.get("cid") else ""))
        p = rep.par()
        rep.run(p, "Ordem pela 1ª edição de cada obra; o texto é o da edição que está no corpus. A primeira ocorrência "
                   "é a primeira entre as obras indexadas.", italic=True, size=META, color=GRAY)
    elif what == "locucoes":
        for g in (neo.get("locutions") or {}).get("groups") or []:
            rep.label_only(g["label"])
            for x in g["items"]:
                _neo_row(rep, x["form"], "", x.get("gloss") or "expressão " + ", ".join(_NEO_VIA[v] for v in x["via"]),
                         x.get("docs") or 0)
    elif what == "derivados":
        for d in neo.get("derived") or []:
            how = f"{_NEO_KIND.get(d['kind'], d['kind'])}" + (f" ({'-'.join(d['prefixes'])}-)" if d.get("prefixes")
                                                              else f" (-{d['suffix']})" if d.get("suffix") else "")
            _neo_row(rep, d.get("term") or d["form"], f" (desde {d['year']})" if d.get("year") else "",
                     d.get("gloss") or how, d.get("docs") or 0)
    elif what == "formas":
        for f in neo.get("spellings") or []:
            _neo_row(rep, f["form"], "", f.get("gloss") or _NEO_SPELL.get(f["kind"], f["kind"]), f.get("docs") or 0)


_NEO_VIA = {"verbete": "da Fatologia do verbete", "tesauro": "do Thesaurus", "corpus": "repetida nos trechos"}
_NEO_KIND = {"prefixo": "derivado por prefixo", "sufixo": "derivado por sufixo", "composto": "composto"}
_NEO_SPELL = {"termo": "o próprio termo", "flexão": "flexão do termo", "sigla": "sigla", "expansão": "forma por extenso"}


def _neo_row(rep: Report, head: str, extra: str, gloss: str, docs: int) -> None:
    """Um item das listas da Neologia: o termo em negrito, a frase e quantos trechos dos encontrados o trazem."""
    gloss = gloss.strip().rstrip(".")
    gloss = gloss[:1].lower() + gloss[1:]
    n = f" ({docs} {'trecho' if docs == 1 else 'trechos'})" if docs else " (só no verbete)"
    rep.markdown_block(f"- **{head}**{extra}: {gloss}.{n}")


def _render_module(rep: Report, mod: dict[str, Any]) -> None:
    if mod.get("content"):
        rep.markdown_block(mod["content"])
    else:
        p = rep.par()
        rep.run(p, mod.get("note") or f"(indisponível{': ' + mod['error'] if mod.get('error') else ''})",
                italic=True, size=SMALL, color=GRAY)
        if mod.get("note"):
            _render_editorial(rep, mod)


def _sem_by_source(res: dict[str, Any]) -> list[tuple[str, int]]:
    """Trechos aprovados da busca semântica (a lista e a reserva) por obra, da que tem mais à que tem menos."""
    sem = res.get("semantic") or {}
    by: dict[str, int] = {}
    for it in [*(sem.get("items") or []), *(sem.get("more") or [])]:
        by[it.get("source") or it.get("indexId") or "?"] = by.get(it.get("source") or it.get("indexId") or "?", 0) + 1
    return sorted(by.items(), key=lambda x: (-x[1], x[0]))


def _render_panorama(rep: Report, res: dict[str, Any], listed: dict[str, int]) -> None:
    lexical = res.get("lexical") or {}
    if lexical.get("skipped"):  # só semântica: não há lista léxica, e a estatística é a dos trechos semânticos
        by = _sem_by_source(res)
        for label, n in by:
            rep.list_item(label, f": {n}")
        p = rep.par()
        p.paragraph_format.space_before = Pt(6)
        rep.run(p, "Total: ", bold=True, size=SMALL)
        rep.run(p, f"{sum(n for _l, n in by)} trechos da busca semântica em {len(by)} obras", size=SMALL)
        lit = lexical.get("literal")
        if lit:
            q = rep.par()
            rep.run(q, "Com o termo literal: ", bold=True, size=SMALL)
            rep.run(q, f"{lit.get('totalFound', 0)} parágrafos, lidos pela base canônica (sem lista: a busca era só "
                       "semântica)", size=SMALL)
        return
    sources = lexical.get("sources") or []
    for s in sources:
        n = listed.get(s["indexId"], s["shown"])
        shown = f"  (listados: {n})" if n < s["total"] else ""
        rep.list_item(s["label"], f": {s['total']}{shown}")
    zero = lexical.get("zeroSources") or []
    for z in zero:
        rep.list_item(z["label"], ": 0")
    p = rep.par()
    p.paragraph_format.space_before = Pt(6)
    rep.run(p, "Total: ", bold=True, size=SMALL)
    rep.run(p, f"{lexical.get('totalFound', 0)} parágrafos em {len(sources)} obras"
                  + (f" (de {len(sources) + len(zero)} selecionadas)" if zero else ""), size=SMALL)
    sem = res.get("semantic") or {}
    if sem.get("items") is not None and not sem.get("skipped"):  # a semântica não rodou: nada a contar
        q = rep.par()
        rep.run(q, "Busca semântica: ", bold=True, size=SMALL)
        rep.run(q, f"{len(sem.get('items') or [])} trechos inéditos de maior similaridade", size=SMALL)


def _lex_items(res: dict[str, Any], settings: dict[str, Any], s: dict[str, Any], n: int) -> list[dict[str, Any]]:
    """Os `n` parágrafos da obra no caderno: os guardados pela pesquisa (exibidos e reserva, na ordem da nota), como a
    aba Busca léxica os mostra. 1.4.197 (ADR 0001): sem busca extra no MainServer (antes, completava a obra com
    parágrafos sem nota que a pesquisa nunca leu)."""
    stored = sorted([*(s.get("items") or []), *(s.get("more") or [])], key=lambda it: it.get("rank") or 0)
    out = stored[:n]
    if settings.get("displayOrder", "source") == "source":
        out.sort(key=lambda it: it["row"])
    return out


def _render_source(rep: Report, s: dict[str, Any], items: list[dict[str, Any]]) -> None:
    """Uma obra da busca léxica: o título de cada item (verbete, capítulo, argumento) em Heading 2; no Léxico de
    Ortopensatas, as pensatas seguidas, com o verbete de abertura em azul."""
    is_lo = s.get("code") == "LO"
    last_title = None
    for it in items:
        title = it.get("title") or ""
        arg = next((m["value"] for m in it["meta"] if m["key"] == "argumento"), "")
        heading = f"{title} ({arg})" if arg else title
        if not is_lo and heading and heading != last_title:
            if last_title is not None:
                rep.trim()
                rep.blank(2)
            rep.heading(heading, 2)
            rep.blank()
            last_title = heading
        rep.corpus_paragraph(it["text"], lead_color=BLUE if is_lo else None, space=Pt(6) if is_lo else None)
        extra = ["(parágrafo resumido aos itens com o termo)"] if it.get("trimmed") else []
        meta = rep.meta_line(_meta_parts(s["label"], "" if not is_lo and heading else title,
                                         [m for m in it["meta"] if m["key"] != "argumento"], extra))
        if is_lo:
            meta.paragraph_format.space_after = Pt(6)
        else:
            rep.blank()


def _render_semantic(rep: Report, res: dict[str, Any], n: int | None) -> None:
    sem = res.get("semantic") or {}
    p = rep.par()
    rep.run(p, "Trechos das obras selecionadas que tratam do conceito sem conter o termo literal, ordenados pela relevância "
               "(nota da IA combinada à similaridade semântica). Foram descartados os trechos já presentes nas listas "
               "da busca léxica e os que apenas tangenciam o tema.", italic=True, size=SMALL, color=GRAY)
    rep.blank()
    pool = [*(sem.get("items") or []), *(sem.get("more") or [])]
    for i, it in enumerate(pool[:n or len(sem.get("items") or [])], start=1):
        p = rep.par()
        rep.run(p, f"{i:02d}. ", bold=True, color=BLUE)
        rep.md_runs(p, it["text"].split(" | ")[0])
        for extra in it["text"].split(" | ")[1:]:
            q = rep.par()
            q.paragraph_format.left_indent = Pt(14)
            rep.md_runs(q, extra, size=SMALL)
        rep.meta_line(_meta_parts(it["source"], it.get("title") or "", it.get("meta") or [],
                                  [f"Similaridade {it['score']:.3f}"]))
        rep.blank()


def _render_cited(rep: Report, res: dict[str, Any]) -> None:
    p = rep.par()
    rep.run(p, "Parágrafos do corpus que sustentam as afirmações das seções geradas pela IA, na numeração "
               "das citações (ex.: 3) usadas no texto.", italic=True, size=SMALL, color=GRAY)
    rep.blank()
    for c in res.get("citations") or []:
        p = rep.par()
        rep.run(p, f"{c['id'].removeprefix('T')}. ", bold=True, color=BLUE)
        rep.md_runs(p, c.get("text") or "")
        if c.get("trimmed"):
            rep.run(p, " […]", color=GRAY)
        loc = [f"Pág. {c['page']}" if c.get("page") else "", f"Nº {c['number']}" if c.get("number") else ""]
        rep.meta_line([c.get("source") or "", c.get("title") or ""] + loc)
        rep.blank()


ASPECT_PT = {"definicao": "definição", "caracteristicas": "características", "contextos": "contextos",
             "relacoes": "relações", "contrapontos": "contrapontos", "fenomenos": "fenômenos", "atributos": "atributos"}
VIA_PT = {"verbete": "verbete (fixo)", "glossary": "glossário literal (fixo)", "thesaurus": "forma do Thesaurus",
          "semantic": "busca semântica"}


def _canon_bases(res: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """[(conceito, base canônica)]: a da pesquisa ou a de cada conceito e, na relação, a que ela leu."""
    if (res.get("canon") or {}).get("items"):
        return [("", res["canon"])]
    rel = (res.get("relation") or {}).get("canon") or {}
    return ([(rel.get("term") or "", rel)] if rel.get("items") else []) + [
        (p["term"], p["canon"]) for p in res.get("parts") or [] if (p.get("canon") or {}).get("items")]


def _render_canon(rep: Report, res: dict[str, Any]) -> None:
    """Apêndice: todos os trechos que os cards leram, com a nota da IA; os citados no texto vêm marcados."""
    cited = {c["id"] for c in res.get("citations") or []}
    for term, base in _canon_bases(res):
        st = base.get("stats") or {}
        if term:
            rep.heading(term[:1].upper() + term[1:], 2)
            rep.blank()
        # pesquisas antigas: nota mínima de 1 a 5; as novas, corte da nota contínua de 0 a 10
        rule = f"corte da nota {base['cut']} de 10" if "cut" in base else f"nota mínima {base.get('minLevel', 3)} de 5"
        p = rep.par()
        if base.get("kind") == "relation" and "cut" in base:
            rep.run(p, f"Os {len(base['items'])} trechos que a relação leu, entre {st.get('candidates', 0)} parágrafos "
                       "avaliados pela IA (cada conceito buscado com as suas formas do Thesaurus): o verbete de cada "
                       f"conceito (fixo), {st.get('definitions', 0)} de definição e características de cada um e "
                       f"{st.get('relation', 0)} sobre a relação, com {rule} e um mínimo por obra. * = citado no texto.",
                    italic=True, size=SMALL, color=GRAY)
            for n, q in enumerate(base.get("questions") or [], start=1):  # as perguntas do Orquestrador
                ids = [x["id"].removeprefix("T") for x in base["items"] if q["key"] in (x.get("blocks") or [])]
                p = rep.par()
                rep.run(p, f"Pergunta {n}: ", bold=True, size=SMALL)
                rep.run(p, f"{q['text']} — " + (f"trechos {', '.join(ids)}" if ids else "nenhum trecho a responde"),
                        size=SMALL)
        elif base.get("kind") == "relation":
            rep.run(p, f"Os {len(base['items'])} trechos que a relação leu: os parágrafos que reúnem os conceitos com "
                       f"maior nota da IA (o quanto mostram a relação), entre {st.get('candidates', 0)} avaliados, sem "
                       "corte de nota e com um mínimo por obra. Os verbetes cujo título reúne os conceitos entram "
                       "fixos, primeiro. * = citado no texto.", italic=True, size=SMALL, color=GRAY)
        else:
            rep.run(p, f"Os {len(base['items'])} trechos que a síntese e as seções sobre o conceito leram, escolhidos entre "
                   f"{st.get('candidates', 0)} parágrafos avaliados pela IA ({rule}; "
                   f"{st.get('belowMin', 0)} abaixo dela e {st.get('duplicates', 0)} repetidos ficaram de fora). "
                   "O verbete e as definições literais do glossário entram fixos, primeiro; depois, as fórmulas "
                   f"curtas «{base.get('term') or term}: …», com qualquer nota. * = citado no texto.",
                italic=True, size=SMALL, color=GRAY)
        rep.blank()
        for x in base["items"]:
            p = rep.par()
            rep.run(p, f"{x['id'].removeprefix('T')}{'*' if x['id'] in cited else ''}. ", bold=True, color=BLUE)
            rep.md_runs(p, x.get("text") or "")
            if x.get("trimmed"):
                rep.run(p, " […]", color=GRAY)
            loc = [f"Pág. {x['page']}" if x.get("page") else "", f"Nº {x['number']}" if x.get("number") else ""]
            info = [f"nota {x['level']}/5" if x.get("level") else "", ASPECT_PT.get(x.get("aspect") or "", ""),
                    VIA_PT.get(x.get("via") or "", ""), "fórmula" if x.get("formula") else ""]
            rep.meta_line([x.get("source") or "", x.get("title") or ""] + loc + info)
            rep.blank()


def _shown(res: dict[str, Any], key: str, n: int | None) -> list[dict[str, Any]]:
    """A vitrine (verbetes ou pensatas) com os `n` primeiros, a reserva do «Mostrar mais» incluída."""
    pool = [*(res.get(key) or []), *(res.get(key + "More") or [])]
    return pool[:n or len(res.get(key) or [])]


def _render_entries(rep: Report, res: dict[str, Any], n: int | None = None) -> None:
    color = RGBColor.from_string(GROUP_COLORS["selecoes"])
    for i, v in enumerate(_shown(res, "verbetes", n), start=1):
        p = rep.par()
        p.paragraph_format.keep_with_next = True
        rep.run(p, f"{i:02d}. ", bold=True, color=color)
        rep.run(p, v.get("title") or "", bold=True, size=Pt(11))
        rep.meta_line([v.get("area") and f"Especialidade: {v['area']}", v.get("theme") and f"Tema: {v['theme']}",
                       v.get("author") and f"Autor: {v['author']}", v.get("number") and f"Nº {v['number']}", v.get("date") or ""])
        if v.get("definition"):
            q = rep.par()
            rep.md_runs(q, v["definition"], size=SMALL)
        if v.get("link"):
            q = rep.par()
            rep.run(q, v["link"], size=META, color=GRAY)
        rep.blank()


def _render_thoughts(rep: Report, res: dict[str, Any], n: int | None = None) -> None:
    color = RGBColor.from_string(GROUP_COLORS["selecoes"])
    for i, t in enumerate(_shown(res, "pensatas", n), start=1):
        p = rep.par()
        rep.run(p, f"{i:02d}. ", bold=True, color=color)
        rep.md_runs(p, t.get("text") or "")
        rep.meta_line(["Léxico de Ortopensatas", t.get("title") or "", t.get("page") and f"Pág. {t['page']}",
                       t.get("number") and f"Nº {t['number']}"])
        rep.blank()


THESAURUS_KINDS = {
    "exact": "Mesmo termo", "expansion": "Sigla e forma por extenso", "alias": "Nomes alternativos", "variant": "Variantes",
    "prefixed": "Com prefixo", "synonym": "Sinônimos", "related": "Possivelmente relacionados", "compound": "Cunhagens compostas",
}


def _render_thesaurus(rep: Report, res: dict[str, Any], n: int | None = None) -> None:
    concepts = [c for c in ((res.get("thesaurus") or {}).get("expand") or {}).get("concepts") or [] if c.get("known")]
    color = RGBColor.from_string(GROUP_COLORS["explorar"])
    for c in concepts:
        if len(concepts) > 1:
            rep.subhead(c["term"])
        p = rep.par()
        rep.run(p, "Formas de uso", bold=True, size=Pt(10), color=color)
        for layer in c.get("layers") or []:
            forms = sorted(layer.get("forms") or [], key=lambda f: -(f.get("docs") or 0))
            if not forms:
                continue
            q = rep.par()
            q.paragraph_format.left_indent = Pt(12)
            rep.run(q, f"{THESAURUS_KINDS.get(layer['kind'], layer['kind'])}: ", bold=True, size=SMALL)
            rep.run(q, ", ".join(f"{f['form']} ({f.get('docs') or 0})" for f in forms), size=SMALL)
        related = (c.get("relations") or {}).get("related") or []
        if related:
            rep.blank()
            p = rep.par()
            rep.run(p, f"Termos que andam com {c['term']}", bold=True, size=Pt(10), color=color)
            q = rep.par()
            q.paragraph_format.left_indent = Pt(12)
            rep.run(q, " · ".join(f"{r.get('display') or r['term']} ({r.get('together', 0)})" for r in related[:n or 80]), size=SMALL)
            note = rep.par()
            rep.run(note, "Entre parênteses: parágrafos em que o termo aparece junto com o conceito.", italic=True, size=META, color=GRAY)
        rep.blank()


def _render_assoc(rep: Report, mod: dict[str, Any], n: int | None) -> None:
    """Termos Associados: os `n` primeiros (os descritos pela IA e, depois, os candidatos seguintes) e as notas."""
    notes = [x for x in (mod.get("content") or "").splitlines() if x.strip() and not re.match(r"^\**\s*\d", x.strip())]
    lines = _assoc_lines(mod)[:n or 20]
    hits = mod.get("hits")
    if hits is not None:  # desde a 1.4.143: quantos trechos dos encontrados trazem o termo (o pill do card)
        def with_n(line: str) -> str:
            m = re.match(r"^\**\s*\d{1,2}[.)]\s*\**\s*\*\*(.+?)\*\*", line)
            k = len(hits.get(m.group(1), [])) if m else 0
            return f"{line} *({k} {'trecho' if k == 1 else 'trechos'})*" if k else line
        lines = [with_n(x) for x in lines]
    rep.markdown_block("\n".join(lines + notes))


def _render_usage(rep: Report, snapshot: dict[str, Any]) -> None:
    from datetime import datetime

    from .config import PRICES, usage_cost

    res = snapshot.get("result") or {}
    llm = res.get("llm") or {}
    model = llm.get("requested") or (snapshot.get("settings") or {}).get("model") or ""
    by_model = llm.get("byModel") or {model: {"inputTokens": llm.get("inputTokens") or 0, "outputTokens": llm.get("outputTokens") or 0}}
    # pesquisas anteriores a 03/11/2026 não têm `cost`: só o LLM, pelo preço de cada modelo
    total = llm["cost"] if "cost" in llm else sum(usage_cost(m, r) for m, r in by_model.items())
    try:
        secs = (datetime.fromisoformat(snapshot["finishedAt"]) - datetime.fromisoformat(snapshot["createdAt"])).total_seconds()
    except (KeyError, TypeError, ValueError):
        secs = 0
    rows = [
        ("Tempo total", f"{secs:.0f} s" if secs else "—"),
        ("Chamadas à IA", f"{llm.get('calls', 0)}" + (f" ({llm['cachedCalls']} do cache)" if llm.get("cachedCalls") else "")),
        ("Tokens de entrada", f"{llm.get('inputTokens', 0):,}".replace(",", ".")),
        ("Tokens de saída", f"{llm.get('outputTokens', 0):,}".replace(",", ".")),
        ("Custo estimado", f"US$ {total:.4f}".replace(".", ",")),
    ]
    for k, v in rows:  # em lista (marcadores), não em quadro
        rep.list_item(f"{k}: ", v)
    steps = llm.get("byStep") or {}
    if steps:
        rep.blank()
        p = rep.par()
        rep.run(p, "Tokens por etapa", bold=True, size=Pt(10), color=RGBColor.from_string(GROUP_COLORS["relatorio"]))
        for k, r in sorted(steps.items(), key=lambda x: -(x[1]["inputTokens"] + x[1]["outputTokens"])):
            label = COSMO_LABELS.get(k[6:], k[6:]) if k.startswith("secao:") else STEP_LABELS.get(k, k)
            rep.list_item(label, f": {r['inputTokens'] + r['outputTokens']:,} tokens · {r['calls']} ".replace(",", ".")
                          + ("chamada" if r["calls"] == 1 else "chamadas")
                          + (f" · US$ {r['cost']:.4f}".replace(".", ",") if "cost" in r else ""))
    p = rep.par()
    p.paragraph_format.space_before = Pt(6)
    rep.run(p, "Preços da OpenAI por milhão de tokens: "
               + "; ".join(f"{m} US$ {v['input']} entrada (US$ {v['cached']} do cache do prompt) / US$ {v['output']} saída"
                           for m, v in PRICES.items())
               + ". A Decisions API cobra só a entrada, ao preço do gpt-6-luna. Respostas já guardadas pelo app não custam "
               "nada. A leitura da consulta na porteira, antes da pesquisa, não entra.", italic=True, size=META, color=GRAY)


def _render_pair_verbetes(rep: Report, verbetes: list[dict[str, Any]]) -> None:
    """Consulta de relação: verbetes cujo título reúne os conceitos."""
    for v in verbetes:
        line = f"- **{v.get('title') or ''}**"
        if v.get("link"):
            line += f" ({v['link']})"
        rep.markdown_block(line)


def _sist_section(res: dict[str, Any], sid: str) -> dict[str, Any] | None:
    """Resolve `sist:<key>` (conceito único) ou `sist:<i>:<key>` (consulta multi `each`)."""
    tail = sid[5:]
    if ":" in tail:
        idx_s, key = tail.split(":", 1)
        secs = ((res.get("parts") or [])[int(idx_s)].get("sistematizacao") or {}).get("sections") or []
    else:
        key = tail
        secs = (res.get("sistematizacao") or {}).get("sections") or []
    return next((s for s in secs if s.get("key") == key), None)


def _render_sist(rep: Report, sec: dict[str, Any]) -> None:
    """Uma seção da aba Sistematização (itens tipados e Remissiologia)."""
    if sec.get("focus"):
        p = rep.par()
        rep.run(p, sec["focus"], italic=True, size=SMALL, color=GRAY)
        rep.blank()
    if sec.get("fileSearch"):
        p = rep.par()
        rep.run(p, "Redigida com busca nos arquivos do corpus (sem trecho conferido; a obra aparece entre parênteses).",
                italic=True, size=SMALL, color=GRAY)
        rep.blank()
    if sec.get("error") and not (sec.get("items") or []):
        p = rep.par()
        rep.run(p, sec["error"], italic=True, size=SMALL, color=GRAY)
        return
    items = sec.get("items") or []
    if sec.get("key") == "remissiologia":
        for kind, title in (("verbetes", "Verbetes da Enciclopédia"), ("pensatas", "Pensatas do Léxico de Ortopensatas")):
            rows = [it for it in items if it.get("kind") == kind]
            if not rows:
                continue
            rep.label_only(title)
            for it in rows:
                head = str(it.get("title") or "").strip()
                body = str(it.get("text") or "").strip()
                rep.markdown_block(f"- **{head}**" + (f" — {body}" if body else ""))
            rep.blank()
        return
    facts = [it for it in items if it.get("kind") != "interpretacao"]
    inferred = [it for it in items if it.get("kind") == "interpretacao"]

    def draw_items(rows: list[dict[str, Any]]) -> None:
        for it in rows:
            head = f"**{it['head']}.** " if it.get("head") else ""
            kind = SIST_KINDS.get(it.get("kind") or "", "")
            tag = f" *({kind})*" if kind else ""
            src = f" *({it['source']})*" if sec.get("fileSearch") and it.get("source") else ""
            rep.markdown_block(f"- {head}{it.get('text') or ''}{tag}{src}")

    draw_items(facts)
    if inferred:
        if facts:
            rep.blank()
        rep.label_only("Inferências a partir dos trechos")
        draw_items(inferred)


def _lexexp_map(res: dict[str, Any], settings: dict[str, Any], plan: list[str],
                counts: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Fontes e parágrafos selecionados da aba Léxica expandida (`lexical.alsoRead`)."""
    also = {s["indexId"]: s for s in (res.get("lexical") or {}).get("alsoRead") or []}
    lexexp_items = {sid[7:]: _lex_items(res, settings, also[sid[7:]], counts[sid])
                    for sid in plan if sid.startswith("lexexp:") and sid[7:] in also}
    return also, lexexp_items


def _block(it: dict[str, Any]) -> tuple[str, str]:
    """(chave, título em Heading 1) do bloco do .docx em que a seção entra."""
    if it["tab"] == "lexica":
        return it["id"], it["label"]
    if it["tab"] == "lexexp":
        return it["id"], f"Léxica Expandida · {it['label']}"
    return it["tab"], BLOCK_TITLES[it["tab"]]


def render_item(rep: Report, sid: str, it: dict[str, Any], c: dict[str, Any], sub: Any = None) -> None:
    """O conteúdo de uma seção do caderno (sem o título do bloco). `c`: o contexto da montagem (snapshot, res, term,
    folder, sources, lex_items, modules, counts); `sub(rótulo)`: o subtítulo da seção (Heading 2 no caderno)."""
    snapshot, res, term, folder = c["snapshot"], c["res"], c["term"], c["folder"]
    sources, lex_items, modules, counts = c["sources"], c["lex_items"], c["modules"], c["counts"]
    if sub is None:
        def sub(label: str) -> None:
            rep.heading(label, 2)
            rep.blank()

    if sid.startswith("parte:"):
        part = (res.get("parts") or [])[int(sid[6:])]
        _concept_block(rep, {"term": part["term"], "query": part["term"]}, part, part["term"][:1].upper() + part["term"][1:])
        return
    if sid.startswith("termos:"):
        part = (res.get("parts") or [])[int(sid[7:])]
        _terms_block(rep, part)
        return
    if sid == "relacao":
        _relation_block(rep, (res.get("multi") or {}).get("parts") or [], res.get("relation") or {})
        return
    if sid == "foco":
        _focus_block(rep, res.get("focus") or {})
        return
    if sid == "orquestracao":
        _orchestration_block(rep, res.get("orchestration") or {})
        return
    if it["tab"] not in SOLO_TABS:
        sub(it["label"] + (":" if it["tab"] == "cosmo" else ""))

    if sid == "grafo":
        _graph_section(rep, json.loads((folder / "graph.json").read_text(encoding="utf-8")), folder / "graph.png")
    elif sid in ("definologia", "definologia:cosmo"):
        _render_definologia(rep, res, term)  # 1.4.224: a Definição nuclear foi para o bloco Dossiê
    elif sid.startswith("dossie:"):
        title, body = _dossie_parts(res.get("dossie") or "")[int(sid[7:])]
        if _dossie_kind(title) == "relacoes":
            body = bold_relation_types(body)
        if sid == "dossie:0" and res.get("dossieComposite"):
            p = rep.par()
            rep.run(p, res["dossieComposite"]["note"], italic=True, size=SMALL, color=GRAY)
        rep.markdown_block(body, size=None)
    elif sid == "dossie":
        p = rep.par()
        rep.run(p, res.get("dossieNote") or "", italic=True, size=SMALL, color=GRAY)
    elif sid.startswith("neo:"):
        _render_neo(rep, sid[4:], res.get("neologia") or {})
    elif sid == "mod:termos_associados":
        _render_assoc(rep, modules.get("termos_associados") or {}, counts[sid])
    elif sid.startswith("mod:"):
        _render_module(rep, modules.get(sid[4:]) or {})
    elif sid == "panorama":
        listed = {k: len(v) for k, v in lex_items.items()}
        listed.update({k[4:]: n for k, n in counts.items() if k.startswith("lex:") and k[4:] not in listed and n})
        _render_panorama(rep, res, listed)
    elif sid == "rel:verbetes":
        _render_pair_verbetes(rep, (res.get("relation") or {}).get("pairVerbetes") or [])
    elif sid.startswith("sist:"):
        sec = _sist_section(res, sid)
        if sec is not None:
            _render_sist(rep, sec)
    elif sid.startswith("lex:"):
        _render_source(rep, sources[sid[4:]], lex_items[sid[4:]])
    elif sid.startswith("lexexp:"):
        _render_source(rep, c["also_sources"][sid[7:]], c["lexexp_items"][sid[7:]])
    elif sid == "semantica":
        _render_semantic(rep, res, counts[sid])
    elif sid == "citados":
        _render_cited(rep, res)
    elif sid == "base":
        _render_canon(rep, res)
    elif sid == "verbetes":
        _render_entries(rep, res, counts[sid])
    elif sid == "pensatas":
        _render_thoughts(rep, res, counts[sid])
    elif sid == "thesaurus":
        _render_thesaurus(rep, res, counts[sid])
    elif sid == "relatorio":
        _render_usage(rep, snapshot)


def build_report(snapshot: dict[str, Any], out_path: Path, plan: list[str] | None = None) -> Path:
    """Monta o caderno: abertura (sempre) e as seções de `plan`, na ordem dada. Sem `plan`, vale a escolha
    salva na aba Caderno (`caderno.sections`) ou, sem ela, todas as seções na ordem padrão. As quantidades
    vêm de `caderno.counts` (o padrão de cada seção, sem escolha)."""
    res = snapshot.get("result") or {}
    term = _display_term(snapshot)
    folder = Path(out_path).parent
    items = {c["id"]: c for c in catalog(snapshot, folder)}
    caderno = snapshot.get("caderno") or {}
    if plan is None:
        plan = caderno.get("sections") or list(items)
    plan = [sid for sid in plan if sid in items]
    settings = snapshot.get("settings") or {}
    counts = {sid: resolve_count(it.get("count"), (caderno.get("counts") or {}).get(sid)) for sid, it in items.items()}
    if caderno.get("megacons"):  # botão Megacons da aba Caderno: outro template e as quantidades dele
        from .megacons import build

        chosen = {k: counts[k] for k in caderno.get("counts") or {} if k in counts}  # as que o usuário mudou
        return build(snapshot, out_path, plan, settings, items=items, counts=counts, chosen=chosen)
    rep = Report()

    _cover(rep, snapshot, term)
    if "sumario" in plan:
        rep.toc()
    rep.section_break(cover=True)

    sources = {s["indexId"]: s for s in (res.get("lexical") or {}).get("sources") or []}
    lex_items = {sid[4:]: _lex_items(res, settings, sources[sid[4:]], counts[sid])
                 for sid in plan if sid.startswith("lex:")}
    also_sources, lexexp_items = _lexexp_map(res, settings, plan, counts)
    modules = legacy_modules(res.get("modules") or {})
    block = None
    for sid in plan:
        if sid == "sumario":
            continue
        it = items[sid]
        key, title = _block(it)
        if key != block:
            if block is not None:  # fecha o bloco anterior: 3 linhas em branco e seção nova (página nova)
                rep.trim()
                rep.blank(3)
                rep.section_break()
            rep.heading(title, 1)
            rep.blank(3)
            block = key
        else:
            rep.trim()
            rep.blank(2)

        render_item(rep, sid, it, {"snapshot": snapshot, "res": res, "term": term, "folder": folder, "sources": sources,
                                   "lex_items": lex_items, "also_sources": also_sources, "lexexp_items": lexexp_items,
                                   "modules": modules, "counts": counts})

    # Nota discreta: partes da pesquisa que seguiram incompletas (result.warnings)
    warnings = res.get("warnings") or []
    if warnings:
        rep.blank(2)
        p = rep.par()
        rep.run(p, "Observação. ", bold=True, italic=True, size=SMALL, color=GRAY)
        rep.run(p, "Parte desta pesquisa não pôde ser concluída como de costume; as etapas afetadas seguiram "
                   "sem a parte indisponível:", italic=True, size=SMALL, color=GRAY)
        for w in warnings:
            q = rep.par()
            q.paragraph_format.left_indent = Pt(14)
            rep.run(q, f"• {w}", italic=True, size=SMALL, color=GRAY)
    rep.trim()
    rep.blank(3)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    rep.save(out_path)
    return out_path
