/** ADR 0003, etapa 3: a porteira do termo isolado em uma tela. 1.5.040: o resumo à esquerda e a figura das órbitas à
 *  direita, ligados — a mesma cor por camada, o realce de uma palavra nos dois lados (com o fio de luz até o centro) e o
 *  toque que tira e põe em qualquer um deles. A vista completa (as listas de cada anel) abre no canto da figura. */
import { motion, useReducedMotion } from "motion/react";
import { ArrowLeftRight, ChevronDown, Focus, Layers2, Loader2, Lock, Minus, Network, Plus, Target } from "lucide-react";
import { useContext, useEffect, useState, type MouseEvent, type ReactNode } from "react";
import { fmt, fold } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import { cx, InfoTip } from "../ui";
import { PorteiraCancel, originNote, STEP_LAYERS, type OrbWord } from "./FieldOrbit";
import type { OutWord } from "./concept";

export type ConceptStep = "amplo" | "literal";

const LAYER_STYLE = {
  infl: { color: "var(--orb-infl)", fill: "var(--orb-sun-edge)", icon: Layers2 },
  fam: { color: "var(--orb-fam-ink)", fill: "var(--orb-fam-fill)", icon: Network },
  syn: { color: "var(--orb-syn-ink)", fill: "var(--orb-syn-fill)", icon: ArrowLeftRight },
} as const;

/** O realce compartilhado entre o resumo e a figura. */
export interface HoverLink { hover?: string | null; onHover?: (form: string | null) => void }

function TermRow({ w, off = false, onToggle, hover, onHover }: { w: OrbWord; off?: boolean; onToggle: (f: string) => void } & HoverLink) {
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
      const target = section.querySelector<HTMLButtonElement>(`[data-porteira-term="${CSS.escape(w.form)}"]`)
        ?? section.querySelector<HTMLButtonElement>("[data-porteira-out-more]")
        ?? section.querySelector<HTMLButtonElement>("[data-porteira-term]")
        ?? section;
      target.focus();
    });
  };
  return (
    <motion.button type="button" onClick={toggle} aria-pressed={!off} data-porteira-term={w.form}
      aria-label={`${label}, ${count}, ${off ? "fora da busca" : "na busca"}`}
      onMouseEnter={() => onHover?.(w.form)} onMouseLeave={() => onHover?.(null)}
      onFocus={() => onHover?.(w.form)} onBlur={() => onHover?.(null)}
      initial={reduce ? false : { opacity: 0.68 }} animate={{ opacity: 1 }} transition={{ duration: reduce ? 0 : 0.18 }}
      title={`${count}${originNote(w)} · ${action}`}
      style={lit ? { backgroundColor: fill } : undefined}
      className={cx("group grid min-h-10 min-w-0 flex-1 grid-cols-[minmax(0,1fr)_auto_1.75rem] items-center gap-3 rounded-lg px-2.5 py-1 text-left text-[14px] hover:bg-paper focus-visible:outline-2 focus-visible:outline-ink",
        off ? "text-muted" : "text-ink")}>
      <span className={cx("min-w-0 wrap-anywhere", off ? "font-normal text-muted/75" : "font-medium")}>{label}</span>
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

export function Group({ title, words, onToggle, hover, onHover, layer, off, reasons, empty, onFocusHead }: {
  title: string; words: OrbWord[]; onToggle: (f: string) => void;
  layer?: OrbWord["layer"]; off?: Set<string>; reasons?: Map<string, string>;
  empty?: string;
  onFocusHead?: (term: string) => void;
} & HoverLink) {
  if (!words.length && !empty) return null;
  const palette = layer && LAYER_STYLE[layer];
  const Icon = palette ? palette.icon : Layers2;
  return (
    <section className="overflow-hidden rounded-xl border border-line bg-surface">
      <h2 className="flex items-center gap-2 px-3 py-2.5 text-[13px] font-semibold text-ink-soft"
        style={palette ? { backgroundColor: palette.fill, color: palette.color } : undefined}>
        <Icon size={15} aria-hidden className="shrink-0" />
        {title}
      </h2>
      {words.length ? <ul className="space-y-0.5 p-1">
        {words.map((w) => {
          const key = fold(w.form);
          const isOff = off?.has(key);
          const reason = isOff ? reasons?.get(key) : undefined;
          return (
            <li key={w.form} className="flex items-center">
              <TermRow w={w} off={isOff} onToggle={onToggle} hover={hover} onHover={onHover} />
              {layer && <div className="w-6 shrink-0">
                {reason ? <InfoTip label={`Por que «${formLabel(w.form)}» está fora da busca?`}>{reason}</InfoTip> :
                  w.isHead && onFocusHead && (
                    <button type="button" onClick={() => onFocusHead(formLabel(w.form))}
                      aria-label={`Estudar «${formLabel(w.form)}» como termo central`}
                      title="Estudar como termo central" className="grid size-6 place-items-center text-muted hover:text-ink">
                      <Focus size={14} aria-hidden />
                    </button>
                  )}
              </div>}
            </li>
          );
        })}
      </ul> : <p className="px-3 py-2.5 text-[12px] text-muted">{empty}</p>}
    </section>
  );
}

export function OutsideGroup({ words, onToggle, hover, onHover }: {
  words: OutWord[]; onToggle: (f: string) => void;
} & HoverLink) {
  const [expanded, setExpanded] = useState(false);
  const preview = 5;
  if (!words.length) return null;
  return (
    <section className="border-t border-line pt-3">
      <h2 className="mb-2 flex flex-wrap items-baseline gap-x-2 text-[12px] font-medium text-ink-soft">
        Fora da busca <span className="font-normal text-muted tabular-nums">· {words.length} {words.length === 1 ? "termo" : "termos"}</span>
      </h2>
      <ul className="divide-y divide-line">
        {(expanded ? words : words.slice(0, preview)).map(({ w, why }) => (
          <li key={w.form} className="flex min-w-0 max-w-full items-center">
            <TermRow w={w} off onToggle={onToggle} hover={hover} onHover={onHover} />
            <InfoTip label={`Por que «${formLabel(w.form)}» está fora da busca?`}>{why}</InfoTip>
          </li>
        ))}
      </ul>
      {words.length > preview && (
        <button type="button" onClick={() => setExpanded((value) => !value)} aria-expanded={expanded} data-porteira-out-more
          className="mt-2 inline-flex items-center gap-1 rounded text-[12px] text-muted underline-offset-2 hover:text-ink hover:underline">
          {expanded ? `Mostrar só ${preview}` : `Ver todos os ${words.length}`}
          <ChevronDown size={13} aria-hidden className={cx("motion-safe:transition-transform", expanded && "rotate-180")} />
        </button>
      )}
    </section>
  );
}

const LAYER_TITLE = { infl: "Flexões e variantes", fam: "Família léxica", syn: "Sinônimos e equivalentes" } as const;
const LIST_ORDER = ["infl", "syn", "fam"] as const;

export function ConceptConfirm({ term, termDocs, words, off, outside, step, onStep, onToggle, onConfirm, loading, checking,
  aiError, onRetryAi, above, sense, onFocusHead, figure, hover, onHover, total }: {
  term: string;
  termDocs?: number;
  words: OrbWord[];
  off: Set<string>;
  outside: OutWord[];
  step: ConceptStep;
  onStep: (s: ConceptStep) => void;
  onToggle: (form: string) => void;
  onConfirm: () => void;
  loading: boolean;
  checking: boolean;
  aiError?: string | null;
  onRetryAi?: () => void;
  above?: ReactNode;
  sense?: ReactNode;
  onFocusHead?: (term: string) => void;
  /** A figura das órbitas (OrbitFigure), ao lado do resumo. */
  figure?: ReactNode;
  /** Os parágrafos que a escolha busca (o «~» quando é soma bruta). */
  total?: { all: number; approx: string };
} & HoverLink) {
  const cancel = useContext(PorteiraCancel);
  const reduce = useReducedMotion();
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Enter" && !(e.target instanceof Element && e.target.closest("button, input, select, [role=checkbox]"))) {
        e.preventDefault();
        onConfirm();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onConfirm]);
  const idea = step === "amplo";
  const reasons = new Map(outside.map(({ w, why }) => [fold(w.form), why]));
  const link = { hover, onHover };
  return (
    <div className="flex w-full max-w-6xl flex-col items-center">
      {above}
      <div className="grid w-full items-start gap-x-10 gap-y-6 lg:grid-cols-[minmax(300px,400px)_minmax(0,1fr)]">
        {/* o resumo */}
        <div className="flex min-w-0 flex-col gap-5">
          <div className="flex flex-col items-start gap-3.5">
            <p className="max-w-full font-serif text-[2rem] leading-tight wrap-anywhere italic">{term}</p>
            <div role="radiogroup" aria-label="O que a pesquisa estuda" className="relative inline-flex rounded-full border border-line bg-surface p-0.5 text-[13px]">
              {([["amplo", "a ideia"], ["literal", "só o termo"]] as const).map(([s, label]) => (
                <button key={s} type="button" role="radio" aria-checked={step === s} onClick={() => onStep(s)}
                  className={cx("relative rounded-full px-4 py-1.5 transition-colors", step === s ? "text-paper" : "text-muted hover:text-ink")}>
                  {step === s && <motion.span layoutId={reduce ? undefined : "concept-step"} className="absolute inset-0 rounded-full bg-ink"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }} />}
                  <span className="relative">{label}</span>
                </button>
              ))}
            </div>
          </div>
          {sense}

          {loading ? (
            <p className="flex items-center gap-2 text-[13px] text-muted"><Loader2 size={13} className="motion-safe:animate-spin" aria-hidden /> lendo o Thesaurus…</p>
          ) : (
            <div tabIndex={-1} data-porteira-terms className="flex flex-col gap-3">
              <section className="overflow-hidden rounded-xl border border-line bg-surface">
                <h2 className="flex flex-wrap items-center gap-2 bg-[var(--tone-clay-bg)] px-3 py-2.5 text-[13px] font-semibold text-[var(--tone-clay-fg)]">
                  <Target size={16} aria-hidden /> Termo central
                  <span className="ml-auto text-[11.5px] font-normal text-ink-soft">Parágrafos</span>
                </h2>
                <div className="grid min-h-12 grid-cols-[minmax(0,1fr)_auto_1.75rem] items-center gap-3 py-1 pr-[38px] pl-3.5 text-[14px]">
                  <span className="wrap-anywhere font-medium">{term}</span>
                  <span className="tabular-nums">{termDocs == null ? "—" : fmt(termDocs)}</span>
                  <span title="O termo central sempre entra na busca" className="grid size-7 place-items-center rounded-lg bg-paper text-muted">
                    <Lock size={13} aria-hidden /><span className="sr-only">Sempre na busca</span>
                  </span>
                </div>
              </section>
              {LIST_ORDER.filter((layer) => STEP_LAYERS[step].includes(layer)).map((layer) => (
                <Group key={layer} layer={layer} title={LAYER_TITLE[layer]} words={words.filter((w) => w.layer === layer)}
                  empty={layer === "infl" ? "Nenhuma flexão ou variante encontrada." : layer === "syn"
                    ? checking ? "Buscando sinônimos no corpus…" : "Nenhum sinônimo ou equivalente encontrado."
                    : undefined}
                  onFocusHead={layer === "fam" ? onFocusHead : undefined}
                  off={off} reasons={reasons} onToggle={onToggle} {...link} />
              ))}
              {idea && checking && (
                <p role="status" className="flex items-center gap-2 text-[12.5px] text-muted">
                  <Loader2 size={12} className="motion-safe:animate-spin" aria-hidden /> conferindo o campo com a IA…
                </p>
              )}
              {idea && aiError && (
                <p role="status" className="text-[12.5px] text-muted">
                  {aiError}{" "}
                  {onRetryAi && <button type="button" onClick={onRetryAi} className="font-medium text-ink underline underline-offset-2">Tentar novamente</button>}
                </p>
              )}
            </div>
          )}
        </div>

        {/* a figura das órbitas */}
        <div className="mx-auto flex w-full max-w-[560px] min-w-0 flex-col items-center lg:sticky lg:top-4 lg:max-w-none">
          {figure}
        </div>
      </div>

      <div className="sticky bottom-3 z-10 mt-8 flex w-full items-center justify-end gap-4 rounded-2xl border border-line bg-surface/95 px-4 py-2.5 shadow-[0_8px_24px_-12px_var(--orb-shadow)] backdrop-blur sm:px-5">
        {cancel && (
          <button type="button" onClick={cancel} className="text-[13px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
            Cancelar
          </button>
        )}
        <button type="button" onClick={onConfirm} title="Enter começa · Esc cancela"
          className="inline-flex min-w-0 grow flex-wrap items-baseline justify-center gap-x-2 gap-y-0.5 rounded-full bg-ink px-3 py-2.5 text-[14px] font-medium text-paper transition hover:opacity-90 sm:grow-0 sm:px-6">
          Pesquisar {idea ? "a ideia" : "o termo"}
          {total && !loading && (
            <span className="text-[12.5px] font-normal tabular-nums opacity-85" aria-live="polite"
              title={total.approx ? "Soma aproximada: um parágrafo pode conter vários termos" : undefined}>
              · {total.approx ? "aprox. " : ""}{fmt(total.all)} ¶
            </span>
          )}
          {termDocs != null && !total && <span className="text-[12.5px] font-normal tabular-nums opacity-75">· {fmt(termDocs)} ¶</span>}
        </button>
      </div>
    </div>
  );
}
