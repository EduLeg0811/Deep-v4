import { Check, ChevronDown, Columns2, Download, FlaskConical, Library, MessageSquareText, Pin, RotateCcw, SlidersHorizontal, Tags } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../../lib/api";
import { sourceNickname, useFullSourceNames } from "../../lib/apelidos";
import { defaultAllSourceIds, menuSources, NO_SOURCES } from "../../lib/config";
import { toneVars, type Tone } from "../../lib/tones";
import type { BotSettings, BotStyle, Options, Settings } from "../../lib/types";
import { cx, InfoTip, Segmented } from "../ui";
import { DEFAULT_BOT_SETTINGS, DEFAULT_BOT_SOURCE_WEIGHTS } from "../../lib/settings";
import { BotBenchmarkModal } from "./BotBenchmarkModal";
import { EFFORT_LABELS } from "./labels";
import { MODELO_RACIOCINIO } from "../../lib/modelos.gerado";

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
  botSettings,
  setBotSettings,
  defaults,
  hasPinnedDefaults = false,
  onPinDefaults,
  onResetFactoryDefaults,
  advanced,
}: {
  options: Options | null;
  settings: Settings;
  setSettings: (s: Settings) => void;
  botSettings: BotSettings;
  setBotSettings: (b: BotSettings) => void;
  defaults?: BotSettings;
  hasPinnedDefaults?: boolean;
  onPinDefaults?: (b: BotSettings) => void;
  onResetFactoryDefaults?: () => void;
  advanced: boolean;
}) {
  const models = options?.models?.length ? options.models : [botSettings.model];
  const effortsFor = (m: string) => options?.modelEfforts?.[m] ?? options?.efforts ?? ["none", "low", "medium", "high"];
  const [benchOpen, setBenchOpen] = useState(false);
  const [labOpen, setLabOpen] = useState(false);
  const [weightsOpen, setWeightsOpen] = useState(false);
  const [logCount, setLogCount] = useState<number | null>(null);
  const [pinMsg, setPinMsg] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api.botBenchmarkStatus()
      .then((s) => { if (alive) setLogCount(s.log.count); })
      .catch(() => undefined);
    return () => { alive = false; };
  }, [benchOpen]);

  const allSources = options?.sources ?? [];
  const botSources = botSettings.sources ?? DEFAULT_BOT_SETTINGS.sources!;
  const visibleSources = menuSources(allSources, true);
  const [fullNames, setFullNames] = useFullSourceNames();
  const shownName = (s: { indexId: string; label: string }) => (fullNames ? s.label : sourceNickname(s.indexId, s.label));
  const shownSources = [...visibleSources].sort((a, b) => shownName(a).localeCompare(shownName(b), "pt", { sensitivity: "base" }));
  const selected = botSources.includes(NO_SOURCES)
    ? []
    : botSources.length
      ? botSources
      : visibleSources.map((s) => s.indexId);
  const visibleSelected = visibleSources.filter((s) => selected.includes(s.indexId)).length;

  const patchBot = (p: Partial<BotSettings>) => {
    const next = { ...botSettings, ...p };
    const botEffs = effortsFor(next.model);
    if (botEffs.length && !botEffs.includes(next.effort)) next.effort = botEffs[0];
    const cmpEffs = effortsFor(next.compareModel);
    if (cmpEffs.length && !cmpEffs.includes(next.compareEffort)) next.compareEffort = cmpEffs[0];
    setBotSettings(next);
  };

  const toggleSource = (id: string) => {
    const next = selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id];
    patchBot({ sources: next.length ? next : [NO_SOURCES] });
  };
  const selectAllSources = () => {
    const ids = defaultAllSourceIds(visibleSources);
    patchBot({ sources: ids.length ? ids : [NO_SOURCES] });
  };
  const restoreBot = () => {
    const base = defaults ?? DEFAULT_BOT_SETTINGS;
    const preferred = models.includes(base.model) ? base.model : (models.includes(MODELO_RACIOCINIO) ? MODELO_RACIOCINIO : (models[0] || DEFAULT_BOT_SETTINGS.model));
    const effs = effortsFor(preferred);
    const safeEffort = effs.includes(base.effort) ? base.effort : (effs.includes("medium") ? "medium" : (effs.includes("low") ? "low" : effs[0]));
    setBotSettings({
      ...base,
      model: preferred,
      effort: safeEffort,
      compareModel: models.includes(base.compareModel ?? preferred) ? (base.compareModel ?? preferred) : preferred,
      compareEffort: effs.includes(base.compareEffort ?? safeEffort) ? (base.compareEffort ?? safeEffort) : safeEffort,
    });
  };

  const selectCls =
    "h-7 w-full rounded-lg border border-line bg-paper px-2 text-[11.5px] font-medium text-ink outline-none focus:border-clay/50";
  void advanced;

  const lexLimit = botSettings.lexLimit ?? DEFAULT_BOT_SETTINGS.lexLimit!;
  const semLimit = botSettings.semLimit ?? DEFAULT_BOT_SETTINGS.semLimit!;
  const candidateBudget = botSettings.candidateBudget ?? DEFAULT_BOT_SETTINGS.candidateBudget!;
  const resultLimit = Math.min(botSettings.resultLimit ?? DEFAULT_BOT_SETTINGS.resultLimit!, candidateBudget);
  const minRelevance = botSettings.minRelevance ?? DEFAULT_BOT_SETTINGS.minRelevance!;
  const weightsMap: Record<string, number> = { ...DEFAULT_BOT_SOURCE_WEIGHTS, ...(botSettings.sourceWeights ?? {}) };
  const weightOf = (id: string) => {
    const raw = weightsMap[id.toLowerCase()];
    return Number.isFinite(raw) ? Math.max(1, Math.min(5, Math.round(raw))) : 3;
  };
  const activeWeightedSources = visibleSources
    .filter((s) => selected.includes(s.indexId))
    .sort((a, b) => weightOf(b.indexId) - weightOf(a.indexId)
      || shownName(a).localeCompare(shownName(b), "pt", { sensitivity: "base" }));
  const totalSelectedWeight = Math.max(1, activeWeightedSources.reduce((acc, s) => acc + weightOf(s.indexId), 0));
  const maxShare = activeWeightedSources.length >= 3 ? Math.max(4, Math.round(resultLimit * 0.45)) : resultLimit;
  const maxSlotsOf = (id: string) => {
    const w = weightOf(id);
    const floor = w >= 3 ? 2 : 1;
    const raw = Math.round(resultLimit * (w / totalSelectedWeight) * 1.35);
    return Math.max(floor, Math.min(maxShare, raw));
  };
  const setWeight = (id: string, nextWeight: number) => {
    patchBot({ sourceWeights: { ...weightsMap, [id.toLowerCase()]: Math.max(1, Math.min(5, nextWeight)) } });
  };

  const clampNum = (v: number, lo: number, hi: number, fallback: number) =>
    Number.isFinite(v) ? Math.max(lo, Math.min(hi, v)) : fallback;

  const numCls =
    "h-7 w-full rounded-lg border border-line bg-paper px-2 text-[11.5px] font-medium tabular-nums text-ink outline-none focus:border-clay/50";

  return (
    <div className="space-y-2.5 px-3 pb-4 [&_:focus-visible]:outline-2 [&_:focus-visible]:outline-offset-1 [&_:focus-visible]:outline-clay">
      <div className="sticky top-0 z-10 -mx-3 flex items-center justify-between gap-2 border-b border-line/70 bg-sidebar/95 px-3 py-1.5 backdrop-blur-xs">
        <span className="text-[11px] font-semibold tracking-wide text-clay uppercase">
          Ajustes · BOT Grounded{pinMsg ? ` · ${pinMsg}` : ""}
        </span>
        <div className="flex items-center gap-0.5">
          {onPinDefaults && (
            <button
              type="button"
              onClick={() => {
                onPinDefaults({ ...botSettings });
                setPinMsg("fixado");
                window.setTimeout(() => setPinMsg(null), 1500);
              }}
              title="Fixar ajustes atuais do BOT como default (salvo no servidor)"
              aria-label="Fixar atuais como default"
              className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-line/60 hover:text-ink"
            >
              <Pin size={13} className={hasPinnedDefaults ? "text-clay" : undefined} />
            </button>
          )}
          <button
            type="button"
            onClick={restoreBot}
            title="Restaurar padrões do BOT Grounded"
            aria-label="Restaurar padrões do BOT"
            className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-line/60 hover:text-ink"
          >
            <RotateCcw size={13} />
          </button>
        </div>
      </div>
      {hasPinnedDefaults && onResetFactoryDefaults && (
        <button
          type="button"
          onClick={() => {
            onResetFactoryDefaults();
            setPinMsg("fábrica");
            window.setTimeout(() => setPinMsg(null), 1500);
          }}
          className="w-full px-1 text-left text-[11px] text-muted/80 hover:text-ink"
        >
          Desafixar default (voltar ao padrão de fábrica)
        </button>
      )}

      {/* 1. Fontes próprias do BOT (independentes da Busca Corpus e Deep Research) */}
      <Card tone="fontes" icon={<Library size={11} />} title={`Fontes do BOT · ${visibleSelected}/${visibleSources.length || "–"}`}>
        <div className="flex flex-wrap gap-1">
          {shownSources.map((s) => {
            const on = selected.includes(s.indexId);
            return (
              <button
                key={s.indexId}
                type="button"
                aria-pressed={on}
                onClick={() => toggleSource(s.indexId)}
                title={`${fullNames ? sourceNickname(s.indexId, s.label) : s.label} · ${s.records} trechos`}
                className={cx(
                  "inline-flex min-h-6 max-w-full items-center gap-1 truncate rounded-full border px-2 py-0.5 text-[11px] transition-colors",
                  on
                    ? "border-line-strong bg-sidebar font-medium text-ink"
                    : "border-line text-muted hover:border-line-strong hover:text-ink",
                )}
              >
                {on && <Check size={10} className="shrink-0 text-ink-soft" aria-hidden />}
                <span className="truncate">{shownName(s)}</span>
              </button>
            );
          })}
        </div>
        {visibleSelected === 0 && (
          <p className="rounded-lg bg-[var(--tone-rose-bg)] px-2 py-1 text-[11px] text-[var(--tone-rose-fg)]">
            Nenhuma obra selecionada — o BOT não encontrará trechos no corpus.
          </p>
        )}
        <div className="flex gap-3 text-[11px] text-muted">
          <button type="button" disabled={!visibleSources.length} className="min-h-6 hover:text-ink hover:underline disabled:opacity-50" onClick={selectAllSources}>
            Todas
          </button>
          <button type="button" className="min-h-6 hover:text-ink hover:underline" onClick={() => patchBot({ sources: [NO_SOURCES] })}>
            Nenhuma
          </button>
          <button type="button" onClick={() => setFullNames(!fullNames)} aria-pressed={fullNames}
            aria-label={fullNames ? "Mostrar os apelidos das obras" : "Mostrar os nomes completos das obras"}
            title={fullNames ? "Mostrar os apelidos" : "Mostrar os nomes completos"}
            className="ml-auto grid size-6 place-items-center rounded-md text-muted/70 transition-colors hover:bg-line/60 hover:text-ink">
            <Tags size={12} aria-hidden />
          </button>
        </div>
        {activeWeightedSources.length > 1 && (
          <div className="border-t border-line/60 pt-2">
            <button
              type="button"
              onClick={() => setWeightsOpen((v) => !v)}
              aria-expanded={weightsOpen}
              className="flex w-full items-center gap-1.5 text-left text-[11px] font-medium text-ink-soft hover:text-ink"
            >
              <span>Importância por obra (1–5)</span>
              <span className="ml-0.5 inline-block align-middle">
                <InfoTip label="Sobre: Importância por obra">
                  Define o teto proporcional de vagas de cada obra na seleção final do BOT (5 = máxima prioridade, 1 = apoio pontual).
                </InfoTip>
              </span>
              <ChevronDown size={13} className={cx("ml-auto shrink-0 opacity-60 transition-transform", !weightsOpen && "-rotate-90")} />
            </button>
            {weightsOpen && (
              <div className="mt-2 space-y-1.5">
                <div className="max-h-56 space-y-1 overflow-y-auto pr-0.5">
                  {activeWeightedSources.map((s) => {
                    const w = weightOf(s.indexId);
                    const cap = maxSlotsOf(s.indexId);
                    return (
                      <div key={s.indexId} className="flex items-center gap-1.5 rounded-lg border border-line/60 bg-paper/70 px-2 py-1 text-[11px]">
                        <span className="min-w-0 flex-1 truncate text-ink" title={s.label}>
                          {shownName(s)}
                        </span>
                        <span className="shrink-0 text-[10px] text-muted tabular-nums" title="Vagas máximas proporcionais com todas as obras ativas">
                          ≤{cap}
                        </span>
                        <div className="inline-flex shrink-0 rounded-md border border-line bg-surface p-0.5" role="group" aria-label={`Importância de ${s.label}`}>
                          {[1, 2, 3, 4, 5].map((lvl) => (
                            <button
                              key={lvl}
                              type="button"
                              aria-pressed={w === lvl}
                              onClick={() => setWeight(s.indexId, lvl)}
                              className={cx(
                                "grid size-4 place-items-center rounded text-[10px] font-semibold tabular-nums transition-colors",
                                w === lvl ? "bg-clay text-white" : "text-muted hover:text-ink",
                              )}
                            >
                              {lvl}
                            </button>
                          ))}
                        </div>
                      </div>
                    );
                  })}
                </div>
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => patchBot({ sourceWeights: { ...DEFAULT_BOT_SOURCE_WEIGHTS } })}
                    className="text-[10.5px] text-muted hover:text-ink hover:underline"
                  >
                    Restaurar prioridades padrão
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </Card>

      {/* 2. Resposta e Modelo */}
      <Card tone="clay" icon={<MessageSquareText size={11} />} title="Resposta e Modelo">
        <div className="space-y-1">
          <span className="text-[11.5px] text-ink-soft">
            Estilo padrão
            <span className="ml-0.5 inline-block align-middle">
              <InfoTip label="Sobre: Estilo padrão">
                <b>Analítico:</b> articula trechos [T#] e separa análise de citações literais.<br />
                <b>Enciclopédico:</b> máxima fidelidade terminológica, sem extrapolações.<br />
                <b>Autopesquisa:</b> fundamenta nos trechos e propõe perguntas diagnósticas.
              </InfoTip>
            </span>
          </span>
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
            <span className="text-[11px] text-muted">
              Modelo LLM
              <span className="ml-0.5 inline-block align-middle">
                <InfoTip label="Sobre: Modelo LLM">Modelo de IA usado para redigir as respostas do BOT Grounded.</InfoTip>
              </span>
            </span>
            <select
              aria-label="Modelo do BOT Grounded"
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
            <span className="text-[11px] text-muted">
              Esforço
              <span className="ml-0.5 inline-block align-middle">
                <InfoTip label="Sobre: Esforço">Profundidade do raciocínio interno do modelo antes de responder.</InfoTip>
              </span>
            </span>
            <select
              aria-label="Esforço do BOT Grounded"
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

      {/* 3. Funil de Recuperação (Mini-Funil v2) */}
      <Card tone="sky" icon={<SlidersHorizontal size={11} />} title="Funil de Recuperação">
        <div className="grid grid-cols-2 gap-1.5">
          <label className="space-y-1">
            <span className="text-[11px] text-muted">
              Léxica / termo
              <span className="ml-0.5 inline-block align-middle">
                <InfoTip label="Sobre: Léxica / termo">Quantidade de resultados da busca léxica (BM25) por termo consultado.</InfoTip>
              </span>
            </span>
            <input
              type="number"
              min={10}
              max={200}
              step={10}
              aria-label="Limite da busca léxica por termo"
              value={lexLimit}
              onChange={(e) => patchBot({ lexLimit: clampNum(Number(e.target.value), 10, 200, 120) })}
              className={numCls}
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-muted">
              Semântica
              <span className="ml-0.5 inline-block align-middle">
                <InfoTip label="Sobre: Semântica">Quantidade de resultados da busca semântica (vetorial) nas obras selecionadas.</InfoTip>
              </span>
            </span>
            <input
              type="number"
              min={10}
              max={200}
              step={10}
              aria-label="Limite da busca semântica"
              value={semLimit}
              onChange={(e) => patchBot({ semLimit: clampNum(Number(e.target.value), 10, 200, 120) })}
              className={numCls}
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-muted">
              Candidatos avaliados
              <span className="ml-0.5 inline-block align-middle">
                <InfoTip label="Sobre: Candidatos avaliados">Trechos da léxica e da semântica, já fundidos, que a IA avalia antes de montar a base da conversa (até 250 cabem num lote rápido).</InfoTip>
              </span>
            </span>
            <input
              type="number"
              min={20}
              max={250}
              step={10}
              aria-label="Candidatos avaliados pela IA"
              value={candidateBudget}
              onChange={(e) => {
                const nextPool = clampNum(Number(e.target.value), 20, 250, 200);
                patchBot({ candidateBudget: nextPool, resultLimit: Math.min(resultLimit, nextPool) });
              }}
              className={numCls}
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-muted">
              Trechos ao LLM
              <span className="ml-0.5 inline-block align-middle">
                <InfoTip label="Sobre: Trechos ao LLM">Máximo de trechos selecionados por relevância, dimensão e importância de obra, até 32.000 caracteres de conteúdo.</InfoTip>
              </span>
            </span>
            <input
              type="number"
              min={6}
              max={Math.min(80, candidateBudget)}
              step={2}
              aria-label="Máximo de trechos finais enviados ao LLM"
              value={resultLimit}
              onChange={(e) => patchBot({ resultLimit: clampNum(Number(e.target.value), 6, Math.min(80, candidateBudget), 32) })}
              className={numCls}
            />
          </label>
        </div>
        <div className="flex items-center justify-between gap-2 pt-0.5">
          <span className="text-[11px] text-muted">
            Corte de relevância (0–10)
            <span className="ml-0.5 inline-block align-middle">
              <InfoTip label="Sobre: Corte de relevância">Nota mínima (0 a 10) na Decisions API para o trecho entrar na seleção final.</InfoTip>
            </span>
          </span>
          <input
            type="number"
            min={0.5}
            max={9}
            step={0.5}
            aria-label="Corte mínimo de relevância"
            value={minRelevance}
            onChange={(e) => patchBot({ minRelevance: clampNum(Number(e.target.value), 0.5, 9, 3) })}
            className="h-7 w-16 rounded-lg border border-line bg-paper px-2 text-right text-[11.5px] font-medium tabular-nums text-ink outline-none focus:border-clay/50"
          />
        </div>
      </Card>

      {/* 4. Gaveta recolhível: Laboratório (Comparação A/B, Benchmark e Corpus) */}
      <section style={toneVars("indigo")} className="rounded-xl border border-line bg-surface/70 px-2.5 py-2">
        <button
          type="button"
          onClick={() => setLabOpen((v) => !v)}
          aria-expanded={labOpen}
          className={cx("flex w-full items-center gap-1.5 text-left text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase", labOpen && "mb-2")}
        >
          <span className="grid size-5 shrink-0 place-items-center rounded-md bg-[var(--tone-bg)]"><Columns2 size={11} /></span>
          <span className="truncate">Laboratório · A/B e Benchmark</span>
          {botSettings.compareEnabled && (
            <span title="Comparação A/B ativa" className="size-1.5 shrink-0 rounded-full bg-[var(--tone)]" />
          )}
          <ChevronDown size={13} className={cx("ml-auto shrink-0 opacity-60 transition-transform", !labOpen && "-rotate-90")} />
        </button>
        {labOpen && (
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] leading-tight text-ink-soft">
                Habilitar comparação A/B
                <span className="ml-0.5 inline-block align-middle">
                  <InfoTip label="Sobre: Comparação A/B">Executa lado a lado o BOT Grounded e a Responses API padrão para comparar qualidade e citações.</InfoTip>
                </span>
              </span>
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
                  <span className="text-[11px] text-muted">
                    Vector Store
                    <span className="ml-0.5 inline-block align-middle">
                      <InfoTip label="Sobre: Vector Store">Define se a coluna de comparação usa o file_search na biblioteca CONS_LIBRARY ou responde sem RAG.</InfoTip>
                    </span>
                  </span>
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
                {botSettings.compareVectorStore === "default" && (
                  <div className="flex items-center justify-between gap-2 pt-0.5">
                    <span className="text-[11px] text-muted">
                      Chunks RAG (1–50)
                      <span className="ml-0.5 inline-block align-middle">
                        <InfoTip label="Sobre: Chunks RAG">Máximo de chunks vetoriais retornados por chamada file_search (teto OpenAI: 50).</InfoTip>
                      </span>
                    </span>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      step={2}
                      aria-label="Máximo de chunks RAG do BOT Padrão"
                      value={botSettings.compareVectorMaxResults ?? DEFAULT_BOT_SETTINGS.compareVectorMaxResults!}
                      onChange={(e) => patchBot({ compareVectorMaxResults: clampNum(Number(e.target.value), 1, 50, 24) })}
                      className="h-7 w-16 rounded-lg border border-line bg-paper px-2 text-right text-[11.5px] font-medium tabular-nums text-ink outline-none focus:border-clay/50"
                    />
                  </div>
                )}
                <div className="flex items-center justify-between gap-2 pt-0.5">
                  <span className="text-[11.5px] text-ink-soft">
                    Gravar log JSONL
                    <span className="ml-0.5 inline-block align-middle">
                      <InfoTip label="Sobre: Gravar log JSONL">Salva cada comparação A/B em arquivo JSONL para auditoria e análise posterior.</InfoTip>
                    </span>
                  </span>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={botSettings.logEnabled !== false}
                    aria-label="Gravar log JSONL das comparações"
                    onClick={() => patchBot({ logEnabled: botSettings.logEnabled === false })}
                    className={cx("relative block h-5 w-9 shrink-0 rounded-full transition-colors", botSettings.logEnabled !== false ? "bg-[var(--tone)]" : "bg-line-strong")}
                  >
                    <span className={cx("absolute top-0.5 left-0.5 size-4 rounded-full bg-white shadow-sm transition-transform", botSettings.logEnabled !== false && "translate-x-4")} />
                  </button>
                </div>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-1.5 border-t border-line/60 pt-2">
              <button
                type="button"
                onClick={() => setBenchOpen(true)}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-line bg-paper px-2 py-1.5 text-[11px] font-medium text-ink-soft transition-colors hover:border-clay/40 hover:text-clay"
              >
                <FlaskConical size={12} /> Benchmark
              </button>
              <a
                href={api.botBenchmarkDownloadUrl()}
                download="bot_benchmark_log.jsonl"
                className="inline-flex items-center gap-1 rounded-lg border border-line bg-paper px-2 py-1.5 text-[11px] text-muted transition-colors hover:text-ink"
                title="Baixar log JSONL das comparações"
              >
                <Download size={12} /> {logCount != null ? `Log (${logCount})` : "Log"}
              </a>
            </div>
          </div>
        )}
      </section>

      {benchOpen && (
        <BotBenchmarkModal
          open={benchOpen}
          botSettings={botSettings}
          sources={selected}
          onClose={() => setBenchOpen(false)}
        />
      )}
    </div>
  );
}
