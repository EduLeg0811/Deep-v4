import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CitationsProvider } from "../lib/citations";
import type { CanonBase, Citation, TaxonomiaResult } from "../lib/types";
import { TaxonomiaView, taxonomiaCount, taxonomiaSubTabs } from "./TaxonomiaView";

const CITATIONS: Citation[] = [
  { id: "T1", source: "Enciclopédia da Conscienciologia — Waldo Vieira", indexId: "ec_wv", title: "Verbete A", page: "10", text: "**Planejamento.** Texto original do trecho T1 sobre mecanismos." },
  { id: "T2", source: "Dicionário de Argumentos da Conscienciologia", indexId: "dac", title: "Verbete B", page: "22", text: "Texto original do trecho T2 sobre execução." },
  { id: "T3", source: "Léxico de Ortopensatas", indexId: "lo", title: "Pensata C", page: "45", text: "Texto original do trecho T3 singular." },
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
      itemNotes: {
        T1: { epigrafe: "Planejamento", sintese: "O planejamento antecede a ressoma e orienta o curso existencial." },
        T2: { epigrafe: "Execução contínua", sintese: "A prática diária consolida a programação no intrafísico." },
      },
      subgrupos: [
        { titulo: "Fase Intermissiva", descricao: "Preparação antes da ressoma [T1].", items: ["T1"] },
        { titulo: "Fase Intrafísica", descricao: "Realização prática no cotidiano [T2].", items: ["T2"] },
      ],
    },
  ],
  singulares: [
    { id: "T3", rotulo: "Ângulo Paragenético", nota: "Traz uma relação única com a paragenética." },
  ],
};

describe("TaxonomiaView", () => {
  it("gera sub-abas dinâmicas (Mapa, blocos e Aportes Singulares) e conta corretamente", () => {
    expect(taxonomiaCount(undefined)).toBeUndefined();
    expect(taxonomiaCount(SAMPLE)).toBe(2);
    expect(taxonomiaCount({ ...SAMPLE, singulares: [] })).toBe(1);
    expect(taxonomiaCount({ ...SAMPLE, grupos: [], singulares: [] })).toBeUndefined();

    const subs = taxonomiaSubTabs(SAMPLE);
    expect(subs.map((s) => s.id)).toEqual(["mapa", "mecanismos", "singulares"]);
    expect(subs.map((s) => s.label)).toEqual(["Mapa", "Mecanismos Operacionais", "Aportes Singulares"]);
  });

  it("exibe orientação quando a aba está desligada nos Ajustes", () => {
    const html = renderToStaticMarkup(<TaxonomiaView disabled />);
    expect(html).toContain("Ajustes › Abas › Taxonomia");
  });

  it("renderiza sub-aba Mapa com eixo organizador e índice dos blocos", () => {
    const html = renderToStaticMarkup(
      <CitationsProvider items={CITATIONS}>
        <TaxonomiaView taxonomia={SAMPLE} canon={CANON} activeSubTab="mapa" />
      </CitationsProvider>,
    );

    expect(html).toContain("Estratificação por mecanismo operacional e aportes únicos.");
    expect(html).toContain("Mecanismos Operacionais");
    expect(html).toContain("Aportes Singulares");
    expect(html).toContain("Fase Intermissiva · Fase Intrafísica");
  });

  it("renderiza sub-aba de um bloco com subdivisões como cards e itens com epígrafe em negrito terminada em ponto", () => {
    const html = renderToStaticMarkup(
      <CitationsProvider items={CITATIONS}>
        <TaxonomiaView taxonomia={SAMPLE} canon={CANON} activeSubTab="mecanismos" />
      </CitationsProvider>,
    );

    expect(html).toContain("Mecanismos Operacionais");
    expect(html).toContain("Trechos que descrevem como o processo funciona na prática.");
    expect(html).toContain("Fase Intermissiva");
    expect(html).toContain("Fase Intrafísica");
    expect(html).toContain(">Planejamento.</strong>");
    expect(html).toContain("O planejamento antecede a ressoma e orienta o curso existencial.");
    expect(html).toContain(">Execução contínua.</strong>");
    expect(html).toContain("A prática diária consolida a programação no intrafísico.");
    expect(html).toContain("EC-WV");
    expect(html).toContain("DAC");
  });

  it("renderiza sub-aba Aportes Singulares com epígrafe em negrito terminada em ponto e nota", () => {
    const html = renderToStaticMarkup(
      <CitationsProvider items={CITATIONS}>
        <TaxonomiaView taxonomia={SAMPLE} canon={CANON} activeSubTab="singulares" />
      </CitationsProvider>,
    );

    expect(html).toContain("Aportes Singulares");
    expect(html).toContain(">Ângulo Paragenético.</strong>");
    expect(html).toContain("Traz uma relação única com a paragenética.");
    expect(html).toContain(">LO<");
  });
});
