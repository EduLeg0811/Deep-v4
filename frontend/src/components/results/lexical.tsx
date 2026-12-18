import { AnimatePresence, motion } from "motion/react";
import { BarChart3, ChevronDown } from "lucide-react";
import { useState } from "react";
import { CorpusText } from "../../lib/text";
import { sourceTone, toneVars } from "../../lib/tones";
import type { LexicalItem, LexicalSource, ResearchResult } from "../../lib/types";
import { cx, MetaLine, Pill, ToneCard } from "../ui";
import { useViewMode } from "../../lib/viewMode";
import { useReveal } from "../ShowMore";
import { ResultsLayout } from "../ViewMode";
import { metaParts, Skeleton } from "./shared";
import { PanoramaMatrix, type PanoColumn } from "./PanoramaMatrix";
import { ContinuityBadge, UnitContextLines } from "./unit";

export function Panorama({ sources, zero = [], onPick, title = "Panorama por obra", unit = "parágrafos", footer, icon }: {
  /** `field`: parágrafos das outras formas do campo semântico na obra (somadas as formas), em barra esmaecida. */
  sources: (Pick<LexicalSource, "indexId" | "label" | "total"> & { field?: number })[];
  /** Obras selecionadas sem ocorrência: entram no fim, com 0. */
  zero?: { indexId: string; label: string }[];
  onPick?: (id: string) => void;
  title?: string;
  /** O que se conta: «parágrafos» (léxica) ou «trechos» (semântica). */
  unit?: string;
  footer?: React.ReactNode;
  /** No lugar do ícone de barras: a marca da órbita (termo, família, sinônimos, sentido). */
  icon?: React.ReactNode;
}) {
  const max = Math.max(1, ...sources.map((s) => Math.max(s.total, s.field ?? 0)));
  const total = sources.reduce((a, s) => a + s.total, 0);
  const fieldTotal = sources.reduce((a, s) => a + (s.field ?? 0), 0);
  const mode = useViewMode();
  const [showZero, setShowZero] = useState(false);
  const n = sources.length + zero.length;
  const zeroToggle = zero.length > 0 && (
    <button
      type="button"
      onClick={() => setShowZero((v) => !v)}
      aria-expanded={showZero}
      className="mt-2 inline-flex items-center gap-1 rounded-lg px-1.5 py-1 text-[12px] text-muted transition hover:bg-paper hover:text-ink-soft"
    >
      <ChevronDown size={13} className={cx("transition-transform", showZero && "rotate-180")} />
      <span>{zero.length} {zero.length === 1 ? "obra sem resultados" : "obras sem resultados"}</span>
    </button>
  );
  return (
    <ToneCard tone="sky" title={title} icon={icon ?? <BarChart3 size={14} />} audit="panorama"
      aside={<span className="text-xs text-muted">{total} {unit} · {zero.length ? `${sources.length} de ${n} obras selecionadas` : `${n} obras`}</span>}>
      {mode === "text" ? (
        <>
          <ul className="font-serif text-[1.02rem] leading-[var(--prose-lh,1.7)] text-ink-soft">
            {sources.map((s) => (
              <li key={s.indexId} className="flex items-baseline gap-2">
                <button onClick={() => onPick?.(s.indexId)} className="text-left hover:text-clay">{s.label}</button>
                <span className="min-w-6 flex-1 border-b border-dotted border-line" />
                <span className="tabular-nums">
                  <b>{s.total}</b>
                  <span className="ml-1.5 font-sans text-[11.5px] text-muted">{Math.round((s.total / Math.max(1, total)) * 100)}%</span>
                  {!!s.field && <span className="ml-1.5 font-sans text-[11.5px] text-muted">· {s.field} na léxica expandida</span>}
                </span>
              </li>
            ))}
            {showZero && zero.map((z) => (
              <li key={z.indexId} className="flex items-baseline gap-2 text-muted">
                <span>{z.label}</span>
                <span className="min-w-6 flex-1 border-b border-dotted border-line" />
                <span className="tabular-nums">0</span>
              </li>
            ))}
          </ul>
          {zeroToggle}
        </>
      ) : (
      <div className="space-y-1.5">
        {sources.map((s, i) => (
          <button
            key={s.indexId}
            onClick={() => onPick?.(s.indexId)}
            style={toneVars(sourceTone(i))}
            className={cx("group grid w-full items-center gap-3 rounded-lg px-1.5 py-1 text-left hover:bg-paper",
              "grid-cols-[minmax(0,15rem)_1fr_3.5rem]")}
          >
            <span className="truncate text-[13px] text-ink-soft">{s.label}</span>
            <span className="space-y-1">
              <span className="block h-2.5 overflow-hidden rounded-full bg-[var(--tone-bg)]">
                <motion.span
                  className="block h-full rounded-full bg-[var(--tone)] opacity-75"
                  initial={{ width: 0 }}
                  animate={{ width: `${(s.total / max) * 100}%` }}
                  transition={{ duration: 0.7, delay: i * 0.03, ease: "easeOut" }}
                />
              </span>
              {/* abaixo, a léxica expandida: as outras formas do campo semântico, na mesma cor, esmaecida */}
              {fieldTotal > 0 && (
                <span className="block h-1.5 overflow-hidden rounded-full bg-[var(--tone-bg)]">
                  <motion.span
                    className="block h-full rounded-full bg-[var(--tone)] opacity-30"
                    initial={{ width: 0 }}
                    animate={{ width: `${((s.field ?? 0) / max) * 100}%` }}
                    transition={{ duration: 0.7, delay: i * 0.03 + 0.2, ease: "easeOut" }}
                  />
                </span>
              )}
            </span>
            <span className="text-right text-[13px] leading-tight tabular-nums">
              <b className="text-[var(--tone)]">{s.total}</b>
              {fieldTotal > 0 && <span className="block text-[11px] text-muted">{s.field ?? 0}</span>}
            </span>
          </button>
        ))}
        {zeroToggle}
        {showZero && zero.map((z) => (
          <div key={z.indexId} title={`Nenhum ${unit === "parágrafos" ? "parágrafo com o termo" : "trecho"} nesta obra`}
            className="grid w-full grid-cols-[minmax(0,15rem)_1fr_3.5rem] items-center gap-3 px-1.5 py-1">
            <span className="truncate text-[13px] text-muted">{z.label}</span>
            <span className="h-2.5 rounded-full bg-line/50" />
            <span className="text-right text-[13px] tabular-nums text-muted">0</span>
          </div>
        ))}
      </div>
      )}
      {fieldTotal > 0 && (
        <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line pt-2 text-[11.5px] text-muted">
          <span className="inline-flex items-center gap-1.5"><span className="inline-block h-2 w-4 rounded-full bg-[var(--tone-sky-fg)] opacity-75" /> o termo e as variantes (Busca léxica)</span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-1.5 w-4 rounded-full bg-[var(--tone-sky-fg)] opacity-30" />
            léxica expandida: {fieldTotal.toLocaleString("pt-BR")} parágrafos das outras formas do campo semântico (somadas as formas)
          </span>
        </p>
      )}
      {footer}
    </ToneCard>
  );
}

// ---------------------------------------------------------------------------
/** A chave de um parágrafo da Busca léxica no painel lateral (obra e trecho). */
export const lexKey = (src: LexicalSource, it: LexicalItem) => `${src.indexId}|${it.id}`;

export function SourceBlock({ src, index, re, open, onToggle, anchor, active, onRead, extraItems, onLoadMore, loadingMore, exhaustedMore }: {
  src: LexicalSource; index: number; re: RegExp | null; open: boolean; onToggle: () => void;
  /** id do elemento (padrão: `src-<obra>`); os blocos da relação usam outro para não colidir. */
  anchor?: string;
  /** O parágrafo aberto no painel lateral (`lexKey`). */
  active?: string | null;
  /** Clique num parágrafo: abre-o no painel lateral, com os vizinhos (de novo no mesmo: fecha). */
  onRead?: (key: string | null) => void;
  /** Parágrafos adicionais carregados sob demanda (paginação real da Busca Corpus). */
  extraItems?: LexicalItem[];
  onLoadMore?: () => void;
  loadingMore?: boolean;
  exhaustedMore?: boolean;
}) {
  const tone = sourceTone(index);
  const isLO = src.code === "LO";
  const mode = useViewMode();
  const text = mode === "text", cards = mode === "cards";
  const allReserve = extraItems?.length ? [...(src.more ?? []), ...extraItems] : src.more;
  const { visible, footer } = useReveal(src.items, allReserve, src.total, onLoadMore ? {
    onLoadMore,
    loading: loadingMore,
    exhausted: exhaustedMore,
    step: Math.max(src.items.length, 10),
  } : undefined);
  const headings = visible.map((it) => {
    const arg = it.meta.find((m) => m.key === "argumento")?.value;
    return isLO ? "" : arg ? `${it.title} (${arg})` : it.title;
  });
  // o título só aparece quando muda (nos cards, em todos)
  const shows: boolean[] = [];
  let last = "";
  for (const h of headings) {
    shows.push(!!h && (cards || h !== last));
    if (h) last = h;
  }
  return (
    <section id={anchor ?? `src-${src.indexId}`} style={toneVars(tone)}
      className={cx("scroll-mt-20", !text && "overflow-hidden rounded-2xl border border-line bg-surface")}>
      <button onClick={onToggle}
        className={cx("flex w-full items-center gap-3 text-left",
          text ? "border-b border-dashed border-[var(--tone-bd)] px-0 py-2" : "px-5 py-3.5 hover:bg-paper/60")}>
        <span className="h-6 w-1.5 rounded-full bg-[var(--tone)] opacity-70" />
        <h3 className="font-serif text-[18px] font-semibold">{src.label}</h3>
        <Pill tone={tone}>{src.total} achados</Pill>
        {visible.length < src.total && <span className="text-xs text-muted">exibindo {visible.length}</span>}
        <ChevronDown size={16} className={cx("ml-auto text-muted transition-transform", open && "rotate-180")} />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25 }}
            className="overflow-hidden"
          >
            <div className={cx("lex-compact",
              text ? "pt-1 pb-2" : "border-t border-line px-5 pt-1 pb-4",
              cards && "grid gap-3 sm:grid-cols-2 xl:grid-cols-3 !pt-4")}>
              {visible.map((it, idx) => {
                const heading = headings[idx];
                const showHeading = shows[idx];
                const key = lexKey(src, it);
                const on = active === key;
                return (
                  <article key={it.id} data-item={onRead ? key : undefined}
                    onClick={onRead ? (e) => {
                      // selecionar texto (copiar um trecho) ou seguir um link não abre o painel
                      if (window.getSelection()?.toString().trim() || (e.target as HTMLElement).closest("a, button")) return;
                      onRead(on ? null : key);
                    } : undefined}
                    title={onRead ? "Abrir o parágrafo com os vizinhos no painel" : undefined}
                    className={cx(cards && "min-w-0 rounded-xl border border-[var(--tone-bd)] bg-paper/60 p-4",
                      onRead && "lg:cursor-pointer lg:rounded-lg lg:transition-colors lg:hover:bg-[var(--tone-bg)]/50",
                      onRead && !cards && "lg:-mx-2 lg:px-2",
                      on && "lg:bg-[var(--tone-bg)]/70")}
                    style={cards ? undefined : { paddingTop: "calc(0.6rem * max(var(--prose-pgap, 1), 0.5))" }}>
                    {showHeading && (
                      // novo capítulo/verbete: respiro (com mínimo) e um fio tracejado separando do bloco anterior
                      <h4
                        className={cx(
                          "mb-1 text-[13px] font-semibold tracking-wide text-[var(--tone)]",
                          idx > 0 && !cards && "border-t border-dashed border-line",
                        )}
                        style={idx > 0 && !cards ? {
                          marginTop: "calc(0.9rem * max(var(--prose-pgap, 1), 0.7))",
                          paddingTop: "calc(0.9rem * max(var(--prose-pgap, 1), 0.7))",
                        } : undefined}
                      >
                        {heading.replace(/\*+/g, "")}
                      </h4>
                    )}
                    <div className={cx(mode === "lines" && "border-l-2 border-[var(--tone-bd)] pl-4")}>
                      {(() => {
                        const hasLead = Boolean(it.leadText?.trim() && it.leadRow !== it.row);
                        const hasQ = Boolean(it.question?.trim());
                        return (
                          <>
                            {(hasLead || hasQ) && (
                              <UnitContextLines
                                context={{
                                  ...(hasLead ? { intro: { row: it.leadRow, text: it.leadText! } } : {}),
                                  ...(hasQ ? { question: { text: it.question! } } : {}),
                                }}
                                re={re}
                              />
                            )}
                            <ContinuityBadge
                              row={it.row}
                              contextRows={it.contextRows}
                              leadRow={it.leadRow}
                              hasLeadText={hasLead}
                              continuity={it.continuity}
                              dependency={it.dependency}
                              className="mb-1"
                            />
                          </>
                        );
                      })()}
                      <CorpusText text={it.text} re={re} leadClass={isLO ? "text-[var(--tone)]" : undefined} />
                      <MetaLine
                        parts={[
                          src.label,
                          isLO ? it.title : null,
                          ...metaParts(it.meta, ["argumento"]),
                          it.trimmed ? "recortado em torno do termo" : null,
                          it.score > 0 && it.score.toFixed(2) !== "0.00" ? `relevância ${it.score.toFixed(2)}` : null,
                        ]}
                      />
                    </div>
                  </article>
                );
              })}
            </div>
            <div className={text ? "" : "px-5 pb-4"}>{footer}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}


type Mark = "infl" | "fam" | "syn" | "sense";
/** A marca de cada órbita do card «Termos da pesquisa», no título do panorama da mesma camada. */
const orbMark = (m: Mark) => (
  <span aria-hidden className={cx("block size-2.5 rounded-full", {
    infl: "border-[1.5px] border-[var(--orb-infl)]",
    fam: "bg-[var(--orb-fam)]",
    syn: "border-[1.5px] border-dashed border-[var(--orb-syn)]",
    sense: "border-[1.5px] border-dotted border-[var(--orb-infl)]",
  }[m])} />
);

/** Visão geral: onde o termo está no corpus. O panorama da busca léxica por obra e, com a semântica, o dela (os
 *  trechos que a IA aprovou); só com a semântica, o dela e o total do termo literal. `zero`: as obras sem ocorrência. */
export function Panoramas({ r, lexSources, zero, running, onPick, withSemantic, empty }: {
  r: ResearchResult; lexSources: LexicalSource[]; zero: { indexId: string; label: string }[]; running: boolean;
  onPick: (id: string) => void;
  /** A semântica ao lado da léxica (na consulta de vários conceitos, não: ela é da frase inteira). */
  withSemantic: boolean;
  /** O aviso sem nenhuma ocorrência. */
  empty: string;
}) {
  // a semântica por obra: os trechos que a IA aprovou (a lista e a reserva)
  const semBy = new Map<string, { indexId: string; label: string; total: number }>();
  for (const it of [...(r.semantic?.items ?? []), ...(r.semantic?.more ?? [])]) {
    const cur = semBy.get(it.indexId) ?? { indexId: it.indexId, label: it.source, total: 0 };
    cur.total += 1;
    semBy.set(it.indexId, cur);
  }
  const semSources = [...semBy.values()].sort((a, b) => b.total - a.total || a.label.localeCompare(b.label));
  const semPanorama = semSources.length > 0 && (
    <ResultsLayout>
      <Panorama sources={semSources} unit="trechos" title="Panorama por obra · busca semântica" icon={orbMark("sense")}
        footer={r.lexical?.literal && (
          <p className="mt-3 border-t border-line pt-2 text-[12px] text-muted">
            Com o termo literal: <b className="text-ink-soft">{r.lexical.literal.totalFound.toLocaleString("pt-BR")} parágrafos</b>
            {r.lexical.literal.sources.length > 0 && <> em {r.lexical.literal.sources.length} obra{r.lexical.literal.sources.length === 1 ? "" : "s"}</>},
            lidos pela base canônica (sem lista, porque a busca é só semântica).
          </p>
        )} />
    </ResultsLayout>
  );
  if (r.lexical?.skipped) {
    return semPanorama || (running ? (
      <ToneCard tone="sky" title="Panorama por obra" icon={<BarChart3 size={14} />}><Skeleton lines={4} /></ToneCard>
    ) : (
      <p className="px-1 text-sm text-muted">
        {r.semantic?.error ?? "A busca semântica não trouxe trechos acima dos limiares."}
        {r.lexical.literal ? ` Com o termo literal: ${r.lexical.literal.totalFound.toLocaleString("pt-BR")} parágrafos.` : ""}
      </p>
    ));
  }
  // as outras camadas do campo semântico, cada uma no seu panorama (pesquisas anteriores à 1.4.134: as duas somadas)
  const field = withSemantic ? r.lexical?.field : undefined;
  const all = [...lexSources, ...zero];
  const layer = (by: Record<string, number> | undefined, title: string, mark: Mark) => {
    if (!by || !Object.keys(by).length) return null;
    const rows = all.filter((s) => by[s.indexId]).map((s) => ({ indexId: s.indexId, label: s.label, total: by[s.indexId] }))
      .sort((a, b) => b.total - a.total || a.label.localeCompare(b.label));
    return (
      <ResultsLayout key={title}>
        <Panorama sources={rows} zero={all.filter((s) => !by[s.indexId])} title={title} icon={orbMark(mark)}
          footer={<p className="mt-3 border-t border-line pt-2 text-[11.5px] text-muted">Somadas as formas: um parágrafo com duas conta duas vezes. Os parágrafos estão na aba Léxica expandida.</p>} />
      </ResultsLayout>
    );
  };
  const layers = field?.byLayer
    ? [layer(field.byLayer.familia, "Panorama por obra · família e derivações", "fam"), layer(field.byLayer.sinonimos, "Panorama por obra · sinônimos e equivalentes", "syn")]
    : [layer(field?.bySource, "Panorama por obra · família e equivalentes", "fam")];
  // 1.4.161: na consulta de um conceito, as camadas num gráfico só (uma coluna cada)
  if (withSemantic && lexSources.length + zero.length > 0) {
    const by = (xs: { indexId: string; total: number }[]) => Object.fromEntries(xs.map((x) => [x.indexId, x.total]));
    const cols: PanoColumn[] = [{ key: "infl", label: "Mesmo conceito", unit: "¶", by: by(lexSources) }];
    if (field?.byLayer) {
      if (Object.keys(field.byLayer.familia ?? {}).length) cols.push({ key: "fam", label: "Família e derivações", unit: "¶", by: field.byLayer.familia! });
      if (Object.keys(field.byLayer.sinonimos ?? {}).length) cols.push({ key: "syn", label: "Sinônimos", unit: "¶", by: field.byLayer.sinonimos! });
    } else if (Object.keys(field?.bySource ?? {}).length) {
      cols.push({ key: "fam", label: "Família e equivalentes", unit: "¶", by: field!.bySource! });
    }
    if (semSources.length) cols.push({ key: "sense", label: "Pelo sentido", unit: "trechos", by: by(semSources) });
    const obras = [...all, ...semSources.filter((x) => !all.some((s) => s.indexId === x.indexId))]
      .map((s) => ({ indexId: s.indexId, label: s.label }));
    if (cols.length > 1) {
      return <ResultsLayout><PanoramaMatrix columns={cols} obras={obras} onPick={onPick} /></ResultsLayout>;
    }
  }
  return lexSources.length + zero.length > 0 ? (
    <>
      <ResultsLayout>
        <Panorama sources={lexSources} zero={zero} onPick={onPick} icon={orbMark("infl")}
          title={withSemantic ? "Panorama por obra · termo e flexões" : "Panorama por obra"} />
      </ResultsLayout>
      {layers}
      {withSemantic && semPanorama}
    </>
  ) : running ? (
    <ToneCard tone="sky" title="Panorama por obra" icon={<BarChart3 size={14} />}><Skeleton lines={4} /></ToneCard>
  ) : (
    <p className="px-1 text-sm text-muted">{empty}</p>
  );
}
