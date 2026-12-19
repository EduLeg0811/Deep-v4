"""Catálogo de seções, capa, blocos estruturais e definologia do Caderno de Estudos (.docx)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from . import hibrida, schema
from .exportacao_pesquisa import dimensoes
from .neology import def_chronology, split_etymology
from .prompts_cards import MODULE_ORDER
from .prompts_multi import blocos_markdown
from .report_docx_base import (
    BLUE,
    COSMO_LABELS,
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


def graph_section(rep: Report, graph: dict[str, Any], png: Path) -> None:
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


def display_term(snapshot: dict[str, Any]) -> str:
    res = snapshot.get("result") or {}
    defin = res.get("definologia") or {}
    gl = res.get("glossary") or {}
    entry = gl.get("matchedTerm") or ""
    # o nome da entrada do glossário só vale quando é o próprio termo (outra grafia)
    term = defin.get("verbete") or (entry if norm(entry) == norm(snapshot["term"]) else "") or snapshot["term"]
    return term[:1].upper() + term[1:]


def module_content(mod: dict[str, Any]) -> str:
    if areas := mod.get("interAreas"):
        from .interdisciplinar import render_areas_md

        return render_areas_md(areas)
    return mod.get("content") or ""


def concept_block(rep: Report, snapshot: dict[str, Any], res: dict[str, Any], term: str) -> None:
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
        one_definition(rep, res, "Não há verbete homônimo na Enciclopédia da Conscienciologia.", SMALL)
    rep.blank(2)

    if res.get("aviso"):  # sem evidência no corpus
        rep.subhead("Síntese Conceitual")
        p = rep.par()
        rep.run(p, res["aviso"], italic=True, size=SMALL, color=GRAY)
        rep.blank(2)

    rep.subhead("Terminologia")
    rep.label_value("Termo de busca", f" {snapshot['term']}")
    if snapshot.get("query") and snapshot["query"] != snapshot["term"]:
        rep.label_value("Expressão léxica", f" {snapshot['query']}")
    # a Terminologia é análise linguística: a Definologia (corpus) fica só no começo do conceito
    modules = res.get("modules") or {}
    for key in MODULE_ORDER:
        if key not in modules:
            continue
        rep.blank()
        rep.label_only(COSMO_LABELS[key])
        mod = modules.get(key) or {}
        if content := module_content(mod):
            rep.markdown_block(content)
        elif mod.get("note"):  # seção não redigida por falta de evidência
            p = rep.par()
            rep.run(p, mod["note"], italic=True, size=SMALL, color=GRAY)
            render_editorial(rep, mod)
        else:
            p = rep.par()
            rep.run(p, f"(indisponível{': ' + mod['error'] if mod.get('error') else ''})", italic=True, size=SMALL, color=GRAY)


def terms_block(rep: Report, part: dict[str, Any]) -> None:
    """Pesquisa só da relação: a Terminologia de um conceito (as seções que leem só a palavra)."""
    term = part["term"][:1].upper() + part["term"][1:]
    rep.heading(f"{term}: Terminologia", 2)
    modules = part.get("modules") or {}
    for key in MODULE_ORDER:
        mod = modules.get(key) or {}
        if not (content := module_content(mod)):
            continue
        rep.blank()
        rep.label_only(COSMO_LABELS[key])
        rep.markdown_block(content)


def shade(cell, fill: str) -> None:
    pr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), fill)
    pr.append(sh)


def borders(table, color: str = "D5DAE3") -> None:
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


def comparison_table(rep: Report, parts: list[str], table: dict[str, Any]) -> None:
    """Tabela comparativa: critério na 1ª coluna, um conceito por coluna."""
    p = rep.par()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.keep_with_next = True
    rep.run(p, table["titulo"], bold=True, size=SMALL, color=BLUE)
    t = rep.doc.add_table(rows=1, cols=len(parts) + 1)
    borders(t)
    heads = ["Critério", *parts]
    for i, text in enumerate(heads):
        c = t.rows[0].cells[i]
        shade(c, "E8EEF7")
        cp = c.paragraphs[0]
        rep.run(cp, text[:1].upper() + text[1:], bold=True, size=SMALL)
    for row in table["linhas"]:
        cells = t.add_row().cells
        shade(cells[0], "F5F7FA")
        rep.run(cells[0].paragraphs[0], row["criterio"], bold=True, size=SMALL)
        for i, text in enumerate(row["celulas"]):
            rep.md_runs(cells[i + 1].paragraphs[0], text, size=SMALL)
    if any("—" in row["celulas"] for row in table["linhas"]):
        rep.run(rep.par(), "— Sem evidência confirmada para esta célula.", italic=True, size=SMALL, color=GRAY)
    rep.blank()


def relation_block(rep: Report, parts: list[str], relation: dict[str, Any]) -> None:
    """Consulta com vários conceitos: a relação entre eles, a partir dos parágrafos em que aparecem juntos."""
    rep.heading("Relação entre " + " e ".join(parts), 2)
    rep.blank()
    if relation.get("totalFound"):
        p = rep.par()
        rep.run(p, f"{relation['totalFound']} parágrafos reúnem os conceitos", size=SMALL, color=GRAY)
    editorial = relation.get("definologia") or {}
    definition = editorial.get("text") or editorial.get("resumo")
    notice = relation.get("aviso") or relation.get("error")
    if notice or not (definition or relation.get("blocos")):
        p = rep.par()
        rep.run(p, notice or "(indisponível)", italic=True, size=SMALL, color=GRAY)
    if definition:
        rep.markdown_block(definition)
    if relation.get("blocos"):
        rep.blank()
        rep.markdown_block(blocos_markdown(relation["blocos"]))
    for tb in relation.get("tabelas") or []:
        comparison_table(rep, parts, tb)


def focus_block(rep: Report, focus: dict[str, Any]) -> None:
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
        out.append((ORCH_LABELS[key], line + (" (IA)" if t.get("origem") == "diretor" else ""), t.get("porque") or ""))
    return out


def orchestration_block(rep: Report, orch: dict[str, Any]) -> None:
    """O card «Como a pesquisa foi organizada»: o que cada aba estudou, e se foi a leitura da IA ou a tabela."""
    rep.heading("Como a Pesquisa foi Organizada", 2)
    rep.blank()
    p = rep.par()
    modelo = f", {orch['modelo']}" if orch.get("modelo") else ""
    src = (f"Orquestrador (IA{modelo}) sobre a tabela de regras" if orch.get("fonte") == "diretor"
           else "Tabela de regras do orquestrador")
    rep.run(p, src + (f" — {orch['erro']}" if orch.get("erro") else "") + ".", italic=True, size=SMALL, color=GRAY)
    for label, what, why in orchestration_lines(orch):
        rep.label_value(label, what)
        if why:
            q = rep.par()
            rep.run(q, why, italic=True, size=SMALL, color=GRAY)


def sem_by_source(res: dict[str, Any]) -> list[tuple[str, int]]:
    """Trechos aprovados da busca semântica (a lista e a reserva) por obra, da que tem mais à que tem menos."""
    sem = res.get("semantic") or {}
    by: dict[str, int] = {}
    for it in [*(sem.get("items") or []), *(sem.get("more") or [])]:
        by[it.get("source") or it.get("indexId") or "?"] = by.get(it.get("source") or it.get("indexId") or "?", 0) + 1
    return sorted(by.items(), key=lambda x: (-x[1], x[0]))


def canon_bases(res: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """[(conceito, base canônica)]: a da pesquisa ou a de cada conceito e, na relação, a que ela leu."""
    if (res.get("canon") or {}).get("items"):
        return [("", res["canon"])]
    rel = (res.get("relation") or {}).get("canon") or {}
    return ([(rel.get("term") or "", rel)] if rel.get("items") else []) + [
        (p["term"], p["canon"]) for p in res.get("parts") or [] if (p.get("canon") or {}).get("items")]


def assoc_lines(mod: dict[str, Any]) -> list[str]:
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
    term = snapshot.get("term") or ""
    conceitos = schema.conceitos(res, term)

    def sentido(conceito: str, slot: dict[str, Any]) -> None:
        sense = slot.get("sense") or {}
        if any(sense.get(k) for k in ("base", "natureza", "polaridade", "notes")):
            label = f"Sentido · {conceito}" if multi.get("parts") else "Sentido"
            add(f"sentido@{conceito}", label, "compreensao")

    def panorama() -> None:  # a Visão geral do app: a estatística das fontes
        if lexical.get("sources") or lexical.get("zeroSources"):
            add("panorama", "Estatística das Fontes", "geral", f"{lexical.get('totalFound', 0)} parágrafos")
        elif lexical.get("skipped") and sem_by_source(res):  # só semântica: os trechos dela por obra
            add("panorama", "Estatística das Fontes", "geral",
                f"{sum(n for _l, n in sem_by_source(res))} trechos da busca semântica")

    orch = res.get("orchestration") or {}
    if orch.get("tipo") not in (None, "conceito"):  # o que cada aba estudou, quando a leitura da consulta muda algo
        add("orquestracao", "Como a Pesquisa foi Organizada", "geral",
            "Orquestrador (IA)" if orch.get("fonte") == "diretor" else "tabela", optional=True)
    if multi.get("parts"):
        panorama()
        if multi.get("mode") == "each":
            for i, part in enumerate(res.get("parts") or []):
                add(f"parte:{i}", f"{part['term']}: definologia, síntese e Terminologia", "compreensao")
                sentido(part["term"], part)
        else:  # só a relação: de cada conceito, a Terminologia (a partir da 1.4.70)
            for i, part in enumerate(res.get("parts") or []):
                if any((m or {}).get("content") for m in (part.get("modules") or {}).values()):
                    add(f"termos:{i}", f"{part['term']}: Terminologia", "compreensao")
                sentido(part["term"], part)
        add("relacao", "Relação entre " + " e ".join(multi["parts"]), "compreensao",
            "com as tabelas comparativas" if (res.get("relation") or {}).get("tabelas") else "")
        pair_v = (res.get("relation") or {}).get("pairVerbetes") or []
        if pair_v:
            add("rel:verbetes", "Verbetes cujo título reúne os conceitos", "interrelacoes", f"{len(pair_v)} verbetes")
    else:
        panorama()
        focus = res.get("focus") or {}
        if focus.get("content"):  # a resposta ao foco da consulta (área, contexto, pergunta), logo após a visão geral
            add("foco", "Foco da Pesquisa", "geral", focus.get("recorte") or "")
        modules = res.get("modules") or {}
        if res.get("aviso"):
            add("aviso", "Sem evidência no corpus", "compreensao", "aviso")
        # a Definologia (o verbete) abre a Compreensão, como no app, seguida dos cards especializados
        add("definologia", "Definologia Conscienciológica", "compreensao")
        sentido(term, res)

        def mod_items(keys: tuple[str, ...], tab: str = "compreensao") -> None:
            for key in keys:
                mod = modules.get(key) or {}
                if mod.get("content") or mod.get("note"):
                    add(f"mod:{key}", COSMO_LABELS[key], tab)

        mod_items(INTER_MODULES, "interrelacoes")
        for key in MODULE_ORDER:
            if key in INTER_MODULES or key in NEO_MODULES or key == "termos_associados":
                continue
            mod = modules.get(key) or {}
            if mod.get("content") or mod.get("note"):
                add(f"mod:{key}", COSMO_LABELS.get(key, key), "terminologia")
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
        assoc = modules.get("termos_associados") or {}
        if assoc.get("content"):
            n = len(assoc_lines(assoc))
            add("mod:termos_associados", "Termos Associados", "neo", "", (20, n, n))
    for conceito, slot in conceitos:
        if derivados := (slot.get("neologia") or {}).get("derived"):
            label = f"Derivados da Neologia · {conceito}" if multi.get("parts") else "Derivados da Neologia"
            add(f"neo:derivados@{conceito}", label, "neo", f"{len(derivados)} derivados")
    blocos_sections(res, add, optional=False)  # 1.6.000: a Compreensão é a dos blocos
    for conceito, blocos in (res.get("blocos") or {}).items():
        if any(dimensoes(blocos)):
            label = f"Dimensões · {conceito}" if multi.get("parts") else "Dimensões"
            add(f"dimensoes@{conceito}", label, "dimensoes", optional=True)
    for term, inventory in (res.get("inventarios") or {}).items():
        n = len(inventory["itens"])
        add(f"inventario:tecnicas@{term}", f"Inventário de Técnicas · {term}", "blocos",
            f"{n} itens sustentados · {inventory['pending']} parágrafos pendentes")
    tax = res.get("taxonomia") or {}
    if tax.get("grupos") or tax.get("groups") or tax.get("singulares"):
        add("taxonomia", "Taxonomia", "taxonomia")
    for s in lexical.get("sources") or []:
        shown, stored = len(s.get("items") or []), len(s.get("items") or []) + len(s.get("more") or [])
        add(f"lex:{s['indexId']}", s["label"], "lexica", f"{s.get('total', shown)} parágrafos na obra",
            (shown, stored, stored), optional=True)
    for s in lexical.get("alsoRead") or []:
        shown, stored = len(s.get("items") or []), len(s.get("items") or []) + len(s.get("more") or [])
        add(f"lexexp:{s['indexId']}", s["label"], "expandida", f"{s.get('total', shown)} parágrafos expandidos",
            (shown, stored, stored), optional=True)
    if hibrida.applies(snapshot):
        n = len(hibrida.fuse(res))
        add("hibrida", "Base Híbrida", "hibrida", f"{n} trechos da léxica e da semântica, sem repetição",
            (min(n, 30), n, n), optional=True)
    sem = res.get("semantic") or {}
    if sem.get("items"):
        n = len(sem["items"]) + len(sem.get("more") or [])
        add("semantica", "Busca Semântica", "semantica", f"{n} trechos guardados", (len(sem["items"]), n, n), optional=True)
    if res.get("citations"):
        add("citados", "Trechos Citados", "citados", f"{len(res['citations'])} trechos")
    for key, label in (("verbetes", "Verbetes Sugeridos"), ("pensatas", "Pensatas Selecionadas")):
        if res.get(key):
            n = len(res[key]) + len(res.get(key + "More") or [])
            add(key, label, key, f"{n} guardados", (len(res[key]), n, n))
    concepts = [c for c in ((res.get("thesaurus") or {}).get("expand") or {}).get("concepts") or [] if c.get("known")]
    if concepts:
        n = max(len((c.get("relations") or {}).get("related") or []) for c in concepts)
        add("thesaurus", "Formas e Termos Relacionados", "formas", "termos que andam com o conceito" if n else "",
            (n, n, n) if n else None)
    if folder is not None and (folder / "graph.png").is_file() and (folder / "graph.json").is_file():
        add("grafo", "Grafo Relacional", "grafo", "imagem e temas")
    bases = canon_bases(res)
    if bases:
        add("base", "Canônica", "base", f"{sum(len(b['items']) for _, b in bases)} trechos lidos pelos cards")
    if res.get("llm"):
        add("relatorio", "Relatório da Pesquisa", "relatorio", "tempo, tokens e custo", optional=True)
    return items


def blocos_sections(res: dict[str, Any], add: Any, optional: bool = True) -> None:
    """ADR 0004 e 0005: os cards montados de `result.blocos` (arranjo «caderno_blocos»); desde a 1.6.000, no caderno
    padrão (`optional=False`). Id «bl:<card>@<conceito>»."""
    from .arranjos import tem_itens
    from .receitas import POR_ARRANJO, POR_CARD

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


def docx_cover(rep: Report, snapshot: dict[str, Any], term: str) -> None:
    """Abertura: o termo, a data do caderno e os dados gerais da pesquisa, em lista."""
    from datetime import datetime

    res = snapshot.get("result") or {}
    st = snapshot.get("settings") or {}
    comp_effort = st.get("compEffort") or ""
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
    from . import acepcao, corpus_integrity

    main_term = snapshot.get("term") or term
    concept_names = list(multi.get("parts") or [main_term])
    sense_rows = []
    for c_name in concept_names:
        chosen = acepcao.resolved_sense(c_name, st, main_term=main_term, result=res)
        if chosen:
            sense_rows.append(f"{c_name}: {chosen}" if len(concept_names) > 1 else chosen)
    sense_label = "; ".join(sense_rows)
    corpus_rev = corpus_integrity.format_revision(res)
    rows = [
        ("Termo de entrada", main_term),
        ("Consulta léxica", lexical.get("query") or snapshot.get("query") or ""),
        ("Acepção estudada", sense_label) if sense_label else None,
        ("Conceitos", " e ".join(multi["parts"]) + (" (cada um e a relação)" if multi.get("mode") == "each" else " (só a relação)"))
        if multi.get("parts") else None,
        ("Revisão do corpus", corpus_rev),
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


def render_definologia(rep: Report, res: dict[str, Any], term: str) -> None:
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
    one_definition(rep, res, f"Não há verbete homônimo de «{term}» na Enciclopédia da Conscienciologia.")


def one_definition(rep: Report, res: dict[str, Any], no_verbete: str, size: Any = None) -> None:
    """Sem verbete, uma definição só: a principal do glossário ou, sem ele, o parágrafo do corpus que melhor
    define o termo (sentido pelo corpus)."""
    gl = res.get("glossary") or {}
    prim = gl.get("primary")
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


def render_editorial(rep: Report, mod: dict[str, Any]) -> None:
    """Card sem base: a interpretação editorial, uma linha em branco abaixo do aviso."""
    if mod.get("editorial"):
        rep.blank()
        rep.run(rep.par(), "Interpretação editorial:", bold=True, italic=True, size=SMALL)  # como a «Definição editorial»
        rep.markdown_block(mod["editorial"])
