import { AnimatePresence, motion } from "motion/react";
import { CitationsProvider } from "../lib/citations";
import { registerFormDisplay } from "../lib/forms";
import { NO_SOURCES } from "../lib/config";
import { BookA, Cog, Compass, Eye, Feather, FilePenLine, FolderTree, NotebookPen, RotateCcw, SearchCode, SlidersHorizontal, PieChart, Brain, GitMerge, Hammer, Languages, Layers, LayoutGrid, Lightbulb, Library, Map as MapIcon, Network, Orbit, Scale, Search, Share2, Split, Telescope, UserRound } from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { fold } from "../lib/text";
import { MODULE_TONES, toneVars } from "../lib/tones";
import { useMultiSelection } from "../lib/useMultiSelection";
import type { Citation, GraphWatchState, LexicalItem, LexicalSource, ModuleResult, Prices, Research, ResearchResult, Settings } from "../lib/types";
import { InfoTip, Markdown, TabToneContext, ToneCard } from "./ui";
import { DEFAULT_TYPO, type Typography } from "./ViewToolbar";
import { DEFAULT_VIEW_MODE, ViewModeContext, type ViewMode } from "../lib/viewMode";
import { ResultsLayout } from "./ViewMode";

import { ErrorBoundary } from "./ErrorBoundary";
import { DidacticMapView, didacticMapCount } from "./DidacticMapView";
import { TaxonomiaView, taxonomiaCount, taxonomiaSubTabs } from "./TaxonomiaView";
import { EntriesShowcase, EntryPane, ThoughtsShowcase } from "./Showcase";
import { thesaurusCardCount, ThesaurusView } from "./ThesaurusView";
import { familyCount, useFamily } from "../lib/useFamily";
import { ComparisonTables } from "./ComparisonTables";
import { blocosOf, BlocosView, cardCount, DimensoesView, RelacaoView, relacaoCitadas, relacaoCount } from "./BlocosView";
import { SenseCard } from "./SenseCard";
import { CitationPane } from "./CitationPane";
import { InterdisciplinarAreaCards, InterdisciplinarSummary, visibleInterAreas } from "./results/InterdisciplinarView";
import { SidePanelLayout } from "./SidePanel";
import { ConceptTabs, RELATION_TAB } from "./ConceptTabs";
import { APROF_MODULES, AssocList, capFirst, INTER_MODULES, NEO_MODULES, LIST_MODULES, MODULE_ICONS, MODULE_ORDER, moduleTitle, NumberedList } from "./results/modules";
import { BLOCO_TABS, isBlocoTab, Skeleton, type BlocoTab, type Tab } from "./results/shared";
import { lexKey, Panorama, Panoramas, SourceBlock } from "./results/lexical";
import { CorpusSearchBar } from "./results/CorpusSearchBar";
import { ExpandedLexical, expandedOf } from "./results/expanded";
import { SearchTerms } from "./results/SearchTerms";
import { PorteiraXray } from "./results/PorteiraXray";
import { FocusCard } from "./results/FocusCard";
import { commonTerms, PairLinks } from "./results/PairLinks";
import { semCitations } from "./results/semantic";
import { hybridGroups, HybridSourceBlock } from "./results/hybrid";
import { fuseHybrid, HYBRID_LEX_MAX, hybridBySource } from "../lib/hybrid";
import { GlossaryDefinitionCard, LiteralPill, RelationDefinitionCard, unlabeled } from "./results/Definologia";
import { InlineCorpus } from "../lib/text";
import { ResultsHeader } from "./results/Header";
import { TAB_OFF_MSG, TabBar, tabOff, type TabSpec } from "./results/TabBar";
import { REGISTRY_OWN_TONE, REGISTRY_STEPS, tabAllowedInMode, tabUsesCitePane } from "./results/tabsRegistry";
import { partOf } from "../lib/conceito";
import { ALL_TABS, BLOCO_CARDS, OLD_TAB_IDS, tabOn } from "../lib/tabs";
import { api } from "../lib/api";
import { useFetch } from "../lib/useFetch";
import type { Arranjos } from "../lib/types";
import { dimensoesCount } from "../lib/dimensoes";
import { TabHeader } from "./results/TabHeader";
import { makeAudit } from "./results/audits";
import { EquivalentsCard, equivalentsOf } from "./results/Equivalents";
import { HitsPill, neologiaCount, NeologiaView, neoShown } from "./results/NeologiaView";
import { NeoHitsPane, type NeoHitsSpec } from "./results/NeoHitsPane";
import { AuditContext, type AuditEnv } from "../lib/audit";

const REL = RELATION_TAB;
const nParas = (n: number) => `${n.toLocaleString("pt-BR")} parágrafo${n === 1 ? "" : "s"}`;
// abas pesadas ou secundárias só são baixadas sob demanda
const GraphView = lazy(() => import("./GraphView").then((m) => ({ default: m.GraphView })));
const FamilyView = lazy(() => import("./FamilyView").then((m) => ({ default: m.FamilyView })));
const CanonView = lazy(() => import("./CanonView").then((m) => ({ default: m.CanonView })));
const ReportView = lazy(() => import("./ReportView").then((m) => ({ default: m.ReportView })));
const CadernoView = lazy(() => import("./CadernoView").then((m) => ({ default: m.CadernoView })));
const ArtigoView = lazy(() => import("./ArtigoView").then((m) => ({ default: m.ArtigoView })));
const TecView = lazy(() => import("./results/TecView").then((m) => ({ default: m.TecView })));
const EMPTY_RESULT: ResearchResult = { modules: {} };
const EMPTY_EXTRA_LEX: Record<string, LexicalItem[]> = {};
const EMPTY_FLAGS: Record<string, boolean> = {};
// abas cujos cards têm regra própria de cores (cada obra, cada verbete, cada pensata)
// 1.5.004: a etapa de que cada aba depende (a aba vazia por erro da etapa diz que ela falhou)
const TAB_STEPS = REGISTRY_STEPS;
const OWN_TONE_TABS: Tab[] = REGISTRY_OWN_TONE;
// 1.6.009: o ícone de cada aba de card dos blocos
const BLOCO_ICONS: Record<BlocoTab, typeof Brain> = {
  sintese: Brain, tipos_limites: Split, funcionamento: Cog, manifestacao: Eye,
  consciencia: UserRound, pratica: Hammer, valores: Scale, campos_blocos: LayoutGrid
};
const REL_ONLY_SYNTH = "Na relação «A e B», os blocos da relação estão na aba Síntese; os outros cards são de cada conceito";

export function Results({ research, typo = DEFAULT_TYPO, viewMode = DEFAULT_VIEW_MODE, onResearch, onResearchAll, allSources = [], graphState = null, prices, onSaved, onRefineCorpus, refiningCorpus = false, onDeepResearch, onOpenSettings, onOpenVitrines }: {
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
  onSaved?: (id: string) => Promise<void>;
  /** Busca Corpus: refina termo e/ou filtros inline mantendo o modo Busca Corpus. */
  onRefineCorpus?: (term: string, patch?: Partial<Settings>) => void;
  /** Busca Corpus: refinamento incremental em andamento. */
  refiningCorpus?: boolean;
  /** Busca Corpus: promove o termo atual diretamente para o Deep Research. */
  onDeepResearch?: (term: string) => void;
  /** Abre o painel de Ajustes na barra lateral. */
  onOpenSettings?: () => void;
  /** Abre o card Vitrines e Exibição no painel de Ajustes. */
  onOpenVitrines?: () => void;
}) {
  const corpus = research.settings.researchMode === "corpus";
  const [rawTab, setTab] = useState<Tab>(corpus ? research.settings.searchType === "semantic" ? "semantica"
    : research.settings.searchType === "hybrid" ? "hibrida" : "lexica" : "geral");
  // Se o tipo de busca ou a exibição expandida mudar in-place, evita ficar preso numa aba que não existe mais.
  const tab: Tab = corpus && (rawTab === "lexica" || rawTab === "expandida") && research.settings.searchType === "semantic"
    ? "semantica"
    : corpus && rawTab === "semantica" && research.settings.searchType === "lexical"
      ? "lexica"
      : corpus && rawTab === "expandida" && research.settings.corpusExpandView !== "separated"
        ? "lexica"
        : corpus && rawTab === "hibrida" && research.settings.searchType !== "hybrid"
          ? research.settings.searchType === "semantic" ? "semantica" : "lexica"
          : rawTab;
  const { data: arranjos } = useFetch<Arranjos>(corpus ? null : "arranjos", api.arranjos);
  // exibição própria de cada aba (vence a global até "seguir o ajuste global"); lembrada no navegador
  const [tabViews, setTabViews] = useState<Partial<Record<Tab, ViewMode>>>(() => {
    try {  // 1.6.003: as chaves com os ids de aba de antes passam aos de hoje
      const saved = JSON.parse(localStorage.getItem("dr.tabViews") || "{}") as Record<string, ViewMode>;
      return Object.fromEntries(Object.entries(saved).map(([k, v]) => [k === "compreensao" ? "sintese" : OLD_TAB_IDS[k] ?? k, v]));
    } catch { return {}; }
  });
  const setTabView = (t: Tab, v: ViewMode | null) => setTabViews((cur) => {
    const next = { ...cur };
    if (v) next[t] = v; else delete next[t];
    try { localStorage.setItem("dr.tabViews", JSON.stringify(next)); } catch { /* sem armazenamento */ }
    return next;
  });
  const [openSrc, setOpenSrc] = useState<Record<string, boolean>>({});
  const [extraLex, setExtraLex] = useState<{ rid: string; bySource: Record<string, LexicalItem[]>; loading: Record<string, boolean>; exhausted: Record<string, boolean> }>({
    rid: research.id, bySource: {}, loading: {}, exhausted: {},
  });
  const extraBySource = extraLex.rid === research.id ? extraLex.bySource : EMPTY_EXTRA_LEX;
  const loadingMoreBySource = extraLex.rid === research.id ? extraLex.loading : EMPTY_FLAGS;
  const exhaustedBySource = extraLex.rid === research.id ? extraLex.exhausted : EMPTY_FLAGS;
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
  const navMode = corpus ? "corpus" : "deep";
  const corpusSemantic = corpus && tab === "semantica";
  const citeTab = tabUsesCitePane(tab, navMode);
  // o item das listas (Busca léxica, Busca semântica, Verbetes, Pensatas) aberto no painel lateral, cada aba com o seu
  // (outra pesquisa os fecha)
  const [reading, setReading] = useState<{ rid: string; open: Partial<Record<Tab, string>> }>({ rid: research.id, open: {} });
  const readOpen = reading.rid === research.id ? reading.open[tab] ?? null : null;
  const setReadOpen = useCallback((key: string | null) => setReading((r) => ({
    rid: research.id, open: { ...(r.rid === research.id ? r.open : {}), [tab]: key ?? undefined },
  })), [research.id, tab]);
  const openCite = useCallback((id: string | null) => {
    setNeoHitsAt(null);
    if (corpusSemantic) setReadOpen(null);
    setCiteOpen(id);
  }, [corpusSemantic, setCiteOpen, setReadOpen]);
  const base = research.result ?? EMPTY_RESULT;
  const r0 = base;
  registerFormDisplay(r0.formDisplay);  // a grafia exibida das formas coladas pelo vocabulário (lib/forms.ts)
  const {
    rAll, multi, setPartSel, relRunning, relAvail, perConcept, conceptParts, sel, part, r,
    selectedError, rare, re, conceptLex, lexSources, lexItems, sourceIndex, lexRe,
    canon, famTerm, wordTerm, termMods, conceptOf,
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
  const insufficientWithDetails = (rAll.relation?.estado === "insuficiente" || rAll.relation?.estado === "indisponivel") && rAll.relation.done
    && relacaoCount(rAll.relation.blocos) > 0;
  const relNote = (rAll.relation?.inferred || insufficientWithDetails || rare.length > 0) && (
    <p className="rounded-lg bg-[var(--tone-clay-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-clay-fg)]">
      {rAll.relation?.inferred && <>A relação abaixo foi <b>inferida</b> a partir dos trechos selecionados sobre cada conceito. </>}
      {insufficientWithDetails && rAll.relation?.aviso}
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
  // a base híbrida da Busca Corpus: as duas buscas numa lista só (as chaves são as das abas de origem)
  const hybridOn = corpus && !multi && research.settings.searchType === "hybrid";
  const hybridItems = useMemo(() => hybridOn
    ? fuseHybrid(lexSources, [...(r.semantic?.items ?? []), ...(r.semantic?.more ?? [])], extraBySource) : [],
  [hybridOn, lexSources, r.semantic, extraBySource]);
  const readSem = tab === "hibrida" && !!readOpen?.startsWith("sem:");
  const hybridBlocks = useMemo(() => hybridGroups(hybridItems), [hybridItems]);
  // a Semântica em blocos por obra: a mesma fusão, só com a lista dela (a ordem e as chaves `semKey` não mudam)
  const semFused = useMemo(() => fuseHybrid([], [...(r.semantic?.items ?? []), ...(r.semantic?.more ?? [])]), [r.semantic]);
  const semBlocks = useMemo(() => hybridGroups(semFused), [semFused]);
  // as pensatas: o § é o nº do parágrafo no Léxico de Ortopensatas (as vizinhas são as pensatas ao lado)
  // as pesquisas de antes do catálogo oficial (sem a revisão do corpus) guardam o Léxico como «lo»
  const loIndex = research.result?.provenance?.corpusFingerprint ? "lo-tab" : "lo";
  const thoughtCites = useMemo(() => new Map([...(r.pensatas ?? []), ...(r.pensatasMore ?? [])].map((it): [string, Citation] => [it.id, {
    id: it.id, source: "Léxico de Ortopensatas", indexId: loIndex, row: it.number ?? null, title: it.title ?? "", page: it.page,
    number: it.number, text: it.text,
  }])), [r.pensatas, r.pensatasMore, loIndex]);
  const running = research.status === "running";
  // as Relações Interdisciplinares nesta pesquisa (Ajuste próprio)
  const interOn = !!research.settings.interdisciplinar;
  const stepStatus = (id: string) => research.steps.find((s) => s.id === id)?.status;
  // o nome da entrada do glossário só vale quando é o próprio termo (outra grafia)
  const entry = rAll.glossary?.matchedTerm ?? "";
  const displayTerm = rAll.definologia?.verbete || (fold(entry).trim() === fold(research.term).trim() ? entry : "") || research.term;

  const scopeIds = useMemo(() => research.settings.sources.filter((id) => id !== NO_SOURCES), [research.settings.sources]);
  const family = useFamily(famTerm, scopeIds, !corpus && (research.status === "done" || tab === "formas"));
  // card com conteúdo: os que vieram só com o aviso (sem evidência no corpus) ou com erro não entram nas contagens
  const filled = (k: string) => !!r.modules[k]?.content?.trim();
  const expanded = expandedOf(r, rAll, research.term);
  // o verso dos cards: como cada um foi feito nesta pesquisa (no conceito escolhido, as chamadas dele)
  // (os cards são filhos deste componente: refazem-se com ele, sem memo)
  const auditEnv: AuditEnv = {
    get: makeAudit({
      research, rAll, r, part: multi && sel !== REL ? sel ?? "" : "", isRel: sel === REL, canon,
      reading: multi ? (sel === REL ? undefined : part?.reading) : rAll.reading
    }),
    researchId: research.id, settings: research.settings, byCard: rAll.llm?.byCard,
    cardRuns: rAll.cardRuns,
    running: research.status === "running",
  };
  // a aba Neologia: a do conceito escolhido (na relação «A e B», o da Terminologia)
  const neoPart = multi ? partOf(rAll, sel && sel !== REL ? sel : conceptOf("terminologia")) : undefined;
  const neo = multi ? neoPart?.neologia : rAll.neologia;
  // 1.6.017: o Sentido (a lente da pesquisa) na Visão geral; na relação «A e B» não há
  const sense = multi ? (sel === REL ? undefined : part?.sense) : rAll.sense;
  const neoMods = multi ? neoPart?.modules ?? {} : r.modules;
  const tabsAll: TabSpec[] = [
    // grupos: síntese (conceito → aprofundamento → interrelações → sistematização → léxico/neologia) | leituras | vitrines | explorar | auditoria
    { id: "porteira", label: "Porteira", icon: <Compass size={14} />, tone: "clay" },
    { id: "geral", label: "Visão geral", icon: <Telescope size={14} />, tone: "clay" },
    ...(multi?.mode !== "relation" ? [
      {
        id: "mapa", label: "Mapa", icon: <MapIcon size={14} />, tone: "teal",
        count: sel === REL ? undefined : didacticMapCount(blocosOf(rAll.blocos, multi ? sel : research.term)?.blocos, r.modules)
      } as TabSpec,
    ] : []),
    // 1.6.009: a Compreensão virou uma aba por card de blocos (na relação «A e B», os blocos dela na Síntese)
    ...BLOCO_CARDS.map((c) => ({
      id: c.id as BlocoTab, label: c.label, icon: (() => { const I = BLOCO_ICONS[c.id as BlocoTab]; return <I size={14} />; })(),
      tone: "lav", count: sel === REL ? (c.id === "sintese" ? relacaoCount(rAll.relation?.blocos) || undefined : undefined)
        : cardCount(arranjos ?? undefined, c.id, blocosOf(rAll.blocos, multi ? sel : research.term)?.blocos)
    } as TabSpec)),
    // 1.6.011: os itens dos blocos reunidos pelo rótulo (exige, favorece, benefício…), por eixo
    ...(multi?.mode !== "relation" ? [
      {
        id: "dimensoes", label: "Dimensões", icon: <Layers size={14} />, tone: "lav",
        count: sel === REL ? undefined : dimensoesCount(blocosOf(rAll.blocos, multi ? sel : research.term)?.blocos)
      } as TabSpec,
    ] : []),
    // as Interrelações: as Relações Interdisciplinares (Ajuste próprio, desligadas no padrão) e, na relação, o par
    ...(multi?.mode === "relation" || interOn || INTER_MODULES.some(filled) ? [
      {
        id: "interrelacoes", label: "Interrelações", icon: <Share2 size={14} />, tone: "amber",
        count: multi?.mode === "relation" ? ((rAll.relation?.pairVerbetes?.length ? 1 : 0) + (commonTerms(rAll.thesaurus?.expand?.concepts ?? []).length ? 1 : 0)) || undefined
          : sel === REL ? undefined : (INTER_MODULES.filter(filled).length + visibleInterAreas(r.modules.especialidades?.interAreas).length) || undefined
      } as TabSpec,
    ] : []),
    // a palavra dentro do corpus (1.4.135): definições, origem, outros nomes, opostos, descritores, locuções, derivados
    {
      id: "neo", label: "Neologia", icon: <Feather size={14} />, tone: "olive",
      count: sel === REL ? undefined : neologiaCount(neo, [...NEO_MODULES, "termos_associados"].filter((k) => !!neoMods[k]?.content?.trim()).length)
    },
    { id: "terminologia", label: "Terminologia", icon: <Languages size={14} />, tone: "sage", count: Object.keys(termMods).filter((k) => !APROF_MODULES.includes(k) && k !== "termos_associados" && !!termMods[k]?.content?.trim()).length || undefined },
    { id: "lexica", label: "Léxica", icon: <Search size={14} />, tone: "sky", count: r.lexical?.totalFound },
    // as outras formas do campo semântico (a Busca léxica fica com o termo e as flexões): só na consulta de um conceito
    ...(!multi && (expanded.also.length || expanded.forms.length) ? [
      { id: "expandida", label: "Léxica expandida", icon: <SearchCode size={14} />, tone: "sky", count: expanded.total || undefined } as TabSpec,
    ] : []),
    // a busca semântica só aparece quando foi executada (Tipo de pesquisa nos Ajustes)
    ...(research.settings.searchType === "lexical" || stepStatus("semantica") === "skipped" ? [] : [
      { id: "semantica", label: "Semântica", icon: <Network size={14} />, tone: "teal", count: semItems.length || undefined } as TabSpec,
    ]),
    { id: "hibrida", label: "Híbrida", icon: <GitMerge size={14} />, tone: "olive", count: hybridItems.length || undefined },
    { id: "verbetes", label: "Verbetes", icon: <Library size={14} />, tone: "amber", count: r.verbetes?.length || undefined },
    { id: "pensatas", label: "Pensatas", icon: <Lightbulb size={14} />, tone: "rose", count: r.pensatas?.length || undefined },
    // 1.6.006: o Thesaurus e a Família numa aba só (no conceito de uma consulta «A e B», o Thesaurus só conta aberto)
    {
      id: "formas", label: "Formas", icon: <BookA size={14} />, tone: "indigo",
      count: (thesaurusCardCount(multi && sel !== REL ? undefined : r.thesaurus?.expand, 0) ?? 0) + (familyCount(family.data) ?? 0) || undefined
    },
    // só o nó do próprio termo, sem ligações, não é grafo: sem número
    { id: "grafo", label: "Grafos", icon: <Orbit size={14} />, tone: "plum", count: typeof graphState === "number" && graphState > 1 ? graphState : undefined },
    // os trechos que a síntese e as seções sobre o conceito leram (pesquisas antigas não a têm)
    ...(canon || running ? [{ id: "base", label: "Canônica", icon: <Layers size={14} />, tone: "olive", count: canon?.items.length } as TabSpec] : []),
    // estratificação emergente da Base Canônica por afinidade semântica (Deep Research, default=desligado)
    { id: "taxonomia", label: "Taxonomia", icon: <FolderTree size={14} />, tone: "teal", count: taxonomiaCount(rAll.taxonomia) },
    { id: "relatorio", label: "Relatório", icon: <PieChart size={14} />, tone: "teal" },
    { id: "tec", label: "TEC", icon: <Layers size={14} />, tone: "lav" },
    { id: "artigo", label: "Artigo", icon: <FilePenLine size={14} />, tone: "indigo" },
    { id: "caderno", label: "Caderno", icon: <NotebookPen size={14} />, tone: "clay" },
  ];
  // 1.5.004: a aba sem material (desligada nos Ajustes ou vazia) fica esmaecida na barra, com o motivo; continua
  // clicável. 1.5.039: o Caderno desligado sai sob demanda, na aba; na Relação da consulta «A e B», a Compreensão e as
  // Interrelações mostram a relação, que sai sempre
  const disabled = ALL_TABS.filter((t) => !tabOn(t, research.settings) && t !== "caderno") as Tab[];
  // 1.6.009: cards dos blocos desligados nos Ajustes (› Blocos; vazio = todos; a Síntese sai sempre);
  // 1.6.014: «Nenhum» desliga todos (na relação «A e B», a Síntese de cada conceito segue)
  const cardsOn = research.settings.cardsBlocos ?? [];
  const semBlocos = cardsOn.length === 1 && cardsOn[0] === "nenhum" && multi?.mode !== "relation";
  const blocoOff = (id: Tab): string | undefined => semBlocos && (isBlocoTab(id) || id === "dimensoes")
    ? "Blocos desligados nesta pesquisa (Ajustes › Blocos · Nenhum)"
    : !isBlocoTab(id) || id === "sintese" ? undefined
      : cardsOn.length && !cardsOn.includes(id) ? "Card desligado nesta pesquisa (Ajustes › Blocos)"
        : sel === REL ? REL_ONLY_SYNTH : undefined;
  const visibleTabs = tabsAll.filter(({ id }) => {
    if (!tabAllowedInMode(id, navMode)) return false;
    if (!corpus) return true;
    if (id === "hibrida") return hybridOn;
    if (id === "lexica") return research.settings.searchType !== "semantic";
    if (id === "expandida") return research.settings.searchType !== "semantic" && research.settings.corpusExpandView === "separated";
    if (id === "verbetes" || id === "pensatas") return tabOn(id, research.settings);
    return true;
  });
  const tabs: TabSpec[] = visibleTabs.map((t) => ({
    ...t, off: blocoOff(t.id) ?? tabOff(t, {
      running,
      disabled,
      // o Thesaurus de um conceito da consulta «A e B» e a Família só têm número depois de carregados; o Grafo, se foi pulado
      alsoCounted: [...(!multi || family.data ? ["formas" as Tab] : []),
      ...(stepStatus("grafo") === "skipped" ? ["grafo" as Tab] : [])],
      skip: sel === REL ? ["terminologia", "neo", ...BLOCO_TABS, "dimensoes", "interrelacoes"] : [],
      failed: [
        ...(Object.entries(TAB_STEPS) as [Tab, string][]).filter(([, step]) => stepStatus(step) === "error").map(([id]) => id),
        ...(graphState === "error" ? ["grafo" as Tab] : []),
      ],
    })
  }));

  const [taxSubState, setTaxSubState] = useState<{ rid: string; id: string }>({ rid: research.id, id: "mapa" });
  const taxSubTabs = useMemo(() => taxonomiaSubTabs(rAll.taxonomia), [rAll.taxonomia]);
  const rawTaxSub = taxSubState.rid === research.id ? taxSubState.id : "mapa";
  const activeTaxSub = taxSubTabs.some((s) => s.id === rawTaxSub) ? rawTaxSub : (taxSubTabs[0]?.id ?? "mapa");
  const setTaxSub = useCallback((id: string) => setTaxSubState({ rid: research.id, id }), [research.id]);

  const pickSource = (id: string) => {
    setTab("lexica");
    setOpenSrc((o) => ({ ...o, [openKey(id)]: true }));
    setTimeout(() => document.getElementById(`src-${id}`)?.scrollIntoView({ behavior: "smooth" }), 120);
  };
  // a Híbrida tem os seus blocos por obra, abertos e fechados à parte dos da Léxica
  const hybKey = (id: string) => openKey(`hib:${id}`);
  const isHybOpen = (id: string) => openSrc[hybKey(id)] ?? false;
  const allHybOpen = hybridBlocks.every((g) => isHybOpen(g.indexId));
  const semBKey = (id: string) => openKey(`sem:${id}`);
  const isSemOpen = (id: string) => openSrc[semBKey(id)] ?? false;
  const allSemOpen = semBlocks.every((g) => isSemOpen(g.indexId));
  const pickSemantic = (id: string) => {
    setOpenSrc((o) => ({ ...o, [semBKey(id)]: true }));
    setTimeout(() => document.getElementById(`sem-${id}`)?.scrollIntoView({ behavior: "smooth" }), 120);
  };
  const pickHybrid = (id: string) => {
    setOpenSrc((o) => ({ ...o, [hybKey(id)]: true }));
    setTimeout(() => document.getElementById(`hib-${id}`)?.scrollIntoView({ behavior: "smooth" }), 120);
  };
  const mode = tabViews[tab] ?? viewMode;
  const isSourceOpen = (id: string) => openSrc[openKey(id)] ?? false;
  const allOpen = lexSources.every((s) => isSourceOpen(s.indexId));
  const allLexItems = useMemo(() => {
    const entries = Object.entries(extraBySource);
    if (!entries.length) return lexItems;
    const map = new Map(lexItems);
    for (const src of lexSources) {
      for (const it of extraBySource[src.indexId] ?? []) {
        const meta = (k: string) => it.meta.find((m) => m.key === k)?.value;
        map.set(lexKey(src, it), {
          id: it.id, source: src.label, indexId: src.indexId, row: it.row, title: it.title,
          page: meta("pagina") ?? meta("page"), number: meta("number"), text: it.text,
          contextRows: it.contextRows, leadRow: it.leadRow,
        });
      }
    }
    return map;
  }, [lexItems, lexSources, extraBySource]);
  const loadMoreLexical = useCallback(async (src: LexicalSource): Promise<boolean> => {
    if (!corpus || loadingMoreBySource[src.indexId]) return false;
    const currentExtra = extraBySource[src.indexId] ?? [];
    const loadedItems = [...src.items, ...(src.more ?? []), ...currentExtra];
    const excludeRows = loadedItems.map((it) => it.row).filter((n): n is number => typeof n === "number");
    setExtraLex((cur) => {
      const baseState = cur.rid === research.id ? cur : { rid: research.id, bySource: {}, loading: {}, exhausted: {} };
      return { ...baseState, loading: { ...baseState.loading, [src.indexId]: true } };
    });
    try {
      const step = Math.max(research.settings.lexicalPerSource || src.items.length || 10, 10);
      const res = await api.corpusLexicalMore({
        indexId: src.indexId,
        query: r.lexical?.query || research.query || research.term,
        term: research.term,
        ordering: research.settings.ordering === "source_order" || research.settings.ordering === "explain" ? research.settings.ordering : "bm25",
        offset: loadedItems.length,
        limit: step,
        excludeRows,
      });
      setExtraLex((cur) => {
        const baseState = cur.rid === research.id ? cur : { rid: research.id, bySource: {}, loading: {}, exhausted: {} };
        const prev = baseState.bySource[src.indexId] ?? [];
        const seen = new Set(prev.map((it) => it.row));
        const added = res.items.filter((it) => !seen.has(it.row));
        return {
          ...baseState,
          bySource: { ...baseState.bySource, [src.indexId]: [...prev, ...added] },
          loading: { ...baseState.loading, [src.indexId]: false },
          exhausted: { ...baseState.exhausted, [src.indexId]: !res.hasMore || added.length === 0 },
        };
      });
      return true;
    } catch {
      setExtraLex((cur) => {
        const baseState = cur.rid === research.id ? cur : { rid: research.id, bySource: {}, loading: {}, exhausted: {} };
        return { ...baseState, loading: { ...baseState.loading, [src.indexId]: false } };
      });
      return false;
    }
  }, [corpus, extraBySource, loadingMoreBySource, r.lexical?.query, research.id, research.query, research.settings.lexicalPerSource, research.settings.ordering, research.term]);
  // a aba Híbrida pede à léxica os parágrafos que faltam, uma obra por vez, até HYBRID_LEX_MAX no todo
  const hybridLexTotal = lexSources.reduce((n, s) => n + s.total, 0);
  const hybridLexLoaded = lexSources.reduce((n, s) => n + s.items.length + (s.more?.length ?? 0) + (extraBySource[s.indexId]?.length ?? 0), 0);
  // uma falha para a carga automática da pesquisa (o «Mostrar mais» da Léxica continua)
  const [hybridHalt, setHybridHalt] = useState<string | null>(null);
  useEffect(() => {
    if (tab !== "hibrida" || !hybridOn || running || hybridHalt === research.id || hybridLexLoaded >= HYBRID_LEX_MAX) return;
    if (lexSources.some((s) => loadingMoreBySource[s.indexId])) return;
    const next = lexSources.find((s) => !exhaustedBySource[s.indexId]
      && s.items.length + (s.more?.length ?? 0) + (extraBySource[s.indexId]?.length ?? 0) < s.total);
    if (!next) return;
    const t = window.setTimeout(() => {
      void loadMoreLexical(next).then((ok) => { if (!ok) setHybridHalt(research.id); });
    }, 0);
    return () => window.clearTimeout(t);
  }, [tab, hybridOn, running, hybridHalt, research.id, hybridLexLoaded, lexSources, loadingMoreBySource, exhaustedBySource, extraBySource, loadMoreLexical]);

  // 1.4.224: a nota da definição (1.6.000: na Compreensão, acima dos blocos), com a nota da definição composta
  const defNote = !multi ? rAll.composto?.note : undefined;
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
    ) : LIST_MODULES[key] ? (
      <NumberedList
        text={text}
        columns={LIST_MODULES[key] === 2 && mode !== "cards"}
        onResearch={key === "especialidades" || key === "sinonimologia" ? onResearch : undefined}
      />
    ) : (
      <Markdown>{text}</Markdown>
    );

  // o aviso «Lido como…» (neologismo, sigla ou termo fora dos dicionários) vale para a aba inteira: só no primeiro card
  const firstBridgeKey = MODULE_ORDER.filter((k) => k !== "termos_associados" && !APROF_MODULES.includes(k))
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
          {mod?.content && mod.bridge && (tab !== "terminologia" || key === firstBridgeKey) && (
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
            : mod?.content ? body(key, mod.content, mod) : mod?.note ? (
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
              // terminou sem conteúdo: não fica em «carregando»
              <p className="text-sm text-muted">{key === "termos_associados" ? "Nenhum termo associado encontrado." : "Sem conteúdo nesta pesquisa."}</p>
            ) : <Skeleton lines={4} />}
        </ToneCard>
      </motion.div>
    );
  };

  const mergedCitations = useMemo(() => {
    const base = (rAll.citations ?? []).map((citation) => ({ ...citation, researchId: research.id }));
    const seen = new Set(base.map((c) => c.id));
    const canonFallback: Citation[] = [];
    for (const it of rAll.canon?.items ?? []) {
      if (!it.id || seen.has(it.id)) continue;
      seen.add(it.id);
      canonFallback.push({
        id: it.id,
        source: it.source,
        indexId: it.indexId,
        title: it.title,
        page: it.page,
        number: it.number,
        text: it.text,
        contextRows: it.contextRows,
        leadRow: it.leadRow,
        researchId: research.id,
      });
    }
    return [...base, ...canonFallback];
  }, [rAll.citations, rAll.canon, research.id]);

  return (
    <div className="space-y-6">
      <ResultsHeader
        research={research}
        result={rAll}
        displayTerm={displayTerm}
        onDeepResearch={corpus ? onDeepResearch : undefined}
        onOpenCaderno={corpus ? () => setTab("caderno") : undefined}
        onOpenArtigo={!corpus ? () => setTab("artigo") : undefined}
      />

      {corpus && onRefineCorpus && (
        <CorpusSearchBar
          term={research.term}
          settings={research.settings}
          running={running}
          refining={refiningCorpus}
          totalSources={allSources.length}
          onSearch={onRefineCorpus}
          onOpenSettings={onOpenSettings}
          onOpenVitrines={onOpenVitrines}
        />
      )}

      {!corpus && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-2xl border border-line/80 bg-surface/80 px-4 py-2 text-[11.5px] text-muted">
          <span className="font-medium text-ink-soft">
            {research.settings.searchType === "lexical" ? "Léxica" : research.settings.searchType === "semantic" ? "Semântica" : "Híbrida"}
          </span>
          <span aria-hidden>·</span>
          <span>{research.settings.termScope === "literal" ? "Só o termo" : "A ideia (órbitas)"}</span>
          <span aria-hidden>·</span>
          <span>
            {scopeIds.length ? `${scopeIds.length} ${scopeIds.length === 1 ? "obra" : "obras"}` : `${allSources.length || "Todas"} obras`}
          </span>
          <span aria-hidden>·</span>
          <span className="truncate">{research.settings.model}</span>
          {research.settings.userSense && (
            <>
              <span aria-hidden>·</span>
              <span className="truncate text-clay" title={research.settings.userSense}>com nuance</span>
            </>
          )}
          <div className="ml-auto flex items-center gap-2">
            {onResearch && !running && (
              <button
                type="button"
                onClick={() => onResearch(research.term)}
                title="Reabrir a Porteira para ajustar parâmetros e refazer esta pesquisa"
                className="inline-flex items-center gap-1 rounded-lg border border-line bg-paper px-2.5 py-0.5 text-[11.5px] font-medium text-ink-soft transition-colors hover:border-clay/40 hover:text-clay"
              >
                <RotateCcw size={11} /> Refazer na Porteira
              </button>
            )}
            {onOpenSettings && (
              <button
                type="button"
                onClick={onOpenSettings}
                title="Abrir painel de Ajustes"
                className="inline-flex items-center gap-1 rounded-lg border border-line bg-paper px-2.5 py-0.5 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
              >
                <SlidersHorizontal size={11} /> Ajustes
              </button>
            )}
          </div>
        </div>
      )}

      <TabBar
        tabs={tabs}
        tab={tab}
        onTab={setTab}
        subTabs={tab === "taxonomia" ? taxSubTabs : undefined}
        subTab={tab === "taxonomia" ? activeTaxSub : undefined}
        onSubTab={tab === "taxonomia" ? setTaxSub : undefined}
        graphState={graphState}
        mode={mode}
        onMode={(v) => setTabView(tab, v)}
        onResetMode={tabViews[tab] ? () => setTabView(tab, null) : undefined}
      />

      <ViewModeContext.Provider value={mode}>
        <AuditContext.Provider value={auditEnv}>
          <CitationsProvider items={mergedCitations} onOpen={citeTab ? openCite : undefined} active={citeTab ? citeOpen : null}>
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
                      title={tab === "geral" && rAll.focus ? "Foco e panorama" : tab === "interrelacoes" && multi?.mode === "relation" ? "O par no corpus" : undefined}
                      text={tab === "interrelacoes" && multi?.mode === "relation"
                        ? "Os verbetes da Enciclopédia que tratam do par e os termos que fazem ponte entre os conceitos; a relação em si está na aba Síntese."
                        : corpus && tab === "lexica"
                          ? "Parágrafos, por obra, em que o termo (ou expressão booleana) aparece escrito nas obras selecionadas."
                          : corpus && tab === "semantica"
                            ? "Parágrafos que tratam do conceito com outras palavras, achados por semelhança vetorial nas obras selecionadas."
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
                      ) : readOpen && (tab === "lexica" || tab === "expandida" || tab === "semantica" || tab === "hibrida" || tab === "pensatas") ? (
                        // as listas: o trecho com os vizinhos na obra (a semântica confere a posição pelo texto)
                        <div className="hidden lg:block">
                          <CitationPane id={readOpen} attr="item" re={tab === "lexica" || tab === "expandida" || (tab === "hibrida" && !readSem) ? lexRe : re}
                            item={(tab === "lexica" || tab === "expandida" || (tab === "hibrida" && !readSem) ? allLexItems
                              : tab === "semantica" || tab === "hibrida" ? semCites : thoughtCites).get(readOpen)}
                            title={tab === "pensatas" ? "Pensata no corpus" : "Trecho no corpus"} verify={tab === "semantica" || readSem}
                            revision={rAll.provenance?.corpusFingerprint}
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
                            {sense && <ResultsLayout><SenseCard sense={sense} /></ResultsLayout>}
                            {running && Object.entries(rAll.definitionsPreview ?? {})
                              .filter(([term]) => !multi || !sel || sel === term)
                              .map(([term, definition]) => (
                                <section key={term} className="rounded-xl border border-[var(--line)] px-4 py-3">
                                  <h3 className="mb-2 text-sm font-semibold text-ink">
                                    {definition.origin === "corpus" ? "Definição no corpus" : "Definição inicial"}{multi && ` · ${term}`}
                                  </h3>
                                  <div className="prose-cons"><InlineCorpus text={definition.text} onResearch={onResearch} /></div>
                                </section>
                              ))}
                            <Panoramas r={r} lexSources={lexSources} running={running} onPick={pickSource} withSemantic={!multi}
                              // obras sem ocorrência: só na consulta inteira (por conceito, os zeros não foram contados)
                              zero={multi?.mode === "each" && sel ? [] : (r.lexical?.zeroSources ?? []).filter((z) => !lexSources.some((s) => s.indexId === z.indexId))}
                              empty={sel === REL ? "Nenhum parágrafo das obras selecionadas reúne os conceitos." : "Nenhuma ocorrência literal."} />
                          </div>
                        )}

                        {tab === "porteira" && (
                          <PorteiraXray research={research} totalSources={allSources.length} />
                        )}

                        {tab === "mapa" && (
                          <div className="space-y-3">
                            {selector}
                            {sel === REL ? (
                              <p className="text-sm text-muted">O mapa didático é montado por conceito. Escolha um deles acima.</p>
                            ) : (
                              (() => {  // 1.6.005: o mapa lê os blocos do conceito direto
                                const got = blocosOf(rAll.blocos, multi ? sel : research.term);
                                const nuclear = (got && rAll.sinteses?.[got.term]?.sintese?.texto) || got?.blocos.definologia?.sintese;
                                return (
                                  <DidacticMapView
                                    term={sel && sel !== REL ? sel : displayTerm}
                                    result={r}
                                    blocos={got?.blocos}
                                    nuclear={nuclear}
                                    running={running}
                                    onOpenTab={setTab}
                                    onResearch={onResearch}
                                  />
                                );
                              })()
                            )}
                          </div>
                        )}

                        {isBlocoTab(tab) && (
                          <>
                            {(() => {
                              const rel = rAll.relation;
                              const tablesBlock = multi && rel && (rel.tabelas?.length || rel.tabelasError || rel.tabelasNote || (running && !rel.tabelasMs && research.settings.comparisonTables !== false)) ? (
                                <ComparisonTables parts={multi.parts} tables={rel.tabelas} ms={rel.tabelasMs} error={rel.tabelasError} note={rel.tabelasNote}
                                  skeleton={running && !rel.tabelasMs && research.settings.comparisonTables !== false ? <Skeleton lines={5} /> : undefined} />
                              ) : null;
                              // 1.6.009: num conceito, a aba de um card dos blocos, um card por bloco (o Foco da pesquisa abre a
                              // Síntese); na relação, a Síntese traz os blocos da relação e as tabelas comparativas
                              const off = blocoOff(tab);
                              if (off && sel !== REL) {
                                return <div className="space-y-3">{selector}<p className="px-1 text-sm text-muted">{off}.</p></div>;
                              }
                              if (sel !== REL) {
                                const got = blocosOf(rAll.blocos, multi ? sel : research.term);
                                return (
                                  <div className="space-y-3">
                                    {selector}
                                    {rareNote && <ResultsLayout>{rareNote}</ResultsLayout>}
                                    {rAll.focus && tab === "sintese" && <ResultsLayout><FocusCard focus={rAll.focus} running={running} /></ResultsLayout>}
                                    {(defNote || (!got && r.aviso)) && (
                                      <ResultsLayout><p className="px-1 text-[12.5px] text-muted">{defNote || r.aviso}</p></ResultsLayout>
                                    )}
                                    <BlocosView blocos={got?.blocos} sinteses={got ? rAll.sinteses?.[got.term] : undefined}
                                      onResearch={onResearch} running={running} card={tab} onSaved={onSaved}
                                      gerar={got && rAll.ficha?.conceitos?.[got.term] ? { researchId: research.id, term: got.term } : undefined} />
                                  </div>
                                );
                              }
                              if (tab !== "sintese") {
                                return <div className="space-y-3">{selector}<p className="px-1 text-sm text-muted">{REL_ONLY_SYNTH}.</p></div>;
                              }
                              return (
                                <div className="space-y-3">
                                  {selector}
                                  {relNote && <ResultsLayout>{relNote}</ResultsLayout>}
                                  {relDefCard && <ResultsLayout>{relDefCard}</ResultsLayout>}
                                  {relacaoCount(rel?.blocos) ? <RelacaoView blocos={rel!.blocos!} extra={tablesBlock} onResearch={onResearch} /> : (
                                    <ResultsLayout>
                                      {running && !selectedError && !r.aviso && !rel?.done ? (
                                        <ToneCard tone="lav" title="Em preparação…" icon={<Brain size={14} />}><Skeleton lines={5} /></ToneCard>
                                      ) : <p className="px-1 text-sm text-muted">{r.aviso || selectedError || "Indisponível."}</p>}
                                      {tablesBlock}
                                    </ResultsLayout>
                                  )}
                                </div>
                              );
                            })()}
                          </>
                        )}

                        {tab === "dimensoes" && (
                          <div className="space-y-3">
                            {selector}
                            {blocoOff("dimensoes") ? <p className="px-1 text-sm text-muted">{blocoOff("dimensoes")}.</p>
                              : sel === REL ? <p className="px-1 text-sm text-muted">As dimensões são de cada conceito; escolha um deles acima.</p>
                                : <DimensoesView blocos={blocosOf(rAll.blocos, multi ? sel : research.term)?.blocos} onResearch={onResearch} />}
                          </div>
                        )}

                        {tab === "interrelacoes" && (
                          <>
                            {selector}
                            {multi?.mode === "relation" ? (
                              <PairLinks parts={multi.parts} relation={rAll.relation} concepts={rAll.thesaurus?.expand?.concepts ?? []}
                                running={running} onResearch={onResearch} priorities={rAll.orchestration?.abas.interrelacoes?.prioridades}
                                why={rAll.orchestration?.abas.interrelacoes?.porque} sources={scopeIds} />
                            ) : sel === REL ? (
                              <p className="text-sm text-muted">
                                As interrelações são feitas por conceito. {multi?.mode === "each" ? "Escolha um deles acima." : "Esta pesquisa foi feita só sobre a relação entre os conceitos; a relação entre eles está na aba Síntese."}
                              </p>
                            ) : (
                              // os campos correlatos, a síntese interdisciplinar e 1 card próprio por área analisada
                              <ResultsLayout>
                                {INTER_MODULES.filter((k) => !!r.modules[k] || (k === "especialidades" && running && interOn))
                                  .map((k, i) => renderModule(k, i + 1))}
                                {mode !== "text" && visibleInterAreas(r.modules.especialidades?.interAreas).length > 0 ? (
                                  <InterdisciplinarAreaCards areas={r.modules.especialidades!.interAreas!} onResearch={onResearch} />
                                ) : null}
                              </ResultsLayout>
                            )}
                          </>
                        )}

                        {tab === "terminologia" && (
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
                                {/* análise linguística do termo, sem o corpus (a Definologia está na Compreensão) */}
                                {MODULE_ORDER.filter((k) => k !== "termos_associados" && !APROF_MODULES.includes(k)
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
                                  // 1.4.154: sem o que os Derivados, as Locuções e as Formas já mostram
                                  associados: (running || neoMods.termos_associados) && renderModule("termos_associados", 7, neoMods.termos_associados, "", neoShown(neo)),
                                }} />
                              </ResultsLayout>
                            )}
                          </>
                        )}

                        {tab === "hibrida" && (
                          <>
                            {lexSources.length > 0 || semItems.length > 0 ? (
                              <>
                                <ResultsLayout>
                                  <Panorama sources={hybridBySource(hybridItems)} unit="trechos" onPick={pickHybrid}
                                    title="Panorama por obra · base híbrida" />
                                </ResultsLayout>
                                <p style={toneVars("olive")}
                                  className="flex items-start gap-2.5 rounded-2xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-4 py-2.5 text-[13px] leading-relaxed text-[var(--tone)]">
                                  <GitMerge size={15} className="mt-0.5 shrink-0" />
                                  <span>
                                    {nParas(hybridItems.filter((x) => x.origin === "lexica").length)} da léxica e{" "}
                                    {hybridItems.filter((x) => x.origin === "semantica").length} trechos da semântica, numa lista só e sem
                                    repetição. A ordem é a fusão das posições: um trecho no alto de qualquer das duas buscas sobe.
                                    {hybridLexTotal > hybridLexLoaded && (hybridLexLoaded >= HYBRID_LEX_MAX
                                      ? <> A léxica entra com os {HYBRID_LEX_MAX} primeiros dos {hybridLexTotal} parágrafos.</>
                                      : hybridHalt === research.id
                                        ? <> A léxica entra com {hybridLexLoaded} dos {hybridLexTotal} parágrafos: os demais não vieram.</>
                                        : <> Carregando os demais parágrafos da léxica ({hybridLexLoaded} de {hybridLexTotal})…</>)}
                                  </span>
                                </p>
                                <div className="flex justify-end">
                                  <button
                                    className="text-xs text-muted hover:text-clay"
                                    onClick={() => setOpenSrc((o) => ({ ...o, ...Object.fromEntries(hybridBlocks.map((g) => [hybKey(g.indexId), !allHybOpen])) }))}
                                  >
                                    {allHybOpen ? "recolher todas" : "expandir todas"}
                                  </button>
                                </div>
                                {hybridBlocks.map((g, i) => (
                                  <HybridSourceBlock key={hybKey(g.indexId)} group={g} index={sourceIndex.get(g.indexId) ?? i}
                                    open={isHybOpen(g.indexId)} onToggle={() => setOpenSrc((o) => ({ ...o, [hybKey(g.indexId)]: !isHybOpen(g.indexId) }))}
                                    lexRe={lexRe} re={re} active={readOpen} onRead={setReadOpen} />
                                ))}
                              </>
                            ) : running ? <Skeleton lines={6} /> : (
                              <p className="text-sm text-muted">Nenhum trecho nas duas buscas.</p>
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
                            {corpus && research.settings.corpusExpandView !== "separated" && (r.lexical?.thesaurusForms?.length ?? 0) > 0 && (
                              <p className="rounded-lg bg-[var(--tone-sky-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-sky-fg)]">
                                <b>Formas incluídas na busca:</b> {research.term} · {r.lexical!.thesaurusForms!.join(" · ")}
                              </p>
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
                                open={isSourceOpen(s.indexId)}
                                onToggle={() => setOpenSrc((o) => ({ ...o, [openKey(s.indexId)]: !isSourceOpen(s.indexId) }))}
                                extraItems={corpus ? extraBySource[s.indexId] : undefined}
                                onLoadMore={corpus ? () => { void loadMoreLexical(s); } : undefined}
                                loadingMore={corpus ? !!loadingMoreBySource[s.indexId] : false}
                                exhaustedMore={corpus ? !!exhaustedBySource[s.indexId] : false} />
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

                        {tab === "expandida" && (
                          <ExpandedLexical r={r} rAll={rAll} term={research.term} corpus={corpus} active={readOpen} onRead={setReadOpen}
                            labels={[...lexSources, ...(r.lexical?.zeroSources ?? [])]} />
                        )}

                        {tab === "base" && (
                          <div className="space-y-4">
                            {selector}
                            {sel === REL && !canon && !running ? (
                              // pesquisas anteriores à 1.4.113 não guardam a base da relação
                              <p className="text-sm text-muted">A relação lê os parágrafos em que os conceitos aparecem juntos (aba Busca léxica). Esta pesquisa é anterior à base da relação na aba Canônica: refaça a pesquisa para vê-la.</p>
                            ) : !canon && running ? <Skeleton lines={6} /> : (
                              <Suspense fallback={<Skeleton lines={6} />}>
                                <CanonView canon={canon} modules={r.modules} relacao={sel === REL ? relacaoCitadas(rAll.relation?.blocos) : undefined} llm={rAll.llm} running={running} re={lexRe} />
                              </Suspense>
                            )}
                          </div>
                        )}

                        {tab === "taxonomia" && (
                          <TaxonomiaView
                            taxonomia={rAll.taxonomia}
                            canon={rAll.canon ?? canon}
                            sourceIndex={sourceIndex}
                            running={running}
                            disabled={!tabOn("taxonomia", research.settings)}
                            re={lexRe}
                            activeSubTab={activeTaxSub}
                            onSelectSubTab={setTaxSub}
                          />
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
                          research.status === "done" ? (
                            <Suspense fallback={<Skeleton lines={6} />}>
                              <ReportView research={research} result={rAll} prices={prices} />
                            </Suspense>
                          ) : <p className="text-sm text-muted">O relatório fica disponível quando a pesquisa terminar.</p>
                        )}

                        {tab === "tec" && !corpus && (
                          <Suspense fallback={<Skeleton lines={6} />}>
                            <TecView
                              inventories={rAll.inventarios}
                              status={research.status}
                              openNotebook={() => setTab("caderno")}
                              research={research}
                              onSaved={onSaved}
                            />
                          </Suspense>
                        )}
                        {tab === "artigo" && !corpus && (
                          research.status === "done" ? (
                            <Suspense fallback={<Skeleton lines={6} />}>
                              <ArtigoView
                                key={research.id}
                                research={research}
                                typo={typo}
                                onSaved={onSaved}
                                onResearch={onResearch}
                              />
                            </Suspense>
                          ) : (
                            <p className="text-sm text-muted">O artigo pode ser compilado e redigido quando a pesquisa terminar.</p>
                          )
                        )}
                        {tab === "caderno" && (
                          research.status === "done" ? (
                            <Suspense fallback={<Skeleton lines={6} />}>
                              <CadernoView research={research} megacons={megacons} onSaved={onSaved} />
                            </Suspense>
                          ) : <p className="text-sm text-muted">O caderno pode ser montado quando a pesquisa terminar.</p>
                        )}

                        {tab === "verbetes" && (
                          r.verbetes?.length ? <EntriesShowcase items={r.verbetes} more={r.verbetesMore} zoom={typo.fontScale} active={readOpen} onRead={setReadOpen} /> :
                            running ? <Skeleton lines={6} /> :
                              <p className="text-sm text-muted">
                                {corpus
                                  ? "Nenhum verbete sugerido pela busca vetorial. Para ter verbetes sugeridos, inclua a Enciclopédia da Conscienciologia nas obras (Ajustes › Fontes)."
                                  : "Nenhum verbete na base canônica desta pesquisa. A vitrine lê os trechos da base canônica: para ter verbetes sugeridos, inclua a Enciclopédia da Conscienciologia nas obras (Ajustes › Fontes)."}
                              </p>
                        )}

                        {tab === "pensatas" && (
                          r.pensatas?.length ? <ThoughtsShowcase items={r.pensatas} more={r.pensatasMore} zoom={typo.fontScale} active={readOpen} onRead={setReadOpen} /> :
                            running ? <Skeleton lines={6} /> :
                              <p className="text-sm text-muted">
                                {corpus
                                  ? "Nenhuma pensata selecionada pela busca vetorial. Para ter pensatas, inclua o Léxico de Ortopensatas nas obras (Ajustes › Fontes)."
                                  : "Nenhuma pensata na base canônica desta pesquisa. A vitrine lê os trechos da base canônica: para ter pensatas, inclua o Léxico de Ortopensatas nas obras (Ajustes › Fontes)."}
                              </p>
                        )}

                        {tab === "formas" && (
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
                              onBridge={multi?.mode === "relation" && sel === REL ? () => setTab("interrelacoes") : undefined}
                              extra={(
                                <p className="text-[12.5px] text-muted">
                                  Os Termos Associados estão na aba{" "}
                                  <button type="button" onClick={() => setTab("neo")} className="text-ink-soft underline decoration-[var(--line-strong)] underline-offset-2 hover:text-ink">
                                    Neologia
                                  </button>.
                                </p>
                              )}
                            />
                            {/* a família léxica: as formas criadas a partir do radical (antes, aba própria e os derivados da Neologia) */}
                            {famTerm && sel !== REL ? (
                              <Suspense fallback={<Skeleton lines={6} />}>
                                <FamilyView research={research} term={famTerm} family={family} modules={r.modules} allSources={allSources}
                                  onResearch={onResearch} />
                              </Suspense>
                            ) : multi ? (
                              <p className="text-sm text-muted">Cada conceito tem a sua família léxica: escolha um deles acima.</p>
                            ) : null}
                          </div>
                        )}

                        {tab === "semantica" && (
                          <>
                            {corpusSemantic && glossaryDef && (
                              <GlossaryDefinitionCard definition={glossaryDef} citations={rAll.citations}
                                usedInSearch={r.semantic?.glossaryContext === "used"} />
                            )}
                            {corpusSemantic && r.semantic?.glossaryContext === "unavailable" && (
                              <p className="text-sm text-muted">Sem definição canônica verificada para esta consulta. A busca vetorial usou o termo.</p>
                            )}
                            {corpusSemantic && r.semantic?.glossaryContext === "fallback" && (
                              <p className="text-sm text-muted">O contexto do glossário ficou indisponível. A busca vetorial usou o termo.</p>
                            )}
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
                            {semItems.length ? (
                              <>
                                <ResultsLayout>
                                  <Panorama sources={hybridBySource(semFused)} unit="trechos" onPick={pickSemantic}
                                    title="Panorama por obra · busca semântica" />
                                </ResultsLayout>
                                <div className="flex justify-end">
                                  <button
                                    className="text-xs text-muted hover:text-clay"
                                    onClick={() => setOpenSrc((o) => ({ ...o, ...Object.fromEntries(semBlocks.map((g) => [semBKey(g.indexId), !allSemOpen])) }))}
                                  >
                                    {allSemOpen ? "recolher todas" : "expandir todas"}
                                  </button>
                                </div>
                                {semBlocks.map((g, i) => (
                                  <HybridSourceBlock key={semBKey(g.indexId)} group={g} semantic index={sourceIndex.get(g.indexId) ?? i}
                                    open={isSemOpen(g.indexId)} onToggle={() => setOpenSrc((o) => ({ ...o, [semBKey(g.indexId)]: !isSemOpen(g.indexId) }))}
                                    lexRe={re} re={re} active={readOpen}
                                    onRead={(id) => { if (corpusSemantic) setCiteOpen(null); setReadOpen(id); }} />
                                ))}
                              </>
                            ) :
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
