import type { HybridItem } from "../../lib/hybrid";
import type { Citation, SemanticItem, UnitContext, UnitLayer, UnitSpan } from "../../lib/types";
import { lexicalContext } from "./unit";

/** O trecho da semântica no painel lateral; `span`, na parte de um parágrafo (L0), é o recorte dele no parágrafo. */
export type SemCitation = Citation & { span?: UnitSpan; unitContext?: UnitContext; layer?: UnitLayer };

/** A chave de um trecho da Busca semântica no painel lateral (a posição na lista: a reserva vem depois da lista). */
export const semKey = (i: number) => `sem:${i}`;

/** Os parágrafos que o painel abre junto com o trecho: os unidos que o item já traz, os do bloco (L2) e o enunciado e
 *  o grupo da lista; o enunciado é o `leadRow`, se o item não tem outro. */
function joined(it: SemanticItem, row: number | null): { contextRows?: number[]; leadRow?: number } {
  const intro = it.unitContext?.intro?.row, group = it.unitContext?.group?.row;
  const block = it.unitLayer === "L2" ? (it.unitSpans ?? []).map((s) => s.row) : [];
  if (!block.length && intro == null && group == null) return { contextRows: it.contextRows, leadRow: it.leadRow };
  const rows = [...new Set([...(it.contextRows ?? []), ...block, ...[intro, group].filter((x) => x != null) as number[]])];
  const all = row != null && rows.length ? [...new Set([row, ...rows])].sort((a, b) => a - b) : it.contextRows;
  const leadRow = it.leadRow ?? intro;
  return { ...(all && all.length > 1 ? { contextRows: all } : {}), ...(leadRow != null ? { leadRow } : {}) };
}

/** A posição preferida é `row`, a mesma da busca léxica. Nos registros antigos da Enciclopédia
 *  sem posição de parágrafo, o número do verbete não serve para pedir o entorno. */
export function semCitations(items: SemanticItem[]): Map<string, SemCitation> {
  return new Map(items.map((it, i): [string, SemCitation] => {
    const meta = (k: string) => it.meta.find((m) => m.key === k)?.value;
    const num = meta("number");
    const ec = (it.indexId === "ecwv" && !(it.row != null && it.unitSpans?.length))
      || it.indexId === "ec" || it.indexId.startsWith("ec_");
    const row = ec ? null : it.row ?? (num != null && /^\d+$/.test(num) ? Number(num) : null);
    const span = it.unitLayer === "L0" ? it.unitSpans?.[0] : undefined;
    return [semKey(i), {
      id: semKey(i), source: it.source, indexId: it.indexId, row: ec ? null : it.row ?? num ?? null, title: it.title.replace(/\*+/g, ""),
      page: meta("pagina"), number: num, text: it.text, recordId: it.recordId, layer: it.unitLayer,
      unitContext: { ...lexicalContext(it), ...it.unitContext },
      ...(ec ? { contextRows: it.contextRows, leadRow: it.leadRow } : joined(it, row)),
      ...(span && span.row === row ? { span } : {}),
    }];
  }));
}

/** A chave da léxica pode representar também um bloco semântico na lista híbrida. */
export function hybridCitation(item: HybridItem | undefined, lexical: SemCitation | undefined, semantic: Map<string, SemCitation>): SemCitation | undefined {
  if (!item) return lexical;
  const match = item.semPos == null ? undefined : semantic.get(semKey(item.semPos - 1));
  if (!match || !lexical) return lexical ?? match;
  const primary = item.unit?.layer === "L2" ? match : lexical;
  const rows = [...new Set([...(lexical.contextRows ?? []), ...(match.contextRows ?? [])])];
  return {
    ...primary, id: item.key,
    unitContext: { ...lexical.unitContext, ...match.unitContext },
    ...(rows.length ? { contextRows: rows } : {}),
    leadRow: lexical.leadRow ?? match.leadRow,
  };
}
