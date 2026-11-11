import { motion } from "motion/react";
import { useEffect, useState } from "react";
import {
  BookA, BookMarked, Brain, Check, CircleSlash, FileText, Languages, ListTree, Loader2, Network, Orbit, Search, Sparkles, Telescope, X,
} from "lucide-react";
import type { Step } from "../lib/types";
import { toneVars, type Tone } from "../lib/tones";
import { cx } from "./ui";

const STEP_META: Record<string, { icon: typeof Search; tone: Tone }> = {
  contexto: { icon: Telescope, tone: "indigo" },
  definologia: { icon: BookMarked, tone: "clay" },
  lexica: { icon: Search, tone: "sky" },
  dossie: { icon: Brain, tone: "lav" },
  modulos: { icon: Languages, tone: "sage" },
  sistema: { icon: ListTree, tone: "olive" },
  semantica: { icon: Network, tone: "teal" },
  tesauro: { icon: BookA, tone: "indigo" },
  vitrines: { icon: Sparkles, tone: "rose" },
  grafo: { icon: Orbit, tone: "plum" },
  relatorio: { icon: FileText, tone: "amber" },
};

// Reserva para etapa longa sem andamento do backend (o grafo de vários conceitos, montado depois da pesquisa, ou um
// backend anterior à estimativa): duração típica, para estimar pelo tempo desde o início. Normalmente vêm medidas
// ou com a estimativa do backend (`estimate`)
const TYPICAL_MS: Record<string, number> = { dossie: 35_000, modulos: 35_000, sistema: 60_000, semantica: 20_000, grafo: 20_000 };

/** Fração do trecho estimado após `t` (em durações típicas): linear até 90% na duração típica; depois, aproxima-se
 *  do fim devagar, sem nunca chegar (o pill não para nem diz «pronto» antes da hora). */
const curve = (t: number) => (t < 1 ? 0.9 * t : 0.9 + 0.1 * (1 - Math.exp(-(t - 1))));

/** Andamento de uma etapa em curso: o real, quando o backend mede; num trecho sem medida, estimado pelo tempo a
 *  partir do último marco real, com a duração típica que o backend aprendeu. */
function stepFill(s: Step, now: number): { pct: number; estimated: boolean } | null {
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

/** Relógio que só anda enquanto alguma etapa é estimada pelo tempo. */
function useNow(active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const id = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(id);
  }, [active]);
  return now;
}

function fmt(ms: number | null) {
  if (ms == null) return "";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function Progress({ steps, onCancel, compact = false }: { steps: Step[]; onCancel?: () => void; compact?: boolean }) {
  const now = useNow(steps.some((s) => s.status === "running" && (s.estimate || (s.progress == null && TYPICAL_MS[s.id]))));
  // a barra geral soma o andamento de cada etapa (as em curso entram pela parte já feita)
  const done = steps.reduce((a, s) => a + (s.status === "done" || s.status === "skipped" ? 1 : stepFill(s, now)?.pct ?? 0), 0);
  const pct = Math.round((done / steps.length) * 100);
  return (
    <div className={cx(!compact && "rounded-2xl border border-line bg-surface p-5 shadow-sm")}>
      <div className="mb-4 flex items-center gap-3">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-line/70">
          <motion.div
            className="h-full rounded-full bg-gradient-to-r from-[var(--tone-sky-fg)] via-[var(--tone-lav-fg)] to-clay"
            animate={{ width: `${Math.max(4, pct)}%` }}
            transition={{ duration: 0.6, ease: "easeOut" }}
          />
        </div>
        <span className="text-xs font-medium tabular-nums text-muted">{pct}%</span>
        {onCancel && (
          <button onClick={onCancel} className="rounded-lg px-2 py-1 text-xs text-muted hover:bg-line/60 hover:text-ink">
            Cancelar
          </button>
        )}
      </div>
      <ol className="relative space-y-1">
        {steps.map((s, i) => {
          const meta = STEP_META[s.id] ?? { icon: Search, tone: "clay" as Tone };
          const Icon = meta.icon;
          const running = s.status === "running";
          const skipped = s.status === "skipped";
          const fill = stepFill(s, now);
          return (
            <motion.li
              key={s.id}
              initial={{ opacity: 0, x: -6 }}
              // etapa que não será processada (Ajustes) ou que ficou para trás: apagada, em cinza
              animate={{ opacity: skipped ? 0.45 : 1, x: 0 }}
              transition={{ delay: i * 0.04 }}
              style={toneVars(meta.tone)}
              title={skipped ? s.detail || "Etapa não processada" : undefined}
              className={cx(
                compact ? "relative flex items-center gap-2 overflow-hidden rounded-lg px-1.5 py-1.5" : "relative flex items-center gap-3 overflow-hidden rounded-xl px-3 py-2",
                // em curso sem medida: fundo claro e o brilho correndo, sem a cor sólida (que pareceria pill cheio)
                running && "bg-[var(--tone-bg)]/40",
              )}
            >
              {/* o fundo enche como uma barra, com o brilho correndo só na parte cheia; listrado = estimado pelo tempo */}
              {fill ? (
                <motion.div
                  className={cx("pointer-events-none absolute inset-y-0 left-0 overflow-hidden", fill.estimated && "fill-estimated")}
                  style={{ backgroundColor: "color-mix(in srgb, var(--tone) 12%, var(--tone-bg))" }}
                  initial={false}
                  animate={{ width: `${Math.max(3, fill.pct * 100)}%` }}
                  transition={{ duration: fill.estimated ? 0.5 : 0.6, ease: fill.estimated ? "linear" : "easeOut" }}
                  title={fill.estimated ? "Estimado pelo tempo típico desta etapa" : undefined}
                >
                  <div className="shimmer absolute inset-0" />
                </motion.div>
              ) : running && <div className="shimmer pointer-events-none absolute inset-0" />}
              <span
                className={cx(
                  compact ? "relative grid size-7 shrink-0 place-items-center rounded-md border" : "relative grid size-8 shrink-0 place-items-center rounded-lg border",
                  s.status === "pending" || skipped ? "border-line text-muted/60" : "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]",
                )}
              >
                <Icon size={15} />
              </span>
              <div className="relative min-w-0 flex-1">
                <div className={cx(compact ? "text-[12.5px] leading-tight font-medium" : "text-sm font-medium", (s.status === "pending" || skipped) && "text-muted")}>{s.label}</div>
                {/* uma linha só: as etapas ficam da mesma altura; o texto inteiro vai na dica */}
                {s.detail && <div title={s.detail} className={cx("truncate text-muted", compact ? "text-[11px] leading-snug" : "text-xs")}>{s.detail}</div>}
              </div>
              <span className="relative text-[11px] tabular-nums text-muted">{fmt(s.ms)}</span>
              <span className="relative w-5">
                {running && <Loader2 size={16} className="animate-spin text-[var(--tone)]" />}
                {s.status === "done" && <Check size={16} className="text-[var(--tone-sage-fg)]" />}
                {s.status === "error" && <X size={16} className="text-[var(--tone-rose-fg)]" />}
                {s.status === "skipped" && <CircleSlash size={15} className="text-muted" />}
              </span>
            </motion.li>
          );
        })}
      </ol>
    </div>
  );
}
