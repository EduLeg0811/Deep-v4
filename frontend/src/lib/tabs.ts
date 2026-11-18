/** Ajuste «Abas» (1.5.039; antes «Aba em foco»): as abas produzidas na pesquisa. As essenciais saem sempre (mostram o
 *  que a pesquisa calcula de qualquer jeito); as outras, só marcadas. Espelha backend `cards.ABAS_SEMPRE`/`ABAS_ESCOLHA`. */
import type { Settings } from "./types";

export type ChoiceTab = "dossie" | "mapa" | "caderno" | "aprof" | "inter" | "sist" | "neo" | "cosmo" | "verbetes" | "pensatas" | "grafo" | "blocos";

export const ESSENTIAL_TABS: { id: string; label: string }[] = [
  { id: "geral", label: "Visão geral" }, { id: "lexica", label: "Busca léxica" }, { id: "lexexp", label: "Léxica expandida" },
  { id: "semantica", label: "Busca semântica" }, { id: "base", label: "Canônica" }, { id: "thesaurus", label: "Thesaurus" },
  { id: "familia", label: "Família Léxica" }, { id: "relatorio", label: "Relatório" },
];

export const CHOICE_TABS: { id: ChoiceTab; label: string; hint: string }[] = [
  { id: "dossie", label: "Dossiê", hint: "Definição Nuclear e seções (uma chamada à IA)" },
  { id: "mapa", label: "Mapa", hint: "mapa didático, com os dados da pesquisa (sem IA)" },
  { id: "caderno", label: "Caderno", hint: "o Word no fim da pesquisa; desligado, sai sob demanda na aba" },
  { id: "aprof", label: "Compreensão", hint: "Definologia, Atributos, Parafatos, Casuística, Desambiguação" },
  { id: "inter", label: "Interrelações", hint: "Campos e Especialidades (com busca na internet)" },
  { id: "sist", label: "Sistematização", hint: "a leitura da canônica inteira" },
  { id: "neo", label: "Neologia", hint: "o termo no corpus: definições, cronologia, derivados, sinonimologia" },
  { id: "cosmo", label: "Terminologia", hint: "definição lexicográfica, etimologia, tradução, cognatos" },
  { id: "verbetes", label: "Verbetes", hint: "vitrine de verbetes sugeridos" },
  { id: "pensatas", label: "Pensatas", hint: "vitrine de pensatas" },
  { id: "grafo", label: "Grafos", hint: "grafo relacional em segundo plano" },
  { id: "blocos", label: "Compreensão (blocos)", hint: "os cards montados dos blocos; substitui os cards de conteúdo da Compreensão e a Sistematização" },
];

export const DEFAULT_TABS: ChoiceTab[] = ["dossie", "mapa", "caderno"];
export const ALL_TABS: ChoiceTab[] = CHOICE_TABS.map((t) => t.id);

/** As abas marcadas de uma pesquisa (as antigas: sem `tabs`, vale o «Aba em foco»; vazio = todas). */
export function tabsOf(s: Pick<Settings, "tabs" | "focusTab">): ChoiceTab[] {
  if (s.tabs) return s.tabs;
  return s.focusTab ? [s.focusTab] : ALL_TABS;
}

/** A aba saiu nesta pesquisa (as essenciais e as fora da escolha, sempre). */
export function tabOn(id: string, s: Pick<Settings, "tabs" | "focusTab">): boolean {
  return !(ALL_TABS as string[]).includes(id) || tabsOf(s).includes(id as ChoiceTab);
}
