import { Download, FlaskConical, Loader2, Play, Square, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import type { BotBenchmarkStatus, BotGridSummary, BotSettings, BotStyle } from "../../lib/types";
import { cx } from "../ui";

const ALL_STYLES: { id: BotStyle; label: string }[] = [
  { id: "analitico", label: "Analítico" },
  { id: "enciclopedico", label: "Enciclopédico" },
  { id: "autopesquisa", label: "Autopesquisa" },
];

export function BotBenchmarkModal({
  open,
  onClose,
  sources,
  botSettings,
}: {
  open: boolean;
  onClose: () => void;
  sources: string[];
  botSettings: BotSettings;
}) {
  const [status, setStatus] = useState<BotBenchmarkStatus | null>(null);
  const [count, setCount] = useState(5);
  const [styles, setStyles] = useState<BotStyle[]>(["analitico", "enciclopedico", "autopesquisa"]);
  const [vsMode, setVsMode] = useState<"default" | "none" | "both">("default");
  const [runJudge, setRunJudge] = useState(true);
  const [grid, setGrid] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    const poll = () => {
      api.botBenchmarkStatus()
        .then((s) => { if (alive) setStatus(s); })
        .catch(() => undefined);
    };
    poll();
    const t = window.setInterval(poll, 2500);
    return () => { alive = false; window.clearInterval(t); };
  }, [open]);

  if (!open) return null;

  const job = status?.job;
  const log = status?.log;
  const running = Boolean(job?.running);
  const maxN = status?.suiteSize ?? 15;
  const pct = job && job.total > 0 ? Math.round((100 * job.done) / job.total) : 0;

  const toggleStyle = (id: BotStyle) => {
    setStyles((cur) => {
      const next = cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id];
      return next.length ? next : [id];
    });
  };

  const startBatch = async () => {
    setError(null);
    try {
      const vectorStores: ("default" | "none")[] = vsMode === "both" ? ["default", "none"] : [vsMode];
      const next = await api.botBenchmarkStart({
        count,
        sources,
        styles,
        vectorStores,
        botModel: botSettings.model,
        botEffort: botSettings.effort,
        compareModel: botSettings.compareModel,
        compareEffort: botSettings.compareEffort,
        runJudge,
        grid,
      });
      setStatus(next);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const cancelBatch = async () => {
    try {
      await api.botBenchmarkCancel();
      const s = await api.botBenchmarkStatus();
      setStatus(s);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const clearLog = async () => {
    try {
      await api.botBenchmarkClear();
      const s = await api.botBenchmarkStatus();
      setStatus(s);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4 backdrop-blur-xs">
      <div
        role="dialog"
        aria-label="Testes programados e LOG de comparações do BOT"
        className="w-full max-w-lg rounded-2xl border border-line bg-surface p-5 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-line pb-3">
          <div>
            <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wider text-clay uppercase">
              <FlaskConical size={13} />
              <span>Benchmark A/B & LOG</span>
            </div>
            <h2 className="mt-0.5 font-serif text-xl font-semibold text-ink">Testes Programados do BOT</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar"
            className="rounded-lg p-1.5 text-muted hover:bg-line/50 hover:text-ink"
          >
            <X size={16} />
          </button>
        </div>

        <div className="mt-4 space-y-4 text-xs">
          {/* Resumo do LOG persistido */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-paper/70 px-3.5 py-2.5">
            <div>
              <div className="font-medium text-ink">
                LOG gravado: <span className="text-clay tabular-nums">{log?.count ?? 0}</span> comparações
              </div>
              <div className="text-[11px] text-muted">
                {log?.manualCount ?? 0} manuais · {log?.batchCount ?? 0} programadas · {log?.withJudge ?? 0} com Juiz IA
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <a
                href={api.botBenchmarkDownloadUrl()}
                className={cx(
                  "inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-[11.5px] font-medium text-ink-soft hover:text-ink",
                  !(log && log.count > 0) && "pointer-events-none opacity-40",
                )}
              >
                <Download size={12} /> JSONL
              </a>
              <button
                type="button"
                disabled={running || !(log && log.count > 0)}
                onClick={() => void clearLog()}
                title="Limpar arquivo de LOG"
                className="rounded-lg border border-line bg-surface p-1.5 text-muted hover:text-[var(--tone-rose-fg)] disabled:opacity-40"
              >
                <Trash2 size={13} />
              </button>
            </div>
          </div>

          {/* Configuração da bateria */}
          <div className="space-y-3">
            <div>
              <div className="mb-1.5 font-medium text-ink-soft">Quantidade de consultas automáticas (suíte curada)</div>
              <div className="flex gap-1.5">
                {[3, 5, 10, maxN].filter((v, i, arr) => v <= maxN && arr.indexOf(v) === i).map((n) => (
                  <button
                    key={n}
                    type="button"
                    disabled={running}
                    onClick={() => setCount(n)}
                    className={cx(
                      "flex-1 rounded-lg border py-1.5 font-medium transition",
                      count === n
                        ? "border-clay/40 bg-clay-soft text-clay"
                        : "border-line bg-paper text-muted hover:text-ink",
                    )}
                  >
                    {n} {n === maxN ? "(todas)" : "consultas"}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <div className="mb-1.5 font-medium text-ink-soft">Estilos alternados na bateria</div>
              <div className="flex flex-wrap gap-1.5">
                {ALL_STYLES.map((s) => {
                  const on = styles.includes(s.id);
                  return (
                    <button
                      key={s.id}
                      type="button"
                      disabled={running}
                      onClick={() => toggleStyle(s.id)}
                      className={cx(
                        "rounded-full border px-3 py-1 text-[11.5px] transition",
                        on
                          ? "border-clay/40 bg-clay-soft font-medium text-clay"
                          : "border-line bg-paper text-muted hover:text-ink",
                      )}
                    >
                      {on ? "✓ " : ""}{s.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <div className="mb-1.5 font-medium text-ink-soft">Tipo de bateria</div>
              <div className="flex flex-wrap gap-1.5">
                {[
                  { on: false, label: "A/B (BOT × Padrão)" },
                  { on: true, label: "Grade 2×2 (busca × prompt)" },
                ].map((opt) => (
                  <button
                    key={opt.label}
                    type="button"
                    disabled={running}
                    onClick={() => setGrid(opt.on)}
                    className={cx(
                      "rounded-full border px-3 py-1 text-[11.5px] font-medium transition-colors disabled:opacity-50",
                      grid === opt.on ? "border-clay bg-clay/10 text-clay" : "border-line bg-paper text-muted hover:text-ink",
                    )}
                  >
                    {grid === opt.on ? "✓ " : ""}{opt.label}
                  </button>
                ))}
              </div>
              {grid && (
                <p className="mt-1.5 text-[11px] leading-relaxed text-muted">
                  Cada pergunta gera 4 respostas com o modelo do BOT: Vector Store e Mini-Funil, cada um com o prompt
                  padrão e com o Grounded. O Grounded sobre o Vector Store usa os mesmos pedaços que a busca padrão trouxe.
                  O juiz cego dá nota às quatro.
                </p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className={cx(grid && "invisible")}>
                <div className="mb-1.5 font-medium text-ink-soft">Vector Store (BOT Padrão)</div>
                <select
                  value={vsMode}
                  disabled={running}
                  onChange={(e) => setVsMode(e.target.value as "default" | "none" | "both")}
                  className="h-8 w-full rounded-lg border border-line bg-paper px-2 text-xs text-ink outline-none"
                >
                  <option value="default">CONS_LIBRARY (padrão)</option>
                  <option value="none">Nenhum (modelo puro)</option>
                  <option value="both">Alternar ambos</option>
                </select>
              </div>
              <div className="flex flex-col justify-end">
                <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-line bg-paper px-2.5 py-1.5">
                  <span className="text-ink-soft">Avaliar com Juiz IA</span>
                  <input
                    type="checkbox"
                    checked={runJudge}
                    disabled={running}
                    onChange={(e) => setRunJudge(e.target.checked)}
                    className="accent-clay"
                  />
                </label>
              </div>
            </div>

            <p className="text-[11px] leading-relaxed text-muted">
              Usa o escopo atual de obras ({sources.length || "padrão"}), BOT em <b>{botSettings.model}</b> ({botSettings.effort})
              e Comparação em <b>{botSettings.compareModel}</b> ({botSettings.compareEffort}). Cada rodada é salva em{" "}
              <code className="text-[10.5px]">data/bot_benchmark_log.jsonl</code>.
            </p>
          </div>

          {log?.grid && <GridSummary summary={log.grid} />}

          {/* Progresso ao vivo */}
          {job && (job.running || job.done > 0) && (
            <div className="space-y-2 rounded-xl border border-line bg-paper/70 p-3">
              <div className="flex items-center justify-between text-[11.5px]">
                <span className="flex items-center gap-1.5 font-medium text-ink">
                  {job.running && <Loader2 size={12} className="animate-spin text-clay" />}
                  {job.running ? `Executando ${job.done + 1} de ${job.total}…` : `Concluído: ${job.done} de ${job.total}`}
                </span>
                <span className="text-muted tabular-nums">
                  {pct}% · US$ {job.totalCostUsd.toFixed(4)}
                  {job.errors > 0 && ` · ${job.errors} erro(s)`}
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-line">
                <div className="h-full rounded-full bg-clay transition-all" style={{ width: `${pct}%` }} />
              </div>
              {job.currentQuestion && (
                <div className="truncate text-[11px] text-muted">
                  Atual ({job.currentStyle} · {job.currentVectorStore}): «{job.currentQuestion}»
                </div>
              )}
              {job.lastError && (
                <div className="text-[11px] text-[var(--tone-rose-fg)]">{job.lastError}</div>
              )}
            </div>
          )}

          {error && (
            <p role="alert" className="rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-3 py-2 text-xs text-[var(--tone-rose-fg)]">
              {error}
            </p>
          )}

          <div className="flex items-center justify-end gap-2 border-t border-line pt-3">
            {running ? (
              <button
                type="button"
                onClick={() => void cancelBatch()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-3.5 py-2 text-xs font-medium text-[var(--tone-rose-fg)] hover:brightness-95"
              >
                <Square size={12} /> Cancelar bateria
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void startBatch()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-clay px-4 py-2 text-xs font-medium text-white shadow-xs transition hover:brightness-105"
              >
                <Play size={12} /> Iniciar bateria ({count} consultas)
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function signed(n: number) {
  return `${n > 0 ? "+" : ""}${n.toFixed(1)}`;
}

/** O placar médio da grade 2×2: as quatro células e quanto cada eixo muda a nota, em média. */
function GridSummary({ summary }: { summary: BotGridSummary }) {
  const rows: [string, keyof BotGridSummary["cells"], keyof BotGridSummary["cells"]][] = [
    ["Vector Store", "vs_padrao", "vs_grounded"],
    ["Mini-Funil", "mf_padrao", "mf_grounded"],
  ];
  const fmt = (key: keyof BotGridSummary["cells"]) => {
    const c = summary.cells[key];
    return `${c.mean?.toFixed(1) ?? "—"} · ${c.wins} vitória${c.wins === 1 ? "" : "s"}`;
  };
  return (
    <div className="space-y-2 rounded-xl border border-line bg-paper/70 p-3">
      <div className="font-medium text-ink">
        Grade 2×2 · placar médio do juiz cego ({summary.questions} pergunta{summary.questions === 1 ? "" : "s"}, máx. 40)
      </div>
      <table className="w-full text-[11.5px] tabular-nums">
        <thead>
          <tr className="text-left text-muted">
            <th className="font-medium">Busca ↓ · Prompt →</th>
            <th className="font-medium">Padrão</th>
            <th className="font-medium">Grounded</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, a, b]) => (
            <tr key={label}>
              <td className="py-0.5 text-ink-soft">{label}</td>
              <td className="py-0.5 text-ink">{fmt(a)}</td>
              <td className="py-0.5 text-ink">{fmt(b)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="text-[11px] text-muted">
        Efeito médio da busca (Mini-Funil − Vector Store): <b className="text-ink">{signed(summary.efeitoRecuperacao)}</b>
        {" · "}do prompt (Grounded − padrão): <b className="text-ink">{signed(summary.efeitoRedacao)}</b>
      </div>
    </div>
  );
}
