import { describe, expect, it } from "vitest";
import { formsUnused, INITIAL_PORTEIRA_STATE, porteiraPhase, porteiraReducer, studyScope } from "./porteira";

describe("os Ajustes da porteira", () => {
  it("«Perguntar» só pergunta com a porteira em Variantes; em Grafia e Desligada, vale o termo literal", () => {
    expect(studyScope({ porteiraMode: "variantes", termScope: "ask" })).toBe("ask");
    expect(studyScope({ porteiraMode: "grafia", termScope: "ask" })).toBe("literal");
    expect(studyScope({ porteiraMode: "off", termScope: "ask" })).toBe("literal");
    expect(studyScope({ porteiraMode: "grafia", termScope: "campo" })).toBe("campo");
  });

  it("as formas ficam sem uso só na Busca Corpus semântica", () => {
    expect(formsUnused({ researchMode: "corpus", searchType: "semantic" })).toBe(true);
    expect(formsUnused({ researchMode: "corpus", searchType: "hybrid" })).toBe(false);
    expect(formsUnused({ researchMode: "deep", searchType: "semantic" })).toBe(false);
  });
});

describe("porteiraReducer", () => {
  it("percorre as fases checking -> match -> choice -> auto -> field -> cancel", () => {
    let s = INITIAL_PORTEIRA_STATE;
    expect(porteiraPhase(s)).toBe("idle");

    s = porteiraReducer(s, { type: "START_BEGIN", checking: true });
    expect(porteiraPhase(s)).toBe("checking");

    const check = {
      term: "Proéxis",
      original: "proexis",
      changed: false,
      reason: "",
      glossary: null,
      multi: null,
    };
    s = porteiraReducer(s, {
      type: "OPEN_MATCH",
      match: { typed: "proexis", presence: { docs: 0, corpus: 10 }, ai: true, check },
    });
    expect(porteiraPhase(s)).toBe("match");
    expect(s.checking).toBe(false);

    s = porteiraReducer(s, { type: "CLOSE_MATCH" });
    s = porteiraReducer(s, {
      type: "OPEN_CHOICE",
      choice: {
        typed: "proéxis",
        spell: null,
        options: [],
      },
      clearPreview: true,
    });
    expect(porteiraPhase(s)).toBe("choice");

    s = porteiraReducer(s, { type: "CLOSE_CHOICE" });
    s = porteiraReducer(s, {
      type: "OPEN_FIELD",
      field: { seq: 1, term: "proéxis", sources: ["lo-tab"], args: [undefined, undefined] },
    });
    expect(porteiraPhase(s)).toBe("field");

    s = porteiraReducer(s, { type: "CANCEL" });
    expect(s).toEqual(INITIAL_PORTEIRA_STATE);
  });
});

