import type { Bloco, BlocoItem } from "./types";

/** 1.6.011: os eixos da aba Dimensões (1.6.012: um por rótulo, e os veículos). Cada eixo junta os
 *  itens de um ou mais blocos pelo rótulo que o catálogo pede neles (`catalogo._LIMITES`): uma leitura transversal, sem IA nova. Eixo novo entra aqui. */
export const DIMENSOES: { id: string; titulo: string; de: { bloco: string; rotulos: string[] }[] }[] = [
  // 1.6.012: um eixo por rótulo (separados «favorece» de «desenvolve», «impede» de «compromete»); só o «exige», que é
  // a mesma palavra na Atributologia e na Criteriologia, junta dois blocos
  { id: "exige", titulo: "Exige", de: [{ bloco: "atributologia", rotulos: ["exige"] }, { bloco: "criteriologia", rotulos: ["exige"] }] },
  { id: "mobiliza", titulo: "Mobiliza", de: [{ bloco: "atributologia", rotulos: ["mobiliza"] }] },
  { id: "favorece", titulo: "Favorece", de: [{ bloco: "criteriologia", rotulos: ["favorece"] }] },
  { id: "desenvolve", titulo: "Desenvolve", de: [{ bloco: "atributologia", rotulos: ["desenvolve"] }] },
  { id: "impede", titulo: "Impede", de: [{ bloco: "criteriologia", rotulos: ["impede"] }] },
  { id: "compromete", titulo: "Compromete", de: [{ bloco: "atributologia", rotulos: ["compromete"] }] },
  { id: "beneficios", titulo: "Benefícios", de: [{ bloco: "efeitologia", rotulos: ["beneficio"] }] },
  { id: "prejuizos", titulo: "Prejuízos", de: [{ bloco: "efeitologia", rotulos: ["prejuizo"] }] },
  { id: "neutros", titulo: "Efeitos neutros", de: [{ bloco: "efeitologia", rotulos: ["neutro"] }] },
  // os veículos da consciência (Holossomatologia)
  ...([["soma", "Soma"], ["energossoma", "Energossoma"], ["psicossoma", "Psicossoma"], ["mentalsoma", "Mentalsoma"],
    ["paracerebro", "Paracérebro"]] as const).map(([id, titulo]) => ({ id, titulo, de: [{ bloco: "holossomatologia", rotulos: [id] }] })),
  // natureza constitutiva (Caracterologia)
  { id: "qualificadores", titulo: "Qualificadores", de: [{ bloco: "caracterologia", rotulos: ["qualificador"] }] },
  { id: "funcoes", titulo: "Funções constitutivas", de: [{ bloco: "caracterologia", rotulos: ["funcao"] }] },
  // papel nas técnicas nomeadas (Técnicas da Conscienciologia)
  { id: "e_a_tecnica", titulo: "É a técnica", de: [{ bloco: "tecnicas_conscienciologia", rotulos: ["e a tecnica"] }] },
  { id: "finalidade_tecnica", titulo: "Finalidade da técnica", de: [{ bloco: "tecnicas_conscienciologia", rotulos: ["finalidade"] }] },
  { id: "etapa_tecnica", titulo: "Etapa ou componente", de: [{ bloco: "tecnicas_conscienciologia", rotulos: ["etapa ou componente"] }] },
  { id: "instrumento_tecnica", titulo: "Instrumento", de: [{ bloco: "tecnicas_conscienciologia", rotulos: ["instrumento"] }] },
  { id: "condicao_tecnica", titulo: "Condição de aplicação", de: [{ bloco: "tecnicas_conscienciologia", rotulos: ["condicao de aplicacao"] }] },
];

/** O rótulo comparável: minúsculo, sem acento nem aspas. */
export const normRotulo = (s?: string) =>
  (s ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[«»"'.]/g, "").trim().toLowerCase()
    .replace(/^(o|a|no|na)\s+/, "");  // «o soma», «no psicossoma»

export interface Dimensao { id: string; titulo: string; itens: { bloco: string; item: BlocoItem }[] }

/** Os eixos com algum item (os vazios saem), cada item com o bloco de onde veio. */
export function dimensoes(blocos?: Record<string, Bloco>): Dimensao[] {
  if (!blocos) return [];
  return DIMENSOES.map((d) => ({
    id: d.id, titulo: d.titulo,
    itens: d.de.flatMap(({ bloco, rotulos }) => (blocos[bloco]?.itens ?? [])
      .filter((it) => rotulos.includes(normRotulo(it.rotulo))).map((item) => ({ bloco, item }))),
  })).filter((d) => d.itens.length);
}

/** O número da aba: os itens reunidos (ou nada). */
export const dimensoesCount = (blocos?: Record<string, Bloco>) =>
  dimensoes(blocos).reduce((n, d) => n + d.itens.length, 0) || undefined;
