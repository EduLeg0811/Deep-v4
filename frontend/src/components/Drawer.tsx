import { AnimatePresence, motion } from "motion/react";
import { Activity, Loader2, Pin, PinOff, TriangleAlert, X } from "lucide-react";
import type { ReactNode } from "react";
import type { Reading, Research, ResearchResult, Step } from "../lib/types";
import { Progress } from "./Progress";
import { NO_SOURCES } from "../lib/config";
import { cx } from "./ui";

type Status = "idle" | "running" | "warn" | "error" | "done";

export function drawerStatus(r: Research | null): Status {
  if (!r) return "idle";
  if (r.status === "running") return "running";
  if (r.status === "error" || r.status === "cancelled") return "error";
  if (r.result?.warnings?.length || r.result?.llm?.downgraded || r.result?.llm?.mismatch) return "warn";
  return "done";
}

const DOT: Record<Status, string> = {
  idle: "bg-transparent",
  running: "bg-clay",
  warn: "bg-[var(--tone-amber-fg)]",
  error: "bg-[var(--tone-rose-fg)]",
  done: "bg-[var(--tone-sage-fg)]",
};

/** Botão que reabre a gaveta, com um ponto de status (âmbar = avisos, vermelho = erro). */
export function DrawerTrigger({ research, onClick }: { research: Research | null; onClick: () => void }) {
  const st = drawerStatus(research);
  return (
    <button
      onClick={onClick}
      className="fixed top-[3.6rem] right-4 z-30 rounded-xl border border-line bg-surface/90 p-2 text-muted shadow-[0_4px_16px_-8px_rgba(30,25,15,0.25)] backdrop-blur-md transition-colors hover:text-ink"
      title="Painel da pesquisa: progresso, avisos e execução"
    >
      {st === "running" ? <Loader2 size={16} className="animate-spin text-clay" /> : <Activity size={16} />}
      {st !== "idle" && st !== "running" && (
        <span className={cx("absolute top-1 right-1 size-2 rounded-full ring-2 ring-surface", DOT[st])} />
      )}
    </button>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-1.5 text-[10.5px] font-bold tracking-wide text-muted uppercase">{title}</h3>
      {children}
    </section>
  );
}

function Row({ k, v }: { k: string; v: ReactNode }) {
  return (
    <div className="flex justify-between gap-3 py-0.5 text-xs">
      <span className="text-muted">{k}</span>
      <span className="min-w-0 text-right text-ink">{v}</span>
    </div>
  );
}

function elapsed(r: Research) {
  const end = r.finishedAt ? new Date(r.finishedAt).getTime() : null;
  if (!end) return null;
  const s = Math.max(0, Math.round((end - new Date(r.createdAt).getTime()) / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}

type SourceInfo = { indexId: string; label: string };

/** Obras da pesquisa: só a lista dos nomes (1.4.170: sem os chips, o ponto colorido nem a contagem de achados). */
function SourceChips({ research, allSources }: { research: Research; allSources: SourceInfo[] }) {
  const picked = research.settings.sources.filter((id) => id !== NO_SOURCES);
  const ids = picked.length ? picked : allSources.map((s) => s.indexId);
  if (!ids.length) return null;
  const label = (id: string) => allSources.find((s) => s.indexId === id)?.label ?? id.toUpperCase();
  return (
    <ul className="space-y-0.5 text-[12px] leading-snug text-muted">
      {ids.map((id) => (
        <li key={id} title={label(id)} className="flex items-baseline gap-1.5">
          <span aria-hidden className="shrink-0 text-[8px]">●</span>
          <span className="truncate">{label(id)}</span>
        </li>
      ))}
    </ul>
  );
}

/** "200 avaliados · 40 na compreensão · ~20 por seção" (somando os conceitos, se forem vários). */
function readingLine(r: ResearchResult | undefined): string | null {
  if (!r) return null;
  const all = [r.reading, ...(r.parts ?? []).map((p) => p.reading)].filter((x): x is Reading => !!x);
  if (!all.length && !r.relation?.reading) return null;
  const cand = all.reduce((a, x) => a + x.candidates, 0) + (r.relation?.reading?.candidates ?? 0);
  const dossie = all.map((x) => x.dossie);
  const per = all.flatMap((x) => Object.values(x.sections ?? {}));
  const parts = [`${cand} avaliados`];
  const base = all.some((x) => x.canon != null);
  if (dossie.length) parts.push(`${dossie.join(" + ")} ${base ? "na base canônica" : "na compreensão"}`);
  if (per.length) parts.push(`até ${Math.max(...per)} ${base ? "em foco" : ""} por seção`.replace("  ", " "));
  if (r.relation?.reading) parts.push(`${r.relation.reading.dossie} na relação`);
  return parts.join(" · ");
}

function Content({ research, graphState, onCancel, allSources }: { research: Research | null; graphState: "building" | number | null; onCancel: () => void; allSources: SourceInfo[] }) {
  if (!research) return <p className="text-sm text-muted">Nada em andamento. Aqui aparecem o progresso, os avisos e os dados da execução.</p>;
  const r = research.result;
  const notes: string[] = [...(r?.warnings ?? [])];
  if (research.error) notes.unshift(research.error);
  if (research.status === "cancelled") notes.unshift("Pesquisa cancelada.");
  if (r?.llm?.downgraded || r?.llm?.mismatch) notes.push(`Modelo diferente do solicitado (${r.llm.requested}).`);
  const llm = r?.llm;
  const total = elapsed(research);
  // O grafo é construído em segundo plano depois da pesquisa: entra no painel como a última etapa.
  const graphRun = research.steps.find((s) => s.id === "grafo");
  const graphStep: Step | null = graphState != null
    ? {
        id: "grafo", label: "Grafo relacional", ms: null,
        status: graphState === "building" ? "running" : "done",
        detail: graphState === "building" ? (graphRun?.status === "running" && graphRun.detail) || "Construindo em segundo plano…" : `${graphState} termos`,
        // andamento registrado pela pesquisa: marcos das fases e a estimativa entre eles (ou só o início)
        progress: graphRun?.progress, estimate: graphRun?.estimate, startedAt: graphRun?.startedAt,
      }
    : null;
  const steps: Step[] = graphStep
    ? research.steps.some((s) => s.id === "grafo")
      ? research.steps.map((s) => (s.id === "grafo" ? graphStep : s))
      : [...research.steps, graphStep]
    : research.steps;
  return (
    <div className="space-y-5">
      <Progress compact steps={steps} onCancel={research.status === "running" ? onCancel : undefined} />
      {notes.length > 0 && (
        <Block title="Avisos">
          <ul className="space-y-1.5">
            {notes.map((n) => (
              <li key={n} className="flex gap-2 rounded-lg border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-2.5 py-1.5 text-xs text-[var(--tone-amber-fg)]">
                <TriangleAlert size={13} className="mt-0.5 shrink-0" />
                <span>{n}</span>
              </li>
            ))}
          </ul>
        </Block>
      )}
      <Block title={`Obras${research.settings.sources.length ? "" : " · todas"}`}>
        <SourceChips research={research} allSources={allSources} />
      </Block>
      <Block title="Execução">
        <Row k="Termo" v={research.term} />
        {research.query !== research.term && <Row k="Consulta léxica" v={research.query} />}
        <Row k="Tipo de pesquisa" v={({ lexical: "Léxica", semantic: "Semântica", hybrid: "Híbrida" } as Record<string, string>)[research.settings.searchType] ?? "Híbrida"} />
        <Row k="Trechos por busca" v={research.settings.lexicalPerSource} />
        <Row k="Modelo" v={llm?.models?.length ? [...new Set(llm.models)].join(", ") : research.settings.model} />
        <Row k="Raciocínio" v={llm?.efforts?.length ? [...new Set(llm.efforts)].join(", ") : research.settings.effort} />
        {llm && <Row k="Chamadas ao LLM" v={llm.cachedCalls ? `${llm.calls} (${llm.cachedCalls} do cache)` : llm.calls} />}
        {llm && (llm.inputTokens || llm.outputTokens) ? (
          <Row k="Tokens" v={`${(llm.inputTokens ?? 0).toLocaleString("pt-BR")} entrada · ${(llm.outputTokens ?? 0).toLocaleString("pt-BR")} saída`} />
        ) : null}
        {llm?.promptsVersion && <Row k="Versão dos prompts" v={llm.promptsVersion} />}
        {readingLine(r) && <Row k="Leitura da IA" v={readingLine(r)!} />}
        {total && <Row k="Duração" v={total} />}
      </Block>
    </div>
  );
}

/** Gaveta da direita: no modo fixado (tela larga) ocupa uma coluna; senão, sobrepõe o conteúdo. */
export function Drawer({
  research, graphState, open, pinned, canPin, onClose, onTogglePin, onCancel, allSources = [],
}: {
  allSources?: SourceInfo[];
  research: Research | null;
  graphState: "building" | number | null;
  open: boolean;
  pinned: boolean;
  canPin: boolean;
  onClose: () => void;
  onTogglePin: () => void;
  onCancel: () => void;
}) {
  const inFlow = pinned && canPin;
  const panel = (
    <>
      <div className="mb-4 flex items-center gap-1.5">
        <Activity size={14} className="text-clay" />
        <h2 className="flex-1 text-sm font-semibold">Painel da pesquisa</h2>
        {canPin && (
          <button onClick={onTogglePin} className="rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink"
            title={pinned ? "Desafixar (sobrepor o conteúdo)" : "Fixar ao lado do conteúdo"}>
            {pinned ? <PinOff size={14} /> : <Pin size={14} />}
          </button>
        )}
        <button onClick={onClose} className="rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink" title="Recolher">
          <X size={15} />
        </button>
      </div>
      <Content research={research} graphState={graphState} onCancel={onCancel} allSources={allSources} />
    </>
  );
  if (inFlow) {
    return <aside className="h-full w-[340px] shrink-0 overflow-y-auto border-l border-line bg-paper px-4 pt-16 pb-6">{panel}</aside>;
  }
  return (
    <AnimatePresence>
      {open && (
        <motion.aside
          key="drawer"
          initial={{ x: 380, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          exit={{ x: 380, opacity: 0 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
          className="fixed top-0 right-0 z-40 h-full w-[min(340px,92vw)] overflow-y-auto border-l border-line bg-paper px-4 py-5 shadow-[-12px_0_40px_-20px_rgba(30,25,15,0.35)]"
        >
          {panel}
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
