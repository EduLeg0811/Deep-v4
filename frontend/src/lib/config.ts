import { foldChars } from "./text";

/** Tela inicial: false = só a saudação e a caixa de entrada (visual limpo); true = também mostra
 *  o resumo dos ajustes, as sugestões de termos e os três cartões explicativos abaixo da caixa. */
export const SHOW_HOME_EXTRAS = false;

/** Valor de `settings.sources` para "nenhuma obra": o backend lê lista vazia como "todas", então a
 *  seleção vazia é marcada com este valor, e a pesquisa fica bloqueada até escolher alguma obra. */
export const NO_SOURCES = "__none__";
export const ENCYCLOPEDIAS: readonly string[] = ["ecwv", "ec-all"];

export function exclusiveEncyclopedia(ids: string[], preferred?: string): string[] {
  const chosen = preferred && ENCYCLOPEDIAS.includes(preferred) && ids.includes(preferred)
    ? preferred
    : ENCYCLOPEDIAS.find((id) => ids.includes(id));
  return ids.filter((id) => !ENCYCLOPEDIAS.includes(id) || id === chosen);
}

const SELECT_ALL_EXCLUDED_IDS = new Set([
  "mini-arlindo", "mini-edu", "proj1986", "pc1981", "quest", "quest-tab-ord", "zf", "entrevistas-zefiro",
  "glossary-en", "glossary-pt",
]);

/** Obras que o modo Básico dos Ajustes não oferece (trecho do rótulo, sem acento/caixa: cobre Minitertúlias e
 *  Questões das Minitertúlias). */
const BASIC_HIDDEN_SOURCES = ["minitertulia", "projeciologia (1986)", "zefiro"];

const isBasicHidden = (label: string) => BASIC_HIDDEN_SOURCES.some((h) => foldChars(label).includes(h));

/** IDs marcados pelo botão "Todas" no card Fontes: todas as obras visíveis, exceto as Minitertúlias, as primeiras
 *  edições (Projeciologia 1986, Projeções da Consciência 1981), as Questões, o Zéfiro e os glossários. A
 *  introdução do Léxico entra. */
export function defaultAllSourceIds<T extends MenuSource>(visible: T[], selected: string[] = []): string[] {
  return exclusiveEncyclopedia(visible
    .filter((s) => !SELECT_ALL_EXCLUDED_IDS.has(s.indexId) && !isBasicHidden(s.label))
    .map((s) => s.indexId), selected.find((id) => ENCYCLOPEDIAS.includes(id)));
}

type MenuSource = { label: string; indexId: string };

/** As obras que o menu de Ajustes mostra no modo dado (Avançado: todas). */
export function menuSources<T extends MenuSource>(all: T[], advanced: boolean): T[] {
  return all.filter((s) => advanced || !isBasicHidden(s.label));
}

/** Chave do modo dos Ajustes (Básico/Avançado) no navegador. */
export const SETTINGS_MODE_KEY = "dr.settingsMode";
