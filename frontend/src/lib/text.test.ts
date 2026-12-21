import { describe, expect, it } from "vitest";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { lexicalHighlight } from "../components/results/Equivalents";
import { CorpusText, fold, foldChars, foldWords, formatEcAllParagraph, plain, stripCitations, termRegex, titleCase } from "./text";

describe("texto", () => {
  it("formata apenas a palavra inicial com sua pontuação na Argumentologia do EC-ALL", () => {
    const format = (text: string, recordId = "ec-all:v1680:argumentologia:pdflista:45", indexId = "ec-all") =>
      formatEcAllParagraph({ text, recordId, indexId, title: "Título" });
    expect(format("Culturologia: a cultura.")).toBe("**Culturologia:** a cultura.");
    expect(format("Ciência. Eis um exemplo.")).toBe("**Ciência.** Eis um exemplo.");
    expect(format("Culturologia:a cultura.")).toBe("**Culturologia:**a cultura.");
    expect(format("A. Marcador de lista.")).toBe("A. Marcador de lista.");
    expect(format("Cultura geral: um exemplo.")).toBe("Cultura geral: um exemplo.");
    expect(format("Eis a cultura. Ciência.")).toBe("Eis a cultura. Ciência.");
    expect(format("Culturologia: a cultura.", "ec-all:v1680:exemplologia")).toBe("Culturologia: a cultura.");
    expect(format("Culturologia: a cultura.", "ecwv:entry:1680:argumentologia", "ecwv")).toBe("Culturologia: a cultura.");
  });

  it("foldChars tira acentos sem mudar o comprimento", () => {
    const s = "Proéxis Cosmoética";
    expect(foldChars(s)).toBe("proexis cosmoetica");
    expect(foldChars(s)).toHaveLength(s.length);
  });

  it("titleCase deixa os conectores em minúscula", () => {
    expect(titleCase("paradireito e cosmoética")).toBe("Paradireito e Cosmoética");
    expect(titleCase("e depois")).toBe("E Depois");
  });

  it("termRegex casa o termo com e sem acento, e ignora o que vem depois de NOT", () => {
    const re = termRegex("proéxis NOT tenepes")!;
    expect(re).not.toBeNull();
    const test = (t: string) => new RegExp(re.source, re.flags.replace("g", "")).test(foldChars(t));
    expect(test("A Proexis grupal")).toBe(true);
    expect(test("só tenepes")).toBe(false);
  });

  it("termRegex trata curinga como prefixo", () => {
    const re = termRegex("projeç*")!;
    const test = (t: string) => new RegExp(re.source, re.flags.replace("g", "")).test(foldChars(t));
    expect(test("projeções conscientes")).toBe(true);
  });

  it("frase entre aspas vira uma alternativa só", () => {
    const re = termRegex('"projeção consciente" OR ev')!;
    const test = (t: string) => new RegExp(re.source, re.flags.replace("g", "")).test(foldChars(t));
    expect(test("a projeção consciente")).toBe(true);
    expect(test("o EV")).toBe(true);
  });

  it("termRegex separa o termo idêntico (grupo m) das variações (grupo v)", () => {
    const re = termRegex("assedio", ["assedios", "miniassedios"])!;
    const kinds = (t: string) => [...foldChars(t).matchAll(re)].map((m) => (m.groups?.v !== undefined ? "v" : "m"));
    expect(kinds("O Assédio")).toEqual(["m"]);
    expect(kinds("assédios e miniassédios")).toEqual(["v", "v"]);
    expect(kinds("desassédio, assedialidade")).toEqual(["v", "v"]); // mesmo radical
    expect(kinds("assim")).toEqual([]);
    expect(kinds("O ego")).toEqual([]); // radical curto: sem variações por radical
    expect([...foldChars("egos e ego").matchAll(termRegex("ego")!)].length).toBe(1);
  });

  it("realça o termo, a família e os sinônimos com classes distintas no card", () => {
    const re = lexicalHighlight("assistência", [
      { form: "assistencialidade", origin: "variant" },
      { form: "amparo", origin: "synonym" },
      { form: "ajuda mútua", origin: "ia" },
    ]);
    const html = renderToStaticMarkup(createElement(CorpusText, {
      text: "Assistência, assistencialidade, amparo e ajuda mútua. Assistente.", re,
    }));
    expect(html).toContain('<mark class="term">Assistência</mark>');
    expect(html).toContain('<mark class="term term-var">assistencialidade</mark>');
    expect(html).toContain('<mark class="term term-syn">amparo</mark>');
    expect(html).toContain('<mark class="term term-syn">ajuda mútua</mark>');
    expect(html).toContain("Assistente.</p>");
  });

  it("realça a locução e os termos positivos da sintaxe simbólica", () => {
    const re = termRegex('"sursum conscientia" | evolução & !tenepes')!;
    expect([...foldChars("SURSUM  CONSCIENTIA, evolução e tenepes").matchAll(re)].map(([match]) => match))
      .toEqual(["sursum  conscientia", "evolucao"]);
  });

  it("stripCitations e plain removem marcas do file search e asteriscos", () => {
    expect(stripCitations("Texto【4:0†fonte】 ok")).toBe("Texto ok");
    expect(plain("**negrito** e *itálico*")).toBe("negrito e itálico");
  });
});

describe("fold", () => {
  it("tira acentos e passa a minúsculas, sem mexer no resto", () => {
    expect(fold("Recéxis Intraconsciencial")).toBe("recexis intraconsciencial");
    expect(fold(" Ação ")).toBe(" acao ");
  });
  it("foldWords deixa só letras e números, com um espaço entre eles", () => {
    expect(foldWords("Auto-Recin (Ciclo)")).toBe("auto recin ciclo");
    expect(foldWords("  Megaconsciência!  ")).toBe("megaconsciencia");
  });
});
