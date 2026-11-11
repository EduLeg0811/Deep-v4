/** O verso de um card: como ele foi feito (base de trechos, seleção, pedido à LLM, modelo, esforço, tempo, custo e os
 *  Ajustes que pesaram) e, sob demanda, o pedido inteiro enviado à LLM. */
import { Check, ChevronDown, Copy, FileText } from "lucide-react";
import { useState, type ReactNode } from "react";
import { api } from "../lib/api";
import { type AuditEnv, type CardAudit, type CardUsage, EFFORT_PT, fmtMs, type PromptRow, SETTING_LABELS } from "../lib/audit";
import { DEFAULT_SETTINGS } from "../lib/settings";
import type { Settings } from "../lib/types";

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[9.5rem_1fr] sm:gap-3">
      <dt className="text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">{label}</dt>
      <dd className="min-w-0 text-[12.5px] leading-snug text-ink">{children}</dd>
    </div>
  );
}

// os valores dos ajustes de escolha, como os Ajustes os mostram
const VALUE_PT: Record<string, string> = {
  ...EFFORT_PT, canonical: "só as entradas canônicas", full: "completo", off: "desligado",
  nucleo: "núcleo", familia: "família", vizinhanca: "vizinhança",
  lexical: "léxica", semantic: "semântica", hybrid: "híbrida",
  auto: "como digitado", all: "todas as palavras", any: "qualquer palavra", phrase: "frase exata",
};
const fmtValue = (v: unknown): string =>
  typeof v === "boolean" ? (v ? "ligado" : "desligado")
    : Array.isArray(v) ? v.map((x) => VALUE_PT[String(x)] ?? String(x)).join(", ") || "nenhuma"
      : v === "" || v == null ? "—" : typeof v === "string" && VALUE_PT[v] ? VALUE_PT[v] : String(v);

/** Soma o uso das etapas do card (cada etapa pode ter várias chamadas: em paralelo, o tempo é o da mais demorada). */
function usageOf(env: AuditEnv, steps: string[], part: string): CardUsage | null {
  const rows = steps.map((s) => env.byCard?.[`${part}|${s}`]).filter((x): x is CardUsage => !!x);
  if (!rows.length) return null;
  const uniq = (xs: string[]) => [...new Set(xs)];
  return rows.reduce((a, b) => ({
    calls: a.calls + b.calls, cachedCalls: a.cachedCalls + b.cachedCalls, inputTokens: a.inputTokens + b.inputTokens,
    outputTokens: a.outputTokens + b.outputTokens, cost: (a.cost ?? 0) + (b.cost ?? 0),
    models: uniq([...a.models, ...b.models]), efforts: uniq([...a.efforts, ...b.efforts]),
    msMax: Math.max(a.msMax, b.msMax), msSum: a.msSum + b.msSum,
  }));
}

function Execution({ env, audit }: { env: AuditEnv; audit: CardAudit }) {
  const steps = audit.steps ?? [];
  const u = usageOf(env, steps, audit.part ?? "");
  const n = (x: number) => x.toLocaleString("pt-BR");
  if (!u) {
    const old = steps.map((s) => env.stepModels?.[s]).filter(Boolean);
    return (
      <span className="text-muted">
        {env.running ? "As chamadas deste card ainda não terminaram (os números chegam ao fim da pesquisa)."
          : old.length ? `${[...new Set(old)].join(", ")} · pesquisa anterior à 1.4.121: sem o esforço, o tempo e o custo por card.`
            : "Nenhuma chamada registrada para este card."}
      </span>
    );
  }
  const allCached = u.cachedCalls === u.calls;
  const time = audit.ms ?? u.msMax;
  return (
    <span className="space-y-0.5">
      <span className="block"><b>{u.models.join(", ")}</b> · esforço {u.efforts.map((e) => EFFORT_PT[e] ?? e).join(", ")}</span>
      <span className="block">
        {time ? <>tempo {fmtMs(time)}{u.calls > 1 && u.msSum > u.msMax ? ` (${fmtMs(u.msSum)} somadas as chamadas)` : ""} · </> : null}
        {u.calls} {u.calls === 1 ? "chamada" : "chamadas"}{u.cachedCalls ? ` (${allCached ? "todas" : u.cachedCalls} do cache)` : ""}
      </span>
      <span className="block text-muted">
        {allCached ? "Resposta do cache: sem custo nem tokens, e o tempo é só o da leitura do cache."
          : `${n(u.inputTokens)} tokens de entrada · ${n(u.outputTokens)} de saída${u.cost ? ` · US$ ${u.cost.toLocaleString("pt-BR", { maximumFractionDigits: 4 })}` : ""}`}
      </span>
    </span>
  );
}

function SettingsList({ keys, settings }: { keys: (keyof Settings)[]; settings: Settings }) {
  return (
    <ul className="space-y-0.5">
      {keys.map((k) => {
        const v = settings[k], d = DEFAULT_SETTINGS[k];
        const own = JSON.stringify(v) !== JSON.stringify(d) && v !== undefined;
        return (
          <li key={k}>
            {SETTING_LABELS[k] ?? k}: <b className={own ? "text-[var(--tone-clay-fg)]" : undefined}>{fmtValue(v ?? d)}</b>
            {own && <span className="text-muted"> (seu ajuste; o padrão é {fmtValue(d)})</span>}
          </li>
        );
      })}
    </ul>
  );
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" title="Copiar" className="rounded p-1 text-muted hover:bg-[var(--tone-bg)] hover:text-ink"
      onClick={() => { void navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1200); }); }}>
      {done ? <Check size={13} /> : <Copy size={13} />}
    </button>
  );
}

function PromptPart({ label, text }: { label: string; text: string }) {
  return (
    <div>
      <div className="flex items-center justify-between">
        <span className="text-[11px] font-semibold text-muted uppercase">{label} · {text.length.toLocaleString("pt-BR")} caracteres</span>
        <CopyButton text={text} />
      </div>
      <pre className="max-h-72 overflow-auto rounded-md border border-line bg-[var(--tone-bg)] p-2 font-mono text-[11px] leading-snug whitespace-pre-wrap text-ink">{text}</pre>
    </div>
  );
}

/** «Ver pedido completo»: busca no servidor os pedidos inteiros das etapas do card (ficam fora do resultado). */
function FullPrompt({ env, audit }: { env: AuditEnv; audit: CardAudit }) {
  const [state, setState] = useState<{ rows?: PromptRow[]; error?: string; loading?: boolean } | null>(null);
  const [open, setOpen] = useState(0);
  const steps = audit.steps ?? [];
  if (!steps.length) return null;
  const load = () => {
    if (state?.rows || state?.loading) { setState(state.rows ? null : state); return; }
    setState({ loading: true });
    api.prompts(env.researchId, steps, audit.part ?? "")
      .then((r) => setState({ rows: r.prompts }))
      .catch((e: unknown) => setState({ error: e instanceof Error ? e.message : String(e) }));
  };
  const rows = state?.rows;
  return (
    <div className="mt-3 border-t border-dashed border-[var(--tone-bd)] pt-2.5">
      <button type="button" onClick={load}
        className="inline-flex items-center gap-1.5 rounded-full border border-[var(--tone-bd)] px-2.5 py-0.5 text-[12px] text-[var(--tone)] hover:bg-[var(--tone-bg)]">
        <FileText size={13} /> {rows ? "Fechar o pedido completo" : state?.loading ? "Carregando…" : "Ver pedido completo"}
      </button>
      {state?.error && <p className="mt-2 text-[12px] text-[var(--tone-rose-fg)]">{state.error}</p>}
      {rows && !rows.length && (
        <p className="mt-2 text-[12px] text-muted">
          {env.running ? "Os pedidos ficam disponíveis assim que cada chamada é feita; este card ainda não chamou a LLM."
            : "Nenhum pedido guardado: a pesquisa é anterior à 1.4.121 ou a resposta saiu sem chamar a LLM."}
        </p>
      )}
      {rows && rows.length > 0 && (
        <div className="mt-2 space-y-2">
          {rows.map((p, i) => (
            <div key={i} className="rounded-lg border border-line">
              <button type="button" onClick={() => setOpen(open === i ? -1 : i)}
                className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left text-[12px]">
                <span className="font-semibold text-ink">Chamada {i + 1}</span>
                <span className="text-muted">{p.step} · {p.model} · esforço {EFFORT_PT[p.effort] ?? p.effort}</span>
                <ChevronDown size={14} className={`ml-auto text-muted transition-transform ${open === i ? "rotate-180" : ""}`} />
              </button>
              {open === i && (
                <div className="space-y-2 border-t border-line p-2.5">
                  <PromptPart label="Instruções (system)" text={p.system} />
                  <PromptPart label="Pedido (user)" text={p.user} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// as conferências fixas do executor (cards.py: alerts), como o verso as mostra
const ALERT_PT: Record<string, string> = {
  erro: "erro na geração", vazio: "card vazio", sem_citacao: "sem citação de trecho",
  citacoes_removidas: "citações a trechos inexistentes retiradas", base_insuficiente: "base temática menor que o mínimo do card",
};
const alertPt = (a: string) => a.startsWith("repete:") ? `repete itens do card ${a.slice(7)}` : ALERT_PT[a] ?? a;
const REVIEW_PT: Record<string, string> = {
  aprovado: "Aprovado pelo Orquestrador", refeito: "Refeito a pedido do Orquestrador",
  apontado: "Apontado pelo Orquestrador (este card não é refeito)", falhou: "O Orquestrador pediu para refazer, mas a nova versão falhou: ficou a anterior",
};

/** As conferências e o veredito da revisão do Orquestrador (result.cardRuns). */
function Checks({ env, audit }: { env: AuditEnv; audit: CardAudit }) {
  if (!audit.card) return null;
  const run = env.cardRuns?.[audit.part ? `${audit.part}::${audit.card}` : audit.card];
  if (!run) return null;
  const alerts = run.alerts ?? [];
  const rv = run.review;
  return (
    <>
      {run.categoria === "conteudo" && (
        <Row label="Conferências">
          {alerts.length ? <ul className="space-y-0.5">{alerts.map((a) => <li key={a}>{alertPt(a)}</li>)}</ul>
            : <span className="text-muted">nenhum alerta</span>}
        </Row>
      )}
      {rv && (
        <Row label="Revisão">
          <span className="block font-semibold">{REVIEW_PT[rv.status] ?? rv.status}</span>
          {rv.motivo && <span className="block">Motivo: {rv.motivo}</span>}
          {rv.instrucao && rv.status !== "aprovado" && <span className="block text-muted">Instrução: {rv.instrucao}</span>}
        </Row>
      )}
    </>
  );
}

export function CardBack({ env, audit }: { env: AuditEnv; audit: CardAudit }) {
  return (
    <div className="space-y-3">
      <dl className="space-y-2.5">
        <Row label="Base de trechos">{audit.base}</Row>
        {!!audit.selection?.length && (
          <Row label="Seleção">
            <ul className="space-y-0.5">{audit.selection.map((s, i) => <li key={i}>{s}</li>)}</ul>
          </Row>
        )}
        <Row label="Pedido à LLM">
          {audit.prompt ?? <span className="text-muted">Nenhum: o card mostra dados do corpus, sem texto gerado pela IA.</span>}
          {audit.note && <span className="mt-1 block text-muted">{audit.note}</span>}
        </Row>
        {audit.prompt && <Row label="Execução"><Execution env={env} audit={audit} /></Row>}
        {!audit.prompt && audit.ms ? <Row label="Tempo">{fmtMs(audit.ms)}</Row> : null}
        <Checks env={env} audit={audit} />
        {!!audit.settings?.length && <Row label="Ajustes"><SettingsList keys={audit.settings} settings={env.settings} /></Row>}
      </dl>
      {audit.prompt && <FullPrompt env={env} audit={audit} />}
    </div>
  );
}
