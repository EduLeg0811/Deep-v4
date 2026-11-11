import { describe, expect, it } from "vitest";
import { INITIAL_PORTEIRA_STATE, porteiraPhase, porteiraReducer } from "./porteira";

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
        autoNext: { head: "proéxis", terms: [] },
      },
      clearPreview: true,
    });
    expect(porteiraPhase(s)).toBe("choice");

    s = porteiraReducer(s, {
      type: "PROMOTE_AUTO",
      auto: { head: "proéxis", terms: [] },
      answered: true,
    });
    expect(s.choice?.auto).toEqual({ head: "proéxis", terms: [] });
    expect(s.choice?.answered).toBe(true);

    s = porteiraReducer(s, { type: "CLOSE_CHOICE" });
    s = porteiraReducer(s, {
      type: "OPEN_FIELD",
      field: { seq: 1, term: "proéxis", sources: ["lo"], args: [undefined, undefined, undefined] },
    });
    expect(porteiraPhase(s)).toBe("field");

    s = porteiraReducer(s, { type: "CANCEL" });
    expect(s).toEqual(INITIAL_PORTEIRA_STATE);
  });
});

