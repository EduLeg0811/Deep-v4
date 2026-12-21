import type { PointerEvent, ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import { cx } from "./ui";

const MIN_W = 320;
const DEFAULT_W = 560;

function loadWidth(key: string, defaultWidth: number): number {
  try {
    const w = Number(localStorage.getItem(key));
    return Number.isFinite(w) && w >= MIN_W ? w : defaultWidth;
  } catch {
    return defaultWidth;
  }
}

/** Painel lateral direito padrão das abas (o de leitura do Thesaurus): coluna ao lado do conteúdo, com largura
 *  ajustável pela divisória (arrastando ou pelas setas, lembrada em `storageKey`), presa logo abaixo da barra de abas
 *  e com rolagem própria; em tela estreita, vai para baixo do conteúdo. Sem `panel`, o conteúdo ocupa a largura toda. */
export function SidePanelLayout({ panel, children, storageKey = "dr.sidePanelWidth", label = "painel lateral",
  defaultWidth = DEFAULT_W, fullHeight = false }: {
  panel: ReactNode | null;
  children: ReactNode;
  storageKey?: string;
  label?: string;
  defaultWidth?: number;
  /** Conversas usam uma coluna de altura fixa, com rolagem independente do painel. */
  fullHeight?: boolean;
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const drag = useRef<{ pointer: number; x: number; startWidth: number; width: number; scale: number } | null>(null);
  const [width, setWidth] = useState(() => loadWidth(storageKey, defaultWidth));
  const [top, setTop] = useState(72);
  useEffect(() => {
    if (fullHeight) return;
    const el = document.querySelector<HTMLElement>("[data-tabbar]");
    if (!el) return;
    const measure = () => setTop(el.offsetHeight + 8);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [fullHeight]);
  // As medidas da grade são em pixels CSS locais, inclusive quando os resultados estão sob zoom.
  const clamp = (w: number) => Math.min(Math.max(w, MIN_W), Math.max(MIN_W, (wrap.current?.clientWidth ?? 1200) * 0.7));
  const saveWidth = (w: number) => {
    setWidth(w);
    try { localStorage.setItem(storageKey, String(Math.round(w))); } catch { /* armazenamento indisponível */ }
  };
  const startDrag = (e: PointerEvent<HTMLDivElement>) => {
    const el = wrap.current;
    if (!el?.offsetWidth || !e.isPrimary || e.button !== 0) return;
    e.preventDefault();
    e.currentTarget.focus({ preventScroll: true });
    e.currentTarget.setPointerCapture(e.pointerId);
    const startWidth = clamp(width);
    drag.current = {
      pointer: e.pointerId, x: e.clientX, startWidth, width: startWidth,
      scale: el.getBoundingClientRect().width / el.offsetWidth || 1,
    };
  };

  const hasPanel = Boolean(panel);
  if (!hasPanel && !fullHeight) return <div ref={wrap}>{children}</div>;
  return (
    <div
      ref={wrap}
      style={{ ["--side-w" as string]: `min(${width}px, max(${MIN_W}px, 70%))` }}
      className={cx(fullHeight ? "h-full min-h-0 min-w-0 w-full" : "lg:items-start",
        hasPanel && "lg:grid lg:grid-cols-[minmax(0,1fr)_14px_var(--side-w)]")}
    >
      <div className={cx("min-w-0", fullHeight && "h-full min-h-0")}>{children}</div>

      {hasPanel && <div
        role="separator"
        aria-orientation="vertical"
        aria-label={`Ajustar a largura do ${label}`}
        title="Arraste para ajustar a largura · duplo clique restaura"
        tabIndex={0}
        onPointerDown={startDrag}
        onPointerMove={(e) => {
          const state = drag.current;
          if (state?.pointer !== e.pointerId || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
          state.width = clamp(state.startWidth + (state.x - e.clientX) / state.scale);
          setWidth(state.width);
        }}
        onLostPointerCapture={(e) => {
          const state = drag.current;
          if (state?.pointer !== e.pointerId) return;
          drag.current = null;
          if (state.width !== state.startWidth) saveWidth(state.width);
        }}
        onDoubleClick={() => saveWidth(defaultWidth)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") { e.preventDefault(); saveWidth(clamp(clamp(width) + 32)); }
          if (e.key === "ArrowRight") { e.preventDefault(); saveWidth(clamp(clamp(width) - 32)); }
        }}
        className="group hidden cursor-col-resize touch-none select-none items-stretch justify-center self-stretch rounded-md outline-none transition-colors hover:bg-clay/15 active:bg-clay/25 lg:flex"
      >
        <span className="pointer-events-none my-2 w-px rounded-full bg-line transition-colors group-hover:w-[3px] group-hover:bg-clay/60 group-active:w-[3px] group-active:bg-clay/60 group-focus-visible:w-[3px] group-focus-visible:bg-clay/60" />
      </div>}

      {hasPanel && <div
        className={fullHeight ? "hidden min-h-0 min-w-0 lg:block lg:overflow-y-auto" : "mt-7 min-w-0 lg:sticky lg:mt-0 lg:overflow-y-auto"}
        style={fullHeight ? undefined : { top, maxHeight: `calc(100vh - ${top}px - 1.5rem)` }}
      >
        {panel}
      </div>}
    </div>
  );
}
