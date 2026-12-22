import type { GlossaryOption } from "../components/TermChoice";
import type { api } from "./api";
import type { Cohesion, CorpusMatchOption, MultiMode, Presence, QueryPlan, SearchPreview, Settings } from "./types";

export type CheckResult = Awaited<ReturnType<typeof api.checkTerm>>;

/** O que estudar, pelos Ajustes. «Perguntar» só pergunta com a porteira em Variantes: em Grafia (só corrige) e
 *  Desligada não há tela de escolha, e a pesquisa estuda o termo literal. */
export function studyScope(s: Pick<Settings, "porteiraMode" | "termScope">): "ask" | "campo" | "literal" {
  const scope = s.termScope ?? "ask";
  return scope === "ask" && (s.porteiraMode ?? "variantes") !== "variantes" ? "literal" : scope;
}

/** Na Busca Corpus só semântica não há busca léxica: as formas marcadas não entram; valem a acepção e a nuance. */
export function formsUnused(s: Pick<Settings, "researchMode" | "searchType">): boolean {
  return s.researchMode === "corpus" && s.searchType === "semantic";
}

interface PorteiraCorrection {
  original: string;
  term: string;
  reason: string;
  kind?: "glossary";
}

interface PorteiraFieldPrompt {
  seq: number;
  term: string;
  /** Obras só desta pesquisa («em todas as obras»); sem elas, valem as marcadas nos Ajustes, mesmo que mudem na tela. */
  sources?: string[];
  args: [MultiMode | undefined, string[] | undefined];
}

interface PorteiraChoice {
  typed: string;
  spell: { original: string; term: string; reason: string } | null;
  options: GlossaryOption[];
  typedFirst?: boolean;
  typedReason?: "contextual";
  multi?: string[];
  cohesion?: Cohesion | null;
  joined?: boolean;
  /** A frase é uma locução do corpus cujas palavras também são conceitos: as partes ficam como opção secundária. */
  unit?: Cohesion | null;
  plan?: QueryPlan | null;
  presence?: { docs: number; corpus: number } | null;
  readMissed?: boolean;
}

interface PorteiraMatch {
  typed: string;
  presence: Presence;
  ai: boolean;
  options?: CorpusMatchOption[];
  models?: string[];
  failed?: boolean;
  check: CheckResult;
}

type PorteiraPhase = "idle" | "checking" | "match" | "choice" | "field";

interface PorteiraState {
  checking: boolean;
  correction: PorteiraCorrection | null;
  preview: Record<string, SearchPreview> | undefined;
  field: PorteiraFieldPrompt | null;
  choice: PorteiraChoice | null;
  match: PorteiraMatch | null;
}

export const INITIAL_PORTEIRA_STATE: PorteiraState = {
  checking: false,
  correction: null,
  preview: undefined,
  field: null,
  choice: null,
  match: null,
};

type PorteiraAction =
  | { type: "START_BEGIN"; checking: boolean }
  | { type: "CHECKING"; value: boolean }
  | { type: "SET_CORRECTION"; correction: PorteiraCorrection | null }
  | { type: "OPEN_MATCH"; match: PorteiraMatch }
  | { type: "UPDATE_MATCH"; patch: Partial<PorteiraMatch> }
  | { type: "CLOSE_MATCH" }
  | { type: "OPEN_CHOICE"; choice: PorteiraChoice; clearPreview?: boolean }
  | { type: "SET_PREVIEW"; preview: Record<string, SearchPreview> }
  | { type: "CLOSE_CHOICE" }
  | { type: "OPEN_FIELD"; field: PorteiraFieldPrompt }
  | { type: "CLOSE_FIELD" }
  | { type: "CANCEL" }
  | { type: "CLEAR_FOR_OPEN" };

export function porteiraPhase(s: PorteiraState): PorteiraPhase {
  if (s.field) return "field";
  if (s.match) return "match";
  if (s.choice) return "choice";
  if (s.checking) return "checking";
  return "idle";
}

export function porteiraReducer(state: PorteiraState, action: PorteiraAction): PorteiraState {
  switch (action.type) {
    case "START_BEGIN":
      return {
        ...state,
        checking: action.checking,
        correction: null,
        field: null,
        choice: null,
        match: null,
      };
    case "CHECKING":
      return state.checking === action.value ? state : { ...state, checking: action.value };
    case "SET_CORRECTION":
      return { ...state, correction: action.correction };
    case "OPEN_MATCH":
      return { ...state, checking: false, match: action.match };
    case "UPDATE_MATCH":
      return state.match ? { ...state, match: { ...state.match, ...action.patch } } : state;
    case "CLOSE_MATCH":
      return { ...state, match: null };
    case "OPEN_CHOICE":
      return {
        ...state,
        checking: false,
        choice: action.choice,
        preview: action.clearPreview ? undefined : state.preview,
      };
    case "SET_PREVIEW":
      return { ...state, preview: action.preview };
    case "CLOSE_CHOICE":
      return { ...state, choice: null };
    case "OPEN_FIELD":
      return { ...state, field: action.field };
    case "CLOSE_FIELD":
      return { ...state, field: null };
    case "CANCEL":
      return INITIAL_PORTEIRA_STATE;
    case "CLEAR_FOR_OPEN":
      return { ...state, checking: false, correction: null, choice: null, field: null, match: null };
  }
}

