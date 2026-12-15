import { describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import type { Citation, CorpusContext } from "../lib/types";
import { fetchContext, selectContextParagraphs, type ContextPara } from "./CitationPane";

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
