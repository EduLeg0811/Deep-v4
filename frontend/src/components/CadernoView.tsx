import {
  ArrowDown, ArrowUp, Blocks, BookA, Brain, Check, Download, ExternalLink, Feather, FileText, FileUp, GitMerge, Languages, Layers, Library, Lightbulb, Loader2,
  ListTree, Lock, Network, Orbit, PieChart, Quote, RotateCcw, Search, SearchCode, Share2, Telescope, type LucideIcon
} from "lucide-react";
import { motion } from "motion/react";
import { Fragment, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { toneVars, type Tone } from "../lib/tones";
import type { CadernoCount, CadernoItem, CadernoQty, Research, TechniqueInventory, TemplateInfo } from "../lib/types";
import { TechniqueInventoryView } from "./TechniqueInventoryView";
import { ResearchComparisonView } from "./ResearchComparisonView";
import { cx, ToneCard } from "./ui";

// as cores e os ícones das abas do app
const TAB_TONES: Record<string, Tone> = {
  geral: "clay", compreensao: "lav", interrelacoes: "amber", terminologia: "sage", neo: "olive",
  lexica: "sky", expandida: "sky", hibrida: "olive", semantica: "teal", citados: "sky", verbetes: "amber", pensatas: "rose",
  formas: "indigo", grafo: "plum", relatorio: "teal", base: "olive", blocos: "lav", dimensoes: "lav", taxonomia: "teal",
};
const TAB_ICONS: Record<string, LucideIcon> = {
  geral: Telescope, compreensao: Brain, interrelacoes: Share2, terminologia: Languages, neo: Feather,
  lexica: Search, expandida: SearchCode, hibrida: GitMerge, semantica: Network, citados: Quote, verbetes: Library,
  pensatas: Lightbulb, formas: BookA, grafo: Orbit, relatorio: PieChart, base: Layers, blocos: Blocks,
  dimensoes: Layers, taxonomia: ListTree,
};

/** Quantos itens a seção leva ao .docx: número (o padrão é o da tela) ou «todos». */
function QtyField({ count, value, onChange, label, lexical }: {
  count: CadernoCount; value?: CadernoQty; onChange: (v: CadernoQty | undefined) => void; label: string; lexical: boolean;
}) {
  const all = value === "all";
  const num = typeof value === "number" ? value : count.default;
  const shown = String(all ? count.total : num);
  const [text, setText] = useState(shown);
  const [seen, setSeen] = useState(shown);
  if (seen !== shown) { setSeen(shown); setText(shown); }  // o valor mudou fora do campo: o campo acompanha
  const commit = () => {
    const n = Math.round(Number(text));
    if (!Number.isFinite(n) || n < 1) { setText(String(num)); return; }
    const v = Math.min(n, count.total);
    setText(String(v));
    onChange(v === count.default ? undefined : v);
  };
  const beyond = lexical && count.total > count.available;
  return (
    <span className="flex shrink-0 items-center gap-1.5 text-[12px] text-muted"
      title={beyond ? `Até ${count.available}: os guardados pela pesquisa, na ordem da nota da IA. Acima disso, os seguintes são buscados no corpus ao gerar, sem a nota.` : undefined}>
      <input type="number" min={1} max={count.total} value={text} disabled={all} aria-label={`Quantidade de ${label} no .docx`}
        onChange={(e) => setText(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && commit()}
        className="w-14 rounded-md border border-line bg-paper px-1.5 py-0.5 text-center tabular-nums outline-none focus:border-[var(--tone)] disabled:opacity-50" />
      <label className="flex cursor-pointer items-center gap-1">
        <input type="checkbox" checked={all} onChange={(e) => onChange(e.target.checked ? "all" : undefined)}
          className="size-3.5 accent-[var(--tone)]" />
        todos ({count.total})
      </label>
    </span>
  );
}

export type CadernoRow = CadernoItem & { on: boolean };

/** Alterna todos os itens de uma seção: desmarca se todos estiverem marcados; caso contrário, marca todos. */
export function toggleTabRows(rows: CadernoRow[], tab: string): CadernoRow[] {
  const allOn = rows.every((r) => r.tab !== tab || r.on);
  return rows.map((r) => (r.tab === tab ? { ...r, on: !allOn } : r));
}

// MEGACONS: as seções que têm bloco e quantidade próprios; as demais obras somam os 10 melhores em Fontes Diversas.
// A Enciclopédia e o Léxico vêm das vitrines (Verbetes e Pensatas); a EC e o LO da busca só valem sem vitrine
const MEGACONS_QTY: Record<string, string> = {
  verbetes: "Megacons: os 3 verbetes mais afins", pensatas: "Megacons: até 50, sem metadados",
  "lex:ec": "Megacons: só se não houver Verbetes sugeridos", "lex:dac": "Megacons: os 10 mais bem colocados",
  "lex:lo": "Megacons: só se não houver Pensatas selecionadas",
};
const megaconsRow = (r: CadernoItem, corpus: boolean) =>
  (corpus ? r.id === "semantica" || r.id === "hibrida" : r.tab === "geral" && r.id !== "sumario")
  || r.tab === "lexica" || r.id === "verbetes" || r.id === "pensatas";

/** Aba Caderno: quais seções entram no .docx e em que ordem, e o template do Word. `megacons`: cliques no botão
 *  Megacons do título da aba (cada um marca as seções do MEGACONS e liga o modo). */
export function CadernoView({ research, megacons = 0, onSaved }: {
  research: Research; megacons?: number; onSaved?: (id: string) => Promise<void>;
}) {
  const corpus = research.settings.researchMode === "corpus";
  const [rows, setRows] = useState<CadernoRow[] | null>(null);
  const [mega, setMega] = useState(corpus);
  const [defaults, setDefaults] = useState<string[]>([]);
  const [counts, setCounts] = useState<Record<string, CadernoQty>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"save" | "open" | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [tpl, setTpl] = useState<TemplateInfo | null>(null);
  const [tplBusy, setTplBusy] = useState(false);
  const [tplError, setTplError] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let alive = true;
    api.caderno(research.id)
      .then((c) => {
        if (!alive) return;
        const byId = new Map(c.catalog.map((x) => [x.id, x]));
        const chosen = c.sections.filter((id) => byId.has(id));
        // escolhidas na ordem salva; as demais (desmarcadas) depois, na ordem padrão
        const rest = c.catalog.filter((x) => !chosen.includes(x.id));
        setRows([...chosen.map((id) => ({ ...byId.get(id)!, on: true })), ...rest.map((x) => ({ ...x, on: false }))]);
        setDefaults(c.defaultSections ?? c.catalog.filter((x) => !x.optional).map((x) => x.id));
        setCounts(c.counts ?? {});
        setMega(!!c.megacons);
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => { alive = false; };
  }, [research.id]);
  // o template do modo em uso: o do caderno comum ou o do MEGACONS
  useEffect(() => {
    let alive = true;
    api.template(mega ? "megacons" : "caderno").then((t) => alive && setTpl(t)).catch(() => { /* sem informação do template */ });
    return () => { alive = false; };
  }, [mega]);

  // botão Megacons: só a Visão geral e a Busca léxica ficam marcadas; o .docx sai no template MEGACONS
  const [clicks, setClicks] = useState(megacons);
  if (clicks !== megacons) {
    setClicks(megacons);
    setRows((rs) => rs && rs.map((r) => ({ ...r, on: megaconsRow(r, corpus) })));
    setMega(true);
    setDone(null);
  }

  const touch = (next: CadernoRow[]) => { setRows(next); setDone(null); };
  const move = (from: number, to: number) => {
    if (!rows || to < 0 || to >= rows.length || from === to) return;
    const next = [...rows];
    const [it] = next.splice(from, 1);
    next.splice(to, 0, it);
    touch(next);
  };
  const toggle = (i: number) => rows && touch(rows.map((r, j) => (j === i ? { ...r, on: !r.on } : r)));
  const toggleTab = (tab: string) => rows && touch(toggleTabRows(rows, tab));
  const setCount = (id: string, v: CadernoQty | undefined) => {
    setCounts((c) => {
      const next = { ...c };
      if (v === undefined) delete next[id]; else next[id] = v;
      return next;
    });
    setDone(null);
  };
  const setAll = (on: boolean) => rows && touch(rows.map((r) => ({ ...r, on })));
  const resetOrder = () => {
    if (!rows) return;
    const by = new Map(rows.map((r) => [r.id, r]));
    touch([
      ...defaults.filter((id) => by.has(id)).map((id) => ({ ...by.get(id)!, on: true })),
      ...rows.filter((r) => !defaults.includes(r.id)).map((r) => ({ ...r, on: false })),
    ]);
  };

  const generate = async (open: boolean) => {
    if (!rows) return;
    setBusy(open ? "open" : "save");
    setError(null);
    try {
      const ids = rows.filter((x) => x.on).map((x) => x.id);
      const r = await api.saveCaderno(research.id, ids, Object.fromEntries(Object.entries(counts).filter(([k]) => rows.some((x) => x.id === k && x.count))), mega);
      if (open) await api.openWord(research.id);
      else window.location.href = api.docxUrl(research.id);
      setDone(r.docxStale ? "O Word está com o arquivo aberto: feche-o e gere de novo." : open ? "Caderno aberto no Word." : "Caderno gerado.");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  /** Refaz o caderno desta pesquisa (a escolha atual da aba) com o template novo: o download já sai com ele. */
  const remake = async (what: string) => {
    if (!rows) return;
    const ids = rows.filter((x) => x.on).map((x) => x.id);
    const r = await api.saveCaderno(research.id, ids, Object.fromEntries(Object.entries(counts).filter(([k]) => rows.some((x) => x.id === k && x.count))), mega);
    setDone(r.docxStale ? "O Word está com o caderno aberto: feche-o e gere de novo." : `Caderno refeito com ${what}.`);
  };
  const kind = mega ? "megacons" : "caderno";
  const upload = async (f: File | undefined) => {
    if (!f) return;
    setTplBusy(true);
    setTplError(null);
    try { setTpl(await api.uploadTemplate(f, kind)); await remake("o novo template"); }
    catch (e) { setTplError(e instanceof Error ? e.message : String(e)); }
    finally { setTplBusy(false); if (file.current) file.current.value = ""; }
  };
  const resetTpl = async () => {
    setTplBusy(true);
    setTplError(null);
    try { setTpl(await api.resetTemplate(kind)); await remake("o template padrão"); }
    catch (e) { setTplError(e instanceof Error ? e.message : String(e)); }
    finally { setTplBusy(false); }
  };

  if (error && !rows) return <p className="text-sm text-[var(--tone-rose-fg)]">Não foi possível ler as seções: {error}</p>;
  if (!rows) return <p className="text-sm text-muted">Lendo as seções desta pesquisa…</p>;
  const count = rows.filter((r) => r.on).length;
  const updateInventory = (inventory: TechniqueInventory) => {
    const id = `inventario:tecnicas@${inventory.term}`;
    const hint = `${inventory.itens.length} itens sustentados · ${inventory.pending} parágrafos pendentes`;
    setRows((current) => current?.some((r) => r.id === id)
      ? current.map((r) => r.id === id ? { ...r, hint } : r)
      : [...(current ?? []), { id, tab: "blocos", tabLabel: "Blocos", label: `Inventário de Técnicas · ${inventory.term}`,
        hint, on: !mega }]);
    setDefaults((current) => current.includes(id) ? current : [...current, id]);
    void onSaved?.(research.id).catch(() => undefined);
  };

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start">
      {!corpus && <div className="lg:col-span-2">
        <TechniqueInventoryView key={research.id} research={research} onInventory={updateInventory} />
      </div>}
      <ToneCard tone="clay" title="Seções do caderno" icon={<FileText size={14} />}
        aside={<span className="text-xs text-muted tabular-nums">{count} de {rows.length} marcadas</span>}>
        <p className="mb-3 text-[13px] text-muted">
          Marque o que entra no documento do Word e defina a ordem (pelo número ou pelas setas). Só as seções calculadas
          nesta pesquisa aparecem aqui. Onde há caixa de quantidade, ela diz quantos itens vão ao documento.
        </p>
        <div className="mb-3 flex flex-wrap gap-2 text-[12.5px]">
          <button onClick={() => setAll(true)} className="rounded-lg px-2.5 py-1 text-clay hover:bg-line/60">Marcar todas</button>
          <button onClick={() => setAll(false)} className="rounded-lg px-2.5 py-1 text-clay hover:bg-line/60">Desmarcar todas</button>
          <button onClick={resetOrder} className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-clay hover:bg-line/60">
            <RotateCcw size={12} /> Ordem padrão
          </button>
        </div>

        <ol className="space-y-1.5">
          <li style={toneVars("clay")}
            className="flex items-center gap-3 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-2">
            <Lock size={14} className="text-[var(--tone)]" />
            <span className="w-9 text-center text-[12px] text-muted">—</span>
            <span className="min-w-0 flex-1">
              <span className="text-[14px] font-medium text-ink">Abertura</span>
              <span className="ml-2 text-[12px] text-muted">termo, data e hora, ajustes principais · sempre no início</span>
            </span>
          </li>
          {rows.map((r, i) => {
            const tone = TAB_TONES[r.tab] ?? "sage";
            const Icon = TAB_ICONS[r.tab] ?? FileText;
            // título da aba do app onde começa um bloco dela
            const head = i === 0 || rows[i - 1].tab !== r.tab;
            const tabAllOn = head ? rows.every((x) => x.tab !== r.tab || x.on) : false;
            return (
              <Fragment key={r.id}>
                {head && (
                  <motion.li layout key={`head-${r.id}`} style={toneVars(tone)}
                    className="flex items-center gap-2 px-1 !mt-4 pb-0.5 text-[12px] font-semibold tracking-wide text-[var(--tone)] uppercase">
                    <button
                      type="button"
                      onClick={() => toggleTab(r.tab)}
                      aria-label={tabAllOn ? `Desmarcar toda a seção ${r.tabLabel}` : `Marcar toda a seção ${r.tabLabel}`}
                      title={tabAllOn ? `Clique para desmarcar toda a seção ${r.tabLabel}` : `Clique para marcar toda a seção ${r.tabLabel}`}
                      className="grid size-6 cursor-pointer place-items-center rounded-md border border-[var(--tone-bd)] bg-[var(--tone-bg)] transition hover:brightness-95 active:scale-95"
                    >
                      <Icon size={13} />
                    </button>
                    {r.tabLabel}
                  </motion.li>
                )}
                <motion.li layout transition={{ type: "spring", bounce: 0.15, duration: 0.35 }} style={toneVars(tone)}
                  className={cx("flex items-center gap-3 rounded-xl border px-3 py-1.5 transition-colors",
                    r.on ? "border-[var(--tone-bd)] bg-surface" : "border-dashed border-line bg-transparent opacity-60")}>
                  <input type="checkbox" checked={r.on} onChange={() => toggle(i)} aria-label={`Incluir ${r.label}`}
                    className="size-4 accent-[var(--tone)]" />
                  <input type="number" min={1} max={rows.length} value={i + 1} aria-label={`Posição de ${r.label}`}
                    onChange={(e) => { const n = Number(e.target.value); if (n >= 1 && n <= rows.length) move(i, n - 1); }}
                    className="w-12 rounded-md border border-line bg-paper px-1.5 py-0.5 text-center text-[12.5px] tabular-nums outline-none focus:border-[var(--tone)]" />
                  <span className="min-w-0 flex-1">
                    <span className="text-[14px] text-ink">{r.label}</span>
                    {r.hint && <span className="ml-2 text-[12px] text-muted">{r.hint}</span>}
                  </span>
                  {mega && r.on && (
                    <span className="shrink-0 text-[12px] text-muted">
                      {r.tab === "lexica" || MEGACONS_QTY[r.id]
                        ? (MEGACONS_QTY[r.id] ?? "Megacons: entra nas 10 melhores de Fontes Diversas") + (r.count && counts[r.id] == null ? " · ou mude ao lado" : "")
                        : megaconsRow(r, false) ? "" : "Megacons: entra depois dos blocos dele"}
                    </span>
                  )}
                  {r.count && r.on && (
                    <QtyField count={r.count} value={counts[r.id]} onChange={(v) => setCount(r.id, v)} label={r.label}
                      lexical={r.tab === "lexica"} />
                  )}
                  <span className="flex shrink-0">
                    <button onClick={() => move(i, i - 1)} disabled={i === 0} aria-label="Subir"
                      className="rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink disabled:opacity-30"><ArrowUp size={14} /></button>
                    <button onClick={() => move(i, i + 1)} disabled={i === rows.length - 1} aria-label="Descer"
                      className="rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink disabled:opacity-30"><ArrowDown size={14} /></button>
                  </span>
                </motion.li>
              </Fragment>
            );
          })}
        </ol>
      </ToneCard>

      <div className="space-y-5 lg:sticky lg:top-24">
        <ToneCard tone="sage" title="Gerar o documento" icon={<Download size={14} />}>
          <p className="mb-3 text-[13px] text-muted">
            A escolha fica salva nesta pesquisa e vale também para o botão «Baixar .docx» do topo.
          </p>
          {mega && (
            <div style={toneVars("sage")} className="mb-3 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-2 text-[12.5px]">
              <p className="font-semibold text-[var(--tone)]">Megacons</p>
              <p className="mt-0.5 text-muted">
                Os blocos do MEGACONS na ordem e nas quantidades dele (a quantidade mudada numa linha vale); as demais
                seções marcadas entram depois, na ordem da aba.
              </p>
              <button onClick={() => { setMega(false); setDone(null); }} className="mt-1 text-clay hover:underline">
                Voltar ao caderno comum
              </button>
            </div>
          )}
          <div className="flex flex-col gap-2">
            <button onClick={() => generate(false)} disabled={!!busy || !count}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-clay px-3 py-2 text-sm font-medium text-white hover:brightness-105 disabled:opacity-50">
              {busy === "save" ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />} Gerar e baixar .docx
            </button>
            <button onClick={() => generate(true)} disabled={!!busy || !count}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-line px-3 py-2 text-sm font-medium text-ink hover:bg-line/50 disabled:opacity-50">
              {busy === "open" ? <Loader2 size={15} className="animate-spin" /> : <ExternalLink size={15} />} Gerar e abrir no Word
            </button>
          </div>
          {done && <p className="mt-3 flex items-center gap-1.5 text-[12.5px] text-[var(--tone-sage-fg)]"><Check size={13} />{done}</p>}
          {error && <p className="mt-3 text-[12.5px] text-[var(--tone-rose-fg)]">{error}</p>}
        </ToneCard>

        <ToneCard tone="indigo" fixedTone title={mega ? "Template do Megacons" : "Template do caderno"} icon={<FileUp size={14} />}>
          <p className="mb-2 text-[12.5px] leading-snug text-muted">
            Do arquivo valem os estilos, a página, o cabeçalho e o rodapé{mega ? ", o logotipo e o quadro do cabeçalho (sem quadro, vale o do padrão)" : ""}; o conteúdo dele é ignorado.
          </p>
          <p className="text-[13px] text-muted">
            Em uso: <b className="font-medium text-ink">{tpl?.name ?? "…"}</b>
            {tpl && <span className="ml-1 text-[12px]">({tpl.custom ? "enviado" : "padrão"})</span>}
          </p>
          <label
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => { e.preventDefault(); upload(e.dataTransfer.files[0]); }}
            className="mt-3 flex cursor-pointer flex-col items-center gap-1.5 rounded-xl border border-dashed border-[var(--tone-bd)] bg-[var(--tone-bg)]/50 px-3 py-5 text-center text-[12.5px] text-muted hover:border-[var(--tone)]">
            {tplBusy ? <Loader2 size={18} className="animate-spin text-[var(--tone)]" /> : <FileUp size={18} className="text-[var(--tone)]" />}
            <span>Arraste um .docx ou <span className="text-[var(--tone)] underline">escolha o arquivo</span></span>
            <span className="text-[11px]">substitui o template {mega ? "do Megacons" : "do caderno comum"} e refaz o caderno · precisa dos estilos Título 1 e 2</span>
            <input ref={file} type="file" accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
          </label>
          {tpl?.custom && (
            <button onClick={resetTpl} disabled={tplBusy}
              className="mt-2 inline-flex items-center gap-1 text-[12.5px] text-clay hover:underline disabled:opacity-50">
              <RotateCcw size={12} /> Voltar ao template padrão
            </button>
          )}
          {tplError && <p className="mt-2 text-[12.5px] text-[var(--tone-rose-fg)]">{tplError}</p>}
        </ToneCard>
      </div>
      {!corpus && <div className="lg:col-span-2">
        <ResearchComparisonView key={research.id} research={research} />
      </div>}
    </div>
  );
}
