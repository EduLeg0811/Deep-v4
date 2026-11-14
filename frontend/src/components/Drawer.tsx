import { AnimatePresence, motion } from "motion/react";
import { Activity, Check, Copy, Loader2, Pin, PinOff, RotateCcw, TriangleAlert, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import type { GraphWatchState, Reading, Research, ResearchResult, Step } from "../lib/types";
import { NO_SOURCES } from "../lib/config";
import { computeProgress, formatElapsedMs, Progress } from "./Progress";
import { toneVars, type Tone } from "../lib/tones";
import { cx } from "./ui";

export type DrawerStatus = "idle" | "queued" | "running" | "warn" | "error" | "done";

/** Tempo de exibição após concluir sem avisos/erros antes de recolher lentamente (ms). */
export const DRAWER_LINGER_MS = 2000;

/** Curva e destino da saída da gaveta: lenta e voltada ao botão no fechamento automático; ágil no fechamento manual. */
export function drawerExitSpec(slow: boolean) {
  return slow
    ? {
        panel: { x: 320, y: -12, scale: 0.96, opacity: 0 },
        panelTransition: { duration: 0.78, ease: [0.4, 0, 0.2, 1] as const },
        backdropDuration: 0.65,
      }
    : {
        panel: { x: 360, y: 0, scale: 1, opacity: 0 },
        panelTransition: { duration: 0.24, ease: [0.22, 1, 0.36, 1] as const },
        backdropDuration: 0.2,
      };
}

const SCOPE_LABELS: Record<string, string> = {
  ask: "Perguntar na porteira",
  campo: "Campo Semântico",
  literal: "Termo literal",
};

const usd = (v: number) =>
  v.toLocaleString("pt-BR", { style: "currency", currency: "USD", minimumFractionDigits: v < 1 ? 4 : 2 });

export function collectNotes(r: Research | null, graphState: GraphWatchState = null): string[] {
  if (!r) return [];
  const res = r.result;
  const notes: string[] = [...(res?.warnings ?? [])];
  if (r.error) notes.unshift(r.error);
  if (r.status === "cancelled") notes.unshift("Pesquisa cancelada.");
  if (res?.llm?.downgraded || res?.llm?.mismatch) notes.push(`Modelo diferente do solicitado (${res.llm.requested}).`);
  if (graphState === "error" && !notes.some((n) => n.toLowerCase().includes("grafo"))) {
    notes.push("Falha ao construir o grafo relacional em segundo plano.");
  }
  return notes;
}

export function drawerStatus(r: Research | null, graphState: GraphWatchState = null): DrawerStatus {
  if (!r) return "idle";
  if (r.status === "running") return r.queued ? "queued" : "running";
  if (r.status === "error" || r.status === "cancelled") return "error";
  const hasStepError = r.steps.some((s) => s.status === "error") || graphState === "error";
  if (hasStepError || collectNotes(r, graphState).length > 0) return "warn";
  return "done";
}

const DOT: Record<DrawerStatus, string> = {
  idle: "bg-transparent",
  queued: "bg-[var(--tone-amber-fg)]",
  running: "bg-clay",
  warn: "bg-[var(--tone-amber-fg)]",
  error: "bg-[var(--tone-rose-fg)]",
  done: "bg-[var(--tone-sage-fg)]",
};

const STATUS_BADGE: Record<Exclude<DrawerStatus, "idle">, { label: string; tone: Tone }> = {
  queued: { label: "Na fila", tone: "amber" },
  running: { label: "Em execução", tone: "clay" },
  warn: { label: "Concluída com avisos", tone: "amber" },
  error: { label: "Interrompida", tone: "rose" },
  done: { label: "Concluída", tone: "sage" },
};

/** Botão que reabre a gaveta: em execução mostra `% · etapa`; com avisos/erro mostra contador discreto. */
export function DrawerTrigger({
  research,
  graphState = null,
  onClick,
}: {
  research: Research | null;
  graphState?: GraphWatchState;
  onClick: () => void;
}) {
  const st = drawerStatus(research, graphState);
  const notes = collectNotes(research, graphState);
  const prog = research ? computeProgress(research.steps) : null;
  const activeStep = prog?.runningStep?.label;
  const isBusy = st === "running" || st === "queued";

  return (
    <button
      type="button"
      onClick={onClick}
      className={cx(
        "fixed top-[3.6rem] right-4 z-30 flex items-center gap-2 rounded-xl border border-line bg-surface/92 text-muted shadow-[0_4px_16px_-8px_rgba(30,25,15,0.25)] backdrop-blur-md transition-all hover:border-[var(--line-strong)] hover:text-ink",
        isBusy ? "px-2.5 py-1.5 text-xs" : "p-2",
      )}
      title="Painel da pesquisa: progresso, avisos e execução"
      aria-label="Abrir Painel da pesquisa"
    >
      {isBusy ? (
        <>
          <Loader2 size={14} className={cx("shrink-0 animate-spin", st === "queued" ? "text-[var(--tone-amber-fg)]" : "text-clay")} />
          <span className="max-w-[11rem] truncate font-medium text-ink tabular-nums">
            {st === "queued" ? "Na fila…" : activeStep ? `${prog?.pct ?? 0}% · ${activeStep}` : `${prog?.pct ?? 0}%`}
          </span>
        </>
      ) : (
        <>
          <Activity size={16} />
          {notes.length > 0 && (
            <span className={cx(
              "rounded-md px-1 text-[10.5px] font-semibold tabular-nums",
              st === "error" ? "bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]" : "bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]",
            )}>
              {notes.length}
            </span>
          )}
          {st !== "idle" && notes.length === 0 && (
            <span className={cx("absolute top-1 right-1 size-2 rounded-full ring-2 ring-surface", DOT[st])} />
          )}
        </>
      )}
    </button>
  );
}

function Block({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line/70 bg-surface/55 p-3">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <h3 className="text-[10.5px] font-bold tracking-wide text-muted uppercase">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  );
}

function Row({ k, v, tabular = false }: { k: string; v: ReactNode; tabular?: boolean }) {
  return (
    <div className="flex justify-between gap-3 py-0.5 text-xs">
      <span className="shrink-0 text-muted">{k}</span>
      <span className={cx("min-w-0 text-right text-ink", tabular && "tabular-nums")}>{v}</span>
    </div>
  );
}

function elapsed(r: Research): string | null {
  const end = r.finishedAt ? new Date(r.finishedAt).getTime() : null;
  if (!end) return null;
  return formatElapsedMs(end - new Date(r.createdAt).getTime());
}

type SourceInfo = { indexId: string; label: string };

const COLLAPSE_SOURCES_AT = 5;

/** Obras da pesquisa: respeita seleção vazia (`__none__`) e recolhe listas longas acima de 5 itens. */
function SourceChips({ research, allSources }: { research: Research; allSources: SourceInfo[] }) {
  const [showAll, setShowAll] = useState(false);
  const raw = research.settings.sources ?? [];
  const none = raw.includes(NO_SOURCES);
  const picked = raw.filter((id) => id !== NO_SOURCES);
  if (none) {
    return <p className="text-[12px] text-muted">Nenhuma obra selecionada nesta pesquisa.</p>;
  }
  const ids = picked.length ? picked : allSources.map((s) => s.indexId);
  if (!ids.length) return <p className="text-[12px] text-muted">Todas as obras do acervo.</p>;
  const label = (id: string) => allSources.find((s) => s.indexId === id)?.label ?? id.toUpperCase();
  const visible = showAll || ids.length <= COLLAPSE_SOURCES_AT ? ids : ids.slice(0, COLLAPSE_SOURCES_AT);
  return (
    <div>
      <ul className="space-y-0.5 text-[12px] leading-snug text-muted">
        {visible.map((id) => (
          <li key={id} title={label(id)} className="flex items-baseline gap-1.5">
            <span aria-hidden className="shrink-0 text-[8px]">●</span>
            <span className="truncate">{label(id)}</span>
          </li>
        ))}
      </ul>
      {ids.length > COLLAPSE_SOURCES_AT && (
        <button
          type="button"
          onClick={() => setShowAll((v) => !v)}
          className="mt-1.5 text-[11.5px] font-medium text-muted underline decoration-line-strong underline-offset-2 hover:text-ink"
        >
          {showAll ? "mostrar menos" : `ver todas (${ids.length})`}
        </button>
      )}
    </div>
  );
}

/** "200 avaliados · 40 na compreensão · ~20 por seção" (somando os conceitos, se forem vários). */
function readingLine(r: ResearchResult | undefined): string | null {
  if (!r) return null;
  const all = [r.reading, ...(r.parts ?? []).map((p) => p.reading)].filter((x): x is Reading => !!x);
  if (!all.length && !r.relation?.reading) return null;
  const cand = all.reduce((a, x) => a + x.candidates, 0) + (r.relation?.reading?.candidates ?? 0);
  const dossie = all.map((x) => x.dossie);
  const per = all.flatMap((x) => Object.values(x.sections ?? {}));
  const parts = [`${cand} avaliados`];
  const base = all.some((x) => x.canon != null);
  if (dossie.length) parts.push(`${dossie.join(" + ")} ${base ? "na base canônica" : "na compreensão"}`);
  if (per.length) parts.push(`até ${Math.max(...per)} ${base ? "em foco" : ""} por seção`.replace("  ", " "));
  if (r.relation?.reading) parts.push(`${r.relation.reading.dossie} na relação`);
  return parts.join(" · ");
}

export function buildPanelSteps(research: Research, graphState: GraphWatchState): Step[] {
  const graphRun = research.steps.find((s) => s.id === "grafo");
  const graphStep: Step | null = graphState != null
    ? {
        id: "grafo",
        label: "Grafo relacional",
        ms: graphRun?.ms ?? null,
        status: graphState === "building" ? "running" : graphState === "error" ? "error" : "done",
        detail:
          graphState === "building"
            ? (graphRun?.status === "running" && graphRun.detail) || "Construindo em segundo plano…"
            : graphState === "error"
              ? "Falha ao construir o grafo em segundo plano."
              : `${graphState} termos`,
        progress: graphRun?.progress,
        estimate: graphRun?.estimate,
        startedAt: graphRun?.startedAt,
      }
    : null;
  return graphStep
    ? research.steps.some((s) => s.id === "grafo")
      ? research.steps.map((s) => (s.id === "grafo" ? graphStep : s))
      : [...research.steps, graphStep]
    : research.steps;
}

function Content({
  research,
  graphState,
  onCancel,
  onResume,
  resuming = false,
  autoClosing = false,
  allSources,
}: {
  research: Research | null;
  graphState: GraphWatchState;
  onCancel: () => void;
  onResume?: () => void;
  resuming?: boolean;
  autoClosing?: boolean;
  allSources: SourceInfo[];
}) {
  const [copied, setCopied] = useState(false);

  if (!research) {
    return <p className="text-sm text-muted">Nada em andamento. Aqui aparecem o progresso, os avisos e os dados da execução.</p>;
  }

  const r = research.result;
  const notes = collectNotes(research, graphState);
  const llm = r?.llm;
  const total = elapsed(research);
  const steps = buildPanelSteps(research, graphState);
  const st = drawerStatus(research, graphState);
  const badge = st !== "idle" ? STATUS_BADGE[st] : null;
  const rawSources = research.settings.sources ?? [];
  const noSources = rawSources.includes(NO_SOURCES);
  const pickedCount = rawSources.filter((id) => id !== NO_SOURCES).length;
  const sourcesTitle = noSources ? "Obras · nenhuma" : pickedCount ? `Obras · ${pickedCount}` : "Obras · todas";

  const copyDiagnostic = () => {
    const failedSteps = steps.filter((s) => s.status === "error").map((s) => `${s.label}: ${s.detail || "erro"}`);
    const text = [
      `Pesquisa: ${research.term} (${research.id})`,
      `Status: ${research.status}${research.interrupted ? " [interrompida]" : ""}`,
      `Modelo: ${llm?.models?.length ? [...new Set(llm.models)].join(", ") : research.settings.model}`,
      llm?.promptsVersion ? `Prompts: ${llm.promptsVersion}` : "",
      failedSteps.length ? `Etapas com erro:\n- ${failedSteps.join("\n- ")}` : "",
      notes.length ? `Avisos:\n- ${notes.join("\n- ")}` : "",
    ].filter(Boolean).join("\n");
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }).catch(() => undefined);
    }
  };

  return (
    <div className="space-y-4">
      {badge && (
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <motion.span
              key={st}
              style={toneVars(badge.tone)}
              initial={st === "done" ? { scale: 0.94, opacity: 0.7 } : false}
              animate={st === "done"
                ? { scale: [0.94, 1.05, 1], opacity: 1 }
                : { scale: 1, opacity: 1 }}
              transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
              className={cx(
                "inline-flex items-center gap-1.5 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[11.5px] font-medium text-[var(--tone)]",
                st === "done" && "ring-2 ring-[var(--tone)]/15",
              )}
            >
              {st === "done" ? (
                <motion.span
                  initial={{ scale: 0.3, opacity: 0 }}
                  animate={{ scale: [0.3, 1.25, 1], opacity: 1 }}
                  transition={{ type: "spring", stiffness: 460, damping: 20 }}
                  className="inline-flex items-center"
                >
                  <Check size={12} strokeWidth={2.5} />
                </motion.span>
              ) : (
                <span aria-hidden className={cx("size-1.5 rounded-full", DOT[st])} />
              )}
              {research.status === "cancelled" ? "Cancelada" : badge.label}
              {total ? ` · ${total}` : ""}
            </motion.span>

            <div className="flex items-center gap-1.5">
              {autoClosing && st === "done" && (
                <span className="text-[10.5px] text-muted" title="Passe o mouse ou clique no painel para manter aberto">
                  recolhendo…
                </span>
              )}
              {research.interrupted && onResume && (
                <button
                  type="button"
                  onClick={onResume}
                  disabled={resuming}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--tone-amber-fg)] transition-opacity hover:opacity-85 disabled:opacity-60"
                >
                  {resuming ? <Loader2 size={11} className="animate-spin" /> : <RotateCcw size={11} />}
                  {resuming ? "Retomando…" : "Retomar"}
                </button>
              )}
              {(notes.length > 0 || steps.some((s) => s.status === "error")) && (
                <button
                  type="button"
                  onClick={copyDiagnostic}
                  title="Copiar resumo de diagnóstico para a área de transferência"
                  className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-2 py-0.5 text-[11px] text-muted transition-colors hover:text-ink"
                >
                  {copied ? <Check size={11} className="text-[var(--tone-sage-fg)]" /> : <Copy size={11} />}
                  {copied ? "Copiado" : "Copiar diagnóstico"}
                </button>
              )}
            </div>
          </div>

          <AnimatePresence>
            {autoClosing && st === "done" && (
              <motion.div
                key={`linger-${research.id}`}
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.15 }}
                className="h-0.5 w-full overflow-hidden rounded-full bg-[var(--tone-sage-bg)]"
                title="O painel fechará automaticamente em 2 s; interaja para mantê-lo aberto"
              >
                <motion.div
                  initial={{ scaleX: 1 }}
                  animate={{ scaleX: 0 }}
                  transition={{ duration: DRAWER_LINGER_MS / 1000, ease: "linear" }}
                  style={{ transformOrigin: "left center" }}
                  className="h-full w-full rounded-full bg-[var(--tone-sage-fg)]/65"
                />
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}

      <Progress
        compact
        steps={steps}
        queued={research.queued}
        createdAt={research.createdAt}
        finishedAt={research.finishedAt}
        onCancel={research.status === "running" ? onCancel : undefined}
      />

      {notes.length > 0 && (
        <Block title={`Avisos · ${notes.length}`}>
          <ul className="space-y-1.5">
            {notes.map((n, i) => (
              <li key={`${i}-${n}`} className="flex gap-2 rounded-lg border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-2.5 py-1.5 text-xs text-[var(--tone-amber-fg)]">
                <TriangleAlert size={13} className="mt-0.5 shrink-0" />
                <span className="min-w-0 break-words">{n}</span>
              </li>
            ))}
          </ul>
        </Block>
      )}

      <Block title={sourcesTitle}>
        <SourceChips research={research} allSources={allSources} />
      </Block>

      <Block title="Execução">
        <Row k="Termo" v={research.term} />
        {research.query !== research.term && <Row k="Consulta léxica" v={research.query} />}
        {research.settings.termScope && (
          <Row k="Escopo" v={SCOPE_LABELS[research.settings.termScope] ?? research.settings.termScope} />
        )}
        <Row k="Tipo de pesquisa" v={({ lexical: "Léxica", semantic: "Semântica", hybrid: "Híbrida" } as Record<string, string>)[research.settings.searchType] ?? "Híbrida"} />
        <Row k="Trechos por busca" v={research.settings.lexicalPerSource} tabular />
        <Row k="Modelo" v={llm?.models?.length ? [...new Set(llm.models)].join(", ") : research.settings.model} />
        <Row k="Raciocínio" v={llm?.efforts?.length ? [...new Set(llm.efforts)].join(", ") : research.settings.effort} />
        {llm && <Row k="Chamadas ao LLM" v={llm.cachedCalls ? `${llm.calls} (${llm.cachedCalls} do cache)` : llm.calls} tabular />}
        {llm && (llm.inputTokens || llm.outputTokens) ? (
          <Row k="Tokens" v={`${(llm.inputTokens ?? 0).toLocaleString("pt-BR")} entrada · ${(llm.outputTokens ?? 0).toLocaleString("pt-BR")} saída`} tabular />
        ) : null}
        {llm?.cost != null && <Row k="Custo estimado" v={usd(llm.cost)} tabular />}
        {llm?.promptsVersion && <Row k="Versão dos prompts" v={llm.promptsVersion} tabular />}
        {readingLine(r) && <Row k="Leitura da IA" v={readingLine(r)!} />}
        {total && <Row k="Duração" v={total} tabular />}
      </Block>
    </div>
  );
}

const BACKDROP_VARIANTS = {
  hidden: { opacity: 0 },
  visible: { opacity: 1, transition: { duration: 0.2 } },
  exit: (slow: boolean) => ({ opacity: 0, transition: { duration: drawerExitSpec(slow).backdropDuration } }),
};

const PANEL_VARIANTS = {
  hidden: { x: 360, y: 0, scale: 1, opacity: 0 },
  visible: { x: 0, y: 0, scale: 1, opacity: 1, transition: { duration: 0.26, ease: [0.22, 1, 0.36, 1] as const } },
  exit: (slow: boolean) => {
    const spec = drawerExitSpec(slow);
    return { ...spec.panel, transition: spec.panelTransition };
  },
};

/** Gaveta da direita: no modo fixado (tela larga) ocupa uma coluna; senão, sobrepõe o conteúdo. */
export function Drawer({
  research,
  graphState = null,
  open,
  pinned,
  canPin,
  onClose,
  onTogglePin,
  onCancel,
  onResume,
  resuming = false,
  autoClosing = false,
  slowExit = false,
  onInteract,
  allSources = [],
}: {
  allSources?: SourceInfo[];
  research: Research | null;
  graphState?: GraphWatchState;
  open: boolean;
  pinned: boolean;
  canPin: boolean;
  onClose: () => void;
  onTogglePin: () => void;
  onCancel: () => void;
  onResume?: () => void;
  resuming?: boolean;
  autoClosing?: boolean;
  slowExit?: boolean;
  onInteract?: () => void;
}) {
  const inFlow = pinned && canPin;

  useEffect(() => {
    if (!open || inFlow) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, inFlow, onClose]);

  const panel = (
    <>
      <div className="mb-3 flex items-center gap-1.5">
        <Activity size={14} className="text-clay" />
        <h2 className="flex-1 text-sm font-semibold">Painel da pesquisa</h2>
        {canPin && (
          <button
            type="button"
            onClick={onTogglePin}
            className="rounded-md p-1 text-muted transition-colors hover:bg-line/60 hover:text-ink"
            title={pinned ? "Desafixar (sobrepor o conteúdo)" : "Fixar ao lado do conteúdo"}
          >
            {pinned ? <PinOff size={14} /> : <Pin size={14} />}
          </button>
        )}
        <button
          type="button"
          onClick={onClose}
          className="rounded-md p-1 text-muted transition-colors hover:bg-line/60 hover:text-ink"
          title="Recolher (Esc)"
          aria-label="Recolher Painel da pesquisa"
        >
          <X size={15} />
        </button>
      </div>
      <Content
        research={research}
        graphState={graphState}
        onCancel={onCancel}
        onResume={onResume}
        resuming={resuming}
        autoClosing={autoClosing && !inFlow}
        allSources={allSources}
      />
    </>
  );

  if (inFlow) {
    return (
      <motion.aside
        initial={{ opacity: 0, x: 16 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
        onPointerDown={onInteract}
        className="h-full w-[340px] shrink-0 overflow-y-auto border-l border-line bg-paper px-4 pt-16 pb-6"
      >
        {panel}
      </motion.aside>
    );
  }

  return (
    <AnimatePresence custom={slowExit}>
      {open && (
        <>
          <motion.div
            key="drawer-backdrop"
            custom={slowExit}
            variants={BACKDROP_VARIANTS}
            initial="hidden"
            animate="visible"
            exit="exit"
            onClick={onClose}
            aria-hidden
            className="fixed inset-0 z-30 bg-ink/10 backdrop-blur-[1px]"
          />
          <motion.aside
            key="drawer"
            role="dialog"
            aria-label="Painel da pesquisa"
            custom={slowExit}
            variants={PANEL_VARIANTS}
            initial="hidden"
            animate="visible"
            exit="exit"
            onPointerDown={onInteract}
            onMouseEnter={onInteract}
            className="fixed top-0 right-0 z-40 h-full w-[min(350px,92vw)] overflow-y-auto border-l border-line bg-paper px-4 py-5 shadow-[-12px_0_40px_-20px_rgba(30,25,15,0.35)]"
          >
            {panel}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
