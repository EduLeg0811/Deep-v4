/** Porteira unificada para relações entre conceitos e leitura profunda de perguntas/descrições.
 *  Separa claramente "o que foi identificado" (conceitos + contagens) de "como pesquisar" (caminhos enxutos),
 *  mantendo o fluxo em 1 tela e 1 clique, com ajuste fino opcional de variantes da raiz e sinônimos. */
import { Check, ChevronDown, CornerDownLeft, GitMerge, Layers, Lightbulb, PenLine, SlidersHorizontal, Sparkles } from "lucide-react";
import { useMemo, useRef, useState, type KeyboardEvent } from "react";
import type { Cohesion, ConceptAnswer, MultiMode, QueryPlan, ResearchMode } from "../../lib/types";
import { fmt } from "../../lib/text";
import { PorteiraShell, type FieldAnswer } from "../FieldChoice";
import { formsUnused } from "../../lib/porteira";
import { SemanticOnlyNote } from "./ConceptConfirm";
import { ConceptsConfirm } from "./ConceptsConfirm";
import { cx } from "../ui";

type PlanOverride = { term?: string; mode?: MultiMode; conceitos?: string[] };

interface RelationChoiceProps {
  typed: string;
  multi?: string[];
  cohesion?: Cohesion | null;
  joined?: boolean;
  plan?: QueryPlan | null;
  askField?: boolean;
  researchMode?: ResearchMode;
  searchType?: "lexical" | "semantic" | "hybrid";
  onHybrid?: () => void;
  sources: string[];
  cache: boolean;
  onPick: (term: string, mode?: MultiMode, answer?: FieldAnswer) => void;
  onPlan?: (answer?: FieldAnswer, override?: PlanOverride) => void;
  onPlanAll?: (answer?: FieldAnswer, override?: PlanOverride) => void;
  onCancel: () => void;
}

interface PathOption {
  id: string;
  title: string;
  subtitle: string;
  badge?: string;
  recommended?: boolean;
  icon: "relation" | "each" | "phrase" | "single";
  concepts: string[];
  mode: MultiMode;
  term: string;
  viaPlan: boolean;
  docs?: number;
}

const PLAN_KIND_LABEL: Record<QueryPlan["tipo"], string> = {
  conceito: "Conceito",
  relacao: "Relação",
  contraponto: "Contraponto",
  area: "Abordagem por área",
  contexto: "Conceito em contexto",
  pergunta: "Pergunta",
};

const pars = (n: number) => `${fmt(n)} parágrafo${n === 1 ? "" : "s"}`;

export function RelationChoice({
  typed,
  multi,
  cohesion,
  joined,
  plan,
  askField = false,
  researchMode = "deep",
  searchType = "hybrid",
  onHybrid,
  sources,
  cache,
  onPick,
  onPlan,
  onPlanAll,
  onCancel,
}: RelationChoiceProps) {
  const corpus = researchMode === "corpus";
  const noForms = formsUnused({ researchMode, searchType });
  const concepts = useMemo(
    () => (plan?.conceitos?.length ? plan.conceitos : multi ?? []),
    [plan?.conceitos, multi],
  );
  const suggestions = useMemo(() => plan?.sugestoes ?? [], [plan?.sugestoes]);
  const showSuggestions = suggestions.length >= 2 || Boolean(plan?.translated && suggestions.length > 0);

  const docsOf = (term: string): number | undefined => {
    if (plan?.conceptDocs && term in plan.conceptDocs) return plan.conceptDocs[term];
    const fromPlanCi = plan?.conceptDocs
      ? Object.entries(plan.conceptDocs).find(([k]) => k.toLowerCase() === term.toLowerCase())?.[1]
      : undefined;
    if (fromPlanCi != null) return fromPlanCi;
    return cohesion?.parts.find((x) => x.term.toLowerCase() === term.toLowerCase())?.docs;
  };

  const together = plan?.together ?? cohesion?.together ?? null;
  const fewTogether = together != null && together < 5 && concepts.length >= 2;
  const moreInAll = fewTogether && plan?.togetherAll != null && plan.togetherAll > (together ?? 0);
  const typedLeads = !plan && !!multi?.length && cohesion?.kind === "ambiguous";
  const showPhraseCard = !showSuggestions && (typedLeads || Boolean(joined) || (cohesion?.phrase ?? 0) > 0);

  const options = useMemo<PathOption[]>(() => {
    if (showSuggestions) {
      return suggestions.map((s, idx) => ({
        id: `sug-${idx}`,
        title: s.titulo,
        subtitle: s.motivo || (s.modo === "relation" ? "Cruza os conceitos identificados no corpus." : "Pesquisa o conceito técnico identificado no corpus."),
        badge: idx === 0 ? "Recomendado" : s.modo === "relation" ? "Relação" : "Conceito",
        recommended: idx === 0,
        icon: s.modo === "relation" ? "relation" : "single",
        concepts: s.conceitos,
        mode: s.modo === "relation" ? "relation" : "single",
        term: s.modo === "relation" ? s.conceitos.join(" e ") : s.conceitos[0],
        viaPlan: Boolean(onPlan),
        docs: s.docs,
      }));
    }

    const joinedTerm = concepts.join(" e ");
    const relOpt: PathOption = {
      id: "relation",
      title: corpus ? "Juntos no mesmo parágrafo" : "Estudar a relação",
      subtitle: corpus
        ? "Traz apenas os parágrafos em que todos os conceitos aparecem juntos."
        : "Foca nos parágrafos que reúnem os conceitos e na síntese da relação entre eles.",
      badge: corpus ? "A e B" : undefined,
      recommended: Boolean(plan?.mode === "relation") || (!typedLeads && corpus),
      icon: "relation",
      concepts,
      mode: "relation",
      term: plan?.mode === "relation" ? plan.term : joinedTerm,
      viaPlan: Boolean(plan && onPlan),
    };
    const eachOpt: PathOption = {
      id: "each",
      title: corpus ? "Qualquer um dos conceitos" : "Cada conceito e a relação",
      subtitle: corpus
        ? "Traz ocorrências de cada conceito nas obras selecionadas."
        : "Estuda cada conceito em separado e também onde aparecem juntos.",
      badge: corpus ? "A ou B" : undefined,
      recommended: !plan && !typedLeads && !corpus,
      icon: "each",
      concepts,
      mode: "each",
      term: joinedTerm,
      viaPlan: false,
    };
    const phraseOpt: PathOption = {
      id: "phrase",
      title: `A frase exata: «${typed}»`,
      subtitle: cohesion?.phrase
        ? `Busca a expressão inteira como um termo só (${pars(cohesion.phrase)}).`
        : "Busca a expressão inteira como um único termo literal.",
      recommended: typedLeads,
      icon: "phrase",
      concepts: [typed],
      mode: "single",
      term: typed,
      viaPlan: false,
    };

    if (typedLeads) return [phraseOpt, eachOpt, relOpt];
    const base = corpus || plan?.mode === "relation" ? [relOpt, eachOpt] : [eachOpt, relOpt];
    return showPhraseCard ? [...base, phraseOpt] : base;
  }, [showSuggestions, suggestions, concepts, corpus, plan, typedLeads, typed, cohesion?.phrase, showPhraseCard, onPlan]);

  const defaultIdx = Math.max(0, options.findIndex((o) => o.recommended));
  const [selectedIdx, setSelectedIdx] = useState(defaultIdx);
  // volta à opção recomendada quando ela ou o texto digitado mudam: ajustado no render, não num efeito
  const resetKey = `${defaultIdx}|${typed}`;
  const [prevResetKey, setPrevResetKey] = useState(resetKey);
  if (prevResetKey !== resetKey) {
    setPrevResetKey(resetKey);
    setSelectedIdx(defaultIdx);
  }
  const activeOpt = options[Math.min(selectedIdx, Math.max(0, options.length - 1))];
  const [scope, setScope] = useState<"campo" | "literal">("campo");
  const [tuneOpen, setTuneOpen] = useState(false);
  const customConceptsRef = useRef<ConceptAnswer[] | undefined>(undefined);

  const runOption = (opt: PathOption, allSources = false, overrideConcepts?: ConceptAnswer[]) => {
    const chosenConcepts = overrideConcepts ?? customConceptsRef.current;
    const answer: FieldAnswer | undefined = askField
      ? { scope: opt.id === "phrase" ? "literal" : scope, ...(chosenConcepts?.length ? { concepts: chosenConcepts } : {}) }
      : undefined;

    if (allSources && onPlanAll) {
      onPlanAll(answer, { term: opt.term, mode: opt.mode, conceitos: opt.concepts });
      return;
    }
    if (opt.viaPlan && onPlan) {
      onPlan(answer, { term: opt.term, mode: opt.mode, conceitos: opt.concepts });
      return;
    }
    onPick(opt.term, opt.mode, answer);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (tuneOpen || (e.target as HTMLElement).closest("button, input, a")) return;
    if (e.key === "ArrowDown" || e.key === "ArrowRight") {
      e.preventDefault();
      setSelectedIdx((i) => (i + 1) % options.length);
    } else if (e.key === "ArrowUp" || e.key === "ArrowLeft") {
      e.preventDefault();
      setSelectedIdx((i) => (i - 1 + options.length) % options.length);
    } else if (e.key === "Enter" && activeOpt) {
      e.preventDefault();
      runOption(activeOpt);
    }
  };

  const renderIcon = (kind: PathOption["icon"]) => {
    if (kind === "relation") return <GitMerge size={16} />;
    if (kind === "each") return <Layers size={16} />;
    if (kind === "phrase") return <PenLine size={16} />;
    return <Sparkles size={16} />;
  };

  if (tuneOpen && activeOpt && activeOpt.concepts.length >= 2) {
    return (
      <PorteiraShell heading={noForms ? "Ajustar o sentido de cada conceito" : "Ajustar variantes e sinônimos"} label="Confirmar o campo de cada conceito" onCancel={onCancel}>
        <ConceptsConfirm
          concepts={activeOpt.concepts}
          sources={sources}
          cache={cache}
          action={activeOpt.title}
          formsUnused={noForms}
          onHybrid={onHybrid}
          frame={plan?.intencao ? <><span className="text-muted">Intenção:</span> {plan.intencao}</> : undefined}
          onConfirm={(cs) => {
            customConceptsRef.current = cs;
            setTuneOpen(false);
            runOption(activeOpt, false, cs);
          }}
          onBack={() => setTuneOpen(false)}
        />
      </PorteiraShell>
    );
  }

  return (
    <PorteiraShell
      heading={showSuggestions ? "Como você prefere buscar?" : "Como vamos pesquisar?"}
      label="Escolher como pesquisar os conceitos"
      onCancel={onCancel}
    >
      <div className="w-full max-w-3xl space-y-5" onKeyDown={onKeyDown}>
        {/* Consulta digitada + leitura da intenção */}
        <section className="rounded-2xl border border-line bg-surface px-5 py-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <span className="text-[11px] font-semibold tracking-wider text-muted uppercase">Você digitou</span>
            {plan && (
              <span className="rounded-full bg-[var(--tone-teal-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--tone-teal-fg)]">
                {plan.translated ? "Traduzido para termos do corpus" : PLAN_KIND_LABEL[plan.tipo]}
              </span>
            )}
          </div>
          <p className="mt-1 font-serif text-[1.35rem] leading-snug font-medium text-ink">«{typed}»</p>

          {plan?.intencao && (
            <div className="mt-3 flex items-start gap-2.5 rounded-xl bg-[var(--tone-teal-bg)]/55 px-3.5 py-2.5 text-[13px] leading-snug text-ink-soft">
              <Lightbulb size={15} className="mt-0.5 shrink-0 text-[var(--tone-teal-fg)]" />
              <div className="min-w-0 space-y-1.5">
                <p>{plan.intencao}</p>
                {(plan.moldura || plan.recorte) && (
                  <div className="flex flex-wrap gap-1.5">
                    {plan.moldura && (
                      <span className="rounded-full border border-[var(--tone-teal-bd)] bg-surface/80 px-2 py-0.5 text-[11px]">
                        <b className="text-[var(--tone-teal-fg)]">Moldura:</b> {plan.sentido ? `${plan.moldura} · ${plan.sentido}` : plan.moldura}
                      </span>
                    )}
                    {plan.recorte && (
                      <span className="rounded-full border border-[var(--tone-teal-bd)] bg-surface/80 px-2 py-0.5 text-[11px]">
                        <b className="text-[var(--tone-teal-fg)]">{plan.tipo === "area" ? "Área:" : "Recorte:"}</b> {plan.recorte}
                      </span>
                    )}
                  </div>
                )}
                {plan.perguntas.length > 0 && (
                  <ul className="space-y-0.5 text-[12px] text-muted">
                    {plan.perguntas.map((q) => (
                      <li key={q} className="before:mr-1.5 before:font-semibold before:text-[var(--tone-teal-fg)] before:content-['?']">
                        {q}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </section>

        {/* Bloco 1: Conceitos identificados (apenas quando não está no modo de sugestões múltiplas) */}
        {!showSuggestions && concepts.length >= 2 && (
          <section className="rounded-2xl border border-line bg-paper/70 px-5 py-3.5">
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-semibold tracking-wider text-muted uppercase">
                Conceitos identificados ({concepts.length})
              </span>
              {together != null && (
                <span className={cx(
                  "text-[12px] tabular-nums",
                  fewTogether ? "font-medium text-[var(--tone-clay-fg)]" : "text-muted",
                )}>
                  {together === 0 ? "Nenhum parágrafo com todos juntos" : `${pars(together)} com os conceitos juntos`}
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {concepts.map((c, i) => {
                const d = docsOf(c);
                return (
                  <span key={c} className="inline-flex items-center gap-2">
                    {i > 0 && <span className="font-serif text-[15px] font-semibold text-clay">+</span>}
                    <span className="inline-flex items-baseline gap-2 rounded-xl border border-line-strong bg-surface px-3 py-1.5">
                      <span className="font-serif text-[15px] font-semibold text-ink">{c}</span>
                      {d != null && <span className="text-[11.5px] text-muted tabular-nums">{fmt(d)} §§</span>}
                    </span>
                  </span>
                );
              })}
            </div>
            {fewTogether && (
              <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--tone-clay-bg)] px-3 py-2 text-[12px] text-[var(--tone-clay-fg)]">
                <span>
                  {together === 0
                    ? "Nas obras marcadas não há parágrafos reunindo todos os conceitos ao mesmo tempo."
                    : `Poucos parágrafos reúnem todos os conceitos nas obras marcadas (${pars(together!)}).`}
                </span>
                {moreInAll && onPlanAll && activeOpt && (
                  <button
                    type="button"
                    onClick={() => runOption(activeOpt, true)}
                    className="rounded-full border border-[var(--tone-clay-bd)] bg-surface px-2.5 py-0.5 font-medium hover:brightness-95"
                  >
                    Buscar em todas as obras ({pars(plan!.togetherAll!)})
                  </button>
                )}
              </div>
            )}
          </section>
        )}

        {/* Bloco 2: Caminhos claros de busca */}
        <section className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 px-1">
            <span className="text-[11px] font-semibold tracking-wider text-muted uppercase">
              {showSuggestions ? "Melhores opções para a sua busca" : "Escolha como pesquisar"}
            </span>
            {askField && !noForms && activeOpt?.id !== "phrase" && (
              <div className="inline-flex items-center gap-1 rounded-full border border-line bg-surface p-0.5 text-[11.5px]">
                <button
                  type="button"
                  onClick={() => setScope("campo")}
                  className={cx(
                    "rounded-full px-2.5 py-0.5 transition-colors",
                    scope === "campo" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink",
                  )}
                >
                  Com variantes e sinônimos
                </button>
                <button
                  type="button"
                  onClick={() => setScope("literal")}
                  className={cx(
                    "rounded-full px-2.5 py-0.5 transition-colors",
                    scope === "literal" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink",
                  )}
                >
                  Só os termos literais
                </button>
              </div>
            )}
          </div>

          {noForms && <SemanticOnlyNote onHybrid={onHybrid} />}

          <div role="radiogroup" aria-label="Opções de busca" className="grid gap-2.5">
            {options.map((opt, idx) => {
              const selected = idx === selectedIdx;
              return (
                <button
                  key={opt.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => setSelectedIdx(idx)}
                  onDoubleClick={() => runOption(opt)}
                  className={cx(
                    "group flex w-full items-start gap-3.5 rounded-2xl border px-4 py-3.5 text-left transition-all",
                    selected
                      ? "border-clay bg-surface shadow-sm ring-2 ring-clay/20"
                      : "border-line bg-surface/65 hover:border-line-strong hover:bg-surface",
                  )}
                >
                  <span
                    className={cx(
                      "mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl transition-colors",
                      selected ? "bg-clay text-white" : "bg-paper text-muted group-hover:text-ink",
                    )}
                  >
                    {renderIcon(opt.icon)}
                  </span>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-serif text-[1.08rem] font-semibold text-ink">{opt.title}</span>
                      {opt.badge && (
                        <span
                          className={cx(
                            "rounded-full px-2 py-px text-[10.5px] font-medium",
                            opt.recommended
                              ? "bg-clay/15 text-clay"
                              : "bg-paper text-muted border border-line",
                          )}
                        >
                          {opt.badge}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-[12.5px] leading-snug text-muted">{opt.subtitle}</p>
                    {showSuggestions && opt.concepts.length > 0 && (
                      <div className="mt-2 flex flex-wrap items-center gap-1.5">
                        {opt.concepts.map((c, ci) => {
                          const d = docsOf(c);
                          return (
                            <span key={c} className="inline-flex items-center gap-1.5">
                              {ci > 0 && <span className="text-[12px] font-semibold text-clay">+</span>}
                              <span className="inline-flex items-baseline gap-1.5 rounded-lg border border-line bg-paper px-2 py-0.5 text-[12px] text-ink-soft">
                                <span className="font-medium">{c}</span>
                                {d != null && <span className="text-[10.5px] text-muted tabular-nums">{fmt(d)} §§</span>}
                              </span>
                            </span>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  <span
                    aria-hidden
                    className={cx(
                      "mt-1 grid size-5 shrink-0 place-items-center rounded-full border transition-colors",
                      selected ? "border-clay bg-clay text-white" : "border-line-strong bg-transparent",
                    )}
                  >
                    {selected && <Check size={12} strokeWidth={3} />}
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        {/* Barra de ação clara */}
        <footer className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-surface/95 px-4 py-3">
          <div className="flex flex-wrap items-center gap-3 text-[12.5px]">
            {askField && scope === "campo" && activeOpt && activeOpt.concepts.length >= 2 && (
              <button
                type="button"
                onClick={() => setTuneOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1 text-ink-soft hover:border-line-strong hover:bg-paper"
              >
                <SlidersHorizontal size={13} />
                {noForms ? "Ajustar o sentido de cada conceito" : "Ajustar variantes e sinônimos"}
                <ChevronDown size={13} className="-rotate-90 opacity-60" />
              </button>
            )}
            {activeOpt?.id !== "phrase" && (
              <button
                type="button"
                onClick={() => onPick(typed, "single", { scope: "literal" })}
                className="text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink"
              >
                Pesquisar como digitado
              </button>
            )}
            <button
              type="button"
              onClick={onCancel}
              className="text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink"
            >
              Cancelar
            </button>
          </div>

          <button
            type="button"
            disabled={!activeOpt}
            onClick={() => activeOpt && runOption(activeOpt)}
            className="inline-flex items-center gap-2 rounded-full bg-clay px-5 py-2 text-[13.5px] font-semibold text-white shadow-sm transition hover:brightness-105 disabled:opacity-40"
          >
            <span>{activeOpt ? `Pesquisar: ${activeOpt.title}` : "Pesquisar"}</span>
            <CornerDownLeft size={14} className="opacity-80" />
          </button>
        </footer>
      </div>
    </PorteiraShell>
  );
}
