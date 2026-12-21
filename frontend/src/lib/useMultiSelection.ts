import { useMemo, useState } from "react";
import { RELATION_TAB } from "../components/ConceptTabs";
import { seedThesaurus } from "../components/ThesaurusView";
import { equivalentsOf, lexicalHighlight } from "../components/results/Equivalents";
import { lexCitation, lexKey } from "../components/results/lexical";
import { isBlocoTab, type Tab } from "../components/results/shared";
import { partOf } from "./conceito";
import { NO_SOURCES } from "./config";
import { termRegex } from "./text";
import type { LexicalItem, LexicalSource, Research, ResearchResult } from "./types";

const REL = RELATION_TAB;

/** Deriva seleção de conceito/relação, fontes léxicas filtradas, mapas de citações e resultados por aba em consultas simples ou multi-conceito. */
export function useMultiSelection(
  research: Research,
  r0: ResearchResult,
  tab: Tab,
  allSourcesCount: number,
) {
  const rAll = r0;
  const multi = rAll.multi;
  const [partSel, setPartSel] = useState<string | null>(null);

  const relRunning = research.status === "running" && !rAll.relation?.done;
  const relHasText = !!(Object.keys(rAll.relation?.blocos ?? {}).length || rAll.relation?.tabelas?.length);
  const relHasParas = !!rAll.relation?.sources?.length;
  const relAvail = !!multi && (
    multi.mode === "relation"
    || (tab === "terminologia" || tab === "neo" || tab === "interrelacoes" || tab === "dimensoes"
      ? false
      : tab === "lexica" || tab === "geral"
        ? relHasParas || relRunning
        : tab === "sintese"  // 1.6.009: a relação mora na aba Síntese; os outros cards são de cada conceito
          ? relHasText || relRunning
          : isBlocoTab(tab)
          ? false
          : true)
  );

  const perConcept = multi?.mode === "relation" && (tab === "terminologia" || tab === "neo");

  const orchTerms = (key: "terminologia" | "familia") => {
    const t = rAll.orchestration?.abas[key]?.termos?.filter(Boolean);
    const kept = key === "terminologia" ? (rAll.parts ?? []).filter((p) => !p.skipped).map((p) => p.term) : [];
    return kept.length && rAll.parts?.some((p) => p.skipped) ? kept : t?.length ? t : multi?.parts ?? [];
  };

  const conceptParts = perConcept ? orchTerms(tab === "terminologia" || tab === "neo" ? "terminologia" : "familia") : multi?.parts ?? [];
  const pickConcept = (list: string[]) => (partSel && list.includes(partSel) ? partSel : list[0]);
  const conceptOf = (key: "terminologia" | "familia") =>
    multi ? pickConcept(multi.mode === "relation" ? orchTerms(key) : multi.parts) : null;

  const sel = multi
    ? (perConcept ? pickConcept(conceptParts)
      : multi.mode === "relation" ? REL
        : partSel === REL && relAvail ? REL : (partSel && multi.parts.includes(partSel)) ? partSel : multi.parts[0])
    : null;
  const part = multi && sel !== REL ? partOf(rAll, sel) : undefined;

  const r: ResearchResult = !multi ? rAll
    : sel === REL
      ? { ...rAll, aviso: rAll.relation?.aviso, definologia: null, glossary: undefined, modules: {} }
      : { ...rAll, aviso: part?.aviso, definologia: part?.definologia ?? null, glossary: part?.glossary, modules: part?.modules ?? {} };

  const selectedError = sel === REL ? rAll.relation?.error : part?.error;
  const rare = Object.entries(rAll.relation?.rare ?? {}).filter(([, v]) => v.synonyms.length);

  const re = useMemo(() => {
    const query = multi ? multi.parts.map((p) => `"${p}"`).join(" OR ") : research.query || research.term;
    const equivalents = equivalentsOf(research.term, rAll, rAll, undefined, !!multi);
    return lexicalHighlight(query, equivalents.flatMap(({ forms }) => forms));
  }, [research.query, research.term, multi, rAll]);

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

  const lexItems = useMemo(() => new Map([...lexSources, ...conceptLex.flatMap(([, ss]) => ss), ...(multi ? [] : r.lexical?.alsoRead ?? [])]
    .flatMap((s) => [...s.items, ...(s.more ?? [])].map((it) => [lexKey(s, it), lexCitation(s, it)] as const))),
  [lexSources, conceptLex, multi, r.lexical?.alsoRead]);

  const sourceIndex = useMemo(() => new Map(sources.map((s, i) => [s.indexId, i])), [sources]);

  if (multi && r0.thesaurus?.expand) {
    seedThesaurus(research.term, research.settings.sources.filter((id) => id !== NO_SOURCES), allSourcesCount,
      research.settings.thesaurusRelated, r0.thesaurus.expand);
  }

  const lexRe = useMemo(
    () => (multi && sel && sel !== REL ? lexicalHighlight(`"${sel}"`,
      equivalentsOf(sel, rAll, rAll, part).find((concept) => concept.term === sel)?.forms ?? []) : re),
    [multi, sel, re, rAll, part],
  );

  const canon = multi ? (sel === REL ? rAll.relation?.canon : part?.canon) : rAll.canon;
  const famTerm = multi ? conceptOf("familia") ?? null : research.term;
  const wordTerm = multi ? (sel && sel !== REL ? sel : null) : research.term;
  const termMods = multi ? partOf(rAll, conceptOf("terminologia"))?.modules ?? {} : r.modules;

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
    conceptOf,
  };
}
