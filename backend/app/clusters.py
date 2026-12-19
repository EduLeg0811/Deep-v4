"""Continuidade entre parágrafos (mapa offline com Decisions API + expansão seletiva na busca).

As obras da Conscienciologia dividem-se em:
- Fontes atômicas (nunca expandidas): Léxico de Ortopensatas (`lo`), Enciclopédia (`ec`, `ec_wv`, `ec_authors`),
  Minitertúlia (`mini_arlindo`), Questões Mini (`quest`) e Conscienciograma (`ccg`).
- Obras sequenciais/discursivas (`SEQUENTIAL_SOURCES`): tratados, manuais e dicionário argumentativo, onde
  parágrafos consecutivos dentro do mesmo capítulo (`title`) podem formar cadeias anafóricas, explicações em
  dois tempos ou listagens multi-parágrafo (enunciado + itens).

A continuidade vem das marcações do próprio corpus (`/api/lexical/continuity`), em qualquer obra que as tenha. O mapa
em `data/paragraph_links.json` e a heurística local só atuam nas obras sequenciais sem marcação ou quando a rota do
MainServer não responde.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import corpus_context as cc
from . import config, corpus_gate, fontes, mainserver as ms
from .textutil import norm, plain

log = logging.getLogger("deepresearch.clusters")

SEQUENTIAL_SOURCES: tuple[str, ...] = (
    "hsp", "hsr", "projeciologia", "proj1986", "dac", "book-700-exp", "tea", "tc", "dupla", "prox", "tnp", "zf",
)
ATOMIC_SOURCES: tuple[str, ...] = ("lo-tab", "lo-intro", "ecwv", "ec-all", "mini-arlindo", "quest", "ccg")
NARRATIVE_SOURCES: frozenset[str] = frozenset({"zf"})
SOURCE_SET: frozenset[str] = frozenset(SEQUENTIAL_SOURCES)

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "sources": list(SEQUENTIAL_SOURCES),
    "useAi": True,
    "aiMode": "all",  # "all" | "hybrid" | "heuristic"
    "prevMin": 0.60,
    "nextMin": 0.60,
    "maxPrevSteps": 2,
    "maxNextSteps": 1,
    "maxMergedChars": 2200,
    "listMaxItems": 4,
    "consolidateOverlaps": True,
    "heuristicFallback": False,
}

# Prompt curto em cache para a Decisions API julgar vínculos consecutivos (A, B) dentro do mesmo capítulo
BUILD_INPUT = (
    "Análise estrutural do corpus da Conscienciologia (tratados e manuais). "
    "Julgue apenas continuidade discursiva estrita entre dois parágrafos consecutivos do mesmo capítulo, "
    "não mera semelhança de assunto."
)
PREV_Q = (
    "O parágrafo B depende diretamente do parágrafo A para fazer sentido pleno "
    "(retoma sujeito implícito, usa pronome/anáfora referencial, conector continuativo como «portanto/contudo/isso/tal», "
    "ou continua explicação/item iniciado em A)?"
)
NEXT_Q = (
    "O parágrafo B completa diretamente algo anunciado ou iniciado em A "
    "(responde, exemplifica, enumera ou traz consequência/conclusão imediata de A)?"
)

_BOLD_LEAD = re.compile(r"^\s*(?:>\s*)?\*{1,3}[^*\n]{1,60}(?:[\.:]\*{1,3}|\*{1,3}[\.:])\s*")
_PREV_CUE = re.compile(
    r"^(?:iss[oa]|est[ea]s?|ess[ea]s?|aquel[ea]s?|tal|tais|ness[ea]s?|nest[ea]s?|dess[ea]s?|dest[ea]s?|"
    r"[oa]\s+mesm[oa]|neste\s+contexto|nesse\s+sentido|nesse\s+caso|diante\s+disso|a\s+partir\s+dess[ea]s?|"
    r"apesar\s+do\s+exposto|pelo\s+exposto|em\s+raz[aã]o\s+disso|"
    r"al[ée]m\s+disso|por\s+outro\s+lado|no\s+entanto|entretanto|contudo|todavia|portanto|logo|assim(?:\s+sendo)?|"
    r"desse\s+modo|dessa\s+forma|por\s+conseguinte|consequentemente|em\s+s[íi]ntese|ou\s+seja|isto\s+[ée]|"
    r"por\s+exemplo|tamb[ée]m|igualmente|analogamente)\b",
    re.I,
)
_NEXT_CUE = re.compile(
    r"^(?:\*{1,3}\s*(?:exemplo|ilustra[çc][ãa]o|observa[çc][ãa]o|consequ[êe]ncia|detalhe|detalhamento)\W*\*{1,3}\s*|"
    r"por\s+exemplo\b|isto\s+[ée]\b|ou\s+seja\b|nesse\s+caso\b|tal\s+\w+|tais\s+\w+)",
    re.I,
)
_LIST_ITEM = re.compile(r"^\s*(?:>\s*)?\*{0,3}(?:(?:[A-Z]|\d{1,2})\.|[0-9]{1,2}[ºª\)]|[IVX]{1,4}\.)\s+")
_LIST_ITEM_CONT = re.compile(r"^\s*(?:>\s*)?\*{0,3}(?:[B-Z]\.|(?:[2-9]|[1-9]\d)\.|(?:[2-9]|[1-9]\d)[ºª\)])\s+")
_LEAD_COLON = re.compile(r":\s*(?:\*+)?\s*$")
_LEAD_EIS = re.compile(r"\b(?:eis|a saber|seguintes|destacam-se|enumera[m-]?se|tipos?\s+principais)\b", re.I)
_SKIP_LIST_TITLE = re.compile(r"^\W*(?:sinon[íi]mia|anton[ií]mia|bib[il]iograf[íi]a)\b", re.I)
_BIBLIO = re.compile(r"^\W*(?:bib[il]iograf[íi]a|refer[êe]ncias)\b", re.I)
_ANCHOR_STOPWORDS = frozenset({
    "a", "ao", "aos", "as", "com", "como", "da", "das", "de", "do", "dos", "e", "em", "entre", "na", "nas",
    "no", "nos", "o", "os", "ou", "para", "pela", "pelo", "por", "qual", "quais", "que", "se", "sem", "ser",
    "sobre", "um", "uma", "maior", "menor", "tecnica", "tecnicas", "criterios", "conceito", "conceitos",
})


def title_matches_concepts(title: str, concepts: list[str]) -> bool:
    """Verifica se o título do capítulo/verbete corresponde diretamente a algum conceito pesquisado
    (ex.: «Inacabamentologia» ↔ «Inacabamento a maior», «Tenepes» ↔ «Tenepes»)."""
    tnorm = norm(title)
    if not tnorm or tnorm == "no chapter":
        return False
    t_words = [w for w in re.findall(r"[a-z0-9]{4,}", tnorm) if w not in _ANCHOR_STOPWORDS]
    if not t_words:
        return False
    for c in concepts:
        cnorm = norm(c)
        if not cnorm:
            continue
        if cnorm in tnorm or tnorm in cnorm:
            return True
        c_words = [w for w in re.findall(r"[a-z0-9]{4,}", cnorm) if w not in _ANCHOR_STOPWORDS]
        for cw in c_words:
            stem = cw[: min(7, len(cw))]
            if len(stem) >= 5 and any(tw.startswith(stem) or cw.startswith(tw[: min(7, len(tw))]) for tw in t_words):
                return True
    return False


def expand_anchor_chapters(
    source_id: str,
    items: list[dict[str, Any]],
    concepts: list[str],
    *,
    st: dict[str, Any] | None = None,
    max_chapters: int = 2,
    max_extra: int = 12,
    require_title_match: bool = True,
    fetcher: Callable[[str, list[int]], dict[int, dict[str, Any]]] | None = None,
    path: Path | None = None,
) -> list[dict[str, Any]]:
    """Para obras sequenciais (DAC, tratados e manuais), quando a busca acerta um capítulo/verbete-âncora
    cujo título corresponde ao conceito pesquisado (ex.: DAC · Inacabamentologia), devolve os parágrafos
    restantes daquele mesmo capítulo (até `max_extra` por capítulo) para visão de conjunto antes do funil."""
    cfg = normalize_config({**get_config(path), **(st.get("clusters") if isinstance(st, dict) and isinstance(st.get("clusters"), dict) else {})})
    if not items or not cfg["enabled"] or source_id not in SOURCE_SET or source_id not in cfg["sources"]:
        return []

    seen_rows = {int(it["row"]) for it in items if isinstance(it.get("row"), int) and int(it["row"]) > 0}
    groups: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        title = str(it.get("title") or "").strip()
        row = it.get("row")
        if title and isinstance(row, int) and row > 0:
            groups.setdefault(norm(title), []).append(it)

    ranked: list[tuple[int, int, list[dict[str, Any]]]] = []
    for grp in groups.values():
        title = str(grp[0].get("title") or "")
        title_hit = 1 if title_matches_concepts(title, concepts) else 0
        if title_hit or (not require_title_match and len(grp) >= 2):
            ranked.append((title_hit, len(grp), grp))
    if not ranked:
        return []

    ranked.sort(key=lambda x: (-x[0], -x[1]))
    read = fetcher or cc.fetch_paragraphs
    added: list[dict[str, Any]] = []

    for _thit, _cnt, grp in ranked[:max_chapters]:
        rows = sorted({int(it["row"]) for it in grp if isinstance(it.get("row"), int)})
        if not rows:
            continue
        anchor = grp[0]
        lo = max(1, rows[0] - 4)
        hi = rows[-1] + 8
        wanted = [r for r in range(lo, hi + 1) if r not in seen_rows]
        if not wanted:
            continue
        try:
            fetched = read(source_id, wanted)
        except Exception:  # noqa: BLE001 — offline ou sem parágrafos: segue sem expandir
            log.debug("Clusters: expansão de capítulo-âncora indisponível para %s", source_id, exc_info=True)
            continue
        count = 0
        for rnum in sorted(fetched):
            rec = fetched[rnum]
            if not same_chapter(rec, anchor):
                continue
            rtxt = plain(str(rec.get("text") or "")).strip()
            if not rtxt or is_noise_para(rtxt) or is_epigraph(rtxt) or rnum in seen_rows:
                continue
            seen_rows.add(rnum)
            added.append({
                "row": rnum,
                "title": str(rec.get("title") or anchor.get("title") or ""),
                "page": str(rec.get("page") or ""),
                "text": rtxt,
                "via": "capitulo_ancora",
                "anchorChapter": True,
                **({"recordId": str(rec["recordId"])} if rec.get("recordId") else {}),
            })
            count += 1
            if count >= max_extra:
                break
    return added

_store_lock = threading.Lock()
_store_cache: dict[str, Any] | None = None
_store_mtime: float = -1.0
_store_path_cached: Path | None = None


def clusters_path() -> Path:
    return config.CLUSTERS_PATH


def normalize_config(raw: dict[str, Any] | None = None) -> dict[str, Any]:
    src = dict(raw or {})
    out = dict(DEFAULT_CONFIG)
    if "enabled" in src:
        out["enabled"] = bool(src["enabled"])
    if "useAi" in src:
        out["useAi"] = bool(src["useAi"])
    if src.get("aiMode") in ("all", "hybrid", "heuristic"):
        out["aiMode"] = str(src["aiMode"])
    if "consolidateOverlaps" in src:
        out["consolidateOverlaps"] = bool(src["consolidateOverlaps"])
    if "heuristicFallback" in src:
        out["heuristicFallback"] = bool(src["heuristicFallback"])
    if "sources" in src and isinstance(src["sources"], list):
        migrated, _ = fontes.migrar(src["sources"])
        valid = [s for s in migrated if s in SOURCE_SET]
        out["sources"] = list(dict.fromkeys(valid))
    for key, lo, hi in (("prevMin", 0.30, 0.95), ("nextMin", 0.30, 0.95)):
        if key in src and isinstance(src[key], (int, float)):
            out[key] = round(max(lo, min(hi, float(src[key]))), 2)
    for key, lo, hi in (
        ("maxPrevSteps", 0, 4),
        ("maxNextSteps", 0, 4),
        ("maxMergedChars", 600, 4000),
        ("listMaxItems", 1, 10),
    ):
        if key in src and isinstance(src[key], (int, float)) and not isinstance(src[key], bool):
            out[key] = max(lo, min(hi, int(src[key])))
    return out


def _empty_store() -> dict[str, Any]:
    return {
        "version": 1,
        "updatedAt": None,
        "config": dict(DEFAULT_CONFIG),
        "meta": {"sources": {}},
        "links": {},
    }


def load_store(path: Path | None = None) -> dict[str, Any]:
    target = path or clusters_path()
    with _store_lock:
        if not target.is_file():
            return _empty_store()
        try:
            mtime = target.stat().st_mtime
        except OSError:
            return _empty_store()
        global _store_cache, _store_mtime, _store_path_cached
        if _store_cache is not None and _store_path_cached == target and _store_mtime == mtime:
            return _store_cache
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            log.warning("Clusters: falha ao ler %s", target, exc_info=True)
            return _empty_store()
        if not isinstance(data, dict):
            return _empty_store()
        data.setdefault("version", 1)
        data["config"] = normalize_config(data.get("config"))
        data.setdefault("meta", {}).setdefault("sources", {})
        data.setdefault("links", {})
        _store_cache, _store_mtime, _store_path_cached = data, mtime, target
        return data


def save_store(data: dict[str, Any], path: Path | None = None) -> Path:
    target = path or clusters_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    data = {
        **data,
        "config": normalize_config(data.get("config")),
        "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(target)
    global _store_cache, _store_mtime, _store_path_cached
    with _store_lock:
        _store_cache = data
        _store_mtime = target.stat().st_mtime
        _store_path_cached = target
    return target


def invalidate_cache() -> None:
    global _store_cache, _store_mtime
    with _store_lock:
        _store_cache = None
        _store_mtime = -1.0


def is_current(store: dict[str, Any]) -> bool:
    """Se o mapa foi construído na revisão do corpus que o MainServer serve agora. As linhas (`row`) só valem dentro
    de uma revisão: um mapa de outra, ou sem revisão gravada, fica indisponível até ser reconstruído. Sem resposta do
    MainServer, também."""
    built = (store.get("meta") or {}).get("corpus")
    if not built:
        return False
    try:
        return built == ms.corpus_fingerprint()
    except ms.SERVICE_ERRORS:
        return False


def current_links(store: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(vínculos por obra, resumo por obra) do mapa, vazios se ele é de outra revisão do corpus."""
    if not is_current(store):
        return {}, {}
    return dict(store.get("links") or {}), dict((store.get("meta") or {}).get("sources") or {})


def get_config(path: Path | None = None) -> dict[str, Any]:
    return dict(load_store(path)["config"])


def update_config(patch: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    data = dict(load_store(path))
    merged = normalize_config({**data.get("config", {}), **(patch or {})})
    data["config"] = merged
    save_store(data, path)
    return dict(merged)


def item_text(it: dict[str, Any]) -> str:
    """Texto efetivo para avaliação e síntese: bloco unido se houver continuidade, senão o parágrafo principal."""
    return str(it.get("contextText") or it.get("text") or "")


def same_chapter(a: dict[str, Any], b: dict[str, Any]) -> bool:
    ta, tb = norm(str(a.get("title") or "")), norm(str(b.get("title") or ""))
    return bool(ta and tb and ta == tb and ta != "no chapter")


def is_noise_para(text: str) -> bool:
    p = plain(text).strip()
    if len(p) < 12 and sum(c.isalpha() for c in p) < 4:
        return True
    return bool(_BIBLIO.match(p))


def is_epigraph(text: str) -> bool:
    p = plain(text).strip()
    alpha = [c for c in p if c.isalpha()]
    return 15 <= len(alpha) <= 260 and sum(c.isupper() for c in alpha) / len(alpha) >= 0.85


def is_list_lead(text: str) -> bool:
    raw = str(text or "").strip()
    p = plain(raw).strip()
    if not p or len(p) > 600 or _SKIP_LIST_TITLE.match(p):
        return False
    return bool(_LEAD_COLON.search(raw)) or (bool(_LEAD_EIS.search(p)) and (":" in p or len(p) < 240))


def is_list_item(text: str) -> bool:
    return bool(_LIST_ITEM.match(str(text or "")))


def is_continued_list_item(text: str) -> bool:
    return bool(_LIST_ITEM_CONT.match(str(text or "")))


def _body_after_label(text: str) -> str:
    return plain(_BOLD_LEAD.sub("", str(text or "").strip())).strip()


def has_prev_cue(text: str, source_id: str = "") -> bool:
    if is_continued_list_item(text):
        return True
    body = _body_after_label(text)
    if _PREV_CUE.match(body):
        return True
    p = plain(text).strip()
    if _PREV_CUE.match(p):
        return True
    if source_id in NARRATIVE_SOURCES and len(p) < 200 and not is_epigraph(text):
        return bool(re.match(r"^(?:ele|ela|eles|elas|nesse|naquele|o\s+\w+|a\s+\w+|ent[ãa]o|depois|contudo|por[ée]m)\b", p, re.I))
    return False


def has_next_cue(curr_text: str, next_text: str, source_id: str = "") -> bool:
    if not next_text or is_noise_para(next_text):
        return False
    if _NEXT_CUE.match(plain(next_text).strip()) or _NEXT_CUE.match(_body_after_label(next_text)):
        return True
    if source_id in NARRATIVE_SOURCES and len(plain(curr_text)) < 320 and has_prev_cue(next_text, source_id):
        return True
    return False


# -- Construtor do mapa (heurístico + Decisions API) -------------------------------------------------------------------

def _read_all_paragraphs(source_id: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    after = 0
    while True:
        chunk = corpus_gate.apoio.paragraphs(source_id, after, 500)
        if not chunk:
            break
        added = 0
        for r in chunk:
            if r.get("sourceId") not in (None, source_id):
                continue
            rows.append(r)
            added += 1
        last_id = int(chunk[-1].get("id") or 0)
        if last_id <= after or added == 0:
            break
        after = last_id
    return rows


def analyze_source(
    source_id: str,
    rows: list[dict[str, Any]],
    cfg: dict[str, Any],
    *,
    decide_fn: Callable[[str, list[dict[str, Any]]], list[dict[str, Any]]] | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
    cancel_check: Callable[[], None] | None = None,
) -> tuple[dict[str, dict[str, int]], dict[str, Any]]:
    """Analisa os parágrafos de uma obra sequencial e devolve (links, resumo).
    Em `links[str(row)]`: `pr` = parágrafo anterior ligado, `nx` = próximo parágrafo ligado,
    `l` = parágrafo-enunciado quando `row` é item de uma listagem multi-parágrafo."""
    cfg = normalize_config(cfg)
    links: dict[str, dict[str, int]] = {}
    if source_id not in SOURCE_SET or not rows:
        return links, {"records": len(rows), "links": 0, "listItems": 0, "pairsEvaluated": 0}

    # Passo 1: limpa ruído, mapeia listagens multi-parágrafo (`l`: leadRow) e identifica pares candidatos intra-capítulo
    real_prev: list[dict[str, Any] | None] = []
    last_real: dict[str, Any] | None = None
    active_lead: tuple[int, str] | None = None  # (paragraph_num, normalized title)
    pairs: list[tuple[dict[str, Any], dict[str, Any], bool, bool]] = []  # (a, b, heur_prev, heur_next)

    for r in rows:
        txt = str(r.get("text") or "")
        pnum = int(r.get("paragraph") or 0)
        if pnum <= 0 or is_noise_para(txt):
            real_prev.append(None)
            continue
        if is_epigraph(txt):
            # Epígrafe em CAIXA ALTA não quebra a ligação entre o parágrafo anterior e o seguinte, nem encerra lista
            real_prev.append(None)
            continue
        prev = last_real if (last_real is not None and same_chapter(last_real, r)) else None
        real_prev.append(prev)

        tnorm = norm(str(r.get("title") or ""))
        if active_lead is not None and active_lead[1] == tnorm and is_list_item(txt):
            links.setdefault(str(pnum), {})["l"] = active_lead[0]
        elif is_list_lead(txt) and not is_list_item(txt):
            active_lead = (pnum, tnorm)
        elif active_lead is not None and (active_lead[1] != tnorm or not is_list_item(txt)):
            active_lead = None

        if prev is not None:
            hp = has_prev_cue(txt, source_id)
            hn = has_next_cue(str(prev.get("text") or ""), txt, source_id)
            # Se for item de lista com leadRow conhecido, `l` já resolve o vínculo do enunciado sem depender do item vizinho
            in_list_chain = bool(links.get(str(pnum), {}).get("l"))
            if not in_list_chain:
                pairs.append((prev, r, hp, hn))
        last_real = r

    # Passo 2: avaliação semântica pela Decisions API (se ligada) ou puramente heurística
    use_ai = bool(cfg["useAi"]) and cfg["aiMode"] != "heuristic"
    if not use_ai:
        for a, b, hp, hn in pairs:
            ap, bp = int(a["paragraph"]), int(b["paragraph"])
            if hp:
                links.setdefault(str(bp), {})["pr"] = ap
            if hn:
                links.setdefault(str(ap), {})["nx"] = bp
        eval_n = 0
    else:
        to_ask = pairs if cfg["aiMode"] == "all" else [
            x for x in pairs
            if x[2] or x[3] or source_id in NARRATIVE_SOURCES or len(plain(str(x[1].get("text") or ""))) < 220
        ]
        eval_n = len(to_ask)
        ask_fn = decide_fn or (lambda inp, qs: ms.decide(inp, qs, timeout=45))
        batch_pairs = 40  # 2 perguntas por par => 80 perguntas/lote
        prev_min = float(cfg["prevMin"])
        next_min = float(cfg["nextMin"])

        def _pair_excerpt(text: str, limit: int = 550) -> str:
            p = plain(text).replace(" | ", " / ").strip()
            return p if len(p) <= limit else (p[:limit].rsplit(" ", 1)[0] + " […]")

        batches = [to_ask[i:i + batch_pairs] for i in range(0, len(to_ask), batch_pairs)]
        done = 0

        def run_batch(chunk: list[tuple[dict[str, Any], dict[str, Any], bool, bool]]) -> list[tuple[int, int, float, float]]:
            if cancel_check:
                cancel_check()
            qs: list[dict[str, Any]] = []
            for idx, (a, b, _hp, _hn) in enumerate(chunk):
                ta, tb = _pair_excerpt(str(a.get("text") or "")), _pair_excerpt(str(b.get("text") or ""))
                ctx = f"Parágrafo A: «{ta}»\nParágrafo B: «{tb}»"
                qs.append({"type": "predicate", "name": f"p{idx}", "instructions": f"{PREV_Q}\n{ctx}"})
                qs.append({"type": "predicate", "name": f"n{idx}", "instructions": f"{NEXT_Q}\n{ctx}"})
            ans = {x.get("name"): x for x in (ask_fn(BUILD_INPUT, qs) or []) if isinstance(x, dict)}
            res: list[tuple[int, int, float, float]] = []
            for idx, (a, b, hp, hn) in enumerate(chunk):
                pp = (ans.get(f"p{idx}") or {}).get("probability")
                np = (ans.get(f"n{idx}") or {}).get("probability")
                pv = float(pp) if isinstance(pp, (int, float)) else (1.0 if hp else 0.0)
                nv = float(np) if isinstance(np, (int, float)) else (1.0 if hn else 0.0)
                res.append((int(a["paragraph"]), int(b["paragraph"]), pv, nv))
            return res

        workers = 1 if decide_fn is not None else min(4, max(1, len(batches)))
        with ms.ContextPool(max_workers=workers) as ex:
            for chunk_res in ex.map(run_batch, batches):
                if cancel_check:
                    cancel_check()
                for ap, bp, pv, nv in chunk_res:
                    if pv >= prev_min:
                        links.setdefault(str(bp), {})["pr"] = ap
                    if nv >= next_min:
                        links.setdefault(str(ap), {})["nx"] = bp
                done += len(chunk_res)
                if progress_cb:
                    progress_cb(done, eval_n)

    summary = {
        "records": len(rows),
        "links": sum(1 for v in links.values() if "pr" in v or "nx" in v),
        "listItems": sum(1 for v in links.values() if "l" in v),
        "pairsEvaluated": eval_n,
        "builtAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    return links, summary


class BuildManager:
    """Executa em segundo plano a construção/reconstrução de `paragraph_links.json` para a aba Corpus."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._state: dict[str, Any] = {
            "running": False,
            "currentSource": "",
            "doneSources": 0,
            "totalSources": 0,
            "donePairs": 0,
            "totalPairs": 0,
            "error": "",
            "startedAt": None,
            "finishedAt": None,
        }

    def status(self, path: Path | None = None) -> dict[str, Any]:
        store = load_store(path)
        with self._lock:
            job = dict(self._state)
        return {
            "config": store["config"],
            "updatedAt": store.get("updatedAt"),
            "meta": store.get("meta", {}),
            "currentCorpus": is_current(store),
            "sequentialSources": list(SEQUENTIAL_SOURCES),
            "atomicSources": list(ATOMIC_SOURCES),
            "job": job,
        }

    def cancel(self) -> dict[str, Any]:
        self._cancel.set()
        with self._lock:
            return dict(self._state)

    def start(self, sources: list[str] | None = None, rebuild: bool = True, path: Path | None = None) -> dict[str, Any]:
        cfg = get_config(path)
        target_srcs = [s for s in (sources or cfg["sources"]) if s in SOURCE_SET]
        if not target_srcs:
            target_srcs = list(SEQUENTIAL_SOURCES)
        if not rebuild:
            mapped = current_links(load_store(path))[1]
            target_srcs = [s for s in target_srcs if s not in mapped]
        with self._lock:
            if self._state["running"]:
                return dict(self._state)
            self._cancel.clear()
            self._state = {
                "running": True,
                "currentSource": target_srcs[0] if target_srcs else "",
                "doneSources": 0,
                "totalSources": len(target_srcs),
                "donePairs": 0,
                "totalPairs": 0,
                "error": "",
                "startedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "finishedAt": None,
            }

        def check_cancel() -> None:
            if self._cancel.is_set():
                raise InterruptedError("Construção cancelada pelo usuário.")

        def worker() -> None:
            try:
                fingerprint = ms.corpus_fingerprint()
                for idx, sid in enumerate(target_srcs):
                    check_cancel()
                    with self._lock:
                        self._state["currentSource"] = sid
                        self._state["donePairs"] = 0
                        self._state["totalPairs"] = 0
                    rows = _read_all_paragraphs(sid)
                    check_cancel()

                    def on_prog(done: int, total: int) -> None:
                        with self._lock:
                            self._state["donePairs"] = done
                            self._state["totalPairs"] = total

                    slinks, ssummary = analyze_source(sid, rows, cfg, progress_cb=on_prog, cancel_check=check_cancel)
                    store = dict(load_store(path))
                    links_map, meta_srcs = current_links(store)
                    links_map[sid] = slinks
                    meta_srcs[sid] = ssummary
                    store["links"] = links_map
                    store["meta"] = {**(store.get("meta") or {}), "sources": meta_srcs, "corpus": fingerprint}
                    save_store(store, path)
                    with self._lock:
                        self._state["doneSources"] = idx + 1
            except InterruptedError:
                with self._lock:
                    self._state["error"] = "Cancelada pelo usuário (obras já concluídas foram preservadas)."
            except Exception as exc:  # noqa: BLE001
                log.warning("Construção de clusters falhou", exc_info=True)
                with self._lock:
                    self._state["error"] = str(exc)[:300]
            finally:
                with self._lock:
                    self._state["running"] = False
                    self._state["currentSource"] = ""
                    self._state["finishedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        if not target_srcs:
            with self._lock:
                self._state["running"] = False
                self._state["finishedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return self.status(path)
        threading.Thread(target=worker, daemon=True, name="cluster-builder").start()
        return self.status(path)


builder = BuildManager()


# -- Expansão em tempo de pesquisa + consolidação na Base Canônica ----------------------------------------------------

def _heuristically_selected_rows(
    it: dict[str, Any],
    source_id: str,
    window: dict[int, dict[str, Any]],
    cfg: dict[str, Any],
    matched_rows: set[int] | frozenset[int] = frozenset(),
) -> tuple[list[int], int | None]:
    """Determina os parágrafos vizinhos pela heurística local quando não há entrada pré-calculada."""
    row = int(it.get("row") or 0)
    txt = str(it.get("text") or "")
    lead_row: int | None = None
    picked: list[int] = [row]

    # Enunciado de listagem cujo termo só apareceu no cabeçalho (nenhum filho casou na busca): anexa até listMaxItems filhos
    if is_list_lead(txt) and not is_list_item(txt):
        children: list[int] = []
        cur = row + 1
        steps = 0
        while steps < 12:
            cand = window.get(cur)
            if not cand or not same_chapter(cand, it):
                break
            ctext = str(cand.get("text") or "")
            if is_noise_para(ctext) and plain(ctext).strip().startswith(">"):
                cur += 1
                continue
            if is_list_item(ctext):
                children.append(cur)
                cur += 1
                steps += 1
            else:
                break
        if children and not any(c in matched_rows for c in children):
            return [row, *children[: int(cfg["listMaxItems"])]], row

    # Listagem multi-parágrafo sem mapa: caminha para trás pelos itens numerados/letrados até achar o enunciado
    if is_list_item(txt):
        cur = row - 1
        steps = 0
        while cur >= 1 and steps < 12:
            cand = window.get(cur)
            if not cand:
                break
            ctext = str(cand.get("text") or "")
            if is_noise_para(ctext) and plain(ctext).strip().startswith(">"):
                cur -= 1
                continue
            if not same_chapter(cand, it):
                break
            if is_list_lead(ctext) and not is_list_item(ctext):
                lead_row = cur
                return [cur, row], lead_row
            if not is_list_item(ctext):
                break
            cur -= 1
            steps += 1

    # Caso especial de lista intra-parágrafo (« | ») precedida por enunciado curto (ex.: dupla p=391 -> 392)
    if " | " in txt and row > 1:
        prev = window.get(row - 1)
        if prev and same_chapter(prev, it) and is_list_lead(str(prev.get("text") or "")):
            lead_row = row - 1
            return [row - 1, row], lead_row

    # Olha para trás por anáfora/conector (pulando epígrafes/separadores vazios)
    if cfg["maxPrevSteps"] > 0 and has_prev_cue(txt, source_id):
        cur = row - 1
        left = int(cfg["maxPrevSteps"])
        probe_text = txt
        while cur >= 1 and left > 0:
            cand = window.get(cur)
            if not cand or not same_chapter(cand, it):
                break
            ctext = str(cand.get("text") or "")
            if is_noise_para(ctext) or is_epigraph(ctext):
                cur -= 1
                continue
            picked.insert(0, cur)
            left -= 1
            if not has_prev_cue(ctext, source_id):
                break
            probe_text = ctext
            cur -= 1
            _ = probe_text

    # Olha para frente apenas para exemplos/consequências diretas (nunca puxa listagens inteiras)
    if cfg["maxNextSteps"] > 0:
        cur = row + 1
        right = int(cfg["maxNextSteps"])
        anchor_text = txt
        while right > 0:
            cand = window.get(cur)
            if not cand or not same_chapter(cand, it):
                break
            ctext = str(cand.get("text") or "")
            if is_noise_para(ctext) or is_epigraph(ctext):
                cur += 1
                continue
            if has_next_cue(anchor_text, ctext, source_id) and not is_list_item(ctext):
                picked.append(cur)
                right -= 1
                anchor_text = ctext
                cur += 1
            else:
                break

    return sorted(dict.fromkeys(picked)), lead_row


def _marked_plan(source_id: str, rows: list[int]) -> dict[int, tuple[list[int], int | None]] | None:
    """{posição: (posições do contexto, enunciado)} pelas marcações do corpus; None se a obra não tem marcações ou se
    o MainServer não respondeu."""
    try:
        data = corpus_gate.apoio.continuity(source_id, rows)
    except ms.SERVICE_ERRORS:
        log.warning("Clusters: marcações de continuidade de %s indisponíveis", source_id, exc_info=True)
        return None
    if not data["marked"]:
        return None
    return {int(b["row"]): ([int(r) for r in b["rows"]], b.get("leadRow")) for b in data["blocks"]}


def _block_rows(it: dict[str, Any]) -> list[int]:
    """Os parágrafos que o texto do item já reúne, quando ele é um bloco do índice semântico (`unitSpans`)."""
    rows = sorted({int(s["row"]) for s in it.get("unitSpans") or [] if isinstance(s, dict) and s.get("row")})
    return rows if len(rows) > 1 else []


def enrich_items(
    source_id: str,
    items: list[dict[str, Any]],
    *,
    st: dict[str, Any] | None = None,
    fetcher: Callable[[str, list[int]], dict[int, dict[str, Any]]] | None = None,
    path: Path | None = None,
) -> list[dict[str, Any]]:
    """Anexa `contextText`, `contextRows` (e `leadRow` em listagens) aos itens, pelas marcações do corpus ou, nas obras
    sequenciais sem elas, pelo mapa ou pela heurística. `item['text']` fica intacto para a aba Busca léxica.
    O bloco do índice semântico já traz os seus parágrafos: só recebe o começo da sequência, se faltar."""
    cfg = normalize_config({**get_config(path), **(st.get("clusters") if isinstance(st, dict) and isinstance(st.get("clusters"), dict) else {})})
    if not items or not cfg["enabled"]:
        return items
    for it in items:
        if block := _block_rows(it):
            it["contextRows"], it["contextText"] = block, str(it.get("text") or "").strip()
    row_nums = [int(it.get("row") or 0) for it in items if isinstance(it.get("row"), int) or str(it.get("row") or "").isdigit()]
    row_nums = [r for r in row_nums if r > 0]
    if not row_nums:
        return items

    marked = _marked_plan(source_id, row_nums)
    if marked is None and (source_id not in SOURCE_SET or source_id not in cfg["sources"]):
        return items
    links_all, meta_srcs = current_links(load_store(path)) if marked is None else ({}, {})
    src_links = links_all.get(source_id) or {}
    has_map = source_id in meta_srcs
    if marked is None and not has_map and not cfg["heuristicFallback"]:
        return items

    read = fetcher or cc.fetch_paragraphs
    matched_rows = set(row_nums)
    need: set[int] = set()
    plan_by_row: dict[int, tuple[list[int], int | None]] = {}

    if marked is not None:
        plan_by_row = marked
        need.update(r for rows, _lead in marked.values() for r in rows)
    elif has_map:
        list_children_of: dict[int, list[int]] = {}
        for k_str, v in src_links.items():
            if isinstance(v, dict) and "l" in v and str(k_str).isdigit():
                list_children_of.setdefault(int(v["l"]), []).append(int(k_str))
        for k_lead in list_children_of:
            list_children_of[k_lead].sort()

        for it in items:
            row = int(it.get("row") or 0)
            if row <= 0:
                continue
            info = src_links.get(str(row)) or {}
            if "l" in info:
                lead = int(info["l"])
                plan_by_row[row] = ([lead, row], lead)
                need.update([lead, row])
                continue
            # Enunciado de lista quando nenhum item filho casou na busca: traz os itens filhos até listMaxItems
            if row in list_children_of:
                children = list_children_of[row]
                if not any(c in matched_rows for c in children):
                    take_children = children[: int(cfg["listMaxItems"])]
                    plan_by_row[row] = ([row, *take_children], row)
                    need.update([row, *take_children])
                continue
            # Caso intra-parágrafo precedido por lead
            if " | " in str(it.get("text") or "") and "pr" in info:
                lead = int(info["pr"])
                plan_by_row[row] = ([lead, row], lead)
                need.update([lead, row])
                continue
            picked = [row]
            cur = row
            for _ in range(int(cfg["maxPrevSteps"])):
                pr = (src_links.get(str(cur)) or {}).get("pr")
                if not pr or int(pr) in picked:
                    break
                picked.insert(0, int(pr))
                cur = int(pr)
            cur = row
            for _ in range(int(cfg["maxNextSteps"])):
                nx = (src_links.get(str(cur)) or {}).get("nx")
                if not nx or int(nx) in picked:
                    break
                if (src_links.get(str(nx)) or {}).get("l") == row:
                    break
                picked.append(int(nx))
                cur = int(nx)
            if len(picked) > 1:
                plan_by_row[row] = (picked, None)
                need.update(picked)
    else:
        for it in items:
            row = int(it.get("row") or 0)
            if row <= 0:
                continue
            txt = str(it.get("text") or "")
            if has_prev_cue(txt, source_id) or is_list_item(txt) or is_list_lead(txt) or " | " in txt or cfg["maxNextSteps"] > 0:
                lo = max(1, row - (10 if is_list_item(txt) else int(cfg["maxPrevSteps"]) + 1))
                hi = row + (int(cfg["listMaxItems"]) + 2 if is_list_lead(txt) else int(cfg["maxNextSteps"]) + 1)
                need.update(range(lo, hi + 1))

    if not need:
        return items
    try:
        fetched = read(source_id, sorted(need))
    except Exception:  # noqa: BLE001 — sem MainServer/em teste offline, segue sem expandir
        log.warning("Clusters: busca de vizinhos em %s indisponível", source_id, exc_info=True)
        return items
    max_chars = int(cfg["maxMergedChars"])

    for it in items:
        row = int(it.get("row") or 0)
        if row <= 0:
            continue
        if has_map or marked is not None:
            if row not in plan_by_row:
                continue
            target_rows, lead_row = plan_by_row[row]
        else:
            local_win = dict(fetched)
            local_win[row] = {"paragraph": row, "title": it.get("title") or "", "text": it.get("text") or ""}
            target_rows, lead_row = _heuristically_selected_rows(it, source_id, local_win, cfg, matched_rows)

        block = _block_rows(it)
        if block:
            target_rows = [r for r in target_rows if r <= row]
        if len(target_rows) <= 1:
            continue

        # Orçamento de caracteres a partir do parágrafo âncora; sem marcação, também a mesma fronteira de capítulo
        anchor_text = str(it.get("text") or "").strip()
        parts: dict[int, str] = {row: anchor_text}
        used_chars = len(anchor_text)

        # Prioriza `leadRow` (enunciado) primeiro; em dependência estrita, prioriza anteriores; em `develops` longo,
        # evita inflar `contextText` com cadeias longas quando o parágrafo âncora já é autossuficiente.
        dep = str(it.get("dependency") or "").strip().lower()
        strict_dep = dep in ("depends", "continues", "fragment")
        ordered_candidates = [r for r in target_rows if r != row]
        if lead_row is not None and lead_row in ordered_candidates:
            ordered_candidates.remove(lead_row)
            ordered_candidates.insert(0, lead_row)
        elif strict_dep:
            ordered_candidates.sort(key=lambda r: (0 if r < row else 1, abs(r - row)))
        else:
            ordered_candidates.sort(key=lambda r: abs(r - row))
            if dep == "develops" and len(anchor_text) >= 240:
                prev_one = [r for r in ordered_candidates if r < row][:1]
                next_one = [r for r in ordered_candidates if r > row][:1]
                ordered_candidates = prev_one + next_one

        full: set[bool] = set()  # nas marcações, o lado (antes ou depois do âncora) em que o orçamento acabou
        for rnum in ordered_candidates:
            rec = fetched.get(rnum)
            if not rec or (rnum < row) in full or (marked is None and not same_chapter(rec, it)):
                continue
            rtxt = str(rec.get("text") or "").strip()
            if not rtxt or (marked is None and is_noise_para(rtxt)):
                continue
            if used_chars + len(rtxt) + 2 > max_chars:
                if marked is not None and rnum != lead_row:
                    full.add(rnum < row)
                continue
            parts[rnum] = rtxt
            used_chars += len(rtxt) + 2

        if len(parts) <= 1:
            continue
        final_rows = sorted(parts)
        it["contextRows"] = sorted({*final_rows, *block})
        it["contextText"] = "\n\n".join(parts[r] for r in final_rows)
        if lead_row is not None and lead_row in parts:
            it["leadRow"] = lead_row
            if lead_row != row and parts[lead_row] and not it.get("leadText"):
                it["leadText"] = parts[lead_row]
    return items


def consolidate_entries(
    entries: list[dict[str, Any]],
    *,
    st: dict[str, Any] | None = None,
    path: Path | None = None,
    fate: dict[int, tuple[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Funde entradas aprovadas da mesma obra e capítulo quando compartilham `leadRow` (itens da mesma lista)
    ou têm janelas `contextRows` sobrepostas/contidas, evitando repetir o enunciado ou o mesmo vizinho ao LLM.
    Se `fate` for fornecido, atualiza entradas absorvidas para `("repetido", prev)` para manter `cid[id(e)]` válido."""
    cfg = normalize_config({**get_config(path), **(st.get("clusters") if isinstance(st, dict) and isinstance(st.get("clusters"), dict) else {})})
    if not entries or not cfg["enabled"] or not cfg["consolidateOverlaps"]:
        return entries

    max_chars = int(cfg["maxMergedChars"])
    list_max = int(cfg["listMaxItems"])
    out: list[dict[str, Any]] = []

    def _entry_rows(e: dict[str, Any]) -> list[int]:
        it = e["item"]
        cr = it.get("contextRows")
        if isinstance(cr, list) and cr:
            return [int(x) for x in cr if isinstance(x, int)]
        r = it.get("row")
        return [int(r)] if isinstance(r, int) and r > 0 else []

    def _segments(it: dict[str, Any]) -> dict[int, str]:
        rows = _entry_rows({"item": it})
        if len(rows) <= 1:
            return {rows[0]: str(it.get("text") or "").strip()} if rows else {}
        chunks = [c.strip() for c in str(it.get("contextText") or "").split("\n\n") if c.strip()]
        if len(chunks) == len(rows):
            return dict(zip(rows, chunks))
        return {rows[0]: item_text(it)}

    for e in entries:
        it = e["item"]
        src_id = e.get("indexId") or ""
        rows = _entry_rows(e)
        if not rows or (src_id not in SOURCE_SET and not it.get("contextRows")):
            out.append(e)
            continue

        lead = it.get("leadRow")
        rset = set(rows)
        merged_done = False

        for prev in out:
            if (prev.get("indexId") or "") != src_id:
                continue
            pit = prev["item"]
            if not same_chapter(pit, it):
                continue
            prows = _entry_rows(prev)
            if not prows:
                continue
            pset = set(prows)
            plead = pit.get("leadRow")
            shared_lead = lead is not None and plead is not None and lead == plead
            overlapping = bool(rset & pset)
            if not (shared_lead or overlapping):
                continue
            if shared_lead and len(pset | rset) - 1 > list_max:
                continue

            combined_segs, segs = _segments(pit), _segments(it)
            union_rows = sorted(pset | rset)
            if len(combined_segs) == len(pset) and len(segs) == len(rset):
                for k, v in segs.items():
                    combined_segs.setdefault(k, v)
                new_text = "\n\n".join(combined_segs[k] for k in union_rows)
            elif rset <= pset or pset <= rset:  # texto que não se separa por parágrafo: fica o que contém o outro
                new_text = item_text(pit if rset <= pset else it)
            else:
                continue
            if len(new_text) > max_chars:
                continue

            # Consolida preservando a maior nota, união dos aspectos e todos os `contextRows`
            new_it = dict(pit)
            new_it["contextRows"] = union_rows
            new_it["contextText"] = new_text
            if lead is not None:
                new_it["leadRow"] = lead
            if (it.get("relevance") or 0) > (new_it.get("relevance") or 0):
                new_it["relevance"] = it["relevance"]
            if isinstance(it.get("aspects"), dict):
                merged_asp = dict(new_it.get("aspects") or {})
                for k, v in it["aspects"].items():
                    if isinstance(v, (int, float)) and v > (merged_asp.get(k) or 0):
                        merged_asp[k] = v
                new_it["aspects"] = merged_asp
            prev["item"] = new_it
            if fate is not None:
                if id(e) in fate:
                    fate[id(e)] = ("repetido", prev)
                for fk, (fst, ftw) in list(fate.items()):
                    if ftw is e:
                        fate[fk] = (fst, prev)
            merged_done = True
            break

        if not merged_done:
            out.append(e)
    return out
