/** ADR 0003, etapa 3: a porteira do termo isolado em uma tela. 1.5.040: o resumo à esquerda e a figura das órbitas à
 *  direita, ligados — a mesma cor por camada, o realce de uma palavra nos dois lados (com o fio de luz até o centro) e o
 *  toque que tira e põe em qualquer um deles. A vista completa (as listas de cada anel) abre no canto da figura. */
import { animate, motion, useMotionValue, useReducedMotion, useTransform } from "motion/react";
import { Loader2, Maximize2, Plus, X } from "lucide-react";
import { useContext, useEffect, useState, type ReactNode } from "react";
import { fmt, fold } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import { cx } from "../ui";
import { PorteiraCancel, originNote, type OrbWord } from "./FieldOrbit";
import type { ConceptGroups } from "./concept";

export type ConceptStep = "amplo" | "literal";

/** A cor de cada camada das órbitas: o ponto da pílula fala a mesma cor do anel. */
export const LAYER_DOT = { infl: "var(--orb-infl)", fam: "var(--orb-fam)", syn: "var(--orb-syn)" } as const;

/** O realce compartilhado entre o resumo e a figura. */
export interface HoverLink { hover?: string | null; onHover?: (form: string | null) => void }

function Pill({ w, tone, onToggle, hover, onHover }: { w: OrbWord; tone: "mesmo" | "vizinho"; onToggle: (f: string) => void } & HoverLink) {
  const label = formLabel(w.form);
  const lit = !!hover && fold(hover) === fold(w.form);
  return (
    <motion.button type="button" layout="position" onClick={() => onToggle(w.form)} aria-label={`Tirar «${label}» da busca`}
      onMouseEnter={() => onHover?.(w.form)} onMouseLeave={() => onHover?.(null)}
      onFocus={() => onHover?.(w.form)} onBlur={() => onHover?.(null)}
      initial={{ opacity: 0, scale: 0.85 }} animate={{ opacity: 1, scale: lit ? 1.06 : 1 }} exit={{ opacity: 0, scale: 0.8 }}
      transition={{ type: "spring", stiffness: 380, damping: 26 }}
      title={`${w.docs != null ? `${fmt(w.docs)} parágrafos` : "sem contagem"}${originNote(w)} · tocar tira da busca`}
      style={lit ? { boxShadow: `0 0 0 3px color-mix(in srgb, ${LAYER_DOT[w.layer]} 22%, transparent), 0 6px 18px -8px ${LAYER_DOT[w.layer]}` } : undefined}
      className={cx("group inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[13.5px] transition-colors",
        w.origin === "ia" && "border-dashed",
        tone === "mesmo" ? "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]" : "border-line bg-surface text-ink")}>
      <span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: LAYER_DOT[w.layer] }} />
      <span>{label}</span>
      {w.docs != null && <span className="text-[11.5px] tabular-nums opacity-55">{fmt(w.docs)}</span>}
      <X size={12} aria-hidden className="-mr-1 opacity-0 transition-opacity group-hover:opacity-70" />
    </motion.button>
  );
}

export function Group({ title, words, tone, onToggle, hover, onHover }: {
  title: string; words: OrbWord[]; tone: "mesmo" | "vizinho"; onToggle: (f: string) => void;
  /** Antiga dica ao lado do título (a tela de vários conceitos ainda a passa; não aparece mais). */
  hint?: string;
} & HoverLink) {
  if (!words.length) return null;
  return (
    <section className="w-full">
      <h2 className="mb-2 text-[11.5px] font-medium tracking-[0.08em] text-muted uppercase">{title}</h2>
      <div className="flex flex-wrap gap-1.5">
        {words.map((w) => <Pill key={w.form} w={w} tone={tone} onToggle={onToggle} hover={hover} onHover={onHover} />)}
      </div>
    </section>
  );
}

/** O número que conta até o novo valor quando muda. */
function Count({ value }: { value: number }) {
  const reduce = useReducedMotion();
  const mv = useMotionValue(value);
  const text = useTransform(mv, (v) => fmt(Math.round(v)));
  useEffect(() => {
    if (reduce) { mv.set(value); return; }
    const c = animate(mv, value, { duration: 0.7, ease: [0.22, 1, 0.36, 1] });
    return () => c.stop();
  }, [value, reduce, mv]);
  return <motion.span>{text}</motion.span>;
}

export function ConceptConfirm({ term, termDocs, groups, step, onStep, onToggle, onConfirm, onShowField, loading, checking,
  aiError, onRetryAi, above, figure, hover, onHover, total }: {
  term: string;
  termDocs?: number;
  groups: ConceptGroups;
  step: ConceptStep;
  onStep: (s: ConceptStep) => void;
  onToggle: (form: string) => void;
  onConfirm: () => void;
  onShowField: () => void;
  loading: boolean;
  checking: boolean;
  aiError?: string | null;
  onRetryAi?: () => void;
  above?: ReactNode;
  /** A figura das órbitas (OrbitFigure), ao lado do resumo. */
  figure?: ReactNode;
  /** Os parágrafos que a escolha busca (o «~» quando é soma bruta). */
  total?: { all: number; approx: string };
} & HoverLink) {
  const cancel = useContext(PorteiraCancel);
  const [showOut, setShowOut] = useState(false);
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Enter" && !(e.target instanceof HTMLButtonElement) && !(e.target instanceof HTMLInputElement)
        && !(e.target instanceof Element && e.target.closest("[role=checkbox]"))) {
        e.preventDefault();
        onConfirm();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onConfirm]);
  const idea = step === "amplo";
  const shown = groups.mesmo.length + groups.vizinho.length;
  const link = { hover, onHover };
  return (
    <div className="flex w-full max-w-6xl flex-col items-center">
      {above}
      <div className="grid w-full items-center gap-x-10 gap-y-6 lg:grid-cols-[minmax(300px,400px)_minmax(0,1fr)]">
        {/* o resumo */}
        <div className="order-2 flex min-w-0 flex-col gap-6 lg:order-1">
          <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
            <p className="min-w-0 font-serif text-[2rem] leading-none break-words italic">{term}</p>
            <div role="radiogroup" aria-label="O que a pesquisa estuda" className="relative inline-flex rounded-full border border-line bg-surface p-0.5 text-[13px]">
              {([["amplo", "a ideia"], ["literal", "só o termo"]] as const).map(([s, label]) => (
                <button key={s} type="button" role="radio" aria-checked={step === s} onClick={() => onStep(s)}
                  className={cx("relative rounded-full px-4 py-1.5 transition-colors", step === s ? "text-paper" : "text-muted hover:text-ink")}>
                  {step === s && <motion.span layoutId="concept-step" className="absolute inset-0 rounded-full bg-ink"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }} />}
                  <span className="relative">{label}</span>
                </button>
              ))}
            </div>
          </div>

          {idea ? (
            loading ? (
              <p className="flex items-center gap-2 text-[13px] text-muted"><Loader2 size={13} className="animate-spin" aria-hidden /> lendo o Thesaurus…</p>
            ) : (
              <div className="flex flex-col gap-5">
                <Group title="O mesmo conceito" words={groups.mesmo} tone="mesmo" onToggle={onToggle} {...link} />
                <Group title="Conceitos vizinhos" words={groups.vizinho} tone="vizinho" onToggle={onToggle} {...link} />
                {!shown && !checking && <p className="text-[13px] text-muted">Só o termo e as flexões.</p>}
                {checking && (
                  <p role="status" className="flex items-center gap-2 text-[12.5px] text-muted">
                    <Loader2 size={12} className="animate-spin" aria-hidden /> conferindo o campo com a IA…
                  </p>
                )}
                {aiError && (
                  <p role="status" className="text-[12.5px] text-muted">
                    {aiError}{" "}
                    {onRetryAi && <button type="button" onClick={onRetryAi} className="font-medium text-ink underline underline-offset-2">Tentar novamente</button>}
                  </p>
                )}
                {groups.fora.length > 0 && (
                  <div className="text-[12.5px] text-muted">
                    <button type="button" onClick={() => setShowOut((v) => !v)} aria-expanded={showOut}
                      className="underline decoration-[var(--line-strong)] underline-offset-2 hover:text-ink">
                      {groups.fora.length} {groups.fora.length === 1 ? "deixado" : "deixados"} de fora
                    </button>
                    {showOut && (
                      <ul className="mt-2 flex flex-col gap-1">
                        {groups.fora.map(({ w, why }) => (
                          <li key={w.form} className="flex flex-wrap items-baseline gap-x-2"
                            onMouseEnter={() => onHover?.(w.form)} onMouseLeave={() => onHover?.(null)}>
                            <button type="button" onClick={() => onToggle(w.form)} aria-label={`Devolver «${formLabel(w.form)}» à busca`}
                              className="inline-flex items-center gap-1 rounded-full border border-dashed border-line px-2.5 py-0.5 text-[12.5px] text-ink hover:border-[var(--line-strong)]">
                              <Plus size={11} aria-hidden /> {formLabel(w.form)}
                            </button>
                            <span>{why}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )
          ) : (
            <p className="text-[13.5px] text-muted">«{term}» e as flexões, sem família nem sinônimos.</p>
          )}
        </div>

        {/* a figura das órbitas */}
        <div className="relative order-1 mx-auto w-full max-w-[560px] lg:order-2 lg:-mr-6 lg:max-w-none">
          {figure}
          <button type="button" onClick={onShowField} title="Ver as listas completas de cada anel" aria-label="Ver o campo completo"
            className="absolute top-1 right-1 grid size-8 place-items-center rounded-full border border-line bg-surface/80 text-muted backdrop-blur transition hover:scale-105 hover:text-ink">
            <Maximize2 size={14} aria-hidden />
          </button>
        </div>
      </div>

      <div className="sticky bottom-3 z-10 mt-8 flex w-full items-center justify-end gap-4 rounded-2xl border border-line bg-surface/95 px-4 py-2.5 shadow-[0_8px_24px_-12px_var(--orb-shadow)] backdrop-blur sm:px-5">
        {cancel && (
          <button type="button" onClick={cancel} className="text-[13px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
            Cancelar
          </button>
        )}
        <button type="button" onClick={onConfirm} title="Enter começa · Esc cancela"
          className="inline-flex grow items-baseline justify-center gap-2 rounded-full bg-ink px-6 py-2.5 text-[14px] font-medium text-paper transition hover:opacity-90 sm:grow-0">
          Pesquisar {idea ? "a ideia" : "o termo"}
          {total && !loading && (
            <span className="text-[12.5px] font-normal tabular-nums opacity-75" aria-live="polite">· {total.approx}<Count value={total.all} /> ¶</span>
          )}
          {termDocs != null && !total && <span className="text-[12.5px] font-normal tabular-nums opacity-75">· {fmt(termDocs)} ¶</span>}
        </button>
      </div>
    </div>
  );
}
