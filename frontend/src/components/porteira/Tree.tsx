/** Porteira em árvore: o que foi digitado no topo e, ligados a ele, os caminhos possíveis da pesquisa (o termo
 *  literal, a ideia dele e as outras leituras que a porteira achou), cada um com ícone, uma linha do que faz, os
 *  exemplos do próprio corpus e para que serve. No máximo três caminhos à vista; os demais abrem num clique. */
import { motion } from "motion/react";
import { ChevronDown, CornerDownLeft } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import { toneVars, type Tone } from "../../lib/tones";
import { cx } from "../ui";

export interface Branch {
  key: string;
  /** "neutral": o termo literal, em cinza. */
  tone: Tone | "neutral";
  icon: ReactNode;
  /** O tipo do caminho, em versalete («Só o termo», «A ideia», «Glossário»). */
  kicker: string;
  title: ReactNode;
  /** Uma linha fixa: o que o caminho faz. */
  explain: string;
  goodFor?: string;
  /** Os exemplos do corpus (formas, contagens, a nota da leitura). */
  body?: ReactNode;
  recommended?: boolean;
  action: string;
  onPick: () => void;
  secondary?: { label: string; onPick: () => void };
}

const VISIBLE = 3;
const NEUTRAL: CSSProperties = {
  ["--tone" as string]: "var(--ink-soft)",
  ["--tone-bg" as string]: "var(--paper)",
  ["--tone-bd" as string]: "var(--line-strong)",
};
const toneStyle = (t: Branch["tone"]) => (t === "neutral" ? NEUTRAL : toneVars(t));

export function PorteiraTree({ label, heading, root, rootNote, extra, branches, below, onCancel }: {
  label: string;
  heading: string;
  /** O que foi digitado (o topo da árvore). */
  root: ReactNode;
  rootNote?: ReactNode;
  /** Sob o topo, antes dos galhos (a escolha «a ideia / só os termos» de vários conceitos, um aviso). */
  extra?: ReactNode;
  branches: Branch[];
  below?: ReactNode;
  onCancel: () => void;
}) {
  // à vista: os três primeiros, com o recomendado sempre entre eles
  const rec = branches.findIndex((b) => b.recommended);
  const compact = branches[rec]?.key === "plan";
  const order = rec >= VISIBLE ? [...branches.slice(0, VISIBLE - 1), branches[rec], ...branches.filter((_, i) => i >= VISIBLE - 1 && i !== rec)] : branches;
  const shown = order.slice(0, VISIBLE);
  const rest = order.slice(VISIBLE);
  const [more, setMore] = useState(false);
  const all = more ? order : shown;
  const [active, setActive] = useState(Math.max(0, order.findIndex((b) => b.recommended)));
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.focus(), []);
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "Escape") { e.preventDefault(); onCancel(); return; }
    if ((e.target as HTMLElement).closest("[data-inner], button, input, a, summary") || !all.length) return;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); setActive((a) => (a + 1) % all.length); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); setActive((a) => (a - 1 + all.length) % all.length); }
    else if (e.key === "Enter") { e.preventDefault(); all[active]?.onPick(); }
  };
  const n = shown.length;
  const card = (b: Branch, i: number, stub: boolean) => (
    <motion.div key={b.key} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 + i * 0.07 }}
      className="relative flex flex-col" onMouseEnter={() => setActive(i)}>
      {stub && <span aria-hidden className="absolute -top-4 left-1/2 hidden h-4 w-px bg-line-strong sm:block" />}
      <span aria-hidden className="absolute top-6 -left-4 h-px w-4 bg-line-strong sm:hidden" />
      <div style={toneStyle(b.tone)}
        className={cx("flex flex-1 flex-col rounded-2xl bg-surface p-4 transition",
          b.recommended ? "border-2 border-[var(--tone-bd)]" : "border border-line",
          active === i && "ring-2 ring-[var(--tone-bd)]")}>
        <div className="flex items-center gap-2">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-[var(--tone-bg)] text-[var(--tone)]">{b.icon}</span>
          <span className="text-[11px] font-semibold tracking-wider text-[var(--tone)] uppercase">{b.kicker}</span>
          {b.recommended && (
            <span className="ml-auto rounded-full bg-[var(--tone-bg)] px-2 py-px text-[10.5px] font-medium text-[var(--tone)]">Recomendado</span>
          )}
        </div>
        <div className="mt-2 font-serif text-[1.2rem] leading-snug font-semibold text-ink">{b.title}</div>
        {b.explain && <p className="mt-1 text-[12.5px] leading-snug text-muted">{b.explain}</p>}
        {b.body && <div className="mt-2.5 text-[12.5px]">{b.body}</div>}
        <div className="mt-auto pt-3">
          {b.goodFor && <p className="mb-2.5 text-[11.5px] text-muted"><span className="text-[var(--tone)]">Bom para:</span> {b.goodFor}</p>}
          <div className="flex items-center gap-3">
            <button type="button" onClick={b.onPick}
              className={cx("flex flex-1 items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-[13.5px] font-semibold transition",
                b.recommended ? "bg-[var(--tone)] text-white hover:brightness-110" : "border border-[var(--tone-bd)] text-[var(--tone)] hover:bg-[var(--tone-bg)]")}>
              {b.action}
              <CornerDownLeft size={13} className={cx("transition-opacity", active === i ? "opacity-70" : "opacity-0")} />
            </button>
            {b.secondary && (
              <button type="button" onClick={b.secondary.onPick} className="text-[12px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
                {b.secondary.label}
              </button>
            )}
          </div>
        </div>
      </div>
    </motion.div>
  );
  const alternative = (b: Branch, i: number) => (
    <li key={b.key} className={cx("flex flex-wrap items-center gap-2 border-b border-line py-2.5", active === i && "bg-surface")}
      onMouseEnter={() => setActive(i)}>
      <button type="button" onClick={b.onPick} className="min-w-0 grow rounded-lg px-3 py-1 text-left hover:text-ink">
        <span className="block text-[13px] font-semibold text-ink-soft">{b.kicker}{b.key.startsWith("opt-") && <> · {b.title}</>}</span>
        <span className="block text-[12px] leading-snug text-muted">{b.explain}</span>
      </button>
      {b.secondary && <button type="button" onClick={b.secondary.onPick}
        className="px-2 text-[12px] text-muted underline underline-offset-2">{b.secondary.label}</button>}
    </li>
  );
  return (
    <motion.div ref={ref} tabIndex={-1} onKeyDown={onKey} role="dialog" aria-label={label}
      initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.3 }}
      className={cx("mx-auto flex min-h-full flex-col justify-center px-4 py-12 outline-none sm:px-6", compact ? "max-w-2xl" : "max-w-5xl")}>
      <div className="mb-5 text-center">
        <div className="mb-1.5 text-xs font-medium tracking-wide text-clay uppercase">Antes de começar</div>
        <h1 className="font-serif text-[1.9rem] leading-tight font-medium tracking-tight">{heading}</h1>
      </div>
      <div className="flex flex-col items-center">
        <div className="max-w-xl rounded-2xl border border-line-strong bg-surface px-6 py-3 text-center">
          <div className="text-[11.5px] text-muted">Você digitou</div>
          <div className="font-serif text-[1.55rem] leading-tight font-semibold text-ink">{root}</div>
          {rootNote && <div className="mt-1 text-[12.5px] leading-snug text-muted">{rootNote}</div>}
        </div>
        {extra && <div className="mt-3">{extra}</div>}
        {compact ? <div className="h-5" /> : <span aria-hidden className="h-5 w-px bg-line-strong" />}
      </div>
      {compact ? (
        <div>
          {card(order[0], 0, false)}
          {all.length > 1 && <ul aria-label="Outros caminhos" className="mt-3">
            {all.slice(1).map((b, i) => alternative(b, i + 1))}
          </ul>}
        </div>
      ) : <div className="relative border-l border-line-strong pl-4 sm:border-0 sm:pl-0">
        {n > 1 && (
          <span aria-hidden className="absolute top-0 hidden h-px bg-line-strong sm:block"
            style={{ left: `${50 / n}%`, right: `${50 / n}%` }} />
        )}
        <div className={cx("grid gap-4 sm:pt-4", n === 2 ? "sm:grid-cols-2" : n >= 3 ? "sm:grid-cols-3" : "")}>
          {shown.map((b, i) => card(b, i, n > 1))}
        </div>
      </div>}
      {rest.length > 0 && !(compact && more) && (
        <div className="mt-4">
          {more ? (
            <div className="grid gap-4 sm:grid-cols-3">{rest.map((b, i) => card(b, VISIBLE + i, false))}</div>
          ) : (
            <div className="text-center">
              <button type="button" onClick={() => setMore(true)}
                className="inline-flex items-center gap-1.5 rounded-full border border-line px-3.5 py-1.5 text-[13px] text-ink-soft hover:bg-paper">
                <ChevronDown size={14} /> +{rest.length} {rest.length === 1 ? "outra leitura" : "outras leituras"}
              </button>
            </div>
          )}
        </div>
      )}
      {below}
      <div className="mt-6 flex flex-wrap items-center justify-center gap-4 text-[12px] text-muted">
        <span>← → escolher · Enter confirmar · Esc cancelar</span>
        <button type="button" onClick={onCancel} className="underline decoration-muted/40 underline-offset-2 hover:text-ink">Cancelar</button>
      </div>
    </motion.div>
  );
}
