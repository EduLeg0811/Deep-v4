import { Check, Copy, Cpu, Loader2, Play, Scale, Trash2, X } from "lucide-react";
import { useState, type CSSProperties } from "react";
import type { BotCompareResult, BotJudgeResult, Options } from "../../lib/types";
import { cx, Markdown } from "../ui";

export interface CompareTurn {
  question: string;
  result?: BotCompareResult;
  error?: string;
}

const EFFORT_LABELS: Record<string, string> = {
  none: "nenhum",
  low: "baixo",
  medium: "médio",
  high: "alto",
};

export function BotComparePane({
  options,
  model,
  effort,
  vectorStore,
  onModel,
  onEffort,
  onVectorStore,
  turns,
  busy,
  pendingQuestion,
  typoStyle,
  canCompareLast,
  onCompareLast,
  onClear,
  onClose,
  canJudge,
  judgeBusy,
  judgeResult,
  judgeError,
  onJudge,
}: {
  options?: Options | null;
  model: string;
  effort: string;
  vectorStore: "default" | "none";
  onModel: (m: string) => void;
  onEffort: (e: string) => void;
  onVectorStore: (v: "default" | "none") => void;
  turns: CompareTurn[];
  busy: boolean;
  pendingQuestion: string | null;
  typoStyle: CSSProperties;
  canCompareLast: boolean;
  onCompareLast: () => void;
  onClear: () => void;
  onClose: () => void;
  canJudge: boolean;
  judgeBusy: boolean;
  judgeResult: BotJudgeResult | null;
  judgeError: string | null;
  onJudge: () => void;
}) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const models = options?.models?.length ? options.models : [model];
  const allowedEfforts = options?.modelEfforts?.[model] ?? options?.efforts ?? ["none", "low", "medium", "high"];

  const copy = (text: string, key: string) => {
    void navigator.clipboard?.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey((cur) => (cur === key ? null : cur)), 1500);
  };

  return (
    <section
      aria-label="Comparação com Responses API padrão"
      className="flex min-w-0 flex-1 flex-col border-t border-line pt-5 xl:border-t-0 xl:border-l xl:pt-0 xl:pl-6"
    >
      {/* Cabeçalho compacto da coluna de comparação */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-line/80 pb-3">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wider text-[var(--tone-indigo-fg)] uppercase">
            <Cpu size={13} />
            <span>Responses API Padrão (A/B)</span>
          </div>
          <p className="mt-0.5 text-[11px] text-muted">
            {vectorStore === "default"
              ? "Usa o Vector Store padrão do MainServer (biblioteca inteira, independe do filtro de obras)."
              : "Sem Vector Store — responde apenas com o conhecimento interno do modelo."}
          </p>
        </div>
        <div className="flex items-center gap-1">
          {turns.length > 0 && (
            <button
              type="button"
              onClick={onClear}
              disabled={busy}
              title="Limpar respostas de comparação"
              className="rounded-lg p-1.5 text-muted hover:bg-line/50 hover:text-[var(--tone-rose-fg)] disabled:opacity-40"
            >
              <Trash2 size={13} />
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            title="Fechar painel de comparação"
            aria-label="Fechar comparação"
            className="rounded-lg p-1.5 text-muted hover:bg-line/50 hover:text-ink"
          >
            <X size={14} />
          </button>
        </div>
      </div>

      {/* Seletores compactos: Modelo, Esforço, Vector Store */}
      <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface/80 px-3 py-2 text-[11.5px]">
        <label className="flex items-center gap-1.5">
          <span className="text-muted">Modelo:</span>
          <select
            aria-label="Modelo da Responses API"
            value={model}
            onChange={(e) => {
              const nextM = e.target.value;
              onModel(nextM);
              const nextEffs = options?.modelEfforts?.[nextM] ?? options?.efforts ?? [];
              if (nextEffs.length && !nextEffs.includes(effort)) {
                onEffort(nextEffs[0]);
              }
            }}
            className="rounded-lg border border-line bg-paper px-2 py-1 text-[11.5px] font-medium text-ink outline-none focus:border-clay/50"
          >
            {models.map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-1.5">
          <span className="text-muted">Esforço:</span>
          <select
            aria-label="Esforço da Responses API"
            value={allowedEfforts.includes(effort) ? effort : allowedEfforts[0]}
            onChange={(e) => onEffort(e.target.value)}
            className="rounded-lg border border-line bg-paper px-2 py-1 text-[11.5px] font-medium text-ink outline-none focus:border-clay/50"
          >
            {allowedEfforts.map((ef) => (
              <option key={ef} value={ef}>{EFFORT_LABELS[ef] ?? ef}</option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-1.5">
          <span className="text-muted">Vector Store:</span>
          <select
            aria-label="Vector Store da Responses API"
            value={vectorStore}
            onChange={(e) => onVectorStore(e.target.value as "default" | "none")}
            className="rounded-lg border border-line bg-paper px-2 py-1 text-[11.5px] font-medium text-ink outline-none focus:border-clay/50"
          >
            <option value="default">Padrão MainServer (CONS_LIBRARY)</option>
            <option value="none">Nenhum (modelo puro)</option>
          </select>
        </label>

        {canCompareLast && (
          <button
            type="button"
            disabled={busy}
            onClick={onCompareLast}
            className="ml-auto inline-flex items-center gap-1 rounded-lg border border-[var(--tone-indigo-bd)] bg-[var(--tone-indigo-bg)] px-2.5 py-1 text-[11px] font-medium text-[var(--tone-indigo-fg)] transition hover:brightness-95 disabled:opacity-50"
          >
            <Play size={11} /> Comparar última pergunta
          </button>
        )}
      </div>

      {/* Área de respostas da Responses API padrão */}
      <div style={typoStyle} className="flex-1 space-y-5 overflow-y-auto pr-1 pb-4">
        {turns.length === 0 && !busy && (
          <div className="rounded-2xl border border-dashed border-line bg-surface/40 p-5 text-center text-xs leading-relaxed text-muted">
            Envie uma pergunta no campo abaixo para comparar lado a lado o{" "}
            <strong className="font-medium text-ink">BOT Ontológico</strong> com a{" "}
            <strong className="font-medium text-ink">Responses API padrão</strong>
            {canCompareLast ? ", ou clique em «Comparar última pergunta» acima." : "."}
          </div>
        )}

        {turns.map((t, i) => (
          <div key={`${t.question}-${i}`} className="space-y-2.5">
            <div className="ml-auto max-w-[85%] rounded-2xl border border-line/70 bg-sidebar/70 px-3.5 py-2 text-[14px] text-ink">
              <p className="whitespace-pre-wrap font-serif">{t.question}</p>
            </div>
            {t.error ? (
              <p role="alert" className="rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-3.5 py-2.5 text-xs text-[var(--tone-rose-fg)]">
                {t.error}
              </p>
            ) : t.result ? (
              <article className="rounded-2xl border border-[var(--tone-indigo-bd)]/70 bg-surface/90 px-5 py-4 shadow-xs">
                <div className="prose-sm max-w-none">
                  <Markdown>{t.result.content}</Markdown>
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-line/60 pt-2.5 text-[11px] text-muted">
                  <span className="rounded-full bg-[var(--tone-indigo-bg)] px-2 py-0.5 font-medium text-[var(--tone-indigo-fg)]">
                    {t.result.vectorStore === "none" ? "Sem Vector Store" : t.result.vectorStore}
                  </span>
                  <span>{t.result.model} ({EFFORT_LABELS[t.result.effort] ?? t.result.effort})</span>
                  {t.result.fileSearches > 0 && <span>{t.result.fileSearches} file_search</span>}
                  <span className="tabular-nums">{(t.result.ms / 1000).toFixed(1)}s</span>
                  <span className="tabular-nums">US$ {t.result.costUsd.toFixed(4)}</span>
                  <button
                    type="button"
                    onClick={() => copy(t.result!.content, `cmp-${i}`)}
                    className="ml-auto inline-flex items-center gap-1 text-ink-soft hover:text-ink"
                  >
                    {copiedKey === `cmp-${i}` ? <><Check size={12} /> Copiado</> : <><Copy size={12} /> Copiar</>}
                  </button>
                </div>
              </article>
            ) : null}
          </div>
        ))}

        {busy && pendingQuestion && (
          <div className="space-y-2.5">
            <div className="ml-auto max-w-[85%] rounded-2xl border border-line/70 bg-sidebar/70 px-3.5 py-2 text-[14px] text-ink">
              <p className="whitespace-pre-wrap font-serif">{pendingQuestion}</p>
            </div>
            <div role="status" className="flex items-center gap-2.5 rounded-2xl border border-line bg-surface/80 px-4 py-3 text-xs text-muted">
              <Loader2 size={14} className="animate-spin text-[var(--tone-indigo-fg)]" />
              <span>Consultando Responses API ({model} · {vectorStore === "default" ? "CONS_LIBRARY" : "modelo puro"})…</span>
            </div>
          </div>
        )}

        {/* Bloco do Juiz imparcial (Responses API comparando as duas respostas) */}
        {(canJudge || judgeBusy || judgeResult || judgeError) && (
          <div className="mt-4 rounded-2xl border border-clay/30 bg-clay-soft/25 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-clay">
                <Scale size={14} />
                <span>Avaliação crítica imparcial (BOT Ontológico × Responses API)</span>
              </div>
              <button
                type="button"
                disabled={!canJudge || judgeBusy}
                onClick={onJudge}
                className={cx(
                  "inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium shadow-xs transition",
                  judgeBusy
                    ? "cursor-wait bg-clay/80 text-white"
                    : "bg-clay text-white hover:brightness-105 disabled:opacity-40",
                )}
              >
                {judgeBusy ? (
                  <><Loader2 size={12} className="animate-spin" /> Avaliando respostas…</>
                ) : (
                  <><Scale size={12} /> {judgeResult ? "Reavaliar respostas" : "Avaliar e comparar com IA"}</>
                )}
              </button>
            </div>

            {judgeError && (
              <p role="alert" className="mt-3 rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-3 py-2 text-xs text-[var(--tone-rose-fg)]">
                {judgeError}
              </p>
            )}

            {judgeResult && (
              <div className="mt-3 rounded-xl border border-line bg-surface p-4 shadow-xs">
                <div className="prose-sm max-w-none">
                  <Markdown>{judgeResult.content}</Markdown>
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line/60 pt-2 text-[11px] text-muted">
                  <span>Juiz: {judgeResult.model} ({EFFORT_LABELS[judgeResult.effort] ?? judgeResult.effort})</span>
                  <span className="tabular-nums">{(judgeResult.ms / 1000).toFixed(1)}s</span>
                  <span className="tabular-nums">US$ {judgeResult.costUsd.toFixed(4)}</span>
                  <button
                    type="button"
                    onClick={() => copy(judgeResult.content, "judge")}
                    className="ml-auto inline-flex items-center gap-1 text-ink-soft hover:text-ink"
                  >
                    {copiedKey === "judge" ? <><Check size={12} /> Copiado</> : <><Copy size={12} /> Copiar avaliação</>}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
