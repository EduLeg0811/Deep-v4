import { ArrowUp, BookOpen, Braces, Library, MessageSquareText, SlidersHorizontal, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Settings } from "../lib/types";
import { menuSources, NO_SOURCES, SHOW_HOME_EXTRAS } from "../lib/config";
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
  onLexicalQuery,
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
  /** Expressão léxica (modo Avançado, busca léxica ou híbrida): substitui a consulta pelo termo na próxima pesquisa. */
  onLexicalQuery?: (q: string) => void;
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
  const lexQuery = settings.lexicalQuery ?? "";
  const canLex = mode !== "bot" && advanced && !!onLexicalQuery && settings.searchType !== "semantic";
  const [lexOpen, setLexOpen] = useState(!!lexQuery.trim());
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
        <div className="mb-3.5 flex justify-center">
          <div
            role="tablist"
            aria-label="Modo de trabalho"
            className="inline-flex items-center gap-1 rounded-2xl border border-line bg-sidebar/80 p-1 shadow-xs"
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
                    "inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-[12.5px] font-medium transition-all",
                    active
                      ? "bg-surface text-ink shadow-xs ring-1 ring-line/80"
                      : "text-muted hover:text-ink",
                  )}
                >
                  <Icon size={14} className={active ? "text-clay" : "opacity-75"} />
                  <span>{MODE_META[id].label}</span>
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

      {canLex && (lexOpen ? (
        <div className="mx-auto mt-2.5 flex max-w-xl items-center gap-2 rounded-xl border border-line bg-paper/70 py-1 pr-1 pl-3">
          <Braces size={13} className="shrink-0 text-[var(--tone-sky-fg)]" />
          <input
            value={lexQuery}
            onChange={(e) => onLexicalQuery?.(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submit()}
            aria-label="Expressão léxica"
            title="Opcional: a busca léxica usa esta expressão no lugar do termo (só nesta pesquisa)."
            placeholder='Expressão léxica: AND · OR · NOT · "frase" · curinga*'
            className="h-7 w-full bg-transparent font-mono text-[12px] text-ink outline-none placeholder:font-sans placeholder:text-muted/60"
          />
          <button type="button" title="Tirar a expressão" aria-label="Tirar a expressão léxica"
            onClick={() => { onLexicalQuery?.(""); setLexOpen(false); }}
            className="grid size-6 shrink-0 place-items-center rounded-lg text-muted hover:bg-line/60 hover:text-ink">
            <X size={13} />
          </button>
        </div>
      ) : (
        <button type="button" onClick={() => setLexOpen(true)}
          className="mx-auto mt-2 flex items-center gap-1.5 text-[11.5px] text-muted hover:text-ink">
          <Braces size={12} /> Expressão léxica
        </button>
      ))}

      {noneSelected && (
        <button type="button" onClick={onOpenSettings}
          className="mx-auto mt-4 flex items-center gap-2 text-[11.5px] text-[var(--tone-rose-fg)] hover:underline">
          <Library size={15} strokeWidth={1.6} /> Nenhuma obra selecionada — abrir ajustes
        </button>
      )}
      {used.length > 0 && (
        <div className="mt-4 flex justify-center">
          <button
            type="button"
            onClick={onOpenSettings}
            title="Clique para ajustar as fontes no menu Ajustes"
            className="group inline-flex max-w-2xl items-start justify-center gap-2 text-center text-[12px] leading-relaxed text-muted transition-colors hover:text-ink"
          >
            <Library size={14} strokeWidth={1.7} className="mt-[3px] shrink-0 text-clay/85 transition-transform group-hover:scale-105" />
            <span>
              {allUsed
                ? <span className="font-medium text-ink-soft">Todas {used.length} fontes</span>
                : used.map((s) => s.label).join(" · ")}
            </span>
          </button>
        </div>
      )}

      {mode === "bot" && botCompareLabel && (
        <div className="mt-2 flex justify-center">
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
