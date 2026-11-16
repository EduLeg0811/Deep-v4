import { useMemo, useState } from "react";
import { RELATION_TAB } from "../components/ConceptTabs";
import { seedThesaurus } from "../components/ThesaurusView";
import { lexKey } from "../components/results/lexical";
import { legacySinonimia, splitLegacyAnalogias } from "../components/results/modules";
import type { Tab } from "../components/results/shared";
import { NO_SOURCES } from "./config";
import { termRegex } from "./text";
import type { Citation, LexicalItem, LexicalSource, Research, ResearchResult } from "./types";

const REL = RELATION_TAB;

/** Deriva seleção de conceito/relação, fontes léxicas filtradas, mapas de citações e resultados por aba em consultas simples ou multi-conceito. */
export function useMultiSelection(
  research: Research,
  r0: ResearchResult,
  tab: Tab,
  allSourcesCount: number,
) {
  const rAll = useMemo(
    () => ({ ...r0, modules: splitLegacyAnalogias(legacySinonimia(r0.modules)) }),
    [r0],
  );
  const multi = rAll.multi;
  const [partSel, setPartSel] = useState<string | null>(null);

  const relRunning = research.status === "running" && !rAll.relation?.done;
  const relHasText = !!(rAll.relation?.dossie || rAll.relation?.tabelas?.length);
  const relHasParas = !!rAll.relation?.sources?.length;
  const relAvail = !!multi && (
    multi.mode === "relation"
    || (tab === "cosmo" || tab === "neo" || tab === "inter" || tab === "sist" || tab === "familia"
      ? false
      : tab === "lexica" || tab === "geral"
        ? relHasParas || relRunning
        : tab === "aprof"
          ? relHasText || relRunning
          : true)
  );

  const perConcept = multi?.mode === "relation" && (tab === "cosmo" || tab === "neo" || tab === "familia");

  const orchTerms = (key: "terminologia" | "familia") => {
    const t = rAll.orchestration?.abas[key]?.termos?.filter(Boolean);
    const kept = key === "terminologia" ? (rAll.parts ?? []).filter((p) => !p.skipped).map((p) => p.term) : [];
    return kept.length && rAll.parts?.some((p) => p.skipped) ? kept : t?.length ? t : multi?.parts ?? [];
  };

  const conceptParts = perConcept ? orchTerms(tab === "cosmo" || tab === "neo" ? "terminologia" : "familia") : multi?.parts ?? [];
  const pickConcept = (list: string[]) => (partSel && list.includes(partSel) ? partSel : list[0]);
  const conceptOf = (key: "terminologia" | "familia") =>
    multi ? pickConcept(multi.mode === "relation" ? orchTerms(key) : multi.parts) : null;

  const sel = multi
    ? (perConcept ? pickConcept(conceptParts)
      : multi.mode === "relation" ? REL
        : partSel === REL && relAvail ? REL : (partSel && multi.parts.includes(partSel)) ? partSel : multi.parts[0])
    : null;
  const part = multi && sel && sel !== REL ? rAll.parts?.find((p) => p.term === sel) : undefined;

  const r: ResearchResult = !multi ? rAll
    : sel === REL
      ? { ...rAll, dossie: rAll.relation?.dossie ?? "", dossieNote: rAll.relation?.dossieNote, definologia: null, glossary: undefined, modules: {} }
      : { ...rAll, dossie: part?.dossie ?? "", dossieNote: part?.dossieNote, definologia: part?.definologia ?? null, glossary: part?.glossary, modules: legacySinonimia(part?.modules ?? {}) };

  const selectedError = sel === REL ? rAll.relation?.error : part?.error;
  const rare = Object.entries(rAll.relation?.rare ?? {}).filter(([, v]) => v.synonyms.length);

  const re = useMemo(
    () => (multi ? termRegex(multi.parts.map((p) => `"${p}"`).join(" OR "))
      : termRegex(research.query || research.term, r.lexical?.thesaurusForms ?? [])),
    [research.query, research.term, multi, r.lexical?.thesaurusForms],
  );

  const sources = useMemo(() => r.lexical?.sources ?? [], [r.lexical]);
  const conceptLex = useMemo(() => Object.entries(rAll.relation?.conceptSources ?? {}), [rAll.relation?.conceptSources]);
  const lexSources = useMemo<LexicalSource[]>(() => {
    if (multi?.mode === "relation") return sources.length ? sources : rAll.relation?.sources ?? [];
    if (!multi || multi.mode !== "each" || !sel) return sources;
    if (sel === REL) return rAll.relation?.sources ?? [];
    const cre = termRegex(`"${sel}"`);
    const plainRe = cre ? new RegExp(cre.source, cre.flags.replace("g", "")) : null;
    const belongs = (it: LexicalItem) => (it.part ? it.part === sel : !!plainRe && plainRe.test(it.text));
    return sources.flatMap((s) => {
      const items = s.items.filter(belongs);
      if (!items.length) return [];
      return [{ ...s, items, more: (s.more ?? []).filter(belongs), shown: items.length, total: s.partTotals?.[sel] ?? items.length }];
    });
  }, [multi, sel, sources, rAll.relation]);

  const lexItems = useMemo(() => new Map([...lexSources, ...conceptLex.flatMap(([, ss]) => ss), ...(multi ? [] : r.lexical?.alsoRead ?? [])].flatMap((s) => [...s.items, ...(s.more ?? [])].map((it): [string, Citation] => {
    const meta = (k: string) => it.meta.find((m) => m.key === k)?.value;
    return [lexKey(s, it), {
      id: lexKey(s, it), source: s.label, indexId: s.indexId, row: it.row, title: (it.title ?? "").replace(/\*+/g, ""),
      page: meta("page"), number: meta("number"), text: it.text, trimmed: it.trimmed,
      contextRows: it.contextRows, leadRow: it.leadRow,
    }];
  }))), [lexSources, conceptLex, multi, r.lexical?.alsoRead]);

  const sourceIndex = useMemo(() => new Map(sources.map((s, i) => [s.indexId, i])), [sources]);

  if (multi && r0.thesaurus?.expand) {
    seedThesaurus(research.term, research.settings.sources.filter((id) => id !== NO_SOURCES), allSourcesCount,
      research.settings.thesaurusRelated, r0.thesaurus.expand);
  }

  const lexRe = useMemo(
    () => (multi && sel && sel !== REL ? termRegex(`"${sel}"`) : re),
    [multi, sel, re],
  );

  const canon = multi ? (sel === REL ? rAll.relation?.canon : part?.canon) : rAll.canon;
  const famTerm = multi ? conceptOf("familia") ?? null : research.term;
  const wordTerm = multi ? (sel && sel !== REL ? sel : null) : research.term;
  const termMods = multi ? legacySinonimia(rAll.parts?.find((p) => p.term === conceptOf("terminologia"))?.modules ?? {}) : r.modules;
  const sist = multi ? part?.sistematizacao : rAll.sistematizacao;

  return {
    rAll,
    multi,
    partSel,
    setPartSel,
    relRunning,
    relAvail,
    perConcept,
    conceptParts,
    sel,
    part,
    r,
    selectedError,
    rare,
    re,
    sources,
    conceptLex,
    lexSources,
    lexItems,
    sourceIndex,
    lexRe,
    canon,
    famTerm,
    wordTerm,
    termMods,
    sist,
    conceptOf,
  };
}
