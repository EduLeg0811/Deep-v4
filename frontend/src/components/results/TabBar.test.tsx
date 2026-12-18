import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { groupOf, groupTabs, TAB_GROUPS, TabBar, type TabSpec } from "./TabBar";
import { TAB_REGISTRY, tabAllowedInMode, tabUsesCitePane } from "./tabsRegistry";
import type { Tab } from "./shared";

// todas as abas de `Tab` (results/shared.tsx): uma aba fora dos grupos sumiria da barra
const ALL: Record<Tab, true> = {
  geral: true, porteira: true, mapa: true, sintese: true, tipos_limites: true, funcionamento: true, manifestacao: true, consciencia: true,
  pratica: true, valores: true, campos_blocos: true, dimensoes: true, interrelacoes: true, terminologia: true, neo: true, hibrida: true, lexica: true,
  expandida: true, semantica: true, base: true, taxonomia: true, formas: true, verbetes: true, pensatas: true, grafo: true,
  tec: true, relatorio: true, artigo: true, caderno: true,
};

describe("grupos da barra (1.6.008)", () => {
  it("cada aba está em um grupo só, na ordem do pipeline", () => {
    const listed = TAB_GROUPS.flatMap((g) => g.tabs);
    expect(new Set(listed).size).toBe(listed.length);
    expect([...listed].sort()).toEqual((Object.keys(ALL) as Tab[]).sort());
    expect(TAB_GROUPS.map((g) => g.id)).toEqual(["bases", "termo", "verpon", "vitrines", "taxonomia", "blocos", "saida"]);
    expect(groupOf("interrelacoes")).toBe("blocos");
  });

  it("sem as abas ausentes, o grupo vazio some e a ordem é a do grupo", () => {
    const t = (id: Tab): TabSpec => ({ id, label: id, icon: null, tone: "sky" });
    const out = groupTabs([t("caderno"), t("grafo"), t("formas"), t("geral")]);
    expect(out.map((g) => [g.id, g.tabs.map((x) => x.id)])).toEqual([
      ["bases", ["geral"]], ["termo", ["formas", "grafo"]], ["saida", ["caderno"]],
    ]);
  });
});

describe("barra em dois níveis", () => {
  it("mostra os grupos e só as abas do grupo da aba ativa", () => {
    const t = (id: Tab, label: string): TabSpec => ({ id, label, icon: null, tone: "sky" });
    const html = renderToStaticMarkup(
      <TabBar tabs={[t("geral", "Visão geral"), t("lexica", "Léxica"), t("formas", "Formas"), t("terminologia", "Terminologia"),
        t("relatorio", "Relatório")]} tab="formas" onTab={() => {}} graphState={null} mode="cards" onMode={() => {}} />,
    );
    for (const g of ["Bases", "Termo", "Saída"]) expect(html).toContain(`>${g}<`);
    expect(html).not.toContain(">Verpon<"); // grupo sem abas nesta pesquisa
    expect(html).toContain(">Formas<");
    expect(html).toContain(">Terminologia<");
    expect(html).not.toContain(">Léxica<"); // de outro grupo: só na 2ª linha dele
  });
});

describe("registro tipado de abas (tabsRegistry)", () => {
  it("declara modos, introdução e política de citações, mantendo TEC apenas no modo profundo", () => {
    expect(tabAllowedInMode("tec", "deep")).toBe(true);
    expect(tabAllowedInMode("tec", "corpus")).toBe(false);
    expect(tabAllowedInMode("artigo", "deep")).toBe(true);
    expect(tabAllowedInMode("artigo", "corpus")).toBe(false);
    expect(groupOf("artigo")).toBe("saida");
    expect(tabUsesCitePane("artigo", "deep")).toBe(true);
    expect(tabUsesCitePane("tec", "deep")).toBe(true);
    expect(tabUsesCitePane("terminologia", "deep")).toBe(false);
    expect(tabUsesCitePane("semantica", "corpus")).toBe(true);
    expect(tabUsesCitePane("semantica", "deep")).toBe(false);
    for (const id of Object.keys(ALL) as Tab[]) {
      expect(TAB_REGISTRY[id].intro.title.length).toBeGreaterThan(0);
      expect(TAB_REGISTRY[id].intro.text.length).toBeGreaterThan(0);
    }
  });
});
