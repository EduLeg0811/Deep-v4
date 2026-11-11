import type { LinkObject, NodeObject } from "react-force-graph-2d";
import type { GraphLink, GraphNode } from "../../lib/types";

export type N = NodeObject<GraphNode>;
export type L = LinkObject<GraphNode, GraphLink>;

export const CLUSTER_TONES = ["sky", "sage", "lav", "amber", "rose", "teal", "plum", "indigo", "olive"];
export const RING_RADIUS = [0, 210, 370, 480];
export const PANEL_W = 310; // coluna de detalhes do termo, à direita do grafo
/** "Obra · Título · p. 123" do trecho de um nó (partes ausentes são omitidas). */
export function refLine(ref: GraphNode["ref"], allSources: { indexId: string; label: string }[]): string {
  if (!ref) return "";
  const work = allSources.find((s) => s.indexId === ref.sourceId)?.label ?? ref.source ?? "";
  const title = (ref.title ?? "").replace(/\*+/g, "").trim();
  return [work, title && title !== work ? title : "", ref.page ? `p. ${ref.page}` : ""].filter(Boolean).join(" · ");
}

export const GRAPH_MIN_H = 480; // altura mínima do grafo
export const GRAPH_BOTTOM_GAP = 48; // respiro abaixo do grafo (padding da página + folga p/ não gerar rolagem)
export const TERMS_W = 240; // coluna da lista de termos, à esquerda do grafo
export const KIND_LABEL: Record<string, string> = {
  raiz: "termo central", família: "família morfológica", locução: "locução", ênfase: "conceito destacado",
  semântico: "vizinho semântico", relação: "termo de ponte entre os conceitos",
  conceito: "conceito do corpus", verbete: "verbete da Enciclopédia",
};

/** Tipos de termo, na ordem dos filtros do grafo (rótulo curto do pill; o longo fica no painel do termo). */
export const KINDS: { key: string; short: string }[] = [
  { key: "conceito", short: "conceito" },
  { key: "verbete", short: "verbete" },
  { key: "ênfase", short: "destaque" },
  { key: "família", short: "família" },
  { key: "locução", short: "locução" },
  { key: "semântico", short: "semântico" },
  { key: "relação", short: "ponte" },
];

/** Tipos de ligação, na ordem da legenda: rótulo curto (no traço) e o verbo da frase «destino <verbo> origem». */
export const RELATIONS: { key: string; short: string; verb: string }[] = [
  { key: "espécie", short: "espécie", verb: "é espécie de" },
  { key: "gênero", short: "gênero", verb: "é gênero de" },
  { key: "parte", short: "parte", verb: "é parte de" },
  { key: "causa", short: "causa", verb: "é causa de" },
  { key: "efeito", short: "efeito", verb: "é efeito de" },
  { key: "instrumento", short: "meio", verb: "é meio para" },
  { key: "agente", short: "agente", verb: "é agente de" },
  { key: "atributo", short: "atributo", verb: "é atributo de" },
  { key: "contraponto", short: "contraponto", verb: "é contraponto de" },
  { key: "afinidade", short: "afim", verb: "é afim a" },
];
export const RELATION = Object.fromEntries(RELATIONS.map((r) => [r.key, r]));

export const idOf = (v: string | N | undefined): string => (typeof v === "object" ? String(v?.id) : String(v));
export { fold } from "../../lib/text";
export const DENSITY_MIN = 8; // menor quantidade de termos que o controle de densidade permite
export const MAX_MIN_WEIGHT = 0.8; // controle de ligações no extremo esquerdo: só as de peso ≥ 0,8

/** Ordem de relevância para o controle de densidade: anel 1 antes do anel 2 e das expansões; dentro
 *  de cada anel, mais ligações e mais coocorrências com o termo de origem primeiro. */
export function rankByRelevance(nodes: GraphNode[]): GraphNode[] {
  const maxDeg = Math.max(1, ...nodes.map((n) => n.degree ?? 0));
  const maxCo = Math.max(1, ...nodes.map((n) => n.cooccurrences ?? 0));
  const ring = [Infinity, 2, 1, 0.5];
  const score = (n: GraphNode) =>
    (ring[Math.min(n.level ?? 1, 3)] ?? 0.5) + (n.degree ?? 0) / maxDeg + (0.5 * (n.cooccurrences ?? 0)) / maxCo;
  return [...nodes].sort((a, b) => score(b) - score(a));
}

/** Os `limit` termos mais relevantes; um termo do anel 2 (ou de expansão) só entra se o termo de onde
 *  ele sai também estiver visível — sem nós soltos. */
export function densitySubset(ranked: GraphNode[], limit: number): Set<string> {
  const ids = new Set(ranked.map((n) => String(n.id)));
  const keep = new Set<string>();
  for (const n of ranked) {
    if (keep.size >= limit) break;
    const parent = n.parent ? String(n.parent) : null;
    if ((n.level ?? 1) >= 2 && parent && ids.has(parent) && !keep.has(parent)) continue;
    keep.add(String(n.id));
  }
  return keep;
}

export type Tone = { fg: string; bg: string; bd: string };

export function readTones() {
  const css = getComputedStyle(document.documentElement);
  const get = (n: string) => css.getPropertyValue(n).trim();
  return {
    clusters: CLUSTER_TONES.map((t) => ({ fg: get(`--tone-${t}-fg`), bg: get(`--tone-${t}-bg`), bd: get(`--tone-${t}-bd`) })),
    root: { fg: get("--clay"), bg: get("--clay-soft"), bd: get("--clay") },
    surface: get("--surface"),
    ink: get("--ink"),
    muted: get("--muted"),
  };
}

/** Cor CSS (#rgb/#rrggbb/rgb()) com transparência, num formato que o canvas aceita. */
export function alpha(color: string, a: number) {
  const c = color.trim();
  if (c.startsWith("#")) {
    const h = c.length === 4 ? c.slice(1).split("").map((x) => x + x).join("") : c.slice(1, 7);
    const n = parseInt(h, 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
  }
  const m = c.match(/rgba?\(([^)]+)\)/);
  if (m) {
    const [r, g, b] = m[1].split(/[ ,]+/);
    return `rgba(${r}, ${g}, ${b}, ${a})`;
  }
  return c;
}

export function radius(n: GraphNode) {
  if (n.level === 0) return 17;
  const base = n.level === 1 ? 7.5 : 5;
  return base + Math.min(6, Math.sqrt(n.degree ?? 1) * 1.6) + (n.bridge ? 2 : 0);
}
