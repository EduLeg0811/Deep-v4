import { describe, expect, it } from "vitest";
import { tabOff } from "./TabBar";
import type { Tab } from "./shared";

// 1.5.004: as abas sem material ficam esmaecidas na barra
describe("abas sem material", () => {
  const base = { running: false, disabled: ["cosmo", "verbetes"] as Tab[] };

  it("desligada nos Ajustes › Abas", () => {
    expect(tabOff({ id: "verbetes" }, base)).toContain("Ajustes › Abas");
    expect(tabOff({ id: "neo", count: 3 }, base)).toBeUndefined();
    expect(tabOff({ id: "verbetes" }, { ...base, running: true })).toContain("Desligada");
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
