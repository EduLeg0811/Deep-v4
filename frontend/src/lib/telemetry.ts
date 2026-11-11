import type { EndpointTelemetry, RuntimeMetrics } from "./types";

function cachePct(ep: EndpointTelemetry): number | null {
  const total = ep.calls + ep.cacheHits;
  return total > 0 ? Math.round((100 * ep.cacheHits) / total) : null;
}

export interface TelemetrySummary {
  line: string;
  tooltip: string;
  busy: boolean;
}

/** Formata o resumo compacto da telemetria operacional do backend para o rodapé da barra lateral. */
export function summarizeTelemetry(rt: RuntimeMetrics | null | undefined): TelemetrySummary | null {
  if (!rt) return null;
  const { pipeline: p, mainserver: m } = rt;
  const inFlight = m.llm.inFlight + m.decisions.inFlight;
  const busy = p.runningJobs > 0 || p.queuedJobs > 0 || inFlight > 0;

  const parts: string[] = [];
  if (p.runningJobs > 0 || p.queuedJobs > 0) {
    parts.push(`${p.runningJobs}/${p.maxConcurrentJobs} jobs` + (p.queuedJobs > 0 ? ` (+${p.queuedJobs} fila)` : ""));
  }
  if (inFlight > 0) {
    parts.push(`${inFlight} em curso`);
  }
  const peakP95 = Math.max(m.decisions.p95Ms || 0, m.llm.p95Ms || 0);
  if (peakP95 > 0) {
    parts.push(`p95 ${peakP95 >= 1000 ? `${(peakP95 / 1000).toFixed(1)}s` : `${peakP95}ms`}`);
  }
  const llmPct = cachePct(m.llm);
  const decPct = cachePct(m.decisions);
  const cacheStr = llmPct != null || decPct != null
    ? `cache ${llmPct ?? 0}% LLM / ${decPct ?? 0}% dec`
    : null;
  if (!busy && cacheStr) parts.push(cacheStr);

  const line = parts.length ? parts.join(" · ") : "Pronto · 0 em curso";

  const tooltipLines = [
    `Pipeline: ${p.runningJobs}/${p.maxConcurrentJobs} em execução, ${p.queuedJobs} na fila, ${p.savedHistoryCached} no cache de histórico`,
    `LLM: ${m.llm.inFlight} ativas (máx ${m.llm.maxConcurrent}), ${m.llm.calls} chamadas, ${m.llm.cacheHits} hits${llmPct != null ? ` (${llmPct}%)` : ""}, p50 ${m.llm.p50Ms}ms / p95 ${m.llm.p95Ms}ms, hedges ${m.llm.hedges}`,
    `Decisions: ${m.decisions.inFlight} ativas (máx ${m.decisions.maxConcurrent}), ${m.decisions.calls} chamadas, ${m.decisions.cacheHits} hits${decPct != null ? ` (${decPct}%)` : ""}, p50 ${m.decisions.p50Ms}ms / p95 ${m.decisions.p95Ms}ms, hedges ${m.decisions.hedges}`,
  ];
  return { line, tooltip: tooltipLines.join("\n"), busy };
}

