export interface GraphNode {
  id: string;
  label: string;
  level: number;
  kind?: string;
  cluster?: number;
  corpusTotal?: number | null;
  cooccurrences?: number | null;
  degree?: number;
  snippet?: string;
  /** De onde veio o trecho: obra, título e página. */
  ref?: { sourceId?: string; source?: string; title?: string; page?: string } | null;
  description?: string;
  parent?: string;
  expandedFrom?: string;
  aliases?: string[];
  /** Termo de ponte: aparece junto dos conceitos nos parágrafos conjuntos (consulta com vários conceitos). */
  bridge?: boolean;
  origins?: string[];
  /** Título do verbete da Enciclopédia que tem este nome (nó de verbete, ou conceito que também é verbete). */
  verbete?: string;
}

export interface GraphLink {
  source: string;
  target: string;
  weight: number;
  type: "árvore" | "cruzada" | "semântico" | "relação";
  /** Tipo de relação, lido como «destino é <relação> origem» (espécie, parte, causa…). */
  relation?: string;
  /** Trecho do corpus em que os dois termos aparecem juntos e que justifica o tipo. */
  evidence?: { text: string; ref?: GraphNode["ref"] };
}

export interface GraphData {
  term: string;
  nodes: GraphNode[];
  links: GraphLink[];
  clusters: { id: number; name: string; description: string; relation?: boolean }[];
  meta: {
    paragraphs: number;
    seconds: number;
    scope: string;
    expansions?: string[];
    warnings?: string[];
    sourceIds?: string[];
    wide?: boolean;
    few?: boolean;
    roots?: string[];
    relationNodes?: number;
    relationParagraphs?: number;
    relationWide?: boolean;
  };
}

export interface GraphState {
  status: "none" | "running" | "done" | "error";
  message?: string;
  error?: string | null;
  graph?: GraphData;
  docxStale?: boolean;
}

export interface EndpointTelemetry {
  calls: number;
  cacheHits: number;
  cacheMisses?: number;
  hedges: number;
  inFlight: number;
  maxConcurrent: number;
  p50Ms: number;
  p95Ms: number;
}

export interface RuntimeMetrics {
  pipeline: {
    activeJobs: number;
    runningJobs: number;
    queuedJobs: number;
    maxConcurrentJobs: number;
    savedHistoryCached: number;
  };
  mainserver: {
    decisions: EndpointTelemetry;
    llm: EndpointTelemetry;
  };
}
