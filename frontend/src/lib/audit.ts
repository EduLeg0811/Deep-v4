/** Verso dos cards (auditoria): de onde vieram os trechos, a seleção feita, o resumo do pedido à LLM, o modelo, o
 *  esforço, o tempo e os Ajustes que pesaram. Os resumos são fixos (do registro do backend, app/cards.py): só os
 *  números da pesquisa entram ao vivo. */
import { createContext } from "react";
import { REGISTRO } from "./registro.gerado";
import type { CardRun, Settings } from "./types";

export interface CardAudit {
  /** De onde vieram os trechos que o card leu. */
  base: string;
  /** A seleção feita nesta pesquisa (linhas curtas). */
  selection?: string[];
  /** Resumo do pedido à LLM; ausente: card sem LLM. */
  prompt?: string;
  /** Etapas do registro de chamadas (modelo, esforço, tempo, custo e o pedido inteiro). */
  steps?: string[];
  /** Conceito da consulta «A e B» a que as chamadas pertencem ("" na consulta inteira). */
  part?: string;
  /** Ajustes que pesaram no card. */
  settings?: (keyof Settings)[];
  /** Tempo do card, medido nele (ms); sem ele, o das chamadas. */
  ms?: number | null;
  /** Observação (ex.: «os quatro cards saem de uma chamada só»). */
  note?: string;
  /** A chave do card no registro (cards.py), para as conferências e a revisão (result.cardRuns). */
  card?: string;
}

export interface AuditEnv {
  /** O verso de um card pela chave dele (mod:<módulo>, relacao:<bloco>, foco…); null: o card não vira. */
  get: (key: string) => CardAudit | null;
  researchId: string;
  settings: Settings;
  /** result.cardRuns: as conferências e o veredito da revisão de cada card. */
  cardRuns?: Record<string, CardRun>;
  /** result.llm.byCard. */
  byCard?: Record<string, CardUsage>;
  running: boolean;
}
/** O que cada card mostra no verso; sem provedor (ex.: fora dos resultados), os cards não viram. */
export const AuditContext = createContext<AuditEnv | null>(null);

/** Uso de uma etapa (e conceito) no registro de chamadas: result.llm.byCard["conceito|etapa"]. */
export interface CardUsage {
  calls: number; cachedCalls: number; inputTokens: number; outputTokens: number; cost?: number;
  models: string[]; efforts: string[]; msMax: number; msSum: number;
}

/** Um pedido inteiro enviado à LLM (GET /api/research/{id}/prompts). */
export interface PromptRow { step: string; part?: string; model: string; effort: string; system: string; user: string }

export const EFFORT_PT: Record<string, string> = {
  none: "nenhum", minimal: "mínimo", low: "baixo", medium: "médio", high: "alto", xhigh: "muito alto", max: "máximo",
};

/** Rótulo de cada ajuste que pode aparecer no verso. */
export const SETTING_LABELS: Partial<Record<keyof Settings, string>> = {
  aiCanonCut: "Corte da nota para entrar na base (1–10)",
  aiCanon: "Teto de trechos da base canônica",
  aiPool: "Base de entrada: trechos por obra",
  aiTotal: "Base de entrada: teto somadas as obras",
  comparisonTables: "Tabelas comparativas",
  orchestratorReview: "Conferência antiga (até a 1.6.000)",
  compItems: "Itens por lista",
  model: "Modelo das seções",
  effort: "Esforço das seções",
  reasoningModel: "Modelo de raciocínio",
  dossieEffort: "Esforço de raciocínio",
  compModel: "Modelo da compreensão",
  compEffort: "Esforço da compreensão",
  interdisciplinar: "Cards de relações interdisciplinares",
  interModel: "Modelo das relações interdisciplinares",
  interEffort: "Esforço das relações interdisciplinares",
  interWebSearch: "Busca web nas relações interdisciplinares",
  lexicalPerSource: "Parágrafos por obra",
  semanticMinScore: "Similaridade mínima (semântica)",
  searchType: "Tipo de pesquisa",
  lexicalMatch: "Combinação das palavras",
  thesaurusRelated: "Termos relacionados do Thesaurus",
  familyMax: "Formas da família no funil",
  glossaryMode: "Glossário",
  llmCache: "Cache de respostas",
  showcaseTotal: "Itens das vitrines",
  showcaseMode: "Origem das vitrines",
  showcaseCut: "Corte das vitrines (0–10)",
};

// os ajustes de cada família de card (o modelo e o esforço certos de cada um: steps.card_model no backend)
const BASE: (keyof Settings)[] = ["aiCanonCut", "aiCanon", "llmCache"];
export const SETTINGS_OF = {
  word: ["model", "effort", "llmCache"],
  section: ["model", "effort", "compItems", ...BASE],
  reasoning: ["reasoningModel", "dossieEffort", ...BASE],
  relation: ["reasoningModel", "dossieEffort", "aiCanon", "aiCanonCut", "llmCache"],
  tables: ["comparisonTables", "reasoningModel", "dossieEffort", "llmCache"],
  lexical: ["searchType", "lexicalMatch", "lexicalPerSource"],
  semantic: ["searchType", "semanticMinScore", "aiCanonCut"],
  canon: ["aiPool", "aiTotal", ...BASE, "glossaryMode"],
} satisfies Record<string, (keyof Settings)[]>;

/** Resumo fixo do pedido de cada card, pela chave do registro (app/cards.py, o mesmo do backend). */
export const PROMPT_SUMMARY: Record<string, string> = Object.fromEntries(REGISTRO.filter((c) => c.resumo).map((c) => [c.key, c.resumo]));

export const fmtMs = (ms: number) => ms >= 1000 ? `${(ms / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s` : `${ms} ms`;
