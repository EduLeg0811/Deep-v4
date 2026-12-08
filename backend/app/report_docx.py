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
    _meta_parts,
    log,
)
from .report_docx_renders import (
    _NEO_VIA,
    _block,
    _lex_items,
    _lexexp_map,
    _neo_row,
    _neo_where,
    _render_assoc,
    _render_canon,
    _render_cited,
    _render_entries,
    _render_module,
    _render_neo,
    _render_pair_verbetes,
    _render_panorama,
    _render_semantic,
    _render_source,
    _render_thesaurus,
    _render_thoughts,
    _render_usage,
    _shown,
)
from .report_docx_sections import (
    _assoc_lines,
    _borders,
    _canon_bases,
    _comparison_table,
    _concept_block,
    _cover,
    _display_term,
    _focus_block,
    _graph_section,
    _one_definition,
    _orchestration_block,
    _relation_block,
    _render_definologia,
    _render_editorial,
    _sem_by_source,
    _shade,
    _terms_block,
    catalog,
    orchestration_lines,
    resolve_count,
)
from .report_docx_item import _render_inventory, render_item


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
    term = _display_term(snapshot)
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

    _cover(rep, snapshot, term)
    if "sumario" in plan:
        rep.toc()
    rep.section_break(cover=True)

    sources = {s["indexId"]: s for s in (res.get("lexical") or {}).get("sources") or []}
    lex_items = {sid[4:]: _lex_items(res, settings, sources[sid[4:]], counts[sid])
                 for sid in plan if sid.startswith("lex:")}
    also_sources, lexexp_items = _lexexp_map(res, settings, plan, counts)
    modules = res.get("modules") or {}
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
