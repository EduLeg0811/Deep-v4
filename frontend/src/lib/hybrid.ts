/** A base híbrida da Busca Corpus: os trechos da léxica e da semântica numa lista só, sem repetição, pela fusão por
 *  posição (RRF, Reciprocal Rank Fusion). As notas das duas buscas não se comparam (o BM25 é de cada obra, a
 *  similaridade vai de 0 a 1); a posição em cada lista, sim: cada trecho soma 1/(K + posição) em cada lista em que
 *  aparece. A lista léxica é uma só, das obras juntas, pela nota BM25 relativa à maior da obra. */
import { lexKey } from "../components/results/lexical";
import { semKey } from "../components/results/semantic";
import type { LexicalItem, LexicalSource, Meta, SemanticItem, UnitContext, UnitLayer, UnitSpan } from "./types";

/** A constante da fusão: o valor de costume, que não deixa o 1.º de uma lista valer muito mais que o 5.º. */
const RRF_K = 60;

/** Até quantos parágrafos léxicos, somadas as obras, a aba Híbrida carrega: os de baixo quase nada somam na fusão. */
export const HYBRID_LEX_MAX = 500;

export interface HybridItem {
  /** A chave do trecho no painel lateral: a mesma da aba de origem (`lexKey` ou `semKey`). */
  key: string;
  origin: "lexica" | "semantica";
  indexId: string;
  source: string;
  title: string;
  text: string;
  recordId?: string;
  meta: Meta[];
  /** A forma que trouxe o parágrafo na léxica. */
  form?: string;
  /** A posição na lista léxica e na semântica (1 = a primeira), quando o trecho está nela. */
  lexPos?: number;
  semPos?: number;
  /** A similaridade da semântica. */
  similarity?: number;
  /** A nota da fusão (a soma de 1/(K + posição)). */
  score: number;
  /** Posição do parágrafo na obra e ligações de continuidade / dependência / listagem / pergunta. */
  row?: number | null;
  contextRows?: number[];
  leadRow?: number;
  leadText?: string;
  continuity?: string;
  dependency?: string;
  paragraphRole?: string;
  question?: string;
  /** O trecho da semântica: o que o índice diz da unidade (a camada, os parágrafos dela e o contexto), quando diz. */
  unit?: { layer?: UnitLayer; spans?: UnitSpan[]; context?: UnitContext };
}

const norm = (s: string) => s.replace(/\s+/g, " ").trim().toLowerCase();

/** O mesmo parágrafo nas duas buscas: a obra e o nº do parágrafo, ou a obra e o texto (a semântica pode vir sem o nº). */
function sameKeys(indexId: string, row: number | null | undefined, text: string): string[] {
  const byText = `${indexId}~${norm(text).slice(0, 160)}`;
  return row != null ? [`${indexId}#${row}`, byText] : [byText];
}

/** A lista léxica das obras juntas: em cada obra a nota relativa à maior dela; o empate vai pela posição na obra. */
export function lexicalOrder(sources: LexicalSource[], extra: Record<string, LexicalItem[]> = {}):
  { src: LexicalSource; it: LexicalItem; rel: number; pos: number }[] {
  const all = sources.flatMap((src) => {
    const items = [...src.items, ...(src.more ?? []), ...(extra[src.indexId] ?? [])];
    const top = Math.max(0, ...items.map((it) => it.score || 0));
    return items.map((it, pos) => ({ src, it, pos, rel: top > 0 ? (it.score || 0) / top : 1 / (pos + 1) }));
  });
  return all.sort((a, b) => b.rel - a.rel || a.pos - b.pos);
}

/** A fusão: cada trecho uma vez, pela soma das posições nas duas listas. */
export function fuseHybrid(sources: LexicalSource[], semantic: SemanticItem[],
  extra: Record<string, LexicalItem[]> = {}, k = RRF_K): HybridItem[] {
  const out = new Map<string, HybridItem>();
  const alias = new Map<string, string>();  // cada chave do trecho → a principal dele em `out`
  lexicalOrder(sources, extra).forEach(({ src, it }, i) => {
    const ids = sameKeys(src.indexId, it.row, it.text);
    if (ids.some((x) => alias.has(x))) return;
    const id = ids[0];
    ids.forEach((x) => alias.set(x, id));
    out.set(id, {
      key: lexKey(src, it), origin: "lexica", indexId: src.indexId, source: src.label, title: it.title, text: it.text,
      recordId: it.recordId,
      meta: it.meta, ...(it.form ? { form: it.form } : {}), lexPos: i + 1, score: 1 / (k + i + 1),
      row: it.row,
      ...(it.contextRows?.length ? { contextRows: it.contextRows } : {}),
      ...(it.leadRow != null ? { leadRow: it.leadRow } : {}),
      ...(it.leadText ? { leadText: it.leadText } : {}),
      ...(it.continuity ? { continuity: it.continuity } : {}),
      ...(it.dependency ? { dependency: it.dependency } : {}),
      ...(it.paragraphRole ? { paragraphRole: it.paragraphRole } : {}),
      ...(it.question ? { question: it.question } : {}),
    });
  });
  semantic.forEach((it, i) => {
    const num = it.meta.find((m) => m.key === "number")?.value;
    const semRow = it.row ?? (num != null && /^\d+$/.test(num) ? Number(num) : null);
    const ids = sameKeys(it.indexId, semRow, it.text);
    const known = ids.map((x) => alias.get(x)).find((x) => x != null);
    const id = known ?? ids[0];
    const hit = out.get(id);
    const part = 1 / (k + i + 1);
    const unit = it.unitLayer || it.unitSpans || it.unitContext
      ? { layer: it.unitLayer, spans: it.unitSpans, context: it.unitContext } : undefined;
    if (hit?.semPos != null) return;  // o mesmo parágrafo mais abaixo na própria semântica: vale a 1.ª posição
    if (hit) {
      out.set(id, {
        ...hit, semPos: i + 1, similarity: it.score, score: hit.score + part,
        ...(unit && !hit.unit ? { unit } : {}),
        ...(it.contextRows?.length && !hit.contextRows ? { contextRows: it.contextRows } : {}),
        ...(it.leadRow != null && hit.leadRow == null ? { leadRow: it.leadRow } : {}),
        ...(it.leadText && !hit.leadText ? { leadText: it.leadText } : {}),
      });
      return;
    }
    ids.forEach((x) => alias.set(x, id));
    out.set(id, {
      key: semKey(i), origin: "semantica", indexId: it.indexId, source: it.source, title: it.title, text: it.text,
      recordId: it.recordId,
      meta: it.meta, semPos: i + 1, similarity: it.score, score: part,
      ...(semRow != null ? { row: semRow } : {}),
      ...(it.contextRows?.length ? { contextRows: it.contextRows } : {}),
      ...(it.leadRow != null ? { leadRow: it.leadRow } : {}),
      ...(it.leadText ? { leadText: it.leadText } : {}),
      ...(unit ? { unit } : {}),
    });
  });
  return [...out.values()].sort((a, b) => b.score - a.score
    || Math.min(a.lexPos ?? Infinity, a.semPos ?? Infinity) - Math.min(b.lexPos ?? Infinity, b.semPos ?? Infinity));
}

/** Quantos trechos da base híbrida cada obra tem, para o panorama (na ordem das obras da pesquisa). */
export function hybridBySource(items: HybridItem[]): { indexId: string; label: string; total: number }[] {
  const by = new Map<string, { indexId: string; label: string; total: number }>();
  for (const it of items) {
    const cur = by.get(it.indexId) ?? { indexId: it.indexId, label: it.source, total: 0 };
    cur.total += 1;
    by.set(it.indexId, cur);
  }
  return [...by.values()].sort((a, b) => b.total - a.total);
}
