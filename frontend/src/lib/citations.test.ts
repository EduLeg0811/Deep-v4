import { describe, expect, it } from "vitest";
import { CITE_TEST, citeIds, citeLinks, splitCites } from "./citations";

describe("citações [T#]", () => {
  it("separa texto e grupos de citação, colando a marca na palavra anterior", () => {
    expect(splitCites("A ideia [T1]. Outra [T2, T9] fim")).toEqual(["A ideia", ["T1"], ". Outra", ["T2", "T9"], " fim"]);
  });

  it("aceita ponto e vírgula e número sem o T", () => {
    expect(citeIds("T2; 3")).toEqual(["T2", "T3"]);
  });

  it("texto sem citação fica inteiro", () => {
    expect(splitCites("Sem marcas [nota] aqui")).toEqual(["Sem marcas [nota] aqui"]);
    expect(CITE_TEST.test("Sem marcas [nota]")).toBe(false);
  });

  it("Markdown: vira um link interno por grupo, sem o espaço antes", () => {
    expect(citeLinks("Diz **isso** [T3, T7].")).toBe("Diz **isso**[T3](#cite-T3,T7).");
    expect(citeLinks("[link](https://x) e [T1]")).toBe("[link](https://x) e[T1](#cite-T1)");
  });

  it("o teste rápido não guarda estado entre chamadas", () => {
    expect(CITE_TEST.test("a [T1]")).toBe(true);
    expect(CITE_TEST.test("b [T2]")).toBe(true);
  });
});
