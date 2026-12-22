import type { Arranjos, ArtigoCitacaoWord, ArtigoEnfoque, ArtigoExtensao, ArtigoResult, Bloco, BotBenchmarkStatus, BotCompareResult, BotJudgeResult, BotSession, BotSessionSummary, BotSettings, BotStyle, BotTurnResponse, CardSintese, Citation, GraphData, GraphNode, GraphLink, GraphState, HistoryItem, LexicalItem, Options, Research, ResearchResultLlm, RuntimeMetrics, Settings, ThesaurusResult, ExpandResult, FamilyResult, ParagraphsResult, SearchPreview, CadernoState, CadernoQty, TemplateInfo, GlossaryMode, PorteiraMode, Presence, CorpusMatchOption, Cohesion, CorpusContext, QueryPlan, ClusterConfig, ClusterStatus } from "./types";
import type { PromptRow } from "./audit";
import type { CorpusIntegrity, ResearchComparison, TecCoverageItem, TecOccurrenceItem, TecStats, TecTechniqueDetail, TecTechniqueSummary, TechniqueInventory } from "./types";
import { registerFormDisplay } from "./forms";
import type { Triage } from "../components/porteira/concept";

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `Erro ${res.status}`;
    try {
      const data = await res.json();
      // a seleção de fontes recusada (vazia, fora do catálogo, Enciclopédia retirada) vem com a mensagem pronta
      msg = typeof data?.detail === "string" ? data.detail
        : typeof data?.detail?.mensagem === "string" ? data.detail.mensagem
          : JSON.stringify(data?.detail ?? data);
    } catch {
      /* corpo não-JSON */
    }
    throw new Error(msg);
  }
  const data = await res.json();
  // a grafia exibida das formas coladas pelo vocabulário (pesquisa, Thesaurus, porteira): ver lib/forms.ts
  if (data && typeof data === "object") registerFormDisplay(data.formDisplay ?? data.result?.formDisplay);
  return data as T;
}

export interface TermField {
  term: string;
  docs: number;
  forms: { form: string; layer: "nucleo" | "familia" | "vizinhanca" | "radical"; origin: string; docs: number; inflection?: boolean;
    /** 1.5.000, camada «radical»: as flexões do lema, o sentido conferido e o trecho da conferência. */
    variants?: string[]; sense?: "same" | "other" | "unknown"; snippet?: string;
    /** 1.5.025: o termo da família também é termo-cabeça próprio no Thesaurus (pode ser focado como principal). */
    isHead?: boolean }[];
  /** 1.5.000: o radical da família (decant-), na chamada com a IA. */
  radical?: { root: string; rootDisplay: string };
  /** Definologia canônica ou sentido de referência do glossário para ancorar o conceito na Porteira. */
  definition?: string;
  synonyms: { form: string; docs: number; reason?: string; origin?: "lexical" | "sinonimia" | "relacionada" | "ia" | string }[];
  /** 1.4.211: o termo tem mais de uma acepção no corpus; `estudada`, a que a IA propõe. */
  acepcoes?: { lista: { rotulo: string; descricao: string }[]; estudada: number };
  /** 1.5.025: aviso discreto quando a ampliação por IA falhou parcialmente. */
  aiError?: string;
  /** 1.5.035 (ADR 0003): a triagem dos candidatos na chamada com a IA (mesmo, vizinho, fora, incerto, contido). */
  triage?: Triage | null;
}

type TemplateKind = "caderno" | "megacons";

export type ArtigoStageId = "insumos" | "plano" | "redacao" | "conferencia" | "reparo" | "bibliografia" | "docx";

export type ArtigoStreamEvent =
  | {
      type: "stage";
      stage: ArtigoStageId;
      status: "running" | "done" | "skipped" | "error";
      message: string;
      elapsedMs: number;
      stageMs?: number;
      details?: Record<string, unknown>;
    }
  | {
      type: "done";
      artigo: ArtigoResult;
      citations: Citation[];
      llm?: ResearchResultLlm;
    }
  | {
      type: "error";
      message: string;
    };

const fieldInFlight = new Map<string, Promise<TermField>>();

export const api = {
  health: () => fetch("/api/health").then((r) => json<{ ok: boolean; mainServer: { ok: boolean; url: string }; runtime?: RuntimeMetrics }>(r)),
  metrics: () => fetch("/api/metrics").then((r) => json<RuntimeMetrics & { ok: boolean }>(r)),
  options: () => fetch("/api/options").then((r) => json<Options>(r)),
  getUserDefaults: () =>
    fetch("/api/settings/defaults").then((r) =>
      json<{ defaults: { deep?: Partial<Settings>; corpus?: Partial<Settings>; bot?: Partial<BotSettings> } }>(r),
    ),
  saveUserDefaults: (mode: "deep" | "corpus" | "bot", payload: Record<string, unknown>) =>
    fetch(`/api/settings/defaults/${mode}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then((r) => json<{ ok: boolean; defaults: { deep?: Partial<Settings>; corpus?: Partial<Settings>; bot?: Partial<BotSettings> } }>(r)),
  clearUserDefaults: (mode: "deep" | "corpus" | "bot") =>
    fetch(`/api/settings/defaults/${mode}`, { method: "DELETE" }).then((r) =>
      json<{ ok: boolean; defaults: { deep?: Partial<Settings>; corpus?: Partial<Settings>; bot?: Partial<BotSettings> } }>(r),
    ),
  arranjos: () => fetch("/api/arranjos").then((r) => json<Arranjos>(r)),
  thesaurus: (term: string, sources: string[] = []) => fetch(`/api/thesaurus?term=${encodeURIComponent(term)}&sources=${encodeURIComponent(sources.join(","))}`).then((r) => json<ThesaurusResult>(r)),
  thesaurusExpand: (q: string, related = false, sources: string[] = [], limit = 40) =>
    fetch(`/api/thesaurus/expand?q=${encodeURIComponent(q)}&related=${related}&sources=${encodeURIComponent(sources.join(","))}&limit=${limit}`).then((r) => json<ExpandResult>(r)),
  family: (term: string, sources: string[] = []) => fetch(`/api/family?term=${encodeURIComponent(term)}&sources=${encodeURIComponent(sources.join(","))}`).then((r) => json<FamilyResult>(r)),
  thesaurusParagraphs: (forms: string[], withForms: string[], limit: number, sourceIds: string[] = [], alsoForms: string[] = []) =>
    fetch("/api/thesaurus/paragraphs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ forms, withForms, alsoForms, limit, sourceIds }),
    }).then((r) => json<ParagraphsResult>(r)),
  history: () => fetch("/api/research").then((r) => json<{ items: HistoryItem[] }>(r)),
  get: (id: string) => fetch(`/api/research/${id}`).then((r) => json<Research>(r)),
  /** Verso do card: os pedidos inteiros enviados à LLM nas etapas dadas (e no conceito, na consulta «A e B»). */
  prompts: (id: string, steps: string[], part = "") =>
    fetch(`/api/research/${id}/prompts?step=${encodeURIComponent(steps.join(","))}&part=${encodeURIComponent(part)}`)
      .then((r) => json<{ prompts: PromptRow[] }>(r)),
  checkTerm: (term: string, glossaryMode?: GlossaryMode, porteiraMode?: PorteiraMode, sources: string[] = [], interpret = true, timeoutMs = 25_000,
    models: Record<string, string> = {}, llmCache = true, familyMax?: number) =>
    fetch("/api/check-term", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        term, glossaryMode, porteiraMode, sources, interpret, ...models, llmCache,
        ...(familyMax != null ? { familyMax } : {}),
      }),
      // a pesquisa não espera a porteira além disso (grafia e sinônimos pela IA, até ~15 s a frio, e as contagens);
      // numa frase ou pergunta, mais (1.4.158): a leitura da IA, a frio, pode passar disso
      signal: AbortSignal.timeout(timeoutMs),
    }).then((r) => json<{
      term: string; original: string; changed: boolean; reason: string;
      glossary: { original: string; typedFirst?: boolean; typedReason?: "contextual"; options: { term: string; note: string; recommended: boolean; kind?: "glossary" | "synonym"; contextual?: boolean }[] } | null;
      multi: { parts: string[]; cohesion?: Cohesion | null; joined?: boolean } | null;
      cohesion?: Cohesion | null;
      presence?: Presence | null;
      plan?: QueryPlan | null;
    }>(r)),
  /** Porteira: as formas literais do corpus para um termo que não aparece nas obras (pode levar alguns segundos). */
  corpusMatch: (term: string, sources: string[], useAi: boolean, models: Record<string, string> = {}) =>
    fetch("/api/corpus-match", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ term, sources, useAi, ...models }),  // os níveis rápido (1ª) e raciocínio (2ª tentativa)
      signal: AbortSignal.timeout(120_000), // dois modelos com file search, no pior caso
    }).then((r) => json<{ term: string; options: CorpusMatchOption[]; models: string[] }>(r)),
  /** Painel de citações: o parágrafo citado e até 5 vizinhos de cada lado (mais eventuais `extra` unidos), na ordem da obra. */
  /** O entorno de um parágrafo; com `revision` e `recordId` (da citação), o servidor confere que o parágrafo ainda é
   *  o citado (a posição só vale na mesma revisão do corpus). */
  corpusContext: (source: string, row: string | number, extra?: number[], check?: { revision?: string | null; recordId?: string }) => {
    const q = (extra?.length ? `&extra=${encodeURIComponent(extra.join(","))}` : "")
      + (check?.revision ? `&revision=${encodeURIComponent(check.revision)}` : "")
      + (check?.recordId ? `&recordId=${encodeURIComponent(check.recordId)}` : "");
    return fetch(`/api/corpus-context?source=${encodeURIComponent(source)}&row=${encodeURIComponent(String(row))}&n=5${q}`)
      .then((r) => json<CorpusContext>(r));
  },
  /** Busca Corpus: paginação real sob demanda numa obra além da reserva inicial. */
  corpusLexicalMore: (payload: {
    indexId: string;
    query: string;
    term?: string;
    ordering?: "bm25" | "explain" | "source_order";
    offset: number;
    limit: number;
    excludeRows: number[];
  }) =>
    fetch("/api/corpus/lexical-more", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then((r) => json<{ items: LexicalItem[]; total: number; hasMore: boolean }>(r)),
  clustersStatus: () => fetch("/api/clusters/status").then((r) => json<ClusterStatus>(r)),
  clustersConfig: (patch: Partial<ClusterConfig>) =>
    fetch("/api/clusters/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }).then((r) => json<{ config: ClusterConfig }>(r)),
  clustersBuild: (sources: string[] = [], rebuild = true) =>
    fetch("/api/clusters/build", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sources, rebuild }),
    }).then((r) => json<ClusterStatus>(r)),
  clustersCancel: () => fetch("/api/clusters/cancel", { method: "POST" }).then((r) => json(r)),
  /** O que a busca usaria para cada termo: consulta léxica e formas do Thesaurus (léxica e funil). */
  /** Porteira, «a ideia»: o campo semântico do termo (o Thesaurus e, com `ai`, os sinônimos sugeridos pela IA). */
  termField: (term: string, sources: string[], llmCache: boolean, ai: boolean, models: Record<string, string> = {},
    senseOptions?: { chooseSense?: boolean; sense?: string }) => {
    // 1.4.219: o mesmo pedido em andamento é compartilhado (o efeito montado duas vezes pedia tudo em dobro, inclusive
    // a chamada à IA dos sinônimos)
    const body = JSON.stringify({ term, sources, llmCache, ai, ...models, ...senseOptions });
    const going = fieldInFlight.get(body);
    if (going) return going;
    const p = fetch("/api/term-field", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      signal: AbortSignal.timeout(ai ? 90_000 : 15_000),
    }).then((r) => json<TermField>(r)).finally(() => fieldInFlight.delete(body));
    fieldInFlight.set(body, p);
    return p;
  },
  searchPreview: (terms: string[], s: Pick<Settings, "sources" | "lexicalStem" | "lexicalMatch">) =>
    fetch("/api/search-preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ terms, ...s }),
      signal: AbortSignal.timeout(10_000),
    }).then((r) => json<{ items: SearchPreview[] }>(r)),
  start: (term: string, settings: Partial<Settings>) =>
    fetch("/api/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ term, ...settings }),
    }).then((r) => json<Research>(r)),
  cancel: (id: string) => fetch(`/api/research/${id}/cancel`, { method: "POST" }).then((r) => json(r)),
  remove: (id: string) => fetch(`/api/research/${id}`, { method: "DELETE" }).then((r) => json(r)),
  clearHistory: () =>
    fetch("/api/history", { method: "DELETE" }).then((r) =>
      json<{ deleted: number; failed: number; running: number }>(r),
    ),
  openWord: (id: string) => fetch(`/api/research/${id}/open`, { method: "POST" }).then((r) => json(r)),
  docxUrl: (id: string) => `/api/research/${id}/docx`,
  /** Aba Caderno: seções disponíveis desta pesquisa e a escolha salva (ou a padrão). */
  caderno: (id: string) => fetch(`/api/research/${id}/caderno`).then((r) => json<CadernoState>(r)),
  corpusIntegrity: (source: string, afterId = 0) =>
    fetch(`/api/corpus/integridade?${new URLSearchParams({ source, afterId: String(afterId) })}`)
      .then((r) => json<CorpusIntegrity>(r)),
  compareResearch: (id: string, other: string) =>
    fetch(`/api/research/${id}/comparar/${other}`).then((r) => json<ResearchComparison>(r)),
  reportBotIssue: (id: string, payload: { messageIndex: number; claimId: string | null; reason: string; alternative: string }) =>
    fetch(`/api/bot/sessions/${id}/editorial`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    }).then((r) => json<{ status: string; reviews?: { note: string }[] }>(r)),
  advanceTechniqueInventory: (id: string, term: string, tec: boolean, restart = false, scope: "auto" | "canon" | "all" = "auto") =>
    fetch(`/api/research/${id}/inventario/tecnicas`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ term, tec, restart, scope }),
    }).then((r) => json<{ inventory: TechniqueInventory; citations: Citation[] }>(r)),
  tecStats: () => fetch("/api/tec/stats").then((r) => json<TecStats>(r)),
  tecRebuild: () => fetch("/api/tec/rebuild", { method: "POST" }).then((r) => json<{ ok: boolean; stats: TecStats; functions: string[] }>(r)),
  tecTechniques: (q = "", funcao = "") => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (funcao.trim()) params.set("funcao", funcao.trim());
    const qs = params.toString();
    return fetch(qs ? `/api/tec/techniques?${qs}` : "/api/tec/techniques")
      .then((r) => json<{ items: TecTechniqueSummary[]; functions: string[] }>(r));
  },
  tecTechnique: (techKey: string) =>
    fetch(`/api/tec/techniques/${encodeURIComponent(techKey)}`).then((r) => json<TecTechniqueDetail>(r)),
  tecOccurrences: (funcao = "", q = "", estado = "") => {
    const params = new URLSearchParams();
    if (funcao.trim()) params.set("funcao", funcao.trim());
    if (q.trim()) params.set("q", q.trim());
    if (estado.trim()) params.set("estado", estado.trim());
    const qs = params.toString();
    return fetch(qs ? `/api/tec/occurrences?${qs}` : "/api/tec/occurrences")
      .then((r) => json<{ items: TecOccurrenceItem[] }>(r));
  },
  tecCoverage: () => fetch("/api/tec/coverage").then((r) => json<{ items: TecCoverageItem[] }>(r)),
  /** ADR 0004, fase 6c: os blocos de um conceito redigidos sob demanda (e as sínteses refeitas). */
  gerarBlocos: (id: string, term: string, blocos: string[]) =>
    fetch(`/api/research/${id}/blocos`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ term, blocos }),
    }).then((r) => json<{ term: string; blocos: Record<string, Bloco>; sinteses: Record<string, CardSintese>; citations?: Citation[] }>(r)),
  gerarArtigo: (id: string, payload: {
    model: string;
    effort: "low" | "medium" | "high";
    extensao: ArtigoExtensao;
    enfoque: ArtigoEnfoque;
    especialidade: string;
    direcionamento: string;
    citacaoWord?: ArtigoCitacaoWord;
    incluirTrechosRef?: boolean;
    regenerar?: boolean;
  }) =>
    fetch(`/api/research/${id}/artigo`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then((r) => json<{ artigo: ArtigoResult; citations: Citation[]; llm?: ResearchResultLlm }>(r)),
  gerarArtigoStream: async (
    id: string,
    payload: {
      model: string;
      effort: "low" | "medium" | "high";
      extensao: ArtigoExtensao;
      enfoque: ArtigoEnfoque;
      especialidade: string;
      direcionamento: string;
      citacaoWord?: ArtigoCitacaoWord;
      incluirTrechosRef?: boolean;
      regenerar?: boolean;
    },
    onEvent: (ev: ArtigoStreamEvent) => void,
  ): Promise<{ artigo: ArtigoResult; citations: Citation[]; llm?: ResearchResultLlm }> => {
    const res = await fetch(`/api/research/${id}/artigo/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      await json(res);
    }
    const reader = res.body?.getReader();
    if (!reader) throw new Error("Stream indisponível no navegador.");
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult: { artigo: ArtigoResult; citations: Citation[]; llm?: ResearchResultLlm } | null = null;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let idx = buffer.indexOf("\n\n");
      while (idx !== -1) {
        const frame = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        idx = buffer.indexOf("\n\n");
        const dataLines = frame
          .split(/\r?\n/)
          .filter((l) => l.startsWith("data:"))
          .map((l) => l.slice(5).trim());
        if (!dataLines.length) continue;
        const parsed = JSON.parse(dataLines.join("\n")) as ArtigoStreamEvent;
        if (parsed.type === "error") throw new Error(parsed.message || "Falha ao gerar artigo.");
        if (parsed.type === "done") {
          finalResult = { artigo: parsed.artigo, citations: parsed.citations ?? [], llm: parsed.llm };
        }
        onEvent(parsed);
      }
    }
    if (!finalResult) throw new Error("A conexão foi encerrada antes da conclusão do artigo.");
    return finalResult;
  },
  artigoInsumosUrl: (id: string) => `/api/research/${id}/artigo/insumos.md`,
  artigoDocxUrl: (id: string, estilo?: ArtigoCitacaoWord, incluirTrechos?: boolean) => {
    const qs = new URLSearchParams();
    if (estilo) qs.set("estilo", estilo);
    if (incluirTrechos != null) qs.set("incluirTrechos", String(incluirTrechos));
    const q = qs.toString();
    return q ? `/api/research/${id}/artigo.docx?${q}` : `/api/research/${id}/artigo.docx`;
  },
  openArtigoWord: (id: string, estilo?: ArtigoCitacaoWord, incluirTrechos?: boolean) => {
    const qs = new URLSearchParams();
    if (estilo) qs.set("estilo", estilo);
    if (incluirTrechos != null) qs.set("incluirTrechos", String(incluirTrechos));
    const q = qs.toString();
    return fetch(
      q ? `/api/research/${id}/artigo/open?${q}` : `/api/research/${id}/artigo/open`,
      { method: "POST" },
    ).then((r) => json<{ ok: boolean; docxStale?: boolean }>(r));
  },
  saveCaderno: (id: string, sections: string[], counts: Record<string, CadernoQty> = {}, megacons = false) =>
    fetch(`/api/research/${id}/caderno`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sections, counts, megacons }),
    }).then((r) => json<{ ok: boolean; docxStale: boolean }>(r)),
  /** `kind`: o template do caderno comum ou o do MEGACONS (cada modo tem o seu). */
  template: (kind: TemplateKind = "caderno") => fetch(`/api/template?kind=${kind}`).then((r) => json<TemplateInfo>(r)),
  uploadTemplate: (file: File, kind: TemplateKind = "caderno") => {
    const body = new FormData();
    body.append("file", file);
    return fetch(`/api/template?kind=${kind}`, { method: "POST", body }).then((r) => json<TemplateInfo>(r));
  },
  resetTemplate: (kind: TemplateKind = "caderno") => fetch(`/api/template?kind=${kind}`, { method: "DELETE" }).then((r) => json<TemplateInfo>(r)),
  /** Definições do glossário que o corpus não sustentou (lista de revisão, para a curadoria). */
  glossaryReview: () => fetch("/api/glossary/review").then((r) => json<{ items: { term: string; matchedTerm: string }[] }>(r)),
  glossaryReviewCsv: "/api/glossary/review.csv",
  graph: (id: string) => fetch(`/api/research/${id}/graph`).then((r) => json<GraphState>(r)),
  buildGraph: (id: string, rebuild: boolean, wide = false) =>
    fetch(`/api/research/${id}/graph?rebuild=${rebuild}&wide=${wide}`, { method: "POST" }).then((r) => json<GraphState>(r)),
  expandGraph: (label: string, existing: string[], researchId?: string, existingLabels?: Record<string, string>,
    sources?: string[]) =>
    fetch("/api/graph/expand", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label, existing, researchId, existingLabels, sources }),
    }).then((r) =>
      json<{
        nodes: GraphNode[];
        links: GraphLink[];
        paragraphs: number;
        aliasesFor?: Record<string, string[]>;
        warnings?: string[];
      }>(r),
    ),
  saveGraph: (id: string, graph: GraphData) =>
    fetch(`/api/research/${id}/graph`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(graph),
    }).then((r) => json<{ ok: boolean; docxStale?: boolean }>(r)),
  botSessions: () => fetch("/api/bot/sessions").then((r) => json<{ items: BotSessionSummary[] }>(r)),
  botCreateSession: (style: BotStyle = "analitico", model?: string, effort?: string, sources?: string[]) =>
    fetch("/api/bot/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...(sources?.length ? { sources } : {}),
        style,
        ...(model ? { model } : {}),
        ...(effort ? { effort } : {}),
      }),
    }).then((r) => json<{ session: BotSession; citations: Citation[] }>(r)),
  botGetSession: (chatId: string) =>
    fetch(`/api/bot/sessions/${encodeURIComponent(chatId)}`).then((r) => json<{ session: BotSession; citations: Citation[] }>(r)),
  botDeleteSession: (chatId: string) =>
    fetch(`/api/bot/sessions/${encodeURIComponent(chatId)}`, { method: "DELETE" }).then((r) => json<{ ok: boolean }>(r)),
  botDocxUrl: (chatId: string) => `/api/bot/sessions/${encodeURIComponent(chatId)}/docx`,
  botCompare: (payload: {
    question: string;
    history?: { role: "user" | "assistant"; content: string }[];
    model?: string;
    effort?: string;
    vectorStore?: "default" | "none";
    vectorMaxResults?: number;
  }, signal?: AbortSignal) =>
    fetch("/api/bot/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    }).then((r) => json<BotCompareResult>(r)),
  botJudge: (payload: {
    question: string;
    botAnswer: string;
    standardAnswer: string;
    model?: string;
    effort?: string;
  }) =>
    fetch("/api/bot/judge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then((r) => json<BotJudgeResult>(r)),
  botBenchmarkStatus: () =>
    fetch("/api/bot/benchmark/status").then((r) => json<BotBenchmarkStatus>(r)),
  botBenchmarkLog: (payload: {
    origin?: "manual" | "batch";
    question: string;
    style: BotStyle;
    sources: string[];
    bot: Record<string, unknown>;
    standard: Record<string, unknown>;
    judge?: Record<string, unknown> | null;
  }) =>
    fetch("/api/bot/benchmark/log", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then((r) => json<{ ok: boolean; stats: BotBenchmarkStatus["log"] }>(r)),
  botBenchmarkStart: (payload: {
    count: number;
    sources: string[];
    styles: BotStyle[];
    vectorStores: ("default" | "none")[];
    botModel?: string;
    botEffort?: string;
    compareModel?: string;
    compareEffort?: string;
    runJudge?: boolean;
    grid?: boolean;
  }) =>
    fetch("/api/bot/benchmark/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then((r) => json<BotBenchmarkStatus>(r)),
  botBenchmarkCancel: () =>
    fetch("/api/bot/benchmark/cancel", { method: "POST" }).then((r) => json<{ ok: boolean }>(r)),
  botBenchmarkClear: () =>
    fetch("/api/bot/benchmark/logs", { method: "DELETE" }).then((r) => json<{ ok: boolean; removed: number; stats: BotBenchmarkStatus["log"] }>(r)),
  botBenchmarkDownloadUrl: () => "/api/bot/benchmark/logs/download",
  botSendMessage: async (
    chatId: string,
    question: string,
    opts: {
      style?: BotStyle;
      model?: string;
      effort?: string;
      lexLimit?: number;
      semLimit?: number;
      candidateBudget?: number;
      resultLimit?: number;
      minRelevance?: number;
      sourceWeights?: Record<string, number>;
      onStatus?: (msg: string) => void;
      signal?: AbortSignal;
    } = {},
  ): Promise<BotTurnResponse> => {
    const res = await fetch(`/api/bot/sessions/${encodeURIComponent(chatId)}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        ...(opts.style ? { style: opts.style } : {}),
        ...(opts.model ? { model: opts.model } : {}),
        ...(opts.effort ? { effort: opts.effort } : {}),
        ...(opts.lexLimit != null ? { lexLimit: opts.lexLimit } : {}),
        ...(opts.semLimit != null ? { semLimit: opts.semLimit } : {}),
        ...(opts.candidateBudget != null ? { candidateBudget: opts.candidateBudget } : {}),
        ...(opts.resultLimit != null ? { resultLimit: opts.resultLimit } : {}),
        ...(opts.minRelevance != null ? { minRelevance: opts.minRelevance } : {}),
        ...(opts.sourceWeights ? { sourceWeights: opts.sourceWeights } : {}),
        stream: true,
      }),
      signal: opts.signal,
    });
    if (!res.ok) return json<BotTurnResponse>(res);
    const ctype = res.headers.get("content-type") || "";
    if (!ctype.includes("text/event-stream") || !res.body) return json<BotTurnResponse>(res);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let result: BotTurnResponse | null = null;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        let ev = "message";
        const dataLines: string[] = [];
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) ev = line.slice(6).trim();
          else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
        }
        if (!dataLines.length) continue;
        const parsed = JSON.parse(dataLines.join("\n"));
        if (ev === "status" && typeof parsed?.message === "string") opts.onStatus?.(parsed.message);
        else if (ev === "error") throw new Error(String(parsed?.detail || "Falha ao responder."));
        else if (ev === "done") result = parsed as BotTurnResponse;
      }
    }
    if (!result) throw new Error("Resposta interrompida antes da conclusão.");
    return result;
  },
};

type ResearchStepsPatch = Pick<Research, "id" | "status" | "queued" | "error" | "finishedAt" | "version" | "steps">;
type ResearchDeltaPatch = ResearchStepsPatch & { resultDelta: Partial<NonNullable<Research["result"]>> };

/** Acompanha a pesquisa por SSE; devolve a função para encerrar a escuta.
 *  `onSteps`: atualizações leves apenas de andamento (`event: steps`, sem reenviar `result`).
 *  `onDelta`: atualizações incrementais de chaves alteradas de `result` (`event: delta`). */
export function follow(
  id: string,
  onUpdate: (r: Research) => void,
  onEnd: () => void,
  onSteps?: (patch: ResearchStepsPatch) => void,
  onConnection?: (state: "connected" | "reconnecting" | "missing") => void,
  onDelta?: (patch: ResearchDeltaPatch) => void,
): () => void {
  let es: EventSource | null = null;
  let stopped = false;
  let retries = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const stop = () => {
    stopped = true;
    clearTimeout(timer);
    es?.close();
    es = null;
  };
  const publish = (r: Research) => {
    registerFormDisplay(r.result?.formDisplay);
    onUpdate(r);
    if (r.status !== "running") {
      stop();
      onEnd();
    }
  };
  const retry = () => {
    if (stopped) return;
    const delay = Math.min(1000 * 2 ** retries, 15000);
    retries = Math.min(retries + 1, 4);
    timer = setTimeout(recover, delay);
  };
  const recover = async () => {
    const response = await fetch(`/api/research/${id}`).catch(() => null);
    if (stopped) return;
    if (response?.status === 404) {
      stop();
      onConnection?.("missing");
      onEnd();
      return;
    }
    const result = response?.ok ? await json<Research>(response).catch(() => null) : null;
    if (stopped) return;
    if (!result || result.id !== id) {
      retry();
      return;
    }
    publish(result);
    if (!stopped) open();
  };
  const open = () => {
    const stream = new EventSource(`/api/research/${id}/events`);
    es = stream;
    const received = () => {
      retries = 0;
      onConnection?.("connected");
    };
    stream.onmessage = (ev) => {
      if (stopped || es !== stream) return;
      try {
        const data = JSON.parse(ev.data) as Research;
        if (data.id !== id) { reconnect(); return; }
        received();
        publish(data);
      } catch { reconnect(); }
    };
    stream.addEventListener("steps", (ev) => {
      if (stopped || es !== stream) return;
      try {
        const patch = JSON.parse((ev as MessageEvent).data) as ResearchStepsPatch;
        if (patch.id !== id || patch.status !== "running") { reconnect(); return; }
        received();
        onSteps?.(patch);
      } catch { reconnect(); }
    });
    stream.addEventListener("delta", (ev) => {
      if (stopped || es !== stream) return;
      try {
        const patch = JSON.parse((ev as MessageEvent).data) as ResearchDeltaPatch;
        if (patch.id !== id || !patch.resultDelta) { reconnect(); return; }
        received();
        if (patch.resultDelta.formDisplay) registerFormDisplay(patch.resultDelta.formDisplay);
        onDelta?.(patch);
      } catch { reconnect(); }
    });
    const reconnect = () => {
      if (stopped || es !== stream) return;
      stream.close();
      es = null;
      onConnection?.("reconnecting");
      retry();
    };
    stream.onerror = reconnect;
  };
  open();
  return stop;
}
