import { AnimatePresence, motion } from "motion/react";
import { ArrowUp, BookOpen, Check, Columns2, Copy, Download, Layers, Loader2, MessageSquareText, Plus, RotateCcw, SlidersHorizontal, Sparkles, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { api } from "../../lib/api";
import { CitationsProvider } from "../../lib/citations";
import { titleCase } from "../../lib/text";
import type { BotJudgeResult, BotSession, BotSettings, BotStyle, Citation, HistoryItem, SourceOption } from "../../lib/types";
import { CitationPane } from "../CitationPane";
import { cx, Markdown } from "../ui";
import { DEFAULT_TYPO, type Typography } from "../ViewToolbar";
import { BotAnswerReport } from "./BotAnswerReport";
import { BotComparePane, type CompareTurn } from "./BotComparePane";
import { BotDrawer, BotDrawerTrigger } from "./BotDrawer";
import { DEFAULT_BOT_SETTINGS } from "./BotSettingsPanel";
import { EditorialReport } from "./EditorialReport";

const STYLES: { id: BotStyle; label: string; hint: string }[] = [
  { id: "analitico", label: "Analítico", hint: "Articula trechos [T#] e separa análise das citações literais" },
  { id: "enciclopedico", label: "Enciclopédico", hint: "Máxima fidelidade terminológica, sem extrapolações" },
  { id: "autopesquisa", label: "Autopesquisa", hint: "Fundamenta nos trechos e propõe perguntas diagnósticas" },
];

const EFFORT_LABELS: Record<string, string> = {
  none: "nenhum",
  low: "baixo",
  medium: "médio",
  high: "alto",
};

const ROUTE_LABEL: Record<string, string> = {
  followup: "acompanhamento",
  simples: "via rápida",
  analitica: "Mini-Funil",
  pesquisa: "base salva",
};

const STARTERS = [
  "O que é pen na Conscienciologia?",
  "Qual a diferença entre acoplamento energético e assédio interconsciencial?",
  "Que critérios e técnicas o corpus aponta para qualificar a tenepes?",
];

export function OpenBotView({
  sources,
  allSources = [],
  models = [],
  botSettings = DEFAULT_BOT_SETTINGS,
  onBotSettings,
  onOpenSettings,
  history,
  typo = DEFAULT_TYPO,
  widthClass = "max-w-5xl",
  canPin = false,
  sessionId,
  initialQuestion,
  onInitialQuestionConsumed,
  onSessionChange,
  onDeepResearch,
  onBack,
}: {
  sources: string[];
  allSources?: SourceOption[];
  models?: string[];
  botSettings?: BotSettings;
  onBotSettings?: (next: BotSettings) => void;
  onOpenSettings?: () => void;
  history: HistoryItem[];
  typo?: Typography;
  widthClass?: string;
  canPin?: boolean;
  sessionId?: string | null;
  initialQuestion?: string | null;
  onInitialQuestionConsumed?: () => void;
  onSessionChange?: (id: string | null) => void;
  onDeepResearch: (term: string) => void;
  onBack: () => void;
}) {
  const [session, setSession] = useState<BotSession | null>(null);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [citeOpen, setCiteOpen] = useState<string | null>(null);
  const [attachedIds, setAttachedIds] = useState<string[]>([]);
  const [localStyle, setLocalStyle] = useState<BotStyle>(botSettings.style);
  const [localCompareOpen, setLocalCompareOpen] = useState(botSettings.compareEnabled);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const [flippedCards, setFlippedCards] = useState<Record<string, boolean>>({});
  const toggleFlip = (cardKey: string) =>
    setFlippedCards((cur) => ({ ...cur, [cardKey]: !cur[cardKey] }));
  const [ontoStats, setOntoStats] = useState<{ concepts: number; assertions: number; edges: number; eligible?: number } | null>(null);
  const [rebuildingOnto, setRebuildingOnto] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerPinned, setDrawerPinned] = useState(false);
  const [compareTurns, setCompareTurns] = useState<CompareTurn[]>([]);
  const [compareBusy, setCompareBusy] = useState(false);
  const [comparePending, setComparePending] = useState<string | null>(null);
  const [judgeBusy, setJudgeBusy] = useState(false);
  const [judgeResult, setJudgeResult] = useState<BotJudgeResult | null>(null);
  const [judgeError, setJudgeError] = useState<string | null>(null);

  const style: BotStyle = onBotSettings ? botSettings.style : localStyle;
  const setStyle = useCallback((next: BotStyle) => {
    if (onBotSettings) onBotSettings({ ...botSettings, style: next });
    else setLocalStyle(next);
  }, [onBotSettings, botSettings]);
  const setStyleRef = useRef(setStyle);
  useEffect(() => { setStyleRef.current = setStyle; }, [setStyle]);

  const compareOpen = onBotSettings ? botSettings.compareEnabled : localCompareOpen;
  const setCompareOpen = useCallback((next: boolean) => {
    if (onBotSettings) onBotSettings({ ...botSettings, compareEnabled: next });
    else setLocalCompareOpen(next);
  }, [onBotSettings, botSettings]);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const compareAbortRef = useRef<AbortController | null>(null);
  const sentInitialRef = useRef<string | null>(null);
  const loggedKeysRef = useRef<Set<string>>(new Set());

  useEffect(() => () => {
    abortRef.current?.abort();
    compareAbortRef.current?.abort();
  }, []);

  const doneHistory = useMemo(
    () => history.filter((h) => h.status === "done" && !h.archived).slice(0, 12),
    [history],
  );

  useEffect(() => {
    let live = true;
    api.botOntologyStats().then((s) => { if (live) setOntoStats(s); }).catch(() => undefined);
    return () => { live = false; };
  }, []);

  // Carrega a conversa selecionada pela barra lateral
  useEffect(() => {
    if (!sessionId || session?.id === sessionId) return;
    abortRef.current?.abort();
    compareAbortRef.current?.abort();
    setCompareTurns([]);
    setJudgeResult(null);
    setJudgeError(null);
    let live = true;
    api.botGetSession(sessionId)
      .then((loaded) => {
        if (!live) return;
        setSession(loaded.session);
        setStyleRef.current(loaded.session.style);
        setAttachedIds(loaded.session.researchIds ?? []);
        setCitations(loaded.citations);
        setCiteOpen(null);
        setError(null);
      })
      .catch((e: Error) => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [sessionId, session?.id]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [session?.messages.length, busy]);

  const toggleAttach = (id: string) => {
    if (session && session.messages.length > 0) return;
    setAttachedIds((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : cur.length < 5 ? [...cur, id] : cur));
  };

  const ensureSession = useCallback(async (): Promise<BotSession> => {
    if (session) return session;
    const created = await api.botCreateSession(
      attachedIds,
      style,
      botSettings.model,
      botSettings.effort,
      { mode: "open", sources },
    );
    setSession(created.session);
    onSessionChange?.(created.session.id);
    return created.session;
  }, [session, attachedIds, style, botSettings.model, botSettings.effort, sources, onSessionChange]);

  const runCompare = useCallback(async (q: string) => {
    compareAbortRef.current?.abort();
    const ctrl = new AbortController();
    compareAbortRef.current = ctrl;
    setCompareBusy(true);
    setComparePending(q);
    setJudgeResult(null);
    setJudgeError(null);
    try {
      const hist = compareTurns.flatMap((t) =>
        t.result
          ? [{ role: "user" as const, content: t.question }, { role: "assistant" as const, content: t.result.content }]
          : [],
      );
      const res = await api.botCompare({
        question: q,
        history: hist,
        model: botSettings.compareModel,
        effort: botSettings.compareEffort,
        vectorStore: botSettings.compareVectorStore,
        vectorMaxResults: botSettings.compareVectorMaxResults ?? 24,
      }, ctrl.signal);
      setCompareTurns((cur) => [...cur, { question: q, result: res }]);
    } catch (e) {
      if ((e as Error).name !== "AbortError") {
        setCompareTurns((cur) => [...cur, { question: q, error: (e as Error).message }]);
      }
    } finally {
      if (compareAbortRef.current === ctrl) compareAbortRef.current = null;
      setCompareBusy(false);
      setComparePending(null);
    }
  }, [compareTurns, botSettings.compareModel, botSettings.compareEffort, botSettings.compareVectorStore, botSettings.compareVectorMaxResults]);

  const send = useCallback(async (rawQuestion?: string) => {
    const q = (rawQuestion ?? input).trim();
    if (!q || busy) return;
    setError(null);
    setBusy(true);
    setPendingQuestion(q);
    setJudgeResult(null);
    setJudgeError(null);
    setStatus("Consultando o corpus…");
    if (!rawQuestion) setInput("");
    if (compareOpen) {
      void runCompare(q);
    }
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const active = await ensureSession();
      const res = await api.botSendMessage(active.id, q, {
        style,
        model: botSettings.model,
        effort: botSettings.effort,
        lexLimit: botSettings.lexLimit,
        semLimit: botSettings.semLimit,
        candidateBudget: botSettings.candidateBudget,
        resultLimit: botSettings.resultLimit,
        minRelevance: botSettings.minRelevance,
        onStatus: setStatus,
        signal: ctrl.signal,
      });
      setSession(res.session);
      setCitations(res.citations);
      onSessionChange?.(res.session.id);
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
    } finally {
      setBusy(false);
      setPendingQuestion(null);
      setStatus("");
      abortRef.current = null;
    }
  }, [input, busy, ensureSession, style, botSettings.model, botSettings.effort, botSettings.candidateBudget, botSettings.lexLimit, botSettings.minRelevance, botSettings.resultLimit, botSettings.semLimit, onSessionChange, compareOpen, runCompare]);

  // Se o usuário digitou direto no Composer da Home em modo BOT, envia automaticamente ao abrir (seguro com StrictMode)
  useEffect(() => {
    const q = initialQuestion?.trim();
    if (!q || sentInitialRef.current === q) return;
    const timer = window.setTimeout(() => {
      if (sentInitialRef.current === q) return;
      sentInitialRef.current = q;
      onInitialQuestionConsumed?.();
      void send(q);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [initialQuestion, onInitialQuestionConsumed, send]);

  const startNew = () => {
    if (busy) return;
    sentInitialRef.current = null;
    setSession(null);
    setCitations([]);
    setCiteOpen(null);
    setError(null);
    setCompareTurns([]);
    setJudgeResult(null);
    setJudgeError(null);
    onSessionChange?.(null);
  };

  const removeChat = async (id: string) => {
    if (busy) return;
    try {
      await api.botDeleteSession(id);
      setSession(null);
      setCitations([]);
      setCiteOpen(null);
      onSessionChange?.(null);
      onBack();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const copyMessage = (text: string, idx: number) => {
    void navigator.clipboard?.writeText(text);
    setCopiedIdx(idx);
    setTimeout(() => setCopiedIdx((cur) => (cur === idx ? null : cur)), 1500);
  };

  const activeCite = useMemo(() => citations.find((c) => c.id === citeOpen) ?? null, [citations, citeOpen]);
  const messages = session?.messages ?? [];
  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant") ?? null;
  const lastUserMsg = [...messages].reverse().find((m) => m.role === "user") ?? null;
  const lastCompareTurn = [...compareTurns].reverse().find((t) => Boolean(t.result)) ?? null;
  const canCompareLast = Boolean(lastUserMsg?.content) && !compareBusy;
  const canJudge = Boolean(lastUserMsg?.content && lastAssistant?.content && lastCompareTurn?.result) && !busy && !compareBusy;

  // Grava automaticamente no LOG JSONL quando o switch de LOG estiver ativo nos Ajustes do BOT
  useEffect(() => {
    if (!botSettings.logEnabled || !canJudge || !lastUserMsg?.content || !lastAssistant?.content || !lastCompareTurn?.result) return;
    const key = `${lastUserMsg.content}|${lastAssistant.at}|${lastCompareTurn.result.ms}|${judgeResult ? judgeResult.ms : "nojudge"}`;
    if (loggedKeysRef.current.has(key)) return;
    loggedKeysRef.current.add(key);
    void api.botBenchmarkLog({
      origin: "manual",
      question: lastUserMsg.content,
      style,
      sources,
      bot: {
        answer: lastAssistant.content,
        route: lastAssistant.route,
        concepts: lastAssistant.concepts ?? [],
        retrievedCount: lastAssistant.retrievedCount ?? 0,
        candidatesBeforeFilter: lastAssistant.candidatesBeforeFilter ?? 0,
        continuityExpanded: lastAssistant.continuityExpanded ?? 0,
        citationsCount: lastAssistant.citations?.length ?? 0,
        removedCitations: lastAssistant.removedCitations ?? 0,
        lowCoverage: Boolean(lastAssistant.lowCoverage),
        model: lastAssistant.model,
        effort: lastAssistant.effort,
        ms: lastAssistant.ms ?? 0,
        costUsd: lastAssistant.costUsd ?? 0,
      },
      standard: {
        answer: lastCompareTurn.result.content,
        model: lastCompareTurn.result.model,
        effort: lastCompareTurn.result.effort,
        vectorStore: lastCompareTurn.result.vectorStore,
        fileSearches: lastCompareTurn.result.fileSearches,
        ms: lastCompareTurn.result.ms,
        costUsd: lastCompareTurn.result.costUsd,
      },
      judge: judgeResult
        ? {
            content: judgeResult.content,
            model: judgeResult.model,
            effort: judgeResult.effort,
            ms: judgeResult.ms,
            costUsd: judgeResult.costUsd,
          }
        : null,
    }).catch(() => undefined);
  }, [botSettings.logEnabled, canJudge, lastUserMsg, lastAssistant, lastCompareTurn, judgeResult, style, sources]);

  const runJudge = async () => {
    if (!lastUserMsg?.content || !lastAssistant?.content || !lastCompareTurn?.result || judgeBusy) return;
    setJudgeBusy(true);
    setJudgeError(null);
    try {
      const res = await api.botJudge({
        question: lastUserMsg.content,
        botAnswer: lastAssistant.content,
        standardAnswer: lastCompareTurn.result.content,
        botMeta: {
          route: lastAssistant.route,
          concepts: lastAssistant.concepts,
          retrievedCount: lastAssistant.retrievedCount,
          citationsCount: lastAssistant.citations?.length ?? 0,
          sourcesUsed: lastAssistant.sourcesUsed,
        },
        standardMeta: {
          model: lastCompareTurn.result.model,
          effort: lastCompareTurn.result.effort,
          vectorStore: lastCompareTurn.result.vectorStore,
          fileSearches: lastCompareTurn.result.fileSearches,
        },
        model: botSettings.model,
        effort: botSettings.effort,
      });
      setJudgeResult(res);
    } catch (e) {
      setJudgeError((e as Error).message);
    } finally {
      setJudgeBusy(false);
    }
  };
  const rebuildOnto = async () => {
    setRebuildingOnto(true);
    try {
      const r = await api.botOntologyRebuild();
      setOntoStats(r.stats);
    } finally {
      setRebuildingOnto(false);
    }
  };
  const typoStyle = {
    zoom: typo.fontScale,
    ["--prose-lh" as string]: typo.lineHeight,
    ["--prose-pgap" as string]: typo.paraSpacing,
  } as CSSProperties;

  return (
    <CitationsProvider items={citations} onOpen={setCiteOpen} active={citeOpen}>
      <div className="flex h-full w-full">
        <div className={cx("mx-auto flex h-full w-full gap-6 px-6 pt-14 pb-6 transition-[max-width] duration-300 lg:px-10", widthClass)}>
          <div className="flex min-w-0 flex-1 flex-col">
            {/* Cabeçalho editorial no padrão do ResultsHeader */}
            <header className="mb-5 flex flex-wrap items-end justify-between gap-3 border-b border-line/80 pb-4">
              <div className="min-w-0 flex-1">
                <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold tracking-wider text-clay uppercase">
                  <MessageSquareText size={13} />
                  <span>BOT Ontológico</span>
                </div>
                <h1 className="truncate font-serif text-3xl font-semibold tracking-tight text-ink">
                  {session?.title && session.title !== "Conversa aberta" ? session.title : "Conversa com o Corpus"}
                </h1>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setCompareOpen(!compareOpen)}
                  aria-pressed={compareOpen}
                  title="Comparar lado a lado com a Responses API padrão (sincronizado com Ajustes)"
                  className={cx(
                    "inline-flex items-center gap-1 rounded-xl border px-2.5 py-1.5 text-xs font-medium transition-colors",
                    compareOpen
                      ? "border-[var(--tone-indigo-bd)] bg-[var(--tone-indigo-bg)] text-[var(--tone-indigo-fg)]"
                      : "border-line bg-surface text-ink-soft hover:border-clay/40 hover:text-clay",
                  )}
                >
                  <Columns2 size={13} /> Comparar
                </button>
                <button
                  type="button"
                  onClick={startNew}
                  disabled={busy}
                  className="inline-flex items-center gap-1 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-soft transition-colors hover:border-clay/40 hover:text-clay disabled:opacity-50"
                >
                  <Plus size={13} /> Nova
                </button>
                {session && messages.length > 0 && (
                  <a
                    href={api.botDocxUrl(session.id)}
                    title="Exportar conversa para Word (.docx)"
                    className="inline-flex items-center gap-1 rounded-xl bg-clay px-3 py-1.5 text-xs font-medium text-white shadow-xs transition hover:brightness-105"
                  >
                    <Download size={12} /> .docx
                  </a>
                )}
                {session && (
                  <button
                    type="button"
                    onClick={() => void removeChat(session.id)}
                    disabled={busy}
                    title="Apagar conversa"
                    className="rounded-xl border border-line bg-surface p-1.5 text-muted hover:text-[var(--tone-rose-fg)] disabled:opacity-50"
                  >
                    <Trash2 size={14} />
                  </button>
                )}
              </div>
            </header>

            {/* Barra de acesso rápido aos parâmetros imediatos do BOT */}
            <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-line/80 bg-surface/85 px-4 py-2 text-[11.5px] text-muted">
              <div className="inline-flex items-center gap-1.5">
                <span>Estilo</span>
                <div role="group" aria-label="Estilo de resposta" className="inline-flex rounded-lg border border-line bg-paper p-0.5">
                  {STYLES.map((s) => {
                    const active = style === s.id;
                    return (
                      <button
                        key={s.id}
                        type="button"
                        disabled={busy || active}
                        aria-pressed={active}
                        title={s.hint}
                        onClick={() => setStyle(s.id)}
                        className={cx(
                          "rounded-md px-2 py-0.5 transition-colors disabled:cursor-default",
                          active ? "bg-surface font-medium text-ink shadow-2xs" : "text-muted hover:text-ink disabled:opacity-50",
                        )}
                      >
                        {s.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {onBotSettings && (
                <>
                  <div className="inline-flex items-center gap-1.5">
                    <span>Esforço</span>
                    <div role="group" aria-label="Esforço de raciocínio" className="inline-flex rounded-lg border border-line bg-paper p-0.5">
                      {(["low", "medium", "high"] as const).map((ef) => {
                        const active = botSettings.effort === ef;
                        return (
                          <button
                            key={ef}
                            type="button"
                            disabled={busy || active}
                            aria-pressed={active}
                            onClick={() => onBotSettings({ ...botSettings, effort: ef })}
                            className={cx(
                              "rounded-md px-2 py-0.5 capitalize transition-colors disabled:cursor-default",
                              active ? "bg-surface font-medium text-ink shadow-2xs" : "text-muted hover:text-ink disabled:opacity-50",
                            )}
                          >
                            {EFFORT_LABELS[ef]}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {models.length > 0 && (
                    <label className="inline-flex items-center gap-1.5">
                      <span>Modelo</span>
                      <select
                        aria-label="Modelo do BOT"
                        disabled={busy}
                        value={botSettings.model}
                        onChange={(e) => onBotSettings({ ...botSettings, model: e.target.value })}
                        className="rounded-lg border border-line bg-paper px-2 py-0.5 text-[11.5px] font-medium text-ink outline-none hover:border-line-strong disabled:opacity-50"
                      >
                        {models.map((m) => <option key={m} value={m}>{m}</option>)}
                      </select>
                    </label>
                  )}
                </>
              )}

              {onOpenSettings && (
                <button
                  type="button"
                  onClick={onOpenSettings}
                  title="Selecionar obras e ajustes do BOT"
                  className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-0.5 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
                >
                  <SlidersHorizontal size={12} />
                  <span>
                    {sources.includes("__none__")
                      ? "0 obras"
                      : sources.length
                        ? `${sources.length} ${sources.length === 1 ? "obra" : "obras"}`
                        : `${allSources.length || "Todas"} obras`}
                  </span>
                </button>
              )}
            </div>

            {/* Fluxo aberto da conversa (coluna única ou 2 colunas simétricas no modo Comparar A/B) */}
            <div className={cx("flex min-h-0 flex-1 flex-col gap-6 overflow-hidden", compareOpen && "xl:flex-row")}>
              <section aria-label="BOT Ontológico" className="flex min-w-0 flex-1 flex-col">
                {compareOpen && (
                  <div className="mb-4 flex min-h-[46px] flex-wrap items-center justify-between gap-2 border-b border-line/80 pb-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wider text-clay uppercase">
                        <MessageSquareText size={13} />
                        <span>BOT Ontológico</span>
                      </div>
                      <p className="mt-0.5 truncate text-[11.5px] text-muted">
                        <strong className="font-medium text-ink-soft">{botSettings.model}</strong> · esforço {EFFORT_LABELS[botSettings.effort] ?? botSettings.effort} ·{" "}
                        {STYLES.find((s) => s.id === style)?.label ?? style} ·{" "}
                        {sources.includes("__none__") ? "nenhuma obra" : sources.length ? `${sources.length} ${sources.length === 1 ? "obra" : "obras"}` : "todas as obras"}
                      </p>
                    </div>
                    {session && session.totalCost > 0 && (
                      <span className="text-[11px] text-muted tabular-nums">
                        US$ {session.totalCost.toFixed(4)}
                      </span>
                    )}
                  </div>
                )}
                <div style={typoStyle} className={cx("flex-1 overflow-y-auto pr-1", compareOpen ? "space-y-5 pb-4" : "space-y-6 pb-6")}>
            {messages.length === 0 && !busy && (
              <div className="space-y-5 py-6">
                <p className="max-w-xl text-sm leading-relaxed text-muted">
                  Pergunte qualquer tema da Conscienciologia — o BOT alterna automaticamente entre{" "}
                  <strong className="font-medium text-ink">via rápida</strong> e{" "}
                  <strong className="font-medium text-ink">Mini-Funil ao vivo</strong>, respeitando estritamente as obras
                  selecionadas e verificando todas as citações <code className="text-xs">[T#]</code>.
                </p>

                {doneHistory.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 text-xs">
                    <span className="inline-flex items-center gap-1 text-muted">
                      <BookOpen size={12} className="text-clay/80" /> Anexar pesquisas salvas:
                    </span>
                    {doneHistory.slice(0, 6).map((h) => {
                      const on = attachedIds.includes(h.id);
                      return (
                        <button
                          key={h.id}
                          type="button"
                          onClick={() => toggleAttach(h.id)}
                          className={cx(
                            "rounded-full border px-2.5 py-0.5 text-[11.5px] transition",
                            on
                              ? "border-clay/40 bg-clay-soft font-medium text-clay"
                              : "border-line bg-surface text-muted hover:border-line-strong hover:text-ink",
                          )}
                        >
                          {on ? "✓ " : "+ "}{titleCase(h.term)}
                        </button>
                      );
                    })}
                  </div>
                )}

                <div className="grid gap-2 sm:grid-cols-3">
                  {STARTERS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => void send(q)}
                      className="rounded-2xl border border-line bg-surface/80 p-3.5 text-left text-xs leading-relaxed text-ink-soft shadow-xs transition hover:-translate-y-0.5 hover:border-clay/40 hover:text-ink"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, i) => {
              const cardKey = `${m.at}-${i}`;
              const isFlipped = Boolean(flippedCards[cardKey]);
              return (
              <div
                key={cardKey}
                className={cx(
                  m.role === "user"
                    ? "ml-auto max-w-[82%] rounded-2xl border border-line/80 bg-sidebar px-4 py-3 text-[15px] text-ink"
                    : "space-y-2 text-[15px] leading-relaxed text-ink",
                )}
              >
                {m.role === "user" ? (
                  <p className="whitespace-pre-wrap font-serif">{m.content}</p>
                ) : (
                  <article className="relative overflow-hidden rounded-2xl border border-line/70 bg-surface/85 px-5 py-4 shadow-xs">
                    <button
                      type="button"
                      onClick={() => toggleFlip(cardKey)}
                      aria-pressed={isFlipped}
                      title={isFlipped ? "Voltar para a resposta" : "Virar card: ver relatório do que foi recuperado e usado"}
                      aria-label={isFlipped ? "Voltar para a resposta" : "Ver relatório de recuperação no verso do card"}
                      className={cx(
                        "absolute top-3 right-3 z-10 inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-medium transition-all",
                        isFlipped
                          ? "border-[var(--tone-indigo-bd)] bg-[var(--tone-indigo-bg)] text-[var(--tone-indigo-fg)] shadow-xs"
                          : "border-line/80 bg-paper/85 text-muted hover:border-clay/45 hover:text-clay",
                      )}
                    >
                      {isFlipped ? (
                        <><RotateCcw size={12} /> Resposta</>
                      ) : (
                        <><Layers size={12} /> <span className="tabular-nums">{m.retrievedCount ?? 0}</span></>
                      )}
                    </button>

                    <AnimatePresence mode="wait" initial={false}>
                      {isFlipped ? (
                        <motion.div
                          key="back"
                          initial={{ opacity: 0, rotateY: -12, scale: 0.99 }}
                          animate={{ opacity: 1, rotateY: 0, scale: 1 }}
                          exit={{ opacity: 0, rotateY: 12, scale: 0.99 }}
                          transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
                        >
                          <BotAnswerReport
                            message={m}
                            citations={citations}
                            onPickCitation={(cid) => setCiteOpen(cid)}
                          />
                        </motion.div>
                      ) : (
                        <motion.div
                          key="front"
                          initial={{ opacity: 0, rotateY: 12, scale: 0.99 }}
                          animate={{ opacity: 1, rotateY: 0, scale: 1 }}
                          exit={{ opacity: 0, rotateY: -12, scale: 0.99 }}
                          transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
                        >
                          {m.lowCoverage && (
                            <div className="mb-3 mr-14 rounded-xl border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-3 py-2 text-xs text-[var(--tone-amber-fg)]">
                              Escopo com poucos elementos ({m.retrievedCount ?? 0} trecho(s) relevantes nas obras selecionadas).
                              Se quiser ampliar a busca, ajuste o filtro de obras em Ajustes.
                            </div>
                          )}
                          <div className="prose-sm max-w-none pr-10">
                            <Markdown>{m.content}</Markdown>
                          </div>
                          {!!m.acepcoes?.length && <p className="mt-2 text-xs text-muted">Acepções na memória consultada: {m.acepcoes.join(" · ")}</p>}
                          <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-line/60 pt-2.5 text-[11px] text-muted">
                            {m.route && (
                              <span className="rounded-full bg-clay-soft/70 px-2 py-0.5 font-medium text-clay">
                                {ROUTE_LABEL[m.route] ?? m.route}
                              </span>
                            )}
                            <button
                              type="button"
                              onClick={() => toggleFlip(cardKey)}
                              className="hover:text-clay hover:underline"
                              title="Abrir Raio-X da recuperação no verso do card"
                            >
                              {m.retrievedCount ?? 0} trechos
                            </button>
                            {m.citations && <span>{m.citations.length} citações [T#]</span>}
                            {m.model && <span>{m.model}</span>}
                            {m.costUsd != null && <span className="tabular-nums">US$ {m.costUsd.toFixed(4)}</span>}
                            {m.concepts && m.concepts.length > 0 && (
                              <button
                                type="button"
                                onClick={() => onDeepResearch(m.concepts!.slice(0, 2).join(" e "))}
                                className="inline-flex items-center gap-1 rounded-full border border-clay/30 bg-clay-soft px-2.5 py-0.5 font-medium text-clay hover:brightness-95"
                              >
                                <Sparkles size={11} /> Aprofundar em Deep Research
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => copyMessage(m.content, i)}
                              className="ml-auto inline-flex items-center gap-1 text-ink-soft hover:text-ink"
                            >
                              {copiedIdx === i ? <><Check size={12} /> Copiado</> : <><Copy size={12} /> Copiar</>}
                            </button>
                          </div>
                          {session && <EditorialReport chatId={session.id} index={i} message={m} />}
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </article>
                )}
              </div>
              );
            })}

            {busy && pendingQuestion && (
              <div className="ml-auto max-w-[82%] rounded-2xl border border-line/80 bg-sidebar px-4 py-3 text-[15px] text-ink">
                <p className="whitespace-pre-wrap font-serif">{pendingQuestion}</p>
              </div>
            )}

            {busy && (
              <div role="status" className="flex items-center gap-2.5 rounded-2xl border border-line bg-surface/80 px-4 py-3 text-xs text-muted">
                <Loader2 size={14} className="animate-spin text-clay" />
                <span>{status || "Consultando o corpus…"}</span>
              </div>
            )}

            {error && (
              <p role="alert" className="rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-3.5 py-2.5 text-xs text-[var(--tone-rose-fg)]">
                {error}
              </p>
            )}
            <div ref={endRef} />
                </div>
              </section>

              {compareOpen && (
                <BotComparePane
                  model={botSettings.compareModel}
                  effort={botSettings.compareEffort}
                  vectorStore={botSettings.compareVectorStore}
                  turns={compareTurns}
                  busy={compareBusy}
                  pendingQuestion={comparePending}
                  typoStyle={typoStyle}
                  canCompareLast={canCompareLast}
                  onCompareLast={() => { if (lastUserMsg?.content) void runCompare(lastUserMsg.content); }}
                  onClear={() => { setCompareTurns([]); setJudgeResult(null); setJudgeError(null); }}
                  onClose={() => setCompareOpen(false)}
                  canJudge={canJudge}
                  judgeBusy={judgeBusy}
                  judgeResult={judgeResult}
                  judgeError={judgeError}
                  onJudge={() => void runJudge()}
                />
              )}
            </div>

          {/* Composer editorial unificado no rodapé (mesma estética da Home) */}
          <div className="pt-2">
            <form
              onSubmit={(e) => { e.preventDefault(); void send(); }}
              className="rounded-[22px] border border-line-strong/70 bg-surface p-2.5 pl-4 shadow-[0_2px_6px_rgba(30,25,15,0.04),0_12px_36px_-18px_rgba(30,25,15,0.22)] transition-shadow focus-within:border-clay/40 focus-within:shadow-[0_2px_6px_rgba(30,25,15,0.05),0_16px_44px_-18px_rgba(217,119,87,0.32)]"
            >
              <div className="flex items-end gap-2">
                <textarea
                  rows={1}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      void send();
                    }
                  }}
                  placeholder="Pergunte ou aprofunde um tema sobre o corpus…"
                  disabled={busy}
                  className="max-h-36 min-h-[38px] flex-1 resize-none bg-transparent py-1.5 font-serif text-[16.5px] text-ink outline-none placeholder:text-muted/70 disabled:opacity-60"
                />
                <button
                  type="submit"
                  disabled={!busy && !input.trim()}
                  aria-busy={busy}
                  title={busy ? "Processando…" : "Enviar pergunta"}
                  className={cx(
                    "relative grid size-9 shrink-0 place-items-center rounded-xl bg-clay text-white shadow-sm transition-all",
                    busy
                      ? "cursor-wait ring-4 ring-clay/25"
                      : "hover:brightness-105 active:scale-95 disabled:opacity-40",
                  )}
                >
                  {busy ? (
                    <>
                      <span className="absolute inset-0 animate-ping rounded-xl bg-clay/35" />
                      <span className="relative flex items-center gap-0.5">
                        <span className="size-1.5 animate-bounce rounded-full bg-white [animation-delay:-0.25s]" />
                        <span className="size-1.5 animate-bounce rounded-full bg-white [animation-delay:-0.12s]" />
                        <span className="size-1.5 animate-bounce rounded-full bg-white" />
                      </span>
                    </>
                  ) : (
                    <ArrowUp size={17} />
                  )}
                </button>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-line/60 pt-2 text-[11px]">
                <span className="text-muted">Estilo:</span>
                {STYLES.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    title={s.hint}
                    onClick={() => setStyle(s.id)}
                    className={cx(
                      "rounded-full border px-2.5 py-0.5 transition-colors",
                      style === s.id
                        ? "border-clay/40 bg-clay-soft font-medium text-clay"
                        : "border-transparent text-muted hover:bg-paper hover:text-ink",
                    )}
                  >
                    {s.label}
                  </button>
                ))}
                {session && session.totalCost > 0 && (
                  <span className="ml-auto text-muted tabular-nums">
                    US$ {session.totalCost.toFixed(4)}
                  </span>
                )}
              </div>
            </form>
          </div>
        </div>

          {/* Painel lateral de citação clicável [T#] */}
          {activeCite && (
            <div className="hidden w-[360px] shrink-0 lg:block">
              <CitationPane id={activeCite.id} item={activeCite} onPick={setCiteOpen} onClose={() => setCiteOpen(null)} />
            </div>
          )}
        </div>

        {!drawerOpen && (
          <BotDrawerTrigger
            busy={busy}
            status={status}
            lowCoverage={Boolean(lastAssistant?.lowCoverage)}
            onClick={() => setDrawerOpen(true)}
          />
        )}
        <BotDrawer
          open={drawerOpen}
          pinned={drawerPinned}
          canPin={canPin}
          onClose={() => { setDrawerOpen(false); if (drawerPinned) setDrawerPinned(false); }}
          onTogglePin={() => setDrawerPinned((p) => !p)}
          busy={busy}
          status={status}
          session={session}
          style={style}
          sources={sources}
          allSources={allSources}
          citations={citations}
          ontoStats={ontoStats}
          rebuildingOnto={rebuildingOnto}
          onRebuildOnto={() => void rebuildOnto()}
          onPickCitation={(id) => {
            setCiteOpen(id);
            if (!drawerPinned) setDrawerOpen(false);
          }}
        />
      </div>
    </CitationsProvider>
  );
}
