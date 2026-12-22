import type { ChoiceTab } from "./tabs";
export type * from "./types/tec";
// O resultado da pesquisa: gerado do contrato do backend (app/contrato.py); ver lib/resultado.gerado.ts.
export type * from "./resultado.gerado";
import type {
  GlossaryMode,
  MultiMode,
  ResearchResult,
} from "./resultado.gerado";
export type StepStatus = "pending" | "running" | "done" | "error" | "skipped";
export type JobStatus = "running" | "done" | "error" | "cancelled";
export type GraphWatchState = "building" | number | "error" | null;

export interface Step {
  id: string;
  label: string;
  status: StepStatus;
  detail: string;
  ms: number | null;
  /** Andamento real da etapa em curso (0–1), onde dá para medir. */
  progress?: number;
  /** Início da etapa em curso (epoch ms): sem medida real, o Painel estima o andamento pelo tempo. */
  startedAt?: number;
  /** Trecho sem medida por dentro: o pill enche pelo tempo, de `from` rumo a `to`, com a duração típica que o
   *  backend aprendeu (`at`: início do trecho, epoch ms). */
  estimate?: { from: number; to: number; at: number; typicalMs: number };
}

export type PorteiraMode = "off" | "grafia" | "variantes";
export type CorpusExpandView = "unified" | "separated";

/** Várias palavras: o que o corpus faz com elas (porteira). Locução = a frase é a unidade; conceitos = só andam juntos. */
export type Cohesion = {
  kind: "locution" | "concepts" | "ambiguous";
  /** Parágrafos com a frase exata e com as partes juntas no mesmo parágrafo; coesão = frase ÷ juntos. */
  phrase: number; together: number; cohesion: number;
  parts: { term: string; docs: number }[];
  /** Pouquíssimos parágrafos com as partes juntas: a relação não tem base. */
  sparse: boolean;
  concepts: boolean;
  /** As formas da locução contadas com a frase («recuperação dos cons»). */
  forms?: string[];
  /** A frase e as partes juntas no corpus todo, que decidem a leitura. */
  corpus?: { phrase: number; together: number };
  /** O termo do glossário que contém a frase inteira (presunção de unidade). */
  attested?: string;
  borderline?: boolean;
};

/** Parágrafos com o termo literal: nas obras selecionadas (`docs`) e no corpus todo. */
export type Presence = { docs: number; corpus: number };
/** Forma literal do corpus equivalente a um termo ausente das obras (variação sem IA ou sugestão da IA, conferida). */
export type CorpusMatchOption = { term: string; reason: string; docs: number; corpus: number; source: "lexical" | "ai"; model?: string; recommended: boolean };

/** Porteira: o que a busca usaria para um termo (consulta léxica e formas do Thesaurus). */
export interface SearchPreview {
  term: string;
  query: string;
  /** Formas que o tesauro soma à busca léxica (ajuste «Expandir pelo Thesaurus»). */
  forms: string[];
  /** Formas que o funil lê além do termo (ajuste «Thesaurus no funil»). */
  funnel: string[];
}

/** O entorno de um trecho citado (painel de citações). */
export interface CorpusContext {
  available: boolean;
  reason?: string;
  paragraphs?: { paragraph: number; title: string; text: string; cited: boolean; recordId?: string }[];
  span?: [number, number];
}

export interface CorpusIntegrity {
  edition?: string | null;
  registered?: number | null;
  inspected: number;
  readable: number;
  pageUnknown: number;
  vector: string;
  vectorFingerprint?: string | null;
  nextAfterId?: number | null;
  issues: { type: string; row: string }[];
}

export interface ClusterConfig {
  enabled: boolean;
  sources: string[];
  useAi: boolean;
  aiMode: "all" | "hybrid" | "heuristic";
  prevMin: number;
  nextMin: number;
  maxPrevSteps: number;
  maxNextSteps: number;
  maxMergedChars: number;
  listMaxItems: number;
  consolidateOverlaps: boolean;
  heuristicFallback: boolean;
}

export interface ClusterSourceSummary {
  records: number;
  links: number;
  listItems: number;
  pairsEvaluated: number;
  builtAt?: string;
}

export interface ClusterBuildJob {
  running: boolean;
  currentSource: string;
  doneSources: number;
  totalSources: number;
  donePairs: number;
  totalPairs: number;
  error: string;
  startedAt: string | null;
  finishedAt: string | null;
}

export interface ClusterStatus {
  config: ClusterConfig;
  updatedAt: string | null;
  meta: { sources?: Record<string, ClusterSourceSummary>; corpus?: string };
  /** O mapa é da revisão do corpus servida agora; senão fica fora da pesquisa até ser reconstruído. */
  currentCorpus?: boolean;
  sequentialSources: string[];
  atomicSources: string[];
  job: ClusterBuildJob;
}

export type QueryPlanSuggestion = {
  titulo: string;
  conceitos: string[];
  modo: "single" | "relation";
  motivo: string;
  docs?: number;
};

/** Leitura da consulta pela IA na porteira (backend/app/interpret.py): o que estudar e o que a busca procura. */
export type QueryPlan = {
  tipo: "conceito" | "relacao" | "contraponto" | "area" | "contexto" | "pergunta";
  conceitos: string[];
  moldura: string;
  sentido: string;
  recorte: string;
  intencao: string;
  perguntas: string[];
  escopos?: Record<string, { alvos: string[]; omitidos: string[] }>;
  alvosOmitidos?: string[];
  perguntasOmitidas?: string[];
  /** Área, contexto e pergunta: formas do foco que a busca do card «Foco da pesquisa» soma ao conceito. */
  termos_foco?: string[];
  /** O termo da pesquisa: o conceito, ou os conceitos ligados por «e» quando a busca é a relação entre eles. */
  term: string;
  mode: "single" | "relation";
  /** Na relação: parágrafos com todos os conceitos nas obras selecionadas (só na porteira). */
  together?: number | null;
  /** Na relação com quase nada junto nas obras marcadas: os parágrafos com os conceitos juntos em todas as obras. */
  togetherAll?: number | null;
  /** Contagens reais no corpus para cada conceito do plano e das sugestões (só na porteira). */
  conceptDocs?: Record<string, number>;
  /** Caminhos curados pela leitura profunda para perguntas, frases longas e descrições. */
  sugestoes?: QueryPlanSuggestion[];
  /** True quando a consulta era uma descrição em linguagem comum traduzida para termos técnicos do corpus. */
  translated?: boolean;
};

/** Fase 5: os cards como receitas de blocos e os arranjos (`GET /api/arranjos`). */
export interface CardReceita { id: string; titulo: string; blocos: string[]; sintese: boolean; extras: string[] }
export interface Arranjos {
  versao: string; cards: CardReceita[];
  arranjos: { id: string; titulo: string; cards: string[]; tipo: string }[];
  blocos: Record<string, { nome: string; responde: string }>;
}

export type { ResearchComparison, TechniqueInventory } from "./types/inventory";

/** Quantidade ajustável de uma seção do caderno: o padrão (o que a tela mostra), o que a pesquisa guardou e o máximo («todos»). */
export interface CadernoCount { default: number; available: number; total: number }
/** Quantidade escolhida para o .docx: um número ou «all» (todos). */
export type CadernoQty = number | "all";
/** Uma seção que o caderno (.docx) pode ter; `tab` é a aba do app a que pertence (dá a cor e a separação). */
/** `optional`: fora do caderno padrão (as seções dos blocos, fase 5). */
export interface CadernoItem { id: string; label: string; tab: string; tabLabel: string; hint: string; count?: CadernoCount; optional?: boolean }
/** `megacons`: o .docx sai no template MEGACONS (botão da aba Caderno). */
export interface CadernoState {
  catalog: CadernoItem[];
  sections: string[];
  defaultSections?: string[];
  saved: boolean;
  counts: Record<string, CadernoQty>;
  megacons?: boolean;
}
export interface TemplateInfo { kind?: "caderno" | "megacons"; custom: boolean; name: string; size: number; updatedAt: string }

/** Preço da OpenAI em US$ por 1 milhão de tokens, por modelo, e a cotação de referência do dólar. */
export interface Prices { models: Record<string, { input: number; output: number; cached?: number; cacheWrite?: number }>; checked: string; usdBrl: number }

/** Família léxica (aba Família Léxica): os parentes de forma do termo no tesauro, nas obras selecionadas. */
export interface FamilyMember {
  form: string;
  term: string;
  docs: number;
  corpus: number;
  /** Termo-cabeça próprio no tesauro (verbete), não só forma de outro. */
  entry: boolean;
  prefixes: string[];
  suffix: string | null;
  kind: "base" | "prefixo" | "sufixo" | "composto";
  head: boolean;
  /** De que membro deriva (árvore de derivação). */
  parent: string | null;
}
export interface FamilyBranch { key: string; label: string; meaning: string; forms: string[]; docs: number }
export interface FamilyResult {
  found: boolean;
  term: string;
  head?: string;
  headTerm?: string;
  word?: string;
  baseTerm?: string;
  root?: string;
  rootDisplay?: string;
  scope?: string[];
  members?: FamilyMember[];
  /** Locuções; `sister`: expressão irmã do corpus (locução fora do Thesaurus). */
  phrases?: { form: string; term: string; docs: number; sister?: boolean }[];
  /** Locução fora do Thesaurus: a família é a da palavra-chave dela. */
  via?: { term: string; key: string };
  prefixes?: FamilyBranch[];
  suffixes?: FamilyBranch[];
  lineage?: string[];
  heat?: { forms: string[]; sources: string[]; counts: Record<string, Record<string, number>> } | null;
}

export interface ParagraphsResult {
  total: number;
  scanned: number;
  capped?: boolean;
  results: { sourceId: string; source: string; title: string; page: string | null; text: string; recordId?: string }[];
}

export interface Research {
  id: string;
  term: string;
  query: string;
  status: JobStatus;
  /** Aguardando vaga: outras pesquisas ocupam o limite de execuções simultâneas. */
  queued?: boolean;
  /** Pesquisa interrompida por reinício do servidor com checkpoint salvo até a última etapa concluída. */
  interrupted?: boolean;
  error: string | null;
  createdAt: string;
  finishedAt: string | null;
  settings: Settings;
  version: number;
  steps: Step[];
  result?: ResearchResult;
  archive?: { schema?: number | null; docx: boolean; sections: { title: string; text: string }[] };
}

export interface HistoryItem {
  id: string;
  term: string;
  status: JobStatus;
  researchMode?: ResearchMode;
  interrupted?: boolean;
  archived?: boolean;
  createdAt: string;
  totalFound?: number | null;
  docx?: string | null;
}

/** Abas extras (Verbetes e Pensatas): escolhidos na Base canônica ou por busca vetorial semântica própria. */
export type ShowcaseMode = "canon" | "independent";
export type ResearchMode = "deep" | "corpus";

export interface Settings {
  researchMode?: ResearchMode;
  earlyCore?: boolean;
  lexicalPerSource: number;
  semanticMinScore: number;
  semanticGlossaryContext?: boolean;
  model: string;
  effort: string;
  dossieEffort: string;
  viewMode: "lines" | "cards" | "text";
  searchType: "lexical" | "semantic" | "hybrid";
  lexicalMatch: "auto" | "all" | "any" | "phrase";
  lexicalStem: boolean;
  ordering: "explain" | "bm25" | "source_order";
  displayOrder: "source" | "relevance";
  lexicalQuery?: string;
  sources: string[];
  /** Antigo «Aba em foco» (1.4.218): só nos ajustes guardados de antes, que lib/settings.ts converte em `tabs`. */
  focusTab?: "" | "dossie" | "compreensao" | "interrelacoes" | "terminologia" | "neo" | "sist" | "verbetes" | "pensatas";
  /** Ajuste «Abas» (1.5.039): as abas produzidas além das essenciais (lib/tabs.ts). */
  tabs?: ChoiceTab[];
  /** Os cards da Compreensão escolhidos (lib/tabs.ts BLOCO_CARDS); vazio = todos. */
  cardsBlocos?: string[];
  showcaseTotal: number;
  /** Origem das vitrines (Verbetes e Pensatas): Base canônica ou busca vetorial semântica dedicada. */
  showcaseMode?: ShowcaseMode;
  /** Nota mínima da IA (0–10) na Base canônica para entrar nas vitrines (padrão 5 = 0.50). */
  showcaseCut?: number;
  thesaurusRelated: number;
  comparisonTables: boolean;
  /** A revisão do Orquestrador no fim dos cards (1.4.205). */
  orchestratorReview?: boolean;
  /** A acepção do termo confirmada na porteira (1.4.211) e as outras, que os cards deixam de fora. */
  acepcao?: string;
  acepcaoOutras?: string[];
  /** Explicação ou nuance opcional informada pelo pesquisador na porteira. */
  userSense?: string;
  /** O que a pesquisa estuda: a ideia (campo semântico), só o termo, ou a porteira pergunta (1.4.123). */
  termScope?: "ask" | "campo" | "literal";
  /** Campo semântico conferido na porteira: os sinônimos marcados e as formas desmarcadas. */
  fieldForms?: string[];
  fieldOff?: string[];
  /** A Família que a porteira mostrou (1.4.149): com a ideia, a camada Família do funil. */
  familyForms?: string[];
  /** 1.5.037 (ADR 0003, etapa 4): o campo de cada conceito confirmado na porteira (relação, «cada conceito»). */
  concepts?: ConceptAnswer[];
  /** Quantas formas da Família Léxica o funil lê como apoio (padrão: 12). */
  familyMax?: number;
  /** Glossário do MainServer: desligado, só entradas canônicas (conferidas no corpus) ou completo (como antes). */
  glossaryMode: GlossaryMode;
  /** Base canônica: parágrafos avaliados por obra (todos, se a obra tem até tantos), trechos na base; e trechos da relação. */
  aiPool: number;
  /** Teto da base de entrada somadas as obras (cada obra fica com até `aiPool`). */
  aiTotal: number;
  aiCanon: number;
  /** Corte da nota contínua (0–10) para o trecho entrar na base (substituiu `aiCanonMin`, 1–5). */
  aiCanonCut: number;
  /** Modelo dos cards de raciocínio (desambiguação, foco, relação, tabelas). */
  reasoningModel: string;
  /** Modelo e esforço do Dossiê antigo (só nas pesquisas anteriores à 1.6.000). */
  compModel?: string;
  compEffort?: string;
  /** As Relações Interdisciplinares (busca na web; desligadas no padrão desde a 1.6.000). */
  interdisciplinar?: boolean;
  interModel?: string;
  interEffort?: string;
  interWebSearch?: boolean;
  /** Teto de itens por lista do dossiê e por bloco das analogias (aba Compreensão). */
  compItems?: number;
  /** Reaproveita respostas já obtidas do LLM (mesma pergunta, modelo e esforço). */
  llmCache: boolean;
  /** Só no envio (escolha na porteira): consulta com vários conceitos. */
  multiMode?: MultiMode;
  /** Porteira: desligada; só a grafia; ou grafia, sinônimos, glossário e variantes. */
  porteiraMode?: PorteiraMode;
  /** Busca Corpus: como exibir achados das variantes da raiz + sinônimos (unificados na Léxica ou separados em Léxica expandida). */
  corpusExpandView?: CorpusExpandView;
  /** Card Fontes, seção «Autores»: qual Enciclopédia o menu mostra (Waldo Vieira, demais autores ou a completa). */
  /** Só no envio: a leitura da consulta confirmada na porteira. */
  queryPlan?: QueryPlan;
  /** Só nos relatórios antigos (a porteira em Auto saiu na 1.5.038). */
  searchTerms?: string[];
  /** Só no envio: o que entrou na porteira e por que mudou (card «Termos da pesquisa»). */
  porteiraTyped?: string;
  /** Na porteira, a frase de várias palavras escolhida como um termo só: a pesquisa a lê como locução. */
  asPhrase?: boolean;
  porteiraReason?: string;
}

export interface SourceOption {
  indexId: string;
  code: string;
  label: string;
  records: number;
}

export interface Options {
  defaults: Partial<Settings>;
  models: string[];
  efforts: string[];
  /** Esforços que cada modelo aceita (nem todo modelo aceita "none"). */
  modelEfforts?: Record<string, string[]>;
  sources: SourceOption[];
  prices?: Prices;
  features?: { bot?: boolean; tec?: boolean };
}

export type {
  BotBenchmarkStatus,
  BotGridSummary,
  BotCompareResult,
  BotJudgeResult,
  BotMessage,
  BotSession,
  BotSessionSummary,
  BotSettings,
  BotStyle,
  BotTurnResponse,
} from "./types/bot";
export type {
  EndpointTelemetry,
  GraphData,
  GraphLink,
  GraphNode,
  GraphState,
  RuntimeMetrics,
} from "./types/graph";

/** Um conceito como a porteira o confirmou (ADR 0003): a acepção, os termos de apoio, a Família marcada e os de fora. */
export interface ConceptAnswer { termo: string; acepcao?: string; apoio: string[]; familia?: string[]; fora: string[] }

