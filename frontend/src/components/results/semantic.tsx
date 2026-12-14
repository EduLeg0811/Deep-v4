import type { Citation, SemanticItem } from "../../lib/types";

/** A chave de um trecho da Busca semântica no painel lateral (a posição na lista: a reserva vem depois da lista). */
export const semKey = (i: number) => `sem:${i}`;

/** Os trechos da lista como trechos do painel lateral. O nº do parágrafo na obra vem nos metadados (`number`); na
 *  Enciclopédia ele é o nº do verbete e o trecho é a definição, sem entorno. O painel confere o texto. */
export function semCitations(items: SemanticItem[]): Map<string, Citation> {
  return new Map(items.map((it, i): [string, Citation] => {
    const meta = (k: string) => it.meta.find((m) => m.key === k)?.value;
    const num = meta("number");
    const ec = it.indexId === "ecwv" || it.indexId === "ec" || it.indexId.startsWith("ec_");
    return [semKey(i), {
      id: semKey(i), source: it.source, indexId: it.indexId, row: ec ? null : num ?? null, title: it.title.replace(/\*+/g, ""),
      page: meta("pagina"), number: num, text: it.text,
      contextRows: it.contextRows, leadRow: it.leadRow,
    }];
  }));
}
