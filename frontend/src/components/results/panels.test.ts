import { describe, expect, it } from "vitest";
import type { ExpandConcept, SemanticItem } from "../../lib/types";
import { bridgeSentence, share } from "./BridgeMap";
import { clearDiff, commonTerms, formsOf, leanOf, pickBridges, type Common } from "./PairLinks";
import { LiteralPill, unlabeled } from "./Definologia";
import { semCitations, semKey } from "./semantic";

const item = (indexId: string, meta: Record<string, string>, text = "Um trecho qualquer."): SemanticItem => ({
  indexId, source: "Obra", title: "**Título**", text, score: 0.8, semanticScore: 0.8,
  meta: Object.entries(meta).map(([key, value]) => ({ key, label: key, value })),
});

describe("trechos da Busca semântica no painel", () => {
  it("usam o nº do parágrafo da obra como posição, e o título sem negrito", () => {
    const c = semCitations([item("hsr", { number: "6049", pagina: "835" })]).get(semKey(0))!;
    expect(c).toMatchObject({ id: "sem:0", row: "6049", number: "6049", page: "835", title: "Título", indexId: "hsr" });
  });

  it("na Enciclopédia ficam sem posição: o número é o do verbete, não o de um parágrafo", () => {
    const m = semCitations([item("ec", { number: "308" }), item("ec_2024", { number: "12" }), item("lo", {}), item("ecwv", { number: "7" })]);
    expect(m.get(semKey(0))!.row).toBeNull();
    expect(m.get(semKey(1))!.row).toBeNull();
    expect(m.get(semKey(2))!.row).toBeNull(); // sem número, também sem posição
    expect(m.get(semKey(3))!.row).toBeNull(); // a Seleta
  });
});

const concept = (term: string, related: [string, number, number][], forms: [string, boolean][] = []): ExpandConcept => ({
  term, head: term.toLowerCase(), known: true,
  layers: [{ kind: "exact", weight: 1, default: true, forms: forms.map(([form, on]) => ({ form, docs: 1, on })) }],
  relations: { paragraphs: 100, capped: false, related: related.map(([t, lift, score]) => (
    { term: t, display: t, together: Math.round(lift * 10), docs: 50, lift, score })) },
});

describe("pontes entre os conceitos do par", () => {
  const recin = concept("Recin", [["proexis", 6, 0.9], ["tecnica", 2, 0.8], ["cosmoetica", 4, 0.5], ["recexis", 9, 1]]);
  const recexis = concept("Recexis", [["proexis", 3, 0.7], ["tecnica", 5, 0.9], ["cosmoetica", 4.2, 0.6], ["recin", 9, 1]]);

  it("ficam só os termos ligados aos dois (acima do mínimo), sem os próprios conceitos, pela ligação mais fraca", () => {
    const all = commonTerms([recin, recexis]);
    expect(all.map((c) => c.term)).toEqual(["proexis", "cosmoetica"]); // «tecnica» é fraca com Recin
    expect(all[0].score).toBe(0.7);
    expect(commonTerms([recin])).toEqual([]);
  });

  it("um termo pende ao conceito com ligação 1,5 vez maior e diferença clara; senão, não há diferença clara", () => {
    const [proexis, cosmo] = commonTerms([recin, recexis]);
    expect(leanOf(proexis)).toBe(0); // 6 × 3
    expect(leanOf(cosmo)).toBe(-1); // 4 × 4,2
    // poucos parágrafos: a razão passa de 1,5, mas a diferença não é clara (Autorrecinologia: 3 de 128 e 3 de 253)
    const few: Common = { term: "autorrecinologia", display: "Autorrecinologia", score: 1, each: [
      { part: "Recin", together: 3, lift: 45.37, total: 128 }, { part: "Recéxis", together: 3, lift: 22.95, total: 253 }] };
    expect(leanOf(few)).toBe(-1);
    expect(leanOf({ ...few, each: few.each.map((e) => ({ ...e, total: 0 })) })).toBe(0);  // pesquisa antiga: só a razão
  });

  it("teste de duas proporções com os números de «Recin e Recéxis»", () => {
    const d = (a: number, b: number) => clearDiff({ together: a, total: 128 }, { together: b, total: 253 });
    expect(d(9, 37)).toBe(true);   // Proéxis
    expect(d(3, 21)).toBe(true);   // Compléxis
    expect(d(3, 17)).toBe(false);  // Porão Consciencial: só com 90%
    expect(d(4, 12)).toBe(false);  // Desperto
    expect(d(3, 3)).toBe(false);
  });

  it("filtra por lado e põe as prioritárias à frente", () => {
    const all = commonTerms([recin, recexis]);
    const none = () => false;
    expect(pickBridges(all, "0", "forca", none).map((c) => c.term)).toEqual(["proexis"]);
    expect(pickBridges(all, "eq", "forca", none).map((c) => c.term)).toEqual(["cosmoetica"]);
    const pri = (c: Common) => c.term === "cosmoetica";
    expect(pickBridges(all, "todos", "forca", pri).map((c) => c.term)).toEqual(["cosmoetica", "proexis"]);
    expect(pickBridges(all, "pri", "forca", pri)).toHaveLength(1);
    expect(pickBridges(all, "todos", "az", none).map((c) => c.term)).toEqual(["cosmoetica", "proexis"]);
  });

  it("as formas em uso de um conceito, ou a cabeça quando nenhuma está ligada", () => {
    expect(formsOf(concept("Recin", [], [["recin", true], ["recins", true], ["recin", true], ["x", false]]))).toEqual(["recin", "recins"]);
    expect(formsOf(concept("Recin", [], [["x", false]]))).toEqual(["recin"]);
  });
});

describe("definição literal no card Definologia", () => {
  it("sai sem o rótulo da seção, nas duas grafias do corpus", () => {
    expect(unlabeled("**Definição.** A *recéxis,* ou reciclagem existencial")).toBe("A *recéxis,* ou reciclagem existencial");
    expect(unlabeled("**Definologia**. O *ciclo*")).toBe("O *ciclo*");
    expect(unlabeled("A recin é a reciclagem.")).toBe("A recin é a reciclagem.");
  });

  it("acha o trecho [T#] da definição com ou sem o rótulo de um dos lados", () => {
    const citations = [{ id: "T4", source: "Obra", indexId: "x", row: null, title: "", text: "**Definição.** A *recéxis,* ou reciclagem existencial, é a mudança." }];
    expect(LiteralPill({ text: "A *recéxis,* ou reciclagem existencial, é a mudança.", citations })).not.toBeNull();
    expect(LiteralPill({ text: "**Definição.** A *recéxis,* ou reciclagem existencial, é a mudança.", citations })).not.toBeNull();
    expect(LiteralPill({ text: "Outra coisa.", citations })).toBeNull();
  });
});

describe("BridgeMap", () => {
  it("a parte dos parágrafos de cada conceito e a leitura por extenso", () => {
    expect(share(9, 128)).toBeCloseTo(7.03, 2);
    expect(share(3, 0)).toBe(0);
    const r = { term: "proexis", display: "Proéxis", a: { together: 9, lift: 3.17 }, b: { together: 37, lift: 6.58 }, lean: 1, pri: false };
    expect(bridgeSentence(r, ["Recin", "Recéxis"], [128, 253])).toBe(
      "aparece em 9 dos 128 parágrafos de Recin (7%, 3,2× o acaso) e em 37 dos 253 parágrafos de Recéxis (14,6%, 6,6× o acaso): anda mais com Recéxis.");
    const even = { ...r, a: { together: 7, lift: 4.32 }, b: { together: 15, lift: 4.68 }, lean: -1 };
    expect(bridgeSentence(even, ["Recin", "Recéxis"], [128, 253])).toMatch(/anda por igual com os dois\.$/);
    const few = { ...r, a: { together: 3, lift: 45.37 }, b: { together: 3, lift: 22.95 }, lean: -1 };
    expect(bridgeSentence(few, ["Recin", "Recéxis"], [128, 253])).toMatch(/pequena demais para dizer com qual anda mais \(3 e 3 parágrafos\)\.$/);
  });
});
