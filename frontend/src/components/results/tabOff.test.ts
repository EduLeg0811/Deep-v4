import { describe, expect, it } from "vitest";
import { tabOff } from "./TabBar";

// 1.5.004: as abas sem material ficam esmaecidas na barra
describe("abas sem material", () => {
  const ai = ["cosmo", "neo", "verbetes"] as const;
  const base = { running: false, focus: { id: "neo", label: "Neologia" }, ai: [...ai] };

  it("fora de foco, pelo ajuste de redação", () => {
    expect(tabOff({ id: "verbetes" }, base)).toContain("Fora de foco");
    expect(tabOff({ id: "neo", count: 3 }, base)).toBeUndefined();
    expect(tabOff({ id: "verbetes" }, { ...base, running: true })).toContain("«Neologia» em foco");
  });

  it("vazia nesta pesquisa", () => {
    expect(tabOff({ id: "lexexp" }, base)).toBe("Sem material nesta pesquisa");
    expect(tabOff({ id: "lexexp", count: 4 }, base)).toBeUndefined();
    expect(tabOff({ id: "geral" }, base)).toBeUndefined(); // sem número, mas sempre tem o que mostrar
    expect(tabOff({ id: "lexexp" }, { ...base, running: true })).toBeUndefined(); // ainda chegando
    expect(tabOff({ id: "familia" }, base)).toBeUndefined(); // ainda não carregada
    expect(tabOff({ id: "familia" }, { ...base, alsoCounted: ["familia"] })).toBe("Sem material nesta pesquisa");
    expect(tabOff({ id: "dossie" }, { ...base, skip: ["dossie"] })).toBeUndefined();
    expect(tabOff({ id: "semantica" }, { ...base, failed: ["semantica"] })).toContain("falhou");
  });
});
