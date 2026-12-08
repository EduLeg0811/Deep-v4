"""As tabelas comparativas entre os conceitos (aba Relação): a «lado a lado» montada dos blocos do núcleo e as de
comparação escritas pela IA, com cada célula conferida nos trechos."""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from . import blocos_run, evidence, mainserver as ms
from .citations import CitationBank, ids_in, normalize_cite_punctuation, prompt_ids, verify
from .prompts_multi import (TABELAS_CITE, TABELAS_COMPARA_SYSTEM, TABELAS_SCHEMA, TABELAS_SYSTEM, blocos_markdown,
                            plan_focus, tabelas_user)
from .steps import Cancelled, _cache_mode, card_model
from .textutil import norm, plain

log = logging.getLogger("deepresearch.pipeline")


def _comparison_tables(parts: list[str], r: dict[str, Any], excerpts: str, st: dict[str, Any],
                       llm_trace: list[dict[str, Any]], bank: CitationBank | None = None,
                       nucleos: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Tabelas comparativas entre os conceitos (aba Relação). `nucleos`: os blocos do núcleo de cada conceito
    (Definologia, Caracterologia, Relações). Com eles (1.6.003), a tabela «lado a lado» sai montada pelo código
    (blocos_run.lado_a_lado) e a IA escreve só as de comparação; sem eles (pesquisa antiga, falha), a IA monta todas a
    partir do dossiê ou do glossário."""
    t0 = time.perf_counter()
    rel = r.get("relation") or {}
    nucleos = {
        p: {bid: {**block, "itens": [item for item in block.get("itens") or []
                                     if item.get("sustentacao") != "indisponivel"]}
            for bid, block in b.items()}
        for p, b in (nucleos or {}).items() if b
    }
    lado = blocos_run.lado_a_lado(parts, nucleos) if nucleos else None
    per_part: dict[str, str] = {}
    for slot in r.get("parts") or []:
        text = (blocos_run.nucleo_material(nucleos[slot["term"]]) if slot["term"] in nucleos else "") or (
            (slot.get("glossary") or {}).get("context") or "")
        if not text and slot.get("definologia"):
            text = plain(slot["definologia"]["text"])
        if text:
            per_part[slot["term"]] = str(text)
    if bank is None:
        return {"tabelas": [], "tabelasMs": 0, "tabelasNote": "Sem trechos disponíveis para conferir as células."}
    valid = bank.ids()
    relation_fields = (
        ("Definição", {norm(row["term"]): row["text"] for row in (rel.get("definologia") or {}).get("parts") or []}),
        ("Papel distintivo", {norm(row["titulo"]): row["texto"] for row in
                             ((rel.get("blocos") or {}).get("distincoes") or {}).get("itens") or []}),
    )
    published_rows = []
    for criterion, by_part in relation_fields:
        cells = [by_part.get(norm(part), "") for part in parts]
        # Essas frases já passaram pela conferência da Relação. Reutilize o cotejo por inteiro.
        if all(refs and refs <= valid for refs in map(ids_in, cells)):
            published_rows.append({"criterio": criterion, "celulas": [normalize_cite_punctuation(cell) for cell in cells]})
    if lado:
        complete = {row["criterio"] for row in published_rows}
        lado["linhas"] = [row for row in lado["linhas"] if row["criterio"] not in complete]
    if not per_part and not excerpts:
        excerpts = (r.get("glossary") or {}).get("context") or ""
    user = tabelas_user(parts, per_part, blocos_markdown(rel.get("blocos")), excerpts,
                        plan_focus(st.get("queryPlan"), st.get("porteiraTyped") or ""))
    scope = prompt_ids(user) & valid
    direct_scope = ids_in(lado) & valid
    if not (scope or direct_scope or published_rows):
        return {"tabelas": [], "tabelasMs": 0, "tabelasNote": "Sem evidência no corpus para cotejar os conceitos."}
    generated = []
    error = ""
    if scope:
        try:
            base_system = TABELAS_COMPARA_SYSTEM if lado or published_rows else TABELAS_SYSTEM
            system = f"{base_system}\n\n{TABELAS_CITE}"
            model, effort = card_model("tabelas", st)
            raw = ms.llm(system, user, model=model, effort=effort, verbosity="medium", rag=False,
                         trace=llm_trace, response_schema=TABELAS_SCHEMA, hedge_after=60, cache=_cache_mode(st))
            generated = json.loads(raw).get("tabelas") or []
        except Cancelled:
            raise
        except Exception as exc:
            log.exception("Geração das tabelas de %s falhou", parts)
            error = str(exc)[:300]
    try:
        inputs = []
        prompts = []
        table_rows = []
        scoped = [(lado, direct_scope)] if lado and lado["linhas"] else []
        scoped.extend((table, scope) for table in generated)
        for table, allowed in scoped:
            title = str(table.get("titulo") or "").strip()
            if not title:
                continue
            rows = []
            for row in table.get("linhas") or []:
                criterion = str(row.get("criterio") or "").strip()
                if not criterion:
                    continue
                offset = len(inputs)
                cells = list(row.get("celulas") or [])[:len(parts)]
                cells += [""] * (len(parts) - len(cells))
                for part, cell in zip(parts, cells):
                    text = str(cell).strip()
                    inputs.append(verify(text if text != "—" else "", allowed)[:2])
                    prompts.append(f"O que se pode afirmar sobre «{part}» no critério «{criterion}»? Julgue a célula inteira.")
                rows.append((criterion, slice(offset, len(inputs))))
            table_rows.append((title, rows, table.get("origem")))
        texts = {x["id"]: x["text"] for x in bank.export(scope | direct_scope) if x.get("text")}
        checked = evidence.check_texts(inputs, texts, prompts=prompts, joint=True, whole=True, stage="tabelas.sustentacao")
        tables = []
        incomplete = 0
        for title, candidates, origin in table_rows:
            rows = list(published_rows) if origin == "blocos" else []
            for criterion, span in candidates:
                cells = [normalize_cite_punctuation(item["text"]) or "—" for item in checked[span]]
                filled = sum(cell != "—" for cell in cells)
                if filled and (origin == "blocos" or filled == len(cells)):
                    rows.append({"criterio": criterion, "celulas": cells})
                elif filled:
                    incomplete += 1
            if rows:
                tables.append({"titulo": title, "linhas": rows, **({"origem": origin} if origin else {})})
        if published_rows and not (lado and lado["linhas"]):
            tables.insert(0, {"titulo": "Os conceitos lado a lado", "linhas": published_rows, "origem": "blocos"})
        rejected = sum(bool(body) and not item["text"] for (body, _), item in zip(inputs, checked))
        return {"tabelas": tables, "tabelasMs": round((time.perf_counter() - t0) * 1000),
                **({"tabelasCelulasSemApoio": rejected} if rejected else {}),
                **({"tabelasLinhasIncompletas": incomplete} if incomplete else {}),
                **({"tabelasError": error} if error else {}),
                **({"tabelasNote": "A sustentação das células não pôde ser verificada."}
                   if not tables and evidence.publication_state(checked) == "indisponivel" else
                   {"tabelasNote": "Sem evidência confirmada para um cotejo completo."} if not tables else {})}
    except Cancelled:
        raise
    except Exception as exc:
        log.exception("Tabelas comparativas de %s falharam", parts)
        return {"tabelas": [], "tabelasMs": round((time.perf_counter() - t0) * 1000), "tabelasError": str(exc)[:300]}
