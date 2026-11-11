import { PROMPTS, type PromptKind } from "./prompts";
import {
  formatAiSubtitle,
  type AiResult,
  type ConsInsight,
  type ConsSectionResult,
  type DefinitionResult,
  type DefinitionSourceGroup,
  type EtymologyResult,
  type ExtractedQuery,
  type LlmModel,
  type ReasoningEffort,
  type SearchSettings,
  type WebCitation,
} from "./types";

// URL padrão do backend de produção (Main-Server).
// Pode ser sobrescrita localmente via variável de ambiente VITE_LEXICONS_BASE.
const DEFAULT_API_BASE = "https://main-server-vim3.onrender.com";
const configuredLexiconsBase = String(import.meta.env.VITE_LEXICONS_BASE || "").trim();
export const API_BASE = (configuredLexiconsBase || DEFAULT_API_BASE).replace(/\/+$/, "");
const DEFAULT_TIMEOUT_MS = 25_000;
const SPECIALTIES_TIMEOUT_MS = 35_000;

function createTimeoutSignal(signal?: AbortSignal, timeoutMs: number = DEFAULT_TIMEOUT_MS): {
  signal: AbortSignal;
  cleanup: () => void;
} {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => {
    controller.abort(new Error(`Tempo limite de ${timeoutMs / 1000}s excedido`));
  }, timeoutMs);

  const relayAbort = () => controller.abort(signal?.reason);
  if (signal?.aborted) {
    relayAbort();
  } else {
    signal?.addEventListener("abort", relayAbort, { once: true });
  }

  return {
    signal: controller.signal,
    cleanup: () => {
      clearTimeout(timeoutId);
      signal?.removeEventListener("abort", relayAbort);
    },
  };
}

async function readError(response: Response, fallback: string): Promise<string> {
  try {
    const ct = response.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
      const data = await response.json();
      return data?.detail || data?.message || data?.error || fallback;
    }
    const text = await response.text();
    return text || fallback;
  } catch {
    return fallback;
  }
}

export async function fetchOnlineDefinitions(
  query: string,
  signal?: AbortSignal,
): Promise<DefinitionResult> {
  const { signal: timedSignal, cleanup } = createTimeoutSignal(signal, 18_000);
  try {
    const url = `${API_BASE}/api/dictionary/online/search`;
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ term: query }),
      signal: timedSignal,
    });
    if (!res.ok) {
      throw new Error(await readError(res, `Erro ${res.status} na consulta aos dicionários online`));
    }
    const data = await res.json();
    const rawResults: Array<{
      source?: string;
      definitions?: string[];
      ok?: boolean;
      elapsed_ms?: number;
      error?: string;
    }> = data?.result?.results || [];

    const sourceGroups: DefinitionSourceGroup[] = rawResults.map((r) => ({
      source: String(r.source || "Dicionário"),
      definitions: Array.isArray(r.definitions) ? r.definitions : [],
      ok: Boolean(r.ok && r.definitions && r.definitions.length > 0),
      elapsed_ms: typeof r.elapsed_ms === "number" ? r.elapsed_ms : null,
      error: r.error || null,
    }));

    const allDefinitions = sourceGroups.flatMap((g) => (g.ok ? g.definitions : []));
    const summarySynonyms = data?.result?.summary?.synonyms || [];
    const summaryEtymology = data?.result?.summary?.etymology || null;

    return {
      term: query,
      definitions: allDefinitions,
      source_groups: sourceGroups,
      synonyms: summarySynonyms,
      etymology: summaryEtymology,
    };
  } finally {
    cleanup();
  }
}

export async function fetchDictionarySearch(
  query: string,
  settings: SearchSettings,
  signal?: AbortSignal,
) {
  const { signal: timedSignal, cleanup } = createTimeoutSignal(signal, 15_000);
  try {
    const url = new URL(`${API_BASE}/api/dictionary/search`);
    url.searchParams.set("q", query);
    url.searchParams.set("mode", "completo");
    url.searchParams.set("max_results", String(settings.maxResults));
    url.searchParams.set("context_radius", String(settings.contextRadius));
    url.searchParams.set("show_table", String(settings.showTable));

    const res = await fetch(url.toString(), { signal: timedSignal });
    if (!res.ok) {
      throw new Error(await readError(res, `Erro ${res.status} na consulta aos dicionários`));
    }
    return res.json();
  } finally {
    cleanup();
  }
}

export async function fetchEtymology(
  query: string,
  signal?: AbortSignal,
): Promise<EtymologyResult> {
  const { signal: timedSignal, cleanup } = createTimeoutSignal(signal, 15_000);
  try {
    const url = new URL(`${API_BASE}/api/dictionary/external/etimologia`);
    url.searchParams.set("palavra", query);
    const res = await fetch(url.toString(), { signal: timedSignal });
    if (!res.ok) throw new Error(await readError(res, `Erro ${res.status} na etimologia`));
    const data = await res.json();
    // O scraper devolve {input, source, result, debug} sob {ok, source, result};
    // EtymologyResult é plano. Isso não é novo desta migração — o scraper sempre
    // aninhou assim, e `data?.found` num objeto errado nunca lançava, só
    // silenciosamente virava "não encontrado".
    const scrape = data?.result ?? {};
    const nested = scrape?.result ?? {};
    const source = scrape?.source ?? {};
    const debug = scrape?.debug ?? {};
    return {
      term: nested.term ?? query,
      title: nested.title ?? query,
      found: Boolean(nested.found),
      etymology: nested.etymology ?? null,
      paragraphs: Array.isArray(nested.paragraphs) ? nested.paragraphs : [],
      source_name: source.name ?? "",
      source_url: source.url ?? null,
      cache_hit: typeof source.cache_hit === "boolean" ? source.cache_hit : null,
      elapsed_ms: typeof debug.elapsed_ms === "number" ? debug.elapsed_ms : null,
    };
  } finally {
    cleanup();
  }
}

export async function callAi(
  kind: PromptKind,
  term: string,
  signal?: AbortSignal,
  model: LlmModel = "gpt-6-luna",
  reasoningEffort: ReasoningEffort = "none",
  vectorStore: string = "none",
  consContext?: string,
): Promise<AiResult> {
  const { system, user } = PROMPTS[kind];
  const timeoutMs = kind === "especialidades" ? SPECIALTIES_TIMEOUT_MS : 30_000;
  const timeoutController = new AbortController();
  let timedOut = false;
  const relayAbort = () => timeoutController.abort(signal?.reason);
  if (signal?.aborted) relayAbort();
  else signal?.addEventListener("abort", relayAbort, { once: true });
  const timeoutId = setTimeout(() => {
    timedOut = true;
    timeoutController.abort(new Error(`Timeout de IA (${timeoutMs / 1000}s) excedido para ${kind}`));
  }, timeoutMs);

  let res: Response;
  const vectorStores = vectorStore && vectorStore !== "none" ? [vectorStore] : [];

  try {
    const effectiveEffort =
      model === "gpt-6-astra" && reasoningEffort === "none" ? "low" : reasoningEffort;

    res = await fetch(`${API_BASE}/api/llm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: timeoutController.signal,
      body: JSON.stringify({
        model,
        messages: [
          { role: "system", content: system },
          { role: "user", content: user(term, consContext) },
        ],
        verbosity: "low",
        reasoningEffort: effectiveEffort,
        ...(vectorStores.length > 0 ? { vectorStores } : {}),
      }),
    });
  } catch (error) {
    if (timedOut) {
      return {
        content: "",
        error: `A consulta de IA (${kind}) excedeu o tempo limite de resposta.`,
      };
    }

    throw error;
  } finally {
    clearTimeout(timeoutId);
    signal?.removeEventListener("abort", relayAbort);
  }

  if (!res.ok) {
    const msg = await readError(res, `Erro ${res.status} no serviço de IA`);

    return {
      content: "",
      error: msg,
    };
  }

  const data = await res.json();

  const rawContent: string =
    data?.content ??
    data?.output ??
    data?.message?.content ??
    data?.choices?.[0]?.message?.content ??
    data?.result ??
    "";

  const content = (typeof rawContent === "string" ? rawContent : JSON.stringify(rawContent))
    .replace(/【[^】]+】/g, "")
    .trim();

  const rawCitations = data?.citations ?? data?.meta?.web_citations;

  const citations: WebCitation[] = Array.isArray(rawCitations)
    ? rawCitations
      .map((citation: unknown) => {
        if (!citation || typeof citation !== "object") {
          return null;
        }

        const entry = citation as Record<string, unknown>;

        const url = typeof entry.url === "string" ? entry.url.trim() : "";

        if (!/^https?:\/\//i.test(url)) {
          return null;
        }

        const title = typeof entry.title === "string" ? entry.title.trim() : "";

        return {
          title: title || url,
          url,
        };
      })
      .filter((citation: WebCitation | null): citation is WebCitation => citation !== null)
    : [];

  const isRag = vectorStores.length > 0;

  return {
    content,
    citations,
    meta: data?.meta,
    error: data?.error ?? null,
    source_name: formatAiSubtitle(model, isRag),
    is_rag: isRag,
    model,
  };
}

function parseConsResponse(data: unknown, query: string): ConsSectionResult {
  if (typeof data === "string") {
    return { term: query, content: data, source_name: "Corpus Conscienciologia" };
  }
  if (!data || typeof data !== "object") {
    return { term: query, content: "", source_name: "Corpus Conscienciologia" };
  }

  const obj = data as Record<string, unknown>;
  const payload = obj.result ?? obj.data ?? obj;
  if (typeof payload === "string") {
    return { term: query, content: payload, source_name: "Corpus Conscienciologia", raw: data };
  }

  const sourceName =
    typeof obj.source_name === "string"
      ? obj.source_name
      : typeof (payload as Record<string, unknown>)?.source === "string"
        ? String((payload as Record<string, unknown>).source)
        : "Corpus Conscienciologia";

  const contentCandidate =
    (payload as Record<string, unknown>)?.content ??
    (payload as Record<string, unknown>)?.text ??
    (payload as Record<string, unknown>)?.definicao ??
    (payload as Record<string, unknown>)?.definologia ??
    (payload as Record<string, unknown>)?.output ??
    (payload as Record<string, unknown>)?.message;

  const sourceDetails =
    typeof obj.source_details === "string"
      ? obj.source_details
      : typeof (payload as Record<string, unknown>)?.source_details === "string"
        ? String((payload as Record<string, unknown>).source_details)
        : undefined;

  const sourceMetadata =
    obj.source_metadata && typeof obj.source_metadata === "object"
      ? (obj.source_metadata as Record<string, unknown>)
      : (payload as Record<string, unknown>)?.source_metadata &&
        typeof (payload as Record<string, unknown>).source_metadata === "object"
        ? ((payload as Record<string, unknown>).source_metadata as Record<string, unknown>)
        : undefined;

  const itemsCandidate = Array.isArray(payload)
    ? payload
    : Array.isArray((payload as Record<string, unknown>)?.items)
      ? ((payload as Record<string, unknown>).items as unknown[])
      : Array.isArray((payload as Record<string, unknown>)?.definitions)
        ? ((payload as Record<string, unknown>).definitions as unknown[])
        : Array.isArray((payload as Record<string, unknown>)?.synonyms)
          ? ((payload as Record<string, unknown>).synonyms as unknown[])
          : Array.isArray((payload as Record<string, unknown>)?.results)
            ? ((payload as Record<string, unknown>).results as unknown[])
            : null;

  const stringItems = itemsCandidate?.map((item) => {
    if (typeof item === "string") return item;
    if (item && typeof item === "object") {
      const itemObj = item as Record<string, unknown>;
      return String(
        itemObj.term ||
        itemObj.termo ||
        itemObj.texto ||
        itemObj.definition ||
        itemObj.synonym ||
        itemObj.content ||
        JSON.stringify(item),
      );
    }
    return String(item);
  });

  if (typeof contentCandidate === "string" && contentCandidate.trim()) {
    return {
      term: query,
      content: contentCandidate.trim(),
      items: stringItems && stringItems.length > 0 ? stringItems : undefined,
      source_name: sourceName,
      source_details: sourceDetails,
      source_metadata: sourceMetadata,
      raw: data,
    };
  }

  if (stringItems && stringItems.length > 0) {
    const markdownList = stringItems.map((item) => `- ${item}`).join("\n");
    return {
      term: query,
      content: markdownList,
      items: stringItems,
      source_name: sourceName,
      source_details: sourceDetails,
      source_metadata: sourceMetadata,
      raw: data,
    };
  }

  if (itemsCandidate && itemsCandidate.length === 0) {
    return {
      term: query,
      content: "",
      items: [],
      source_name: sourceName,
      source_details: sourceDetails,
      source_metadata: sourceMetadata,
      raw: data,
    };
  }

  return {
    term: query,
    content: typeof payload === "string" ? payload : "",
    source_name: sourceName,
    source_details: sourceDetails,
    source_metadata: sourceMetadata,
    raw: data,
  };
}

async function callConsApi(
  endpointName: "definologia_cons",
  query: string,
  signal?: AbortSignal,
): Promise<ConsSectionResult> {
  const { signal: timedSignal, cleanup } = createTimeoutSignal(signal, 25_000);
  try {
    const tryCall = async (ep: string) => {
      const url = `${API_BASE}/api/${ep}?term=${encodeURIComponent(query)}&q=${encodeURIComponent(query)}`;
      let res: Response;
      try {
        res = await fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            term: query,
            query,
            palavra: query,
          }),
          signal: timedSignal,
        });

        if (res.status === 405) {
          res = await fetch(url, {
            method: "GET",
            signal: timedSignal,
          });
        }
        return res;
      } catch (err) {
        if ((err as Error).name === "AbortError") throw err;
        throw new Error(`Falha na conexão com ${ep}: ${(err as Error).message}`);
      }
    };

    const res = await tryCall(endpointName);

    if (!res.ok) {
      if (res.status === 404 || res.status === 501) {
        throw new Error(
          `API "${endpointName}" em preparação no servidor (HTTP ${res.status}). Aguardando implantação da rota.`,
        );
      }
      const msg = await readError(res, `Erro ${res.status} em ${endpointName}`);
      throw new Error(msg);
    }

    const data = await res.json();
    return parseConsResponse(data, query);
  } finally {
    cleanup();
  }
}

export async function fetchDefinologiaCons(
  query: string,
  signal?: AbortSignal,
): Promise<ConsSectionResult> {
  return callConsApi("definologia_cons", query, signal);
}

const consInsightCache = new Map<string, ConsInsight>();

/**
 * Recupera o diagnóstico completo e contexto técnico do termo no corpus da Conscienciologia (< 15ms).
 * Retorna termo ajustado/canônico, se tem significado próprio no acervo, fonte e contexto resumido.
 */
export async function fetchConscienciologiaInsight(
  term: string,
  signal?: AbortSignal,
  vectorStore: string = "ALLWV",
): Promise<ConsInsight> {
  const cleanTerm = term.trim();
  if (!cleanTerm) {
    return {
      hasConsMeaning: false,
      term: "",
      matchedTerm: "",
      context: "",
      source: "none",
      sourceName: "Corpus Conscienciologia",
      relatedTerms: [],
    };
  }

  const cacheKey = `${cleanTerm.toLowerCase()}|${vectorStore}`;
  if (consInsightCache.has(cacheKey)) {
    return consInsightCache.get(cacheKey)!;
  }

  const timeoutController = new AbortController();
  const relayAbort = () => timeoutController.abort(signal?.reason);
  if (signal?.aborted) relayAbort();
  else signal?.addEventListener("abort", relayAbort, { once: true });
  const timeoutId = setTimeout(() => timeoutController.abort(), 3_500);

  try {
    const url = `${API_BASE}/api/cons/termo_contexto?term=${encodeURIComponent(cleanTerm)}`;
    const res = await fetch(url, {
      method: "GET",
      signal: timeoutController.signal,
    });

    if (res.ok) {
      const data = await res.json();
      const hasMeaning = Boolean(data?.has_cons_meaning);
      const rawContext = typeof data?.context === "string" ? data.context : "";
      const cleanContent = rawContext.replace(/【[^】]+】/g, "").trim();
      const matchedTerm = String(data?.matched_term || cleanTerm).trim();

      const insight: ConsInsight = {
        hasConsMeaning: hasMeaning,
        term: cleanTerm,
        matchedTerm: matchedTerm || cleanTerm,
        context: cleanContent,
        source: String(data?.source || (hasMeaning ? "corpus" : "none")),
        sourceName: String(data?.source_name || "Corpus Conscienciologia"),
        relatedTerms: Array.isArray(data?.related_terms) ? data.related_terms.map(String) : [],
        elapsedMs: typeof data?.elapsed_ms === "number" ? data.elapsed_ms : undefined,
      };

      consInsightCache.set(cacheKey, insight);
      return insight;
    }
  } catch (err) {
    console.warn("fetchConscienciologiaInsight: falha ao consultar contexto rápido no servidor:", err);
  } finally {
    clearTimeout(timeoutId);
    signal?.removeEventListener("abort", relayAbort);
  }

  const fallbackInsight: ConsInsight = {
    hasConsMeaning: false,
    term: cleanTerm,
    matchedTerm: cleanTerm,
    context: "",
    source: "none",
    sourceName: "Corpus Conscienciologia",
    relatedTerms: [],
  };
  consInsightCache.set(cacheKey, fallbackInsight);
  return fallbackInsight;
}

export async function fetchConscienciologiaContext(
  term: string,
  signal?: AbortSignal,
  vectorStore: string = "ALLWV",
): Promise<string> {
  const insight = await fetchConscienciologiaInsight(term, signal, vectorStore);
  return insight.context;
}

/**
 * Consulta o acervo ALLWV via LLM Luna (effort: low) com file search RAG.
 * Constrói a Definologia técnica clássica com base no corpus de Waldo Vieira.
 */
export async function fetchConsSynthesis(
  rawTerm: string,
  canonicalTerm: string,
  context?: string,
  signal?: AbortSignal,
): Promise<ConsSectionResult> {
  const targetTerm = (canonicalTerm || rawTerm).trim();
  const timeoutController = new AbortController();
  const relayAbort = () => timeoutController.abort(signal?.reason);
  if (signal?.aborted) relayAbort();
  else signal?.addEventListener("abort", relayAbort, { once: true });
  const timeoutId = setTimeout(() => timeoutController.abort(), 45_000);

  try {
    const promptDef = PROMPTS.cons_sintese;
    const res = await fetch(`${API_BASE}/api/llm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: timeoutController.signal,
      body: JSON.stringify({
        model: "gpt-6-luna",
        reasoningEffort: "low",
        verbosity: "low",
        vectorStores: ["ALLWV"],
        messages: [
          { role: "system", content: promptDef.system },
          { role: "user", content: promptDef.user(targetTerm, context) },
        ],
      }),
    });

    if (!res.ok) {
      const msg = await readError(res, `Erro ${res.status} no serviço de IA da Conscienciologia`);
      throw new Error(msg);
    }

    const data = await res.json();
    const rawContent: string =
      data?.content ??
      data?.output ??
      data?.message?.content ??
      data?.choices?.[0]?.message?.content ??
      "";

    const cleanContent = rawContent.replace(/【[^】]+】/g, "").trim();

    // Se houver cabeçalho ### DEFINOLOGIA, limpa
    const defMatch = cleanContent.match(/###\s*DEFINOLOGIA\s*([\s\S]*?)$/i);
    let defText = defMatch && defMatch[1] ? defMatch[1].trim() : cleanContent;

    // Normaliza para garantir o padrão canônico: **Definologia.** O/A *termo* é ...
    defText = defText.replace(/^#+\s*DEFINOLOGIA\s*:?\s*/i, "");
    defText = defText.replace(/^\*\*DEFINOLOGIA\*\*:?\s*/i, "");
    defText = defText.replace(/^Definologia\s*:\s*/i, "");
    defText = defText.trim();
    if (!/^\*\*Definologia\.\*\*/i.test(defText)) {
      if (/^\*\*Definologia[\s:.]*\*\*/i.test(defText)) {
        defText = defText.replace(/^\*\*Definologia[\s:.]*\*\*\s*:?\s*/i, "");
      }
      defText = `**Definologia.** ${defText}`;
    }

    const sourceDetails = `**${targetTerm}** ● *ConsBOT Luna 6 (effort: low)* ● Acervo Digital de Waldo Vieira (ALLWV)`;

    const definologia: ConsSectionResult = {
      term: rawTerm,
      content: defText,
      source_name: formatAiSubtitle("gpt-6-luna", true),
      source_details: sourceDetails,
      canonical_term: targetTerm,
      is_ai: true,
      model: "gpt-6-luna",
      is_rag: true,
      raw: data,
    };

    return definologia;
  } finally {
    clearTimeout(timeoutId);
    signal?.removeEventListener("abort", relayAbort);
  }
}

/**
 * Analisa a entrada do usuário, corrige erros de ortografia/digitação (especialmente neologismos
 * da Conscienciologia e vocabulário geral) e extrai o lema central se for pergunta ou frase,
 * utilizando gpt-6-luna (effort: none) com resposta estruturada.
 */
export async function extractSearchTerm(
  rawInput: string,
  signal?: AbortSignal,
): Promise<ExtractedQuery> {
  const trimmed = rawInput.trim();
  if (!trimmed) {
    return {
      raw: "",
      term: "",
      isQuestion: false,
      suggestConsBot: false,
      extracted: false,
      hasCorrection: false,
    };
  }

  const hasQuestionMark = /[?¿]/.test(trimmed);
  const startsWithQuestionTrigger =
    /^(o\s+que\s+(é|e|significa|quer\s+dizer)|qual\s+(é\s+|e\s+)?(o|a|os|as)|quais\s+(s[aã]o\s+)?(os|as)|como\s+(é|e|funciona|definir|fazer|praticar)|defina|definir|conceitue|explique|sin[oô]nimos?\s+de|ant[oô]nimos?\s+de|etimologia\s+de|significado\s+de|conceito\s+de)\b/i.test(
      trimmed,
    );

  // Classificador / Normalizador Ortográfico e Extrator via GPT-6-luna (effort: none)
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 3500); // 3.5s timeout de segurança

  let combinedSignal: AbortSignal = controller.signal;
  if (signal) {
    if (
      typeof (AbortSignal as unknown as { any?: (signals: AbortSignal[]) => AbortSignal }).any ===
      "function"
    ) {
      combinedSignal = (
        AbortSignal as unknown as { any: (signals: AbortSignal[]) => AbortSignal }
      ).any([signal, controller.signal]);
    } else {
      signal.addEventListener("abort", () => controller.abort(), { once: true });
    }
  }

  try {
    const res = await fetch(`${API_BASE}/api/llm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: combinedSignal,
      body: JSON.stringify({
        model: "gpt-6-luna",
        reasoningEffort: "none",
        verbosity: "low",
        maxOutputTokens: 150,
        responseSchema: {
          type: "object",
          properties: {
            termo_limpo: {
              type: "string",
              description:
                "O termo canônico com grafia correta em português ou na terminologia técnica (especialmente neologismos da Conscienciologia), sem aspas ou pontuação supérflua.",
            },
            houve_correcao: {
              type: "boolean",
              description:
                "Indica se a grafia original continha erro ortográfico, falta de acento essencial, gralha de digitação, hifenização indevida ou corruptela de neologismo.",
            },
            motivo_correcao: {
              type: "string",
              description:
                "Explicação sucinta do ajuste ortográfico realizado (ex: 'Grafia correta com ss: ressoma', 'Aglutinação sem hífen: autopesquisa', 'Correção ortográfica: exceção'). Deixar vazio se não houve correção.",
            },
            eh_pergunta: {
              type: "boolean",
              description: "Indica se a entrada do usuário era uma pergunta ou frase discursiva.",
            },
            sugerir_consbot: {
              type: "boolean",
              description:
                "Indica se a pergunta é reflexiva, procedural ou discursiva complexa (mais adequada ao ConsBOT).",
            },
          },
          required: [
            "termo_limpo",
            "houve_correcao",
            "motivo_correcao",
            "eh_pergunta",
            "sugerir_consbot",
          ],
          additionalProperties: false,
        },
        responseSchemaName: "normalizacao_lexicografica",
        responseSchemaDescription:
          "Normalização ortográfica e extração do vocábulo ou lema para consulta no agregador de dicionários LexiCons",
        systemPrompt: `Você é um normalizador ortográfico e extrator lexicográfico de elite para o agregador de dicionários LexiCons.
Sua função é preparar com rigor o termo ou conceito digitado pelo usuário para consulta em dicionários gerais e corpus especializado.

DIRETRIZES:
1. Extração de Termo / Lema:
   - Se o usuário digitou uma pergunta ou frase (ex: "o que é serenismo?", "qual a etimologia de mentalsoma?"), isole o termo principal ("serenismo", "mentalsoma") e marque eh_pergunta=true.
   - Se a pergunta for ampla, reflexiva, discursiva ou técnica prática (ex: "como praticar o estado vibracional?"), marque sugerir_consbot=true.

2. Detecção e Correção Ortográfica & Terminológica:
   - Verifique minuciosamente a grafia da entrada (erros de digitação, omissões, trocas de letras fonéticas, acentuação errada).
   - Terminologia da Conscienciologia (acervo ALLWV):
     * Acrônimos técnicos com sufixo "-éxis" (moratória, programação, inversão, reciclagem, dupla, grupo existencial):
       "morex" -> "moréxis", "proex" -> "proéxis", "invex" -> "invéxis", "recex" -> "recéxis", "duplex" -> "dupléxis", "grupex" -> "grupéxis".
     * Outros acrônimos técnicos: "teneps" / "teneppes" -> "tenepes", "ofiex" / "offiex" -> "ofiex".
     * Neologismos aglutinam SEM hífen: "auto-pesquisa" -> "autopesquisa", "macro-soma" -> "macrossoma", "para-percepção" -> "parapercepção", "cosmo-ética" -> "cosmoética".
     * Raízes e dígrafos canônicos: "rezoma"/"resoma" -> "ressoma", "olossoma" -> "holossoma", "dezoma"/"desoma" -> "dessoma", "energossoma" -> "energosoma", "parpsiquismo" -> "parapsiquismo", "holomemoria" -> "holomemória", "mentalsomatico" -> "mentalsomático".
   - Língua Portuguesa Geral:
     * Corrija erros ortográficos evidentes (ex: "excessão" -> "exceção", "anciedade" -> "ansiedade", "projeçiologia" -> "projeciologia").
   - Se houver correção ortográfica ou ajuste de grafia: defina houve_correcao=true e explique brevemente em motivo_correcao (ex: "Grafia canônica do acrônimo conscienciológico moréxis", "Correção ortográfica: exceção").
   - Se a grafia já estiver correta: defina houve_correcao=false e motivo_correcao="".

3. Termo Limpo:
   - termo_limpo deve conter APENAS o termo canônico resultante, em minúsculas (salvo siglas ou nomes próprios), sem aspas ou pontuação final.`,
        messages: [{ role: "user", content: trimmed }],
      }),
    });

    if (res.ok) {
      const data = await res.json();
      const content = data?.content || "{}";
      const parsed = typeof content === "string" ? JSON.parse(content) : content;
      const cleanTerm = String(parsed?.termo_limpo || "").trim();
      const houveCorrecao = Boolean(parsed?.houve_correcao);
      const motivoCorrecao = String(parsed?.motivo_correcao || "").trim();
      const ehPergunta = Boolean(parsed?.eh_pergunta);
      const sugerirConsBot = Boolean(parsed?.sugerir_consbot);

      const isDifferent =
        Boolean(cleanTerm) && cleanTerm.toLowerCase() !== trimmed.toLowerCase();
      const hasCorrection = houveCorrecao || (isDifferent && !ehPergunta);
      const extracted = Boolean(cleanTerm && (hasCorrection || isDifferent || ehPergunta));

      if (cleanTerm) {
        return {
          raw: trimmed,
          term: cleanTerm,
          isQuestion: ehPergunta,
          suggestConsBot: sugerirConsBot,
          extracted,
          hasCorrection,
          correctionReason:
            motivoCorrecao || (hasCorrection ? "Ajuste ortográfico" : undefined),
        };
      }
    }
  } catch {
    // Em caso de falha de rede ou timeout, prossegue silenciosamente com a busca original
  } finally {
    clearTimeout(timeoutId);
  }

  return {
    raw: trimmed,
    term: trimmed,
    isQuestion: hasQuestionMark || startsWithQuestionTrigger,
    suggestConsBot: false,
    extracted: false,
    hasCorrection: false,
  };
}
