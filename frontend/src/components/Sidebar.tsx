import { AnimatePresence, motion } from "motion/react";
import { BookMarked, BookOpenCheck, BookOpenText, GitBranch, History, Layers, Loader2, MessageSquareText, Moon, Palette, PanelLeftClose, Plus, RotateCcw, Search, SlidersHorizontal, Sparkles, Sun, Trash2, TriangleAlert } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { summarizeTelemetry } from "../lib/telemetry";
import type { BotSessionSummary, HistoryItem, RuntimeMetrics } from "../lib/types";
import { titleCase } from "../lib/text";
import { cx } from "./ui";

function when(iso: string) {
  const d = new Date(iso);
  return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" }) +
    " · " + d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

export type SidebarTab = "pesquisas" | "ajustes" | "corpus" | "tec";
type HistoryFilter = "all" | "research" | "bot";

type ClearResult = { deleted: number; failed: number; running: number };

/** "Limpar histórico" no pé do painel, fora da rolagem da lista: confirmação na própria página (o window.confirm é descartado em alguns
 * navegadores embutidos) e o resultado logo abaixo. */
function ClearHistory({ onClear }: { onClear: () => Promise<ClearResult> }) {
  const [confirming, setConfirming] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const clear = async () => {
    setConfirming(false);
    try {
      const r = await onClear();
      setMsg(
        `${r.deleted} ${r.deleted === 1 ? "consulta apagada" : "consultas apagadas"}`
        + (r.failed ? ` · ${r.failed} em uso (feche o Word)` : "")
        + (r.running ? ` · ${r.running} em andamento mantida${r.running === 1 ? "" : "s"}` : ""),
      );
    } catch (e) {
      setMsg(`Falha ao limpar: ${(e as Error).message}`);
    }
  };
  return (
    <div className="space-y-1 px-3 py-1.5">
      {confirming ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-2 py-1.5 text-xs">
          <span className="text-[var(--tone-rose-fg)]">Apagar todo o histórico?</span>
          <button onClick={clear}
            className="rounded-lg bg-[var(--tone-rose-fg)] px-2 py-0.5 font-medium whitespace-nowrap text-white hover:opacity-90">
            Sim, apagar
          </button>
          <button onClick={() => setConfirming(false)} className="rounded-lg px-2 py-0.5 text-muted hover:text-ink">
            Cancelar
          </button>
        </div>
      ) : (
        <button
          onClick={() => { setMsg(null); setConfirming(true); }}
          title="Apagar todo o histórico salvo (pesquisas e conversas do BOT)"
          className="flex w-full items-center justify-center gap-1.5 rounded-xl py-1.5 text-xs whitespace-nowrap text-muted transition-colors hover:bg-[var(--tone-rose-bg)] hover:text-[var(--tone-rose-fg)]"
        >
          <Trash2 size={13} /> Limpar histórico
        </button>
      )}
      {msg && <p className="text-center text-[11px] text-muted">{msg}</p>}
    </div>
  );
}

export function Sidebar({
  tab,
  onTab,
  settingsPanel,
  items,
  activeId,
  onSelect,
  onNew,
  onDelete,
  onClearHistory,
  onCollapse,
  dark,
  onToggleDark,
  blue,
  onToggleStyle,
  serverOk,
  runtime,
  botEnabled,
  tecEnabled = false,
  botSessions = [],
  activeBotId,
  onSelectBot,
  onDeleteBot,
}: {
  tab: SidebarTab;
  onTab: (t: SidebarTab) => void;
  settingsPanel: ReactNode;
  items: HistoryItem[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
  onClearHistory?: () => Promise<ClearResult>;
  onCollapse: () => void;
  dark: boolean;
  onToggleDark: () => void;
  blue: boolean;
  onToggleStyle: () => void;
  serverOk: boolean | null;
  runtime?: RuntimeMetrics | null;
  botEnabled?: boolean;
  /** Catálogo Global TEC (ADR 0007): o ícone só aparece com `options.features.tec`. */
  tecEnabled?: boolean;
  botSessions?: BotSessionSummary[];
  activeBotId?: string | null;
  onSelectBot?: (id: string) => void;
  onDeleteBot?: (id: string) => void;
}) {
  const telemetry = summarizeTelemetry(runtime);
  const [filter, setFilter] = useState<HistoryFilter>("all");
  const openBots = useMemo(
    () => (botEnabled ? botSessions.filter((s) => s.mode === "open" || !s.researchIds.length) : []),
    [botEnabled, botSessions],
  );
  const unified = useMemo(() => {
    const resEntries = items.map((it) => ({
      kind: "research" as const,
      id: it.id,
      sortAt: it.createdAt,
      research: it,
    }));
    const botEntries = openBots.map((s) => ({
      kind: "bot" as const,
      id: s.id,
      sortAt: s.updatedAt || s.createdAt,
      bot: s,
    }));
    const merged = filter === "research" ? resEntries : filter === "bot" ? botEntries : [...resEntries, ...botEntries];
    return merged.sort((a, b) => b.sortAt.localeCompare(a.sortAt));
  }, [items, openBots, filter]);

  const activePrimaryTab = tab === "ajustes" ? "ajustes" : "pesquisas";

  return (
    <aside className="flex h-full w-full shrink-0 flex-col border-r border-line bg-sidebar">
      <div className="flex items-center gap-2.5 px-4 pt-4 pb-5">
        <div className="grid size-9 place-items-center rounded-xl bg-clay text-white shadow-sm">
          <BookOpenText size={19} />
        </div>
        <div className="leading-tight">
          <div className="font-serif text-[24px] leading-none font-semibold tracking-tight">Cosmovisão</div>
          <div className="mt-0.5 text-[11px] text-muted italic">Corpus Conscienciologicus</div>
        </div>
        <button onClick={onCollapse} className="ml-auto rounded-lg p-1.5 text-muted hover:bg-line/60 hover:text-ink" title="Recolher">
          <PanelLeftClose size={17} />
        </button>
      </div>

      <div className="px-3">
        <button
          onClick={onNew}
          className="flex w-full items-center justify-center gap-2.5 rounded-lg px-3 py-2 text-[15px] font-semibold text-ink transition-colors hover:bg-line/50 hover:text-clay"
        >
          <span className="grid size-6 shrink-0 place-items-center rounded-full bg-clay text-white">
            <Plus size={14} strokeWidth={2.25} />
          </span>
          Nova consulta
        </button>
      </div>

      <div className="mx-3 mt-4 flex rounded-xl border border-line bg-paper/70 p-0.5">
        {([
          { id: "pesquisas", label: "Histórico", icon: <History size={13} /> },
          { id: "ajustes", label: "Ajustes", icon: <SlidersHorizontal size={13} /> },
        ] as const).map((t) => (
          <button
            key={t.id}
            onClick={() => onTab(t.id)}
            className={cx(
              "relative flex flex-1 items-center justify-center gap-1.5 rounded-[10px] py-1.5 text-[12.5px] font-medium transition-colors",
              activePrimaryTab === t.id ? "text-ink" : "text-muted hover:text-ink",
            )}
          >
            {activePrimaryTab === t.id && (
              <motion.span layoutId="side-tab" className="absolute inset-0 rounded-[10px] bg-surface shadow-sm"
                transition={{ type: "spring", bounce: 0.15, duration: 0.35 }} />
            )}
            <span className="relative">{t.icon}</span>
            <span className="relative">{t.label}</span>
          </button>
        ))}
      </div>

      <div className="mt-3 flex-1 overflow-y-auto">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={tab}
            initial={{ opacity: 0, x: tab === "ajustes" ? 12 : -12 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: tab === "ajustes" ? -12 : 12 }}
            transition={{ duration: 0.18 }}
          >
            {tab === "ajustes" ? settingsPanel : tab === "corpus" ? (
              <div className="mx-3 rounded-2xl border border-line bg-surface p-3 text-xs leading-relaxed text-muted">
                <p className="font-medium text-ink">Mapa de Continuidade do Corpus</p>
                <p className="mt-1">Os parâmetros, limites e controles de reconstrução estão abertos no painel principal.</p>
                <button
                  type="button"
                  onClick={() => onTab("pesquisas")}
                  className="mt-2.5 w-full rounded-xl border border-line bg-paper px-2.5 py-1.5 font-medium text-ink hover:bg-line/50"
                >
                  Voltar ao histórico
                </button>
              </div>
            ) : tab === "tec" ? (
              <div className="mx-3 rounded-2xl border border-line bg-surface p-3 text-xs leading-relaxed text-muted">
                <p className="font-medium text-ink">Catálogo Global TEC</p>
                <p className="mt-1">Base sistêmica de técnicas agregada de todas as pesquisas concluídas, aberta no painel principal.</p>
                <button
                  type="button"
                  onClick={() => onTab("pesquisas")}
                  className="mt-2.5 w-full rounded-xl border border-line bg-paper px-2.5 py-1.5 font-medium text-ink hover:bg-line/50"
                >
                  Voltar ao histórico
                </button>
              </div>
            ) : (
            <nav className="px-2 pb-3">
              {botEnabled && openBots.length > 0 && (
                <div className="mx-2 mb-2 flex items-center gap-3.5 border-b border-line/60 text-[11.5px]" role="group" aria-label="Filtrar histórico">
                  {([
                    { id: "all", label: "Tudo" },
                    { id: "research", label: "Pesquisas" },
                    { id: "bot", label: `BOT (${openBots.length})` },
                  ] as const).map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      aria-pressed={filter === f.id}
                      onClick={() => setFilter(f.id)}
                      className={cx(
                        "-mb-px border-b-2 pb-1.5 transition-colors",
                        filter === f.id
                          ? "border-clay font-semibold text-ink"
                          : "border-transparent text-muted hover:text-ink",
                      )}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              )}
              <AnimatePresence initial={false}>
                {unified.map((entry) =>
                  entry.kind === "bot" ? (
                    <motion.div
                      key={`bot-${entry.id}`}
                      layout
                      initial={{ opacity: 0, y: -4 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, height: 0 }}
                      className={cx(
                        "group flex cursor-pointer items-center gap-2 rounded-xl px-2.5 py-2 transition-colors",
                        activeBotId === entry.id ? "bg-surface shadow-sm" : "hover:bg-line/50",
                      )}
                      onClick={() => onSelectBot?.(entry.id)}
                    >
                      <span title="BOT Ontológico" className={cx("shrink-0", activeBotId === entry.id ? "text-clay" : "text-muted")}>
                        <MessageSquareText size={13} />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[13px] font-medium">{entry.bot.title}</div>
                        <div className="truncate text-[11px] text-muted">
                          {when(entry.sortAt)} · {entry.bot.messageCount} {entry.bot.messageCount === 1 ? "msg" : "msgs"}
                        </div>
                      </div>
                      {onDeleteBot && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            onDeleteBot(entry.id);
                          }}
                          className="rounded-md p-1 text-muted opacity-0 transition-opacity group-hover:opacity-100 hover:text-[var(--tone-rose-fg)]"
                          title="Apagar conversa do BOT"
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </motion.div>
                  ) : (
                    <motion.div
                      key={entry.id}
                      layout
                      initial={{ opacity: 0, y: -4 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, height: 0 }}
                      className={cx(
                        "group flex cursor-pointer items-center gap-2 rounded-xl px-2.5 py-2 transition-colors",
                        activeId === entry.id ? "bg-surface shadow-sm" : "hover:bg-line/50",
                      )}
                      onClick={() => onSelect(entry.id)}
                    >
                      <span
                        title={entry.research.researchMode === "corpus" ? "Busca Corpus" : "Deep Research"}
                        className={cx("shrink-0", activeId === entry.id ? "text-clay" : "text-muted")}
                      >
                        {entry.research.researchMode === "corpus" ? <Search size={13} /> : <Sparkles size={13} />}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          {entry.research.status === "running" && <Loader2 size={12} className="shrink-0 animate-spin text-clay" />}
                          {entry.research.status === "error" && entry.research.interrupted && (
                            <span title="Interrompida com checkpoint salvo — clique para retomar" className="shrink-0 text-[var(--tone-amber-fg)]">
                              <RotateCcw size={12} />
                            </span>
                          )}
                          {entry.research.status === "error" && !entry.research.interrupted && <TriangleAlert size={12} className="shrink-0 text-[var(--tone-rose-fg)]" />}
                          <span className="truncate text-[13px] font-medium">{titleCase(entry.research.term)}</span>
                        </div>
                        <div className="truncate text-[11px] text-muted">
                          {when(entry.research.createdAt)}
                          {entry.research.archived && " · arquivo"}
                          {entry.research.totalFound != null && ` · ${entry.research.totalFound} achados`}
                          {entry.research.interrupted && " · checkpoint"}
                        </div>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onDelete(entry.id);
                        }}
                        className="rounded-md p-1 text-muted opacity-0 transition-opacity group-hover:opacity-100 hover:text-[var(--tone-rose-fg)]"
                        title={entry.research.status === "running" ? "Cancelar" : "Excluir"}
                      >
                        <Trash2 size={14} />
                      </button>
                    </motion.div>
                  ),
                )}
              </AnimatePresence>
              {!unified.length && <p className="px-3 py-2 text-xs text-muted">Nenhuma consulta ainda.</p>}
            </nav>
            )}
          </motion.div>
        </AnimatePresence>
      </div>

      {tab === "pesquisas" && onClearHistory && (items.length > 0 || openBots.length > 0) && <ClearHistory onClear={onClearHistory} />}

      <div className="border-t border-line px-3.5 pt-2.5 pb-2.5 text-[11.5px] text-muted">
        <div
          className="flex items-center gap-2"
          title={telemetry?.tooltip}
        >
          <span
            className={cx(
              "size-2 shrink-0 rounded-full",
              serverOk == null ? "bg-line-strong" : serverOk ? "bg-[var(--tone-sage-fg)]" : "bg-[var(--tone-rose-fg)]",
            )}
          />
          <span className="truncate">
            {serverOk == null ? "Verificando servidor…" : serverOk ? "MainServer conectado" : "MainServer indisponível"}
          </span>
          <span title="Versão do código" className="ml-auto shrink-0 text-[10.5px] text-muted/80 tabular-nums">
            v{__APP_VERSION__}
          </span>
        </div>
        {telemetry?.busy && (
          <div className="mt-1 truncate text-[10px] font-medium text-clay tabular-nums" title={telemetry.tooltip}>
            {telemetry.line}
          </div>
        )}
        <div className="mt-2 flex items-center justify-between border-t border-line/60 pt-1.5">
          <div className="flex items-center gap-0.5">
            <button
              type="button"
              onClick={() => onTab(tab === "corpus" ? "pesquisas" : "corpus")}
              aria-pressed={tab === "corpus"}
              className={cx(
                "rounded-lg p-1.5 transition-colors hover:bg-line/60 hover:text-ink",
                tab === "corpus" && "bg-clay-soft text-clay",
              )}
              title="Mapa de Continuidade do Corpus"
              aria-label="Mapa de Continuidade do Corpus"
            >
              <GitBranch size={14} />
            </button>
            {tecEnabled && <button
              type="button"
              onClick={() => onTab(tab === "tec" ? "pesquisas" : "tec")}
              aria-pressed={tab === "tec"}
              className={cx(
                "rounded-lg p-1.5 transition-colors hover:bg-line/60 hover:text-ink",
                tab === "tec" && "bg-clay-soft text-clay",
              )}
              title="Catálogo Global TEC — Base Sistêmica de Técnicas"
              aria-label="Catálogo Global TEC"
            >
              <BookOpenCheck size={14} />
            </button>}
            <a
              href="/anatomia/index.html"
              target="_blank"
              rel="noopener"
              className="rounded-lg p-1.5 transition-colors hover:bg-line/60 hover:text-ink"
              title="Anatomia da pesquisa: as etapas por dentro"
              aria-label="Anatomia da pesquisa"
            >
              <Layers size={14} />
            </a>
            <a
              href="http://127.0.0.1:8030/#/overview"
              target="_blank"
              rel="noopener noreferrer"
              className="rounded-lg p-1.5 transition-colors hover:bg-line/60 hover:text-ink"
              title="Abrir Glossário (nova aba)"
              aria-label="Abrir Glossário (nova aba)"
            >
              <BookMarked size={14} aria-hidden="true" />
            </a>
          </div>
          <div className="flex items-center gap-0.5">
            <button
              onClick={onToggleStyle}
              className={cx("rounded-lg p-1.5 transition-colors hover:bg-line/60 hover:text-ink", blue && "text-clay")}
              title={blue ? "Style: azul (clique para o padrão)" : "Style: padrão (clique para o azul)"}
              aria-label="Style"
              aria-pressed={blue}
            >
              <Palette size={14} />
            </button>
            <button
              onClick={onToggleDark}
              className="rounded-lg p-1.5 transition-colors hover:bg-line/60 hover:text-ink"
              title={dark ? "Alternar para tema claro" : "Alternar para tema escuro"}
              aria-label="Tema"
            >
              {dark ? <Sun size={14} /> : <Moon size={14} />}
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
}
