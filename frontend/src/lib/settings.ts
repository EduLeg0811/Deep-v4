/** Ajustes da pesquisa e preferências guardados no navegador: padrões, migrações únicas e estado persistido. */
import { useEffect, useState } from "react";
import { ENC_INDEX, oneEncyclopedia } from "./config";
import { ALL_TABS, DEFAULT_TABS, OLD_TAB_IDS, type ChoiceTab } from "./tabs";
import type { Options, Settings } from "./types";
import { MODELO_RACIOCINIO, MODELO_RAPIDO, MODELO_WEB } from "./modelos.gerado";

export const DEFAULT_SETTINGS: Settings = {
  researchMode: "deep",
  earlyCore: true,
  lexicalPerSource: 10,
  semanticMinScore: 0.40,
  model: MODELO_RAPIDO,
  effort: "low",
  dossieEffort: "medium",
  viewMode: "lines",
  searchType: "hybrid",
  lexicalMatch: "auto",
  lexicalStem: false,
  ordering: "explain",
  displayOrder: "source",
  lexicalQuery: "",
  sources: ["ec_wv", "lo", "dac"],
  encMode: "wv",
  tabs: [...DEFAULT_TABS],
  cardsBlocos: ["nenhum"],
  blocosConferencia: false,
  interdisciplinar: false,
  showcaseTotal: 12,
  showcaseMode: "canon",
  showcaseCut: 5,
  thesaurusRelated: 80,
  comparisonTables: false,
  termScope: "ask",
  familyMax: 12,
  glossaryMode: "canonical",
  porteiraMode: "variantes",
  corpusExpandView: "unified",
  aiPool: 1000,
  aiTotal: 6000,
  aiCanon: 400,
  aiCanonCut: 2,
  reasoningModel: MODELO_RACIOCINIO,
  interModel: MODELO_WEB,
  interEffort: "medium",
  interWebSearch: true,
  compItems: 12,
  llmCache: true,
};

export const CORPUS_SETTINGS: Settings = {
  ...DEFAULT_SETTINGS,
  researchMode: "corpus",
  semanticMinScore: 0.40,
  semanticGlossaryContext: true,
  porteiraMode: "variantes",
  termScope: "ask",
  corpusExpandView: "unified",
  ordering: "bm25",
  tabs: ["caderno"],
  cardsBlocos: ["nenhum"],
  earlyCore: false,
  comparisonTables: false,
  blocosConferencia: false,
  graphPrefetch: false,
  interWebSearch: false,
  showcaseMode: "independent",
};

const DEFAULTS_REVISION = "2026-11-13";

/** Migrações únicas dos ajustes salvos; devolve true se alguma foi aplicada. */
function migrateStored(stored: Partial<Settings>): boolean {
  let changed = false;
  // 1.6.003: os ids de aba e o card Síntese ganharam o nome de hoje (antes da filtragem das abas que saíram, abaixo)
  const renamed = (xs: unknown[], map: Record<string, string>) => xs.map((x) => (typeof x === "string" && map[x]) || x);
  if (Array.isArray(stored.tabs) && stored.tabs.some((t) => (t as string) in OLD_TAB_IDS)) {
    stored.tabs = renamed(stored.tabs, OLD_TAB_IDS) as ChoiceTab[];
    changed = true;
  }
  if (stored.focusTab && OLD_TAB_IDS[stored.focusTab]) {
    stored.focusTab = OLD_TAB_IDS[stored.focusTab] as Settings["focusTab"];
    changed = true;
  }
  if (Array.isArray(stored.cardsBlocos) && stored.cardsBlocos.includes("dossie_blocos")) {
    stored.cardsBlocos = renamed(stored.cardsBlocos, { dossie_blocos: "sintese" }) as string[];
    changed = true;
  }
  // 1.5.039: «Aba em foco» virou «Abas»; com uma aba em foco, só ela fica marcada (vazio = o padrão novo)
  if ("focusTab" in stored) {
    if (stored.focusTab && !stored.tabs) stored.tabs = [stored.focusTab as ChoiceTab];
    delete stored.focusTab;
    changed = true;
  }
  // 1.5.038 (ADR 0003): a porteira em Auto saiu; quem a usava fica em Variantes
  if ((stored.porteiraMode as string | undefined) === "auto") {
    stored.porteiraMode = "variantes";
    changed = true;
  }
  // "Explicativos" (nota da IA) virou o padrão: ajustes salvos antes dele passam a usá-lo uma vez
  if (localStorage.getItem("dr.migr.explain") !== "1") {
    delete stored.ordering;
    localStorage.setItem("dr.migr.explain", "1");
    changed = true;
  }
  // exibição dos resultados: o padrão passou a ser "Linhas" (valor salvo antes disso é descartado uma vez)
  if (localStorage.getItem("dr.migr.viewlines") !== "1") {
    delete stored.viewMode;
    localStorage.setItem("dr.migr.viewlines", "1");
    changed = true;
  }
  // 30/10, 03/11, 04/11 e 11/11: ajustes retirados do menu e do contrato (substituídos por decisões unificadas da arquitetura);
  // o valor salvo é apagado
  for (const k of ["compSplit", "effortFloor", "compDedupe", "glossaryVersion", "hybridDedupe", "lexicalMinChars", "defFirst",
    "citations", "thesaurusFunnel", "lexiconLayers",
    "porteiraPlan", "orchestratorAi", "porteiraMatch", "thesaurusExpand", "semanticRag", "semanticLiteral", "mmrLambda",
    "citationCheck", "sistReforco", "sistFileSearch",
    "hybridWeight", "semanticMinRelevance", "semanticCandidates", "semanticTotal", "lexicalPool", "aiCanonMin",
    // 18/11 (1.5.051): ligavam o que a aba já liga (Grafos, Sistematização); a aba decide
    "graphPrefetch", "sistematizacao",
    // 18/11 (1.6.000, ADR 0005): o Dossiê antigo, a Sistematização e a revisão saíram; os blocos são a Compreensão
    "compModel", "compEffort", "sistModel", "sistEffort", "orchestratorReview", "blocosNovos", "fichaSombra",
    // 1.6.006: os pares por papel viraram três níveis (rápido, raciocínio, web: AI_ROLES)
    "porteiraMatchModel", "porteiraMatchEffort", "matchFallbackModel", "matchFallbackEffort", "orchestratorModel",
    "orchestratorEffort", "interpretModel", "interpretEffort", "spellModel", "spellEffort", "bridgeModel", "bridgeEffort",
    "rareModel", "rareEffort", "graphModel", "graphEffort"]) {
    if (k in stored) {
      delete (stored as Record<string, unknown>)[k];
      changed = true;
    }
  }
  // 1.6.000: as abas que saíram deixam a lista; as Relações Interdisciplinares voltam ao padrão (desligadas, esforço
  // médio), uma vez
  if (localStorage.getItem("dr.migr.blocos16") !== "1") {
    if (Array.isArray(stored.tabs)) stored.tabs = stored.tabs.filter((t) => (ALL_TABS as string[]).includes(t));
    delete stored.interdisciplinar;
    delete stored.interEffort;
    localStorage.setItem("dr.migr.blocos16", "1");
    changed = true;
  }
  // Blocos de compreensão passam a vir desligados por padrão ("nenhum"), uma vez para quem tinha o padrão anterior ([])
  if (localStorage.getItem("dr.migr.blocos_off") !== "1") {
    if (Array.isArray(stored.cardsBlocos) && stored.cardsBlocos.length === 0) {
      delete stored.cardsBlocos;
    }
    localStorage.setItem("dr.migr.blocos_off", "1");
    changed = true;
  }
  // Novos defaults unificados (05/12): similaridade 0.40, conferência/tabelas desligadas. As vitrines voltaram a
  // "canon" no padrão em 06/12; apagar o "canon" gravado só faz o usuário seguir o padrão
  if (localStorage.getItem("dr.migr.defaults_20261205") !== "1") {
    if (stored.semanticMinScore === 0.45 || stored.semanticMinScore === 0.38) delete stored.semanticMinScore;
    if (stored.blocosConferencia === true) delete stored.blocosConferencia;
    if (stored.comparisonTables === true) delete stored.comparisonTables;
    if (stored.showcaseMode === "canon") delete stored.showcaseMode;
    localStorage.setItem("dr.migr.defaults_20261205", "1");
    changed = true;
  }
  // 08/11 (1.4.187): a opção «o mesmo» (raciocínio = "") saiu do menu; quem a escolheu fica com o modelo das seções
  if (stored.reasoningModel === "") {
    stored.reasoningModel = stored.model ?? DEFAULT_SETTINGS.model;
    changed = true;
  }
  // 02/11: Desambiguação, Relação, Tabelas e Foco passam ao modelo de raciocínio, esforço médio (indicação da OpenAI para
  // escrita a partir do material dado, pela metade do preço do sol); uma vez, sem rever os demais padrões
  if (localStorage.getItem("dr.migr.terra") !== "1") {
    delete stored.reasoningModel;
    delete stored.dossieEffort;
    localStorage.setItem("dr.migr.terra", "1");
    changed = true;
  }
  // 04/11: a base da relação passou a 60 trechos e ganhou a definição de cada conceito (1.4.116); o valor salvo antes
  // (30) não deixava o novo padrão chegar. Uma vez, sem rever os demais padrões
  if (localStorage.getItem("dr.migr.relacao") !== "1") {
    delete (stored as Record<string, unknown>).aiRelation;
    delete (stored as Record<string, unknown>).aiRelationDef;
    localStorage.setItem("dr.migr.relacao", "1");
    changed = true;
  }
  // 08/11 (1.4.194, ADR 0001): a base canônica virou a única fonte dos cards; a base de entrada e a canônica ganharam
  // folga (2.000 por obra, 15.000 somadas, 800 na canônica) e o corte volta a 3. Uma vez, sem rever os demais padrões
  if (localStorage.getItem("dr.migr.bases") !== "1") {
    delete stored.aiPool;
    delete stored.aiTotal;
    delete stored.aiCanon;
    delete stored.aiCanonCut;
    localStorage.setItem("dr.migr.bases", "1");
    changed = true;
  }
  // 10/11 (1.4.219): a pesquisa híbrida virou o padrão (a Busca semântica sempre traz os trechos dela); o tipo salvo
  // antes dá lugar a ela uma vez
  if (localStorage.getItem("dr.migr.hybrid") !== "1") {
    delete stored.searchType;
    localStorage.setItem("dr.migr.hybrid", "1");
    changed = true;
  }
  if (localStorage.getItem("dr.migr.cut2") !== "1") {
    if (stored.aiCanonCut === 3) {
      delete stored.aiCanonCut;
      changed = true;
    }
    localStorage.setItem("dr.migr.cut2", "1");
  }
  if (localStorage.getItem("dr.defaults.rev") !== DEFAULTS_REVISION) {
    delete (stored as Record<string, unknown>).graphInReport; // ajuste antigo (grafo no Word), substituído por graphPrefetch
    delete (stored as Record<string, unknown>).allMax;
    localStorage.setItem("dr.defaults.rev", DEFAULTS_REVISION);
    changed = true;
  }
  return changed;
}

export function loadSettings(): Settings {
  try {
    const raw = localStorage.getItem("dr.settings");
    const stored = raw ? JSON.parse(raw) : {};
    let migrated = migrateStored(stored);
    if (Array.isArray(stored.sources)) {  // uma Enciclopédia só (as três juntas repetiam os parágrafos)
      if (!stored.encMode) {
        stored.encMode = (Object.keys(ENC_INDEX) as (keyof typeof ENC_INDEX)[]).find((mode) => stored.sources!.includes(ENC_INDEX[mode]));
        migrated ||= !!stored.encMode;
      }
      const one = oneEncyclopedia(stored.sources, stored.encMode);
      migrated ||= one.length !== stored.sources.length;
      stored.sources = one;
    }
    const settings: Settings = { ...DEFAULT_SETTINGS, ...stored, researchMode: "deep", lexicalQuery: "" };
    // Alinhamento com os pisos validados pela API (EXPLAIN_POOL = 30, MENTION_FLOOR = 1.5, familyMax 1..40)
    if (settings.aiPool < 30) { settings.aiPool = 50; migrated = true; }
    if (settings.aiCanonCut < 1) { settings.aiCanonCut = 1; migrated = true; }
    if (settings.familyMax != null) {
      const clamped = Math.max(1, Math.min(40, Math.round(settings.familyMax)));
      if (clamped !== settings.familyMax) { settings.familyMax = clamped; migrated = true; }
    }
    if (migrated) localStorage.setItem("dr.settings", JSON.stringify(settings)); // senão o antigo volta ao recarregar
    return settings;
  } catch {
    return DEFAULT_SETTINGS;
  }
}

/** Esforços que o modelo aceita (o servidor diz; sem resposta dele, os três de sempre). */
export function effortsFor(o: Options | null | undefined, model: string): string[] {
  return o?.modelEfforts?.[model] ?? o?.efforts ?? ["low", "medium", "high"];
}

/** 1.6.006: os três níveis de modelo (o mesmo mapa de config.AI_ROLES no backend, conferido por
 * backend/tests/test_settings_contract.py), na ordem do bloco «Modelos e esforços». Cada papel de IA do backend
 * (config.PAPEIS) segue um nível; o orquestrador, a 2ª conferência e o corretor guardam o esforço próprio. */
export const AI_ROLES = [
  { id: "rapido", name: "Rápido", model: "model", effort: "effort",
    info: `Os lotes dos blocos, os cards da Terminologia e da Neologia, os Termos Associados, a porteira (leitura da consulta, corretor, 1ª conferência no corpus), a ponte, os sinônimos do conceito e o Grafo (padrão: ${MODELO_RAPIDO} · baixo; o corretor sem raciocínio).` },
  { id: "raciocinio", name: "Raciocínio", model: "reasoningModel", effort: "dossieEffort",
    info: `Foco, Relação e Tabelas comparativas; também o Orquestrador e a 2ª tentativa da conferência no corpus, com esforço baixo (padrão: ${MODELO_RACIOCINIO} · médio).` },
  { id: "web", name: "Relações Interdisciplinares", model: "interModel", effort: "interEffort",
    info: `Curadoria de 3 a 6 áreas externas e aprofundamento paralelo por área com busca na internet (padrão: ${MODELO_WEB} · médio). Desligadas no padrão.` },
] as const satisfies readonly { id: string; name: string; info: string; model: keyof Settings; effort: keyof Settings }[];

type ModelKey = (typeof AI_ROLES)[number]["model"];
type EffortKey = (typeof AI_ROLES)[number]["effort"];

/** {chave: valor} do modelo e do esforço dos papéis dados, para enviar ao servidor. */
export function roleValues(s: Settings, ids: string[]): Record<string, string> {
  const out: Record<string, string> = {};
  for (const r of AI_ROLES.filter((x) => ids.includes(x.id))) {
    out[r.model] = s[r.model] ?? DEFAULT_SETTINGS[r.model] ?? "";
    out[r.effort] = s[r.effort] ?? DEFAULT_SETTINGS[r.effort] ?? "";
  }
  return out;
}

/** Todos os papéis num modelo e num esforço (o esforço que o modelo não aceita vira o mais próximo). */
export function allRoles(s: Settings, o: Options | null | undefined, model: string, effort: string): Settings {
  const out: Settings = { ...s };
  for (const r of AI_ROLES) {
    out[r.model] = model;
    out[r.effort] = effortsFor(o, model).includes(effort) ? effort : "low";
  }
  return out;
}

/** Os modelos e esforços de todos os papéis de volta ao padrão (o do servidor, se ele respondeu). */
export function resetRoles(s: Settings, o: Options | null | undefined): Settings {
  const out: Settings = { ...s };
  for (const r of AI_ROLES) {
    out[r.model] = (o?.defaults[r.model] as string | undefined) ?? DEFAULT_SETTINGS[r.model] ?? "";
    out[r.effort] = (o?.defaults[r.effort] as string | undefined) ?? DEFAULT_SETTINGS[r.effort] ?? "";
  }
  return out;
}

/** Descarta escolhas que o servidor não oferece mais e acerta cada esforço ao seu modelo: o que o modelo não aceita
 * vira o padrão, se ele o aceita, ou "medium" (o padrão da OpenAI). */
export function fitToOptions(s: Settings, o: Options): Settings {
  const out: Settings = { ...s };
  const def = (k: ModelKey | EffortKey) => (o.defaults[k] as string | undefined) ?? DEFAULT_SETTINGS[k] ?? "";
  for (const { model: m, effort: e } of AI_ROLES) {
    if (m === "reasoningModel" && out[m] === "") out[m] = out.model; // «o mesmo» das versões antigas: o das seções
    if (!o.models.includes(out[m] ?? "")) out[m] = def(m);
    const ok = effortsFor(o, out[m] ?? "");
    if (!ok.includes(out[e] ?? "")) out[e] = ok.includes(def(e)) ? def(e) : ok.includes("medium") ? "medium" : ok[0];
  }
  return out;
}

/** Migração única dos ajustes da Busca Corpus: ativa o novo padrão com Porteira ligada (Variantes + Perguntar). */
export function loadCorpusSettings(): Partial<Settings> {
  try {
    const raw = localStorage.getItem("dr.corpusSettings");
    const stored: Partial<Settings> = raw ? JSON.parse(raw) : {};
    if (localStorage.getItem("dr.migr.corpusPorteira") !== "1") {
      delete stored.porteiraMode;
      delete stored.termScope;
      localStorage.setItem("dr.migr.corpusPorteira", "1");
      localStorage.setItem("dr.corpusSettings", JSON.stringify(stored));
    }
    return stored;
  } catch {
    return {};
  }
}

/** Estado simples persistido no navegador (preferências de visualização). */
export function useStoredState<T>(key: string, initial: T): [T, (v: T | ((prev: T) => T)) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw == null ? initial : (JSON.parse(raw) as T);
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* armazenamento indisponível */
    }
  }, [key, value]);
  return [value, setValue];
}

/** Perfis prontos (1.6.000, ADR 0005): o custo e o tempo da pesquisa em três níveis, sem mexer ajuste por ajuste.
 *  Mudam os modelos, os cards dos Blocos, as Relações Interdisciplinares, a conferência dos blocos e as abas; as
 *  fontes, a busca e a lista ficam como estão. */
export const PERFIS: { id: string; nome: string; info: string; aplicar: (s: Settings, o: Options | null | undefined) => Settings }[] = [
  {
    id: "economico", nome: "Econômico",
    info: "4 cards principais com conferência ativa, sem busca web. Base de até 200 trechos, com Mapa e Caderno.",
    aplicar: (s, o) => ({ ...allRoles(s, o, MODELO_RAPIDO, "low"), interdisciplinar: false, blocosConferencia: true,
      cardsBlocos: ["sintese", "funcionamento", "consciencia", "pratica"], tabs: [...DEFAULT_TABS], aiCanon: 200 }),
  },
  {
    id: "padrao", nome: "Equilibrado",
    info: "Todos os cards com conferência. Base de até 400 trechos, com Mapa e Caderno.",
    aplicar: (s, o) => ({ ...resetRoles(s, o), interdisciplinar: false, blocosConferencia: true, cardsBlocos: [],
      tabs: [...DEFAULT_TABS], aiCanon: DEFAULT_SETTINGS.aiCanon }),
  },
  {
    id: "profundo", nome: "Profundo",
    info: "Todos os cards e abas, com conferência e pesquisa interdisciplinar na web. Maior custo e tempo.",
    aplicar: (s, o) => ({ ...resetRoles(s, o), interdisciplinar: true, interWebSearch: true, blocosConferencia: true,
      cardsBlocos: [], tabs: [...ALL_TABS], aiCanon: DEFAULT_SETTINGS.aiCanon }),
  },
];
