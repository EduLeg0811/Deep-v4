import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CitationsProvider } from "../lib/citations";
import { DEFAULT_SETTINGS } from "../lib/settings";
import type { Research } from "../lib/types";
import { ArtigoView } from "./ArtigoView";
import { applyArtigoStreamEvent, ArtigoLogPanel, createInitialArtigoLog } from "./ArtigoLogPanel";

const SAMPLE_RESEARCH: Research = {
  id: "20261217-190000-a1b2c3",
  term: "Tenepes",
  query: "tenepes",
  status: "done",
  error: null,
  version: 1,
  createdAt: "2026-12-17T19:00:00",
  finishedAt: "2026-12-17T19:01:00",
  settings: DEFAULT_SETTINGS,
  steps: [],
  result: {
    modules: {},
    canon: {
      term: "Tenepes",
      stats: { candidates: 3, rated: 3, belowMin: 0, duplicates: 0, canon: 3, pinned: 1 },
      max: 400,
      numbered: true,
      items: [
        {
          id: "T1",
          source: "Enciclopédia da Conscienciologia",
          indexId: "ecwv",
          title: "TENEPES",
          page: "",
          number: "1042",
          text: "**Definologia.** A *tenepes* é a tarefa energética pessoal diária.",
        },
        {
          id: "T2",
          source: "Manual da Tenepes",
          indexId: "tnp",
          title: "05. HORÁRIO",
          page: "24",
          number: "188",
          text: "**Regularidade.** A prática diária consolida o campo energético.",
        },
        {
          id: "T3",
          source: "Homo sapiens reurbanisatus",
          indexId: "hsr",
          title: "467. RACIOCÍNIO",
          page: "1105",
          number: "28439",
          text: "**Discernimento.** O autodiscernimento qualifica a assistência.",
        },
      ],
    },
    artigo: {
      titulo: "Tenepes",
      especialidade: "Tenepessologia",
      binomio: false,
      definologia: {
        texto: "A *tenepes* é a tarefa energética pessoal, diária e interassistencial [T1].",
        citacoes: ["T1"],
      },
      secoes: [
        {
          subtitulo: "Dinâmica Energética e Regularidade",
          paragrafos: [
            {
              epigrafe: "Regularidade",
              texto: "A prática diária no mesmo horário consolida o campo energético assistencial [T2, T3].",
              citacoes: ["T2", "T3"],
            },
          ],
        },
      ],
      markdown: "# Tenepes",
      citacoes: ["T1", "T2", "T3"],
      citacoesBibliografia: {
        T1: {
          id: "T1",
          obra: "Enciclopédia da Conscienciologia",
          capitulo: "Tenepes",
          secao: "Definologia",
          pagina: "nº 1042",
          rotulo: "Enciclopédia da Conscienciologia, Tenepes, Definologia, nº 1042",
        },
        T2: {
          id: "T2",
          obra: "Manual da Tenepes",
          capitulo: "05. Horário",
          secao: "Regularidade",
          pagina: "p. 24",
          rotulo: "Manual da Tenepes, 05. Horário, Regularidade, p. 24",
        },
        T3: {
          id: "T3",
          obra: "Homo sapiens reurbanisatus",
          capitulo: "467. Raciocínio",
          secao: "Discernimento",
          pagina: "p. 1105",
          rotulo: "Homo sapiens reurbanisatus, 467. Raciocínio, Discernimento, p. 1105",
        },
      },
      referencias: ["VIEIRA, Waldo. *Manual da Tenepes* (1995). Unidades citadas: 05. Horário. (p. 24)"],
      estadoConferencia: "conferido",
      avisosConferencia: [],
      especialidadesDisponiveis: ["Tenepessologia", "Interassistenciologia"],
      params: {
        model: "gpt-6.2-sol",
        effort: "high",
        extensao: "padrao",
        enfoque: "teatico",
        especialidade: "",
        direcionamento: "",
      },
      stats: {
        secoes: 1,
        paragrafos: 2,
        palavras: 32,
        trechosCitados: 3,
        obrasCitadas: 3,
        frasesCortadas: 0,
        ms: 1200,
        custoUsd: 0.012,
        geradoEm: "2026-12-17T19:05:00",
      },
    },
  },
};

describe("ArtigoView", () => {
  it("renderiza título, especialidade, Definologia, epígrafes e exportação exclusiva em Word (.docx)", () => {
    const html = renderToStaticMarkup(
      <CitationsProvider items={[]}>
        <ArtigoView research={SAMPLE_RESEARCH} />
      </CitationsProvider>,
    );
    expect(html).toContain("Tenepes");
    expect(html).toContain("Tenepessologia");
    expect(html).toContain("Definologia.");
    expect(html).toContain("Regularidade.");
    expect(html).toContain("Referências do Corpus");
    expect(html).toContain("Baixar .docx");
    expect(html).toContain("gpt-6.2-sol");
    expect(html).not.toContain("Markdown");
  });

  it("abre o estúdio editorial com controles de modelo, esforço, extensão e enfoque antes da primeira geração", () => {
    const before: Research = {
      ...SAMPLE_RESEARCH,
      result: { ...SAMPLE_RESEARCH.result!, artigo: undefined },
    };
    const html = renderToStaticMarkup(
      <CitationsProvider items={[]}>
        <ArtigoView research={before} />
      </CitationsProvider>,
    );
    expect(html).toContain("Parâmetros da Redação Conscienciológica");
    expect(html).toContain("Compilar e redigir artigo");
    expect(html).toContain("6.2-sol");
    expect(html).toContain("Teático (Equilibrado)");
    expect(html).toContain("Completo");
    expect(html).toContain("Numerado [1] + Bibliografia");
  });

  it("renderiza o Diário da Redação em Tempo Real com prévia do plano, epígrafes e placar da conferência", () => {
    let log = createInitialArtigoLog();
    log = applyArtigoStreamEvent(log, {
      type: "stage",
      stage: "insumos",
      status: "done",
      message: "Dossiê compilado.",
      elapsedMs: 320,
      stageMs: 320,
      details: { canonTotal: 80, selecionados: 40, obras: 6, eixos: ["Definição e Natureza"] },
    });
    log = applyArtigoStreamEvent(log, {
      type: "stage",
      stage: "plano",
      status: "done",
      message: "Plano validado.",
      elapsedMs: 2400,
      stageMs: 2080,
      details: {
        especialidade: "Tenepessologia",
        definologiaRefs: ["T1", "T4"],
        secoes: [{ subtitulo: "Dinâmica Energética", epigrafes: ["Regularidade", "Discernimento"], refsCount: 4 }],
      },
    });
    log = applyArtigoStreamEvent(log, {
      type: "stage",
      stage: "conferencia",
      status: "done",
      message: "Conferência concluída.",
      elapsedMs: 8500,
      stageMs: 1200,
      details: { verificadas: 8, pontes: 2, integrais: 7, nuances: 1, cortadas: 0 },
    });
    const html = renderToStaticMarkup(<ArtigoLogPanel log={log} defaultExpanded />);
    expect(html).toContain("Diário da Redação em Tempo Real");
    expect(html).toContain("Tenepessologia");
    expect(html).toContain("Dinâmica Energética");
    expect(html).toContain("Regularidade.");
    expect(html).toContain("7 integrais");
  });
});
