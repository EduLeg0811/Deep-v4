import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DimensoesView } from "../components/BlocosView";
import { dimensoes, dimensoesCount } from "./dimensoes";
import type { Bloco, BlocoItem } from "./types";

const it_ = (titulo: string, rotulo: string): BlocoItem =>
  ({ titulo, texto: `${titulo.toLowerCase()} [T1]`, tipo: "descricao", citacoes: ["T1"], rotulo, origem: "novo" });
const bl = (bloco: string, nome: string, itens: BlocoItem[]): Bloco =>
  ({ bloco, nome, itens, base: ["T1"], fraca: false, origens: ["novo"] });

const BLOCOS = {
  atributologia: bl("atributologia", "Atributologia", [it_("Lucidez", "exige"), it_("Hábito", "desenvolve")]),
  criteriologia: bl("criteriologia", "Criteriologia", [it_("Disciplina", "«exige»"), it_("Ruído", "impede")]),
  efeitologia: bl("efeitologia", "Efeitologia", [it_("Saúde", "Benefício")]),
  holossomatologia: bl("holossomatologia", "Holossomatologia", [it_("Cansaço", "o soma"), it_("Clima", "Energossoma"),
    it_("Visão", "paracérebro")]),
  paratecnologia: bl("paratecnologia", "Paratecnologia", [it_("Técnica", "exige")]),  // fora dos eixos
};

describe("1.6.011: a aba Dimensões", () => {
  it("junta os itens pelo rótulo entre blocos e tira os eixos vazios", () => {
    const d = dimensoes(BLOCOS);
    expect(d.map((x) => [x.id, x.itens.map((i) => i.item.titulo)])).toEqual([
      ["exige", ["Lucidez", "Disciplina"]], ["desenvolve", ["Hábito"]], ["impede", ["Ruído"]], ["beneficios", ["Saúde"]],
      ["soma", ["Cansaço"]], ["energossoma", ["Clima"]], ["paracerebro", ["Visão"]]]);  // «soma» não pega o energossoma
    expect(dimensoesCount(BLOCOS)).toBe(8);
    expect(dimensoesCount({})).toBeUndefined();
  });

  it("mostra o bloco de origem à direita de cada item", () => {
    const html = renderToStaticMarkup(<DimensoesView blocos={BLOCOS} />);
    expect(html).toContain(">Desenvolve <");
    expect(html).toContain(">Paracérebro <");
    expect(html.indexOf("lucidez [T1]")).toBeLessThan(html.indexOf(">Atributologia<"));
    expect(html).not.toContain("Técnica");
  });
});
