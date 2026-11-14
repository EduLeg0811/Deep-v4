import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { NO_SOURCES } from "../lib/config";
import type { Research, Step } from "../lib/types";
import { buildPanelSteps, DRAWER_LINGER_MS, Drawer, drawerExitSpec, DrawerTrigger, drawerStatus } from "./Drawer";
import { computeProgress, Progress, STEP_META } from "./Progress";

function makeResearch(overrides: Partial<Research> = {}): Research {
  return {
    id: "r-panel",
    term: "proéxis",
    query: "proéxis",
    status: "running",
    createdAt: "2026-11-14T06:00:00-03:00",
    finishedAt: null,
    error: null,
    version: 1,
    settings: {
      lexicalPerSource: 20,
      semanticMinScore: 0.35,
      model: "gpt-6-luna",
      effort: "medium",
      dossieEffort: "high",
      viewMode: "cards",
      searchType: "hybrid",
      lexicalMatch: "auto",
      lexicalStem: true,
      ordering: "explain",
      displayOrder: "source",
      sources: ["lo", "hse"],
      graphPrefetch: true,
      showcaseTotal: 10,
      thesaurusRelated: 12,
      comparisonTables: true,
      glossaryMode: "canonical",
      aiPool: 60,
      aiTotal: 180,
      aiCanon: 40,
      aiCanonCut: 4,
      reasoningModel: "gpt-6-luna",
      llmCache: true,
      termScope: "campo",
    },
    steps: [
      { id: "contexto", label: "Preparando a pesquisa", status: "done", detail: "2 obras", ms: 210 },
      { id: "dossie", label: "Dossiê", status: "running", detail: "Sintetizando…", ms: null, progress: 0.5 },
      { id: "neologia", label: "Neologia: o termo no corpus", status: "pending", detail: "", ms: null },
      { id: "semantica", label: "Busca semântica", status: "skipped", detail: "Não será processada: tipo léxica", ms: null },
      { id: "sistema", label: "Sistematização", status: "skipped", detail: "Não será processada: desativado", ms: null },
    ],
    ...overrides,
  } as Research;
}

describe("Progress & Drawer (Painel da pesquisa)", () => {
  it("calcula % apenas sobre etapas ativas (sem inflar com skipped) e registra neologia e revisao em STEP_META", () => {
    expect(STEP_META.neologia).toBeDefined();
    expect(STEP_META.revisao).toBeDefined();
    expect(STEP_META.relatorio).toBeDefined();
    const steps: Step[] = makeResearch().steps;
    const prog = computeProgress(steps);
    expect(prog.total).toBe(3);
    expect(prog.completed).toBe(1);
    expect(prog.skipped).toHaveLength(2);
    // (1 + 0.5 + 0) / 3 = 50% (antes somaria 2 skipped => 70%)
    expect(prog.pct).toBe(50);

    const html = renderToStaticMarkup(<Progress compact steps={steps} queued />);
    expect(html).toContain("50%");
    expect(html).toContain("1/3 etapas");
    expect(html).toContain("50%</span>");
    expect(html).toContain("Na fila: aguardando vaga no servidor");
    expect(html).toContain("2 etapas desativadas nos Ajustes");
  });

  it("respeita __none__ em Obras, exibe estado do grafo com erro e destaca resumo/ações", () => {
    const r = makeResearch({
      status: "done",
      finishedAt: "2026-11-14T06:00:42-03:00",
      interrupted: true,
      settings: { ...makeResearch().settings, sources: [NO_SOURCES] },
      result: {
        modules: {},
        llm: { calls: 8, cachedCalls: 2, inputTokens: 12000, outputTokens: 3400, cost: 0.0412, promptsVersion: "v1.5" },
      } as Research["result"],
    });
    expect(drawerStatus(r, "error")).toBe("warn");
    const steps = buildPanelSteps(r, "error");
    expect(steps.find((s) => s.id === "grafo")).toMatchObject({
      status: "error",
      detail: "Falha ao construir o grafo em segundo plano.",
    });

    const html = renderToStaticMarkup(
      <Drawer
        research={r}
        graphState="error"
        open
        pinned
        canPin
        onClose={vi.fn()}
        onTogglePin={vi.fn()}
        onCancel={vi.fn()}
        onResume={vi.fn()}
        allSources={[{ indexId: "lo", label: "Léxico de Ortopensatas" }]}
      />,
    );
    expect(html).toContain("Obras · nenhuma");
    expect(html).toContain("Nenhuma obra selecionada nesta pesquisa.");
    expect(html).not.toContain("Léxico de Ortopensatas");
    expect(html).toContain("Campo Semântico");
    expect(html).toContain("US$");
    expect(html).toContain("Retomar");
    expect(html).toContain("Copiar diagnóstico");
    expect(html).toContain("Falha ao construir o grafo em segundo plano.");
  });

  it("mostra percentual e etapa ativa no DrawerTrigger quando em execução", () => {
    const running = makeResearch();
    const triggerRun = renderToStaticMarkup(<DrawerTrigger research={running} onClick={vi.fn()} />);
    expect(triggerRun).toContain("50% · Dossiê");

    const queued = makeResearch({ queued: true });
    const triggerQueue = renderToStaticMarkup(<DrawerTrigger research={queued} onClick={vi.fn()} />);
    expect(triggerQueue).toContain("Na fila…");
  });

  it("aguarda 2 s e usa saída lenta no fechamento automático quando concluído sem avisos", () => {
    expect(DRAWER_LINGER_MS).toBe(2000);
    const fast = drawerExitSpec(false);
    const slow = drawerExitSpec(true);
    expect(slow.panelTransition.duration).toBeGreaterThan(fast.panelTransition.duration);
    expect(slow.panel.y).toBeLessThan(0);
    expect(slow.panel.scale).toBeLessThan(1);

    const done = makeResearch({
      status: "done",
      finishedAt: "2026-11-14T06:01:00-03:00",
      steps: [{ id: "contexto", label: "Preparando a pesquisa", status: "done", detail: "2 obras", ms: 210 }],
    });
    const flutuante = renderToStaticMarkup(
      <Drawer research={done} open pinned={false} canPin autoClosing onClose={vi.fn()} onTogglePin={vi.fn()} onCancel={vi.fn()} />,
    );
    expect(flutuante).toContain("Concluída");
    expect(flutuante).toContain("recolhendo…");

    const fixado = renderToStaticMarkup(
      <Drawer research={done} open pinned canPin autoClosing onClose={vi.fn()} onTogglePin={vi.fn()} onCancel={vi.fn()} />,
    );
    expect(fixado).not.toContain("recolhendo…");
  });
});
