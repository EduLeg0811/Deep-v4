import { describe, expect, it } from "vitest";
import { summarizeTelemetry } from "./telemetry";
import type { RuntimeMetrics } from "./types";

const BASE: RuntimeMetrics = {
  pipeline: { activeJobs: 0, runningJobs: 0, queuedJobs: 0, maxConcurrentJobs: 2, savedHistoryCached: 3 },
  mainserver: {
    decisions: { calls: 0, cacheHits: 0, cacheMisses: 0, hedges: 0, inFlight: 0, maxConcurrent: 0, p50Ms: 0, p95Ms: 0 },
    llm: { calls: 0, cacheHits: 0, hedges: 0, inFlight: 0, maxConcurrent: 0, p50Ms: 0, p95Ms: 0 },
  },
};

describe("summarizeTelemetry", () => {
  it("retorna null quando sem dados", () => {
    expect(summarizeTelemetry(null)).toBeNull();
    expect(summarizeTelemetry(undefined)).toBeNull();
  });

  it("mostra estado ocioso quando não há chamadas nem jobs", () => {
    const s = summarizeTelemetry(BASE)!;
    expect(s.busy).toBe(false);
    expect(s.line).toBe("Pronto · 0 em curso");
  });

  it("destaca jobs ativos, fila, em curso e p95 quando em execução", () => {
    const busy: RuntimeMetrics = {
      pipeline: { activeJobs: 2, runningJobs: 1, queuedJobs: 1, maxConcurrentJobs: 2, savedHistoryCached: 5 },
      mainserver: {
        decisions: { calls: 10, cacheHits: 5, cacheMisses: 5, hedges: 1, inFlight: 2, maxConcurrent: 4, p50Ms: 420, p95Ms: 1850 },
        llm: { calls: 6, cacheHits: 2, hedges: 0, inFlight: 3, maxConcurrent: 4, p50Ms: 900, p95Ms: 2400 },
      },
    };
    const s = summarizeTelemetry(busy)!;
    expect(s.busy).toBe(true);
    expect(s.line).toContain("1/2 jobs (+1 fila)");
    expect(s.line).toContain("5 em curso");
    expect(s.line).toContain("p95 2.4s");
    expect(s.tooltip).toContain("Pipeline: 1/2 em execução, 1 na fila");
  });
});

