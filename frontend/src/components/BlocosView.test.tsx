import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Arranjos, Bloco, BlocoItem } from "../lib/types";
import { BlocoSection, BlocosArranjo, BlocosDoCard, blocosOf, cardCount, groupItems } from "./BlocosView";
import { dimensoes } from "../lib/dimensoes";
import { BLOCO_TABS } from "./results/shared";
import { BLOCO_CARDS } from "../lib/tabs";

const it_ = (titulo: string, texto: string, rotulo = ""): BlocoItem =>
  ({ titulo, texto, tipo: "descricao", citacoes: [], rotulo, origem: "novo" });
const bl = (bloco: string, itens: BlocoItem[], extra: Partial<Bloco> = {}): Bloco =>
  ({ bloco, nome: bloco, itens, base: ["T1"], fraca: false, origens: ["novo"], ...extra });

const DECL: Arranjos = {
  versao: "x",
  cards: [
    { id: "sintese", titulo: "Dossiê", blocos: ["definologia", "relacoes"], sintese: true, extras: [] },
    { id: "consciencia", titulo: "A consciência", blocos: ["atributologia"], sintese: false, extras: [] },
    { id: "valores", titulo: "Valores", blocos: ["cosmoeticologia"], sintese: false, extras: [] },
  ],
  arranjos: [{ id: "compreensao_blocos", titulo: "C", cards: ["sintese", "consciencia", "valores"], tipo: "aba" }],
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
    // 5 veículos com um singleton (mentalsoma = 1) continua agrupando os demais
    const holo = [
      it_("V1", "a", "soma"), it_("V2", "b", "soma"),
      it_("V3", "c", "energossoma"), it_("V4", "d", "psicossoma"),
      it_("V5", "e", "mentalsoma"), it_("V6", "f", "paracérebro"),
    ];
    expect(groupItems(holo).map((g) => [g.rotulo, g.itens.length])).toEqual([
      ["soma", 2], ["energossoma", 1], ["psicossoma", 1], ["mentalsoma", 1], ["paracérebro", 1],
    ]);
  });

  it("expõe Caracterologia e Técnicas da Conscienciologia na aba Dimensões", () => {
    const blocos = {
      caracterologia: bl("caracterologia", [
        it_("Q1", "é qualificador [T1]", "qualificador"),
        it_("F1", "é função [T2]", "função"),
      ]),
      tecnicas_conscienciologia: bl("tecnicas_conscienciologia", [
        it_("Técnica X", "é a técnica [T3]", "é a técnica"),
        it_("Técnica Y", "usa como instrumento [T4]", "instrumento"),
      ]),
    };
    const ids = dimensoes(blocos).map((d) => d.id);
    expect(ids).toEqual(["qualificadores", "funcoes", "e_a_tecnica", "instrumento_tecnica"]);
  });

  it("monta o arranjo: a síntese no topo, os blocos com item e os vazios numa linha", () => {
    const blocos = { definologia: bl("definologia", [it_("Natureza", "é memória [T1]")], { sintese: "nuclear [T2]" }),
      relacoes: bl("relacoes", [], { meta: { vazio: "sem base" } }), atributologia: bl("atributologia", [it_("Lucidez", "exige [T3]", "exige")], { fraca: true }) };
    const html = renderToStaticMarkup(<BlocosArranjo decl={DECL} blocos={blocos}
      sinteses={{ sintese: { texto: "Síntese do card [T1].", citacoes: ["T1"] } }} />);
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

describe("1.6.009: uma aba por card, um card por bloco", () => {
  it("as abas dos blocos são os cards-receita", () => {
    expect([...BLOCO_TABS]).toEqual(BLOCO_CARDS.map((c) => c.id));
  });

  it("cada bloco vira um card; o vazio pede «Gerar»", () => {
    const blocos = { definologia: bl("definologia", [it_("Natureza", "é memória [T1]")]) };  // relacoes: não pedido
    const html = renderToStaticMarkup(<BlocosDoCard decl={DECL} card="sintese" blocos={blocos} onGerar={() => {}}
      sinteses={{ sintese: { texto: "Síntese do card [T1].", citacoes: ["T1"] } }} />);
    expect(html).toContain("Dossiê: síntese");
    expect(html).toContain("Natureza");
    expect(html).toContain("Sem conteúdo: não pedido nesta pesquisa");
    expect(html).toContain("Gerar");
    expect(html).not.toContain("Atributologia");  // outro card, outra aba
    expect(cardCount(DECL, "sintese", blocos)).toBe(1);
    expect(cardCount(DECL, "valores", blocos)).toBeUndefined();
  });
});

describe("1.6.010: o rótulo do item", () => {
  it("vai à margem direita, depois da frase, sem virar subtítulo", () => {
    const attr = [it_("Lucidez", "exige foco [T1]", "exige"), it_("Calma", "exige paz [T2]", "exige"),
      it_("Hábito", "desenvolve [T3]", "desenvolve"), it_("Rotina", "desenvolve [T4]", "desenvolve")];
    const html = renderToStaticMarkup(<BlocoSection bloco={bl("atributologia", attr)} nome="Atributologia" withSintese={false} />);
    expect(html.indexOf("exige foco")).toBeLessThan(html.indexOf(">Exige<"));
    expect(html).toContain("shrink-0");
    expect(html.match(/>Exige</g)).toHaveLength(2);  // um por item, nenhum cabeçalho de grupo
  });
});
