/** Ajustes da pesquisa e preferências guardados no navegador: padrões, migrações únicas e estado persistido. */
import { useEffect, useState } from "react";
import { oneEncyclopedia } from "./config";
import { ALL_TABS, DEFAULT_TABS, OLD_TAB_IDS, type ChoiceTab } from "./tabs";
import type { Options, Settings } from "./types";

export const DEFAULT_SETTINGS: Settings = {
  lexicalPerSource: 10,
  semanticMinScore: 0.45,
  model: "gpt-6-luna",
  effort: "low",
  dossieEffort: "medium",
  viewMode: "lines",
  searchType: "hybrid",
  lexicalMatch: "auto",
  lexicalStem: false,
  ordering: "explain",
  displayOrder: "source",
  lexicalQuery: "",
  sources: ["ec", "lo", "dac"], // Enciclopédia, Léxico de Ortopensatas e Dicionário de Argumentos da Conscienciologia
  encMode: "all",
  tabs: [...DEFAULT_TABS],
  cardsBlocos: [],
  blocosConferencia: true,
  interdisciplinar: false,
  showcaseTotal: 12,
  showcaseMode: "canon",
  showcaseCut: 5,
  thesaurusRelated: 80,
  comparisonTables: true,
  termScope: "ask",
  familyMax: 12,
  glossaryMode: "canonical",
  porteiraMode: "variantes",
  porteiraMatchModel: "gpt-6-luna",
  porteiraMatchEffort: "low",
  matchFallbackModel: "gpt-6.1-sol",
  matchFallbackEffort: "low",
  orchestratorModel: "gpt-6.1-terra",
  orchestratorEffort: "low",
  interpretModel: "gpt-6-luna",
  interpretEffort: "low",
  spellModel: "gpt-6-luna",
  spellEffort: "none",
  bridgeModel: "gpt-6-luna",
  bridgeEffort: "low",
  rareModel: "gpt-6-luna",
  rareEffort: "low",
  graphModel: "gpt-6-luna",
  graphEffort: "low",
  aiPool: 1000,
  aiTotal: 6000,
  aiCanon: 400,
  aiCanonCut: 2,
  reasoningModel: "gpt-6.1-terra",
  interModel: "gpt-6.1-terra",
  interEffort: "medium",
  interWebSearch: true,
  compItems: 12,
  llmCache: true,
};

// Padrões revistos em 13/11/2026 (Relações Interdisciplinares em gpt-6.1-terra · alto + web_search).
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
    "compModel", "compEffort", "sistModel", "sistEffort", "orchestratorReview", "blocosNovos", "fichaSombra"]) {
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
  // 08/11 (1.4.187): a opção «o mesmo» (raciocínio = "") saiu do menu; quem a escolheu fica com o modelo das seções
  if (stored.reasoningModel === "") {
    stored.reasoningModel = stored.model ?? DEFAULT_SETTINGS.model;
    changed = true;
  }
  // 02/11: Desambiguação, Relação, Tabelas e Foco passam ao gpt-6.1-terra, esforço médio (indicação da OpenAI para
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
    delete stored.sources;
    delete (stored as Record<string, unknown>).graphInReport; // ajuste antigo (grafo no Word), substituído por graphPrefetch
    delete stored.aiCanon;
    delete stored.compModel;
    delete stored.compEffort;
    delete stored.interModel;
    delete stored.interEffort;
    delete stored.interWebSearch;
    delete stored.aiPool;
    delete stored.aiTotal;
    delete (stored as Record<string, unknown>).allMax;
    try {
      const typo = JSON.parse(localStorage.getItem("dr.typo") || "null");
      localStorage.setItem("dr.typo", JSON.stringify({ ...(typo ?? {}), fontScale: 0.85, lineHeight: 1.5 }));
    } catch {
      /* preferência de leitura inválida: fica o padrão */
    }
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
      const one = oneEncyclopedia(stored.sources, stored.encMode);
      migrated ||= one.length !== stored.sources.length;
      stored.sources = one;
    }
    const settings = { ...DEFAULT_SETTINGS, ...stored, lexicalQuery: "" };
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

/** Cada papel de IA do app (o mesmo mapa de config.AI_ROLES no backend, conferido por
 * backend/tests/test_settings_contract.py), na ordem do bloco «Modelos e esforços». */
export const AI_ROLES = [
  { id: "secoes", name: "Seções", model: "model", effort: "effort",
    info: "Os cards da Terminologia, da Compreensão e dos Campos Conscienciológicos, a Neologia, os Termos Associados e os lotes dos blocos (esforço médio no padrão)." },
  { id: "raciocinio", name: "Raciocínio", model: "reasoningModel", effort: "dossieEffort",
    info: "Foco, Relação e Tabelas comparativas (a Desambiguação segue as Seções desde a 1.4.215)." },
  { id: "interdisciplinar", name: "Relações Interdisciplinares", model: "interModel", effort: "interEffort",
    info: "Curadoria de 3 a 6 áreas externas e aprofundamento paralelo por área com busca na internet (padrão: gpt-6.1-terra · médio). Desligadas no padrão." },
  { id: "orquestrador", name: "Orquestrador", model: "orchestratorModel", effort: "orchestratorEffort",
    info: "O diretor que detalha o que cada aba estuda, a partir da leitura da consulta." },
  { id: "leitura", name: "Leitura da consulta", model: "interpretModel", effort: "interpretEffort",
    info: "Porteira: a IA lê o que uma frase ou pergunta pede (os conceitos, a relação, o recorte)." },
  { id: "corretor", name: "Corretor e sinônimos", model: "spellModel", effort: "spellEffort",
    info: "Porteira: a correção da grafia e os sinônimos do corpus oferecidos na escolha do termo." },
  { id: "conferencia", name: "Conferência no corpus", model: "porteiraMatchModel", effort: "porteiraMatchEffort",
    info: "Porteira: o termo não aparece nas obras; a IA com busca nos arquivos sugere as formas do corpus." },
  { id: "conferencia2", name: "Conferência · 2ª tentativa", model: "matchFallbackModel", effort: "matchFallbackEffort",
    info: "Se a primeira conferência não achou nenhuma forma nas obras, este modelo tenta de novo." },
  { id: "ponte", name: "Ponte da Terminologia", model: "bridgeModel", effort: "bridgeEffort",
    info: "Neologismo ou sigla: a expansão e a palavra comum que os cards linguísticos analisam." },
  { id: "raro", name: "Sinônimos do conceito", model: "rareModel", effort: "rareEffort",
    info: "Os sinônimos de mesmo sentido que o corpus usa, que ampliam a busca quando se estuda a ideia." },
  { id: "grafo", name: "Grafo", model: "graphModel", effort: "graphEffort",
    info: "Os temas e as descrições dos termos na aba Grafos (também na expansão de um nó)." },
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
 *  Mudam os modelos, os cards da Compreensão, as Relações Interdisciplinares, a conferência dos blocos e as abas; as
 *  fontes, a busca e a lista ficam como estão. */
export const PERFIS: { id: string; nome: string; info: string; aplicar: (s: Settings, o: Options | null | undefined) => Settings }[] = [
  {
    id: "economico", nome: "Econômico",
    info: "Tudo no gpt-6-luna · baixo, só os cards essenciais da Compreensão (Dossiê, Como funciona, A consciência, Prática), sem conferência dos blocos, sem Relações Interdisciplinares e só o Caderno entre as abas opcionais; base canônica de até 200 trechos.",
    aplicar: (s, o) => ({ ...allRoles(s, o, "gpt-6-luna", "low"), interdisciplinar: false, blocosConferencia: false,
      cardsBlocos: ["sintese", "funcionamento", "consciencia", "pratica"], tabs: ["caderno"], aiCanon: 200 }),
  },
  {
    id: "padrao", nome: "Padrão",
    info: "Os modelos indicados para cada papel, todos os cards da Compreensão com a conferência, sem Relações Interdisciplinares; Mapa e Caderno entre as abas opcionais.",
    aplicar: (s, o) => ({ ...resetRoles(s, o), interdisciplinar: false, blocosConferencia: true, cardsBlocos: [],
      tabs: [...DEFAULT_TABS], aiCanon: DEFAULT_SETTINGS.aiCanon }),
  },
  {
    id: "profundo", nome: "Profundo",
    info: "Os modelos indicados, todos os cards com a conferência, as Relações Interdisciplinares com busca na web e todas as abas (Neologia, Terminologia, vitrines, Grafos). O mais caro e demorado.",
    aplicar: (s, o) => ({ ...resetRoles(s, o), interdisciplinar: true, interWebSearch: true, blocosConferencia: true,
      cardsBlocos: [], tabs: [...ALL_TABS], aiCanon: DEFAULT_SETTINGS.aiCanon }),
  },
];
