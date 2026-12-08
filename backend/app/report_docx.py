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

from pathlib import Path
from typing import Any

from docx.shared import Pt

from . import megacons
from .report_docx_base import (
    ASPECT_PT,
    BLOCK_TITLES,
    BLUE,
    BULLET_SEP,
    COSMO_LABELS,
    EFFORT_PT,
    GRAY,
    GROUP_COLORS,
    INTER_MODULES,
    META,
    NEO_MODULES,
    SEARCH_PT,
    SMALL,
    SOLO_TABS,
    STEP_LABELS,
    TAB_LABELS,
    THESAURUS_KINDS,
    VIA_PT,
    Report,
    meta_parts,
    log,
)
from .report_docx_renders import (
    NEO_VIA,
    docx_block,
    caderno_lex_items,
    lexexp_map,
    neo_row,
    neo_where,
    render_assoc,
    render_canon,
    render_cited,
    render_entries,
    render_module,
    render_neo,
    render_pair_verbetes,
    render_panorama,
    render_semantic,
    render_source,
    render_thesaurus,
    render_thoughts,
    render_usage,
    showcase_shown,
)
from .report_docx_sections import (
    assoc_lines,
    borders,
    canon_bases,
    comparison_table,
    concept_block,
    docx_cover,
    display_term,
    focus_block,
    graph_section,
    one_definition,
    orchestration_block,
    relation_block,
    render_definologia,
    render_editorial,
    sem_by_source,
    shade,
    terms_block,
    catalog,
    orchestration_lines,
    resolve_count,
)
from .report_docx_item import render_inventory, render_item


def default_plan(items: list[dict[str, Any]]) -> list[str]:
    """As seções do caderno padrão: todas, menos as opcionais."""
    return [c["id"] for c in items if not c.get("optional")]


def caderno_megacons(snapshot: dict[str, Any]) -> bool:
    """A escolha salva prevalece sobre o formato inicial da Busca Corpus."""
    saved = snapshot.get("caderno") or {}
    return bool(saved.get("megacons", not saved and (snapshot.get("settings") or {}).get("researchMode") == "corpus"))


def initial_plan(snapshot: dict[str, Any], items: list[dict[str, Any]]) -> list[str]:
    if (snapshot.get("settings") or {}).get("researchMode") == "corpus":
        return [it["id"] for it in items if it["tab"] in ("lexica", "semantica", "verbetes", "pensatas")]
    return default_plan(items)


def build_report(snapshot: dict[str, Any], out_path: Path, plan: list[str] | None = None) -> Path:
    """Monta o caderno: abertura (sempre) e as seções de `plan`, na ordem dada. Sem `plan`, vale a escolha
    salva na aba Caderno (`caderno.sections`) ou, sem ela, todas as seções na ordem padrão. As quantidades
    vêm de `caderno.counts` (o padrão de cada seção, sem escolha)."""
    res = snapshot.get("result") or {}
    term = display_term(snapshot)
    folder = Path(out_path).parent
    items = {c["id"]: c for c in catalog(snapshot, folder)}
    caderno = snapshot.get("caderno") or {}
    if plan is None:
        plan = caderno.get("sections") or initial_plan(snapshot, list(items.values()))
    plan = [sid for sid in plan if sid in items]
    settings = snapshot.get("settings") or {}
    counts = {sid: resolve_count(it.get("count"), (caderno.get("counts") or {}).get(sid)) for sid, it in items.items()}
    if caderno_megacons(snapshot):
        chosen = {k: counts[k] for k in caderno.get("counts") or {} if k in counts}  # as que o usuário mudou
        return megacons.build(snapshot, out_path, plan, settings, items=items, counts=counts, chosen=chosen)
    rep = Report()

    docx_cover(rep, snapshot, term)
    if "sumario" in plan:
        rep.toc()
    rep.section_break(cover=True)

    sources = {s["indexId"]: s for s in (res.get("lexical") or {}).get("sources") or []}
    lex_items = {sid[4:]: caderno_lex_items(res, settings, sources[sid[4:]], counts[sid])
                 for sid in plan if sid.startswith("lex:")}
    also_sources, lexexp_items = lexexp_map(res, settings, plan, counts)
    modules = res.get("modules") or {}
    block = None
    for sid in plan:
        if sid == "sumario":
            continue
        it = items[sid]
        key, title = docx_block(it)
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
