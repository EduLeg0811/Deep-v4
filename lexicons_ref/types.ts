export type SectionKind =
  | "definicao"
  | "definicao_ai"
  | "etimologia_ai"
  | "etimologia"
  | "sinonimia_ai"
  | "sinonimia"
  | "desambiguacao_ai"
  | "analogico_ai"
  | "analogico"
  | "especialidades"
  | "traducao"
  | "cognatos"
  | "definologia_cons"
  | "referencia_cons";

export type ViewMode =
  | "cosmovisao"
  | "definicao"
  | "etimologia"
  | "sinonimia"
  | "desambiguacao"
  | "analogico"
  | "especialidades"
  | "traducao"
  | "cognatos"
  | "completo"
  | "cons";

export type LlmModel = "gpt-6-luna" | "gpt-6-sol" | "gpt-6-astra";
export type ReasoningEffort = "none" | "low" | "medium" | "high" | "xhigh" | "max";

export function formatAiSubtitle(_model?: string, isRag: boolean = false): string {
  return isRag ? "IA • CONS" : "IA";
}

export function cleanAiSubtitle(subtitle?: string): string {
  if (!subtitle) return "";
  const trimmed = subtitle.trim();
  if (/^(IA|AI)\b/i.test(trimmed)) {
    if (/\b(RAG|CONS)\b/i.test(trimmed)) {
      return "IA • CONS";
    }
    return "IA";
  }
  return trimmed;
}

export interface SearchSettings {
  maxResults: number;
  contextRadius: number;
  showTable: boolean;
  llmModel?: LlmModel;
  reasoningEffort?: ReasoningEffort;
  vectorStore?: string;
}

export interface AiResult {
  content: string;
  citations?: WebCitation[];
  meta?: Record<string, unknown>;
  error?: string | null;
  source_name?: string;
  is_rag?: boolean;
  model?: LlmModel;
}

export interface WebCitation {
  title: string;
  url: string;
}

export interface DefinitionSourceGroup {
  source: string;
  definitions: string[];
  ok: boolean;
  elapsed_ms: number | null;
  error: string | null;
}

export interface DefinitionResult {
  term: string;
  lang?: string;
  definitions: string[];
  source_groups: DefinitionSourceGroup[];
  synonyms: string[];
  etymology: string | null;
  ai_result?: AiResult;
}

export interface EtymologyResult {
  term: string;
  title: string;
  found: boolean;
  etymology: string | null;
  paragraphs: string[];
  source_name: string;
  source_url: string | null;
  cache_hit: boolean | null;
  elapsed_ms: number | null;
}

export interface SynonymResult {
  id: string;
  ordem: number;
  letra: string;
  entradas: string[];
  texto_explicacao: string;
  texto_integral: string;
  pagina_inicio: number | null;
  pagina_fim: number | null;
  paginas_indice_remissivo: number[];
}

export interface AnalogicoMatch {
  tipo_secao: string;
  secao: string;
  marcador: string | null;
  itens_encontrados: string[];
  contexto: string;
}

export interface AnalogicoResult {
  categoria_id: string;
  titulo: string;
  ordem: number;
  pagina_inicio: number | null;
  pagina_fim: number | null;
  classe: string | null;
  divisao: string | null;
  subgrupo: string | null;
  secao_hierarquia: string | null;
  referencias: string[];
  score: number;
  matches: AnalogicoMatch[];
  texto_bruto_preview: string;
}

export interface SearchSection<T = unknown> {
  kind: SectionKind;
  title: string;
  count: number;
  items: T[];
  error?: string | null;
  source_name?: string;
  table_rows?: Record<string, unknown>[];
}

export interface ConsInsight {
  hasConsMeaning: boolean;
  term: string;
  matchedTerm: string;
  context: string;
  source: string;
  sourceName: string;
  relatedTerms?: string[];
  elapsedMs?: number;
}

export interface CompleteSearch {
  query: string;
  settings: SearchSettings;
  sections: Partial<Record<SectionKind, SearchSection>>;
  done: boolean;
  consInsight?: ConsInsight;
}

export interface ConsSectionResult {
  term: string;
  content: string;
  items?: string[];
  source_name?: string;
  source_details?: string;
  source_metadata?: Record<string, unknown>;
  raw?: unknown;
  is_exact?: boolean;
  closest_term?: string;
  canonical_term?: string;
  is_ai?: boolean;
  model?: LlmModel;
  is_rag?: boolean;
}

export interface ExtractedQuery {
  raw: string;
  term: string;
  isQuestion: boolean;
  suggestConsBot: boolean;
  extracted: boolean;
  hasCorrection?: boolean;
  correctionReason?: string;
}
