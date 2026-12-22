import { describe, expect, it } from "vitest";
import type { ResearchResult } from "../../lib/types";
import { expandedOf } from "./expanded";

const result = (alsoRead: unknown[]) => ({
  multi: { mode: "each", parts: ["Proéxis", "Tenepes"] },
  lexical: {
    alsoRead, thesaurusForms: [], funnelForms: ["PEX"], layerForms: { familia: ["maxiproéxis"], vizinhanca: ["tarefa"] },
    field: { synonyms: [{ form: "programação de vida", docs: 3 }] },
  },
}) as unknown as ResearchResult;

describe("Léxica expandida com vários conceitos", () => {
  it("mostra as formas que trouxeram os trechos", () => {
    const r = result([{ indexId: "lo", label: "LO", total: 4, shown: 4, items: [] }]);
    const { forms, total } = expandedOf(r, r, "Proéxis e Tenepes");
    expect(forms.map((f) => f.form)).toEqual(["PEX", "maxiproéxis", "tarefa", "programação de vida"]);
    expect(total).toBe(4);
  });

  it("fica vazia sem trechos", () => {
    const r = result([]);
    expect(expandedOf(r, r, "Proéxis e Tenepes")).toMatchObject({ forms: [], total: 0 });
  });
});
