"""Consulta ao tesauro para a API: carrega o JSON e agrupa as formas por tipo.

O tesauro diz a revisão do corpus em que foi construído (`meta.corpusFingerprint`). Sem assinatura, com outra revisão ou
sem como conferir a atual, ele segue em uso, com o motivo em `meta.outdated` (`aviso`). A revisão atual é confirmada
no MainServer a cada uso, com tolerância de `FINGERPRINT_MAX_AGE` segundos; o cache recarrega quando o arquivo muda
ou quando a revisão muda."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from .. import mainserver as ms
from . import hyphen
from .config import KIND_ORDER, THESAURUS_PATH
from .text import normalize_for_match
from .thesaurus import Thesaurus

log = logging.getLogger("deepresearch.thesaurus")

_lock = threading.Lock()
_cache: tuple[tuple[float, str | None], float, Thesaurus] | None = None
FETCH_SHARE = 0.4  # parte do andamento do mapa de relações que vai para a busca dos parágrafos (o resto, a varredura)
UNCONFIRMED_RETRY = 60.0  # s: sem a revisão do corpus (MainServer fora), espera isto antes de perguntar de novo
SEM_ASSINATURA = "o tesauro não diz de que revisão do corpus foi construído"
OUTRA_REVISAO = "o corpus mudou desde que o tesauro foi construído"
SEM_REVISAO = "a revisão do corpus não pôde ser conferida no MainServer"


def _revisao() -> str | None:
    """A revisão atual, confirmada no MainServer há no máximo `FINGERPRINT_MAX_AGE` segundos (não a do catálogo em
    cache, que pode atrasar minutos); None sem resposta."""
    try:
        return ms.confirmed_fingerprint(ms.FINGERPRINT_MAX_AGE)
    except ms.SERVICE_ERRORS:
        return None


def compativel(th: Thesaurus, revisao: str | None) -> Thesaurus:
    """O tesauro, com o motivo em `meta.outdated` quando não é da `revisao` do corpus. Ele guarda formas, não posições:
    segue em uso, e as contagens nas obras escolhidas são refeitas a cada consulta."""
    if not len(th):
        return th
    assinatura = th.meta.get("corpusFingerprint")
    motivo = (SEM_ASSINATURA if not assinatura else SEM_REVISAO if not revisao
              else OUTRA_REVISAO if assinatura != revisao else "")
    if not motivo:
        return th
    log.warning("Tesauro em uso sem a revisão conferida: %s", motivo)
    return Thesaurus(th.terms, {**th.meta, "outdated": motivo, "corpusFingerprintAtual": revisao})


def aviso() -> str | None:
    """O aviso da pesquisa quando o corpus mudou desde a construção do tesauro; None se ele está em dia ou se a
    revisão atual não pôde ser conferida."""
    motivo = current().meta.get("outdated")
    if motivo not in (OUTRA_REVISAO, SEM_ASSINATURA):
        return None
    return ("Thesaurus desatualizado: o corpus mudou desde que ele foi construído. As formas dele seguem em uso, mas podem "
            "faltar palavras novas. Para atualizar: python scripts/build_thesaurus.py.")


def current() -> Thesaurus:
    global _cache
    try:
        mtime = THESAURUS_PATH.stat().st_mtime
    except OSError:
        mtime = -1.0
    with _lock:
        cached = _cache
    if (cached is not None and cached[0] == (mtime, None)
            and time.monotonic() - cached[1] < UNCONFIRMED_RETRY):
        return cached[2]
    key = (mtime, _revisao())
    with _lock:
        if _cache is None or _cache[0] != key:
            _cache = (key, time.monotonic(), compativel(Thesaurus.load(THESAURUS_PATH), key[1]))
        return _cache[2]


def lookup(term: str, source_ids: list[str] | None = None) -> dict[str, Any]:
    """`source_ids`: só valem as formas que ocorrem nas obras dadas (contagens também); vazio = corpus inteiro."""
    th = current()
    meta = th.meta
    if not len(th):
        return {"available": False, "found": False, "meta": meta}
    norm = normalize_for_match(term)
    head = th.resolve(norm) or th.resolve_expansion(norm)
    if head is None:   # flexão do último termo ou frase: tenta pela última palavra não encontrada? não: só sugere
        starts = [k for k in th.terms if norm and k.startswith(norm)]
        starts.sort(key=lambda k: -th.terms[k]["docs"])
        return {
            "available": True, "found": False, "meta": meta, "query": term,
            "suggestions": [{"term": th.terms[k]["term"], "docs": th.terms[k]["docs"]} for k in starts[:8]],
        }
    entry = th.terms[head]
    groups: dict[str, list[dict[str, Any]]] = {k: [] for k in KIND_ORDER}
    for f in entry["forms"]:
        groups.setdefault(f["kind"], []).append(dict(f))  # cópia: a grafia exibida não muda o tesauro
    hyphen.apply([f for fs in groups.values() for f in fs], th)  # «paradireitoparadever» → «paradireito-paradever»
    scope = list(source_ids or [])
    docs, hidden = entry["docs"], 0
    if scope:
        counts = corpus_stats().scoped_counts([head] + [f["form"] for fs in groups.values() for f in fs], scope)
        docs = counts.get(head, 0)
        for k, fs in groups.items():
            kept = [{**f, "docs": counts.get(f["form"], 0)} for f in fs]
            hidden += sum(1 for f in kept if f["docs"] <= 0)
            groups[k] = _by_docs([f for f in kept if f["docs"] > 0])
    return {
        "available": True, "found": True, "meta": meta, "query": term, "head": head,
        "viaVariant": head != norm, "term": entry["term"], "docs": docs, "origins": entry["origins"],
        "scope": scope, "hiddenForms": hidden, "docsCorpus": entry["docs"],
        "groups": [{"kind": k, "forms": groups[k]} for k in KIND_ORDER if groups.get(k)],
    }


def relacionadas(term: str) -> list[str]:
    """As expressões relacionadas ao termo que não são sinônimos dele (as de uma seção «Sinonimologia», por exemplo)."""
    th = current()
    norm = normalize_for_match(term)
    head = th.resolve(norm) or th.resolve_expansion(norm)
    return [r["form"] for r in th.terms[head].get("related") or []] if head else []


_stats = None


def corpus_stats():
    global _stats
    if _stats is None:
        from .corpus_stats import CorpusStats

        _stats = CorpusStats()
    return _stats


def related_for(head: str, source_ids: list[str] | None = None,
                on_progress: Callable[[float], None] | None = None) -> dict[str, Any]:
    """Mapa de relações do conceito (todas as formas ligadas), nas obras dadas (vazio = corpus inteiro).
    `on_progress` (0–1): até 0,4 enquanto os parágrafos chegam do MainServer; dali até 1, a varredura deles."""
    from . import config as cfg
    from .expand import active_forms, expand_concept
    from .relations import relation_map

    th = current()
    scope = list(source_ids or [])
    forms = [f for f, _ in active_forms({"concepts": [expand_concept(head, th)]})]
    stats = corpus_stats()
    fetched = (lambda f: on_progress(FETCH_SHARE * f)) if on_progress else None
    scanned = (lambda f: on_progress(FETCH_SHARE + (1 - FETCH_SHARE) * f)) if on_progress else None
    if hasattr(stats, "matching_texts_with_total"):
        texts, total_found = stats.matching_texts_with_total(forms, cfg.REL_MAX_PARAGRAPHS, scope, on_progress=fetched)
    else:
        texts = stats.matching_texts(forms, cfg.REL_MAX_PARAGRAPHS, scope, on_progress=fetched)
        total_found = getattr(stats, "last_total", None)
    if scope:
        return relation_map(forms, texts, th, stats.scope_docs(scope), total_found,
                            scoped_counts=lambda terms: stats.scoped_counts(terms, scope), on_progress=scanned)
    return relation_map(forms, texts, th, stats.total_docs, total_found, on_progress=scanned)


def definition(term: str) -> dict[str, Any] | None:
    """Sentido técnico do glossário (MainServer), sem IA. None se não houver ou o serviço falhar."""
    from .. import glossary, corpus_gate
    from ..textutil import norm

    try:
        res = glossary.admit(corpus_gate.lingua.term_context(term), "canonical")
    except Exception:  # noqa: BLE001
        log.warning("Definição de %r indisponível no glossário", term, exc_info=True)
        return None
    if not glossary.usable(res) or not res.get("context"):
        return None
    matched = str(res.get("matched_term") or "").strip()
    if matched and norm(matched) != norm(term) and res.get("match_kind") != "alias":
        return None
    return {"context": str(res["context"]).split(" > ")[0], "source": res.get("source_name") or "Glossário"}


def paragraphs(forms: list[str], with_forms: list[str] | None = None, limit: int = 30,
               source_ids: list[str] | None = None, also_forms: list[str] | None = None) -> dict[str, Any]:
    """Parágrafos com alguma das `forms`; com `with_forms`, só os que também contêm alguma delas; com `also_forms`,
    e ainda alguma destas (o termo junto com os dois conceitos de uma relação)."""
    from .. import corpus_gate
    from .text import contains_form, normalize_for_match

    forms = [f for f in dict.fromkeys(forms) if f][:80]
    if not forms:
        return {"total": 0, "scanned": 0, "results": []}
    limit = max(1, min(int(limit), 100))
    groups = [g for g in ([normalize_for_match(f) for f in (fs or []) if f][:80] for fs in (with_forms, also_forms)) if g]
    other = bool(groups)
    results: list[dict[str, Any]] = []
    cursor, scanned, total = "", 0, 0
    while True:
        page = corpus_gate.lingua.occurrences_forms(forms[0], forms[1:], 200 if other else limit, cursor, source_ids)
        total = int(page.get("totalFound") or 0)
        for r in page.get("results", []):
            scanned += 1
            if other:
                norm = normalize_for_match(r.get("text") or "")
                if not all(any(contains_form(norm, f) for f in g) for g in groups):
                    continue
            source_id = r.get("sourceId")
            record_id = r.get("id")
            results.append({"sourceId": source_id, "source": r.get("sourceLabel"), "title": r.get("title"),
                            "page": r.get("page"), "text": r.get("text") or "",
                            **({"recordId": record_id} if source_id == "ec-all" and record_id else {})})
        cursor = page.get("nextCursor") or ""
        if not other or not cursor or len(results) >= limit or scanned >= 2000:
            break
    if other:
        total = len(results)
    return {"total": total, "scanned": scanned, "capped": bool(other and cursor), "results": results[:limit]}


COMMON_MARGIN = 20  # relacionados além do teto conferidos como palavra comum (os que sobem no lugar dos que saem)


def expand(query: str, with_related: bool = False, source_ids: list[str] | None = None, related_limit: int = 40,
           on_progress: Callable[[float], None] | None = None) -> dict[str, Any]:
    """`source_ids`: obras do mapa de relações (vazio = corpus inteiro). As formas e suas contagens são do corpus todo.
    `on_progress` (0–1): andamento dos mapas de relações, em partes iguais entre os conceitos conhecidos."""
    from .expand import expand_concept, expand_query

    th = current()
    if not len(th):
        return {"available": False}
    out = expand_query(query, th)
    out["available"] = True
    out["scope"] = list(source_ids or [])
    out["meta"] = th.meta
    for c in out["concepts"]:
        if c["known"]:
            c["definition"] = definition(c["term"])
    if with_related:
        known = [i for i, c in enumerate(out["concepts"]) if c["known"]]
        rels = []
        for k, i in enumerate(known):
            part = (lambda f, k=k: on_progress((k + f) / len(known))) if on_progress else None
            rels.append(related_for(out["concepts"][i]["head"], source_ids, part))
        # palavras comuns da língua (efeito, assim, meio) andam com tudo e passam no corte estatístico: saem pela
        # Decisions API, numa pergunta só para todos os conceitos (sem a API, ficam)
        window = max(related_limit, 40) + COMMON_MARGIN
        from ..rerank import common_words
        common = common_words([r["display"] for rel in rels for r in rel["related"][:window]]) or set()
        for i, rel in zip(known, rels):
            c = out["concepts"][i]
            if common:
                gone = [r["display"] for r in rel["related"][:window] if r["display"] in common]
                rel["related"] = [r for r in rel["related"] if r["display"] not in common]
                if gone:
                    rel["common"] = gone
            full = rel["related"]
            rel["related"] = full[:related_limit]
            defin = c.get("definition")
            out["concepts"][i] = expand_concept(c["head"], th, full[:40])  # as formas de uso seguem com as 40 mais fortes
            out["concepts"][i]["definition"] = defin
            out["concepts"][i]["relations"] = rel
    for c in out["concepts"]:  # as formas que o vocabulário colou voltam com hífen (cópias: o tesauro não muda)
        if c["known"]:
            for l in c["layers"]:
                if l["kind"] != "related":
                    l["forms"] = [dict(f) for f in l["forms"]]
            hyphen.apply([f for l in c["layers"] if l["kind"] != "related" for f in l["forms"]], th)
    if out["scope"]:
        for c in out["concepts"]:
            if c["known"]:
                _scope_concept(c, out["scope"])
    return out


def _scope_concept(c: dict[str, Any], scope: list[str]) -> None:
    """Recontagem do conceito nas obras dadas: formas sem ocorrência nelas somem e as contagens passam a valer
    só para essas obras (a estrutura do tesauro, de que forma é de que tipo, segue sendo a do corpus inteiro)."""
    layers = [l for l in c["layers"] if l["kind"] != "related"]  # as relacionadas já vêm contadas nas obras
    counts = corpus_stats().scoped_counts(sorted({f["form"] for l in layers for f in l["forms"]}), scope)
    # o próprio termo (1ª forma exata) antes de reordenar: a reordenação pode pôr outra grafia na frente
    head = next((l["forms"][0]["form"] for l in layers if l["kind"] == "exact" and l["forms"]), None)
    c["inScope"] = counts.get(head, 0) if head else 0
    hidden = 0
    for l in layers:
        for f in l["forms"]:
            f["docs"] = counts.get(f["form"], 0)
        kept = _by_docs([f for f in l["forms"] if f["docs"] > 0])  # ordem pelas contagens nas obras, não no corpus
        hidden += len(l["forms"]) - len(kept)
        l["forms"] = kept
        for f in kept:
            f["on"] = bool(l["default"])
    c["layers"] = [l for l in c["layers"] if l["kind"] == "related" or l["forms"]]
    for l in c["layers"]:
        if l["kind"] == "related":
            l["forms"] = _by_docs(l["forms"])
    c["hiddenForms"] = hidden


def _by_docs(forms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mais frequente primeiro; empate na ordem alfabética (estável entre pesquisas)."""
    return sorted(forms, key=lambda f: (-int(f.get("docs", 0)), f["form"]))
