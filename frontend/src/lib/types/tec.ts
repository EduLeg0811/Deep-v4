export type TecState = "conferida" | "incerta" | "indisponivel";

export interface TecStats {
  researches: number;
  techniques: number;
  concepts: number;
  occurrences: number;
  byFunction: Record<string, number>;
  functions: string[];
  updatedAt: number | null;
}

export interface TecTechniqueSummary {
  key: string;
  name: string;
  aliases: string[];
  concepts: string[];
  conceptCount: number;
  functions: string[];
  functionCount: number;
  occurrenceCount: number;
}

export interface TecOccurrenceItem {
  id: number;
  techKey?: string;
  technique?: string;
  jobId: string;
  term: string;
  funcao: string;
  excerto: string;
  estado: TecState;
  citationId: string;
  source: string;
  indexId: string;
  row: string;
}

export interface TecTechniqueDetail {
  key: string;
  name: string;
  aliases: { name: string; excerpt: string; jobId: string }[];
  concepts: {
    jobId: string;
    term: string;
    acepcao: string;
    role: string;
    vinculo: string;
    procedimento: string;
    origin: "bloco" | "inventario";
  }[];
  occurrencesByFunction: Record<string, TecOccurrenceItem[]>;
  missingFunctions: string[];
  coveredCount: number;
  totalFunctions: number;
}

export interface TecCoverageItem {
  jobId: string;
  term: string;
  statusTec: "sem_tecnicas" | "bloco" | "inventario_sem_tec" | "tec_parcial" | "tec_concluido";
  examined: number;
  pending: number;
  techniquesCount: number;
  occurrencesCount: number;
  indexedAt: number;
}
