import { Search } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import type { ExpandResult, ThesaurusResult } from "../lib/types";
import { useFetch } from "../lib/useFetch";
import { ConceptPanel, ReadingPane, ScopeBadge, type ReadSpec } from "./ConceptPanel";
import { commonTerms } from "./results/PairLinks";
import { SidePanelLayout } from "./SidePanel";

// Resultados já calculados (por conceito/consulta, obras e limite): trocar de seleção ou de aba não recalcula.
// Chamadas em andamento também são compartilhadas, para o pré-cálculo e a escolha do usuário não duplicarem o trabalho.
const CACHE = new Map<string, ExpandResult>();
const INFLIGHT = new Map<string, Promise<ExpandResult>>();
const cacheKey = (q: string, sources: string[], limit: number) => [q.trim().toLowerCase(), [...sources].sort().join(","), limit].join("|");

const pickedOf = (scope: string[], total: number) => (scope.length > 0 && (!total || scope.length < total) ? scope : []);

/** Guarda um resultado já calculado pelo backend (a consulta inteira da pesquisa), para a aba não recalculá-lo. */
export function seedThesaurus(query: string, scope: string[], totalSources: number, limit: number, expand: ExpandResult) {
  CACHE.set(cacheKey(query, pickedOf(scope, totalSources), limit), expand);
}

function fetchExpand(q: string, sources: string[], limit: number): Promise<ExpandResult> {
  const k = cacheKey(q, sources, limit);
  const hit = CACHE.get(k);
  if (hit) return Promise.resolve(hit);
  const pending = INFLIGHT.get(k);
  if (pending) return pending;
  const p = api.thesaurusExpand(q, true, sources, limit)
    .then((r) => { CACHE.set(k, r); return r; })
    .finally(() => INFLIGHT.delete(k));
  INFLIGHT.set(k, p);
  return p;
}

/** Quantos cards da aba têm dados (a regra do ThesaurusView/ConceptPanel): por conceito reconhecido, Termo (se o termo
 *  exato ocorre), Formas de uso (se há formas) e «Termos que andam com…» (se há relacionados); mais os cards extras com
 *  conteúdo (Termos Associados) e o painel de leitura, se há parágrafos para ler. Card vazio não conta. */
export function thesaurusCardCount(expand: ExpandResult | undefined, extraCards: number): number | undefined {
  if (!expand?.available) return undefined;
  const known = (expand.concepts ?? []).filter((c) => c.known);
  const occurs = (l: { forms: { docs: number }[] }) => l.forms.some((f) => f.docs > 0);
  let reading = false;
  const n = known.reduce((n, c) => {
    const exact = c.layers.filter((l) => l.kind === "exact" && occurs(l)).length > 0;
    const forms = c.layers.some((l) => l.kind !== "exact" && l.forms.length > 0);
    reading ||= c.layers.some(occurs);
    return n + (exact ? 1 : 0) + (forms ? 1 : 0) + (c.relations?.related?.length ? 1 : 0);
  }, 0);
  return n + extraCards + (reading ? 1 : 0) || undefined;
}

/** Aba Thesaurus: à esquerda os controles (conceito, formas, termos relacionados); à direita, fixo, o painel de leitura. */
export function ThesaurusView({ terms, preloaded, scope = [], allSources = [], extra, relatedLimit = 80, prefetch = [], onBridge }: {
  terms: string[]; preloaded?: { lookup: ThesaurusResult; expand: ExpandResult }; scope?: string[];
  allSources?: { indexId: string; label: string }[];
  /** Cards a mais, dispostos junto com os do tesauro (ex.: Termos Associados). */
  extra?: ReactNode;
  /** Quantos termos relacionados pedir (Ajustes). */
  relatedLimit?: number;
  /** Outras consultas a calcular em segundo plano (os demais conceitos de uma pesquisa com vários), para a troca ser instantânea. */
  prefetch?: string[];
  /** Pesquisa sobre a relação: os termos que andam com todos os conceitos levam o selo «ponte», que abre a aba
   *  Interrelações (onde estão as Pontes). */
  onBridge?: () => void;
}) {
  const totalSources = allSources.length;
  const labels = useMemo(() => Object.fromEntries(allSources.map((s) => [s.indexId, s.label])), [allSources]);
  // obras escolhidas nos Ajustes (todas ou nenhuma marcada = corpus inteiro, sem alternância)
  const picked = pickedOf(scope, totalSources);
  const [wide, setWide] = useState(false);
  const sources = wide ? [] : picked;
  const original = terms[0] ?? "";
  const [query, setQuery] = useState(original);
  const [draft, setDraft] = useState(original);
  if (preloaded?.expand && !wide) CACHE.set(cacheKey(original, picked, relatedLimit), preloaded.expand);
  const key = terms.join(String.fromCharCode(1));
  const [seenKey, setSeenKey] = useState(key);
  if (seenKey !== key) { setSeenKey(key); setQuery(original); setDraft(original); }  // outra pesquisa: volta à consulta dela
  // já calculado (vindo com a pesquisa ou no cache): sem recarregar
  const ready = preloaded?.expand && !wide && query === original
    ? preloaded.expand : CACHE.get(cacheKey(query, sources, relatedLimit));
  const fetched = useFetch(ready ? null : cacheKey(query, sources, relatedLimit), () => fetchExpand(query, sources, relatedLimit));
  const data = ready ?? fetched.data;
  const error = ready ? null : fetched.error;

  // pré-cálculo dos demais conceitos, um de cada vez, depois que o atual aparece
  const prefetchKey = prefetch.join(String.fromCharCode(1));
  useEffect(() => {
    if (!data) return;
    let alive = true;
    (async () => {
      for (const q of prefetch) {
        if (!alive) return;
        if (q.trim().toLowerCase() === query.trim().toLowerCase()) continue;
        try { await fetchExpand(q, sources, relatedLimit); } catch { /* a escolha do usuário mostrará o erro */ }
      }
    })();
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [!!data, prefetchKey, wide]);

  const known = data?.available ? (data.concepts ?? []).filter((c) => c.known) : [];
  const bridges = onBridge ? new Set(commonTerms(known).map((b) => b.term)) : undefined;

  // qual conceito alimenta o painel de leitura (o primeiro, até o usuário clicar em outro)
  const [activeHead, setActiveHead] = useState<string | null>(null);
  const [reading, setReading] = useState<ReadSpec | null>(null);
  const active = known.find((c) => c.head === activeHead)?.head ?? known[0]?.head;
  const shownReading = reading && known.some((c) => reading.id.startsWith(c.head + "|")) ? reading : null;

  return (
    <div className="space-y-5">
      <form
        className="card-3d flex flex-wrap items-center gap-2 rounded-2xl border border-line bg-surface px-3 py-2"
        onSubmit={(e) => { e.preventDefault(); if (draft.trim()) setQuery(draft.trim()); }}
      >
        <Search size={15} className="text-muted" />
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Explorar outro termo ou consulta (ex.: ev e tenepes)"
          aria-label="Explorar outro termo ou consulta"
          className="min-w-[14rem] flex-1 bg-transparent py-1 text-sm outline-none placeholder:text-muted"
        />
        {query !== original && (
          <button type="button" onClick={() => { setQuery(original); setDraft(original); }} className="text-xs text-clay underline">
            voltar a «{original}»
          </button>
        )}
        <button type="submit" className="rounded-xl bg-clay px-3 py-1.5 text-sm font-medium text-white hover:brightness-105">
          Explorar
        </button>
      </form>

      {error && <p className="text-sm text-muted">Não foi possível consultar o tesauro: {error}</p>}
      {!data && !error && <p className="text-sm text-muted">Consultando o tesauro e calculando as relações…</p>}
      {data && !data.available && (
        <p className="text-sm text-muted">
          O tesauro ainda não foi gerado. Rode <code>python scripts/build_thesaurus.py</code> na pasta do DeepResearch
          (com o MainServer no ar) e recarregue esta aba.
        </p>
      )}
      {!!picked.length && !!known.length && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
          <ScopeBadge sources={sources} labels={labels} />
          <button type="button" onClick={() => setWide((w) => !w)} className="text-clay underline">
            {wide ? "usar só as obras selecionadas" : "usar o corpus inteiro"}
          </button>
        </div>
      )}

      {/* painel de leitura: o painel lateral padrão das abas, sempre visível aqui (a largura de antes fica valendo) */}
      <SidePanelLayout storageKey="dr.thesaurusReadWidth" label="painel de leitura"
        panel={<ReadingPane spec={shownReading} sources={sources} />}>
        <div className="space-y-7">
          {data?.available && !known.length && (
            <p className="text-sm text-muted">
              Nenhum conceito do tesauro reconhecido em «{query}»
              {!!data.freeWords?.length && <> (palavras soltas: {data.freeWords.join(", ")})</>}.
            </p>
          )}
          {known.map((c) => (
            <ConceptPanel
              key={c.head + sources.join(",") + query}
              c={c} sources={sources}
              active={c.head === active}
              onActivate={() => setActiveHead(c.head)}
              onRead={setReading}
              bridges={bridges} onBridge={onBridge}
            />
          ))}
          {extra}
        </div>
      </SidePanelLayout>

      {data?.meta?.built_at && !!known.length && (
        <p className="text-xs text-muted">
          Tesauro gerado em {new Date(data.meta.built_at).toLocaleString("pt-BR")} · {data.meta.head_terms} termos ·{" "}
          {data.meta.corpus_paragraphs} parágrafos no corpus.
        </p>
      )}
    </div>
  );
}
