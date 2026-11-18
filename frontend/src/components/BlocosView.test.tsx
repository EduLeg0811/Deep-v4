import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Arranjos, Bloco, BlocoItem } from "../lib/types";
import { BlocosArranjo, blocosOf, groupItems } from "./BlocosView";

const it_ = (titulo: string, texto: string, rotulo = ""): BlocoItem =>
  ({ titulo, texto, tipo: "descricao", citacoes: [], rotulo, origem: "novo" });
const bl = (bloco: string, itens: BlocoItem[], extra: Partial<Bloco> = {}): Bloco =>
  ({ bloco, nome: bloco, itens, base: ["T1"], fraca: false, origens: ["novo"], ...extra });

const DECL: Arranjos = {
  versao: "x",
  cards: [
    { id: "dossie_blocos", titulo: "Dossiê", blocos: ["definologia", "relacoes"], sintese: true, extras: [] },
    { id: "consciencia", titulo: "A consciência", blocos: ["atributologia"], sintese: false, extras: [] },
    { id: "valores", titulo: "Valores", blocos: ["cosmoeticologia"], sintese: false, extras: [] },
  ],
  arranjos: [{ id: "compreensao_blocos", titulo: "C", cards: ["dossie_blocos", "consciencia", "valores"], tipo: "aba" }],
  blocos: { definologia: { nome: "Definologia", responde: "" }, relacoes: { nome: "Relações conceituais", responde: "" },
    atributologia: { nome: "Atributologia", responde: "" }, cosmoeticologia: { nome: "Cosmoeticologia", responde: "" } },
};

describe("BlocosView", () => {
  it("agrupa pelo rótulo só quando ele classifica", () => {
    const attr = [it_("A", "a", "exige"), it_("B", "b", "exige"), it_("C", "c", "desenvolve"), it_("D", "d", "desenvolve")];
    expect(groupItems(attr).map((g) => [g.rotulo, g.itens.length])).toEqual([["exige", 2], ["desenvolve", 2]]);
    const viz = [it_("Vizinho", "x", "vizinho"), it_("Outro", "y", "outro")];  // rótulo = título, ou um por item
    expect(groupItems(viz)).toHaveLength(1);
    const campos = [it_("Holo", "x", "Holo"), it_("Física", "y", "externo")];
    expect(groupItems(campos).map((g) => g.rotulo)).toEqual(["", "externo"]);
  });

  it("monta o arranjo: a síntese no topo, os blocos com item e os vazios numa linha", () => {
    const blocos = { definologia: bl("definologia", [it_("Natureza", "é memória [T1]")], { sintese: "nuclear [T2]" }),
      relacoes: bl("relacoes", [], { meta: { vazio: "sem base" } }), atributologia: bl("atributologia", [it_("Lucidez", "exige [T3]", "exige")], { fraca: true }) };
    const html = renderToStaticMarkup(<BlocosArranjo decl={DECL} blocos={blocos}
      sinteses={{ dossie_blocos: { texto: "Síntese do card [T1].", citacoes: ["T1"] } }} />);
    expect(html).toContain("Síntese do card");
    expect(html).not.toContain("nuclear");  // com a síntese do card, a do bloco não se repete
    expect(html).toContain("Relações conceituais: sem base.");
    expect(html).toContain("base fraca");
    expect(html).toMatch(/Valores.*vazio/);  // recolhido, com a marca
  });

  it("oferece «Gerar» só onde dá: o não pertinente e o não pedido, não o sem base", () => {
    const blocos = { definologia: bl("definologia", [it_("Natureza", "é [T1]")]),
      relacoes: bl("relacoes", [], { meta: { vazio: "não pertinente", pertinencia: 0.12 } }),
      cosmoeticologia: bl("cosmoeticologia", [], { meta: { vazio: "sem base" } }) };
    const html = renderToStaticMarkup(<BlocosArranjo decl={DECL} blocos={blocos} onGerar={() => {}} />);
    expect(html).toContain("Relações conceituais: não pertinente (12%).<button");
    expect(html).toContain("Atributologia (não pedido nesta pesquisa).<button");
    expect(html).not.toMatch(/Valores [\s\S]*<button/);  // sem base: recolhido e sem botão
  });

  it("mostra as marcas da conferência", () => {
    const blocos = { atributologia: bl("atributologia", [{ ...it_("A", "a [T1]"), fronteira: "criteriologia" }],
      { meta: { reprovado: true, portao: 1 } }) };
    const html = renderToStaticMarkup(<BlocosArranjo decl={DECL} blocos={blocos} />);
    expect(html).toContain("fronteira?");
    expect(html).toContain("reprovado na conferência");
  });

  it("acha os blocos do conceito", () => {
    const all = { holomemória: {} };
    expect(blocosOf(all, "outra")?.term).toBe("holomemória");
    expect(blocosOf({ a: {}, b: {} }, "c")).toBeUndefined();
  });
});
