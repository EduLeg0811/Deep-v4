/** Porteira em órbitas: um diagrama só (1.4.161), que se abre em três passos — Termo literal (o termo e as flexões,
 *  em cinza), Família Léxica (+ derivados do mesmo radical: prefixados, sufixados e compostos, em verde) e Campo
 *  Semântico (+ sinônimos e equivalentes de mesmo sentido, inclusive de outros radicais, em lilás). Cada palavra é uma
 *  pastilha do tamanho dos parágrafos dela (a de contorno tracejado veio da IA); tocar numa palavra a tira da busca.
 *  O passo se escolhe no seletor (ou nas setas), e Enter começa a pesquisa. */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Loader2 } from "lucide-react";
import { useEffect, createContext, useContext, useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { fold, fmt } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import { InfoTip, cx } from "../ui";

export type Scope = "literal" | "campo";
/** O passo da porteira: Termo literal, Família Léxica (mesmo radical, sem sinônimos) e Campo Semântico (com sinônimos). */
export type Step = "literal" | "campo" | "amplo";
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
  return w.origin === "ia" ? " · sugerido pela IA" : "";
}

/** Quantas palavras cabem em cada anel sem se encostarem; na Família, `CAP.fam` coincide com `FAMILY_MAX` no backend. */
export const CAP = { infl: 8, fam: 12, syn: 14 } as const;
const LAYER_PT = { infl: "flexão", fam: "família", syn: "sinônimo" } as const;
// raios: o termo, a faixa das flexões, a da família e a dos sinônimos (as pastilhas vão no meio de cada faixa)
const R = { term: 54, infl: 126, fam: 208, syn: 288 };
const MID = { infl: (R.term + R.infl) / 2 + 2, fam: (R.infl + R.fam) / 2, syn: (R.fam + R.syn) / 2 };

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

/** Uma palavra do campo: a pastilha (contorno na cor da camada; tracejado, se veio da IA) e o texto. */
function Word({ p, off, onToggle, delay }: { p: Placed; off: boolean; onToggle: () => void; delay: number }) {
  const reduce = useReducedMotion();
  const key = (e: KeyboardEvent) => {
    if (e.key === " " || e.key === "Enter") { e.preventDefault(); e.stopPropagation(); onToggle(); }
  };
  const tw = formLabel(p.w.form).length * p.size * CHAR;
  const h = p.size + 9;
  const ia = p.w.origin === "ia" || p.w.origin.startsWith("radical-");  // a IA e o radical não conferido: tracejados
  return (
    <motion.g role="checkbox" aria-checked={!off} tabIndex={0} onKeyDown={key}
      aria-label={`${formLabel(p.w.form)}, ${LAYER_PT[p.w.layer]}${originNote(p.w).replace(" · ", ", ")}${p.w.docs != null ? `, ${fmt(p.w.docs)} parágrafos` : ""}, ${off ? "fora da busca" : "na busca"}`}
      onClick={(e) => { e.stopPropagation(); onToggle(); }}
      initial={reduce ? false : { opacity: 0, scale: 0.88 }} animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.42, delay, ease: [0.22, 1, 0.36, 1] }}
      style={{ transformBox: "fill-box", transformOrigin: "center" }}
      className="orb-word cursor-pointer outline-none">
      <title>{`${formLabel(p.w.form)} · ${LAYER_PT[p.w.layer]}${originNote(p.w)}${p.w.docs != null ? ` · ${fmt(p.w.docs)} ¶` : ""} · toque para ${off ? "pôr" : "tirar"}`}</title>
      <rect className="orb-pill" x={p.x - tw / 2 - 7} y={p.y - p.size * 0.78 - 4.5} width={tw + 14} height={h} rx={h / 2}
        fill={off ? "transparent" : "var(--surface)"} stroke={off ? "var(--line-strong)" : EDGE[p.w.layer]}
        strokeWidth={off ? 0.9 : 1} strokeOpacity={off ? 1 : 0.7} strokeDasharray={off || ia ? "3 3" : undefined}
        style={{ transition: "fill .25s, stroke .25s" }} />
      <text x={p.x} y={p.y} textAnchor="middle" fill={off ? "var(--muted)" : INK[p.w.layer]} fontSize={p.size}
        style={{ opacity: off ? 0.55 : 1, textDecoration: off ? "line-through" : undefined, transition: "opacity .25s" }}>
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
      <circle r={r + 7} fill="none" stroke="var(--orb-infl)" strokeOpacity={0.18} strokeWidth={1} />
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
export type RingState = "all" | "some" | "none";

/** Decide o passo automático ao chegar cada camada: prioriza `pref` e cai para o anel disponível ao fim da busca. */
export function resolveDefaultStep({ pref, step, loading, loadingFam, loadingSyn, famLen, synLen }: {
  pref: Step; step: Step; loading: boolean; loadingFam?: boolean; loadingSyn: boolean; famLen: number; synLen: number;
}): Step | null {
  if (loading) return null;
  const campoOk = famLen > 0;
  const amploOk = !loadingSyn && synLen > 0;
  let next: Step | null = null;
  if (pref === "campo") {
    if (campoOk) next = "campo";
    else if (!loadingFam && !loadingSyn) next = amploOk ? "amplo" : "literal";
    else if (!loadingFam && loadingSyn && step === "campo") next = "literal";
  } else if (pref === "amplo") {
    if (amploOk) next = "amplo";
    else if (!loadingSyn) {
      if (campoOk) next = "campo";
      else if (!loadingFam) next = "literal";
    }
  }
  return next && next !== step ? next : null;
}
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
function RingList({ layer, words, off, onToggle, onRing, state, note, overCap, cap, onFocusHead }: {
  layer: Layer; words: OrbWord[]; off: Set<string>; onToggle: (f: string) => void; onRing: (l: Layer) => void; state: RingState; note?: string;
  overCap?: Set<string>; cap?: number; onFocusHead?: (form: string) => void;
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
      <ul className="mt-1 flex flex-wrap gap-1.5 px-1">
        {words.map((w) => {
          const k = fold(w.form);
          const isOff = off.has(k);
          const capped = !isOff && !!overCap?.has(k);
          const canFocus = layer === "fam" && !!w.isHead && !!onFocusHead;
          const label = formLabel(w.form);
          return (
            <li key={w.form} className="inline-flex items-center gap-0.5">
              <button type="button" onClick={() => onToggle(w.form)} aria-pressed={!isOff}
                title={`${label}${originNote(w)}${w.docs != null ? ` · ${fmt(w.docs)} ¶` : ""}${capped ? ` · além do teto de ${cap ?? CAP.fam} formas lidas no funil (desmarque uma acima para incluir)` : ""} · toque para ${isOff ? "pôr" : "tirar"}`}
                className={cx("rounded-full border px-2.5 py-[3px] text-[12.5px] leading-tight transition",
                  isOff ? "border-dashed border-line text-muted line-through opacity-60" : capped ? "bg-surface/60 opacity-65" : "bg-surface",
                  !isOff && (w.origin === "ia" || w.origin.startsWith("radical-")) && "border-dashed")}
                style={isOff ? undefined : { color: INK[layer], borderColor: `color-mix(in srgb, ${EDGE[layer]} ${capped ? "30%" : "55%"}, transparent)` }}>
                {label}
                {w.docs != null && <span className="ml-1 text-[11px] text-muted tabular-nums">{fmt(w.docs)}</span>}
                {capped && <span className="ml-1 text-[10px] text-muted">· fora do teto</span>}
              </button>
              {canFocus && (
                <button type="button" onClick={() => onFocusHead(label)}
                  title={`Estudar «${label}» como conceito principal`}
                  className="rounded-full border border-line px-1.5 py-[3px] text-[10.5px] leading-tight text-muted transition hover:border-ink hover:text-ink">
                  focar
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** Os anéis que cada passo mostra: Termo literal (o termo e as flexões), Família Léxica (+ derivados do radical) e
 *  Campo Semântico (+ sinônimos e equivalentes). */
export const STEP_LAYERS: Record<Step, Layer[]> = { literal: ["infl"], campo: ["infl", "fam"], amplo: ["infl", "fam", "syn"] };
const STEPS: Step[] = ["literal", "campo", "amplo"];

export function FieldOrbit({ term, words, termDocs, loadingFam, loadingSyn, loading, aiError, onRetryAi, onFocusHead, step, onStep, onConfirm, off, onToggle, onRing, above, cta, notes, familyMax }: {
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
  onStep: (s: Step) => void;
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
  const reduce = useReducedMotion();
  const gid = useId().replace(/:/g, "");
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
  const max = Math.max(1, ...words.map((w) => w.docs ?? 0));
  const shown = { infl: by("infl").slice(0, CAP.infl), fam: by("fam").slice(0, famCap), syn: by("syn").slice(0, CAP.syn) };
  // a letra das pastilhas: 10 a 13,5 conforme os parágrafos (1.4.151: menor)
  const size = (d: number) => 10 + 3.5 * Math.sqrt(d / max);
  // de dentro para fora: o anel que aparece não mexe nas palavras dos de dentro; as que não cabem ficam nas listas
  const placed = layout(([[shown.infl, MID.infl, 10], [shown.fam, MID.fam, 18], [shown.syn, MID.syn, 18]] as [OrbWord[], number, number][])
    .filter((_, i) => i < layers.length), max, HALF, true, 6, size, R.term + 7);
  const visible = words.filter((w) => shows(w.layer));
  const outside = visible.length - placed.length;
  // os parágrafos de cada camada; na Família o backend lê até famCap (`familyMax`, padrão 12), então a soma segue o mesmo teto
  const famAllOn = by("fam").filter(on);
  const famActive = famAllOn.slice(0, famCap);
  const famOverflow = famAllOn.length - famActive.length;
  const famOverSet = new Set(famAllOn.slice(famCap).map((x) => fold(x.form)));
  const sum = (l: Layer) => {
    if (!shows(l)) return 0;
    const active = l === "fam" ? famActive : by(l).filter(on);
    return active.reduce((n, w) => n + (w.docs ?? 0), 0);
  };
  const lit = (termDocs ?? 0) + sum("infl");
  const fam = sum("fam");
  const syn = sum("syn");
  const all = lit + fam + syn;
  // 1.4.219: a forma muito mais frequente que o termo («consciência», em 2487 documentos, para «Paracérebro»,
  // em 186) traz sobretudo trechos que não falam do conceito: já inicia cortada e a porteira avisa caso queira habilitar
  const noisyAll = visible.filter((w) => w.layer !== "infl" && isNoisy(w.docs, termDocs));
  const noisy = noisyAll.filter(on);
  const noisyOff = noisyAll.filter((w) => !on(w));
  const approx = all > (termDocs ?? 0) ? "~" : "";
  const w = (n: number) => `${all ? Math.max((n / all) * 100, n ? 2 : 0) : 0}%`;

  // os anéis se abrem do centro para fora quando o passo os traz, e depois chegam as palavras
  const ring = (r: number, i: number, props: React.SVGProps<SVGCircleElement>, faded = false) => (
    <motion.circle key={`ring-${r}`} cx={0} cy={0} r={r} {...(props as object)}
      initial={reduce ? false : { opacity: 0, scale: 0.6 }} animate={{ opacity: faded ? 0.3 : 1, scale: 1 }}
      transition={{ duration: 0.6, delay: 0.05 + i * 0.12, ease: [0.22, 1, 0.36, 1] }} />
  );
  const wordDelay = (i: number) => (reduce ? 0 : 0.35 + i * 0.02);
  const band = (l: Layer) => (e: React.MouseEvent) => { e.stopPropagation(); onRing(l); };
  const buildingInfl = loading;
  const buildingFam = shows("fam") && (loading || !!loadingFam);
  const buildingSyn = shows("syn") && (loading || loadingSyn);
  const buildingAny = buildingInfl || buildingFam || buildingSyn;
  const buildLabel = loading
    ? "montando órbitas…"
    : buildingSyn
      ? "buscando sinônimos…"
      : "ampliando família…";
  const labelY = buildingSyn ? -R.syn + 5 : buildingFam ? -R.fam + 5 : -R.infl + 5;
  const labelInk = buildingSyn ? "var(--orb-syn-ink)" : buildingFam ? "var(--orb-fam-ink)" : "var(--orb-infl)";
  // 1.4.169: o passo só se habilita quando o seu anel tem palavras (e já chegaram: o Thesaurus, depois os sinônimos)
  const famLen = by("fam").length;
  const synLen = by("syn").length;
  const ok = (s: Step) => s === "literal" || (s === "campo" ? !loading && famLen > 0
    : !loading && !loadingSyn && synLen > 0);
  // o passo de partida (o da porteira) e se a pessoa já escolheu um: enquanto não escolhe, o passo acompanha o que chega
  const pref = useRef(step);
  const touched = useRef(false);
  const pick = (s: Step) => { touched.current = true; onStep(s); };
  useEffect(() => {
    if (touched.current) return;
    const next = resolveDefaultStep({
      pref: pref.current,
      step,
      loading,
      loadingFam,
      loadingSyn,
      famLen,
      synLen,
    });
    if (next) onStep(next);
  }, [loading, loadingFam, loadingSyn, famLen, synLen, step, onStep]);
  const move = (d: number) => {
    for (let i = STEPS.indexOf(step) + d; i >= 0 && i < STEPS.length; i += d) if (ok(STEPS[i])) return pick(STEPS[i]);
  };
  const onKey = (e: KeyboardEvent) => {
    if ((e.target as HTMLElement).closest("[role=checkbox], input, button")) return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); move(e.key === "ArrowRight" ? 1 : -1); }
    else if (e.key === "Enter") { e.preventDefault(); onConfirm(); }
  };
  const seg = (s: Step, glyph: ReactNode, l1: ReactNode, l2: string) => {
    const busy = (s === "campo" && (loading || !!loadingFam)) || (s === "amplo" && (loading || loadingSyn));
    const sub = busy
      ? (s === "campo" ? (loading || famLen === 0 ? "buscando família…" : "ampliando família…") : "carregando sinônimos…")
      : l2;
    return (
      <button type="button" role="radio" aria-checked={step === s} aria-busy={busy || undefined} disabled={!ok(s)} onClick={() => pick(s)}
        title={ok(s) ? undefined : s === "campo" ? (loading || loadingFam ? "A família está chegando…" : "Sem outra forma com ocorrência na família") : (loading || loadingSyn ? "Os sinônimos estão chegando…" : "Sem sinônimo com ocorrência")}
        className={cx("flex min-w-0 items-center gap-2.5 rounded-xl py-2.5 pr-2 pl-2.5 text-left transition sm:pr-4 sm:pl-3",
          busy ? "cursor-wait opacity-75 animate-pulse" : !ok(s) && "cursor-not-allowed opacity-45",
          step === s ? "bg-surface shadow-[0_0_0_0.5px_var(--line-strong),0_1px_2px_rgba(0,0,0,0.04)]" : ok(s) && "hover:bg-surface/50")}>
        <svg width="26" height="26" viewBox="-13 -13 26 26" aria-hidden className="hidden shrink-0 sm:block">{glyph}</svg>
        <span className="min-w-0 flex-1">
          <span className={cx("flex items-center gap-1.5 font-serif text-[15.5px] leading-tight break-words transition-colors", step === s ? "text-ink" : "text-muted")}>
            <span className="min-w-0 break-words">{l1}</span>
            {busy && <Loader2 size={13} aria-hidden className={cx("shrink-0 animate-spin", s === "campo" ? "text-[var(--orb-fam)]" : "text-[var(--orb-syn)]")} />}
          </span>
          <span className="block text-[11.5px] leading-snug text-muted">{sub}</span>
        </span>
      </button>
    );
  };
  const label = step === "literal"
    ? `Estudar termo literal «${term}»`
    : step === "campo"
      ? `Estudar família léxica de «${term}»`
      : `Estudar campo semântico de «${term}»`;
  const stepGuide = step === "literal"
    ? `Termo literal: apenas «${term}», suas flexões e eventuais siglas.`
    : step === "campo"
      ? "Família Léxica: soma palavras do mesmo radical (prefixados, sufixados e compostos) como apoio no funil."
      : "Campo Semântico: acrescenta sinônimos e expressões equivalentes de outros radicais com o mesmo sentido.";

  return (
    <div ref={root} onKeyDown={onKey} className="flex w-full flex-col items-center">
      {above}
      {/* 1.4.161: um só diagrama; o seletor, em três passos, abre os anéis um a um */}
      <div role="radiogroup" aria-label="O que a pesquisa estuda" className="grid w-full max-w-2xl grid-cols-3 gap-1 rounded-2xl border border-line bg-paper p-1">
        {seg("literal", <><circle r={4.5} fill="var(--orb-infl)" /><circle r={8} fill="none" stroke="var(--orb-infl-ring)" /></>,
          "Termo literal", `«${term}» e flexões`)}
        {seg("campo", <><circle r={10} fill="var(--orb-fam-fill)" stroke="var(--orb-fam)" strokeWidth={0.8} /><circle r={6} fill="var(--surface)" stroke="var(--orb-infl-ring)" /><circle r={3.5} fill="var(--orb-infl)" /></>,
          "Família Léxica", "+ derivados do radical")}
        {seg("amplo", <><circle r={12} fill="none" stroke="var(--orb-syn)" strokeDasharray="1 2.5" strokeLinecap="round" /><circle r={8.5} fill="var(--orb-fam-fill)" stroke="var(--orb-fam)" strokeWidth={0.8} /><circle r={5} fill="var(--surface)" stroke="var(--orb-infl-ring)" /><circle r={3} fill="var(--orb-infl)" /></>,
          "Campo Semântico", "+ sinônimos e equivalentes")}
      </div>
      <div className="mt-2 flex max-w-2xl items-center justify-center gap-1.5 px-2 text-center text-[12px] text-muted">
        <p className="leading-snug">{stepGuide}</p>
        <InfoTip label="Como funcionam Termo literal, Família Léxica e Campo Semântico">
          <b>Termo literal:</b> busca apenas o termo digitado, flexões e siglas ou formas por extenso.<br />
          <b>Família Léxica:</b> inclui palavras derivadas da <b>mesma raiz/radical</b> (prefixos, sufixos e compostos)
          como apoio no funil.<br />
          <b>Campo Semântico:</b> amplia a busca com <b>sinônimos e expressões equivalentes de outros radicais</b> que
          compartilham o mesmo sentido.
        </InfoTip>
      </div>

      <div className="mt-5 flex w-full flex-col items-center">
        <svg viewBox={`${-HALF.w} ${-HALF.h} ${2 * HALF.w} ${2 * HALF.h}`} className="h-auto w-full max-w-[700px]" role="img"
          aria-label={step === "literal" ? "Termo literal e flexões" : step === "campo" ? "Família léxica do termo" : "Campo semântico do termo"}>
          <Defs gid={gid} />
          {/* as faixas: só exibe anéis com formas (ou em carregamento) para não mostrar camadas vazias */}
          {shows("syn") && (loadingSyn || by("syn").length > 0) && ring(R.syn, 1, { fill: `url(#${gid}-syn)`, stroke: "var(--orb-syn)", strokeWidth: 1.4, strokeOpacity: 0.75, strokeDasharray: "0.5 7", strokeLinecap: "round" }, state("syn") === "none")}
          {shows("fam") && by("fam").length > 0 && ring(R.fam, 0, { fill: `url(#${gid}-fam)`, stroke: "var(--orb-fam)", strokeOpacity: 0.55, strokeWidth: 1 }, state("fam") === "none")}
          {by("infl").length > 0 && <circle r={R.infl} fill="var(--surface)" stroke="var(--orb-infl-ring)" strokeWidth={1} opacity={state("infl") === "none" ? 0.4 : 1} />}
          {/* animação orbital apenas enquanto as camadas ativas estão sendo montadas/buscadas */}
          <AnimatePresence>
            {buildingAny && (
              <motion.g
                key="orb-building"
                data-orb-building="true"
                className="pointer-events-none"
                initial={reduce ? false : { opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0, transition: { duration: 0.5, ease: "easeOut" } }}
              >
                {!reduce && [0, 1.2].map((d) => (
                  <motion.circle
                    key={d}
                    cx={0} cy={0} r={R.term}
                    fill="none" stroke="var(--orb-infl)" strokeWidth={1.1}
                    style={{ transformBox: "fill-box", transformOrigin: "center" }}
                    initial={{ scale: 0.95, opacity: 0.48 }}
                    animate={{ scale: 2.15, opacity: 0 }}
                    transition={{ duration: 2.4, delay: d, repeat: Infinity, ease: [0.16, 1, 0.3, 1] }}
                  />
                ))}
                {buildingInfl && (
                  <OrbitBuildTrack gid={gid} layer="infl" r={R.infl} mid={MID.infl} dur={6.5} dir={1}
                    showGhosts={by("infl").length === 0} reduce={reduce} />
                )}
                {buildingFam && (
                  <OrbitBuildTrack gid={gid} layer="fam" r={R.fam} mid={MID.fam} dur={10.5} dir={-1}
                    showGhosts={by("fam").length === 0} reduce={reduce} />
                )}
                {buildingSyn && (
                  <OrbitBuildTrack gid={gid} layer="syn" r={R.syn} mid={MID.syn} dur={14.5} dir={1}
                    showGhosts={by("syn").length === 0} reduce={reduce} />
                )}
              </motion.g>
            )}
          </AnimatePresence>
          {shows("syn") && by("syn").length > 0 && <Band r0={R.fam} r1={R.syn} label={RING_PT.syn} state={state("syn")} onClick={band("syn")} />}
          {shows("fam") && by("fam").length > 0 && <Band r0={R.infl} r1={R.fam} label={RING_PT.fam} state={state("fam")} onClick={band("fam")} />}
          {by("infl").length > 0 && <Band r0={R.term} r1={R.infl} label={RING_PT.infl} state={state("infl")} onClick={band("infl")} />}
          <Sun term={term} r={R.term} gid={gid} />
          {placed.map((p, i) => <Word key={p.w.form} p={p} off={!on(p.w)} onToggle={() => onToggle(p.w.form)} delay={wordDelay(i)} />)}
          <AnimatePresence>
            {buildingAny && (
              <motion.text
                key={buildLabel}
                x={0} y={labelY} textAnchor="middle" fontSize={11.5} fill={labelInk}
                className="pointer-events-none font-medium"
                initial={reduce ? false : { opacity: 0 }}
                animate={reduce ? { opacity: 0.85 } : { opacity: [0.55, 1, 0.55] }}
                exit={{ opacity: 0, transition: { duration: 0.3 } }}
                transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
              >
                {buildLabel}
              </motion.text>
            )}
          </AnimatePresence>
        </svg>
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
            <p className="mt-1.5">Sugestão: tire {noisy.length === 1 ? "essa forma" : "essas formas"} da busca
              {step === "amplo" && by("syn").some((w) => noisy.includes(w)) ? " ou fique na Família Léxica" : ""}.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" onClick={() => noisy.forEach((w) => onToggle(w.form))}
                className="rounded-full border px-3 py-1 text-[12.5px] hover:opacity-80" style={{ borderColor: "var(--tone-amber-bd)" }}>
                Tirar {noisy.length === 1 ? `«${formLabel(noisy[0].form)}»` : `as ${noisy.length} formas`}
              </button>
              {step === "amplo" && ok("campo") && (
                <button type="button" onClick={() => pick("campo")}
                  className="rounded-full border px-3 py-1 text-[12.5px] hover:opacity-80" style={{ borderColor: "var(--tone-amber-bd)" }}>
                  Ficar na Família Léxica
                </button>
              )}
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
            <div className={cx("mt-4 grid w-full gap-x-5 gap-y-4 text-left", listLayers.length === 2 && "md:grid-cols-2", listLayers.length === 3 && "md:grid-cols-3")}>
              {listLayers.map((l) => (
                <RingList key={l} layer={l} words={by(l)} off={off} onToggle={onToggle} onRing={onRing} state={state(l)} note={notes?.[l]}
                  overCap={l === "fam" ? famOverSet : undefined} cap={l === "fam" ? famCap : undefined} onFocusHead={l === "fam" ? onFocusHead : undefined} />
              ))}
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
          <span className="shrink-0 text-[12.5px] font-normal tabular-nums opacity-75" aria-live="polite">· {loading ? "…" : `${approx}${fmt(all)}`} ¶</span>
        </button>
      </div>
    </div>
  );
}
