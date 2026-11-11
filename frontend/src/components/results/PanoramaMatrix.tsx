/** Visão geral (1.4.161): os Panoramas por obra num gráfico só. Uma linha por obra e uma coluna por camada da busca —
 *  termo e flexões, família, sinônimos e, pelo sentido, os trechos que a busca semântica aprovou. Cada coluna tem a sua
 *  escala (as unidades e as sobreposições diferem: somar as camadas enganaria); o cabeçalho ordena as obras por ela e
 *  a legenda liga e desliga cada camada. No celular, cada obra vira um bloco com as barras empilhadas. */
import { motion } from "motion/react";
import { BarChart3 } from "lucide-react";
import { useState } from "react";
import { useViewMode } from "../../lib/viewMode";
import { cx, ToneCard } from "../ui";
import { fmt } from "../../lib/text";

export type PanoLayer = "infl" | "fam" | "syn" | "sense";
export interface PanoColumn { key: PanoLayer; label: string; unit: string; by: Record<string, number> }

const BAR: Record<PanoLayer, string> = {
  infl: "var(--orb-infl)", fam: "var(--orb-fam)", syn: "var(--orb-syn)", sense: "var(--tone-sky-fg)",
};
const MARK: Record<PanoLayer, string> = {
  infl: "border-[1.5px] border-[var(--orb-infl)]",
  fam: "bg-[var(--orb-fam)]",
  syn: "border-[1.5px] border-dashed border-[var(--orb-syn)]",
  sense: "border-[1.5px] border-dotted border-[var(--tone-sky-fg)]",
};

export function PanoramaMatrix({ columns, obras, onPick, footer }: {
  /** As camadas com dado, na ordem (as vazias já vêm de fora). */
  columns: PanoColumn[];
  /** Todas as obras lidas (com e sem ocorrência), com o nome. */
  obras: { indexId: string; label: string }[];
  onPick?: (id: string) => void;
  footer?: React.ReactNode;
}) {
  const [hidden, setHidden] = useState<Set<PanoLayer>>(new Set());
  const [sortBy, setSortBy] = useState<PanoLayer>(columns[0]?.key ?? "infl");
  const mode = useViewMode();
  const cols = columns.filter((c) => !hidden.has(c.key));
  const sortCol = cols.find((c) => c.key === sortBy) ?? cols[0];
  const max = Object.fromEntries(columns.map((c) => [c.key, Math.max(1, ...Object.values(c.by))])) as Record<PanoLayer, number>;
  const total = (c: PanoColumn) => Object.values(c.by).reduce((a, b) => a + b, 0);
  const rows = [...obras]
    .filter((o) => columns.some((c) => c.by[o.indexId]))
    .sort((a, b) => (sortCol ? (sortCol.by[b.indexId] ?? 0) - (sortCol.by[a.indexId] ?? 0) : 0)
      || cols.reduce((n, c) => n + (c.by[b.indexId] ?? 0) / max[c.key] - (c.by[a.indexId] ?? 0) / max[c.key], 0)
      || a.label.localeCompare(b.label));
  const zero = obras.filter((o) => !columns.some((c) => c.by[o.indexId]));
  const toggle = (k: PanoLayer) => setHidden((h) => {
    const n = new Set(h);
    if (n.has(k)) n.delete(k); else if (columns.length - n.size > 1) n.add(k);
    return n;
  });
  const grid = { gridTemplateColumns: `minmax(0,13rem) repeat(${Math.max(1, cols.length)}, minmax(0,1fr))` };

  return (
    <ToneCard tone="sky" title="Panorama por obra" icon={<BarChart3 size={14} />} audit="panorama"
      aside={<span className="text-xs text-muted">{rows.length} de {obras.length} obras com ocorrência</span>}>
      {/* a legenda: cada camada liga e desliga; o total dela ao lado */}
      <div className="mb-3 flex flex-wrap gap-1.5" role="group" aria-label="Camadas do panorama">
        {columns.map((c) => {
          const on = !hidden.has(c.key);
          return (
            <button key={c.key} type="button" aria-pressed={on} onClick={() => toggle(c.key)}
              title={on ? "Tirar a camada do gráfico" : "Pôr a camada no gráfico"}
              className={cx("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12px] transition",
                on ? "border-line bg-surface text-ink-soft" : "border-dashed border-line text-muted opacity-60")}>
              <span aria-hidden className={cx("size-2.5 rounded-full", MARK[c.key])} />
              {c.label}
              <span className="text-[11px] text-muted tabular-nums">{fmt(total(c))} {c.unit}</span>
            </button>
          );
        })}
      </div>

      {mode === "text" ? (
        <ul className="font-serif text-[1.02rem] leading-[var(--prose-lh,1.7)] text-ink-soft">
          {rows.map((o) => (
            <li key={o.indexId} className="flex flex-wrap items-baseline gap-x-2">
              <button onClick={() => onPick?.(o.indexId)} className="text-left hover:text-clay">{o.label}</button>
              <span className="min-w-6 flex-1 border-b border-dotted border-line" />
              <span className="font-sans text-[12px] text-muted tabular-nums">
                {cols.map((c) => `${c.label.toLowerCase()} ${fmt(c.by[o.indexId] ?? 0)}`).join(" · ")}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <div>
          {/* o cabeçalho (só no desktop): cada coluna ordena as obras */}
          <div className="hidden items-end gap-x-8 border-b border-line px-1.5 pb-1.5 sm:grid" style={grid}>
            <span className="text-[11.5px] text-muted">Obra</span>
            {cols.map((c) => (
              <button key={c.key} type="button" onClick={() => setSortBy(c.key)}
                className={cx("flex items-center gap-1.5 text-left text-[11.5px] hover:text-ink",
                  sortCol?.key === c.key ? "font-semibold text-ink" : "text-muted")}>
                <span aria-hidden className={cx("size-2 shrink-0 rounded-full", MARK[c.key])} />
                <span className="truncate">{c.label}</span>
                {sortCol?.key === c.key && <span aria-hidden>↓</span>}
              </button>
            ))}
          </div>
          <div className="mt-1 space-y-0.5">
            {rows.map((o, i) => (
              <button key={o.indexId} type="button" onClick={() => onPick?.(o.indexId)}
                className="grid w-full grid-cols-1 items-center gap-x-8 gap-y-1 rounded-lg px-1.5 py-1.5 text-left hover:bg-paper sm:[grid-template-columns:var(--pano-cols)] sm:py-1"
                style={{ "--pano-cols": grid.gridTemplateColumns } as React.CSSProperties}>
                <span className="truncate text-[13px] text-ink-soft">{o.label}</span>
                {cols.map((c) => {
                  const n = c.by[o.indexId] ?? 0;
                  return (
                    <span key={c.key} className="flex items-center gap-1.5 sm:pr-3"
                      aria-label={`${c.label}: ${fmt(n)} ${c.unit}`}>
                      <span aria-hidden className={cx("size-2 shrink-0 rounded-full sm:hidden", MARK[c.key])} />
                      <span className="block h-2 flex-1 overflow-hidden rounded-full bg-line/40">
                        <motion.span className="block h-full rounded-full" style={{ background: BAR[c.key], opacity: 0.8 }}
                          initial={{ width: 0 }} animate={{ width: `${n ? Math.max((n / max[c.key]) * 100, 3) : 0}%` }}
                          transition={{ duration: 0.6, delay: i * 0.025, ease: "easeOut" }} />
                      </span>
                      <span className={cx("w-9 text-right text-[12.5px] tabular-nums", n ? "text-ink" : "text-muted")}>{fmt(n)}</span>
                    </span>
                  );
                })}
              </button>
            ))}
            {zero.length > 0 && (
              <p className="px-1.5 pt-2 text-[12px] text-muted">
                Sem ocorrência: {zero.map((z) => z.label).join(", ")}.
              </p>
            )}
          </div>
        </div>
      )}
      <p className="mt-3 border-t border-line pt-2 text-[11.5px] text-muted">
        Cada coluna tem a sua escala. Família e sinônimos somam as formas (um parágrafo com duas conta duas vezes); pelo
        sentido, os trechos que a busca semântica aprovou. Clique numa obra para ver os trechos na Busca léxica.
      </p>
      {footer}
    </ToneCard>
  );
}
