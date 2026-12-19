"""Documento MEGACONS (botão da aba Caderno), no template backend/templates/megacons_template.docx (cópia de origem: docs/MEGACONS-Template.docx).

Estrutura do template: o termo em Heading 1; o quadro «MEGACONS nº 4XX – data | Pesquisador» (copiado do template,
com a data de hoje); e, em Heading 2, os blocos Enciclopédia da Conscienciologia, Fontes Diversas, Dicionário de
Argumentos da Conscienciologia e Léxico de Ortopensatas. A Visão geral (Definologia e Estatística das Fontes) vem logo
depois do quadro. Entram as seções marcadas na aba Caderno; as quantidades são as do MEGACONS (não as da aba).
A Enciclopédia e o Léxico de Ortopensatas vêm das vitrines (Verbetes Sugeridos e Pensatas Selecionadas: sempre
buscadas e ordenadas pela afinidade ao conceito); numa pesquisa sem vitrine, da Busca léxica, como antes.
"""
from __future__ import annotations

import copy
import logging
import re
from datetime import date
from pathlib import Path
from typing import Any

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from . import corpus_gate
from .config import MEGACONS_TEMPLATE, active_template
from .report_docx_base import BLOCK_TITLES, Report
from .report_docx_item import render_item
from .report_docx_renders import docx_block, caderno_lex_items, lexexp_map, render_panorama
from .report_docx_sections import display_term, render_definologia
from .textutil import inline_runs, norm, plain

log = logging.getLogger("deepresearch.megacons")

DAC = "dac"
# a Enciclopédia e o Léxico de Ortopensatas pelo ID oficial e, nas pesquisas salvas de revisões anteriores, pelo ID
# que elas guardam (o MEGACONS de uma pesquisa antiga lê o resultado dela como está)
EC_IDS = ("ecwv", "ec-all", "ec_wv", "ec", "ec_authors")
LO_IDS = ("lo-tab", "lo")
EC_N, DAC_N, OTHERS_N, LO_N = 3, 10, 10, 50  # os mais bem colocados de cada bloco
GREEN = RGBColor(0x38, 0x56, 0x23)  # a entrada da pensata no template
PENSATA = Pt(11)
META, GRAY = Pt(9), RGBColor(0x80, 0x80, 0x80)  # os metadados de Fontes Diversas e do DAC
DATE_SLOT = "{data de hoje, no formato dd/mm/aaaa}"
TITLE_MARK, TITLE_MARK_ID = "Título", 90001  # o indicador do termo, que o cabeçalho do template repete


def file_name(docx_name: str) -> str:
    """Nome do download no modo MEGACONS: «Caderno de Estudos (termo).docx» → «MEGACONS (termo).docx»."""
    return re.sub(r"^Caderno de Estudos", "MEGACONS", docx_name)


def _flat(text: str) -> str:
    """Um parágrafo só: os itens de lista internos (« | ») e as linhas de transcrição seguem na mesma linha."""
    return re.sub(r"\s*\n\s*", " ", text.strip().replace(" | ", "; "))


def _best(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pela nota da IA (vale entre as obras); sem nota, depois, na ordem da busca."""
    return sorted(items, key=lambda it: (it.get("relevance") is None, -(it.get("relevance") or 0), it.get("rank") or 0))


def _meta_value(it: dict[str, Any], key: str) -> str:
    return next((m["value"] for m in it.get("meta") or [] if m["key"] == key), "")


# as seções que o MEGACONS monta no formato dele; as demais marcadas entram depois, como no caderno comum
OWN = {"sumario", "definologia", "panorama", "verbetes", "pensatas"}


def _style(rep: Report, *names: str) -> str | None:
    """O primeiro destes estilos que o template tem (um template enviado pode não ter o Edu_Bullets ou o Heading 3)."""
    have = {s.name for s in rep.doc.styles}
    return next((n for n in names if n in have), None)


def _numbering(rep: Report) -> int | None:
    """Uma numeração nova da lista do Edu_Bullets («01.», «02.»…), que recomeça em 1: uma por bloco."""
    if not _style(rep, "Edu_Bullets"):
        return None
    style = rep.doc.styles["Edu_Bullets"]
    num_pr = style.element.pPr.numPr if style.element.pPr is not None else None
    if num_pr is None or num_pr.numId is None:
        return None
    numbering = rep.doc.part.numbering_part.element
    abstract = next(n.abstractNumId.val for n in numbering.num_lst if n.numId == num_pr.numId.val)
    num = numbering.add_num(abstract)
    num.add_lvlOverride(ilvl=0).add_startOverride(1)
    return num.numId


def _bullet(rep: Report, ppr, num_id: int | None):
    """Item numerado no estilo Edu_Bullets do template (o recuo e o tamanho do parágrafo de exemplo)."""
    p = rep.par(_style(rep, "Edu_Bullets", "List Number", "List Paragraph"))
    if ppr is not None:
        old = p._p.find(qn("w:pPr"))
        if old is not None:
            p._p.remove(old)
        p._p.insert(0, copy.deepcopy(ppr))
    if num_id is not None:
        num_pr = p._p.get_or_add_pPr().get_or_add_numPr()
        num_pr.get_or_add_ilvl().val = 0
        num_pr.get_or_add_numId().val = num_id
    return p


def _excerpt(rep: Report, it: dict[str, Any], ppr, num_id: int | None, source: str = "") -> None:
    """Trecho numerado como as pensatas, a entrada em verde, com os metadados entre parênteses: em Fontes Diversas,
    «(***Fonte:*** *capítulo, p. N*)»; no Dicionário de Argumentos, «(***Título;*** *tipo de argumento*)»."""
    p = _bullet(rep, ppr, num_id)
    rep.md_runs(p, _flat(it["text"]), size=PENSATA, lead_color=GREEN)
    title = re.sub(r"\*+", "", it.get("title") or "").strip()
    if source:
        page = _meta_value(it, "page")
        head, rest = f"{source}:", ", ".join(x for x in (title, page and f"p. {page}") if x)
    else:
        rest = _meta_value(it, "argumento")  # o DAC não tem especialidade: vale o tipo de argumento
        head = f"{title};" if title and rest else title
    if not head:
        return
    rep.run(p, " (", size=META, color=GRAY)  # os metadados menores e em cinza
    rep.run(p, head, bold=True, italic=True, size=META, color=GRAY)
    if rest:
        rep.run(p, f" {rest}", italic=True, size=META, color=GRAY)
    rep.run(p, ")", size=META, color=GRAY)


def _pensata(rep: Report, it: dict[str, Any], ppr, num_id: int | None) -> None:
    """Pensata no estilo Edu_Bullets do template: «**Entrada.**» em verde e o texto como no corpus, sem metadados."""
    p = _bullet(rep, ppr, num_id)
    text = _flat(it["text"])
    m = re.match(r"^\*\*(.+?)\*\*\s*\.?\s*", text)
    entry, rest = (m.group(1).strip(), text[m.end():]) if m else (re.sub(r"\*+", "", it.get("title") or "").strip(), text)
    if entry:
        rep.run(p, entry if entry.endswith(".") else f"{entry}.", bold=True, size=PENSATA, color=GREEN)
        rep.run(p, " ", size=PENSATA)
    for chunk, bold, italic in inline_runs(rest):  # o texto da pensata com o negrito e o itálico do próprio corpus
        rep.run(p, chunk, bold=bold, italic=italic, size=PENSATA)


def _verbete_rows(title: str, index: str, entry_id: str) -> list[dict[str, Any]]:
    """Os parágrafos do verbete na Enciclopédia (para a Definologia e a Argumentologia)."""
    try:
        rows = corpus_gate.apoio.occurrences(title, index, 60, "bm25").get("results") or []
    except Exception:  # noqa: BLE001  (sem a busca, o verbete sai com o que o verbete completo trouxer)
        log.warning("MEGACONS: parágrafos do verbete %s indisponíveis", title, exc_info=True)
        return []
    same = [r for r in rows if norm(r.get("title") or "") == norm(title)]
    if entry_id:
        return [r for r in same if (r.get("metadata") or {}).get("entry_id") == entry_id]
    identities = {(r.get("metadata") or {}).get("entry_id") for r in same}
    return same if len(identities) <= 1 else []


def _section(rows: list[dict[str, Any]], name: str) -> str:
    return next((str(r.get("text") or "") for r in rows if plain(str(r.get("text") or "")).lower().startswith(name)), "")


def _verbete_head(rep: Report, title: str, area: str, author: str, number: str, when: str) -> None:
    """«**Título** (*especialidade* ● autor ● nº número ● data)» em Heading 3."""
    head = rep.par(_style(rep, "Heading 3"))
    rep.run(head, title, bold=True)

    def plain_run(text: str, *, italic: bool = False) -> None:
        """Os metadados sem o negrito do Heading 3 (só o título fica em negrito)."""
        rep.run(head, text, italic=italic).bold = False

    tail = [x for x in (author, number and f"nº {number}", when) if x]
    if area or tail:
        plain_run(" (")
        if area:
            plain_run(area, italic=True)
        if tail:
            plain_run((" ● " if area else "") + " ● ".join(tail))
        plain_run(")")


def _verbete_body(rep: Report, parts: list[str]) -> None:
    for text in (x for x in parts if x):
        p = rep.par(align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        p.paragraph_format.space_after = Pt(6)
        rep.md_runs(p, text)


def _verbete_vitrine(rep: Report, v: dict[str, Any]) -> None:
    """Um verbete dos Verbetes Sugeridos, que já trazem o verbete completo: o cabeçalho e os parágrafos da
    Definologia, da Exemplologia, da Argumentologia (só se existir) e da Frase enfática."""
    title = re.sub(r"\*+", "", v.get("title") or "").strip()
    _verbete_head(rep, title, v.get("area") or "", v.get("author") or "", str(v.get("number") or ""), v.get("date") or "")
    definition = str(v.get("definition") or "").strip()
    _verbete_body(rep, [
        definition and f"**Definologia.** {definition}",
        v.get("exemplologia") and f"**Exemplologia:** {str(v['exemplologia']).strip()}",
        v.get("argumentologia") and f"**Argumentologia.** {str(v['argumentologia']).strip()}",
        v.get("emphatic") and f"**Frase enfática.** {str(v['emphatic']).strip()}",
    ])


def _verbete(rep: Report, it: dict[str, Any], index: str) -> None:
    """Um verbete da Enciclopédia achado na Busca léxica (pesquisa sem vitrine): o verbete completo vem do
    MainServer; o cabeçalho e os parágrafos como em `_verbete_vitrine`."""
    title = re.sub(r"\*+", "", it.get("title") or "").strip()
    meta = {m["key"]: m["value"] for m in it.get("meta") or []}
    entry_id = str(it.get("entryId") or "")
    data: dict[str, Any] = {}
    try:
        full = corpus_gate.apoio.verbete_full(title, "ecwv" if index in ("ec_wv", "ec", "ec_authors") else index,
                                             entry_id=entry_id)
        data = (full or {}).get("data") or {}
    except Exception:  # noqa: BLE001
        log.warning("MEGACONS: verbete completo indisponível: %s", title, exc_info=True)
    _verbete_head(rep, title, data.get("area") or meta.get("area") or "", data.get("author") or meta.get("author") or "",
                  str(data.get("numverb") or data.get("number") or meta.get("number") or ""),
                  data.get("date") or meta.get("date") or "")
    rows = _verbete_rows(title, index, entry_id) if not data.get("definicao") else []
    raw = str(data.get("argumentologia") or data.get("argumento") or "").strip()
    exemplo = re.match(r"^Exemplologia\s*:\s*(.*)$", raw, re.S | re.I)
    # o acervo guarda a Exemplologia no campo «argumentologia» e, em geral, não tem a Argumentologia: ela entra só
    # quando existe (no campo ou num parágrafo do verbete)
    parts = [
        (f"**Definologia.** {str(data['definicao']).strip()}" if data.get("definicao") else "")
        or _section(rows, "definologia") or (it["text"] if plain(it["text"]).lower().startswith("definologia") else ""),
        f"**Exemplologia:** {data['exemplologia']}" if data.get("exemplologia")
        else f"**Exemplologia:** {exemplo.group(1).strip()}" if exemplo else "",
        _section(rows, "argumentologia") or ("" if exemplo else raw and f"**Argumentologia.** {raw}"),
        f"**Frase enfática.** {str(data.get('frase_enfatica')).strip()}" if data.get("frase_enfatica") else "",
    ]
    if not any(parts):  # sem o verbete completo: o trecho achado na busca
        parts = [it["text"]]
    _verbete_body(rep, parts)


def _cover_table(rep: Report, tpl: docx.document.Document) -> None:
    """O quadro do template («MEGACONS nº 4XX – data | Pesquisador»), com a data de hoje."""
    if not tpl.tables:
        return
    tbl = copy.deepcopy(tpl.tables[0]._tbl)
    for t in tbl.iter(qn("w:t")):
        if t.text and DATE_SLOT in t.text:
            t.text = t.text.replace(DATE_SLOT, date.today().strftime("%d/%m/%Y"))
    anchor = rep.par()
    anchor._p.addprevious(tbl)


def _title(rep: Report, term: str, tpl: docx.document.Document) -> None:
    """O termo em Heading 1, dentro do indicador «Título» do template: o cabeçalho o repete (campo REF Título).
    O logotipo do template, ancorado nesse parágrafo, vem junto, com a mesma posição e o mesmo tamanho (a imagem já
    está no documento, que nasce do mesmo template)."""
    p = rep.par("Heading 1")
    head = next((x for x in tpl.paragraphs if x.style.name == "Heading 1"), None)
    for r in head._p.findall(qn("w:r")) if head is not None else []:
        if r.find(".//" + qn("w:drawing")) is not None:
            p._p.append(copy.deepcopy(r))
    start, end = OxmlElement("w:bookmarkStart"), OxmlElement("w:bookmarkEnd")
    start.set(qn("w:id"), str(TITLE_MARK_ID))
    start.set(qn("w:name"), TITLE_MARK)
    end.set(qn("w:id"), str(TITLE_MARK_ID))
    p._p.append(start)
    rep.md_runs(p, term)
    p._p.append(end)


def _next_page(sect) -> None:
    """A seção começa em página nova («Section Break (Next Page)»); o template traz «continuous»."""
    for el in sect.findall(qn("w:type")):
        sect.remove(el)
    kind = OxmlElement("w:type")
    kind.set(qn("w:val"), "nextPage")
    ref = sect.find(qn("w:pgSz"))
    if ref is not None:
        ref.addprevious(kind)
    else:
        sect.insert(0, kind)


def _section_break(rep: Report, props, *, first: bool) -> None:
    """Quebra de seção (página nova) antes do bloco. A primeira seção (o título, o quadro e o primeiro bloco) mantém a
    primeira página diferente do template; as demais, não: o cabeçalho aparece já na página de abertura de cada bloco."""
    if props is None:
        rep.section_break()
        return
    sect = copy.deepcopy(props)
    _next_page(sect)
    if not first:
        for el in sect.findall(qn("w:titlePg")):
            sect.remove(el)
    rep.par()._p.get_or_add_pPr().append(sect)


def _bullet_ppr(tpl: docx.document.Document):
    p = next((p for p in tpl.paragraphs if p.style.name == "Edu_Bullets" and p.text.strip()), None)
    ppr = p._p.find(qn("w:pPr")) if p is not None else None
    return copy.deepcopy(ppr) if ppr is not None else None


def build(snapshot: dict[str, Any], out_path: Path, plan: list[str], settings: dict[str, Any], *,
          items: dict[str, dict[str, Any]] | None = None, counts: dict[str, int | None] | None = None,
          chosen: dict[str, int | None] | None = None) -> Path:
    """Monta o MEGACONS: os blocos dele (Visão geral, Enciclopédia, Fontes Diversas, DAC, Ortopensatas), com as
    quantidades do MEGACONS ou as que o usuário mudou na aba (`chosen`), e depois as demais seções marcadas
    (`items`: o catálogo do caderno; `counts`: a quantidade de cada uma), na ordem da aba. O template é o enviado para
    o MEGACONS ou o padrão; o quadro do cabeçalho, sem ele no enviado, vem do padrão."""
    res = snapshot.get("result") or {}
    path = active_template("megacons")
    tpl = docx.Document(str(path))
    rep = Report(path)
    ppr = _bullet_ppr(tpl)
    chosen = chosen or {}

    def n_of(*sids: str, default: int) -> int:
        return next((int(chosen[s]) for s in sids if chosen.get(s)), default)

    order = {**settings, "displayOrder": "rank"}  # os mais bem colocados primeiro
    sources = {s["indexId"]: s for s in (res.get("lexical") or {}).get("sources") or []}
    ec = next((i for i in EC_IDS if i in sources), EC_IDS[0])
    LO = next((i for i in LO_IDS if i in sources), LO_IDS[0])
    ec_n, dac_n = n_of("verbetes", f"lex:{ec}", default=EC_N), n_of("lex:dac", default=DAC_N)
    lo_n = n_of("pensatas", f"lex:{LO}", default=LO_N)
    picked = [sid[4:] for sid in plan if sid.startswith("lex:") and sid[4:] in sources]

    def take(sid: str, n: int) -> list[dict[str, Any]]:
        return caderno_lex_items(res, order, sources[sid], n)

    def vitrine(key: str) -> list[dict[str, Any]]:
        """A vitrine inteira (os exibidos e o «Mostrar mais»), na ordem da afinidade."""
        return [*(res.get(key) or []), *(res.get(key + "More") or [])]

    # Enciclopédia e Ortopensatas: pela vitrine (linhas Verbetes e Pensatas do Caderno); sem ela, pela Busca léxica
    verbetes = vitrine("verbetes") if "verbetes" in plan else []
    pensatas = vitrine("pensatas")[:lo_n] if "pensatas" in plan else []
    ec_lex = not verbetes and ec in sources and ("verbetes" in plan or ec in picked)
    lo_lex = not pensatas and LO in sources and ("pensatas" in plan or LO in picked)

    # propriedades da seção do template (margens, cabeçalho, primeira página diferente)
    final = rep.doc.element.body.find(qn("w:sectPr"))
    props = copy.deepcopy(final) if final is not None else None
    blocks = breaks = 0

    def block(title: str, new_page: bool = True) -> None:
        """Bloco em Heading 2: o primeiro segue o quadro depois de 3 linhas em branco; os demais, em seção nova (ou,
        sem `new_page`, também depois de 3 linhas em branco)."""
        nonlocal blocks, breaks
        rep.trim()
        if blocks and new_page:
            _section_break(rep, props, first=breaks == 0)
            breaks += 1
        else:
            rep.blank(3)
        blocks += 1
        rep.heading(title, 2)
        rep.blank()

    _title(rep, display_term(snapshot), tpl)
    rep.blank()
    _cover_table(rep, tpl if tpl.tables else docx.Document(str(MEGACONS_TEMPLATE)))  # sem quadro no enviado: o padrão
    if "sumario" in plan:
        rep.blank()
        rep.toc()
    if "definologia" in plan:
        block("Definologia Conscienciológica")
        render_definologia(rep, res, display_term(snapshot))
    if "panorama" in plan:
        block("Estatística das Fontes", new_page=False)
        # o que a Busca léxica rende em cada obra e quantos itens dela entram aqui; a EC e o LO pela vitrine, à parte
        listed = {sid: min(n, int(sources[sid].get("total") or n)) for sid, n, on in
                  ((ec, ec_n, ec_lex), (DAC, dac_n, DAC in picked), (LO, lo_n, lo_lex)) if on}
        listed.update({sid: int(sources[sid].get("total") or 0) for sid, on in ((ec, bool(verbetes)), (LO, bool(pensatas)))
                       if on and sid in sources})
        render_panorama(rep, res, listed)
        if verbetes:
            n_v = min(ec_n, len({norm(v.get("title") or "") for v in verbetes}))
            rep.list_item("Verbetes Sugeridos", f": {n_v} listados")
        if pensatas:
            rep.list_item("Pensatas Selecionadas", f": {len(pensatas)} listadas")
    if verbetes:
        block("Enciclopédia da Conscienciologia")
        seen_v: set[str] = set()
        for v in verbetes:
            key = norm(v.get("title") or "")
            if key in seen_v:
                continue
            seen_v.add(key)
            if len(seen_v) > 1:
                rep.blank()
            _verbete_vitrine(rep, v)
            if len(seen_v) >= ec_n:
                break
    elif ec_lex:
        block("Enciclopédia da Conscienciologia")
        seen: set[str] = set()
        for it in take(ec, max(30, ec_n * 10)):  # verbetes distintos: dois trechos do mesmo verbete contam uma vez
            key = norm(it.get("title") or "")
            if key in seen:
                continue
            seen.add(key)
            if len(seen) > 1:
                rep.blank()
            _verbete(rep, it, ec)
            if len(seen) >= ec_n:
                break
    others = [sid for sid in picked if sid not in (ec, DAC, LO)]
    if others:
        block("Fontes Diversas")
        # as 10 melhores entre as obras; com a quantidade mudada na aba, a soma das escolhidas
        others_n = sum(int(chosen[f"lex:{sid}"]) for sid in others if chosen.get(f"lex:{sid}")) or OTHERS_N
        pool = [(it, sources[sid]["label"]) for sid in others for it in take(sid, int(chosen.get(f"lex:{sid}") or others_n))]
        best = _best([dict(it, _src=src) for it, src in pool])[:others_n]
        num = _numbering(rep)
        for it in best:
            _excerpt(rep, it, ppr, num, it["_src"])
    if DAC in picked:
        block("Dicionário de Argumentos da Conscienciologia")
        num = _numbering(rep)
        for it in take(DAC, dac_n):
            _excerpt(rep, it, ppr, num)
    if pensatas or lo_lex:
        block("Léxico de Ortopensatas")
        num = _numbering(rep)
        for it in pensatas or take(LO, lo_n):
            _pensata(rep, it, ppr, num)
    # as demais seções marcadas na aba, na ordem dela, cada bloco do caderno em Heading 2
    extra = [sid for sid in plan if sid not in OWN and not sid.startswith("lex:") and sid in (items or {})]
    if extra and items:
        also_sources, lexexp_items = lexexp_map(res, settings, extra, counts or {})
        ctx = {"snapshot": snapshot, "res": res, "term": display_term(snapshot), "folder": Path(out_path).parent,
               "sources": sources, "lex_items": {}, "also_sources": also_sources, "lexexp_items": lexexp_items,
               "modules": res.get("modules") or {}, "counts": counts or {}}
        h3 = _style(rep, "Heading 3")

        def sub(label: str) -> None:
            if h3:
                rep.heading(label, 3)
            else:
                rep.run(rep.par(), label, bold=True)
            rep.blank()

        current = None
        for sid in extra:
            it = items[sid]
            key, title = docx_block(it)
            if key != current:
                block(BLOCK_TITLES.get(it["tab"], title))
                current = key
            else:
                rep.trim()
                rep.blank(2)
            render_item(rep, sid, it, ctx, sub)
    rep.trim()
    if breaks and final is not None:  # a última seção: em página nova e sem a primeira página diferente
        _next_page(final)
        for el in final.findall(qn("w:titlePg")):
            final.remove(el)
    _fill_header_fields(rep.doc)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rep.save(out_path)
    return out_path


def _bookmark_texts(doc: docx.document.Document) -> dict[str, str]:
    """O texto de cada indicador do corpo (Título, Evento, Número, Data, Professor), na ordem do documento."""
    out: dict[str, list[str]] = {}
    active: dict[str, str] = {}
    for el in doc.element.body.iter(qn("w:bookmarkStart"), qn("w:bookmarkEnd"), qn("w:t")):
        if el.tag == qn("w:bookmarkStart"):
            name = el.get(qn("w:name")) or ""
            if not name.startswith("_"):
                active[el.get(qn("w:id"))] = name
                out.setdefault(name, [])
        elif el.tag == qn("w:bookmarkEnd"):
            active.pop(el.get(qn("w:id")), None)
        else:
            for name in active.values():
                out[name].append(el.text or "")
    return {k: "".join(v).strip() for k, v in out.items()}


def _fill_header_fields(doc: docx.document.Document) -> None:
    """O cabeçalho repete os indicadores por campos REF, que guardam o texto do template («[Tema]», «[00/00/2026]»)
    até o Word atualizar os campos; quem não atualiza (ou abre em outro programa) via esse texto. Aqui o resultado
    guardado de cada REF já é o texto do indicador."""
    values = _bookmark_texts(doc)
    for section in doc.sections:
        for part in (section.header, section.first_page_header, section.even_page_header):
            if part.is_linked_to_previous and part is not section.header:
                continue
            runs = list(part._element.iter(qn("w:r")))
            name, state, first = None, None, None
            for r in runs:
                fld = r.find(qn("w:fldChar"))
                instr = r.find(qn("w:instrText"))
                if fld is not None and fld.get(qn("w:fldCharType")) == "begin":
                    name, state, first = None, "instr", None
                elif instr is not None and state == "instr":
                    words = (instr.text or "").split()
                    if len(words) > 1 and words[0] == "REF":
                        name = words[1]
                elif fld is not None and fld.get(qn("w:fldCharType")) == "separate":
                    state = "result"
                elif fld is not None and fld.get(qn("w:fldCharType")) == "end":
                    name, state, first = None, None, None
                elif state == "result" and name in values:
                    for t in r.findall(qn("w:t")):
                        if first is None:  # o primeiro trecho recebe o texto; os demais ficam vazios
                            t.text, first = values[name], t
                        else:
                            t.text = ""
