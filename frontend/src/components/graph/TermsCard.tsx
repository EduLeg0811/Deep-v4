import { ChevronLeft, Library, Search, X } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { GraphNode } from "../../lib/types";
import { cx } from "../ui";
import { fold, TERMS_W, type N, type Tone } from "./util";

/** Lista de termos do grafo em pills, com busca, numa coluna à esquerda do grafo (não cobre nós):
 *  clicar centraliza o termo; passar o mouse o destaca. */
export function TermsCard({
  usedSources, nodes, selectedId, colorOf, hiddenClusters, kindHidden, densitySet, onPick, onHover, onClose,
}: {
  /** Obras em que o grafo foi montado; null = corpus inteiro. */
  usedSources: string[] | null;
  nodes: N[];
  selectedId: string | null;
  colorOf: (n: GraphNode) => Tone;
  hiddenClusters: Set<number>;
  /** O termo está oculto pelo filtro de tipo (o dele ou o do termo de onde ele sai)? */
  kindHidden: (n: GraphNode) => boolean;
  densitySet: Set<string> | null;
  onPick: (n: N) => void;
  onHover: (n: N | null) => void;
  onClose: () => void;
}) {
  const [query, setQuery] = useState("");
  const pillRefs = useRef(new Map<string, HTMLButtonElement>());
  const sorted = useMemo(
    () => [...nodes].sort((a, b) => (a.level === 0 ? -1 : b.level === 0 ? 1 : a.label.localeCompare(b.label, "pt-BR"))),
    [nodes],
  );
  const q = fold(query.trim());
  const shown = q
    ? sorted.filter((n) => [n.label, ...(n.aliases ?? [])].some((name) => fold(name).includes(q)))
    : sorted;

  // termo escolhido no grafo: a pill correspondente rola para a vista
  useEffect(() => {
    if (selectedId) pillRefs.current.get(selectedId)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [selectedId]);

  return (
    <motion.aside
      initial={{ width: 0, opacity: 0 }}
      animate={{ width: TERMS_W, opacity: 1 }}
      exit={{ width: 0, opacity: 0 }}
      transition={{ duration: 0.3, ease: [0.2, 0.7, 0.2, 1] }}
      className="shrink-0 overflow-hidden"
    >
    <div className="flex h-full flex-col overflow-hidden rounded-3xl border border-line bg-surface" style={{ width: TERMS_W }}>
      <div className="border-b border-line px-3 pt-2.5 pb-2">
        <div className="mb-1 flex items-center gap-1.5 text-[11px] font-medium tracking-wide text-muted uppercase">
          <Library size={13} strokeWidth={1.7} className="text-clay/80" /> Obras selecionadas
          {usedSources === null && <span className="font-semibold text-ink-soft">· ALL</span>}
        </div>
        {usedSources !== null && (
          <p className="text-[11.5px] leading-snug text-muted">{usedSources.join(" · ") || "—"}</p>
        )}
      </div>
      <div className="flex items-center justify-between px-3 pt-2.5 pb-1.5">
        <span className="text-[11px] font-medium tracking-wide text-muted uppercase">
          Termos <span className="tabular-nums">· {q ? `${shown.length}/${nodes.length}` : nodes.length}</span>
        </span>
        <button onClick={onClose} title="Recolher a lista"
          className="rounded-lg p-1 text-muted hover:bg-line/60 hover:text-ink">
          <ChevronLeft size={15} />
        </button>
      </div>
      <div className="px-2.5 pb-2">
        <label className="flex items-center gap-1.5 rounded-xl border border-line bg-paper px-2 py-1.5 focus-within:border-clay/50">
          <Search size={13} className="shrink-0 text-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && shown[0]) onPick(shown[0]);
              if (e.key === "Escape") setQuery("");
            }}
            placeholder="Localizar termo…"
            className="w-full min-w-0 bg-transparent text-[12.5px] outline-none placeholder:text-muted/60"
          />
          {query && (
            <button onClick={() => setQuery("")} title="Limpar" className="text-muted hover:text-ink">
              <X size={13} />
            </button>
          )}
        </label>
      </div>
      <div className="flex-1 overflow-y-auto px-2.5 pb-3" onMouseLeave={() => onHover(null)}>
        {shown.length === 0 ? (
          <p className="px-1 pt-2 text-[12px] text-muted">Nenhum termo com «{query}».</p>
        ) : (
          <div className="flex flex-wrap gap-1">
            {shown.map((n) => {
              const id = String(n.id);
              const c = colorOf(n);
              const active = id === selectedId;
              const hiddenTheme = n.level !== 0 && hiddenClusters.has(n.cluster ?? 0);
              const hiddenKind = n.level !== 0 && kindHidden(n);
              const hiddenDensity = !!densitySet && !densitySet.has(id);
              const hidden = hiddenTheme || hiddenKind || hiddenDensity;
              return (
                <button
                  key={id}
                  ref={(el) => {
                    if (el) pillRefs.current.set(id, el);
                    else pillRefs.current.delete(id);
                  }}
                  onClick={() => onPick(n)}
                  onMouseEnter={() => onHover(n)}
                  title={[
                    n.aliases?.length ? `também: ${n.aliases.join(", ")}` : "",
                    hiddenTheme ? "tema oculto — clique para mostrar" : "",
                    !hiddenTheme && hiddenKind ? "tipo oculto — clique para mostrar" : "",
                    !hiddenTheme && !hiddenKind && hiddenDensity ? "oculto pela densidade — clique para mostrar" : "",
                  ]
                    .filter(Boolean).join(" · ") || undefined}
                  className={cx(
                    "max-w-full truncate rounded-full border px-2 py-0.5 text-left text-[11.5px] transition-all hover:-translate-y-0.5",
                    n.level === 0 && "font-semibold",
                    hidden && "opacity-45",
                  )}
                  style={active
                    ? { borderColor: c.fg, background: c.fg, color: "var(--surface)" }
                    : { borderColor: c.bd, background: c.bg, color: c.fg }}
                >
                  {n.label}
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
    </motion.aside>
  );
}
