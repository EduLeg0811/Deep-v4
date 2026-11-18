import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import {
  Blocks, BookA, BookMarked, Brain, Check, ChevronDown, CircleSlash, Clock3, FileText, Hourglass, Languages, ListTree, Loader2, Network, Orbit, Search, ShieldCheck, Sparkles, Sprout, Telescope, X,
} from "lucide-react";
import type { Step } from "../lib/types";
import { toneVars, type Tone } from "../lib/tones";
import { cx } from "./ui";

export const STEP_META: Record<string, { icon: typeof Search; tone: Tone }> = {
  contexto: { icon: Telescope, tone: "indigo" },
  definologia: { icon: BookMarked, tone: "clay" },
  lexica: { icon: Search, tone: "sky" },
  canonica: { icon: Brain, tone: "lav" },
  modulos: { icon: Languages, tone: "sage" },
  blocos: { icon: Blocks, tone: "lav" },
  // as etapas das pesquisas anteriores à 1.6.000
  sistema: { icon: ListTree, tone: "olive" },
  revisao: { icon: ShieldCheck, tone: "clay" },
  semantica: { icon: Network, tone: "teal" },
  tesauro: { icon: BookA, tone: "indigo" },
  neologia: { icon: Sprout, tone: "lav" },
  vitrines: { icon: Sparkles, tone: "rose" },
  grafo: { icon: Orbit, tone: "plum" },
  relatorio: { icon: FileText, tone: "amber" },
};

// Reserva para etapa longa sem andamento do backend (ou sem `estimate`): duração típica.
const TYPICAL_MS: Record<string, number> = {
  canonica: 10_000,
  modulos: 35_000,
  blocos: 90_000,
  semantica: 20_000,
  neologia: 18_000,
  vitrines: 12_000,
  relatorio: 4_000,
  grafo: 20_000,
};

/** Fração do trecho estimado após `t`: linear até 90% na duração típica; depois aproxima-se devagar sem concluir. */
const curve = (t: number) => (t < 1 ? 0.9 * t : 0.9 + 0.1 * (1 - Math.exp(-(t - 1))));

/** Andamento de uma etapa em curso: o real medido ou a estimativa temporal a partir do último marco. */
export function stepFill(s: Step, now: number): { pct: number; estimated: boolean } | null {
  if (s.status !== "running") return null;
  const e = s.estimate;
  if (e) {
    const pct = e.from + (e.to - e.from) * curve(Math.max(0, now - e.at) / e.typicalMs);
    return { pct: Math.max(pct, s.progress ?? 0), estimated: true };
  }
  if (s.progress != null) return { pct: s.progress, estimated: false };
  const typical = TYPICAL_MS[s.id];
  if (!typical || !s.startedAt) return null;
  return { pct: 0.95 * curve(Math.max(0, now - s.startedAt) / typical), estimated: true };
}

/** Calcula o progresso geral apenas sobre as etapas ativas (exclui `skipped` para não inflar o % inicial). */
export function computeProgress(steps: Step[], now = Date.now()) {
  const active = steps.filter((s) => s.status !== "skipped");
  const skipped = steps.filter((s) => s.status === "skipped");
  const runningStep = active.find((s) => s.status === "running") ?? null;
  const completed = active.filter((s) => s.status === "done" || s.status === "error").length;
  const done = active.reduce((a, s) => a + (s.status === "done" || s.status === "error" ? 1 : stepFill(s, now)?.pct ?? 0), 0);
  const rawPct = active.length ? Math.round((done / active.length) * 100) : 0;
  const pct = runningStep ? Math.min(99, rawPct) : rawPct;
  return { active, skipped, completed, total: active.length, runningStep, pct };
}

export function formatElapsedMs(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 60) return `${s} s`;
  return `${Math.floor(s / 60)} min ${s % 60} s`;
}

/** Relógio ativo enquanto há etapa com estimativa temporal ou cronômetro em andamento. */
function useNow(active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const id = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(id);
  }, [active]);
  return now;
}

function fmtStepMs(ms: number | null) {
  if (ms == null) return "";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1).replace(".", ",")} s`;
}

export function Progress({
  steps,
  onCancel,
  queued = false,
  createdAt,
  finishedAt,
  compact = false,
}: {
  steps: Step[];
  onCancel?: () => void;
  queued?: boolean;
  createdAt?: string;
  finishedAt?: string | null;
  compact?: boolean;
}) {
  const hasRunning = steps.some((s) => s.status === "running");
  const needsTick = hasRunning || (queued && !finishedAt);
  const now = useNow(needsTick);
  const [showSkipped, setShowSkipped] = useState(false);
  const [canceling, setCanceling] = useState(false);

  const summary = computeProgress(steps, now);
  const allCleanDone = summary.total > 0 && summary.pct === 100 && !hasRunning && !queued
    && !steps.some((s) => s.status === "error");
  const hasEstimated = steps.some((s) => s.status === "running" && stepFill(s, now)?.estimated);
  const startMs = createdAt ? new Date(createdAt).getTime() : NaN;
  const endMs = finishedAt ? new Date(finishedAt).getTime() : hasRunning || queued ? now : NaN;
  const liveElapsed = Number.isFinite(startMs) && Number.isFinite(endMs) ? formatElapsedMs(endMs - startMs) : null;

  const renderStep = (s: Step, i: number, isSkipped = false) => {
    const meta = STEP_META[s.id] ?? { icon: Search, tone: "clay" as Tone };
    const Icon = meta.icon;
    const running = s.status === "running";
    const err = s.status === "error";
    const fill = stepFill(s, now);
    const fillPct = fill ? Math.max(3, Math.round(fill.pct * 100)) : null;
    return (
      <motion.li
        key={s.id}
        initial={{ opacity: 0, x: -6 }}
        animate={{ opacity: isSkipped ? 0.55 : 1, x: 0 }}
        transition={{ delay: Math.min(i * 0.03, 0.24), duration: 0.2 }}
        style={toneVars(meta.tone)}
        title={isSkipped ? s.detail || "Etapa não processada" : s.detail || undefined}
        className={cx(
          compact ? "relative flex items-center gap-2 overflow-hidden rounded-lg px-2 py-1.5 transition-shadow" : "relative flex items-center gap-3 overflow-hidden rounded-xl px-3 py-2 transition-shadow",
          running && "bg-[var(--tone-bg)]/55 ring-1 ring-[var(--tone-bd)] shadow-[0_2px_10px_-6px_color-mix(in_srgb,var(--tone)_45%,transparent)]",
          err && "bg-[var(--tone-rose-bg)]/45 ring-1 ring-[var(--tone-rose-bd)]",
          !running && !err && s.status === "pending" && "opacity-75",
        )}
      >
        {/* Preenchimento interno: listras animadas para estimado; sheen + borda ativa para medido */}
        {fill ? (
          <motion.div
            className={cx(
              "pointer-events-none absolute inset-y-0 left-0 overflow-hidden",
              fill.estimated ? "fill-estimated" : "border-r border-[var(--tone)]/55",
            )}
            style={{ backgroundColor: "color-mix(in srgb, var(--tone) 13%, var(--tone-bg))" }}
            initial={false}
            animate={{ width: `${Math.max(3, fill.pct * 100)}%` }}
            transition={{ duration: fill.estimated ? 0.45 : 0.55, ease: fill.estimated ? "linear" : "easeOut" }}
            title={fill.estimated ? "Andamento estimado pelo tempo típico desta etapa" : "Andamento medido pelo servidor"}
          >
            {!fill.estimated && <div className="shimmer absolute inset-0" />}
          </motion.div>
        ) : running && <div className="shimmer pointer-events-none absolute inset-0" />}

        <span
          className={cx(
            compact ? "relative grid size-7 shrink-0 place-items-center rounded-md border" : "relative grid size-8 shrink-0 place-items-center rounded-lg border",
            err ? "border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]"
              : s.status === "pending" || isSkipped ? "border-line text-muted/65"
                : "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]",
          )}
        >
          <Icon size={15} />
        </span>

        <div className="relative min-w-0 flex-1">
          <div className={cx(
            compact ? "text-[12.5px] leading-tight font-medium" : "text-sm font-medium",
            err ? "text-[var(--tone-rose-fg)]" : (s.status === "pending" || isSkipped) && "text-muted",
          )}>
            {s.label}
          </div>
          {s.detail && (
            <div title={s.detail} className={cx("truncate", err ? "text-[var(--tone-rose-fg)]/85" : "text-muted", compact ? "text-[11px] leading-snug" : "text-xs")}>
              {s.detail}
            </div>
          )}
        </div>

        <span className="relative shrink-0 text-[11px] tabular-nums text-muted">
          {running && fillPct != null
            ? <span className="font-medium text-[var(--tone)]">{fill?.estimated ? `~${fillPct}%` : `${fillPct}%`}</span>
            : fmtStepMs(s.ms)}
        </span>

        <span className="relative grid w-5 shrink-0 place-items-center">
          {running && <Loader2 size={15} className="animate-spin text-[var(--tone)]" />}
          {s.status === "done" && (
            <motion.span initial={{ scale: 0.7, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", stiffness: 420, damping: 22 }}>
              <Check size={15} className="text-[var(--tone-sage-fg)]" />
            </motion.span>
          )}
          {err && <X size={15} className="text-[var(--tone-rose-fg)]" />}
          {isSkipped && <CircleSlash size={14} className="text-muted" />}
        </span>
      </motion.li>
    );
  };

  return (
    <div className={cx(!compact && "rounded-2xl border border-line bg-surface p-5 shadow-sm")}>
      <div className="mb-2.5 flex items-center gap-2.5">
        <div className="relative h-2 flex-1 overflow-hidden rounded-full bg-line/70">
          <motion.div
            className={cx(
              "relative h-full overflow-hidden rounded-full transition-colors duration-500",
              allCleanDone
                ? "bg-gradient-to-r from-[var(--tone-sage-fg)] via-[var(--tone-teal-fg)] to-[var(--tone-sage-fg)]"
                : "bg-gradient-to-r from-[var(--tone-sky-fg)] via-[var(--tone-lav-fg)] to-clay",
            )}
            initial={false}
            animate={{ width: `${Math.max(summary.pct > 0 ? 4 : 0, summary.pct)}%` }}
            transition={{ duration: 0.5, ease: "easeOut" }}
          >
            {allCleanDone && (
              <motion.span
                aria-hidden
                initial={{ x: "-100%", opacity: 0.9 }}
                animate={{ x: "200%", opacity: 0 }}
                transition={{ duration: 1.05, ease: "easeOut" }}
                className="pointer-events-none absolute inset-y-0 left-0 w-1/2 bg-gradient-to-r from-transparent via-white/70 to-transparent"
              />
            )}
          </motion.div>
        </div>
        <span className={cx("shrink-0 text-xs font-semibold tabular-nums transition-colors duration-300", allCleanDone ? "text-[var(--tone-sage-fg)]" : "text-ink")}>
          {summary.pct}%
        </span>
        {onCancel && (
          <button
            type="button"
            disabled={canceling}
            onClick={() => { setCanceling(true); onCancel(); }}
            className="shrink-0 rounded-lg border border-line bg-surface px-2 py-0.5 text-[11.5px] font-medium text-muted transition-colors hover:border-[var(--tone-rose-bd)] hover:text-[var(--tone-rose-fg)] disabled:opacity-60"
          >
            {canceling ? "Cancelando…" : "Cancelar"}
          </button>
        )}
      </div>

      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
        <span className="tabular-nums">
          {summary.completed}/{summary.total} etapas
          {summary.runningStep ? ` · ${summary.runningStep.label}` : ""}
        </span>
        <span className="inline-flex items-center gap-2 tabular-nums">
          {hasEstimated && (
            <span className="inline-flex items-center gap-1" title="Listras diagonais indicam estimativa baseada na duração típica">
              <span aria-hidden className="inline-block h-2 w-3 rounded-xs fill-estimated border border-line" />
              estimado
            </span>
          )}
          {liveElapsed && (
            <span className="inline-flex items-center gap-1">
              <Clock3 size={11} />
              {liveElapsed}
            </span>
          )}
        </span>
      </div>

      {queued && (
        <div role="status" className="mb-3 flex items-center gap-2 rounded-xl border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-3 py-2 text-xs text-[var(--tone-amber-fg)]">
          <Hourglass size={13} className="shrink-0 animate-pulse" />
          <span>Na fila: aguardando vaga no servidor…</span>
        </div>
      )}

      <ol className="relative space-y-1">
        {summary.active.map((s, i) => renderStep(s, i, false))}
      </ol>

      {summary.skipped.length > 0 && (
        <div className="mt-2.5 border-t border-line/70 pt-2">
          <button
            type="button"
            onClick={() => setShowSkipped((v) => !v)}
            aria-expanded={showSkipped}
            className="flex w-full items-center justify-between rounded-lg px-2 py-1 text-[11.5px] text-muted transition-colors hover:bg-line/40 hover:text-ink"
          >
            <span>
              {summary.skipped.length} {summary.skipped.length === 1 ? "etapa desativada nos Ajustes" : "etapas desativadas nos Ajustes"}
            </span>
            <ChevronDown size={13} className={cx("transition-transform duration-200", showSkipped && "rotate-180")} />
          </button>
          <AnimatePresence initial={false}>
            {showSkipped && (
              <motion.ol
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                transition={{ duration: 0.2 }}
                className="mt-1 space-y-1 overflow-hidden"
              >
                {summary.skipped.map((s, i) => renderStep(s, i, true))}
              </motion.ol>
            )}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}
