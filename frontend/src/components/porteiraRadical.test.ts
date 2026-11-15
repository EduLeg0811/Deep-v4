import { describe, expect, it } from "vitest";
import { famNote, mergeRingItems, packFamilyForms, radicalExtra, radicalOrigin, withVariants } from "./FieldChoice";

// 1.5.000: a família pelo radical na porteira (decantação → decant-)
describe("família pelo radical na porteira", () => {
  it("a origem segue o sentido conferido", () => {
    expect(radicalOrigin("same")).toBe("radical");
    expect(radicalOrigin("other")).toBe("radical-outro");
    expect(radicalOrigin(undefined)).toBe("radical-incerto");
  });

  it("a dica diz o radical e, no homônimo, o trecho", () => {
    expect(radicalExtra({ sense: "same" }, "decant").note).toBe("pelo radical decant-");
    expect(radicalExtra({ sense: "other", snippet: "a tão decantada", variants: ["decantados"] }, "decant"))
      .toEqual({ note: "pelo radical decant-, com outro sentido no corpus: «a tão decantada»", variants: ["decantados"] });
  });

  it("as flexões vão à busca junto", () => {
    const got = withVariants([{ form: "decantada", docs: 7, layer: "fam", origin: "radical", variants: ["decantados"] }]);
    expect(got.map((x) => x.form)).toEqual(["decantada", "decantados"]);
  });

  it("a nota do anel traz o radical", () => {
    expect(famNote(3, "decant")).toEqual({ fam: "radical decant-" });
    expect(famNote(3, "")).toBeUndefined();
    expect(famNote(6, "decant", 5)).toEqual({ fam: "radical decant- · o funil lê as 5 mais frequentes" });
  });

  it("ordena formas do radical junto com as do tesauro por frequência decrescente", () => {
    const merged = mergeRingItems([
      { form: "ofiexista", docs: 139, origin: "variant" },
      { form: "megaofiex", docs: 1, origin: "prefixed" },
      { form: "autofiex", docs: 151, origin: "radical" },
      { form: "ofiexista", docs: 139, origin: "radical" },
    ], new Set(["ofiex"]));
    expect(merged.map((x) => x.form)).toEqual(["autofiex", "ofiexista", "megaofiex"]);
    expect(merged[1].origin).toBe("variant");
  });

  it("prioriza os 12 lemas antes das flexões de radical para não expulsar outros lemas", () => {
    const fam = [
      { form: "lema1", docs: 200, layer: "fam" as const, origin: "radical", variants: ["lema1a", "lema1b", "lema1c"] },
      ...Array.from({ length: 11 }, (_, i) => ({
        form: `lema${i + 2}`, docs: 100 - i, layer: "fam" as const, origin: "prefixed",
      })),
    ];
    const packed = packFamilyForms(fam, 12);
    expect(packed.slice(0, 12)).toEqual(["lema1", ...Array.from({ length: 11 }, (_, i) => `lema${i + 2}`)]);
    expect(packed.slice(12)).toEqual(["lema1a", "lema1b", "lema1c"]);
  });
});
