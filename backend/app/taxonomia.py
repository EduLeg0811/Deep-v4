"""Taxonomia emergente da Base Canônica (Deep Research, aba opcional «Taxonomia», default desligada).

Estratifica a Base Canônica em grupos reais de afinidade de conteúdo em 3 movimentos auditáveis:
1. **Descoberta indutiva (LLM estruturado)**: lê a vista aérea dos trechos `[T#]` e propõe de 4 a 8 categorias
   específicas do tema (proibindo rótulos genéricos como «Aspectos Gerais»), adaptadas à natureza do conceito.
2. **Estratificação fechada (Decisions API)**: classifica cada trecho `[T#]` contra as categorias descobertas mais
   a válvula de escape honesta `singular` («Aportes Singulares»). Se >25% (e ≥6 trechos) caírem em `singular`,
   tenta promover 1–2 grupos extras a partir da sobra; grupos com ≤1 trecho são absorvidos em «Aportes Singulares».
3. **Síntese referenciada, subgrupos e micro-rótulos**: gera síntese curta fiel a `[T#]` para cada grupo, subgrupos
   para grupos densos (≥8 trechos ou >35% da base) e micro-rótulos individuais (2–5 palavras) para «Aportes Singulares».
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from . import mainserver as ms
from .config import role_model
from .rerank import sense_input
from .textutil import norm, plain

log = logging.getLogger("deepresearch.taxonomia")

SINGULAR_ID = "singular"
MIN_ITEMS = 4          # base menor que isto não justifica estratificação taxonômica
MAX_OVERVIEW_ITEMS = 120
OVERVIEW_CHARS = 240
SUBGROUP_MIN_ITEMS = 8
SUBGROUP_SHARE_MIN = 0.35
SINGULAR_PROMOTE_SHARE = 0.25
SINGULAR_PROMOTE_MIN = 6

DISCOVER_SYSTEM = """Você é um estrategista e taxonomista da Conscienciologia.
Olhando de cima para a Base Canônica de trechos [T#] de um conceito, descubra os GRUPOS REAIS de afinidade de conteúdo
deste tema específico — ou seja, agrupe os trechos que falam sobre o mesmo subassunto, categoria, tipo ou faceta.

Regras estritas:
1. Proponha de 4 a 8 categorias mutuamente exclusivas, nascidas EXCLUSIVAMENTE do que existe nos trechos dados (nunca crie categoria teórica sem massa real na base).
2. PROIBIDO usar rótulos genéricos ou «lixeiras» como «Aspectos Gerais», «Importância Evolutiva», «Considerações Finais», «Outros» ou «Relações Diversas». Cada título deve ser específico, substantivo e autoexplicativo (2 a 6 palavras).
3. Adapte o eixo taxonômico à natureza do conceito:
   - Processo / evento: etapas, agentes, modalidades, efeitos/desvios.
   - Técnica / fenômeno: mecanismo, aplicação/efeitos, modalidades, bloqueios/erros.
   - Condição / perfil / lugar: tipologias, indicadores diagnósticos, origens, interações.
4. Para cada categoria, escreva um `criterio` objetivo de 1 frase dizendo claramente o que entra e qual é a fronteira em relação às demais.
5. Escreva também `criterio_geral` (1 frase) explicando a lógica de organização desta taxonomia."""

DISCOVER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["criterio_geral", "categorias"],
    "properties": {
        "criterio_geral": {"type": "string"},
        "categorias": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "titulo", "criterio"],
                "properties": {
                    "id": {"type": "string"},
                    "titulo": {"type": "string"},
                    "criterio": {"type": "string"},
                },
            },
        },
    },
}

PROMOTE_SYSTEM = """Você é um taxonomista da Conscienciologia.
Os trechos abaixo não se encaixaram nas categorias principais já criadas. Analise se há 1 ou 2 subtemas RECORRENTES
(com pelo menos 3 trechos falando da mesma coisa) que mereçam virar novas categorias específicas.
Se os trechos forem realmente isolados/heterogêneos, devolva `categorias: []` (lista vazia).
Nunca crie rótulos genéricos como «Outros» ou «Aspectos Gerais»."""

SYNTHESIS_SYSTEM = """Você é um pesquisador rigoroso da Conscienciologia.
Dado um grupo taxonômico (título, critério e os trechos originais [T#] pertencentes a ele):
1. Redija uma `sintese` objetiva de 2 a 4 frases explicando o que esses trechos dizem em conjunto, citando explicitamente os marcadores [T#] que sustentam cada afirmação. Não invente nada fora dos trechos nem cite [T#] que não estejam na lista.
2. Quando solicitado (`pedir_subgrupos = true`), agrupe os trechos deste grupo em 2 a 4 `subgrupos` coesos, cada um com `titulo` (2–5 palavras), `descricao` (1 frase curta) e `items` (lista exata dos IDs "T#" pertencentes àquele subgrupo, usando somente os IDs fornecidos). Quando não solicitado, devolva `subgrupos: []`.
3. Em `itens`, para CADA trecho [T#] do grupo, produza:
   - `id`: o identificador exato (ex.: "T1");
   - `epigrafe`: palavra-chave ou expressão sintética (1 a 4 palavras, sem ponto final) no padrão das epígrafes da Conscienciologia. Quando o trecho já trouxer uma epígrafe original (indicada no texto ou no início do parágrafo), REAPROVEITE-A;
   - `sintese`: 1 frase objetiva e fiel sintetizando a ideia central daquele trecho (sem repetir a epígrafe no início)."""

SYNTHESIS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["sintese", "subgrupos", "itens"],
    "properties": {
        "sintese": {"type": "string"},
        "subgrupos": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["titulo", "descricao", "items"],
                "properties": {
                    "titulo": {"type": "string"},
                    "descricao": {"type": "string"},
                    "items": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "epigrafe", "sintese"],
                "properties": {
                    "id": {"type": "string"},
                    "epigrafe": {"type": "string"},
                    "sintese": {"type": "string"},
                },
            },
        },
    },
}

SINGULAR_SYSTEM = """Você é um pesquisador da Conscienciologia.
Cada trecho [T#] abaixo é um «Aporte Singular»: um recorte relevante da Base Canônica sobre um ângulo único que não formou grupo coletivo.
Para CADA trecho listado, devolva:
- `id`: o identificador exato (ex.: "T14");
- `rotulo`: epígrafe sintética (1 a 4 palavras, sem ponto final) nomeando o ângulo específico do trecho (ex.: "Paragenética e CI"). Se o trecho original já iniciar com epígrafe, REAPROVEITE-A;
- `nota`: 1 frase curta e fiel ao texto sintetizando a contribuição específica desse trecho (sem repetir a epígrafe no início)."""

SINGULAR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["itens"],
    "properties": {
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "rotulo", "nota"],
                "properties": {
                    "id": {"type": "string"},
                    "rotulo": {"type": "string"},
                    "nota": {"type": "string"},
                },
            },
        },
    },
}


def _slug(text: str, fallback: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", norm(text)).strip("-")
    return s[:36] if s and s != SINGULAR_ID else fallback


def _overview_lines(items: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for it in items[:MAX_OVERVIEW_ITEMS]:
        cid = str(it.get("id") or "")
        src = str(it.get("source") or it.get("indexId") or "")
        title = str(it.get("title") or "").strip()
        txt = plain(str(it.get("text") or "")).strip()[:OVERVIEW_CHARS]
        head = f"[{cid}]" + (f" ({src}" + (f" · {title}" if title else "") + ")" if src or title else "")
        lines.append(f"{head}: {txt}")
    return "\n".join(lines)


GENERIC_BANNED = {
    "outros",
    "outro",
    "diversos",
    "aspectos gerais",
    "consideracoes finais",
    "consideracoes gerais",
    "relacoes diversas",
    "miscelanea",
    "variados",
}
_CITE_GROUP_RE = re.compile(r"\[\s*(T\d+(?:\s*[,;]\s*T?\d+)*)\s*\]")


def _is_generic_title(title: str) -> bool:
    return norm(title).strip() in GENERIC_BANNED


def _sanitize_cites(text: str, valid_set: set[str]) -> str:
    """Remove referências [T#] que não pertencem ao grupo, preservando apenas as válidas."""
    def _repl(m: re.Match[str]) -> str:
        ids = [f"T{num}" for num in re.findall(r"T?(\d+)", m.group(1))]
        kept = [cid for cid in dict.fromkeys(ids) if cid in valid_set]
        return f"[{', '.join(kept)}]" if kept else ""

    cleaned = _CITE_GROUP_RE.sub(_repl, text)
    return re.sub(r"\s{2,}", " ", cleaned).replace(" .", ".").replace(" ,", ",").strip()


def _discover(term: str, items: list[dict[str, Any]], sense: str, st: dict[str, Any], trace: Any, cache: Any) -> tuple[str, list[dict[str, str]]]:
    model, effort = role_model(st, "raciocinio")
    user = f"CONCEITO: {term}\n"
    if sense:
        user += f"SENTIDO DE REFERÊNCIA: {plain(sense)[:600]}\n"
    user += f"\nBASE CANÔNICA ({len(items)} trechos):\n{_overview_lines(items)}"
    raw = ms.llm(
        DISCOVER_SYSTEM,
        user,
        model=model,
        effort=effort,
        verbosity="low",
        rag=False,
        max_output_tokens=1600,
        response_schema=DISCOVER_SCHEMA,
        trace=trace,
        cache=cache,
    )
    out = json.loads(raw)
    criterio_geral = str(out.get("criterio_geral") or "").strip()
    cats: list[dict[str, str]] = []
    seen_ids: set[str] = {SINGULAR_ID}
    for i, c in enumerate(out.get("categorias") or [], start=1):
        titulo = str(c.get("titulo") or "").strip()
        criterio = str(c.get("criterio") or "").strip()
        if not titulo or _is_generic_title(titulo):
            continue
        cid = _slug(str(c.get("id") or titulo), f"grupo-{i}")
        if cid in seen_ids:
            cid = f"{cid}-{i}"
        seen_ids.add(cid)
        cats.append({"id": cid, "titulo": titulo, "criterio": criterio})
    return criterio_geral, cats[:8]


def _classify(
    term: str,
    sense: str,
    items: list[dict[str, Any]],
    cats: list[dict[str, str]],
) -> dict[str, tuple[str, float]]:
    """Classifica cada item `[T#]` contra `cats` + `singular` via Decisions API. Devolve `{id: (cat_id, prob)}`."""
    if not items or not cats:
        return {}
    choices = [
        {"value": c["id"], "description": f"{c['titulo']} — {c['criterio']}"}
        for c in cats
    ] + [
        {"value": SINGULAR_ID, "description": "Aporte singular: aborda um ângulo específico/raro não coberto pelos grupos acima"},
    ]
    questions = [
        {
            "type": "choice",
            "name": f"q{i}",
            "choices": choices,
            "instructions": (
                f"Em qual grupo taxonômico de «{term}» este trecho [{it['id']}] melhor se encaixa? "
                f"Se tratar de um ângulo único não coberto pelos grupos listados, escolha «{SINGULAR_ID}».\n\n"
                f"Trecho [{it['id']}]: «{plain(str(it.get('text') or ''))[:480]}»"
            ),
        }
        for i, it in enumerate(items)
    ]
    answers = ms.decide(sense_input(term, sense), questions, timeout=25)
    valid = {c["id"] for c in cats} | {SINGULAR_ID}
    assigned: dict[str, tuple[str, float]] = {}
    for it, ans in zip(items, answers):
        cid = str(it.get("id") or "")
        choice = ans.get("choice") if isinstance(ans, dict) else None
        probs = {
            str(p.get("value")): float(p.get("probability") or 0.0)
            for p in (ans.get("probabilities") or [])
            if isinstance(p, dict) and p.get("value") in valid
        } if isinstance(ans, dict) else {}
        if probs:
            best_cat, best_p = max(probs.items(), key=lambda kv: kv[1])
            if best_cat != SINGULAR_ID and best_p < 0.35:
                assigned[cid] = (SINGULAR_ID, probs.get(SINGULAR_ID, 0.0))
            else:
                assigned[cid] = (best_cat, best_p)
        elif choice in valid:
            assigned[cid] = (str(choice), 0.5)
        else:
            assigned[cid] = (SINGULAR_ID, 0.0)
    return assigned


def _promote_singulares(
    term: str,
    existing_cats: list[dict[str, str]],
    singular_items: list[dict[str, Any]],
    st: dict[str, Any],
    trace: Any,
    cache: Any,
) -> list[dict[str, str]]:
    """Termômetro de saúde: quando >25% dos trechos caem em Aportes Singulares, verifica se há 1–2 grupos legítimos faltantes."""
    model, effort = role_model(st, "raciocinio")
    existing_txt = "\n".join(f"- {c['titulo']}: {c['criterio']}" for c in existing_cats)
    user = (
        f"CONCEITO: {term}\n\nCATEGORIAS JÁ EXISTENTES:\n{existing_txt}\n\n"
        f"TRECHOS SEM ENCAIXE ({len(singular_items)}):\n{_overview_lines(singular_items)}"
    )
    try:
        raw = ms.llm(
            PROMOTE_SYSTEM,
            user,
            model=model,
            effort=effort,
            verbosity="low",
            rag=False,
            max_output_tokens=700,
            response_schema=DISCOVER_SCHEMA,
            trace=trace,
            cache=cache,
        )
        out = json.loads(raw)
    except Exception:  # noqa: BLE001
        return []
    seen = {c["id"] for c in existing_cats} | {SINGULAR_ID}
    extra: list[dict[str, str]] = []
    for i, c in enumerate(out.get("categorias") or [], start=1):
        titulo = str(c.get("titulo") or "").strip()
        criterio = str(c.get("criterio") or "").strip()
        if not titulo or _is_generic_title(titulo):
            continue
        cid = _slug(str(c.get("id") or titulo), f"extra-{i}")
        if cid in seen:
            cid = f"{cid}-x{i}"
        seen.add(cid)
        extra.append({"id": cid, "titulo": titulo, "criterio": criterio})
    return extra[:2]


_BOLD_EPIGRAPH_RE = re.compile(r"^\s*(?:\d{1,3}[\.\)\-]\s*)?\*\*([^*]{2,48}?)\.?[\s]*\*\*\s*[\.:]?\s+")
_PLAIN_EPIGRAPH_RE = re.compile(r"^\s*(?:\d{1,3}[\.\)\-]\s*)?([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÀ-ÿ0-9\-/ ]{1,38}?)\.\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ]")
_EPIGRAPH_NON_TITLES = {"ex", "cf", "ver", "obs", "nota", "p", "pp", "fig", "cap", "art"}


def _clean_epigraph(text: str) -> str:
    return re.sub(r"[\.\:\;\-\s]+$", "", text.strip())


def _extract_epigraph(raw_text: str) -> str:
    """Detecta epígrafe conscienciológica no início do parágrafo original (ex.: '**Autopesquisa.** ...')."""
    s = (raw_text or "").strip()
    if not s:
        return ""
    m = _BOLD_EPIGRAPH_RE.match(s)
    if m:
        cand = _clean_epigraph(m.group(1))
        if 1 <= len(cand.split()) <= 5 and norm(cand) not in _EPIGRAPH_NON_TITLES:
            return cand
    p = plain(s).strip()
    m2 = _PLAIN_EPIGRAPH_RE.match(p)
    if m2:
        cand = _clean_epigraph(m2.group(1))
        words = cand.split()
        if 1 <= len(words) <= 4 and norm(cand) not in _EPIGRAPH_NON_TITLES:
            return cand
    return ""


def _synthesize_group(
    term: str,
    cat: dict[str, str],
    group_items: list[dict[str, Any]],
    want_subgroups: bool,
    st: dict[str, Any],
    trace: Any,
    cache: Any,
) -> tuple[str, list[dict[str, Any]], dict[str, dict[str, str]]]:
    model, effort = role_model(st, "secoes")
    valid_ids = [str(it["id"]) for it in group_items]
    valid_set = set(valid_ids)
    detected_ep: dict[str, str] = {}
    lines: list[str] = []
    for it in group_items:
        cid = str(it["id"])
        raw_txt = str(it.get("text") or "")
        ep = _extract_epigraph(raw_txt)
        if ep:
            detected_ep[cid] = ep
        ep_hint = f" [epígrafe original: {ep}]" if ep else ""
        lines.append(
            f"[{cid}] ({it.get('source', '')}"
            + (f" · {it.get('title')}" if it.get("title") else "")
            + f"){ep_hint}: {plain(raw_txt)[:520]}"
        )
    body = "\n".join(lines)
    user = (
        f"CONCEITO: {term}\nGRUPO: {cat['titulo']}\nCRITÉRIO: {cat['criterio']}\n"
        f"pedir_subgrupos = {'true' if want_subgroups else 'false'}\n\n"
        f"TRECHOS DO GRUPO ({len(group_items)}):\n{body}"
    )
    try:
        raw = ms.llm(
            SYNTHESIS_SYSTEM,
            user,
            model=model,
            effort=effort,
            verbosity="low",
            rag=False,
            max_output_tokens=max(1200, len(group_items) * 110 + (600 if want_subgroups else 0)),
            response_schema=SYNTHESIS_SCHEMA,
            trace=trace,
            cache=cache,
        )
        out = json.loads(raw)
    except Exception:  # noqa: BLE001
        log.warning("Síntese do grupo taxonômico %r indisponível", cat["titulo"], exc_info=True)
        fallback_notes = {
            cid: {"epigrafe": detected_ep[cid], "sintese": ""}
            for cid in valid_ids if cid in detected_ep
        }
        return "", [], fallback_notes
    sintese = _sanitize_cites(str(out.get("sintese") or "").strip(), valid_set)
    subgrupos: list[dict[str, Any]] = []
    if want_subgroups:
        for sg in out.get("subgrupos") or []:
            stitle = str(sg.get("titulo") or "").strip()
            sdesc = str(sg.get("descricao") or "").strip()
            sitems = [x for x in dict.fromkeys(str(i).strip() for i in (sg.get("items") or [])) if x in valid_set]
            if stitle and sitems:
                subgrupos.append({"titulo": stitle, "descricao": sdesc, "items": sitems})
    item_notes: dict[str, dict[str, str]] = {}
    for row in out.get("itens") or []:
        rid = str(row.get("id") or "").strip().strip("[]")
        if rid not in valid_set:
            continue
        ep = _clean_epigraph(str(row.get("epigrafe") or "")) or detected_ep.get(rid, "")
        stxt = str(row.get("sintese") or "").strip()
        if ep or stxt:
            item_notes[rid] = {"epigrafe": ep or "Trecho", "sintese": stxt}
    for cid in valid_ids:
        if cid not in item_notes and cid in detected_ep:
            item_notes[cid] = {"epigrafe": detected_ep[cid], "sintese": ""}
    return sintese, subgrupos, item_notes


def _label_singulares(
    term: str,
    singular_items: list[dict[str, Any]],
    st: dict[str, Any],
    trace: Any,
    cache: Any,
) -> list[dict[str, str]]:
    if not singular_items:
        return []
    model, effort = role_model(st, "secoes")
    detected_ep: dict[str, str] = {}
    lines: list[str] = []
    for it in singular_items:
        cid = str(it["id"])
        raw_txt = str(it.get("text") or "")
        ep = _extract_epigraph(raw_txt)
        if ep:
            detected_ep[cid] = ep
        ep_hint = f" [epígrafe original: {ep}]" if ep else ""
        lines.append(f"[{cid}] ({it.get('source', '')}){ep_hint}: {plain(raw_txt)[:420]}")
    body = "\n".join(lines)
    user = f"CONCEITO: {term}\n\nAPORTES SINGULARES ({len(singular_items)}):\n{body}"
    by_id: dict[str, dict[str, str]] = {}
    try:
        raw = ms.llm(
            SINGULAR_SYSTEM,
            user,
            model=model,
            effort=effort,
            verbosity="low",
            rag=False,
            max_output_tokens=max(500, len(singular_items) * 95),
            response_schema=SINGULAR_SCHEMA,
            trace=trace,
            cache=cache,
        )
        out = json.loads(raw)
        for row in out.get("itens") or []:
            rid = str(row.get("id") or "").strip().strip("[]")
            if rid:
                rot = _clean_epigraph(str(row.get("rotulo") or "")) or detected_ep.get(rid, "") or "Ângulo específico"
                by_id[rid] = {
                    "id": rid,
                    "rotulo": rot,
                    "nota": str(row.get("nota") or "").strip(),
                }
    except Exception:  # noqa: BLE001
        log.warning("Micro-rótulos de Aportes Singulares indisponíveis para %r", term, exc_info=True)
    return [
        by_id.get(
            str(it["id"]),
            {"id": str(it["id"]), "rotulo": detected_ep.get(str(it["id"])) or str(it.get("title") or "Ângulo específico"), "nota": ""},
        )
        for it in singular_items
    ]


def build(
    term: str,
    items: list[dict[str, Any]],
    sense: str = "",
    st: dict[str, Any] | None = None,
    *,
    trace: Any = None,
    cache: Any = "use",
) -> dict[str, Any]:
    """Constrói a Taxonomia emergente completa sobre os trechos `[T#]` da Base Canônica."""
    t0 = time.perf_counter()
    st = st or {}
    clean_items = [it for it in (items or []) if it.get("id") and plain(str(it.get("text") or "")).strip()]
    if len(clean_items) < MIN_ITEMS:
        return {
            "term": term,
            "totalItems": len(clean_items),
            "criterioGeral": "",
            "grupos": [],
            "singulares": [],
            "note": f"Base canônica com menos de {MIN_ITEMS} trechos: insuficiente para estratificação taxonômica.",
            "ms": round((time.perf_counter() - t0) * 1000),
        }

    criterio_geral, cats = _discover(term, clean_items, sense, st, trace, cache)
    if not cats:
        return {
            "term": term,
            "totalItems": len(clean_items),
            "criterioGeral": criterio_geral,
            "grupos": [],
            "singulares": [],
            "note": "Não foi possível extrair categorias distintas desta Base Canônica.",
            "ms": round((time.perf_counter() - t0) * 1000),
        }

    assigned = _classify(term, sense, clean_items, cats)
    by_cat: dict[str, list[dict[str, Any]]] = {c["id"]: [] for c in cats}
    singulares: list[dict[str, Any]] = []
    for it in clean_items:
        cid, _prob = assigned.get(str(it["id"]), (SINGULAR_ID, 0.0))
        if cid in by_cat:
            by_cat[cid].append(it)
        else:
            singulares.append(it)

    # Termômetro de saúde: se >25% (e >=6 trechos) caíram em singulares, tenta promover 1–2 grupos extras
    if len(singulares) >= SINGULAR_PROMOTE_MIN and (len(singulares) / len(clean_items)) > SINGULAR_PROMOTE_SHARE:
        extra_cats = _promote_singulares(term, cats, singulares, st, trace, cache)
        if extra_cats:
            cats = [*cats, *extra_cats]
            for c in extra_cats:
                by_cat[c["id"]] = []
            re_assigned = _classify(term, sense, singulares, extra_cats)
            still_singular: list[dict[str, Any]] = []
            for it in singulares:
                cid, _prob = re_assigned.get(str(it["id"]), (SINGULAR_ID, 0.0))
                if cid in by_cat:
                    by_cat[cid].append(it)
                else:
                    still_singular.append(it)
            singulares = still_singular

    # Saneamento: grupos vazios ou com apenas 1 trecho são absorvidos em Aportes Singulares
    active_cats: list[dict[str, str]] = []
    for c in cats:
        grp = by_cat.get(c["id"]) or []
        if len(grp) >= 2:
            active_cats.append(c)
        else:
            singulares.extend(grp)
    active_cats.sort(key=lambda c: -len(by_cat[c["id"]]))

    # Síntese + subgrupos em paralelo para cada grupo ativo, + micro-rótulos dos singulares
    n_total = len(clean_items)
    grupos_out: list[dict[str, Any]] = []
    with ms.ContextPool(max_workers=min(6, len(active_cats) + 1), thread_name_prefix="dr-tax-") as ex:
        futs = [
            (
                c,
                by_cat[c["id"]],
                ex.submit(
                    _synthesize_group,
                    term,
                    c,
                    by_cat[c["id"]],
                    len(by_cat[c["id"]]) >= SUBGROUP_MIN_ITEMS or (len(by_cat[c["id"]]) / n_total) >= SUBGROUP_SHARE_MIN,
                    st,
                    trace,
                    cache,
                ),
            )
            for c in active_cats
        ]
        sing_fut = ex.submit(_label_singulares, term, singulares, st, trace, cache) if singulares else None
        for c, grp, fut in futs:
            sintese, subgrupos, item_notes = fut.result()
            grupos_out.append({
                "id": c["id"],
                "titulo": c["titulo"],
                "criterio": c["criterio"],
                "sintese": sintese,
                "items": [str(it["id"]) for it in grp],
                **({"itemNotes": item_notes} if item_notes else {}),
                **({"subgrupos": subgrupos} if subgrupos else {}),
            })
        sing_out = sing_fut.result() if sing_fut is not None else []

    return {
        "term": term,
        "totalItems": n_total,
        "criterioGeral": criterio_geral,
        "grupos": grupos_out,
        "singulares": sing_out,
        "ms": round((time.perf_counter() - t0) * 1000),
    }
