import { Award, BookOpen, Briefcase, Compass, GitCompareArrows, Globe2, HelpCircle, Layers, LibraryBig, ListTree, Quote, Scale, Sparkles, Sprout, Tags, Telescope, Waypoints } from "lucide-react";
import { type ReactNode } from "react";
import { useReveal } from "../ShowMore";
import { fold, InlineCorpus } from "../../lib/text";
import type { ModuleResult } from "../../lib/types";
import { cx } from "../ui";

export const MODULE_ICONS: Record<string, ReactNode> = {
  definicao_editorial: <Quote size={14} />,
  definicao_lexicografica: <BookOpen size={14} />,
  etimologia: <Sprout size={14} />,
  sinonimia: <Layers size={14} />,
  sinonimologia: <LibraryBig size={14} />,
  analogias_campos: <Compass size={14} />,
  analogias_parafatos: <Sparkles size={14} />,
  analogias_atributos: <Award size={14} />,
  analogias_antagonicos: <Scale size={14} />,
  casuistica: <Briefcase size={14} />,
  autopesquisa: <HelpCircle size={14} />,
  descritores: <Tags size={14} />,
  termos_associados: <Waypoints size={14} />,
  desambiguacao: <GitCompareArrows size={14} />,
  especialidades: <Telescope size={14} />,
  traducao: <Globe2 size={14} />,
  cognatos: <ListTree size={14} />,
};
export const MODULE_ORDER = Object.keys(MODULE_ICONS);
// rótulo enquanto o módulo ainda não chegou
export const MODULE_LABELS: Record<string, string> = {
  analogias_campos: "Especialidades Conscienciológicas", analogias_parafatos: "Parafatos e Fenômenos Correlatos",
  analogias_atributos: "Atributos Conscienciais e Posturas", analogias_antagonicos: "Antonimologia",
  casuistica: "Casuística e Exemplos", autopesquisa: "Autopesquisa e Conscienciometria",
  descritores: "Descritores",
  definicao_editorial: "Definição Editorial", definicao_lexicografica: "Definição Lexicográfica", etimologia: "Etimologia",
  sinonimia: "Sinonímia", sinonimologia: "Sinonimologia",
  termos_associados: "Termos Associados", desambiguacao: "Desambiguação", especialidades: "Relações Interdisciplinares",
  traducao: "Tradução", cognatos: "Cognatos",
};
// módulos sobre o conceito (não vão para a Terminologia, que é só linguística), na ordem de leitura: definir › aplicar ›
// delimitar › ampliar
export const APROF_MODULES = ["sinonimologia", "analogias_parafatos", "analogias_atributos", "casuistica", "autopesquisa", "desambiguacao", "analogias_antagonicos", "descritores", "analogias_campos", "especialidades"];
// deles, os que nomeiam e qualificam o conceito no corpus (outros nomes, os opostos, os descritores): ficam na aba Neologia
export const NEO_MODULES = ["sinonimologia", "analogias_antagonicos", "descritores"];
// deles, os que ligam o conceito a outros campos: ficam na aba Interrelações (os demais, na Compreensão)
export const INTER_MODULES = ["analogias_campos", "especialidades"];

// cards renomeados: o título atual vale também para as pesquisas salvas com o nome antigo
const RENAMED = ["especialidades", "analogias_campos", "analogias_antagonicos"];

/** Título do card (nos renomeados, sempre o atual do app). */
export function moduleTitle(key: string, mod?: ModuleResult): string {
  return RENAMED.includes(key) ? MODULE_LABELS[key] : mod?.label || MODULE_LABELS[key] || key.replace("_", " ");
}

/** Pesquisas anteriores à 1.4.56: a Sinonímia lia o corpus e citava [T#]; é a atual Sinonimologia (Compreensão). */
export function legacySinonimia(mods: Record<string, ModuleResult>): Record<string, ModuleResult> {
  if (!mods.sinonimia || mods.sinonimologia) return mods;
  const { sinonimia, ...rest } = mods;
  return { ...rest, sinonimologia: { ...sinonimia, label: "Sinonimologia" } };
}

/** Pesquisas antigas guardam as Analogias num módulo só, com um título `###` por bloco: separa nos 4 atuais. */
export function splitLegacyAnalogias(mods: Record<string, ModuleResult>): Record<string, ModuleResult> {
  const old = mods.analogias;
  if (!old?.content || Object.keys(mods).some((k) => k.startsWith("analogias_"))) return mods;
  const keyOf = (h: string) => {
    const t = fold(h);
    return t.includes("especialidade") || t.includes("campo") ? "analogias_campos"
      : t.includes("parafato") ? "analogias_parafatos" : t.includes("atribut") ? "analogias_atributos"
      : t.includes("antagon") ? "analogias_antagonicos" : null;
  };
  const labels: Record<string, string> = {
    analogias_campos: "Especialidades Conscienciológicas", analogias_parafatos: "Parafatos e Fenômenos Correlatos",
    analogias_atributos: "Atributos Conscienciais e Posturas", analogias_antagonicos: "Antonimologia",
  };
  const out: Record<string, ModuleResult> = { ...mods };
  delete out.analogias;
  for (const part of old.content.split(/^#{1,6}\s+/m).slice(1)) {
    const nl = part.indexOf("\n");
    const key = keyOf(nl < 0 ? part : part.slice(0, nl));
    if (key) out[key] = { ...old, label: labels[key], content: (nl < 0 ? "" : part.slice(nl + 1)).trim() };
  }
  return Object.keys(out).some((k) => k.startsWith("analogias_")) ? out : mods;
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

const AXIS_GROUPS: Record<string, [string, string, string, string]> = {
  analogias_atributos: ["Predispõe", "Fatores predisponentes (Pré-requisitos)", "Decorre", "Efeitos e aquisições evolutivas"],
  analogias_antagonicos: ["Opõe", "Antônimos e polos opostos", "Bloqueia", "Fatores bloqueadores e antagônicos"],
};

/** Renderiza Atributos e Antonimologia estratificados em dois sub-blocos visuais claros (sem perder a compatibilidade com pesquisas antigas). */
export function TypedAxisList({ moduleKey, text, onResearch }: {
  moduleKey: string; text: string; onResearch?: (term: string) => void;
}) {
  const spec = AXIS_GROUPS[moduleKey];
  if (!spec) return null;
  const [tagA, titleA, tagB, titleB] = spec;
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  const itemsA: { term: string; body: string }[] = [];
  const itemsB: { term: string; body: string }[] = [];
  const other: string[] = [];
  const re = new RegExp(`^[-*•]\\s+\\*\\*(.+?)\\*\\*\\s*(${tagA}|${tagB}):\\s*(.+)$`, "i");
  for (const ln of lines) {
    const m = ln.match(re);
    if (!m) { other.push(ln); continue; }
    const term = m[1].replace(/:$/, "").trim();
    const kind = m[2].toLowerCase();
    const body = m[3].trim();
    if (kind === tagA.toLowerCase()) itemsA.push({ term, body });
    else itemsB.push({ term, body });
  }
  if (!itemsA.length && !itemsB.length) return null;
  const renderRows = (rows: { term: string; body: string }[]) => (
    <ul className="space-y-1.5">
      {rows.map((it, i) => (
        <li key={i} className="flex items-baseline gap-2">
          <span aria-hidden className="text-muted">•</span>
          <span className="prose-cons min-w-0 flex-1">
            {onResearch ? (
              <button type="button" onClick={() => onResearch(it.term)}
                className="font-semibold text-ink underline decoration-dotted decoration-[var(--tone-bd)] underline-offset-2 hover:text-[var(--tone)]"
                title={`Pesquisar «${it.term}»`}>
                {capFirst(it.term)}
              </button>
            ) : <strong className="font-semibold text-ink">{capFirst(it.term)}</strong>}
            {": "}
            <InlineCorpus text={it.body} onResearch={onResearch} />
          </span>
        </li>
      ))}
    </ul>
  );
  return (
    <div className="space-y-4">
      {itemsA.length > 0 && (
        <div>
          <h4 className="mb-1.5 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">{titleA}</h4>
          {renderRows(itemsA)}
        </div>
      )}
      {itemsB.length > 0 && (
        <div className={itemsA.length ? "border-t border-[var(--line)] pt-3.5" : undefined}>
          <h4 className="mb-1.5 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">{titleB}</h4>
          {renderRows(itemsB)}
        </div>
      )}
      {other.length > 0 && (
        <div className="border-t border-[var(--line)] pt-3 text-sm text-ink-soft">
          {other.map((o, i) => <p key={i}><InlineCorpus text={o} onResearch={onResearch} /></p>)}
        </div>
      )}
    </div>
  );
}
