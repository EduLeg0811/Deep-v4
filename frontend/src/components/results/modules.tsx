import { BookOpen, Globe2, Layers, LibraryBig, ListTree, type LucideIcon, Sprout, Telescope, Waypoints } from "lucide-react";
import { type ReactNode } from "react";
import { MODULOS, REGISTRO } from "../../lib/registro.gerado";
import { useReveal } from "../ShowMore";
import { fold, InlineCorpus } from "../../lib/text";
import type { ModuleResult } from "../../lib/types";
import { cx } from "../ui";

// 1.6.005: os cards de seção vêm do registro do backend (app/cards.py → lib/registro.gerado.ts): rótulo, ordem, aba,
// tom e ícone; aqui só o nome do ícone vira o componente
const ICONES: Record<string, LucideIcon> = { BookOpen, Globe2, Layers, LibraryBig, ListTree, Sprout, Telescope, Waypoints };
export const CARD = Object.fromEntries(REGISTRO.map((c) => [c.key, c]));
const secoes = MODULOS.map((k) => CARD[k]);
export const MODULE_ORDER = MODULOS;
export const MODULE_ICONS: Record<string, ReactNode> = Object.fromEntries(secoes.map((c) => {
  const Icon = ICONES[c.icone ?? ""] ?? BookOpen;
  return [c.key, <Icon key={c.key} size={14} />];
}));
// rótulo enquanto o card ainda não chegou (e o de qualquer card do registro)
export const MODULE_LABELS: Record<string, string> = Object.fromEntries(REGISTRO.map((c) => [c.key, c.titulo]));
// os que leem o corpus sobre o conceito (não vão para a Terminologia, que é só linguística)
export const APROF_MODULES = secoes.filter((c) => c.aba !== "terminologia").map((c) => c.key);
// deles, os da aba Neologia que leem a base temática (a Sinonimologia; os Termos Associados têm lugar próprio)
export const NEO_MODULES = secoes.filter((c) => c.aba === "neo" && c.le === "tematica").map((c) => c.key);
// deles, o que liga o conceito a outros campos: fica na aba Interrelações
export const INTER_MODULES = secoes.filter((c) => c.aba === "interrelacoes").map((c) => c.key);
// os que leem só a palavra (o verso: «nenhum trecho do corpus») e os de base temática pela triagem
export const WORD_CARDS = secoes.filter((c) => c.le === "palavra").map((c) => c.key);
export const THEMATIC_CARDS = secoes.filter((c) => c.selecao === "triagem").map((c) => c.key);

/** Título do card. */
export function moduleTitle(key: string, mod?: ModuleResult): string {
  return mod?.label || MODULE_LABELS[key] || key.replace("_", " ");
}

// Módulos que são listas numeradas de itens curtos; valor = nº de colunas.
export const LIST_MODULES: Record<string, 1 | 2> = {
  sinonimia: 2, sinonimologia: 1, traducao: 2, cognatos: 1, especialidades: 1, termos_associados: 1,
};

/** Maiúscula na primeira letra do item, depois dos marcadores de negrito/itálico. */
export const capFirst = (s: string) => s.replace(/^([*_\s]*)(\p{L})/u, (_, pre: string, ch: string) => pre + ch.toUpperCase());

/** Um item de Termos Associados: «**01.** **termo** — frase» (ou só o termo, nos candidatos sem descrição). */
function assocItem(line: string): { term: string; gloss: string } {
  const body = line.replace(/^\**\s*\d{1,2}[.)]\s*\**\s*/, "");
  const m = body.match(/^\*\*(.+?)\*\*\s*(?:[—–:-]\s*)?(.*)$/);
  if (m) return { term: m[1].trim(), gloss: m[2].trim() };
  const [t, ...g] = body.split(/\s+[—–]\s+/);
  return { term: t.replace(/\s*\(\d+\)\s*$/, "").trim(), gloss: g.join(" — ").trim() };
}

/** Termos Associados: 20 de início (os descritos pela IA, completados pelos candidatos seguintes) e o resto no "Mostrar mais".
 *  `pill`: o que vai no fim de cada item, pelo termo dele (desde a 1.4.143, o pill dos trechos dos encontrados).
 *  1.4.154: no formato das listas da Neologia («•», o termo em negrito, «:» e a frase); `exclude`: os termos que outros
 *  cards já mostram (derivados, locuções, formas), sem acento, que saem desta lista. */
export function AssocList({ text, more, pill, exclude }: {
  text: string; more?: string; pill?: (term: string) => ReactNode; exclude?: Set<string>;
}) {
  const split = (t?: string) => (t ?? "").split("\n").map((l) => l.trim()).filter(Boolean);
  const all = split(text);
  const notes = all.filter((l) => !/^\**\s*\d/.test(l));
  // 20 de início: se a IA descreveu menos, os candidatos seguintes (sem descrição) completam
  const pool = [...all.filter((l) => /^\**\s*\d/.test(l)), ...split(more)].map(assocItem)
    .filter((x) => x.term && !exclude?.has(fold(x.term)));
  const { visible, footer } = useReveal(pool.slice(0, 20), pool.slice(20));
  return (
    <>
      {!pool.length ? <p className="text-sm text-muted">Os termos associados já estão nos cards acima.</p> : (
        <ul className="space-y-1.5">
          {visible.map((x, i) => (
            <li key={i} className="flex items-baseline gap-2">
              <span aria-hidden className="text-muted">•</span>
              <span className="prose-cons min-w-0 flex-1">
                <strong className="font-semibold text-ink">{capFirst(x.term)}</strong>
                {x.gloss && <>: <InlineCorpus text={x.gloss.charAt(0).toLowerCase() + x.gloss.slice(1)} /></>}
              </span>
              {pill && <span className="shrink-0">{pill(x.term)}</span>}
            </li>
          ))}
        </ul>
      )}
      {footer}
      {notes.length > 0 && <div className="mt-2 text-xs text-muted"><InlineCorpus text={notes.join(" ")} /></div>}
    </>
  );
}

/** Lista "01. item" (com ou sem negrito no número) em 1 ou 2 colunas, lida de cima para baixo; `trail`: algo à direita
 *  de cada item, pelo texto dele (sem o número); `onResearch`: dispara pesquisa do termo ao clicar. */
export function NumberedList({ text, columns, trail, onResearch }: {
  text: string; columns: boolean; trail?: (line: string) => ReactNode; onResearch?: (term: string) => void;
}) {
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  return (
    <ol className={cx("prose-cons !m-0 list-none !pl-0", columns && "sm:columns-2 sm:gap-10")}>
      {lines.map((line, i) => {
        const m = line.match(/^\**\s*(\d{1,2})[.)]\s*\**\s*(.*)$/);
        // Itens sem número (resultados antigos) recebem numeração sequencial.
        const num = m ? m[1].padStart(2, "0") : String(i + 1).padStart(2, "0");
        let bodyText = m ? m[2] : line;

        // Reconhecimento de marca de neossinônimo conscienciológico
        const isNeo = /\(?\**\(?neossin[oô]nimo\)?\**\)?/i.test(bodyText);
        if (isNeo) {
          bodyText = bodyText.replace(/\s*\(?\s*\**\(?neossin[oô]nimo\)?\**\s*\)?/gi, "").trim();
        }

        const end = trail?.(bodyText);

        // Termo em negrito clicável se houver onResearch
        const headMatch = onResearch ? bodyText.match(/^(\*\*(.+?)\*\*)\s*(.*)$/) : null;
        const cleanHead = headMatch ? headMatch[2].trim().replace(/:$/, "") : "";
        const hadColon = headMatch ? headMatch[2].trim().endsWith(":") || headMatch[3].startsWith(":") : false;
        const restText = headMatch ? (hadColon ? headMatch[3].replace(/^:\s*/, "") : headMatch[3]) : "";

        return (
          <li key={i} className="!my-0 flex break-inside-avoid gap-2.5 py-[calc(0.25rem*var(--prose-pgap,1))]">
            <span className="w-6 shrink-0 pt-[0.2em] text-right font-sans text-[0.78rem] tabular-nums text-[var(--tone)] opacity-80">{num}</span>
            <span className="min-w-0 flex-1">
              {headMatch && onResearch ? (
                <>
                  <button
                    type="button"
                    onClick={() => onResearch(cleanHead)}
                    className="font-semibold text-ink underline decoration-dotted underline-offset-2 hover:text-[var(--tone)]"
                    title={`Pesquisar «${cleanHead}»`}
                  >
                    {cleanHead}{hadColon ? ":" : ""}
                  </button>
                  {isNeo && (
                    <span className="ml-2 inline-flex items-center rounded-full bg-[var(--tone-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--tone)] border border-[var(--tone-bd)]">
                      neossinônimo
                    </span>
                  )}
                  {restText ? <> <InlineCorpus text={restText} /></> : null}
                </>
              ) : (
                <>
                  <InlineCorpus text={bodyText} />
                  {isNeo && (
                    <span className="ml-2 inline-flex items-center rounded-full bg-[var(--tone-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--tone)] border border-[var(--tone-bd)]">
                      neossinônimo
                    </span>
                  )}
                </>
              )}
            </span>
            {end && <span className="shrink-0 pt-[0.15em]">{end}</span>}
          </li>
        );
      })}
    </ol>
  );
}
