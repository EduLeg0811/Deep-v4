import { ChevronDown, ChevronsDownUp, ChevronsUpDown, Pin, RotateCcw } from "lucide-react";
import { useState, type ReactNode } from "react";
import { toneVars, type Tone } from "../lib/tones";
import { cx } from "./ui";

export function SettingsHeader({ title, allExpanded, anyExpanded, expandAll, collapseAll }: {
  title: string;
  allExpanded: boolean;
  anyExpanded: boolean;
  expandAll: () => void;
  collapseAll: () => void;
}) {
  const iconButton = "grid size-6 shrink-0 place-items-center rounded-md text-muted transition-colors hover:bg-line/60 hover:text-ink disabled:opacity-35";
  return (
    <div className="sticky top-0 z-10 -mx-3 flex items-center justify-between gap-1.5 border-b border-line/70 bg-sidebar/95 px-3 py-1.5 backdrop-blur-xs">
      <span className="text-[11px] font-semibold tracking-wide text-clay uppercase">{title}</span>
      <div className="flex items-center gap-0.5">
        <button type="button" disabled={allExpanded} onClick={expandAll}
          title="Expandir todos os cards" aria-label="Expandir todos os cards" className={iconButton}>
          <ChevronsUpDown size={13} />
        </button>
        <button type="button" disabled={!anyExpanded} onClick={collapseAll}
          title="Colapsar todos os cards" aria-label="Colapsar todos os cards" className={iconButton}>
          <ChevronsDownUp size={13} />
        </button>
      </div>
    </div>
  );
}

export function SettingsGroup({ id, tone, icon, title, summary, changed = [], indicator, open, onToggle, children }: {
  id?: string; tone: Tone; icon: ReactNode; title: string; summary?: string; changed?: string[]; indicator?: string;
  open: boolean; onToggle: () => void; children: ReactNode;
}) {
  const dot = indicator ?? (changed.length > 0 ? `Diferente do padrão: ${changed.join(", ")}` : undefined);
  return (
    <section id={id} style={toneVars(tone)} className="scroll-mt-12 rounded-xl border border-line bg-surface/70 px-2.5 py-2">
      <button type="button" onClick={onToggle} aria-expanded={open}
        className={cx("flex w-full items-center gap-1.5 text-left text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase", open && "mb-2")}>
        <span className="grid size-5 shrink-0 place-items-center rounded-md bg-[var(--tone-bg)]">{icon}</span>
        <span className="truncate">{title}</span>
        {dot && <span title={dot} className="size-1.5 shrink-0 rounded-full bg-[var(--tone)]" />}
        {!open && summary && (
          <span className="ml-auto truncate text-[10.5px] font-normal tracking-normal text-muted normal-case">{summary}</span>
        )}
        <ChevronDown size={13} className={cx("shrink-0 opacity-60 transition-transform", (open || !summary) && "ml-auto", !open && "-rotate-90")} />
      </button>
      {open && <div className="space-y-2">{children}</div>}
    </section>
  );
}

export function SettingsDefaults({ pinned, onPin, onRestore, onReset }: {
  pinned: boolean;
  onPin?: () => void;
  onRestore: () => void;
  onReset?: () => void;
}) {
  const [note, setNote] = useState<string | null>(null);
  const report = (message: string) => {
    setNote(message);
    window.setTimeout(() => setNote(null), 1800);
  };
  const row = "flex w-full items-center justify-between gap-2 px-1 py-1 text-[11.5px] text-muted transition-colors hover:text-ink";
  return (
    <>
      {onPin && (
        <button type="button" onClick={() => { onPin(); report("Padrões fixados"); }}
          title="Fixar os ajustes atuais como padrão deste modo (salvo no servidor)" className={row}>
          <span aria-live="polite">{note ?? "Fixar atuais como default"}</span>
          <Pin size={13} className={cx("shrink-0", pinned ? "text-clay" : "opacity-75")} />
        </button>
      )}
      <button type="button" onClick={onRestore} title="Restaurar os ajustes padrão deste modo" className={row}>
        <span>Restaurar padrões deste modo</span>
        <RotateCcw size={13} className="shrink-0 opacity-75" />
      </button>
      {pinned && onReset && (
        <button type="button" onClick={() => { onReset(); report("Padrão de fábrica"); }}
          title="Remover os padrões fixados e voltar ao padrão de fábrica do sistema"
          className="flex w-full items-center justify-between gap-2 px-1 py-0.5 text-[11px] text-muted/80 transition-colors hover:text-ink">
          <span>Desafixar (voltar ao padrão de fábrica)</span>
        </button>
      )}
    </>
  );
}
