import {
  Activity,
  BookMarked,
  Check,
  ChevronDown,
  Clock3,
  Compass,
  Database,
  FileCheck2,
  FilePenLine,
  Loader2,
  ShieldCheck,
  SkipForward,
  Sparkles,
  Terminal,
  TriangleAlert,
  Wand2,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import type { ArtigoStageId, ArtigoStreamEvent } from "../lib/api";
import { toneVars, type Tone } from "../lib/tones";
import { cx, Pill } from "./ui";

type ArtigoStageStatus = "pending" | "running" | "done" | "skipped" | "error";

interface ArtigoStageState {
  id: ArtigoStageId;
  status: ArtigoStageStatus;
  message: string;
  elapsedMs?: number;
  stageMs?: number;
  details?: Record<string, unknown>;
}

interface ArtigoLogEntry {
  seq: number;
  stage: ArtigoStageId;
  status: ArtigoStageStatus;
  elapsedMs: number;
  text: string;
}

export interface ArtigoRunLog {
  startedAt: number;
  finishedAt: number | null;
  status: "running" | "done" | "error";
  error?: string;
  stages: Record<ArtigoStageId, ArtigoStageState>;
  entries: ArtigoLogEntry[];
}

const STAGE_META: {
  id: ArtigoStageId;
  title: string;
  subtitle: string;
  tone: Tone;
  icon: typeof Database;
}[] = [
  {
    id: "insumos",
    title: "Compilação Temática dos Insumos",
    subtitle: "Seleção da Base Canônica, blocos, dimensões, taxonomia e relações",
    tone: "olive",
    icon: Database,
  },
  {
    id: "plano",
    title: "Plano Editorial & Especialidade",
    subtitle: "Escolha da especialidade, subtítulos e mapa de epígrafes únicas",
    tone: "indigo",
    icon: Compass,
  },
  {
    id: "redacao",
    title: "Redação Conscienciológica",
    subtitle: "Definologia, parágrafos curtos epigrafados e enumerações em lotes",
    tone: "clay",
    icon: FilePenLine,
  },
  {
    id: "conferencia",
    title: "Conferência de Prosa Fluida",
    subtitle: "Verificação de afirmações e pontes na Decisions API",
    tone: "teal",
    icon: ShieldCheck,
  },
  {
    id: "reparo",
    title: "Reparo Coesivo Seletivo",
    subtitle: "Refino de fluidez apenas nos parágrafos que sofreram corte",
    tone: "lav",
    icon: Wand2,
  },
  {
    id: "bibliografia",
    title: "Citações Bibliográficas & Referências",
    subtitle: "Mapeamento determinístico (Livro, capítulo, seção, página)",
    tone: "amber",
    icon: BookMarked,
  },
  {
    id: "docx",
    title: "Composição do Word (.docx)",
    subtitle: "Styles nativos e paleta editorial (Azul · Verde · Vermelho)",
    tone: "sage",
    icon: FileCheck2,
  },
];

export function createInitialArtigoLog(): ArtigoRunLog {
  const stages = Object.fromEntries(
    STAGE_META.map((m) => [m.id, { id: m.id, status: "pending" as const, message: m.subtitle }]),
  ) as Record<ArtigoStageId, ArtigoStageState>;
  return {
    startedAt: Date.now(),
    finishedAt: null,
    status: "running",
    stages,
    entries: [],
  };
}

export function applyArtigoStreamEvent(prev: ArtigoRunLog, ev: ArtigoStreamEvent): ArtigoRunLog {
  if (ev.type === "stage") {
    const nextStages: Record<ArtigoStageId, ArtigoStageState> = {
      ...prev.stages,
      [ev.stage]: {
        id: ev.stage,
        status: ev.status,
        message: ev.message,
        elapsedMs: ev.elapsedMs,
        stageMs: ev.stageMs,
        details: ev.details ?? prev.stages[ev.stage]?.details,
      },
    };
    const nextEntry: ArtigoLogEntry = {
      seq: prev.entries.length + 1,
      stage: ev.stage,
      status: ev.status,
      elapsedMs: ev.elapsedMs,
      text: ev.message,
    };
    return {
      ...prev,
      stages: nextStages,
      entries: [...prev.entries, nextEntry],
    };
  }
  if (ev.type === "done") {
    return { ...prev, status: "done", finishedAt: Date.now() };
  }
  if (ev.type === "error") {
    return { ...prev, status: "error", error: ev.message, finishedAt: Date.now() };
  }
  return prev;
}

function fmtClock(ms: number): string {
  const totalSec = Math.max(0, ms) / 1000;
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  if (mins > 0) return `${mins}m ${secs.toFixed(1).replace(".", ",")}s`;
  return `${secs.toFixed(1).replace(".", ",")}s`;
}

function fmtTimestamp(ms: number): string {
  const sec = Math.max(0, ms) / 1000;
  const m = Math.floor(sec / 60);
  const s = (sec % 60).toFixed(1).padStart(4, "0").replace(".", ",");
  return `${String(m).padStart(2, "0")}:${s}`;
}

function StageDetails({ stage }: { stage: ArtigoStageState }) {
  const d = stage.details;
  if (!d) return null;

  if (stage.id === "insumos" && stage.status === "done") {
    const eixos = (d.eixos as string[] | undefined) ?? [];
    const defs = (d.definicionais as string[] | undefined) ?? [];
    return (
      <div className="mt-2 space-y-2">
        <div className="flex flex-wrap gap-1.5">
          {typeof d.selecionados === "number" && (
            <Pill tone="olive">
              {d.selecionados} / {String(d.canonTotal ?? d.selecionados)} trechos
            </Pill>
          )}
          {typeof d.obras === "number" && <Pill tone="sky">{d.obras} obra(s)</Pill>}
          {typeof d.blocosUsados === "number" && d.blocosUsados > 0 && (
            <Pill tone="lav">
              {d.blocosUsados} blocos{typeof d.itensBlocos === "number" && d.itensBlocos > 0 ? ` (${d.itensBlocos} itens)` : " reaproveitados"}
            </Pill>
          )}
          {typeof d.taxonomiaUsada === "number" && d.taxonomiaUsada > 0 && (
            <Pill tone="teal">
              {d.taxonomiaUsada} grupos taxonômicos{typeof d.singularesUsados === "number" && d.singularesUsados > 0 ? ` + ${d.singularesUsados} singulares` : ""}
            </Pill>
          )}
          {defs.length > 0 && <Pill tone="sage">Definicionais: {defs.join(", ")}</Pill>}
        </div>
        {eixos.length > 0 && (
          <div className="flex flex-wrap items-center gap-1 text-[11px] text-muted">
            <span className="font-medium text-ink-soft">Eixos detectados:</span>
            {eixos.map((e) => (
              <span key={e} className="rounded-md border border-line bg-paper px-1.5 py-0.5 text-[10.5px]">
                {e}
              </span>
            ))}
          </div>
        )}
      </div>
    );
  }

  if (stage.id === "plano" && stage.status === "done") {
    const esp = typeof d.especialidade === "string" ? d.especialidade : "";
    const defRefs = (d.definologiaRefs as string[] | undefined) ?? [];
    const abertura = (d.abertura as string[] | undefined) ?? [];
    const enumsPlan = typeof d.enumeracoesPlanejadas === "number" ? d.enumeracoesPlanejadas : 0;
    const secoes =
      (d.secoes as { subtitulo: string; epigrafes: string[]; refsCount: number }[] | undefined) ?? [];
    return (
      <motion.div
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25 }}
        className="mt-2.5 space-y-2 rounded-xl border border-[var(--tone-indigo-bd)]/70 bg-[var(--tone-indigo-bg)]/35 p-3"
      >
        <div className="flex flex-wrap items-center gap-1.5">
          {esp && (
            <Pill tone="rose" className="italic">
              Especialidade: {esp}
            </Pill>
          )}
          {defRefs.length > 0 && <Pill tone="sage">Definologia: [{defRefs.join(", ")}]</Pill>}
          {abertura.length > 0 && <Pill tone="olive">Abertura: {abertura.join(" · ")}</Pill>}
          {enumsPlan > 0 && <Pill tone="indigo">{enumsPlan} enumerações</Pill>}
        </div>
        {secoes.length > 0 && (
          <ol className="space-y-1.5 text-[11.5px]">
            {secoes.map((sec, idx) => (
              <li key={`${idx}-${sec.subtitulo}`} className="rounded-lg bg-surface/80 px-2.5 py-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">
                    <span className="mr-1 text-[var(--tone-rose-fg)]">{idx + 1}.</span>
                    {sec.subtitulo}
                  </span>
                  <span className="shrink-0 text-[10.5px] text-muted tabular-nums">
                    {sec.refsCount} trecho{sec.refsCount === 1 ? "" : "s"}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap gap-1">
                  {sec.epigrafes.map((ep) => (
                    <span
                      key={ep}
                      style={toneVars("sage")}
                      className="rounded-md border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-1.5 py-0.5 text-[10.5px] font-medium text-[var(--tone)]"
                    >
                      {ep}.
                    </span>
                  ))}
                </div>
              </li>
            ))}
          </ol>
        )}
      </motion.div>
    );
  }

  if (stage.id === "redacao") {
    return (
      <div className="mt-2 flex flex-wrap gap-1.5">
        {typeof d.model === "string" && <Pill tone="clay">{d.model}</Pill>}
        {typeof d.effort === "string" && (
          <Pill tone="amber">
            esforço {{ low: "baixo", medium: "médio", high: "alto" }[d.effort] ?? d.effort}
          </Pill>
        )}
        {typeof d.loteAtual === "number" && typeof d.totalLotes === "number" && d.totalLotes > 1 && (
          <Pill tone="lav">
            lote {d.loteAtual}/{d.totalLotes}
          </Pill>
        )}
        {typeof d.lotes === "number" && d.lotes > 1 && <Pill tone="lav">{d.lotes} lotes</Pill>}
        {typeof d.trechosLidos === "number" && <Pill tone="olive">{d.trechosLidos} trechos integrais</Pill>}
        {typeof d.enumeracoes === "number" && d.enumeracoes > 0 && <Pill tone="teal">{d.enumeracoes} enumerações</Pill>}
        {typeof d.palavras === "number" && <Pill tone="indigo">~{d.palavras.toLocaleString("pt-BR")} palavras</Pill>}
      </div>
    );
  }

  if (stage.id === "conferencia" && stage.status === "done") {
    return (
      <div className="mt-2 flex flex-wrap gap-1.5">
        {typeof d.integrais === "number" && <Pill tone="sage">{d.integrais} integrais</Pill>}
        {typeof d.itensEnumerados === "number" && d.itensEnumerados > 0 && (
          <Pill tone="indigo">{d.itensEnumerados} itens enumerados</Pill>
        )}
        {typeof d.pontes === "number" && d.pontes > 0 && <Pill tone="teal">{d.pontes} pontes verificadas</Pill>}
        {typeof d.nuances === "number" && d.nuances > 0 && <Pill tone="amber">{d.nuances} nuances</Pill>}
        {typeof d.cortadas === "number" && d.cortadas > 0 && <Pill tone="rose">{d.cortadas} cortes</Pill>}
      </div>
    );
  }

  if (stage.id === "bibliografia" && stage.status === "done") {
    const cost = typeof d.custoUsd === "number" ? d.custoUsd : 0;
    return (
      <div className="mt-2 flex flex-wrap gap-1.5">
        {typeof d.trechosCitados === "number" && <Pill tone="amber">{d.trechosCitados} citações formatadas</Pill>}
        {typeof d.obrasCitadas === "number" && <Pill tone="sky">{d.obrasCitadas} obra(s)</Pill>}
        {typeof d.referencias === "number" && <Pill tone="indigo">{d.referencias} referências</Pill>}
        {cost > 0 && (
          <Pill tone="sage">
            {cost.toLocaleString("pt-BR", { style: "currency", currency: "USD", minimumFractionDigits: cost < 1 ? 4 : 2 })}
          </Pill>
        )}
      </div>
    );
  }

  if (stage.id === "docx" && stage.status === "done") {
    const styles = (d.styles as string[] | undefined) ?? [];
    return (
      <div className="mt-2 flex flex-wrap gap-1.5">
        {styles.map((s) => (
          <span key={s} className="rounded-md border border-line bg-paper px-1.5 py-0.5 text-[10.5px] font-medium text-ink-soft">
            {s}
          </span>
        ))}
      </div>
    );
  }

  return null;
}

export function ArtigoLogPanel({
  log,
  defaultExpanded = true,
}: {
  log: ArtigoRunLog;
  defaultExpanded?: boolean;
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [showConsole, setShowConsole] = useState(false);
  const [now, setNow] = useState(() => log.finishedAt ?? log.startedAt);

  useEffect(() => {
    if (log.status !== "running") return;
    const t = window.setInterval(() => setNow(Date.now()), 120);
    return () => window.clearInterval(t);
  }, [log.status]);

  const elapsedMs = (log.finishedAt ?? now) - log.startedAt;
  const completedCount = STAGE_META.filter((m) => {
    const st = log.stages[m.id]?.status;
    return st === "done" || st === "skipped";
  }).length;
  const activeMeta = STAGE_META.find((m) => log.stages[m.id]?.status === "running");
  const pct =
    log.status === "done"
      ? 100
      : Math.min(96, Math.round(((completedCount + (activeMeta ? 0.45 : 0)) / STAGE_META.length) * 100));

  const headerTone: Tone = log.status === "error" ? "rose" : log.status === "done" ? "sage" : "indigo";
  const isOpen = log.status === "running" || expanded;

  return (
    <motion.section
      layout
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28 }}
      style={toneVars(headerTone)}
      className="card-3d relative overflow-hidden rounded-2xl border border-[var(--tone-bd)] bg-surface"
    >
      {/* Barra de progresso animada no topo */}
      <div className="relative h-1.5 w-full overflow-hidden bg-line/60">
        <motion.div
          className="h-full rounded-r-full"
          initial={{ width: "4%" }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
          style={{
            background:
              log.status === "error"
                ? "var(--tone-rose-fg)"
                : "linear-gradient(90deg, var(--tone-indigo-fg) 0%, var(--tone-teal-fg) 50%, var(--tone-sage-fg) 100%)",
          }}
        />
        {log.status === "running" && (
          <motion.div
            aria-hidden
            className="pointer-events-none absolute inset-y-0 w-28 opacity-55"
            style={{
              background: "linear-gradient(90deg, transparent, rgba(255,255,255,0.75), transparent)",
            }}
            animate={{ x: ["-120%", "600%"] }}
            transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
          />
        )}
      </div>

      {/* Cabeçalho do Diário em Tempo Real */}
      <header
        role={log.status === "running" ? undefined : "button"}
        tabIndex={log.status === "running" ? undefined : 0}
        onClick={() => log.status !== "running" && setExpanded((v) => !v)}
        onKeyDown={(e) => {
          if (log.status !== "running" && (e.key === "Enter" || e.key === " ")) {
            e.preventDefault();
            setExpanded((v) => !v);
          }
        }}
        className={cx(
          "flex flex-wrap items-center justify-between gap-3 px-5 py-3.5",
          log.status !== "running" && "cursor-pointer hover:bg-paper/45",
        )}
      >
        <div className="flex min-w-0 items-center gap-3">
          <div className="relative grid size-9 shrink-0 place-items-center rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]">
            {log.status === "running" && (
              <motion.span
                aria-hidden
                className="absolute inset-0 rounded-xl border border-[var(--tone)]"
                animate={{ scale: [1, 1.24, 1], opacity: [0.55, 0, 0.55] }}
                transition={{ duration: 1.7, repeat: Infinity, ease: "easeInOut" }}
              />
            )}
            {log.status === "running" ? (
              <Sparkles size={16} className="relative" />
            ) : log.status === "done" ? (
              <Check size={16} strokeWidth={2.5} />
            ) : (
              <TriangleAlert size={16} />
            )}
          </div>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-[13px] font-semibold tracking-wide text-[var(--tone)] uppercase">
                Diário da Redação em Tempo Real
              </h3>
              <span className="rounded-md bg-paper px-1.5 py-0.5 text-[11px] font-semibold text-ink tabular-nums">
                {completedCount}/{STAGE_META.length} etapas · {pct}%
              </span>
            </div>
            <p className="truncate text-[12.5px] text-muted">
              {log.status === "running"
                ? (activeMeta ? log.stages[activeMeta.id].message : "Iniciando compilação do artigo…")
                : log.status === "done"
                  ? `Artigo compilado, redigido, conferido e exportado em ${fmtClock(elapsedMs)}.`
                  : log.error || "Falha durante a redação do artigo."}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-paper px-2.5 py-1 text-xs font-medium text-ink tabular-nums">
            <Clock3 size={12} className="text-muted" />
            {fmtClock(elapsedMs)}
          </span>
          {log.status !== "running" && (
            <ChevronDown
              size={16}
              className={cx("text-muted transition-transform duration-200", isOpen && "rotate-180")}
            />
          )}
        </div>
      </header>

      {/* Linha do tempo detalhada */}
      <AnimatePresence initial={false}>
        {isOpen && (
          <motion.div
            key="timeline"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.24 }}
            className="overflow-hidden border-t border-line/70"
          >
            <ol className="space-y-0 px-5 py-4">
              {STAGE_META.map((meta, idx) => {
                const st = log.stages[meta.id];
                const Icon = meta.icon;
                const isLast = idx === STAGE_META.length - 1;
                const active = st.status === "running";
                const done = st.status === "done";
                const skipped = st.status === "skipped";
                const failed = st.status === "error";
                const pending = st.status === "pending";

                return (
                  <li key={meta.id} className="relative flex gap-3.5 pb-4 last:pb-0">
                    {/* Conector vertical animado */}
                    {!isLast && (
                      <div aria-hidden className="absolute top-8 bottom-0 left-[15px] w-[2px] bg-line/80">
                        <motion.div
                          className="w-full rounded-full"
                          style={{ background: `var(--tone-${meta.tone}-fg)` }}
                          initial={{ height: "0%" }}
                          animate={{ height: done || skipped ? "100%" : active ? "45%" : "0%" }}
                          transition={{ duration: 0.4 }}
                        />
                      </div>
                    )}

                    {/* Ícone da etapa */}
                    <div
                      style={toneVars(failed ? "rose" : meta.tone)}
                      className={cx(
                        "relative z-10 grid size-8 shrink-0 place-items-center rounded-xl border transition-all duration-300",
                        active &&
                          "border-[var(--tone)] bg-[var(--tone-bg)] text-[var(--tone)] shadow-xs ring-2 ring-[var(--tone)]/20",
                        done && "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]",
                        skipped && "border-line bg-paper text-muted",
                        failed && "border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]",
                        pending && "border-line/80 bg-paper/60 text-muted/50",
                      )}
                    >
                      {active ? (
                        <Loader2 size={15} className="animate-spin" />
                      ) : done ? (
                        <motion.span
                          initial={{ scale: 0.4, opacity: 0 }}
                          animate={{ scale: 1, opacity: 1 }}
                          transition={{ type: "spring", stiffness: 450, damping: 22 }}
                        >
                          <Check size={15} strokeWidth={2.5} />
                        </motion.span>
                      ) : skipped ? (
                        <SkipForward size={14} />
                      ) : failed ? (
                        <TriangleAlert size={14} />
                      ) : (
                        <Icon size={14} />
                      )}
                    </div>

                    {/* Conteúdo e detalhes ao vivo */}
                    <div className={cx("min-w-0 flex-1 pt-0.5 transition-opacity", pending && "opacity-50")}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span
                            style={toneVars(meta.tone)}
                            className={cx(
                              "text-[13px] font-semibold",
                              active || done ? "text-[var(--tone)]" : "text-ink-soft",
                            )}
                          >
                            {meta.title}
                          </span>
                          {active && (
                            <span
                              style={toneVars(meta.tone)}
                              className="inline-flex items-center gap-1 rounded-full bg-[var(--tone-bg)] px-2 py-0.5 text-[10px] font-semibold tracking-wide text-[var(--tone)] uppercase"
                            >
                              <Activity size={10} /> em andamento
                            </span>
                          )}
                          {skipped && (
                            <span className="rounded-full bg-paper px-2 py-0.5 text-[10px] font-medium text-muted">
                              dispensado
                            </span>
                          )}
                        </div>
                        {st.stageMs != null && (done || skipped) && (
                          <span className="text-[11px] font-medium text-muted tabular-nums">
                            {fmtClock(st.stageMs)}
                          </span>
                        )}
                      </div>

                      <p className="mt-0.5 text-[12px] leading-snug text-muted">{st.message}</p>

                      <StageDetails stage={st} />
                    </div>
                  </li>
                );
              })}
            </ol>

            {/* Mini-feed cronológico recolhível */}
            {log.entries.length > 0 && (
              <div className="border-t border-line/70 bg-paper/55 px-5 py-2.5">
                <button
                  type="button"
                  onClick={() => setShowConsole((v) => !v)}
                  className="flex w-full items-center justify-between text-[11.5px] font-medium text-muted hover:text-ink"
                >
                  <span className="inline-flex items-center gap-1.5">
                    <Terminal size={12} />
                    Histórico cronológico detalhado ({log.entries.length} eventos)
                  </span>
                  <span>{showConsole ? "ocultar" : "expandir"}</span>
                </button>
                <AnimatePresence initial={false}>
                  {showConsole && (
                    <motion.ul
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.2 }}
                      className="mt-2 max-h-48 space-y-1 overflow-y-auto pr-1 font-mono text-[11px] text-ink-soft"
                    >
                      {log.entries.map((entry) => (
                        <li key={entry.seq} className="flex items-baseline gap-2">
                          <span className="shrink-0 text-muted tabular-nums">[{fmtTimestamp(entry.elapsedMs)}]</span>
                          <span className="shrink-0 font-semibold text-clay uppercase">{entry.stage}</span>
                          <span className="min-w-0 break-words text-ink">{entry.text}</span>
                        </li>
                      ))}
                    </motion.ul>
                  )}
                </AnimatePresence>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </motion.section>
  );
}
