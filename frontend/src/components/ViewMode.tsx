import { Undo2 } from "lucide-react";
import type { ReactNode } from "react";
import { useViewMode, VIEW_MODES, type ViewMode } from "../lib/viewMode";
import { cx, Segmented } from "./ui";

/** Lista de cards no modo da aba: empilhados (linhas), em colunas (cards) ou sem moldura (texto). */
export function ResultsLayout({ className, children }: { className?: string; children: ReactNode }) {
  const mode = useViewMode();
  return (
    <div
      className={cx(
        mode === "cards"
          ? "columns-1 gap-7 lg:columns-2 2xl:columns-3 [&>*]:mb-7 [&>*]:break-inside-avoid"
          : mode === "text" ? "space-y-8" : "space-y-7",
        className,
      )}
    >
      {children}
    </div>
  );
}

/** Seletor Linhas / Cards / Texto. `onReset` aparece quando a aba tem escolha própria (≠ global). */
export function ViewModeSelect({ value, onChange, onReset, compact }: {
  value: ViewMode; onChange: (v: ViewMode) => void; onReset?: () => void; compact?: boolean;
}) {
  return (
    <div className="inline-flex items-center gap-1">
      <Segmented
        value={value}
        onChange={onChange}
        options={VIEW_MODES.map((m) => ({
          value: m.value,
          label: m.label,
        }))}
        full={!compact}
      />
      {onReset && (
        <button type="button" onClick={onReset} title="Seguir o ajuste global" aria-label="Seguir o ajuste global"
          className="rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink">
          <Undo2 size={13} />
        </button>
      )}
    </div>
  );
}
