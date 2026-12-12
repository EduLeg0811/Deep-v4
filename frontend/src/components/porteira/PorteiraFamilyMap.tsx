import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useId, useMemo, type KeyboardEvent } from "react";
import { formLabel } from "../../lib/forms";
import { fmt, fold } from "../../lib/text";
import { cx } from "../ui";
import { originNote, type OrbWord, type Step } from "./FieldOrbit";

type HubKey = "eq" | "pre" | "suf" | "loc" | "rad";
type Side = "left" | "right" | "top" | "bottom";

interface HubStyle {
  label: string;
  stroke: string;
  fill: string;
  ink: string;
}

const HUB_STYLE: Record<HubKey, HubStyle> = {
  eq: { label: "Mesmo conceito", stroke: "var(--tone-sky-fg)", fill: "var(--tone-sky-bg)", ink: "var(--tone-sky-fg)" },
  pre: { label: "Prefixados", stroke: "var(--tone-rose-fg)", fill: "var(--tone-rose-bg)", ink: "var(--tone-rose-fg)" },
  suf: { label: "Sufixados", stroke: "var(--tone-sage-fg)", fill: "var(--tone-sage-bg)", ink: "var(--tone-sage-fg)" },
  loc: { label: "Locuções e compostos", stroke: "var(--tone-lav-fg)", fill: "var(--tone-lav-bg)", ink: "var(--tone-lav-fg)" },
  rad: { label: "Radical técnico", stroke: "var(--tone-sage-fg)", fill: "var(--tone-sage-bg)", ink: "var(--tone-sage-fg)" },
};

const MORPH_COLOR = {
  pre: "var(--tone-rose-fg)",
  root: "var(--tone-clay-fg)",
  suf: "var(--tone-sage-fg)",
} as const;

// medidas do desenho, em unidades do viewBox (o SVG ocupa a largura do quadro, e o viewBox abraça o conteúdo)
const SUN = 62; // raio do centro
const LEAF_FS = 13.5; // corpo da letra das folhas
const LEAF_CH = 7.3; // largura média de um caractere da folha (serifada)
const COUNT_CH = 6.2; // largura média de um algarismo da contagem
const PH = 28; // altura da pílula
const ROW = 36; // passo vertical das colunas e das fileiras
const HUB_H = 28;
const FAN = 62; // da borda do centro à borda de dentro das pílulas laterais
const ROW_W = 560; // largura máxima de uma fileira (topo e base)
const GAP_X = 12; // entre pílulas de uma fileira
const CAP_SIDE = 9;
const CAP_ROWS = 9;
const LABEL_MAX = 30;

/** Normaliza letras/dígitos mantendo o índice original em `text` para colorir prefixo · radical · sufixo no SVG. */
function splitMorph(text: string, foldedRoot: string): { t: string; k: "pre" | "root" | "suf" }[] {
  if (!foldedRoot || foldedRoot.length < 3) return [{ t: text, k: "root" }];
  const starts: number[] = [];
  let norm = "";
  let pos = 0;
  for (const ch of Array.from(text)) {
    const f = ch.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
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
  while (rootEnd < nextStart && /[̀-ͯ]/.test(text[rootEnd])) rootEnd++;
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

function clipLabel(s: string, max = LABEL_MAX): string {
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
}

interface Leaf {
  w: OrbWord;
  shown: string;
  count: string;
  x: number;
  y: number;
  pw: number;
  d: string;
}

interface Branch {
  key: HubKey;
  title: string;
  side: Side;
  hx: number;
  hy: number;
  hw: number;
  trunk: string;
  leaves: Leaf[];
  more: number;
  moreAt: { x: number; y: number };
}

const pillWidth = (shown: string, count: string) =>
  Math.max(72, shown.length * LEAF_CH + (count ? count.length * COUNT_CH + 8 : 0) + 30);
const hubWidth = (title: string, n: number) => title.length * 6.9 + String(n).length * 6.5 + 44;

/** Uma coluna lateral: os fios saem do próprio centro, em leque, e cada um termina na borda de dentro da sua pílula;
 *  o título da coluna fica no alto dela. */
function sideBranch(key: HubKey, title: string, items: OrbWord[], side: "left" | "right"): Branch {
  const sgn = side === "left" ? -1 : 1;
  const all = items.length;
  const kept = items.slice(0, CAP_SIDE);
  const hw = hubWidth(title, all);
  const inner = sgn * (SUN + FAN);
  const half = ((kept.length - 1) / 2) * ROW;
  const leaves = kept.map((w, i) => {
    const shown = clipLabel(formLabel(w.form));
    const count = w.docs != null ? fmt(w.docs) : "";
    const pw = pillWidth(shown, count);
    const y = i * ROW - half;
    const a = Math.atan2(y, inner);
    const sx = +(Math.cos(a) * (SUN + 3)).toFixed(1);
    const sy = +(Math.sin(a) * (SUN + 3)).toFixed(1);
    const c1x = +(Math.cos(a) * (SUN + FAN * 0.55)).toFixed(1);
    const c1y = +(Math.sin(a) * (SUN + FAN * 0.55)).toFixed(1);
    return { w, shown, count, x: inner + (sgn * pw) / 2, y, pw,
      d: `M ${sx} ${sy} C ${c1x} ${c1y}, ${inner - sgn * FAN * 0.45} ${y}, ${inner} ${y}` };
  });
  const hy = -(half + PH / 2 + 12 + HUB_H / 2);
  const bottom = half + PH / 2 + 18;
  return { key, title, side, hx: inner + (sgn * hw) / 2, hy, hw, trunk: "", leaves, more: all - kept.length,
    moreAt: { x: inner + sgn * 56, y: bottom } };
}

/** Topo ou base: um caule do centro ao hub, que fica além das colunas laterais, e as folhas em fileiras centradas. */
function rowBranch(key: HubKey, title: string, items: OrbWord[], side: "top" | "bottom", sideReach: number): Branch {
  const sgn = side === "top" ? -1 : 1;
  const all = items.length;
  const kept = items.slice(0, CAP_ROWS);
  const hw = hubWidth(title, all);
  const hy = sgn * Math.max(SUN + 30 + HUB_H / 2, sideReach + 14 + HUB_H / 2);
  const cells = kept.map((w) => {
    const shown = clipLabel(formLabel(w.form));
    const count = w.docs != null ? fmt(w.docs) : "";
    return { w, shown, count, pw: pillWidth(shown, count) };
  });
  const rows: (typeof cells)[] = [];
  for (const c of cells) {
    const row = rows[rows.length - 1];
    const used = row ? row.reduce((s, x) => s + x.pw + GAP_X, 0) : Infinity;
    if (row && used + c.pw <= ROW_W) row.push(c);
    else rows.push([c]);
  }
  const hubEdge = hy + (sgn * HUB_H) / 2;
  const first = hubEdge + sgn * (40 + PH / 2);
  const leaves: Leaf[] = [];
  rows.forEach((row, r) => {
    const width = row.reduce((s, x) => s + x.pw, 0) + GAP_X * (row.length - 1);
    let left = -width / 2;
    const y = first + sgn * r * ROW;
    for (const c of row) {
      const x = left + c.pw / 2;
      left += c.pw + GAP_X;
      const end = y - (sgn * PH) / 2;
      // a 2.ª fileira recebe o fio pelo vão entre as pílulas da 1.ª
      const via = r === 0 ? (hubEdge + end) / 2 : hubEdge + sgn * 22;
      leaves.push({ ...c, x, y, d: `M 0 ${hubEdge} C 0 ${via}, ${x} ${via}, ${x} ${end}` });
    }
  });
  const trunk = `M 0 ${sgn * (SUN + 3)} L 0 ${hy - (sgn * HUB_H) / 2}`;
  const lastY = first + sgn * (rows.length - 1) * ROW + sgn * (PH / 2 + 16);
  return { key, title, side, hx: 0, hy, hw, trunk, leaves, more: all - kept.length, moreAt: { x: 0, y: lastY } };
}

/**
 * A anatomia do termo: o radical (ou a locução) no centro, e cada ramo a partir dele.
 * - Termo de 1 palavra («Proéxis»): Prefixados à esquerda, Sufixados à direita, Mesmo conceito no topo, Locuções na base.
 * - Locução («Curso Intermissivo»): Mesmo conceito no topo, Matriz da locução à esquerda, Radical técnico à direita;
 *   sem radical técnico, as expressões da locução vão à base, em fileiras.
 * A espessura do fio diz os parágrafos da forma no corpus; o tracejado, que ela está fora da busca.
 */
export function PorteiraFamilyMap({
  term,
  root,
  words,
  step,
  off,
  onToggle,
  loading = false,
  loadingSyn = false,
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
  /** Os sinônimos e a família ainda estão a caminho: o centro pulsa até eles chegarem. */
  loadingSyn?: boolean;
  hover?: string | null;
  onHover?: (form: string | null) => void;
  interactive?: boolean;
  className?: string;
  svgClassName?: string;
}) {
  const gid = useId().replace(/:/g, "");
  const reduce = useReducedMotion();
  const isCompound = /\s/.test(term.trim());
  const { display: rootDisplay, folded: rootFolded } = useMemo(() => inferRoot(term, root), [term, root]);

  const branches = useMemo<Branch[]>(() => {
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
    const byDocs = (xs: OrbWord[]) => [...xs].sort((a, b) => (b.docs ?? 0) - (a.docs ?? 0));
    const sides: Branch[] = [];
    const rows: [HubKey, string, OrbWord[], "top" | "bottom"][] = [];
    if (isCompound) {
      if (rad.length) {
        if (loc.length) sides.push(sideBranch("loc", "Matriz da locução", byDocs(loc), "left"));
        sides.push(sideBranch("rad", `Radical ${rootDisplay}-`, byDocs(rad), "right"));
      } else if (loc.length) {
        rows.push(["loc", "Expressões da locução", byDocs(loc), "bottom"]);
      }
    } else {
      if (pre.length) sides.push(sideBranch("pre", HUB_STYLE.pre.label, byDocs(pre), "left"));
      if (suf.length) sides.push(sideBranch("suf", HUB_STYLE.suf.label, byDocs(suf), "right"));
      if (loc.length) rows.push(["loc", HUB_STYLE.loc.label, byDocs(loc), "bottom"]);
    }
    if (eq.length) rows.unshift(["eq", HUB_STYLE.eq.label, byDocs(eq), "top"]);
    const reachTop = Math.max(0, ...sides.map((b) => -(b.hy - HUB_H / 2)));
    const reachBottom = Math.max(0, ...sides.map((b) => b.moreAt.y - (b.more > 0 ? 0 : 18)));
    return [...sides, ...rows.map(([k, t, xs, s]) => rowBranch(k, t, xs, s, s === "top" ? reachTop : reachBottom))];
  }, [words, step, isCompound, rootFolded, rootDisplay]);

  const maxDocs = Math.max(1, ...branches.flatMap((b) => b.leaves.map((l) => l.w.docs ?? 0)));
  const weight = (docs?: number) => 1.3 + 2.7 * Math.sqrt(Math.log1p(docs ?? 0) / Math.log1p(maxDocs));
  const litKey = hover ? fold(hover) : null;
  const litBranch = litKey ? branches.find((b) => b.leaves.some((l) => fold(l.w.form) === litKey))?.key : undefined;
  const busy = loading || loadingSyn;

  // o viewBox abraça o conteúdo, simétrico na horizontal para o centro ficar no meio do quadro
  const xs = [SUN + 12, ...branches.flatMap((b) => [Math.abs(b.hx) + b.hw / 2, ...b.leaves.map((l) => Math.abs(l.x) + l.pw / 2)])];
  const ys = [-SUN - 12, SUN + 12, ...branches.flatMap((b) => [b.hy - HUB_H / 2, b.hy + HUB_H / 2, b.moreAt.y,
    ...b.leaves.flatMap((l) => [l.y - PH / 2, l.y + PH / 2])])];
  if (busy) ys.push(SUN + 44);
  const halfW = Math.max(260, ...xs) + 14;
  const minY = Math.min(...ys) - 14;
  const maxY = Math.max(...ys) + 14;
  const centerLines = isCompound && term.length > 12
    ? (() => {
        const ws = term.split(/\s+/);
        const half = Math.ceil(ws.length / 2);
        return [ws.slice(0, half).join(" "), ws.slice(half).join(" ")];
      })()
    : [isCompound ? term : `${rootDisplay}-`];
  const anatomy = !isCompound ? splitMorph(term.toLowerCase(), rootFolded) : null;
  const pulse = busy && !reduce;
  const legend = !isCompound && branches.some((b) => b.key === "pre" || b.key === "suf");

  if (!busy && !branches.length) {
    return (
      <div className="flex min-h-[260px] w-full flex-col items-center justify-center gap-1 rounded-2xl border border-dashed border-line bg-paper/35 p-6 text-center text-[12.5px] text-muted">
        <span>Nenhuma derivação ou equivalente adicional para «{term}» neste modo.</span>
      </div>
    );
  }

  return (
    <div className={cx("w-full rounded-2xl border border-line/70 bg-paper/45 p-2 sm:p-3", className)} onMouseLeave={() => onHover?.(null)}>
      <svg
        viewBox={`${-halfW} ${minY} ${2 * halfW} ${maxY - minY}`}
        className={cx("h-auto w-full select-none", svgClassName)}
        role="group"
        aria-label={`Anatomia e família de ${term}`}
        aria-busy={busy || undefined}
      >
        <defs>
          <radialGradient id={`${gid}-center`} cx="0.38" cy="0.32" r="0.8">
            <stop offset="0" stopColor="var(--surface)" />
            <stop offset="1" stopColor="var(--tone-clay-bg)" />
          </radialGradient>
          <radialGradient id={`${gid}-halo`} r="0.5">
            <stop offset="0.55" stopColor="var(--tone-clay-fg)" stopOpacity="0.12" />
            <stop offset="1" stopColor="var(--tone-clay-fg)" stopOpacity="0" />
          </radialGradient>
          <filter id={`${gid}-shadow`} x="-40%" y="-40%" width="180%" height="180%">
            <feDropShadow dx="0" dy="2" stdDeviation="4" floodColor="var(--orb-shadow)" floodOpacity="0.9" />
          </filter>
          <filter id={`${gid}-glow`} x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="2.2" result="b" />
            <feMerge>
              <feMergeNode in="b" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        <circle r={SUN * 1.9} fill={`url(#${gid}-halo)`} className="pointer-events-none" />

        {/* 1. Os fios: o tronco do centro ao hub e o leque do hub a cada pílula */}
        {branches.map((b, bi) => {
          const st = HUB_STYLE[b.key];
          const dim = litBranch && litBranch !== b.key;
          return (
            <g key={`paths-${b.key}`} className="pointer-events-none" style={{ opacity: dim ? 0.28 : 1, transition: "opacity .25s" }}>
              {b.trunk && <motion.path
                d={b.trunk}
                fill="none"
                stroke={st.stroke}
                strokeWidth={litBranch === b.key ? 4 : 3.2}
                strokeOpacity={0.7}
                strokeLinecap="round"
                initial={reduce ? false : { pathLength: 0 }}
                animate={{ pathLength: 1 }}
                transition={{ duration: 0.45, delay: bi * 0.08, ease: "easeOut" }}
              />}
              {b.leaves.map((l, li) => {
                const isOff = off.has(fold(l.w.form));
                const lit = litKey === fold(l.w.form);
                return isOff ? (
                  <path key={`edge-${l.w.form}`} d={l.d} fill="none" stroke="var(--line-strong)" strokeWidth={1.3}
                    strokeOpacity={0.7} strokeDasharray="4 4" />
                ) : (
                  <motion.path
                    key={`edge-${l.w.form}`}
                    d={l.d}
                    fill="none"
                    stroke={st.stroke}
                    strokeWidth={lit ? weight(l.w.docs) + 1.2 : weight(l.w.docs)}
                    strokeOpacity={lit ? 0.95 : 0.5}
                    strokeLinecap="round"
                    filter={lit ? `url(#${gid}-glow)` : undefined}
                    initial={reduce ? false : { pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ duration: 0.55, delay: 0.25 + bi * 0.08 + li * 0.035, ease: "easeOut" }}
                  />
                );
              })}
              {!reduce && b.leaves.filter((l) => litKey === fold(l.w.form) && !off.has(litKey)).map((l) => (
                <circle key={`spark-${l.w.form}`} r={3.4} fill="var(--surface)" stroke={st.stroke} strokeWidth={2}>
                  <animateMotion dur="1.1s" repeatCount="indefinite" path={l.d} />
                </circle>
              ))}
            </g>
          );
        })}

        {/* 2. Os hubs de cada ramo, com quantas formas ele tem */}
        {branches.map((b) => {
          const st = HUB_STYLE[b.key];
          const dim = litBranch && litBranch !== b.key;
          return (
            <g key={`hub-${b.key}`} transform={`translate(${b.hx}, ${b.hy})`} className="pointer-events-none"
              style={{ opacity: dim ? 0.4 : 1, transition: "opacity .25s" }}>
              <rect x={-b.hw / 2} y={-HUB_H / 2} width={b.hw} height={HUB_H} rx={HUB_H / 2} fill={st.fill} stroke={st.stroke}
                strokeOpacity={0.8} strokeWidth={1.4} />
              <text y={4.5} textAnchor="middle" fontSize={12.5} fontWeight={650} fill={st.ink}>
                {b.title}
                <tspan dx={6} fontWeight={500} fillOpacity={0.7}>{fmt(b.leaves.length + b.more)}</tspan>
              </text>
            </g>
          );
        })}

        {/* 3. As pílulas: clicar tira ou põe a forma na busca */}
        {branches.flatMap((b, bi) => {
          const st = HUB_STYLE[b.key];
          const dim = litBranch && litBranch !== b.key;
          const leaves = b.leaves.map((l, li) => {
            const isOff = off.has(fold(l.w.form));
            const lit = litKey === fold(l.w.form);
            const morphParts = !isOff && b.key !== "eq" && !/\s/.test(l.shown) ? splitMorph(l.shown, rootFolded) : null;
            const onKey = (e: KeyboardEvent) => {
              if (interactive && onToggle && (e.key === " " || e.key === "Enter")) {
                e.preventDefault();
                e.stopPropagation();
                onToggle(l.w.form);
              }
            };
            return (
              <g
                key={`leaf-${l.w.form}`}
                transform={`translate(${l.x}, ${l.y})`}
                role={interactive && onToggle ? "checkbox" : undefined}
                aria-checked={interactive && onToggle ? !isOff : undefined}
                aria-label={`${formLabel(l.w.form)}${l.count ? `, ${l.count} parágrafos` : ""}`}
                tabIndex={interactive && onToggle ? 0 : undefined}
                onKeyDown={onKey}
                onClick={interactive && onToggle ? (e) => { e.stopPropagation(); onToggle(l.w.form); } : undefined}
                onMouseEnter={() => onHover?.(l.w.form)}
                onMouseLeave={() => onHover?.(null)}
                onFocus={() => onHover?.(l.w.form)}
                onBlur={() => onHover?.(null)}
                className={cx("outline-none", interactive && onToggle && "cursor-pointer")}
                style={{ opacity: dim ? 0.35 : 1, transition: "opacity .25s" }}
              >
                <motion.g
                  initial={reduce ? false : { opacity: 0, scale: 0.7 }}
                  animate={{ opacity: 1, scale: lit ? 1.06 : 1 }}
                  transition={{ duration: 0.3, delay: lit ? 0 : 0.35 + bi * 0.08 + li * 0.035 }}
                  style={{ transformBox: "fill-box", transformOrigin: "center" }}
                >
                  <title>
                    {`${formLabel(l.w.form)}${originNote(l.w)}${l.w.docs != null ? ` · ${fmt(l.w.docs)} parágrafos` : ""}${interactive ? ` · clique para ${isOff ? "incluir" : "tirar"}` : ""}`}
                  </title>
                  <rect
                    x={-l.pw / 2}
                    y={-PH / 2}
                    width={l.pw}
                    height={PH}
                    rx={PH / 2}
                    fill={isOff ? "var(--paper)" : lit ? st.fill : "var(--surface)"}
                    stroke={isOff ? "var(--line-strong)" : st.stroke}
                    strokeWidth={lit ? 2 : 1.3}
                    strokeOpacity={isOff ? 0.8 : lit ? 1 : 0.75}
                    strokeDasharray={isOff ? "4 4" : undefined}
                    filter={lit ? `url(#${gid}-shadow)` : undefined}
                  />
                  <text y={4.6} textAnchor="middle" fontSize={LEAF_FS} className="font-serif">
                    {isOff ? (
                      <tspan fill="var(--muted)" textDecoration="line-through">{l.shown}</tspan>
                    ) : morphParts ? (
                      morphParts.map((p, idx) => (
                        <tspan key={idx} fill={MORPH_COLOR[p.k]} fontWeight={p.k === "root" ? 600 : 400}>{p.t}</tspan>
                      ))
                    ) : (
                      <tspan fill={st.ink} fontWeight={b.key === "eq" ? 600 : 400}>{l.shown}</tspan>
                    )}
                    {l.count && (
                      <tspan dx={7} fontSize={11} className="font-sans" fill="var(--muted)">{l.count}</tspan>
                    )}
                  </text>
                </motion.g>
              </g>
            );
          });
          if (b.more > 0) {
            leaves.push(
              <text key={`more-${b.key}`} x={b.moreAt.x} y={b.moreAt.y} textAnchor="middle" fontSize={11}
                fill="var(--muted)" className="pointer-events-none">
                {`+${fmt(b.more)} nas listas`}
              </text>,
            );
          }
          return leaves;
        })}

        {/* 4. O centro: o radical dissecado (1 palavra) ou a locução */}
        <g className="pointer-events-none">
          <AnimatePresence>
            {pulse && [0, 1.1].map((d) => (
              <motion.circle key={`pulse-${d}`} r={SUN} fill="none" stroke="var(--tone-clay-fg)" strokeWidth={1.4}
                style={{ transformBox: "fill-box", transformOrigin: "center" }}
                initial={{ scale: 1, opacity: 0.5 }} animate={{ scale: 1.9, opacity: 0 }}
                exit={{ opacity: 0, transition: { duration: 0.4 } }}
                transition={{ duration: 2.2, delay: d, repeat: Infinity, ease: [0.16, 1, 0.3, 1] }} />
            ))}
          </AnimatePresence>
          {busy && (
            <motion.circle r={SUN + 9} fill="none" stroke="var(--tone-clay-fg)" strokeWidth={2} strokeLinecap="round"
              strokeDasharray={`${(SUN + 9) * 1.1} ${(SUN + 9) * 5.2}`} strokeOpacity={0.65}
              style={{ transformBox: "fill-box", transformOrigin: "center" }}
              animate={reduce ? undefined : { rotate: 360 }}
              transition={{ duration: 2.6, repeat: Infinity, ease: "linear" }} />
          )}
          <circle r={SUN + 7} fill="none" stroke="var(--tone-clay-fg)" strokeOpacity={0.2} strokeWidth={1} />
          <circle r={SUN} fill={`url(#${gid}-center)`} stroke="var(--tone-clay-fg)" strokeOpacity={0.65} strokeWidth={1.5}
            filter={`url(#${gid}-shadow)`} />
          <text y={isCompound ? -SUN / 2 + 2 : -22} textAnchor="middle" fontSize={9} fontWeight={700} letterSpacing="0.12em"
            fill="var(--tone-clay-fg)">
            {isCompound ? "LOCUÇÃO" : "RADICAL"}
          </text>
          <text textAnchor="middle" className="fill-ink font-serif" fontSize={isCompound ? 14 : 20} fontWeight={600}>
            {centerLines.map((ln, i) => (
              <tspan key={i} x={0} y={(isCompound ? 6 : 5) + (i - (centerLines.length - 1) / 2) * 16}>
                {clipLabel(ln, 15)}
              </tspan>
            ))}
          </text>
          {anatomy && anatomy.length > 1 && (
            <text y={27} textAnchor="middle" fontSize={11.5} className="font-serif">
              {anatomy.map((p, idx) => (
                <tspan key={idx} fill={MORPH_COLOR[p.k]} fontWeight={p.k === "root" ? 600 : 400}>
                  {idx > 0 ? `·${p.t}` : p.t}
                </tspan>
              ))}
            </text>
          )}
          <AnimatePresence>
            {busy && (
              <motion.text key="busy" y={SUN + 34} textAnchor="middle" fontSize={12} fill="var(--tone-clay-fg)"
                className="font-medium" initial={reduce ? false : { opacity: 0 }}
                animate={reduce ? { opacity: 0.85 } : { opacity: [0.5, 1, 0.5] }}
                exit={{ opacity: 0, transition: { duration: 0.3 } }}
                transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}>
                {loading ? "montando a anatomia…" : "buscando sinônimos e família…"}
              </motion.text>
            )}
          </AnimatePresence>
        </g>
      </svg>
      <div className="mt-1.5 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 px-2 text-[11px] text-muted">
        {legend && (
          <span className="flex items-center gap-1.5">
            <span style={{ color: MORPH_COLOR.pre }}>prefixo</span>·
            <span className="font-semibold" style={{ color: MORPH_COLOR.root }}>radical</span>·
            <span style={{ color: MORPH_COLOR.suf }}>sufixo</span>
          </span>
        )}
        <span className="flex items-center gap-1.5">
          <svg width="26" height="8" aria-hidden><path d="M1 4 H25" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" /></svg>
          fio mais grosso, mais parágrafos
        </span>
        {interactive && onToggle && (
          <span className="flex items-center gap-1.5">
            <svg width="26" height="8" aria-hidden><path d="M1 4 H25" stroke="currentColor" strokeWidth="1.3" strokeDasharray="4 4" /></svg>
            fora da busca (clique para pôr ou tirar)
          </span>
        )}
      </div>
    </div>
  );
}
