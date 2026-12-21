import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CORPUS_SETTINGS } from "../lib/settings";
import type { Research, Settings } from "../lib/types";
import { Results } from "./Results";
import { SourceBlock } from "./results/lexical";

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

  it("usa textos coerentes sem mencionar filtro da IA na aba Semântica e omite barra de refinamento e botões do topo", () => {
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
        onOpenSettings={() => undefined}
      />,
    );
    expect(html).toContain("semelhança vetorial");
    expect(html).not.toContain("filtrados pela IA");
    expect(html).not.toContain("Aprofundar no Deep Research");
    expect(html).not.toContain("Exportar Word / MEGACONS");
    expect(html).not.toContain("Refinar busca no corpus");
    expect(html).not.toContain("Refazer a Busca");
  });

  it("abre inicialmente na sub-aba Léxica na busca híbrida, recolhe obras vazias no Panorama, mostra enunciado/continuidade e oculta relevância zero", () => {
    const research: Research = {
      id: "busca-corpus-lex",
      term: "proéxis",
      query: "proéxis",
      status: "done",
      createdAt: "2026-11-21T09:00:00-03:00",
      finishedAt: "2026-11-21T09:00:01-03:00",
      error: null,
      version: 1,
      settings: { ...CORPUS_SETTINGS, searchType: "hybrid" },
      steps: [],
      result: {
        modules: {},
        lexical: {
          totalFound: 2,
          perSource: 10,
          ordering: "bm25",
          zeroSources: [
            { indexId: "dac", label: "Dicionário de Argumentos" },
            { indexId: "lo", label: "Léxico de Ortopensatas" },
          ],
          sources: [
            {
              indexId: "proj",
              code: "PROJ",
              label: "Projeciologia",
              total: 2,
              shown: 2,
              items: [
                {
                  id: "proj#12",
                  rank: 1,
                  row: 12,
                  title: "Capítulo 1",
                  text: "1. Item de listagem sobre proéxis.",
                  trimmed: false,
                  score: 0,
                  meta: [{ key: "number", label: "§", value: "12" }],
                  contextRows: [10, 12, 13],
                  leadRow: 10,
                  leadText: "Eis os principais aspectos da proéxis:",
                },
                {
                  id: "proj#20",
                  rank: 2,
                  row: 20,
                  title: "Capítulo 1",
                  text: "Outro parágrafo sobre proéxis.",
                  trimmed: false,
                  score: 4.5,
                  meta: [{ key: "number", label: "§", value: "20" }],
                },
              ],
            },
          ],
        },
        semantic: { items: [] },
      },
    };
    const html = renderToStaticMarkup(<Results research={research} />);
    expect(html).toContain("Panorama por obra · busca léxica");
    expect(html).toContain("2 obras sem resultados");
    expect(html).not.toContain("Dicionário de Argumentos");

    const blockHtml = renderToStaticMarkup(
      <SourceBlock
        src={research.result!.lexical!.sources[0]}
        index={0}
        re={null}
        open
        onToggle={() => undefined}
        onRead={() => undefined}
      />,
    );
    expect(blockHtml).toContain("Enunciado");
    expect(blockHtml).not.toContain("Eis os principais aspectos da proéxis:");
    expect(blockHtml).toContain("Continuidade");
    expect(blockHtml).not.toMatch(/§ (12|13|20)/);
    expect(blockHtml).not.toContain("relevância 0.00");
    expect(blockHtml).toContain("relevância 4.50");

    const src = research.result!.lexical!.sources[0];
    const [first, other] = src.items;
    const groupedHtml = renderToStaticMarkup(<SourceBlock src={{ ...src, total: 3, shown: 3, items: [
      { ...first, id: "proj#14", row: 14, text: "3. Terceiro item localizado.", meta: [{ key: "number", label: "Nº", value: "404" }] },
      { ...other, title: "Capítulo 2" },
      { ...first, meta: [{ key: "number", label: "Nº", value: "404" }] },
    ] }} index={0} re={null} open onToggle={() => undefined} onRead={() => undefined} />);
    expect(groupedHtml.match(/>Enunciado</g)).toHaveLength(1);
    expect(groupedHtml.match(/Nº 404/g)).toHaveLength(1);
    expect(groupedHtml.match(/>Capítulo 1</g)).toHaveLength(1);
    expect(groupedHtml.match(/<hr\b/g)).toHaveLength(1);
    expect(groupedHtml).toMatch(/data-item="proj\|proj#12".*data-item="proj\|proj#14".*>Enunciado<.*<hr\b.*>Capítulo 2<.*data-item="proj\|proj#20"/s);
  });
});
