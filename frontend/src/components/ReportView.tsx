import { BadgeDollarSign, Clock3, Coins, Cpu, Filter, Gauge, Library, ListChecks, Settings2, Sparkles } from "lucide-react";
import { motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { AI_ROLES } from "../lib/settings";
import { MODULE_TONES, toneVars, type Tone } from "../lib/tones";
import type { ModuleResult, Prices, Reading, Research, ResearchResult } from "../lib/types";
import { MODULE_LABELS } from "./results/modules";
import { OrchestrationCard } from "./results/OrchestrationCard";
import { cx, InfoTip, ToneCard } from "./ui";
import { fmt } from "../lib/text";
import { MODELO_DECISIONS } from "../lib/modelos.gerado";

const usd = (v: number) => v.toLocaleString("pt-BR", { style: "currency", currency: "USD", minimumFractionDigits: v < 1 ? 4 : 2 });
const brl = (v: number) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL", minimumFractionDigits: 2 });
/** Papéis de IA com linha própria no Relatório (os demais saem da lista AI_ROLES). */
const OWN_ROWS = ["rapido", "raciocinio"];
const lidos = (n: number) => `${fmt(n)} ${n === 1 ? "lido" : "lidos"}`;
const secs = (ms: number) => (ms >= 60_000 ? `${Math.floor(ms / 60_000)} min ${Math.round((ms % 60_000) / 1000)} s` : `${(ms / 1000).toFixed(1).replace(".", ",")} s`);

const STEP_LABELS: Record<string, string> = {
  dossie: "Síntese (antiga)", associados: "Termos Associados", neologia: "Neologia (etimologia)", relacao: "Relação entre os conceitos",
  tabelas: "Tabelas comparativas", semantica: "Busca semântica (expansão)", outros: "Outras chamadas",
  decisoes: "Decisions API", decisoesTardias: "Decisions API · respostas tardias", grafo: "Grafo relacional",
  responsesConciliadas: "Responses · consumo adicional", decisoesConciliadas: "Decisions · consumo adicional",
  ficha: "Ficha do trecho (blocos)", blocos: "Blocos (lotes)", sintese: "Síntese dos cards", revisao: "Revisão",
  sobDemanda: "Blocos gerados depois",
};
const stepLabel = (k: string) => STEP_LABELS[k] ?? (k.startsWith("secao:") ? MODULE_LABELS[k.slice(6)] ?? k.slice(6) : k);

type Row = { key: string; label: string; a: number; b?: number; tone?: Tone; note?: string };

/** Barras horizontais com rótulo e valor diretos; `b` empilha uma segunda medida (saída) com 2px de folga. */
function Bars({ rows, unit, legend }: { rows: Row[]; unit?: (r: Row) => string; legend?: [string, string] }) {
  const [hover, setHover] = useState<string | null>(null);
  const max = Math.max(...rows.map((r) => r.a + (r.b ?? 0)), 1);
  return (
    <div>
      {legend && (
        <div className="mb-3 flex items-center gap-4 text-[11.5px] text-muted">
          <span className="flex items-center gap-1.5"><i className="size-2.5 rounded-sm bg-[var(--chart-a)]" />{legend[0]}</span>
          <span className="flex items-center gap-1.5"><i className="size-2.5 rounded-sm bg-[var(--chart-b)]" />{legend[1]}</span>
        </div>
      )}
      <ul className="space-y-1">
        {rows.map((r, i) => (
          <li key={r.key} onMouseEnter={() => setHover(r.key)} onMouseLeave={() => setHover(null)}
            className={cx("relative grid grid-cols-[minmax(8rem,14rem)_1fr_auto] items-center gap-3 rounded-lg px-1.5 py-1 transition-colors",
              hover === r.key && "bg-line/40")}>
            <span className="truncate text-[13px] text-ink-soft" title={r.label}>{r.label}</span>
            <span className="flex h-2.5 items-center gap-[2px]">
              <motion.i initial={{ width: 0 }} animate={{ width: `${(100 * r.a) / max}%` }} transition={{ delay: i * 0.03, duration: 0.5 }}
                style={r.tone ? toneVars(r.tone) : undefined}
                className={cx("block h-full rounded-r-[4px]", r.tone ? "bg-[var(--tone)]" : "bg-[var(--chart-a)]")} />
              {!!r.b && (
                <motion.i initial={{ width: 0 }} animate={{ width: `${(100 * r.b) / max}%` }} transition={{ delay: i * 0.03 + 0.1, duration: 0.5 }}
                  className="block h-full rounded-r-[4px] bg-[var(--chart-b)]" />
              )}
            </span>
            <span className="text-right text-[12px] tabular-nums text-muted">{unit ? unit(r) : fmt(r.a + (r.b ?? 0))}</span>
            {hover === r.key && r.note && (
              <span className="pointer-events-none absolute top-full left-40 z-20 mt-1 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-[12px] text-ink shadow-lg">
                {r.note}
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Tile({ icon, tone, label, value, sub, i }: { icon: ReactNode; tone: Tone; label: string; value: string; sub?: string; i: number }) {
  return (
    <motion.div initial={{ y: 8 }} animate={{ y: 0 }} transition={{ delay: i * 0.05 }} style={toneVars(tone)}
      className="card-3d relative overflow-hidden rounded-2xl border border-[var(--tone-bd)] bg-surface px-4 py-3.5">
      <span aria-hidden className="absolute -top-6 -right-6 size-20 rounded-full bg-[var(--tone-bg)]" />
      <div className="relative flex items-center gap-1.5 text-[11px] font-semibold tracking-wider text-[var(--tone)] uppercase">{icon}{label}</div>
      <div className="relative mt-1.5 font-serif text-[1.9rem] leading-none font-semibold text-ink tabular-nums">{value}</div>
      {sub && <div className="relative mt-1.5 text-[12px] text-muted">{sub}</div>}
    </motion.div>
  );
}

/** Funil: cada etapa é uma faixa centrada, mais estreita que a anterior, com o número dentro. */
function Funnel({ stages }: { stages: { label: string; value: number; tone: Tone; note?: string }[] }) {
  const max = Math.max(...stages.map((s) => s.value), 1);
  return (
    <div className="space-y-1.5">
      {stages.map((s, i) => (
        <div key={s.label} className="grid grid-cols-[minmax(9rem,13rem)_1fr] items-center gap-3" title={s.note}>
          <span className="text-[13px] text-ink-soft">{s.label}</span>
          <div className="flex justify-center">
            <motion.div initial={{ width: 0 }} animate={{ width: `${Math.max(8, (100 * s.value) / max)}%` }}
              transition={{ delay: i * 0.08, duration: 0.6 }} style={toneVars(s.tone)}
              className="flex h-8 items-center justify-center rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[13px] font-semibold text-ink tabular-nums">
              {fmt(s.value)}
            </motion.div>
          </div>
        </div>
      ))}
    </div>
  );
}

function sumReadings(rs: (Reading | undefined)[]): Reading | undefined {
  const xs = rs.filter(Boolean) as (Reading & Record<string, unknown>)[];
  if (!xs.length) return undefined;
  const out: Record<string, number> = {};
  for (const x of xs) for (const [k, v] of Object.entries(x)) if (typeof v === "number") out[k] = (out[k] ?? 0) + v;
  return out as unknown as Reading;
}

/** Aba Relatório: tempo, chamadas, tokens e custo estimado, o funil de leitura e o que a pesquisa entregou. */
export function ReportView({ research, result, prices }: { research: Research; result: ResearchResult; prices?: Prices }) {
  const llm = result.llm;
  const model = llm?.requested ?? research.settings.model;
  const price = (m: string) => prices?.models[m] ?? prices?.models[model];
  const cost = (m: string, inp: number, out: number) => {
    const p = price(m);
    return p ? (inp * p.input + out * p.output) / 1e6 : 0;
  };
  const byModel = llm?.byModel ?? (llm ? { [model]: { calls: llm.calls, cachedCalls: llm.cachedCalls ?? 0, inputTokens: llm.inputTokens ?? 0, outputTokens: llm.outputTokens ?? 0 } } : {});
  // o servidor soma LLM, Decisions API e grafo com o preço de cada modelo; pesquisas antigas: só o LLM, calculado aqui
  const total = llm?.cost ?? Object.entries(byModel).reduce((s, [m, r]) => s + cost(m, r.inputTokens, r.outputTokens), 0);
  const inTok = llm?.inputTokens ?? 0;
  const outTok = llm?.outputTokens ?? 0;
  const duration = research.finishedAt ? new Date(research.finishedAt).getTime() - new Date(research.createdAt).getTime() : 0;

  // tokens por etapa (só pesquisas novas registram a etapa de cada chamada)
  const stepRows: Row[] = Object.entries(llm?.byStep ?? {})
    .map(([k, r]) => ({
      key: k, label: stepLabel(k), a: r.inputTokens, b: r.outputTokens,
      note: `${r.calls} ${r.calls === 1 ? "chamada" : "chamadas"}${r.cachedCalls ? ` (${r.cachedCalls} do cache)` : ""}${r.webSearches ? ` · ${r.webSearches} ${r.webSearches === 1 ? "busca" : "buscas"} na web` : ""} · ${usd(r.cost ?? cost(llm?.stepModels?.[k] ?? model, r.inputTokens, r.outputTokens))}`,
    }))
    .sort((x, y) => y.a + (y.b ?? 0) - (x.a + (x.b ?? 0)));

  const timeRows: Row[] = research.steps.filter((s) => s.ms != null && s.status === "done")
    .map((s, i) => ({ key: s.id, label: s.label, a: s.ms ?? 0, tone: (["clay", "sky", "teal", "lav", "sage", "amber", "indigo", "rose", "plum", "olive"] as Tone[])[i % 10] }));

  const reading = result.reading ?? sumReadings([...(result.parts ?? []).map((p) => p.reading), result.relation?.reading]);
  const extra = reading as (Reading & Record<string, number>) | undefined;
  const cited = result.citations?.length ?? 0;
  const weak = (result.citationStats?.weak ?? 0) + (result.citationStats?.removed ?? 0);

  const lexRows: Row[] = (result.lexical?.sources ?? []).map((s, i) => ({
    key: s.indexId, label: s.label, a: s.total, tone: (["sky", "sage", "lav", "amber", "rose", "teal", "plum", "indigo"] as Tone[])[i % 8],
  }));
  // seções redigidas: as do termo ou, na consulta de vários conceitos, as de cada conceito
  const moduleSets: [string, Record<string, ModuleResult>][] = result.parts?.length
    ? result.parts.map((p) => [p.term, p.modules ?? {}])
    : [["", result.modules ?? {}]];
  const modules = moduleSets.flatMap(([term, mods]) =>
    Object.entries(mods).filter(([, m]) => m?.content).map(([k, m]) => ({ k, m, term })));
  // tempo de cada seção
  const moduleTimes = [...modules.filter((x) => x.m.ms != null).reduce((acc, { k, m, term }) => {
    const id = `${term}|${k}`;
    const prev = acc.get(id);
    acc.set(id, {
      key: id, tone: MODULE_TONES[k] ?? "sage", term, ms: Math.max(prev?.ms ?? 0, m.ms ?? 0), blocks: (prev?.blocks ?? 0) + 1,
      label: m.label ?? MODULE_LABELS[k] ?? k,
    });
    return acc;
  }, new Map<string, { key: string; tone: Tone; term: string; ms: number; blocks: number; label: string }>()).values()];
  const st = research.settings;
  const eff = { none: "nenhum", low: "baixo", medium: "médio", high: "alto" } as Record<string, string>;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile i={0} tone="clay" icon={<Clock3 size={13} />} label="Tempo total" value={duration ? secs(duration) : "—"}
          sub={new Date(research.createdAt).toLocaleString("pt-BR")} />
        <Tile i={1} tone="sky" icon={<Cpu size={13} />} label="Chamadas à IA" value={fmt(llm?.calls ?? 0)}
          sub={[llm?.cachedCalls ? `${llm.cachedCalls} do cache` : "nenhuma do cache",
            llm?.byStep?.decisoes ? `+ ${fmt(llm.byStep.decisoes.calls)} à Decisions API` : ""].filter(Boolean).join(" · ")} />
        <Tile i={2} tone="teal" icon={<Coins size={13} />} label="Tokens" value={fmt(inTok + outTok)}
          sub={`${fmt(inTok)} entrada · ${fmt(outTok)} saída`} />
        <Tile i={3} tone="amber" icon={<BadgeDollarSign size={13} />} label="Custo estimado" value={usd(total)}
          sub={prices ? `≈ ${brl(total * prices.usdBrl)} · cotação ${prices.usdBrl.toFixed(2).replace(".", ",")}` : undefined} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <ToneCard tone="teal" title="Tokens por etapa" icon={<Coins size={14} />}
          aside={
            <InfoTip label="Como o custo é calculado">
              <p className="mb-1 font-semibold">Como o custo é calculado</p>
              <p className="text-muted">
                Tokens informados pela OpenAI em cada chamada × preço por milhão de tokens da OpenAI
                {prices ? ` (conferido em ${prices.checked})` : ""}: {Object.entries(prices?.models ?? {}).map(([m, p]) =>
                  `${m}: US$ ${p.input} entrada${p.cached != null ? ` (US$ ${p.cached} se lida do cache do prompt)` : ""} / US$ ${p.output} saída`).join("; ")}.
                A escrita no cache do prompt custa um pouco mais que a entrada comum, e uma chamada com mais de 272 mil
                tokens de entrada paga o preço de contexto longo. A busca na web (Relações Interdisciplinares) cobra
                também US$ 10 por mil buscas, e o texto das páginas lidas entra como tokens de entrada. A Decisions API
                (notas do funil, conferência das citações, ficha dos trechos) cobra só a entrada, ao preço do
                {MODELO_DECISIONS}. Entram também o grafo em segundo plano, quando fica pronto, os blocos gerados depois e as
                chamadas repetidas contra a lentidão da OpenAI. Respostas já guardadas pelo app não custam nada. Fica de
                fora a leitura da consulta na porteira, feita antes de a pesquisa começar (frações de centavo). O painel
                da OpenAI soma tudo o que usa a mesma chave, inclusive outros apps e scripts do MainServer.
                {!!llm?.attempts?.started && ` Aguardando confirmação de ${llm.attempts.started} tentativa(s).`}
                {!!((llm?.attempts?.failed ?? 0) + (llm?.attempts?.unknown ?? 0)) && " Há tentativas sem confirmação de consumo."}
                {llm?.cost == null && " Esta pesquisa é anterior a essa conta completa: o valor acima é só o do LLM."}
              </p>
            </InfoTip>
          }>
          {stepRows.length ? (
            <Bars rows={stepRows} legend={["entrada", "saída"]} unit={(r) => fmt(r.a + (r.b ?? 0))} />
          ) : (
            <p className="text-sm text-muted">Esta pesquisa é anterior ao registro por etapa: há só os totais acima. Refaça-a para ver a divisão.</p>
          )}
        </ToneCard>

        <ToneCard tone="clay" title="Duração das etapas" icon={<Gauge size={14} />}
          aside={<span className="text-[11px] text-muted">várias correm em paralelo</span>}>
          {timeRows.length ? <Bars rows={timeRows} unit={(r) => secs(r.a)} /> : <p className="text-sm text-muted">Sem durações registradas.</p>}
          {result.decisions && (
            // as travadas da Decisions API (notas do funil, sentido pelo corpus, conferência de citações)
            <p className="mt-3 border-t border-line/60 pt-2.5 text-[12px] text-muted">
              <b className="font-semibold text-ink">Decisions API:</b> {fmt(result.decisions.calls)} chamadas · espera somada{" "}
              {secs(result.decisions.waitMs)} · maior {secs(result.decisions.maxMs)} · na OpenAI {secs(result.decisions.openaiMs)}
              {result.decisions.slow ? <span className="text-[var(--tone-rose-fg)]"> · {result.decisions.slow} passaram de 4 s</span> : " · nenhuma lenta"}
              {result.decisions.questions ? ` · ${fmt(result.decisions.cached ?? 0)} de ${fmt(result.decisions.questions)} respostas do cache` : ""}
              {result.decisions.attempts != null && ` · ${fmt(result.decisions.attempts)} tentativas HTTP`}
              {!!result.decisions.refused && ` · ${fmt(result.decisions.refused)} recusas`}
              {!!result.decisions.unavailable && ` · ${fmt(result.decisions.unavailable)} indisponíveis`}
            </p>
          )}
          {!!result.decisions?.byStage && (
            <ul className="mt-2 space-y-1 text-[12px] text-muted">
              {Object.entries(result.decisions.byStage).sort((a, b) => b[1].cost - a[1].cost).map(([stage, row]) => (
                <li key={stage}>{stage} · {usd(row.cost)} · {fmt(row.attempts)} tentativas · {fmt(row.paidResponses)} respostas pagas</li>
              ))}
            </ul>
          )}
        </ToneCard>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <ToneCard tone="lav" title="Funil de leitura" icon={<Filter size={14} />}>
          {reading ? (
            <>
              <Funnel stages={[
                { label: "Candidatos no funil", value: reading.candidates, tone: "sky", note: "Parágrafos das buscas que entraram na triagem" },
                { label: "Avaliados pela IA", value: reading.rated ?? reading.candidates, tone: "teal" },
                { label: "Na base canônica", value: reading.canon, tone: "lav", note: "Lidos por todos os cards sobre o conceito" },
              ]} />
              <div className="mt-4 flex flex-wrap gap-2 text-[12px]">
                {!!cited && <Chip tone="sage">{fmt(cited)} trechos citados na síntese e nas seções</Chip>}
                {!!weak && <Chip tone="rose">{fmt(weak)} {weak === 1 ? "citação retirada" : "citações retiradas"} por falta de apoio</Chip>}
                {!!extra?.thesaurusExtra && <Chip tone="indigo">{fmt(extra.thesaurusExtra)} trechos via Thesaurus · {lidos(extra.thesaurusExtraRead ?? 0)}</Chip>}
                {!!extra?.beyondTop && <Chip tone="amber">{fmt(extra.beyondTop)} além do topo · {lidos(extra.beyondTopRead ?? 0)}</Chip>}
                {!!extra?.relatedTerms && <Chip tone="plum">{fmt(extra.relatedTerms)} termos vizinhos nas seções</Chip>}
              </div>
            </>
          ) : <p className="text-sm text-muted">Sem dados do funil nesta pesquisa.</p>}
        </ToneCard>

        <ToneCard tone="sky" title="Achados por obra" icon={<Library size={14} />}
          aside={<span className="text-[11px] text-muted tabular-nums">{fmt(result.lexical?.totalFound ?? 0)} parágrafos</span>}>
          {lexRows.length ? <Bars rows={lexRows} /> : <p className="text-sm text-muted">Sem busca léxica.</p>}
        </ToneCard>
      </div>

      <ToneCard tone="sage" title="O que a pesquisa entregou" icon={<Sparkles size={14} />}>
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          {[
            { n: modules.length, l: "seções redigidas", t: "sage" as Tone },
            { n: cited, l: "trechos citados", t: "lav" as Tone },
            { n: result.semantic?.items.length ?? 0, l: "trechos semânticos", t: "teal" as Tone },
            { n: result.verbetes?.length ?? 0, l: "verbetes sugeridos", t: "amber" as Tone },
            { n: result.pensatas?.length ?? 0, l: "pensatas", t: "rose" as Tone },
            { n: ((result.modules?.termos_associados as { items?: unknown[] } | undefined)?.items?.length) ?? 0, l: "termos associados", t: "indigo" as Tone },
          ].map((x) => (
            <div key={x.l} style={toneVars(x.t)} className="rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-2.5">
              <div className="font-serif text-2xl font-semibold text-ink tabular-nums">{fmt(x.n)}</div>
              <div className="text-[12px] text-muted">{x.l}</div>
            </div>
          ))}
        </div>
        {moduleTimes.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-1.5">
            {moduleTimes.map((t) => (
              <span key={t.key} style={toneVars(t.tone)}
                className="rounded-full border border-[var(--tone-bd)] px-2.5 py-0.5 text-[12px] text-ink-soft">
                {t.label}{t.blocks > 1 ? ` (${t.blocks} blocos)` : ""}{t.term ? ` · ${t.term}` : ""}{" "}
                <span className="text-muted tabular-nums">· {secs(t.ms)}</span>
              </span>
            ))}
          </div>
        )}
      </ToneCard>

      <ToneCard tone="olive" title="Ajustes usados" icon={<Settings2 size={14} />}>
        <dl className="grid grid-cols-1 gap-x-8 gap-y-1.5 text-[13px] sm:grid-cols-2 lg:grid-cols-3">
          {[
            ["Modelo", (llm?.models?.length ? llm.models : [model]).join(", ")],
            ["Esforço das seções", eff[st.effort] ?? st.effort],
            ...(st.compModel ? [["Compreensão", `${st.compModel} · ${eff[st.compEffort ?? ""] ?? st.compEffort}`]] : []),
            ...(st.reasoningModel !== undefined ? [["Relação, tabelas e foco", `${st.reasoningModel || model} · ${eff[st.dossieEffort] ?? st.dossieEffort}`]] : []),
            // os demais papéis de IA (Ajustes › Modelos e esforços), nas pesquisas que os gravaram (1.4.178)
            ...AI_ROLES.filter((r) => !OWN_ROWS.includes(r.id) && st[r.model]).map((r) => [r.name, `${st[r.model]} · ${eff[st[r.effort] ?? ""] ?? st[r.effort]}`]),
            ...(st.aiCanon ? [["Base canônica", `até ${st.aiCanon} trechos · corte da nota ${st.aiCanonCut ?? 2}/10`]] : []),
            ["Tipo de pesquisa", st.searchType],
            ["Obras", result.scope?.explicitEmpty ? "nenhuma selecionada" : st.sources?.length ? `${st.sources.length} selecionadas` : "corpus inteiro"],
            ["Revisão do corpus", result.provenance?.corpusRevisions?.length
              ? `múltiplas revisões (${result.provenance.corpusRevisions.join(", ")})`
              : result.provenance?.corpusRevision || "revisão desconhecida"],
            ...(st.porteiraMode ? [["Porteira", ({ grafia: "grafia", variantes: "variantes", auto: "auto" } as Record<string, string>)[st.porteiraMode]]] : []),
            ...(st.searchTerms?.length ? [["Termos escolhidos na porteira", st.searchTerms.join(", ")]] : []),
            ["Glossário", ({ off: "desligado", canonical: "só canônicas", full: "completo" } as Record<string, string>)[st.glossaryMode ?? "full"] ?? "completo"],
            ["Parágrafos por obra", String(st.lexicalPerSource)],
            ["Cache do LLM", st.llmCache === false ? "desligado" : "ligado"],
            ["Prompts (versão)", llm?.promptsVersion ?? "—"],
          ].map(([k, v]) => (
            <div key={k} className="flex justify-between gap-3 border-b border-dashed border-line py-1">
              <dt className="text-muted">{k}</dt><dd className="text-right text-ink">{v}</dd>
            </div>
          ))}
        </dl>
        {(llm?.downgraded || llm?.mismatch) && (
          <p className="mt-3 flex items-center gap-1.5 text-[12px] text-[var(--tone-amber-fg)]">
            <ListChecks size={13} /> O MainServer usou outro modelo em parte das chamadas (cota ou política).
          </p>
        )}
      </ToneCard>

      {result.orchestration && result.orchestration.tipo !== "conceito" && (
        <OrchestrationCard orch={result.orchestration} />
      )}
    </div>
  );
}

function Chip({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span style={toneVars(tone)} className="rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-ink-soft">
      {children}
    </span>
  );
}
