"""Avaliação da ficha do trecho (ADR 0004, fase 3) contra o conjunto de referência (rótulos da LLM).

Uso (com o MainServer de pé, já com as rotas da fase 2):

    python -X utf8 backend/tools/ficha_avaliar.py reports/referencia_2026-11 reports/ficha_sombra_2026-11 \
        [--configs 5:4,1:4,10:4,5:all]

Cada config é `por_req:k_vet` (trechos por requisição : blocos pontuados pelos vetores; `all` = todos). Roda a ficha
nos trechos de cada <conceito>.json, com o cache local da Decisions desligado (tempo e custo reais), e compara com
<conceito>.ia.json e com a triagem atual (`meta`). Grava `fichas.json` (as respostas) e `README.md` (as tabelas).
"""
from __future__ import annotations

import argparse
import contextvars
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ficha as fc  # noqa: E402
from app.config import REFERENCIA_MODEL  # noqa: E402
from app import mainserver as ms  # noqa: E402
from app.catalogo import BLOCOS  # noqa: E402

IDS = [b.id for b in BLOCOS]
PISO = 5.0  # nota mínima do bloco (0–10), o piso do catálogo
MINIMOS = {"definologia": 1, "caracterologia": 3, "relacoes": 3}
# triagem atual (blockScores) → bloco do catálogo, para comparar a precisão no corte 5
ANTIGOS = {"desambiguacao": "desambiguacao", "especialidades": "campos", "analogias_campos": "campos",
           "analogias_parafatos": "parafatologia", "analogias_atributos": "atributologia",
           "analogias_antagonicos": "antonimologia", "descritores": "caracterologia", "casuistica": "exemplologia",
           "autopesquisa": "autopesquisa"}


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return round(num / den, 3) if den else None


def _pr(tp: int, fp: int, fn: int) -> str:
    p = f"{tp / (tp + fp):.2f}" if tp + fp else "—"
    r = f"{tp / (tp + fn):.2f}" if tp + fn else "—"
    return f"{p} / {r} ({tp}+{fp}fp, {fn}fn)"


def load(folder: Path, ref: str = "ia") -> list[dict[str, Any]]:
    sets = []
    for f in sorted(folder.glob("*.json")):
        if f.name.endswith((".labels.json", ".ia.json", ".ia2.json")):
            continue
        data = json.loads(f.read_text(encoding="utf-8"))
        ia = json.loads(f.with_name(f"{f.stem}.{ref}.json").read_text(encoding="utf-8"))["labels"]
        sets.append({"slug": f.stem, "term": data["term"], "sense": data.get("sense") or "",
                     "items": [{**it, "n": int(it["n"])} for it in data["items"]], "ia": ia})
    return sets


def run_config(s: dict[str, Any], por_req: int, k_vet: int | None, vecs) -> dict[str, Any]:
    def go():
        ms.cache_decisions("off")
        return fc.ficha(s["term"], s["sense"], s["items"], por_req=por_req, k_vet=k_vet, vecs=vecs)
    return contextvars.copy_context().run(go)


def metrics(sets: list[dict[str, Any]], runs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rel_f, rel_i, rel_old = [], [], []
    def_tp = def_fp = def_fn = 0
    rel3 = [0, 0, 0]
    hit1 = hit3 = n_main = 0
    pre_cov = pre_tot = 0
    blk = {b: [0, 0, 0] for b in IDS}  # tp, fp, fn (nota ≥ PISO e ficha rel ≥ 3) × (ia: bloco e rel ≥ 3)
    old = {b: [0, 0, 0] for b in set(ANTIGOS.values())}
    new_same = {b: [0, 0, 0] for b in set(ANTIGOS.values())}
    bases: dict[str, dict[str, int]] = {}
    for s in sets:
        fichas = runs[s["slug"]]["fichas"]
        base = {b: 0 for b in IDS}
        for it in s["items"]:
            n, lab = it["n"], s["ia"].get(str(it["n"]))
            f = fichas.get(n)
            if not lab or not f or f["rel"] is None:
                continue
            rel_f.append(f["rel"])
            rel_i.append(lab["rel"])
            rel_old.append(float((it.get("meta") or {}).get("score") or 0))
            pos_i = lab["rel"] >= 3
            pos_f = f["rel"] >= 2.5
            rel3[0 if pos_f and pos_i else 1 if pos_f else 2 if pos_i else 0] += pos_f or pos_i
            dprob = f.get("def") or 0
            def_tp += dprob > 0.5 and lab["def"]
            def_fp += dprob > 0.5 and not lab["def"]
            def_fn += dprob <= 0.5 and lab["def"]
            ia_blocks = [b for b in lab["blocos"] if b in IDS]
            if pos_i and ia_blocks:
                n_main += 1
                dist = sorted(((p, b) for b, p in f["blocos"].items() if b in IDS), reverse=True)
                top = [b for _, b in dist]
                hit1 += bool(top) and top[0] == ia_blocks[0]
                hit3 += ia_blocks[0] in top[:3]
            if lab["rel"] >= 2:
                for b in ia_blocks:
                    pre_tot += 1
                    pre_cov += b in f["notas"]
            for b in IDS:
                nota = f["notas"].get(b)
                got = nota is not None and nota >= PISO and f["rel"] >= 2.5
                want = pos_i and b in ia_blocks
                blk[b][0] += got and want
                blk[b][1] += got and not want
                blk[b][2] += want and not got
                base[b] += got
            bs = (it.get("meta") or {}).get("blockScores") or {}
            seen_old: dict[str, bool] = {}
            for ob, nb in ANTIGOS.items():
                if ob in bs:
                    seen_old[nb] = seen_old.get(nb, False) or float(bs[ob]) >= 5
            for nb, got_old in seen_old.items():
                want = pos_i and nb in ia_blocks
                old[nb][0] += got_old and want
                old[nb][1] += got_old and not want
                old[nb][2] += want and not got_old
                nota = f["notas"].get(nb)
                got = nota is not None and nota >= PISO and f["rel"] >= 2.5
                new_same[nb][0] += got and want
                new_same[nb][1] += got and not want
                new_same[nb][2] += want and not got
        bases[s["term"]] = base
    stats = [runs[s["slug"]]["stats"] for s in sets]
    tok = sum(x["inputTokens"] for x in stats)
    cached = sum(x["cachedTokens"] for x in stats)
    return {
        "spearman": spearman(rel_f, rel_i), "spearmanAtual": spearman(rel_old, rel_i),
        "exato": round(sum(round(a) == b for a, b in zip(rel_f, rel_i)) / max(1, len(rel_f)), 3),
        "ate1": round(sum(abs(a - b) <= 1 for a, b in zip(rel_f, rel_i)) / max(1, len(rel_f)), 3),
        "rel3": rel3, "def": [def_tp, def_fp, def_fn], "hit1": hit1, "hit3": hit3, "nMain": n_main,
        "prefiltro": [pre_cov, pre_tot], "blocos": blk, "antigos": old, "novosMesmos": new_same, "bases": bases,
        "ms": max(x["ms"] for x in stats), "msSoma": sum(x["ms"] for x in stats),
        "requisicoes": sum(x["requisicoes"] for x in stats), "perguntas": sum(x["perguntas"] for x in stats),
        "falhas": sum(x["falhas"] for x in stats), "inputTokens": tok, "cachedTokens": cached,
        "cacheRate": round(cached / tok, 3) if tok else 0.0, "custoUsd": round(sum(x["custoUsd"] for x in stats), 4),
    }


def report(out: Path, sets: list[dict[str, Any]], res: dict[str, dict[str, Any]], ref: str = "ia") -> None:
    lines = ["# Ficha do trecho contra a referência (ADR 0004, fase 3)", "",
             f"{sum(len(s['items']) for s in sets)} trechos de {len(sets)} conceitos "
             f"({', '.join(s['term'] for s in sets)}); rótulos do `{REFERENCIA_MODEL}` (`reports/referencia_2026-11/*.{ref}.json`). "
             "Config `por_req:k_vet` = trechos por requisição : blocos pontuados (pelos vetores; `all` = todos). "
             "Cache local da Decisions desligado.", "",
             "## Visão geral", "",
             "| Config | Spearman rel. (atual) | exato / ±1 | rel ≥ 3: prec. / cob. | definição: prec. / cob. "
             "| bloco principal 1º / 3 primeiros | pré-filtro cobre | tempo (maior conceito) | req. | cache | custo |",
             "|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
    for name, m in res.items():
        r3 = m["rel3"]
        lines.append(
            f"| {name} | {m['spearman']} ({m['spearmanAtual']}) | {m['exato']:.2f} / {m['ate1']:.2f} "
            f"| {_pr(r3[0], r3[1], r3[2])} | {_pr(*m['def'])} "
            f"| {m['hit1']}/{m['nMain']} · {m['hit3']}/{m['nMain']} "
            f"| {m['prefiltro'][0]}/{m['prefiltro'][1]} | {m['ms'] / 1000:.1f} s | {m['requisicoes']} "
            f"| {m['cacheRate']:.0%} | US$ {m['custoUsd']} |")
    best = next(iter(res))
    m = res[best]
    lines += ["", f"## Por bloco ({best}): nota ≥ {PISO:g} e relevância ≥ 3 contra a referência (bloco e relevância ≥ 3)",
              "", "| Bloco | prec. / cob. |", "|:--|--:|"]
    for b in IDS:
        tp, fp, fn = m["blocos"][b]
        if tp + fp + fn:
            lines.append(f"| {b} | {_pr(tp, fp, fn)} |")
    lines += ["", f"## Triagem atual × ficha nos mesmos blocos ({best})", "",
              "Atual: a nota do bloco ≥ 5 (`blockScores`, só nos trechos que a tinham); ficha: nota ≥ 5 e relevância ≥ 3.",
              "", "| Bloco | atual prec. / cob. | ficha prec. / cob. |", "|:--|--:|--:|"]
    for b in sorted(m["antigos"]):
        lines.append(f"| {b} | {_pr(*m['antigos'][b])} | {_pr(*m['novosMesmos'][b])} |")
    lines += ["", f"## Bases por conceito ({best}): trechos por bloco na amostra de 75", "",
              "| Bloco | " + " | ".join(m["bases"]) + " |", "|:--|" + "--:|" * len(m["bases"])]
    for b in IDS:
        lines.append(f"| {b}{' (mín. ' + str(MINIMOS[b]) + ')' if b in MINIMOS else ''} | "
                     + " | ".join(str(m["bases"][t][b]) for t in m["bases"]) + " |")
    (out / f"metricas_{ref}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("out")
    ap.add_argument("--configs", default="5:4,1:4,10:4,5:all")
    ap.add_argument("--ref", default="ia", help="ia (catálogo antigo) ou ia2 (catálogo novo)")
    ap.add_argument("--reuse", action="store_true", help="refaz só as métricas, com as fichas de <out>/fichas.json")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sets = load(Path(a.folder), a.ref)
    res: dict[str, dict[str, Any]] = {}
    if a.reuse:
        raw = json.loads((out / "fichas.json").read_text(encoding="utf-8"))["execucoes"]
        for cfg, runs in raw.items():
            res[cfg] = metrics(sets, {k: {"stats": v["stats"], "fichas": {int(n): f for n, f in v["fichas"].items()}}
                                      for k, v in runs.items()})
        report(out, sets, res, a.ref)
        return
    vecs = {s["slug"]: fc.vetores([it.get("text") or "" for it in s["items"]], s["term"]) for s in sets}
    raw = {}
    for cfg in a.configs.split(","):
        pr, kv = cfg.split(":")
        k_vet = None if kv == "all" else int(kv)
        runs = {s["slug"]: run_config(s, int(pr), k_vet, vecs[s["slug"]]) for s in sets}
        res[cfg] = metrics(sets, runs)
        raw[cfg] = {k: {"stats": v["stats"], "fichas": {str(n): f for n, f in v["fichas"].items()}}
                    for k, v in runs.items()}
        m = res[cfg]
        print(f"{cfg}: spearman {m['spearman']} (atual {m['spearmanAtual']}) · hit1 {m['hit1']}/{m['nMain']} · "
              f"cache {m['cacheRate']:.0%} · {m['ms'] / 1000:.1f} s · US$ {m['custoUsd']} · falhas {m['falhas']}",
              flush=True)
    (out / "fichas.json").write_text(json.dumps({"metricas": res, "execucoes": raw}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    report(out, sets, res, a.ref)


if __name__ == "__main__":
    main()
