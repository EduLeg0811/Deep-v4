"""Uma seção do caderno no Word: `render_item` escolhe, pelo id da seção, o que a desenha. Usado pelo caderno
(`report_docx.build_report`) e pelo MEGACONS (`megacons.build`)."""
from __future__ import annotations

import json
from hashlib import sha256
from typing import Any

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from . import schema
from .exportacao_pesquisa import dimensoes_md, forma_md, sentido_md, taxonomia_md
from .report_docx_base import (
    BLUE,
    GRAY,
    SMALL,
    SOLO_TABS,
    Report,
)
from .report_docx_renders import (
    render_assoc,
    render_canon,
    render_cited,
    render_entries,
    render_module,
    render_neo,
    render_pair_verbetes,
    render_panorama,
    render_hybrid,
    render_semantic,
    render_source,
    render_thesaurus,
    render_thoughts,
    render_usage,
)
from .report_docx_sections import (
    concept_block,
    focus_block,
    graph_section,
    orchestration_block,
    relation_block,
    render_definologia,
    terms_block,
)


def render_inventory(rep: Report, inventory: dict[str, Any], section: str) -> None:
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
        concept_block(rep, {"term": part["term"], "query": part["term"]}, part, part["term"][:1].upper() + part["term"][1:])
        return
    if sid.startswith("termos:"):
        part = (res.get("parts") or [])[int(sid[7:])]
        terms_block(rep, part)
        return
    if sid == "relacao":
        relation_block(rep, (res.get("multi") or {}).get("parts") or [], res.get("relation") or {})
        return
    if sid == "foco":
        focus_block(rep, res.get("focus") or {})
        return
    if sid == "orquestracao":
        orchestration_block(rep, res.get("orchestration") or {})
        return
    if it["tab"] not in SOLO_TABS:
        sub(it["label"] + (":" if it["tab"] == "terminologia" else ""))

    if sid == "grafo":
        graph_section(rep, json.loads((folder / "graph.json").read_text(encoding="utf-8")), folder / "graph.png")
    elif sid in ("definologia", "definologia:cosmo"):
        render_definologia(rep, res, term)  # 1.4.224: a Definição nuclear foi para o bloco Dossiê
    elif sid == "aviso":
        p = rep.par()
        rep.run(p, res.get("aviso") or "", italic=True, size=SMALL, color=GRAY)
    elif sid.startswith("sentido@"):
        slot = schema.conceito(res, sid.split("@", 1)[1])
        rep.markdown_block(sentido_md(slot.get("sense") or {}))
    elif sid.startswith("dimensoes@"):
        rep.markdown_block(dimensoes_md((res.get("blocos") or {}).get(sid.split("@", 1)[1]) or {}))
    elif sid == "taxonomia":
        rep.markdown_block(taxonomia_md(res.get("taxonomia") or {}))
    elif sid.startswith("neo:derivados@"):
        slot = schema.conceito(res, sid.split("@", 1)[1])
        rep.markdown_block("\n".join(forma_md(d) for d in (slot.get("neologia") or {}).get("derived") or []))
    elif sid.startswith("neo:"):
        render_neo(rep, sid[4:], res.get("neologia") or {})
    elif sid == "mod:termos_associados":
        render_assoc(rep, modules.get("termos_associados") or {}, counts[sid])
    elif sid.startswith("bl:"):
        from .arranjos import markdown
        from .receitas import POR_CARD

        cid, _, bterm = sid[3:].partition("@")
        rep.markdown_block(markdown(POR_CARD[cid], (res.get("blocos") or {}).get(bterm) or {},
                                    ((res.get("sinteses") or {}).get(bterm) or {}).get(cid)), size=None)
    elif sid.startswith("inventario:tecnicas@"):
        render_inventory(rep, res["inventarios"][sid.split("@", 1)[1]], sid)
    elif sid.startswith("mod:"):
        render_module(rep, modules.get(sid[4:]) or {})
    elif sid == "panorama":
        listed = {k: len(v) for k, v in lex_items.items()}
        listed.update({k[4:]: n for k, n in counts.items() if k.startswith("lex:") and k[4:] not in listed and n})
        render_panorama(rep, res, listed)
    elif sid == "rel:verbetes":
        render_pair_verbetes(rep, (res.get("relation") or {}).get("pairVerbetes") or [])
    elif sid.startswith("lex:"):
        render_source(rep, sources[sid[4:]], lex_items[sid[4:]])
    elif sid.startswith("lexexp:"):
        render_source(rep, c["also_sources"][sid[7:]], c["lexexp_items"][sid[7:]])
    elif sid == "semantica":
        render_semantic(rep, res, counts[sid])
    elif sid == "hibrida":
        render_hybrid(rep, res, counts[sid])
    elif sid == "citados":
        render_cited(rep, res)
    elif sid == "base":
        render_canon(rep, res)
    elif sid == "verbetes":
        render_entries(rep, res, counts[sid])
    elif sid == "pensatas":
        render_thoughts(rep, res, counts[sid])
    elif sid == "thesaurus":
        render_thesaurus(rep, res, counts[sid])
    elif sid == "relatorio":
        render_usage(rep, snapshot)
