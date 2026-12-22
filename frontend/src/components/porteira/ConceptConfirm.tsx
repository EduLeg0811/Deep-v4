/** ADR 0003, etapa 3: a porteira do termo isolado em uma tela. 1.5.040: o resumo à esquerda e a figura das órbitas à
 *  direita, ligados — a mesma cor por camada, o realce de uma palavra nos dois lados (com o fio de luz até o centro) e o
 *  toque que tira e põe em qualquer um deles. A vista completa (as listas de cada anel) abre no canto da figura. */
import { motion, useReducedMotion } from "motion/react";
import { ArrowLeftRight, ChevronDown, Layers2, Loader2, Lock, Minus, Network, Plus, Target } from "lucide-react";
import { useContext, useEffect, type MouseEvent, type ReactNode } from "react";
import { fmt, fold } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import { cx } from "../ui";
import { PorteiraCancel, originNote, STEP_LAYERS, type OrbWord } from "./FieldOrbit";
import type { OutWord } from "./concept";

type ConceptStep = "amplo" | "literal";

const LAYER_STYLE = {
  infl: { color: "var(--orb-infl)", fill: "var(--orb-sun-edge)", icon: Layers2 },
  fam: { color: "var(--orb-fam-ink)", fill: "var(--orb-fam-fill)", icon: Network },
  syn: { color: "var(--orb-syn-ink)", fill: "var(--orb-syn-fill)", icon: ArrowLeftRight },
} as const;

/** O realce compartilhado entre o resumo e a figura. */
interface HoverLink { hover?: string | null; onHover?: (form: string | null) => void }

function TermRow({ w, off = false, reason, onToggle, hover, onHover }: {
  w: OrbWord; off?: boolean; reason?: string; onToggle: (f: string) => void
} & HoverLink) {
  const label = formLabel(w.form);
  const lit = !!hover && fold(hover) === fold(w.form);
  const reduce = useReducedMotion();
  const count = w.docs == null ? "contagem indisponível" : `${fmt(w.docs)} ${w.docs === 1 ? "parágrafo" : "parágrafos"}`;
  const action = off ? "Reincluir na busca" : "Tirar da busca";
  const { color, fill } = LAYER_STYLE[w.layer];
  const toggle = (event: MouseEvent<HTMLButtonElement>) => {
    const section = event.detail === 0 ? event.currentTarget.closest<HTMLElement>("[data-porteira-terms]") : null;
    onToggle(w.form);
    if (!section) return;
    requestAnimationFrame(() => {
      const target = section.querySelector<HTMLButtonElement>(`[data-porteira-term="${CSS.escape(w.form)}"]:not(details:not([open]) *)`)
        ?? section.querySelector<HTMLElement>("[data-porteira-out-more]")
        ?? section.querySelector<HTMLButtonElement>("[data-porteira-term]")
        ?? section;
      target.focus();
    });
  };
  const isSigla = w.origin === "alias" || w.origin === "expansion" || (w.origin === "sinonimia" && /^[A-Z0-9]{2,5}$/.test(label));
  return (
    <motion.button type="button" onClick={toggle} aria-pressed={!off} data-porteira-term={w.form}
      aria-label={`${label}, ${count}, ${off ? "fora da busca" : "na busca"}${reason ? `, ${reason}` : ""}`}
      onMouseEnter={() => onHover?.(w.form)} onMouseLeave={() => onHover?.(null)}
      onFocus={() => onHover?.(w.form)} onBlur={() => onHover?.(null)}
      initial={reduce ? false : { opacity: 0.68 }} animate={{ opacity: 1 }} transition={{ duration: reduce ? 0 : 0.18 }}
      title={`${count}${originNote(w)} · ${action}`}
      style={lit ? { backgroundColor: fill } : undefined}
      className={cx("group grid min-h-10 min-w-0 flex-1 grid-cols-[minmax(0,1fr)_auto_1.75rem] items-center gap-3 rounded-lg px-2.5 py-1 text-left text-[14px] hover:bg-paper focus-visible:outline-2 focus-visible:outline-ink",
        off ? "text-muted" : "text-ink")}>
      <span className={cx("min-w-0 wrap-anywhere", off ? "font-normal text-muted/75" : "font-medium")}>
        <span>{label}</span>
        {!off && isSigla && label.length <= 6 && (
          <span className="ml-1.5 rounded bg-paper px-1.5 py-0.5 text-[10px] font-semibold tracking-wide text-muted uppercase">
            sigla
          </span>
        )}
        {reason && <span className="block text-[11px] leading-tight text-muted">{reason}</span>}
      </span>
      <span className="text-[12px] font-medium tabular-nums" style={{ color: off ? "var(--muted)" : color }}>
        {w.docs == null ? "—" : fmt(w.docs)}
      </span>
      <span aria-hidden className={cx("grid size-7 place-items-center rounded-lg",
        off ? "text-ink" : "bg-paper text-ink-soft group-hover:bg-surface")}
        style={off ? { color, backgroundColor: fill } : undefined}>
        {off ? <Plus size={15} /> : <Minus size={15} />}
      </span>
    </motion.button>
  );
}

export function Group({ title, subtitle, words, onToggle, hover, onHover, layer, empty }: {
  title: string; subtitle?: string; words: OrbWord[]; onToggle: (f: string) => void;
  layer?: OrbWord["layer"];
  empty?: ReactNode;
} & HoverLink) {
  if (!words.length && !empty) return null;
  const palette = layer && LAYER_STYLE[layer];
  const Icon = palette ? palette.icon : Layers2;
  return (
    <section className="overflow-hidden rounded-xl border border-line bg-surface">
      <h2 className="flex items-center justify-between gap-2 px-3 py-2.5 text-[13px] font-semibold text-ink-soft"
        style={palette ? { backgroundColor: palette.fill, color: palette.color } : undefined}>
        <span className="inline-flex items-center gap-2">
          <Icon size={15} aria-hidden className="shrink-0" />
          <span>{title}</span>
        </span>
        {subtitle && <span className="text-[11px] font-normal opacity-80">{subtitle}</span>}
      </h2>
      {!!words.length && <ul className="space-y-0.5 p-1">
        {words.map((w) => <li key={w.form} className="flex items-center">
          <TermRow w={w} onToggle={onToggle} hover={hover} onHover={onHover} />
        </li>)}
      </ul>}
      {empty && <div className="px-3 py-2.5 text-[12px] text-muted">{empty}</div>}
    </section>
  );
}

export function OutsideGroup({ words, onToggle, hover, onHover }: {
  words: OutWord[]; onToggle: (f: string) => void;
} & HoverLink) {
  if (!words.length) return null;
  return (
    <details className="group rounded-xl border border-line bg-surface">
      <summary data-porteira-out-more
        className="flex cursor-pointer list-none items-center gap-2 rounded-xl px-3 py-2.5 text-[13px] font-medium text-ink-soft hover:bg-paper focus-visible:outline-2 focus-visible:outline-ink">
        <ChevronDown size={14} aria-hidden className="-rotate-90 motion-safe:transition-transform group-open:rotate-0" />
        Fora da busca <span className="ml-auto font-normal text-muted tabular-nums">{words.length}</span>
      </summary>
      <ul className="max-h-64 divide-y divide-line overflow-y-auto border-t border-line p-1">
        {words.map(({ w, why }) => (
          <li key={w.form} className="flex min-w-0 max-w-full items-center">
            <TermRow w={w} off reason={why} onToggle={onToggle} hover={hover} onHover={onHover} />
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Busca Corpus só semântica: as formas não entram na busca; a acepção e a nuance, sim. */
export function SemanticOnlyNote({ onHybrid }: { onHybrid?: () => void }) {
  return (
    <p role="note" className="rounded-xl border border-line bg-paper px-3 py-2.5 text-[12.5px] leading-snug text-ink-soft">
      A busca só semântica não usa variantes nem sinônimos. Valem o termo, a acepção e a nuance.{" "}
      {onHybrid && (
        <button type="button" onClick={onHybrid} className="font-medium text-ink underline underline-offset-2">
          Usar a busca Híbrida
        </button>
      )}
    </p>
  );
}

const LAYER_TITLE = { infl: "Outras grafias e siglas", fam: "Família léxica", syn: "Sinônimos e equivalentes" } as const;
const LIST_ORDER = ["infl", "fam", "syn"] as const;

export function ConceptConfirm({ term, termDocs, definition, words, semanticGroups, automatic = [], outside, step, onStep, onToggle, onConfirm, loading, checking,
  pendingText, aiError, onRetryAi, above, sense, figure, hover, onHover, total, familyMax, formsUnused = false, onHybrid }: {
  term: string;
  termDocs?: number;
  /** Definologia curta do corpus para confirmar visualmente o entendimento do conceito. */
  definition?: string;
  words: OrbWord[];
  /** 2 camadas semânticas enxutas (Mesmo Conceito + Família/Derivações). */
  semanticGroups?: { mesmo: OrbWord[]; vizinho: OrbWord[] };
  automatic?: OrbWord[];
  outside: OutWord[];
  step: ConceptStep;
  onStep: (s: ConceptStep) => void;
  onToggle: (form: string) => void;
  onConfirm: () => void;
  loading: boolean;
  checking: boolean;
  pendingText?: string;
  aiError?: string | null;
  onRetryAi?: () => void;
  above?: ReactNode;
  sense?: ReactNode;
  familyMax?: number;
  /** A figura das órbitas (OrbitFigure), ao lado do resumo. */
  figure?: ReactNode;
  /** As formas não entram na busca (Corpus só semântica): aparecem apagadas, sem marcar nem desmarcar. */
  formsUnused?: boolean;
  onHybrid?: () => void;
  /** Os parágrafos que a escolha busca (o «~» quando é soma bruta). */
  total?: { all: number; approx: string };
} & HoverLink) {
  const cancel = useContext(PorteiraCancel);
  const reduce = useReducedMotion();
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (!loading && e.key === "Enter" && !(e.target instanceof Element && e.target.closest("button, input, textarea, select, summary, [role=checkbox], [role=button]"))) {
        e.preventDefault();
        onConfirm();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [loading, onConfirm]);
  const idea = step === "amplo";
  const link = { hover, onHover };
  return (
    <div className="flex w-full flex-1 flex-col items-center">
      {above}
      <div className="grid w-full flex-1 items-start gap-x-8 gap-y-6 lg:grid-cols-[minmax(300px,420px)_minmax(0,1fr)] xl:grid-cols-[minmax(340px,450px)_minmax(0,1fr)] xl:gap-x-10">
        {/* o resumo: em telas largas, rola internamente para manter a barra do rodapé («Pesquisar») sempre visível */}
        <div className="flex min-w-0 flex-col gap-4 lg:max-h-[calc(100dvh-13.5rem)] lg:overflow-y-auto lg:pr-1">
          <div className="flex flex-col items-start gap-3">
            <p className="max-w-full font-serif text-[2rem] leading-tight wrap-anywhere italic">{term}</p>
            {definition && (
              <p title={definition} className="line-clamp-2 text-[12.5px] leading-relaxed text-muted">
                {definition}
              </p>
            )}
            {!formsUnused && <div role="radiogroup" aria-label="O que a pesquisa estuda" className="relative inline-flex rounded-full border border-line bg-surface p-0.5 text-[13px]">
              {([["amplo", "a ideia"], ["literal", "só o termo"]] as const).map(([s, label]) => (
                <button key={s} type="button" role="radio" aria-checked={step === s} onClick={() => onStep(s)}
                  className={cx("relative rounded-full px-4 py-1.5 transition-colors", step === s ? "text-paper" : "text-muted hover:text-ink")}>
                  {step === s && <motion.span layoutId={reduce ? undefined : "concept-step"} className="absolute inset-0 rounded-full bg-ink"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }} />}
                  <span className="relative">{label}</span>
                </button>
              ))}
            </div>}
          </div>
          {sense}
          {formsUnused && <SemanticOnlyNote onHybrid={onHybrid} />}

          {loading ? (
            <p className="flex items-center gap-2 text-[13px] text-muted"><Loader2 size={13} className="motion-safe:animate-spin" aria-hidden /> lendo o Thesaurus…</p>
          ) : (
            <div tabIndex={-1} data-porteira-terms inert={formsUnused} className={cx("flex flex-col gap-3", formsUnused && "opacity-50")}>
              <section className="overflow-hidden rounded-xl border border-line bg-surface">
                <h2 className="flex items-center gap-2 bg-[var(--tone-clay-bg)] px-3 py-2.5 text-[13px] font-semibold text-[var(--tone-clay-fg)]">
                  <Target size={16} aria-hidden /> Termo central
                </h2>
                <div className="grid min-h-12 grid-cols-[minmax(0,1fr)_auto_1.75rem] items-center gap-3 px-3.5 py-1 text-[14px]">
                  <span className="wrap-anywhere font-medium">{term}</span>
                  <span className="text-[12px] text-muted tabular-nums">{termDocs == null ? "—" : `${fmt(termDocs)} ${termDocs === 1 ? "parágrafo" : "parágrafos"}`}</span>
                  <span title="O termo central sempre entra na busca" className="grid size-7 place-items-center rounded-lg bg-paper text-muted">
                    <Lock size={13} aria-hidden /><span className="sr-only">Sempre na busca</span>
                  </span>
                </div>
                {!!automatic.length && (
                  <p className="border-t border-line px-3.5 py-2 text-[12px] leading-relaxed text-muted">
                    <span className="font-medium text-ink-soft">Inclui flexões</span>{" "}
                    {automatic.map((w, i) => <span key={w.form}>
                      {i > 0 && " · "}{formLabel(w.form)}{w.docs != null && <span className="tabular-nums"> ({fmt(w.docs)})</span>}
                    </span>)}
                  </p>
                )}
              </section>
              {semanticGroups ? (
                <>
                  <Group
                    layer="infl"
                    title={idea ? "Mesmo conceito — siglas e sinônimos" : "Siglas e grafias equivalentes"}
                    subtitle="busca direta (OU)"
                    words={idea ? semanticGroups.mesmo : semanticGroups.mesmo.filter((w) => w.layer === "infl")}
                    empty={idea && checking && !semanticGroups.mesmo.length ? (
                      <div role="status">
                        <div className="mb-2 flex gap-1.5" aria-hidden>
                          {[12, 16, 10].map((size) => <span key={size} style={{ width: size * 4 }}
                            className="h-2 rounded-full bg-line motion-safe:animate-pulse" />)}
                        </div>
                        {pendingText ?? "Conferindo equivalentes no corpus…"}
                      </div>
                    ) : undefined}
                    onToggle={onToggle}
                    {...link}
                  />
                  {idea && (
                    <Group
                      layer="fam"
                      title="Família e derivações"
                      subtitle="apoio no funil"
                      words={semanticGroups.vizinho}
                      empty={checking && !semanticGroups.vizinho.length ? (
                        <div role="status">
                          <div className="mb-2 flex gap-1.5" aria-hidden>
                            {[14, 10, 12].map((size) => <span key={size} style={{ width: size * 4 }}
                              className="h-2 rounded-full bg-line motion-safe:animate-pulse" />)}
                          </div>
                          {pendingText ?? "Buscando família conceitual…"}
                        </div>
                      ) : familyMax != null && semanticGroups.vizinho.length > familyMax
                        ? `O funil lê as ${familyMax} derivações mais frequentes.`
                        : !semanticGroups.vizinho.length && !aiError
                          ? "Nenhuma derivação específica encontrada."
                          : undefined}
                      onToggle={onToggle}
                      {...link}
                    />
                  )}
                </>
              ) : (
                LIST_ORDER.filter((layer) => STEP_LAYERS[step].includes(layer)).map((layer) => {
                  const members = words.filter((w) => w.layer === layer);
                  const note = layer === "fam" && familyMax != null && members.length > familyMax
                    ? `A pesquisa usa os ${familyMax} termos mais frequentes da família.` : null;
                  const status = layer === "syn" && checking ? (
                    <div role="status">
                      <div className="mb-2 flex gap-1.5" aria-hidden>
                        {[12, 16, 10].map((size) => <span key={size} style={{ width: size * 4 }}
                          className="h-2 rounded-full bg-line motion-safe:animate-pulse" />)}
                      </div>
                      {pendingText ?? "Buscando sinônimos no corpus…"}
                    </div>
                  ) : layer === "syn" && !members.length && !outside.some(({ w }) => w.layer === "syn") && !aiError
                    ? "Nenhum sinônimo ou equivalente encontrado." : note;
                  return <Group key={layer} layer={layer} title={LAYER_TITLE[layer]} words={members}
                    empty={status} onToggle={onToggle} {...link} />;
                })
              )}
              <OutsideGroup words={outside.filter(({ w }) => STEP_LAYERS[step].includes(w.layer))} onToggle={onToggle} {...link} />
              {idea && aiError && (
                <p role="status" className="text-[12.5px] text-muted">
                  {aiError}{" "}
                  {onRetryAi && <button type="button" onClick={onRetryAi} className="font-medium text-ink underline underline-offset-2">Tentar novamente</button>}
                </p>
              )}
            </div>
          )}
        </div>

        {/* os gráficos (Órbitas / Anatomia): crescem com a largura disponível até o limite vertical acima do rodapé */}
        <div inert={formsUnused} className={cx("flex w-full min-w-0 flex-col items-center justify-center lg:h-[calc(100dvh-13.5rem)] lg:max-h-[calc(100dvh-13.5rem)]", formsUnused && "opacity-50")}>
          {figure}
        </div>
      </div>

      <div className="sticky bottom-3 z-10 mt-4 flex w-full shrink-0 items-center justify-end gap-4 rounded-2xl border border-line bg-surface/95 px-4 py-2.5 shadow-[0_8px_24px_-12px_var(--orb-shadow)] backdrop-blur sm:px-5">
        {cancel && (
          <button type="button" onClick={cancel} className="text-[13px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
            Cancelar
          </button>
        )}
        <button type="button" onClick={onConfirm} disabled={loading} title="Enter começa · Esc cancela"
          className="inline-flex min-w-0 grow flex-wrap items-baseline justify-center gap-x-2 gap-y-0.5 rounded-full bg-ink px-3 py-2.5 text-[14px] font-medium text-paper transition hover:opacity-90 disabled:cursor-wait disabled:opacity-45 sm:grow-0 sm:px-6">
          Pesquisar {formsUnused ? "por significado" : idea ? "a ideia" : "o termo"}
          {total && !loading && !formsUnused && (
            <span className="text-[12.5px] font-normal tabular-nums opacity-85" aria-live="polite"
              title={total.approx ? "Soma aproximada: um parágrafo pode conter vários termos" : undefined}>
              · {total.approx ? "~" : ""}{fmt(total.all)} {total.all === 1 ? "parágrafo" : "parágrafos"}
            </span>
          )}
          {termDocs != null && !total && !formsUnused && <span className="text-[12.5px] font-normal tabular-nums opacity-75">· {fmt(termDocs)} {termDocs === 1 ? "parágrafo" : "parágrafos"}</span>}
        </button>
      </div>
    </div>
  );
}
