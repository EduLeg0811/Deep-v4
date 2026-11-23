import type { ChoiceTab } from "./tabs";
import type { CardUsage } from "./audit";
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

export interface Meta {
  key: string;
  label: string;
  value: string;
}

export interface LexicalItem {
  id: string;
  rank: number;
  row: number;
  title: string;
  text: string;
  trimmed: boolean;
  score: number;
  link?: string | null;
  /** Consulta com vários conceitos: a que conceito o trecho pertence. */
  part?: string;
  meta: Meta[];
  /** Léxica expandida: a forma que trouxe o parágrafo e de onde veio (thesaurus, sinonimo, semantic). */
  form?: string;
  via?: string;
  contextRows?: number[];
  leadRow?: number;
}

export interface LexicalSource {
  indexId: string;
  code: string;
  label: string;
  total: number;
  shown: number;
  items: LexicalItem[];
  /** Reserva do "Mostrar mais". */
  more?: LexicalItem[];
  /** Consulta com vários conceitos: total de parágrafos de cada conceito nesta obra. */
  partTotals?: Record<string, number>;
}

export interface SemanticItem {
  indexId: string;
  source: string;
  title: string;
  text: string;
  score: number;
  semanticScore: number;
  meta: Meta[];
  contextRows?: number[];
  leadRow?: number;
}

export type PorteiraMode = "grafia" | "variantes";

/** Várias palavras: o que o corpus faz com elas (porteira). Locução = a frase é a unidade; conceitos = só andam juntos. */
export type Cohesion = {
  kind: "locution" | "concepts" | "ambiguous";
  /** Parágrafos com a frase exata e com as partes juntas no mesmo parágrafo; coesão = frase ÷ juntos. */
  phrase: number; together: number; cohesion: number;
  parts: { term: string; docs: number }[];
  /** Pouquíssimos parágrafos com as partes juntas: a relação não tem base. */
  sparse: boolean;
  concepts: boolean;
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

export interface CardReview {
  status: "aprovado" | "refeito" | "apontado" | "falhou";
  motivo?: string;
  instrucao?: string;
  error?: string;
}

/** O registro de um card na pesquisa (result.cardRuns, «conceito::card»). */
export interface CardRun {
  categoria?: string;
  status?: string;
  ms?: number;
  error?: string;
  alerts?: string[];
  review?: CardReview;
}

export type InterMacroDomain =
  | "conscienciologia"
  | "direito_etica"
  | "filosofia"
  | "psicologia_mente"
  | "neuro_saude"
  | "ciencias_sociais"
  | "educacao"
  | "espiritualidade"
  | "ciencias_exatas_sistemas"
  | "artes_linguagem"
  | "interdisciplinar";

export interface InterAreaBlock {
  area: string;
  eixo?: string;
  macrodominio?: InterMacroDomain | string;
  equivalente?: string;
  sintese?: string;
  conceitos_analogos: string;
  aproximacoes: string;
  distincoes: string;
  autores: { nome: string; contribuicao: string; fonte?: string }[];
  obras: { titulo: string; ano: string; fonte?: string }[];
  citacoes: { texto: string; autor: string; obra_ano: string; fonte?: string; localizador?: string }[];
  pontes?: string;
}

export interface ModuleResult {
  label: string;
  content: string;
  error: string | null;
  ms: number;
  scope?: string;
  paragraphs?: number;
  wide?: boolean; // Termos Associados ampliados para o corpus inteiro a pedido
  few?: boolean; // poucos candidatos nas obras selecionadas: vale oferecer ampliar
  /** Termos Associados: candidatos seguintes, sem descrição (o "Mostrar mais"). */
  contentMore?: string;
  /** Termos Associados (desde a 1.4.143): termo → as chaves dos trechos dos encontrados que o trazem ([T#] ou «r<i>»). */
  hits?: Record<string, string[]>;
  /** Trechos [T#] citados no texto (já conferidos pelo backend). */
  citations?: string[];
  /** Terminologia (1.4.161): neologismo ou sigla — o que o card leu no lugar do termo (o equivalente na língua comum
   *  ou a forma por extenso da sigla). */
  bridge?: { read: string; nature: string; kind?: "bridge" | "expansion" };
  /** Trechos da base canônica apontados ao card como os mais pertinentes ao seu aspecto; com `thematic`, a base
   *  temática que ele leu (além dos fixos). */
  focus?: string[];
  /** O card leu só a sua base temática (triagem), não a base canônica inteira. */
  thematic?: boolean;
  /** A base temática foi completada com trechos logo abaixo do corte do card. */
  thematicWeak?: boolean;
  /** Refeito pela revisão do Orquestrador com a base temática ampliada (o corte da canônica). */
  widened?: boolean;
  /** Citações a números inexistentes, retiradas do texto. */
  citationsRemoved?: number;
  /** Seção não redigida por falta de evidência no corpus (no lugar do texto). */
  note?: string;
  /** O veredito da revisão do Orquestrador (1.4.205). */
  review?: CardReview;
  /** As conferências do card (vazio, sem citação, base insuficiente, repete:<card>…). */
  alerts?: string[];
  /** Com o aviso: até 3 itens de interpretação editorial (acervo CONSTECA, sem citações), no formato do card. */
  editorial?: string;
  /** Relações Interdisciplinares: blocos completos por área (com citações, autores e obras). */
  interAreas?: InterAreaBlock[];
  /** Relações Interdisciplinares: se a pesquisa utilizou busca web via Responses API. */
  webSearch?: boolean;
}

/** Trecho do corpus citado como [T#] nos textos gerados. */
export interface Citation {
  id: string;
  source: string;
  indexId?: string;
  corpusRevision?: string | null;
  excerptHash?: string;
  researchId?: string;
  /** Número do parágrafo na obra; nos livros, «402:0-398» (o parágrafo e o pedaço citado). */
  row?: number | string | null;
  title: string;
  page?: string;
  number?: string;
  text: string;
  trimmed?: boolean;
  contextRows?: number[];
  leadRow?: number;
}

/** O entorno de um trecho citado (painel de citações). */
export interface CorpusContext {
  available: boolean;
  reason?: string;
  paragraphs?: { paragraph: number; title: string; text: string; cited: boolean }[];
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
  meta: { sources?: Record<string, ClusterSourceSummary> };
  sequentialSources: string[];
  atomicSources: string[];
  job: ClusterBuildJob;
}

export interface Definologia {
  fonte: string;
  verbete: string;
  especialidade: string;
  tema: string;
  autor: string;
  numero: string;
  data: string;
  link: string;
  text: string;
}

export interface SuggestedEntry {
  id: string;
  title: string;
  definition: string;
  area: string;
  theme: string;
  author: string;
  date: string;
  number: string;
  link: string;
  exemplologia: string;
  emphatic: string;
  questionologia: string;
  fatologia: string;
  parafatologia: string;
  argumentologia: string;
  score: number;
  by: string[];
  /** A forma do léxico que trouxe o verbete (o termo, uma forma do Thesaurus ou um sinônimo); sem ela, a semântica. */
  form?: string;
}

export interface SelectedThought {
  id: string;
  title: string;
  text: string;
  page: string;
  number: string;
  score: number;
  by: string[];
  /** A forma do léxico que trouxe a pensata; sem ela, a busca semântica. */
  form?: string;
}

export type MultiMode = "single" | "each" | "relation";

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
};

export type GlossaryMode = "off" | "canonical" | "full";

/** Sentido técnico do glossário do MainServer, já filtrado pelo modo e conferido com o corpus. */
export interface GlossaryInfo {
  found: boolean; matchedTerm: string; context: string; source: string; relatedTerms: string[];
  /** A definição que o card mostra (a principal); `context` traz também as alternativas, com as citações. */
  primary?: { text: string; source: string; citation: string } | null;
  mode?: GlossaryMode;
  kind?: string; // canonica | ia | contextual
  filtered?: boolean; // entrada da IA, deixada de fora em «Só canônicas»
  check?: { status: "confirmed" | "rejected" | "unchecked"; checked: number; support: number };
  rejected?: string; // a definição que o corpus não sustentou (fora do sentido e do dossiê)
}

export interface CorpusSenseItem {
  indexId: string; source: string; title: string; page: string; text: string; via: "lexical" | "semantic";
  defines: number; level: number;
}
export interface CorpusSense { items: CorpusSenseItem[]; more?: CorpusSenseItem[]; evaluated: number; definers: number; error?: string }

/** Aba Neologia (1.4.135): o termo dentro do corpus. */
export interface NeoParagraph {
  indexId: string; source: string; title?: string; page?: string; number?: string; row?: number | string | null;
  date?: string; author?: string; text: string; cid?: string;
}
/** `outsideCanon` (1.4.197): o primeiro parágrafo da obra não está na base canônica; a linha vem sem `text`. */
export interface NeoChronoRow extends Omit<NeoParagraph, "text"> {
  text?: string; docs: number; year: number | null; edition?: string; outsideCanon?: boolean;
}
/** `trait` (1.4.146): explica o essencial, mas não é a definição canônica (pensata, traço do conceito). */
/** `synth` e `excerpt` (1.4.152): a síntese do que o conceito é e o trecho do parágrafo que o define (da IA, conferido no
 *  parágrafo). */
export interface NeoDefinition extends NeoParagraph { verbete?: boolean; level?: number; defines?: number; trait?: boolean; synth?: string; excerpt?: string }
/** `hits`: as chaves dos trechos dos encontrados da pesquisa com a forma ([T#] na base canônica, «r<i>» em canon.rated),
 *  desde a 1.4.142; `gloss`: a frase da IA sobre o que a expressão é. */
export interface NeoLocution { form: string; docs: number; via: ("verbete" | "tesauro" | "corpus")[]; group: string; hits?: string[]; gloss?: string; polarity?: "homeostatico" | "nosografico" | "neutro" }
export interface NeoDerived { form: string; term: string; docs: number; kind: string; prefixes: string[]; suffix?: string | null; year?: number; firstSource?: string; hits?: string[]; gloss?: string; polarity?: "homeostatico" | "nosografico" | "neutro" }
export interface Neologia {
  term: string;
  nature?: "comum" | "neologismo" | "locucao" | "";
  neossinonimo?: string;
  forms?: string[];
  /** O termo, as flexões, as siglas e as expansões (Thesaurus), com acento. */
  spellings?: { form: string; kind: "termo" | "flexão" | "sigla" | "expansão"; docs: number; hits?: string[]; gloss?: string }[];
  chronology?: NeoChronoRow[];
  /** Cronologia das Definições (1.4.144): as obras com parágrafos que definem o termo; `docs` = definições na obra. */
  defChronology?: (NeoChronoRow & { verbete?: boolean })[];
  locutions?: { groups: { key: string; label: string; items: NeoLocution[] }[]; scanned: number; total: number };
  derived?: NeoDerived[];
  definitions?: NeoDefinition[];
  verbete?: { verbete?: string; numero?: string; data?: string; autor?: string; especialidade?: string; link?: string };
  root?: string;
  etymology?: ModuleResult & { note?: string };
  ms?: number;
  error?: string;
}

/** Um dos conceitos de uma consulta com vários («Paradireito e Cosmoética»): o que a pesquisa única tem em blocos/modules. */
export interface PartResult {
  term: string;
  /** Formas do Thesaurus (variantes, siglas, expansões) que o funil do conceito leu. */
  funnelForms?: string[];
  /** Os sinônimos de mesmo sentido que a base do conceito leu (estudando a ideia). */
  fieldSynonyms?: { form: string; docs: number; reason?: string }[];
  glossary?: GlossaryInfo;
  definologia?: Definologia | null;
  /** Aviso no lugar da compreensão (sem evidência para redigi-la). */
  aviso?: string;
  modules: Record<string, ModuleResult>;
  neologia?: Neologia;
  /** Pesquisa só da relação: o orquestrador deixou o conceito fora da Terminologia. */
  skipped?: boolean;
  error?: string;
  reading?: Reading;
  canon?: CanonBase;
  /** 1.5.003: o Sentido que os cards deste conceito leram (card da Visão geral). */
  sense?: SenseInfo;
}


/** Um trecho da base canônica: o que todos os cards sobre o conceito leram. */
export interface CanonItem {
  id: string;
  source: string;
  indexId: string;
  title: string;
  page: string;
  number: string;
  text: string;
  trimmed?: boolean;
  /** Nota da IA (1–5); null sem nota (Decisions API indisponível). */
  level?: number | null;
  /** Nota contínua da IA, de 0 a 10 (média dos 5 níveis pela probabilidade); pesquisas antigas não têm. */
  score?: number;
  /** Aspecto do conceito que o trecho aborda (definicao, caracteristicas…). */
  aspect?: string;
  /** De onde veio: lexical, thesaurus, semantic, verbete ou glossary. */
  via?: string;
  /** Camada do léxico do trecho além do núcleo: familia ou vizinhanca; na base da relação, relacao ou definicao. */
  layer?: string;
  /** Base da relação: o conceito de que o trecho (o verbete, a definição) trata. */
  concept?: string;
  /** Base da relação: verbete da Enciclopédia cujo título reúne os conceitos (concorre com nota). */
  pair?: boolean;
  /** «Cada um»: o trecho está na canônica de mais de um conceito (um número só); os conceitos, em ordem. */
  concepts?: string[];
  /** A forma do léxico que trouxe o trecho (o termo, uma variante, uma prefixada…); pesquisas antigas não têm. */
  form?: string;
  /** Veio de abaixo dos avaliados pelo BM25, por trazer sinal de definição. */
  deep?: boolean;
  /** Verbete ou definição literal do glossário: entra fixo, antes dos demais. */
  pinned?: boolean;
  /** Fórmula «Termo: …» do termo pesquisado: vaga reservada, logo após os fixos, com qualquer nota. */
  formula?: boolean;
  link?: string;
  /** Cards em cuja base temática o trecho entrou (a triagem; a chave gravada segue `blocks`). */
  blocks?: string[];
  /** Veio do reforço semântico da base temática que ficou sem trechos (o card dela). */
  reinforced?: string;
  /** Nota da triagem (0–10) de cada card para este trecho. */
  blockScores?: Record<string, number>;
  contextRows?: number[];
  leadRow?: number;
}

/** Parágrafo avaliado pela IA e o seu destino na base: os da base só apontam o trecho (`ref`); os demais levam o
 *  texto encurtado e, se repetidos, o trecho que ficou no lugar (`twin`; `twinOut` quando ele ficou fora da base). */
export type RatedItem =
  | { status: "base"; ref: string }
  | ({ status: "abaixo" | "repetido" | "fora"; twin?: string; twinOut?: { source: string; title: string } }
    & Omit<CanonItem, "id" | "pinned" | "formula" | "link">);

export interface CanonBase {
  term: string;
  /** "relation": a base da relação «A e B»: o verbete e a definição de cada conceito e os parágrafos sobre a relação
   *  (desde a 1.4.116, com corte de nota; antes, só os parágrafos conjuntos de maior nota). */
  kind?: "relation";
  items: CanonItem[];
  /** Todos os parágrafos avaliados, com o destino de cada um (pesquisas antigas não têm). */
  rated?: RatedItem[];
  stats: { candidates: number; rated: number; belowMin: number; duplicates: number; canon: number; pinned: number;
    formulas?: number; definitions?: number; relation?: number; relationCandidates?: number };
  max: number;
  /** Corte da nota contínua (0–10) para entrar na base; pesquisas antigas guardam `minLevel` (1–5). */
  cut?: number;
  minLevel?: number;
  /** Com citações ligadas, os trechos são numerados [T#] para o modelo. */
  numbered: boolean;
  /** Com a definição primeiro: os trechos que a definição nuclear leu (além dos fixos). */
  definition?: { ids: string[]; read: number };
  /** A triagem das bases temáticas: a regra de cada uma e quantos trechos passaram; sem ela, ausente. */
  blocks?: Record<string, BlockRule>;
  /** Perguntas do Orquestrador (base da relação): cada uma lê os trechos que a respondem (`blocks` p1, p2… nos itens). */
  questions?: { key: string; text: string; n: number }[];
  /** «Cada um» (1.4.204): a base temática do card da Relação dentro desta canônica (`blocks` relacao nos itens);
   *  `max` parágrafos conjuntos e `defs` de cada conceito. */
  card?: { key: string; read: number; max: number; defs: number };
}

/** Regra da base temática de um card: perguntas da triagem, corte (0–10), mínimo e teto, e o resultado nesta pesquisa. */
export interface BlockRule {
  questions: string[];
  cut: number;
  min: number;
  max: number;
  /** Fixos (verbete, glossário): entram em todas as bases temáticas. */
  fixed: number;
  /** Trechos da triagem que o card leu (passaram no corte, até o teto, ou completaram o mínimo). */
  chosen: number;
  /** Trechos com nota no corte ou acima (antes do teto). */
  passed: number;
  /** Completada abaixo do corte para chegar ao mínimo. */
  weak: boolean;
  /** 1.4.210: abaixo do mínimo no corte da triagem, a base desceu a este corte (o da canônica). */
  widenedTo?: number;
  /** O que a base temática procurou nesta pesquisa (lente do Orquestrador). */
  lens?: string;
  /** Sem trechos na base: os da busca semântica voltada ao card que entraram e quantos ela trouxe. */
  reinforced?: number;
  searched?: number;
}

export interface ComparisonTable {
  titulo: string;
  linhas: { criterio: string; celulas: string[] }[];
}

/** Card «Foco da pesquisa» (área, contexto ou pergunta da leitura da consulta): a resposta ao foco, pelo corpus. */
export interface FocusResult {
  intencao: string;
  recorte: string;
  perguntas: string[];
  respostas?: { id: string; pergunta: string; estado: "respondida" | "parcial" | "insuficiente" | "indisponivel"; texto: string }[];
  /** Síntese, respostas sustentadas com citações [T#] e lacunas por pergunta. */
  content: string;
  /** No lugar do conteúdo: sem evidência, ou nenhum trecho trata do foco. */
  note: string;
  done: boolean;
  error?: string;
  reading?: { blocos: number; citacoes: number } | { literal: number; candidates: number; chosen: number };
}

/** Parágrafos em que os conceitos aparecem juntos e a síntese da relação entre eles. */
export type OrchTab = "terminologia" | "familia" | "compreensao" | "interrelacoes" | "semantica" | "vitrines"
  | "perguntas" | "blocos";
export interface OrchInstruction {
  escopo?: string;
  termos?: string[];
  objetivo?: string;
  /** Compreensão: o que ela define antes de tudo (regra fixa da tabela). */
  definicao?: string;
  prioridades?: string[];
  consulta?: string;
  foco?: string;
  /** Perguntas: as que a pesquisa responde (cada uma escolhe os trechos da base que a respondem). */
  lista?: string[];
  /** Lentes das bases temáticas: o que cada uma procura nesta pesquisa (conceito com área, contexto ou pergunta). */
  lentes?: Record<string, string>;
  porque?: string;
  origem: "tabela" | "diretor";
}
export interface Orchestration {
  tipo: string;
  fonte: "tabela" | "diretor";
  modelo?: string;
  ms?: number;
  erro?: string;
  abas: Partial<Record<OrchTab, OrchInstruction>>;
}

export interface RelationResult {
  query: string;
  /** O campo semântico de cada conceito (estudando a ideia): os sinônimos de mesmo sentido lidos. */
  field?: Record<string, { synonyms: { form: string; docs: number; reason?: string }[] }>;
  /** As formas de cada conceito na busca da relação (Thesaurus e, no conceito raro, os sinônimos do corpus). */
  forms?: Record<string, string[]>;
  /** A base que a relação leu, no formato da aba Canônica (pesquisas antigas não têm). */
  canon?: CanonBase;
  reading?: Reading;
  totalFound: number;
  sources: LexicalSource[];
  /** 1.6.005: a relação em blocos (natureza, contatos, distinções, estudo), o formato da Compreensão. */
  blocos?: Record<string, Bloco>;
  aviso?: string;
  /** Tabelas de cotejo entre os conceitos (uma célula por conceito, na ordem de `multi.parts`). */
  tabelas?: ComparisonTable[];
  tabelasMs?: number;
  tabelasError?: string;
  tabelasNote?: string;
  /** Verbetes da Enciclopédia cujo título reúne os conceitos («Ciclo Recéxis-Recin»): abrem a leitura da relação. */
  pairVerbetes?: { title: string; link?: string }[];
  estado?: "documentada" | "inferida" | "insuficiente" | "indisponivel";
  /** Relação inferida dos trechos sobre os conceitos. */
  inferred?: boolean;
  /** Conceitos raros nas obras lidas: quantos parágrafos tinham e os sinônimos do corpus que a busca leu também. */
  rare?: Record<string, { paragraphs: number; synonyms: { form: string; docs: number; reason?: string }[] }>;
  /** Nada reúne os conceitos: os parágrafos de cada um, por obra (aba Busca léxica). */
  conceptSources?: Record<string, LexicalSource[]>;
  /** A definição da relação inteira (composta pela IA a partir dos verbetes do par ou do sentido de cada conceito) e
   *  a de cada conceito; `literal`: o verbete homônimo de cada conceito ou, sem ele, a principal do glossário. */
  definologia?: RelationDefinition;
  done: boolean;
  error?: string;
}

export interface RelationDefinition {
  text: string;
  resumo?: string;
  /** Como o corpus nomeia a relação, quando a nomeia de outro modo que a moldura pedida. */
  names?: string;
  parts: { term: string; text: string }[];
  literal: { term: string; definologia: Definologia | null; glossary: { text: string; source: string; citation: string } | null }[];
  pair: string[];
  composite: boolean;
}

/** Quantos trechos o funil avaliou e quantos cada card leu. */
export interface Reading {
  candidates: number;
  rated?: number;
  /** Trechos da base canônica e os que ficaram de fora (nota baixa, repetidos). */
  canon: number;
  belowMin?: number;
  duplicates?: number;
  /** Trechos da base apontados a cada card como os mais pertinentes ao seu aspecto. */
  sections?: Record<string, number>;
}

/** O «Sentido» (a ficha de identificação do termo): o de base, as notas que o completam e quem o lê. */
export interface SenseInfo {
  base: string;
  natureza?: string;
  polaridade?: string;
  confianca?: Record<string, number>;
  origins: { key: string; label: string }[];
  notes: { key: string; label: string; text: string }[];
  readers: { group: "completo" | "base" | "proprio" | "nao"; label: string; items: { name: string; how: string }[] }[];
}

/** ADR 0004, fase 4: um item de bloco (citações já conferidas). */
/** `fronteira` (fase 7): o bloco a que a conferência diz que o item pertence, quando não é o dele. */
export interface BlocoItem { titulo: string; texto: string; tipo: "definicao" | "descricao" | "orientacao" | "interpretacao"; citacoes: string[]; rotulo?: string; origem: string; fronteira?: string; enquadramento?: "nuclear" | "complementar"; sustentacao?: "conferida" | "parcial" | "indisponivel" }
/** Um bloco de conteúdo de um conceito (`result.blocos[conceito][bloco]`). */
/** `tipo` «lingua»/«apoio» (fase 6d): o texto vem em `markdown`, sem itens nem citações. */
export interface Bloco { bloco: string; nome: string; itens: BlocoItem[]; sintese?: string; base: string[]; fraca: boolean; origens: string[]; tipo?: "conteudo" | "lingua" | "apoio"; markdown?: string; meta?: { vazio?: string; pertinencia?: number; portao?: number; refeito?: string; reprovado?: boolean; conferenciaIncompleta?: string[]; [k: string]: unknown } }
/** A síntese de um card (fase 5), em `result.sinteses[conceito][card]`. */
export interface CardSintese { texto: string; citacoes: string[]; removidas?: number; nota?: string; erro?: string; custoUsd?: number }
/** Fase 5: os cards como receitas de blocos e os arranjos (`GET /api/arranjos`). */
export interface CardReceita { id: string; titulo: string; blocos: string[]; sintese: boolean; extras: string[] }
export interface Arranjos {
  versao: string; cards: CardReceita[];
  arranjos: { id: string; titulo: string; cards: string[]; tipo: string }[];
  blocos: Record<string, { nome: string; responde: string }>;
}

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

export interface ResearchResult {
  provenance?: {
    version?: string;
    mainServerVersion?: string | null;
    corpusRevision?: string | null;
    corpusRevisions?: string[];
    catalogFingerprint?: string;
    sources?: { indexId: string; fileStem?: string; recordCount?: number; sourceRevision?: string; edition?: string }[];
    semanticIndexes?: { indexId: string; sourceRevision?: string; fingerprint?: string; sourceRows?: number }[];
  };
  scope?: { sources: string[]; explicitEmpty?: boolean };
  acepcoes?: Record<string, { acepcao: string | null; outras?: string[] }>;
  inventarios?: Record<string, TechniqueInventory>;
  inventariosHistorico?: Record<string, TechniqueInventory[]>;
  definitionsPreview?: Record<string, { text: string; origin: "corpus" | "bloco"; provisional?: boolean }>;
  /** ADR 0004, fases 4 e 5: os blocos de cada conceito e as sínteses dos cards. */
  blocos?: Record<string, Record<string, Bloco>>;
  /** A ficha do trecho de cada conceito (até a 1.5.052, `sombra`; o servidor migra na leitura, backend schema.py); a
   *  produção sob demanda dos blocos precisa dela. */
  ficha?: { conceitos?: Record<string, unknown>; versao?: string };
  /** Esquema do result.json (2 = 1.6.000). */
  schema?: number;
  sinteses?: Record<string, Record<string, CardSintese>>;
  /** O registro de cada card (1.4.202): tempo, estado, conferências e, desde a 1.4.205, o veredito da revisão. */
  cardRuns?: Record<string, CardRun>;
  /** As revisões do Orquestrador (uma por conceito e uma da relação). */
  reviews?: { scope: string; cards: number; redone: string[]; pointed: string[]; ms?: number; error?: string }[];
  reading?: Reading;
  /** Base canônica: os trechos que a síntese e as seções sobre o conceito leram. */
  canon?: CanonBase;
  /** 1.5.003: o Sentido que a pesquisa usou e quem o lê (card da Visão geral). */
  sense?: SenseInfo;
  /** Trechos citados [T#] em blocos, seções, relação e tabelas. */
  citations?: Citation[];
  multi?: { mode: Exclude<MultiMode, "single">; parts: string[] };
  parts?: PartResult[];
  relation?: RelationResult;
  focus?: FocusResult;
  /** Orquestrador: o que cada aba estudou (a tabela de regras e, com a leitura da consulta, o diretor de IA). */
  orchestration?: Orchestration;
  /** Aviso no lugar da compreensão quando não havia evidência para redigi-la. */
  aviso?: string;
  /** Expressão composta («Comunex de Paraprocedência»): de onde veio a definição. */
  composto?: { parts: string[]; note: string };
  verbetes?: SuggestedEntry[];
  verbetesMore?: SuggestedEntry[];
  pensatas?: SelectedThought[];
  pensatasMore?: SelectedThought[];
  thesaurus?: { lookup: ThesaurusResult; expand: ExpandResult };
  /** Refinamentos da IA que não puderam ser aplicados nesta pesquisa (a pesquisa seguiu sem eles). */
  warnings?: string[];
  glossary?: GlossaryInfo;
  /** Sentido pelo corpus: parágrafos das obras que definem o termo, escolhidos pela Decisions API. */
  corpusSense?: CorpusSense;
  neologia?: Neologia;
  /** Forma colada pelo vocabulário do MainServer → grafia exibida (hífen, parênteses, acentos): lib/forms.ts. */
  formDisplay?: Record<string, string>;
  definologia?: Definologia | null;
  modules: Record<string, ModuleResult>;
  lexical?: {
    totalFound: number; sources: LexicalSource[]; perSource: number;
    /** Obras selecionadas sem ocorrência do termo (o Panorama as mostra com 0). */
    zeroSources?: { indexId: string; label: string }[]; ordering: string; query?: string; thesaurusForms?: string[]; skipped?: boolean;
    /** A frase exata não ocorre: a consulta alternativa usada (termos juntos, com variações ou separados). */
    fallback?: { kind: "together" | "together_prefix" | "any" | "apart"; note: string; pieces: string[]; corpusTotal: number | null };
    /** Formas do Thesaurus (núcleo) cujos parágrafos o funil leu além da busca. */
    funnelForms?: string[];
    /** Camadas do léxico que o funil leu (familia, vizinhanca). */
    layerForms?: Record<string, string[]>;
    /** Parágrafos de cada termo nas obras lidas. */
    termCounts?: Record<string, number>;
    /** Termo raro nas obras lidas: os parágrafos dele (nelas e em todas), os sinônimos do corpus e os da semântica. */
    rare?: { rare: boolean; paragraphs: number; all: number; synonyms?: { form: string; docs: number; reason?: string }[]; semanticRead?: number };
    /** O campo semântico (1.4.123): «campo» (a ideia) ou «literal»; os sinônimos lidos, os trechos da semântica que
     *  entraram e os parágrafos das formas além do termo em cada obra (somadas as formas). */
    field?: { scope: "campo" | "literal"; synonyms?: { form: string; docs: number; reason?: string }[]; semanticRead?: number;
      forms?: string[]; bySource?: Record<string, number>;
      /** Os parágrafos por obra de cada camada, somadas as formas: a família e os sinônimos (1.4.134). */
      byLayer?: { familia?: Record<string, number>; sinonimos?: Record<string, number> };
      /** As flexões do termo entre as formas lidas (1.4.131). */
      inflections?: string[] };
    /** Os parágrafos que a base leu por outras formas (Thesaurus, sinônimos do corpus, busca semântica), por obra. */
    alsoRead?: LexicalSource[];
    /** Só semântica: a léxica correu sem lista, para a base canônica; aqui, a contagem literal por obra. */
    literal?: { totalFound: number; sources: { indexId: string; label: string; total: number }[]; zeroSources?: { indexId: string; label: string }[] };
  };
  stats?: { label: string; code: string; total: number; shown: number }[];
  semantic?: {
    items: SemanticItem[];
    more?: SemanticItem[];
    candidates?: number;
    excludedLexical?: number;
    glossaryContext?: "used" | "unavailable" | "fallback";
    error?: string;
    skipped?: boolean;
    ragContext?: { disambiguatedQuery?: string; relatedTerms?: string[] };
  };
  docx?: string;
  llm?: {
    requested: string;
    models: string[];
    efforts: string[];
    calls: number;
    /** Respostas reaproveitadas do cache (sem custo). */
    cachedCalls?: number;
    /** Somados o LLM, a Decisions API e o grafo (pesquisas de 03/11/2026 em diante; antes, só o LLM). */
    inputTokens?: number;
    outputTokens?: number;
    /** Custo em US$ calculado no servidor, com os preços de cada modelo e do cache do prompt (antes de 03/11/2026: ausente). */
    cost?: number;
    /** Hash dos prompts usados (pesquisas com o mesmo valor usaram as mesmas instruções). */
    promptsVersion?: string;
    promptVersions?: Record<string, string>;
    mismatch: boolean;
    downgraded: boolean;
    /** Tokens por etapa (dossie, secao:<módulo>, associados…, decisoes, grafo) e por modelo: o Relatório. */
    byStep?: Record<string, LlmTally>;
    attempts?: { started: number; paid: number; failed: number; unknown: number };
    byModel?: Record<string, LlmTally>;
    /** Modelo de cada etapa (dossie, secao:<módulo>…). */
    stepModels?: Record<string, string>;
    /** Verso dos cards: as chamadas de cada etapa por conceito («conceito|etapa»), com modelos, esforços e tempo (1.4.121). */
    byCard?: Record<string, CardUsage>;
  };
  /** Citações retiradas: número inexistente (removed) e trecho que não sustenta a frase (weak). */
  citationStats?: { removed: number; weak: number; supportChecked?: boolean };
  /** Chamadas à Decisions API: espera somada e maior (ms), tempo na OpenAI e quantas passaram de 4 s. */
  decisions?: { calls: number; waitMs: number; maxMs: number; openaiMs: number; slow: number; questions?: number; cached?: number;
    attempts?: number; failedAttempts?: number; pending?: number; unavailable?: number; refused?: number;
    byStage?: Record<string, { cost: number; attempts: number; paidResponses: number; unavailable: number; refused: number }>;
    lateByStage?: Record<string, { cost: number; paidResponses: number }> };
}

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

export interface LlmTally {
  calls: number; cachedCalls: number; inputTokens: number; outputTokens: number;
  /** Parte da entrada lida do cache do prompt da OpenAI e a escrita nele (já contadas em inputTokens). */
  cachedTokens?: number; cacheWriteTokens?: number;
  /** Buscas na web e na file_search, cobradas à parte (1.5.050 em diante). */
  webSearches?: number; fileSearches?: number;
  /** US$ (pesquisas de 03/11/2026 em diante). */
  cost?: number;
}

/** Preço da OpenAI em US$ por 1 milhão de tokens, por modelo, e a cotação de referência do dólar. */
export interface Prices { models: Record<string, { input: number; output: number; cached?: number; cacheWrite?: number }>; checked: string; usdBrl: number }

export type ThesaurusKind = "expansion" | "alias" | "variant" | "synonym" | "prefixed" | "compound";

export interface ThesaurusResult {
  available: boolean;
  found: boolean;
  query?: string;
  head?: string;
  term?: string;
  docs?: number;
  origins?: string[];
  viaVariant?: boolean;
  scope?: string[];
  hiddenForms?: number;
  docsCorpus?: number;
  groups?: { kind: ThesaurusKind; forms: { form: string; docs: number; kind: ThesaurusKind; evidence?: number }[] }[];
  suggestions?: { term: string; docs: number }[];
  meta?: { built_at?: string; head_terms?: number; corpus_paragraphs?: number };
}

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

export interface ExpandForm { form: string; docs: number; on: boolean }
export interface ExpandLayer { kind: ThesaurusKind | "exact" | "related"; weight: number; default: boolean; forms: ExpandForm[] }
export interface ExpandConcept {
  term: string;
  head: string;
  known: boolean;
  hiddenForms?: number;
  inScope?: number;
  layers: ExpandLayer[];
  definition?: { context: string; source: string } | null;
  relations?: { paragraphs: number; capped: boolean; related: { term: string; display: string; together: number; docs: number; lift: number; score: number }[] };
}
export interface ExpandResult {
  available: boolean;
  query?: string;
  type?: "phrase" | "question" | "relation" | "term";
  concepts?: ExpandConcept[];
  freeWords?: string[];
  scope?: string[];
  meta?: { built_at?: string; head_terms?: number; corpus_paragraphs?: number };
}

export interface ParagraphsResult {
  total: number;
  scanned: number;
  capped?: boolean;
  results: { sourceId: string; source: string; title: string; page: string | null; text: string }[];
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
  interrupted?: boolean;
  archived?: boolean;
  createdAt: string;
  totalFound?: number | null;
  docx?: string | null;
}

/** Card Fontes, seção «Autores»: a Enciclopédia de Waldo Vieira, a dos demais autores ou a completa. */
export type EncMode = "wv" | "authors" | "all";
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
  /** Legado (fora dos Ajustes desde a 1.5.051): a aba Grafos decide. */
  graphPrefetch?: boolean;
  /** Antigo «Aba em foco» (1.4.218): só nos ajustes guardados de antes, que lib/settings.ts converte em `tabs`. */
  focusTab?: "" | "dossie" | "compreensao" | "interrelacoes" | "terminologia" | "neo" | "sist" | "verbetes" | "pensatas";
  /** Ajuste «Abas» (1.5.039): as abas produzidas além das essenciais (lib/tabs.ts). */
  tabs?: ChoiceTab[];
  /** Os cards da Compreensão escolhidos (lib/tabs.ts BLOCO_CARDS); vazio = todos. */
  cardsBlocos?: string[];
  /** A conferência dos blocos: sustentação, repetição, fronteira e portão (ADR 0004, fase 7). */
  blocosConferencia?: boolean;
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
  /** Porteira: só a grafia; grafia, sinônimos e glossário; ou tudo isso e a escolha do conjunto de termos. */
  porteiraMode?: PorteiraMode;
  /** Card Fontes, seção «Autores»: qual Enciclopédia o menu mostra (Waldo Vieira, demais autores ou a completa). */
  encMode?: EncMode;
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
  /** Esforços que cada modelo aceita (o gpt-6.1-sol não aceita "none"). */
  modelEfforts?: Record<string, string[]>;
  sources: SourceOption[];
  prices?: Prices;
  features?: { bot?: boolean };
}

export type BotStyle = "analitico" | "enciclopedico" | "autopesquisa";

export interface BotSettings {
  style: BotStyle;
  model: string;
  effort: string;
  compareEnabled: boolean;
  compareModel: string;
  compareEffort: string;
  compareVectorStore: "default" | "none";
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
    path: string;
    lastAt: string | null;
  };
  suiteSize: number;
}

export interface BotMessage {
  evidenceState?: "respondida" | "parcial" | "insuficiente" | "indisponivel";
  acepcoes?: string[];
  publishedClaims?: { id: string; text: string; citations: string[] }[];
  role: "user" | "assistant";
  content: string;
  at: string;
  style?: BotStyle;
  route?: "followup" | "simples" | "analitica" | "pesquisa";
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
  mode?: "research" | "open";
  researchIds: string[];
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
  mode?: "research" | "open";
  researchIds: string[];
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
    sourceIds?: string[]; // obras usadas (vazio = corpus inteiro)
    wide?: boolean; // ampliado para o corpus inteiro a pedido
    few?: boolean; // poucas ocorrências nas obras selecionadas: vale oferecer ampliar
    roots?: string[];
    /** Núcleo relacional (consulta com vários conceitos). */
    relationNodes?: number;
    relationParagraphs?: number;
    relationWide?: boolean; // poucos parágrafos conjuntos nas obras escolhidas: usou o corpus inteiro
  };
}

export interface GraphState {
  status: "none" | "running" | "done" | "error";
  message?: string;
  error?: string | null;
  graph?: GraphData;
  /** O Word estava com o .docx aberto: o relatório será atualizado no próximo download/abertura. */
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

/** Um conceito como a porteira o confirmou (ADR 0003): a acepção, os termos de apoio e os deixados de fora. */
export interface ConceptAnswer { termo: string; acepcao?: string; apoio: string[]; fora: string[] }
