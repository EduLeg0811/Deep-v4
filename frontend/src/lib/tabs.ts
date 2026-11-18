/** Ajuste «Abas» (1.5.039; antes «Aba em foco»): as abas produzidas na pesquisa. As essenciais saem sempre (mostram o
 *  que a pesquisa calcula de qualquer jeito, e a Compreensão, os blocos); as outras, só marcadas. Espelha backend
 *  `cards.ABAS_SEMPRE`/`ABAS_ESCOLHA`. 1.6.000 (ADR 0005): saíram as abas Dossiê, Sistematização e «Compreensão
 *  (blocos)»; a Compreensão é a dos blocos, e as Interrelações saem com o Ajuste das Relações Interdisciplinares. */
import type { Settings } from "./types";

export type ChoiceTab = "mapa" | "caderno" | "neo" | "terminologia" | "verbetes" | "pensatas" | "grafo";

export const ESSENTIAL_TABS: { id: string; label: string }[] = [
  { id: "geral", label: "Visão geral" }, { id: "compreensao", label: "Compreensão" }, { id: "lexica", label: "Busca léxica" },
  { id: "expandida", label: "Léxica expandida" },
  { id: "semantica", label: "Busca semântica" }, { id: "base", label: "Canônica" }, { id: "thesaurus", label: "Thesaurus" },
  { id: "familia", label: "Família Léxica" }, { id: "relatorio", label: "Relatório" },
];

export const CHOICE_TABS: { id: ChoiceTab; label: string; hint: string }[] = [
  { id: "mapa", label: "Mapa", hint: "mapa didático, com os dados da pesquisa (sem IA)" },
  { id: "caderno", label: "Caderno", hint: "o Word no fim da pesquisa; desligado, sai sob demanda na aba" },
  { id: "neo", label: "Neologia", hint: "o termo no corpus: definições, cronologia, derivados, sinonimologia" },
  { id: "terminologia", label: "Terminologia", hint: "definição lexicográfica, etimologia, tradução, cognatos" },
  { id: "verbetes", label: "Verbetes", hint: "vitrine de verbetes sugeridos" },
  { id: "pensatas", label: "Pensatas", hint: "vitrine de pensatas" },
  { id: "grafo", label: "Grafos", hint: "grafo relacional em segundo plano" },
];

/** Os cards da aba Compreensão que se escolhem nos Ajustes (backend arranjos.CARDS, menos os
 *  de língua e apoio, que só mostram o que as abas Terminologia, Neologia, Verbetes e Pensatas trazem). O Dossiê sai
 *  sempre: a definição nuclear dele é a lente dos outros. Conferido por backend/tests/test_settings_contract.py. */
export const BLOCO_CARDS: { id: string; label: string; hint: string; fixed?: boolean }[] = [
  { id: "sintese", label: "Síntese", hint: "Definologia, Caracterologia, Relações e a síntese", fixed: true },
  { id: "tipos_limites", label: "Tipos e limites", hint: "Taxologia, Desambiguação, Antonimologia" },
  { id: "funcionamento", label: "Como funciona", hint: "Criteriologia, Efeitologia" },
  { id: "manifestacao", label: "Manifestação", hint: "Holossomatologia, Parafatologia" },
  { id: "consciencia", label: "A consciência", hint: "Atributologia" },
  { id: "pratica", label: "Prática", hint: "Paratecnologia, Exemplologia, Autopesquisa" },
  { id: "valores", label: "Valores", hint: "Terapeuticologia, Cosmoeticologia, Interassistenciologia" },
  { id: "campos_blocos", label: "Campos", hint: "os campos do conceito; as áreas externas vêm da aba Interrelações" },
];

/** Os ids de aba de antes da 1.6.003 (ajustes guardados, links antigos): o id de hoje. Espelha backend
 *  `cards.ABAS_ANTIGAS`. */
export const OLD_TAB_IDS: Record<string, string> = {
  aprof: "compreensao", inter: "interrelacoes", cosmo: "terminologia", lexexp: "expandida",
};

export const DEFAULT_TABS: ChoiceTab[] = ["mapa", "caderno"];
export const ALL_TABS: ChoiceTab[] = CHOICE_TABS.map((t) => t.id);

/** As abas marcadas de uma pesquisa (as antigas: sem `tabs`, vale o «Aba em foco»; vazio = todas), só as que
 *  existem hoje (as pesquisas antigas guardam também «dossie», «aprof», «inter», «sist» e «blocos»). */
export function tabsOf(s: Pick<Settings, "tabs" | "focusTab">): ChoiceTab[] {
  const known = (xs: readonly string[]) => ALL_TABS.filter((t) => xs.includes(t));
  if (s.tabs) return known(s.tabs as string[]);
  return s.focusTab ? known([s.focusTab]) : ALL_TABS;
}

/** A aba saiu nesta pesquisa (as essenciais e as fora da escolha, sempre). */
export function tabOn(id: string, s: Pick<Settings, "tabs" | "focusTab">): boolean {
  return !(ALL_TABS as string[]).includes(id) || tabsOf(s).includes(id as ChoiceTab);
}
