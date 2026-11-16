import type { CSSProperties } from "react";

/** "fontes": tom do card Fontes dos Ajustes, que inverte com o Style (azul no padrão, bege no azul). */
export type Tone = "clay" | "amber" | "sage" | "lav" | "rose" | "sky" | "teal" | "plum" | "indigo" | "olive" | "fontes";

export const SOURCE_TONES: Tone[] = ["sky", "sage", "lav", "amber", "rose", "teal", "plum", "indigo", "olive", "clay"];

export const MODULE_TONES: Record<string, Tone> = {
  definicao_editorial: "clay",
  etimologia: "amber",
  definicao_lexicografica: "olive",
  sinonimia: "sage",
  sinonimologia: "sage",
  analogias_campos: "lav",
  analogias_parafatos: "plum",
  analogias_atributos: "indigo",
  analogias_antagonicos: "rose",
  casuistica: "teal",
  autopesquisa: "sage",
  descritores: "amber",
  termos_associados: "indigo",
  desambiguacao: "rose",
  especialidades: "sky",
  traducao: "teal",
  cognatos: "plum",
};

/** Variáveis CSS do tom — use com classes que leem var(--tone-*) via style. */
export function toneVars(tone: Tone): CSSProperties {
  return {
    ["--tone" as string]: `var(--tone-${tone}-fg)`,
    ["--tone-bg" as string]: `var(--tone-${tone}-bg)`,
    ["--tone-bd" as string]: `var(--tone-${tone}-bd)`,
  };
}

/** Cor de cada conceito de uma consulta com vários (a mesma nas abas, nas tabelas e no grafo). */
export const CONCEPT_TONES: Tone[] = ["sky", "amber", "sage", "plum"];
export function conceptTone(index: number): Tone {
  return CONCEPT_TONES[index % CONCEPT_TONES.length];
}

export function sourceTone(index: number): Tone {
  return SOURCE_TONES[index % SOURCE_TONES.length];
}
