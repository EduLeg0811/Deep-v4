import { describe, expect, it } from "vitest";
import { toggleTabRows, type CadernoRow } from "./CadernoView";

const sample = (): CadernoRow[] => [
  { id: "sist:definologia", label: "Definologia", tab: "sist", tabLabel: "Sistematização", hint: "", on: true },
  { id: "sist:caracterologia", label: "Caracterologia", tab: "sist", tabLabel: "Sistematização", hint: "", on: true },
  { id: "lexexp:lo", label: "Léxico de Ortopensatas", tab: "expandida", tabLabel: "Léxica expandida", hint: "", on: true },
];

describe("CadernoView.toggleTabRows", () => {
  it("desmarca toda a seção quando todos os itens estão marcados e remarca se algum estiver desmarcado", () => {
    const off = toggleTabRows(sample(), "sist");
    expect(off.map((r) => [r.id, r.on])).toEqual([
      ["sist:definologia", false],
      ["sist:caracterologia", false],
      ["lexexp:lo", true],
    ]);

    // Apenas um item marcado -> alternar marca todos da seção
    const partial = off.map((r) => (r.id === "sist:definologia" ? { ...r, on: true } : r));
    const on = toggleTabRows(partial, "sist");
    expect(on.map((r) => [r.id, r.on])).toEqual([
      ["sist:definologia", true],
      ["sist:caracterologia", true],
      ["lexexp:lo", true],
    ]);
  });
});
