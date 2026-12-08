"""A acepção do termo na porteira (1.4.211): quando o corpus usa o termo em mais de um sentido («consciência»: o ser
— a conscin, a consciex — e a lucidez, o estado de estar consciente), a IA lista as acepções e propõe a que a
pesquisa estuda; a pessoa confirma na porteira. A acepção escolhida vai ao sentido que todos os cards leem e ao
objetivo da revisão do Orquestrador; a nota da base canônica não muda (a base e o cache da Decisions continuam os
mesmos)."""
from __future__ import annotations

import json
import logging
from typing import Any

from . import corpus_gate, mainserver as ms
from .config import role_model
from .prompts_common import schema_obj

log = logging.getLogger("deepresearch.acepcao")

MAX = 4

SYSTEM = """Você é terminólogo da Conscienciologia. Recebe um TERMO e trechos do corpus em que ele aparece.

Diga se o corpus usa o termo em MAIS DE UM sentido técnico distinto, de modo que estudar um ou outro daria
pesquisas diferentes («consciência»: o ser, a conscin ou consciex, × a lucidez, o estado de estar consciente).
Variações de ênfase, aspectos, locuções especificadas («termo de X») ou aplicações do mesmo conceito/processo a
objetos diferentes NÃO são acepções distintas: nesses casos, devolva «acepcoes» vazia.

- «acepcoes»: vazia se o termo tem um sentido só no corpus; senão, 2 a 4, cada uma com «rotulo» (1 a 3 palavras,
  minúsculas: «o ser», «a lucidez») e «descricao» (uma frase curta, em português comum, que um leitor use para saber
  de qual se trata).
- «estudada»: o índice (a partir de 0) da acepção principal no corpus, a que uma pesquisa sobre o termo, sem outra
  indicação, deve estudar.
Apoie-se nos trechos e no uso do termo na Conscienciologia; não invente acepções que o corpus não usa."""

SCHEMA = schema_obj({"acepcoes": {"type": "array", "items": schema_obj({"rotulo": {"type": "string"},
                                                            "descricao": {"type": "string"}})},
               "estudada": {"type": "integer"}})


SAMPLE_PER_SOURCE, SAMPLE_POOL, SAMPLE_MIN_CHARS, SAMPLE_CHARS = 10, 80, 160, 420


def sample(term: str, sources: list[str]) -> list[str]:
    """Parágrafos variados com o termo: de cada obra, espalhados pela ordem do BM25 e com algum corpo (o topo do BM25
    são frases curtas e densas no termo, quase sempre num sentido só)."""
    from .textutil import plain

    out: list[str] = []
    for sid in sources:
        try:
            rows = corpus_gate.lingua.occurrences(term, sid, SAMPLE_POOL, "bm25").get("results") or []
        except Exception:  # noqa: BLE001 — a obra fora do ar não impede a leitura das outras
            log.warning("Trechos de %r em %s indisponíveis para as acepções", term, sid, exc_info=True)
            continue
        texts = [t for r in rows if len(t := plain(r.get("text") or "")) >= SAMPLE_MIN_CHARS]
        step = max(1, len(texts) // SAMPLE_PER_SOURCE)
        out += [t[:SAMPLE_CHARS] for t in texts[::step][:SAMPLE_PER_SOURCE]]
    return out


def propose(term: str, excerpts: list[str], st: dict[str, Any] | None = None, cache: Any = "use") -> dict[str, Any] | None:
    """{lista: [{rotulo, descricao}], estudada}, ou None (um sentido só, sem trechos, ou a IA falhou)."""
    if not term.strip() or not excerpts:
        return None
    user = f"TERMO: {term}\n\nTRECHOS DO CORPUS:\n" + "\n".join(f"- {x}" for x in excerpts)
    model, effort = role_model(st or {}, "raro")
    try:
        data = json.loads(ms.llm(SYSTEM, user, model=model, effort=effort, verbosity="low", rag=False,
                                 max_output_tokens=500, response_schema=SCHEMA, cache=cache))
    except Exception:  # noqa: BLE001 — sem a acepção, a pesquisa segue como antes
        log.warning("Acepções de %r indisponíveis", term, exc_info=True)
        return None
    return clean(data)


def clean(data: dict[str, Any]) -> dict[str, Any] | None:
    items = [{"rotulo": r, "descricao": d} for x in data.get("acepcoes") or []
             if (r := str(x.get("rotulo") or "").strip()[:40]) and (d := str(x.get("descricao") or "").strip()[:240])][:MAX]
    if len(items) < 2:
        return None
    k = data.get("estudada")
    return {"lista": items, "estudada": k if isinstance(k, int) and 0 <= k < len(items) else 0}


def _clean_list(values: Any) -> list[str]:
    if not isinstance(values, (list, tuple)):
        return []
    return [s for x in values if (s := str(x or "").strip())]


def resolve_sense(term: str, st: dict[str, Any] | None = None, *, main_term: str | None = None,
                  result: dict[str, Any] | None = None) -> tuple[str | None, list[str]]:
    """Resolvedor puro de acepção com precedência explícita:
    1) acepção escolhida em `settings.concepts[]` para o termo correspondente;
    2) acepção global `settings.acepcao` quando o conceito for o termo principal;
    3) registro persistido em `result.acepcoes` (sempre distinto de descrições inferidas do corpus);
    4) None quando ausente.
    """
    from .textutil import norm

    settings = st or {}
    key = norm(term)
    if key:
        for entry in settings.get("concepts") or []:
            if not isinstance(entry, dict):
                continue
            label = str(entry.get("termo") or entry.get("term") or "").strip()
            if label and norm(label) == key:
                chosen = str(entry.get("acepcao") or "").strip()
                if chosen:
                    return chosen, _clean_list(entry.get("acepcaoOutras"))
                break
    if main_term is None or (key and key == norm(main_term)):
        chosen = str(settings.get("acepcao") or "").strip()
        if chosen:
            return chosen, _clean_list(settings.get("acepcaoOutras"))
    saved = (result or {}).get("acepcoes")
    if isinstance(saved, dict) and key:
        for saved_term, meta in saved.items():
            if norm(str(saved_term)) != key:
                continue
            if isinstance(meta, str) and meta.strip():
                return meta.strip(), []
            if isinstance(meta, dict):
                chosen = str(meta.get("acepcao") or "").strip()
                if chosen:
                    return chosen, _clean_list(meta.get("outras") or meta.get("acepcaoOutras"))
    return None, []


def resolved_sense(term: str, st: dict[str, Any] | None = None, *, main_term: str | None = None,
                   result: dict[str, Any] | None = None) -> str | None:
    """Retorna apenas a acepção escolhida para `term`, ou None quando ausente."""
    chosen, _ = resolve_sense(term, st, main_term=main_term, result=result)
    return chosen


def concept_senses(terms: list[str], st: dict[str, Any] | None = None, *, main_term: str | None = None,
                   result: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    """Mapa persistível {termo_original: {acepcao, outras}} com as acepções confirmadas pelo usuário."""
    out: dict[str, dict[str, Any]] = {}
    for t in terms:
        label = str(t or "").strip()
        if not label:
            continue
        chosen, others = resolve_sense(label, st, main_term=main_term, result=result)
        out[label] = {"acepcao": chosen, **({"outras": others} if others else {})}
    return out


def _normalize_sources(raw: list[Any], *, collapse_ec: bool = True) -> list[str]:
    from .run_common import one_encyclopedia

    cleaned = list(dict.fromkeys(
        s for item in raw if (s := str(item or "").strip().lower()) and s != "__none__"
    ))
    return one_encyclopedia(cleaned) if collapse_ec else cleaned


def resolve_scope(st: dict[str, Any] | None = None, *, result: dict[str, Any] | None = None,
                  available: list[str] | None = None, default_sources: list[str] | None = None) -> dict[str, Any]:
    """Resolve o escopo efetivo de obras diferenciando seleção vazia explícita de ausência de seleção.

    Na pós-edição (`result` presente), dá precedência às obras registradas na pesquisa (`result.scope` ou
    `result.provenance.sources`). Em arquivos antigos sem seleção registrada, cai no fallback informado.
    """
    settings = st or {}
    res = result if isinstance(result, dict) else None

    if res is not None:
        scope = res.get("scope")
        if isinstance(scope, dict):
            if scope.get("explicitEmpty"):
                return {"sources": [], "explicitEmpty": True, "origin": "result.scope"}
            recorded = scope.get("sources")
            if isinstance(recorded, list) and recorded:
                return {"sources": _normalize_sources(recorded), "explicitEmpty": False, "origin": "result.scope"}
        prov_sources = (res.get("provenance") or {}).get("sources")
        if isinstance(prov_sources, list) and prov_sources:
            ids = [r["indexId"] for r in prov_sources if isinstance(r, dict) and r.get("indexId")]
            if ids:
                return {"sources": _normalize_sources(ids), "explicitEmpty": False, "origin": "result.provenance"}

    if "sources" in settings and settings["sources"] is not None:
        raw_sources = settings["sources"]
        if isinstance(raw_sources, (list, tuple)):
            normalized = _normalize_sources(list(raw_sources))
            if not normalized:
                return {"sources": [], "explicitEmpty": True, "origin": "settings.empty"}
            return {"sources": normalized, "explicitEmpty": False, "origin": "settings"}

    if res is not None and isinstance((res.get("provenance") or {}).get("sources"), list):
        # provenance.sources == [] sem settings.sources: se houver fallback explícito, respeita ausência
        pass

    fallback = available if available is not None else (default_sources if default_sources is not None else [])
    return {"sources": _normalize_sources(list(fallback)), "explicitEmpty": False, "origin": "fallback"}


def line(st: dict[str, Any], *, term: str | None = None, main_term: str | None = None,
         result: dict[str, Any] | None = None) -> str:
    """O que os cards leem da acepção escolhida e da explicação/nuance informada na porteira (vazio sem elas)."""
    if term is not None:
        chosen, others = resolve_sense(term, st, main_term=main_term, result=result)
    else:
        chosen = str(st.get("acepcao") or "").strip() or None
        others = _clean_list(st.get("acepcaoOutras"))
    user_sense = str((st or {}).get("userSense") or "").strip()
    parts: list[str] = []
    if chosen:
        parts.append(
            f"\n\nACEPÇÃO ESTUDADA (confirmada na porteira): {chosen}."
            + (f" Não trate das outras acepções do termo ({'; '.join(others)}): o trecho que fala delas não sustenta "
               "item deste card." if others else "")
        )
    if user_sense and user_sense != chosen:
        parts.append(
            f"\n\nEXPLICAÇÃO / NUANCE DO PESQUISADOR (informada na porteira): {user_sense}. "
            "Priorize esta abordagem e sentido específico ao interpretar o conceito e selecionar os trechos."
        )
    return "".join(parts)
