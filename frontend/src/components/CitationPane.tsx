import { BookOpen, ChevronLeft, ChevronRight, Minus, Plus, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { citeNum, formatCitationText, useCitation } from "../lib/citations";
import { CorpusText, ecAllParagraphStyle, formatEcAllParagraph, InlineCorpus, plain } from "../lib/text";
import type { Citation, CorpusContext, UnitSpan } from "../lib/types";
import type { SemCitation } from "./results/semantic";
import { UnitContextText } from "./results/unit";
import { useFetch } from "../lib/useFetch";
import { ToneCard } from "./ui";

const N_KEY = "dr.citeContext1"; // preferência de entorno dos parágrafos de prosa
const N_MAX = 5; // o backend traz 5 de cada lado; o controle só recorta
const N_DEFAULT = 1;

// entorno sendo buscado: dois pedidos iguais ao mesmo tempo viram um. Pronta a resposta, sai daqui: cada abertura
// volta ao backend, que confere a revisão do corpus (trocar o N não busca de novo: o painel recorta o que já tem)
const pending = new Map<string, Promise<CorpusContext>>();

function loadN(): number {
  try {
    const raw = localStorage.getItem(N_KEY);
    const n = raw == null ? NaN : Number(raw);
    return Number.isInteger(n) && n >= 0 && n <= N_MAX ? n : N_DEFAULT;
  } catch {
    return N_DEFAULT;
  }
}

/** O entorno do trecho, lido na revisão do corpus em que ele foi lido: a do trecho ou, sem ela, `revision` (a da
 *  pesquisa, nos trechos das listas). Sem nenhuma das duas, o backend recusa. */
export function fetchContext(c: Citation, revision?: string | null): Promise<CorpusContext> {
  if (!c.indexId || c.row == null || c.row === "") return Promise.resolve({ available: false, reason: "sem posição no corpus" });
  const extra = (c.contextRows ?? []).filter((x) => String(x) !== String(c.row));
  const rev = c.corpusRevision ?? revision ?? null;
  const key = `${c.indexId}|${c.row}|${extra.join(",")}|${rev ?? ""}|${c.recordId ?? ""}`;
  let p = pending.get(key);
  if (!p) {
    p = api.corpusContext(c.indexId, c.row, extra, { revision: rev, recordId: c.recordId });
    const done = () => { pending.delete(key); };
    p.then(done, done);
    pending.set(key, p);
  }
  return p;
}

const fold = (s: string) => plain(s).replace(/\s+/g, " ").trim().toLowerCase();

export type ContextPara = NonNullable<CorpusContext["paragraphs"]>[number];

/** Seleciona a janela do entorno e mantém sempre os parágrafos unidos (`contextRows`), identificando quais entram
 *  como vizinhos unidos (ou enunciado de listagem) e quando há salto em relação ao anterior exibido. */
export function selectContextParagraphs(
  paras: ContextPara[],
  k: number,
  n: number,
  contextRows?: number[],
  leadRow?: number,
) {
  if (k < 0 || !paras[k]) return [];
  const citedRow = paras[k].paragraph;
  const joined = new Set((contextRows ?? []).filter((r) => r !== citedRow));
  const minIdx = Math.max(0, k - n);
  const maxIdx = k + n;
  const shown = paras.filter((p, i) => (i >= minIdx && i <= maxIdx) || joined.has(p.paragraph));
  return shown.map((p, i) => {
    const isJoined = joined.has(p.paragraph);
    const isLead = isJoined && leadRow === p.paragraph;
    return {
      ...p,
      newTitle: i > 0 && Boolean(p.title) && p.title !== shown[i - 1].title,
      gapFromPrev: i > 0 && p.paragraph - shown[i - 1].paragraph > 1,
      isJoined,
      isLead,
    };
  });
}

/** A marcação aberta (`*`, `**`, `***`) depois de `text`, para um pedaço do parágrafo começar como ele estava. */
function openMarks(text: string): string {
  let bold = false, italic = false;
  for (const m of text.matchAll(/\*{1,3}/g)) {
    if (m[0].length !== 1) bold = !bold;
    if (m[0].length !== 2) italic = !italic;
  }
  return bold && italic ? "***" : bold ? "**" : italic ? "*" : "";
}

/** O parágrafo dividido no recorte `span` (em code points, como o índice o conta): antes, o recorte e depois, cada
 *  pedaço com a marcação que vinha aberta. Null se o recorte não é o trecho (`excerpt`) ou se o parágrafo tem itens ou
 *  linhas (aí vale a marcação por pedaço do `CitedParagraph`). */
export function splitSpan(text: string, span: UnitSpan, excerpt: string,
  decorate: (part: string, offset: number) => string = (part) => part): [string, string, string] | null {
  if (text.includes(" | ") || text.includes("\n")) return null;
  const chars = Array.from(text);
  const [before, mid, after] = [chars.slice(0, span.start), chars.slice(span.start, span.end), chars.slice(span.end)]
    .map((x) => x.join(""));
  if (!mid.trim() || fold(mid) !== fold(excerpt)) return null;
  const m1 = openMarks(before), m2 = openMarks(before + mid);
  return [decorate(before, 0) + m1, m1 + decorate(mid, before.length) + m2, m2 + decorate(after, before.length + mid.length)];
}

/** O parágrafo citado; nos itens de lista (« | ») ou linhas que a IA citou só em parte, os pedaços citados marcados;
 *  com `span` (o trecho é parte do parágrafo), o recorte marcado. */
function CitedParagraph({ indexId, recordId, title, text, excerpt, re, span }: {
  indexId?: string; recordId?: string; title: string; text: string; excerpt: string; re?: RegExp | null; span?: UnitSpan;
}) {
  const paragraph = { indexId, recordId, title, text };
  const { epigraph, decorate } = ecAllParagraphStyle(paragraph);
  const cut = span ? splitSpan(text, span, excerpt, decorate) : null;
  if (cut) {
    return (
      <div className="prose-cons">
        <p>
          {epigraph && <><strong>{epigraph}.</strong>{" "}</>}
          <InlineCorpus text={cut[0]} re={re} />
          <span className="rounded-sm bg-[var(--tone-bg)] box-decoration-clone px-0.5" title="O trecho achado pela busca semântica">
            <InlineCorpus text={cut[1]} re={re} />
          </span>
          <InlineCorpus text={cut[2]} re={re} />
        </p>
      </div>
    );
  }
  const isList = text.includes(" | ");
  const parts = (isList ? text.split(" | ") : text.split("\n")).map((s) => s.trim()).filter(Boolean);
  const ex = fold(excerpt.replace(/\[…\]/g, " "));
  const hit = (p: string) => {
    const f = fold(p);
    return !!f && (ex.includes(f.slice(0, 60)) || f.includes(ex.slice(0, 60)));
  };
  const marks = parts.map(hit);
  const partial = parts.length > 1 && marks.some(Boolean) && !marks.every(Boolean);
  if (!partial) return <CorpusText text={formatEcAllParagraph(paragraph)} re={re} />;
  let cursor = 0;
  const shownParts: string[] = [];
  for (const p of parts) {
    const start = text.indexOf(p, cursor);
    cursor = start + p.length;
    const prefix = !shownParts.length && epigraph ? `**${epigraph}.** ` : "";
    shownParts.push(prefix + decorate(p, start));
  }
  return (
    <div className="space-y-[calc(0.25rem*var(--prose-pgap,1))]">
      {shownParts.map((p, i) => (
        <div key={i} className={marks[i] ? "rounded-md bg-[var(--tone-bg)] px-2 -mx-2" : undefined}>
          <CorpusText text={p} re={re} />
        </div>
      ))}
    </div>
  );
}

/** Painel «Citações do Corpus»: o trecho clicado numa marca [T#], com os parágrafos vizinhos na ordem da obra (em
 *  cinza). O N de vizinhos se ajusta na barra do painel; as setas passam às marcas anterior e seguinte do texto.
 *  Nas listas (Busca léxica, Busca semântica, Pensatas), o trecho clicado vem pronto (`item`), as setas seguem a lista
 *  (`attr`) e o termo vai destacado. */
export function CitationPane({ id, onPick, onClose, item, attr = "cite", re, title = "Citações do Corpus", verify, revision, showEcAllEpigraphs }: {
  id: string; onPick: (id: string) => void; onClose: () => void;
  /** O trecho já resolvido (sem marca [T#] na pesquisa). */
  item?: SemCitation;
  /** O atributo `data-*` que dá a ordem dos trechos na aba, para as setas. */
  attr?: "cite" | "item";
  /** O termo a destacar no parágrafo. */
  re?: RegExp | null;
  title?: string;
  showEcAllEpigraphs?: boolean;
  /** Conferir o texto guardado com o parágrafo ou com o bloco recuperado pela posição. */
  verify?: boolean;
  /** A revisão do corpus da pesquisa (`provenance.corpusFingerprint`): o entorno dos trechos que não trazem a sua. */
  revision?: string | null;
}) {
  const cited = useCitation(item ? null : id);
  const c = item ?? cited;
  const epigraphSource = showEcAllEpigraphs ? c?.indexId : undefined;
  const listKey = c?.leadRow != null && c.row != null && String(c.leadRow) !== String(c.row)
    ? `${id}|${c.indexId}|${c.row}` : null;
  const [proseN, setProseN] = useState(loadN);
  const [listWindow, setListWindow] = useState({ key: listKey, n: 0 });
  if (listWindow.key !== listKey) setListWindow({ key: listKey, n: 0 });
  const n = listKey === null ? proseN : listWindow.n;
  const changeN = (step: number) => {
    const adjust = (value: number) => Math.max(0, Math.min(N_MAX, value + step));
    if (listKey === null) setProseN(adjust);
    else setListWindow((view) => ({ ...view, n: adjust(view.n) }));
  };
  const closeRef = useRef<HTMLButtonElement>(null);
  const originRef = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (document.activeElement instanceof HTMLElement && document.activeElement !== closeRef.current) {
      originRef.current = document.activeElement;
    }
    closeRef.current?.focus({ preventScroll: true });
  }, []);
  const close = useCallback(() => {
    onClose();
    originRef.current?.focus({ preventScroll: true });
  }, [onClose]);
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && closeRef.current?.closest("section")?.contains(document.activeElement)) {
        event.preventDefault();
        close();
      }
    };
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [close]);
  useEffect(() => {
    try { localStorage.setItem(N_KEY, String(proseN)); } catch { /* armazenamento indisponível */ }
  }, [proseN]);
  const { data: ctx, error } = useFetch(
    c ? `${c.id}|${c.indexId}|${c.row}|${c.contextRows?.join(",") ?? ""}|${c.corpusRevision ?? revision ?? ""}` : null,
    () => fetchContext(c!, revision),
  );

  // as marcas na ordem em que aparecem no texto da aba (sem repetir)
  const order = () => [...new Set([...document.querySelectorAll<HTMLElement>(`[data-${attr}]`)].map((el) => el.dataset[attr]!))];
  const go = (step: number) => {
    const ids = order();
    const next = ids[ids.indexOf(id) + step];
    if (!next) return;
    onPick(next);
    document.querySelector(`[data-${attr}="${CSS.escape(next)}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  const ids = order();
  const at = ids.indexOf(id);

  // o parágrafo citado no meio da área visível do painel (com muitos vizinhos, ele ficaria abaixo da dobra)
  const citedRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = citedRef.current;
    let box = el?.parentElement ?? null;
    while (box && !/(auto|scroll)/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
    if (!el || !box) return;
    const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop;
    box.scrollTo({ top: Math.max(0, top - Math.max(0, (box.clientHeight - el.offsetHeight) / 2)), behavior: "smooth" });
  }, [ctx, n, id]);

  const paras = ctx?.paragraphs ?? [];
  const found = paras.findIndex((p) => p.cited);
  // um pedaço do começo, sem as primeiras letras (o corte de um pedaço de parágrafo longo pode partir uma marcação)
  const head = c ? fold(c.text.replace(/\[…\]/g, " ")).slice(8, 48) : "";
  const saved = !!(c?.researchId || c?.excerptHash || c?.corpusRevision);
  const preserved = c ? fold(c.text.replace(/\[…\]/g, " ")) : "";
  const current = found >= 0 ? fold(paras[found].text) : "";
  const joinedCurrent = found >= 0 && c?.contextRows?.length
    ? fold(paras.filter((p) => c.contextRows!.includes(p.paragraph)).map((p) => p.text).join(" "))
    : current;
  const trimmedSaved = Boolean(c?.trimmed || c?.text.includes("[…]"));
  const hasCluster = Boolean(c?.contextRows && c.contextRows.length > 1);
  const savedMatches = !preserved
    || (trimmedSaved && !!head && (joinedCurrent.includes(head) || current.includes(head)))
    || (hasCluster && (joinedCurrent.includes(preserved) || preserved.includes(current)))
    || current.includes(preserved)
    || (!!current && preserved.includes(current));
  const verifiedText = item?.layer === "L2" ? joinedCurrent : current;
  const mismatch = found >= 0 && (saved ? !savedMatches
    : !!verify && !!head && !verifiedText.includes(head));
  const k = mismatch ? -1 : found;
  const shown = selectContextParagraphs(paras, k, n, c?.contextRows, c?.leadRow);
  const loc = c ? [c.page && `Pág. ${c.page}`, c.number && `Nº ${c.number}`].filter(Boolean).join(" · ") : "";
  const iconBtn = "rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent";

  return (
    <ToneCard tone="amber" fixedTone icon={<BookOpen size={14} />} title={title}
      aside={
        <span className="flex items-center gap-1">
          <span className="mr-1 inline-flex items-center gap-0.5 rounded-md border border-line px-1 text-[11.5px] text-muted"
            title="Parágrafos vizinhos mostrados antes e depois do trecho, na ordem da obra">
            <button type="button" className={iconBtn} onClick={() => changeN(-1)} disabled={n <= 0}
              aria-label="Menos parágrafos vizinhos"><Minus size={12} /></button>
            <span className="min-w-[4.2em] text-center tabular-nums">entorno {n}</span>
            <button type="button" className={iconBtn} onClick={() => changeN(1)} disabled={n >= N_MAX}
              aria-label="Mais parágrafos vizinhos"><Plus size={12} /></button>
          </span>
          <button type="button" className={iconBtn} onClick={() => go(-1)} disabled={at <= 0} aria-label="Trecho anterior"
            title={attr === "item" ? "Parágrafo anterior da lista" : "Citação anterior no texto"}><ChevronLeft size={14} /></button>
          <button type="button" className={iconBtn} onClick={() => go(1)} disabled={at < 0 || at >= ids.length - 1}
            aria-label="Próximo trecho" title={attr === "item" ? "Próximo parágrafo da lista" : "Próxima citação no texto"}><ChevronRight size={14} /></button>
          <button ref={closeRef} type="button" className={iconBtn} onClick={close} aria-label="Fechar o painel"><X size={14} /></button>
        </span>
      }>
      {!c ? <p className="text-sm text-muted">{attr === "item" ? "Parágrafo" : `Trecho ${citeNum(id)}`} não encontrado nesta pesquisa.</p> : (
        <>
          <div className="mb-3 flex items-start gap-2 border-b border-line/60 pb-3">
            {!item && <span className="mt-0.5 rounded-md bg-[var(--tone-indigo-bg)] px-1.5 text-[11px] font-semibold text-[var(--tone-indigo-fg)]">{citeNum(id)}</span>}
            <div className="min-w-0 flex-1 text-[12px] leading-snug text-muted">
              <div className="mb-0.5 font-serif text-[15px] font-semibold leading-snug text-ink">{c.source}</div>
              {c.title && <div>{c.title}</div>}
              {loc && <div>{loc}</div>}
              {c.complemento && <div title="Seções lidas em outra base; a posição e o entorno são os do trecho na obra">
                Texto completado pela {c.complemento}</div>}
            </div>
          </div>

          {error && <p className="mb-2 text-xs text-muted">Entorno indisponível: {error}</p>}
          {!ctx && !error && <p className="mb-2 text-xs text-muted">Buscando os parágrafos vizinhos…</p>}
          {ctx && !ctx.available && <p className="mb-2 text-xs text-muted">Entorno indisponível para este trecho ({ctx.reason}).</p>}
          {mismatch && <p className="mb-2 text-xs text-muted">A posição atual na obra diverge do trecho salvo. A evidência da pesquisa aparece abaixo.</p>}

          {shown.length ? (
            // rolagem própria: a barra do painel (entorno, setas) fica sempre à vista
            <div className="-mr-3 overflow-y-auto overscroll-contain pr-3" style={{ maxHeight: "calc(100vh - 18rem)" }}>
              <ol className="flex flex-col gap-[calc(0.75rem*var(--prose-pgap,1))]">
                {shown.map((p) => (
                    <li key={p.paragraph}>
                      {p.gapFromPrev && (
                        <div className="mb-2 flex items-center gap-2 text-[11px] text-muted italic">
                          <span className="h-px flex-1 bg-line/70" /> itens intermediários não citados <span className="h-px flex-1 bg-line/70" />
                        </div>
                      )}
                      {p.newTitle && (
                        <div className="mb-2 flex items-center gap-2 text-[11px] text-muted">
                          <span className="h-px flex-1 bg-line" /> {p.title} <span className="h-px flex-1 bg-line" />
                        </div>
                      )}
                      {p.cited ? (
                        <div ref={citedRef} className="rounded-r-lg border-l-2 border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)]/60 py-1.5 pr-2 pl-3">
                          <CitedParagraph {...p} indexId={epigraphSource} recordId={p.recordId ?? c.recordId} excerpt={c.text} re={re} span={item?.span} />
                        </div>
                      ) : p.isJoined ? (
                        <div className="rounded-r-lg border-l-2 border-line bg-surface py-1.5 pr-2 pl-3 text-ink">
                          <div className="mb-1 flex items-center gap-1.5 text-[10.5px] font-medium">
                            <span>
                              {p.isLead ? "Enunciado unido ao trecho" : "Vizinho unido ao trecho"}
                            </span>
                            <span className="text-muted">§ {p.paragraph}</span>
                          </div>
                          <CorpusText text={formatEcAllParagraph({ ...p, indexId: epigraphSource })} re={re} />
                        </div>
                      ) : (
                        <div className="cite-ctx pl-3"><CorpusText text={formatEcAllParagraph({ ...p, indexId: epigraphSource })} /></div>
                      )}
                    </li>
                ))}
              </ol>
              <UnitContextText context={item?.unitContext} shownRows={shown.map((p) => p.paragraph)} re={re} />
            </div>
          ) : (ctx || error) && (
            // sem entorno: o trecho como a pesquisa o guardou
            <>
              <div className="rounded-r-lg border-l-2 border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)]/60 py-1.5 pr-2 pl-3">
                <CorpusText text={formatCitationText({ ...c, indexId: epigraphSource }, !item?.span?.start) + (c.trimmed ? (c.text.includes(" | ") ? " | […]" : "\n[…]") : "")} re={re} />
              </div>
              <UnitContextText context={item?.unitContext} shownRows={[]} re={re} />
            </>
          )}
        </>
      )}
    </ToneCard>
  );
}
