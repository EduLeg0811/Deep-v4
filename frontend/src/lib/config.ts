import { foldChars } from "./text";
import type { EncMode } from "./types";

/** Tela inicial: false = só a saudação e a caixa de entrada (visual limpo); true = também mostra
 *  o resumo dos ajustes, as sugestões de termos e os três cartões explicativos abaixo da caixa. */
export const SHOW_HOME_EXTRAS = false;

/** Valor de `settings.sources` para "nenhuma obra": o backend lê lista vazia como "todas", então a
 *  seleção vazia é marcada com este valor, e a pesquisa fica bloqueada até escolher alguma obra. */
export const NO_SOURCES = "__none__";

const SELECT_ALL_EXCLUDED_IDS = new Set(["mini_arlindo", "proj1986", "quest", "zefiro"]);

/** Obras que o modo Básico dos Ajustes não oferece (trecho do rótulo, sem acento/caixa: cobre Minitertúlias e
 *  Questões das Minitertúlias). */
const BASIC_HIDDEN_SOURCES = ["minitertulia", "projeciologia (1986)", "zefiro"];

const isBasicHidden = (label: string) => BASIC_HIDDEN_SOURCES.some((h) => foldChars(label).includes(h));

/** IDs marcados pelo botão "Todas" no card Fontes: todas as obras visíveis, exceto Minitertúlias (Arlindo),
 *  Projeciologia (1986), Questões das Minitertúlias e Zéfiro. */
export function defaultAllSourceIds<T extends MenuSource>(visible: T[]): string[] {
  return visible
    .filter((s) => !SELECT_ALL_EXCLUDED_IDS.has(s.indexId) && !isBasicHidden(s.label))
    .map((s) => s.indexId);
}

/** Seção «Autores» do card Fontes: qual das três Enciclopédias o menu mostra (a completa soma as outras duas). */
export const ENC_INDEX: Record<EncMode, string> = { wv: "ec_wv", authors: "ec_authors", all: "ec" };
const ENC_IDS = Object.values(ENC_INDEX);

/** As Enciclopédias que a seção «Autores» oculta no modo dado. */
export function hiddenEnc(mode: EncMode = "all"): string[] {
  return ENC_IDS.filter((id) => id !== ENC_INDEX[mode]);
}

type MenuSource = { label: string; indexId: string };

/** Uma Enciclopédia só entre as obras marcadas (a completa soma as outras duas): fica a da posição de «Autores»,
 *  no lugar da primeira; seleções salvas antes da 1.4.70 podiam ter as três. */
export function oneEncyclopedia(ids: string[], mode: EncMode = "all"): string[] {
  if (ids.filter((id) => ENC_IDS.includes(id)).length <= 1) return ids;
  const out: string[] = [];
  for (const id of ids) {
    if (!ENC_IDS.includes(id)) out.push(id);
    else if (!out.includes(ENC_INDEX[mode])) out.push(ENC_INDEX[mode]);
  }
  return out;
}

/** As obras que o menu de Ajustes mostra no modo dado (Avançado: todas), com uma Enciclopédia só. */
export function menuSources<T extends MenuSource>(all: T[], advanced: boolean, enc: EncMode = "all"): T[] {
  const hidden = hiddenEnc(enc);
  return all.filter((s) => !hidden.includes(s.indexId) && (advanced || !isBasicHidden(s.label)));
}

/** Rótulos curtos das obras no card Fontes (chave: rótulo sem acento/caixa); o nome completo fica no tooltip.
 *  «da Conscienciologia» sobra num corpus todo conscienciológico, e cortado não distinguia as três Enciclopédias. */
const SHORT_SOURCE_LABELS: Record<string, string> = {
  "200 teaticas da conscienciologia": "200 Teáticas",
  "700 experimentos da conscienciologia": "700 Experimentos",
  "dicionario de argumentos da conscienciologia": "Dicionário de Argumentos",
  "enciclopedia da conscienciologia": "Enciclopédia - Todos",
  "enciclopedia da conscienciologia — demais autores": "Enciclopédia - Autores",
  "enciclopedia da conscienciologia — waldo vieira": "Enciclopédia WV",
};

export function shortSourceLabel(label: string): string {
  return SHORT_SOURCE_LABELS[foldChars(label).trim()] ?? label;
}

/** Chave do modo dos Ajustes (Básico/Avançado) no navegador. */
export const SETTINGS_MODE_KEY = "dr.settingsMode";
