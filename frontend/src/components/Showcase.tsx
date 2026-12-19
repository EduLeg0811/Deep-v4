import { AnimatePresence, motion } from "motion/react";
import { ChevronLeft, ChevronRight, ExternalLink, Library, Sparkles, X } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { SOURCE_TONES, toneVars, type Tone } from "../lib/tones";
import { useViewMode } from "../lib/viewMode";
import type { SuggestedEntry, SelectedThought } from "../lib/types";
import { cx, Markdown, ToneCard } from "./ui";
import { useReveal } from "./ShowMore";
import { useFormFilter } from "./results/formFilter";
import { wideScreen } from "../lib/citations";
import { titleCase } from "../lib/text";

/**
 * Cor por especialidade, sem repetir na aba: o sorteio (estável) escolhe a cor de partida e cada especialidade
 * nova, na ordem em que aparece, recebe a cor seguinte. A mesma especialidade tem sempre a mesma cor; com mais
 * especialidades que cores, a sequência recomeça (as repetidas ficam a uma paleta inteira de distância).
 */
function areaTones(items: SuggestedEntry[]): Map<string, Tone> {
  let h = 0;
  for (const c of items[0]?.area || items[0]?.title || "") h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const out = new Map<string, Tone>();
  for (const it of items) {
    const key = it.area || it.title;
    if (!out.has(key)) out.set(key, SOURCE_TONES[(h + out.size) % SOURCE_TONES.length]);
  }
  return out;
}

/** O painel lateral só existe em tela larga: em tela estreita, o item abre na janela. */

/** Clique num item da vitrine: em tela larga, o painel lateral (de novo no mesmo: fecha); em tela estreita, a janela. */
function pick(id: string, active: string | null | undefined, onRead: ((id: string | null) => void) | undefined, lightbox: () => void) {
  if (onRead && wideScreen()) onRead(active === id ? null : id);
  else lightbox();
}

function Origin({ by }: { by: string[] }) {
  const both = by.includes("lexical") && by.includes("semantic");
  return (
    <span
      title={both ? "Apareceu na busca léxica e na semântica" : by.includes("semantic") ? "Encontrado pelo sentido" : "Encontrado pela palavra"}
      className="inline-flex items-center gap-1 text-[10.5px] font-medium text-[var(--tone)] opacity-80"
    >
      <Sparkles size={10} /> {both ? "léxica + semântica" : by.includes("semantic") ? "semântica" : "léxica"}
    </span>
  );
}

function Relevance({ score }: { score: number }) {
  return (
    <span className="flex items-center gap-1.5" title={`Afinidade ${(score * 100).toFixed(0)}%`}>
      <span className="h-1 w-10 overflow-hidden rounded-full bg-[var(--tone-bd)]/70">
        <span className="block h-full rounded-full bg-[var(--tone)]" style={{ width: `${Math.round(score * 100)}%` }} />
      </span>
      <span className="text-[10.5px] tabular-nums text-muted">{Math.round(score * 100)}%</span>
    </span>
  );
}

/** Camada que abre o item ampliado (portal: fora do zoom da página). */
function Lightbox({ layoutId, tone, zoom, onClose, children }: {
  layoutId: string; tone: Tone; zoom: number; onClose: () => void; children: ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);
  return createPortal(
    <motion.div
      className="fixed inset-0 z-50 grid place-items-center overflow-y-auto p-4 sm:p-8"
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
    >
      <div className="fixed inset-0 bg-ink/30 backdrop-blur-sm" onClick={onClose} />
      <motion.div
        layoutId={layoutId}
        transition={{ type: "spring", bounce: 0.12, duration: 0.5 }}
        style={{ ...toneVars(tone), borderRadius: 28 }}
        className="relative my-auto w-full max-w-3xl overflow-hidden border border-[var(--tone-bd)] bg-surface shadow-[0_30px_80px_-30px_rgba(30,25,15,0.45)]"
      >
        <div className="pointer-events-none absolute inset-x-0 top-0 h-1 bg-[var(--tone)] opacity-60" />
        <button
          onClick={onClose}
          aria-label="Fechar"
          className="absolute top-4 right-4 z-10 grid size-8 place-items-center rounded-full border border-[var(--tone-bd)] bg-surface/80 text-muted backdrop-blur hover:text-ink"
        >
          <X size={15} />
        </button>
        <motion.div
          className="relative p-6 sm:p-9"
          style={{ zoom }}
          initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.12 }}
        >
          {children}
        </motion.div>
      </motion.div>
    </motion.div>,
    document.body,
  );
}

const cardBase =
  "card-3d card-glow group relative cursor-pointer overflow-hidden border border-[var(--tone-bd)] bg-surface text-left";

function Glow() {
  return (
    <>
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[3px] bg-[var(--tone)] opacity-50 transition-opacity duration-300 group-hover:opacity-90" />
      <div className="pointer-events-none absolute -top-20 -right-20 size-44 rounded-full bg-[var(--tone-bg)] opacity-0 blur-3xl transition-opacity duration-700 group-hover:opacity-100" />
    </>
  );
}

function Section({ label, children, mono }: { label: string; children: ReactNode; mono?: boolean }) {
  return (
    <div>
      <h4 className="mb-1 text-[12px] font-extrabold tracking-[0.12em] text-[color-mix(in_srgb,var(--tone)_75%,var(--ink))] uppercase">{label}</h4>
      <div className={mono ? "text-[0.92rem] tracking-wide" : undefined}>{children}</div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Verbetes Sugeridos (aba Verbetes)
// ---------------------------------------------------------------------------
function entryTitle(title: string) {
  return title === title.toUpperCase() ? titleCase(title.toLowerCase()) : title;
}

function italicize(text: string) {
  const mark = /^(\*{1,3}|_{1,3})(?![*_]).+?\1$/u.exec(text)?.[1];
  if (mark?.length === 1 || mark?.length === 3) return text;
  const delimiter = mark?.[0] ?? "*";
  return delimiter + text + delimiter;
}

function EntryDefinition({ it }: { it: SuggestedEntry }) {
  const definition = it.definition.replace(/^\s*(?:\*\*|__)?Definologia(?:\s*[.:]\s*(?:\*\*|__)?|(?:\*\*|__)\s*[.:]?|\s+)\s*/iu, "");
  if (!definition) return null;
  const title = it.title.trim().replace(/[.*+?^$(){}|[\]\\]/g, "\\$&");
  const body = title
    ? definition.replace(new RegExp("(?<![\\p{L}\\p{N}])(\\*{1,3}|_{1,3}|)(" + title + ")\\1(?![\\p{L}\\p{N}])", "giu"), italicize)
    : definition;
  return <Markdown>{"**Definologia.** " + body}</Markdown>;
}

function EntryExamples({ text }: { text: string }) {
  const formatted = text.replace(/(^|[;\n])([^\S\n]*)([^=;\n]+?)([^\S\n]*)(?==)/g,
    (match, separator: string, leading: string, term: string, trailing: string) =>
      term.trim() ? separator + leading + italicize(term) + trailing : match);
  return <Markdown>{formatted}</Markdown>;
}

export function EntriesShowcase({ items: first, more, zoom, active, onRead }: {
  items: SuggestedEntry[]; more?: SuggestedEntry[]; zoom: number;
  /** O verbete aberto no painel lateral (id). */
  active?: string | null;
  /** Em tela larga, o verbete abre no painel lateral em vez da janela. */
  onRead?: (id: string | null) => void;
}) {
  const filter = useFormFilter(first, more);
  const { visible: items, footer } = useReveal(filter.items, filter.more);
  const [open, setOpen] = useState<SuggestedEntry | null>(null);
  const mode = useViewMode();
  const tones = useMemo(() => areaTones(items), [items]);
  const toneOf = (it: SuggestedEntry) => tones.get(it.area || it.title) ?? SOURCE_TONES[0];
  return (
    <>
      {filter.pills}
      <div className={mode === "cards" ? "grid gap-6 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4" : mode === "text" ? "space-y-8" : "grid gap-6"}>
        {items.map((it, i) => {
          const tone = toneOf(it);
          if (mode === "text") {
            return (
              <article key={it.id} data-item={it.id} style={toneVars(tone)}
                className={cx("border-b border-dashed border-line pb-6", active === it.id && "lg:-mx-3 lg:rounded-lg lg:bg-[var(--tone-bg)]/50 lg:px-3")}>
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <h3 className="font-serif text-[1.3rem] font-semibold text-ink">
                    <button type="button" onClick={() => pick(it.id, active, onRead, () => setOpen(it))} className="text-left hover:text-[var(--tone)]">{entryTitle(it.title)}</button>
                  </h3>
                  {it.area && <span className="text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">{it.area}</span>}
                  {it.theme && <span className="text-[11.5px] text-muted">{it.theme}</span>}
                </div>
                {it.definition && <div className="mt-1.5"><EntryDefinition it={it} /></div>}
                {it.exemplologia && (
                  <div className="mt-2">
                    <span className="text-[10.5px] font-extrabold tracking-[0.12em] text-[color-mix(in_srgb,var(--tone)_75%,var(--ink))] uppercase">Exemplologia</span>
                    <EntryExamples text={it.exemplologia} />
                  </div>
                )}
                <div className="mt-2 flex flex-wrap items-center gap-x-3 text-[11.5px] text-muted">
                  <Relevance score={it.score} />
                  {[it.author, it.date].filter(Boolean).join(" · ")}
                </div>
              </article>
            );
          }
          return (
            <motion.button
              key={it.id}
              layoutId={`entry-${it.id}`}
              data-item={it.id}
              onClick={() => pick(it.id, active, onRead, () => setOpen(it))}
              initial={{ opacity: 0, y: 16, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              whileHover={{ y: -5 }}
              whileTap={{ scale: 0.985 }}
              transition={{ delay: Math.min(i * 0.04, 0.5), type: "spring", bounce: 0.2, duration: 0.55 }}
              style={{ ...toneVars(tone), borderRadius: 22 }}
              className={cx(cardBase, "flex w-full min-w-0 flex-col p-5", active === it.id && "lg:ring-2 lg:ring-[var(--tone)]")}
            >
              <Glow />
              <div className="relative flex min-w-0 items-center gap-2">
                {it.area && (
                  <span className="shrink-0 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[10.5px] font-semibold tracking-wide text-[var(--tone)] uppercase">
                    {it.area}
                  </span>
                )}
                {it.theme && <span className="truncate text-[11px] text-muted">{it.theme}</span>}
              </div>
              <h3 className="relative mt-3 font-serif text-[1.25rem] leading-tight font-semibold text-ink">{entryTitle(it.title)}</h3>
              {it.definition && <div className="relative mt-2 line-clamp-5 text-[0.9rem]"><EntryDefinition it={it} /></div>}
              {it.exemplologia && (
                <div className="relative mt-3 rounded-xl border border-[var(--tone-bd)]/70 bg-[var(--tone-bg)]/40 px-3 py-2">
                  <div className="text-[10px] font-extrabold tracking-[0.12em] text-[color-mix(in_srgb,var(--tone)_75%,var(--ink))] uppercase">Exemplologia</div>
                  <div className="line-clamp-3 text-[0.82rem]"><EntryExamples text={it.exemplologia} /></div>
                </div>
              )}
              <div className="relative mt-auto flex items-center gap-2 pt-4">
                <Relevance score={it.score} />
                <span className="ml-auto truncate text-[11px] text-muted">
                  {[it.author, it.date].filter(Boolean).join(" · ")}
                </span>
              </div>
            </motion.button>
          );
        })}
      </div>
      {footer}
      <AnimatePresence>
        {open && (
          <Lightbox layoutId={`entry-${open.id}`} tone={toneOf(open)} zoom={zoom} onClose={() => setOpen(null)}>
            <EntryDetail it={open} />
          </Lightbox>
        )}
      </AnimatePresence>
    </>
  );
}

/** O verbete no painel lateral: o mesmo conteúdo da janela; as setas passam ao anterior e ao seguinte da lista. */
export function EntryPane({ id, items, onPick, onClose }: {
  id: string; items: SuggestedEntry[]; onPick: (id: string) => void; onClose: () => void;
}) {
  const tones = useMemo(() => areaTones(items), [items]);
  const it = items.find((x) => x.id === id);
  const ids = () => [...document.querySelectorAll<HTMLElement>("[data-item]")].map((el) => el.dataset.item!);
  const at = ids().indexOf(id);
  const go = (step: number) => {
    const next = ids()[at + step];
    if (!next) return;
    onPick(next);
    document.querySelector(`[data-item="${CSS.escape(next)}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  const iconBtn = "rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent";
  return (
    <ToneCard tone="amber" fixedTone icon={<Library size={14} />} title="Verbete"
      aside={
        <span className="flex items-center gap-1">
          <button type="button" className={iconBtn} onClick={() => go(-1)} disabled={at <= 0} aria-label="Verbete anterior"
            title="Verbete anterior da lista"><ChevronLeft size={14} /></button>
          <button type="button" className={iconBtn} onClick={() => go(1)} disabled={at < 0 || at >= ids().length - 1}
            aria-label="Próximo verbete" title="Próximo verbete da lista"><ChevronRight size={14} /></button>
          <button type="button" className={iconBtn} onClick={onClose} aria-label="Fechar o painel"><X size={14} /></button>
        </span>
      }>
      {it ? (
        // rolagem própria: a barra do painel (setas, fechar) fica sempre à vista
        <div style={{ ...toneVars(tones.get(it.area || it.title) ?? SOURCE_TONES[0]), maxHeight: "calc(100vh - 14rem)" }}
          className="-mr-3 overflow-y-auto overscroll-contain pr-3 [&_h2]:!text-[1.5rem]">
          <EntryDetail it={it} />
        </div>
      ) : <p className="text-sm text-muted">Verbete não encontrado nesta pesquisa.</p>}
    </ToneCard>
  );
}

function EntryDetail({ it }: { it: SuggestedEntry }) {
  const chips = [it.area, it.theme, it.number && `Verbete nº ${it.number}`].filter(Boolean) as string[];
  return (
    <div className="space-y-5">
      <div>
        <div className="flex flex-wrap items-center gap-2 pr-10">
          {chips.map((c, i) => (
            <span key={c} className={cx(
              "rounded-full border px-2.5 py-0.5 text-[10.5px] font-semibold tracking-wide uppercase",
              i === 0
                ? "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]"
                : "border-line bg-surface/70 text-muted",
            )}>{c}</span>
          ))}
        </div>
        <h2 className="mt-3 font-serif text-[2rem] leading-tight font-semibold text-ink">{entryTitle(it.title)}</h2>
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted">
          {it.author && <span>{it.author}</span>}
          {it.date && <span>{it.date}</span>}
          {it.complemento && <span title="Seções completadas por outra base, fora do corpus pesquisado">Complemento: {it.complemento}</span>}
          <Relevance score={it.score} />
          <Origin by={it.by} />
        </div>
      </div>
      <EntryDefinition it={it} />
      {it.fatologia && <Section label="Fatologia"><Markdown>{it.fatologia}</Markdown></Section>}
      {it.parafatologia && <Section label="Parafatologia"><Markdown>{it.parafatologia}</Markdown></Section>}
      {it.exemplologia && <Section label="Exemplologia"><EntryExamples text={it.exemplologia} /></Section>}
      {it.argumentologia && <Section label="Argumentologia"><Markdown>{it.argumentologia}</Markdown></Section>}
      {it.questionologia && <Section label="Questionologia"><Markdown>{it.questionologia}</Markdown></Section>}
      {it.emphatic && (
        <blockquote className="rounded-2xl border-l-4 border-[var(--tone)] bg-[var(--tone-bg)]/50 px-4 py-3 font-serif text-[0.95rem] leading-relaxed tracking-wide text-ink-soft">
          {it.emphatic}
        </blockquote>
      )}
      {it.link && (
        <a href={it.link} target="_blank" rel="noreferrer"
          className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3.5 py-2 text-sm font-medium text-[var(--tone)] hover:opacity-85">
          <ExternalLink size={14} /> Abrir o verbete completo (PDF)
        </a>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Pensatas Selecionadas (aba Pensatas)
// ---------------------------------------------------------------------------
export function ThoughtsShowcase({ items: first, more, zoom, active, onRead }: {
  items: SelectedThought[]; more?: SelectedThought[]; zoom: number;
  /** A pensata aberta no painel lateral (id). */
  active?: string | null;
  /** Em tela larga, a pensata abre no painel lateral (com as vizinhas) em vez da janela. */
  onRead?: (id: string | null) => void;
}) {
  const filter = useFormFilter(first, more);
  const { visible: items, footer } = useReveal(filter.items, filter.more);
  const [open, setOpen] = useState<{ it: SelectedThought; tone: Tone } | null>(null);
  const tones = SOURCE_TONES;
  const mode = useViewMode();
  return (
    <>
      {filter.pills}
      <div className={mode === "cards" ? "columns-1 gap-6 sm:columns-2 xl:columns-3 2xl:columns-4" : mode === "text" ? "space-y-7" : "space-y-6"}>
        {items.map((it, i) => {
          const tone = tones[(i * 3 + 1) % tones.length];
          if (mode === "text") {
            return (
              <blockquote key={it.id} data-item={it.id} style={toneVars(tone)}
                onClick={onRead ? () => !window.getSelection()?.toString().trim() && pick(it.id, active, onRead, () => setOpen({ it, tone })) : undefined}
                className={cx("border-b border-dashed border-line pb-5 font-serif", onRead && "lg:cursor-pointer",
                  active === it.id && "lg:-mx-3 lg:rounded-lg lg:bg-[var(--tone-bg)]/50 lg:px-3")}>
                <Markdown className="!text-[1.1rem] !leading-[1.7]">{it.text}</Markdown>
                <div className="mt-2 flex flex-wrap items-center gap-x-3 font-sans text-[11.5px] text-muted">
                  <Relevance score={it.score} />
                  {it.page && <span>Pág. {it.page}</span>}
                  {it.number && <span>§ {it.number}</span>}
                </div>
              </blockquote>
            );
          }
          return (
            <motion.button
              key={it.id}
              layoutId={`thought-${it.id}`}
              data-item={it.id}
              onClick={() => pick(it.id, active, onRead, () => setOpen({ it, tone }))}
              initial={{ opacity: 0, y: 14, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              whileHover={{ y: -4 }}
              whileTap={{ scale: 0.985 }}
              transition={{ delay: Math.min(i * 0.04, 0.5), type: "spring", bounce: 0.2, duration: 0.55 }}
              style={{ ...toneVars(tone), borderRadius: 22 }}
              className={cx(cardBase, "block w-full p-5", mode === "cards" && "mb-6 break-inside-avoid", active === it.id && "lg:ring-2 lg:ring-[var(--tone)]")}
            >
              <Glow />
              <span className="pointer-events-none absolute top-1 right-4 font-serif text-6xl leading-none text-[var(--tone)] opacity-15 select-none">”</span>
              <div className="relative line-clamp-[10] text-[0.95rem]"><Markdown>{it.text}</Markdown></div>
              <div className="relative mt-3 flex items-center gap-2">
                <Relevance score={it.score} />
                <span className="ml-auto text-[11px] text-muted">{it.page ? `Pág. ${it.page}` : ""}</span>
              </div>
            </motion.button>
          );
        })}
      </div>
      {footer}
      <AnimatePresence>
        {open && (
          <Lightbox layoutId={`thought-${open.it.id}`} tone={open.tone} zoom={zoom} onClose={() => setOpen(null)}>
            <div className="space-y-5">
              <div className="text-[12px] font-semibold tracking-[0.12em] text-[var(--tone)] uppercase">
                Léxico de Ortopensatas
              </div>
              <div className="font-serif leading-relaxed text-ink"><Markdown className="!text-[1.45rem] !leading-[1.65]">{open.it.text}</Markdown></div>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-dashed border-[var(--tone-bd)] pt-3 text-[13px] text-muted">
                {open.it.title && <span>{open.it.title}</span>}
                {open.it.page && <span>Pág. {open.it.page}</span>}
                {open.it.number && <span>§ {open.it.number}</span>}
                <Relevance score={open.it.score} />
                <Origin by={open.it.by} />
              </div>
            </div>
          </Lightbox>
        )}
      </AnimatePresence>
    </>
  );
}
