import { describe, expect, it } from "vitest";
import { fuseHybrid, hybridBySource, lexicalOrder } from "./hybrid";
import type { LexicalItem, LexicalSource, SemanticItem } from "./types";

const lex = (id: string, row: number, score: number, text = `léxico ${id}`): LexicalItem =>
  ({ id, rank: 0, row, title: "", text, trimmed: false, score, meta: [] });
const src = (indexId: string, items: LexicalItem[], more: LexicalItem[] = []): LexicalSource =>
  ({ indexId, code: indexId.toUpperCase(), label: `Obra ${indexId}`, total: items.length + more.length, shown: items.length, items, more });
const sem = (indexId: string, row: number | null, score: number, text = `sentido ${indexId}${row}`): SemanticItem =>
  ({ indexId, source: `Obra ${indexId}`, title: "", text, score, semanticScore: score, meta: [], row });

describe("lexicalOrder", () => {
  it("junta as obras pela nota relativa à maior de cada uma", () => {
    const order = lexicalOrder([src("a", [lex("a1", 1, 30), lex("a2", 2, 10)]), src("b", [lex("b1", 5, 4), lex("b2", 6, 3)])]);
    expect(order.map((x) => x.it.id)).toEqual(["a1", "b1", "b2", "a2"]);
  });
});

describe("fuseHybrid", () => {
  it("intercala as duas listas pela posição, e o trecho nas duas sobe e aparece uma vez só", () => {
    const sources = [src("a", [lex("a1", 1, 9), lex("a2", 2, 8), lex("a3", 3, 7)])];
    const semantic = [sem("b", 40, 0.8), sem("a", 3, 0.7), sem("c", 9, 0.6)];
    const out = fuseHybrid(sources, semantic);
    expect(out).toHaveLength(5);
    // a3 está nas duas (3.ª na léxica, 2.ª na semântica): a maior soma
    expect(out[0]).toMatchObject({ key: "a|a3", origin: "lexica", lexPos: 3, semPos: 2, similarity: 0.7 });
    expect(out.slice(1).map((x) => x.key)).toEqual(["a|a1", "sem:0", "a|a2", "sem:2"]);
    expect(new Set(out.map((x) => x.key)).size).toBe(out.length);
  });

  it("sem o nº do parágrafo, o mesmo texto da mesma obra é o mesmo trecho", () => {
    const out = fuseHybrid([src("a", [lex("a1", 1, 5, "O mesmo texto.")])], [sem("a", null, 0.9, "o mesmo  texto.")]);
    expect(out).toHaveLength(1);
    expect(out[0].semPos).toBe(1);
  });

  it("o mesmo parágrafo repetido numa lista conta só a 1.ª posição", () => {
    const out = fuseHybrid([src("a", [lex("a1", 1, 9)])], [sem("b", 4, 0.9), sem("c", 5, 0.8), sem("b", 4, 0.7)]);
    expect(out.map((x) => x.key)).toEqual(["a|a1", "sem:0", "sem:1"]);
    expect(out[1].semPos).toBe(1);
  });

  it("a chave da semântica conta a reserva depois da lista, como o painel", () => {
    const out = fuseHybrid([], [sem("a", 1, 0.9), sem("a", 2, 0.8)]);
    expect(out.map((x) => x.key)).toEqual(["sem:0", "sem:1"]);
  });

  it("o panorama conta os trechos de cada obra", () => {
    const out = fuseHybrid([src("a", [lex("a1", 1, 2)])], [sem("a", 7, 0.5), sem("b", 1, 0.4)]);
    expect(hybridBySource(out)).toEqual([
      { indexId: "a", label: "Obra a", total: 2 },
      { indexId: "b", label: "Obra b", total: 1 },
    ]);
  });
});
