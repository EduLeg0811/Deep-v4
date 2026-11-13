/** O cálculo do mapa da família (aba Família Léxica): os ramos a partir da família e as posições do mapa horizontal,
 *  sem React, para poder ser testado. O desenho fica em components/FamilyView.tsx. */
import type { Tone } from "./tones";
import type { FamilyMember, FamilyResult } from "./types";

export const LEAVES_MAX = 7; // folhas por ramo no mapa (as demais ficam no painel do ramo)
export const PRE_MAX = 6, SUF_MAX = 5; // ramos de prefixo e de sufixo no mapa; os mais raros juntam-se em «outros»

export interface Leaf { id: string; term: string; docs?: number; member?: FamilyMember; dashed?: boolean }
export interface Branch { key: string; label: string; meaning: string; tone: Tone; leaves: Leaf[]; hidden: Leaf[]; docs: number; dashed?: boolean }

// os ramos em quatro grupos (flexões no alto, sufixos à direita, junções embaixo, prefixos à esquerda), com um vão entre eles
export type Group = "base" | "suf" | "jun" | "pre";
export const groupOf = (key: string): Group => (key === "base" ? "base" : key.startsWith("s:") ? "suf" : key.startsWith("p:") ? "pre" : "jun");

export function buildBranches(f: FamilyResult, _cognates: string[], tones: Map<string, Tone>): Branch[] {
  const members = f.members ?? [];
  const by = new Map(members.map((m) => [m.form, m]));
  const leaf = (m: FamilyMember): Leaf => ({ id: m.form, term: m.term, docs: m.docs, member: m });
  const branch = (key: string, label: string, meaning: string, tone: Tone, all: Leaf[], dashed?: boolean): Branch => ({
    key, label, meaning, tone, dashed, leaves: all.slice(0, LEAVES_MAX), hidden: all.slice(LEAVES_MAX),
    docs: all.reduce((s, l) => s + (l.docs ?? 0), 0),
  });
  const pick = (forms: string[]) => forms.map((x) => by.get(x)).filter((m): m is FamilyMember => !!m).sort((a, b) => b.docs - a.docs).map(leaf);
  const out: Branch[] = [];
  const base = members.filter((m) => m.kind === "base").sort((a, b) => Number(b.head) - Number(a.head) || b.docs - a.docs).map(leaf);
  if (base.length) out.push(branch("base", "flexões", "o próprio termo e as suas flexões", "clay", base));
  // os ramos mais frequentes ficam; os raros (e os sem sufixo catalogado) juntam-se num só
  const split = (bs: FamilyResult["suffixes"] = [], max: number, odd = (_: string) => false) => {
    const main = bs.filter((b) => !odd(b.key)).slice(0, max);
    const rest = bs.filter((b) => !main.includes(b));
    return { main, rest };
  };
  const rest = (kind: "p" | "s", bs: NonNullable<FamilyResult["suffixes"]>) => bs.length > 0 && out.push(branch(`${kind}:outros`, "outros",
    `${kind === "p" ? "prefixos" : "sufixos"} menos frequentes: ${bs.map((b) => b.label).filter((l) => l !== "outras").join(" ") || "sem catálogo"}`,
    "olive", pick(bs.flatMap((b) => b.forms))));
  const suf = split(f.suffixes, SUF_MAX, (k) => k === "?");
  for (const b of suf.main) out.push(branch(`s:${b.key}`, b.label, b.meaning, tones.get(`s:${b.key}`) ?? "sage", pick(b.forms)));
  rest("s", suf.rest);
  const comp = members.filter((m) => m.kind === "composto").sort((a, b) => b.docs - a.docs).map(leaf);
  if (comp.length) out.push(branch("composto", "compostos", "junções com outra palavra", "lav", comp));
  const phrases = (f.phrases ?? []).map((p) => ({ id: `loc:${p.form}`, term: p.term, docs: p.docs }));
  if (phrases.length) out.push(branch("locucao", "locuções", "termos de mais de uma palavra com o radical", "sky", phrases));
  // Cognatos sem ocorrência no corpus não entram no Mapa da família para não gerar ramo vazio ao ler trechos.
  const pre = split(f.prefixes, PRE_MAX);
  rest("p", pre.rest);
  for (const b of [...pre.main].reverse()) out.push(branch(`p:${b.key}`, b.label, b.meaning, tones.get(`p:${b.key}`) ?? "rose", pick(b.forms)));
  return out;
}

// ---------- mapa horizontal ----------

export const FOLD_AT = 5; // termos visíveis num ramo recolhido
export const ROW = 28, BGAP = 20, GROUP_GAP = 22, TITLE_ROW = 34, TOP = 12, HUB_D = 110, LEAF_D = 96, RAD_W = 166, BAR_W = 44, CH = 7.9; // CH: largura média de uma letra
// a faixa das junções e locuções, abaixo do radical: a fileira das pílulas, o espaço entre os ramos e o tronco até ela
export const BAND_PILL = 38, BAND_GAP = 30, BAND_DROP = 18;
export const SIDE_TONE: Record<Group, Tone> = { pre: "rose", suf: "sage", base: "clay", jun: "lav" };
export const SECTION_TITLE: Record<Group, string> = { pre: "PREFIXOS", base: "FLEXÕES", suf: "SUFIXOS", jun: "JUNÇÕES E LOCUÇÕES" };
export const sideOrder = (bs: Branch[]) => [...bs].sort((a, b) => Number(a.key.endsWith(":outros")) - Number(b.key.endsWith(":outros")) || b.docs - a.docs);

/** Três pesos de letra: a cabeça e os mais frequentes, os comuns e os raros. */
export function leafTier(docs: number | undefined, max: number, head?: boolean) {
  if (head || (docs ?? 0) >= Math.max(30, max * 0.25)) return { size: 16.5, weight: 700, opacity: 1 };
  if ((docs ?? 0) >= 5) return { size: 15, weight: 500, opacity: 1 };
  return { size: 14, weight: 400, opacity: 0.8 };
}

export type Placed = { b: Branch; tone: Tone; all: Leaf[]; open: boolean; foldable: boolean; leaves: { l: Leaf; y: number }[]; hubY: number; toggleY?: number };

/** Uma coluna do mapa: título de cada grupo, os ramos e uma linha por termo (os ramos grandes recolhidos em FOLD_AT). */
export function placeColumn(groups: Group[], branches: Branch[], expanded: Set<string>, az: boolean) {
  let y = 0;
  const titles: { text: string; tone: Tone; y: number; g: Group }[] = [];
  const items: Placed[] = [];
  for (const g of groups) {
    const bs = sideOrder(branches.filter((b) => groupOf(b.key) === g));
    if (!bs.length) continue;
    if (titles.length) y += GROUP_GAP; // respiro entre os blocos, sem folga sobrando após o último
    titles.push({ text: SECTION_TITLE[g], tone: SIDE_TONE[g], y: y + TITLE_ROW / 2 + 4, g });
    y += TITLE_ROW;
    for (const [bi, b] of bs.entries()) {
      if (bi > 0) y += BGAP;
      const all = [...b.leaves, ...b.hidden].sort((p, q) => (az ? p.term.localeCompare(q.term, "pt") : (q.docs ?? 0) - (p.docs ?? 0)));
      const foldable = all.length > FOLD_AT + 1;
      const open = !foldable || expanded.has(b.key);
      const vis = open ? all : all.slice(0, FOLD_AT);
      const n = Math.max(vis.length, 1);
      const leaves = vis.map((l, i) => ({ l, y: y + (i + 0.5) * ROW }));
      const hubY = y + (n * ROW) / 2;
      y += n * ROW;
      let toggleY: number | undefined;
      if (foldable) {
        toggleY = y + ROW / 2;
        y += ROW;
      }
      items.push({ b, tone: SIDE_TONE[g], all, open, foldable, leaves, hubY, toggleY });
    }
  }
  const tw = Math.max(90, ...items.flatMap((it) => it.all.map((l) => Math.min(26, l.term.length) * CH)));
  return { titles, items, h: y, tw };
}

export type BandItem = Placed & { cells: { l: Leaf; x: number; y: number }[]; px: number; x0: number; w: number };

/** Faixa abaixo do radical: os ramos das junções e locuções lado a lado, cada um com os termos em `cols` colunas
 *  (`cols` colunas no total, repartidas pelos ramos maiores). Posições relativas ao canto esquerdo e ao topo da faixa. */
export function placeBand(branches: Branch[], expanded: Set<string>, az: boolean, cols: number) {
  const bs = sideOrder(branches.filter((b) => groupOf(b.key) === "jun"));
  if (!bs.length) return null;
  const rows = bs.map((b) => {
    const all = [...b.leaves, ...b.hidden].sort((p, q) => (az ? p.term.localeCompare(q.term, "pt") : (q.docs ?? 0) - (p.docs ?? 0)));
    const foldable = all.length > FOLD_AT + 1;
    const open = !foldable || expanded.has(b.key);
    return { b, all, foldable, open, vis: open ? all : all.slice(0, FOLD_AT), k: 1 };
  });
  // cada coluna a mais vai para o ramo com mais linhas
  for (let extra = Math.max(0, cols - rows.length); extra > 0; extra--) {
    const tall = rows.reduce((a, r) => (Math.ceil(r.vis.length / r.k) > Math.ceil(a.vis.length / a.k) ? r : a));
    if (Math.ceil(tall.vis.length / tall.k) <= 1) break;
    tall.k++;
  }
  const tw = Math.max(90, ...rows.flatMap((r) => r.all.map((l) => Math.min(26, l.term.length) * CH)));
  const colW = 12 + tw + 14 + BAR_W + 8 + 36 + 22;
  const nRows = Math.max(1, ...rows.map((r) => Math.ceil(r.vis.length / r.k)));
  const top = TITLE_ROW + BAND_PILL; // título do bloco e a fileira das pílulas
  let x = 0;
  const items: BandItem[] = rows.map((r) => {
    const per = Math.ceil(r.vis.length / r.k) || 1;
    const cells = r.vis.map((l, i) => ({ l, x: x + 10 + Math.floor(i / per) * colW, y: top + (i % per + 0.5) * ROW }));
    const w = r.k * colW;
    const it: BandItem = {
      b: r.b, tone: r.b.tone, all: r.all, open: r.open, foldable: r.foldable, leaves: cells.map((c) => ({ l: c.l, y: c.y })),
      hubY: TITLE_ROW + BAND_PILL / 2 - 6, toggleY: r.foldable ? top + (per + 0.5) * ROW : undefined, cells, px: x + w / 2, x0: x, w,
    };
    x += w + BAND_GAP;
    return it;
  });
  const h = top + nRows * ROW + (rows.some((r) => r.foldable) ? ROW : 0);
  return { items, w: x - BAND_GAP, h, tw };
}

/** O mapa horizontal inteiro: prefixos à esquerda, flexões e sufixos à direita e, abaixo do radical, a faixa das
 *  junções e locuções, com o número de colunas que deixa o desenho mais perto da proporção `aspect` da área. */
export function layoutFunnel(branches: Branch[], expanded: Set<string>, az: boolean, aspect: number) {
  // a composição do termo na horizontal (prefixos à esquerda, flexões e sufixos à direita); as junções e locuções,
  // que não são afixos, na faixa abaixo do radical
  const left = placeColumn(["pre"], branches, expanded, az);
  const right = placeColumn(["base", "suf"], branches, expanded, az);
  const half = (tw: number) => RAD_W / 2 + HUB_D + LEAF_D + 12 + tw + 14 + BAR_W + 8 + 36 + 12;
  const colH = Math.max(left.h, right.h);
  // o corpo central acompanha melhor a altura das colunas para aproximar o tronco de «Junções e locuções»
  const radH = Math.min(Math.max(220, Math.round(colH * 0.72)), Math.max(150, colH || 150));
  const inner = Math.max(colH, radH + 16);
  const lw = half(left.tw), rw = half(right.tw);
  const layout = (band: ReturnType<typeof placeBand>) => {
    const cx = Math.max(lw, (band?.w ?? 0) / 2);
    const w = cx + Math.max(rw, (band?.w ?? 0) / 2);
    const bandY = TOP + inner + BAND_DROP;
    return { band, cx, w, bandY, h: (band ? bandY + band.h : TOP + inner) + 14 };
  };
  let best = layout(placeBand(branches, expanded, az, 1));
  if (best.band) {
    const fit = (x: typeof best) => Math.abs(Math.log(x.w / x.h / aspect));
    for (let cols = 2; cols <= 12; cols++) {
      const next = layout(placeBand(branches, expanded, az, cols));
      if (fit(next) < fit(best)) best = next;
    }
  }
  const cy = TOP + inner / 2;
  return {
    left: { ...left, y0: cy - left.h / 2 }, right: { ...right, y0: cy - right.h / 2 },
    w: best.w, cx: best.cx, h: best.h, cy, radH, band: best.band, bandY: best.bandY,
    bandX: best.cx - (best.band?.w ?? 0) / 2,
  };
}
