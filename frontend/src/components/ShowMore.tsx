import { ChevronDown, Loader2 } from "lucide-react";
import { useState } from "react";

/**
 * "Mostrar mais": exibe os `items` iniciais e, a cada clique, mais `step` da reserva (`more`).
 * Quando a reserva local acaba e `onLoadMore` é fornecido com itens restantes no corpus (`shown < total`),
 * o mesmo botão carrega mais resultados sob demanda.
 */
export function useReveal<T>(
  items: T[],
  more: T[] | undefined,
  total?: number,
  remote?: { onLoadMore?: () => void; loading?: boolean; exhausted?: boolean; step?: number },
) {
  const reserve = more ?? [];
  const step = Math.max(remote?.step ?? items.length, 1);
  const [extra, setExtra] = useState(0);
  const shown = Math.min(extra, reserve.length);
  const visible = shown ? [...items, ...reserve.slice(0, shown)] : items;
  const left = reserve.length - shown;
  const effectiveTotal = Math.max(total ?? 0, items.length + reserve.length);
  const canRemote = left <= 0 && !!remote?.onLoadMore && !remote?.exhausted && visible.length < effectiveTotal;
  const remoteStep = Math.min(step, Math.max(0, effectiveTotal - visible.length));
  const footer = (
    <ShowMore
      shown={visible.length}
      total={effectiveTotal}
      left={left > 0 ? left : canRemote ? effectiveTotal - visible.length : 0}
      step={left > 0 ? Math.min(step, left) : remoteStep}
      loading={!!remote?.loading}
      remote={canRemote}
      onMore={() => {
        if (left > 0) setExtra(shown + step);
        else if (canRemote) remote?.onLoadMore?.();
      }}
    />
  );
  return { visible, footer, hasMore: left > 0 || canRemote };
}

export function ShowMore({ shown, total, left, step, loading = false, remote = false, onMore }: {
  shown: number; total: number; left: number; step: number; loading?: boolean; remote?: boolean; onMore: () => void;
}) {
  if (left <= 0 && shown >= total) return null;
  return (
    <div className="mt-4 flex items-center justify-center gap-3 text-[13px] text-muted">
      <span className="tabular-nums">exibindo {shown} de {total}</span>
      {left > 0 && (
        <button type="button" onClick={onMore} disabled={loading}
          className="inline-flex items-center gap-1 font-medium text-accent hover:underline disabled:opacity-50">
          {loading ? (
            <>
              <Loader2 size={13} className="animate-spin" /> Carregando…
            </>
          ) : (
            <>
              {remote ? `Carregar mais ${step} do corpus` : `Mostrar mais ${step}`}
              <ChevronDown size={14} />
            </>
          )}
        </button>
      )}
    </div>
  );
}
