"""LOG persistente de comparações A/B (BOT Grounded × BOT Padrão) e rotina de testes programados.

Grava cada comparação em JSONL (`data/bot_benchmark_log.jsonl`) para formar uma base auditável de melhoria
contínua do BOT Grounded (qualidade, profundidade, relevância, estilística e zero alucinação).
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from .. import config, mainserver as ms
from ..config import effort_for, role_model, usage_cost
from .compare import VectorStoreMode, run_compare, run_judge
from .context import in_scope, resolve_bot_sources
from .engine import write_grounded
from .grade import grid_summary, run_grid
from .mini_funnel import BOT_DEFAULT_SOURCES, run_mini_funnel
from .prompts import BotStyle

log = logging.getLogger("deepresearch.bot.benchmark")

_log_lock = threading.Lock()

# Suíte curada de consultas diversas da Conscienciologia (técnicas, conceitos, contrapontos, critérios, casos)
BENCHMARK_SUITE: list[dict[str, Any]] = [
    {"category": "tecnica", "question": "Explique a técnica das 3 cadeiras na Conscienciologia."},
    {"category": "conceito", "question": "O que é inacabamento a maior na Conscienciologia?"},
    {"category": "contraponto", "question": "Qual a diferença entre acoplamento energético áurico e assédio interconsciencial?"},
    {"category": "criterios", "question": "Que critérios e técnicas o corpus aponta para qualificar a tenepes?"},
    {"category": "relacao", "question": "Como a recin se relaciona com a recéxis e qual a ordem prática entre elas?"},
    {"category": "conceito", "question": "O que é dupla evolutiva e quais são seus principais desafios práticos?"},
    {"category": "conceito", "question": "Explique o conceito de serenão e como ocorre sua atuação assistencial."},
    {"category": "tecnica", "question": "O que caracteriza o estado vibracional (EV) profilático e como instalá-lo?"},
    {"category": "criterios", "question": "Qual o papel do epicentrismo consciencial na interassistência?"},
    {"category": "contraponto", "question": "Como diferenciar autassédio de heterassédio na prática da autopesquisa?"},
    {"category": "criterios", "question": "O que é proéxis e quais indicadores apontam para a compléxis?"},
    {"category": "tecnica", "question": "Explique a técnica da inversão existencial (invéxis) e suas premissas."},
    {"category": "conceito", "question": "O que é pen (pensene) e como qualificar o holopensene pessoal?"},
    {"category": "contraponto", "question": "Qual a diferença entre assistência cosmoética e assistencialismo?"},
    {"category": "criterios", "question": "Como identificar e superar o autoimperdoamento segundo o corpus?"},
]


def log_path() -> Path:
    return Path(config.BOT_BENCHMARK_LOG)


def append_log(entry: dict[str, Any], *, path: Path | None = None) -> dict[str, Any]:
    """Grava uma entrada de comparação A/B no JSONL de forma thread-safe."""
    target = path or log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "id": entry.get("id") or f"cmp-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:6]}",
        "at": entry.get("at") or datetime.now().isoformat(timespec="seconds"),
        **{k: v for k, v in entry.items() if k not in ("id", "at")},
    }
    line = json.dumps(record, ensure_ascii=False)
    with _log_lock:
        with target.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    return record


def read_logs(*, limit: int = 50, path: Path | None = None) -> list[dict[str, Any]]:
    """Retorna as últimas `limit` entradas do log (mais recentes primeiro)."""
    target = path or log_path()
    if not target.is_file():
        return []
    out: list[dict[str, Any]] = []
    with _log_lock:
        for raw in target.read_text(encoding="utf-8").splitlines():
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    out.append(obj)
            except json.JSONDecodeError:
                continue
    out.reverse()
    return out[:limit] if limit > 0 else out


def log_stats(*, path: Path | None = None) -> dict[str, Any]:
    target = path or log_path()
    entries = read_logs(limit=0, path=target)
    return {
        "count": len(entries),
        "manualCount": sum(1 for e in entries if e.get("origin") != "batch"),
        "batchCount": sum(1 for e in entries if e.get("origin") == "batch"),
        "withJudge": sum(1 for e in entries if isinstance(e.get("judge"), dict) and e["judge"].get("content")),
        "gridCount": sum(1 for e in entries if isinstance(e.get("grid"), dict)),
        "grid": grid_summary(entries),
        "path": str(target),
        "lastAt": entries[0].get("at") if entries else None,
    }


def clear_logs(*, path: Path | None = None) -> int:
    target = path or log_path()
    with _log_lock:
        if not target.is_file():
            return 0
        count = sum(1 for line in target.read_text(encoding="utf-8").splitlines() if line.strip())
        target.unlink(missing_ok=True)
        return count


class BenchmarkRunner:
    """Executa uma bateria programada de N consultas A/B em segundo plano, gravando cada turno no LOG."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._state: dict[str, Any] = {
            "running": False,
            "grid": False,
            "done": 0,
            "total": 0,
            "currentQuestion": "",
            "currentStyle": "",
            "currentVectorStore": "",
            "totalCostUsd": 0.0,
            "errors": 0,
            "lastError": "",
            "startedAt": None,
            "finishedAt": None,
        }

    def status(self, *, path: Path | None = None) -> dict[str, Any]:
        with self._lock:
            job = dict(self._state)
        return {
            "job": job,
            "log": log_stats(path=path),
            "suiteSize": len(BENCHMARK_SUITE),
        }

    def cancel(self) -> dict[str, Any]:
        self._cancel.set()
        with self._lock:
            return dict(self._state)

    def start(
        self,
        *,
        count: int = 5,
        sources: list[str] | None = None,
        styles: list[BotStyle] | None = None,
        vector_stores: list[VectorStoreMode] | None = None,
        bot_model: str | None = None,
        bot_effort: str | None = None,
        compare_model: str | None = None,
        compare_effort: str | None = None,
        run_judge_flag: bool = True,
        grid: bool = False,
        path: Path | None = None,
    ) -> dict[str, Any]:
        n = max(1, min(len(BENCHMARK_SUITE), int(count)))
        use_styles: list[BotStyle] = [s for s in (styles or ["analitico", "enciclopedico", "autopesquisa"]) if s in ("analitico", "enciclopedico", "autopesquisa")] or ["analitico"]
        use_vs: list[VectorStoreMode] = [v for v in (vector_stores or ["default"]) if v in ("default", "none")] or ["default"]
        works = list(sources) if sources else list(BOT_DEFAULT_SOURCES)

        def_model, def_effort = role_model({}, "raciocinio")
        b_model = bot_model or def_model
        b_effort = effort_for(b_model, bot_effort or def_effort)
        c_model = compare_model or b_model
        c_effort = effort_for(c_model, compare_effort or b_effort)

        plan = [
            {
                **BENCHMARK_SUITE[i],
                "style": use_styles[i % len(use_styles)],
                "vectorStore": use_vs[i % len(use_vs)],
            }
            for i in range(n)
        ]

        with self._lock:
            if self._state["running"]:
                return self.status(path=path)
            self._cancel.clear()
            self._state = {
                "running": True,
                "done": 0,
                "total": len(plan),
                "currentQuestion": plan[0]["question"],
                "currentStyle": plan[0]["style"],
                "currentVectorStore": "grade 2×2" if grid else plan[0]["vectorStore"],
                "grid": grid,
                "totalCostUsd": 0.0,
                "errors": 0,
                "lastError": "",
                "startedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "finishedAt": None,
            }

        def worker() -> None:
            allowed = resolve_bot_sources(works, list(BOT_DEFAULT_SOURCES))
            try:
                for idx, item in enumerate(plan):
                    if self._cancel.is_set():
                        with self._lock:
                            self._state["lastError"] = "Bateria cancelada pelo usuário (logs já gerados foram preservados)."
                        break
                    q = str(item["question"])
                    st_style: BotStyle = item["style"]
                    vs_mode: VectorStoreMode = item["vectorStore"]
                    with self._lock:
                        self._state["currentQuestion"] = q
                        self._state["currentStyle"] = st_style
                        self._state["currentVectorStore"] = vs_mode

                    if grid:
                        try:
                            res = run_grid(q, style=st_style, model=b_model, effort=b_effort, sources=works,
                                           run_judge=run_judge_flag)
                            append_log({"origin": "batch", "kind": "grade2x2", "category": item.get("category") or "",
                                        "question": q, "style": st_style, "sources": works, "grid": res}, path=path)
                            with self._lock:
                                self._state["totalCostUsd"] = round(float(self._state["totalCostUsd"]) + res["costUsd"], 6)
                        except ms.SERVICE_ERRORS as exc:
                            log.warning("Grade 2×2 falhou no caso %d (%r)", idx + 1, q, exc_info=True)
                            with self._lock:
                                self._state["errors"] = int(self._state["errors"]) + 1
                                self._state["lastError"] = str(exc)[:240]
                        with self._lock:
                            self._state["done"] = idx + 1
                        continue

                    try:
                        # Executa o BOT Grounded direto em memória, sem gravar sessão efêmera no disco.
                        t_bot = time.perf_counter()
                        attempts: list[dict[str, Any]] = []
                        trace: list[dict[str, Any]] = ms.LocalTrace("bot_benchmark")
                        with ms.capture_attempts(attempts):
                            mf = run_mini_funnel(q, works, has_history=False)
                            excerpts = [
                                {**it, "id": f"T{i}"}
                                for i, it in enumerate((x for x in mf["excerpts"] if in_scope(x, allowed)), 1)
                            ]
                            written = write_grounded(
                                q, excerpts, by_id={e["id"]: e for e in excerpts}, style=st_style, route=mf["route"],
                                model=b_model, effort=b_effort, glossary_notes=list(mf.get("glossary") or []),
                                low_coverage=bool(mf.get("lowCoverage")), trace=trace,
                            )
                        bot_ms = round((time.perf_counter() - t_bot) * 1000)
                        paid = [row for row in attempts if row["status"] == "paid" and row.get("model")]
                        bot_cost = round(sum(usage_cost(row["model"], row, one_call=True) for row in paid), 6)
                        std_res = run_compare(
                            q,
                            history=[],
                            model=c_model,
                            effort=c_effort,
                            vector_store_mode=vs_mode,
                        )
                        judge_res = None
                        if run_judge_flag and not self._cancel.is_set():
                            judge_res = run_judge(
                                q,
                                bot_answer=str(written.get("content") or ""),
                                standard_answer=str(std_res.get("content") or ""),
                                model=b_model,
                                effort=b_effort,
                            )

                        step_cost = bot_cost + float(std_res.get("costUsd") or 0) + float((judge_res or {}).get("costUsd") or 0)
                        append_log({
                            "origin": "batch",
                            "category": item.get("category") or "",
                            "question": q,
                            "style": st_style,
                            "sources": works,
                            "bot": {
                                "answer": written.get("content") or "",
                                "route": mf.get("route"),
                                "concepts": mf.get("concepts") or [],
                                "retrievedCount": len(excerpts),
                                "candidatesBeforeFilter": int(mf.get("candidatesBeforeFilter") or 0),
                                "continuityExpanded": int(mf.get("continuityExpanded") or 0),
                                "citationsCount": len(written.get("citations") or []),
                                "removedCitations": int(written.get("removedCitations") or 0),
                                "evidenceState": written.get("evidenceState"),
                                "lowCoverage": bool(mf.get("lowCoverage")),
                                "model": b_model,
                                "effort": b_effort,
                                "ms": bot_ms,
                                "costUsd": bot_cost,
                            },
                            "standard": {
                                "answer": std_res.get("content") or "",
                                "model": std_res.get("model"),
                                "effort": std_res.get("effort"),
                                "vectorStore": std_res.get("vectorStore"),
                                "fileSearches": std_res.get("fileSearches") or 0,
                                "ms": std_res.get("ms") or 0,
                                "costUsd": std_res.get("costUsd") or 0.0,
                            },
                            "judge": judge_res,
                        }, path=path)
                        with self._lock:
                            self._state["done"] = idx + 1
                            self._state["totalCostUsd"] = round(float(self._state["totalCostUsd"]) + step_cost, 6)
                    except (*ms.SERVICE_ERRORS, ValueError) as exc:
                        log.warning("Benchmark A/B falhou no caso %d (%r)", idx + 1, q, exc_info=True)
                        with self._lock:
                            self._state["done"] = idx + 1
                            self._state["errors"] = int(self._state["errors"]) + 1
                            self._state["lastError"] = str(exc)[:240]
            finally:
                with self._lock:
                    self._state["running"] = False
                    self._state["currentQuestion"] = ""
                    self._state["finishedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        threading.Thread(target=worker, daemon=True, name="bot-benchmark").start()
        return self.status(path=path)


runner = BenchmarkRunner()
