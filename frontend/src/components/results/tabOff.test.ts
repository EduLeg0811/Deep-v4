import { describe, expect, it } from "vitest";
import { tabOff } from "./TabBar";
import type { Tab } from "./shared";

// 1.5.004: as abas sem material ficam esmaecidas na barra
describe("abas sem material", () => {
  const base = { running: false, disabled: ["terminologia", "verbetes"] as Tab[] };

  it("desligada nos Ajustes › Abas", () => {
    expect(tabOff({ id: "verbetes" }, base)).toContain("Ajustes › Abas");
    expect(tabOff({ id: "neo", count: 3 }, base)).toBeUndefined();
    expect(tabOff({ id: "verbetes" }, { ...base, running: true })).toContain("Desligada");
  });

  it("vazia nesta pesquisa", () => {
    expect(tabOff({ id: "expandida" }, base)).toBe("Sem material nesta pesquisa");
    expect(tabOff({ id: "expandida", count: 4 }, base)).toBeUndefined();
    expect(tabOff({ id: "geral" }, base)).toBeUndefined(); // sem número, mas sempre tem o que mostrar
    expect(tabOff({ id: "expandida" }, { ...base, running: true })).toBeUndefined(); // ainda chegando
    expect(tabOff({ id: "familia" }, base)).toBeUndefined(); // ainda não carregada
    expect(tabOff({ id: "familia" }, { ...base, alsoCounted: ["familia"] })).toBe("Sem material nesta pesquisa");
    expect(tabOff({ id: "compreensao" }, { ...base, skip: ["compreensao"] })).toBeUndefined();
    expect(tabOff({ id: "semantica" }, { ...base, failed: ["semantica"] })).toContain("falhou");
  });
});
