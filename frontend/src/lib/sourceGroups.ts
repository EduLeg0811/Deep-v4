import type { SourceOption } from "./types";
import { ENCYCLOPEDIAS, exclusiveEncyclopedia } from "./config";

const SOURCE_GROUPS = [
  ["Tratados", ["projeciologia", "book-700-exp", "hsp", "hsr", "dac", "lo-tab", "lo-intro"]],
  ["Manuais", ["ccg", "tea", "dupla", "prox", "tnp", "tc"]],
  ["Introdutórios", ["ne", "oque", "pc"]],
  ["Redação", ["mr", "mmt", "mmt-minidicionario"]],
  ["Glossários", ["dicionario-de-neologismos", "glossary-en", "glossary-pt"]],
  ["Extras", ["zf"]],
  ["Edições Primeiras", ["proj1986", "pc1981"]],
  ["Enciclopédia", ENCYCLOPEDIAS],
  ["Listas", ["pillars", "listas-conscienciologia"]],
  ["Tertúlias", ["anotacoes-verbetes-edu", "blog-tertulias", "transcricoes-tertulias"]],
  ["Minitertúlia", ["mini-arlindo", "mini-edu", "quest", "quest-tab-ord", "circulo-mentalsomatico", "paraelencologia"]],
  ["Cursos & Transcrições", ["curso-evoluciologos", "entrevistas-zefiro"]],
] as const;

export function groupSources(sources: SourceOption[]) {
  const remaining = new Map(sources.map((source) => [source.indexId, source]));
  const groups: { label: string; works: SourceOption[] }[] = SOURCE_GROUPS.map(([label, ids]) => {
    const works: SourceOption[] = [];
    for (const id of ids) {
      const source = remaining.get(id);
      if (source) works.push(source);
      remaining.delete(id);
    }
    return { label, works };
  }).filter(({ works }) => works.length > 0);
  if (remaining.size) {
    groups.push({
      label: "Outras obras",
      works: [...remaining.values()].sort((a, b) => a.label.localeCompare(b.label, "pt")),
    });
  }
  return groups;
}

export function toggleSourceSelection(selected: string[], ids: string[]): string[] {
  if (ids.every((id) => selected.includes(id))) return selected.filter((id) => !ids.includes(id));
  return exclusiveEncyclopedia([...new Set([...selected, ...ids])],
    ids.length === 1 ? ids[0] : selected.find((id) => ENCYCLOPEDIAS.includes(id)));
}
