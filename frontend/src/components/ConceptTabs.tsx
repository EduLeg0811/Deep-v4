import { GitMerge } from "lucide-react";
import { motion } from "motion/react";
import { useId } from "react";
import { conceptTone, toneVars, type Tone } from "../lib/tones";
import { cx } from "./ui";

export const RELATION_TAB = "__relacao__";

/** Chave seletora de conceito (Visão geral, Terminologia, Interrelações, Thesaurus): cada conceito tem a sua cor,
 *  que o acompanha nas tabelas; a aba ativa desliza de uma para outra com brilho na cor do conceito. */
export function ConceptTabs({ parts, withParts, showRelation = true, value, onChange, className }: {
  parts: string[];
  /** false = pesquisa só da relação: não há abas por conceito. */
  withParts: boolean;
  /** false = a aba Relação não tem nada a mostrar neste contexto: some do seletor. */
  showRelation?: boolean;
  value: string;
  onChange: (v: string) => void;
  className?: string;
}) {
  const id = useId();
  const first = conceptTone(0);
  const last = conceptTone(parts.length - 1);
  const items: { value: string; label: string; tone: Tone; relation?: boolean }[] = [
    ...(withParts ? parts.map((p, i) => ({ value: p, label: p, tone: conceptTone(i) })) : []),
    ...(showRelation ? [{ value: RELATION_TAB, label: "Relação", tone: "indigo" as Tone, relation: true }] : []),
  ];
  return (
    <div
      role="tablist"
      className={cx(
        "relative flex max-w-full items-stretch gap-1 overflow-x-auto rounded-2xl border border-line bg-paper p-1 shadow-[inset_0_1px_2px_rgba(0,0,0,0.04)]",
        "w-fit [scrollbar-width:none] [&::-webkit-scrollbar]:hidden",
        className,
      )}
    >
      {items.map((o) => {
        const active = value === o.value;
        const bg = o.relation
          ? `linear-gradient(120deg, var(--tone-${first}-bg), var(--tone-${last}-bg))`
          : "linear-gradient(135deg, var(--tone-bg), color-mix(in srgb, var(--tone) 16%, var(--tone-bg)))";
        return (
          <button
            key={o.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(o.value)}
            style={toneVars(o.tone)}
            className={cx(
              "group relative flex shrink-0 cursor-pointer items-center gap-2 rounded-xl px-4 py-2 text-[13.5px] font-semibold outline-none transition-colors",
              "focus-visible:ring-2 focus-visible:ring-[var(--tone-bd)]",
              active ? "text-[var(--tone)]" : "text-muted hover:text-ink",
              o.relation && "ml-1 before:absolute before:-left-1.5 before:top-2 before:bottom-2 before:w-px before:bg-line",
            )}
          >
            {active && (
              <motion.span
                layoutId={`concept-pill-${id}`}
                transition={{ type: "spring", stiffness: 480, damping: 36 }}
                className="absolute inset-0 rounded-xl border border-[var(--tone-bd)]"
                style={{
                  background: bg,
                  boxShadow: o.relation
                    ? `0 6px 18px -8px var(--tone-${first}-fg), 0 6px 18px -8px var(--tone-${last}-fg)`
                    : "0 6px 18px -8px var(--tone), inset 0 1px 0 rgba(255,255,255,0.35)",
                }}
              />
            )}
            <span className="relative flex items-center gap-2">
              {o.relation ? (
                <GitMerge size={14} className={active ? "" : "opacity-70"} />
              ) : (
                <span className="relative flex size-2.5">
                  {active && <span className="absolute inline-flex size-full animate-ping rounded-full bg-[var(--tone)] opacity-40" />}
                  <span
                    className={cx("relative inline-flex size-2.5 rounded-full bg-[var(--tone)] transition-transform", active ? "scale-110" : "opacity-60 group-hover:opacity-100")}
                  />
                </span>
              )}
              <span className="whitespace-nowrap">{o.label.charAt(0).toUpperCase() + o.label.slice(1)}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
