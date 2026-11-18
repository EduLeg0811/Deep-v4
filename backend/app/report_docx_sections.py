"""Catálogo de seções, capa, blocos estruturais e definologia do Caderno de Estudos (.docx)."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .bloco import substitui
from .neology import def_chronology, split_etymology
from .prompts import MODULE_ORDER, legacy_modules
from .report_docx_base import (
    APROF_AFTER,
    APROF_BEFORE,
    APROF_MODULES,
    BLUE,
    COSMO_LABELS,
    DOSSIE_ORDER,
    EFFORT_PT,
    GRAY,
    GROUP_COLORS,
    INTER_MODULES,
    META,
    NEO_MODULES,
    SEARCH_PT,
    SMALL,
    TAB_LABELS,
    Report,
)
from .textutil import norm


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


def _concept_block(rep: Report, snapshot: dict[str, Any], res: dict[str, Any], term: str) -> None:
    """Um conceito no caderno: definologia, síntese conceitual e Terminologia."""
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


def _terms_block(rep: Report, part: dict[str, Any]) -> None:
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


def _comparison_table(rep: Report, parts: list[str], table: dict[str, Any]) -> None:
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


def _relation_block(rep: Report, parts: list[str], relation: dict[str, Any]) -> None:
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


def _focus_block(rep: Report, focus: dict[str, Any]) -> None:
    """O card «Foco da pesquisa»: a intenção da consulta e a resposta pelo corpus."""
    rep.heading("Foco da Pesquisa", 2)
    rep.blank()
    p = rep.par()
    rep.run(p, focus.get("intencao") or "", italic=True, size=SMALL, color=GRAY)
    rep.blank()
    rep.markdown_block(focus.get("content") or "")


def orchestration_lines(orch: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(aba, o que ela estudou, por quê) de cada instrução do orquestrador, na ordem das abas."""
    from .orchestrator import TAB_LABELS as ORCH_LABELS, TABS

    out = []
    for key in TABS:
        t = (orch.get("abas") or {}).get(key) or {}
        what = (", ".join(t.get("termos") or []) or t.get("objetivo") or t.get("consulta") or t.get("foco")
                or ", ".join(t.get("prioridades") or []) or "")
        scope = t.get("escopo") or ""
        line = f"{scope}: {what}" if scope and what else scope or what
        out.append((ORCH_LABELS[key], line + (" (diretor)" if t.get("origem") == "diretor" else ""), t.get("porque") or ""))
    return out


def _orchestration_block(rep: Report, orch: dict[str, Any]) -> None:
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


def _sem_by_source(res: dict[str, Any]) -> list[tuple[str, int]]:
    """Trechos aprovados da busca semântica (a lista e a reserva) por obra, da que tem mais à que tem menos."""
    sem = res.get("semantic") or {}
    by: dict[str, int] = {}
    for it in [*(sem.get("items") or []), *(sem.get("more") or [])]:
        by[it.get("source") or it.get("indexId") or "?"] = by.get(it.get("source") or it.get("indexId") or "?", 0) + 1
    return sorted(by.items(), key=lambda x: (-x[1], x[0]))


def _canon_bases(res: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """[(conceito, base canônica)]: a da pesquisa ou a de cada conceito e, na relação, a que ela leu."""
    if (res.get("canon") or {}).get("items"):
        return [("", res["canon"])]
    rel = (res.get("relation") or {}).get("canon") or {}
    return ([(rel.get("term") or "", rel)] if rel.get("items") else []) + [
        (p["term"], p["canon"]) for p in res.get("parts") or [] if (p.get("canon") or {}).get("items")]


def _assoc_lines(mod: dict[str, Any]) -> list[str]:
    """Termos Associados: os itens numerados (os descritos pela IA e, depois, os candidatos seguintes)."""
    lines = [x.strip() for x in f"{mod.get('content') or ''}\n{mod.get('contentMore') or ''}".splitlines()]
    return [x for x in lines if re.match(r"^\**\s*\d", x)]


def catalog(snapshot: dict[str, Any], folder: Path | None = None) -> list[dict[str, Any]]:
    """As seções que esta pesquisa realmente tem, na ordem padrão do caderno."""
    res = snapshot.get("result") or {}
    items: list[dict[str, Any]] = []

    def add(sid: str, label: str, tab: str, hint: str = "", count: tuple[int, int, int] | None = None,
            optional: bool = False) -> None:
        it = {"id": sid, "label": label, "tab": tab, "tabLabel": TAB_LABELS[tab], "hint": hint}
        if optional:  # fora do caderno padrão (marca-se na aba Caderno)
            it["optional"] = True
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
    blocos_sections(res, add, optional=not substitui(snapshot.get("settings") or {}))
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


def blocos_sections(res: dict[str, Any], add: Any, optional: bool = True) -> None:
    """ADR 0004, fase 5: os cards montados de `result.blocos` (arranjo «caderno_blocos»), fora do caderno padrão;
    na fase 8, com a aba «Compreensão (blocos)» marcada (os blocos substituem os cards), dentro. Id «bl:<card>@<conceito>»."""
    from .arranjos import POR_ARRANJO, POR_CARD, tem_itens

    todos = res.get("blocos") or {}
    for term, blocos in todos.items():
        for cid in POR_ARRANJO["caderno_blocos"].cards:
            card = POR_CARD[cid]
            n = tem_itens(card, blocos)
            if n:
                label = card.titulo if len(todos) == 1 else f"{term}: {card.titulo}"
                add(f"bl:{cid}@{term}", label, "blocos", f"{n} itens", optional=optional)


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
