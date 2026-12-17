import type { Citation } from "../types";

export type BotStyle = "analitico" | "enciclopedico" | "autopesquisa";

export interface BotSettings {
  funnelVersion?: number;
  style: BotStyle;
  model: string;
  effort: string;
  sources?: string[];
  lexLimit?: number;
  semLimit?: number;
  candidateBudget?: number;
  resultLimit?: number;
  minRelevance?: number;
  sourceWeights?: Record<string, number>;
  compareEnabled: boolean;
  compareModel: string;
  compareEffort: string;
  compareVectorStore: "default" | "none";
  compareVectorMaxResults?: number;
  logEnabled?: boolean;
}

export interface BotBenchmarkStatus {
  job: {
    running: boolean;
    done: number;
    total: number;
    currentQuestion: string;
    currentStyle: string;
    currentVectorStore: string;
    grid?: boolean;
    totalCostUsd: number;
    errors: number;
    lastError: string;
    startedAt: string | null;
    finishedAt: string | null;
  };
  log: {
    count: number;
    manualCount: number;
    batchCount: number;
    withJudge: number;
    gridCount?: number;
    grid?: BotGridSummary | null;
    path: string;
    lastAt: string | null;
  };
  suiteSize: number;
}

/** Resumo da grade 2×2: a média do placar de cada célula e o efeito médio de cada eixo. */
export interface BotGridSummary {
  questions: number;
  cells: Record<"vs_padrao" | "vs_grounded" | "mf_padrao" | "mf_grounded", { label: string; mean: number | null; wins: number }>;
  efeitoRecuperacao: number;
  efeitoRedacao: number;
}

interface BotRetrievalItem {
  id: string;
  indexId: string;
  source: string;
  title: string;
  via: string;
  relevance: number | null;
  cited: boolean;
  expanded: boolean;
  snippet: string;
  /** A outra base que completou o texto do trecho (na Seleta, a Verbetoteca). */
  complemento?: string;
}

export interface BotRetrievalReport {
  channels: {
    lexical: number;
    lexicalEc: number;
    semantic: number;
    semanticBoost: number;
  };
  pipeline: {
    rawTotal: number;
    fused: number;
    anchorExpanded: number;
    continuityChains: number;
    evaluated: number;
    approved: number;
    reused?: number;
    rejected: number;
    cited: number;
  };
  limits?: {
    lexLimit?: number;
    semLimit?: number;
    candidateBudget?: number;
    resultLimit?: number;
    minRelevance?: number;
  };
  bySource: {
    indexId: string;
    label: string;
    retrieved: number;
    cited: number;
  }[];
  items: BotRetrievalItem[];
}

interface BotVerificationNotice {
  text: string;
  status: "parcial" | "incerto" | "sem_evidencia" | "unavailable";
  label: string;
  citations: string[];
}

export interface BotMessage {
  evidenceState?: "respondida" | "parcial" | "insuficiente" | "indisponivel";
  publishedClaims?: { id: string; text: string; citations: string[]; status?: string }[];
  verificationNotices?: BotVerificationNotice[];
  retrievalReport?: BotRetrievalReport;
  role: "user" | "assistant";
  content: string;
  at: string;
  style?: BotStyle;
  route?: "followup" | "simples" | "analitica";
  concepts?: string[];
  model?: string;
  effort?: string;
  citations?: string[];
  removedCitations?: number;
  retrievedCount?: number;
  retrievedIds?: string[];
  lowCoverage?: boolean;
  sourcesUsed?: string[];
  candidatesBeforeFilter?: number;
  continuityExpanded?: number;
  ms?: number;
  costUsd?: number;
}

export interface BotSession {
  id: string;
  title: string;
  sources?: string[];
  terms: string[];
  style: BotStyle;
  model: string;
  effort: string;
  messages: BotMessage[];
  totalCost: number;
  createdAt: string;
  updatedAt: string;
}

export interface BotSessionSummary {
  id: string;
  title: string;
  sources?: string[];
  terms: string[];
  style: BotStyle;
  model: string;
  effort: string;
  messageCount: number;
  totalCost: number;
  createdAt: string;
  updatedAt: string;
}

export interface BotTurnResponse {
  session: BotSession;
  message: BotMessage;
  citations: Citation[];
}

export interface BotCompareResult {
  content: string;
  model: string;
  effort: string;
  vectorStore: string;
  fileSearches: number;
  ms: number;
  costUsd: number;
}

export interface BotJudgeResult {
  content: string;
  model: string;
  effort: string;
  ms: number;
  costUsd: number;
}
