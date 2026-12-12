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

  it("locução sem radical técnico: as expressões vão à base, e o centro diz LOCUÇÃO", () => {
    const words: OrbWord[] = [
      { form: "resgate da autocognição", docs: 1, layer: "infl", origin: "ia" },
      { form: "recuperação dos megacons", docs: 9, layer: "fam", origin: "locucao" },
      { form: "recuperar os cons magnos", docs: 4, layer: "fam", origin: "locucao" },
    ];
    const html = renderToStaticMarkup(
      <PorteiraFamilyMap term="recuperação de cons" words={words} step="amplo" off={new Set()} onToggle={vi.fn()} />,
    );
    expect(html).toContain("LOCUÇÃO");
    expect(html).toContain("Expressões da locução");
    expect(html).not.toContain("Matriz da locução");
  });

  it("cada fio lateral termina na borda de dentro da sua pílula, e o mais frequente é o mais grosso", () => {
    const words: OrbWord[] = [
      { form: "autoproéxis", docs: 229, layer: "fam", origin: "radical" },
      { form: "miniproéxis", docs: 2, layer: "fam", origin: "radical" },
    ];
    const html = renderToStaticMarkup(
      <PorteiraFamilyMap term="proéxis" root="proéx" words={words} step="amplo" off={new Set()} onToggle={vi.fn()} />,
    );
    const edges = [...html.matchAll(/<path d="M [^"]* C [^"]*, ([-\d.]+) ([-\d.]+)" fill="none"[^>]*stroke-width="([\d.]+)"/g)];
    const leaves = [...html.matchAll(/translate\(([-\d.]+), ([-\d.]+)\)"[^>]*role="checkbox"[\s\S]*?<rect x="([-\d.]+)"/g)];
    expect(edges).toHaveLength(2);
    for (const [, ex, ey] of edges) {
      const leaf = leaves.find((l) => Number(l[2]) === Number(ey));
      expect(leaf).toBeDefined();
      // a pílula da esquerda tem a borda de dentro em x + largura/2 = x - rect.x
      expect(Number(leaf![1]) - Number(leaf![3])).toBeCloseTo(Number(ex), 1);
    }
    expect(Number(edges[0][3])).toBeGreaterThan(Number(edges[1][3]));
  });

  it("enquanto os sinônimos chegam, o centro avisa e o gráfico fica ocupado", () => {
    const html = renderToStaticMarkup(
      <PorteiraFamilyMap term="proéxis" words={[]} step="amplo" off={new Set()} loadingSyn />,
    );
    expect(html).toContain("aria-busy=\"true\"");
    expect(html).toContain("buscando sinônimos e família…");
  });
});
