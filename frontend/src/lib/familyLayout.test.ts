import { describe, expect, it } from "vitest";
import { buildBranches, FOLD_AT, groupOf, layoutFunnel, placeBand, placeColumn, ROW, sideOrder, type Branch } from "./familyLayout";
import type { FamilyMember, FamilyResult } from "./types";

const member = (form: string, docs: number, kind: FamilyMember["kind"], extra: Partial<FamilyMember> = {}): FamilyMember => ({
  form, term: form, docs, corpus: docs, entry: false, prefixes: [], suffix: null, kind, head: false, parent: null, ...extra,
});

/** Recin: a cabeça, dois sufixos, um prefixo, compostos, locuções e cognatos. */
function family(nComp = 3, nLoc = 2): FamilyResult {
  const comp = Array.from({ length: nComp }, (_, i) => member(`comp${i}`, 50 - i, "composto"));
  return {
    found: true, term: "recin", root: "recin",
    members: [
      member("recin", 275, "base", { head: true }), member("recins", 108, "base"),
      member("recinologia", 81, "sufixo", { suffix: "ologia" }), member("recinologo", 9, "sufixo", { suffix: "ologo" }),
      member("autorrecin", 19, "prefixo", { prefixes: ["auto"] }), ...comp,
    ],
    suffixes: [
      { key: "ologia", label: "-logia", meaning: "estudo", forms: ["recinologia"], docs: 81 },
      { key: "ologo", label: "-logo", meaning: "quem estuda", forms: ["recinologo"], docs: 9 },
    ],
    prefixes: [{ key: "auto", label: "auto-", meaning: "a si mesmo", forms: ["autorrecin"], docs: 19 }],
    phrases: Array.from({ length: nLoc }, (_, i) => ({ form: `loc${i}`, term: `recin ${i}`, docs: 10 - i })),
  };
}

const branchesOf = (f: FamilyResult, cognates: string[] = []) => buildBranches(f, cognates, new Map());

describe("ramos da família", () => {
  it("separa flexões, sufixos, prefixos, compostos e locuções sem incluir cognatos sem trechos no corpus", () => {
    const bs = branchesOf(family(), ["Reciclagem"]);
    expect(bs.map((b) => b.key)).toEqual(["base", "s:ologia", "s:ologo", "composto", "locucao", "p:auto"]);
    expect(bs[0].leaves.map((l) => l.term)).toEqual(["recin", "recins"]); // a cabeça à frente
    expect(bs.find((b) => b.key === "cognato")).toBeUndefined();
    expect(bs.map((b) => groupOf(b.key))).toEqual(["base", "suf", "suf", "jun", "jun", "pre"]);
  });

  it("guarda no ramo no máximo 7 folhas à vista, e as outras em `hidden`", () => {
    const comp = branchesOf(family(12)).find((b) => b.key === "composto")!;
    expect(comp.leaves).toHaveLength(7);
    expect(comp.hidden).toHaveLength(5);
    expect(comp.docs).toBe(Array.from({ length: 12 }, (_, i) => 50 - i).reduce((a, b) => a + b));
  });

  it("deixa «outros» por último e ordena o resto pela frequência", () => {
    const b = (key: string, docs: number): Branch => ({ key, label: key, meaning: "", tone: "sage", leaves: [], hidden: [], docs });
    expect(sideOrder([b("s:outros", 999), b("s:a", 1), b("s:b", 5)]).map((x) => x.key)).toEqual(["s:b", "s:a", "s:outros"]);
  });
});

describe("mapa horizontal", () => {
  it("recolhe o ramo grande em 5 termos e abre-o quando pedido", () => {
    const bs = branchesOf(family(12));
    const shut = placeBand(bs, new Set(), false, 1)!;
    const comp = shut.items.find((it) => it.b.key === "composto")!;
    expect(comp.foldable && !comp.open).toBe(true);
    expect(comp.cells).toHaveLength(FOLD_AT);
    const open = placeBand(bs, new Set(["composto"]), false, 1)!;
    expect(open.items.find((it) => it.b.key === "composto")!.cells).toHaveLength(12);
  });

  it("não sobrepõe termos numa coluna (uma linha por termo)", () => {
    const col = placeColumn(["base", "suf"], branchesOf(family()), new Set(), false);
    const ys = col.items.flatMap((it) => it.leaves.map((x) => x.y)).sort((a, b) => a - b);
    ys.slice(1).forEach((y, i) => expect(y - ys[i]).toBeGreaterThanOrEqual(ROW));
    expect(col.titles.map((t) => t.text)).toEqual(["FLEXÕES", "SUFIXOS"]);
  });

  it("não sobrepõe células na faixa das junções, em qualquer número de colunas", () => {
    const bs = branchesOf(family(20, 9));
    const all = new Set(bs.map((b) => b.key));
    for (let cols = 1; cols <= 8; cols++) {
      const cells = placeBand(bs, all, false, cols)!.items.flatMap((it) => it.cells);
      const seen = new Set(cells.map((c) => `${Math.round(c.x)}:${Math.round(c.y)}`));
      expect(seen.size).toBe(cells.length);
    }
  });

  it("os ramos da faixa ficam lado a lado, sem se cruzar", () => {
    const band = placeBand(branchesOf(family(6, 4)), new Set(), false, 3)!;
    band.items.slice(1).forEach((it, i) => expect(it.x0).toBeGreaterThanOrEqual(band.items[i].x0 + band.items[i].w));
  });

  it("escolhe mais colunas numa área larga do que numa estreita", () => {
    const bs = branchesOf(family(30, 12));
    const all = new Set(bs.map((b) => b.key));
    const wide = layoutFunnel(bs, all, false, 3);
    const tall = layoutFunnel(bs, all, false, 0.5);
    expect(wide.w / wide.h).toBeGreaterThan(tall.w / tall.h);
    expect(wide.band!.w).toBeGreaterThan(tall.band!.w);
  });

  it("mantém a faixa de junções e locuções próxima ao corpo central", () => {
    const out = layoutFunnel(branchesOf(family(4, 3)), new Set(), false, 1.5);
    const rb = out.cy + out.radH / 2;
    expect(out.band).not.toBeNull();
    expect(out.bandY - rb).toBeLessThanOrEqual(80);
  });

  it("sem junções nem locuções não há faixa", () => {
    const f = family(0, 0);
    const out = layoutFunnel(branchesOf(f), new Set(), false, 1.5);
    expect(out.band).toBeNull();
    expect(out.left.items.map((it) => it.b.key)).toEqual(["p:auto"]);
  });
});
