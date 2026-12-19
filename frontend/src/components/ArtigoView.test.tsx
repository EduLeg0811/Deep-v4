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
      abertura: [
        {
          rotulo: "Sinonimologia",
          texto: "1. *tarefa energética pessoal* [T1].",
          citacoes: ["T1"],
        },
      ],
      secoes: [
        {
          subtitulo: "Dinâmica Energética e Regularidade",
          paragrafos: [
            {
              epigrafe: "Regularidade",
              texto: "A prática diária no mesmo horário consolida o campo energético assistencial [T2].",
              citacoes: ["T2"],
            },
            {
              epigrafe: "Criteriologia",
              texto: "Sob a ótica da Tenepessologia, destacam-se 2 requisitos operacionais:",
              citacoes: ["T2", "T3"],
              enumeracao: [
                {
                  titulo: "Assiduidade horária",
                  texto: "Prática diária no mesmo horário [T2].",
                  citacoes: ["T2"],
                },
                {
                  titulo: "Autodiscernimento",
                  texto: "Qualificação cosmoética da assistência [T3].",
                  citacoes: ["T3"],
                },
              ],
            },
          ],
          tabela: {
            titulo: "Quadro Sinótico Operacional",
            cabecalhos: ["Critério", "Condição", "Efeito"],
            linhas: [
              { criterio: "Ritmo", colunas: ["Horário fixo [T2].", "Campo consolidado [T2]."] },
              { criterio: "Lucidez", colunas: ["Autodiscernimento [T3].", "Assistência qualificada [T3]."] },
            ],
            citacoes: ["T2", "T3"],
          },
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
        paragrafos: 3,
        enumeracoes: 1,
        itensEnumerados: 2,
        tabelas: 1,
        lotesRedacao: 1,
        palavras: 64,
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
  it("renderiza título, especialidade, Definologia, abertura, enumerações, quadro e exportação Word (.docx)", () => {
    const html = renderToStaticMarkup(
      <CitationsProvider items={[]}>
        <ArtigoView research={SAMPLE_RESEARCH} />
      </CitationsProvider>,
    );
    expect(html).toContain("Tenepes");
    expect(html).toContain("Tenepessologia");
    expect(html).toContain("Definologia.");
    expect(html).toContain("Sinonimologia.");
    expect(html).toContain("Regularidade.");
    expect(html).toContain("Criteriologia.");
    expect(html).toContain("1.");
    expect(html).toContain("Assiduidade horária:");
    expect(html).toContain("Quadro Sinótico Operacional");
    expect(html).toContain("1 enumeração (2 itens)");
    expect(html).toContain("Referências do Corpus");
    expect(html).toContain("Baixar .docx");
    expect(html).toContain("gpt-6.2-sol");
    expect(html).not.toContain("Markdown");
  });

  it("numera com dois dígitos (01. a 10.) quando a enumeração possui 10 ou mais itens", () => {
    const decItems = Array.from({ length: 10 }, (_, i) => ({
      titulo: `Critério ${i + 1}`,
      texto: "Aplicação técnica diária [T2].",
      citacoes: ["T2"],
    }));
    const withTen: Research = {
      ...SAMPLE_RESEARCH,
      result: {
        ...SAMPLE_RESEARCH.result!,
        artigo: {
          ...SAMPLE_RESEARCH.result!.artigo!,
          secoes: [
            {
              subtitulo: "Decálogo Operacional",
              paragrafos: [
                {
                  epigrafe: "Decálogo",
                  texto: "Destacam-se 10 critérios:",
                  citacoes: ["T2"],
                  enumeracao: decItems,
                },
              ],
            },
          ],
        },
      },
    };
    const html = renderToStaticMarkup(
      <CitationsProvider items={[]}>
        <ArtigoView research={withTen} />
      </CitationsProvider>,
    );
    expect(html).toContain("01.");
    expect(html).toContain("10.");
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
    expect(html).toContain("Exportar insumos (.md)");
    expect(html).toContain(`/api/research/${before.id}/artigo/insumos.md`);
    expect(html).toContain("Compilar e redigir artigo");
    expect(html).toContain("6.2-sol");
    expect(html).toContain("Teático (Equilibrado)");
    expect(html).toContain("Completo");
    expect(html).toContain("Sobrescrito¹ + Bibliografia");
    expect(html).toContain("Texto dos parágrafos nas referências (.docx)");
    expect(html).toContain("Incluir textos");
  });

  it("renderiza o Diário da Redação em Tempo Real com prévia do plano, enumerações, lotes e placar da conferência", () => {
    let log = createInitialArtigoLog();
    log = applyArtigoStreamEvent(log, {
      type: "stage",
      stage: "insumos",
      status: "done",
      message: "Insumos compilados.",
      elapsedMs: 320,
      stageMs: 320,
      details: {
        canonTotal: 80,
        selecionados: 60,
        obras: 6,
        blocosUsados: 14,
        itensBlocos: 59,
        taxonomiaUsada: 7,
        singularesUsados: 12,
        eixos: ["Definição e Natureza"],
      },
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
        abertura: ["Sinonimologia"],
        enumeracoesPlanejadas: 4,
        secoes: [{ subtitulo: "Dinâmica Energética", epigrafes: ["Regularidade", "Criteriologia (enum.)"], refsCount: 8 }],
      },
    });
    log = applyArtigoStreamEvent(log, {
      type: "stage",
      stage: "conferencia",
      status: "done",
      message: "Conferência concluída.",
      elapsedMs: 8500,
      stageMs: 1200,
      details: { verificadas: 18, itensEnumerados: 10, pontes: 2, integrais: 17, nuances: 1, cortadas: 0 },
    });
    const html = renderToStaticMarkup(<ArtigoLogPanel log={log} defaultExpanded />);
    expect(html).toContain("Diário da Redação em Tempo Real");
    expect(html).toContain("14 blocos (59 itens)");
    expect(html).toContain("7 grupos taxonômicos + 12 singulares");
    expect(html).toContain("4 enumerações");
    expect(html).toContain("10 itens enumerados");
    expect(html).toContain("Tenepessologia");
    expect(html).toContain("Dinâmica Energética");
    expect(html).toContain("17 integrais");
  });
});
