"""Banco de comparação: roda uma lista fixa de termos pela API do DeepResearch e mede a qualidade.

Cada rodada grava, em benchmarks/<rótulo>/, o result.json de cada termo e um summary.json com as métricas;
`--compare` monta um relatório Markdown de antes e depois. O cache do LLM fica desligado (cada rodada pede
tudo de novo) e as pesquisas são apagadas do histórico depois de copiadas (use --keep para mantê-las).

    python scripts/benchmark.py run base                 # linha de base
    python scripts/benchmark.py run esforco-medio        # depois de uma mudança
    python scripts/benchmark.py compare base esforco-medio
    python scripts/benchmark.py run p-todos --only Proéxis Cosmoética Holomemória --porteira todos
    python scripts/benchmark.py run p-triagem --only Proéxis Cosmoética Holomemória --porteira triagem

    python scripts/benchmark.py golden benchmarks/r9-final/*.json   # confere contra o golden set do dono

O comando run usa o backend e o MainServer. Os comandos replay e golden medem arquivos existentes, sem executar IA.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks"
GOLDEN = OUT / "golden.json"  # o golden set editorial, anotado pelo dono (STATUS, item 18)
API = os.environ.get("DEEPRESEARCH_BENCH_API", "http://127.0.0.1:8020/api")  # outra instância do backend, se preciso
# (termo, ajustes próprios): termos simples, uma expressão composta e uma consulta de dois conceitos
TERMS: list[tuple[str, dict[str, Any]]] = [
    ("Paradireito", {}),
    ("Paracérebro", {}),
    ("Proéxis", {}),
    ("Tenepes", {}),
    ("Cosmoética", {}),
    ("Autopesquisa", {}),
    ("Holomemória", {}),
    ("Consciência", {"acepcao": "o ser, a individualidade consciente", "acepcaoOutras": ["lucidez"]}),
    ("Encapsulamento energético", {}),
    ("Personalidade antigargalo", {"asPhrase": True}),
    ("Recin e Reurbex", {"multiMode": "each"}),
    ("Comunex de Paraprocedência", {}),
    ("Paradireito e Cosmoética", {"multiMode": "each"}),
    ("Proéxis e Tenepes", {"multiMode": "each"}),
]
BASE_SETTINGS = {"llmCache": False}
PARALLEL = 2  # o backend roda 2 pesquisas por vez; as demais esperariam na fila
TIMEOUT = 900


def slug(term: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", term.lower().encode("ascii", "ignore").decode()).strip("-") or "termo"


def porteira(term: str, mode: str, sources: list[str], dest: Path) -> dict[str, Any]:
    """O que a porteira mandaria à pesquisa (ADR 0003, etapa 2). O campo vem do `term-field` com a IA e o cache
    ligado, para as duas rodadas lerem os mesmos candidatos; a diferença fica só na triagem.
    «todos»: todos os sinônimos da IA marcados, nada desmarcado. «triagem»: as formas «fora» desmarcadas."""
    got = requests.post(f"{API}/term-field", json={"term": term, "sources": sources, "llmCache": True, "ai": True},
                        timeout=300)
    got.raise_for_status()
    prev = got.json()
    tri = prev.get("triage") or {}
    (dest / f"{slug(term)}.porteira.json").write_text(json.dumps(prev, ensure_ascii=False, indent=1), encoding="utf-8")
    syn = [x["form"] for x in prev.get("synonyms") or [] if x.get("form")]
    if mode == "triagem" and "triage" not in prev:  # backend anterior à triagem (1.5.031): a rodada sairia igual
        raise RuntimeError(f"{term}: o term-field de {API} não devolveu a triagem; reinicie o backend")
    if mode == "todos":
        return {"fieldForms": syn}
    off = sorted(f for f, c in (tri.get("classes") or {}).items() if c == "fora")
    return {"fieldForms": [f for f in syn if f not in off], "fieldOff": off}


def run_one(term: str, extra: dict[str, Any], dest: Path, keep: bool, overrides: dict[str, Any],
            gate: str = "", sources: list[str] | None = None, reference: dict[str, Any] | None = None) -> dict[str, Any]:
    chosen = porteira(term, gate, sources or [], dest) if gate else {}
    job = requests.post(f"{API}/research", json={"term": term, **BASE_SETTINGS, **overrides, **chosen, **extra},
                        timeout=30)
    job.raise_for_status()
    jid = job.json()["id"]
    t0 = time.time()
    while True:
        time.sleep(3)
        data = requests.get(f"{API}/research/{jid}", timeout=30).json()
        if data.get("status") != "running":
            break
        if time.time() - t0 > TIMEOUT:
            raise TimeoutError(f"{term}: passou de {TIMEOUT} s")
    (dest / f"{slug(term)}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    if not keep:
        requests.delete(f"{API}/research/{jid}", timeout=30)
    print(f"  {term}: {data.get('status')}", flush=True)
    row = metrics(data, reference)
    if gate:
        row.update(gate=gate, fieldForms=sorted(set(chosen.get("fieldForms") or [])), fieldOff=chosen.get("fieldOff") or [])
    return row


def metrics(data: dict[str, Any], reference: dict[str, Any] | None = None) -> dict[str, Any]:
    from datetime import datetime

    result = data.get("result") or {}
    concepts = result.get("parts") or [result]
    canons = [c["canon"] for c in concepts if c.get("canon")]
    if relation := (result.get("relation") or {}).get("canon"):
        canons.append(relation)
    canon_items = [item for canon in canons for item in canon.get("items") or []]
    canon_keys = {(item.get("indexId"), str(item["row"])) for item in canon_items if item.get("row") is not None}
    candidates = [item for canon in canons for item in canon.get("rated") or []]
    decisions = {}
    for item in candidates:
        key = (item.get("indexId"), str(item["row"])) if item.get("row") is not None else None
        if key and key[0]:
            decisions["/".join(key)] = item.get("status")
    decisions.update({f"{source}/{row}": "base" for source, row in canon_keys if source})

    stores = list((result.get("blocos") or {}).values())
    blocks = [b for store in stores for b in store.values() if b.get("tipo") not in ("apoio", "lingua")]
    items = [it for b in blocks for it in b.get("itens") or [] if it.get("origem") == "novo"]
    support_rows = [check for rec in (result.get("conferencia") or {}).values()
                    for check in (rec.get("sustentacao") or {}, rec.get("novaSustentacao") or {})]
    from collections import Counter

    claims: Counter[str] = Counter()
    for check in support_rows:
        if check.get("versao") == 2:
            claims.update(check.get("afirmacoes") or {})
    cites = result.get("citations") or []
    llm = result.get("llm") or {}
    t0, t1 = data.get("createdAt"), data.get("finishedAt")
    expected = {(x["indexId"], str(x["row"])) for x in (reference or {}).get("excerpts") or []}
    return {
        "term": data.get("term"), "status": data.get("status"),
        "seconds": (datetime.fromisoformat(t1) - datetime.fromisoformat(t0)).total_seconds() if t0 and t1 else None,
        "firstUsefulMs": result.get("firstUsefulMs"),
        "candidates": len(candidates), "candidateDecisions": decisions, "canonicalPassages": len(canon_items),
        "referenceCoverage": len(canon_keys & expected) / len(expected) if expected else None,
        "citedPassages": len(cites), "citedSources": sorted({c["source"] for c in cites if c.get("source")}),
        "blockItems": len(items), "supportClaims": dict(claims),
        "confirmedShare": claims["integral"] / sum(claims.values()) if claims else None,
        "supportQuestions": sum(rec.get("perguntas", 0) for rec in support_rows),
        "unsupportedCitations": sum(rec.get("citacoesRemovidas", 0) for rec in support_rows),
        "removedItems": sum(rec.get("itensSemApoio", 0) for rec in support_rows),
        "nuclearDefinitions": {term: d for term, store in (result.get("blocos") or {}).items()
                               if (d := (store.get("definologia") or {}).get("sintese"))},
        "llmCalls": llm.get("calls"), "inputTokens": llm.get("inputTokens"), "outputTokens": llm.get("outputTokens"),
        "costUsd": llm.get("cost"), "costByStage": {k: v.get("cost") for k, v in (llm.get("byStep") or {}).items()},
        "decisionsByStage": (result.get("decisions") or {}).get("byStage") or {},
        "warnings": result.get("warnings") or [],
    }


def parse_overrides(pairs: list[str] | None) -> dict[str, Any]:
    """«aiPool=400 aiCanon=150» → ajustes da rodada (JSON quando der: números, booleanos)."""
    out: dict[str, Any] = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def cmd_run(label: str, keep: bool, only: list[str] | None, overrides: dict[str, Any], gate: str = "",
            references: dict[str, Any] | None = None) -> None:
    dest = OUT / label
    dest.mkdir(parents=True, exist_ok=True)
    try:
        requests.get(f"{API}/health", timeout=10).raise_for_status()
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"Backend indisponível em {API}: {exc}")
    opts = requests.get(f"{API}/options", timeout=30).json()
    known = set(opts.get("settingsKeys") or [])
    sources = list(((opts.get("defaults") or {}).get("sources")) or [])
    unknown = sorted(k for k in overrides if known and k not in known)
    if unknown:  # Ajuste retirado ou com erro de digitação: o backend o ignoraria em silêncio
        print(f"Aviso: o backend não conhece {', '.join(unknown)}; a rodada segue sem esses ajustes.", flush=True)
    terms = [t for t in TERMS if not only or t[0] in only]
    print(f"Rodada «{label}»: {len(terms)} termos" + (f" · ajustes {overrides}" if overrides else ""), flush=True)
    with ThreadPoolExecutor(PARALLEL) as ex:
        rows = list(ex.map(lambda t: run_one(t[0], t[1], dest, keep, overrides, gate, sources, (references or {}).get(t[0])), terms))
    (dest / "summary.json").write_text(json.dumps({"label": label, "when": time.strftime("%Y-%m-%d %H:%M"),
                                                   "overrides": overrides, "gate": gate, "rows": rows},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Gravado em {dest}")


def _num(value: Any) -> str:
    if value is None:
        return "—"
    return f"{value:.4g}" if isinstance(value, float) else str(value)


def cmd_compare(a: str, b: str) -> None:
    def read(label):
        return {r["term"]: r for r in json.loads((OUT / label / "summary.json").read_text(encoding="utf-8"))["rows"]}

    before, after = read(a), read(b)
    cols = [("seconds", "tempo total (s)"), ("firstUsefulMs", "primeira resposta útil (ms)"),
            ("candidates", "candidatos"), ("canonicalPassages", "canônica"), ("referenceCoverage", "cobertura"),
            ("confirmedShare", "afirmações com apoio integral"), ("removedItems", "itens retirados"), ("costUsd", "custo (US$)")]
    lines = [f"# Comparação · {a} → {b}", "", "| Termo | " + " | ".join(label for _, label in cols) + " |",
             "|" + "---|" * (len(cols) + 1)]
    notes = []
    for term in dict.fromkeys([*before, *after]):
        left, right = before.get(term, {}), after.get(term, {})
        lines.append(f"| {term} | " + " | ".join(f"{_num(left.get(k))} → {_num(right.get(k))}" for k, _ in cols) + " |")
        if (left.get("gate") != right.get("gate") and isinstance(left.get("fieldForms"), list)
                and left.get("fieldForms") == right.get("fieldForms") and not right.get("fieldOff")):
            notes.append(f"- **{term}** usou as mesmas formas nos dois braços. A rodada não mede o efeito da triagem.")
        old, new = left.get("candidateDecisions") or {}, right.get("candidateDecisions") or {}
        if old and new:
            notes.append(f"- **{term}** · candidatos adicionados {len(new.keys() - old.keys())}, "
                         f"retirados {len(old.keys() - new.keys())}, com destino alterado "
                         f"{sum(old[k] != new[k] for k in old.keys() & new.keys())}.")
        for label, row in ((a, left), (b, right)):
            if costs := row.get("costByStage"):
                notes.append(f"- **{term} / {label}** · " + ", ".join(f"{stage} US$ {_num(cost)}" for stage, cost in costs.items()))
            if stages := row.get("decisionsByStage"):
                notes.append(f"- **{term} / {label} — Decisions** · " + ", ".join(
                    f"{stage} US$ {_num(stats.get('cost'))} ({stats.get('attempts', 0)} tentativas)"
                    for stage, stats in stages.items()))
    out = OUT / f"comparacao_{a}__{b}.md"
    out.write_text("\n".join([*lines, "", *notes, ""]), encoding="utf-8")
    print(out)


def cmd_replay(label: str, files: list[Path], references: dict[str, Any]) -> None:
    rows = []
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append(metrics(data, references.get(data.get("term"))))
    dest = OUT / label
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "summary.json").write_text(json.dumps({"label": label, "rows": rows}, ensure_ascii=False, indent=1),
                                      encoding="utf-8")


def passage_key(index_id: Any, row: Any) -> str | None:
    """«ec/101»: a obra e o parágrafo de um trecho. Nos livros, «402:0-398» vira o parágrafo 402."""
    if not index_id or row is None:
        return None
    if isinstance(row, float) and row.is_integer():
        row = int(row)
    return f"{index_id}/{str(row).split(':')[0]}"


def passage_keyer(canons: list[dict[str, Any]]) -> Callable[[dict[str, Any]], str | None]:
    """A chave de um item da pesquisa. A Definologia fixada vem como «verbete:402», sem o parágrafo; o mesmo texto,
    avaliado, traz o parágrafo real da obra, achado pelo número do verbete."""
    rows = {(it.get("indexId"), str(it.get("number"))): it.get("row") for c in canons for it in c.get("rated") or []
            if it.get("number") and not str(it.get("row") or "").startswith("verbete:")}

    def key(it: dict[str, Any]) -> str | None:
        row = it.get("row")
        if str(row or "").startswith("verbete:"):
            row = rows.get((it.get("indexId"), str(row).split(":", 1)[1]), row)
        return passage_key(it.get("indexId"), row)

    return key


def golden_check(data: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """O que uma pesquisa gravada perdeu do golden set: trechos anotados fora da canônica e trechos não citados."""
    result = data.get("result") or {}
    canons = [c["canon"] for c in result.get("parts") or [result] if c.get("canon")]
    if relation := (result.get("relation") or {}).get("canon"):
        canons.append(relation)
    key = passage_keyer(canons)
    canon = {key(it) for c in canons for it in c.get("items") or []}
    cited = {key(c) for c in result.get("citations") or []}
    lost_canon = [k for k in entry.get("naCanonica") or [] if k not in canon]
    lost_cited = [k for k in entry.get("citados") or [] if k not in cited]
    return {"term": data.get("term"), "faltamNaCanonica": lost_canon, "faltamCitados": lost_cited,
            "perdas": len(lost_canon) + len(lost_cited)}


def cmd_golden(files: list[Path], golden: dict[str, Any], tolerance: int | None = None) -> int:
    """Confere pesquisas gravadas contra o golden set. Devolve 1 se algum termo anotado perde mais que a tolerância."""
    tolerance = golden.get("tolerancia", 0) if tolerance is None else tolerance
    terms = {t: e for t, e in (golden.get("termos") or {}).items() if e.get("anotado")}
    if not terms:
        print("Golden set sem termo anotado: nada a conferir (benchmarks/golden.json, «anotado»: true).")
        return 0
    failed, seen = False, set()
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        entry = terms.get(data.get("term"))
        if entry is None:
            continue
        seen.add(data.get("term"))
        row = golden_check(data, entry)
        bad = row["perdas"] > tolerance
        failed |= bad
        print(f"{'FALHA' if bad else 'ok   '} {row['term']}: {row['perdas']} perda(s)"
              + (f" · fora da canônica {row['faltamNaCanonica']}" if row["faltamNaCanonica"] else "")
              + (f" · não citados {row['faltamCitados']}" if row["faltamCitados"] else ""))
    for term in sorted(terms.keys() - seen):
        print(f"aviso {term}: anotado, mas sem pesquisa gravada entre os arquivos")
    return 1 if failed else 0


def cmd_calibrate(file: Path, minimum: float, validation: Path | None = None) -> None:
    """Avalia rótulos humanos e distribuições já gravadas. Não exige servidor."""
    sys.path.insert(0, str(ROOT / "backend"))
    from app.evidence import classify_support

    labels = {"integral", "parcial", "contradicao", "sem_evidencia"}

    def load(path: Path) -> list[dict]:
        samples = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(samples, list) or not samples or any(
            not isinstance(r, dict) or r.get("expected") not in labels or not isinstance(r.get("probabilities"), dict)
            for r in samples
        ):
            raise SystemExit(f"{path}: informe exemplos com expected e probabilities.")
        return samples

    def report(title: str, samples: list[dict], thresholds: list[float]) -> None:
        positives = sum(r["expected"] == "integral" for r in samples)
        print(f"{title} ({len(samples)} exemplos)")
        print("mínimo\tprecisão\trecall\taceites indevidos\tabstenções")
        for threshold in thresholds:
            out = [classify_support(r["probabilities"], threshold) for r in samples]
            tp = sum(p == "integral" and r["expected"] == "integral" for p, r in zip(out, samples))
            fp = out.count("integral") - tp
            precision = f"{tp / (tp + fp):.3f}" if tp + fp else "—"
            recall = f"{tp / positives:.3f}" if positives else "—"
            abstain = sum(x in ("incerto", "indisponivel") for x in out)
            print(f"{threshold:.2f}\t{precision}\t{recall}\t{fp}\t{abstain}")

    samples = load(file)
    holdout = None
    if validation:
        if file.resolve() == validation.resolve():
            raise SystemExit("Separe as amostras de calibração das de validação.")
        holdout = load(validation)
        sample_ids = [{row.get("id") for row in data if isinstance(row.get("id"), str) and row["id"].strip()}
                      for data in (samples, holdout)]
        if any(len(keys) != len(data) for keys, data in zip(sample_ids, (samples, holdout))):
            raise SystemExit("Para validar, informe um id único por exemplo nos dois arquivos.")
        if sample_ids[0] & sample_ids[1]:
            raise SystemExit("Há exemplos compartilhados entre calibração e validação.")
    report("Calibração", samples, sorted({minimum, .55, .65, .70, .75, .85, .95}))
    if holdout is not None:
        report("Validação independente", holdout, list(dict.fromkeys([.70, minimum])))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("label")
    r.add_argument("--keep", action="store_true", help="mantém as pesquisas no histórico do app")
    r.add_argument("--only", nargs="*", help="só estes termos")
    r.add_argument("--porteira", choices=("todos", "triagem"), default="",
                   help="passa pela porteira antes (ADR 0003): todos os sinônimos, ou sem as formas «fora» da triagem")
    r.add_argument("--set", nargs="*", dest="overrides", metavar="CHAVE=VALOR", help="ajustes desta rodada")
    r.add_argument("--references", type=Path, help="JSON de trechos de referência por termo")
    replay = sub.add_parser("replay")
    replay.add_argument("label")
    replay.add_argument("files", nargs="+", type=Path)
    replay.add_argument("--references", type=Path)
    gold = sub.add_parser("golden", help="confere pesquisas gravadas contra o golden set anotado pelo dono")
    gold.add_argument("files", nargs="+", type=Path)
    gold.add_argument("--golden", type=Path, default=GOLDEN)
    gold.add_argument("--tolerancia", type=int, help="perdas aceitas por termo (padrão: a do arquivo)")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    calibration = sub.add_parser("calibrate", help="mede precisão e recall de apoio integral em amostras anotadas")
    calibration.add_argument("file", type=Path)
    calibration.add_argument("--minimum", type=float, default=.70)
    calibration.add_argument("--validation", type=Path, help="amostra humana reservada, com ids distintos da calibração")
    args = p.parse_args()
    reference_file = getattr(args, "references", None)
    references = json.loads(reference_file.read_text(encoding="utf-8")) if reference_file else {}
    if args.cmd == "run":
        cmd_run(args.label, args.keep, args.only, parse_overrides(args.overrides), args.porteira, references)
    elif args.cmd == "replay":
        cmd_replay(args.label, args.files, references)
    elif args.cmd == "golden":
        sys.exit(cmd_golden(args.files, json.loads(args.golden.read_text(encoding="utf-8")), args.tolerancia))
    elif args.cmd == "calibrate":
        cmd_calibrate(args.file, args.minimum, args.validation)
    else:
        cmd_compare(args.a, args.b)


if __name__ == "__main__":
    main()
