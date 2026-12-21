/** Card «Equivalentes usados nesta pesquisa» (aba Thesaurus): cada forma que a pesquisa buscou além do termo, de onde
 *  veio (Thesaurus ou IA), quantos parágrafos tem nas obras e quantos trechos levou à Base canônica; e o aviso do
 *  conceito que o Thesaurus não reconhece. */
import { Replace } from "lucide-react";
import { fold, termRegex } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import type { CanonBase, ExpandResult, PartResult, ResearchResult, ThesaurusKind, ThesaurusResult } from "../../lib/types";
import { Pill, ToneCard } from "../ui";

export type EqOrigin = "termo" | ThesaurusKind | "irma" | "ia" | "thesaurus";
interface EqForm { form: string; origin: EqOrigin; docs?: number }
interface EqConcept { term: string; known: boolean; forms: EqForm[]; rare?: boolean; literal?: boolean }

export const ORIGIN: Record<EqOrigin, { label: string; tone: "sage" | "amber" | "sky" | "clay" | "plum" | "indigo" }> = {
  termo: { label: "o termo", tone: "indigo" },
  variant: { label: "variante", tone: "sage" },
  alias: { label: "sigla", tone: "sage" },
  expansion: { label: "expansão da sigla", tone: "sage" },
  prefixed: { label: "prefixado", tone: "amber" },
  compound: { label: "composto", tone: "amber" },
  irma: { label: "expressão irmã", tone: "amber" },
  synonym: { label: "sinônimo do Thesaurus", tone: "sky" },
  ia: { label: "sinônimo sugerido pela IA", tone: "plum" },
  thesaurus: { label: "forma do Thesaurus", tone: "sage" },
};

/** O tipo de cada forma no Thesaurus (consulta de um termo: os grupos; vários conceitos: as camadas de cada um). */
function kindsOf(lookup?: ThesaurusResult, expand?: ExpandResult, concept?: string): Map<string, { kind: ThesaurusKind; docs: number }> {
  const out = new Map<string, { kind: ThesaurusKind; docs: number }>();
  for (const g of lookup?.groups ?? []) for (const f of g.forms) out.set(fold(f.form), { kind: f.kind ?? g.kind, docs: f.docs });
  const c = concept ? expand?.concepts?.find((x) => fold(x.term) === fold(concept)) : undefined;
  for (const l of c?.layers ?? []) {
    if (l.kind === "related") continue;  // o termo (exact) entra com a contagem dele
    for (const f of l.forms) if (!out.has(fold(f.form))) out.set(fold(f.form), { kind: l.kind as ThesaurusKind, docs: f.docs });
  }
  return out;
}

const dedupe = (forms: EqForm[]) => forms.filter((f, i) => forms.findIndex((g) => fold(g.form) === fold(f.form)) === i);

/** As formas efetivamente usadas na pesquisa, na grafia em que podem aparecer no corpo do trecho. */
export function lexicalHighlight(query: string, forms: EqForm[]): RegExp | null {
  const family: string[] = [];
  const synonyms: string[] = [];
  for (const { form, origin } of forms) {
    if (origin === "termo") continue;
    const target = origin === "synonym" || origin === "ia" ? synonyms : family;
    target.push(form);
    const display = formLabel(form);
    if (display !== form && !display.includes("(")) target.push(display);
  }
  return termRegex(query, family, synonyms, false);
}

/** Os equivalentes da pesquisa, por conceito: termo único, um conceito da consulta «A e B» ou a relação inteira. */
export function equivalentsOf(term: string, r: ResearchResult, rAll: ResearchResult, part?: PartResult, isRel = false): EqConcept[] {
  const multi = rAll.multi;
  const expand = rAll.thesaurus?.expand;
  if (!multi) {
    const lx = r.lexical;
    const kinds = kindsOf(rAll.thesaurus?.lookup, expand, term);
    const count = (f: string) => lx?.termCounts?.[f] ?? kinds.get(fold(f))?.docs;
    const ai = lx?.field?.synonyms ?? lx?.rare?.synonyms ?? [];
    const aiKeys = new Set(ai.map((x) => fold(x.form)));
    const related = new Set((lx?.layerForms?.vizinhanca ?? []).map(fold));
    const thes = (f: string): EqForm => ({
      form: f, docs: count(f),
      origin: aiKeys.has(fold(f)) ? "ia" : related.has(fold(f)) ? "synonym" : kinds.get(fold(f))?.kind ?? "thesaurus",
    });
    return [{
      term, known: !!rAll.thesaurus?.lookup?.found, rare: !!lx?.rare?.rare, literal: lx?.field?.scope === "literal",
      forms: dedupe([
        { form: term, origin: "termo", docs: count(term) },
        ...(lx?.thesaurusForms ?? []).map(thes), ...(lx?.funnelForms ?? []).map(thes),
        // na Família, o que o Thesaurus não registra são as expressões irmãs da locução (achadas no corpus)
        ...(lx?.layerForms?.familia ?? []).map((f) => kinds.has(fold(f)) || related.has(fold(f)) || aiKeys.has(fold(f))
          ? thes(f) : { form: f, origin: "irma" as const, docs: count(f) }),
        ...(lx?.layerForms?.vizinhanca ?? []).map(thes),
        ...ai.map((x) => ({ form: x.form, origin: "ia" as const, docs: x.docs })),
      ]),
    }];
  }
  const known = (p: string) => !!expand?.concepts?.some((c) => fold(c.term) === fold(p) && c.known);
  const one = (p: string, forms: string[]): EqConcept => {
    const kinds = kindsOf(undefined, expand, p);
    const syn = rAll.relation?.field?.[p]?.synonyms ?? rAll.relation?.rare?.[p]?.synonyms ?? part?.fieldSynonyms ?? [];
    const synSet = new Set(syn.map((x) => fold(x.form)));
    return {
      term: p, known: known(p), rare: !!rAll.relation?.rare?.[p],
      forms: dedupe([
        { form: p, origin: "termo", docs: kinds.get(fold(p))?.docs ?? rAll.relation?.rare?.[p]?.paragraphs },
        ...forms.filter((f) => !synSet.has(fold(f))).map((f): EqForm => ({ form: f, origin: kinds.get(fold(f))?.kind ?? "thesaurus", docs: kinds.get(fold(f))?.docs })),
        ...syn.map((x) => ({ form: x.form, origin: "ia" as const, docs: x.docs })),
      ]),
    };
  };
  if (isRel || multi.mode === "relation") return multi.parts.map((p) => one(p, rAll.relation?.forms?.[p] ?? []));
  return part ? [one(part.term, part.funnelForms ?? [])] : [];
}

/** Trechos da base que cada forma trouxe (pela forma do léxico gravada no trecho). */
export function canonCounts(canon?: CanonBase): { byForm: Map<string, number>; semantic: number } {
  const byForm = new Map<string, number>();
  let semantic = 0;
  for (const it of canon?.items ?? []) {
    if (it.via === "semantic") semantic += 1;
    else if (it.form) byForm.set(fold(it.form), (byForm.get(fold(it.form)) ?? 0) + 1);
  }
  return { byForm, semantic };
}

export function EquivalentsCard({ concepts, canon }: { concepts: EqConcept[]; canon?: CanonBase }) {
  if (!concepts.length) return null;
  const { byForm, semantic } = canonCounts(canon);
  const n = (x: number) => x.toLocaleString("pt-BR");
  return (
    <ToneCard tone="indigo" icon={<Replace size={14} />} title="Equivalentes usados nesta pesquisa">
      <p className="mb-3 text-[12.5px] leading-snug text-muted">
        O campo semântico que a pesquisa buscou para montar a Base canônica: o termo, as formas do Thesaurus (relações
        explícitas no corpus) e, estudando a ideia, os sinônimos de mesmo sentido sugeridos pela IA e contados nas obras.
        A coluna «na base» diz quantos trechos cada forma levou à aba Canônica.
      </p>
      <div className="space-y-4">
        {concepts.map((c) => (
          <div key={c.term}>
            {concepts.length > 1 && <h4 className="mb-1.5 font-serif text-[1.02rem] font-semibold text-ink">{c.term}</h4>}
            {!c.known && (
              <p className="mb-2 rounded-lg bg-[var(--tone-amber-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-amber-fg)]">
                «{c.term}» não é termo do Thesaurus: não é título de verbete da Enciclopédia, de pensata do Léxico de
                Ortopensatas nem de entrada do DAC, e por isso o índice não tem variantes nem sinônimos dele.{" "}
                {c.forms.some((f) => f.origin === "ia")
                  ? "Os sinônimos abaixo vieram da IA, contados nas obras."
                  : c.literal ? "A pesquisa estudou só o termo (escolha da porteira)." : "A pesquisa leu o termo literal (e as formas que o funil achou)."}
              </p>
            )}
            <table className="w-full text-[12.5px]">
              <thead>
                <tr className="text-left text-[11px] text-muted uppercase">
                  <th className="pb-1 font-semibold">Forma</th>
                  <th className="pb-1 font-semibold">Origem</th>
                  <th className="pb-1 text-right font-semibold">Parágrafos</th>
                  <th className="pb-1 text-right font-semibold">Na base</th>
                </tr>
              </thead>
              <tbody>
                {c.forms.map((f) => {
                  const o = ORIGIN[f.origin] ?? ORIGIN.thesaurus;
                  const inBase = byForm.get(fold(f.form)) ?? 0;
                  return (
                    <tr key={f.form} className="border-t border-line/60">
                      <td className="py-1 pr-2 font-medium text-ink">{formLabel(f.form)}</td>
                      <td className="py-1 pr-2"><Pill tone={o.tone}>{o.label}</Pill></td>
                      <td className="py-1 text-right tabular-nums text-muted">{f.docs != null ? n(f.docs) : "—"}</td>
                      <td className={`py-1 text-right tabular-nums ${inBase ? "font-semibold text-ink" : "text-muted"}`}>{n(inBase)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {c.forms.length === 1 && c.known && (
              <p className="mt-1.5 text-[12px] text-muted">O Thesaurus não registra variante, sigla nem sinônimo de «{c.term}» com ocorrência nas obras marcadas.</p>
            )}
          </div>
        ))}
      </div>
      {semantic > 0 && (
        <p className="mt-3 text-[12px] text-muted">
          Mais {n(semantic)} {semantic === 1 ? "trecho da base veio" : "trechos da base vieram"} da busca semântica (sem forma do léxico).
        </p>
      )}
    </ToneCard>
  );
}
