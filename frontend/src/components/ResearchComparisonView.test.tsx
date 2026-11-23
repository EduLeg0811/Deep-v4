import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DEFAULT_SETTINGS } from "../lib/settings";
import type { Research } from "../lib/types";
import { ResearchComparisonView } from "./ResearchComparisonView";

describe("ResearchComparisonView", () => {
  it("renderiza cartão de comparação com botão inicial de seleção", () => {
    const research: Research = {
      id: "r-cur",
      term: "Consciência",
      query: "Consciência",
      status: "done",
      createdAt: "2026-11-23T19:00:00",
      finishedAt: "2026-11-23T19:00:10",
      error: null,
      version: 1,
      steps: [],
      settings: { ...DEFAULT_SETTINGS },
      result: { modules: {} },
    };
    const html = renderToStaticMarkup(<ResearchComparisonView research={research} />);
    expect(html).toContain("Comparar pesquisas salvas");
    expect(html).toContain("Escolher pesquisa de referência");
  });
});
