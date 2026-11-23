import { AnimatePresence, motion } from "motion/react";
import { Activity, BookOpen, Database, Loader2, Pin, PinOff, RefreshCw, TriangleAlert, X } from "lucide-react";
import type { ReactNode } from "react";
import { shortSourceLabel } from "../../lib/config";
import type { BotMessage, BotSession, BotStyle, Citation, SourceOption } from "../../lib/types";
import { cx } from "../ui";

const STYLE_LABEL: Record<BotStyle, string> = {
  analitico: "Analítico",
  enciclopedico: "Enciclopédico",
  autopesquisa: "Autopesquisa",
};

const ROUTE_LABEL: Record<string, string> = {
  followup: "Acompanhamento (sem nova busca)",
  simples: "Via rápida",
  analitica: "Mini-Funil v2",
  pesquisa: "Base salva",
};

const usd = (v: number) =>
  v.toLocaleString("pt-BR", { style: "currency", currency: "USD", minimumFractionDigits: v < 1 ? 4 : 2 });

function Block({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line/70 bg-surface/60 p-3">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <h3 className="text-[10.5px] font-bold tracking-wide text-muted uppercase">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  );
}

/** Botão flutuante padronizado no canto superior direito (logo abaixo da ViewToolbar), idêntico ao DrawerTrigger. */
export function BotDrawerTrigger({
  busy,
  status,
  lowCoverage,
  onClick,
}: {
  busy: boolean;
  status: string;
  lowCoverage: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cx(
        "fixed top-[3.6rem] right-4 z-30 flex items-center gap-2 rounded-xl border border-line bg-surface/92 text-muted shadow-[0_4px_16px_-8px_rgba(30,25,15,0.25)] backdrop-blur-md transition-all hover:border-[var(--line-strong)] hover:text-ink",
        busy ? "px-2.5 py-1.5 text-xs" : "p-2",
      )}
      title="Painel do BOT: escopo, Mini-Funil, Ontologia Viva e citações"
      aria-label="Abrir Painel do BOT"
    >
      {busy ? (
        <>
          <Loader2 size={14} className="shrink-0 animate-spin text-clay" />
          <span className="max-w-[11rem] truncate font-medium text-ink">
            {status || "Consultando…"}
          </span>
        </>
      ) : (
        <>
          <Activity size={16} />
          {lowCoverage && (
            <span className="rounded-md bg-[var(--tone-amber-bg)] px-1 text-[10.5px] font-semibold text-[var(--tone-amber-fg)]">
              !
            </span>
          )}
        </>
      )}
    </button>
  );
}

export function BotDrawer({
  open,
  pinned,
  canPin,
  onClose,
  onTogglePin,
  busy,
  status,
  session,
  style,
  sources,
  allSources,
  citations,
  ontoStats,
  rebuildingOnto,
  onRebuildOnto,
  onPickCitation,
}: {
  open: boolean;
  pinned: boolean;
  canPin: boolean;
  onClose: () => void;
  onTogglePin: () => void;
  busy: boolean;
  status: string;
  session: BotSession | null;
  style: BotStyle;
  sources: string[];
  allSources: SourceOption[];
  citations: Citation[];
  ontoStats: { concepts: number; assertions: number; edges: number; eligible?: number } | null;
  rebuildingOnto: boolean;
  onRebuildOnto: () => void;
  onPickCitation: (id: string) => void;
}) {
  const lastAssistant: BotMessage | null =
    [...(session?.messages ?? [])].reverse().find((m) => m.role === "assistant") ?? null;
  const activeSources = lastAssistant?.sourcesUsed?.length ? lastAssistant.sourcesUsed : sources;
  const sourceLabels = activeSources.map((id) => {
    const found = allSources.find((s) => s.indexId === id);
    return found ? shortSourceLabel(found.label) : id.toUpperCase();
  });

  const body = (
    <div className="flex h-full flex-col bg-sidebar text-ink">
      <div className="flex items-center gap-2 border-b border-line px-4 py-3">
        <Activity size={15} className="shrink-0 text-clay" />
        <h2 className="font-serif text-[15px] font-semibold">Painel do BOT</h2>
        <div className="ml-auto flex items-center gap-1">
          {canPin && (
            <button
              type="button"
              onClick={onTogglePin}
              title={pinned ? "Desafixar painel" : "Fixar painel lateral"}
              aria-label={pinned ? "Desafixar painel" : "Fixar painel"}
              className={cx("rounded-lg p-1.5 text-muted hover:bg-line/60 hover:text-ink", pinned && "bg-clay-soft text-clay")}
            >
              {pinned ? <PinOff size={14} /> : <Pin size={14} />}
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            title="Fechar painel"
            aria-label="Fechar painel do BOT"
            className="rounded-lg p-1.5 text-muted hover:bg-line/60 hover:text-ink"
          >
            <X size={15} />
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3.5 text-xs">
        {busy && (
          <div className="flex items-center gap-2 rounded-xl border border-clay/30 bg-clay-soft/60 px-3 py-2 text-clay">
            <Loader2 size={14} className="shrink-0 animate-spin" />
            <span className="font-medium">{status || "Consultando o corpus…"}</span>
          </div>
        )}

        <Block title="Escopo & Sessão" aside={session && session.totalCost > 0 ? <span className="tabular-nums text-muted">{usd(session.totalCost)}</span> : null}>
          <div className="space-y-2 text-[11.5px]">
            <div className="flex items-center justify-between gap-2">
              <span className="text-muted">Estilo ativo</span>
              <span className="font-medium text-ink">{STYLE_LABEL[style]}</span>
            </div>
            {lastAssistant?.model && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">Modelo</span>
                <span className="font-medium text-ink">{lastAssistant.model}</span>
              </div>
            )}
            <div>
              <div className="mb-1 text-muted">Obras no escopo ({sourceLabels.length || "todas"})</div>
              <div className="flex flex-wrap gap-1">
                {sourceLabels.length ? sourceLabels.map((lbl) => (
                  <span key={lbl} className="rounded-full border border-line bg-paper px-2 py-0.5 text-[10.5px] text-ink-soft">
                    {lbl}
                  </span>
                )) : (
                  <span className="text-muted">Todas as obras ativas</span>
                )}
              </div>
            </div>
          </div>
        </Block>

        <Block
          title="Ontologia Viva"
          aside={
            <button
              type="button"
              disabled={rebuildingOnto}
              onClick={onRebuildOnto}
              title="Reindexar pesquisas concluídas na Ontologia Viva"
              className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[10.5px] text-clay hover:bg-clay-soft disabled:opacity-50"
            >
              <RefreshCw size={11} className={rebuildingOnto ? "animate-spin" : ""} /> Reindexar
            </button>
          }
        >
          <div className="flex items-center gap-2 text-[11.5px] text-ink-soft">
            <Database size={13} className="shrink-0 text-clay/80" />
            {ontoStats ? (
              <span>
                <strong>{ontoStats.concepts}</strong> acepções indexadas · <strong>{ontoStats.eligible ?? 0}</strong> afirmações elegíveis ·{" "}
                <strong>{ontoStats.edges}</strong> relações candidatas
              </span>
            ) : (
              <span className="text-muted">Carregando estatísticas…</span>
            )}
          </div>
        </Block>

        {lastAssistant && (
          <Block
            title="Último Turno (Mini-Funil)"
            aside={lastAssistant.ms ? <span className="tabular-nums text-muted">{(lastAssistant.ms / 1000).toFixed(1)}s</span> : null}
          >
            <div className="space-y-2 text-[11.5px]">
              {lastAssistant.lowCoverage && (
                <div className="flex items-start gap-1.5 rounded-lg border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] p-2 text-[11px] text-[var(--tone-amber-fg)]">
                  <TriangleAlert size={13} className="mt-0.5 shrink-0" />
                  <span>Baixa cobertura no escopo selecionado ({lastAssistant.retrievedCount ?? 0} trechos).</span>
                </div>
              )}
              {lastAssistant.route && (
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted">Rota</span>
                  <span className="rounded-full bg-clay-soft px-2 py-0.5 font-medium text-clay">
                    {ROUTE_LABEL[lastAssistant.route] ?? lastAssistant.route}
                  </span>
                </div>
              )}
              {lastAssistant.concepts && lastAssistant.concepts.length > 0 && (
                <div>
                  <div className="mb-1 text-muted">Conceitos lidos pela IA</div>
                  <div className="flex flex-wrap gap-1">
                    {lastAssistant.concepts.map((c) => (
                      <span key={c} className="rounded-full border border-clay/30 bg-clay-soft/50 px-2 py-0.5 text-[10.5px] font-medium text-clay">
                        {c}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              <div className="grid grid-cols-2 gap-1.5 pt-0.5">
                <div className="rounded-lg bg-paper px-2.5 py-1.5">
                  <div className="text-[10px] text-muted">Trechos aprovados</div>
                  <div className="font-semibold text-ink tabular-nums">
                    {lastAssistant.retrievedCount ?? 0}
                    {lastAssistant.candidatesBeforeFilter ? (
                      <span className="font-normal text-muted"> / {lastAssistant.candidatesBeforeFilter}</span>
                    ) : null}
                  </div>
                </div>
                <div className="rounded-lg bg-paper px-2.5 py-1.5">
                  <div className="text-[10px] text-muted">Continuidade</div>
                  <div className="font-semibold text-ink tabular-nums">
                    {lastAssistant.continuityExpanded ?? 0} {(lastAssistant.continuityExpanded ?? 0) === 1 ? "cadeia" : "cadeias"}
                  </div>
                </div>
                <div className="rounded-lg bg-paper px-2.5 py-1.5">
                  <div className="text-[10px] text-muted">Citações [T#]</div>
                  <div className="font-semibold text-ink tabular-nums">
                    {lastAssistant.citations?.length ?? 0}
                    {lastAssistant.removedCitations ? (
                      <span className="font-normal text-[var(--tone-rose-fg)]"> (-{lastAssistant.removedCitations})</span>
                    ) : null}
                  </div>
                </div>
                <div className="rounded-lg bg-paper px-2.5 py-1.5">
                  <div className="text-[10px] text-muted">Custo do turno</div>
                  <div className="font-semibold text-ink tabular-nums">
                    {lastAssistant.costUsd != null ? usd(lastAssistant.costUsd) : "—"}
                  </div>
                </div>
              </div>
            </div>
          </Block>
        )}

        {citations.length > 0 && (
          <Block title={`Citações na Conversa (${citations.length})`}>
            <div className="max-h-64 space-y-1 overflow-y-auto pr-0.5">
              {citations.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => onPickCitation(c.id)}
                  className="flex w-full items-start gap-2 rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-paper"
                >
                  <span className="shrink-0 rounded bg-clay-soft px-1.5 py-0.5 font-mono text-[10.5px] font-semibold text-clay">
                    {c.id}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-[11px] text-ink-soft">
                    <strong className="font-medium text-ink">{c.source}</strong>
                    {c.title ? ` · ${c.title}` : ""}
                  </span>
                </button>
              ))}
            </div>
          </Block>
        )}

        {!lastAssistant && citations.length === 0 && (
          <div className="flex items-start gap-2 rounded-xl border border-line/60 bg-surface/50 p-3 text-[11.5px] text-muted">
            <BookOpen size={14} className="mt-0.5 shrink-0 text-clay/70" />
            <span>Envie uma pergunta para ver aqui os conceitos extraídos, a continuidade expandida e as citações verificadas.</span>
          </div>
        )}
      </div>
    </div>
  );

  if (pinned && open && canPin) {
    return (
      <aside className="h-full w-[340px] shrink-0 border-l border-line">
        {body}
      </aside>
    );
  }

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            onClick={onClose}
            className="fixed inset-0 z-40 bg-ink/15 backdrop-blur-[1px]"
          />
          <motion.aside
            initial={{ x: 360, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 360, opacity: 0 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            className="fixed top-0 right-0 z-50 h-full w-[340px] max-w-[92vw] border-l border-line shadow-2xl"
          >
            {body}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
