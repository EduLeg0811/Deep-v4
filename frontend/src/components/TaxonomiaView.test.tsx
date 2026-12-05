import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CitationsProvider } from "../lib/citations";
import type { CanonBase, Citation, TaxonomiaResult } from "../lib/types";
import { TaxonomiaView, taxonomiaCount } from "./TaxonomiaView";

const CITATIONS: Citation[] = [
  { id: "T1", source: "EC", indexId: "ec", title: "Verbete A", page: "10", text: "Texto original do trecho T1 sobre mecanismos." },
  { id: "T2", source: "EC", indexId: "ec", title: "Verbete B", page: "22", text: "Texto original do trecho T2 sobre mecanismos." },
  { id: "T3", source: "LO", indexId: "lo", title: "Pensata C", page: "45", text: "Texto original do trecho T3 singular." },
];

const CANON: CanonBase = {
  term: "Proéxis",
  max: 3,
  numbered: true,
  stats: { candidates: 3, rated: 3, belowMin: 0, duplicates: 0, canon: 3, pinned: 0 },
  items: CITATIONS.map((c) => ({ ...c, indexId: c.indexId ?? "ec", page: c.page ?? "", number: c.number ?? "", score: 8.5, level: 5 })),
};

const SAMPLE: TaxonomiaResult = {
  term: "Proéxis",
  totalItems: 3,
  criterioGeral: "Estratificação por mecanismo operacional e aportes únicos.",
  grupos: [
    {
      id: "mecanismos",
      titulo: "Mecanismos Operacionais",
      criterio: "Trechos que descrevem como o processo funciona na prática.",
      sintese: "O mecanismo exige planejamento prévio [T1] e execução contínua [T2].",
      items: ["T1", "T2"],
      subgrupos: [
        { titulo: "Planejamento", descricao: "Preparação intermissiva [T1].", items: ["T1"] },
        { titulo: "Execução", descricao: "Realização intrafísica [T2].", items: ["T2"] },
      ],
    },
  ],
  singulares: [
    { id: "T3", rotulo: "Ângulo Paragenético", nota: "Traz uma relação única com a paragenética." },
  ],
};

describe("TaxonomiaView", () => {
  it("conta blocos ativos + Aportes Singulares em taxonomiaCount", () => {
    expect(taxonomiaCount(undefined)).toBeUndefined();
    expect(taxonomiaCount(SAMPLE)).toBe(2);
    expect(taxonomiaCount({ ...SAMPLE, singulares: [] })).toBe(1);
    expect(taxonomiaCount({ ...SAMPLE, grupos: [], singulares: [] })).toBeUndefined();
  });

  it("exibe orientação quando a aba está desligada nos Ajustes", () => {
    const html = renderToStaticMarkup(<TaxonomiaView disabled />);
    expect(html).toContain("Ajustes › Abas › Taxonomia");
  });

  it("renderiza mapa taxonômico, bloco com critério, síntese [T#], subgrupos e Aportes Singulares", () => {
    const html = renderToStaticMarkup(
      <CitationsProvider items={CITATIONS}>
        <TaxonomiaView taxonomia={SAMPLE} canon={CANON} />
      </CitationsProvider>,
    );

    expect(html).toContain("Estratificação por mecanismo operacional e aportes únicos.");
    expect(html).toContain("Mecanismos Operacionais");
    expect(html).toContain("Trechos que descrevem como o processo funciona na prática.");
    expect(html).toContain("O mecanismo exige planejamento prévio");
    expect(html).toContain("Planejamento");
    expect(html).toContain("Execução");
    expect(html).toContain("Ver 2 trechos originais");
    expect(html).toContain("Aportes Singulares");
    expect(html).toContain("Ângulo Paragenético");
    expect(html).toContain("Traz uma relação única com a paragenética.");
    expect(html).toContain("Ler trecho");
  });
});
