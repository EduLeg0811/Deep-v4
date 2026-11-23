import { Check, Columns2, Download, FlaskConical, GitBranch, Library, MessageSquareText, RotateCcw } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../../lib/api";
import { ENC_INDEX, hiddenEnc, menuSources, NO_SOURCES, shortSourceLabel } from "../../lib/config";
import { toneVars, type Tone } from "../../lib/tones";
import type { BotSettings, BotStyle, EncMode, Options, Settings } from "../../lib/types";
import { cx, Segmented } from "../ui";
import { BotBenchmarkModal } from "./BotBenchmarkModal";

export const DEFAULT_BOT_SETTINGS: BotSettings = {
  style: "analitico",
  model: "gpt-6.1-sol",
  effort: "low",
  compareEnabled: false,
  compareModel: "gpt-6.1-sol",
  compareEffort: "low",
  compareVectorStore: "default",
  logEnabled: false,
};

const EFFORT_LABELS: Record<string, string> = {
  none: "nenhum",
  low: "baixo",
  medium: "médio",
  high: "alto",
};

function Card({ tone, icon, title, children }: { tone: Tone; icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <section style={toneVars(tone)} className="rounded-xl border border-line bg-surface/70 px-2.5 py-2.5">
      <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">
        <span className="grid size-5 shrink-0 place-items-center rounded-md bg-[var(--tone-bg)]">{icon}</span>
        <span className="truncate">{title}</span>
      </div>
      <div className="space-y-2">{children}</div>
    </section>
  );
}

export function BotSettingsPanel({
  options,
  settings,
  setSettings,
  botSettings,
  setBotSettings,
  advanced,
  onOpenCorpus,
}: {
  options: Options | null;
  settings: Settings;
  setSettings: (s: Settings) => void;
  botSettings: BotSettings;
  setBotSettings: (b: BotSettings) => void;
  advanced: boolean;
  onOpenCorpus?: () => void;
}) {
  const models = options?.models?.length ? options.models : [botSettings.model];
  const effortsFor = (m: string) => options?.modelEfforts?.[m] ?? options?.efforts ?? ["none", "low", "medium", "high"];
  const [benchOpen, setBenchOpen] = useState(false);
  const [logCount, setLogCount] = useState<number | null>(null);

  useEffect(() => {
    let alive = true;
    api.botBenchmarkStatus()
      .then((s) => { if (alive) setLogCount(s.log.count); })
      .catch(() => undefined);
    return () => { alive = false; };
  }, [benchOpen]);

  const allSources = options?.sources ?? [];
  const enc: EncMode = settings.encMode ?? "wv";
  const visibleSources = menuSources(allSources, advanced, enc);
  const selected = settings.sources.includes(NO_SOURCES)
    ? []
    : settings.sources.length
      ? settings.sources
      : visibleSources.map((s) => s.indexId);
  const visibleSelected = visibleSources.filter((s) => selected.includes(s.indexId)).length;

  const toggleSource = (id: string) => {
    const next = selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id];
    setSettings({ ...settings, sources: next.length ? next : [NO_SOURCES] });
  };
  const selectAllSources = () => {
    const ids = visibleSources.map((s) => s.indexId);
    setSettings({ ...settings, sources: ids });
  };
  const setEnc = (mode: EncMode) => {
    const nextVisible = menuSources(allSources, advanced, mode);
    const hide = new Set(hiddenEnc(mode));
    const currentEncOn = selected.some((id) => id === ENC_INDEX.wv || id === ENC_INDEX.authors || id === ENC_INDEX.all);
    const base = selected.filter((id) => !hide.has(id) && id !== ENC_INDEX.wv && id !== ENC_INDEX.authors && id !== ENC_INDEX.all);
    const encId = ENC_INDEX[mode];
    const next = currentEncOn && nextVisible.some((s) => s.indexId === encId) ? [...base, encId] : base;
    setSettings({ ...settings, encMode: mode, sources: next.length ? next : [NO_SOURCES] });
  };

  const patchBot = (p: Partial<BotSettings>) => {
    const next = { ...botSettings, ...p };
    const botEffs = effortsFor(next.model);
    if (botEffs.length && !botEffs.includes(next.effort)) next.effort = botEffs[0];
    const cmpEffs = effortsFor(next.compareModel);
    if (cmpEffs.length && !cmpEffs.includes(next.compareEffort)) next.compareEffort = cmpEffs[0];
    setBotSettings(next);
  };

  const restoreBot = () => {
    const defaultModel = options?.defaults?.reasoningModel || options?.models?.[0] || DEFAULT_BOT_SETTINGS.model;
    const defaultEffort = options?.defaults?.effort || DEFAULT_BOT_SETTINGS.effort;
    const effs = effortsFor(defaultModel);
    const safeEffort = effs.includes(defaultEffort) ? defaultEffort : effs[0];
    setBotSettings({
      ...DEFAULT_BOT_SETTINGS,
      model: defaultModel,
      effort: safeEffort,
      compareModel: defaultModel,
      compareEffort: safeEffort,
    });
  };

  const selectCls =
    "h-7 w-full rounded-lg border border-line bg-paper px-2 text-[11.5px] font-medium text-ink outline-none focus:border-clay/50";

  return (
    <div className="space-y-2.5 px-3 pb-4 [&_:focus-visible]:outline-2 [&_:focus-visible]:outline-offset-1 [&_:focus-visible]:outline-clay">
      <div className="sticky top-0 z-10 -mx-3 flex items-center justify-between gap-2 border-b border-line/70 bg-sidebar/95 px-3 py-1.5 backdrop-blur-xs">
        <span className="text-[11px] font-semibold tracking-wide text-clay uppercase">Ajustes · BOT Ontológico</span>
        <button
          type="button"
          onClick={restoreBot}
          title="Restaurar padrões do BOT Ontológico"
          aria-label="Restaurar padrões do BOT"
          className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-line/60 hover:text-ink"
        >
          <RotateCcw size={13} />
        </button>
      </div>

      {/* 1. Fontes (escopo estrito do BOT) */}
      <Card tone="fontes" icon={<Library size={11} />} title={`Fontes · ${visibleSelected}/${visibleSources.length || "–"} obras`}>
        <div className="flex flex-wrap gap-1">
          {visibleSources.map((s) => {
            const on = selected.includes(s.indexId);
            return (
              <button
                key={s.indexId}
                type="button"
                aria-pressed={on}
                onClick={() => toggleSource(s.indexId)}
                title={`${s.label} · ${s.records} registros`}
                className={cx(
                  "inline-flex min-h-6 max-w-full items-center gap-1 truncate rounded-full border px-2 py-0.5 text-[11px] transition-colors",
                  on
                    ? "border-line-strong bg-sidebar font-medium text-ink"
                    : "border-line text-muted hover:border-line-strong hover:text-ink",
                )}
              >
                {on && <Check size={10} className="shrink-0 text-ink-soft" aria-hidden />}
                <span className="truncate">{shortSourceLabel(s.label)}</span>
              </button>
            );
          })}
        </div>
        <div className="flex gap-3 text-[11px] text-muted">
          <button type="button" disabled={!visibleSources.length} className="min-h-6 hover:text-ink hover:underline disabled:opacity-50" onClick={selectAllSources}>
            Todas as obras visíveis
          </button>
          <button type="button" className="min-h-6 hover:text-ink hover:underline" onClick={() => setSettings({ ...settings, sources: [NO_SOURCES] })}>
            Nenhuma
          </button>
        </div>
        <div className="space-y-1 pt-0.5">
          <div className="text-[10px] font-semibold tracking-wide text-[var(--tone)] uppercase">Enciclopédia</div>
          <Segmented<EncMode>
            full
            compact
            value={enc}
            onChange={setEnc}
            options={[
              { value: "wv", label: "WV" },
              { value: "authors", label: "Autores" },
              { value: "all", label: "Todos" },
            ]}
          />
        </div>
        {onOpenCorpus && (
          <button
            type="button"
            onClick={onOpenCorpus}
            className="mt-1 flex w-full items-center justify-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-1.5 text-[11.5px] font-medium text-ink-soft transition-colors hover:border-clay/40 hover:text-clay"
          >
            <GitBranch size={12} /> Mapa de Continuidade do Corpus
          </button>
        )}
      </Card>

      {/* 2. Parâmetros do BOT Ontológico */}
      <Card tone="clay" icon={<MessageSquareText size={11} />} title="BOT Ontológico">
        <div className="space-y-1">
          <span className="text-[11.5px] text-ink-soft">Estilo padrão</span>
          <Segmented<BotStyle>
            full
            compact
            value={botSettings.style}
            onChange={(v) => patchBot({ style: v })}
            options={[
              { value: "analitico", label: "Analítico" },
              { value: "enciclopedico", label: "Enciclop." },
              { value: "autopesquisa", label: "Autopesq." },
            ]}
          />
        </div>
        <div className="grid grid-cols-[minmax(0,1fr)_82px] gap-1.5">
          <label className="space-y-1">
            <span className="text-[11px] text-muted">Modelo LLM</span>
            <select
              aria-label="Modelo do BOT Ontológico"
              value={models.includes(botSettings.model) ? botSettings.model : models[0]}
              onChange={(e) => patchBot({ model: e.target.value })}
              className={selectCls}
            >
              {models.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-muted">Esforço</span>
            <select
              aria-label="Esforço do BOT Ontológico"
              value={effortsFor(botSettings.model).includes(botSettings.effort) ? botSettings.effort : effortsFor(botSettings.model)[0]}
              onChange={(e) => patchBot({ effort: e.target.value })}
              className={selectCls}
            >
              {effortsFor(botSettings.model).map((ef) => (
                <option key={ef} value={ef}>{EFFORT_LABELS[ef] ?? ef}</option>
              ))}
            </select>
          </label>
        </div>
      </Card>

      {/* 3. Comparação A/B com BOT Padrão (Responses API) */}
      <Card tone="indigo" icon={<Columns2 size={11} />} title="Comparação (BOT Padrão)">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[12px] leading-tight text-ink-soft">Habilitar comparação A/B</span>
          <button
            type="button"
            role="switch"
            aria-checked={botSettings.compareEnabled}
            aria-label="Habilitar comparação A/B com BOT Padrão"
            onClick={() => patchBot({ compareEnabled: !botSettings.compareEnabled })}
            className={cx("relative block h-6 w-10 shrink-0 rounded-full transition-colors", botSettings.compareEnabled ? "bg-[var(--tone)]" : "bg-line-strong")}
          >
            <span className={cx("absolute top-1 left-1 size-4 rounded-full bg-white shadow-sm transition-transform", botSettings.compareEnabled && "translate-x-4")} />
          </button>
        </div>
        {botSettings.compareEnabled && (
          <div className="space-y-2 border-t border-line/60 pt-2">
            <div className="grid grid-cols-[minmax(0,1fr)_82px] gap-1.5">
              <label className="space-y-1">
                <span className="text-[11px] text-muted">Modelo (Responses)</span>
                <select
                  aria-label="Modelo da comparação"
                  value={models.includes(botSettings.compareModel) ? botSettings.compareModel : models[0]}
                  onChange={(e) => patchBot({ compareModel: e.target.value })}
                  className={selectCls}
                >
                  {models.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </label>
              <label className="space-y-1">
                <span className="text-[11px] text-muted">Esforço</span>
                <select
                  aria-label="Esforço da comparação"
                  value={effortsFor(botSettings.compareModel).includes(botSettings.compareEffort) ? botSettings.compareEffort : effortsFor(botSettings.compareModel)[0]}
                  onChange={(e) => patchBot({ compareEffort: e.target.value })}
                  className={selectCls}
                >
                  {effortsFor(botSettings.compareModel).map((ef) => (
                    <option key={ef} value={ef}>{EFFORT_LABELS[ef] ?? ef}</option>
                  ))}
                </select>
              </label>
            </div>
            <div className="space-y-1">
              <span className="text-[11px] text-muted">Vector Store</span>
              <Segmented<"default" | "none">
                full
                compact
                value={botSettings.compareVectorStore}
                onChange={(v) => patchBot({ compareVectorStore: v })}
                options={[
                  { value: "default", label: "CONS_LIBRARY" },
                  { value: "none", label: "Nenhum" },
                ]}
              />
            </div>
            <div className="flex items-center justify-between gap-2 pt-0.5">
              <span className="text-[11.5px] leading-tight text-ink-soft">Gravar LOG das comparações</span>
              <button
                type="button"
                role="switch"
                aria-checked={Boolean(botSettings.logEnabled)}
                aria-label="Gravar LOG das comparações A/B"
                onClick={() => patchBot({ logEnabled: !botSettings.logEnabled })}
                className={cx("relative block h-5 w-9 shrink-0 rounded-full transition-colors", botSettings.logEnabled ? "bg-[var(--tone)]" : "bg-line-strong")}
              >
                <span className={cx("absolute top-0.5 left-0.5 size-4 rounded-full bg-white shadow-sm transition-transform", botSettings.logEnabled && "translate-x-4")} />
              </button>
            </div>
            {logCount != null && logCount > 0 && (
              <div className="flex items-center justify-between text-[11px] text-muted">
                <span>{logCount} {logCount === 1 ? "comparação gravada" : "comparações gravadas"}</span>
                <a href={api.botBenchmarkDownloadUrl()} className="inline-flex items-center gap-1 text-[var(--tone)] hover:underline">
                  <Download size={11} /> JSONL
                </a>
              </div>
            )}
            <p className="text-[11px] leading-snug text-muted">
              Ao enviar na tela principal ou no BOT, as duas respostas disparam em paralelo automaticamente.
            </p>
          </div>
        )}
      </Card>

      <div className="flex items-center gap-1.5 border-t border-line pt-1.5">
        <button
          type="button"
          onClick={restoreBot}
          className="flex flex-1 items-center justify-center gap-1.5 rounded-xl py-1.5 text-xs text-muted hover:bg-line/50 hover:text-ink"
        >
          <RotateCcw size={13} /> Restaurar padrões
        </button>
        <button
          type="button"
          onClick={() => setBenchOpen(true)}
          title="Testes programados (Benchmark A/B) e LOG de comparações"
          aria-label="Testes programados do BOT"
          className="inline-flex items-center gap-1 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-xs font-medium text-clay shadow-xs transition hover:border-clay/40 hover:bg-clay-soft/50"
        >
          <FlaskConical size={13} />
          <span>Testes</span>
        </button>
      </div>

      <BotBenchmarkModal
        open={benchOpen}
        onClose={() => setBenchOpen(false)}
        sources={selected}
        botSettings={botSettings}
      />
    </div>
  );
}
