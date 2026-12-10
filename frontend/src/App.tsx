import { AnimatePresence, motion } from "motion/react";
import { Loader2, PanelLeftOpen, RotateCcw, TriangleAlert } from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Composer, type EntryMode } from "./components/Composer";
import { TermChoice } from "./components/TermChoice";
import { FieldChoice, FieldModels, PorteiraDisplay } from "./components/FieldChoice";
import { PorteiraQuickBar } from "./components/results/CorpusSearchBar";
import { TermMatch } from "./components/TermMatch";
import { DRAWER_LINGER_MS, Drawer, DrawerTrigger, drawerStatus } from "./components/Drawer";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Results } from "./components/Results";
import { Sidebar, type SidebarTab } from "./components/Sidebar";
import { cx, Markdown } from "./components/ui";
import { DEFAULT_TYPO, sanitizeTypo, ViewToolbar, type Typography } from "./components/ViewToolbar";
import { api, follow } from "./lib/api";
import { NO_SOURCES, SETTINGS_MODE_KEY, SHOW_HOME_EXTRAS } from "./lib/config";
import { CORPUS_SETTINGS, DEFAULT_SETTINGS, fitToOptions, loadCorpusSettings, loadSettings, roleValues, useStoredState } from "./lib/settings";
import { usePorteira } from "./lib/usePorteira";
import { tabOn } from "./lib/tabs";
import type { BotSessionSummary, BotSettings, GraphWatchState, HistoryItem, Options, Research, ResearchMode, RuntimeMetrics, Settings } from "./lib/types";

const CorpusClustersView = lazy(() => import("./components/CorpusClustersView").then((m) => ({ default: m.CorpusClustersView })));
const TecCatalogView = lazy(() => import("./components/tec/TecCatalogView").then((m) => ({ default: m.TecCatalogView })));
import type { SettingsGroupId } from "./components/SettingsPanel";
import { MODELO_RACIOCINIO } from "./lib/modelos.gerado";
const SettingsPanel = lazy(() => import("./components/SettingsPanel").then((m) => ({ default: m.SettingsPanel })));
const BotSettingsPanel = lazy(() => import("./components/bot/BotSettingsPanel").then((m) => ({ default: m.BotSettingsPanel })));
const OpenBotView = lazy(() => import("./components/bot/OpenBotView").then((m) => ({ default: m.OpenBotView })));

const DEFAULT_BOT_SETTINGS: BotSettings = {
  style: "analitico",
  model: MODELO_RACIOCINIO,
  effort: "medium",
  sources: ["ec_wv", "lo", "dac", "proj", "700exp", "200teat", "hsp", "hsr", "tnp", "proexis", "dupla", "temas", "ccg"],
  encMode: "wv",
  lexLimit: 80,
  semLimit: 80,
  candidateBudget: 120,
  resultLimit: 34,
  minRelevance: 3,
  compareEnabled: false,
  compareModel: MODELO_RACIOCINIO,
  compareEffort: "medium",
  compareVectorStore: "default",
  compareVectorMaxResults: 24,
  logEnabled: true,
};

/** Larguras da coluna dos resultados, da central até a total. */
const WIDTH_CLASSES = ["max-w-5xl", "max-w-6xl", "max-w-7xl", "max-w-[100rem]", "max-w-[120rem]", "max-w-none 2xl:px-14"];

const SIDE_MIN = 240, SIDE_MAX = 640, SIDE_DEFAULT = 272; // largura do painel esquerdo (px)
const DEFAULT_WIDTH_LEVEL = 4; // 120rem

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
}

export default function App() {
  const [options, setOptions] = useState<Options | null>(null);
  const [deepSettings, setSettingsState] = useState<Settings>(loadSettings);
  const [storedCorpusSettings, setCorpusSettingsState] = useState<Partial<Settings>>(loadCorpusSettings);
  const setCorpusSettings = useCallback((next: Partial<Settings>) => {
    setCorpusSettingsState(next);
    try { localStorage.setItem("dr.corpusSettings", JSON.stringify(next)); } catch { /* sem armazenamento */ }
  }, []);
  const [researchMode, setResearchMode] = useStoredState<ResearchMode>("dr.researchMode", "corpus");
  const [corpusQuery, setCorpusQuery] = useState("");
  const corpusSettings = useMemo(() => ({
    ...CORPUS_SETTINGS, ...storedCorpusSettings, researchMode: "corpus" as const, lexicalQuery: corpusQuery,
  }), [storedCorpusSettings, corpusQuery]);
  const settings = researchMode === "corpus" ? corpusSettings : deepSettings;
  // o modelo dos sinônimos da IA na porteira (Ajustes › Modelos e esforços): estável entre renderizações
  const fieldModels = useMemo(() => roleValues(settings, ["rapido"]), [settings.model, settings.effort]); // eslint-disable-line react-hooks/exhaustive-deps
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [current, setCurrent] = useState<Research | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reconnecting, setReconnecting] = useState(false);
  const [serverOk, setServerOk] = useState<boolean | null>(null);
  const [runtime, setRuntime] = useState<RuntimeMetrics | null>(null);
  const [resuming, setResuming] = useState(false);
  const [refiningCorpus, setRefiningCorpus] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  // largura do painel esquerdo, ajustável arrastando a borda (lembrada no navegador)
  const [sideWidth, setSideWidth] = useState(() => {
    try {
      const w = Number(localStorage.getItem("dr.sideWidth"));
      return w >= SIDE_MIN && w <= SIDE_MAX ? w : SIDE_DEFAULT;
    } catch {
      return SIDE_DEFAULT;
    }
  });
  const [resizing, setResizing] = useState(false);
  const saveSideWidth = (w: number) => {
    try { localStorage.setItem("dr.sideWidth", String(w)); } catch { /* sem armazenamento */ }
  };
  const startResize = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const startX = e.clientX, startW = sideWidth;
    let last = startW;
    setResizing(true);
    const move = (ev: PointerEvent) => {
      last = Math.max(SIDE_MIN, Math.min(SIDE_MAX, startW + ev.clientX - startX));
      setSideWidth(last);
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setResizing(false);
      saveSideWidth(last);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  const [sideTab, setSideTab] = useState<SidebarTab>("pesquisas");
  const [settingsFocus, setSettingsFocus] = useState<{ id: SettingsGroupId; seq: number } | null>(null);
  const openSettingsAt = useCallback((id?: SettingsGroupId) => {
    setCollapsed(false);
    setSideTab("ajustes");
    if (id) setSettingsFocus((prev) => ({ id, seq: (prev?.seq ?? 0) + 1 }));
  }, []);
  const [botView, setBotView] = useState(false);
  const [homeMode, setHomeMode] = useState<EntryMode>(() => (researchMode === "corpus" ? "corpus" : "deep"));
  const [botSettings, setBotSettings] = useStoredState<BotSettings>("dr.botSettings", DEFAULT_BOT_SETTINGS);
  const [botSessions, setBotSessions] = useState<BotSessionSummary[]>([]);
  const [activeBotId, setActiveBotId] = useState<string | null>(null);
  const [pendingBotQuestion, setPendingBotQuestion] = useState<string | null>(null);
  const refreshBotSessions = useCallback(() => {
    api.botSessions().then((d) => setBotSessions(d.items)).catch(() => undefined);
  }, []);
  const [dark, setDark] = useState(() => {
    try {
      return localStorage.getItem("dr.dark") === "1";
    } catch {
      return false;
    }
  });
  // Style: a paleta padrão ou a azul (só a moldura da tela; ver .blue em styles.css)
  const [style, setStyle] = useStoredState<"default" | "blue">("dr.style", "default");
  const stopRef = useRef<(() => void) | null>(null);
  const openSeq = useRef(0); // cliques rápidos no histórico: só a última pesquisa pedida é exibida
  const autoReconnectedRef = useRef(false);
  // largura da coluna dos resultados: 0 = central … último = total (o botão cicla pelos níveis)
  const [storedWidth, setWidth] = useStoredState("dr.widthLevel", DEFAULT_WIDTH_LEVEL);
  const widthLevel = Number.isInteger(storedWidth)
    ? Math.min(Math.max(storedWidth, 0), WIDTH_CLASSES.length - 1)
    : DEFAULT_WIDTH_LEVEL;
  const [storedTypo, setTypo] = useStoredState<Typography>("dr.typo", DEFAULT_TYPO);
  const typo = sanitizeTypo(storedTypo);

  // o aviso "selecione os livros" some quando o usuário mexe na seleção de obras (já entendeu) e
  // volta ao restaurar os padrões; a cada abertura ou recarga da página ele reaparece
  const [sourcesTouched, setSourcesTouched] = useState(false);
  // modo dos Ajustes (Básico/Avançado): o painel e a linha de obras sob a caixa de pesquisa o usam
  const [advancedMode, setAdvancedMode] = useState(() => {
    try { return localStorage.getItem(SETTINGS_MODE_KEY) === "advanced"; } catch { return false; }
  });
  const chooseMode = (adv: boolean) => {
    setAdvancedMode(adv);
    try { localStorage.setItem(SETTINGS_MODE_KEY, adv ? "advanced" : "basic"); } catch { /* sem armazenamento */ }
  };

  const setSettings = (s: Settings) => {
    if (!sourcesTouched && JSON.stringify(s.sources) !== JSON.stringify(settings.sources)) {
      setSourcesTouched(true);
    }
    if (researchMode === "corpus") {
      setCorpusQuery(s.lexicalQuery ?? "");
      setCorpusSettings({ ...s, lexicalQuery: "" });
      return;
    }
    setSettingsState(s);
    try {
      localStorage.setItem("dr.settings", JSON.stringify(s));
    } catch {
      /* armazenamento indisponível */
    }
  };

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try {
      localStorage.setItem("dr.dark", dark ? "1" : "0");
    } catch {
      /* ignore */
    }
  }, [dark]);

  useEffect(() => {
    document.documentElement.classList.toggle("blue", style === "blue");
  }, [style]);

  const refreshHistory = useCallback(() => api.history().then((d) => setHistory(d.items)).catch(() => undefined), []);

  useEffect(() => {
    api
      .options()
      .then((o) => {
        setOptions(o);
        // Descarta escolhas salvas que não estão mais disponíveis.
        setSettingsState((s) => fitToOptions(s, o));
        if (o.features?.bot) refreshBotSessions();
      })
      .catch(() => undefined);
    refreshHistory();
    const ping = () =>
      api
        .health()
        .then((h) => {
          setServerOk(h.mainServer.ok);
          if (h.runtime) setRuntime(h.runtime);
        })
        .catch(() => setServerOk(false));
    ping();
    const t = setInterval(ping, 20000);
    return () => clearInterval(t);
  }, [refreshHistory, refreshBotSessions]);

  const watch = useCallback(
    (id: string) => {
      stopRef.current?.();
      setReconnecting(false);
      stopRef.current = follow(
        id,
        (r) => setCurrent((c) => (c && c.id !== id ? c : r)),
        () => {
          setReconnecting(false);
          refreshHistory();
        },
        (patch) => setCurrent((c) => (!c || c.id !== id ? c : { ...c, ...patch })),
        (state) => {
          setReconnecting(state === "reconnecting");
          if (state === "missing") {
            setCurrent((c) => c?.id === id && c.status === "running"
              ? { ...c, status: "error", error: "O servidor não encontrou esta pesquisa." } : c);
          }
        },
        (patch) => {
          const { resultDelta, ...header } = patch;
          setCurrent((c) => {
            if (!c || c.id !== id) return c;
            const prev = c.result;
            const nextResult = prev
              ? { ...prev, ...resultDelta, modules: resultDelta.modules ?? prev.modules }
              : ({ modules: {}, ...resultDelta } as NonNullable<Research["result"]>);
            return { ...c, ...header, result: nextResult };
          });
        },
      );
    },
    [refreshHistory],
  );

  const stopWatch = useCallback(() => {
    stopRef.current?.();
    setReconnecting(false);
  }, []);

  const handleStarted = useCallback((job: Research) => {
    openSeq.current++;
    setReconnecting(false);
    setCurrent(job);
    setSideTab("pesquisas");
    refreshHistory();
    watch(job.id);
  }, [refreshHistory, watch]);

  const {
    checking, correction, preview, field, choice, match,
    start, startAll, pickMatch, pickField, pickTerm, pickPlan, cancelChoice, abortPending, clearForOpen,
  } = usePorteira({
    settings,
    stopWatch,
    onCurrent: setCurrent,
    onError: setError,
    onStarted: handleStarted,
  });

  /** Retoma uma pesquisa interrompida reaproveitando o cache de LLM e Decisions já gravado até o checkpoint. */
  const resumeInterrupted = async () => {
    if (!current || resuming) return;
    setResuming(true);
    setError(null);
    try {
      const job = await api.start(current.term, { ...current.settings, llmCache: true });
      handleStarted(job);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setResuming(false);
    }
  };

  const open = useCallback(async (id: string) => {
    clearForOpen(); // abandona um envio que ainda estava verificando a grafia
    setError(null);
    const seq = ++openSeq.current;
    try {
      const r = await api.get(id);
      if (seq !== openSeq.current) return;
      setCurrent(r);
      if (r.status === "running" && !r.archive) watch(id);
      else stopWatch();
    } catch (e) {
      if (seq === openSeq.current) setError((e as Error).message);
    }
  }, [clearForOpen, watch, stopWatch]);

  useEffect(() => {
    if (autoReconnectedRef.current || current || botView) return;
    const runningItem = history.find((item) => item.status === "running" && !item.archived);
    if (!runningItem) return;
    autoReconnectedRef.current = true;
    const timer = window.setTimeout(() => {
      void open(runningItem.id);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [history, current, botView, open]);

  const clearHistory = async () => {
    const res = await api.clearHistory();
    let botDeleted = 0;
    let botFailed = 0;
    const toDelete = botSessions.filter((s) => s.mode === "open" || !s.researchIds.length);
    if (toDelete.length) {
      const settled = await Promise.allSettled(toDelete.map((s) => api.botDeleteSession(s.id)));
      for (const r of settled) {
        if (r.status === "fulfilled") botDeleted += 1;
        else botFailed += 1;
      }
      if (activeBotId && toDelete.some((s) => s.id === activeBotId)) {
        setActiveBotId(null);
        setBotView(false);
      }
      refreshBotSessions();
    }
    if (current && current.status !== "running") setCurrent(null);
    refreshHistory();
    return {
      deleted: res.deleted + botDeleted,
      failed: res.failed + botFailed,
      running: res.running,
    };
  };

  const remove = async (id: string) => {
    await api.remove(id).catch(() => undefined);
    if (current?.id === id && current.status !== "running") setCurrent(null);
    refreshHistory();
  };

  const running = current?.status === "running";

  useEffect(() => {
    let alive = true;
    const poll = () => {
      api.metrics().then((m) => { if (alive) setRuntime(m); }).catch(() => undefined);
    };
    if (!running) {
      poll();
      return () => { alive = false; };
    }
    poll();
    const t = setInterval(poll, 3000);
    return () => { alive = false; clearInterval(t); };
  }, [running]);

  // gaveta da direita: abre sozinha enquanto a pesquisa roda e se recolhe ao terminar (a menos que fixada)
  const graphState = useGraphWatch(current?.archive ? null : current);
  // o grafo em segundo plano costuma terminar depois da pesquisa: o custo dele (Relatório) vem da pesquisa salva
  const currentId = current?.id;
  const graphCostPending = typeof graphState === "number" && current?.result?.llm?.cost != null && !current.result.llm.byStep?.grafo;
  const attemptsPending = !running && (current?.result?.llm?.attempts?.started ?? 0) > 0;
  useEffect(() => {
    if ((!graphCostPending && !attemptsPending) || !currentId) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = async () => {
      try {
        const llm = (await api.get(currentId)).result?.llm;
        if (active && llm) {
          setCurrent((c) => (c?.id === currentId && c.result ? { ...c, result: { ...c.result, llm } } : c));
        }
      } catch {
        // O último resumo confirmado continua visível.
      }
      if (active && attemptsPending) timer = setTimeout(refresh, 3000);
    };
    void refresh();
    return () => { active = false; clearTimeout(timer); };
  }, [graphCostPending, attemptsPending, currentId]);
  const wide = useMediaQuery("(min-width: 1280px)");
  const [pinned, setPinned] = useStoredState("dr.drawerPinned", false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [linger, setLinger] = useState(false); // acabou de terminar sem avisos/erros: dá 2 s antes de recolher lentamente
  const [slowExit, setSlowExit] = useState(false);
  const porteiraOpen = Boolean(choice || field || match);
  const phase = `${running}|${porteiraOpen}|${current?.id ?? ""}`;
  const [seenPhase, setSeenPhase] = useState(phase);
  if (seenPhase !== phase) {
    const finished = seenPhase.startsWith("true|") && !running;
    const cleanDone = finished && drawerStatus(current, graphState) === "done";
    setSeenPhase(phase);
    setLinger(cleanDone);
    if (running && !porteiraOpen) {
      setSlowExit(false);
      setDrawerOpen(true); // durante a porteira o Painel fica recolhido
    } else if (!finished) {
      setSlowExit(false);
      setDrawerOpen(false);
    }
  }
  useEffect(() => {
    if (!linger) return;
    const t = setTimeout(() => { setSlowExit(true); setDrawerOpen(false); setLinger(false); }, DRAWER_LINGER_MS);
    return () => clearTimeout(t);
  }, [linger]);
  const drawerShown = !porteiraOpen && ((pinned && wide) || drawerOpen);
  const showingPorteira = porteiraOpen && sideTab !== "corpus";

  return (
    <div className="flex h-full">
      <AnimatePresence initial={false}>
        {!collapsed && (
          <motion.div
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: sideWidth, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={{ duration: resizing ? 0 : 0.25, ease: [0.2, 0.7, 0.2, 1] }}
            className={`relative h-full overflow-hidden ${showingPorteira ? "hidden sm:block" : ""}`}
          >
            <Sidebar
              tab={sideTab}
              onTab={(t) => { setSideTab(t); if (t === "corpus") setBotView(false); }}
              settingsPanel={
                <ErrorBoundary label="os Ajustes">
                  <Suspense fallback={<p role="status" className="px-4 py-3 text-xs text-muted">Carregando ajustes…</p>}>
                    {options?.features?.bot && (botView || (!current && homeMode === "bot")) ? (
                      <BotSettingsPanel
                        options={options}
                        settings={settings}
                        setSettings={setSettings}
                        botSettings={botSettings}
                        setBotSettings={setBotSettings}
                        advanced={advancedMode}
                      />
                    ) : (
                      <SettingsPanel key={researchMode} options={options} settings={settings} setSettings={setSettings}
                        defaults={researchMode === "corpus" ? CORPUS_SETTINGS : DEFAULT_SETTINGS}
                        advanced={advancedMode} onAdvanced={chooseMode}
                        focusGroup={settingsFocus}
                        onRestore={() => setSourcesTouched(false)} />
                    )}
                  </Suspense>
                </ErrorBoundary>
              }
              items={history}
              activeId={botView ? null : (current?.id ?? null)}
              onSelect={(id) => { setBotView(false); setActiveBotId(null); void open(id); }}
              onNew={() => {
                setBotView(false);
                setActiveBotId(null);
                setPendingBotQuestion(null);
                stopRef.current?.();
                setCurrent(null);
              }}
              onDelete={remove}
              onClearHistory={clearHistory}
              onCollapse={() => setCollapsed(true)}
              dark={dark}
              onToggleDark={() => setDark((d) => !d)}
              blue={style === "blue"}
              onToggleStyle={() => setStyle((s) => (s === "blue" ? "default" : "blue"))}
              serverOk={serverOk}
              runtime={runtime}
              botEnabled={Boolean(options?.features?.bot)}
              tecEnabled={Boolean(options?.features?.tec)}
              botSessions={botSessions}
              activeBotId={botView ? activeBotId : null}
              onSelectBot={(id) => {
                setSideTab("pesquisas");
                setPendingBotQuestion(null);
                setActiveBotId(id);
                setBotView(true);
              }}
              onDeleteBot={async (id) => {
                await api.botDeleteSession(id).catch(() => undefined);
                if (activeBotId === id) { setActiveBotId(null); setBotView(false); }
                refreshBotSessions();
              }}
            />
            <div
              role="separator"
              aria-orientation="vertical"
              title="Arraste para ajustar a largura · duplo clique restaura"
              onPointerDown={startResize}
              onDoubleClick={() => { setSideWidth(SIDE_DEFAULT); saveSideWidth(SIDE_DEFAULT); }}
              className={`absolute top-0 right-0 z-10 h-full w-1.5 cursor-col-resize touch-none transition-colors hover:bg-clay/30 ${resizing ? "bg-clay/40" : ""}`}
            />
          </motion.div>
        )}
      </AnimatePresence>

      <main className={`relative h-full flex-1 overflow-y-auto ${showingPorteira ? "min-w-0" : ""}`}>
        {collapsed && (
          <button
            onClick={() => setCollapsed(false)}
            className={`fixed top-4 left-4 z-20 rounded-lg border border-line bg-surface p-1.5 text-muted shadow-sm hover:text-ink ${showingPorteira ? "hidden sm:block" : ""}`}
            title="Mostrar barra lateral"
          >
            <PanelLeftOpen size={17} />
          </button>
        )}

        {(current || porteiraOpen || (botView && options?.features?.bot)) && sideTab !== "corpus" && sideTab !== "tec" && (
          <ViewToolbar widthLevel={widthLevel} maxLevel={WIDTH_CLASSES.length - 1}
            onCycleWidth={() => setWidth((widthLevel + 1) % WIDTH_CLASSES.length)} typo={typo} onTypo={setTypo} />
        )}

        <FieldModels.Provider value={fieldModels}>
          <PorteiraDisplay.Provider value={{ widthClass: WIDTH_CLASSES[widthLevel], fontScale: typo.fontScale, lineHeight: typo.lineHeight, paraSpacing: typo.paraSpacing }}>
          <AnimatePresence mode="wait">
            {sideTab === "corpus" ? (
              <ErrorBoundary label="o Mapa do Corpus">
                <Suspense fallback={<p role="status" className="p-6 text-sm text-muted">Carregando mapa do corpus…</p>}>
                  <CorpusClustersView key="corpus-clusters" sources={options?.sources ?? []} onBack={() => setSideTab("pesquisas")} />
                </Suspense>
              </ErrorBoundary>
            ) : sideTab === "tec" && options?.features?.tec ? (
              <ErrorBoundary label="o Catálogo Global TEC">
                <Suspense fallback={<p role="status" className="p-6 text-sm text-muted">Carregando Catálogo Global TEC…</p>}>
                  <TecCatalogView
                    key="tec-catalog"
                    onBack={() => setSideTab("pesquisas")}
                    onOpenResearch={(id) => {
                      setSideTab("pesquisas");
                      setBotView(false);
                      void open(id);
                    }}
                  />
                </Suspense>
              </ErrorBoundary>
            ) : botView && options?.features?.bot ? (
              <ErrorBoundary label="o BOT Ontológico">
                <Suspense fallback={<p role="status" className="p-6 text-sm text-muted">Carregando BOT Ontológico…</p>}>
                  <OpenBotView
                    key="open-bot"
                    sources={botSettings.sources ?? DEFAULT_BOT_SETTINGS.sources!}
                    allSources={options?.sources ?? []}
                    models={options?.models ?? []}
                    botSettings={botSettings}
                    onBotSettings={setBotSettings}
                    onOpenSettings={() => openSettingsAt("sources")}
                    history={history}
                    typo={typo}
                    widthClass={WIDTH_CLASSES[widthLevel]}
                    canPin={wide}
                    sessionId={activeBotId}
                    initialQuestion={pendingBotQuestion}
                    onInitialQuestionConsumed={() => setPendingBotQuestion(null)}
                    onSessionChange={(id) => { setActiveBotId(id); refreshBotSessions(); }}
                    onDeepResearch={(term) => {
                      setBotView(false);
                      setHomeMode("deep");
                      setResearchMode("deep");
                      void start(term);
                    }}
                    onBack={() => { setBotView(false); setActiveBotId(null); }}
                  />
                </Suspense>
              </ErrorBoundary>
            ) : field ? (
              <FieldChoice key={`field-${field.seq}`} term={field.term} sources={field.sources} cache={settings.llmCache !== false}
                familyMax={settings.familyMax}
                above={
                  <PorteiraQuickBar
                    settings={settings}
                    totalSources={options?.sources.length ?? 0}
                    models={options?.models ?? []}
                    onPatch={(patch) => setSettings({ ...settings, ...patch })}
                    onOpenSettings={() => openSettingsAt("sources")}
                    onOpenVitrines={() => openSettingsAt("produce")}
                  />
                }
                onPick={pickField} onCancel={cancelChoice} />
            ) : match ? (
              <TermMatch key="match" typed={match.typed} presence={match.presence} options={match.options} ai={match.ai}
                models={match.models} failed={match.failed} onPick={pickMatch} onCancel={cancelChoice} />
            ) : choice ? (
              <TermChoice key="choice" typed={choice.typed} options={choice.options} typedFirst={choice.typedFirst} typedReason={choice.typedReason} multi={choice.multi} cohesion={choice.cohesion} joined={choice.joined} plan={choice.plan} presence={choice.presence} preview={preview} onPick={pickTerm}
                readMissed={choice.readMissed} onRetry={() => start(choice.typed)}
                researchMode={settings.researchMode}
                controls={
                  <PorteiraQuickBar
                    settings={settings}
                    totalSources={options?.sources.length ?? 0}
                    models={options?.models ?? []}
                    onPatch={(patch) => setSettings({ ...settings, ...patch })}
                    onOpenSettings={() => openSettingsAt("sources")}
                    onOpenVitrines={() => openSettingsAt("produce")}
                  />
                }
                askField={(settings.termScope ?? "ask") === "ask"} sources={settings.sources.filter((id) => id !== NO_SOURCES)} cache={settings.llmCache !== false}
                familyMax={settings.familyMax} onPlan={(a, o) => pickPlan(false, a, o)} onPlanAll={(a, o) => pickPlan(true, a, o)} onCancel={cancelChoice} />
            ) : !current ? (
              <motion.div
                key="home"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3 }}
                className="mx-auto flex min-h-full max-w-3xl flex-col justify-center px-6 py-16"
              >
                <div className="mb-40 text-center">
                  <div className="mx-auto mb-6 flex w-fit items-center gap-1.5">
                    {["clay", "amber", "sage", "sky", "lav", "rose"].map((t, i) => (
                      <motion.span
                        key={t}
                        className="size-2.5 rounded-full"
                        style={{ background: `var(--tone-${t}-fg)` }}
                        animate={{ y: [0, -5, 0], opacity: [0.55, 1, 0.55] }}
                        transition={{ duration: 2.4, repeat: Infinity, delay: i * 0.18 }}
                      />
                    ))}
                  </div>
                  <h1 className="font-serif text-[2.6rem] leading-tight font-medium tracking-tight">
                    {greeting()}, pesquisador.
                  </h1>
                  <p className="mt-3 text-[15px] text-muted">
                    {homeMode === "bot"
                      ? "Converse ao vivo com o corpus da Conscienciologia, com citações verificadas."
                      : homeMode === "corpus"
                        ? "Busque ocorrências literais ou semânticas diretamente nas obras selecionadas."
                        : "Qual tema da Conscienciologia vamos investigar a fundo hoje?"}
                  </p>
                </div>
                <Composer
                  settings={settings}
                  sources={options?.sources ?? []}
                  advanced={advancedMode}
                  showSourcesHint={!sourcesTouched}
                  entryMode={homeMode}
                  botEnabled={Boolean(options?.features?.bot)}
                  onEntryMode={(m) => {
                    setHomeMode(m);
                    if (m === "corpus" || m === "deep") {
                      clearForOpen();
                      setResearchMode(m);
                      setSourcesTouched(false);
                    }
                  }}
                  onSubmit={(term) => {
                    if (homeMode === "bot" && options?.features?.bot) {
                      setActiveBotId(null);
                      setPendingBotQuestion(term);
                      setBotView(true);
                      return;
                    }
                    void start(term);
                  }}
                  busy={checking}
                  onOpenSettings={() => {
                    setCollapsed(false);
                    setSideTab("ajustes");
                  }}
                />
                {checking && (
                  <p role="status" className="mt-3 flex items-center justify-center gap-2 text-[12.5px] text-muted">
                    <Loader2 size={13} className="animate-spin" /> Consultando o glossário e os sinônimos do corpus…
                  </p>
                )}
                {SHOW_HOME_EXTRAS && <div className="mt-10 grid gap-3 text-[13px] sm:grid-cols-3">
                  {[
                    { t: "sky", h: "Busca léxica", p: "Todos os parágrafos com o termo literal, por obra, com metadados." },
                    { t: "lav", h: "Compreensão", p: "Síntese do sentido técnico a partir das evidências do corpus." },
                    { t: "amber", h: "Caderno Word", p: "Relatório completo no template, pronto para estudo." },
                  ].map((c) => (
                    <div key={c.h} className="rounded-2xl border border-line bg-surface/60 px-4 py-3">
                      <div className="mb-0.5 font-medium" style={{ color: `var(--tone-${c.t}-fg)` }}>{c.h}</div>
                      <div className="text-muted">{c.p}</div>
                    </div>
                  ))}
                </div>}
                {reconnecting && <p role="status" className="text-sm text-muted">Reconectando ao servidor…</p>}
                {error && <ErrorBox msg={error} />}
              </motion.div>
            ) : (
              <motion.div
                key={current.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.3 }}
                className={cx("mx-auto px-6 pt-14 pb-10 transition-[max-width] duration-300 lg:px-10", WIDTH_CLASSES[widthLevel])}
              >
                {correction && current.term === correction.term && (
                  <p className="mb-5 text-center text-[12.5px] text-muted">
                    {correction.kind === "glossary" ? "Termo escolhido na porteira no lugar de" : "Grafia corrigida a partir de"} “<span className="italic text-ink/80">{correction.original}</span>”
                    {correction.reason ? ` (${correction.reason.replace(/\.$/, "")})` : ""}
                    <span className="mx-2 text-muted/40">•</span>
                    <button
                      type="button"
                      onClick={() => start(correction.original, true)}
                      className="underline decoration-muted/40 underline-offset-2 transition-colors hover:text-ink"
                    >
                      Pesquisar “{correction.original}” como digitado
                    </button>
                  </p>
                )}
                {!current.archive && (current.status === "error" || current.status === "cancelled") && (
                  <div className="mb-8">
                    {current.status === "error" && current.interrupted ? (
                      <InterruptedBox
                        msg={current.error ?? "Pesquisa interrompida pelo reinício do servidor (checkpoint salvo até a última etapa concluída)."}
                        resuming={resuming}
                        onResume={resumeInterrupted}
                      />
                    ) : current.status === "error" ? (
                      <ErrorBox msg={current.error ?? "Falha na pesquisa."} />
                    ) : null}
                    {current.status === "cancelled" && <ErrorBox msg="Pesquisa cancelada." />}
                  </div>
                )}
                <ErrorBoundary resetKey={current.id} label="a pesquisa">
                  {current.archive ? (
                    <article className="mx-auto max-w-3xl space-y-6">
                      <h1 className="text-2xl font-semibold text-ink">{current.term}</h1>
                      <p className="text-sm text-muted">Pesquisa arquivada · somente leitura</p>
                      <div className="flex flex-wrap gap-4 text-sm">
                        <a className="underline" href={`/api/research/${current.id}/archive`}>Baixar resultado original</a>
                        {current.archive.docx && <a className="underline" href={`/api/research/${current.id}/docx`}>Baixar Caderno</a>}
                      </div>
                      {current.archive.sections.map(({ title, text }, i) => (
                        <section key={i} className="space-y-2">
                          <h2 className="text-lg font-semibold text-ink">{title}</h2>
                          <Markdown>{text}</Markdown>
                        </section>
                      ))}
                    </article>
                  ) : (
                    <Results research={current} typo={typo} viewMode={settings.viewMode} onResearch={start} onResearchAll={startAll}
                      allSources={options?.sources ?? []} graphState={graphState} prices={options?.prices}
                      botEnabled={Boolean(options?.features?.bot)}
                      onOpenSettings={() => openSettingsAt("sources")}
                    onOpenVitrines={() => openSettingsAt("produce")}
                      refiningCorpus={refiningCorpus}
                      onRefineCorpus={(nextTerm, patch) => {
                        const nextCorpus: Settings = {
                          ...CORPUS_SETTINGS,
                          ...storedCorpusSettings,
                          ...(patch ?? {}),
                          researchMode: "corpus",
                          lexicalQuery: "",
                        };
                        if (patch) setCorpusSettings({ ...storedCorpusSettings, ...patch, researchMode: "corpus", lexicalQuery: "" });
                        setHomeMode("corpus");
                        setResearchMode("corpus");
                        const sameTerm = nextTerm.trim().toLowerCase() === current.term.trim().toLowerCase();
                        const canRefineInPlace = Boolean(
                          patch && sameTerm && current.settings.researchMode === "corpus"
                          && current.status === "done" && !current.id.startsWith("pending-"),
                        );
                        if (canRefineInPlace) {
                          const targetId = current.id;
                          setRefiningCorpus(true);
                          setError(null);
                          api.corpusRefine(targetId, {
                            ...(patch?.searchType !== undefined ? { searchType: patch.searchType } : {}),
                            ...(patch?.lexicalMatch !== undefined ? { lexicalMatch: patch.lexicalMatch } : {}),
                            ...(patch?.lexicalStem !== undefined ? { lexicalStem: patch.lexicalStem } : {}),
                            ...(patch?.ordering !== undefined ? { ordering: patch.ordering } : {}),
                            ...(patch?.corpusExpandView !== undefined ? { corpusExpandView: patch.corpusExpandView } : {}),
                          })
                            .then((updated) => setCurrent((c) => (c?.id === targetId ? updated : c)))
                            .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
                            .finally(() => setRefiningCorpus(false));
                          return;
                        }
                        void start(nextTerm, false, undefined, nextCorpus);
                      }}
                      onDeepResearch={(nextTerm) => {
                        setHomeMode("deep");
                        setResearchMode("deep");
                        void start(nextTerm, false, undefined, deepSettings);
                      }}
                      onSaved={(id) => api.get(id).then((r) => setCurrent((c) => c?.id === id ? r : c))} />
                  )}
                </ErrorBoundary>
                {reconnecting && <p role="status" className="text-sm text-muted">Reconectando ao servidor…</p>}
                {error && <ErrorBox msg={error} />}
              </motion.div>
            )}
          </AnimatePresence>
          </PorteiraDisplay.Provider>
        </FieldModels.Provider>
      </main>

      {!drawerShown && current && !current.archive && !porteiraOpen && (
        <DrawerTrigger research={current} graphState={graphState} onClick={() => { setSlowExit(false); setLinger(false); setDrawerOpen(true); }} />
      )}
      <Drawer
        research={porteiraOpen || current?.archive ? null : current}
        graphState={graphState}
        allSources={options?.sources ?? []}
        open={drawerOpen}
        pinned={pinned}
        canPin={wide}
        autoClosing={linger}
        slowExit={slowExit}
        onClose={() => { setSlowExit(false); setLinger(false); setDrawerOpen(false); if (pinned) setPinned(false); }}
        onTogglePin={() => { setSlowExit(false); setLinger(false); setPinned(!pinned); }}
        onCancel={() => {
          if (!current) return;
          if (current.id.startsWith("pending-")) { abortPending(); return; }
          api.cancel(current.id);
        }}
        onResume={resumeInterrupted}
        resuming={resuming}
        onInteract={() => { setSlowExit(false); setLinger(false); }}
      />
    </div>
  );
}

/** Acompanha o grafo que o servidor constrói em segundo plano depois da pesquisa (null = nada a mostrar). */
/** Grafo em segundo plano: «building» enquanto é construído; pronto, o número de termos; «error» se falhar. */
function useGraphWatch(research: Research | null): GraphWatchState {
  // o estado guarda a pesquisa de que veio: trocada a pesquisa, volta a null sem apagá-lo no efeito
  const [got, setGot] = useState<{ id: string; v: GraphWatchState } | null>(null);
  const id = research?.status === "done" && tabOn("grafo", research.settings) ? research.id : null;
  useEffect(() => {
    if (!id) return;
    const setState = (v: GraphWatchState) => setGot({ id, v });
    let alive = true;
    let none = 0;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      const g = await api.graph(id).catch(() => null);
      if (!alive) return;
      if (g?.status === "running") { setState("building"); none = 0; }
      else if (g?.status === "done") { setState(g.graph?.nodes.length ?? null); return; }
      else if (g?.status === "error") { setState("error"); return; }
      else if (++none >= 3) { setState(null); return; } // sem grafo em andamento: nada a acompanhar
      timer = setTimeout(tick, 4000);
    };
    tick();
    return () => { alive = false; clearTimeout(timer); };
  }, [id]);
  return got && got.id === id ? got.v : null;
}

function useMediaQuery(query: string): boolean {
  const [match, setMatch] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = () => setMatch(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [query]);
  return match;
}

function ErrorBox({ msg }: { msg: string }) {
  return (
    <div className="mt-4 flex items-start gap-2 rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-4 py-3 text-sm text-[var(--tone-rose-fg)]">
      <TriangleAlert size={16} className="mt-0.5 shrink-0" />
      <span>{msg}</span>
    </div>
  );
}

function InterruptedBox({ msg, resuming, onResume }: { msg: string; resuming: boolean; onResume: () => void }) {
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-4 py-3 text-sm text-[var(--tone-amber-fg)]">
      <div className="flex min-w-0 items-start gap-2">
        <RotateCcw size={16} className="mt-0.5 shrink-0" />
        <span>{msg}</span>
      </div>
      <button
        type="button"
        onClick={onResume}
        disabled={resuming}
        className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[var(--tone-amber-bd)] bg-surface px-3 py-1.5 text-xs font-medium text-[var(--tone-amber-fg)] shadow-xs transition-opacity hover:opacity-90 disabled:opacity-60"
      >
        {resuming ? <Loader2 size={13} className="animate-spin" /> : <RotateCcw size={13} />}
        {resuming ? "Retomando…" : "Retomar pesquisa (com cache)"}
      </button>
    </div>
  );
}
