import { motion } from "motion/react";
import { CorpusText } from "../../lib/text";
import { sourceTone, toneVars } from "../../lib/tones";
import type { Citation, SemanticItem } from "../../lib/types";
import { cx, MetaLine } from "../ui";
import { useViewMode } from "../../lib/viewMode";
import { useReveal } from "../ShowMore";
import { metaParts } from "./shared";

/** A chave de um trecho da Busca semântica no painel lateral (a posição na lista: a reserva vem depois da lista). */
export const semKey = (i: number) => `sem:${i}`;

/** Os trechos da lista como trechos do painel lateral. O nº do parágrafo na obra vem nos metadados (`number`); na
 *  Enciclopédia ele é o nº do verbete e o trecho é a definição, sem entorno. O painel confere o texto. */
export function semCitations(items: SemanticItem[]): Map<string, Citation> {
  return new Map(items.map((it, i): [string, Citation] => {
    const meta = (k: string) => it.meta.find((m) => m.key === k)?.value;
    const num = meta("number");
    const ec = it.indexId === "ec" || it.indexId.startsWith("ec_");
    return [semKey(i), {
      id: semKey(i), source: it.source, indexId: it.indexId, row: ec ? null : num ?? null, title: it.title.replace(/\*+/g, ""),
      page: meta("pagina"), number: num, text: it.text,
      contextRows: it.contextRows, leadRow: it.leadRow,
    }];
  }));
}

export function SemanticList({ items: first, more, re, sourceIndex, active, onRead }: {
  items: SemanticItem[]; more?: SemanticItem[]; re: RegExp | null; sourceIndex: Map<string, number>;
  /** O trecho aberto no painel lateral (`semKey`). */
  active?: string | null;
  /** Clique num trecho: abre-o no painel lateral, com os vizinhos (de novo no mesmo: fecha). */
  onRead?: (key: string | null) => void;
}) {
  const { visible: items, footer } = useReveal(first, more);
  const max = Math.max(...items.map((i) => i.score), 0.0001);
  const mode = useViewMode();
  return (
    <>
    <ol className={mode === "cards" ? "grid gap-5 md:grid-cols-2 2xl:grid-cols-3" : mode === "text" ? "space-y-6" : "space-y-5"}>
      {items.map((it, i) => {
        const tone = sourceTone(sourceIndex.get(it.indexId) ?? i);
        const key = semKey(i);
        const on = active === key;
        return (
          <motion.li
            key={i}
            data-item={onRead ? key : undefined}
            onClick={onRead ? (e) => {
              // selecionar texto (copiar um trecho) ou seguir um link não abre o painel
              if (window.getSelection()?.toString().trim() || (e.target as HTMLElement).closest("a, button")) return;
              onRead(on ? null : key);
            } : undefined}
            title={onRead ? "Abrir o trecho com os vizinhos no painel" : undefined}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: Math.min(i * 0.02, 0.4) }}
            style={toneVars(tone)}
            className={cx("flex gap-4",
              mode === "text" ? "border-b border-dashed border-line pb-5" : "card-3d rounded-2xl border border-line bg-surface px-5 py-4",
              onRead && "lg:cursor-pointer lg:transition-colors",
              onRead && mode !== "text" && "lg:hover:border-[var(--tone-bd)]",
              on && (mode === "text" ? "lg:rounded-lg lg:bg-[var(--tone-bg)]/60" : "lg:border-[var(--tone)] lg:bg-[var(--tone-bg)]/40"))}
          >
            <div className="flex w-12 shrink-0 flex-col items-center gap-1.5 pt-0.5">
              <span className="font-serif text-lg font-semibold text-[var(--tone)]">{String(i + 1).padStart(2, "0")}</span>
              <span className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--tone-bg)]">
                <span className="block h-full rounded-full bg-[var(--tone)]" style={{ width: `${(it.score / max) * 100}%` }} />
              </span>
              <span className="text-[10.5px] tabular-nums text-muted">{it.score.toFixed(3)}</span>
            </div>
            <div className="min-w-0 flex-1">
              <CorpusText text={it.text} re={re} />
              <MetaLine parts={[it.source, it.title, ...metaParts(it.meta), `similaridade ${it.score.toFixed(3)}`]} />
            </div>
          </motion.li>
        );
      })}
    </ol>
    {footer}
    </>
  );
}
