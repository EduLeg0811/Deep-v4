import type { GlossaryOption } from "../components/TermChoice";
import type { api } from "./api";
import type { AutoTerm, Cohesion, CorpusMatchOption, MultiMode, Presence, QueryPlan, SearchPreview } from "./types";

export type CheckResult = Awaited<ReturnType<typeof api.checkTerm>>;

export interface PorteiraCorrection {
  original: string;
  term: string;
  reason: string;
  kind?: "glossary";
}

export interface PorteiraFieldPrompt {
  seq: number;
  term: string;
  sources: string[];
  args: [MultiMode | undefined, string[] | undefined, string[] | undefined];
}

export interface PorteiraChoice {
  typed: string;
  spell: { original: string; term: string; reason: string } | null;
  options: GlossaryOption[];
  typedFirst?: boolean;
  typedReason?: "contextual";
  multi?: string[];
  cohesion?: Cohesion | null;
  joined?: boolean;
  autoNext?: { head: string; terms: AutoTerm[] } | null;
  auto?: { head: string; terms: AutoTerm[] };
  plan?: QueryPlan | null;
  presence?: { docs: number; corpus: number } | null;
  answered?: boolean;
  readMissed?: boolean;
}

export interface PorteiraMatch {
  typed: string;
  presence: Presence;
  ai: boolean;
  options?: CorpusMatchOption[];
  models?: string[];
  failed?: boolean;
  check: CheckResult;
}

export type PorteiraPhase = "idle" | "checking" | "match" | "choice" | "field";

export interface PorteiraState {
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

export type PorteiraAction =
  | { type: "START_BEGIN"; checking: boolean }
  | { type: "CHECKING"; value: boolean }
  | { type: "SET_CORRECTION"; correction: PorteiraCorrection | null }
  | { type: "OPEN_MATCH"; match: PorteiraMatch }
  | { type: "UPDATE_MATCH"; patch: Partial<PorteiraMatch> }
  | { type: "CLOSE_MATCH" }
  | { type: "OPEN_CHOICE"; choice: PorteiraChoice; clearPreview?: boolean }
  | { type: "PROMOTE_AUTO"; auto: { head: string; terms: AutoTerm[] }; answered: boolean }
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
    case "PROMOTE_AUTO":
      return state.choice
        ? {
            ...state,
            choice: {
              typed: state.choice.typed,
              spell: state.choice.spell,
              options: [],
              auto: action.auto,
              answered: action.answered,
            },
          }
        : state;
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

