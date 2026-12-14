import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { FamilyView, parseCognates } from "./FamilyView";
import type { FamilyResult, Research } from "../lib/types";

vi.stubGlobal("window", { innerHeight: 900, addEventListener: vi.fn(), removeEventListener: vi.fn() });

function mockResearch(searchTerms: string[] = ["recin"]): Research {
  return {
    id: "r1",
    term: "recin",
    query: "recin",
    status: "done",
    createdAt: "2026-11-13T12:00:00Z",
    settings: { searchTerms },
    result: { modules: {}, lexical: { thesaurusForms: ["recin"] } },
  } as unknown as Research;
}

function mockFamily(): FamilyResult {
  return {
    found: true,
    word: "recin",
    headTerm: "Recin",
    root: "recin",
    rootDisplay: "recin",
    scope: ["lo-tab"],
    members: [
      { form: "recin", term: "Recin", docs: 50, corpus: 50, kind: "base", prefixes: [], suffix: "", head: true, entry: true },
      { form: "autorecin", term: "Autorecin", docs: 12, corpus: 12, kind: "prefixo", prefixes: ["auto"], suffix: "", head: false, entry: false },
    ],
    prefixes: [{ key: "auto", label: "auto-", meaning: "si mesmo", forms: ["autorecin"], docs: 12 }],
    suffixes: [],
    phrases: [],
  } as unknown as FamilyResult;
}

describe("FamilyView", () => {
  it("une Mapa da família e horizontal num único card com seletor superior e controle de zoom apenas nos botões", () => {
    const html = renderToStaticMarkup(
      <FamilyView
        research={mockResearch()}
        term="recin"
        family={{ data: mockFamily() }}
        modules={{}}
        allSources={[{ indexId: "lo-tab", label: "Léxico de Ortopensatas" }]}
      />,
    );
    expect(html.match(/Mapa da família/g)?.length).toBeGreaterThanOrEqual(1);
    expect(html).not.toContain("Mapa da família · horizontal");
    expect(html).toContain('role="tablist"');
    expect(html).toContain("Radial");
    expect(html).toContain("Horizontal");
    expect(html).toContain("Aproximar");
    expect(html).toContain("Afastar");
    expect(html).toContain("Ajustar à tela");
    expect(html).not.toContain("Roda do mouse: zoom");
  });

  it("omite o ramo Cognatos e a legenda fora do corpus no Mapa da família, e oculta sub-blocos vazios", () => {
    const withoutCog = renderToStaticMarkup(
      <FamilyView
        research={mockResearch()}
        term="recin"
        family={{ data: mockFamily() }}
        modules={{}}
        allSources={[{ indexId: "lo-tab", label: "Léxico de Ortopensatas" }]}
      />,
    );
    expect(withoutCog).not.toContain("cognato, fora do corpus");
    expect(withoutCog).toContain("Na busca");
    expect(withoutCog).toContain("Fora da pesquisa");
    expect(withoutCog).not.toContain("Lidos no funil");
    expect(withoutCog).not.toContain("nenhum");

    const withCog = renderToStaticMarkup(
      <FamilyView
        research={mockResearch()}
        term="recin"
        family={{ data: mockFamily() }}
        modules={{ cognatos: { content: "**01.** **Reciclar:** tornar cíclico" } }}
        allSources={[{ indexId: "lo-tab", label: "Léxico de Ortopensatas" }]}
      />,
    );
    expect(withCog).not.toContain("cognato, fora do corpus");
    expect(withCog).not.toContain("parentes fora do corpus");
  });

  it("parseCognates extrai cognatos e ignora vazio", () => {
    expect(parseCognates("")).toEqual([]);
    expect(parseCognates(undefined)).toEqual([]);
    expect(parseCognates("**01.** **Reciclar:** a\n02. **Ciclo:** b")).toEqual(["Reciclar", "Ciclo"]);
  });

  it("Anatomia da palavra aplica tons corretos (prefixo rose, radical clay, sufixo sage) e exibe baseTerm acentuado", () => {
    const fam = {
      ...mockFamily(),
      term: "autorganização",
      head: "autorganizacao",
      headTerm: "Autorganização",
      word: "organizacao",
      baseTerm: "Organização",
      root: "organiz",
      rootDisplay: "organiz",
      members: [
        { form: "autorganizacao", term: "Autorganização", docs: 30, corpus: 30, kind: "prefixo", prefixes: ["auto"], suffix: null, head: true, entry: true, parent: "organizacao" },
        { form: "organizacao", term: "organização", docs: 500, corpus: 500, kind: "base", prefixes: [], suffix: null, head: false, entry: true, parent: null },
      ],
    } as unknown as FamilyResult;
    const html = renderToStaticMarkup(
      <FamilyView
        research={mockResearch(["autorganização"])}
        term="autorganização"
        family={{ data: fam }}
        modules={{
          etimologia: {
            content: "**Formação:** Derivação\n\n**Decomposição dos Elementos Formadores:**\n- **auto-**: si mesmo\n- **organiz-**: estruturar\n- **-ação**: ato ou efeito\n\n**Síntese Etimológica e Evolução:**\nEvolução.",
          },
        }}
        allSources={[{ indexId: "lo-tab", label: "Léxico de Ortopensatas" }]}
      />,
    );
    expect(html).toContain("família de «organização»");
    expect(html).toMatch(/--tone:var\(--tone-rose-fg\)[^"]*">.*?auto-/);
    expect(html).toMatch(/--tone:var\(--tone-clay-fg\)[^"]*">.*?organiz-/);
    expect(html).toMatch(/--tone:var\(--tone-sage-fg\)[^"]*">.*?-ação/);
  });

  it("Morph preserva hífens e acentos ao colorir prefixo, radical e sufixo", () => {
    const fam = {
      ...mockFamily(),
      term: "auto-organização",
      head: "autoorganizacao",
      headTerm: "auto-organização",
      word: "organizacao",
      baseTerm: "Organização",
      root: "organiz",
      rootDisplay: "organiz",
      members: [
        { form: "autoorganizacao", term: "auto-organização", docs: 30, corpus: 30, kind: "prefixo", prefixes: ["auto"], suffix: null, head: true, entry: true, parent: null },
      ],
    } as unknown as FamilyResult;
    const html = renderToStaticMarkup(
      <FamilyView
        research={mockResearch(["auto-organização"])}
        term="auto-organização"
        family={{ data: fam }}
        modules={{}}
        allSources={[{ indexId: "lo-tab", label: "Léxico de Ortopensatas" }]}
      />,
    );
    expect(html).toContain(">auto-</span>");
    expect(html).toContain(">organiz</span>");
    expect(html).toContain(">ação</span>");
  });

  it("mapa horizontal inicia ajustado à janela com respiro (90%) enquanto o radial mantém 100%", () => {
    const radialHtml = renderToStaticMarkup(
      <FamilyView
        research={mockResearch()}
        term="recin"
        family={{ data: mockFamily() }}
        modules={{}}
        allSources={[{ indexId: "lo-tab", label: "Léxico de Ortopensatas" }]}
      />,
    );
    expect(radialHtml).toContain(">100%</span>");

    const horizontalHtml = renderToStaticMarkup(
      <FamilyView
        research={mockResearch()}
        term="recin"
        family={{ data: mockFamily() }}
        modules={{}}
        allSources={[{ indexId: "lo-tab", label: "Léxico de Ortopensatas" }]}
        initialMode="horizontal"
      />,
    );
    expect(horizontalHtml).toContain(">90%</span>");
    expect(horizontalHtml).toContain("Mapa horizontal da família léxica");
  });
});

