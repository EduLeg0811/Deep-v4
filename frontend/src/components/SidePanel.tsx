import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";

const MIN_W = 320;
const DEFAULT_W = 560;

function loadWidth(key: string): number {
  try {
    const w = Number(localStorage.getItem(key));
    return w >= MIN_W ? w : DEFAULT_W;
  } catch {
    return DEFAULT_W;
  }
}

/** Painel lateral direito padrão das abas (o de leitura do Thesaurus): coluna ao lado do conteúdo, com largura
 *  ajustável pela divisória (arrastando ou pelas setas, lembrada em `storageKey`), presa logo abaixo da barra de abas
 *  e com rolagem própria; em tela estreita, vai para baixo do conteúdo. Sem `panel`, o conteúdo ocupa a largura toda. */
export function SidePanelLayout({ panel, children, storageKey = "dr.sidePanelWidth", label = "painel lateral" }: {
  panel: ReactNode | null;
  children: ReactNode;
  storageKey?: string;
  label?: string;
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(() => loadWidth(storageKey));
  useEffect(() => {
    try { localStorage.setItem(storageKey, String(Math.round(width))); } catch { /* armazenamento indisponível */ }
  }, [storageKey, width]);
  const [top, setTop] = useState(72);
  useEffect(() => {
    const el = document.querySelector<HTMLElement>("[data-tabbar]");
    if (!el) return;
    const measure = () => setTop(el.offsetHeight + 8);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const clamp = (w: number) => {
    const total = wrap.current?.getBoundingClientRect().width ?? 1200;
    return Math.min(Math.max(w, MIN_W), Math.max(MIN_W, total * 0.7));
  };
  const startDrag = (e: React.PointerEvent) => {
    e.preventDefault();
    const el = wrap.current;
    if (!el) return;
    const move = (ev: PointerEvent) => setWidth(clamp(el.getBoundingClientRect().right - ev.clientX));
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      document.body.style.userSelect = "";
    };
    document.body.style.userSelect = "none";
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  if (!panel) return <div ref={wrap}>{children}</div>;
  return (
    <div
      ref={wrap}
      style={{ ["--side-w" as string]: `${width}px` }}
      className="lg:grid lg:grid-cols-[minmax(0,1fr)_14px_var(--side-w)] lg:items-start"
    >
      <div className="min-w-0">{children}</div>

      <div
        role="separator"
        aria-orientation="vertical"
        aria-label={`Ajustar a largura do ${label}`}
        tabIndex={0}
        onPointerDown={startDrag}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") { e.preventDefault(); setWidth((w) => clamp(w + 32)); }
          if (e.key === "ArrowRight") { e.preventDefault(); setWidth((w) => clamp(w - 32)); }
        }}
        className="group hidden cursor-col-resize items-stretch justify-center outline-none lg:flex"
      >
        <span className="my-2 w-px rounded-full bg-line transition-colors group-hover:w-[3px] group-hover:bg-clay/60 group-focus-visible:w-[3px] group-focus-visible:bg-clay/60" />
      </div>

      <div
        className="mt-7 min-w-0 lg:sticky lg:mt-0 lg:overflow-y-auto"
        style={{ top, maxHeight: `calc(100vh - ${top}px - 1.5rem)` }}
      >
        {panel}
      </div>
    </div>
  );
}
