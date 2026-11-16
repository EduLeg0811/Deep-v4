import { AnimatePresence, motion } from "motion/react";
import { Loader2, PanelLeftOpen, RotateCcw, TriangleAlert } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Composer } from "./components/Composer";
import { CorpusClustersView } from "./components/CorpusClustersView";
import { TermChoice } from "./components/TermChoice";
import { AutoOrbitChoice, byDocs, FieldChoice, FieldModels, PorteiraShell } from "./components/FieldChoice";
import { TermMatch } from "./components/TermMatch";
import { TermSetChoice } from "./components/TermSetChoice";
import { DRAWER_LINGER_MS, Drawer, DrawerTrigger, drawerStatus } from "./components/Drawer";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Results } from "./components/Results";
import { SettingsPanel } from "./components/SettingsPanel";
import { Sidebar, type SidebarTab } from "./components/Sidebar";
import { cx } from "./components/ui";
import { DEFAULT_TYPO, sanitizeTypo, ViewToolbar, type Typography } from "./components/ViewToolbar";
import { api, follow } from "./lib/api";
import { NO_SOURCES, SETTINGS_MODE_KEY, SHOW_HOME_EXTRAS } from "./lib/config";
import { DEFAULT_SETTINGS, fitToOptions, loadSettings, roleValues, useStoredState } from "./lib/settings";
import { usePorteira } from "./lib/usePorteira";
import type { GraphWatchState, HistoryItem, Options, Research, RuntimeMetrics, Settings } from "./lib/types";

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
  const [settings, setSettingsState] = useState<Settings>(loadSettings);
  // o modelo dos sinônimos da IA na porteira (Ajustes › Modelos e esforços): estável entre renderizações
  const fieldModels = useMemo(() => roleValues(settings, ["raro"]), [settings.rareModel, settings.rareEffort]); // eslint-disable-line react-hooks/exhaustive-deps
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [current, setCurrent] = useState<Research | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [serverOk, setServerOk] = useState<boolean | null>(null);
  const [runtime, setRuntime] = useState<RuntimeMetrics | null>(null);
  const [resuming, setResuming] = useState(false);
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
  }, [refreshHistory]);

  const watch = useCallback(
    (id: string) => {
      stopRef.current?.();
      stopRef.current = follow(
        id,
        (r) => setCurrent((c) => (c && c.id !== id ? c : r)),
        () => {
          refreshHistory();
          api
            .get(id)
            .then((r) => setCurrent((c) => (c && c.id !== id ? c : r)))
            .catch(() =>
              // não está mais no servidor: o backend reiniciou no meio (o progresso só fica em memória)
              setCurrent((c) =>
                c && c.id === id && c.status === "running"
                  ? { ...c, status: "error", error: "A pesquisa foi interrompida: o servidor reiniciou durante a execução. Inicie-a de novo." }
                  : c,
              ),
            );
        },
        (patch) => setCurrent((c) => (!c || c.id !== id ? c : { ...c, ...patch })),
      );
    },
    [refreshHistory],
  );

  const stopWatch = useCallback(() => {
    stopRef.current?.();
  }, []);

  const handleStarted = useCallback((job: Research) => {
    setCurrent(job);
    setSideTab("pesquisas");
    refreshHistory();
    watch(job.id);
  }, [refreshHistory, watch]);

  const {
    checking, correction, preview, field, choice, match,
    start, startAll, pickMatch, pickField, pickTerm, pickPlan, pickSet, cancelChoice, abortPending, clearForOpen,
  } = usePorteira({
    settings,
    stopWatch,
    onCurrent: setCurrent,
    onError: setError,
    onStarted: handleStarted,
  });

  // «gerar mesmo assim» (ADR 0002, decisão 13): a mesma pesquisa, com o card pulado forçado e o cache ligado — as
  // bases e os demais cards vêm do cache; só a chamada do card é nova
  const forceCard = async (card: string) => {
    if (!current) return;
    const prev = current.settings;
    const payload: Partial<Settings> = { ...prev, llmCache: true, forceCards: [...new Set([...(prev.forceCards ?? []), card])] };
    try {
      const job = await api.start(current.term, payload);
      handleStarted(job);
    } catch (e) {
      setError((e as Error).message);
    }
  };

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

  const open = async (id: string) => {
    clearForOpen(); // abandona um envio que ainda estava verificando a grafia
    setError(null);
    const seq = ++openSeq.current;
    try {
      const r = await api.get(id);
      if (seq !== openSeq.current) return;
      setCurrent(r);
      if (r.status === "running") watch(id);
      else stopRef.current?.();
    } catch (e) {
      if (seq === openSeq.current) setError((e as Error).message);
    }
  };

  const clearHistory = async () => {
    const res = await api.clearHistory();
    if (current && current.status !== "running") setCurrent(null);
    refreshHistory();
    return res;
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
  const graphState = useGraphWatch(current);
  // o grafo em segundo plano costuma terminar depois da pesquisa: o custo dele (Relatório) vem da pesquisa salva
  const currentId = current?.id;
  const graphCostPending = typeof graphState === "number" && current?.result?.llm?.cost != null && !current.result.llm.byStep?.grafo;
  useEffect(() => {
    if (!graphCostPending || !currentId) return;
    api.get(currentId).then((r) => {
      const llm = r.result?.llm;
      if (llm?.byStep?.grafo) setCurrent((c) => (c && c.id === currentId && c.result ? { ...c, result: { ...c.result, llm } } : c));
    }).catch(() => { /* fica o custo sem o grafo */ });
  }, [graphCostPending, currentId]);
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

  return (
    <div className="flex h-full">
      <AnimatePresence initial={false}>
        {!collapsed && (
          <motion.div
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: sideWidth, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={{ duration: resizing ? 0 : 0.25, ease: [0.2, 0.7, 0.2, 1] }}
            className="relative h-full overflow-hidden"
          >
            <Sidebar
              tab={sideTab}
              onTab={setSideTab}
              settingsPanel={
                <ErrorBoundary label="os Ajustes">
                  <SettingsPanel options={options} settings={settings} setSettings={setSettings} defaults={DEFAULT_SETTINGS}
                    advanced={advancedMode} onAdvanced={chooseMode}
                    onRestore={() => setSourcesTouched(false)} />
                </ErrorBoundary>
              }
              items={history}
              activeId={current?.id ?? null}
              onSelect={open}
              onNew={() => {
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

      <main className="relative h-full flex-1 overflow-y-auto">
        {collapsed && (
          <button
            onClick={() => setCollapsed(false)}
            className="fixed top-4 left-4 z-20 rounded-lg border border-line bg-surface p-1.5 text-muted shadow-sm hover:text-ink"
            title="Mostrar barra lateral"
          >
            <PanelLeftOpen size={17} />
          </button>
        )}

        {current && sideTab !== "corpus" && (
          <ViewToolbar widthLevel={widthLevel} maxLevel={WIDTH_CLASSES.length - 1}
            onCycleWidth={() => setWidth((widthLevel + 1) % WIDTH_CLASSES.length)} typo={typo} onTypo={setTypo} />
        )}

        <FieldModels.Provider value={fieldModels}>
        <AnimatePresence mode="wait">
          {sideTab === "corpus" ? (
            <ErrorBoundary label="o Mapa do Corpus">
              <CorpusClustersView key="corpus-clusters" sources={options?.sources ?? []} onBack={() => setSideTab("pesquisas")} />
            </ErrorBoundary>
          ) : field ? (
            <FieldChoice key={`field-${field.seq}`} term={field.term} sources={field.sources} cache={settings.llmCache !== false}
              familyMax={settings.familyMax} onPick={pickField} onCancel={cancelChoice} />
          ) : match ? (
            <TermMatch key="match" typed={match.typed} presence={match.presence} options={match.options} ai={match.ai}
              models={match.models} failed={match.failed} onPick={pickMatch} onCancel={cancelChoice} />
          ) : choice?.auto && (settings.termScope ?? "ask") === "ask" && !choice.answered ? (
            <PorteiraShell key="set-orbit" heading="O que vamos estudar?" label="Escolher o que a pesquisa estuda e os termos da busca" onCancel={cancelChoice}>
              <AutoOrbitChoice typed={choice.typed} head={choice.auto.head} terms={choice.auto.terms}
                sources={settings.sources.filter((id) => id !== NO_SOURCES)} cache={settings.llmCache !== false} familyMax={settings.familyMax} onPick={pickSet} />
            </PorteiraShell>
          ) : choice?.auto ? (
            <TermSetChoice key="set" typed={choice.typed} head={choice.auto.head} terms={choice.auto.terms} onCancel={cancelChoice}
              onPick={(h, extra) => {
                // sem as órbitas: com a ideia, a Família do funil é a da lista (1.4.149)
                const auto = choice.auto!;
                return pickSet(h, extra, choice.answered || settings.termScope === "literal" ? undefined : {
                  scope: "campo", familyForms: byDocs(auto.terms.filter((t) => t.kind === "family").map((t) => ({ form: t.term, docs: t.docs })), new Set()).slice(0, Math.max(40, (settings.familyMax ?? 12) * 2)) });
              }} />
          ) : choice ? (
            <TermChoice key="choice" typed={choice.typed} options={choice.options} typedFirst={choice.typedFirst} typedReason={choice.typedReason} multi={choice.multi} cohesion={choice.cohesion} joined={choice.joined} plan={choice.plan} presence={choice.presence} preview={preview} onPick={pickTerm}
              readMissed={choice.readMissed} onRetry={() => start(choice.typed)}
              askField={(settings.termScope ?? "ask") === "ask"} autoNext={choice.autoNext ?? undefined} onPickSet={pickSet} sources={settings.sources.filter((id) => id !== NO_SOURCES)} cache={settings.llmCache !== false}
              familyMax={settings.familyMax} onPlan={(a) => pickPlan(false, a)} onPlanAll={(a) => pickPlan(true, a)} onCancel={cancelChoice} />
          ) : !current ? (
            <motion.div
              key="home"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.3 }}
              className="mx-auto flex min-h-full max-w-3xl flex-col justify-center px-6 py-16"
            >
              <div className="mb-8 text-center">
                <div className="mx-auto mb-5 flex w-fit items-center gap-1.5">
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
                <p className="mt-2 text-[15px] text-muted">
                  Qual tema da Conscienciologia vamos investigar a fundo hoje?
                </p>
              </div>
              <Composer
                settings={settings}
                sources={options?.sources ?? []}
                advanced={advancedMode}
                showSourcesHint={!sourcesTouched}
                onSubmit={start}
                onLexicalQuery={(q) => setSettings({ ...settings, lexicalQuery: q })}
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
              {(current.status === "error" || current.status === "cancelled") && (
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
                <Results research={current} typo={typo} viewMode={settings.viewMode} onResearch={start} onResearchAll={startAll} onForceCard={forceCard} allSources={options?.sources ?? []} graphState={graphState} prices={options?.prices} />
              </ErrorBoundary>
              {error && <ErrorBox msg={error} />}
            </motion.div>
          )}
        </AnimatePresence>
        </FieldModels.Provider>
      </main>

      {!drawerShown && current && !porteiraOpen && (
        <DrawerTrigger research={current} graphState={graphState} onClick={() => { setSlowExit(false); setLinger(false); setDrawerOpen(true); }} />
      )}
      <Drawer
        research={porteiraOpen ? null : current}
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
  const id = research?.status === "done" && research.settings.graphPrefetch !== false ? research.id : null;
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
