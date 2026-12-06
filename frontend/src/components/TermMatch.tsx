import { CornerDownLeft, Loader2, PenLine, SearchX, Sparkles, SpellCheck2 } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { CorpusMatchOption, Presence } from "../lib/types";
import { toneVars, type Tone } from "../lib/tones";
import { cx } from "./ui";
import { fmt } from "../lib/text";

const paragraphs = (n: number) => `${fmt(n)} parágrafo${n === 1 ? "" : "s"}`;

/** Pergunta da porteira quando o termo digitado não aparece literalmente nas obras selecionadas: as formas do corpus
 *  que lhe correspondem (variação sem IA e sugestões da IA com busca nos arquivos, já contadas) ou o termo como está. */
export function TermMatch({
  typed,
  presence,
  options,
  ai,
  models,
  failed,
  onPick,
  onCancel,
}: {
  typed: string;
  presence: Presence;
  /** undefined enquanto a busca dos equivalentes não volta. */
  options?: CorpusMatchOption[];
  /** A IA foi consultada (Ajustes › Porteira); senão, só as variações sem IA. */
  ai: boolean;
  models?: string[];
  failed?: boolean;
  /** `keep`: seguir com o termo digitado. */
  onPick: (term: string, keep: boolean) => void;
  onCancel: () => void;
}) {
  const loading = options === undefined;
  const list = options ?? [];
  const items: { term: string; keep: boolean }[] = [...list.map((o) => ({ term: o.term, keep: false })), { term: typed, keep: true }];
  const [active, setActive] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => root.current?.focus(), []);
  const [seen, setSeen] = useState(options);
  if (seen !== options) { setSeen(options); setActive(0); }  // nova lista: volta à primeira opção

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowRight") { e.preventDefault(); setActive((a) => (a + 1) % items.length); }
    else if (e.key === "ArrowUp" || e.key === "ArrowLeft") { e.preventDefault(); setActive((a) => (a - 1 + items.length) % items.length); }
    else if (e.key === "Enter") { e.preventDefault(); const it = items[active]; if (it) onPick(it.term, it.keep); }
    else if (e.key === "Escape") { e.preventDefault(); onCancel(); }
  };

  const elsewhere = presence.corpus > 0;
  const card = (i: number, tone: Tone, icon: React.ReactNode, label: string, term: string, keep: boolean, body: React.ReactNode, large = false) => (
    <motion.button
      key={`${keep ? "typed" : "opt"}-${term}`}
      type="button"
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.05 + i * 0.06 }}
      style={toneVars(tone)}
      onClick={() => onPick(term, keep)}
      onMouseEnter={() => setActive(i)}
      className={cx(
        "card-3d card-glow group relative w-full cursor-pointer overflow-hidden rounded-2xl border bg-surface text-left outline-none",
        large ? "p-6" : "p-4",
        active === i ? "border-[var(--tone)] ring-2 ring-[var(--tone-bd)]" : "border-[var(--tone-bd)]",
      )}
    >
      <div className="mb-1.5 flex items-center gap-2 text-[11px] font-semibold tracking-wider text-[var(--tone)] uppercase">
        {icon}
        {label}
        {large && !keep && (
          <span className="rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-px text-[10px] tracking-normal normal-case">Recomendado</span>
        )}
        <CornerDownLeft size={14} className={cx("ml-auto transition-opacity", active === i ? "opacity-70" : "opacity-0")} />
      </div>
      <div className={cx("font-serif font-semibold text-ink", large ? "text-[1.9rem] leading-tight" : "text-[1.25rem]")}>{term}</div>
      {body}
    </motion.button>
  );

  const counts = (o: CorpusMatchOption) => (
    <div className="mt-1.5 flex flex-wrap items-baseline gap-x-2 text-[12.5px] tabular-nums">
      {o.docs > 0
        ? <span className="font-semibold text-[var(--tone)]">{paragraphs(o.docs)} nas obras</span>
        : <span className="font-semibold text-muted">só em outras obras</span>}
      <span className="text-muted">· {fmt(o.corpus)} no corpus</span>
    </div>
  );

  const optionCard = (o: CorpusMatchOption, i: number) => {
    const lexical = o.source === "lexical";
    const large = i === 0 && o.recommended;
    return card(i, lexical ? "sky" : o.docs ? "sage" : "amber",
      lexical ? <SpellCheck2 size={13} /> : <Sparkles size={13} />,
      lexical ? "Grafia do corpus" : `Equivalente no corpus · ${o.model ? `IA (${o.model.split("-").pop()})` : "IA"}`,
      o.term, false,
      <>
        {counts(o)}
        {o.reason && <p className="mt-2 line-clamp-3 text-[13px] leading-relaxed text-muted">{o.reason}</p>}
      </>, large);
  };

  const typedCard = card(list.length, "clay", <PenLine size={13} />, "Como digitado", typed, true,
    <p className="mt-2 text-[13px] leading-relaxed text-muted">
      {elsewhere
        ? <>Nenhum parágrafo nas obras selecionadas ({paragraphs(presence.corpus)} em outras obras). A busca léxica não vai achar nada aqui; só a semântica trabalha.</>
        : <>Não aparece literalmente no corpus. A busca léxica não vai achar nada; só a semântica trabalha.</>}
    </p>);

  return (
    <motion.div
      ref={root}
      tabIndex={-1}
      onKeyDown={onKey}
      role="dialog"
      aria-label="Termo ausente das obras: escolher a forma do corpus"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.3 }}
      className="mx-auto flex min-h-full max-w-3xl flex-col justify-center px-6 py-16 outline-none"
    >
      <div className="mb-7 text-center">
        <div className="mb-2 flex items-center justify-center gap-1.5 text-xs font-medium tracking-wide text-clay uppercase">
          <SearchX size={13} /> Antes de começar
        </div>
        <h1 className="font-serif text-[2rem] leading-tight font-medium tracking-tight">
          {elsewhere ? "Esse termo não aparece nas obras selecionadas" : "Esse termo não aparece no corpus"}
        </h1>
        <p className="mt-2 text-[14.5px] text-muted">
          <span className="font-medium text-ink italic">“{typed}”</span>{" "}
          {elsewhere ? <>tem {paragraphs(presence.corpus)} só em outras obras.</> : <>não está escrito assim em nenhuma obra.</>}{" "}
          {ai ? "Procuramos as formas que o corpus usa para o mesmo conceito." : "Estas são as variações de grafia que o corpus usa."}
        </p>
      </div>

      <div className="space-y-5">
        {list[0]?.recommended && optionCard(list[0], 0)}
        <div className={cx("grid gap-5", items.length + (loading ? 1 : 0) > 2 ? "sm:grid-cols-2" : "")}>
          {list.map((o, i) => (i === 0 && o.recommended ? null : optionCard(o, i)))}
          {loading && (
            <div style={toneVars("sage")}
              className="flex min-h-[7.5rem] flex-col justify-center gap-1.5 rounded-2xl border border-dashed border-[var(--tone-bd)] bg-[var(--tone-bg)]/40 p-4">
              <div className="flex items-center gap-2 text-[13px] font-medium text-[var(--tone)]">
                <Loader2 size={15} className="animate-spin" />
                {ai ? "Procurando equivalentes no corpus…" : "Conferindo as variações…"}
              </div>
              {ai && <p className="text-[12px] leading-snug text-muted">A IA lê o corpus e cada sugestão é contada nas obras. Pode levar de 5 a 30 segundos.</p>}
            </div>
          )}
          {typedCard}
        </div>
        {!loading && !list.length && (
          <p className="text-center text-[13px] text-muted">
            {failed ? "A busca dos equivalentes falhou." : `Nenhuma forma equivalente encontrada${models?.length ? ` (${models.join(" e ")})` : ""}.`}{" "}
            Você pode seguir com o termo como está ou cancelar e reformular.
          </p>
        )}
      </div>

      <div className="mt-7 flex items-center justify-center gap-4 text-[12px] text-muted">
        <span>↑ ↓ escolher · Enter confirmar · Esc cancelar</span>
        <button type="button" onClick={onCancel} className="underline decoration-muted/40 underline-offset-2 hover:text-ink">
          Cancelar
        </button>
      </div>
    </motion.div>
  );
}
