/** Porteira em órbitas: um diagrama só (1.4.161), que se abre em três passos — Termo literal (o termo e as flexões,
 *  em cinza), Família Léxica (+ derivados do mesmo radical: prefixados, sufixados e compostos, em verde) e Campo
 *  Semântico (+ sinônimos e equivalentes de mesmo sentido, inclusive de outros radicais, em lilás).
 *  Tocar numa pastilha inclui ou retira a palavra da busca.
 *  O passo se escolhe no seletor (ou nas setas), e Enter começa a pesquisa. */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Loader2 } from "lucide-react";
import { createContext, useContext, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { fold, fmt } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import { InfoTip, cx } from "../ui";

/** O que a pesquisa estuda (1.5.038, ADR 0003: a chave da tela de resumo): só o termo (o núcleo) ou a ideia (os
 *  três anéis). Antes, três passos; a Família sem os sinônimos é tirar o anel dos sinônimos. */
export type Step = "literal" | "amplo";
/** `variants` (1.5.000): as flexões que vão à busca junto (decantada, decantados); `note`: a origem dita na dica
 *  (pelo radical, outro sentido no corpus…). */
export interface OrbWord {
  form: string;
  docs?: number;
  layer: "infl" | "fam" | "syn";
  origin: string;
  variants?: string[];
  note?: string;
  isHead?: boolean;
}

/** A origem da palavra, como a dica a diz (a IA, o radical e o sentido conferido dele). */
export function originNote(w: OrbWord): string {
  if (w.note) return ` · ${w.note}`;
  if (w.origin === "sinonimia") return " · seção de sinonímia do corpus";
  if (w.origin === "relacionada") return " · expressão relacionada, não sinônimo";
  return w.origin === "ia" ? " · sugerido pela IA" : "";
}

/** Quantas palavras cabem em cada anel sem se encostarem; na Família, `CAP.fam` coincide com `FAMILY_MAX` no backend. */
const CAP = { infl: 8, fam: 12, syn: 14 } as const;
const LAYER_PT = { infl: "flexão", fam: "família", syn: "sinônimo" } as const;
// raios: 3 anéis clássicos e modo enxuto de 2 camadas semânticas (Mesmo Conceito + Família/Derivações)
const R = { term: 54, infl: 126, fam: 208, syn: 288 };
const MID = { infl: (R.term + R.infl) / 2 + 2, fam: (R.infl + R.fam) / 2, syn: (R.fam + R.syn) / 2 };
const R2 = { term: 56, infl: 168, fam: 284 };
const MID2 = { infl: (R2.term + R2.infl) / 2 + 2, fam: (R2.infl + R2.fam) / 2 };

/** A forma traz ruído quando aparece em muito mais documentos que o termo: ao menos NOISE_RATIO vezes e NOISE_MIN. */
const NOISE_RATIO = 5;
const NOISE_MIN = 300;
export const isNoisy = (docs?: number, termDocs?: number) =>
  termDocs != null && (docs ?? 0) >= Math.max(NOISE_MIN, NOISE_RATIO * Math.max(termDocs, 1));

type Placed = { w: OrbWord; x: number; y: number; size: number };
const HALF = { w: 336, h: 310 }; // metade do viewBox da ideia (as pastilhas ficam dentro dele)
const CHAR = 0.54; // largura média de um caractere, em fração do corpo da letra

/** As palavras de todos os anéis, de dentro para fora, sem se encostarem: cada uma busca, a partir do ângulo que a
 *  distribuição uniforme lhe dá, o ângulo livre mais próximo (de 8 em 8 graus, também um pouco para dentro ou para
 *  fora na faixa do anel); as mais longas escolhem primeiro e preferem o topo e a base, onde há largura.
 *  `pad`: a folga da pastilha em volta do texto (0 na miniatura, que só tem o texto). */
function layout(rings: [OrbWord[], number, number][], max: number, half = HALF, skip = false, pad = 0,
  size = (docs: number) => 12.5 + 5 * Math.sqrt(docs / (max || 1)), hole = 0): Placed[] {
  const out: Placed[] = [];
  // `hole`: o disco do centro (o termo) também ocupa lugar: um quadrado inscrito nele e uma cruz que cobre as bordas
  const boxes: { x0: number; x1: number; y0: number; y1: number }[] = hole ? [
    { x0: -hole * 0.72, x1: hole * 0.72, y0: -hole * 0.72, y1: hole * 0.72 },
    { x0: -hole, x1: hole, y0: -hole * 0.38, y1: hole * 0.38 },
    { x0: -hole * 0.38, x1: hole * 0.38, y0: -hole, y1: hole },
  ] : [];
  const box = (x: number, y: number, len: number, sz: number) => {
    const hw = (len * sz * CHAR) / 2 + 3 + pad;
    return { x0: x - hw, x1: x + hw, y0: y - sz * 0.8 - 2 - pad / 2, y1: y + sz * 0.35 + 2 + pad / 2 };
  };
  const free = (b: (typeof boxes)[number]) =>
    b.x0 >= -half.w && b.x1 <= half.w && b.y0 >= -half.h && b.y1 <= half.h &&
    boxes.every((o) => b.x1 < o.x0 || b.x0 > o.x1 || b.y1 < o.y0 || b.y0 > o.y1);
  for (const [words, radius, band] of rings) {
    const n = words.length;
    const ideal = Array.from({ length: n }, (_, i) => -90 + (i * 360) / n);
    const byRoom = [...ideal].sort((a, b) => Math.abs(Math.cos((a * Math.PI) / 180)) - Math.abs(Math.cos((b * Math.PI) / 180)));
    [...words].sort((a, b) => b.form.length - a.form.length).forEach((w, i) => {
      const sz = size(w.docs ?? 0);
      let best: Placed | null = null;
      outer: for (let step = 0; step <= 22; step++) {
        for (const sign of step ? [1, -1] : [1]) {
          for (const dr of [0, -band, band]) {
            const a = ((byRoom[i] + sign * step * 8) * Math.PI) / 180;
            const x = Math.cos(a) * (radius + dr);
            const y = Math.sin(a) * (radius + dr) + sz / 3;
            const b = box(x, y, w.form.length, sz);
            if (free(b)) { best = { w, x, y, size: sz }; boxes.push(b); break outer; }
          }
        }
      }
      if (!best && skip) return; // sem lugar livre: fica só na lista
      if (!best) {
        const a = (byRoom[i] * Math.PI) / 180;
        best = { w, x: Math.cos(a) * radius, y: Math.sin(a) * radius + sz / 3, size: sz };
        boxes.push(box(best.x, best.y, w.form.length, sz));
      }
      out.push(best);
    });
  }
  return out;
}

const Bar = ({ children }: { children: ReactNode }) => (
  <div className="mt-2 flex h-6 w-full items-center justify-center gap-2.5" aria-live="polite">{children}</div>
);
const Num = ({ children, title }: { children: ReactNode; title?: string }) => (
  <span title={title} className="text-[14px] font-medium text-ink tabular-nums">{children}<span className="ml-1 text-[12px] font-normal text-muted">¶</span></span>
);

const INK = { infl: "var(--orb-infl)", fam: "var(--orb-fam-ink)", syn: "var(--orb-syn-ink)" } as const;
const EDGE = { infl: "var(--orb-infl-ring)", fam: "var(--orb-fam)", syn: "var(--orb-syn)" } as const;

/** A pastilha fica na mesma posição ao entrar ou sair da busca. */
function Word({ p, off, onToggle, lit, onHover }: {
  p: Placed; off: boolean; onToggle: () => void; lit?: boolean; onHover?: (f: string | null) => void;
}) {
  const reduce = useReducedMotion();
  const key = (e: KeyboardEvent) => {
    if (e.key === " " || e.key === "Enter") { e.preventDefault(); e.stopPropagation(); onToggle(); }
  };
  const tw = formLabel(p.w.form).length * p.size * CHAR;
  const h = p.size + 9;
  const ia = p.w.origin === "ia" || p.w.origin.startsWith("radical-");  // a IA e o radical não conferido: tracejados
  return (
    <motion.g role="checkbox" aria-checked={!off} tabIndex={0} onKeyDown={key}
      aria-label={`${formLabel(p.w.form)}, ${LAYER_PT[p.w.layer]}${originNote(p.w).replace(" · ", ", ")}, ${off ? "fora da busca" : "na busca"}`}
      onClick={(e) => { e.stopPropagation(); onToggle(); }}
      onMouseEnter={() => onHover?.(p.w.form)} onMouseLeave={() => onHover?.(null)}
      onFocus={() => onHover?.(p.w.form)} onBlur={() => onHover?.(null)}
      initial={false} animate={{ opacity: off && !lit ? 0.78 : 1 }}
      transition={{ duration: reduce ? 0 : 0.18 }}
      className="orb-word cursor-pointer outline-none">
      <title>{`${formLabel(p.w.form)} · ${LAYER_PT[p.w.layer]}${originNote(p.w)} · toque para ${off ? "pôr" : "tirar"}`}</title>
      <rect className="orb-pill" x={p.x - tw / 2 - 7} y={p.y - p.size * 0.78 - 4.5} width={tw + 14} height={h} rx={h / 2}
        fill={off ? "transparent" : lit ? `color-mix(in srgb, ${EDGE[p.w.layer]} 16%, var(--surface))` : "var(--surface)"}
        stroke={off ? "var(--line-strong)" : EDGE[p.w.layer]}
        strokeWidth={lit ? 1.6 : off ? 0.9 : 1} strokeOpacity={off ? 1 : lit ? 1 : 0.7} strokeDasharray={off || ia ? "3 3" : undefined} />
      <text x={p.x} y={p.y} textAnchor="middle" fill={off ? "var(--muted)" : INK[p.w.layer]} fontSize={p.size}
        textDecoration={off ? "line-through" : undefined}>
        {formLabel(p.w.form)}
      </text>
    </motion.g>
  );
}

/** O centro: o termo num disco, com uma sombra leve e o anel fino das flexões em volta. */
function Sun({ term, r, gid }: { term: string; r: number; gid: string }) {
  const tWords = term.split(/\s+/);
  const tLines = tWords.length > 1 && term.length > 10
    ? [tWords.slice(0, Math.ceil(tWords.length / 2)).join(" "), tWords.slice(Math.ceil(tWords.length / 2)).join(" ")]
    : [term];
  const tSize = Math.min(18, (2 * r - 14) / (Math.max(...tLines.map((l) => l.length)) * 0.52));
  return (
    <g>
      <circle r={r + 7} fill="none" stroke="var(--orb-infl)" strokeWidth={1} strokeOpacity={0.18} />
      <circle r={r} fill={`url(#${gid}-sun)`} stroke="var(--orb-infl)" strokeOpacity={0.55} strokeWidth={1}
        filter={`url(#${gid}-shadow)`} />
      <text textAnchor="middle" className="fill-ink font-serif" fontSize={tSize}>
        {tLines.map((l, i) => <tspan key={i} x={0} y={tSize * 0.35 + (i - (tLines.length - 1) / 2) * tSize * 1.1}>{l}</tspan>)}
      </text>
    </g>
  );
}

/** Os degradês e a sombra do diagrama. */
function Defs({ gid }: { gid: string }) {
  return (
    <defs>
      <radialGradient id={`${gid}-sun`} cx="0.38" cy="0.32" r="0.8">
        <stop offset="0" stopColor="var(--surface)" />
        <stop offset="1" stopColor="var(--orb-sun-edge)" />
      </radialGradient>
      <radialGradient id={`${gid}-fam`} gradientUnits="userSpaceOnUse" cx={0} cy={0} r={R.fam}>
        <stop offset={R.infl / R.fam} stopColor="var(--orb-fam-fill)" stopOpacity={0.15} />
        <stop offset={0.97} stopColor="var(--orb-fam-fill)" stopOpacity={1} />
        <stop offset={1} stopColor="var(--orb-fam-fill)" stopOpacity={0.6} />
      </radialGradient>
      <radialGradient id={`${gid}-syn`} gradientUnits="userSpaceOnUse" cx={0} cy={0} r={R.syn}>
        <stop offset={R.fam / R.syn} stopColor="var(--orb-syn-fill)" stopOpacity={0} />
        <stop offset={1} stopColor="var(--orb-syn-fill)" stopOpacity={0.9} />
      </radialGradient>
      <filter id={`${gid}-shadow`} x="-50%" y="-50%" width="200%" height="200%">
        <feDropShadow dx="0" dy="3" stdDeviation="5" floodColor="var(--orb-shadow)" floodOpacity="1" />
      </filter>
      <filter id={`${gid}-glow`} x="-60%" y="-60%" width="220%" height="220%">
        <feGaussianBlur stdDeviation="2.4" result="blur" />
        <feMerge>
          <feMergeNode in="blur" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
    </defs>
  );
}

function arcPath(r: number, a0: number, a1: number): string {
  const rad = (d: number) => (d * Math.PI) / 180;
  const x0 = +(Math.cos(rad(a0)) * r).toFixed(2);
  const y0 = +(Math.sin(rad(a0)) * r).toFixed(2);
  const x1 = +(Math.cos(rad(a1)) * r).toFixed(2);
  const y1 = +(Math.sin(rad(a1)) * r).toFixed(2);
  return `M ${x0} ${y0} A ${r} ${r} 0 0 ${a1 > a0 ? 1 : 0} ${x1} ${y1}`;
}

const GHOST_ANGLES: Record<Layer, number[]> = {
  infl: [-140, -35, 45, 145],
  fam: [-155, -70, 15, 110],
  syn: [-130, -55, 25, 95, 165],
};

/** Animação orbital exibida apenas enquanto os anéis estão sendo montados/buscados; some ao concluir. */
function OrbitBuildTrack({ gid, layer, r, mid, dur, dir, showGhosts, reduce }: {
  gid: string; layer: Layer; r: number; mid: number; dur: number; dir: 1 | -1; showGhosts: boolean; reduce: boolean | null;
}) {
  const edge = EDGE[layer];
  const segments: [number, number, number, number][] = dir === 1
    ? [[-98, -42, 0.22, 1.3], [-44, -15, 0.52, 1.7], [-17, 0, 0.92, 2.2]]
    : [[98, 42, 0.22, 1.3], [44, 15, 0.52, 1.7], [17, 0, 0.92, 2.2]];
  return (
    <motion.g
      className="pointer-events-none"
      initial={reduce ? false : { opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0, transition: { duration: 0.45, ease: "easeOut" } }}
      transition={{ duration: 0.35 }}
    >
      {/* Trilho guia pulsante */}
      <motion.circle
        cx={0} cy={0} r={r} fill="none" stroke={edge} strokeWidth={1} strokeDasharray="3 6"
        animate={reduce ? undefined : { strokeOpacity: [0.16, 0.4, 0.16] }}
        transition={{ duration: 2.2, repeat: Infinity, ease: "easeInOut" }}
      />
      {/* Cauda luminosa + satélite em órbita harmônica ao redor de (0, 0) */}
      <motion.g
        style={{ transformBox: "fill-box", transformOrigin: "center" }}
        animate={reduce ? undefined : { rotate: dir * 360 }}
        transition={{ duration: dur, repeat: Infinity, ease: "linear" }}
      >
        <circle cx={0} cy={0} r={r + 8} fill="none" stroke="none" />
        {segments.map(([a0, a1, op, sw], idx) => (
          <path key={idx} d={arcPath(r, a0, a1)} fill="none" stroke={edge} strokeOpacity={op} strokeWidth={sw} strokeLinecap="round" />
        ))}
        <circle cx={r} cy={0} r={7.5} fill={edge} fillOpacity={0.22} />
        <circle cx={r} cy={0} r={2.9} fill="var(--surface)" stroke={edge} strokeWidth={1.8} filter={`url(#${gid}-glow)`} />
        <circle cx={-r} cy={0} r={1.8} fill={edge} fillOpacity={0.55} />
      </motion.g>
      {/* Silhuetas fantasma suaves enquanto as palavras do anel ainda não chegaram */}
      {showGhosts && GHOST_ANGLES[layer].map((deg, idx) => {
        const a = (deg * Math.PI) / 180;
        const w = layer === "syn" ? 64 : 54;
        const h = 18;
        return (
          <motion.rect
            key={deg}
            x={Math.cos(a) * mid - w / 2}
            y={Math.sin(a) * mid - h / 2}
            width={w}
            height={h}
            rx={h / 2}
            fill="var(--surface)"
            stroke={edge}
            strokeWidth={0.9}
            strokeDasharray="3 3"
            animate={reduce ? { opacity: 0.28 } : { opacity: [0.12, 0.42, 0.12] }}
            transition={{ duration: 1.8, delay: idx * 0.28, repeat: Infinity, ease: "easeInOut" }}
          />
        );
      })}
    </motion.g>
  );
}

export type Layer = OrbWord["layer"];
/** O «Cancelar» da moldura da porteira (PorteiraShell), que vai para a barra de ação das órbitas. */
export const PorteiraCancel = createContext<(() => void) | null>(null);
type RingState = "all" | "some" | "none";

const RING_PT = {
  infl: "Flexões e variantes",
  fam: "Família Léxica — mesmo radical",
  syn: "Campo Semântico — outros radicais",
} as const;
const RING_HINT = {
  infl: "somam por OU com o termo na busca",
  fam: "prefixados, sufixados e compostos · apoio no funil",
  syn: "sinônimos e equivalentes de mesmo sentido · apoio no funil",
} as const;
const DOT = {
  infl: "border border-[var(--orb-infl)]",
  fam: "bg-[var(--orb-fam)]",
  syn: "border border-dotted border-[var(--orb-syn)]",
} as const;

/** Uma faixa do anel, só para o clique (tira ou põe o anel inteiro): a coroa entre dois raios. */
function Band({ r0, r1, label, state, onClick }: { r0: number; r1: number; label: string; state: RingState; onClick: (e: React.MouseEvent) => void }) {
  const ring = (r: number) => `M ${r} 0 A ${r} ${r} 0 1 0 ${-r} 0 A ${r} ${r} 0 1 0 ${r} 0 Z`;
  return (
    <path d={`${ring(r1)} ${ring(r0)}`} fillRule="evenodd" fill="transparent" className="orb-band cursor-pointer" onClick={onClick}>
      <title>{`${label}: toque para ${state === "all" ? "tirar" : "pôr"} o anel inteiro`}</title>
    </path>
  );
}

/** A lista completa de um anel, abaixo da figura: o cabeçalho liga e desliga o anel; cada palavra, só ela. */
function RingList({ layer, words, off, onToggle, onRing, state, note, overCap, cap, onFocusHead, volumeMax }: {
  layer: Layer; words: OrbWord[]; off: Set<string>; onToggle: (f: string) => void; onRing: (l: Layer) => void; state: RingState; note?: string;
  overCap?: Set<string>; cap?: number; onFocusHead?: (form: string) => void; volumeMax?: number;
}) {
  if (!words.length) return null;
  const n = words.filter((w) => !off.has(fold(w.form))).length;
  return (
    <section className="min-w-0" aria-label={RING_PT[layer]} onClick={(e) => e.stopPropagation()}>
      <button type="button" onClick={() => onRing(layer)} role="checkbox" aria-checked={state === "all" ? true : state === "none" ? false : "mixed"}
        className="flex w-full items-start gap-2 rounded-lg px-1.5 py-1 text-left hover:bg-surface">
        <span className={cx("mt-[3px] grid size-4 shrink-0 place-items-center rounded border transition-colors",
          state === "none" ? "border-line-strong" : "border-transparent bg-ink text-paper")} aria-hidden>
          {state === "all" && <svg viewBox="0 0 12 12" className="size-3"><path d="M2.5 6.2l2.3 2.3 4.7-5" fill="none" stroke="currentColor" strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round" /></svg>}
          {state === "some" && <span className="h-[1.5px] w-2 rounded bg-paper" />}
        </span>
        <span className="min-w-0">
          <span className="block text-[13px] leading-snug font-semibold text-ink">
            <span className={cx("mr-1.5 inline-block size-2.5 rounded-full align-[-1px]", DOT[layer])} />{RING_PT[layer]}
            <span className="ml-1.5 font-normal whitespace-nowrap text-muted tabular-nums">{n}/{words.length}</span>
          </span>
          <span className="block text-[11.5px] leading-snug text-muted">{RING_HINT[layer]}{note ? ` · ${note}` : ""}</span>
        </span>
      </button>
      <ul className={cx("mt-1 flex gap-1.5 px-1", volumeMax == null ? "flex-wrap" : "flex-col")}>
        {words.map((w) => {
          const k = fold(w.form);
          const isOff = off.has(k);
          const capped = !isOff && !!overCap?.has(k);
          const canFocus = layer === "fam" && !!w.isHead && !!onFocusHead;
          const label = formLabel(w.form);
          return (
            <li key={w.form} className={cx("min-w-0", volumeMax == null ? "inline-flex items-center gap-0.5" : "space-y-1.5 pb-2")}>
              <div className="flex min-w-0 flex-wrap items-center gap-0.5">
                <button type="button" onClick={() => onToggle(w.form)} aria-pressed={!isOff}
                  title={`${label}${originNote(w)} · ${w.docs == null ? "contagem indisponível" : `${fmt(w.docs)} parágrafos`}${capped ? ` · além do teto de ${cap ?? CAP.fam} formas lidas no funil (desmarque uma acima para incluir)` : ""} · toque para ${isOff ? "pôr" : "tirar"}`}
                  className={cx("min-w-0 max-w-full rounded-full border px-2.5 py-[3px] text-left text-[12.5px] leading-tight wrap-anywhere motion-safe:transition-colors",
                    isOff ? "border-line bg-paper text-ink-soft" : "bg-surface",
                    !isOff && (w.origin === "ia" || w.origin.startsWith("radical-")) && "border-dashed")}
                  style={isOff ? undefined : { color: INK[layer], borderColor: `color-mix(in srgb, ${EDGE[layer]} ${capped ? "30%" : "55%"}, transparent)` }}>
                  {label}
                  <span className="ml-1 text-[11px] text-muted tabular-nums">{w.docs == null ? "—" : fmt(w.docs)}</span>
                  {isOff && <span className="ml-1 text-[10px] text-muted">· fora da busca</span>}
                  {capped && <span className="ml-1 text-[10px] text-muted">· fora do teto</span>}
                </button>
                {canFocus && (
                  <button type="button" onClick={() => onFocusHead(label)}
                    title={`Estudar «${label}» como conceito principal`}
                    className="rounded-full border border-line px-1.5 py-[3px] text-[10.5px] leading-tight text-muted transition hover:border-ink hover:text-ink">
                    focar
                  </button>
                )}
              </div>
              {volumeMax != null && <VolumeBar docs={w.docs} max={volumeMax} color={isOff || capped ? "var(--muted)" : EDGE[layer]} />}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function VolumeBar({ docs, max, color }: { docs?: number; max: number; color: string }) {
  return (
    <div aria-hidden className="h-1.5 w-full overflow-hidden rounded-full bg-line/60">
      {docs != null && <div className="h-full rounded-full" style={{ backgroundColor: color, width: `${docs / max * 100}%` }} />}
    </div>
  );
}

/** Os anéis de cada escolha: só o termo (o termo e as flexões) ou a ideia (+ família e sinônimos). */
export const STEP_LAYERS: Record<Step, Layer[]> = { literal: ["infl"], amplo: ["infl", "fam", "syn"] };

/** Os parágrafos que a escolha busca, por camada (soma bruta das formas ativas; na Família, até o teto do funil). */
export function fieldTotals(words: OrbWord[], off: Set<string>, termDocs: number | undefined, step: Step, famCap: number) {
  const layers = STEP_LAYERS[step];
  const on = (w: OrbWord) => !off.has(fold(w.form));
  const sum = (l: Layer) => !layers.includes(l) ? 0
    : words.filter((w) => w.layer === l && on(w)).slice(0, l === "fam" ? famCap : undefined).reduce((n, w) => n + (w.docs ?? 0), 0);
  const lit = (termDocs ?? 0) + sum("infl");
  const fam = sum("fam");
  const syn = sum("syn");
  const all = lit + fam + syn;
  return { lit, fam, syn, all, approx: all > (termDocs ?? 0) ? "~" : "" };
}

/** A figura das órbitas: o termo no centro e os anéis (flexões, família, sinônimos), com as palavras tocáveis. Fica
 *  ao lado do resumo da porteira (1.5.040) e na vista completa. `hover`: a palavra realçada (o mouse nela ou na pílula
 *  do resumo), ligada ao centro por um fio de luz. */
export function OrbitFigure({ term, words, step, off, onToggle, onRing, loading, loadingFam, loadingSyn, famCap = CAP.fam,
  hover, onHover, semanticTwoRings = false, className }: {
  term: string; words: OrbWord[]; step: Step; off: Set<string>; onToggle: (form: string) => void; onRing?: (layer: Layer) => void;
  loading: boolean; loadingFam?: boolean; loadingSyn: boolean; famCap?: number;
  hover?: string | null; onHover?: (form: string | null) => void;
  /** Modo enxuto de 2 camadas semânticas: Anel 1 = Mesmo conceito (siglas + sinônimos), Anel 2 = Família e derivações. */
  semanticTwoRings?: boolean;
  className?: string;
}) {
  const reduce = useReducedMotion();
  const gid = useId().replace(/:/g, "");
  const layers: Layer[] = semanticTwoRings
    ? (step === "literal" ? ["infl"] : ["infl", "fam"])
    : STEP_LAYERS[step];
  const shows = (l: Layer) => layers.includes(l);
  const on = (w: OrbWord) => !off.has(fold(w.form));
  const by = (l: Layer) => words.filter((w) => w.layer === l);
  const state = (l: Layer): RingState => {
    const ws = by(l);
    const n = ws.filter(on).length;
    return !ws.length || n === ws.length ? "all" : n ? "some" : "none";
  };
  const rTerm = semanticTwoRings ? R2.term : R.term;
  const rInfl = semanticTwoRings ? R2.infl : R.infl;
  const rFam = semanticTwoRings ? R2.fam : R.fam;
  const shown = {
    infl: by("infl").slice(0, semanticTwoRings ? 14 : CAP.infl),
    fam: by("fam").slice(0, semanticTwoRings ? Math.max(famCap, 16) : famCap),
    syn: by("syn").slice(0, CAP.syn),
  };
  // de dentro para fora: o anel que aparece não mexe nas palavras dos de dentro; as que não cabem ficam nas listas
  const ringSpecs: [OrbWord[], number, number][] = semanticTwoRings
    ? [[shown.infl, MID2.infl, 22], [shown.fam, MID2.fam, 24]]
    : [[shown.infl, MID.infl, 10], [shown.fam, MID.fam, 18], [shown.syn, MID.syn, 18]];
  const placed = layout(
    ringSpecs.filter((_, i) => i < layers.length),
    1, HALF, true, 6, () => (semanticTwoRings ? 12.8 : 12), rTerm + 7,
  );
  // os anéis se abrem do centro para fora quando o passo os traz, e se recolhem a ele quando saem
  const ring = (r: number, i: number, props: React.SVGProps<SVGCircleElement>, faded = false) => (
    <motion.circle key={`ring-${r}`} cx={0} cy={0} r={r} {...(props as object)}
      style={{ transformBox: "fill-box", transformOrigin: "center" }}
      initial={reduce ? false : { opacity: 0, scale: 0.4 }} animate={{ opacity: faded ? 0.3 : 1, scale: 1 }}
      exit={reduce ? undefined : { opacity: 0, scale: 0.35, transition: { duration: 0.45, ease: [0.4, 0, 1, 1] } }}
      transition={{ duration: reduce ? 0 : 0.35, delay: reduce ? 0 : i * 0.06, ease: [0.22, 1, 0.36, 1] }} />
  );
  const band = (l: Layer) => (e: React.MouseEvent) => { e.stopPropagation(); onRing?.(l); };
  const buildingInfl = loading || (semanticTwoRings && loadingSyn);
  const buildingFam = shows("fam") && (loading || !!loadingFam || (semanticTwoRings && loadingSyn));
  const buildingSyn = !semanticTwoRings && shows("syn") && (loading || loadingSyn);
  const buildingAny = buildingInfl || buildingFam || buildingSyn;
  const buildLabel = loading
    ? "montando órbitas…"
    : semanticTwoRings && loadingSyn
      ? "buscando sinônimos e família…"
      : buildingSyn
        ? "buscando sinônimos…"
        : "ampliando família…";
  const labelY = buildingSyn ? -R.syn + 5 : buildingFam ? -rFam + 5 : -rInfl + 5;
  const labelInk = buildingSyn ? "var(--orb-syn-ink)" : buildingFam ? "var(--orb-fam-ink)" : "var(--orb-infl)";
  const lit = hover ? placed.find((p) => fold(p.w.form) === fold(hover)) : undefined;
  let ray: { sx: number; sy: number; ex: number; ey: number; c: string } | null = null;
  if (lit) {
    const ty = lit.y - lit.size / 3;
    const d = Math.hypot(lit.x, ty) || 1;
    ray = { sx: (lit.x / d) * (rTerm + 3), sy: (ty / d) * (rTerm + 3),
      ex: lit.x - (lit.x / d) * lit.size * 0.9, ey: ty - (ty / d) * lit.size * 0.9, c: EDGE[lit.w.layer] };
  }
  return (
    <svg viewBox={`${-HALF.w} ${-HALF.h} ${2 * HALF.w} ${2 * HALF.h}`} className={cx("h-auto w-full", className)} role="group"
      aria-label={step === "literal" ? "O termo e as flexões" : "O campo do termo"} onMouseLeave={() => onHover?.(null)}>
      <Defs gid={gid} />
      <AnimatePresence>
        {!semanticTwoRings && shows("syn") && (loadingSyn || by("syn").length > 0) && ring(R.syn, 1, { fill: `url(#${gid}-syn)`, stroke: "var(--orb-syn)", strokeWidth: 1.4, strokeOpacity: 0.75, strokeDasharray: "0.5 7", strokeLinecap: "round" }, state("syn") === "none")}
        {shows("fam") && (by("fam").length > 0 || (semanticTwoRings && loadingSyn)) && ring(rFam, 0, { fill: `url(#${gid}-fam)`, stroke: "var(--orb-fam)", strokeOpacity: 0.55, strokeWidth: 1.1 }, state("fam") === "none")}
      </AnimatePresence>
      {(by("infl").length > 0 || (semanticTwoRings && loadingSyn)) && <circle r={rInfl} fill="var(--surface)" stroke="var(--orb-infl-ring)" strokeWidth={1.1} opacity={state("infl") === "none" ? 0.4 : 1} />}
      {/* animação orbital apenas enquanto as camadas ativas estão sendo montadas/buscadas */}
      <AnimatePresence>
        {buildingAny && (
          <motion.g key="orb-building" data-orb-building="true" className="pointer-events-none"
            initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }}
            exit={{ opacity: 0, transition: { duration: 0.5, ease: "easeOut" } }}>
            {!reduce && [0, 1.2].map((d) => (
              <motion.circle key={d} cx={0} cy={0} r={rTerm} fill="none" stroke="var(--orb-infl)" strokeWidth={1.1}
                style={{ transformBox: "fill-box", transformOrigin: "center" }}
                initial={{ scale: 0.95, opacity: 0.48 }} animate={{ scale: 2.15, opacity: 0 }}
                transition={{ duration: 2.4, delay: d, repeat: Infinity, ease: [0.16, 1, 0.3, 1] }} />
            ))}
            {buildingInfl && <OrbitBuildTrack gid={gid} layer="infl" r={rInfl} mid={semanticTwoRings ? MID2.infl : MID.infl} dur={6.5} dir={1} showGhosts={by("infl").length === 0} reduce={reduce} />}
            {buildingFam && <OrbitBuildTrack gid={gid} layer="fam" r={rFam} mid={semanticTwoRings ? MID2.fam : MID.fam} dur={10.5} dir={-1} showGhosts={by("fam").length === 0} reduce={reduce} />}
            {buildingSyn && <OrbitBuildTrack gid={gid} layer="syn" r={R.syn} mid={MID.syn} dur={14.5} dir={1} showGhosts={by("syn").length === 0} reduce={reduce} />}
          </motion.g>
        )}
      </AnimatePresence>
      {!semanticTwoRings && onRing && shows("syn") && by("syn").length > 0 && <Band r0={R.fam} r1={R.syn} label={RING_PT.syn} state={state("syn")} onClick={band("syn")} />}
      {onRing && shows("fam") && by("fam").length > 0 && <Band r0={rInfl} r1={rFam} label={semanticTwoRings ? "Família e derivações" : RING_PT.fam} state={state("fam")} onClick={band("fam")} />}
      {onRing && by("infl").length > 0 && <Band r0={rTerm} r1={rInfl} label={semanticTwoRings ? "Mesmo conceito" : RING_PT.infl} state={state("infl")} onClick={band("infl")} />}
      {/* o fio de luz: do termo à palavra realçada */}
      <AnimatePresence>
        {ray && lit && (
          <motion.g key={lit.w.form} className="pointer-events-none" initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }}
            exit={{ opacity: 0, transition: { duration: reduce ? 0 : 0.15 } }}>
            <motion.line x1={ray.sx} y1={ray.sy} x2={ray.ex} y2={ray.ey} stroke={ray.c} strokeWidth={1.4} strokeLinecap="round"
              strokeOpacity={0.75} filter={`url(#${gid}-glow)`}
              initial={reduce ? false : { pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: reduce ? 0 : 0.2, ease: "easeOut" }} />
            <circle cx={ray.sx} cy={ray.sy} r={2.6} fill={ray.c} filter={`url(#${gid}-glow)`} />
          </motion.g>
        )}
      </AnimatePresence>
      <Sun term={term} r={rTerm} gid={gid} />
      {placed.map((p) => (
        <Word key={p.w.form} p={p} off={!on(p.w)} onToggle={() => onToggle(p.w.form)} lit={lit === p} onHover={onHover} />
      ))}
      <AnimatePresence>
        {buildingAny && (
          <motion.text key={buildLabel} x={0} y={labelY} textAnchor="middle" fontSize={11.5} fill={labelInk}
            className="pointer-events-none font-medium" initial={reduce ? false : { opacity: 0 }}
            animate={reduce ? { opacity: 0.85 } : { opacity: [0.55, 1, 0.55] }}
            exit={{ opacity: 0, transition: { duration: 0.3 } }}
            transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}>
            {buildLabel}
          </motion.text>
        )}
      </AnimatePresence>
    </svg>
  );
}

export function FieldOrbit({ term, words, termDocs, loadingFam, loadingSyn, loading, aiError, onRetryAi, onFocusHead, step, onConfirm, off, onToggle, onRing, above, cta, notes, familyMax }: {
  term: string;
  words: OrbWord[];
  termDocs?: number;
  loadingFam?: boolean;
  loadingSyn: boolean;
  loading: boolean;
  aiError?: string | null;
  onRetryAi?: () => void;
  onFocusHead?: (form: string) => void;
  step: Step;
  onConfirm: () => void;
  off: Set<string>;
  onToggle: (form: string) => void;
  /** Tira o anel inteiro, se todo ele está na busca; senão, põe o anel inteiro. */
  onRing: (layer: Layer) => void;
  /** Acima do seletor: «Você quis dizer…?» e a leitura da IA. */
  above?: ReactNode;
  /** O texto do botão (o padrão: «Estudar a ideia de «termo»» / «Estudar «termo»»). */
  cta?: string;
  /** Uma observação no cabeçalho da lista de um anel (o teto da Família, por exemplo). */
  notes?: Partial<Record<Layer, string>>;
  /** Teto configurável da camada Família no funil (padrão: CAP.fam = 12). */
  familyMax?: number;
}) {
  const famCap = Math.max(1, familyMax ?? CAP.fam);
  const [hover, setHover] = useState<string | null>(null);
  const [showVolume, setShowVolume] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const cancel = useContext(PorteiraCancel);
  const layers = STEP_LAYERS[step];
  const shows = (l: Layer) => layers.includes(l);
  const on = (w: OrbWord) => !off.has(fold(w.form));
  const by = (l: Layer) => words.filter((w) => w.layer === l);
  const state = (l: Layer): RingState => {
    const ws = by(l);
    const n = ws.filter(on).length;
    return !ws.length || n === ws.length ? "all" : n ? "some" : "none";
  };
  const visible = words.filter((w) => shows(w.layer));
  const volumeMax = Math.max(1, termDocs ?? 0, ...visible.map((w) => w.docs ?? 0));
  // as que a figura não mostra (além do teto de cada anel) ficam só nas listas
  const outside = Math.max(0, by("infl").length - CAP.infl) + (shows("fam") ? Math.max(0, by("fam").length - famCap) : 0)
    + (shows("syn") ? Math.max(0, by("syn").length - CAP.syn) : 0);
  const famAllOn = by("fam").filter(on);
  const famOverflow = Math.max(0, famAllOn.length - famCap);
  const famOverSet = new Set(famAllOn.slice(famCap).map((x) => fold(x.form)));
  const { lit, fam, syn, all, approx } = fieldTotals(words, off, termDocs, step, famCap);
  // 1.4.219: a forma muito mais frequente que o termo («consciência», em 2487 documentos, para «Paracérebro»,
  // em 186) traz sobretudo trechos que não falam do conceito: já inicia cortada e a porteira avisa caso queira habilitar
  const noisyAll = visible.filter((w) => w.layer !== "infl" && isNoisy(w.docs, termDocs));
  const noisy = noisyAll.filter(on);
  const noisyOff = noisyAll.filter((w) => !on(w));
  const w = (n: number) => `${all ? Math.max((n / all) * 100, n ? 2 : 0) : 0}%`;
  const onKey = (e: KeyboardEvent) => {
    if ((e.target as HTMLElement).closest("[role=checkbox], input, button")) return;
    if (e.key === "Enter") { e.preventDefault(); onConfirm(); }
  };
  const label = step === "literal" ? `Pesquisar o termo «${term}»` : `Pesquisar a ideia de «${term}»`;
  const stepGuide = step === "literal"
    ? `Só o termo: «${term}», as flexões e eventuais siglas.`
    : "A ideia: o termo, a Família Léxica (mesmo radical) e o Campo Semântico (sinônimos de outros radicais), como apoio no funil.";

  return (
    <div ref={root} onKeyDown={onKey} className="flex w-full flex-col items-center">
      {above}
      <div className="mt-1 flex max-w-2xl items-center justify-center gap-1.5 px-2 text-center text-[12px] text-muted">
        <p className="leading-snug">{stepGuide}</p>
        <InfoTip label="Os anéis do campo">
          <b>Flexões e variantes:</b> somam por OU com o termo na busca.<br />
          <b>Família Léxica:</b> palavras da <b>mesma raiz/radical</b> (prefixos, sufixos e compostos), como apoio no funil.<br />
          <b>Campo Semântico:</b> <b>sinônimos e expressões equivalentes de outros radicais</b>, como apoio no funil.
        </InfoTip>
      </div>

      <div className="mt-5 flex w-full flex-col items-center">
        <OrbitFigure term={term} words={words} step={step} off={off} onToggle={onToggle} onRing={onRing} loading={loading}
          loadingFam={loadingFam} loadingSyn={loadingSyn} famCap={famCap} hover={hover} onHover={setHover} className="max-w-[700px]" />
        {/* quanto a escolha busca: a barra em camadas */}
        <Bar>
          <span className="flex h-1.5 w-[min(220px,50vw)] gap-[2px] rounded-full bg-line/60">
            {([["--orb-infl", lit], ["--orb-fam", fam], ["--orb-syn", syn]] as const).map(([c, n]) => (
              <span key={c} className="h-full rounded-full transition-[width] duration-500" style={{ width: w(n), background: `var(${c})` }} />
            ))}
          </span>
          <Num title={all > (termDocs ?? 0) ? "Soma bruta das formas ativas (parágrafos que trazem mais de uma forma contam em cada uma)" : undefined}>
            {loading ? "…" : `${approx}${fmt(all)}`}
          </Num>
          {shows("syn") && loadingSyn && <Loader2 size={12} className="animate-spin text-[var(--orb-syn)]" aria-label="Sinônimos a caminho" />}
        </Bar>
        <p className="mt-2 text-center text-[12px] text-muted">
          Toque numa palavra para tirá-la ou num anel para tirar o anel inteiro · contorno tracejado: sugerido pela IA
          {outside > 0 && ` · ${outside} ${outside === 1 ? "forma só" : "formas só"} nas listas`}
          {shows("fam") && famOverflow > 0 && ` · +${famOverflow} além do teto de ${famCap} na Família (não entram no funil)`}
        </p>
        {aiError && (
          <div role="status" className="mt-2.5 flex flex-wrap items-center justify-center gap-2 rounded-xl border border-line bg-paper px-3.5 py-2 text-[12px] text-muted">
            <span>{aiError}</span>
            {onRetryAi && (
              <button type="button" onClick={onRetryAi}
                className="font-medium text-ink underline decoration-[var(--line-strong)] underline-offset-2 hover:decoration-ink">
                Tentar novamente
              </button>
            )}
          </div>
        )}
        {!loading && noisy.length > 0 && (
          <div role="note" className="mt-3 w-full max-w-2xl rounded-xl border px-4 py-3 text-left text-[13px] leading-relaxed"
            style={{ borderColor: "var(--tone-amber-bd)", background: "var(--tone-amber-bg)", color: "var(--tone-amber-fg)" }}>
            <p>
              <b className="font-medium">Possível ruído:</b>{" "}
              {noisy.map((w, i) => <span key={w.form}>{i ? ", " : ""}«{formLabel(w.form)}» ({fmt(w.docs ?? 0)} parágrafos)</span>)}
              {" "}{noisy.length === 1 ? "é muito mais frequente" : "são muito mais frequentes"} que «{term}» ({fmt(termDocs ?? 0)}).
              {" "}A busca traria sobretudo trechos que não falam do conceito, e os cards perderiam o foco.
            </p>
            <p className="mt-1.5">Sugestão: tire {noisy.length === 1 ? "essa forma" : "essas formas"} da busca.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" onClick={() => noisy.forEach((w) => onToggle(w.form))}
                className="rounded-full border px-3 py-1 text-[12.5px] hover:opacity-80" style={{ borderColor: "var(--tone-amber-bd)" }}>
                Tirar {noisy.length === 1 ? `«${formLabel(noisy[0].form)}»` : `as ${noisy.length} formas`}
              </button>
            </div>
          </div>
        )}
        {!loading && noisy.length === 0 && noisyOff.length > 0 && (
          <div role="note" className="mt-3 w-full max-w-2xl rounded-xl border px-4 py-3 text-left text-[13px] leading-relaxed"
            style={{ borderColor: "var(--tone-amber-bd)", background: "var(--tone-amber-bg)", color: "var(--tone-amber-fg)" }}>
            <p>
              <b className="font-medium">Possível ruído (já cortado da busca):</b>{" "}
              {noisyOff.map((w, i) => <span key={w.form}>{i ? ", " : ""}«{formLabel(w.form)}» ({fmt(w.docs ?? 0)} parágrafos)</span>)}
              {" "}{noisyOff.length === 1 ? "é muito mais frequente" : "são muito mais frequentes"} que «{term}» ({fmt(termDocs ?? 0)}).
              {" "}Deixamos {noisyOff.length === 1 ? "essa forma" : "essas formas"} fora da busca para preservar o foco dos cards.
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" onClick={() => noisyOff.forEach((w) => onToggle(w.form))}
                className="rounded-full border px-3 py-1 text-[12.5px] hover:opacity-80" style={{ borderColor: "var(--tone-amber-bd)" }}>
                Habilitar {noisyOff.length === 1 ? `«${formLabel(noisyOff[0].form)}»` : `as ${noisyOff.length} formas`}
              </button>
            </div>
          </div>
        )}
        {(() => {
          const listLayers = layers.filter((l) => by(l).length > 0);
          return listLayers.length > 0 && (
            <div className="mt-5 w-full border-t border-line pt-4 text-left">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[13px] font-semibold text-ink">Termos por anel</h2>
                <button type="button" aria-pressed={showVolume} onClick={() => setShowVolume((value) => !value)}
                  className={cx("rounded-full border px-3 py-1.5 text-[12px] font-medium hover:border-line-strong",
                    showVolume ? "border-ink bg-ink text-paper" : "border-line bg-surface text-ink")}>
                  Comparar contagens
                </button>
              </div>
              {showVolume && (
                <div className="mb-4 max-w-sm space-y-1.5 px-1">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-[12px] text-ink-soft">
                    <span className="min-w-0 wrap-anywhere font-medium">{term} · termo principal</span>
                    <span className="tabular-nums">{termDocs == null ? "—" : fmt(termDocs)} parágrafos</span>
                  </div>
                  <VolumeBar docs={termDocs} max={volumeMax} color="var(--ink)" />
                  <p className="text-[11px] text-muted">Escala comum de 0 a {fmt(volumeMax)} parágrafos.</p>
                </div>
              )}
              <div className={cx("grid gap-x-5 gap-y-4", !showVolume && listLayers.length === 2 && "md:grid-cols-2", !showVolume && listLayers.length === 3 && "md:grid-cols-3", showVolume && "max-w-sm")}>
                {listLayers.map((l) => (
                  <RingList key={l} layer={l} words={by(l)} off={off} onToggle={onToggle} onRing={onRing} state={state(l)} note={notes?.[l]}
                    overCap={l === "fam" ? famOverSet : undefined} cap={l === "fam" ? famCap : undefined} onFocusHead={l === "fam" ? onFocusHead : undefined}
                    volumeMax={showVolume ? volumeMax : undefined} />
                ))}
              </div>
            </div>
          );
        })()}
      </div>

      {/* a barra de ação (1.4.161: só o botão, com o total, e o «Cancelar»); fixa no rodapé */}
      <div className="sticky bottom-3 z-10 mt-8 flex w-full max-w-5xl items-center justify-end gap-4 rounded-2xl border border-line bg-surface/95 px-4 py-2.5 shadow-[0_8px_24px_-12px_var(--orb-shadow)] backdrop-blur sm:px-5">
        {cancel && (
          <button type="button" onClick={cancel} className="text-[13px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
            Cancelar
          </button>
        )}
        <button type="button" onClick={onConfirm} title="Enter começa · Esc cancela"
          className="inline-flex min-w-0 grow items-baseline justify-center gap-2 rounded-full bg-ink px-6 py-2.5 text-[14px] font-medium text-paper transition hover:opacity-90 focus-visible:ring-2 focus-visible:ring-[var(--line-strong)] focus-visible:ring-offset-2 sm:grow-0">
          <span className="truncate">{cta ?? label}</span>
          <span className="shrink-0 text-[12.5px] font-normal tabular-nums opacity-85" aria-live="polite"
            title={approx ? "Soma aproximada: um parágrafo pode conter vários termos" : undefined}>· {loading ? "…" : `${approx ? "aprox. " : ""}${fmt(all)}`} ¶</span>
        </button>
      </div>
    </div>
  );
}
