import { Loader2 } from "lucide-react";
import { useId, useMemo, type KeyboardEvent } from "react";
import { formLabel } from "../../lib/forms";
import { fmt, fold } from "../../lib/text";
import { cx } from "../ui";
import { originNote, type OrbWord, type Step } from "./FieldOrbit";

type HubKey = "eq" | "pre" | "suf" | "loc" | "rad";

interface HubStyle {
  label: string;
  sub: string;
  stroke: string;
  fill: string;
  ink: string;
}

const HUB_STYLE: Record<HubKey, HubStyle> = {
  eq: {
    label: "Mesmo conceito",
    sub: "siglas e equivalentes",
    stroke: "var(--tone-sky-fg)",
    fill: "var(--tone-sky-bg)",
    ink: "var(--tone-sky-fg)",
  },
  pre: {
    label: "Prefixados",
    sub: "antes do radical",
    stroke: "var(--tone-rose-fg)",
    fill: "var(--tone-rose-bg)",
    ink: "var(--tone-rose-fg)",
  },
  suf: {
    label: "Sufixados",
    sub: "após o radical",
    stroke: "var(--tone-sage-fg)",
    fill: "var(--tone-sage-bg)",
    ink: "var(--tone-sage-fg)",
  },
  loc: {
    label: "Locuções e compostos",
    sub: "expressões do corpus",
    stroke: "var(--tone-lav-fg)",
    fill: "var(--tone-lav-bg)",
    ink: "var(--tone-lav-fg)",
  },
  rad: {
    label: "Radical técnico",
    sub: "família neológica",
    stroke: "var(--tone-sage-fg)",
    fill: "var(--tone-sage-bg)",
    ink: "var(--tone-sage-fg)",
  },
};

const MORPH_COLOR = {
  pre: "var(--tone-rose-fg)",
  root: "var(--tone-clay-fg)",
  suf: "var(--tone-sage-fg)",
} as const;

/** Normaliza letras/dígitos mantendo o índice original em `text` para colorir prefixo · radical · sufixo no SVG. */
function splitMorph(text: string, foldedRoot: string): { t: string; k: "pre" | "root" | "suf" }[] {
  if (!foldedRoot || foldedRoot.length < 3) return [{ t: text, k: "root" }];
  const starts: number[] = [];
  let norm = "";
  let pos = 0;
  for (const ch of Array.from(text)) {
    const f = ch.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    if (/^[a-z0-9]$/.test(f)) {
      for (const c of f) {
        starts.push(pos);
        norm += c;
      }
    }
    pos += ch.length;
  }
  const idx = norm.indexOf(foldedRoot);
  if (idx < 0 || idx + foldedRoot.length > starts.length) return [{ t: text, k: "root" }];
  const s0 = starts[idx];
  const lastStart = starts[idx + foldedRoot.length - 1];
  const nextStart = starts[idx + foldedRoot.length] ?? text.length;
  let rootEnd = lastStart + 1;
  while (rootEnd < nextStart && /[\u0300-\u036f]/.test(text[rootEnd])) rootEnd++;
  return [
    { t: text.slice(0, s0), k: "pre" as const },
    { t: text.slice(s0, rootEnd), k: "root" as const },
    { t: text.slice(rootEnd), k: "suf" as const },
  ].filter((x) => x.t);
}

/** Estima o radical técnico específico quando o backend não informou `rootDisplay`. */
function inferRoot(term: string, explicitRoot?: string): { display: string; folded: string } {
  const cleanExplicit = (explicitRoot ?? "").replace(/[-–—\s]+$/g, "").trim();
  if (cleanExplicit.length >= 3) {
    return { display: cleanExplicit, folded: fold(cleanExplicit).replace(/[^a-z0-9]/g, "") };
  }
  const words = term.trim().split(/\s+/).filter((w) => w.length >= 4);
  const pick = words.length > 1 ? words[words.length - 1] : (words[0] ?? term.trim());
  const f = fold(pick).replace(/[^a-z0-9]/g, "");
  const stem = f.length > 6
    ? f.replace(/(?:ologia|ivista|ivismo|ismo|ista|idade|mento|acao|cao|ivo|iva|s|es|is|a|e|o)$/, "")
    : f.replace(/[aeos]$/, "");
  const finalFolded = stem.length >= 4 ? stem : f;
  const display = pick.slice(0, Math.min(pick.length, finalFolded.length)).toLowerCase();
  return { display: display || pick.toLowerCase(), folded: finalFolded };
}

function clipLabel(s: string, max = 24): string {
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
}

interface PlacedBranch {
  key: HubKey;
  title: string;
  sub: string;
  side: "left" | "right" | "top" | "bottom";
  hx: number;
  hy: number;
  leaves: { w: OrbWord; lx: number; ly: number }[];
}

/**
 * Diagrama gráfico radial/ramificado em SVG para a Porteira (inspirado no Mapa da Família):
 * - Em termos de 1 palavra («Proéxis»): Radical no centro → Prefixados (esq.), Sufixados (dir.), Equivalentes (topo), Locuções (base).
 * - Em termos compostos («Curso Intermissivo»): Conceito no centro → Siglas/Equivalentes (topo), Locuções da matriz (esq.), Radical técnico (dir.).
 */
export function PorteiraFamilyMap({
  term,
  root,
  words,
  step,
  off,
  onToggle,
  loading = false,
  hover,
  onHover,
  interactive = true,
  className,
  svgClassName,
}: {
  term: string;
  root?: string;
  /** Em modo de 2 camadas semânticas: `layer === "infl"` = Mesmo Conceito; `layer === "fam"` = Família/Derivações. */
  words: OrbWord[];
  step: Step;
  off: Set<string>;
  onToggle?: (form: string) => void;
  loading?: boolean;
  loadingSyn?: boolean;
  hover?: string | null;
  onHover?: (form: string | null) => void;
  interactive?: boolean;
  className?: string;
  svgClassName?: string;
}) {
  const gid = useId().replace(/:/g, "");
  const isCompound = /\s/.test(term.trim());
  const { display: rootDisplay, folded: rootFolded } = useMemo(() => inferRoot(term, root), [term, root]);

  const branches = useMemo<PlacedBranch[]>(() => {
    const visible = step === "literal" ? words.filter((w) => w.layer === "infl") : words;
    const eq: OrbWord[] = [];
    const pre: OrbWord[] = [];
    const suf: OrbWord[] = [];
    const loc: OrbWord[] = [];
    const rad: OrbWord[] = [];

    for (const w of visible) {
      if (w.layer === "infl") {
        eq.push(w);
        continue;
      }
      const label = formLabel(w.form).trim();
      if (/\s/.test(label)) {
        loc.push(w);
      } else if (isCompound) {
        rad.push(w);
      } else {
        const f = fold(label).replace(/[^a-z0-9]/g, "");
        const idx = rootFolded.length >= 3 ? f.indexOf(rootFolded) : -1;
        if (idx > 0) pre.push(w);
        else if (idx === 0) suf.push(w);
        else if (label.includes("-")) loc.push(w);
        else suf.push(w);
      }
    }

    const rowGap = 36;
    const makeStack = (
      key: HubKey,
      items: OrbWord[],
      side: "left" | "right" | "top" | "bottom",
      hx: number,
      hy: number,
      customTitle?: string,
    ): PlacedBranch | null => {
      if (!items.length) return null;
      const capped = items.slice(0, side === "top" || side === "bottom" ? 6 : 9);
      const style = HUB_STYLE[key];
      if (side === "top" || side === "bottom") {
        // Distribui horizontalmente em até 2 linhas centradas
        const perRow = Math.min(3, capped.length);
        const leaves = capped.map((w, idx) => {
          const r = Math.floor(idx / perRow);
          const c = idx % perRow;
          const colsInRow = Math.min(perRow, capped.length - r * perRow);
          const spacing = 176;
          const lx = (c - (colsInRow - 1) / 2) * spacing;
          const ly = hy + (side === "top" ? -44 - r * 36 : 44 + r * 36);
          return { w, lx, ly };
        });
        return { key, title: customTitle ?? style.label, sub: style.sub, side, hx, hy, leaves };
      }
      const startY = hy - ((capped.length - 1) * rowGap) / 2;
      const lx = side === "left" ? -250 : 250;
      const leaves = capped.map((w, idx) => ({ w, lx, ly: startY + idx * rowGap }));
      return { key, title: customTitle ?? style.label, sub: style.sub, side, hx, hy, leaves };
    };

    const out: (PlacedBranch | null)[] = isCompound
      ? [
          makeStack("eq", eq, "top", 0, -165),
          makeStack("loc", loc, "left", -118, 36, "Matriz da locução"),
          makeStack("rad", rad, "right", 118, 36, `Radical ${rootDisplay}-`),
        ]
      : [
          makeStack("eq", eq, "top", 0, -185),
          makeStack("pre", pre, "left", -118, 8),
          makeStack("suf", suf, "right", 118, 8),
          makeStack("loc", loc, "bottom", 0, 185),
        ];

    return out.filter((b): b is PlacedBranch => b !== null);
  }, [words, step, isCompound, rootFolded, rootDisplay]);

  if (loading) {
    return (
      <div className="flex min-h-[320px] w-full flex-col items-center justify-center gap-2 rounded-2xl border border-line/70 bg-paper/45 p-6 text-[13px] text-muted">
        <Loader2 size={18} className="animate-spin text-clay" />
        <span>Montando diagrama anatômico…</span>
      </div>
    );
  }

  if (!branches.length) {
    return (
      <div className="flex min-h-[260px] w-full flex-col items-center justify-center gap-1 rounded-2xl border border-dashed border-line bg-paper/35 p-6 text-center text-[12.5px] text-muted">
        <span>Nenhuma derivação ou equivalente adicional para «{term}» neste modo.</span>
      </div>
    );
  }

  // Calcula viewBox dinâmico ajustado aos nós efetivamente presentes
  const allY = [0, ...branches.flatMap((b) => [b.hy, ...b.leaves.map((l) => l.ly)])];
  const minY = Math.min(-185, ...allY) - 44;
  const maxY = Math.max(185, ...allY) + 44;
  const vbH = Math.max(420, maxY - minY);
  const centerLines = isCompound && term.length > 12
    ? (() => {
        const ws = term.split(/\s+/);
        const half = Math.ceil(ws.length / 2);
        return [ws.slice(0, half).join(" "), ws.slice(half).join(" ")];
      })()
    : [isCompound ? term : `${rootDisplay}-`];

  return (
    <div className={cx("w-full rounded-2xl border border-line/70 bg-paper/45 p-2 sm:p-3", className)} onMouseLeave={() => onHover?.(null)}>
      <svg
        viewBox={`-360 ${minY} 720 ${vbH}`}
        className={cx("h-auto w-full select-none", svgClassName)}
        role="group"
        aria-label={`Anatomia e família de ${term}`}
      >
        <defs>
          <radialGradient id={`${gid}-center`} cx="0.38" cy="0.32" r="0.8">
            <stop offset="0" stopColor="var(--surface)" />
            <stop offset="1" stopColor="var(--tone-clay-bg)" />
          </radialGradient>
          <filter id={`${gid}-shadow`} x="-40%" y="-40%" width="180%" height="180%">
            <feDropShadow dx="0" dy="2" stdDeviation="4" floodColor="var(--orb-shadow)" floodOpacity="0.9" />
          </filter>
        </defs>

        {/* 1. Curvas Bezier do Centro → Hubs → Folhas */}
        {branches.map((b) => {
          const st = HUB_STYLE[b.key];
          const branchLit = b.leaves.some((l) => hover && fold(hover) === fold(l.w.form));
          const cx1 = b.hx * 0.45;
          const cy1 = b.hy * 0.15;
          return (
            <g key={`paths-${b.key}`} className="pointer-events-none">
              <path
                d={`M 0 0 Q ${cx1} ${cy1} ${b.hx} ${b.hy}`}
                fill="none"
                stroke={st.stroke}
                strokeWidth={branchLit ? 2 : 1.3}
                strokeOpacity={branchLit ? 0.85 : 0.38}
              />
              {b.leaves.map(({ w, lx, ly }) => {
                const isOff = off.has(fold(w.form));
                const lit = !!hover && fold(hover) === fold(w.form);
                const d = b.side === "left" || b.side === "right"
                  ? `M ${b.hx} ${b.hy} C ${(b.hx + lx) / 2} ${b.hy}, ${(b.hx + lx) / 2} ${ly}, ${lx + (b.side === "left" ? 68 : -68)} ${ly}`
                  : `M ${b.hx} ${b.hy} Q ${lx * 0.5} ${(b.hy + ly) / 2} ${lx} ${ly + (b.side === "top" ? 12 : -12)}`;
                return (
                  <path
                    key={`edge-${w.form}`}
                    d={d}
                    fill="none"
                    stroke={isOff ? "var(--line-strong)" : st.stroke}
                    strokeWidth={lit ? 1.9 : 1}
                    strokeOpacity={isOff ? 0.35 : lit ? 0.95 : 0.35}
                    strokeDasharray={isOff ? "3 3" : undefined}
                  />
                );
              })}
            </g>
          );
        })}

        {/* 2. Hubs intermediários de cada ramo */}
        {branches.map((b) => {
          const st = HUB_STYLE[b.key];
          const hw = Math.max(92, b.title.length * 6.4 + 20);
          return (
            <g key={`hub-${b.key}`} transform={`translate(${b.hx}, ${b.hy})`} className="pointer-events-none">
              <rect
                x={-hw / 2}
                y={-12}
                width={hw}
                height={24}
                rx={12}
                fill={st.fill}
                stroke={st.stroke}
                strokeOpacity={0.55}
                strokeWidth={1}
              />
              <text y={4} textAnchor="middle" fontSize={10.5} fontWeight={600} fill={st.ink}>
                {b.title}
              </text>
            </g>
          );
        })}

        {/* 3. Pílulas clicáveis das folhas */}
        {branches.flatMap((b) => {
          const st = HUB_STYLE[b.key];
          return b.leaves.map(({ w, lx, ly }) => {
            const rawLabel = formLabel(w.form);
            const shown = clipLabel(rawLabel, 23);
            const countStr = w.docs != null ? fmt(w.docs) : "";
            const isOff = off.has(fold(w.form));
            const lit = !!hover && fold(hover) === fold(w.form);
            const charW = 6.2;
            const pw = Math.max(66, (shown.length + (countStr ? countStr.length + 1.5 : 0)) * charW + 20);
            const ph = 23;
            const morphParts = !isOff && b.key !== "eq" && !/\s/.test(shown)
              ? splitMorph(shown, rootFolded)
              : null;
            const onKey = (e: KeyboardEvent) => {
              if (interactive && onToggle && (e.key === " " || e.key === "Enter")) {
                e.preventDefault();
                e.stopPropagation();
                onToggle(w.form);
              }
            };
            return (
              <g
                key={`leaf-${w.form}`}
                transform={`translate(${lx}, ${ly})`}
                role={interactive && onToggle ? "checkbox" : undefined}
                aria-checked={interactive && onToggle ? !isOff : undefined}
                tabIndex={interactive && onToggle ? 0 : undefined}
                onKeyDown={onKey}
                onClick={interactive && onToggle ? (e) => { e.stopPropagation(); onToggle(w.form); } : undefined}
                onMouseEnter={() => onHover?.(w.form)}
                onMouseLeave={() => onHover?.(null)}
                onFocus={() => onHover?.(w.form)}
                onBlur={() => onHover?.(null)}
                className={cx("outline-none", interactive && onToggle && "cursor-pointer")}
              >
                <title>
                  {`${rawLabel}${originNote(w)}${w.docs != null ? ` · ${fmt(w.docs)} parágrafos` : ""}${interactive ? ` · clique para ${isOff ? "incluir" : "tirar"}` : ""}`}
                </title>
                <rect
                  x={-pw / 2}
                  y={-ph / 2}
                  width={pw}
                  height={ph}
                  rx={ph / 2}
                  fill={isOff ? "transparent" : lit ? st.fill : "var(--surface)"}
                  stroke={isOff ? "var(--line-strong)" : st.stroke}
                  strokeWidth={lit ? 1.6 : 1}
                  strokeOpacity={isOff ? 0.75 : lit ? 1 : 0.65}
                  strokeDasharray={isOff ? "3 3" : undefined}
                />
                <text y={4} textAnchor="middle" fontSize={11.5} className="font-serif">
                  {isOff ? (
                    <tspan fill="var(--muted)" textDecoration="line-through">{shown}</tspan>
                  ) : morphParts ? (
                    morphParts.map((p, idx) => (
                      <tspan
                        key={idx}
                        fill={MORPH_COLOR[p.k]}
                        fontWeight={p.k === "root" ? 600 : 400}
                      >
                        {p.t}
                      </tspan>
                    ))
                  ) : (
                    <tspan fill={st.ink} fontWeight={b.key === "eq" ? 600 : 400}>{shown}</tspan>
                  )}
                  {countStr && (
                    <tspan dx={5} fontSize={9.8} className="font-sans" fill="var(--muted)">
                      {countStr}
                    </tspan>
                  )}
                </text>
              </g>
            );
          });
        })}

        {/* 4. Sol central: Radical (1 palavra) ou Conceito Composto (locução) */}
        <g className="pointer-events-none">
          <circle r={54} fill="none" stroke="var(--tone-clay-fg)" strokeOpacity={0.18} strokeWidth={1} />
          <circle r={47} fill={`url(#${gid}-center)`} stroke="var(--tone-clay-fg)" strokeOpacity={0.6} strokeWidth={1.2} filter={`url(#${gid}-shadow)`} />
          {!isCompound && (
            <text y={-16} textAnchor="middle" fontSize={8.5} fontWeight={700} letterSpacing="0.08em" fill="var(--tone-clay-fg)">
              RADICAL
            </text>
          )}
          <text textAnchor="middle" className="fill-ink font-serif" fontSize={isCompound ? 12.5 : 15.5} fontWeight={600}>
            {centerLines.map((ln, i) => (
              <tspan
                key={i}
                x={0}
                y={(isCompound ? 4 : 6) + (i - (centerLines.length - 1) / 2) * 14}
              >
                {clipLabel(ln, 14)}
              </tspan>
            ))}
          </text>
        </g>
      </svg>
    </div>
  );
}
