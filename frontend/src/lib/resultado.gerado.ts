// Gerado por backend/tools/exportar_registro.py a partir de backend/app/contrato.py: não edite à mão.

import type { CardUsage } from "./audit";
import type { TechniqueInventory } from "./types/inventory";

export type InterMacroDomain = "conscienciologia" | "direito_etica" | "filosofia" | "psicologia_mente" | "neuro_saude" | "ciencias_sociais" | "educacao" | "espiritualidade" | "ciencias_exatas_sistemas" | "artes_linguagem" | "interdisciplinar";

export type MultiMode = "single" | "each" | "relation";

export type GlossaryMode = "off" | "canonical" | "full";

/** Parágrafos em que os conceitos aparecem juntos e a síntese da relação entre eles. */
export type OrchTab = "terminologia" | "neologia" | "familia" | "compreensao" | "interrelacoes" | "semantica" | "vitrines" | "perguntas" | "blocos";

/** A nota da IA para o trecho: dada, recusada pela Decisions ou indisponível (a Decisions fora do ar). */
export type RatingStatus = "avaliado" | "recusado" | "indisponivel";

export type ThesaurusKind = "expansion" | "alias" | "variant" | "synonym" | "prefixed" | "compound";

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
  /** O ID nativo do registro no corpus (`metadata.id`); sem ele, `row` só identifica o trecho na mesma revisão. */
  recordId?: string;
  /** Enciclopédia (Seleta): o verbete do bloco (`metadata.entry_id`) e a seção dele (`metadata.kind`). */
  entryId?: string;
  kind?: string;
  /** Léxica expandida: a forma que trouxe o parágrafo e de onde veio (thesaurus, sinonimo, semantic). */
  form?: string;
  via?: string;
  contextRows?: number[];
  leadRow?: number;
  /** Texto do enunciado da listagem quando o trecho é item dela (`list_intro_text` ou `leadRow != row`). */
  leadText?: string;
  /** Marcações estruturais e discursivas do corpus (`metadata.continuity`, `dependency`, `paragraph_role`, `question`). */
  continuity?: string;
  dependency?: string;
  paragraphRole?: string;
  question?: string;
  /** A nota da IA normalizada pela maior (0–1; null sem nota) e o estado dela. */
  relevance?: number | null;
  ratingStatus?: RatingStatus;
  /** A probabilidade de cada aspecto (definição, características…), dada pela mesma nota da IA. */
  aspects?: Record<string, number>;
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

/** A camada da unidade no índice semântico: L0 é parte de um parágrafo, L1 o parágrafo ou item inteiro, L2 parágrafos consecutivos (uma seção de verbete, uma janela de diálogo). */
export type UnitLayer = "L0" | "L1" | "L2";

export interface UnitSpan {
  /** O número do parágrafo na obra. */
  row: number;
  /** O recorte do parágrafo, em code points (os índices de string do Python): `start` incluído, `end` não. */
  start: number;
  end: number;
}

export interface UnitContextPart {
  row?: number;
  /** Até 600 caracteres, com a marcação do corpus. */
  text: string;
}

export interface UnitContext {
  /** A Definologia do verbete ou da seção. */
  definition?: UnitContextPart;
  /** O enunciado da lista a que o item pertence. */
  intro?: UnitContextPart;
  /** O subtítulo ou grupo dentro da lista. */
  group?: UnitContextPart;
  /** A pergunta, quando o trecho é a resposta. */
  question?: UnitContextPart;
  /** A resposta, quando o trecho é a pergunta. */
  answer?: UnitContextPart;
}

export interface SemanticItem {
  indexId: string;
  source: string;
  title: string;
  text: string;
  score: number;
  semanticScore: number;
  meta: Meta[];
  /** ID nativo do parágrafo citado do EC-ALL. */
  recordId?: string;
  /** O número do parágrafo na obra (null se o MainServer não o deu). */
  row?: number | null;
  contextRows?: number[];
  leadRow?: number;
  leadText?: string;
  relevance?: number | null;
  ratingStatus?: RatingStatus;
  unitLayer?: UnitLayer;
  /** Os parágrafos da unidade na ordem do texto (L2: um por parágrafo, o texto os junta com uma linha em branco). */
  unitSpans?: UnitSpan[];
  unitContext?: UnitContext;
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

export interface InterAreaBlockAutores {
  nome: string;
  contribuicao: string;
  fonte?: string;
}

export interface InterAreaBlockObras {
  titulo: string;
  ano: string;
  fonte?: string;
}

export interface InterAreaBlockCitacoes {
  texto: string;
  autor: string;
  obra_ano: string;
  fonte?: string;
  localizador?: string;
}

export interface InterAreaBlock {
  area: string;
  eixo?: string;
  macrodominio?: InterMacroDomain | string;
  equivalente?: string;
  sintese?: string;
  conceitos_analogos: string;
  aproximacoes: string;
  distincoes: string;
  autores: InterAreaBlockAutores[];
  obras: InterAreaBlockObras[];
  citacoes: InterAreaBlockCitacoes[];
  pontes?: string;
}

export interface ModuleResultBridge {
  read: string;
  nature: string;
  kind?: "bridge" | "expansion";
}

export interface ModuleResult {
  label: string;
  content: string;
  error: string | null;
  ms: number;
  scope?: string;
  paragraphs?: number;
  /** Termos Associados ampliados para o corpus inteiro a pedido. */
  wide?: boolean;
  /** Poucos candidatos nas obras selecionadas: vale oferecer ampliar. */
  few?: boolean;
  /** Termos Associados: candidatos seguintes, sem descrição (o "Mostrar mais"). */
  contentMore?: string;
  /** Termos Associados (desde a 1.4.143): termo → as chaves dos trechos dos encontrados que o trazem ([T#] ou «r<i>»). */
  hits?: Record<string, string[]>;
  /** Trechos [T#] citados no texto (já conferidos pelo backend). */
  citations?: string[];
  /** Terminologia (1.4.161): neologismo ou sigla — o que o card leu no lugar do termo (o equivalente na língua comum ou a forma por extenso da sigla). */
  bridge?: ModuleResultBridge;
  /** Trechos da base canônica apontados ao card como os mais pertinentes ao seu aspecto; com `thematic`, a base temática que ele leu (além dos fixos). */
  focus?: string[];
  /** O card leu só a sua base temática (triagem), não a base canônica inteira. */
  thematic?: boolean;
  /** A base temática foi completada com trechos logo abaixo do corte do card. */
  thematicWeak?: boolean;
  /** Refeito pela revisão do Orquestrador com a base temática ampliada (o corte da canônica). */
  widened?: boolean;
  /** Citações a números inexistentes, retiradas do texto. */
  citationsRemoved?: number;
  /** Citações cujo trecho não sustenta a frase. */
  citationsWeak?: number;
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
  /** Sinonimologia: como escolheu a base («formas») e quantos sinônimos nomeou. */
  selection?: string;
  named?: number;
  /** Termos Associados: os itens (termo, sinônimos, descrição, coocorrências), os sinônimos do termo e os candidatos que concorreram. */
  items?: Record<string, unknown>[];
  rootSynonyms?: string[];
  candidates?: Record<string, unknown>[];
}

/** Trecho do corpus citado como [T#] nos textos gerados. */
export interface Citation {
  id: string;
  source: string;
  indexId?: string;
  /** A revisão do corpus em que o trecho foi lido (`corpusFingerprint`): o entorno só abre na mesma revisão. */
  corpusRevision?: string | null;
  /** O ID nativo do registro, quando o corpus o tem. */
  recordId?: string;
  /** A outra base que completou o texto do trecho (na Seleta, a Verbetoteca); a posição segue a do trecho. */
  complemento?: string;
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
  indexId?: string;
  entryId?: string;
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
  /** Proveniência do complemento em pesquisas salvas que usaram uma base separada. */
  complemento?: string;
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

export interface GlossaryInfoPrimaryOpcao1 {
  text: string;
  source: string;
  citation: string;
}

export interface GlossaryInfoCheck {
  status: "confirmed" | "rejected" | "unchecked";
  checked: number;
  support: number;
}

export interface GlossaryInfoParts {
  term: string;
  primary: GlossaryInfoPrimaryOpcao1 | null;
}

/** Sentido técnico do glossário do MainServer, já filtrado pelo modo e conferido com o corpus. */
export interface GlossaryInfo {
  found: boolean;
  matchedTerm: string;
  context: string;
  source: string;
  relatedTerms: string[];
  /** A definição que o card mostra (a principal); `context` traz também as alternativas, com as citações. */
  primary?: GlossaryInfoPrimaryOpcao1 | null;
  mode?: GlossaryMode;
  /** canonica | ia | contextual */
  kind?: string;
  /** Entrada da IA, deixada de fora em «Só canônicas». */
  filtered?: boolean;
  check?: GlossaryInfoCheck;
  /** A definição que o corpus não sustentou (fora do sentido e do dossiê). */
  rejected?: string;
  /** A versão e a edição do glossário do MainServer, e se a definição confere literalmente com a fonte. */
  version?: string | null;
  release?: string | null;
  literalVerified?: boolean;
  /** As definições do glossário para o termo e os metadados da fonte, como o MainServer os devolve. */
  definitions?: unknown[];
  sourceMetadata?: Record<string, unknown>;
  /** Consulta com vários conceitos: a definição literal de cada conceito (o card Definologia da relação). */
  parts?: GlossaryInfoParts[];
}

export interface CorpusSenseItem {
  indexId: string;
  source: string;
  title: string;
  page: string;
  text: string;
  via: "lexical" | "semantic";
  defines: number;
  level: number;
  /** O número do parágrafo na obra. */
  row?: number | null;
  /** O número do verbete ou da pensata e a data, quando a obra os tem. */
  number?: string;
  date?: string;
}

export interface CorpusSense {
  items: CorpusSenseItem[];
  more?: CorpusSenseItem[];
  evaluated: number;
  definers: number;
  error?: string;
}

/** Aba Neologia (1.4.135): o termo dentro do corpus. */
export interface NeoParagraph {
  indexId: string;
  source: string;
  title?: string;
  page?: string;
  number?: string;
  row?: number | string | null;
  date?: string;
  author?: string;
  text: string;
  cid?: string;
}

/** `outsideCanon` (1.4.197): o primeiro parágrafo da obra não está na base canônica; a linha vem sem `text`. */
export interface NeoChronoRow {
  indexId: string;
  source: string;
  title?: string;
  page?: string;
  number?: string;
  row?: number | string | null;
  date?: string;
  author?: string;
  cid?: string;
  text?: string;
  docs: number;
  year: number | null;
  edition?: string;
  outsideCanon?: boolean;
}

/** `trait` (1.4.146): explica o essencial, mas não é a definição canônica (pensata, traço do conceito). */ /** `synth` e `excerpt` (1.4.152): a síntese do que o conceito é e o trecho do parágrafo que o define (da IA, conferido no parágrafo). */
export interface NeoDefinition extends NeoParagraph {
  verbete?: boolean;
  level?: number;
  defines?: number;
  trait?: boolean;
  synth?: string;
  excerpt?: string;
}

/** `hits`: as chaves dos trechos dos encontrados da pesquisa com a forma ([T#] na base canônica, «r<i>» em canon.rated), desde a 1.4.142; `gloss`: a frase da IA sobre o que a expressão é. */
export interface NeoLocution {
  form: string;
  docs: number;
  via: ("verbete" | "tesauro" | "corpus")[];
  group: string;
  hits?: string[];
  gloss?: string;
  polarity?: "homeostatico" | "nosografico" | "neutro";
}

export interface NeoDerived {
  form: string;
  term: string;
  docs: number;
  kind: string;
  prefixes: string[];
  suffix?: string | null;
  year?: number;
  firstSource?: string;
  hits?: string[];
  gloss?: string;
  polarity?: "homeostatico" | "nosografico" | "neutro";
}

export interface NeologiaSpellings {
  form: string;
  kind: "termo" | "flexão" | "sigla" | "expansão";
  docs: number;
  hits?: string[];
  gloss?: string;
}

export interface NeologiaDefChronology extends NeoChronoRow {
  verbete?: boolean;
}

export interface NeologiaLocutionsGroups {
  key: string;
  label: string;
  items: NeoLocution[];
}

export interface NeologiaLocutions {
  groups: NeologiaLocutionsGroups[];
  scanned: number;
  total: number;
}

export interface NeologiaVerbete {
  verbete?: string;
  numero?: string;
  data?: string;
  autor?: string;
  especialidade?: string;
  link?: string;
}

/** O card Etimologia da Neologia: o texto com as citações conferidas, ou a nota de por que não há texto. */
export interface NeologiaEtymology {
  content: string;
  error?: string | null;
  ms?: number;
  note?: string;
  /** Os números [T#] citados e quantos saíram (inexistentes; sem sustentação no trecho). */
  citations?: string[];
  citationsRemoved?: number;
  citationsWeak?: number;
}

export interface Neologia {
  term: string;
  nature?: "comum" | "neologismo" | "locucao" | "";
  neossinonimo?: string;
  forms?: string[];
  /** O termo, as flexões, as siglas e as expansões (Thesaurus), com acento. */
  spellings?: NeologiaSpellings[];
  chronology?: NeoChronoRow[];
  /** Cronologia das Definições (1.4.144): as obras com parágrafos que definem o termo; `docs` = definições na obra. */
  defChronology?: NeologiaDefChronology[];
  locutions?: NeologiaLocutions;
  derived?: NeoDerived[];
  definitions?: NeoDefinition[];
  verbete?: NeologiaVerbete;
  root?: string;
  etymology?: NeologiaEtymology;
  ms?: number;
  error?: string;
}

export interface PartResultFieldSynonyms {
  form: string;
  docs: number;
  reason?: string;
}

/** Um dos conceitos de uma consulta com vários («Paradireito e Cosmoética»): o que a pesquisa única tem em blocos/modules. */
export interface PartResult {
  term: string;
  /** Formas do Thesaurus (variantes, siglas, expansões) que o funil do conceito leu. */
  funnelForms?: string[];
  /** Os sinônimos de mesmo sentido que a base do conceito leu (estudando a ideia). */
  fieldSynonyms?: PartResultFieldSynonyms[];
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
  /** O número do parágrafo na obra (como em Citation) e o estado da nota da IA. */
  row?: number | string | null;
  ratingStatus?: RatingStatus;
}

export interface RatedItemOpcao1 {
  status: "base";
  ref: string;
}

export interface RatedItemOpcao2TwinOut {
  source: string;
  title: string;
}

export interface RatedItemOpcao2 {
  status: "abaixo" | "repetido" | "fora";
  twin?: string;
  twinOut?: RatedItemOpcao2TwinOut;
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
  /** Cards em cuja base temática o trecho entrou (a triagem; a chave gravada segue `blocks`). */
  blocks?: string[];
  /** Veio do reforço semântico da base temática que ficou sem trechos (o card dela). */
  reinforced?: string;
  /** Nota da triagem (0–10) de cada card para este trecho. */
  blockScores?: Record<string, number>;
  contextRows?: number[];
  leadRow?: number;
  /** O número do parágrafo na obra (como em Citation) e o estado da nota da IA. */
  row?: number | string | null;
  ratingStatus?: RatingStatus;
}

/** Parágrafo avaliado pela IA e o seu destino na base: os da base só apontam o trecho (`ref`); os demais levam o texto encurtado e, se repetidos, o trecho que ficou no lugar (`twin`; `twinOut` quando ele ficou fora da base). */
export type RatedItem = RatedItemOpcao1 | RatedItemOpcao2;

export interface CanonBaseStats {
  candidates: number;
  rated: number;
  belowMin: number;
  duplicates: number;
  canon: number;
  pinned: number;
  formulas?: number;
  definitions?: number;
  relation?: number;
  relationCandidates?: number;
  /** «Cada um»: trechos na canônica de mais de um conceito, e o tamanho da base da relação. */
  shared?: number;
  relationCanon?: number;
}

export interface CanonBaseDefinition {
  ids: string[];
  read: number;
}

export interface CanonBaseQuestions {
  key: string;
  text: string;
  n: number;
}

export interface CanonBaseCard {
  key: string;
  read: number;
  max: number;
  defs: number;
}

export interface CanonBase {
  term: string;
  /** "relation": a base da relação «A e B»: o verbete e a definição de cada conceito e os parágrafos sobre a relação (desde a 1.4.116, com corte de nota; antes, só os parágrafos conjuntos de maior nota). */
  kind?: "relation";
  items: CanonItem[];
  /** Todos os parágrafos avaliados, com o destino de cada um (pesquisas antigas não têm). */
  rated?: RatedItem[];
  stats: CanonBaseStats;
  max: number;
  /** Corte da nota contínua (0–10) para entrar na base; pesquisas antigas guardam `minLevel` (1–5). */
  cut?: number;
  minLevel?: number;
  /** Com citações ligadas, os trechos são numerados [T#] para o modelo. */
  numbered: boolean;
  /** Com a definição primeiro: os trechos que a definição nuclear leu (além dos fixos). */
  definition?: CanonBaseDefinition;
  /** A triagem das bases temáticas: a regra de cada uma e quantos trechos passaram; sem ela, ausente. */
  blocks?: Record<string, BlockRule>;
  /** Perguntas do Orquestrador (base da relação): cada uma lê os trechos que a respondem (`blocks` p1, p2… nos itens). */
  questions?: CanonBaseQuestions[];
  /** «Cada um» (1.4.204): a base temática do card da Relação dentro desta canônica (`blocks` relacao nos itens); `max` parágrafos conjuntos e `defs` de cada conceito. */
  card?: CanonBaseCard;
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

export interface ComparisonTableLinhas {
  criterio: string;
  celulas: string[];
}

export interface ComparisonTable {
  titulo: string;
  linhas: ComparisonTableLinhas[];
}

export interface FocusResultRespostas {
  id: string;
  pergunta: string;
  estado: "respondida" | "parcial" | "insuficiente" | "indisponivel";
  texto: string;
}

export interface FocusResultReadingOpcao1 {
  blocos: number;
  citacoes: number;
}

export interface FocusResultReadingOpcao2 {
  literal: number;
  candidates: number;
  chosen: number;
}

/** Card «Foco da pesquisa» (área, contexto ou pergunta da leitura da consulta): a resposta ao foco, pelo corpus. */
export interface FocusResult {
  intencao: string;
  recorte: string;
  perguntas: string[];
  respostas?: FocusResultRespostas[];
  /** Síntese, respostas sustentadas com citações [T#] e lacunas por pergunta. */
  content: string;
  /** No lugar do conteúdo: sem evidência, ou nenhum trecho trata do foco. */
  note: string;
  done: boolean;
  error?: string;
  reading?: FocusResultReadingOpcao1 | FocusResultReadingOpcao2;
}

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

export interface RelationResultFieldSynonyms {
  form: string;
  docs: number;
  reason?: string;
}

export interface RelationResultField {
  synonyms: RelationResultFieldSynonyms[];
}

export interface RelationResultPairVerbetes {
  title: string;
  link?: string;
}

export interface RelationResultRareSynonyms {
  form: string;
  docs: number;
  reason?: string;
}

export interface RelationResultRare {
  paragraphs: number;
  synonyms: RelationResultRareSynonyms[];
}

export interface RelationResult {
  query: string;
  /** O campo semântico de cada conceito (estudando a ideia): os sinônimos de mesmo sentido lidos. */
  field?: Record<string, RelationResultField>;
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
  pairVerbetes?: RelationResultPairVerbetes[];
  estado?: "documentada" | "inferida" | "insuficiente" | "indisponivel";
  /** Relação inferida dos trechos sobre os conceitos. */
  inferred?: boolean;
  /** Conceitos raros nas obras lidas: quantos parágrafos tinham e os sinônimos do corpus que a busca leu também. */
  rare?: Record<string, RelationResultRare>;
  /** Nada reúne os conceitos: os parágrafos de cada um, por obra (aba Busca léxica). */
  conceptSources?: Record<string, LexicalSource[]>;
  /** A definição da relação inteira (composta pela IA a partir dos verbetes do par ou do sentido de cada conceito) e a de cada conceito; `literal`: o verbete homônimo de cada conceito ou, sem ele, a principal do glossário. */
  definologia?: RelationDefinition;
  done: boolean;
  error?: string;
}

export interface RelationDefinitionParts {
  term: string;
  text: string;
}

export interface RelationDefinitionLiteralGlossaryOpcao1 {
  text: string;
  source: string;
  citation: string;
}

export interface RelationDefinitionLiteral {
  term: string;
  definologia: Definologia | null;
  glossary: RelationDefinitionLiteralGlossaryOpcao1 | null;
}

export interface RelationDefinition {
  text: string;
  resumo?: string;
  /** Como o corpus nomeia a relação, quando a nomeia de outro modo que a moldura pedida. */
  names?: string;
  parts: RelationDefinitionParts[];
  literal: RelationDefinitionLiteral[];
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
  /** Base da relação: as definições fixas e os trechos da relação. */
  definitions?: number;
  relation?: number;
  pair?: number;
  /** Trechos que entraram pela busca semântica, pelas formas do Thesaurus e de além do topo do BM25, e quantos deles a base leu. */
  semanticRead?: number;
  thesaurusExtra?: number;
  thesaurusExtraRead?: number;
  beyondTop?: number;
  beyondTopRead?: number;
}

export interface SenseInfoOrigins {
  key: string;
  label: string;
}

export interface SenseInfoNotes {
  key: string;
  label: string;
  text: string;
}

export interface SenseInfoReadersItems {
  name: string;
  how: string;
}

export interface SenseInfoReaders {
  group: "completo" | "base" | "proprio" | "nao";
  label: string;
  items: SenseInfoReadersItems[];
}

/** O «Sentido» (a ficha de identificação do termo): o de base, as notas que o completam e quem o lê. */
export interface SenseInfo {
  base: string;
  natureza?: string;
  polaridade?: string;
  confianca?: Record<string, number>;
  origins: SenseInfoOrigins[];
  notes: SenseInfoNotes[];
  readers: SenseInfoReaders[];
}

/** ADR 0004, fase 4: um item de bloco (citações já conferidas). */ /** `fronteira` (fase 7): o bloco a que a conferência diz que o item pertence, quando não é o dele. */
export interface BlocoItem {
  titulo: string;
  texto: string;
  tipo: "definicao" | "descricao" | "orientacao" | "interpretacao";
  citacoes: string[];
  rotulo?: string;
  origem: string;
  fronteira?: string;
  enquadramento?: "nuclear" | "complementar";
  sustentacao?: "conferida" | "parcial" | "indisponivel";
  sustentacaoMetodo?: string;
}

export interface BlocoMeta {
  vazio?: string;
  pertinencia?: number;
  portao?: number;
  refeito?: string;
  reprovado?: boolean;
  conferenciaIncompleta?: string[];
  [k: string]: unknown;
}

/** Um bloco de conteúdo de um conceito (`result.blocos[conceito][bloco]`). */ /** `tipo` «lingua»/«apoio» (fase 6d): o texto vem em `markdown`, sem itens nem citações. */
export interface Bloco {
  bloco: string;
  nome: string;
  itens: BlocoItem[];
  sintese?: string;
  base: string[];
  fraca: boolean;
  origens: string[];
  tipo?: "conteudo" | "lingua" | "apoio";
  markdown?: string;
  meta?: BlocoMeta;
}

/** A síntese de um card (fase 5), em `result.sinteses[conceito][card]`. */
export interface CardSintese {
  texto: string;
  citacoes: string[];
  removidas?: number;
  nota?: string;
  erro?: string;
  custoUsd?: number;
  modelo?: string;
  ms?: number;
  /** A conferência do texto: quantas afirmações em cada veredito, a versão da régua e o que ela mudou (a reescrita, as frases aprovadas no lugar dela, as afirmações do foco da consulta recuperadas). */
  sustentacao?: Record<string, number>;
  sustentacaoVersao?: number;
  reescrita?: boolean;
  fallbackFrasesAprovadas?: boolean;
  afirmacoesDeFocoRecuperadas?: number;
}

export interface ResearchResultProvenanceSources {
  indexId: string;
  fileStem?: string;
  recordCount?: number;
  sourceRevision?: string;
  edition?: string;
}

export interface ResearchResultProvenanceSemanticIndexes {
  indexId: string;
  sourceRevision?: string;
  fingerprint?: string;
  sourceRows?: number;
}

export interface ResearchResultProvenance {
  version?: string;
  mainServerVersion?: string | null;
  corpusRevision?: string | null;
  corpusRevisions?: string[];
  /** A revisão do corpus lida (`corpusFingerprint` do catálogo léxico do MainServer). */
  corpusFingerprint?: string | null;
  /** Sem índice semântico no MainServer: a pesquisa rodou sem a recuperação semântica. */
  semanticUnavailable?: boolean;
  catalogFingerprint?: string;
  sources?: ResearchResultProvenanceSources[];
  semanticIndexes?: ResearchResultProvenanceSemanticIndexes[];
  /** Os modelos, o modelo de cada etapa e as versões dos prompts da pesquisa (cópia do resumo `llm`). */
  models?: string[];
  stepModels?: Record<string, string>;
  promptsVersion?: string;
  promptVersions?: Record<string, string>;
  /** Hash dos trechos das bases canônicas: duas pesquisas com o mesmo valor leram a mesma evidência. */
  evidenceFingerprint?: string;
}

export interface ResearchResultScope {
  sources: string[];
  explicitEmpty?: boolean;
}

export interface ResearchResultAcepcoes {
  acepcao: string | null;
  outras?: string[];
}

export interface ResearchResultDefinitionsPreview {
  text: string;
  origin: "corpus" | "bloco";
  provisional?: boolean;
}

export interface ResearchResultFicha {
  conceitos?: Record<string, unknown>;
  versao?: string;
}

export interface ResearchResultReviews {
  scope: string;
  cards: number;
  redone: string[];
  pointed: string[];
  ms?: number;
  error?: string;
}

export interface ResearchResultMulti {
  mode: "each" | "relation";
  parts: string[];
}

export interface ResearchResultComposto {
  parts: string[];
  note: string;
}

export interface ResearchResultThesaurus {
  lookup: ThesaurusResult;
  expand: ExpandResult;
}

export interface ResearchResultLexicalZeroSources {
  indexId: string;
  label: string;
}

export interface ResearchResultLexicalFallback {
  kind: "together" | "together_prefix" | "any" | "apart";
  note: string;
  pieces: string[];
  corpusTotal: number | null;
}

export interface ResearchResultLexicalRareSynonyms {
  form: string;
  docs: number;
  reason?: string;
}

export interface ResearchResultLexicalRare {
  rare: boolean;
  paragraphs: number;
  all: number;
  synonyms?: ResearchResultLexicalRareSynonyms[];
  semanticRead?: number;
}

export interface ResearchResultLexicalFieldSynonyms {
  form: string;
  docs: number;
  reason?: string;
}

export interface ResearchResultLexicalFieldByLayer {
  familia?: Record<string, number>;
  sinonimos?: Record<string, number>;
}

export interface ResearchResultLexicalField {
  scope: "campo" | "literal";
  synonyms?: ResearchResultLexicalFieldSynonyms[];
  semanticRead?: number;
  forms?: string[];
  bySource?: Record<string, number>;
  /** Os parágrafos por obra de cada camada, somadas as formas: a família e os sinônimos (1.4.134). */
  byLayer?: ResearchResultLexicalFieldByLayer;
  /** Radical técnico validado pelo backend (ex.: «intermiss» para «Curso Intermissivo»). */
  rootDisplay?: string;
  /** As flexões do termo entre as formas lidas (1.4.131). */
  inflections?: string[];
}

export interface ResearchResultLexicalLiteralSources {
  indexId: string;
  label: string;
  total: number;
}

export interface ResearchResultLexicalLiteralZeroSources {
  indexId: string;
  label: string;
}

export interface ResearchResultLexicalLiteral {
  totalFound: number;
  sources: ResearchResultLexicalLiteralSources[];
  zeroSources?: ResearchResultLexicalLiteralZeroSources[];
}

export interface ResearchResultLexical {
  totalFound: number;
  sources: LexicalSource[];
  perSource: number;
  /** Obras selecionadas sem ocorrência do termo (o Panorama as mostra com 0). */
  zeroSources?: ResearchResultLexicalZeroSources[];
  ordering: string;
  query?: string;
  thesaurusForms?: string[];
  skipped?: boolean;
  /** A frase exata não ocorre: a consulta alternativa usada (termos juntos, com variações ou separados). */
  fallback?: ResearchResultLexicalFallback;
  /** Formas do Thesaurus (núcleo) cujos parágrafos o funil leu além da busca. */
  funnelForms?: string[];
  /** Camadas do léxico que o funil leu (familia, vizinhanca). */
  layerForms?: Record<string, string[]>;
  /** Parágrafos de cada termo nas obras lidas. */
  termCounts?: Record<string, number>;
  /** Termo raro nas obras lidas: os parágrafos dele (nelas e em todas), os sinônimos do corpus e os da semântica. */
  rare?: ResearchResultLexicalRare;
  /** O campo semântico (1.4.123): «campo» (a ideia) ou «literal»; os sinônimos lidos, os trechos da semântica que entraram e os parágrafos das formas além do termo em cada obra (somadas as formas). */
  field?: ResearchResultLexicalField;
  /** Os parágrafos que a base leu por outras formas (Thesaurus, sinônimos do corpus, busca semântica), por obra. */
  alsoRead?: LexicalSource[];
  /** Só semântica: a léxica correu sem lista, para a base canônica; aqui, a contagem literal por obra. */
  literal?: ResearchResultLexicalLiteral;
}

export interface ResearchResultStats {
  label: string;
  code: string;
  total: number;
  shown: number;
}

export interface ResearchResultSemanticQueryMeta {
  query: string;
  composedVector: boolean;
  contextSources: string[];
  minScore: number;
  calibrated?: boolean;
  dedupe: boolean;
}

export interface ResearchResultSemanticRagContext {
  disambiguatedQuery?: string;
  relatedTerms?: string[];
}

export interface ResearchResultSemantic {
  items: SemanticItem[];
  more?: SemanticItem[];
  candidates?: number;
  excludedLexical?: number;
  /** Trechos abaixo da nota mínima da IA. */
  discardedByAI?: number;
  glossaryContext?: "used" | "unavailable" | "fallback";
  queryMeta?: ResearchResultSemanticQueryMeta;
  error?: string;
  skipped?: boolean;
  ragContext?: ResearchResultSemanticRagContext;
}

export interface ResearchResultLlmAttempts {
  started: number;
  paid: number;
  failed: number;
  unknown: number;
}

export interface ResearchResultLlm {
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
  attempts?: ResearchResultLlmAttempts;
  /** As tentativas pagas que entraram no resumo (e as do grafo, somadas depois), para não contar duas vezes. */
  attemptIds?: string[];
  graphAttemptIds?: string[];
  /** Os totais da pesquisa: cache do prompt (lido, escrito, escrito com 12 h) e as buscas cobradas à parte. */
  cachedTokens?: number;
  cacheWriteTokens?: number;
  cacheWrite12hTokens?: number;
  webSearches?: number;
  fileSearches?: number;
  byModel?: Record<string, LlmTally>;
  /** Modelo de cada etapa (dossie, secao:<módulo>…). */
  stepModels?: Record<string, string>;
  /** Verso dos cards: as chamadas de cada etapa por conceito («conceito|etapa»), com modelos, esforços e tempo (1.4.121). */
  byCard?: Record<string, CardUsage>;
}

export interface ResearchResultCitationStats {
  removed: number;
  weak: number;
  supportChecked?: boolean;
}

export interface ResearchResultDecisionsByStage {
  cost: number;
  attempts: number;
  paidResponses: number;
  unavailable: number;
  refused: number;
}

export interface ResearchResultDecisions {
  calls: number;
  waitMs: number;
  maxMs: number;
  openaiMs: number;
  slow: number;
  questions?: number;
  cached?: number;
  attempts?: number;
  failedAttempts?: number;
  pending?: number;
  unavailable?: number;
  refused?: number;
  byStage?: Record<string, ResearchResultDecisionsByStage>;
}

/** A triagem do campo de um conceito: de onde vieram os sinônimos (porteira, triagem ou «sem triagem»), as formas deixadas fora da busca e quantas a IA julgou. (`from` é palavra reservada no Python: daí a forma funcional.) */
export interface ResearchResultConceptField {
  from: string;
  fora: string[];
  asked: number;
  error?: string;
}

export interface ResearchResult {
  provenance?: ResearchResultProvenance;
  scope?: ResearchResultScope;
  /** Consulta com vários conceitos: a triagem do campo de cada conceito. */
  conceptField?: Record<string, ResearchResultConceptField>;
  acepcoes?: Record<string, ResearchResultAcepcoes>;
  inventarios?: Record<string, TechniqueInventory>;
  inventariosHistorico?: Record<string, TechniqueInventory[]>;
  definitionsPreview?: Record<string, ResearchResultDefinitionsPreview>;
  /** ADR 0004, fases 4 e 5: os blocos de cada conceito e as sínteses dos cards. */
  blocos?: Record<string, Record<string, Bloco>>;
  /** A ficha do trecho de cada conceito (até a 1.5.052, `sombra`; o servidor migra na leitura, backend schema.py); a produção sob demanda dos blocos precisa dela. */
  ficha?: ResearchResultFicha;
  /** Esquema do result.json (2 = 1.6.000). */
  schema?: number;
  sinteses?: Record<string, Record<string, CardSintese>>;
  /** A conferência dos blocos de cada conceito (`conferencia.rodar`): sustentação, fronteira, repetição, portão e o que foi refeito; `sobDemanda` guarda a de cada produção depois da pesquisa. Registro: a tela não o lê. */
  conferencia?: Record<string, Record<string, unknown>>;
  /** A produção dos blocos de cada conceito (lotes, falhas, modelo, tempo e custo; `sobDemanda`, as feitas depois da pesquisa). Registro: a tela não o lê. */
  blocosProducao?: Record<string, Record<string, unknown>>;
  /** O registro de cada card (1.4.202): tempo, estado, conferências e, desde a 1.4.205, o veredito da revisão. */
  cardRuns?: Record<string, CardRun>;
  /** As revisões do Orquestrador (uma por conceito e uma da relação). */
  reviews?: ResearchResultReviews[];
  reading?: Reading;
  /** Base canônica: os trechos que a síntese e as seções sobre o conceito leram. */
  canon?: CanonBase;
  /** Taxonomia emergente da Base Canônica: grupos por afinidade semântica + Aportes Singulares. */
  taxonomia?: TaxonomiaResult;
  /** Artigo conscienciológico redigido e conferido sob demanda após a conclusão da pesquisa. */
  artigo?: ArtigoResult;
  /** 1.5.003: o Sentido que a pesquisa usou e quem o lê (card da Visão geral). */
  sense?: SenseInfo;
  /** Trechos citados [T#] em blocos, seções, relação e tabelas. */
  citations?: Citation[];
  multi?: ResearchResultMulti;
  parts?: PartResult[];
  relation?: RelationResult;
  focus?: FocusResult;
  /** Orquestrador: o que cada aba estudou (a tabela de regras e, com a leitura da consulta, o diretor de IA). */
  orchestration?: Orchestration;
  /** Aviso no lugar da compreensão quando não havia evidência para redigi-la. */
  aviso?: string;
  /** Expressão composta («Comunex de Paraprocedência»): de onde veio a definição. */
  composto?: ResearchResultComposto;
  verbetes?: SuggestedEntry[];
  verbetesMore?: SuggestedEntry[];
  pensatas?: SelectedThought[];
  pensatasMore?: SelectedThought[];
  thesaurus?: ResearchResultThesaurus;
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
  lexical?: ResearchResultLexical;
  stats?: ResearchResultStats[];
  semantic?: ResearchResultSemantic;
  docx?: string;
  llm?: ResearchResultLlm;
  /** Citações retiradas: número inexistente (removed) e trecho que não sustenta a frase (weak). */
  citationStats?: ResearchResultCitationStats;
  /** Chamadas à Decisions API: espera somada e maior (ms), tempo na OpenAI e quantas passaram de 4 s. */
  decisions?: ResearchResultDecisions;
}

export interface LlmTally {
  calls: number;
  cachedCalls: number;
  inputTokens: number;
  outputTokens: number;
  /** Parte da entrada lida do cache do prompt da OpenAI e a escrita nele (já contadas em inputTokens). */
  cachedTokens?: number;
  cacheWriteTokens?: number;
  /** Buscas na web e na file_search, cobradas à parte (1.5.050 em diante). */
  webSearches?: number;
  fileSearches?: number;
  /** A parte escrita no cache com retenção de 12 h (custa o dobro). */
  cacheWrite12hTokens?: number;
  /** US$ (pesquisas de 03/11/2026 em diante). */
  cost?: number;
}

export interface ThesaurusResultGroupsForms {
  form: string;
  docs: number;
  kind: ThesaurusKind;
  evidence?: number;
}

export interface ThesaurusResultGroups {
  kind: ThesaurusKind;
  forms: ThesaurusResultGroupsForms[];
}

export interface ThesaurusResultSuggestions {
  term: string;
  docs: number;
}

export interface ThesaurusResultMeta {
  built_at?: string;
  head_terms?: number;
  corpus_paragraphs?: number;
}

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
  groups?: ThesaurusResultGroups[];
  suggestions?: ThesaurusResultSuggestions[];
  meta?: ThesaurusResultMeta;
}

export interface ExpandForm {
  form: string;
  docs: number;
  on: boolean;
}

export interface ExpandLayer {
  kind: "exact" | "related" | ThesaurusKind;
  weight: number;
  default: boolean;
  forms: ExpandForm[];
}

export interface ExpandConceptDefinitionOpcao1 {
  context: string;
  source: string;
}

export interface ExpandConceptRelationsRelated {
  term: string;
  display: string;
  together: number;
  docs: number;
  lift: number;
  score: number;
}

export interface ExpandConceptRelations {
  paragraphs: number;
  capped: boolean;
  related: ExpandConceptRelationsRelated[];
}

export interface ExpandConcept {
  term: string;
  head: string;
  known: boolean;
  hiddenForms?: number;
  inScope?: number;
  layers: ExpandLayer[];
  definition?: ExpandConceptDefinitionOpcao1 | null;
  relations?: ExpandConceptRelations;
}

export interface ExpandResultMeta {
  built_at?: string;
  head_terms?: number;
  corpus_paragraphs?: number;
}

export interface ExpandResult {
  available: boolean;
  query?: string;
  type?: "phrase" | "question" | "relation" | "term";
  concepts?: ExpandConcept[];
  freeWords?: string[];
  scope?: string[];
  meta?: ExpandResultMeta;
}

/** Subdivisão interna de um grupo denso da Taxonomia. */
export interface TaxonomiaSubgrupo {
  titulo: string;
  descricao: string;
  items: string[];
}

/** Nota sintética de um trecho [T#] na Taxonomia: epígrafe + frase sintética. */
export interface TaxonomiaItemNote {
  epigrafe: string;
  sintese: string;
}

/** Grupo emergente da Taxonomia da Base Canônica. */
export interface TaxonomiaGrupo {
  id: string;
  titulo: string;
  criterio: string;
  sintese: string;
  items: string[];
  itemNotes?: Record<string, TaxonomiaItemNote>;
  subgrupos?: TaxonomiaSubgrupo[];
}

/** Trecho único ou raro preservado em «Aportes Singulares», com microrrótulo individual. */
export interface TaxonomiaSingular {
  id: string;
  rotulo: string;
  nota: string;
}

/** Resultado completo da aba Taxonomia (estratificação emergente da Base Canônica). */
export interface TaxonomiaResult {
  term: string;
  totalItems: number;
  criterioGeral?: string;
  grupos: TaxonomiaGrupo[];
  singulares: TaxonomiaSingular[];
  note?: string;
  error?: string;
  ms?: number;
  /** As conferências do card (cards.alerts). */
  alerts?: string[];
}

export type ArtigoExtensao = "conciso" | "padrao" | "aprofundado" | "completo";

export type ArtigoEnfoque = "teatico" | "teorico" | "paratecnologico" | "assistencial";

export type ArtigoCitacaoWord = "bibliografico" | "numerado";

export type ArtigoConferenciaEstado = "conferido" | "parcial" | "indisponivel";

/** Parágrafo de abertura do artigo no padrão da Definologia conscienciológica. */
export interface ArtigoDefinologia {
  texto: string;
  citacoes: string[];
}

/** Faixa complementar da abertura conscienciológica (Etimologia, Sinonimologia, Antonimologia). */
export interface ArtigoAberturaItem {
  rotulo: string;
  texto: string;
  citacoes: string[];
}

/** Item numerado de uma enumeração conscienciológica dentro de uma unidade da seção. */
export interface ArtigoEnumeracaoItem {
  titulo: string;
  texto: string;
  citacoes: string[];
}

/** Unidade do artigo iniciada por epígrafe-síntese: parágrafo curto de ideia central ou enumeração numerada. */
export interface ArtigoParagrafo {
  epigrafe: string;
  texto: string;
  citacoes: string[];
  /** Itens numerados quando a unidade é uma enumeração conscienciológica (`texto` é o enunciado). */
  enumeracao?: ArtigoEnumeracaoItem[];
}

/** Linha de um quadro sinótico ou comparativo do artigo. */
export interface ArtigoTabelaLinha {
  criterio: string;
  colunas: string[];
}

/** Quadro comparativo fundamentado nos trechos citados da pesquisa. */
export interface ArtigoTabela {
  titulo: string;
  cabecalhos: string[];
  linhas: ArtigoTabelaLinha[];
  citacoes: string[];
}

/** Seção temática numerada do artigo conscienciológico. */
export interface ArtigoSecao {
  subtitulo: string;
  paragrafos: ArtigoParagrafo[];
  /** Quadro comparativo opcional da seção (binômios, relações A × B ou contrapontos estruturados). */
  tabela?: ArtigoTabela;
}

/** Metadados bibliográficos determinísticos `(obra, capítulo, seção, página, autor, ano, texto)` de um `[T#]` citado. */
export interface ArtigoCitacaoBibliografia {
  id: string;
  obra: string;
  capitulo: string;
  secao: string;
  pagina: string;
  rotulo: string;
  autor?: string;
  ano?: string;
  texto?: string;
}

/** Nota discreta de apoio parcial, incerto ou conferência indisponível numa frase preservada. */
export interface ArtigoAvisoConferencia {
  secao: string;
  epigrafe: string;
  trecho: string;
  status: "parcial" | "incerto" | "indisponivel";
  citacoes: string[];
}

/** Parâmetros editoriais e de modelo usados na redação do artigo. */
export interface ArtigoParams {
  model: string;
  effort: string;
  extensao: ArtigoExtensao;
  enfoque: ArtigoEnfoque;
  especialidade: string;
  direcionamento: string;
  citacaoWord?: ArtigoCitacaoWord;
  incluirTrechosRef?: boolean;
}

/** Contagens, tempo e custo da geração do artigo. */
export interface ArtigoStats {
  secoes: number;
  paragrafos: number;
  palavras: number;
  trechosCitados: number;
  obrasCitadas: number;
  frasesCortadas: number;
  ms: number;
  custoUsd: number;
  geradoEm: string;
  enumeracoes?: number;
  itensEnumerados?: number;
  tabelas?: number;
  lotesRedacao?: number;
}

/** Artigo conscienciológico completo compilado e conferido a partir da pesquisa. */
export interface ArtigoResult {
  titulo: string;
  especialidade: string;
  binomio: boolean;
  definologia: ArtigoDefinologia;
  /** Faixas complementares logo após a Definologia (Etimologia, Sinonimologia, Antonimologia). */
  abertura?: ArtigoAberturaItem[];
  secoes: ArtigoSecao[];
  markdown: string;
  citacoes: string[];
  citacoesBibliografia: Record<string, ArtigoCitacaoBibliografia>;
  referencias: string[];
  estadoConferencia: ArtigoConferenciaEstado;
  avisosConferencia: ArtigoAvisoConferencia[];
  especialidadesDisponiveis: string[];
  params: ArtigoParams;
  stats: ArtigoStats;
}
