import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { OrbWord } from "./FieldOrbit";
import { PorteiraFamilyMap } from "./PorteiraFamilyMap";

describe("PorteiraFamilyMap (SVG adaptativo)", () => {
  it("renderiza diagrama SVG morfológico centrado no radical para conceito simples", () => {
    const words: OrbWord[] = [
      { form: "programação existencial", docs: 120, layer: "infl", origin: "expansion" },
      { form: "autoproéxis", docs: 45, layer: "fam", origin: "radical" },
      { form: "proexologia", docs: 80, layer: "fam", origin: "radical" },
    ];
    const html = renderToStaticMarkup(
      <PorteiraFamilyMap
        term="proéxis"
        root="proéx"
        words={words}
        step="amplo"
        off={new Set()}
        onToggle={vi.fn()}
        loading={false}
        loadingSyn={false}
      />,
    );
    expect(html).toContain("<svg");
    expect(html).toContain("proéx-");
    expect(html).toContain("Mesmo conceito");
    expect(html).toContain("Prefixados");
    expect(html).toContain("Sufixados");
  });

  it("renderiza diagrama SVG centrado na locução para conceito composto (Curso Intermissivo)", () => {
    const words: OrbWord[] = [
      { form: "ci", docs: 324, layer: "infl", origin: "expansion" },
      { form: "curso pré-somático", docs: 2, layer: "infl", origin: "ia" },
      { form: "intermissivista", docs: 949, layer: "fam", origin: "radical" },
      { form: "intermissiologia", docs: 167, layer: "fam", origin: "radical" },
      { form: "Colheita Intermissiva", docs: 4, layer: "fam", origin: "locucao" },
    ];
    const html = renderToStaticMarkup(
      <PorteiraFamilyMap
        term="curso intermissivo"
        root="intermiss"
        words={words}
        step="amplo"
        off={new Set()}
        onToggle={vi.fn()}
        loading={false}
        loadingSyn={false}
      />,
    );
    expect(html).toContain("<svg");
    expect(html).toContain(">curso<");
    expect(html).toContain(">intermissivo<");
    expect(html).toContain("Mesmo conceito");
    expect(html).toContain("Radical intermiss-");
    expect(html).toContain("Matriz da locução");
    expect(html).toContain(">intermiss</tspan><tspan fill=\"var(--tone-sage-fg)\" font-weight=\"400\">ivista</tspan>");
  });
});
