import { ArrowUp, BookOpen, Loader2, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { NO_SOURCES } from "../../lib/config";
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

/** Barra de refinamento inline da Busca Corpus, usando a linguagem visual padrão do app. */
export function CorpusSearchBar({
  term,
  settings,
  running,
  refining = false,
  totalSources,
  onSearch,
  onOpenSettings,
}: {
  term: string;
  settings: Settings;
  running: boolean;
  refining?: boolean;
  totalSources: number;
  onSearch: (nextTerm: string, patch?: Partial<Settings>) => void;
  onOpenSettings?: () => void;
}) {
  const [draft, setDraft] = useState(term);
  const [prevTerm, setPrevTerm] = useState(term);
  if (prevTerm !== term) {
    setPrevTerm(term);
    setDraft(term);
  }

  const busy = running || refining;
  const noneSelected = settings.sources.includes(NO_SOURCES);
  const selectedCount = noneSelected ? 0 : settings.sources.length || totalSources;
  const searchType = settings.searchType;
  const submit = (patch?: Partial<Settings>) => {
    const q = draft.trim() || term;
    if (!q || noneSelected || busy) return;
    onSearch(q, patch);
  };

  return (
    <div className="space-y-2.5 rounded-2xl border border-line bg-surface px-4 py-3">
      <div className="flex items-center gap-2.5">
        {refining ? <Loader2 size={15} className="shrink-0 animate-spin text-clay" aria-hidden /> : <BookOpen size={15} className="shrink-0 text-clay" aria-hidden />}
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
          title="Buscar no corpus"
          className="inline-flex items-center gap-1.5 rounded-xl bg-clay px-3 py-1.5 text-xs font-medium text-white shadow-xs transition hover:brightness-105 disabled:opacity-40"
        >
          <span>{refining ? "Atualizando…" : "Buscar"}</span>
          {!refining && <ArrowUp size={13} />}
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line/70 pt-2.5 text-[11.5px] text-muted">
        <div className="inline-flex items-center gap-1.5">
          <span>Busca</span>
          <InlineSegmented
            label="Tipo de busca"
            value={searchType}
            options={SEARCH_TYPES}
            disabled={busy}
            onChange={(v) => submit({ searchType: v })}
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
                disabled={busy}
                onChange={(v) => submit({ lexicalMatch: v })}
              />
            </div>

            <button
              type="button"
              disabled={busy}
              aria-pressed={settings.lexicalStem}
              onClick={() => submit({ lexicalStem: !settings.lexicalStem })}
              title="Buscar pelo prefixo das palavras (ex.: projeç*)"
              className={cx(
                "rounded-lg border px-2 py-0.5 text-[11.5px] transition-colors disabled:opacity-50",
                settings.lexicalStem
                  ? "border-clay/40 bg-clay-soft font-medium text-clay"
                  : "border-line bg-paper text-muted hover:text-ink",
              )}
            >
              Prefixo (*)
            </button>

            <div className="inline-flex items-center gap-1.5">
              <span>Ordem</span>
              <InlineSegmented
                label="Ordenação"
                value={settings.ordering}
                options={ORDERINGS}
                disabled={busy}
                onChange={(v) => submit({ ordering: v })}
              />
            </div>
          </>
        )}

        {onOpenSettings && (
          <button
            type="button"
            onClick={onOpenSettings}
            title="Selecionar obras e ajustes da Busca Corpus"
            className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-0.5 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
          >
            <SlidersHorizontal size={12} />
            <span>{selectedCount} {selectedCount === 1 ? "obra" : "obras"}</span>
          </button>
        )}
      </div>
    </div>
  );
}
