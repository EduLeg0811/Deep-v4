import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { groupSources, toggleSourceSelection } from "../lib/sourceGroups";
import { SourceGroups } from "./SourceGroups";

const ids = ["ecwv", "ec-all", "quest-tab-ord", "quest", "lo-intro", "lo-tab", "proj1986", "projeciologia", "nova"];
const sources = ids.map((indexId) => ({ indexId, code: indexId, label: `Nome de ${indexId}`, records: 15 }));

describe("blocos de Fontes", () => {
  it("mantém a ordem da lista e oferece as obras do catálogo ainda sem bloco", () => {
    expect(groupSources(sources).map(({ label, works }) => [label, works.map((source) => source.indexId)])).toEqual([
      ["Tratados", ["projeciologia", "lo-tab", "lo-intro"]],
      ["Edições Primeiras", ["proj1986"]],
      ["Enciclopédia", ["ecwv", "ec-all"]],
      ["Minitertúlia", ["quest", "quest-tab-ord"]],
      ["Outras obras", ["nova"]],
    ]);
  });

  it("completa um bloco parcial e desmarca o bloco completo mantendo outras obras", () => {
    const partial = ["ecwv", "lo-tab"];
    const full = toggleSourceSelection(partial, ["lo-tab", "lo-intro"]);
    expect(full).toEqual(["ecwv", "lo-tab", "lo-intro"]);
    expect(toggleSourceSelection(full, ["lo-tab", "lo-intro"])).toEqual(["ecwv"]);
    expect(toggleSourceSelection(full, ["lo-tab"])).toEqual(["ecwv", "lo-intro"]);
    expect(toggleSourceSelection([], ["ecwv"])).toEqual(["ecwv"]);
  });

  it("seleciona as fontes da Enciclopédia individualmente ou pelo bloco", () => {
    const both = ["ecwv", "ec-all"];
    expect(toggleSourceSelection([], ["ec-all"])).toEqual(["ec-all"]);
    expect(toggleSourceSelection(["ecwv"], ["ec-all"])).toEqual(both);
    expect(toggleSourceSelection(["ec-all"], ["ecwv"])).toEqual(["ec-all", "ecwv"]);
    expect(toggleSourceSelection(both, ["ecwv"])).toEqual(["ec-all"]);
    expect(toggleSourceSelection(both, ["ec-all"])).toEqual(["ecwv"]);
    expect(toggleSourceSelection(["lo-tab"], both)).toEqual(["lo-tab", ...both]);
    expect(toggleSourceSelection(["lo-tab", "ecwv"], both)).toEqual(["lo-tab", ...both]);
    expect(toggleSourceSelection(["lo-tab", ...both], both)).toEqual(["lo-tab"]);
  });

  it("usa os nomes padronizados da Enciclopédia no seletor e conserva os apelidos", () => {
    const full = renderToStaticMarkup(<SourceGroups sources={sources} selected={[]} fullNames onChange={() => {}} />);
    expect(full).toContain(">Enciclopédia - Autores<");
    expect(full).toContain(">Enciclopédia - WV<");
    const short = renderToStaticMarkup(<SourceGroups sources={sources} selected={[]} fullNames={false} onChange={() => {}} />);
    expect(short).toContain(">EC-ALL<");
    expect(short).toContain(">EC-WV<");
    expect(short).toContain('title="Enciclopédia - Autores · 15 trechos"');
    expect(short).toContain('title="Enciclopédia - WV · 15 trechos"');
  });

  it("começa com os blocos recolhidos e mantém disponíveis o contador e a seleção do bloco", () => {
    const html = renderToStaticMarkup(<SourceGroups sources={sources} selected={["lo-tab", "ecwv"]} fullNames={false} onChange={() => {}} />);
    expect(html).toContain('role="checkbox" aria-checked="mixed" aria-label="Selecionar obras de Tratados"');
    expect(html).toContain('role="checkbox" aria-checked="mixed" aria-label="Selecionar obras de Enciclopédia"');
    expect(html).toContain('aria-label="1 de 2 obras selecionadas"');
    const both = renderToStaticMarkup(<SourceGroups sources={sources} selected={["ecwv", "ec-all"]} fullNames={false} onChange={() => {}} />);
    expect(both).toContain('role="checkbox" aria-checked="true" aria-label="Selecionar obras de Enciclopédia"');
    expect(both).toContain('aria-label="2 de 2 obras selecionadas"');
    expect(html).not.toContain('aria-expanded="true"');
    expect(html).toContain('aria-expanded="false" aria-controls=');
    expect(html).toContain('aria-label="1 de 3 obras selecionadas"');
    expect(html).toMatch(/<div id="[^"]+" hidden=""[^>]*><button[^>]+aria-pressed="false"/u);
    expect(html).toContain('aria-pressed="true" title="Nome de lo-tab · 15 trechos"');
    expect(html).toContain(">LO-tab<");
    const full = renderToStaticMarkup(<SourceGroups sources={sources} selected={[]} fullNames onChange={() => {}} />);
    expect(full).toContain(">Nome de lo-tab<");
  });
});
