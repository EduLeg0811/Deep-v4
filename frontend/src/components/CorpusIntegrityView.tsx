import { Shield } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import type { CorpusIntegrity, SourceOption } from "../lib/types";
import { ToneCard } from "./ui";

const VECTORS: Record<string, string> = {
  sem_indice_vetorial: "Sem índice vetorial", revisao_desconhecida: "Revisão vetorial não informada",
  indice_vetorial_desatualizado: "Índice vetorial divergente", revisao_conferida: "Revisão vetorial conferida",
};

export function CorpusIntegrityView({ sources }: { sources: SourceOption[] }) {
  const [source, setSource] = useState("");
  const [report, setReport] = useState<CorpusIntegrity | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const selected = source || sources[0]?.indexId || "";

  async function inspect(afterId = 0) {
    setBusy(true);
    setError("");
    try {
      setReport(await api.corpusIntegrity(selected, afterId));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <ToneCard tone="sage" title="Integridade por obra" icon={<Shield size={14} />}>
      <div className="flex flex-wrap gap-2">
        <select aria-label="Obra para diagnosticar" className="min-w-0 rounded-lg border border-line bg-paper px-2 text-sm"
          value={selected} disabled={busy} onChange={(e) => { setSource(e.target.value); setReport(null); setError(""); }}>
          {sources.map((item) => <option key={item.indexId} value={item.indexId}>{item.label}</option>)}
        </select>
        <button type="button" className="rounded-lg border border-line px-3 py-1.5 text-sm text-ink disabled:opacity-50"
          disabled={!selected || busy} onClick={() => void inspect()}>{busy ? "Conferindo…" : "Conferir amostra"}</button>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-[var(--tone-rose-fg)]">{error}</p>}
      {report && <div className="mt-3 space-y-1 text-sm text-muted">
        <p>{report.edition || "Edição não informada"} · {report.registered ?? "Total desconhecido"} registros no índice léxico</p>
        <p>{report.readable} de {report.inspected} textos legíveis nesta amostra · {report.pageUnknown} com página desconhecida</p>
        <p>{VECTORS[report.vector] ?? report.vector}</p>
        {!!report.issues.length && <ul className="list-disc pl-5">
          {report.issues.map((issue, i) => <li key={i}>§{issue.row || "?"} · {issue.type === "texto_vazio" ? "Texto vazio" : "Identificador inválido"}</li>)}
        </ul>}
        {report.nextAfterId != null && <button type="button" disabled={busy}
          className="mt-2 rounded-lg border border-line px-3 py-1.5 text-sm text-ink"
          onClick={() => void inspect(report.nextAfterId!)}>Próxima amostra</button>}
      </div>}
    </ToneCard>
  );
}
