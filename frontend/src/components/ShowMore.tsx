import { ChevronDown } from "lucide-react";
import { useState } from "react";

/**
 * "Mostrar mais": exibe os `items` iniciais e, a cada clique, mais `step` da reserva (`more`).
 * `total` é o universo conhecido (ex.: achados na obra), usado só no contador.
 */
export function useReveal<T>(items: T[], more: T[] | undefined, total?: number) {
  const reserve = more ?? [];
  const step = Math.max(items.length, 1);
  const [extra, setExtra] = useState(0);
  const shown = Math.min(extra, reserve.length);
  const visible = shown ? [...items, ...reserve.slice(0, shown)] : items;
  const left = reserve.length - shown;
  const footer = (
    <ShowMore shown={visible.length} total={Math.max(total ?? 0, items.length + reserve.length)}
      left={left} step={Math.min(step, left)} onMore={() => setExtra(shown + step)} />
  );
  return { visible, footer, hasMore: left > 0 };
}

export function ShowMore({ shown, total, left, step, onMore }: {
  shown: number; total: number; left: number; step: number; onMore: () => void;
}) {
  if (left <= 0 && shown >= total) return null;
  return (
    <div className="mt-4 flex items-center justify-center gap-3 text-[13px] text-muted">
      <span className="tabular-nums">exibindo {shown} de {total}</span>
      {left > 0 && (
        <button onClick={onMore}
          className="inline-flex items-center gap-1 font-medium text-accent hover:underline">
          Mostrar mais {step}
          <ChevronDown size={14} />
        </button>
      )}
    </div>
  );
}
