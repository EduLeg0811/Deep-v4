import { motion } from "motion/react";
import { Network, Search } from "lucide-react";
import type { HybridItem } from "../../lib/hybrid";
import { CorpusText } from "../../lib/text";
import { sourceTone, toneVars } from "../../lib/tones";
import { useViewMode } from "../../lib/viewMode";
import { useReveal } from "../ShowMore";
import { cx, MetaLine } from "../ui";
import { metaParts } from "./shared";

/** Quantos trechos a aba mostra antes do «Mostrar mais». */
const FIRST = 30;

/** A origem do trecho: a busca que o trouxe (e as duas, quando ele está nas duas). */
function Origin({ it }: { it: HybridItem }) {
  const both = it.lexPos != null && it.semPos != null;
  const lex = it.origin === "lexica";
  return (
    <span
      style={toneVars(both ? "olive" : lex ? "sky" : "teal")}
      className="inline-flex items-center gap-1 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--tone)]"
      title={both ? "Achado pelas duas buscas" : lex ? "Achado pela busca léxica (o termo escrito)" : "Achado pela busca semântica (o sentido)"}
    >
      {both ? <><Search size={10} /><Network size={10} /> léxica e semântica</>
        : lex ? <><Search size={10} /> léxica{it.form ? ` · ${it.form}` : ""}</>
          : <><Network size={10} /> semântica</>}
    </span>
  );
}

/** A base híbrida: os trechos da léxica e da semântica numa lista só, pela fusão por posição (`lib/hybrid.ts`). */
export function HybridList({ items: all, lexRe, re, sourceIndex, active, onRead }: {
  items: HybridItem[];
  /** O realce da léxica (o termo e as formas) e o da semântica. */
  lexRe: RegExp | null;
  re: RegExp | null;
  sourceIndex: Map<string, number>;
  active?: string | null;
  onRead?: (key: string | null) => void;
}) {
  const { visible: items, footer } = useReveal(all.slice(0, FIRST), all.slice(FIRST));
  const max = Math.max(...all.map((i) => i.score), 0.0001);
  const mode = useViewMode();
  return (
    <>
      <ol className={mode === "cards" ? "grid gap-5 md:grid-cols-2 2xl:grid-cols-3" : mode === "text" ? "space-y-6" : "space-y-5"}>
        {items.map((it, i) => {
          const tone = sourceTone(sourceIndex.get(it.indexId) ?? i);
          const on = active === it.key;
          const where = [it.lexPos != null ? `${it.lexPos}.º na léxica` : "", it.semPos != null ? `${it.semPos}.º na semântica` : ""]
            .filter(Boolean).join(" · ");
          return (
            <motion.li
              key={it.key}
              data-item={onRead ? it.key : undefined}
              onClick={onRead ? (e) => {
                if (window.getSelection()?.toString().trim() || (e.target as HTMLElement).closest("a, button")) return;
                onRead(on ? null : it.key);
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
              <div className="flex w-12 shrink-0 flex-col items-center gap-1.5 pt-0.5" title={`Fusão por posição: ${where}`}>
                <span className="font-serif text-lg font-semibold text-[var(--tone)]">{String(i + 1).padStart(2, "0")}</span>
                <span className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--tone-bg)]">
                  <span className="block h-full rounded-full bg-[var(--tone)]" style={{ width: `${(it.score / max) * 100}%` }} />
                </span>
              </div>
              <div className="min-w-0 flex-1">
                <div className="mb-1.5"><Origin it={it} /></div>
                <CorpusText text={it.text} re={it.origin === "lexica" ? lexRe : re} />
                <MetaLine parts={[it.source, it.title, ...metaParts(it.meta), where,
                  ...(it.similarity != null ? [`similaridade ${it.similarity.toFixed(3)}`] : [])]} />
              </div>
            </motion.li>
          );
        })}
      </ol>
      {footer}
    </>
  );
}
