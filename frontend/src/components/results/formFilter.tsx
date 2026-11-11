/** Botões de filtragem das vitrines (Verbetes, Pensatas): cada item pela forma do campo semântico que o trouxe (o
 *  termo, uma forma do Thesaurus, um sinônimo) ou pela busca semântica. */
import { useMemo, useState } from "react";
import { fold } from "../../lib/text";
import { cx } from "../ui";

const SEM = "__sem__";
const keyOf = (it: { form?: string; by: string[] }) => (it.form ? fold(it.form) : SEM);

export function useFormFilter<T extends { form?: string; by: string[] }>(first: T[], more: T[] = []) {
  const [pick, setPick] = useState<string | null>(null);
  const all = useMemo(() => [...first, ...more], [first, more]);
  const groups = useMemo(() => {
    const m = new Map<string, { label: string; n: number }>();
    for (const it of all) {
      const k = keyOf(it);
      const g = m.get(k) ?? { label: k === SEM ? "busca semântica" : it.form!, n: 0 };
      g.n += 1;
      m.set(k, g);
    }
    return [...m.entries()].sort((a, b) => (a[0] === SEM ? 1 : b[0] === SEM ? -1 : b[1].n - a[1].n));
  }, [all]);
  const on = pick && groups.some(([k]) => k === pick) ? pick : null;
  const items = on ? all.filter((it) => keyOf(it) === on) : first;
  const rest = on ? [] : more;
  const pills = groups.length > 1 && (
    <div className="mb-4 flex flex-wrap gap-1.5">
      {[[null, { label: "Todas", n: all.length }] as const, ...groups].map(([k, g]) => (
        <button key={k ?? "all"} type="button" onClick={() => setPick(k)}
          className={cx("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12.5px]",
            on === k ? "border-[var(--tone-clay-bd)] bg-[var(--tone-clay-bg)] font-semibold text-[var(--tone-clay-fg)]"
              : "border-line text-ink-soft hover:bg-paper")}>
          {g.label}<span className="text-[11px] font-normal text-muted">{g.n}</span>
        </button>
      ))}
    </div>
  );
  return { items, more: rest, pills };
}
