import { ArrowUp, Globe2, LayoutGrid, Loader2, Search, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { NO_SOURCES } from "../../lib/config";
import { tabsOf } from "../../lib/tabs";
import type { Settings } from "../../lib/types";
import { cx } from "../ui";

const SEARCH_TYPES: { value: Settings["searchType"]; label: string }[] = [
  { value: "lexical", label: "Léxica" },
  { value: "semantic", label: "Semântica" },
  { value: "hybrid", label: "Híbrida" },
];

const LEXICAL_MATCHES: { value: Settings["lexicalMatch"]; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "all", label: "Todas" },
  { value: "any", label: "Alguma" },
  { value: "phrase", label: "Frase" },
];

const ORDERINGS: { value: Settings["ordering"]; label: string }[] = [
  { value: "bm25", label: "BM25" },
  { value: "explain", label: "IA" },
  { value: "source_order", label: "Início" },
];

function InlineSegmented<T extends string>({
  value,
  options,
  onChange,
  label,
  disabled = false,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg border border-line bg-paper p-0.5 text-[11.5px]">
      {options.map((o) => {
        const active = value === o.value;
        return (
          <button
            key={o.value}
            type="button"
            disabled={disabled || active}
            aria-pressed={active}
            onClick={() => onChange(o.value)}
            className={cx(
              "rounded-md px-2 py-0.5 transition-colors disabled:cursor-default",
              active ? "bg-surface font-medium text-ink shadow-2xs" : "text-muted hover:text-ink disabled:opacity-50",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

const EXPAND_VIEWS: { value: NonNullable<Settings["corpusExpandView"]>; label: string }[] = [
  { value: "unified", label: "Unificados" },
  { value: "separated", label: "Separados" },
];

const EFFORT_OPTS: { value: string; label: string }[] = [
  { value: "low", label: "Baixo" },
  { value: "medium", label: "Médio" },
  { value: "high", label: "Alto" },
];

const PER_SOURCE_PRESETS = [10, 20, 50] as const;

/** Faixa compacta de parâmetros imediatos da Busca Corpus (reutilizada na barra de resultados e na Porteira). */
function CorpusQuickControls({
  settings,
  totalSources,
  disabled = false,
  showPorteiraExtras = false,
  onPatch,
  onOpenSettings,
  onOpenVitrines,
  className,
}: {
  settings: Settings;
  totalSources: number;
  disabled?: boolean;
  /** Na Porteira, exibe também Variantes (Unificados/Separados) e Trechos/obra. */
  showPorteiraExtras?: boolean;
  onPatch: (patch: Partial<Settings>) => void;
  onOpenSettings?: () => void;
  onOpenVitrines?: () => void;
  className?: string;
}) {
  const noneSelected = settings.sources.includes(NO_SOURCES);
  const selectedCount = noneSelected ? 0 : settings.sources.length || totalSources;
  const searchType = settings.searchType;
  const showcasesCount = tabsOf(settings).filter((id) => id === "verbetes" || id === "pensatas").length;
  return (
    <div className={cx("flex flex-wrap items-center gap-x-3 gap-y-2 text-[11.5px] text-muted", className)}>
      <div className="inline-flex items-center gap-1.5">
        <span>Busca</span>
        <InlineSegmented
          label="Tipo de busca"
          value={searchType}
          options={SEARCH_TYPES}
          disabled={disabled}
          onChange={(v) => onPatch({ searchType: v })}
        />
      </div>

      {searchType !== "semantic" && (
        <>
          <div className="inline-flex items-center gap-1.5">
            <span>Termos</span>
            <InlineSegmented
              label="Correspondência"
              value={settings.lexicalMatch}
              options={LEXICAL_MATCHES}
              disabled={disabled}
              onChange={(v) => onPatch({ lexicalMatch: v })}
            />
          </div>

          {!showPorteiraExtras && (settings.porteiraMode === "off" || settings.termScope === "literal") && (
            <button
              type="button"
              disabled={disabled}
              aria-pressed={settings.lexicalStem}
              onClick={() => onPatch({ lexicalStem: !settings.lexicalStem })}
              title="Modo literal: busca pelo prefixo à direita das palavras (ex.: projeç*)"
              className={cx(
                "rounded-lg border px-2 py-0.5 text-[11.5px] transition-colors disabled:opacity-50",
                settings.lexicalStem
                  ? "border-clay/40 bg-clay-soft font-medium text-clay"
                  : "border-line bg-paper text-muted hover:text-ink",
              )}
            >
              Prefixo (*)
            </button>
          )}

          <div className="inline-flex items-center gap-1.5">
            <span>Ordem</span>
            <InlineSegmented
              label="Ordenação"
              value={settings.ordering}
              options={ORDERINGS}
              disabled={disabled}
              onChange={(v) => onPatch({ ordering: v })}
            />
          </div>

          {showPorteiraExtras && (
            <div className="inline-flex items-center gap-1.5">
              <span>Variantes</span>
              <InlineSegmented
                label="Exibição de variantes e sinônimos"
                value={settings.corpusExpandView ?? "unified"}
                options={EXPAND_VIEWS}
                disabled={disabled}
                onChange={(v) => onPatch({ corpusExpandView: v })}
              />
            </div>
          )}
        </>
      )}

      {showPorteiraExtras && (
        <div className="inline-flex items-center gap-1.5">
          <span>{searchType === "semantic" ? "Trechos" : "Trechos/obra"}</span>
          <div role="group" aria-label="Quantidade inicial de trechos" className="inline-flex rounded-lg border border-line bg-paper p-0.5 text-[11.5px]">
            {PER_SOURCE_PRESETS.map((n) => {
              const active = settings.lexicalPerSource === n;
              return (
                <button
                  key={n}
                  type="button"
                  disabled={disabled || active}
                  aria-pressed={active}
                  onClick={() => onPatch({ lexicalPerSource: n })}
                  className={cx(
                    "rounded-md px-2 py-0.5 tabular-nums transition-colors disabled:cursor-default",
                    active ? "bg-surface font-medium text-ink shadow-2xs" : "text-muted hover:text-ink disabled:opacity-50",
                  )}
                >
                  {n}
                </button>
              );
            })}
            {!PER_SOURCE_PRESETS.includes(settings.lexicalPerSource as (typeof PER_SOURCE_PRESETS)[number]) && (
              <span className="rounded-md bg-surface px-2 py-0.5 font-medium text-ink tabular-nums shadow-2xs">
                {settings.lexicalPerSource}
              </span>
            )}
          </div>
        </div>
      )}

      {(onOpenVitrines || onOpenSettings) && (
        <div className="ml-auto inline-flex items-center gap-1.5">
          {onOpenVitrines && (
            <button
              type="button"
              onClick={onOpenVitrines}
              title="Abrir Vitrines e Exibição no menu Ajustes"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-0.5 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
            >
              <LayoutGrid size={12} />
              <span>Vitrines ({showcasesCount}/2)</span>
            </button>
          )}
          {onOpenSettings && (
            <button
              type="button"
              onClick={onOpenSettings}
              title="Selecionar obras no card Fontes do menu Ajustes"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-0.5 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
            >
              <SlidersHorizontal size={12} />
              <span>{selectedCount} {selectedCount === 1 ? "obra" : "obras"}</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/** Barra de acesso rápido aos parâmetros imediatos dentro da Porteira (Busca Corpus e Deep Research). */
export function PorteiraQuickBar({
  settings,
  totalSources,
  models = [],
  onPatch,
  onOpenSettings,
  onOpenVitrines,
}: {
  settings: Settings;
  totalSources: number;
  models?: string[];
  onPatch: (patch: Partial<Settings>) => void;
  onOpenSettings?: () => void;
  onOpenVitrines?: () => void;
}) {
  const corpus = settings.researchMode === "corpus";
  const noneSelected = settings.sources.includes(NO_SOURCES);
  const selectedCount = noneSelected ? 0 : settings.sources.length || totalSources;
  const webOn = Boolean(settings.interdisciplinar && settings.interWebSearch !== false);
  if (corpus) {
    return (
      <div className="mb-5 w-full rounded-2xl border border-line bg-surface/90 px-4 py-2.5 shadow-2xs">
        <CorpusQuickControls
          settings={settings}
          totalSources={totalSources}
          showPorteiraExtras
          onPatch={onPatch}
          onOpenSettings={onOpenSettings}
          onOpenVitrines={onOpenVitrines}
        />
      </div>
    );
  }
  return (
    <div className="mb-5 flex w-full flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-line bg-surface/90 px-4 py-2.5 text-[11.5px] text-muted shadow-2xs">
      <div className="inline-flex items-center gap-1.5">
        <span>Busca</span>
        <InlineSegmented
          label="Tipo de busca"
          value={settings.searchType}
          options={SEARCH_TYPES}
          onChange={(v) => onPatch({ searchType: v })}
        />
      </div>

      {models.length > 0 && (
        <label className="inline-flex items-center gap-1.5">
          <span>Modelo</span>
          <select
            aria-label="Modelo da pesquisa"
            value={settings.model}
            onChange={(e) => onPatch({ model: e.target.value })}
            className="rounded-lg border border-line bg-paper px-2 py-0.5 text-[11.5px] font-medium text-ink outline-none hover:border-line-strong"
          >
            {models.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </label>
      )}

      <div className="inline-flex items-center gap-1.5">
        <span>Esforço</span>
        <InlineSegmented
          label="Esforço de raciocínio"
          value={EFFORT_OPTS.some((o) => o.value === settings.effort) ? settings.effort : "medium"}
          options={EFFORT_OPTS}
          onChange={(v) => onPatch({ effort: v })}
        />
      </div>

      <button
        type="button"
        aria-pressed={webOn}
        onClick={() => onPatch({ interdisciplinar: !webOn, interWebSearch: !webOn })}
        title="Ativar ou desativar Relações Interdisciplinares (busca web)"
        className={cx(
          "inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[11.5px] transition-colors",
          webOn
            ? "border-clay/40 bg-clay-soft font-medium text-clay"
            : "border-line bg-paper text-muted hover:text-ink",
        )}
      >
        <Globe2 size={12} />
        <span>Web</span>
      </button>

      {(onOpenVitrines || onOpenSettings) && (
        <div className="ml-auto inline-flex items-center gap-1.5">
          {onOpenVitrines && (
            <button
              type="button"
              onClick={onOpenVitrines}
              title="Abrir O que produzir (Blocos e Abas) no menu Ajustes"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-0.5 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
            >
              <LayoutGrid size={12} />
              <span>Blocos e Abas</span>
            </button>
          )}
          {onOpenSettings && (
            <button
              type="button"
              onClick={onOpenSettings}
              title="Selecionar obras no card Fontes do menu Ajustes"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-0.5 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
            >
              <SlidersHorizontal size={12} />
              <span>{selectedCount} {selectedCount === 1 ? "obra" : "obras"}</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/** Barra de refinamento inline da Busca Corpus, usando a linguagem visual padrão do app. Os parâmetros mudados
 * aqui ficam pendentes até «Refazer a Busca» (ou Enter no campo): nenhum deles dispara a busca sozinho. */
export function CorpusSearchBar({
  term,
  settings,
  running,
  refining = false,
  totalSources,
  onSearch,
  onOpenSettings,
  onOpenVitrines,
}: {
  term: string;
  settings: Settings;
  running: boolean;
  refining?: boolean;
  totalSources: number;
  onSearch: (nextTerm: string, patch?: Partial<Settings>) => void;
  onOpenSettings?: () => void;
  onOpenVitrines?: () => void;
}) {
  const [draft, setDraft] = useState(term);
  const [prevTerm, setPrevTerm] = useState(term);
  const [pending, setPending] = useState<Partial<Settings>>({});
  if (prevTerm !== term) {
    setPrevTerm(term);
    setDraft(term);
    setPending({});
  }

  const busy = running || refining;
  const noneSelected = settings.sources.includes(NO_SOURCES);
  const shown: Settings = { ...settings, ...pending };
  const changed = Object.keys(pending).length > 0;
  const stage = (patch: Partial<Settings>) => {
    const next: Partial<Settings> = { ...pending, ...patch };
    for (const key of Object.keys(next) as (keyof Settings)[]) {
      if (next[key] === settings[key]) delete next[key];
    }
    setPending(next);
  };
  const submit = () => {
    const q = draft.trim() || term;
    if (!q || noneSelected || busy) return;
    onSearch(q, changed ? pending : undefined);
    setPending({});
  };

  return (
    <div className="space-y-2.5 rounded-2xl border border-line bg-surface px-4 py-3">
      <div className="flex items-center gap-2.5">
        {refining ? <Loader2 size={15} className="shrink-0 animate-spin text-clay" aria-hidden /> : <Search size={15} className="shrink-0 text-clay" aria-hidden />}
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          aria-label="Refinar busca no corpus"
          placeholder="Buscar termo, frase entre aspas ou expressão booleana (& | ! *)…"
          className="min-w-0 flex-1 bg-transparent font-serif text-[16px] text-ink outline-none placeholder:font-sans placeholder:text-[13px] placeholder:text-muted/70"
        />
        <button
          type="button"
          onClick={() => submit()}
          disabled={busy || !draft.trim() || noneSelected}
          title={changed ? "Refazer a busca com os parâmetros alterados" : "Refazer a busca no corpus"}
          className="inline-flex items-center gap-1.5 rounded-xl bg-clay px-3 py-1.5 text-xs font-medium text-white shadow-xs transition hover:brightness-105 disabled:opacity-40"
        >
          <span>{refining ? "Atualizando…" : "Refazer a Busca"}</span>
          {!refining && <ArrowUp size={13} />}
        </button>
      </div>

      <CorpusQuickControls
        settings={shown}
        totalSources={totalSources}
        disabled={busy}
        onPatch={stage}
        onOpenSettings={onOpenSettings}
        onOpenVitrines={onOpenVitrines}
        className="border-t border-line/70 pt-2.5"
      />
      {changed && !busy && (
        <p role="status" className="text-[11.5px] text-clay">
          Parâmetros alterados: clique em «Refazer a Busca» para aplicá-los.
        </p>
      )}
    </div>
  );
}
