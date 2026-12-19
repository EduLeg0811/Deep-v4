"""Primitivas de formatação Word (.docx), constantes e classe base `Report`."""
from __future__ import annotations

import copy
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from .cards import CARDS, MODULOS
from .citations import CITE_RE
from .config import active_template
from .storage import replace_atomic, temp_beside
from .textutil import inline_runs

log = logging.getLogger("deepresearch.report_docx")

_MD_LINK = re.compile(r"\[([^\]\r\n]+)\]\((?:<([^<>\s]+)>|([^()\s]+))\)|<(https?://[^<>\s]+)>")


BLUE = RGBColor(0x00, 0x70, 0xC0)
GRAY = RGBColor(0x80, 0x80, 0x80)
SMALL = Pt(9)
META = Pt(8)
BULLET_SEP = "  •  "

COSMO_LABELS = {k: CARDS[k].titulo for k in MODULOS}  # o registro (cards.py), o mesmo da tela

GROUP_COLORS = {
    "sintese": "B5553A",    # Visão geral
    "selecoes": "9A6A12",   # verbetes e pensatas
    "explorar": "4553A3",   # Thesaurus, Termos Associados, grafo
    "relatorio": "2F7C72",  # uso e custo
}
TAB_LABELS = {
    "geral": "Visão geral", "compreensao": "Compreensão", "interrelacoes": "Interrelações", "terminologia": "Terminologia",
    "neo": "Neologia", "lexica": "Busca léxica", "expandida": "Léxica expandida", "hibrida": "Base híbrida",
    "semantica": "Busca semântica", "citados": "Trechos citados", "verbetes": "Verbetes", "pensatas": "Pensatas",
    "formas": "Formas", "grafo": "Grafos", "relatorio": "Relatório", "base": "Canônica",
    "blocos": "Compreensão", "dimensoes": "Dimensões", "taxonomia": "Taxonomia",
}
# título (Heading 1) do bloco de cada aba no .docx; na léxica (e na léxica expandida), o bloco é a obra
BLOCK_TITLES = {
    "geral": "Visão Geral", "compreensao": "Compreensão", "interrelacoes": "Interrelações", "terminologia": "Terminologia",
    "neo": "Neologia", "expandida": "Léxica Expandida", "semantica": "Busca Semântica", "hibrida": "Base Híbrida",
    "citados": "Trechos Citados", "verbetes": "Verbetes Sugeridos", "pensatas": "Pensatas Selecionadas",
    "formas": "Formas", "grafo": "Grafo Relacional", "relatorio": "Relatório da Pesquisa", "base": "Canônica",
    "blocos": "Compreensão", "dimensoes": "Dimensões", "taxonomia": "Taxonomia",
}
# blocos de uma seção só: o conteúdo vem logo abaixo do Heading 1, sem Heading 2
SOLO_TABS = {"lexica", "expandida", "semantica", "hibrida", "citados", "verbetes", "pensatas", "grafo", "relatorio", "base",
             "taxonomia"}
# os cards de seção que leem a base temática fora da Terminologia: a Sinonimologia (Neologia) e as Especialidades
# (Interrelações), pela aba do registro (os Termos Associados, que leem a canônica, têm lugar próprio)
NEO_MODULES = tuple(k for k in MODULOS if CARDS[k].aba == "neo" and CARDS[k].le == "tematica")
INTER_MODULES = tuple(k for k in MODULOS if CARDS[k].aba == "interrelacoes")
STEP_LABELS = {
    "dossie": "Síntese (antiga)", "associados": "Termos Associados", "neologia": "Neologia (etimologia)", "relacao": "Relação entre os conceitos",
    "tabelas": "Tabelas comparativas", "semantica": "Busca semântica (expansão)", "outros": "Outras chamadas",
    "decisoes": "Decisions API (notas e conferências)", "grafo": "Grafo relacional",
    "ficha": "Ficha do trecho (blocos)", "blocos": "Blocos (lotes)", "sintese": "Síntese dos cards", "revisao": "Revisão",
    "sobDemanda": "Blocos gerados depois", "artigo": "Artigo conscienciológico",
}
EFFORT_PT = {"none": "nenhum", "low": "baixo", "medium": "médio", "high": "alto"}
SEARCH_PT = {"lexical": "léxica", "semantic": "semântica", "hybrid": "híbrida (léxica e semântica)"}
ASPECT_PT = {"definicao": "definição", "caracteristicas": "características", "contextos": "contextos",
             "relacoes": "relações", "contrapontos": "contrapontos", "fenomenos": "fenômenos", "atributos": "atributos"}
VIA_PT = {"verbete": "verbete (fixo)", "glossary": "glossário literal (fixo)", "thesaurus": "forma do Thesaurus",
          "semantic": "busca semântica"}
THESAURUS_KINDS = {
    "exact": "Mesmo termo", "expansion": "Sigla e forma por extenso", "alias": "Nomes alternativos", "variant": "Variantes",
    "prefixed": "Com prefixo", "synonym": "Sinônimos", "related": "Possivelmente relacionados", "compound": "Cunhagens compostas",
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
        """Renderiza links externos como relações OOXML e preserva a formatação do texto ao redor."""
        start = 0
        for match in _MD_LINK.finditer(text):
            label, angle, direct, bare = match.groups()
            target = angle or direct or bare
            try:
                uri = urlsplit(target)
                valid = uri.scheme in ("http", "https") and uri.hostname and uri.username is None
            except ValueError:
                valid = False
            if not valid:
                continue
            self._md_text(p, text[start:match.start()], size=size, color=color, lead_color=lead_color, base_bold=base_bold)
            link = OxmlElement("w:hyperlink")
            link.set(qn("r:id"), p.part.relate_to(target, RT.HYPERLINK, is_external=True))
            run = self.run(p, label or target, size=size, color=BLUE, bold=base_bold)
            run.underline = True
            link.append(run._r)
            p._p.append(link)
            start = match.end()
        self._md_text(p, text[start:], size=size, color=color, lead_color=lead_color, base_bold=base_bold)

    def _md_text(self, p, text: str, *, size=None, color=None, lead_color=None, base_bold=False):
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


def meta_parts(source: str, title: str, meta: list[dict[str, str]], extra: list[str] | None = None) -> list[str]:
    parts = [source]
    if title:
        parts.append(re.sub(r"\*+", "", title))
    parts += [f"{m['label']} {m['value']}" if m["label"] in ("Pág.", "Nº", "§") else f"{m['label']}: {m['value']}"
              for m in meta]
    return parts + (extra or [])
