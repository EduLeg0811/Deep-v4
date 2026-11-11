import { BookOpen, ChevronLeft, ChevronRight, Minus, Plus, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { citeNum, useCitation } from "../lib/citations";
import { CorpusText, plain } from "../lib/text";
import type { Citation, CorpusContext } from "../lib/types";
import { useFetch } from "../lib/useFetch";
import { ToneCard } from "./ui";

const N_KEY = "dr.citeContext1"; // chave nova: o padrão passou a 1 e vale também para quem já mexeu no controle
const N_MAX = 5; // o backend traz 5 de cada lado; o controle só recorta
const N_DEFAULT = 1;

// entorno já buscado (obra|parágrafo): reabrir um trecho ou trocar o N não volta ao servidor
const cache = new Map<string, Promise<CorpusContext>>();

function loadN(): number {
  try {
    const raw = localStorage.getItem(N_KEY);
    const n = raw == null ? NaN : Number(raw);
    return Number.isInteger(n) && n >= 0 && n <= N_MAX ? n : N_DEFAULT;
  } catch {
    return N_DEFAULT;
  }
}

function fetchContext(c: Citation): Promise<CorpusContext> {
  if (!c.indexId || c.row == null || c.row === "") return Promise.resolve({ available: false, reason: "sem posição no corpus" });
  const key = `${c.indexId}|${c.row}`;
  let p = cache.get(key);
  if (!p) {
    p = api.corpusContext(c.indexId, c.row);
    p.catch(() => cache.delete(key));
    cache.set(key, p);
  }
  return p;
}

const fold = (s: string) => plain(s).replace(/\s+/g, " ").trim().toLowerCase();

/** O parágrafo citado; nos itens de lista (« | ») ou linhas que a IA citou só em parte, os pedaços citados marcados. */
function CitedParagraph({ text, excerpt, re }: { text: string; excerpt: string; re?: RegExp | null }) {
  const isList = text.includes(" | ");
  const parts = (isList ? text.split(" | ") : text.split("\n")).map((s) => s.trim()).filter(Boolean);
  const ex = fold(excerpt.replace(/\[…\]/g, " "));
  const hit = (p: string) => {
    const f = fold(p);
    return !!f && (ex.includes(f.slice(0, 60)) || f.includes(ex.slice(0, 60)));
  };
  const marks = parts.map(hit);
  const partial = parts.length > 1 && marks.some(Boolean) && !marks.every(Boolean);
  if (!partial) return <CorpusText text={text} re={re} />;
  return (
    <div className="space-y-1">
      {parts.map((p, i) => (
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
export function CitationPane({ id, onPick, onClose, item, attr = "cite", re, title = "Citações do Corpus", verify }: {
  id: string; onPick: (id: string) => void; onClose: () => void;
  /** O trecho já resolvido (sem marca [T#] na pesquisa). */
  item?: Citation;
  /** O atributo `data-*` que dá a ordem dos trechos na aba, para as setas. */
  attr?: "cite" | "item";
  /** O termo a destacar no parágrafo. */
  re?: RegExp | null;
  title?: string;
  /** Conferir o texto: o parágrafo da posição precisa conter o trecho (a busca semântica guarda o nº do parágrafo à
   *  parte do texto); se não contiver, o painel mostra só o trecho, sem um entorno errado. */
  verify?: boolean;
}) {
  const cited = useCitation(item ? null : id);
  const c = item ?? cited;
  const [n, setN] = useState(loadN);
  useEffect(() => {
    try { localStorage.setItem(N_KEY, String(n)); } catch { /* armazenamento indisponível */ }
  }, [n]);
  const { data: ctx, error } = useFetch(c ? `${c.id}|${c.indexId}|${c.row}` : null, () => fetchContext(c!));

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
  const mismatch = !!verify && found >= 0 && !!head && !fold(paras[found].text).includes(head);
  const k = mismatch ? -1 : found;
  const shown = k < 0 ? [] : paras.slice(Math.max(0, k - n), k + n + 1);
  const loc = c ? [c.page && `Pág. ${c.page}`, c.number && `Nº ${c.number}`].filter(Boolean).join(" · ") : "";
  const iconBtn = "rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent";

  return (
    <ToneCard tone="amber" fixedTone icon={<BookOpen size={14} />} title={title}
      aside={
        <span className="flex items-center gap-1">
          <span className="mr-1 inline-flex items-center gap-0.5 rounded-md border border-line px-1 text-[11.5px] text-muted"
            title="Parágrafos vizinhos mostrados antes e depois do trecho, na ordem da obra">
            <button type="button" className={iconBtn} onClick={() => setN((v) => Math.max(0, v - 1))} disabled={n <= 0}
              aria-label="Menos parágrafos vizinhos"><Minus size={12} /></button>
            <span className="min-w-[4.2em] text-center tabular-nums">entorno {n}</span>
            <button type="button" className={iconBtn} onClick={() => setN((v) => Math.min(N_MAX, v + 1))} disabled={n >= N_MAX}
              aria-label="Mais parágrafos vizinhos"><Plus size={12} /></button>
          </span>
          <button type="button" className={iconBtn} onClick={() => go(-1)} disabled={at <= 0} aria-label="Trecho anterior"
            title={attr === "item" ? "Parágrafo anterior da lista" : "Citação anterior no texto"}><ChevronLeft size={14} /></button>
          <button type="button" className={iconBtn} onClick={() => go(1)} disabled={at < 0 || at >= ids.length - 1}
            aria-label="Próximo trecho" title={attr === "item" ? "Próximo parágrafo da lista" : "Próxima citação no texto"}><ChevronRight size={14} /></button>
          <button type="button" className={iconBtn} onClick={onClose} aria-label="Fechar o painel"><X size={14} /></button>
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
            </div>
          </div>

          {error && <p className="mb-2 text-xs text-muted">Entorno indisponível: {error}</p>}
          {!ctx && !error && <p className="mb-2 text-xs text-muted">Buscando os parágrafos vizinhos…</p>}
          {ctx && !ctx.available && <p className="mb-2 text-xs text-muted">Entorno indisponível para este trecho ({ctx.reason}).</p>}
          {mismatch && <p className="mb-2 text-xs text-muted">Entorno indisponível para este trecho (a posição na obra não conferiu com o texto).</p>}

          {shown.length ? (
            // rolagem própria: a barra do painel (entorno, setas) fica sempre à vista
            <ol className="-mr-3 space-y-3 overflow-y-auto overscroll-contain pr-3" style={{ maxHeight: "calc(100vh - 18rem)" }}>
              {shown.map((p, i) => {
                // o título muda entre parágrafos vizinhos (outro verbete, outra ortopensata): uma linha o separa
                const newTitle = i > 0 && p.title && p.title !== shown[i - 1].title;
                return (
                  <li key={p.paragraph}>
                    {newTitle && (
                      <div className="mb-2 flex items-center gap-2 text-[11px] text-muted">
                        <span className="h-px flex-1 bg-line" /> {p.title} <span className="h-px flex-1 bg-line" />
                      </div>
                    )}
                    {p.cited ? (
                      <div ref={citedRef} className="border-l-2 border-[var(--tone-indigo-bd)] pl-3">
                        <CitedParagraph text={p.text} excerpt={c.text} re={re} />
                      </div>
                    ) : (
                      <div className="cite-ctx pl-3"><CorpusText text={p.text} /></div>
                    )}
                  </li>
                );
              })}
            </ol>
          ) : (ctx || error) && (
            // sem entorno: o trecho como a pesquisa o guardou
            <div className="border-l-2 border-[var(--tone-indigo-bd)] pl-3">
              <CorpusText text={c.text + (c.trimmed ? (c.text.includes(" | ") ? " | […]" : "\n[…]") : "")} re={re} />
            </div>
          )}
        </>
      )}
    </ToneCard>
  );
}
