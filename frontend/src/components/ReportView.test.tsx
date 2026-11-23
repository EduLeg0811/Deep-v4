import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DEFAULT_SETTINGS } from "../lib/settings";
import type { Research, ResearchResult } from "../lib/types";
import { ReportView } from "./ReportView";

function makeResearch(result: Partial<ResearchResult>): { research: Research; result: ResearchResult } {
  const fullResult: ResearchResult = { modules: {}, ...result };
  const research: Research = {
    id: "r1",
    term: "Consciência",
    query: "Consciência",
    status: "done",
    createdAt: "2026-11-23T19:00:00",
    finishedAt: "2026-11-23T19:00:10",
    error: null,
    version: 1,
    steps: [],
    settings: { ...DEFAULT_SETTINGS },
    result: fullResult,
  };
  return { research, result: fullResult };
}

describe("ReportView (revisão do corpus e escopo)", () => {
  it("exibe revisão desconhecida quando ausente", () => {
    const { research, result } = makeResearch({});
    const html = renderToStaticMarkup(<ReportView research={research} result={result} />);
    expect(html).toContain("Revisão do corpus");
    expect(html).toContain("revisão desconhecida");
  });

  it("exibe múltiplas revisões e escopo explícito vazio", () => {
    const { research, result } = makeResearch({
      scope: { sources: [], explicitEmpty: true },
      provenance: { corpusRevisions: ["ec-rev-2", "lo-rev-1"] },
    });
    const html = renderToStaticMarkup(<ReportView research={research} result={result} />);
    expect(html).toContain("múltiplas revisões (ec-rev-2, lo-rev-1)");
    expect(html).toContain("nenhuma selecionada");
  });
});
