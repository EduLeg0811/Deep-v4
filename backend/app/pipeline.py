"""Ciclo de vida de uma pesquisa: criação, fila, execução (research.ResearchRun), relatório Word,
persistência e histórico. As etapas em si ficam em research.py (e nos run_*.py,
por assunto) e os auxiliares em steps.py."""
from __future__ import annotations

import copy
import json
import math
import logging
import re
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from . import cards as cards_mod, durations, schema
from . import mainserver as ms  # noqa: F401  (testes e módulos antigos acessam pipeline.ms)
from .citations import CitationBank, ids_in
from .config import DEFAULTS, MAX_CONCURRENT_JOBS, REPORTS_DIR, research_settings
from .research import EARLY_GRAPHS, ResearchRun
from .run_common import REPORT_TYPICAL_MS
from .steps import (  # noqa: F401  (reexportados: main.py, graph.py e os testes usam pipeline.<nome>)
    META_FIELDS, PROMPTS_VERSION, Cancelled, _comparison_tables, add_graph_usage, _find_definologia, _lexical_item,
    _llm_summary, _module_payload, _multi_query, _pretty_label, _safe_filename, _semantic_items,
    lexical_query)
from .research_store import JOB_ID_PATTERN, ResearchStore, lock as research_lock
from .storage import write_json_atomic
from .textutil import to_engine_syntax

log = logging.getLogger("deepresearch.pipeline")


# Fila: no máximo MAX_CONCURRENT_JOBS pesquisas rodam ao mesmo tempo; as demais aguardam a vez.
_job_slots = threading.BoundedSemaphore(MAX_CONCURRENT_JOBS)

AFTER_DONE: list[Callable[[str], None]] = []  # chamados com o id da pesquisa concluída e salva

STEPS = [
    ("contexto", "Preparando a pesquisa"),
    ("definologia", "Definologia na Enciclopédia"),
    ("lexica", "Busca léxica no corpus"),
    ("canonica", "Base canônica"),
    ("taxonomia", "Taxonomia da Base Canônica"),
    ("modulos", "Seções"),
    ("blocos", "Blocos"),  # 1.6.016: antes «Compreensão»; 1.6.000: a ficha, os lotes, a conferência e a síntese (blocos_run.py)
    ("semantica", "Busca semântica"),
    ("tesauro", "Thesaurus: formas e relações"),
    ("neologia", "Neologia: o termo no corpus"),
    ("vitrines", "Verbetes e pensatas sugeridos"),
    ("relatorio", "Relatório Word"),
    ("grafo", "Grafo relacional"),
]


def unused_steps(st: dict[str, Any]) -> dict[str, str]:
    """Etapas que os Ajustes desligam (id → motivo): ficam fora já ao criar a pesquisa. As mesmas regras de research.py."""
    out: dict[str, str] = {}
    kind = st.get("searchType") or "lexical"
    if kind == "lexical":
        out["semantica"] = "tipo de pesquisa léxica"
    if st.get("researchMode") == "corpus":
        out.update(dict.fromkeys(("definologia", "canonica", "taxonomia", "modulos", "blocos", "tesauro", "neologia", "grafo"), "modo Busca Corpus"))
        if kind == "semantic":
            out["lexica"] = "tipo de pesquisa semântica"
    # na semântica a léxica ainda corre, sem lista: a base canônica lê os parágrafos com o termo (research.read_lex)
    if not st.get("graphPrefetch", DEFAULTS["graphPrefetch"]):
        out["grafo"] = "desativado nos Ajustes (Avançado › Grafo)"
    elif "__none__" in (st.get("sources") or []):
        out["grafo"] = "nenhuma obra selecionada"
    if st.get("multiMode") == "relation":
        out["blocos"] = "só a relação entre os conceitos"
    if int(st.get("showcaseTotal", DEFAULTS["showcaseTotal"]) or 0) <= 0:
        out["vitrines"] = "desativado nos Ajustes"
    # Ajuste «Aba em foco»: as etapas das outras abas nem começam
    focus = "aba desligada nos Ajustes (Abas)"
    if not cards_mod.tab_on("grafo", st):
        out["grafo"] = focus
    if not (cards_mod.tab_on("verbetes", st) or cards_mod.tab_on("pensatas", st)):
        out["vitrines"] = focus
    if not cards_mod.tab_on("neo", st):
        out["neologia"] = focus
    if not cards_mod.tab_on("taxonomia", st):
        out["taxonomia"] = focus
    return out







class Job:
    def __init__(self, term: str, settings: dict[str, Any]):
        self.id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.term = term.strip()
        self.settings = research_settings(settings)
        self.query = to_engine_syntax((self.settings.get("lexicalQuery") or self.term).strip())
        self.status = "running"
        self.error: str | None = None
        self.created_at = datetime.now().isoformat(timespec="seconds")
        self.started_clock = time.perf_counter()
        self.finished_at: str | None = None
        self.steps = [
            {"id": sid, "label": label, "status": "pending", "detail": "", "ms": None} for sid, label in STEPS
        ]
        # o que os Ajustes já desligam aparece pulado desde o início, com o motivo (o Painel mostra apagado)
        for sid, why in unused_steps(self.settings).items():
            for s in self.steps:
                if s["id"] == sid:
                    s["status"], s["detail"] = "skipped", f"Não será processada: {why}"
        self.result: dict[str, Any] = {"modules": {}, "schema": schema.VERSAO}
        self.version = 0
        self.result_version = 0
        self.checkpoints_enabled = False
        self.cancelled = False
        self.queued = False  # aguardando vaga (ver _wait_turn)
        self.cond = threading.Condition()
        self.managed = False
        self.pool: ThreadPoolExecutor | None = None
        self.bank: CitationBank | None = None  # trechos citados: entram no snapshot enquanto as seções chegam
        # os pedidos enviados à LLM (verso de cada card): fora do snapshot, que é relido a cada passo; ao fim, em
        # prompts.json ao lado do result.json
        self.prompts: list[dict[str, Any]] = []
        self._json_memo: dict[bool, tuple[tuple[Any, ...], str]] = {}
        self._json_lock = threading.Lock()
        self._delta_log: list[tuple[int, frozenset[str] | None]] = []

    # -- progresso -------------------------------------------------------
    def _touch(self) -> None:
        with self.cond:
            self.version += 1
            self.cond.notify_all()

    def touch_result(self, *changed_keys: str) -> None:
        """Sinaliza alteração material em `result` ou `bank` (envia `event: delta` quando `changed_keys` é informado)."""
        with self.cond:
            self.result_version += 1
            self.version += 1
            entry_keys = frozenset(k for k in changed_keys if k) if changed_keys else None
            self._delta_log.append((self.result_version, entry_keys))
            if len(self._delta_log) > 64:
                self._delta_log = self._delta_log[-64:]
            self.cond.notify_all()

    def publish_definition(self, term: str, text: str, origin: str, *, provisional: bool = False) -> None:
        with self.cond:
            self.result.setdefault("firstUsefulMs", round(1000 * (time.perf_counter() - self.started_clock)))
            entry: dict[str, Any] = {"text": text, "origin": origin}
            if provisional:
                entry["provisional"] = True
            self.result["definitionsPreview"] = {**self.result.get("definitionsPreview", {}), term: entry}
            self.touch_result("definitionsPreview", "firstUsefulMs")

    def checkpoint(self) -> None:
        """Persiste um checkpoint incremental em disco durante a execução (sem bloquear em falha)."""
        if self.checkpoints_enabled:
            _persist_result(self)

    def step(self, sid: str, status: str, detail: str = "") -> None:
        with self.cond:
            for s in self.steps:
                if s["id"] != sid:
                    continue
                if status == "skipped" and s["status"] == "skipped":
                    break  # já pulada desde o início: fica o motivo dado lá
                if status == "running":
                    s["_t0"] = time.perf_counter()
                    s["startedAt"] = round(time.time() * 1000)  # o Painel estima o andamento das etapas sem medida
                    s.pop("_t1", None)
                    s.pop("progress", None)
                else:
                    s.pop("progress", None)
                    s.pop("startedAt", None)
                s.pop("estimate", None)
                if status != "running" and "_t0" in s:
                    # recolhida depois de pronta: vale o fim do trabalho (ended), não a hora em que foi recolhida
                    s["ms"] = round((s.get("_t1", time.perf_counter()) - s["_t0"]) * 1000)
                s["status"] = status
                if detail or status == "running":
                    s["detail"] = detail
                break
            if status in ("done", "error"):
                self.result_version += 1
                self._delta_log.append((self.result_version, None))
                if len(self._delta_log) > 64:
                    self._delta_log = self._delta_log[-64:]
            self._touch()
        if status == "done" and sid in ("canonica", "modulos", "blocos") and self.status == "running":
            self.checkpoint()

    @staticmethod
    def _shown(s: dict[str, Any]) -> float:
        """Onde o pill da etapa está agora no Painel: o andamento, ou a estimativa pelo tempo (a mesma curva do
        Progress.tsx), se adiante. Quem refaz o andamento parte daqui: o pill nunca recua."""
        base = float(s.get("progress", 0.0))
        e = s.get("estimate")
        if not e:
            return base
        t = max(0.0, time.time() * 1000 - e["at"]) / e["typicalMs"]
        f = 0.9 * t if t < 1 else 0.9 + 0.1 * (1 - math.exp(-(t - 1)))
        return max(base, e["from"] + (e["to"] - e["from"]) * f)

    def progress(self, sid: str, frac: float) -> None:
        """Andamento real da etapa em curso (0–1), onde dá para medir: o Painel enche o pill como uma barra.
        Substitui a estimativa pelo tempo que estiver valendo (`estimate`), sem recuar de onde ela já levou o pill."""
        with self.cond:
            for s in self.steps:
                if s["id"] == sid and s["status"] == "running":
                    s["progress"] = round(max(self._shown(s), min(1.0, frac)), 3)
                    s.pop("estimate", None)
            self._touch()

    def estimate(self, sid: str, frm: float, typical_ms: float, to: float = 0.95) -> None:
        """Trecho da etapa sem medida por dentro: o Painel enche o pill pelo tempo, de `frm` rumo a `to`, com a
        duração típica dada (até lá, o pill não para; passando dela, aproxima-se de `to` sem chegar). Parte de onde
        o pill já está, se adiante de `frm`."""
        with self.cond:
            for s in self.steps:
                if s["id"] == sid and s["status"] == "running":
                    s["progress"] = round(max(self._shown(s), frm), 3)
                    s["estimate"] = {"from": s["progress"], "to": max(to, s["progress"]), "at": round(time.time() * 1000),
                                     "typicalMs": max(1, round(typical_ms))}
            self._touch()

    def ended(self, sid: str) -> None:
        """Marca o fim do trabalho da etapa (o `done` pode vir depois, quando o resultado é recolhido)."""
        now = time.perf_counter()
        with self.cond:
            for s in self.steps:
                if s["id"] == sid and "_t0" in s:
                    s["_t1"] = max(s.get("_t1", now), now)

    def detail(self, sid: str, detail: str) -> None:
        with self.cond:
            for s in self.steps:
                if s["id"] == sid:
                    s["detail"] = detail
            self._touch()

    def check(self) -> None:
        if self.cancelled:
            raise Cancelled()

    def _snapshot_header(self) -> dict[str, Any]:
        """Lido com self.cond adquirido."""
        return {
            "id": self.id,
            "term": self.term,
            "query": self.query,
            "status": self.status,
            "queued": self.queued,
            "error": self.error,
            "createdAt": self.created_at,
            "finishedAt": self.finished_at,
            "settings": self.settings,
            "version": self.version,
            "steps": [{k: dict(v) if isinstance(v, dict) else v
                       for k, v in s.items() if not k.startswith("_")} for s in self.steps],
        }

    def _add_snapshot_result(self, snap: dict[str, Any], reconcile: bool) -> None:
        snap["result"] = self._copy_result()
        if reconcile:
            _reconcile_usage(self.id, snap)
        if self.bank is not None:
            # 1.6.013: também os [T#] que os blocos e as sínteses citam (conferidos fora do banco)
            snap["result"]["citations"] = self.bank.export(self.bank.cited | ids_in(snap["result"]))

    def snapshot(self, full: bool = True, *, reconcile: bool = True) -> dict[str, Any]:
        with self.cond:
            snap = self._snapshot_header()
        if full:
            self._add_snapshot_result(snap, reconcile)
        return snap

    def event_state(self) -> tuple[int, int, str]:
        with self.cond:
            return self.version, self.result_version, self.status

    def delta_keys_since(self, since_rv: int) -> set[str] | None:
        """Retorna as chaves de `result` alteradas desde `since_rv`, ou `None` se for necessário snapshot completo."""
        with self.cond:
            if since_rv < 0 or self.status != "running" or not self._delta_log:
                return None
            if since_rv < self._delta_log[0][0] - 1:
                return None
            changed: set[str] = set()
            for rv, keys in self._delta_log:
                if rv <= since_rv:
                    continue
                if keys is None:
                    return None
                changed.update(keys)
            return changed or None

    def delta_json(self, keys: set[str]) -> str:
        """Serializa apenas o cabeçalho + `resultDelta` das chaves alteradas (com citações atualizadas)."""
        with self.cond:
            snap = self._snapshot_header()
        delta: dict[str, Any] = {}
        for k in keys:
            for _ in range(3):
                try:
                    if k in self.result:
                        delta[k] = copy.deepcopy(self.result[k])
                    break
                except RuntimeError:
                    time.sleep(0.005)
        if self.bank is not None:
            delta["citations"] = self.bank.export(self.bank.cited | ids_in(delta))
        snap["resultDelta"] = delta
        return json.dumps(snap, ensure_ascii=False)

    def snapshot_json(self, full: bool = True) -> str:
        """O snapshot serializado para o SSE, reaproveitado enquanto a versão não muda (1.5.034: cada cliente — várias
        abas, a reconexão — copiava e serializava o resultado inteiro, de centenas de KB, a cada mudança)."""
        # o status entra na chave: o fim da pesquisa muda o status antes de subir a versão (_run)
        with self.cond:
            sig = (self.version, self.result_version, self.status, self.queued)
            with self._json_lock:
                hit = self._json_memo.get(full)
                if hit and hit[0] == sig:
                    return hit[1]
            snap = self._snapshot_header()
        if full:
            self._add_snapshot_result(snap, reconcile=True)
        text = json.dumps(snap, ensure_ascii=False)
        with self._json_lock:
            self._json_memo[full] = (sig, text)
        return text

    def _copy_result(self) -> dict[str, Any]:
        """Cópia do resultado: o SSE e a gravação serializam em outra thread enquanto o pipeline ainda
        insere seções, e um dict que muda no meio da serialização derruba o stream."""
        for _ in range(5):
            try:
                return copy.deepcopy(self.result)
            except RuntimeError:  # "dictionary changed size during iteration": tenta de novo
                time.sleep(0.01)
        return copy.deepcopy(self.result)

    def wait_change(self, since: int, timeout: float = 15.0) -> int:
        with self.cond:
            if self.version == since:
                self.cond.wait(timeout)
            return self.version


JOBS: dict[str, Job] = {}

def research_store() -> ResearchStore:
    return ResearchStore(REPORTS_DIR)


def _valid_id(job_id: str | None) -> bool:
    return bool(job_id) and re.fullmatch(JOB_ID_PATTERN, job_id) is not None


UNSAVED_KEEP_S = 3600  # a pesquisa terminada que não pôde ser gravada fica na memória este tempo (para ser vista)


def _prune_unsaved(now: datetime | None = None) -> None:
    """1.5.034: tira da memória a pesquisa terminada há mais de UNSAVED_KEEP_S que não pôde ser gravada (a gravada já
    sai ao terminar); antes, cada falha de gravação ficava em JOBS até o backend reiniciar."""
    now = now or datetime.now()
    for jid, job in list(JOBS.items()):
        if job.status != "running" and job.finished_at:
            try:
                age = (now - datetime.fromisoformat(job.finished_at)).total_seconds()
            except ValueError:
                continue
            if age > UNSAVED_KEEP_S:
                JOBS.pop(jid, None)


def start_job(term: str, settings: dict[str, Any]) -> Job:
    _prune_unsaved()
    job = Job(term, settings)
    job.managed = True
    JOBS[job.id] = job
    threading.Thread(target=_run, args=(job,), daemon=True, name=f"job-{job.id}").start()
    return job


# ---------------------------------------------------------------------------
# Execução
# ---------------------------------------------------------------------------
def _wait_turn(job: Job) -> None:
    """Fila: espera uma vaga entre as pesquisas em andamento (cancelar enquanto espera funciona)."""
    if _job_slots.acquire(blocking=False):
        return
    job.queued = True
    job.detail("contexto", "Na fila: aguardando outra pesquisa terminar…")
    while not _job_slots.acquire(timeout=0.5):
        job.check()
    job.queued = False
    job.detail("contexto", "")


def _run(job: Job) -> None:
    holding = False
    is_corpus = job.settings.get("researchMode") == "corpus"
    try:
        if not is_corpus:
            _wait_turn(job)
            holding = True
        job.checkpoints_enabled = True
        if not _persist_result(job):
            raise OSError("Não foi possível salvar o estado inicial da pesquisa.")
        with ms.attempt_scope(lambda row: record_attempt(job.id, row)):
            _pipeline(job)
        job.status = "done"
    except Cancelled:
        job.status = "cancelled"
        for s in job.steps:
            if s["status"] in ("running", "pending"):
                s["status"] = "skipped"
    except Exception as exc:  # noqa: BLE001
        log.error("Job %s falhou: %s", job.id, traceback.format_exc())
        job.status = "error"
        job.error = str(exc)
        for s in job.steps:
            if s["status"] == "running":
                s["status"] = "error"
                s["detail"] = str(exc)[:300]
    finally:
        if holding:
            _job_slots.release()
        job.queued = False
        if job.status != "done":
            early = EARLY_GRAPHS.pop(job.id, None)
            if early:
                early.cancel()
        if job.pool:  # cancelada ou com erro: tarefas que ainda não começaram não rodam mais
            job.pool.shutdown(wait=False, cancel_futures=True)
        job.finished_at = datetime.now().isoformat(timespec="seconds")
        persisted = _persist(job)
        if persisted:
            # salva em disco: a memória fica só com as pesquisas em andamento (quem acompanha
            # pelo SSE já tem a referência ao job e recebe o estado final)
            JOBS.pop(job.id, None)
        job._touch()
        if persisted and job.status == "done":
            for hook in AFTER_DONE:  # ex.: grafo em segundo plano; falha aqui nunca afeta a pesquisa
                try:
                    hook(job.id)
                except Exception:  # noqa: BLE001
                    log.warning("Tarefa pós-pesquisa falhou (%s)", job.id, exc_info=True)


def docx_name(term: str) -> str:
    return f"Caderno de Estudos ({_safe_filename(term)}).docx"


def _pipeline(job: Job) -> None:
    ResearchRun(job).run()
    if job.settings.get("researchMode") == "corpus":
        job.step("relatorio", "done", "Sob demanda na aba Caderno (Word / MEGACONS)")
        return
    if not cards_mod.tab_on("caderno", job.settings):  # Ajuste «Abas»: o caderno sai sob demanda (caderno_put)
        job.step("relatorio", "done", "Sem o Word: a aba Caderno está desligada nos Ajustes (o caderno sai sob demanda, na aba)")
        return

    # 7. Relatório
    if not any(s["id"] == "relatorio" and s["status"] == "running" for s in job.steps):
        job.step("relatorio", "running", "Preparando o caderno…")
    rel_t0 = time.perf_counter()
    rel_typical = durations.typical("relatorio", REPORT_TYPICAL_MS)
    job.estimate("relatorio", 0.15, rel_typical)
    from .report_docx import build_report  # import tardio: python-docx é pesado

    job.progress("relatorio", 0.35)
    job.estimate("relatorio", 0.35, max(1000.0, rel_typical * 0.7))
    job.detail("relatorio", "Montando o caderno no template…")
    filename = docx_name(job.term)
    out_dir = REPORTS_DIR / job.id
    out_dir.mkdir(parents=True, exist_ok=True)
    build_report(job.snapshot(), out_dir / filename)
    durations.record("relatorio", 1000 * (time.perf_counter() - rel_t0))
    job.result["docx"] = filename
    job.step("relatorio", "done", filename)


# ---------------------------------------------------------------------------
# Persistência / histórico
# ---------------------------------------------------------------------------
_PROMPT_DEDUP_MIN = 256  # só deduplica textos repetidos acima deste tamanho


def _encode_prompts(rows: list[dict[str, Any]]) -> Any:
    """Compacta prompts repetidos (ex.: base canônica enviada igual a vários cards) numa tabela de referência."""
    if len(rows) <= 1:
        return rows
    from collections import Counter
    import hashlib

    counts: Counter[str] = Counter()
    for r in rows:
        for field in ("system", "user"):
            val = r.get(field)
            if isinstance(val, str) and len(val) >= _PROMPT_DEDUP_MIN:
                counts[val] += 1
    shared = {val for val, c in counts.items() if c >= 2}
    if not shared:
        return rows
    texts: dict[str, str] = {}
    ref_of: dict[str, str] = {}
    for val in shared:
        key = hashlib.sha256(val.encode("utf-8")).hexdigest()[:16]
        while key in texts and texts[key] != val:
            key += "_"
        texts[key] = val
        ref_of[val] = key
    compact: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        for field, ref_field in (("system", "systemRef"), ("user", "userRef")):
            val = item.get(field)
            if isinstance(val, str) and val in ref_of:
                item.pop(field, None)
                item[ref_field] = ref_of[val]
        compact.append(item)
    return {"version": 2, "texts": texts, "rows": compact}


def _decode_prompts(data: Any) -> list[dict[str, Any]]:
    """Lê a lista direta (sem nada a compactar) ou o formato v2 deduplicado (_encode_prompts)."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        texts = data.get("texts") if isinstance(data.get("texts"), dict) else {}
        out: list[dict[str, Any]] = []
        for r in data["rows"]:
            if not isinstance(r, dict):
                continue
            item = dict(r)
            for field, ref_field in (("system", "systemRef"), ("user", "userRef")):
                if ref_field in item:
                    ref = item.pop(ref_field)
                    item[field] = texts.get(ref, "")
            out.append(item)
        return out
    return []


def _persist_result(job: Job) -> bool:
    with research_lock(job.id):
        if job.managed and JOBS.get(job.id) is not job:
            return False
        try:
            research_store().save(job.id, job.snapshot(reconcile=False), create=True)
            return True
        except Exception:  # noqa: BLE001
            log.warning("Falha ao persistir %s", job.id, exc_info=True)
            return False


def _persist(job: Job) -> bool:
    with research_lock(job.id):
        if not _persist_result(job):
            return False
        if job.prompts:
            try:
                write_json_atomic(REPORTS_DIR / job.id / "prompts.json", _encode_prompts(list(job.prompts)))
            except Exception:  # noqa: BLE001 — só o verso dos cards fica sem o pedido inteiro
                log.warning("Falha ao gravar os pedidos de %s", job.id, exc_info=True)
        return True


def load_prompts(job_id: str, step: str, part: str = "") -> list[dict[str, Any]] | None:
    """Os pedidos enviados à LLM numa etapa (vírgulas: várias) e conceito de uma pesquisa; None se a pesquisa não
    existe."""
    if not _valid_id(job_id):
        return None
    job = JOBS.get(job_id)
    if job is not None:
        rows = list(job.prompts)
    else:
        if not (REPORTS_DIR / job_id / "result.json").is_file():
            return None
        path = REPORTS_DIR / job_id / "prompts.json"
        try:
            rows = _decode_prompts(json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else []
        except (OSError, ValueError):
            rows = []
    steps = {x for x in step.split(",") if x}
    return [r for r in rows if (r.get("card") or r.get("step")) in steps and (r.get("part") or "") == part]


def load_saved(job_id: str) -> dict[str, Any] | None:
    if not _valid_id(job_id):  # nunca monta caminho com id fora do formato (ex.: "..\")
        return None
    if (job := JOBS.get(job_id)) is not None:
        return job.snapshot()
    data = read_snapshot(job_id)
    if schema.atual(data):
        _reconcile_usage(job_id, data)
        return data
    return None


_late_decisions_lock = threading.Lock()


def record_late_decision(job_id: str, row: dict[str, Any]) -> None:
    folder = REPORTS_DIR / job_id
    with _late_decisions_lock:
        if job_id not in JOBS and not (folder / "result.json").is_file():
            return
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "decisions-late.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def record_attempt(job_id: str, row: dict[str, Any]) -> None:
    with research_lock(job_id):
        research_store().append_attempt(job_id, row, active=job_id in JOBS)


def _reconcile_usage(job_id: str, snapshot: dict[str, Any]) -> None:
    from .usage import merge_attempts

    _merge_late_decisions(job_id, snapshot)
    merge_attempts(snapshot["result"], research_store().attempts(job_id))


def _merge_late_decisions(job_id: str, snapshot: dict[str, Any]) -> None:
    try:
        with _late_decisions_lock:
            lines = (REPORTS_DIR / job_id / "decisions-late.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    from .usage import merge_late_decisions

    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    merge_late_decisions(snapshot["result"], rows)


def read_snapshot(job_id: str) -> dict[str, Any] | None:
    return research_store().read(job_id)


# Resumo de cada pesquisa salva, pela data/tamanho do result.json: o histórico só relê o que mudou
# (cada result.json tem centenas de KB; reler todos a cada abertura do app pesava com o acúmulo).
_HISTORY_CACHE: dict[Path, tuple[tuple[int, int], dict[str, Any]]] = {}
_history_lock = threading.Lock()


def _cached_summary(path: Path) -> dict[str, Any] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    sig = (st.st_mtime_ns, st.st_size)
    with _history_lock:
        hit = _HISTORY_CACHE.get(path)
    if hit and hit[0] == sig:
        return hit[1]
    try:
        summary = _summary(json.loads(path.read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001
        log.warning("Pesquisa gravada ilegível: %s", path, exc_info=True)
        return None
    with _history_lock:
        _HISTORY_CACHE[path] = (sig, summary)
    return summary


def list_history(limit: int = 100) -> list[dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    if REPORTS_DIR.is_dir():
        paths = list(REPORTS_DIR.glob("*/result.json"))
        with _history_lock:  # pesquisas apagadas saem do cache
            for gone in set(_HISTORY_CACHE) - set(paths):
                _HISTORY_CACHE.pop(gone, None)
        for path in paths:
            summary = _cached_summary(path)
            if summary:
                items[summary["id"]] = summary
    for job in list(JOBS.values()):
        if summary := _summary({"id": job.id, "term": job.term, "status": job.status,
                                "createdAt": job.created_at, "settings": job.settings, "result": job.result}):
            items[job.id] = summary
    return sorted(items.values(), key=lambda x: x["createdAt"], reverse=True)[:limit]


def _found(res: dict[str, Any]) -> int | None:
    """Achados da pesquisa (lista de pesquisas): os parágrafos da léxica; só com a semântica, os trechos que ela
    aprovou (a lista e a reserva)."""
    lex = res.get("lexical") or {}
    if lex.get("skipped") and res.get("semantic"):
        sem = res["semantic"]
        return len(sem.get("items") or []) + len(sem.get("more") or [])
    return lex.get("totalFound")


def _summary(data: dict[str, Any]) -> dict[str, Any] | None:
    """O resumo de uma pesquisa atual ou disponível para leitura como arquivo."""
    legacy = schema.legado(data)
    if not schema.atual(data) and not legacy:
        return None
    res = data.get("result") or {}
    mode = "corpus" if (data.get("settings") or {}).get("researchMode") == "corpus" else "deep"
    return {
        "id": data["id"],
        "term": data["term"],
        "status": data["status"],
        "researchMode": mode,
        "createdAt": data["createdAt"],
        "totalFound": _found(res),
        "docx": res.get("docx"),
        **({"archived": True} if legacy else {}),
        **({"interrupted": True} if data.get("interrupted") else {}),
    }


def delete_saved(job_id: str) -> bool:
    if not _valid_id(job_id):
        return False
    with research_lock(job_id):
        job = JOBS.get(job_id)
        if job is not None and job.status == "running":
            return False
        deleted = research_store().delete(job_id)
        JOBS.pop(job_id, None)
        return deleted


def delete_all_saved() -> dict[str, int]:
    """Apaga todas as pesquisas salvas, exceto as em andamento. Uma pasta presa (ex.: relatório
    aberto no Word) é pulada e contada em `failed`."""
    deleted = failed = 0
    running = {jid for jid, job in JOBS.items() if job.status == "running"}
    if REPORTS_DIR.is_dir():
        for path in REPORTS_DIR.iterdir():
            if not path.is_dir() or not _valid_id(path.name) or path.name in running:
                continue
            try:
                deleted += delete_saved(path.name)
            except OSError:
                log.warning("Não foi possível apagar %s", path.name, exc_info=True)
                failed += 1
    return {"deleted": deleted, "failed": failed, "running": len(running)}


def runtime_snapshot() -> dict[str, Any]:
    """Resumo leve dos jobs em execução/fila e cache de histórico em memória."""
    jobs = list(JOBS.values())
    with _history_lock:
        cached = len(_HISTORY_CACHE)
    return {
        "activeJobs": len(jobs),
        "runningJobs": sum(1 for j in jobs if j.status == "running" and not j.queued),
        "queuedJobs": sum(1 for j in jobs if j.queued),
        "maxConcurrentJobs": MAX_CONCURRENT_JOBS,
        "savedHistoryCached": cached,
    }


def recover_interrupted_jobs(reports_dir: Path | None = None) -> int:
    """Ao subir o servidor, marca checkpoints órfãos que ficaram com status 'running' em disco como erro de
    interrupção (preservando todo o resultado salvo até a última etapa concluída)."""
    root = reports_dir or REPORTS_DIR
    if not root.is_dir():
        return 0
    recovered = 0
    msg = "Pesquisa interrompida pelo reinício do servidor (checkpoint salvo até a última etapa concluída)."
    for path in root.glob("*/result.json"):
        jid = path.parent.name
        if not _valid_id(jid) or jid in JOBS:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("status") != "running":
            continue
        data["status"] = "error"
        data["interrupted"] = True
        data["error"] = data.get("error") or msg
        data["finishedAt"] = data.get("finishedAt") or datetime.now().isoformat(timespec="seconds")
        for s in data.get("steps") or []:
            if s.get("status") == "running":
                s["status"] = "error"
                s["detail"] = msg[:300]
            elif s.get("status") == "pending":
                s["status"] = "skipped"
        try:
            research_store().save(jid, data, expected=int(data.get("revision") or 0))
            with _history_lock:
                _HISTORY_CACHE.pop(path, None)
            recovered += 1
        except OSError:
            log.warning("Falha ao recuperar checkpoint interrompido %s", jid, exc_info=True)
    return recovered


def docx_path(job_id: str) -> Path | None:
    data = load_saved(job_id)
    if not data:
        saved = read_snapshot(job_id)
        data = saved if schema.legado(saved) else None
    if not data:
        return None
    name = (data.get("result") or {}).get("docx")
    if not isinstance(name, str) or not name.lower().endswith(".docx") or any(c in name for c in "/\\:"):
        return None
    path = REPORTS_DIR / job_id / name
    return path if path.is_file() else None
