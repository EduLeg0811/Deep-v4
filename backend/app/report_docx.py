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

import json
from hashlib import sha256
from pathlib import Path
from typing import Any

from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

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


def _render_inventory(rep: Report, inventory: dict[str, Any], section: str) -> None:
    from .corpus_integrity import UNKNOWN_REVISION

    state = "Levantamento parcial" if inventory["state"] == "parcial" else "Levantamento concluído"
    rev = inventory.get("corpusRevisionLabel") or inventory.get("corpusRevision") or UNKNOWN_REVISION
    rep.par().add_run(f"{state} · {inventory['term']} · {inventory['acepcao']}")
    rep.par().add_run("Obras: " + (", ".join(inventory["sources"]) or "nenhuma") + f" · Revisão do corpus: {rev}")
    rep.par().add_run(f"{inventory['examined']} parágrafos examinados, {inventory['pending']} pendentes, "
                      f"{len(inventory['itens'])} técnicas sustentadas.")
    rep.par().add_run(inventory["limit"])
    prefix = sha256(section.encode()).hexdigest()[:12]
    for item_number, item in enumerate(inventory["itens"], 1):
        rep.heading(item["nome"], 3)
        p = rep.par()
        p.add_run(item["vinculo"] + " ")
        for evidence_number, support in enumerate(item["evidencias"], 1):
            anchor = f"tec{prefix}{item_number}_{evidence_number}"
            link = OxmlElement("w:hyperlink")
            link.set(qn("w:anchor"), anchor)
            link.append(rep.run(p, f"[{support['citation']}] ", color=BLUE)._r)
            p._p.append(link)
        if item["procedimento"]:
            rep.par().add_run(item["procedimento"])
        for evidence_number, support in enumerate(item["evidencias"], 1):
            p = rep.par()
            bookmark_id = str(len(rep.doc.paragraphs))
            start, end = OxmlElement("w:bookmarkStart"), OxmlElement("w:bookmarkEnd")
            start.set(qn("w:id"), bookmark_id)
            start.set(qn("w:name"), f"tec{prefix}{item_number}_{evidence_number}")
            end.set(qn("w:id"), bookmark_id)
            p._p.append(start)
            p.add_run(f"[{support['citation']}] {support['source']} · §{support['row']}").bold = True
            p._p.append(end)
            rep.par().add_run(support["excerto"])
            for alias in support.get("nomesEquivalentes") or []:
                rep.par().add_run(f"{alias['nome']} · {alias['excerto']}")
            for label in support.get("tec") or []:
                tec_state = label.get("estado") or ("incerta" if label.get("incerto") else "conferida")
                suffix = (" (verificação indisponível)" if tec_state == "indisponivel"
                          else " (incerta)" if tec_state == "incerta" else "")
                rep.par().add_run(f"{label['funcao']}{suffix} · {label['excerto']}")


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
        sub(it["label"] + (":" if it["tab"] == "terminologia" else ""))

    if sid == "grafo":
        _graph_section(rep, json.loads((folder / "graph.json").read_text(encoding="utf-8")), folder / "graph.png")
    elif sid in ("definologia", "definologia:cosmo"):
        _render_definologia(rep, res, term)  # 1.4.224: a Definição nuclear foi para o bloco Dossiê
    elif sid == "aviso":
        p = rep.par()
        rep.run(p, res.get("aviso") or "", italic=True, size=SMALL, color=GRAY)
    elif sid.startswith("neo:"):
        _render_neo(rep, sid[4:], res.get("neologia") or {})
    elif sid == "mod:termos_associados":
        _render_assoc(rep, modules.get("termos_associados") or {}, counts[sid])
    elif sid.startswith("bl:"):
        from .arranjos import POR_CARD, markdown

        cid, _, bterm = sid[3:].partition("@")
        rep.markdown_block(markdown(POR_CARD[cid], (res.get("blocos") or {}).get(bterm) or {},
                                    ((res.get("sinteses") or {}).get(bterm) or {}).get(cid)), size=None)
    elif sid.startswith("inventario:tecnicas@"):
        _render_inventory(rep, res["inventarios"][sid.split("@", 1)[1]], sid)
    elif sid.startswith("mod:"):
        _render_module(rep, modules.get(sid[4:]) or {})
    elif sid == "panorama":
        listed = {k: len(v) for k, v in lex_items.items()}
        listed.update({k[4:]: n for k, n in counts.items() if k.startswith("lex:") and k[4:] not in listed and n})
        _render_panorama(rep, res, listed)
    elif sid == "rel:verbetes":
        _render_pair_verbetes(rep, (res.get("relation") or {}).get("pairVerbetes") or [])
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
