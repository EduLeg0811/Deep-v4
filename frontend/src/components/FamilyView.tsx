import { motion } from "motion/react";
import { ArrowRight, BookOpen, Crown, Dna, GitFork, Grid3x3, Library, ListTree, LocateFixed, Quote, Search, Sprout, Table2, TreeDeciduous, ZoomIn, ZoomOut } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from "react";
import { api } from "../lib/api";
import { BAR_W, buildBranches, FOLD_AT, groupOf, HUB_D, layoutFunnel, LEAF_D, leafTier, RAD_W, ROW, SECTION_TITLE, SIDE_TONE, type Branch, type Group, type Leaf, type Placed } from "../lib/familyLayout";
import { foldWords, fmt } from "../lib/text";
import { toneVars, type Tone } from "../lib/tones";
import type { FamilyMember, FamilyResult, Research } from "../lib/types";
import { cx, ToneCard } from "./ui";
import { Skeleton } from "./results/shared";
import { ReadingPane, type ReadSpec } from "./ConceptPanel";
import { SidePanelLayout } from "./SidePanel";

/** Clique num termo ou num bloco: os parágrafos dessas formas no painel lateral (`title` dá nome à leitura). */
const ReadCtx = createContext<(forms: string[], title: string) => void>(() => undefined);
const leafForms = (ls: { term: string; dashed?: boolean }[]) => [...new Set(ls.filter((l) => !l.dashed).map((l) => l.term))];


const PRE_TONES: Tone[] = ["rose", "plum", "amber", "lav", "clay", "indigo"];
const SUF_TONES: Tone[] = ["sage", "teal", "sky", "indigo", "plum"];
const AFFIX_ROWS = 8; // linhas dos cards Prefixos e Sufixos antes de «mostrar todos»

// ---------- dados ----------

const cache = new Map<string, Promise<FamilyResult>>();

/** A família do termo nas obras dadas (uma consulta por termo e obras, guardada enquanto a página vive). */
export function useFamily(term: string | null, sources: string[], enabled = true) {
  const key = term ? `${foldWords(term)}|${[...sources].sort().join(",")}` : "";
  const [state, setState] = useState<{ key: string; data?: FamilyResult; error?: string }>({ key: "" });
  useEffect(() => {
    if (!term || !enabled) return;
    let alive = true;
    let p = cache.get(key);
    if (!p) {
      p = api.family(term, sources);
      cache.set(key, p);
      p.catch(() => cache.delete(key));
    }
    p.then((data) => alive && setState({ key, data }), (e: Error) => alive && setState({ key, error: e.message }));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` já resume termo e obras
  }, [key, enabled]);
  return state.key === key ? state : { key };
}

/** Quantos membros a família tem (o número da aba). */
export function familyCount(f?: FamilyResult): number | undefined {
  return f?.found ? (f.members?.length ?? 0) + (f.phrases?.length ?? 0) || undefined : undefined;
}

const plain = (md: string) => md.replace(/\*\*|__/g, "").replace(/\*([^*]+)\*/g, "$1").replace(/\s+/g, " ").trim();

/** Do card Etimologia: a frase da formação, os elementos formadores (com o sentido) e o étimo. */
function parseEtymology(md?: string) {
  if (!md?.trim()) return null;
  const formation = md.match(/\*\*Forma[çc][ãa]o:?\*\*:?\s*([^\n]+)/i)?.[1];
  const parts = [...md.matchAll(/^\s*[-*•]\s+\*\*([^*]+?)\*\*\s*:?\s*(.+)$/gm)].slice(0, 5).map((m) => {
    const gloss = plain(m[2]).replace(/^[:–—-]\s*/, "");
    const cut = gloss.search(/[;.](\s|$)/);
    return { el: m[1].replace(/:$/, "").trim(), gloss: (cut > 0 ? gloss.slice(0, cut) : gloss).slice(0, 110) };
  });
  const etymon = md.match(/(latim|grego)\s+\*([^*]+)\*/i);
  return {
    formation: formation ? plain(formation) : "",
    parts,
    etymon: etymon ? { lang: etymon[1].toLowerCase() === "grego" ? "gr." : "lat.", word: etymon[2] } : null,
  };
}

/** Do card Cognatos: os nomes da lista numerada («**01.** **Assistir:** …»). */
export function parseCognates(md?: string): string[] {
  if (!md) return [];
  return [...md.matchAll(/(?:^|\n)\s*(?:\*\*)?\d+\.(?:\*\*)?\s*\*\*([^*]+?)\*\*/g)]
    .map((m) => m[1].replace(/:$/, "").trim())
    .filter(Boolean)
    .slice(0, 8);
}

type Usage = "busca" | "funil";

/** O que a pesquisa usou: na busca (cabeça, formas somadas, escolha da porteira) e no funil. */
function usageMap(research: Research, term: string): Map<string, Usage> {
  const out = new Map<string, Usage>();
  const lex = research.result?.lexical;
  const add = (t: string, u: Usage) => { const k = foldWords(t); if (k && out.get(k) !== "busca") out.set(k, u); };
  add(term, "busca");
  (lex?.thesaurusForms ?? []).forEach((f) => add(f, "busca"));
  (research.settings.searchTerms ?? []).forEach((f) => add(f, "busca"));
  (lex?.funnelForms ?? []).forEach((f) => add(f, "funil"));
  Object.values(lex?.layerForms ?? {}).flat().forEach((f) => add(f, "funil"));
  return out;
}

/** Prefixos, radical e final do membro, preservando hífens e acentos de `m.term`. */
function morph(m: { form: string; term: string }, root: string) {
  if (!root) return [{ t: m.term, k: "root" as const }];
  const starts: number[] = [];
  let norm = "";
  let pos = 0;
  for (const ch of Array.from(m.term)) {
    const folded = ch.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    if (/^[a-z0-9]$/.test(folded)) {
      for (const c of folded) {
        starts.push(pos);
        norm += c;
      }
    }
    pos += ch.length;
  }
  const idx = norm.indexOf(root);
  if (idx < 0 || idx + root.length > starts.length) return [{ t: m.term, k: "root" as const }];
  const s0 = starts[idx];
  const lastStart = starts[idx + root.length - 1];
  const nextStart = starts[idx + root.length] ?? m.term.length;
  let rootEnd = lastStart + 1;
  while (rootEnd < nextStart && /[\u0300-\u036f]/.test(m.term[rootEnd])) rootEnd++;
  return ([
    { t: m.term.slice(0, s0), k: "pre" as const },
    { t: m.term.slice(s0, rootEnd), k: "root" as const },
    { t: m.term.slice(rootEnd), k: "suf" as const },
  ]).filter((x) => x.t);
}

/** Tom semântico de cada bloco de anatomia: prefixos antes do radical (rose), radical (clay), sufixos (sage). */
function anatomyTone(blocks: { el: string }[], idx: number): Tone {
  if (/^-/.test(blocks[idx].el)) return "sage";
  const nonSuf = blocks.map((b, i) => ({ el: b.el, i })).filter((b) => !/^-/.test(b.el));
  if (nonSuf.length >= 2 && nonSuf[0].el.endsWith("-")) {
    return idx === nonSuf[nonSuf.length - 1].i ? "clay" : "rose";
  }
  return idx === (nonSuf[0]?.i ?? 0) ? "clay" : "amber";
}

const MORPH_TONE = { pre: "rose", root: "clay", suf: "sage" } as const;

function Morph({ m, root, size = "text-[15px]" }: { m: { form: string; term: string }; root: string; size?: string }) {
  return (
    <span className={cx("font-serif", size)}>
      {morph(m, root).map((p, i) => (
        <span key={i} style={{ color: `var(--tone-${MORPH_TONE[p.k]}-fg)` }} className={p.k === "root" ? "font-semibold" : undefined}>{p.t}</span>
      ))}
    </span>
  );
}

// ---------- mapa ----------


const C = 500, R0 = 64, RH = 158, RL = 262;
const polar = (deg: number, r: number) => [C + r * Math.cos((deg * Math.PI) / 180), C + r * Math.sin((deg * Math.PI) / 180)] as const;
const leafR = (docs?: number) => (docs == null ? 3.6 : 3.4 + 2.4 * Math.log10(docs + 1));
const clip = (t: string, n = 24) => (t.length > n ? `${t.slice(0, n - 1)}…` : t);

// os ramos em quatro grupos (flexões no alto, sufixos à direita, junções embaixo, prefixos à esquerda), com um vão entre eles
const GROUPS: Record<Exclude<Group, "base">, { label: string; tone: Tone }> = {
  suf: { label: "SUFIXOS", tone: "sage" }, jun: { label: "JUNÇÕES E LOCUÇÕES", tone: "lav" }, pre: { label: "PREFIXOS", tone: "rose" },
};
const GAP = 3; // fatias vazias entre os grupos
/** Faixa em arco entre os raios r0 e r1, dos ângulos a0 a a1 (graus, sentido horário). */
function band(a0: number, a1: number, r0: number, r1: number) {
  const big = a1 - a0 > 180 ? 1 : 0;
  const [x0, y0] = polar(a0, r1), [x1, y1] = polar(a1, r1), [x2, y2] = polar(a1, r0), [x3, y3] = polar(a0, r0);
  return `M${x0},${y0} A${r1},${r1} 0 ${big} 1 ${x1},${y1} L${x2},${y2} A${r0},${r0} 0 ${big} 0 ${x3},${y3} Z`;
}
const VIEW = 1000, ZOOM_MIN = 0.4, ZOOM_MAX = 6;
const HORIZONTAL_INITIAL_ZOOM = 0.9; // ajusta à janela deixando respiro nas margens (~5% de cada lado)
type View = { x: number; y: number; w: number; h: number };

/** Arrastar para mover; o zoom é ajustado apenas pelo controle no rodapé inferior esquerdo. */
function usePanZoom(w: number, h: number, initialZoom = 1) {
  const key = `${w}x${h}x${initialZoom}`;
  const home = useMemo<View>(() => {
    const vw = w / initialZoom, vh = h / initialZoom;
    return { x: (w - vw) / 2, y: (h - vh) / 2, w: vw, h: vh };
  }, [w, h, initialZoom]);
  const [state, setState] = useState<{ key: string; v: View }>({ key, v: home });
  const view = state.key === key ? state.v : home;
  // o enquadramento k vezes maior (k < 1 aproxima), com o ponto (px, py) parado
  const zoomAt = useCallback((k: number, px?: number, py?: number) => setState((st) => {
    const v = st.key === key ? st.v : home;
    const nw = Math.min(w / ZOOM_MIN, Math.max(w / ZOOM_MAX, v.w * k));
    const r = nw / v.w, x = px ?? v.x + v.w / 2, y = py ?? v.y + v.h / 2;
    return { key, v: { x: x - (x - v.x) * r, y: y - (y - v.y) * r, w: nw, h: v.h * r } };
  }), [key, home, w]);
  const reset = useCallback(() => setState({ key, v: home }), [key, home]);
  const ref = useRef<SVGSVGElement>(null);
  const dragged = useRef(false);
  const onPointerDown = (e: ReactPointerEvent<SVGSVGElement>) => {
    const ctm = ref.current?.getScreenCTM();
    if (e.button !== 0 || !ctm) return;
    const x0 = e.clientX, y0 = e.clientY, v0 = view;
    let moved = false;
    const move = (ev: PointerEvent) => {
      const dx = ev.clientX - x0, dy = ev.clientY - y0;
      if (!moved && Math.hypot(dx, dy) < 4) return;
      moved = true;
      setState({ key, v: { ...v0, x: v0.x - dx / ctm.a, y: v0.y - dy / ctm.d } });
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      if (!moved) return;
      dragged.current = true; // o clique que encerra o arraste não fixa nada
      setTimeout(() => { dragged.current = false; }, 0);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  const svgProps = {
    ref, viewBox: `${view.x} ${view.y} ${view.w} ${view.h}`, onPointerDown,
    onClickCapture: (e: { stopPropagation: () => void }) => { if (dragged.current) e.stopPropagation(); },
    className: "size-full cursor-grab touch-none outline-none select-none active:cursor-grabbing",
  };
  return { svgProps, zoomAt, reset, zoom: w / view.w };
}

function ZoomControls({ pz }: { pz: ReturnType<typeof usePanZoom> }) {
  return (
    <div className="absolute bottom-3 left-3 flex items-center gap-1 rounded-2xl border border-line bg-surface/85 p-1 shadow-sm backdrop-blur-md">
      {[
        { icon: <ZoomIn size={15} />, title: "Aproximar", on: () => pz.zoomAt(1 / 1.35) },
        { icon: <ZoomOut size={15} />, title: "Afastar", on: () => pz.zoomAt(1.35) },
        { icon: <LocateFixed size={15} />, title: "Ajustar à tela", on: pz.reset },
      ].map((b) => (
        <button key={b.title} title={b.title} onClick={b.on}
          className="grid size-8 place-items-center rounded-xl text-muted transition-colors hover:bg-line/60 hover:text-ink">
          {b.icon}
        </button>
      ))}
      <span className="px-2 text-[11.5px] tabular-nums text-muted" title="Arrastar: mover · zoom nos botões do controle">
        {Math.round(pz.zoom * 100)}%
      </span>
    </div>
  );
}

type Focus = { kind: "leaf"; branch: Branch; leaf: Leaf } | { kind: "branch"; branch: Branch } | null;
type MapMode = "radial" | "horizontal";

function FamilyRadialChart({ f, branches, focus, used, setHover, setPinned }: {
  f: FamilyResult; branches: Branch[]; focus: Focus; used: Map<string, Usage>;
  setHover: (f: Focus) => void; setPinned: (f: Focus) => void;
}) {

  // posições: cada folha numa fatia do círculo, um vão entre os ramos e um maior entre os grupos; a base centrada no alto
  const { layout, sectors, borders } = useMemo(() => {
    const groups = branches.map((b) => groupOf(b.key));
    const cut = (i: number) => groups.length > 1 && groups[i] !== groups[(i + groups.length - 1) % groups.length];
    const slots = branches.reduce((s, b, i) => s + Math.max(b.leaves.length, 1) + 1 + (cut(i) ? GAP : 0), 0);
    const step = 360 / Math.max(slots, 1);
    const first = Math.max(branches[0]?.leaves.length ?? 1, 1);
    const start = -90 - (first * step) / 2;
    const at = (slot: number) => start + slot * step;
    let slot = 0;
    const borders: number[] = [];
    const layout: { b: Branch; hub: number; angles: number[]; span: readonly [number, number]; narrow: boolean }[] = [];
    for (const [i, b] of branches.entries()) {
      if (i > 0 && cut(i)) {
        borders.push(at(slot - 1 + (GAP + 1) / 2));
        slot += GAP;
      }
      const n = Math.max(b.leaves.length, 1);
      const angles = b.leaves.map((_, j) => at(slot + j + 0.5));
      const hub = at(slot + n / 2);
      const span = [at(slot), at(slot + n)] as const;
      slot += n + 1;
      layout.push({ b, hub, angles, span, narrow: n * step < 15 });
    }
    if (cut(0)) borders.push(at(slot - 1 + (GAP + 1) / 2));
    const sectors: { group: Exclude<Group, "base">; a0: number; a1: number }[] = [];
    for (const { b, span } of layout) {
      const g = groupOf(b.key);
      if (g === "base") continue;
      const last = sectors[sectors.length - 1];
      if (last?.group === g) last.a1 = span[1];
      else sectors.push({ group: g, a0: span[0], a1: span[1] });
    }
    const pad = step * 0.6;
    return { layout, borders, sectors: sectors.map((x) => ({ ...x, a0: x.a0 - pad, a1: x.a1 + pad })) };
  }, [branches]);
  const maxDocs = Math.max(1, ...branches.map((b) => b.docs));

  const lit = (b: Branch, l?: Leaf) => !focus || (focus.branch.key === b.key && (focus.kind === "branch" || !l || focus.leaf.id === l.id));
  const status = (l: Leaf) => (l.member ? used.get(foldWords(l.member.form)) ?? used.get(foldWords(l.term)) : used.get(foldWords(l.term)));

  const pz = usePanZoom(VIEW, VIEW);
  const read = useContext(ReadCtx);

  return (
    <div className="relative h-[min(82vh,980px)] min-h-[520px] min-w-0 overflow-hidden rounded-xl border border-line bg-paper/40">
    <svg {...pz.svgProps} role="img" aria-label={`Mapa da família léxica de ${f.headTerm}`} onMouseLeave={() => setHover(null)}>
        <defs>
          <radialGradient id="fam-core" cx="50%" cy="40%" r="65%">
            <stop offset="0%" stopColor="var(--tone-clay-bg)" />
            <stop offset="100%" stopColor="var(--tone-clay-bd)" />
          </radialGradient>
        </defs>
        {sectors.map((s) => (
          <path key={s.group} d={band(s.a0, s.a1, R0 + 14, RL + 16)} fill={`var(--tone-${GROUPS[s.group].tone}-bd)`} fillOpacity={0.22}
            stroke={`var(--tone-${GROUPS[s.group].tone}-bd)`} strokeOpacity={0.8} />
        ))}
        {borders.map((a) => {
          const [x0, y0] = polar(a, R0 + 14), [x1, y1] = polar(a, 492);
          return <line key={a} x1={x0} y1={y0} x2={x1} y2={y1} stroke="var(--muted)" strokeOpacity={0.55} strokeWidth={1.2} strokeDasharray="2 6" />;
        })}
        <circle cx={C} cy={C} r={RH} fill="none" stroke="var(--line)" strokeDasharray="2 6" />
        <circle cx={C} cy={C} r={RL} fill="none" stroke="var(--line)" strokeOpacity={0.6} strokeDasharray="1 9" />

        {layout.map(({ b, hub, angles, narrow }, bi) => {
          const on = lit(b);
          // ramos estreitos alternam a distância da etiqueta, para não se encostarem
          const rh = narrow ? (bi % 2 ? RH + 24 : RH - 16) : RH;
          const [hx, hy] = polar(hub, rh);
          const [cx0, cy0] = polar(hub, R0);
          const fg = `var(--tone-${b.tone}-fg)`;
          return (
            <g key={b.key} style={{ opacity: on ? 1 : 0.18, transition: "opacity .25s" }}>
              <motion.path d={`M${cx0},${cy0} L${hx},${hy}`} stroke={fg} strokeWidth={1.4 + 4.5 * Math.sqrt(b.docs / maxDocs)}
                strokeLinecap="round" fill="none" strokeOpacity={0.55} strokeDasharray={b.dashed ? "5 5" : undefined}
                initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.5, delay: bi * 0.05 }} />
              {b.leaves.map((l, i) => {
                const a = angles[i];
                const [lx, ly] = polar(a, RL);
                const [m1x, m1y] = polar(hub, (rh + RL) / 2);
                const [m2x, m2y] = polar(a, (rh + RL) / 2);
                const s = status(l);
                const r = leafR(l.docs);
                const flip = Math.cos((a * Math.PI) / 180) < 0;
                const [tx, ty] = polar(a, RL + r + 7);
                const leafOn = lit(b, l);
                return (
                  <g key={l.id} style={{ opacity: leafOn ? 1 : 0.3, transition: "opacity .2s", cursor: "pointer" }}
                    onMouseEnter={() => setHover({ kind: "leaf", branch: b, leaf: l })}
                    onClick={() => { setPinned({ kind: "leaf", branch: b, leaf: l }); if (!l.dashed) read([l.term], l.term); }}>
                    <motion.path d={`M${hx},${hy} C${m1x},${m1y} ${m2x},${m2y} ${lx},${ly}`} fill="none" stroke={fg}
                      strokeOpacity={0.45} strokeWidth={1.2} strokeDasharray={l.dashed ? "3 4" : undefined}
                      initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.55, delay: 0.25 + bi * 0.05 + i * 0.03 }} />
                    <motion.circle cx={lx} cy={ly} r={r}
                      fill={s === "busca" ? fg : `var(--tone-${b.tone}-bg)`}
                      stroke={fg} strokeWidth={s ? 2 : 1.2} strokeDasharray={s === "funil" ? "2.5 2" : l.dashed ? "2 2" : undefined}
                      initial={{ opacity: 0 }} animate={{ opacity: s || l.dashed ? 1 : 0.85 }} transition={{ delay: 0.5 + bi * 0.05 + i * 0.03 }} />
                    {l.member?.entry && <circle cx={lx} cy={ly} r={r + 3.5} fill="none" stroke={fg} strokeOpacity={0.35} />}
                    <motion.text x={tx} y={ty} dy="0.35em" fontSize={16} textAnchor={flip ? "end" : "start"}
                      transform={`rotate(${flip ? a + 180 : a} ${tx} ${ty})`}
                      style={{ fill: l.dashed ? "var(--muted)" : "var(--ink)", fontStyle: l.dashed ? "italic" : undefined,
                        fontWeight: l.member?.head ? 700 : undefined }}
                      className="font-serif" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.6 + bi * 0.05 }}>
                      {clip(l.term)}
                      {l.docs != null && <tspan fontSize={11} dx={5} style={{ fill: "var(--muted)" }} className="font-sans">{fmt(l.docs)}</tspan>}
                    </motion.text>
                  </g>
                );
              })}
              <g style={{ cursor: "pointer" }} onMouseEnter={() => setHover({ kind: "branch", branch: b })}
                onClick={() => { setPinned({ kind: "branch", branch: b }); read(leafForms([...b.leaves, ...b.hidden]), `Ramo ${b.label}`); }}>
                {(() => {
                  const w = b.label.length * 8.2 + 20;
                  return (
                    <motion.g initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.15 + bi * 0.05 }}
                      style={{ transformOrigin: `${hx}px ${hy}px` }}>
                      <rect x={hx - w / 2} y={hy - 13} width={w} height={26} rx={13} fill={`var(--tone-${b.tone}-bg)`} stroke={fg}
                        strokeWidth={1.5} strokeDasharray={b.dashed ? "4 3" : undefined} />
                      <text x={hx} y={hy} dy="0.35em" textAnchor="middle" fontSize={14.5} fontWeight={700} style={{ fill: fg }}>{b.label}</text>
                      {b.hidden.length > 0 && (
                        <text x={hx} y={hy + 26} textAnchor="middle" fontSize={11} style={{ fill: "var(--muted)" }}>+{b.hidden.length}</text>
                      )}
                    </motion.g>
                  );
                })()}
              </g>
            </g>
          );
        })}

        {sectors.map((s) => {
          const [x, y] = polar((s.a0 + s.a1) / 2, (R0 + RH) / 2 + 6);
          return (
            <text key={s.group} x={x} y={y} dy="0.35em" textAnchor="middle" fontSize={12} fontWeight={700} letterSpacing={2.5}
              stroke="var(--paper)" strokeWidth={4} paintOrder="stroke"
              style={{ fill: `var(--tone-${GROUPS[s.group].tone}-fg)`, pointerEvents: "none" }}>
              {GROUPS[s.group].label}
            </text>
          );
        })}

        <motion.g initial={{ scale: 0.4, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", stiffness: 160, damping: 14 }}
          style={{ transformOrigin: `${C}px ${C}px`, cursor: "pointer" }} onMouseEnter={() => setHover(null)} onClick={() => setPinned(null)}>
          <circle cx={C} cy={C} r={R0 + 10} fill="var(--tone-clay-bg)" opacity={0.5} />
          <circle cx={C} cy={C} r={R0} fill="url(#fam-core)" stroke="var(--tone-clay-fg)" strokeWidth={2} />
          <text x={C} y={C - 24} textAnchor="middle" fontSize={11} letterSpacing={2} style={{ fill: "var(--tone-clay-fg)" }}>RADICAL</text>
          <text x={C} y={C + 4} textAnchor="middle" fontSize={f.rootDisplay && f.rootDisplay.length > 8 ? 22 : 28} fontWeight={700}
            className="font-serif" style={{ fill: "var(--ink)" }}>{f.rootDisplay}‑</text>
          <text x={C} y={C + 28} textAnchor="middle" fontSize={12.5} className="font-serif" style={{ fill: "var(--ink-soft)" }}>{clip(f.headTerm ?? "", 18)}</text>
        </motion.g>
      </svg>
        <ZoomControls pz={pz} />
    </div>
  );
}

// ---------- mapa horizontal ----------

/** O termo em tinta, com o radical em negrito discreto (as cores das partes ficam no card ao lado). */
function morphSpans(l: Leaf, root: string) {
  if (!l.member || l.term.length > 26) return <tspan>{clip(l.term, 26)}</tspan>;
  return morph(l.member, root).map((p, i) => (
    <tspan key={i} style={p.k === "root" ? { fill: "var(--ink)", fontWeight: 600 } : undefined}>{p.t}</tspan>
  ));
}

const DOT = 4; // os círculos do mapa horizontal: todos iguais, só a situação na pesquisa muda
const RIBBON = (docs: number, max: number) => 1.5 + 6 * Math.sqrt(docs / max);

/** O mapa da família na horizontal, como um funil: dos termos às pílulas dos afixos e daí ao radical. */
function FamilyHorizontalChart({ f, branches, focus, used, etymon, setHover, setPinned }: {
  f: FamilyResult; branches: Branch[]; focus: Focus; used: Map<string, Usage>;
  etymon?: { lang: string; word: string } | null; setHover: (f: Focus) => void; setPinned: (f: Focus) => void;
}) {
  // ramos abertos de início (todos os termos à vista); «recolher tudo» os fecha
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(branches.map((b) => b.key)));
  const [az, setAz] = useState(false);
  const [onlyUsed, setOnlyUsed] = useState(false);
  const [q, setQ] = useState("");
  const hoverBranch = focus?.kind === "branch" ? focus.branch.key : null;
  const boxRef = useRef<HTMLDivElement>(null);
  const read = useContext(ReadCtx);
  const root = f.root ?? "";
  const byForm = useMemo(() => new Map((f.members ?? []).map((m) => [m.form, m])), [f]);

  // a largura da área do gráfico e a altura da janela: a faixa das junções ganha colunas até o desenho ter a forma de
  // uma área larga (largura × 70% da janela); a caixa cresce com o desenho, para a letra não encolher
  const [box, setBox] = useState({ w: 900, vh: 800 });
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => e.contentRect.width > 0 && setBox({ w: e.contentRect.width, vh: window.innerHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const maxH = Math.min(0.82 * box.vh, 980);
  const aspect = box.w / maxH;

  const L = useMemo(() => layoutFunnel(branches, expanded, az, aspect), [branches, expanded, az, aspect]);
  // ajusta à janela mantendo altura compatível com o Radial e respiro nas margens
  const boxH = Math.round(Math.max(420, Math.min(maxH, (box.w * L.h) / L.w)));
  const pz = usePanZoom(L.w, L.h, HORIZONTAL_INITIAL_ZOOM);
  const allLeaves = branches.flatMap((b) => [...b.leaves, ...b.hidden]);
  const maxLeaf = Math.max(1, ...allLeaves.map((l) => l.docs ?? 0));
  const maxBranch = Math.max(1, ...branches.map((b) => b.docs));
  const status = (l: Leaf) => (l.member ? used.get(foldWords(l.member.form)) ?? used.get(foldWords(l.term)) : used.get(foldWords(l.term)));

  // a linha de derivação do termo em foco (ele e os ancestrais até a cabeça)
  const tipLeaf = focus?.kind === "leaf" ? focus.leaf : null;
  const chain = useMemo(() => {
    if (!tipLeaf) return null;
    const ids = new Set<string>([tipLeaf.id]);
    let m = tipLeaf.member?.parent ? byForm.get(tipLeaf.member.parent) : undefined;
    while (m && !ids.has(m.form)) {
      ids.add(m.form);
      m = m.parent ? byForm.get(m.parent) : undefined;
    }
    return ids;
  }, [tipLeaf, byForm]);
  const qn = foldWords(q);
  const alpha = (b: Branch, l: Leaf) => {
    if (chain) return chain.has(l.id) ? 1 : 0.16;
    if (hoverBranch) return hoverBranch === b.key ? 1 : 0.2;
    let a = 1;
    if (qn && !foldWords(l.term).includes(qn)) a = 0.16;
    if (onlyUsed && !status(l)) a = Math.min(a, 0.2);
    return a;
  };
  const branchAlpha = (it: Placed) => {
    if (chain) return it.all.some((l) => chain.has(l.id)) ? 1 : 0.16;
    if (hoverBranch) return hoverBranch === it.b.key ? 1 : 0.2;
    return it.leaves.length ? Math.max(...it.leaves.map((x) => alpha(it.b, x.l))) : 1;
  };
  const toggle = (key: string) => setExpanded((s) => {
    const n = new Set(s);
    if (n.has(key)) n.delete(key);
    else n.add(key);
    return n;
  });
  // o mouse num termo mostra os dados dele no card ao lado; o clique fixa e abre os parágrafos
  const leafEvents = (it: Placed, l: Leaf) => ({
    onMouseEnter: () => setHover({ kind: "leaf", branch: it.b, leaf: l }),
    onMouseLeave: () => setHover(null),
    onClick: () => { setPinned({ kind: "leaf", branch: it.b, leaf: l }); if (!l.dashed) read([l.term], l.term); },
  });
  const branchEvents = (it: Placed) => ({
    onMouseEnter: () => setHover({ kind: "branch", branch: it.b }),
    onMouseLeave: () => setHover(null),
    onClick: () => { setPinned({ kind: "branch", branch: it.b }); read(leafForms(it.all), `Ramo ${it.b.label}`); },
  });
  const foldable = branches.some((b) => b.leaves.length + b.hidden.length > FOLD_AT + 1);
  const allOpen = foldable && branches.every((b) => b.leaves.length + b.hidden.length <= FOLD_AT + 1 || expanded.has(b.key));

  const side = (col: typeof L.left, dir: -1 | 1) => {
    const cx = L.cx, rx = cx + (dir * RAD_W) / 2, hx = cx + dir * (RAD_W / 2 + HUB_D), dx = hx + dir * LEAF_D;
    const anchor = dir < 0 ? "end" : "start";
    const k = Math.max(col.items.length, 1);
    return (
      <g>
        {col.titles.map((t) => (
          <text key={t.text} x={dx + dir * 12} y={col.y0 + t.y} dy="0.35em" textAnchor={anchor} fontSize={11} fontWeight={700} letterSpacing={2.4}
            style={{ fill: `var(--tone-${t.tone}-fg)`, cursor: "pointer" }}
            onClick={() => read(leafForms(branches.filter((b) => groupOf(b.key) === t.g).flatMap((b) => [...b.leaves, ...b.hidden])),
              t.text.charAt(0) + t.text.slice(1).toLowerCase())}>
            <title>Ler os parágrafos do bloco</title>{t.text}
          </text>
        ))}
        {col.items.map((it, i) => {
          const py = L.cy - L.radH / 2 + 20 + ((i + 0.5) * (L.radH - 40)) / k;
          const hy = col.y0 + it.hubY, pw = it.b.label.length * 7.4 + 24;
          const inner = hx - (dir * pw) / 2, outer = hx + (dir * pw) / 2, mx = (rx + inner) / 2, lmx = (outer + dx) / 2;
          const fg = `var(--tone-${it.tone}-fg)`, ba = branchAlpha(it);
          return (
            <g key={it.b.key}>
              <motion.path fill="none" stroke={fg} strokeOpacity={0.18} strokeLinecap="round" strokeWidth={RIBBON(it.b.docs, maxBranch)}
                strokeDasharray={it.b.dashed ? "6 6" : undefined}
                initial={{ opacity: 0, d: `M${rx},${py} C${mx},${py} ${mx},${hy} ${inner},${hy}` }}
                animate={{ d: `M${rx},${py} C${mx},${py} ${mx},${hy} ${inner},${hy}`, opacity: ba }}
                transition={{ d: { duration: 0.35 }, opacity: { duration: 0.3, delay: 0.1 + i * 0.03 } }} />
              {it.leaves.map(({ l, y }, j) => {
                const ly = col.y0 + y, a = alpha(it.b, l), s = status(l);
                const tier = leafTier(l.docs, maxLeaf, l.member?.head);
                const len = l.docs ? (BAR_W * Math.log10(l.docs + 1)) / Math.log10(maxLeaf + 1) : 0;
                const bx = dx + dir * (12 + col.tw + 14);
                const h1 = dx - dir * 10, h2 = bx + dir * (BAR_W + 46);
                return (
                  <g key={l.id}>
                    <motion.path fill="none" stroke={fg} strokeOpacity={0.28} strokeWidth={1}
                      strokeDasharray={l.dashed ? "3 4" : undefined}
                      initial={{ opacity: 0, d: `M${outer},${hy} C${lmx},${hy} ${lmx},${ly} ${dx},${ly}` }}
                      animate={{ d: `M${outer},${hy} C${lmx},${hy} ${lmx},${ly} ${dx},${ly}`, opacity: a }}
                      transition={{ d: { duration: 0.35 }, opacity: { duration: 0.3, delay: 0.25 + j * 0.02 } }} />
                    <motion.g initial={{ opacity: 0, y: ly }} animate={{ opacity: a, y: ly }}
                      transition={{ y: { duration: 0.35 }, opacity: { duration: 0.3, delay: 0.3 + j * 0.02 } }} style={{ cursor: "pointer" }}
                      {...leafEvents(it, l)}>
                      <rect x={Math.min(h1, h2)} y={-ROW / 2} width={Math.abs(h2 - h1)} height={ROW} fill="transparent" />
                      <circle cx={dx} cy={0} r={DOT} fill={s === "busca" ? fg : "var(--surface)"} stroke={fg} strokeWidth={s ? 1.6 : 1}
                        strokeDasharray={s === "funil" ? "2 1.5" : l.dashed ? "1.5 1.5" : undefined} />
                      {l.member?.entry && <circle cx={dx} cy={0} r={DOT + 3} fill="none" stroke={fg} strokeOpacity={0.35} />}
                      <text x={dx + dir * 12} dy="0.35em" textAnchor={anchor} fontSize={tier.size} fontWeight={tier.weight === 700 ? 500 : 400}
                        opacity={tier.opacity} className="font-serif" style={{ fontStyle: l.dashed ? "italic" : undefined, fill: l.dashed ? "var(--muted)" : "var(--ink-soft)" }}>
                        {l.dashed ? clip(l.term, 26) : morphSpans(l, root)}
                      </text>
                      {len > 0 && <rect x={dir < 0 ? bx - len : bx} y={-2} width={len} height={4} rx={2} fill={fg} fillOpacity={0.35} />}
                      {l.docs != null && (
                        <text x={dir < 0 ? bx - BAR_W - 8 : bx + BAR_W + 36} dy="0.35em" textAnchor="end" fontSize={11.5} className="tabular-nums"
                          style={{ fill: "var(--muted)" }}>{fmt(l.docs)}</text>
                      )}
                    </motion.g>
                  </g>
                );
              })}
              {it.toggleY != null && (
                <motion.text initial={{ opacity: 0, y: col.y0 + it.toggleY }} animate={{ opacity: ba, y: col.y0 + it.toggleY }}
                  transition={{ y: { duration: 0.35 } }} x={dx + dir * 12} dy="0.35em" textAnchor={anchor} fontSize={12.5} fontWeight={600}
                  style={{ fill: fg, cursor: "pointer" }} onClick={() => toggle(it.b.key)}>
                  {it.open ? "▴ recolher" : `▾ mais ${it.all.length - FOLD_AT}`}
                </motion.text>
              )}
              <motion.g initial={{ opacity: 0, y: hy }} animate={{ opacity: ba, y: hy }} transition={{ y: { duration: 0.35 }, opacity: { delay: 0.2 + i * 0.03 } }}
                style={{ cursor: "pointer" }} {...branchEvents(it)}>
                <rect x={hx - pw / 2} y={-12} width={pw} height={24} rx={12} fill={`var(--tone-${it.tone}-bg)`} stroke={`var(--tone-${it.tone}-bd)`}
                  strokeWidth={1} strokeDasharray={it.b.dashed ? "4 3" : undefined} />
                <text x={hx} dy="0.35em" textAnchor="middle" fontSize={12.5} fontWeight={600} style={{ fill: fg }}>{it.b.label}</text>
              </motion.g>
            </g>
          );
        })}
      </g>
    );
  };

  // as junções e locuções: um tronco do radical para baixo, uma pílula por ramo e os termos em colunas sob ela
  const bandView = () => {
    const band = L.band;
    if (!band) return null;
    const X = L.bandX, Y = L.bandY, cx = L.cx, rb = L.cy + L.radH / 2, busY = Y + 14;
    const fg = `var(--tone-${SIDE_TONE.jun}-fg)`;
    const allDocs = Math.max(...band.items.map((it) => it.b.docs), 0);
    return (
      <g>
        {/* o tronco comum, neutro: cada ramo ganha a sua cor ao se separar */}
        <path d={`M${cx},${rb} L${cx},${busY}`} fill="none" stroke="var(--muted)" strokeOpacity={0.2} strokeLinecap="round"
          strokeWidth={RIBBON(allDocs, maxBranch)} />
        <text x={cx - 16} y={Y - 6} dy="0.35em" textAnchor="end" fontSize={11} fontWeight={700} letterSpacing={2.4}
          style={{ fill: fg, cursor: "pointer" }}
          onClick={() => read(leafForms(band.items.flatMap((it) => it.all)), "Junções e locuções")}>
          <title>Ler os parágrafos do bloco</title>{SECTION_TITLE.jun}
        </text>
        {band.items.map((it, i) => {
          const px = X + it.px, hy = Y + it.hubY, pw = it.b.label.length * 7.4 + 24, ba = branchAlpha(it);
          const fg = `var(--tone-${it.tone}-fg)`;
          const s = Math.sign(px - cx), r = Math.min(12, Math.abs(px - cx) / 2);
          const d = Math.abs(px - cx) < 1 ? `M${cx},${busY} L${cx},${hy - 14}`
            : `M${cx},${busY} L${cx + s * r},${busY} L${px - s * r},${busY} Q${px},${busY} ${px},${busY + r} L${px},${hy - 14}`;
          const bx = (x: number) => x + 12 + band.tw + 14;
          return (
            <g key={it.b.key}>
              <motion.path fill="none" stroke={fg} strokeOpacity={0.18} strokeLinecap="round" strokeLinejoin="round"
                strokeWidth={RIBBON(it.b.docs, maxBranch)} strokeDasharray={it.b.dashed ? "6 6" : undefined}
                initial={{ opacity: 0, d }} animate={{ d, opacity: ba }} transition={{ d: { duration: 0.35 }, opacity: { duration: 0.3, delay: 0.1 + i * 0.03 } }} />
              {/* o bloco do ramo, para os termos em colunas se lerem como um grupo */}
              <rect x={X + it.x0} y={hy + 18} width={it.w} height={Math.max(...it.cells.map((c) => c.y), 0) + ROW / 2 - it.hubY - 14}
                rx={14} fill={`var(--tone-${it.tone}-bg)`} fillOpacity={0.14} opacity={ba} />
              {it.cells.map(({ l, x, y }, j) => {
                const lx = X + x, ly = Y + y, a = alpha(it.b, l), st = status(l);
                const tier = leafTier(l.docs, maxLeaf, l.member?.head);
                const len = l.docs ? (BAR_W * Math.log10(l.docs + 1)) / Math.log10(maxLeaf + 1) : 0;
                return (
                  <motion.g key={l.id} initial={{ opacity: 0, x: lx, y: ly }} animate={{ opacity: a, x: lx, y: ly }}
                    transition={{ x: { duration: 0.35 }, y: { duration: 0.35 }, opacity: { duration: 0.3, delay: 0.3 + j * 0.01 } }} style={{ cursor: "pointer" }}
                    {...leafEvents(it, l)}>
                    <rect x={-10} y={-ROW / 2} width={bx(0) + BAR_W + 46} height={ROW} fill="transparent" />
                    <circle cx={0} cy={0} r={DOT} fill={st === "busca" ? fg : "var(--surface)"} stroke={fg} strokeWidth={st ? 1.6 : 1}
                      strokeDasharray={st === "funil" ? "2 1.5" : l.dashed ? "1.5 1.5" : undefined} />
                    {l.member?.entry && <circle cx={0} cy={0} r={DOT + 3} fill="none" stroke={fg} strokeOpacity={0.35} />}
                    <text x={12} dy="0.35em" fontSize={tier.size} fontWeight={tier.weight === 700 ? 500 : 400} opacity={tier.opacity}
                      className="font-serif" style={{ fontStyle: l.dashed ? "italic" : undefined, fill: l.dashed ? "var(--muted)" : "var(--ink-soft)" }}>
                      {l.dashed ? clip(l.term, 26) : morphSpans(l, root)}
                    </text>
                    {len > 0 && <rect x={bx(0)} y={-2} width={len} height={4} rx={2} fill={fg} fillOpacity={0.35} />}
                    {l.docs != null && (
                      <text x={bx(0) + BAR_W + 36} dy="0.35em" textAnchor="end" fontSize={11.5} className="tabular-nums" style={{ fill: "var(--muted)" }}>{fmt(l.docs)}</text>
                    )}
                  </motion.g>
                );
              })}
              {it.toggleY != null && (
                <text x={X + it.x0 + 10} y={Y + it.toggleY} dy="0.35em" fontSize={12.5} fontWeight={600} opacity={ba}
                  style={{ fill: fg, cursor: "pointer" }} onClick={() => toggle(it.b.key)}>
                  {it.open ? "▴ recolher" : `▾ mais ${it.all.length - FOLD_AT}`}
                </text>
              )}
              <motion.g initial={{ opacity: 0, y: hy }} animate={{ opacity: ba, y: hy }} transition={{ y: { duration: 0.35 }, opacity: { delay: 0.2 + i * 0.03 } }}
                style={{ cursor: "pointer" }} {...branchEvents(it)}>
                <rect x={px - pw / 2} y={-12} width={pw} height={24} rx={12} fill={`var(--tone-${it.tone}-bg)`} stroke={`var(--tone-${it.tone}-bd)`}
                  strokeWidth={1} strokeDasharray={it.b.dashed ? "4 3" : undefined} />
                <text x={px} dy="0.35em" textAnchor="middle" fontSize={12.5} fontWeight={600} style={{ fill: fg }}>{it.b.label}</text>
              </motion.g>
            </g>
          );
        })}
      </g>
    );
  };

  const chip = "rounded-lg border px-2.5 py-1 text-[12px] transition-colors";

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-1.5 rounded-lg border border-line bg-surface px-2.5 py-1 text-[12.5px] focus-within:border-[var(--tone-teal-fg)]">
          <Search size={13} className="text-muted" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Procurar no mapa" className="w-36 bg-transparent outline-none" />
        </label>
        <button onClick={() => setOnlyUsed((v) => !v)}
          className={cx(chip, onlyUsed ? "border-[var(--tone-sage-fg)] bg-[var(--tone-sage-bg)] text-[var(--tone-sage-fg)]" : "border-line text-muted hover:text-ink")}>
          só os da pesquisa
        </button>
        <div className="flex overflow-hidden rounded-lg border border-line text-[12px]">
          {([["freq", "frequência"], ["az", "A–Z"]] as const).map(([k, label]) => (
            <button key={k} onClick={() => setAz(k === "az")}
              className={cx("px-2.5 py-1 transition-colors", (k === "az") === az ? "bg-line/60 text-ink" : "text-muted hover:text-ink")}>{label}</button>
          ))}
        </div>
        {foldable && (
          <button onClick={() => setExpanded(allOpen ? new Set() : new Set(branches.map((b) => b.key)))} className={cx(chip, "border-line text-muted hover:text-ink")}>
            {allOpen ? "recolher tudo" : "expandir tudo"}
          </button>
        )}
      </div>

      <div ref={boxRef} style={{ height: boxH }} className="relative min-w-0 overflow-hidden rounded-xl border border-line bg-paper/40">
        <svg {...pz.svgProps} role="img" aria-label={`Mapa horizontal da família léxica de ${f.headTerm}`} onMouseLeave={() => setHover(null)}>
          <rect x={-L.w} y={-L.h} width={L.w * 3} height={L.h * 3} fill="transparent" onClick={() => setPinned(null)} />
          {side(L.left, -1)}
          {side(L.right, 1)}
          {bandView()}
          <motion.g initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", stiffness: 160, damping: 14 }}
            style={{ transformOrigin: `${L.cx}px ${L.cy}px` }}>
            <rect x={L.cx - RAD_W / 2} y={L.cy - L.radH / 2} width={RAD_W} height={L.radH} rx={22} fill="var(--tone-clay-bg)"
              stroke="var(--tone-clay-bd)" strokeWidth={1.25} />
            <text x={L.cx} y={L.cy - 30} textAnchor="middle" fontSize={11} letterSpacing={2.4} style={{ fill: "var(--tone-clay-fg)" }}>RADICAL</text>
            <text x={L.cx} y={L.cy + 2} textAnchor="middle" fontSize={f.rootDisplay && f.rootDisplay.length > 9 ? 23 : 28} fontWeight={700}
              className="font-serif" style={{ fill: "var(--ink)" }}>{f.rootDisplay}‑</text>
            <text x={L.cx} y={L.cy + 26} textAnchor="middle" fontSize={13.5} className="font-serif" style={{ fill: "var(--ink-soft)" }}>
              {clip(f.headTerm ?? "", 22)}
            </text>
            {etymon && (
              <text x={L.cx} y={L.cy + 46} textAnchor="middle" fontSize={12} className="font-serif" style={{ fill: "var(--muted)" }}>
                {etymon.lang} <tspan fontStyle="italic">{etymon.word}</tspan>
              </text>
            )}
          </motion.g>
        </svg>
        <ZoomControls pz={pz} />
      </div>
    </div>
  );
}

/** Card único do Mapa da família com seletor superior para alternar o gráfico central (Radial / Horizontal). */
function FamilyMapCard({ f, cognates, tones, used, glosses, labels, etymon, onResearch, initialMode = "radial" }: {
  f: FamilyResult; cognates: string[]; tones: Map<string, Tone>; used: Map<string, Usage>; glosses?: Map<string, string>;
  labels: Map<string, string>; etymon?: { lang: string; word: string } | null; onResearch?: (t: string) => void; initialMode?: MapMode;
}) {
  const [mode, setMode] = useState<MapMode>(initialMode);
  const branches = useMemo(() => buildBranches(f, cognates, tones), [f, cognates, tones]);
  const [hover, setHover] = useState<Focus>(null);
  const [pinned, setPinned] = useState<Focus>(null);
  const focus = hover ?? pinned;
  const hasCognates = branches.some((b) => b.key === "cognato");

  return (
    <ToneCard
      tone={mode === "radial" ? "plum" : "teal"}
      fixedTone
      title="Mapa da família"
      icon={mode === "radial" ? <TreeDeciduous size={14} /> : <ListTree size={14} />}
      aside={
        <div className="flex flex-wrap items-center gap-3">
          <span className="hidden text-xs text-muted sm:inline">
            {mode === "radial" ? "prefixos à esquerda · sufixos à direita" : "das palavras ao radical, como um funil"}
          </span>
          <div role="tablist" aria-label="Formato do mapa da família"
            className="inline-flex rounded-xl border border-line bg-paper/70 p-0.5 text-[12px]">
            {([
              ["radial", "Radial", <TreeDeciduous key="r" size={13} />],
              ["horizontal", "Horizontal", <ListTree key="h" size={13} />],
            ] as const).map(([k, label, ic]) => (
              <button key={k} type="button" role="tab" aria-selected={mode === k}
                onClick={() => { setMode(k); setHover(null); }}
                className={cx("inline-flex items-center gap-1.5 rounded-[10px] px-2.5 py-1 font-medium transition-colors",
                  mode === k ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink")}>
                {ic}{label}
              </button>
            ))}
          </div>
        </div>
      }
    >
      <div className="@container">
        <div className="grid gap-4 @4xl:grid-cols-[minmax(0,1fr)_17rem]">
          {mode === "radial" ? (
            <FamilyRadialChart f={f} branches={branches} focus={focus} used={used} setHover={setHover} setPinned={setPinned} />
          ) : (
            <FamilyHorizontalChart f={f} branches={branches} focus={focus} used={used} etymon={etymon} setHover={setHover} setPinned={setPinned} />
          )}
          <FocusPanel focus={focus} pinned={!!pinned && !hover} f={f} labels={labels} used={used} glosses={glosses} onResearch={onResearch}
            branches={branches} hasCognates={hasCognates}
            extra={mode === "horizontal" ? (
              <>
                <p className="font-serif text-[13px]">
                  <span style={{ color: "var(--tone-rose-fg)" }}>prefixo</span> · <span style={{ color: "var(--tone-clay-fg)" }}>radical</span> ·{" "}
                  <span style={{ color: "var(--tone-sage-fg)" }}>sufixo</span>
                </p>
                <p className="flex items-center gap-2">
                  <svg width={16} height={8} className="shrink-0"><rect x={0} y={2} width={16} height={4} rx={2} fill="var(--tone-sage-fg)" fillOpacity={0.35} /></svg>
                  barra e número = parágrafos
                </p>
              </>
            ) : undefined} />
        </div>
      </div>
    </ToneCard>
  );
}

// ---------- tabela de formação ----------

const SUF_LABEL: Record<string, string> = {
  ologia: "‑logia", ologico: "‑lógico", ologo: "‑logo", grafia: "‑grafia", grama: "‑grama", metria: "‑metria", filia: "‑filia", fobia: "‑fobia",
  patia: "‑patia", terapia: "‑terapia", idade: "‑idade", ismo: "‑ismo", istico: "‑ístico", ista: "‑ista", mente: "‑mente", dor: "‑dor",
  cao: "‑ção", vel: "‑vel", nte: "‑nte", ndo: "‑ndo", ado: "‑ado", al: "‑al", ico: "‑ico", ar: "‑ar", "?": "outras",
};

/** Uma forma possível para a lacuna: o prefixo da linha diante da palavra sem prefixo da coluna (com a elisão de -a/-o diante de vogal). */
function guess(prefixes: string[], word: string) {
  const w = word.toLowerCase();
  return prefixes.reduceRight((acc, p) => (/[ao]$/.test(p) && /^[aeiouáéíóú]/.test(acc) ? p.slice(0, -1) : p) + acc, w);
}

/** Prefixos nas linhas, sufixos nas colunas: cada célula é a palavra formada; as vazias são combinações ainda não usadas. */
function FormationTable({ f, used }: { f: FamilyResult; used: Map<string, Usage> }) {
  const [hover, setHover] = useState<{ r: string; c: string } | null>(null);
  const T = useMemo(() => {
    const members = (f.members ?? []).filter((m) => m.kind !== "composto" && m.suffix !== "+");
    const cells = new Map<string, FamilyMember[]>();
    const rowDocs = new Map<string, number>(), colDocs = new Map<string, number>();
    for (const m of members) {
      const r = m.prefixes.join("+"), c = m.suffix ?? "";
      const k = `${r}|${c}`;
      cells.set(k, [...(cells.get(k) ?? []), m].sort((a, b) => Number(b.head) - Number(a.head) || b.docs - a.docs));
      rowDocs.set(r, (rowDocs.get(r) ?? 0) + m.docs);
      colDocs.set(c, (colDocs.get(c) ?? 0) + m.docs);
    }
    const order = (m: Map<string, number>, last?: string) => [...m.keys()].sort((a, b) =>
      Number(a !== "") - Number(b !== "") || Number(a === last) - Number(b === last) || (m.get(b) ?? 0) - (m.get(a) ?? 0));
    const rows = order(rowDocs), cols = order(colDocs, "?");
    const max = Math.max(1, ...members.map((m) => m.docs));
    let gaps = 0;
    for (const r of rows) for (const c of cols) if (!cells.has(`${r}|${c}`) && r && c !== "?" && cells.has(`|${c}`)) gaps++;
    return { cells, rows, cols, max, gaps, n: members.length };
  }, [f]);
  const root = f.root ?? "";
  const heat = (docs: number) => Math.round(10 + (55 * Math.log10(docs + 1)) / Math.log10(T.max + 1));
  const on = (r: string, c: string) => hover && (hover.r === r || hover.c === c);
  if (!T.n) return null;

  return (
    <ToneCard tone="olive" fixedTone title="Tabela de formação" icon={<Table2 size={14} />}
      aside={<span className="text-xs text-muted">prefixo × sufixo · as células vazias são combinações possíveis</span>}>
      <div className="overflow-x-auto pb-1">
        <table className="border-separate border-spacing-1 text-[12.5px]" onMouseLeave={() => setHover(null)}>
          <thead>
            <tr>
              <th className="sticky left-0 z-[1] bg-surface px-2 text-left align-bottom">
                <span className="rounded-full border border-[var(--tone-clay-bd)] bg-[var(--tone-clay-bg)] px-2.5 py-0.5 font-serif text-[13px] font-bold text-[var(--tone-clay-fg)]">
                  {f.rootDisplay}‑
                </span>
              </th>
              {T.cols.map((c) => (
                <th key={c} className="px-1 pb-1 text-center">
                  <span className={cx("inline-block rounded-full border px-2.5 py-0.5 text-[12px] font-bold transition-colors",
                    hover?.c === c ? "border-[var(--tone-sage-fg)] bg-[var(--tone-sage-bg)] text-[var(--tone-sage-fg)]" : "border-[var(--tone-sage-bd)] text-[var(--tone-sage-fg)]")}>
                    {c ? SUF_LABEL[c] ?? `‑${c}` : "sem sufixo"}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {T.rows.map((r) => (
              <tr key={r}>
                <th className="sticky left-0 z-[1] bg-surface pr-2 text-right">
                  <span className={cx("inline-block rounded-full border px-2.5 py-0.5 text-[12px] font-bold whitespace-nowrap transition-colors",
                    hover?.r === r ? "border-[var(--tone-rose-fg)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]" : "border-[var(--tone-rose-bd)] text-[var(--tone-rose-fg)]")}>
                    {r ? r.split("+").map((p) => `${p}‑`).join("") : "sem prefixo"}
                  </span>
                </th>
                {T.cols.map((c) => {
                  const ms = T.cells.get(`${r}|${c}`);
                  const base = T.cells.get(`|${c}`)?.[0];
                  if (!ms) {
                    const g = r && c !== "?" && base ? guess(r.split("+"), base.term) : null;
                    return (
                      <td key={c} onMouseEnter={() => setHover({ r, c })}
                        title={g ? `«${g}»: combinação ainda não registrada nas obras (forma possível)` : undefined}
                        className={cx("min-w-[7.5rem] rounded-lg border border-dashed px-2 py-1.5 text-center transition-colors",
                          on(r, c) ? "border-line bg-line/25" : "border-line/60")}>
                        {g ? <span className="font-serif text-[12px] text-muted/70 italic">{g}</span> : <span className="text-muted/40">·</span>}
                      </td>
                    );
                  }
                  const m = ms[0], u = used.get(foldWords(m.form));
                  return (
                    <td key={c} onMouseEnter={() => setHover({ r, c })}
                      title={ms.map((x) => `${x.term}: ${fmt(x.docs)} parágrafos`).join("\n")}
                      style={{ background: `color-mix(in srgb, var(--tone-clay-bd) ${heat(m.docs)}%, transparent)` }}
                      className={cx("min-w-[7.5rem] rounded-lg px-2 py-1.5 text-center transition-shadow", on(r, c) && "ring-1 ring-[var(--tone-clay-fg)]/40")}>
                      <div className="flex items-center justify-center gap-1">
                        {u && <span className={cx("size-2 shrink-0 rounded-full border border-[var(--tone-sage-fg)]", u === "busca" && "bg-[var(--tone-sage-fg)]")} />}
                        <Morph m={m} root={root} size={cx("text-[13px]", m.head && "font-bold")} />
                      </div>
                      <div className="text-[11px] text-muted tabular-nums">
                        {fmt(m.docs)}{ms.length > 1 && <span className="ml-1">· +{ms.length - 1}</span>}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[12px] text-muted">
        <b className="text-ink">{T.n}</b> formas em <b className="text-ink">{T.rows.length}</b> linhas de prefixo × <b className="text-ink">{T.cols.length}</b> colunas
        de sufixo. A cor mais forte indica mais parágrafos; <b className="text-ink">{T.gaps}</b> células vazias trazem uma forma possível (em itálico), um ponto de
        partida para neologismos. Os compostos e as locuções ficam no mapa.
      </p>
    </ToneCard>
  );
}

/** O card ao lado dos dois mapas: sem foco, o resumo e a legenda; com o mouse num termo ou num ramo, os dados dele
 *  (o clique fixa). `extra`: linhas a mais da legenda (as do mapa horizontal). */
function FocusPanel({ focus, pinned, f, labels, used, glosses, onResearch, branches, hasCognates = false, extra }: {
  focus: Focus; pinned: boolean; f: FamilyResult; labels: Map<string, string>; used: Map<string, Usage>;
  glosses?: Map<string, string>; onResearch?: (t: string) => void; branches: Branch[]; hasCognates?: boolean; extra?: ReactNode;
}) {
  const root = f.root ?? "";
  const byForm = new Map((f.members ?? []).map((m) => [m.form, m]));
  if (!focus) {
    const total = branches.reduce((s, b) => s + b.leaves.length + b.hidden.length, 0);
    return (
      <aside className="space-y-3 self-start rounded-xl border border-line bg-paper/60 p-4 text-[12.5px] text-muted">
        <p className="text-ink-soft">
          <b className="text-ink">{total}</b> parentes em <b className="text-ink">{branches.length}</b> ramos. Passe o mouse num termo ou num ramo;
          clique para fixar e ler os parágrafos no painel.
        </p>
        {extra}
        <Legend sized={!extra} hasCognates={hasCognates} />
      </aside>
    );
  }
  const b = focus.branch;
  const style = toneVars(b.tone);
  if (focus.kind === "branch") {
    const all = [...b.leaves, ...b.hidden];
    return (
      <aside style={style} className="self-start rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] p-4">
        <div className="text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">Ramo {pinned && "· fixado"}</div>
        <div className="font-serif text-2xl font-semibold text-[var(--tone)]">{b.label}</div>
        <p className="mb-3 text-[12.5px] text-ink-soft">{b.meaning}</p>
        <ul className="max-h-80 space-y-1 overflow-auto pr-1 text-[13px]">
          {all.map((l) => (
            <li key={l.id} className="flex items-baseline justify-between gap-2">
              <span className="font-serif text-ink">{l.term}</span>
              {l.docs != null && <span className="text-[11px] text-muted tabular-nums">{fmt(l.docs)}</span>}
            </li>
          ))}
        </ul>
      </aside>
    );
  }
  const l = focus.leaf;
  const m = l.member;
  const u = used.get(foldWords(m?.form ?? l.term));
  const gloss = glosses?.get(foldWords(m?.form ?? l.term)) ?? glosses?.get(foldWords(l.term));
  // a linhagem: o termo e os ancestrais até a cabeça; e onde ele aparece, obra a obra
  const line: string[] = [];
  for (let x = m, seen = new Set<string>(); x && !seen.has(x.form); x = x.parent ? byForm.get(x.parent) : undefined) {
    seen.add(x.form);
    line.unshift(x.term);
  }
  const perWork = m && f.heat?.counts[m.form] ? Object.entries(f.heat.counts[m.form]).filter(([, n]) => n > 0).sort((x, y) => y[1] - x[1]) : [];
  return (
    <aside style={style} className="self-start rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] p-4">
      <div className="text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">{b.label} {pinned && "· fixado"}</div>
      <div className="mt-1 leading-tight">{m ? <Morph m={m} root={root} size="text-[1.6rem]" /> : <span className="font-serif text-[1.4rem] text-ink">{l.term}</span>}</div>
      <p className="mt-1 text-[12.5px] text-ink-soft">{gloss || b.meaning}</p>
      <dl className="mt-3 space-y-1 text-[12.5px]">
        {l.docs != null && <div><dt className="inline text-muted">Parágrafos nas obras: </dt><dd className="inline font-semibold text-ink tabular-nums">{fmt(l.docs)}</dd></div>}
        {m && m.corpus > 0 && <div><dt className="inline text-muted">No corpus inteiro: </dt><dd className="inline text-ink tabular-nums">{fmt(m.corpus)}</dd></div>}
        {m?.parent && line.length < 3 && <div><dt className="inline text-muted">Deriva de: </dt><dd className="inline font-serif text-ink">{byForm.get(m.parent)?.term ?? m.parent}</dd></div>}
        {m && m.prefixes.length > 1 && <div><dt className="inline text-muted">Prefixos: </dt><dd className="inline text-ink">{m.prefixes.map((p) => `${p}-`).join(" + ")}</dd></div>}
      </dl>
      {line.length > 2 && <p className="mt-2 border-t border-[var(--tone-bd)] pt-2 font-serif text-[12.5px] text-ink-soft">{line.join(" → ")}</p>}
      {perWork.length > 0 && (
        <ul className="mt-2 space-y-0.5 border-t border-[var(--tone-bd)] pt-2 text-[11.5px]">
          {perWork.map(([w, n]) => (
            <li key={w} className="flex justify-between gap-2"><span className="truncate text-muted">{labels.get(w) ?? w}</span><span className="text-ink tabular-nums">{fmt(n)}</span></li>
          ))}
        </ul>
      )}
      <div className="mt-3 flex flex-wrap gap-1.5 text-[11px]">
        {m?.head && <Badge icon={<Crown size={10} />}>termo-cabeça</Badge>}
        {m?.entry && !m.head && <Badge icon={<BookOpen size={10} />}>verbete próprio no tesauro</Badge>}
        {u === "busca" && <Badge icon={<Search size={10} />}>na busca</Badge>}
        {u === "funil" && <Badge>lido no funil</Badge>}
        {l.dashed && <Badge>fora do corpus</Badge>}
      </div>
      {onResearch && !l.dashed && !m?.head && (
        <button onClick={() => onResearch(l.term)}
          className="mt-4 inline-flex items-center gap-1.5 rounded-lg border border-[var(--tone-bd)] bg-surface px-2.5 py-1 text-[12.5px] text-[var(--tone)] hover:bg-[var(--tone-bg)]">
          <Search size={12} />Pesquisar «{l.term}»
        </button>
      )}
    </aside>
  );
}

function Badge({ icon, children }: { icon?: ReactNode; children: ReactNode }) {
  return <span className="inline-flex items-center gap-1 rounded-full border border-[var(--tone-bd)] bg-surface px-2 py-0.5 text-[var(--tone)]">{icon}{children}</span>;
}

/** `sized`: o tamanho do círculo diz os parágrafos (no mapa redondo; no horizontal, dizem a barra e o número). */
function Legend({ sized = true, hasCognates = false }: { sized?: boolean; hasCognates?: boolean }) {
  const dot = (fill: string, stroke: string, dash?: string, r = 6) => (
    <svg width={16} height={16} className="shrink-0"><circle cx={8} cy={8} r={r} fill={fill} stroke={stroke} strokeWidth={1.8} strokeDasharray={dash} /></svg>
  );
  const fg = "var(--tone-sage-fg)", bg = "var(--tone-sage-bg)";
  return (
    <ul className="space-y-1.5">
      <li className="flex items-center gap-2">{dot(fg, fg)}entrou na busca</li>
      <li className="flex items-center gap-2">{dot(bg, fg, "2.5 2")}lido no funil</li>
      <li className="flex items-center gap-2">{dot(bg, fg)}não usado na pesquisa</li>
      <li className="flex items-center gap-2">
        <svg width={16} height={16} className="shrink-0"><circle cx={8} cy={8} r={4} fill={bg} stroke={fg} /><circle cx={8} cy={8} r={7} fill="none" stroke={fg} strokeOpacity={0.4} /></svg>
        verbete próprio no tesauro
      </li>
      {hasCognates && <li className="flex items-center gap-2">{dot("none", "var(--muted)", "2 2", 4)}cognato, fora do corpus</li>}
      {sized && <li className="flex items-center gap-2">
        <svg width={16} height={16} className="shrink-0"><circle cx={4} cy={8} r={2.5} fill={bg} stroke={fg} /><circle cx={11} cy={8} r={4.5} fill={bg} stroke={fg} /></svg>
        tamanho = parágrafos
      </li>}
    </ul>
  );
}

// ---------- cards ----------

function Stat({ icon, value, label, tone }: { icon: ReactNode; value: ReactNode; label: string; tone: Tone }) {
  return (
    <div style={toneVars(tone)} className="flex items-center gap-2.5 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-2">
      <span className="text-[var(--tone)]">{icon}</span>
      <div>
        <div className="font-serif text-xl leading-none font-semibold text-ink tabular-nums">{value}</div>
        <div className="mt-0.5 text-[11px] text-muted">{label}</div>
      </div>
    </div>
  );
}

function Anatomy({ f, ety, used, sources }: {
  f: FamilyResult; ety: ReturnType<typeof parseEtymology>; used: Map<string, Usage>; sources: number;
}) {
  const members = f.members ?? [];
  const head = members.find((m) => m.head);
  const docs = members.reduce((s, m) => s + m.docs, 0);
  // palavras e locuções da família que a pesquisa usou (as expressões irmãs entram como locuções)
  const inSearch = members.filter((m) => used.has(foldWords(m.form))).length + (f.phrases ?? []).filter((p) => used.has(foldWords(p.term))).length;
  const withHits = f.heat ? f.heat.sources.filter((s) => f.heat!.forms.some((x) => (f.heat!.counts[x]?.[s] ?? 0) > 0)).length : null;
  const blocks = ety?.parts.length ? ety.parts : null;
  return (
    <ToneCard tone="clay" fixedTone title="Anatomia da palavra" icon={<Dna size={14} />}
      aside={f.word && f.headTerm && foldWords(f.headTerm) !== f.word ? <span className="text-xs text-muted">família de «{(f.baseTerm ?? f.word).toLowerCase()}»</span> : null}>
      <div className="flex flex-wrap items-stretch gap-2">
        {blocks ? blocks.map((p, i) => {
          const tone = anatomyTone(blocks, i);
          return (
            <motion.div key={i} style={toneVars(tone)} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.08 }}
              className="max-w-[17rem] min-w-[7rem] flex-1 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-2">
              <div className="font-serif text-2xl font-semibold text-[var(--tone)]">{p.el}</div>
              <div className="mt-0.5 text-[12px] leading-snug text-ink-soft">{p.gloss}</div>
            </motion.div>
          );
        }) : head && (
          <div className="font-serif text-3xl"><Morph m={head} root={f.root ?? ""} size="text-3xl" /></div>
        )}
      </div>
      {(ety?.formation || ety?.etymon) && (
        <p className="mt-3 text-[13px] leading-relaxed text-ink-soft">
          {ety.etymon && <span className="mr-2 rounded-md bg-paper px-1.5 py-0.5 font-serif text-ink italic">{ety.etymon.lang} {ety.etymon.word}</span>}
          {ety.formation}
        </p>
      )}
      {!ety && <p className="mt-2 text-[12.5px] text-muted">A etimologia aparece aqui quando o card Etimologia (aba Terminologia) foi gerado.</p>}
      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat tone="sage" icon={<TreeDeciduous size={18} />} value={members.length + (f.phrases?.length ?? 0)} label="parentes de forma" />
        <Stat tone="sky" icon={<Quote size={18} />} value={fmt(docs)} label="parágrafos somados" />
        <Stat tone="amber" icon={<Library size={18} />} value={withHits != null ? `${withHits}/${sources}` : sources || "todas"} label="obras com a família" />
        <Stat tone="rose" icon={<Search size={18} />} value={inSearch} label="usados na pesquisa" />
      </div>
    </ToneCard>
  );
}

function Lineage({ f, ety }: { f: FamilyResult; ety: ReturnType<typeof parseEtymology> }) {
  const by = new Map((f.members ?? []).map((m) => [m.form, m]));
  const chain = (f.lineage ?? []).map((x) => by.get(x)).filter((m): m is FamilyMember => !!m);
  if (chain.length < 2) return null;
  return (
    <ToneCard tone="amber" fixedTone title="Linhagem" icon={<GitFork size={14} />}
      aside={<span className="text-xs text-muted">a cadeia de derivação mais longa</span>}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-3">
        {ety?.etymon && (
          <>
            <div className="rounded-xl border border-dashed border-line px-3 py-1.5 text-center">
              <div className="font-serif text-[15px] text-muted italic">{ety.etymon.word}</div>
              <div className="text-[10.5px] text-muted">{ety.etymon.lang === "gr." ? "grego" : "latim"}</div>
            </div>
            <ArrowRight size={16} className="text-muted" />
          </>
        )}
        {chain.map((m, i) => (
          <motion.div key={m.form} className="flex items-center gap-2" initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.12 }}>
            {i > 0 && <ArrowRight size={16} className="text-[var(--tone)]" />}
            <div className={cx("rounded-xl border px-3 py-1.5 text-center", i === 0 ? "border-[var(--tone-bd)] bg-[var(--tone-bg)]" : "border-line bg-surface")}>
              <Morph m={m} root={f.root ?? ""} size="text-[17px]" />
              <div className="text-[10.5px] text-muted tabular-nums">{fmt(m.docs)} parágrafos</div>
            </div>
          </motion.div>
        ))}
      </div>
      <p className="mt-3 text-[11.5px] text-muted">
        Cores: <span style={{ color: "var(--tone-rose-fg)" }}>prefixos</span> · <b style={{ color: "var(--tone-clay-fg)" }}>radical</b> · <span style={{ color: "var(--tone-sage-fg)" }}>final e sufixos</span>
      </p>
    </ToneCard>
  );
}

function Affixes({ title, icon, tone, branches, prefix, tones, members }: {
  title: string; icon: ReactNode; tone: Tone; branches: FamilyResult["prefixes"]; prefix: "p" | "s"; tones: Map<string, Tone>; members: FamilyMember[];
}) {
  const [all, setAll] = useState(false);
  const read = useContext(ReadCtx);
  if (!branches?.length) return null;
  const by = new Map(members.map((m) => [m.form, m]));
  const max = Math.max(1, ...branches.map((b) => b.docs));
  const shown = all ? branches : branches.slice(0, AFFIX_ROWS);
  return (
    <ToneCard tone={tone} fixedTone title={title} icon={icon} aside={<span className="text-xs text-muted">{branches.length}</span>}>
      <ul className="space-y-2.5">
        {shown.map((b, i) => {
          const t = tones.get(`${prefix}:${b.key}`) ?? tone;
          return (
            <li key={b.key} style={toneVars(t)} title="Ler os parágrafos deste afixo no painel"
              className="-mx-1.5 cursor-pointer rounded-lg px-1.5 py-0.5 transition-colors hover:bg-[var(--tone-bg)]"
              onClick={() => read(b.forms.map((x) => by.get(x)?.term ?? x), `${title}: ${b.label}`)}>
              <div className="flex items-baseline gap-2">
                <span className="w-16 shrink-0 font-serif text-[15px] font-semibold text-[var(--tone)]">{b.label}</span>
                <span className="min-w-0 flex-1 truncate text-[12px] text-ink-soft">{b.meaning}</span>
                <span className="text-[11px] text-muted tabular-nums">{b.forms.length} · {fmt(b.docs)}</span>
              </div>
              <div className="mt-1 ml-16 h-1.5 overflow-hidden rounded-full bg-line/50">
                <motion.div className="h-full rounded-full bg-[var(--tone)]" initial={{ width: 0 }} animate={{ width: `${Math.max(3, (b.docs / max) * 100)}%` }}
                  transition={{ duration: 0.6, delay: i * 0.04 }} />
              </div>
              <p className="mt-1 ml-16 font-serif text-[12.5px] leading-snug text-muted">
                {b.forms.slice(0, 6).map((x) => by.get(x)?.term ?? x).join(" · ")}{b.forms.length > 6 ? ` · +${b.forms.length - 6}` : ""}
              </p>
            </li>
          );
        })}
      </ul>
      {branches.length > AFFIX_ROWS && (
        <button onClick={() => setAll((a) => !a)} className="mt-3 text-xs text-muted hover:text-[var(--tone)]">
          {all ? "mostrar menos" : `mostrar todos (${branches.length})`}
        </button>
      )}
    </ToneCard>
  );
}

function Chip({ term, n, tone, solid }: { term: string; n?: number; tone: Tone; solid?: boolean }) {
  const read = useContext(ReadCtx);
  return (
    <button type="button" style={toneVars(tone)} onClick={() => read([term], term)} title="Ler os parágrafos no painel"
      className={cx("inline-flex items-baseline gap-1.5 rounded-lg border px-2 py-0.5 text-[13px] transition-colors hover:border-[var(--tone)]",
        solid ? "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-ink" : "border-dashed border-[var(--tone-bd)] text-ink-soft")}>
      <span className="font-serif">{term}</span>
      {n != null && <span className="text-[11px] text-muted tabular-nums">{fmt(n)}</span>}
    </button>
  );
}

function InResearch({ f, used }: { f: FamilyResult; used: Map<string, Usage> }) {
  const members = [...(f.members ?? [])].sort((a, b) => b.docs - a.docs);
  const groups = ([
    ["Na busca", "clay", members.filter((m) => used.get(foldWords(m.form)) === "busca"), true],
    ["Lidos no funil", "sage", members.filter((m) => used.get(foldWords(m.form)) === "funil"), true],
    ["Fora da pesquisa", "lav", members.filter((m) => !used.has(foldWords(m.form))), false],
  ] as [string, Tone, FamilyMember[], boolean][]).filter(([, , list]) => list.length > 0);
  if (!groups.length) return null;
  return (
    <ToneCard tone="rose" fixedTone title="A família na pesquisa" icon={<Search size={14} />}>
      <div className="space-y-3">
        {groups.map(([label, tone, list, solid]) => (
          <div key={label}>
            <div className="mb-1 text-[11px] font-semibold tracking-wide text-muted uppercase">{label} <span className="font-normal">· {list.length}</span></div>
            <div className="flex flex-wrap gap-1.5">
              {list.slice(0, 14).map((m) => <Chip key={m.form} term={m.term} n={m.docs} tone={tone} solid={solid} />)}
              {list.length > 14 && <span className="self-center text-[12px] text-muted">+{list.length - 14}</span>}
            </div>
          </div>
        ))}
      </div>
      <p className="mt-3 text-[11.5px] text-muted">Os de fora podem entrar pela porteira em Auto (Ajustes › Busca nas obras).</p>
    </ToneCard>
  );
}

function Phrases({ f }: { f: FamilyResult }) {
  const comp = (f.members ?? []).filter((m) => m.kind === "composto");
  if (!f.phrases?.length && !comp.length) return null;
  return (
    <ToneCard tone="sky" fixedTone title="Locuções e compostos" icon={<Sprout size={14} />}>
      {!!f.phrases?.length && (
        <div className="flex flex-wrap gap-1.5">{f.phrases.map((p) => <Chip key={p.form} term={p.term} n={p.docs} tone="sky" solid />)}</div>
      )}
      {!!comp.length && (
        <>
          <div className="mt-3 mb-1 text-[11px] font-semibold tracking-wide text-muted uppercase">Junções com outra palavra</div>
          <div className="flex flex-wrap gap-1.5">{comp.map((m) => <Chip key={m.form} term={m.term} n={m.docs} tone="olive" />)}</div>
        </>
      )}
    </ToneCard>
  );
}

function Heat({ f, labels }: { f: FamilyResult; labels: Map<string, string> }) {
  const h = f.heat;
  if (!h || h.sources.length < 2 || !h.forms.length) return null;
  const by = new Map((f.members ?? []).map((m) => [m.form, m]));
  const max = Math.max(1, ...h.forms.flatMap((x) => h.sources.map((s) => h.counts[x]?.[s] ?? 0)));
  return (
    <ToneCard tone="indigo" fixedTone title="Família × obras" icon={<Grid3x3 size={14} />}
      aside={<span className="text-xs text-muted">parágrafos de cada parente em cada obra</span>}>
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-[3px] text-[12.5px]">
          <thead>
            <tr>
              <th />
              {h.sources.map((s) => (
                <th key={s} title={labels.get(s) ?? s} className="max-w-[7rem] truncate px-1 pb-1 text-center text-[11px] font-semibold text-muted">
                  {labels.get(s) ?? s.toUpperCase()}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {h.forms.map((x) => (
              <tr key={x}>
                <td className="pr-2 font-serif whitespace-nowrap text-ink">{by.get(x)?.term ?? x}</td>
                {h.sources.map((s) => {
                  const n = h.counts[x]?.[s] ?? 0;
                  const pct = n ? 12 + 78 * Math.sqrt(n / max) : 0;
                  return (
                    <td key={s} className="min-w-[3.2rem] rounded-md text-center tabular-nums"
                      style={{ background: n ? `color-mix(in srgb, var(--tone-indigo-fg) ${pct}%, transparent)` : "var(--paper)",
                        color: pct > 55 ? "var(--surface)" : n ? "var(--ink)" : "var(--muted)" }}>
                      {n ? fmt(n) : "·"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </ToneCard>
  );
}

// ---------- aba ----------

export function FamilyView({ research, term, family, modules, allSources, onResearch, initialMode = "radial" }: {
  research: Research;
  term: string;
  family: { data?: FamilyResult; error?: string };
  modules: Record<string, { content?: string } | undefined>;
  allSources: { indexId: string; label: string }[];
  onResearch?: (t: string) => void;
  initialMode?: MapMode;
}) {
  const f = family.data;
  const ety = useMemo(() => parseEtymology(modules.etimologia?.content), [modules.etimologia?.content]);
  const cognates = useMemo(() => parseCognates(modules.cognatos?.content), [modules.cognatos?.content]);
  const used = useMemo(() => usageMap(research, term), [research, term]);
  const neoGlosses = useMemo(() => {
    const map = new Map<string, string>();
    const neo = research.result?.parts?.find((p) => foldWords(p.term) === foldWords(term))?.neologia ?? research.result?.neologia;
    for (const d of neo?.derived ?? []) {
      if (d.gloss) {
        map.set(foldWords(d.form), d.gloss);
        if (d.term) map.set(foldWords(d.term), d.gloss);
      }
    }
    for (const g of neo?.locutions?.groups ?? []) {
      for (const it of g.items ?? []) {
        if (it.gloss) map.set(foldWords(it.form), it.gloss);
      }
    }
    return map;
  }, [research.result, term]);
  const tones = useMemo(() => {
    const t = new Map<string, Tone>();
    (f?.prefixes ?? []).forEach((b, i) => t.set(`p:${b.key}`, PRE_TONES[i % PRE_TONES.length]));
    (f?.suffixes ?? []).forEach((b, i) => t.set(`s:${b.key}`, SUF_TONES[i % SUF_TONES.length]));
    return t;
  }, [f]);
  const labels = useMemo(() => new Map(allSources.map((s) => [s.indexId, s.label])), [allSources]);
  const [reading, setReading] = useState<ReadSpec | null>(null);
  const read = useCallback((forms: string[], title: string) => {
    if (forms.length) setReading({ id: `${title}|${forms.join("|")}`, title, forms: forms.slice(0, 40), withForms: [] });
  }, []);

  if (family.error) return <p className="text-sm text-[var(--tone-rose-fg)]">Família léxica indisponível: {family.error}</p>;
  if (!f) return <Skeleton lines={8} />;
  if (!f.found || !f.members?.length) {
    return <p className="text-sm text-muted">O Thesaurus não traz uma família de formas para «{term}».</p>;
  }
  const scope = (f.scope ?? []).length;
  return (
    <ReadCtx.Provider value={read}>
    {/* painel de leitura: o painel lateral padrão das abas; clique num termo, ramo ou bloco */}
    <SidePanelLayout storageKey="dr.familyReadWidth" label="painel de leitura"
      panel={<ReadingPane spec={reading} sources={f.scope ?? []} />}>
    <div className="space-y-5">
      {f.via && (
        <p className="px-1 text-sm text-muted">
          «{f.via.term}» não é termo do Thesaurus: esta é a família da palavra-chave <b className="text-ink">{f.via.key}</b>.
          As expressões irmãs do corpus («X dos {f.via.key.toLowerCase()}», «{f.via.key.toLowerCase()} Y») estão entre as locuções.
        </p>
      )}
      <Anatomy f={f} ety={ety} used={used} sources={scope} />
      <FamilyMapCard f={f} cognates={cognates} tones={tones} used={used} glosses={neoGlosses} labels={labels} etymon={ety?.etymon} onResearch={onResearch} initialMode={initialMode} />
      <FormationTable f={f} used={used} />
      <Lineage f={f} ety={ety} />
      <div className="grid gap-5 md:grid-cols-2">
        <Affixes title="Prefixos" icon={<span className="font-serif text-[13px] font-bold">a‑</span>} tone="rose" branches={f.prefixes} prefix="p" tones={tones} members={f.members} />
        <Affixes title="Sufixos" icon={<span className="font-serif text-[13px] font-bold">‑a</span>} tone="sage" branches={f.suffixes} prefix="s" tones={tones} members={f.members} />
      </div>
      <div className="grid gap-5 md:grid-cols-2">
        <InResearch f={f} used={used} />
        <Phrases f={f} />
      </div>
      <Heat f={f} labels={labels} />
    </div>
    </SidePanelLayout>
    </ReadCtx.Provider>
  );
}
