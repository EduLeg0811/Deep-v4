import { AnimatePresence, motion } from "motion/react";
import { AArrowDown, AArrowUp, Maximize2, Minimize2, Minus, Plus, RotateCcw, Rows3 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cx } from "./ui";

export const FONT_SCALES = [0.75, 0.8, 0.85, 0.9, 0.95, 1, 1.05, 1.1, 1.2, 1.3];
export const LINE_HEIGHTS = [1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2.0, 2.2];
export const PARA_SPACINGS = [0, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3];
export const DEFAULT_TYPO = { fontScale: 0.85, lineHeight: 1.5, paraSpacing: 1 };

export interface Typography {
  fontScale: number;
  lineHeight: number;
  paraSpacing: number;
}

/** Garante que o valor salvo pertence à escala; senão usa o padrão. */
export function sanitizeTypo(t: Partial<Typography> | null | undefined): Typography {
  const pick = (list: number[], v: unknown, d: number) => (typeof v === "number" && list.includes(v) ? v : d);
  return {
    fontScale: pick(FONT_SCALES, t?.fontScale, DEFAULT_TYPO.fontScale),
    lineHeight: pick(LINE_HEIGHTS, t?.lineHeight, DEFAULT_TYPO.lineHeight),
    paraSpacing: pick(PARA_SPACINGS, t?.paraSpacing, DEFAULT_TYPO.paraSpacing),
  };
}

function step(list: number[], value: number, dir: -1 | 1) {
  const i = list.indexOf(value);
  return list[Math.max(0, Math.min(list.length - 1, i + dir))];
}

const BTN =
  "grid size-7 place-items-center rounded-lg text-muted transition-colors hover:bg-line/60 hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent";

function Stepper({ label, list, value, format, onChange }: {
  label: string; list: number[]; value: number; format: (v: number) => string; onChange: (v: number) => void;
}) {
  const i = list.indexOf(value);
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-[12px] text-ink-soft">{label}</span>
      <div className="flex items-center rounded-lg border border-line bg-paper">
        <button className={BTN} disabled={i <= 0} onClick={() => onChange(step(list, value, -1))}>
          <Minus size={13} />
        </button>
        <span className="w-12 text-center text-[11.5px] font-medium tabular-nums text-ink-soft">{format(value)}</span>
        <button className={BTN} disabled={i >= list.length - 1} onClick={() => onChange(step(list, value, 1))}>
          <Plus size={13} />
        </button>
      </div>
    </div>
  );
}

/** Controles de visualização: tamanho do texto, espaçamentos e largura total (só nos resultados). */
export function ViewToolbar({
  widthLevel,
  maxLevel,
  onCycleWidth,
  typo,
  onTypo,
}: {
  widthLevel: number;
  maxLevel: number;
  onCycleWidth: () => void;
  typo: Typography;
  onTypo: (t: Typography) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const fi = FONT_SCALES.indexOf(typo.fontScale);
  const spacingChanged = typo.lineHeight !== DEFAULT_TYPO.lineHeight || typo.paraSpacing !== DEFAULT_TYPO.paraSpacing;

  return (
    <div ref={ref} className="fixed top-3 right-4 z-30">
      <div className="flex items-center gap-0.5 rounded-xl border border-line bg-surface/90 p-0.5 shadow-[0_4px_16px_-8px_rgba(30,25,15,0.25)] backdrop-blur-md">
        <button className={BTN} disabled={fi <= 0} title="Diminuir texto dos resultados"
          onClick={() => onTypo({ ...typo, fontScale: step(FONT_SCALES, typo.fontScale, -1) })}>
          <AArrowDown size={15} />
        </button>
        <button
          onClick={() => onTypo({ ...typo, fontScale: 1 })}
          className="min-w-11 rounded-lg px-1 text-center text-[11px] font-medium tabular-nums text-muted hover:bg-line/60 hover:text-ink"
          title="Restaurar tamanho padrão"
        >
          {Math.round(typo.fontScale * 100)}%
        </button>
        <button className={BTN} disabled={fi >= FONT_SCALES.length - 1} title="Aumentar texto dos resultados"
          onClick={() => onTypo({ ...typo, fontScale: step(FONT_SCALES, typo.fontScale, 1) })}>
          <AArrowUp size={15} />
        </button>
        <span className="mx-1 h-4 w-px bg-line" />
        <button
          className={cx(BTN, (open || spacingChanged) && "bg-clay-soft text-clay hover:bg-clay-soft hover:text-clay")}
          onClick={() => setOpen((o) => !o)}
          title="Espaçamento entre linhas e parágrafos"
        >
          <Rows3 size={14} />
        </button>
        <button
          className={cx(BTN, widthLevel > 0 && "bg-clay-soft text-clay hover:bg-clay-soft hover:text-clay")}
          onClick={onCycleWidth}
          title={widthLevel >= maxLevel ? "Voltar à coluna central" : widthLevel === maxLevel - 1 ? "Expandir para a largura total" : "Alargar a coluna"}
        >
          {widthLevel >= maxLevel ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
        </button>
      </div>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -4, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={{ duration: 0.15 }}
            className="absolute right-0 mt-1.5 w-64 origin-top-right space-y-2.5 rounded-xl border border-line bg-surface p-3 shadow-[0_12px_32px_-12px_rgba(30,25,15,0.3)]"
          >
            <div className="text-[11px] font-semibold tracking-wide text-muted uppercase">Espaçamento do texto</div>
            <Stepper label="Entrelinhas" list={LINE_HEIGHTS} value={typo.lineHeight}
              format={(v) => v.toFixed(1)} onChange={(v) => onTypo({ ...typo, lineHeight: v })} />
            <Stepper label="Entre parágrafos" list={PARA_SPACINGS} value={typo.paraSpacing}
              format={(v) => `${Math.round(v * 100)}%`} onChange={(v) => onTypo({ ...typo, paraSpacing: v })} />
            <button
              onClick={() => onTypo({ ...DEFAULT_TYPO })}
              className="flex w-full items-center justify-center gap-1.5 rounded-lg py-1.5 text-[11.5px] text-muted hover:bg-line/50 hover:text-ink"
            >
              <RotateCcw size={12} /> Restaurar padrões
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
