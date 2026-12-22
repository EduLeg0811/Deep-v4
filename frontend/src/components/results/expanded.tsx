/** Aba «Léxica expandida»: as outras formas do campo semântico (siglas, derivados, compostos, sinônimos do
 *  Thesaurus e da IA) e a busca semântica do termo, com os parágrafos que a base avaliou. A Busca léxica fica com o
 *  termo literal e as flexões dele. */
import { useMemo, useState } from "react";
import { formLabel } from "../../lib/forms";
import { fold } from "../../lib/text";
import type { LexicalSource, ResearchResult } from "../../lib/types";
import { cx } from "../ui";
import { ResultsLayout } from "../ViewMode";
import { equivalentsOf, lexicalHighlight, type EqOrigin } from "./Equivalents";
import { Panorama, SourceBlock } from "./lexical";

const ORIGIN: Record<string, string> = {
  variant: "derivado", alias: "sigla", expansion: "por extenso", prefixed: "prefixado", compound: "composto",
  synonym: "sinônimo do Thesaurus", irma: "expressão irmã", ia: "sinônimo da IA", thesaurus: "Thesaurus",
};
const SEM = "__semantic__";

/** Os parágrafos da léxica expandida (alsoRead) e as formas dela; com vários conceitos (Busca Corpus), as que ela registrou. */
export function expandedOf(r: ResearchResult, rAll: ResearchResult, term: string) {
  const also = r.lexical?.alsoRead ?? [];
  const literal = new Set([fold(term), ...(r.lexical?.thesaurusForms ?? []).map(fold)]);
  const lx = r.lexical;
  const ai = lx?.field?.synonyms ?? [];
  const multiForms: { form: string; origin: EqOrigin; docs?: number }[] = [
    ...(lx?.funnelForms ?? []).map((form) => ({ form, origin: "thesaurus" as const })),
    ...(lx?.layerForms?.familia ?? []).map((form) => ({ form, origin: "thesaurus" as const })),
    ...(lx?.layerForms?.vizinhanca ?? []).map((form) => ({ form, origin: "synonym" as const })),
    ...ai.map((x) => ({ form: x.form, origin: "ia" as const, docs: x.docs })),
  ];
  const forms = rAll.multi ? (also.length ? multiForms : []) : (equivalentsOf(term, r, rAll)[0]?.forms ?? []).filter((f) => !literal.has(fold(f.form)));
  const total = also.reduce((n, s) => n + s.total, 0);
  return { also, forms, total };
}

export function ExpandedLexical({ r, rAll, term, corpus = false, labels, active, onRead }: {
  r: ResearchResult;
  rAll: ResearchResult;
  term: string;
  corpus?: boolean;
  /** Nome de cada obra (as da busca e as sem ocorrência), para o Panorama. */
  labels: { indexId: string; label: string }[];
  active: string | null;
  onRead: (key: string | null) => void;
}) {
  const { also, forms } = expandedOf(r, rAll, term);
  const [pick, setPick] = useState<string | null>(null);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const n = (x: number) => x.toLocaleString("pt-BR");
  const rated = (x: number) => corpus ? `${n(x)} achado${x === 1 ? "" : "s"}` : `${n(x)} avaliado${x === 1 ? "" : "s"}`;
  // quantos parágrafos avaliados cada forma trouxe (a semântica, à parte)
  const byForm = useMemo(() => {
    const m = new Map<string, number>();
    for (const s of also) for (const it of [...s.items, ...(s.more ?? [])]) {
      const k = it.via === "semantic" ? SEM : fold(it.form ?? "");
      m.set(k, (m.get(k) ?? 0) + 1);
    }
    return m;
  }, [also]);
  const shown: LexicalSource[] = useMemo(() => {
    if (!pick) return also;
    const keep = (it: { via?: string; form?: string }) => (pick === SEM ? it.via === "semantic" : it.via !== "semantic" && fold(it.form ?? "") === pick);
    return also.flatMap((s) => {
      const items = [...s.items, ...(s.more ?? [])].filter(keep);
      return items.length ? [{ ...s, items: items.slice(0, s.shown || 10), more: items.slice(s.shown || 10), total: items.length }] : [];
    });
  }, [also, pick]);
  const re = useMemo(() => {
    const fs = pick && pick !== SEM ? forms.filter((f) => fold(f.form) === pick) : forms;
    return lexicalHighlight(`"${term}"`, fs);
  }, [forms, pick, term]);
  // com vários conceitos, a soma das formas contaria parágrafos fora da consulta: valem os trechos trazidos
  const multi = !!rAll.multi;
  const by = multi ? Object.fromEntries(also.map((s) => [s.indexId, s.total])) : r.lexical?.field?.bySource ?? {};
  const label = (id: string) => labels.find((l) => l.indexId === id)?.label ?? id.toUpperCase();
  const pano = Object.entries(by).map(([indexId, total]) => ({ indexId, label: label(indexId), total })).sort((a, b) => b.total - a.total);
  const panoZero = labels.filter((l) => !pano.some((p) => p.indexId === l.indexId));
  const semN = byForm.get(SEM) ?? 0;
  const chip = (key: string | null, text: string, sub: string) => (
    <button key={key ?? "all"} type="button" onClick={() => setPick(key)}
      className={cx("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12.5px]",
        pick === key ? "border-[var(--tone-sky-bd)] bg-[var(--tone-sky-bg)] font-semibold text-[var(--tone-sky-fg)]" : "border-line text-ink-soft hover:bg-paper")}>
      {text}<span className="text-[11px] font-normal text-muted">{sub}</span>
    </button>
  );
  if (!also.length && !forms.length) {
    return <p className="text-sm text-muted">Nenhuma forma além do termo e das flexões dele: a pesquisa estudou só o termo, ou o campo semântico não tem ocorrência nas obras marcadas.</p>;
  }
  return (
    <div className="space-y-4">
      <p className="rounded-lg bg-[var(--tone-sky-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-sky-fg)]">
        {corpus
          ? `Variantes léxicas da raiz, derivados e sinônimos de «${term}» encontrados nas obras selecionadas, separados do termo literal e das flexões dele (aba Busca léxica).`
          : `As outras formas do campo semântico de «${term}» que a Base canônica leu além do termo e das flexões dele (aba Busca léxica): siglas e derivados, compostos, sinônimos do Thesaurus e da IA, e a busca semântica do termo. Os parágrafos abaixo são os que a IA avaliou para a base, da maior nota à menor.`}
      </p>
      {pano.length > 0 && (
        <ResultsLayout>
          <Panorama sources={pano} zero={panoZero} title="Panorama por obra · léxica expandida"
            footer={<p className="mt-3 border-t border-line pt-2 text-[11.5px] text-muted">{multi
              ? "Trechos que só as outras formas trouxeram, em cada obra."
              : "Parágrafos das outras formas em cada obra, somadas as formas (um parágrafo com duas conta duas vezes)."}</p>} />
        </ResultsLayout>
      )}
      <div className="flex flex-wrap gap-1.5">
        {chip(null, "Todas", `· ${n(also.reduce((a, s) => a + s.items.length + (s.more?.length ?? 0), 0))}`)}
        {forms.map((f) => chip(fold(f.form), formLabel(f.form), `${ORIGIN[f.origin] ?? "Thesaurus"}${f.docs != null ? ` · ${n(f.docs)} nas obras` : ""} · ${rated(byForm.get(fold(f.form)) ?? 0)}`))}
        {semN > 0 && chip(SEM, "busca semântica do termo", `· ${rated(semN)}`)}
      </div>
      {shown.map((s, i) => {
        const k = `exp:${s.indexId}`;
        return (
          <SourceBlock key={k} src={s} index={i} re={re} active={active} onRead={onRead}
            open={open[k] ?? false} onToggle={() => setOpen((o) => ({ ...o, [k]: !(o[k] ?? false) }))} />
        );
      })}
      {!shown.length && <p className="text-sm text-muted">Nenhum parágrafo desta forma entre os avaliados pela base.</p>}
    </div>
  );
}
