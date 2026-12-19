import { Check, ChevronDown, Minus } from "lucide-react";
import { useId, useState } from "react";
import { sourceNickname } from "../lib/apelidos";
import { groupSources, toggleSourceSelection } from "../lib/sourceGroups";
import { ENCYCLOPEDIAS } from "../lib/config";
import type { SourceOption } from "../lib/types";
import { cx } from "./ui";

export function SourceGroups({ sources, selected, fullNames, onChange }: {
  sources: SourceOption[];
  selected: string[];
  fullNames: boolean;
  onChange: (ids: string[]) => void;
}) {
  const id = useId();
  const [expanded, setExpanded] = useState<string[]>([]);

  return (
    <div className="divide-y divide-line/65">
      {groupSources(sources).map(({ label, works }, index) => {
        const ids = works.map((source) => source.indexId);
        const count = ids.filter((id) => selected.includes(id)).length;
        const total = ids.every((source) => ENCYCLOPEDIAS.includes(source)) ? 1 : ids.length;
        const all = count === total;
        const open = expanded.includes(label);
        const listId = `${id}-${index}`;
        return (
          <div key={label} role="group" aria-label={label} className="py-2 first:pt-0 last:pb-0">
            <div className="flex items-center gap-0.5">
              <button
                type="button"
                role="checkbox"
                aria-checked={all ? true : count > 0 ? "mixed" : false}
                aria-label={`Selecionar obras de ${label}`}
                onClick={() => onChange(toggleSourceSelection(selected, all ? ids.filter((source) => selected.includes(source)) : ids))}
                className="grid size-7 shrink-0 place-items-center rounded hover:bg-line/40 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-clay"
              >
                <span aria-hidden className={cx(
                  "grid size-3.5 place-items-center rounded-[3px] border border-[var(--tone-amber-fg)] text-[var(--tone-amber-fg)]",
                  count > 0 && "bg-[var(--tone-amber-bg)]",
                )}>
                  {all ? <Check size={10} strokeWidth={2.6} /> : count > 0 && <Minus size={10} strokeWidth={2.6} />}
                </span>
              </button>
              <button
                type="button"
                aria-expanded={open}
                aria-controls={listId}
                onClick={() => setExpanded((current) => open ? current.filter((item) => item !== label) : [...current, label])}
                className="flex min-h-7 min-w-0 flex-1 items-center gap-2 rounded px-1 text-left text-ink-soft hover:bg-line/40 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-clay"
              >
                <span className="flex-1 text-xs font-semibold">{label}</span>
                <span className="shrink-0 text-[10px] tabular-nums text-muted" aria-label={`${count} de ${total} obras selecionadas`}>{count}/{total}</span>
                <ChevronDown size={13} aria-hidden className={cx("shrink-0 text-muted motion-safe:transition-transform", !open && "-rotate-90")} />
              </button>
            </div>
            <div id={listId} hidden={!open} className={cx("mt-1 flex-wrap gap-1.5 pl-1", open && "flex")}>
              {works.map((source) => {
                const on = selected.includes(source.indexId);
                const nickname = sourceNickname(source.indexId, source.label);
                return (
                  <button
                    key={source.indexId}
                    type="button"
                    aria-pressed={on}
                    onClick={() => onChange(toggleSourceSelection(selected, [source.indexId]))}
                    title={`${fullNames ? nickname : source.label} · ${source.records} trechos`}
                    className={cx(
                      "inline-flex min-h-6 max-w-full items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-clay",
                      on
                        ? "border-[var(--tone-sky-bd)] bg-[var(--tone-sky-bg)] font-medium text-[#173658] dark:text-[#d2e7ff]"
                        : "border-line text-[#465c75] hover:border-[var(--tone-sky-bd)] dark:text-[#b4c6db]",
                    )}
                  >
                    {on && <Check size={10} className="shrink-0" aria-hidden />}
                    <span className="min-w-0 break-words text-left">{fullNames ? source.label : nickname}</span>
                  </button>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
