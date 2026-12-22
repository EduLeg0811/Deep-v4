import { useCallback, useReducer, useRef } from "react";
import type { FieldAnswer } from "../components/FieldChoice";
import { api } from "./api";
import { NO_SOURCES } from "./config";
import { INITIAL_PORTEIRA_STATE, porteiraReducer, studyScope, type CheckResult } from "./porteira";
import { roleValues } from "./settings";
import type { MultiMode, QueryPlan, Research, Settings } from "./types";

interface UsePorteiraOpts {
  settings: Settings;
  stopWatch: () => void;
  onCurrent: (job: Research | null) => void;
  onError: (msg: string | null) => void;
  onStarted: (job: Research) => void;
}

const RAW_BOOL_RE = /[&|!*"]|\b(?:AND|OR|NOT)\b/;

/** Máquina de estados da Porteira (correção ortográfica, termo ausente, disambiguação, campo semântico e envio). */
export function usePorteira({ settings, stopWatch, onCurrent, onError, onStarted }: UsePorteiraOpts) {
  const [state, dispatch] = useReducer(porteiraReducer, INITIAL_PORTEIRA_STATE);
  const startSeq = useRef(0);
  const sourcesOnce = useRef<string[] | null>(null);
  const fieldAnswer = useRef<FieldAnswer | null>(null);
  const typedRef = useRef<{ typed: string; reason: string; asPhrase?: boolean; plan?: QueryPlan }>({ typed: "", reason: "" });

  const launch = useCallback(async (seq: number, term: string, multiMode?: MultiMode, sources?: string[], override?: Settings) => {
    const eff = override ?? settings;
    // um conceito, e a porteira pergunta o que estudar: a pergunta vem antes (retoma por `pickField`)
    if (!multiMode && studyScope(eff) === "ask" && !fieldAnswer.current) {
      const ids = sources ?? sourcesOnce.current ?? override?.sources;
      dispatch({
        type: "OPEN_FIELD",
        field: { seq, term, sources: ids?.filter((id) => id !== NO_SOURCES), args: [multiMode, sources] },
      });
      return;
    }
    const ans = fieldAnswer.current;
    fieldAnswer.current = null;
    const termScope = ans?.scope ?? (studyScope(eff) === "literal" ? "literal" : "campo");
    // «Refazer em todas as obras» (termo raro): só nesta pesquisa; os Ajustes não mudam
    sources ??= sourcesOnce.current ?? undefined;
    sourcesOnce.current = null;
    const { typed, reason, asPhrase, plan } = typedRef.current;
    const payload: Partial<Settings> = {
      ...eff, ...(sources ? { sources } : {}), ...(multiMode ? { multiMode } : {}),
      ...(typed ? { porteiraTyped: typed } : {}), ...(reason ? { porteiraReason: reason } : {}),
      ...(asPhrase ? { asPhrase: true } : {}), ...(plan ? { queryPlan: plan } : {}),
      termScope, ...(ans?.fieldForms ? { fieldForms: ans.fieldForms } : {}), ...(ans?.fieldOff?.length ? { fieldOff: ans.fieldOff } : {}),
      ...(ans?.familyForms ? { familyForms: ans.familyForms } : {}),
      ...(ans?.acepcao ? { acepcao: ans.acepcao, acepcaoOutras: ans.acepcaoOutras ?? [] } : {}),
      ...(ans?.userSense ? { userSense: ans.userSense } : {}),
      ...(ans?.concepts?.length ? { concepts: ans.concepts } : {}),
    };
    if (!payload.lexicalQuery?.trim()) delete payload.lexicalQuery;
    const job = await api.start(term, payload);
    if (seq !== startSeq.current) {
      api.cancel(job.id).catch(() => undefined);
      return;
    }
    onStarted(job);
  }, [settings, onStarted]);

  const gate = useCallback(async (seq: number, term: string, c: CheckResult | null, from?: string) => {
    if (c) {
      const spell = c.changed ? { original: from ?? c.original, term: c.term, reason: c.reason }
        : from ? { original: from, term, reason: "equivalente do corpus" } : null;
      if (c.plan || c.multi?.parts.length || c.glossary?.options.length) {
        const asked = [...new Set([...(c.plan?.conceitos ?? []),
          ...(c.multi?.parts.length ? [...c.multi.parts, term] : [term, ...(c.glossary?.options ?? []).map((o) => o.term)])])];
        api.searchPreview(asked, { ...settings, sources: settings.sources.filter((id) => id !== NO_SOURCES) })
          .then((r) => seq === startSeq.current && dispatch({
            type: "SET_PREVIEW",
            preview: Object.fromEntries(r.items.map((x) => [x.term.toLowerCase(), x])),
          }))
          .catch(() => { /* sem prévia: os cartões seguem só com os termos */ });
        dispatch({
          type: "OPEN_CHOICE",
          clearPreview: true,
          choice: {
            typed: term, spell,
            options: c.multi?.parts.length ? [] : c.glossary?.options ?? [],
            typedFirst: !c.multi?.parts.length && !!c.glossary?.typedFirst,
            typedReason: c.glossary?.typedReason,
            multi: c.multi?.parts,
            cohesion: c.multi?.cohesion,
            joined: c.multi?.joined,
            unit: !c.multi?.parts.length && c.cohesion?.kind === "locution" && c.cohesion.concepts ? c.cohesion : null,
            plan: c.plan,
            presence: c.presence,
          },
        });
        return;
      }
    }
    await launch(seq, term);
  }, [settings, launch]);

  const start = useCallback(async (term: string, literal = false, from?: string, override?: Settings) => {
    const eff = override ?? settings;
    const rawBool = RAW_BOOL_RE.test(term);
    const porteiraOff = eff.porteiraMode === "off" || rawBool;
    const skipCheck = literal || porteiraOff;
    typedRef.current = { typed: from ?? term, reason: from ? "equivalente do corpus escolhido na porteira" : "" };
    fieldAnswer.current = skipCheck
      ? { scope: rawBool ? "literal" : eff.termScope === "campo" ? "campo" : "literal" }
      : null;
    onError(null);
    stopWatch();
    dispatch({ type: "START_BEGIN", checking: !skipCheck });
    const seq = ++startSeq.current;
    if (porteiraOff) {
      try {
        await launch(seq, term, undefined, undefined, eff);
      } catch (e) {
        if (seq !== startSeq.current) return;
        onCurrent(null);
        onError((e as Error).message);
      }
      return;
    }
    if (literal) {
      onCurrent({
        id: `pending-${seq}`, term, query: term, status: "running", error: null,
        createdAt: new Date().toISOString(), finishedAt: null, settings: { ...eff }, version: 0,
        steps: [{ id: "ortografia", label: "Verificando a grafia", status: "skipped", detail: "", ms: null }],
      });
    }
    let c: CheckResult | null = null;
    try {
      if (!literal) {
        const reads = !from && (term.trim().split(/\s+/).length >= 3 || /\?\s*$/.test(term));
        const mode = eff.porteiraMode === "grafia" ? "grafia" : "variantes";
        c = await api.checkTerm(term, eff.glossaryMode, mode,
          eff.sources.filter((id) => id !== NO_SOURCES), true, reads ? 55_000 : 25_000,
          roleValues(eff, ["rapido", "raciocinio"]), eff.llmCache !== false, eff.familyMax).catch(() => null);
        dispatch({ type: "CHECKING", value: false });
        if (seq !== startSeq.current) return;
        if (!c) {
          dispatch({ type: "OPEN_CHOICE", choice: { typed: term, spell: null, options: [], readMissed: true } });
          return;
        }
        if (c?.changed) {
          dispatch({ type: "SET_CORRECTION", correction: { original: from ?? term, term: c.term, reason: c.reason } });
          if (!from) typedRef.current.reason = c.reason || "grafia corrigida";
          term = c.term;
        } else if (from) {
          dispatch({ type: "SET_CORRECTION", correction: { original: from, term, reason: "", kind: "glossary" } });
        }
        if (!from && c?.presence && c.presence.docs === 0 && !c.multi?.parts.length && !c.plan) {
          const ai = eff.porteiraMode !== "grafia";
          dispatch({ type: "OPEN_MATCH", match: { typed: term, presence: c.presence, ai, check: c } });
          api.corpusMatch(term, eff.sources.filter((id) => id !== NO_SOURCES), ai,
            roleValues(eff, ["rapido", "raciocinio"]))
            .then((r) => seq === startSeq.current && dispatch({ type: "UPDATE_MATCH", patch: { options: r.options, models: r.models } }))
            .catch(() => seq === startSeq.current && dispatch({ type: "UPDATE_MATCH", patch: { options: [], failed: true } }));
          return;
        }
      }
      if (override && !c?.plan && !c?.multi?.parts.length && !c?.glossary?.options.length) {
        await launch(seq, term, undefined, undefined, eff);
        return;
      }
      await gate(seq, term, c, from);
    } catch (e) {
      dispatch({ type: "CHECKING", value: false });
      if (seq !== startSeq.current) return;
      onCurrent(null);
      onError((e as Error).message);
    }
  }, [settings, stopWatch, onCurrent, onError, gate, launch]);

  const startAll = useCallback((term: string) => {
    sourcesOnce.current = [];
    return start(term);
  }, [start]);

  const pickMatch = useCallback(async (picked: string, keep: boolean) => {
    if (!state.match) return;
    const { typed, check } = state.match;
    dispatch({ type: "CLOSE_MATCH" });
    if (!keep) return start(picked, false, typed);
    const seq = ++startSeq.current;
    try {
      await gate(seq, typed, check);
    } catch (e) {
      if (seq !== startSeq.current) return;
      onCurrent(null);
      onError((e as Error).message);
    }
  }, [state.match, start, gate, onCurrent, onError]);

  const pickField = useCallback(async (a: FieldAnswer) => {
    const f = state.field;
    dispatch({ type: "CLOSE_FIELD" });
    if (!f || f.seq !== startSeq.current) return;
    fieldAnswer.current = a;
    const head = a.head || f.term;
    if (a.head && a.head.toLowerCase() !== f.term.toLowerCase()) {
      dispatch({ type: "SET_CORRECTION", correction: { original: f.term, term: a.head, reason: "", kind: "glossary" } });
      typedRef.current.reason = [typedRef.current.reason, "termo-cabeça escolhido na porteira"].filter(Boolean).join("; ");
    }
    try {
      await launch(f.seq, head, ...f.args);
    } catch (e) {
      if (f.seq !== startSeq.current) return;
      onCurrent(null);
      onError((e as Error).message);
    }
  }, [state.field, launch, onCurrent, onError]);

  const pickTerm = useCallback(async (picked: string, mode?: MultiMode, answer?: FieldAnswer) => {
    if (!state.choice) return;
    fieldAnswer.current = answer ?? null;
    const { typed, spell, joined, multi } = state.choice;
    const asParts = joined && multi?.length && (mode === "each" || mode === "relation");
    if (joined && !asParts && picked === typed) typedRef.current.asPhrase = true;
    dispatch({ type: "CLOSE_CHOICE" });
    const seq = ++startSeq.current;
    if (picked === typed) dispatch({ type: "SET_CORRECTION", correction: spell ? { ...spell } : null });
    else {
      dispatch({ type: "SET_CORRECTION", correction: { original: typed, term: picked, reason: "", kind: "glossary" } });
      typedRef.current.reason = [typedRef.current.reason, "termo escolhido na porteira"].filter(Boolean).join("; ");
    }
    try {
      await launch(seq, asParts ? multi!.join(" e ") : picked, mode === "each" || mode === "relation" ? mode : undefined);
    } catch (e) {
      if (seq !== startSeq.current) return;
      onCurrent(null);
      onError((e as Error).message);
    }
  }, [state.choice, launch, onCurrent, onError]);

  const pickPlan = useCallback(async (
    allSources = false,
    answer?: FieldAnswer,
    override?: { term?: string; mode?: MultiMode; conceitos?: string[] },
  ) => {
    const plan = state.choice?.plan;
    if (!plan) return;
    fieldAnswer.current = answer ?? null;
    dispatch({ type: "CLOSE_CHOICE" });
    const seq = ++startSeq.current;
    dispatch({ type: "SET_CORRECTION", correction: null });
    const chosenMode = override?.mode ?? (plan.mode === "relation" ? "relation" : undefined);
    const chosenTerm = override?.term ?? plan.term;
    const chosenPlan: QueryPlan = override
      ? { ...plan, term: chosenTerm, conceitos: override.conceitos ?? plan.conceitos, mode: chosenMode === "relation" ? "relation" : "single" }
      : plan;
    typedRef.current.plan = chosenPlan;
    typedRef.current.reason = [typedRef.current.reason, "leitura da consulta pela IA"].filter(Boolean).join("; ");
    try {
      await launch(seq, chosenTerm, chosenMode === "each" || chosenMode === "relation" ? chosenMode : undefined, allSources ? [] : undefined);
    } catch (e) {
      if (seq !== startSeq.current) return;
      onCurrent(null);
      onError((e as Error).message);
    }
  }, [state.choice, launch, onCurrent, onError]);

  const cancelChoice = useCallback(() => {
    startSeq.current++;
    fieldAnswer.current = null;
    dispatch({ type: "CANCEL" });
    onCurrent(null);
  }, [onCurrent]);

  const abortPending = useCallback(() => {
    startSeq.current++;
    fieldAnswer.current = null;
    dispatch({ type: "CANCEL" });
    onCurrent(null);
  }, [onCurrent]);

  const clearForOpen = useCallback(() => {
    startSeq.current++;
    fieldAnswer.current = null;
    dispatch({ type: "CLEAR_FOR_OPEN" });
  }, []);

  return {
    ...state,
    start,
    startAll,
    pickMatch,
    pickField,
    pickTerm,
    pickPlan,
    cancelChoice,
    abortPending,
    clearForOpen,
  };
}

