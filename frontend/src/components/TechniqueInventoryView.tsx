import { ListChecks } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import { useAddCitations } from "../lib/citations";
import { InlineCorpus } from "../lib/text";
import type { Research, TechniqueInventory } from "../lib/types";
import { ToneCard } from "./ui";

const PAGE_SIZE = 15;
const action = "rounded-lg border border-line px-3 py-1.5 text-sm text-clay hover:bg-line/50 disabled:opacity-50";

export function TechniqueInventoryView({ research, onInventory }: {
  research: Pick<Research, "id" | "term" | "result">;
  onInventory: (inventory: TechniqueInventory) => void;
}) {
  const [inventories, setInventories] = useState(research.result?.inventarios ?? {});
  const terms = research.result?.parts?.map((part) => part.term) ?? [research.term];
  const [term, setTerm] = useState(terms[0] ?? research.term);
  const [tec, setTec] = useState(false);
  const [scope, setScope] = useState<"canon" | "all">("canon");
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const addCitations = useAddCitations();
  const inv = inventories[term];
  const more = !inv || inv.batches.length < inv.batchCount;
  const pages = Math.ceil((inv?.itens.length ?? 0) / PAGE_SIZE);

  async function advance(restart = false) {
    setBusy(true);
    setError("");
    setConflict(false);
    try {
      const response = await api.advanceTechniqueInventory(research.id, term, inv && !restart ? !!inv.tecVersion : tec, restart, scope);
      addCitations?.(response.citations);
      setInventories((current) => ({ ...current, [term]: response.inventory }));
      onInventory(response.inventory);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("inventory_identity_conflict") || msg.includes("identidade diferente")) {
        setConflict(true);
      }
      setError(msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <ToneCard tone="lav" title="Inventário de Técnicas" icon={<ListChecks size={14} />}>
      <div className="flex flex-wrap items-end gap-3">
        {terms.length > 1 && (
          <label className="flex flex-col gap-1 text-sm text-muted">
            Conceito
            <select className="rounded-lg border border-line bg-paper px-2 py-1.5 text-ink"
              value={term} disabled={busy} onChange={(e) => { setTerm(e.target.value); setPage(0); setError(""); }}>
              {terms.map((t) => <option key={t}>{t}</option>)}
            </select>
          </label>
        )}
        {!inv && (
          <>
            <label className="flex flex-col gap-1 text-sm text-muted">
              Escopo
              <select
                className="rounded-lg border border-line bg-paper px-2 py-1.5 text-ink"
                value={scope}
                disabled={busy}
                onChange={(e) => setScope(e.target.value as "canon" | "all")}
              >
                <option value="canon">Base Canônica (ADR 0001)</option>
                <option value="all">Todas as buscas (varredura ampla)</option>
              </select>
            </label>
            <label className="flex items-center gap-2 py-1.5 text-sm text-muted">
              <input type="checkbox" checked={tec} disabled={busy} onChange={(e) => setTec(e.target.checked)} />
              Incluir funções TEC (piloto)
            </label>
          </>
        )}
        {more && <button type="button" className={action} onClick={() => void advance()} disabled={busy}>
          {busy ? "Lendo lote…" : inv ? "Ler próximo lote" : "Começar levantamento"}
        </button>}
      </div>
      {error && (
        <div role="alert" className="mt-2 space-y-2 text-sm text-[var(--tone-rose-fg)]">
          <p>{error}</p>
          {conflict && (
            <button type="button" className={action} disabled={busy} onClick={() => void advance(true)}>
              Iniciar nova versão (preservando a anterior)
            </button>
          )}
        </div>
      )}
      {inv && (
        <>
          <div role="status" className="mt-3 space-y-1 text-sm text-muted">
            <p className="font-medium text-ink">{inv.state === "parcial" ? "Levantamento parcial" : "Levantamento concluído"}</p>
            <p>{inv.term} · {inv.acepcao}</p>
            <p>Obras selecionadas: {inv.sources.join(", ") || "nenhuma"}</p>
            <p>{inv.examined} parágrafos examinados · {inv.pending} pendentes · {inv.itens.length} técnicas sustentadas</p>
            <p>{inv.limit}</p>
            {inv.paused && <p>Leitura pausada pelo {inv.paused === "limite_de_tempo" ? "limite de tempo" : "limite estimado de gasto"}.</p>}
            {inv.attempts.at(-1)?.state === "indisponivel" && <p>A leitura ou a verificação do último lote está indisponível. Tente o lote novamente.</p>}
            {!inv.itens.length && inv.examined > 0 && <p>Nenhuma técnica sustentada entre os parágrafos examinados.</p>}
          </div>
          <ul className="mt-3 divide-y divide-line">
            {inv.itens.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map((item) => (
              <li key={item.id} className="space-y-1 py-3">
                <h4 className="font-medium text-ink">{item.nome}</h4>
                <p className="text-sm text-ink-soft">{item.vinculo}</p>
                {item.procedimento && <p className="text-sm text-ink-soft">{item.procedimento}</p>}
                {item.evidencias.map((ref, index) => (
                  <div key={`${ref.citation}-${index}`} className="border-l border-line pl-3 text-sm text-muted">
                    <p><InlineCorpus text={`[${ref.citation}]`} /> {ref.source} · §{ref.row}</p>
                    <blockquote>{ref.excerto}</blockquote>
                    {ref.nomesEquivalentes?.map((alias, i) => <p key={i}>Nome equivalente: {alias.nome} · {alias.excerto}</p>)}
                    {ref.tec.length > 0 && (
                      <ul className="mt-1 text-xs">
                        {ref.tec.map((label, i) => {
                          const state = label.estado ?? (label.incerto ? "incerta" : "conferida");
                          const suffix = state === "indisponivel" ? " (verificação indisponível)" : state === "incerta" ? " (incerta)" : "";
                          return <li key={i}>{label.funcao}{suffix} · {label.excerto}</li>;
                        })}
                      </ul>
                    )}
                  </div>
                ))}
              </li>
            ))}
          </ul>
          {pages > 1 && (
            <nav aria-label="Páginas do inventário" className="flex flex-wrap items-center gap-3 text-sm text-muted">
              <button type="button" className={action} disabled={page === 0} onClick={() => setPage(page - 1)}>Anterior</button>
              <span>Página {page + 1} de {pages}</span>
              <button type="button" className={action} disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Próxima</button>
            </nav>
          )}
        </>
      )}
    </ToneCard>
  );
}
