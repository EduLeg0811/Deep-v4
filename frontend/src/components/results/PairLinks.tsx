import { BookMarked, Search, Share2 } from "lucide-react";
import { useMemo, useState } from "react";
import { fold, fmt } from "../../lib/text";
import type { ExpandConcept, RelationResult } from "../../lib/types";
import { ReadingPane, type ReadSpec } from "../ConceptPanel";
import { SidePanelLayout } from "../SidePanel";
import { cx, Segmented, ToneCard } from "../ui";
import { BridgeMap } from "./BridgeMap";
import { Skeleton } from "./shared";

/** Força mínima da ligação com cada conceito (vezes acima do acaso): abaixo dela entram palavras gerais («técnica»). */
const MIN_LIFT = 3;
const MAX_TERMS = 60;
/** De início; «mostrar todos» libera o resto. */
const FIRST = 20;
/** Um termo pende para um conceito quando a ligação com ele é ao menos 1,5 vez a ligação com o outro… */
const LEAN = 1.5;
/** …e a diferença entre as proporções passa no teste de duas proporções com 95% de confiança: com 3 parágrafos de
 *  cada lado, a razão sai 2× só porque um conceito tem metade dos parágrafos do outro, e isso não é diferença. */
const Z_CLEAR = 1.96;

/** `total`: os parágrafos do conceito em que o mapa de relações procurou (a base das porcentagens). */
export type Common = { term: string; display: string; score: number; each: { part: string; together: number; lift: number; total: number }[] };

/** Os termos que andam com todos os conceitos (mapas de relações do Thesaurus), pela ligação mais fraca. */
export function commonTerms(concepts: ExpandConcept[]): Common[] {
  const known = concepts.filter((c) => c.relations?.related.length);
  if (known.length < 2) return [];
  const maps = known.map((c) => new Map(c.relations!.related.map((r) => [r.term, r])));
  const own = new Set(known.map((c) => c.head));
  const out: Common[] = [];
  for (const r of known[0].relations!.related) {
    const rows = maps.map((m) => m.get(r.term));
    if (own.has(r.term) || rows.some((x) => !x || x.lift < MIN_LIFT)) continue;
    out.push({
      term: r.term, display: r.display, score: Math.min(...rows.map((x) => x!.score)),
      each: rows.map((x, i) => ({ part: known[i].term, together: x!.together, lift: x!.lift, total: known[i].relations!.paragraphs })),
    });
  }
  return out.sort((a, b) => b.score - a.score).slice(0, MAX_TERMS);
}

/** Teste de duas proporções: a diferença entre `a` e `b` (parágrafos com o termo / parágrafos do conceito) é clara? */
export function clearDiff(a: { together: number; total: number }, b: { together: number; total: number }): boolean {
  if (!a.total || !b.total) return false;
  const p = (a.together + b.together) / (a.total + b.total);
  const se = Math.sqrt(p * (1 - p) * (1 / a.total + 1 / b.total));
  return se > 0 && Math.abs(a.together / a.total - b.together / b.total) / se >= Z_CLEAR;
}

/** O conceito para o qual o termo pende (índice), ou -1 quando não há diferença clara. Sem o total de parágrafos
 *  (pesquisas antigas), vale só a razão entre as ligações. */
export function leanOf(c: Common): number {
  const lifts = c.each.map((e) => e.lift);
  const hi = lifts.indexOf(Math.max(...lifts)), lo = lifts.indexOf(Math.min(...lifts));
  if (lifts[hi] < LEAN * lifts[lo]) return -1;
  if (c.each.some((e) => !e.total)) return hi;
  return clearDiff(c.each[hi], c.each[lo]) ? hi : -1;
}

/** As formas em uso de um conceito (as que a pesquisa buscou), para achar os parágrafos com ele. */
export function formsOf(c: ExpandConcept): string[] {
  const on = c.layers.flatMap((l) => l.forms).filter((f) => f.on).map((f) => f.form);
  return on.length ? [...new Set(on)] : [c.head];
}

/** As pontes que a tabela mostra: o filtro («todos», «pri», «eq» ou o índice do conceito para o qual pendem) e a
 *  ordem (pela força, com as prioritárias à frente, ou de A a Z). */
export function pickBridges(all: Common[], filter: string, order: "forca" | "az", isPri: (c: Common) => boolean): Common[] {
  return all
    .filter((c) => filter === "todos" || (filter === "pri" ? isPri(c) : filter === "eq" ? leanOf(c) === -1 : leanOf(c) === Number(filter)))
    .sort((a, b) => order === "az" ? a.display.localeCompare(b.display, "pt-BR") : Number(isPri(b)) - Number(isPri(a)) || b.score - a.score);
}


/** Pontes em gráfico (dois conceitos) ou em tabela: a última escolha fica guardada neste navegador. */
const VIEW_KEY = "dr.bridgeView";
type BridgeView = "mapa" | "lista";
function storedView(): BridgeView {
  try { return localStorage.getItem(VIEW_KEY) === "lista" ? "lista" : "mapa"; } catch { return "mapa"; }
}

/** Interrelações de uma pesquisa só da relação: os verbetes sobre o par e as pontes entre os conceitos. */
export function PairLinks({ parts, relation, concepts, running, onResearch, priorities = [], why, sources }: {
  parts: string[];
  /** Os vizinhos que o orquestrador mandou considerar primeiro: vêm à frente, em destaque. */
  priorities?: string[];
  /** Por que o diretor os escolheu. */
  why?: string;
  relation?: RelationResult;
  concepts: ExpandConcept[];
  running: boolean;
  onResearch?: (term: string) => void;
  /** As obras da pesquisa, para o painel de leitura. */
  sources: string[];
}) {
  const pair = relation?.pairVerbetes ?? [];
  const pri = useMemo(() => new Set(priorities.map(fold)), [priorities]);
  const isPri = (c: Common) => pri.has(fold(c.display)) || pri.has(c.term);
  const known = concepts.filter((c) => c.relations?.related.length);
  const all = useMemo(() => commonTerms(concepts), [concepts]);
  const names = parts.join(" e ");
  const [filter, setFilter] = useState("todos");
  const [order, setOrder] = useState<"forca" | "az">("forca");
  const [more, setMore] = useState(false);
  const [reading, setReading] = useState<{ spec: ReadSpec; c: Common } | null>(null);
  const [view, setViewState] = useState<BridgeView>(storedView);
  const setView = (v: BridgeView) => {
    setViewState(v);
    try { localStorage.setItem(VIEW_KEY, v); } catch { /* sem armazenamento */ }
  };

  const two = known.length === 2;
  const asMap = two && view === "mapa";  // com mais de dois conceitos, só a tabela
  const filters = [
    { value: "todos", label: "todos" },
    ...(all.some(isPri) ? [{ value: "pri", label: "prioritários" }] : []),
    ...(two ? [
      { value: "0", label: `pendem a ${known[0].term}` },
      { value: "eq", label: "sem diferença clara" },
      { value: "1", label: `pendem a ${known[1].term}` },
    ] : []),
  ];
  const shown = pickBridges(all, filter, order, isPri);
  const list = more ? shown : shown.slice(0, FIRST);
  const max = known.map((_, i) => Math.max(1, ...all.map((c) => c.each[i].together)));

  const read = (c: Common) => {
    if (reading?.c.term === c.term) { setReading(null); return; }
    const [a, b, ...rest] = known;
    setReading({
      c,
      spec: {
        id: `ponte|${c.term}`, title: `${c.display} com ${names}`,
        // o primeiro conceito na busca; o outro e o termo, conferidos em cada parágrafo
        forms: formsOf(a), withForms: formsOf(b), alsoForms: rest.length ? [c.term, ...rest.flatMap(formsOf)] : [c.term],
      },
    });
  };

  const pane = reading && (
    <ReadingPane spec={reading.spec} sources={sources}
      footer={onResearch && (
        <button onClick={() => onResearch(reading.c.display)}
          className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-[var(--tone-bd)] bg-surface px-2.5 py-1 text-[12.5px] text-[var(--tone)] hover:bg-[var(--tone-bg)]">
          <Search size={12} />Pesquisar «{reading.c.display}»
        </button>
      )} />
  );

  return (
    <SidePanelLayout storageKey="dr.pairReadWidth" label="painel de leitura" panel={pane}>
    <div className="space-y-4">
      <ToneCard tone="amber" title="Verbetes sobre o par" icon={<BookMarked size={14} />} audit="pair:verbetes"
        aside={pair.length ? <span className="text-xs text-muted">Enciclopédia da Conscienciologia</span> : undefined}>
        {pair.length ? (
          <ul className="space-y-1 text-[13.5px]">
            {pair.map((v) => (
              <li key={v.title}>
                {v.link ? <a href={v.link} target="_blank" rel="noreferrer" className="text-[var(--tone)] hover:underline">{v.title}</a>
                  : <span className="text-ink-soft">{v.title}</span>}
              </li>
            ))}
          </ul>
        ) : running && !relation?.done ? <Skeleton lines={2} /> : (
          <p className="text-sm text-muted">Nenhum verbete da Enciclopédia (entre as obras selecionadas) tem no título {names}.</p>
        )}
      </ToneCard>
      <ToneCard tone="amber" title={`Pontes entre ${names}`} icon={<Share2 size={14} />} audit="pair:pontes"
        aside={all.length ? <span className="text-xs text-muted">Thesaurus · {all.length} termos</span> : undefined}>
        {all.length ? (
          <>
            <p className="mb-3 text-[12.5px] text-muted">
              {asMap ? <>
                Termos que andam com os dois conceitos nos parágrafos do corpus. Cada barra é a parte dos parágrafos do
                conceito que traz o termo; a mais longa mostra com qual dos dois ele anda mais. Passe o mouse para ler os
                números; clique para ler os parágrafos em que ele aparece junto com {names}.
              </> : <>
                Termos que andam com cada um dos conceitos nos parágrafos do corpus: as barras dão em quantos parágrafos o termo
                aparece com cada um e quantas vezes acima do acaso. Clique num termo para ler os parágrafos em que ele aparece
                junto com {names}.
              </>}
            </p>
            {priorities.length > 0 && why && (
              <p className="mb-3 rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-2 text-[12.5px] text-ink-soft">
                <b className="text-[var(--tone)]">Prioridades do orquestrador:</b> {why}
              </p>
            )}
            <div className="mb-3 flex flex-wrap items-center gap-2">
              {filters.length > 1 && <Segmented value={filter} options={filters} onChange={(v) => { setFilter(v); setMore(false); }} />}
              <Segmented value={order} options={[{ value: "forca", label: "força" }, { value: "az", label: "A–Z" }]} onChange={setOrder} />
              {two && <Segmented value={view} options={[{ value: "mapa", label: "gráfico" }, { value: "lista", label: "lista" }]} onChange={setView} />}
            </div>
            {list.length && asMap ? (
              <BridgeMap names={[known[0].term, known[1].term]} open={reading?.c.term}
                totals={[known[0].relations?.paragraphs ?? 0, known[1].relations?.paragraphs ?? 0]}
                rows={list.map((c) => ({ term: c.term, display: c.display, a: c.each[0], b: c.each[1], lean: leanOf(c), pri: isPri(c) }))}
                onPick={(t) => { const c = list.find((x) => x.term === t); if (c) read(c); }} />
            ) : list.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[30rem] border-collapse text-[13px]">
                  <thead>
                    <tr className="border-b border-line text-left text-[11px] tracking-wide text-muted uppercase">
                      <th className="py-1.5 pr-3 font-medium">Termo</th>
                      {known.map((k) => <th key={k.term} className="py-1.5 pr-3 font-medium">com {k.term}</th>)}
                      {two && <th className="py-1.5 font-medium">pende a</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {list.map((c) => {
                      const lean = leanOf(c);
                      const open = reading?.c.term === c.term;
                      return (
                        <tr key={c.term} className={cx("border-b border-line/60", open && "bg-[var(--tone-bg)]")}>
                          <td className="py-1.5 pr-3">
                            <button type="button" onClick={() => read(c)} title="Ler os parágrafos com o termo e os conceitos"
                              className={cx("text-left text-[var(--tone)] hover:underline", (isPri(c) || open) && "font-semibold")}>
                              {c.display}
                            </button>
                            {isPri(c) && (
                              <span className="ml-1.5 rounded-full border border-[var(--tone-bd)] px-1.5 text-[10px] text-[var(--tone)]">prioridade</span>
                            )}
                          </td>
                          {c.each.map((e, i) => (
                            <td key={e.part} className="py-1.5 pr-3">
                              <div className="flex items-center gap-2">
                                <div className="h-1.5 w-20 shrink-0 overflow-hidden rounded-full bg-line/60">
                                  <div className="h-full rounded-full bg-[var(--tone)] opacity-70" style={{ width: `${(e.together / max[i]) * 100}%` }} />
                                </div>
                                <span className="text-ink tabular-nums">{fmt(e.together)}</span>
                                <span className="text-[11.5px] text-muted tabular-nums">×{fmt(e.lift)}</span>
                              </div>
                            </td>
                          ))}
                          {two && (
                            <td className="py-1.5 text-[12px] whitespace-nowrap text-muted">
                              {lean === -1 ? "sem diferença clara" : <span className="text-ink-soft">{known[lean].term}</span>}
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="text-sm text-muted">Nenhum termo neste filtro.</p>}
            {shown.length > FIRST && (
              <button onClick={() => setMore((v) => !v)} className="mt-2 text-[12.5px] text-[var(--tone)] hover:underline">
                {more ? "mostrar menos" : `mostrar todos (${shown.length})`}
              </button>
            )}
          </>
        ) : running ? <Skeleton lines={2} /> : (
          <p className="text-sm text-muted">O Thesaurus não achou termos ligados a todos os conceitos.</p>
        )}
      </ToneCard>
    </div>
    </SidePanelLayout>
  );
}
