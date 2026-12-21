import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { ecAllParagraphStyle } from "../lib/text";
import type { Citation, CorpusContext } from "../lib/types";
import { CitationPane, fetchContext, selectContextParagraphs, splitSpan, type ContextPara } from "./CitationPane";

describe("entorno inicial do painel", () => {
  const item: Citation = { id: "T1", source: "Enciclopédia", indexId: "ec-all", row: "13", title: "", text: "Trecho" };
  const draw = (citation: Citation) => renderToStaticMarkup(
    <CitationPane id={citation.id} item={citation} onPick={vi.fn()} onClose={vi.fn()} />,
  );

  beforeEach(() => vi.stubGlobal("document", { querySelectorAll: () => [] }));
  afterEach(() => vi.unstubAllGlobals());

  it("abre um item com entorno zero mesmo com uma preferência de prosa salva", () => {
    vi.stubGlobal("localStorage", { getItem: () => "3" });
    expect(draw({ ...item, leadRow: 10, contextRows: [10, 13] })).toContain("entorno 0");
    expect(draw(item)).toContain("entorno 3");
  });

  it("abre a prosa e o próprio enunciado com entorno um quando não há preferência salva", () => {
    vi.stubGlobal("localStorage", { getItem: () => null });
    expect(draw({ ...item, contextRows: [12, 13, 14] })).toContain("entorno 1");
    expect(draw({ ...item, leadRow: 13 })).toContain("entorno 1");
  });
});

it("formata a Definologia depois de recortar o parágrafo pelos offsets originais", () => {
  const text = "𝒜 subjetividade objetiva é pesquisável.";
  const { epigraph, decorate } = ecAllParagraphStyle({
    indexId: "ec-all", recordId: "ec-all:v1680:definologia", title: "Subjetividade Objetiva", text,
  });
  const excerpt = "objetiva";
  const start = Array.from(text.slice(0, text.indexOf(excerpt))).length;
  expect(epigraph).toBe("Definologia");
  expect(splitSpan(text, { row: 12, start, end: start + excerpt.length }, excerpt, decorate))
    .toEqual(["𝒜 *subjetividade *", "*objetiva*", " é pesquisável."]);
});

it("põe em negrito a epígrafe da Argumentologia sem deslocar o recorte marcado", () => {
  const text = "Ciência. Eis uma hipótese para investigação.";
  const excerpt = "Eis uma hipótese";
  const start = text.indexOf(excerpt);
  const { epigraph, decorate } = ecAllParagraphStyle({
    indexId: "ec-all", recordId: "ec-all:v1680:argumentologia:p2", title: "Título do verbete", text,
  });
  expect(epigraph).toBeUndefined();
  expect(splitSpan(text, { row: 18, start, end: start + excerpt.length }, excerpt, decorate))
    .toEqual(["**Ciência.** ", excerpt, " para investigação."]);
});

describe("selectContextParagraphs", () => {
  const paras: ContextPara[] = [
    { paragraph: 10, title: "10. SENSAÇÕES", text: "Eis 3 sinais:", cited: false },
    { paragraph: 12, title: "10. SENSAÇÕES", text: "Vizinho normal antes.", cited: false },
    { paragraph: 13, title: "10. SENSAÇÕES", text: "Item C relevante.", cited: true },
    { paragraph: 14, title: "10. SENSAÇÕES", text: "Vizinho normal depois.", cited: false },
  ];

  it("inclui enunciado unido distante e marca vizinhos unidos sem perder o trecho principal", () => {
    const out = selectContextParagraphs(paras, 2, 1, [10, 13], 10);
    expect(out.map((p) => p.paragraph)).toEqual([10, 12, 13, 14]);
    expect(out[0]).toMatchObject({ paragraph: 10, isJoined: true, isLead: true, gapFromPrev: false });
    expect(out[1]).toMatchObject({ paragraph: 12, isJoined: false, gapFromPrev: true });
    expect(out[2]).toMatchObject({ paragraph: 13, cited: true, isJoined: false });
    expect(out[3]).toMatchObject({ paragraph: 14, isJoined: false });
  });

  it("mantém o enunciado e o item quando o entorno está em zero", () => {
    const out = selectContextParagraphs(paras, 2, 0, [10, 13], 10);
    expect(out.map((p) => p.paragraph)).toEqual([10, 13]);
  });

  it("marca vizinho imediatamente anterior como vizinho unido comum quando não é enunciado de lista", () => {
    const prose: ContextPara[] = [
      { paragraph: 407, title: "12. SEA", text: "Alheio.", cited: false },
      { paragraph: 408, title: "12. SEA", text: "Premissa A.", cited: false },
      { paragraph: 409, title: "12. SEA", text: "Nesse contexto, conclusão B.", cited: true },
      { paragraph: 410, title: "12. SEA", text: "Alheio depois.", cited: false },
    ];
    const out = selectContextParagraphs(prose, 2, 1, [408, 409]);
    expect(out.map((p) => p.paragraph)).toEqual([408, 409, 410]);
    expect(out[0]).toMatchObject({ paragraph: 408, isJoined: true, isLead: false });
    expect(out[1].cited).toBe(true);
    expect(out[2].isJoined).toBe(false);
    expect(selectContextParagraphs(prose, 2, 0, [408, 409]).map((p) => p.paragraph)).toEqual([408, 409]);
  });
});

describe("fetchContext", () => {
  const c = { id: "T1", source: "DAC", indexId: "dac", row: 10, title: "", text: "", corpusRevision: "rev-a" } as Citation;

  it("junta pedidos simultâneos, mas cada nova abertura volta ao backend, que confere a revisão", async () => {
    const respostas: CorpusContext[] = [
      { available: true, paragraphs: [] },
      { available: false, reason: "trecho de outra revisão do corpus" },
    ];
    const spy = vi.spyOn(api, "corpusContext").mockImplementation(() => Promise.resolve(respostas.shift()!));
    const [a, b] = await Promise.all([fetchContext(c), fetchContext(c)]);
    expect(spy).toHaveBeenCalledTimes(1);
    expect(a.available && b.available).toBe(true);
    const depois = await fetchContext(c);  // o corpus mudou de revisão entre as aberturas
    expect(spy).toHaveBeenCalledTimes(2);
    expect(depois.available).toBe(false);
    spy.mockRestore();
  });

  it("o trecho das listas, sem revisão própria, pede o entorno na revisão da pesquisa; a do trecho vale primeiro", async () => {
    const spy = vi.spyOn(api, "corpusContext").mockImplementation(() => Promise.resolve({ available: true, paragraphs: [] }));
    const lista = { ...c, corpusRevision: undefined };
    await fetchContext(lista, "rev-pesquisa");
    await fetchContext(c, "rev-pesquisa");
    expect(spy.mock.calls.map((call) => call[3]?.revision)).toEqual(["rev-pesquisa", "rev-a"]);
    spy.mockRestore();
  });
});
