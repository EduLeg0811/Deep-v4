import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CORPUS_SETTINGS } from "../lib/settings";
import type { Research, Settings } from "../lib/types";
import { Results } from "./Results";

const definition = {
  text: "A proéxis é a programação existencial.",
  source: "Enciclopédia da Conscienciologia",
  citation: "Waldo Vieira · Enciclopédia da Conscienciologia · p. 18",
};

function renderCorpus(searchType: Settings["searchType"], glossaryUsed = false) {
  const research: Research = {
    id: "busca-corpus",
    term: "proéxis",
    query: "proéxis",
    status: "done",
    createdAt: "2026-11-21T09:00:00-03:00",
    finishedAt: "2026-11-21T09:00:01-03:00",
    error: null,
    version: 1,
    settings: { ...CORPUS_SETTINGS, searchType },
    steps: [],
    result: {
      modules: {},
      glossary: {
        found: true,
        matchedTerm: "proéxis",
        context: definition.text,
        source: definition.source,
        primary: definition,
        relatedTerms: [],
      },
      citations: [{ id: "T1", source: definition.source, title: "Proéxis", text: definition.text }],
      semantic: glossaryUsed ? { items: [], glossaryContext: "used" } : undefined,
    },
  };
  return renderToStaticMarkup(<Results research={research} />);
}

describe("Definição do glossário na Busca Corpus", () => {
  it("mostra o card padrão com a fonte e um pill clicável na aba Semântica", () => {
    const html = renderCorpus("semantic");
    expect(html).toContain("Definição do glossário");
    expect(html).toContain(definition.text);
    expect(html).toContain(definition.citation);
    expect(html).toMatch(/<button[^>]*data-cite="T1"/);
  });

  it("omite o card da aba Léxica, inclusive quando a busca também é semântica", () => {
    for (const searchType of ["lexical", "hybrid"] as const) {
      expect(renderCorpus(searchType)).not.toContain("Definição do glossário");
    }
  });

  it("informa no card quando a definição influenciou a busca vetorial", () => {
    expect(renderCorpus("semantic", true)).toContain("Usada na busca vetorial");
    expect(renderCorpus("semantic")).not.toContain("Usada na busca vetorial");
  });

  it("usa textos coerentes sem mencionar filtro da IA na aba Semântica e exibe barra de refinamento e promoção", () => {
    const research: Research = {
      id: "busca-corpus-ui",
      term: "proéxis",
      query: "proéxis",
      status: "done",
      createdAt: "2026-11-21T09:00:00-03:00",
      finishedAt: "2026-11-21T09:00:01-03:00",
      error: null,
      version: 1,
      settings: { ...CORPUS_SETTINGS, searchType: "semantic" },
      steps: [],
      result: { modules: {}, semantic: { items: [] } },
    };
    const html = renderToStaticMarkup(
      <Results
        research={research}
        onRefineCorpus={() => undefined}
        onDeepResearch={() => undefined}
        onOpenSettings={() => undefined}
      />,
    );
    expect(html).toContain("semelhança vetorial");
    expect(html).not.toContain("filtrados pela IA");
    expect(html).toContain("Aprofundar no Deep Research");
    expect(html).toContain("Exportar Word / MEGACONS");
    expect(html).toContain("Refinar busca no corpus");
    expect(html).toContain("Refazer a Busca");
  });
});
