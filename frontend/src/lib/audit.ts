/** Verso dos cards (auditoria): de onde vieram os trechos, a seleção feita, o resumo do pedido à LLM, o modelo, o
 *  esforço, o tempo e os Ajustes que pesaram. Os resumos são fixos (escritos a partir dos prompts do backend): só os
 *  números da pesquisa entram ao vivo. */
import { createContext } from "react";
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
  /** O verso de um card pela chave dele (mod:<módulo>, dossie:<seção>, foco…); null: o card não vira. */
  get: (key: string) => CardAudit | null;
  researchId: string;
  settings: Settings;
  /** result.cardRuns: as conferências e o veredito da revisão de cada card. */
  cardRuns?: Record<string, CardRun>;
  /** result.llm.byCard (pesquisas anteriores à 1.4.121 não têm). */
  byCard?: Record<string, CardUsage>;
  /** result.llm.stepModels: o modelo de cada etapa nas pesquisas antigas. */
  stepModels?: Record<string, string>;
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
  orchestratorReview: "Revisão do Orquestrador",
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
  sistModel: "Modelo da sistematização",
  sistEffort: "Esforço da sistematização",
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
  dossie: ["compModel", "compEffort", "compItems", ...BASE],
  relation: ["reasoningModel", "dossieEffort", "aiCanon", "aiCanonCut", "llmCache"],
  tables: ["comparisonTables", "reasoningModel", "dossieEffort", "llmCache"],
  sist: ["sistModel", "sistEffort", ...BASE],
  lexical: ["searchType", "lexicalMatch", "lexicalPerSource"],
  semantic: ["searchType", "semanticMinScore", "aiCanonCut"],
  canon: ["aiPool", "aiTotal", ...BASE, "glossaryMode"],
} satisfies Record<string, (keyof Settings)[]>;

/** Resumo fixo do pedido de cada card (seções: a chave do módulo). */
export const PROMPT_SUMMARY: Record<string, string> = {
  definicao_lexicografica: "Redige o verbete de dicionário do termo, do ponto de vista só linguístico (classe, acepções, uso), como num dicionário geral da língua; não lê o corpus.",
  etimologia: "Explica a origem, a formação e as raízes do termo, do ponto de vista só linguístico; não lê o corpus.",
  sinonimia: "Lista até 10 sinônimos do termo no sentido da língua geral; não lê o corpus.",
  traducao: "Traduz o termo, no sentido usual da língua, para os idiomas da lista (com a transliteração no chinês, no grego e no sânscrito); não lê o corpus.",
  cognatos: "Lista somente os cognatos reais e relevantes ao foco da pesquisa (até 10, sem forçar derivados artificiais); não lê o corpus.",
  sinonimologia: "Lista até 10 sinônimos diretos do termo no sentido técnico que ele tem no corpus, sustentados pela base [T#].",
  casuistica: "Extrai os exemplos concretos, fatos históricos, casos práticos intrafísicos e ilustrações da vivência do conceito a partir da base temática, sustentados por [T#].",
  autopesquisa: "Extrai as perguntas norteadoras de autopesquisa, critérios diagnósticos e parâmetros conscienciométricos associados ao conceito na base temática, sustentados por [T#].",
  descritores: "Extrai os descritores conceituais do termo (epítetos técnicos, sintagmas qualificadores, predicados definicionais curtos e fórmulas caracterizadoras) a partir da base temática selecionada via Decisions API, auditados no pós-filtro e sustentados por [T#].",
  analogias: "Um bloco da constelação analógica (Especialidades Conscienciológicas, Parafatos, Atributos e Posturas, Antagônicos): lista os itens do bloco, do mais ao menos relevante, sustentados pela base temática dele [T#]; depois, sai o item que repete um bloco anterior.",
  desambiguacao: "Nota técnica de desambiguação: as acepções do termo, os termos com que se confunde e a diferença de cada um, e o critério prático de distinção, com citações [T#].",
  especialidades: "Relações interdisciplinares (2 etapas): curadoria dinâmica de áreas por afinidade (tendo a Conscienciologia como âncora [T#]) seguida de pesquisa paralela por área com busca web, trazendo conceitos análogos, aproximações/distinções, autores, obras (título e ano) e citações ipsis litteris verificadas.",
  termos_associados: "Dos 50 candidatos de maior nota (frequência junto ao conceito × especificidade), escolhe até 20 e descreve cada um em relação ao conceito.",
  dossie: "Dossiê (a visão ampla do conceito): lê todos os trechos da base, identifica o sentido técnico do termo no corpus e redige as seções (definição nuclear, características, contextos, relações) só com o que os trechos sustentam [T#], priorizando as definições literais. O aprofundamento por tipo (atributos, parafatos, distinções, opostos) fica nos cards especializados.",
  relacao: "Descreve a relação entre os conceitos pelos trechos em que aparecem juntos e pelos de cada um: como se articulam (decorre, condiciona, complementa, opõe…), a definição da relação e os pontos de contato [T#]; sem trecho comum, a relação é inferida e dita como tal.",
  tabelas: "Coteja os conceitos em 3 a 5 tabelas comparativas (natureza, características, contextos…), só com a compreensão de cada conceito e os trechos da relação, citando [T#] em cada célula.",
  foco: "Responde ao foco da pesquisa (área, contexto ou pergunta): uma síntese e uma resposta por pergunta, só com os trechos; pergunta sem base recebe «Os trechos não respondem a esta pergunta».",
  orquestrador: "O diretor (IA) lê a consulta e a tabela de regras e decide o que cada aba estuda: os termos, o objetivo, as perguntas e as lentes dos blocos.",
  sistema: "Sistematização em etapas: um roteiro das seções para o tema, cada seção redigida com os trechos da base que lhe cabem e a remissiologia (verbetes e pensatas a consultar, da base de entrada).",
};

export const fmtMs = (ms: number) => ms >= 1000 ? `${(ms / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s` : `${ms} ms`;
