import { ArrowUp, BookOpen, MessageSquareText, SlidersHorizontal, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Settings } from "../lib/types";
import { menuSources, NO_SOURCES, SHOW_HOME_EXTRAS, sourceAbbr } from "../lib/config";
import { sourceTone, toneVars } from "../lib/tones";
import { cx } from "./ui";

export type EntryMode = "deep" | "corpus" | "bot";

const SUGGESTIONS = ["Evoluciólogo", "Tenepes", "Holopensene", "Cosmoética", "Proéxis", "Amparador"];

const MODE_META: Record<EntryMode, { label: string; placeholder: string; hint: string }> = {
  deep: {
    label: "Deep Research",
    placeholder: "Digite um termo ou pergunta da Conscienciologia…",
    hint: "Caderno completo com síntese, blocos e grafo",
  },
  corpus: {
    label: "Busca Corpus",
    placeholder: "Buscar ocorrências diretas nas obras do corpus…",
    hint: "Busca direta nos livros, sem redação por IA",
  },
  bot: {
    label: "BOT Ontológico",
    placeholder: "Pergunte ao BOT Ontológico sobre o corpus…",
    hint: "Conversa ao vivo com citações [T#] verificadas",
  },
};

export function Composer({
  settings,
  onSubmit,
  onOpenSettings,
  busy,
  sources = [],
  advanced = false,
  entryMode,
  onEntryMode,
  botEnabled = false,
  botCompareLabel,
}: {
  settings: Settings;
  onSubmit: (term: string) => void;
  onOpenSettings: () => void;
  busy: boolean;
  /** Todas as obras do corpus (para indicar quais entram na pesquisa). */
  sources?: { indexId: string; label: string }[];
  /** Modo dos Ajustes: decide quais obras o menu mostra (e, portanto, o que é «todas»). */
  advanced?: boolean;
  /** Aviso "selecione os livros no menu Ajustes": some depois que o usuário mexe na seleção. */
  showSourcesHint?: boolean;
  /** Modo unificado de entrada na tela inicial (Deep Research | Busca Corpus | BOT Ontológico). */
  entryMode?: EntryMode;
  onEntryMode?: (mode: EntryMode) => void;
  botEnabled?: boolean;
  /** Aviso sutil exibido no modo BOT quando a comparação A/B está ligada nos Ajustes. */
  botCompareLabel?: string | null;
}) {
  const mode: EntryMode = entryMode ?? (settings.researchMode === "corpus" ? "corpus" : "deep");
  const meta = MODE_META[mode];
  // settings.sources vazio = todas as obras
  const used = settings.sources.length ? sources.filter((s) => settings.sources.includes(s.indexId)) : sources;
  // ALL = todas as obras que o menu de Ajustes mostra no modo atual estão marcadas
  const menu = menuSources(sources, advanced, settings.encMode);
  const allUsed = menu.length > 0 && menu.every((m) => used.some((s) => s.indexId === m.indexId));
  const noneSelected = settings.sources.includes(NO_SOURCES);
  const [term, setTerm] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  useEffect(() => inputRef.current?.focus(), [mode]);

  const submit = () => {
    const t = term.trim();
    if (t && !busy && !noneSelected) {
      onSubmit(t);
      if (mode === "bot") setTerm("");
    }
  };

  const modes: { id: EntryMode; icon: typeof Sparkles }[] = [
    { id: "corpus", icon: BookOpen },
    { id: "deep", icon: Sparkles },
    ...(botEnabled ? [{ id: "bot" as const, icon: MessageSquareText }] : []),
  ];

  const LeadIcon = mode === "bot" ? MessageSquareText : mode === "corpus" ? BookOpen : Sparkles;

  return (
    <div className="w-full">
      {onEntryMode && (
        <div className="mb-6 flex justify-center">
          <div
            role="tablist"
            aria-label="Modo de trabalho"
            className="inline-flex items-center gap-7 border-b border-line/55 px-1"
          >
            {modes.map(({ id, icon: Icon }) => {
              const active = mode === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  title={MODE_META[id].hint}
                  onClick={() => onEntryMode(id)}
                  className={cx(
                    "relative inline-flex items-center gap-1.5 pb-2.5 text-[13px] transition-colors",
                    active
                      ? "font-medium text-ink"
                      : "text-muted hover:text-ink-soft",
                  )}
                >
                  <Icon size={14} className={cx("transition-colors", active ? "text-clay" : "opacity-65")} />
                  <span>{MODE_META[id].label}</span>
                  <span
                    aria-hidden="true"
                    className={cx(
                      "pointer-events-none absolute inset-x-0 -bottom-px h-[2px] rounded-full bg-clay transition-all duration-200",
                      active ? "scale-x-100 opacity-100" : "scale-x-50 opacity-0",
                    )}
                  />
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="flex items-center gap-3 rounded-[22px] border border-line-strong/70 bg-surface py-3 pr-3 pl-5 shadow-[0_2px_6px_rgba(30,25,15,0.04),0_12px_40px_-20px_rgba(30,25,15,0.25)] transition-shadow focus-within:border-clay/40 focus-within:shadow-[0_2px_6px_rgba(30,25,15,0.05),0_16px_48px_-18px_rgba(217,119,87,0.35)]">
        <LeadIcon size={18} className="shrink-0 text-clay" />
        <input
          ref={inputRef}
          value={term}
          onChange={(e) => setTerm(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          aria-label={meta.label}
          placeholder={meta.placeholder}
          className="w-full bg-transparent py-1.5 font-serif text-[19px] text-ink outline-none placeholder:text-muted/70"
        />
        <button
          type="button"
          onClick={submit}
          disabled={!busy && (!term.trim() || noneSelected)}
          aria-busy={busy}
          className={cx(
            "relative grid size-10 shrink-0 place-items-center rounded-xl bg-clay text-white shadow-sm transition-all",
            busy
              ? "cursor-wait ring-4 ring-clay/25"
              : "hover:brightness-105 active:scale-95 disabled:opacity-40",
          )}
          title={busy ? "Processando…" : noneSelected ? "Selecione ao menos uma obra" : mode === "bot" ? "Perguntar ao BOT" : "Pesquisar"}
        >
          {busy ? (
            <>
              <span className="absolute inset-0 animate-ping rounded-xl bg-clay/35" />
              <span className="relative flex items-center gap-0.5">
                <span className="size-1.5 animate-bounce rounded-full bg-white [animation-delay:-0.25s]" />
                <span className="size-1.5 animate-bounce rounded-full bg-white [animation-delay:-0.12s]" />
                <span className="size-1.5 animate-bounce rounded-full bg-white" />
              </span>
            </>
          ) : (
            <ArrowUp size={18} />
          )}
        </button>
      </div>

      {noneSelected && (
        <div className="mt-6 flex justify-center">
          <button
            type="button"
            onClick={onOpenSettings}
            className="group inline-flex items-center gap-2 text-[11.5px] font-medium text-[var(--tone-rose-fg)] transition-colors hover:underline"
          >
            <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-[var(--tone-rose-fg)]/10 transition-transform group-hover:scale-105">
              <BooksIcon className="size-3.5" />
            </span>
            <span>Nenhuma obra selecionada — abrir ajustes</span>
          </button>
        </div>
      )}
      {used.length > 0 && (
        <div className="mt-6 flex justify-center">
          <button
            type="button"
            onClick={onOpenSettings}
            title={
              !allUsed && used.length <= 10
                ? `${used.map((s) => s.label).join(" · ")} — clique para ajustar no menu Ajustes`
                : "Clique para ajustar as fontes no menu Ajustes"
            }
            className="group inline-flex max-w-2xl items-center justify-center gap-2 text-center text-[10px] leading-snug tracking-[0.03em] text-muted transition-colors hover:text-ink"
          >
            <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-clay/12 text-clay transition-all group-hover:scale-105 group-hover:bg-clay group-hover:text-white group-hover:shadow-xs">
              <BooksIcon className="size-3.5" />
            </span>
            {allUsed ? (
              <span className="font-medium text-ink-soft">Todas {used.length} fontes</span>
            ) : used.length <= 10 ? (
              <span className="inline-flex flex-wrap items-center justify-center gap-y-0.5">
                {used.map((s, i) => (
                  <span key={s.indexId} className="inline-flex items-center">
                    {i > 0 && (
                      <span
                        aria-hidden="true"
                        className="mx-2 inline-block size-[5px] rounded-full bg-clay/55"
                      />
                    )}
                    <span>{sourceAbbr(s.indexId, s.label)}</span>
                  </span>
                ))}
              </span>
            ) : (
              <span className="font-medium text-ink-soft">{used.length} fontes selecionadas</span>
            )}
          </button>
        </div>
      )}

      {mode === "bot" && botCompareLabel && (
        <div className="mt-3 flex justify-center">
          <button
            type="button"
            onClick={onOpenSettings}
            title="Comparação A/B habilitada — clique para configurar nos Ajustes"
            className="text-[11.5px] font-medium text-[var(--tone-indigo-fg)] opacity-85 transition-opacity hover:opacity-100"
          >
            {botCompareLabel}
          </button>
        </div>
      )}

      {SHOW_HOME_EXTRAS && (<>
        <div className="mt-2.5 flex justify-center">
          <button
            type="button"
            onClick={onOpenSettings}
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[11.5px] text-muted transition-colors hover:bg-line/50 hover:text-ink"
            title="Abrir ajustes na barra lateral"
          >
            <SlidersHorizontal size={12} />
            {settings.model} · {settings.lexicalPerSource} trechos por busca
            {settings.sources.length > 0 && ` · ${settings.sources.length} obras`}
          </button>
        </div>

        <div className="mt-5 flex flex-wrap justify-center gap-2">
          {SUGGESTIONS.map((s, i) => (
            <button
              key={s}
              onClick={() => onSubmit(s)}
              disabled={busy || noneSelected}
              style={toneVars(sourceTone(i))}
              className="rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-1 text-[13px] text-[var(--tone)] transition-transform hover:-translate-y-0.5"
            >
              {s}
            </button>
          ))}
        </div>
      </>)}
    </div>
  );
}

/** Ícone moderno de livros em duotone para destacar o seletor de fontes. */
function BooksIcon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      <rect x="2.75" y="4.5" width="4.4" height="15.5" rx="1.15" fill="currentColor" fillOpacity="0.16" />
      <path d="M2.75 8.5h4.4" />
      <rect x="8.85" y="3.25" width="4.4" height="16.75" rx="1.15" fill="currentColor" fillOpacity="0.1" />
      <path d="M8.85 16h4.4" />
      <g transform="rotate(-12 14.6 5)">
        <rect x="14.6" y="5" width="4.3" height="15" rx="1.15" fill="currentColor" fillOpacity="0.22" />
        <path d="M14.6 9h4.3" />
      </g>
    </svg>
  );
}
