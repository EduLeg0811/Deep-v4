import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { EMPTY_SENSE, SenseCard, senseOrigin } from "./SenseCard";
import type { SenseInfo } from "../lib/types";

vi.stubGlobal("window", { innerWidth: 1200 });

const sense: SenseInfo = {
  base: "", origins: [],
  notes: [{ key: "locucoes", label: "Locuções do termo", text: "LOCUÇÕES DO TERMO NA BASE: «decantação de saberes» (T1, T6)." }],
  readers: [{ group: "completo", label: "Leem o Sentido inteiro, com as notas",
    items: [{ name: "Compreensão aprofundada (dossiê)", how: "na instrução de sistema" }] },
  { group: "proprio", label: "Usa um sentido próprio", items: [{ name: "Grafo relacional", how: "só o verbete ou o glossário" }] }],
};

// 1.5.003: o card «Sentido» da aba Canônica
describe("card Sentido", () => {
  it("diz de onde veio o Sentido", () => {
    expect(senseOrigin({ base: "", origins: [] })).toBe(EMPTY_SENSE);
    expect(senseOrigin({ base: "A decantação…", origins: [{ key: "corpus", label: "dos parágrafos do corpus" }] }))
      .toBe("Vem dos parágrafos do corpus.");
  });

  it("mostra as notas e quem lê", () => {
    const html = renderToStaticMarkup(<SenseCard sense={sense} />);
    expect(html).toContain("Sentido");
    expect(html).toContain("decantação de saberes");
    expect(html).toContain("Compreensão aprofundada (dossiê)");
    expect(html).toContain("Grafo relacional");
  });
});
