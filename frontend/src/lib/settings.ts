/** Ajustes da pesquisa e preferências guardados no navegador: padrões, migrações únicas e estado persistido. */
import { useEffect, useState } from "react";
import { migrateSourcePrefs } from "./fontes";
import { ALL_TABS, DEFAULT_TABS, OLD_TAB_IDS, type ChoiceTab } from "./tabs";
import type { BotSettings, Options, Settings } from "./types";
import { MODELO_RACIOCINIO, MODELO_RAPIDO, MODELO_WEB } from "./modelos.gerado";

/** Índice padrão de importância por obra no BOT (1 = apoio pontual, 5 = prioridade máxima). */
export const DEFAULT_BOT_SOURCE_WEIGHTS: Record<string, number> = {
  "lo-tab": 5,
  "lo-intro": 5,
  dac: 5,
  "book-700-exp": 4,
  ecwv: 4,
  projeciologia: 4,
  "dicionario-de-neologismos": 4,
  tea: 3,
  hsr: 3,
  hsp: 3,
  ccg: 3,
  tnp: 3,
  prox: 3,
  dupla: 3,
  tc: 3,
  zf: 3,
  ne: 3,
  proj1986: 3,
  oque: 3,
  mr: 3,
  "mini-arlindo": 2,
  "mini-edu": 2,
  quest: 2,
  "quest-tab-ord": 2,
  "blog-tertulias": 2,
  "transcricoes-tertulias": 2,
  "entrevistas-zefiro": 2,
  "anotacoes-verbetes-edu": 2,
  "circulo-mentalsomatico": 2,
  "curso-evoluciologos": 2,
};

/** Os ajustes do bot quando o navegador não guardou nenhum. */
export const DEFAULT_BOT_SETTINGS: BotSettings = {
  funnelVersion: 4,
  style: "analitico",
  model: MODELO_RACIOCINIO,
  effort: "medium",
  sources: ["ecwv", "lo-tab", "dac", "projeciologia", "book-700-exp", "tea", "hsp", "hsr", "tnp", "prox", "dupla", "tc", "ccg"],
  lexLimit: 120,
  semLimit: 120,
  candidateBudget: 200,
  resultLimit: 32,
  minRelevance: 3,
  sourceWeights: DEFAULT_BOT_SOURCE_WEIGHTS,
  compareEnabled: false,
  compareModel: MODELO_RACIOCINIO,
  compareEffort: "medium",
  compareVectorStore: "default",
  compareVectorMaxResults: 24,
  logEnabled: true,
};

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
  sources: ["ecwv", "lo-tab", "dac"],
  tabs: [...DEFAULT_TABS],
  cardsBlocos: [],
  interdisciplinar: false,
  showcaseTotal: 12,
  showcaseMode: "canon",
  showcaseCut: 4,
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
  lexicalPerSource: 20,
  semanticMinScore: 0.40,
  semanticGlossaryContext: true,
  porteiraMode: "variantes",
  termScope: "ask",
  corpusExpandView: "unified",
  ordering: "bm25",
  tabs: ["caderno", "verbetes", "pensatas"],
  cardsBlocos: ["nenhum"],
  earlyCore: false,
  comparisonTables: false,
  interWebSearch: false,
  showcaseMode: "independent",
  showcaseTotal: 20,
  familyMax: 20,
};

/** A versão do formato dos Ajustes salvos fica em `dr.settings.v`. Cada passo de `FORMAT_STEPS` leva os Ajustes de uma
 * versão à seguinte e roda uma vez só; um passo novo entra no fim da lista. */
const FORMAT_KEY = "dr.settings.v";

type Stored = Partial<Settings> & Record<string, unknown>;

const FORMAT_STEPS: ((stored: Stored) => void)[] = [
  // 1: os padrões que mudaram até 07/12 passam a valer sobre o valor salvo antes deles
  (stored) => {
    delete stored.ordering;  // "Explicativos" (nota da IA)
    delete stored.viewMode;  // "Linhas"
    // as abas que saíram deixam a lista; as Relações Interdisciplinares voltam ao padrão (desligadas, esforço médio)
    if (Array.isArray(stored.tabs)) stored.tabs = stored.tabs.filter((t) => (ALL_TABS as string[]).includes(t));
    delete stored.interdisciplinar;
    delete stored.interEffort;
    // Blocos de compreensão desligados ("nenhum") para quem tinha o padrão anterior ([])
    if (Array.isArray(stored.cardsBlocos) && stored.cardsBlocos.length === 0) delete stored.cardsBlocos;
    // similaridade 0,40, tabelas desligadas, vitrines no padrão
    if (stored.semanticMinScore === 0.45 || stored.semanticMinScore === 0.38) delete stored.semanticMinScore;
    if (stored.comparisonTables === true) delete stored.comparisonTables;
    if (stored.showcaseMode === "canon") delete stored.showcaseMode;
    // Desambiguação, Relação, Tabelas e Foco no modelo de raciocínio, esforço médio
    delete stored.reasoningModel;
    delete stored.dossieEffort;
    // a base da relação (60 trechos, com a definição de cada conceito)
    delete stored.aiRelation;
    delete stored.aiRelationDef;
    // as bases canônica e de entrada (ADR 0001) e o corte
    delete stored.aiPool;
    delete stored.aiTotal;
    delete stored.aiCanon;
    delete stored.aiCanonCut;
    delete stored.searchType;  // a pesquisa híbrida
    delete stored.graphInReport;
    delete stored.allMax;
  },
];

/** As marcas de uma migração por vez que a versão do formato substitui: quem tem todas já está na versão 1. */
const LEGACY_MARKS = ["dr.migr.explain", "dr.migr.viewlines", "dr.migr.blocos16", "dr.migr.blocos_off",
  "dr.migr.defaults_20261205", "dr.migr.terra", "dr.migr.relacao", "dr.migr.bases", "dr.migr.hybrid", "dr.migr.cut2"];
const LEGACY_REVISION = ["dr.defaults.rev", "2026-11-13"] as const;

function storedFormat(): number {
  const v = Number(localStorage.getItem(FORMAT_KEY));
  if (Number.isInteger(v) && v > 0) return v;
  const legacy = LEGACY_MARKS.every((k) => localStorage.getItem(k) === "1")
    && localStorage.getItem(LEGACY_REVISION[0]) === LEGACY_REVISION[1];
  return legacy ? 1 : 0;
}

/** Leva os Ajustes salvos à versão atual do formato; devolve true se algo mudou. */
function migrateStored(stored: Stored): boolean {
  let changed = normalizeStored(stored);
  const from = storedFormat();
  for (const step of FORMAT_STEPS.slice(from)) step(stored);
  if (from < FORMAT_STEPS.length) changed = true;
  if (localStorage.getItem(FORMAT_KEY) !== String(FORMAT_STEPS.length)) {
    localStorage.setItem(FORMAT_KEY, String(FORMAT_STEPS.length));
    for (const k of [...LEGACY_MARKS, LEGACY_REVISION[0]]) localStorage.removeItem(k);
  }
  return changed;
}

/** Correções que valem em qualquer versão do formato (nomes antigos, ajustes que saíram); devolve true se alguma
 * foi aplicada. */
function normalizeStored(stored: Partial<Settings>): boolean {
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
    "rareModel", "rareEffort", "graphModel", "graphEffort",
    // 07/12: a conferência dos blocos segue os blocos (roda sempre que eles são produzidos), sem Ajuste próprio
    "blocosConferencia"]) {
    if (k in stored) {
      delete (stored as Record<string, unknown>)[k];
      changed = true;
    }
  }
  // 08/11 (1.4.187): a opção «o mesmo» (raciocínio = "") saiu do menu; quem a escolheu fica com o modelo das seções
  if (stored.reasoningModel === "") {
    stored.reasoningModel = stored.model ?? DEFAULT_SETTINGS.model;
    changed = true;
  }
  return changed;
}

export function loadSettings(): Settings {
  try {
    migrateSourcePrefs();  // os IDs do catálogo oficial, uma vez (Pesquisa, Busca Corpus e BOT)
    const raw = localStorage.getItem("dr.settings");
    const stored = raw ? JSON.parse(raw) : {};
    let migrated = migrateStored(stored);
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
    if ((out[m] ?? "").endsWith("-sol") && !o.models.includes(out[m] ?? "")) {
      out[m] = o.models.find((x) => x.endsWith("-sol")) ?? def(m);
    }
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

export function migrateBotLimits(saved: BotSettings): BotSettings {
  if (saved.funnelVersion === DEFAULT_BOT_SETTINGS.funnelVersion) return saved;
  const standardV2 = saved.lexLimit === 80 && saved.semLimit === 80
    && saved.candidateBudget === 120 && saved.resultLimit === 34;
  const standardV3 = saved.lexLimit === 120 && saved.semLimit === 120
    && saved.candidateBudget === 200 && saved.resultLimit === 80;
  const { lexLimit, semLimit, candidateBudget, resultLimit, funnelVersion } = DEFAULT_BOT_SETTINGS;
  const limits = (standardV2 || standardV3) ? { lexLimit, semLimit, candidateBudget, resultLimit } : {};
  return { ...DEFAULT_BOT_SETTINGS, ...saved, ...limits, funnelVersion };
}

/** Estado simples persistido no navegador (preferências de visualização). */
export function useStoredState<T>(key: string, initial: T, migrate?: (saved: T) => T): [T, (v: T | ((prev: T) => T)) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key);
      if (raw == null) return initial;
      const saved = JSON.parse(raw) as T;
      return migrate ? migrate(saved) : saved;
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
