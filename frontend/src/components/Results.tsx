import { AnimatePresence, motion } from "motion/react";
import { CitationsProvider } from "../lib/citations";
import { registerFormDisplay } from "../lib/forms";
import { NO_SOURCES } from "../lib/config";
import { Blocks, BookA, Feather, FileText, NotebookPen, SearchCode, PieChart, Brain, GitMerge, Languages, Layers, Lightbulb, Library, ListTree, Map as MapIcon, Network, Orbit, Search, Share2, Telescope, TreeDeciduous } from "lucide-react";
import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { fold } from "../lib/text";
import { MODULE_TONES, toneVars } from "../lib/tones";
import { useMultiSelection } from "../lib/useMultiSelection";
import type { Citation, GraphWatchState, ModuleResult, Prices, Research, ResearchResult } from "../lib/types";
import { InfoTip, Markdown, TabToneContext, ToneCard } from "./ui";
import { DEFAULT_TYPO, type Typography } from "./ViewToolbar";
import { DEFAULT_VIEW_MODE, ViewModeContext, type ViewMode } from "../lib/viewMode";
import { ResultsLayout } from "./ViewMode";

import { ErrorBoundary } from "./ErrorBoundary";
import { DossieView, dossieCardCount } from "./DossieView";
import { DidacticMapView, didacticMapCount } from "./DidacticMapView";
import { EntriesShowcase, EntryPane, ThoughtsShowcase } from "./Showcase";
import { thesaurusCardCount, ThesaurusView } from "./ThesaurusView";
import { familyCount, FamilyView, useFamily } from "./FamilyView";
import { ComparisonTables } from "./ComparisonTables";
import { ReportView } from "./ReportView";
import { CadernoView } from "./CadernoView";
import { blocosCount, blocosOf, BlocosView } from "./BlocosView";
import { CanonView } from "./CanonView";
import { CitationPane } from "./CitationPane";
import { InterdisciplinarAreaCards, InterdisciplinarSummary, visibleInterAreas } from "./results/InterdisciplinarView";
import { sistCount, SistematizacaoView } from "./SistematizacaoView";
import { SidePanelLayout } from "./SidePanel";
import { ConceptTabs, RELATION_TAB } from "./ConceptTabs";
import { APROF_MODULES, AssocList, capFirst, INTER_MODULES, NEO_MODULES, legacySinonimia, LIST_MODULES, MODULE_ICONS, MODULE_ORDER, moduleTitle, NumberedList, TypedAxisList } from "./results/modules";
import { Skeleton, type Tab } from "./results/shared";
import { Panorama, Panoramas, SourceBlock } from "./results/lexical";
import { ExpandedLexical, expandedOf } from "./results/expanded";
import { SearchTerms } from "./results/SearchTerms";
import { FocusCard } from "./results/FocusCard";
import { commonTerms, PairLinks } from "./results/PairLinks";
import { semCitations, SemanticList } from "./results/semantic";
import { LiteralPill, RelationDefinitionCard, unlabeled } from "./results/Definologia";
import { InlineCorpus } from "../lib/text";
import { ResultsHeader } from "./results/Header";
import { TAB_OFF_MSG, TabBar, tabOff, type TabSpec } from "./results/TabBar";
import { ALL_TABS, tabOn } from "../lib/tabs";
import { TabHeader } from "./results/TabHeader";
import { makeAudit } from "./results/audits";
import { EquivalentsCard, equivalentsOf } from "./results/Equivalents";
import { HitsPill, neologiaCount, NeologiaView, neoShown } from "./results/NeologiaView";
import { NeoHitsPane, type NeoHitsSpec } from "./results/NeoHitsPane";
import { AuditContext, type AuditEnv } from "../lib/audit";

const REL = RELATION_TAB;
const nParas = (n: number) => `${n.toLocaleString("pt-BR")} parágrafo${n === 1 ? "" : "s"}`;
// o grafo (force-graph + d3) só é baixado quando a aba Grafos é aberta
const GraphView = lazy(() => import("./GraphView").then((m) => ({ default: m.GraphView })));
const EMPTY_RESULT: ResearchResult = { modules: {} };
// abas cujos cards têm regra própria de cores (cada obra, cada verbete, cada pensata)
// 1.5.004: a etapa de que cada aba depende (a aba vazia por erro da etapa diz que ela falhou)
const TAB_STEPS: Partial<Record<Tab, string>> = { lexica: "lexica", semantica: "semantica", neo: "neologia",
  dossie: "dossie", sist: "sistema", verbetes: "vitrines", pensatas: "vitrines", grafo: "grafo", base: "dossie" };
const OWN_TONE_TABS: Tab[] = ["lexica", "lexexp", "semantica", "verbetes", "pensatas", "familia"];
// abas cujo texto cita o corpus [T#]: o trecho clicado abre no painel de citações (nas outras, numa janela junto à marca);
// a Terminologia é análise linguística, sem citações
const CITE_TABS: Tab[] = ["mapa", "dossie", "aprof", "inter", "sist", "neo", "blocos"];

export function Results({ research, typo = DEFAULT_TYPO, viewMode = DEFAULT_VIEW_MODE, onResearch, onResearchAll, onForceCard, allSources = [], graphState = null, prices }: {
  research: Research;
  /** Tabela de preços da OpenAI (Relatório). */
  prices?: Prices;
  /** Grafo em construção em segundo plano ("building"), erro ("error") ou total de termos. */
  graphState?: GraphWatchState;
  allSources?: { indexId: string; label: string }[];
  typo?: Typography;
  /** Exibição global (Ajustes); cada aba pode ter a sua. */
  viewMode?: ViewMode;
  onResearch?: (term: string) => void;
  /** A mesma pesquisa em todas as obras (termo raro nas marcadas). */
  onResearchAll?: (term: string) => void;
  /** «Gerar mesmo assim»: refaz a pesquisa com o card pulado pelo Orquestrador (o resto vem do cache). */
  onForceCard?: (card: string) => void;
}) {
  const [tab, setTab] = useState<Tab>("geral");
  // exibição própria de cada aba (vence a global até "seguir o ajuste global"); lembrada no navegador
  const [tabViews, setTabViews] = useState<Partial<Record<Tab, ViewMode>>>(() => {
    try { return JSON.parse(localStorage.getItem("dr.tabViews") || "{}"); } catch { return {}; }
  });
  const setTabView = (t: Tab, v: ViewMode | null) => setTabViews((cur) => {
    const next = { ...cur };
    if (v) next[t] = v; else delete next[t];
    try { localStorage.setItem("dr.tabViews", JSON.stringify(next)); } catch { /* sem armazenamento */ }
    return next;
  });
  const [openSrc, setOpenSrc] = useState<Record<string, boolean>>({});
  // trecho aberto no painel de citações: segue aberto ao passar entre as abas com citações; outra pesquisa o fecha
  const [cite, setCite] = useState<{ rid: string; id: string } | null>(null);
  const citeOpen = cite?.rid === research.id ? cite.id : null;
  const setCiteOpen = useCallback((id: string | null) => setCite(id ? { rid: research.id, id } : null), [research.id]);
  // aba Neologia: os trechos dos encontrados com uma forma (o pill das listas), no lugar do trecho citado; um fecha o outro
  const [neoHitsAt, setNeoHitsAt] = useState<{ rid: string; spec: NeoHitsSpec } | null>(null);
  const neoHits = neoHitsAt?.rid === research.id ? neoHitsAt.spec : null;
  // o mesmo pill ou subtítulo de novo fecha o painel (1.4.153)
  const openNeoHits = useCallback((spec: NeoHitsSpec) => {
    setCite(null);
    setNeoHitsAt((cur) => (cur?.rid === research.id && cur.spec.id === spec.id ? null : { rid: research.id, spec }));
  }, [research.id]);
  const openCite = useCallback((id: string | null) => { setNeoHitsAt(null); setCiteOpen(id); }, [setCiteOpen]);
  const citeTab = CITE_TABS.includes(tab);
  // o item das listas (Busca léxica, Busca semântica, Verbetes, Pensatas) aberto no painel lateral, cada aba com o seu
  // (outra pesquisa os fecha)
  const [reading, setReading] = useState<{ rid: string; open: Partial<Record<Tab, string>> }>({ rid: research.id, open: {} });
  const readOpen = reading.rid === research.id ? reading.open[tab] ?? null : null;
  const setReadOpen = useCallback((key: string | null) => setReading((r) => ({
    rid: research.id, open: { ...(r.rid === research.id ? r.open : {}), [tab]: key ?? undefined },
  })), [research.id, tab]);
  const base = research.result ?? EMPTY_RESULT;
  const r0 = base;
  registerFormDisplay(r0.formDisplay);  // a grafia exibida das formas coladas pelo vocabulário (lib/forms.ts)
  const {
    rAll, multi, setPartSel, relRunning, relAvail, perConcept, conceptParts, sel, part, r,
    selectedError, rare, re, conceptLex, lexSources, lexItems, sourceIndex, lexRe,
    canon, famTerm, wordTerm, termMods, sist, conceptOf,
  } = useMultiSelection(research, r0, tab, allSources.length);
  const [megacons, setMegacons] = useState(0); // cliques no botão Megacons do Caderno (a aba aplica a seleção)
  // o termo raro (pesquisa de um conceito): de onde a base tirou mais trechos e, se em todas as obras há mais, refazer nelas
  const rareTerm = !multi && r.lexical?.rare?.rare ? r.lexical.rare : null;
  const rareNote = rareTerm && (
    <div className="rounded-lg bg-[var(--tone-clay-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-clay-fg)]">
      «{research.term}» é raro nas obras marcadas ({nParas(rareTerm.paragraphs)}
      {rareTerm.all > rareTerm.paragraphs ? `; ${nParas(rareTerm.all)} em todas as obras` : ""}): a base leu também
      {rareTerm.synonyms?.length ? <> os sinônimos do corpus {rareTerm.synonyms.map((x) => `«${x.form}» (${x.docs})`).join(", ")} e</> : ""}
      {" "}a busca semântica do termo{rareTerm.semanticRead ? ` (${nParas(rareTerm.semanticRead)})` : ""}.
      {rareTerm.all > rareTerm.paragraphs && onResearchAll && research.status !== "running" && (
        <button type="button" onClick={() => onResearchAll(research.term)}
          className="ml-2 rounded-full border border-[var(--tone-clay-bd)] px-2.5 py-0.5 text-[12px] hover:bg-surface">
          Refazer em todas as obras
        </button>
      )}
    </div>
  );
  const relNote = (rAll.relation?.inferred || rare.length > 0) && (
    <p className="rounded-lg bg-[var(--tone-clay-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-clay-fg)]">
      {rAll.relation?.inferred && <>Nenhum parágrafo das obras selecionadas reúne os conceitos: a relação abaixo foi
        <b> inferida</b> do que os trechos dizem de cada um (aba Canônica), não de uma passagem que os trate juntos. </>}
      {rare.map(([c, v]) => (
        <span key={c} className="block">
          «{c}» é raro nas obras ({v.paragraphs.toLocaleString("pt-BR")} parágrafos): a busca leu também os sinônimos
          do corpus {v.synonyms.map((x) => `«${x.form}» (${x.docs})`).join(", ")} e a busca semântica.
        </span>
      ))}
    </p>
  );
  const selector = multi && (multi.mode === "each" || perConcept) && (
    <ConceptTabs parts={conceptParts} withParts showRelation={!perConcept && relAvail} value={sel ?? REL} onChange={setPartSel} />
  );
  const openKey = (id: string) => `${sel ?? ""}|${id}`;
  const semItems = r.semantic?.items ?? [];
  const semCites = useMemo(() => semCitations([...(r.semantic?.items ?? []), ...(r.semantic?.more ?? [])]), [r.semantic]);
  // as pensatas: o § é o nº do parágrafo no Léxico de Ortopensatas (as vizinhas são as pensatas ao lado)
  const thoughtCites = useMemo(() => new Map([...(r.pensatas ?? []), ...(r.pensatasMore ?? [])].map((it): [string, Citation] => [it.id, {
    id: it.id, source: "Léxico de Ortopensatas", indexId: "lo", row: it.number ?? null, title: it.title ?? "", page: it.page,
    number: it.number, text: it.text,
  }])), [r.pensatas, r.pensatasMore]);
  const running = research.status === "running";
  // ADR 0004, fase 8: com a aba «Compreensão (blocos)» marcada, os blocos substituem os cards de conteúdo de hoje
  // (Atributos, Parafatos, Campos, Descritores, Casuística, Sistematização); Antonimologia, Autopesquisa e
  // Desambiguação seguem com os cards de hoje
  const blocosSubst = !!research.settings.tabs?.includes("blocos");
  const substNote = blocosSubst && (
    <p className="rounded-lg bg-[var(--tone-lav-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-lav-fg)]">
      Nesta pesquisa os cards de conteúdo saem montados dos blocos, na aba{" "}
      <button type="button" onClick={() => setTab("blocos")} className="underline underline-offset-2">Compreensão (blocos)</button>.
    </p>
  );
  const stepStatus = (id: string) => research.steps.find((s) => s.id === id)?.status;
  // o nome da entrada do glossário só vale quando é o próprio termo (outra grafia)
  const entry = rAll.glossary?.matchedTerm ?? "";
  const displayTerm = rAll.definologia?.verbete || (fold(entry).trim() === fold(research.term).trim() ? entry : "") || research.term;

  const scopeIds = useMemo(() => research.settings.sources.filter((id) => id !== NO_SOURCES), [research.settings.sources]);
  const family = useFamily(famTerm, scopeIds, research.status === "done" || tab === "familia");
  // card com conteúdo: os que vieram só com o aviso (sem evidência no corpus) ou com erro não entram nas contagens
  const filled = (k: string) => !!r.modules[k]?.content?.trim();
  const expanded = expandedOf(r, rAll, research.term);
  // o verso dos cards: como cada um foi feito nesta pesquisa (no conceito escolhido, as chamadas dele)
  // (os cards são filhos deste componente: refazem-se com ele, sem memo)
  const auditEnv: AuditEnv = {
    get: makeAudit({ research, rAll, r, part: multi && sel !== REL ? sel ?? "" : "", isRel: sel === REL, canon,
      reading: multi ? (sel === REL ? undefined : part?.reading) : rAll.reading, sist }),
    researchId: research.id, settings: research.settings, byCard: rAll.llm?.byCard, stepModels: rAll.llm?.stepModels,
    cardRuns: rAll.cardRuns,
    running: research.status === "running",
  };
  // a aba Neologia: a do conceito escolhido (na relação «A e B», o da Terminologia)
  const neoPart = multi ? rAll.parts?.find((p) => p.term === (sel && sel !== REL ? sel : conceptOf("terminologia"))) : undefined;
  const neo = multi ? neoPart?.neologia : rAll.neologia;
  const neoMods = multi ? legacySinonimia(neoPart?.modules ?? {}) : r.modules;
  const tabsAll: TabSpec[] = [
    // grupos: síntese (conceito → aprofundamento → interrelações → sistematização → léxico/neologia) | leituras | vitrines | explorar | auditoria
    { id: "geral", label: "Visão geral", icon: <Telescope size={14} />, tone: "clay", group: 0 },
    ...(multi?.mode !== "relation" ? [
      { id: "mapa", label: "Mapa", icon: <MapIcon size={14} />, tone: "teal", group: 0,
        count: sel === REL ? undefined : didacticMapCount(r) } as TabSpec,
      { id: "dossie", label: "Dossiê", icon: <FileText size={14} />, tone: "indigo", group: 0,
        count: sel === REL ? undefined : dossieCardCount(r.dossie ?? "") || undefined } as TabSpec,
    ] : []),
    // a relação entre conceitos (consulta «A e B») mostra tudo na Compreensão: a Interrelações é por conceito
    { id: "aprof", label: "Compreensão", icon: <Brain size={14} />, tone: "lav", group: 0,
      count: (sel === REL ? dossieCardCount(r.dossie ?? "") : APROF_MODULES.filter((k) => !INTER_MODULES.includes(k) && !NEO_MODULES.includes(k) && filled(k)).length) || undefined },
    // ADR 0004, fase 5: os cards montados dos blocos em JSON, ao lado das abas de hoje (só nas pesquisas com blocos)
    // fase 6: só quando a pesquisa produziu os blocos novos (a aba marcada ou o Ajuste blocosNovos)
    ...(rAll.blocos && Object.keys(rAll.blocos).length && (research.settings.tabs?.includes("blocos") || research.settings.blocosNovos) ? [
      { id: "blocos", label: "Compreensão (blocos)", icon: <Blocks size={14} />, tone: "lav", group: 0,
        count: sel === REL ? undefined : blocosCount(blocosOf(rAll.blocos, multi ? sel : research.term)?.blocos) || undefined } as TabSpec,
    ] : []),
    { id: "inter", label: "Interrelações", icon: <Share2 size={14} />, tone: "amber", group: 0,
      count: multi?.mode === "relation" ? ((rAll.relation?.pairVerbetes?.length ? 1 : 0) + (commonTerms(rAll.thesaurus?.expand?.concepts ?? []).length ? 1 : 0)) || undefined
        : sel === REL ? undefined : (INTER_MODULES.filter(filled).length + visibleInterAreas(r.modules.especialidades?.interAreas).length) || undefined },
    // a sistematização só nas pesquisas que a fizeram (a partir da 1.4.47, ligada nos Ajustes)
    ...(sist || (stepStatus("sistema") && stepStatus("sistema") !== "skipped") ? [
      { id: "sist", label: "Sistematização", icon: <ListTree size={14} />, tone: "plum", group: 0,
        count: sel === REL ? undefined : sistCount(sist) || undefined } as TabSpec,
    ] : []),
    // a palavra dentro do corpus (1.4.135): definições, origem, outros nomes, opostos, descritores, locuções, derivados
    { id: "neo", label: "Neologia", icon: <Feather size={14} />, tone: "olive", group: 0,
      count: sel === REL ? undefined : neologiaCount(neo, [...NEO_MODULES, "termos_associados"].filter((k) => !!neoMods[k]?.content?.trim()).length) },
    { id: "cosmo", label: "Terminologia", icon: <Languages size={14} />, tone: "sage", group: 0, count: Object.keys(termMods).filter((k) => !APROF_MODULES.includes(k) && k !== "termos_associados" && k !== "definicao_editorial" && !!termMods[k]?.content?.trim()).length || undefined },
    { id: "lexica", label: "Busca léxica", icon: <Search size={14} />, tone: "sky", group: 1, count: r.lexical?.totalFound },
    // as outras formas do campo semântico (a Busca léxica fica com o termo e as flexões): só na consulta de um conceito
    ...(!multi && (expanded.also.length || expanded.forms.length) ? [
      { id: "lexexp", label: "Léxica expandida", icon: <SearchCode size={14} />, tone: "sky", group: 1, count: expanded.total || undefined } as TabSpec,
    ] : []),
    // a busca semântica só aparece quando foi executada (Tipo de pesquisa nos Ajustes)
    ...(research.settings.searchType === "lexical" || stepStatus("semantica") === "skipped" ? [] : [
      { id: "semantica", label: "Busca semântica", icon: <Network size={14} />, tone: "teal", group: 1, count: semItems.length || undefined } as TabSpec,
    ]),
    { id: "verbetes", label: "Verbetes", icon: <Library size={14} />, tone: "amber", group: 2, count: r.verbetes?.length || undefined },
    { id: "pensatas", label: "Pensatas", icon: <Lightbulb size={14} />, tone: "rose", group: 2, count: r.pensatas?.length || undefined },
    // o Thesaurus já calculado pela pesquisa (num conceito de uma consulta «A e B», só depois de aberto: sem número)
    { id: "thesaurus", label: "Thesaurus", icon: <BookA size={14} />, tone: "indigo", group: 3,
      count: thesaurusCardCount(multi && sel !== REL ? undefined : r.thesaurus?.expand,
        0) },
    { id: "familia", label: "Família Léxica", icon: <TreeDeciduous size={14} />, tone: "sage", group: 3, count: familyCount(family.data) },
    // só o nó do próprio termo, sem ligações, não é grafo: sem número
    { id: "grafo", label: "Grafos", icon: <Orbit size={14} />, tone: "plum", group: 3, count: typeof graphState === "number" && graphState > 1 ? graphState : undefined },
    // os trechos que a síntese e as seções sobre o conceito leram (pesquisas antigas não a têm)
    ...(canon || running ? [{ id: "base", label: "Canônica", icon: <Layers size={14} />, tone: "olive", group: 4, count: canon?.items.length } as TabSpec] : []),
    { id: "relatorio", label: "Relatório", icon: <PieChart size={14} />, tone: "teal", group: 4 },
    { id: "caderno", label: "Caderno", icon: <NotebookPen size={14} />, tone: "clay", group: 4 },
  ];
  // 1.5.004: a aba sem material (desligada nos Ajustes ou vazia) fica esmaecida na barra, com o motivo; continua
  // clicável. 1.5.039: o Caderno desligado sai sob demanda, na aba; na Relação da consulta «A e B», a Compreensão e as
  // Interrelações mostram a relação, que sai sempre
  const disabled = ALL_TABS.filter((t) => !tabOn(t, research.settings) && t !== "caderno" && t !== "blocos"
    && !(sel === REL && (t === "aprof" || t === "inter"))) as Tab[];
  const tabs: TabSpec[] = tabsAll.map((t) => ({ ...t, off: tabOff(t, {
    running,
    disabled,
    // o Thesaurus de um conceito da consulta «A e B» e a Família só têm número depois de carregados; o Grafo, se foi pulado
    alsoCounted: [...(!multi ? ["thesaurus" as Tab] : []), ...(family.data ? ["familia" as Tab] : []),
      ...(stepStatus("grafo") === "skipped" ? ["grafo" as Tab] : [])],
    skip: sel === REL ? ["dossie", "cosmo", "neo", "aprof", "inter", "sist"] : [],
    failed: [
      ...(Object.entries(TAB_STEPS) as [Tab, string][]).filter(([, step]) => stepStatus(step) === "error").map(([id]) => id),
      ...(graphState === "error" ? ["grafo" as Tab] : []),
    ],
  }) }));

  const pickSource = (id: string) => {
    setTab("lexica");
    setOpenSrc((o) => ({ ...o, [openKey(id)]: true }));
    setTimeout(() => document.getElementById(`src-${id}`)?.scrollIntoView({ behavior: "smooth" }), 120);
  };
  const mode = tabViews[tab] ?? viewMode;
  const allOpen = lexSources.every((s) => openSrc[openKey(s.indexId)] ?? false);

  // 1.4.224: a Definição nuclear abre a aba Dossiê (antes, num card da Compreensão), com a nota da definição composta
  const defNote = !multi ? rAll.dossieComposite?.note : undefined;
  // sem verbete homônimo, a definição do glossário vai para a Definologia da Neologia (1.4.156), com o pill
  const glossaryDef = r.definologia ? null
    : r.glossary?.primary ?? (r.glossary?.context ? { text: r.glossary.context, source: r.glossary.source, citation: "" } : null);
  const glossaryItem = glossaryDef ? (
    <>«<InlineCorpus text={unlabeled(glossaryDef.text)} />»<LiteralPill text={glossaryDef.text} citations={rAll.citations} /></>
  ) : null;
  // na relação: a definição da relação inteira e a de cada conceito
  const relDefWaiting = running && !rAll.relation?.done;
  const relDefCard = (rAll.relation?.definologia || relDefWaiting) && (
    <RelationDefinitionCard def={rAll.relation?.definologia} waiting={relDefWaiting} citations={rAll.citations} />
  );


  // o texto de um card (ou a sua interpretação editorial), no formato do card
  const body = (key: string, text: string, mod?: ModuleResult) =>
    key === "especialidades" && visibleInterAreas(mod?.interAreas).length > 0 && mode !== "text" ? (
      <InterdisciplinarSummary areas={mod!.interAreas!} onResearch={onResearch} />
    ) : (key === "analogias_atributos" || key === "analogias_antagonicos") && mode !== "text" ? (
      <TypedAxisList moduleKey={key} text={text} onResearch={onResearch} />
    ) : LIST_MODULES[key] ? (
      <NumberedList
        text={text}
        columns={LIST_MODULES[key] === 2 && mode !== "cards"}
        onResearch={key === "especialidades" || key === "sinonimologia" ? onResearch : undefined}
      />
    ) : (
      <Markdown onResearch={key.startsWith("analogias_") || key === "desambiguacao" || key === "descritores" || key === "casuistica" || key === "autopesquisa" ? onResearch : undefined}>{text}</Markdown>
    );

  // o aviso «Lido como…» (neologismo, sigla ou termo fora dos dicionários) vale para a aba inteira: só no primeiro card
  const firstBridgeKey = MODULE_ORDER.filter((k) => k !== "termos_associados" && k !== "definicao_editorial" && !APROF_MODULES.includes(k))
    .find((k) => r.modules[k]?.content && r.modules[k]?.bridge);
  const renderModule = (key: string, i: number, from?: ModuleResult, suffix = "", exclude?: Set<string>) => {
                const mod = from ?? r.modules[key];
                const tone = MODULE_TONES[key];
                return (
                  <motion.div key={key + suffix} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: i * 0.04 }}>
                    <ToneCard tone={tone} icon={MODULE_ICONS[key]} title={(exclude ? "Outros termos associados" : moduleTitle(key, mod)) + suffix} audit={`mod:${key}`}
                      aside={mod?.ms ? (
                        <span className="flex items-center gap-2">
                          {/* o tempo de cada seção fica no Relatório; só os Termos Associados (aba Thesaurus) o mostram aqui */}
                          <span className="text-[11px] text-muted">
                            {key === "termos_associados"
                              ? `${mod.paragraphs ? `${mod.paragraphs} ${mod.hits ? "trechos da base canônica" : "parágrafos"} · ` : ""}${(mod.ms / 1000).toFixed(1).replace(".", ",")} s`
                              : mod.paragraphs ? `${mod.paragraphs} parágrafos · ${mod.scope}` : ""}
                          </span>
                          {key === "termos_associados" && (
                            <>
                              <InfoTip label="Como esta lista é montada">
                                <p className="mb-1 font-semibold">Como esta lista é montada</p>
                                <p className="text-muted">
                                  {mod.hits ? "Nos trechos da base canônica, conta" : "Nos parágrafos que contêm o termo, conta"} os derivados do mesmo radical (ex.: maxiproéxis),
                                  as locuções (ex.: proéxis grupal) e os trechos que o autor destacou em negrito ou itálico.
                                  A nota favorece os termos frequentes junto ao conceito <i>e</i> específicos dele (os genéricos
                                  perdem pontos). Saem os sinônimos do próprio conceito e as palavras genéricas demais; na aba Neologia, também os que os cards Neologismos derivados, Locuções e Formas já mostram. Dos 50
                                  melhores, a IA escolhe até 20 e descreve cada um; a ordem é a da IA. «Mostrar mais» traz os
                                  candidatos seguintes, sem descrição. {mod.hits
                                    ? "O pill dá quantos desses trechos trazem o termo (ou um sinônimo dele) e os abre no painel."
                                    : "O número é de parágrafos em que o termo aparece junto com o conceito."}
                                </p>
                              </InfoTip>
                            </>
                          )}
                        </span>
                      ) : null}
                      className="h-full">
                      {/* o card refeito a pedido do Orquestrador: uma marca discreta (o motivo está no verso) */}
                      {mod?.review?.status === "refeito" && (
                        <p className="mb-1.5 text-[11px] tracking-wide text-muted uppercase" title={mod.review.motivo}>refeito pelo Orquestrador</p>
                      )}
                      {/* o termo-cabeça a que a Terminologia se refere, como entrada de dicionário */}
                      {mod?.content && key === "definicao_lexicografica" && wordTerm && (
                        <p className="mb-2 font-serif text-[1.45rem] leading-tight font-semibold text-[var(--tone)]">{capFirst(wordTerm)}</p>
                      )}
                      {/* neologismo ou sigla: o card leu o equivalente comum (ou a forma por extenso) */}
                      {mod?.content && mod.bridge && (tab !== "cosmo" || key === firstBridgeKey) && (
                        <p className="mb-2.5 rounded-lg bg-[var(--tone-bg)] px-2.5 py-1.5 text-[12.5px] leading-snug text-muted">
                          Lido como <span className="font-serif text-[13.5px] text-ink">«{mod.bridge.read}»</span>
                          {mod.bridge.kind === "expansion" ? ", a forma por extenso da sigla" : ", o equivalente na língua comum segundo o corpus"}
                          {" "}(«{wordTerm || research.term}» não está nos dicionários gerais).
                        </p>
                      )}
                      {mod?.content && key === "termos_associados" ? <AssocList text={mod.content} more={mod.contentMore} exclude={exclude}
                          pill={mod.hits ? (t) => {
                            const name = Object.keys(mod.hits!).find((k) => fold(k) === fold(t)) ?? t;
                            const hits = mod.hits![name] ?? [];
                            return <HitsPill id={`assoc:${name}`} form={name} docs={hits.length} hits={hits}
                              onHits={tab === "neo" ? openNeoHits : undefined} open={neoHits?.id === `assoc:${name}`} />;
                          } : undefined} />
                        : mod?.skipped ? (
                        // pulado pelo Orquestrador: recolhido, com o motivo e «gerar mesmo assim»
                        <div className="text-sm text-muted">
                          <p>Não gerado: o Orquestrador julgou este card irrelevante para a consulta. <i>{mod.skipped.motivo}</i></p>
                          {onForceCard && research.status !== "running" && (
                            <button type="button" onClick={() => onForceCard(key)}
                              className="mt-2 rounded-full border border-[var(--tone-bd)] px-2.5 py-0.5 text-[12px] text-[var(--tone)] hover:bg-[var(--tone-bg)]">
                              Gerar mesmo assim
                            </button>
                          )}
                        </div>
                      ) : mod?.content ? body(key, mod.content, mod) : mod?.note ? (
                        <>
                          <p className="text-sm text-muted">{mod.note}</p>
                          {mod.editorial && (
                            // sem base: a interpretação editorial, uma linha em branco abaixo do aviso
                            <div className="mt-5">
                              {/* mesmo estilo da «Definição editorial» da Definologia */}
                              <p className="mb-2 font-serif text-[1.05rem] leading-relaxed text-ink"><b><i>Interpretação editorial:</i></b></p>
                              {body(key, mod.editorial)}
                            </div>
                          )}
                        </>
                      ) : mod?.error ? (
                        <p className="text-sm text-[var(--tone-rose-fg)]">{mod.error}</p>
                      ) : mod?.ms != null ? (
                        // terminou sem conteúdo (pesquisas antigas não traziam aviso): não fica em «carregando»
                        <p className="text-sm text-muted">{key === "termos_associados" ? "Nenhum termo associado encontrado." : "Sem conteúdo nesta pesquisa."}</p>
                      ) : <Skeleton lines={4} />}
                    </ToneCard>
                  </motion.div>
                );
  };

  return (
    <div className="space-y-6">
      <ResultsHeader research={research} result={rAll} displayTerm={displayTerm} />

      <TabBar tabs={tabs} tab={tab} onTab={setTab} graphState={graphState} mode={mode}
        onMode={(v) => setTabView(tab, v)} onResetMode={tabViews[tab] ? () => setTabView(tab, null) : undefined} />

      <ViewModeContext.Provider value={mode}>
      <AuditContext.Provider value={auditEnv}>
      <CitationsProvider items={rAll.citations} onOpen={citeTab ? openCite : undefined} active={citeTab ? citeOpen : null}>
      <AnimatePresence mode="wait">
        <motion.div
          key={tab}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.2 }}
          className="space-y-5"
          // zoom escala texto, espaçamentos e ícones dos cards juntos, preservando as proporções.
          // o grafo (canvas) fica fora do zoom: o zoom CSS deslocaria as coordenadas do mouse
          style={tab === "grafo" ? undefined : {
            zoom: typo.fontScale,
            ["--prose-lh" as string]: typo.lineHeight,
            ["--prose-pgap" as string]: typo.paraSpacing,
          }}
        >
          {/* os cards seguem a cor da aba, salvo nas abas com regra própria de cores (as cores das obras, as dos cards) */}
          <TabToneContext.Provider value={OWN_TONE_TABS.includes(tab) ? null : tabs.find((t) => t.id === tab)?.tone ?? null}>
          <ErrorBoundary resetKey={`${research.id}:${tab}:${sel ?? ""}`} label="esta aba">
          <TabHeader spec={tabs.find((t) => t.id === tab)}
            title={tab === "geral" && rAll.focus ? "Foco e panorama" : tab === "inter" && multi?.mode === "relation" ? "O par no corpus" : undefined}
            text={tab === "inter" && multi?.mode === "relation"
              ? "Os verbetes da Enciclopédia que tratam do par e os termos que fazem ponte entre os conceitos; a relação em si está na Compreensão."
              : tab !== "geral" ? undefined : rAll.focus
              ? "Os termos buscados, a resposta ao foco da consulta pelos trechos do corpus que tratam dele e quantos parágrafos com o termo cada obra traz."
              : r.lexical?.skipped
              ? "Quantos trechos da busca semântica cada obra traz (a pesquisa era só semântica); a contagem do termo literal vem no rodapé."
              : research.settings.searchType === "hybrid"
                ? "Quantos parágrafos com o termo cada obra selecionada traz e, abaixo, os trechos da busca semântica. Clique numa obra para ver os trechos na Busca léxica."
                : undefined}
            aside={tab === "caderno" && research.status === "done" ? (
            <button onClick={() => setMegacons((n) => n + 1)} style={toneVars("sage")}
              title="Marca a Visão geral e a Busca léxica e gera o .docx no template MEGACONS"
              className="rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-1 text-[12.5px] font-semibold text-[var(--tone)] hover:brightness-[0.97]">
              Megacons
            </button>
          ) : undefined} />
          {/* abas com marcas [T#]: o trecho clicado abre no painel lateral, com os parágrafos vizinhos */}
          <SidePanelLayout storageKey="dr.citePanelWidth" label="painel de citações"
            panel={tab === "neo" && neoHits ? (
              <div className="hidden lg:block">
                <NeoHitsPane spec={neoHits} canon={multi ? neoPart?.canon : rAll.canon} onClose={() => setNeoHitsAt(null)} />
              </div>
            ) : citeTab && citeOpen ? (
              // em tela estreita, o trecho abre na janela junto à marca: o painel desceria para o fim da página
              <div className="hidden lg:block">
                <CitationPane id={citeOpen} onPick={setCiteOpen} onClose={() => setCiteOpen(null)} />
              </div>
            ) : readOpen && (tab === "lexica" || tab === "lexexp" || tab === "semantica" || tab === "pensatas") ? (
              // as listas: o trecho com os vizinhos na obra (a semântica confere a posição pelo texto)
              <div className="hidden lg:block">
                <CitationPane id={readOpen} attr="item" re={tab === "lexica" || tab === "lexexp" ? lexRe : re}
                  item={(tab === "lexica" || tab === "lexexp" ? lexItems : tab === "semantica" ? semCites : thoughtCites).get(readOpen)}
                  title={tab === "pensatas" ? "Pensata no corpus" : "Trecho no corpus"} verify={tab === "semantica"}
                  onPick={setReadOpen} onClose={() => setReadOpen(null)} />
              </div>
            ) : readOpen && tab === "verbetes" ? (
              <div className="hidden lg:block">
                <EntryPane id={readOpen} items={[...(r.verbetes ?? []), ...(r.verbetesMore ?? [])]}
                  onPick={setReadOpen} onClose={() => setReadOpen(null)} />
              </div>
            ) : null}>
          {disabled.includes(tab) && (
            <div className="rounded-xl border border-dashed border-[var(--line)] px-4 py-6 text-center text-[13.5px] text-[var(--muted)]">
              {TAB_OFF_MSG}.
            </div>
          )}
          <div className={disabled.includes(tab) ? "hidden" : "space-y-5"}>
          {tab === "geral" && (
            <div className="space-y-3">
              {/* o que se buscou › a resposta ao foco › onde está no corpus › como a pesquisa foi organizada */}
              <ResultsLayout><SearchTerms research={research} /></ResultsLayout>
              {rareNote && <ResultsLayout>{rareNote}</ResultsLayout>}
              {rAll.focus && <ResultsLayout><FocusCard focus={rAll.focus} running={running} /></ResultsLayout>}
              {selector}
              <Panoramas r={r} lexSources={lexSources} running={running} onPick={pickSource} withSemantic={!multi}
                // obras sem ocorrência: só na consulta inteira (por conceito, os zeros não foram contados)
                zero={multi?.mode === "each" && sel ? [] : (r.lexical?.zeroSources ?? []).filter((z) => !lexSources.some((s) => s.indexId === z.indexId))}
                empty={sel === REL ? "Nenhum parágrafo das obras selecionadas reúne os conceitos." : "Nenhuma ocorrência literal."} />
            </div>
          )}

          {tab === "mapa" && (
            <div className="space-y-3">
              {selector}
              {sel === REL ? (
                <p className="text-sm text-muted">O mapa didático é montado por conceito. Escolha um deles acima.</p>
              ) : (
                <DidacticMapView
                  term={sel && sel !== REL ? sel : displayTerm}
                  result={r}
                  running={running}
                  onOpenTab={setTab}
                  onResearch={onResearch}
                />
              )}
            </div>
          )}

          {tab === "dossie" && (
            <div className="space-y-3">
              {/* 1.4.224: o dossiê inteiro, cada seção no seu card (a definição nuclear primeiro) */}
              {selector}
              {sel === REL ? (
                <p className="text-sm text-muted">O dossiê é feito por conceito. Escolha um deles acima; a relação entre eles está na Compreensão.</p>
              ) : (
                <>
                  {rareNote && <ResultsLayout>{rareNote}</ResultsLayout>}
                  {!multi && rAll.focus && <ResultsLayout><FocusCard focus={rAll.focus} running={running} /></ResultsLayout>}
                  {r.dossie ? <DossieView text={r.dossie} defNote={defNote} onResearch={onResearch} /> : (
                    <ResultsLayout>
                      {running && !selectedError && !r.dossieNote ? (
                        <ToneCard tone="indigo" title="Em preparação…" icon={<FileText size={14} />}><Skeleton lines={5} /></ToneCard>
                      ) : <p className="px-1 text-sm text-muted">{r.dossieNote || selectedError || "Indisponível."}</p>}
                    </ResultsLayout>
                  )}
                </>
              )}
            </div>
          )}

          {tab === "aprof" && (
            <>
              {(() => {
                const rel = rAll.relation;
                const tablesBlock = multi && rel && (rel.tabelas?.length || rel.tabelasError || rel.tabelasNote || (running && !rel.tabelasMs && research.settings.comparisonTables !== false)) ? (
                  <ComparisonTables parts={multi.parts} tables={rel.tabelas} ms={rel.tabelasMs} error={rel.tabelasError} note={rel.tabelasNote}
                    skeleton={running && !rel.tabelasMs && research.settings.comparisonTables !== false ? <Skeleton lines={5} /> : undefined} />
                ) : null;
                // 1.4.224: num conceito, a Compreensão são os cards especializados (o dossiê foi para a aba Dossiê):
                // Atributos e Parafatos aplicam (do intrafísico ao extrafísico), a Desambiguação delimita; a
                // Sinonimologia e a Antonimologia estão na Neologia, os Campos e as Especialidades na Interrelações.
                // Na relação, o texto da relação (em seções) e as tabelas comparativas
                if (sel !== REL) {
                  return (
                    <div className="space-y-3">
                      {selector}
                      {rareNote && <ResultsLayout>{rareNote}</ResultsLayout>}
                      {substNote && <ResultsLayout>{substNote}</ResultsLayout>}
                      <ResultsLayout>
                        {(["analogias_atributos", "analogias_parafatos", "casuistica", "autopesquisa", "desambiguacao"] as const)
                          .filter((k) => blocosSubst && k !== "autopesquisa" && k !== "desambiguacao" ? !!r.modules[k]
                            : (k !== "casuistica" && k !== "autopesquisa") || running || !!r.modules[k])
                          .map((k, i) => renderModule(k, i))}
                      </ResultsLayout>
                    </div>
                  );
                }
                return (
                  <div className="space-y-3">
                    {selector}
                    {relNote && <ResultsLayout>{relNote}</ResultsLayout>}
                    {relDefCard && <ResultsLayout>{relDefCard}</ResultsLayout>}
                    {r.dossie ? <DossieView text={r.dossie} extra={tablesBlock} /> : (
                      <ResultsLayout>
                        {running && !selectedError && !r.dossieNote && !rAll.relation?.done ? (
                          <ToneCard tone="lav" title="Em preparação…" icon={<Brain size={14} />}><Skeleton lines={5} /></ToneCard>
                        ) : <p className="px-1 text-sm text-muted">{r.dossieNote || selectedError || "Indisponível."}</p>}
                        {tablesBlock}
                      </ResultsLayout>
                    )}
                  </div>
                );
              })()}
            </>
          )}

          {tab === "blocos" && (() => {
            const got = blocosOf(rAll.blocos, multi ? sel : research.term);
            return (
              <div className="space-y-3">
                {selector}
                {sel === REL ? <p className="text-sm text-muted">Os blocos são feitos por conceito. Escolha um deles acima.</p> : (
                  <BlocosView blocos={got?.blocos} sinteses={got ? rAll.sinteses?.[got.term] : undefined}
                    onResearch={onResearch} running={running}
                    gerar={got && rAll.sombra?.ficha?.[got.term] ? { researchId: research.id, term: got.term } : undefined} />
                )}
              </div>
            );
          })()}

          {tab === "inter" && (
            <>
              {selector}
              {multi?.mode === "relation" ? (
                <PairLinks parts={multi.parts} relation={rAll.relation} concepts={rAll.thesaurus?.expand?.concepts ?? []}
                  running={running} onResearch={onResearch} priorities={rAll.orchestration?.abas.interrelacoes?.prioridades}
                  why={rAll.orchestration?.abas.interrelacoes?.porque} sources={scopeIds} />
              ) : sel === REL ? (
                <p className="text-sm text-muted">
                  As interrelações são feitas por conceito. {multi?.mode === "each" ? "Escolha um deles acima." : "Esta pesquisa foi feita só sobre a relação entre os conceitos; a relação entre eles está na Compreensão."}
                </p>
              ) : (
                // os campos correlatos, a síntese interdisciplinar e 1 card próprio por área analisada
                <ResultsLayout>
                  {substNote}
                  {INTER_MODULES.filter((k) => !(blocosSubst && k === "analogias_campos" && !r.modules[k]))
                    .filter((k) => k !== "especialidades" || (research.settings.interdisciplinar ?? true) || !!r.modules.especialidades)
                    .map((k, i) => renderModule(k, i + 1))}
                  {mode !== "text" && visibleInterAreas(r.modules.especialidades?.interAreas).length > 0 ? (
                    <InterdisciplinarAreaCards areas={r.modules.especialidades!.interAreas!} onResearch={onResearch} />
                  ) : null}
                </ResultsLayout>
              )}
            </>
          )}

          {tab === "sist" && (
            <>
              {selector}
              {sel === REL ? (
                <p className="text-sm text-muted">A sistematização é feita por conceito. Escolha um deles acima.</p>
              ) : <SistematizacaoView data={sist} running={running} onResearch={onResearch} />}
            </>
          )}

          {tab === "cosmo" && (
            <>
              {selector}
              {perConcept && !running && !Object.keys(part?.modules ?? {}).length ? (
                <p className="text-sm text-muted">
                  Esta pesquisa, só sobre a relação, é anterior à Terminologia de cada conceito (1.4.70): refaça-a para obter as seções.
                </p>
              ) : sel === REL ? (
                <p className="text-sm text-muted">
                  A Terminologia é feita por conceito. {multi?.mode === "each" ? "Escolha um deles acima." : "Esta pesquisa foi feita só sobre a relação entre os conceitos; refaça-a com «Cada conceito e a relação entre eles» para obter as seções."}
                </p>
              ) : (
                <ResultsLayout>
                  {/* análise linguística do termo, sem o corpus: a Definologia foi para a Compreensão; as pesquisas
                      anteriores à 1.4.56 não têm a Definição Lexicográfica (o card não fica em «carregando») */}
                  {MODULE_ORDER.filter((k) => k !== "termos_associados" && k !== "definicao_editorial" && !APROF_MODULES.includes(k)
                    && (running || r.modules[k])).map((k, i) => renderModule(k, i))}
                </ResultsLayout>
              )}
            </>
          )}

          {tab === "neo" && (
            <>
              {selector}
              {sel === REL ? (
                <p className="text-sm text-muted">A Neologia é feita por conceito. Escolha um deles acima.</p>
              ) : (
                <ResultsLayout>
                  <NeologiaView neo={neo} running={running} onHits={openNeoHits} hitsOpen={neoHits?.id} glossary={glossaryItem} onResearch={onResearch} moved={{
                    sinonimologia: (running || neoMods.sinonimologia) && renderModule("sinonimologia", 2, neoMods.sinonimologia),
                    antonimologia: (running || neoMods.analogias_antagonicos) && renderModule("analogias_antagonicos", 3, neoMods.analogias_antagonicos),
                    descritores: ((running && !blocosSubst) || neoMods.descritores) && renderModule("descritores", 4, neoMods.descritores),
                    // 1.4.154: sem o que os Derivados, as Locuções e as Formas já mostram
                    associados: (running || neoMods.termos_associados) && renderModule("termos_associados", 7, neoMods.termos_associados, "", neoShown(neo)),
                  }} />
                </ResultsLayout>
              )}
            </>
          )}

          {tab === "lexica" && (
            <>
              {selector}
              {r.lexical?.skipped && (
                <p className="text-sm text-muted">
                  Sem lista léxica: o tipo de pesquisa era «semântica».
                  {r.lexical.literal && <> Os {r.lexical.literal.totalFound.toLocaleString("pt-BR")} parágrafos com o termo literal foram lidos pela base canônica.</>}
                </p>
              )}
              {r.lexical?.fallback?.note && (
                <p className="rounded-lg bg-[var(--tone-sky-bg)] px-3 py-2 text-[12.5px] text-[var(--tone-sky-fg)]">{r.lexical.fallback.note}</p>
              )}
              {multi?.mode === "each" && sel === REL && (
                <div
                  style={toneVars("indigo")}
                  className="flex items-start gap-2 rounded-2xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-4 py-2.5 text-[13px] text-[var(--tone)]"
                >
                  <GitMerge size={15} className="mt-0.5 shrink-0" />
                  <span>
                    Parágrafos em que {multi.parts.map((p, i) => (
                      <span key={p}>{i > 0 && (i === multi.parts.length - 1 ? " e " : ", ")}<b>{p}</b></span>
                    ))} aparecem <b>juntos</b>
                    {rAll.relation ? <> — {rAll.relation.totalFound.toLocaleString("pt-BR")} nas obras selecionadas.</> : "."}
                  </span>
                </div>
              )}
              {/* 1.4.161: o mesmo Panorama por obra da Léxica expandida, antes dos trechos */}
              {lexSources.length > 0 && !r.lexical?.skipped && (
                <ResultsLayout>
                  <Panorama sources={lexSources} onPick={pickSource} title="Panorama por obra · busca léxica"
                    zero={multi?.mode === "each" && sel ? [] : (r.lexical?.zeroSources ?? []).filter((z) => !lexSources.some((s) => s.indexId === z.indexId))} />
                </ResultsLayout>
              )}
              {lexSources.length > 0 && (
                <div className="flex justify-end">
                  <button
                    className="text-xs text-muted hover:text-clay"
                    onClick={() => setOpenSrc((o) => ({ ...o, ...Object.fromEntries(lexSources.map((s) => [openKey(s.indexId), !allOpen])) }))}
                  >
                    {allOpen ? "recolher todas" : "expandir todas"}
                  </button>
                </div>
              )}
              {multi?.mode === "relation" && conceptLex.length > 0 && (
                <h3 className="px-1 font-serif text-[1.05rem] font-semibold text-ink">
                  Os conceitos juntos <span className="text-[12px] font-normal text-muted">· {nParas(lexSources.reduce((n, x) => n + x.total, 0))}</span>
                </h3>
              )}
              {lexSources.map((s, i) => (
                <SourceBlock key={`${openKey(s.indexId)}`} src={s} index={i} re={lexRe} active={readOpen} onRead={setReadOpen}
                  open={openSrc[openKey(s.indexId)] ?? false}
                  onToggle={() => setOpenSrc((o) => ({ ...o, [openKey(s.indexId)]: !(o[openKey(s.indexId)] ?? false) }))} />
              ))}
              {multi?.mode === "relation" && conceptLex.length > 0 && (
                <>
                  <p className="rounded-lg bg-[var(--tone-sky-bg)] px-3 py-2 text-[12.5px] text-[var(--tone-sky-fg)]">
                    {lexSources.length ? "Abaixo" : "Nenhum parágrafo das obras selecionadas reúne os conceitos. Abaixo"}, os
                    parágrafos de cada conceito, da maior nota da IA à menor: deles saem a definição e as características de
                    cada um na base da relação.
                  </p>
                  {conceptLex.map(([concept, ss]) => (
                    <div key={concept} className="space-y-2">
                      <h3 className="px-1 pt-1 font-serif text-[1.05rem] font-semibold text-ink">
                        {concept} <span className="text-[12px] font-normal text-muted">· {nParas(ss.reduce((n, x) => n + x.total, 0))}</span>
                      </h3>
                      {ss.map((s, i) => {
                        const k = openKey(`${concept}:${s.indexId}`);
                        return (
                          <SourceBlock key={k} src={s} index={i} re={lexRe} active={readOpen} onRead={setReadOpen}
                            open={openSrc[k] ?? false} onToggle={() => setOpenSrc((o) => ({ ...o, [k]: !(o[k] ?? false) }))} />
                        );
                      })}
                    </div>
                  ))}
                </>
              )}
              {!lexSources.length && !conceptLex.length && (running && (sel !== REL || relRunning) ? <Skeleton lines={6} /> : (
                <p className="text-sm text-muted">
                  {sel === REL ? "Nenhum parágrafo das obras selecionadas reúne os conceitos."
                    : multi && sel ? `Nenhuma ocorrência literal de «${sel}».` : "Nenhuma ocorrência literal."}
                </p>
              ))}
            </>
          )}

          {tab === "lexexp" && (
            <ExpandedLexical r={r} rAll={rAll} term={research.term} active={readOpen} onRead={setReadOpen}
              labels={[...lexSources, ...(r.lexical?.zeroSources ?? [])]} />
          )}

          {tab === "base" && (
            <div className="space-y-4">
              {selector}
              {sel === REL && !canon && !running ? (
                // pesquisas anteriores à 1.4.113 não guardam a base da relação
                <p className="text-sm text-muted">A relação lê os parágrafos em que os conceitos aparecem juntos (aba Busca léxica). Esta pesquisa é anterior à base da relação na aba Canônica: refaça a pesquisa para vê-la.</p>
              ) : !canon && running ? <Skeleton lines={6} /> : (
                <CanonView canon={canon} modules={r.modules} dossie={r.dossie} llm={rAll.llm} running={running} re={lexRe}
                  sense={multi ? (sel === REL ? undefined : part?.sense) : rAll.sense} />
              )}
            </div>
          )}

          {tab === "grafo" && (
            research.status === "done" ? (
              <Suspense fallback={<Skeleton lines={6} />}>
                <GraphView researchId={research.id} onResearch={onResearch} allSources={allSources} selectedIds={research.settings.sources.filter((id) => id !== NO_SOURCES)} />
              </Suspense>
            ) : (
              <p className="text-sm text-muted">O grafo fica disponível quando a pesquisa terminar.</p>
            )
          )}

          {tab === "relatorio" && (
            research.status === "done" ? <ReportView research={research} result={rAll} prices={prices} />
              : <p className="text-sm text-muted">O relatório fica disponível quando a pesquisa terminar.</p>
          )}

          {tab === "caderno" && (
            research.status === "done" ? <CadernoView research={research} megacons={megacons} />
              : <p className="text-sm text-muted">O caderno pode ser montado quando a pesquisa terminar.</p>
          )}

          {tab === "verbetes" && (
            r.verbetes?.length ? <EntriesShowcase items={r.verbetes} more={r.verbetesMore} zoom={typo.fontScale} active={readOpen} onRead={setReadOpen} /> :
              running ? <Skeleton lines={6} /> :
                <p className="text-sm text-muted">Nenhum verbete na base canônica desta pesquisa. A vitrine lê os trechos da base canônica: para ter verbetes sugeridos, inclua a Enciclopédia da Conscienciologia nas obras (Ajustes › Fontes).</p>
          )}

          {tab === "pensatas" && (
            r.pensatas?.length ? <ThoughtsShowcase items={r.pensatas} more={r.pensatasMore} zoom={typo.fontScale} active={readOpen} onRead={setReadOpen} /> :
              running ? <Skeleton lines={6} /> :
                <p className="text-sm text-muted">Nenhuma pensata na base canônica desta pesquisa. A vitrine lê os trechos da base canônica: para ter pensatas, inclua o Léxico de Ortopensatas nas obras (Ajustes › Fontes).</p>
          )}

          {tab === "thesaurus" && (
            <div className="space-y-4">
            {selector}
            {/* o que a pesquisa buscou além do termo (Thesaurus e IA): de um termo, no card «Termos da pesquisa» */}
            {multi ? (
              <EquivalentsCard concepts={equivalentsOf(research.term, r, rAll, part, sel === REL)} canon={canon} />
            ) : (
              <p className="text-[12.5px] text-muted">
                As formas que a pesquisa usou, de onde vieram e quanto levaram à base estão no card{" "}
                <button type="button" onClick={() => setTab("geral")} className="text-ink-soft underline decoration-[var(--line-strong)] underline-offset-2 hover:text-ink">
                  Termos da pesquisa, na Visão geral
                </button>.
              </p>
            )}
            <ThesaurusView
              terms={multi && sel && sel !== REL ? [sel] : [research.term, research.query].filter((t, i, a) => t && a.indexOf(t) === i)}
              preloaded={multi && sel !== REL ? undefined : r.thesaurus}
              scope={research.settings.sources.filter((id) => id !== NO_SOURCES)}
              allSources={allSources}
              relatedLimit={research.settings.thesaurusRelated}
              prefetch={multi?.mode === "each" ? [...multi.parts, research.term] : []}
              onBridge={multi?.mode === "relation" && sel === REL ? () => setTab("inter") : undefined}
              extra={(
                <p className="text-[12.5px] text-muted">
                  Os Termos Associados estão na aba{" "}
                  <button type="button" onClick={() => setTab("neo")} className="text-ink-soft underline decoration-[var(--line-strong)] underline-offset-2 hover:text-ink">
                    Neologia
                  </button>.
                </p>
              )}
            />
            </div>
          )}

          {tab === "familia" && (
            <div className="space-y-4">
              {selector}
              {famTerm ? (
                <FamilyView research={research} term={famTerm} family={family} modules={r.modules} allSources={allSources}
                  onResearch={onResearch} />
              ) : (
                <p className="text-sm text-muted">Cada conceito tem a sua família: escolha um deles acima.</p>
              )}
            </div>
          )}

          {tab === "semantica" && (
            <>
              {multi && research.settings.searchType !== "lexical" && (
                <div
                  style={toneVars("teal")}
                  className="flex items-start gap-2.5 rounded-2xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-4 py-2.5 text-[13px] leading-relaxed text-[var(--tone)]"
                >
                  <GitMerge size={15} className="mt-0.5 shrink-0" />
                  <span>
                    Nesta aba a busca roda <b>uma única vez, com a frase inteira</b> «{research.term}», porque é o sentido conjunto
                    dos conceitos que se procura. Por isso não há seleção por conceito: os trechos abaixo valem para a relação entre eles.
                  </span>
                </div>
              )}
              {semItems.length ? <SemanticList items={semItems} more={r.semantic?.more} re={re} sourceIndex={sourceIndex} active={readOpen} onRead={setReadOpen} /> :
                running ? <Skeleton lines={6} /> :
                  <p className="text-sm text-muted">{r.semantic?.skipped ? "Busca semântica não executada: o tipo de pesquisa era «léxica»." : r.semantic?.error ?? "Nenhum trecho semântico inédito acima do limiar."}</p>}
            </>
          )}
          </div>
          </SidePanelLayout>
          </ErrorBoundary>
          </TabToneContext.Provider>
        </motion.div>
      </AnimatePresence>
      </CitationsProvider>
      </AuditContext.Provider>
      </ViewModeContext.Provider>
    </div>
  );
}
