/** 1.6.007: um conceito tem o mesmo formato no topo do resultado (a pesquisa de um termo) e em `parts[i]` (a consulta
 *  de vários conceitos); espelha backend `schema.conceito`. Quem lê a parte de um conceito a pede aqui. */
import { foldWords } from "./text";
import type { PartResult, ResearchResult } from "./types";

/** A parte do conceito `term` numa consulta de vários conceitos (sem acento nem caixa); na de um termo, nenhuma. */
export function partOf(res: ResearchResult | undefined, term: string | null | undefined): PartResult | undefined {
  if (!term || !res?.parts?.length) return undefined;
  const k = foldWords(term);
  return res.parts.find((p) => foldWords(p.term) === k);
}
