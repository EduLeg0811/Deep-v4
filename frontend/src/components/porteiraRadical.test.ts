import { describe, expect, it } from "vitest";
import { famNote, radicalExtra, radicalOrigin, withVariants } from "./FieldChoice";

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
  });
});
