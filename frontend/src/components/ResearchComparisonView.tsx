import { Layers } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import type { HistoryItem, Research, ResearchComparison } from "../lib/types";
import { ToneCard } from "./ui";

const LABEL: Record<string, string> = {
  acrescentado: "Item acrescentado", retirado: "Item retirado", conclusao: "Conclusão alterada",
  fontes: "Fontes alteradas", sustentacao: "Sustentação alterada", correspondencia_ambigua: "Correspondência ambígua",
};

export function ResearchComparisonView({ research }: { research: Research }) {
  const [choices, setChoices] = useState<HistoryItem[] | null>(null);
  const [selected, setSelected] = useState("");
  const [report, setReport] = useState<ResearchComparison | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const action = "rounded-lg border border-line px-3 py-1.5 text-sm text-clay disabled:opacity-50";

  async function compare() {
    setBusy(true);
    setError("");
    try {
      if (!choices) {
        const history = await api.history();
        const items = history.items.filter((i) => i.id !== research.id && i.status === "done" && !i.archived);
        setChoices(items);
        setSelected(items.find((i) => i.term === research.term)?.id ?? items[0]?.id ?? "");
      } else {
        setReport(await api.compareResearch(selected, research.id));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <ToneCard tone="clay" title="Comparar pesquisas salvas" icon={<Layers size={14} />}>
      <div className="flex flex-wrap gap-3">
        {!!choices?.length && (
          <select aria-label="Pesquisa de referência" value={selected} disabled={busy}
            onChange={(e) => { setSelected(e.target.value); setReport(null); }}
            className="min-w-0 rounded-lg border border-line bg-paper px-2 text-sm">
            {choices.map((item) => <option key={item.id} value={item.id}>{item.term} · {new Date(item.createdAt).toLocaleString("pt-BR")}</option>)}
          </select>
        )}
        {choices?.length === 0 ? <p className="text-sm text-muted">Nenhuma outra pesquisa concluída.</p>
          : <button type="button" onClick={() => void compare()} className={action} disabled={busy}>
            {busy ? "Carregando…" : choices ? "Comparar com esta pesquisa" : "Escolher pesquisa de referência"}
          </button>}
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-[var(--tone-rose-fg)]">{error}</p>}
      {report && <div className="mt-3 space-y-2 text-sm text-muted">
        <p>Acepção de referência: {report.beforeSense || "não informada"} · Atual: {report.afterSense || "não informada"}</p>
        {!!report.sourcesAdded.length && <p>Obras acrescentadas: {report.sourcesAdded.join(", ")}</p>}
        {!!report.sourcesRemoved.length && <p>Obras retiradas: {report.sourcesRemoved.join(", ")}</p>}
        <p className="flex flex-wrap gap-3 text-clay">
          <a className="underline" href={`/api/research/${report.beforeId}/docx`}>Word da referência</a>
          <a className="underline" href={`/api/research/${report.afterId}/docx`}>Word da pesquisa atual</a>
        </p>
        {!report.events.length && <p>Nenhuma diferença editorial nos itens comparados.</p>}
        <ul className="divide-y divide-line">
          {report.events.map((event, index) => <li key={index} className="space-y-2 py-3">
            <h4 className="font-medium text-ink">{event.changes.map((change) => LABEL[change] ?? change).join(" · ")}</h4>
            <div className="grid gap-3 sm:grid-cols-2">
              {([["Referência", event.before], ["Atual", event.after]] as const).map(([label, rows]) =>
                <div key={label}>
                  <p className="text-xs font-medium">{label}</p>
                  {rows.length === 0 && <p>Sem item correspondente.</p>}
                  {rows.map((row, i) => <div key={i} className="mt-1">
                    <p className="font-medium text-ink">{row.title}</p>
                    <p>{row.text}</p>
                    <p className="text-xs">{row.state} · {row.evidence.map(([source, paragraph]) => `${source} §${paragraph}`).join(", ")}</p>
                  </div>)}
                </div>,
              )}
            </div>
          </li>)}
        </ul>
      </div>}
    </ToneCard>
  );
}
