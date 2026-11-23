export interface TechniqueInventory {
  term: string;
  acepcao: string;
  acepcaoInformada?: boolean;
  sources: string[];
  state: "parcial" | "concluido";
  tecVersion: string | null;
  corpusRevision?: string | null;
  corpusRevisionLabel?: string;
  limit: string;
  examined: number;
  pending: number;
  batchCount: number;
  paused?: "limite_de_tempo" | "limite_estimado_de_gasto";
  batches: { number: number }[];
  attempts: { state: "concluido" | "indisponivel" }[];
  itens: {
    id: string;
    nome: string;
    vinculo: string;
    procedimento: string;
    evidencias: {
      citation: string; excerto: string; source: string; indexId: string; row: number;
      tec: { funcao: string; excerto: string; incerto: boolean; estado?: "conferida" | "incerta" | "indisponivel" }[];
      nomesEquivalentes?: { nome: string; excerto: string }[];
    }[];
  }[];
}

export interface ResearchComparison {
  beforeId: string;
  afterId: string;
  beforeSense: string | null;
  afterSense: string | null;
  beforeRevision?: string;
  afterRevision?: string;
  sourcesAdded: string[];
  sourcesRemoved: string[];
  events: {
    changes: string[];
    before: ResearchComparisonItem[];
    after: ResearchComparisonItem[];
  }[];
}

export interface ResearchComparisonItem {
  title: string;
  text: string;
  state: string;
  evidence: [string, string, string, string][];
}
