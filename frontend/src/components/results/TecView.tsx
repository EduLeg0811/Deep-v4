import { useState } from "react";
import { api } from "../../lib/api";
import { useAddCitations } from "../../lib/citations";
import { InlineCorpus } from "../../lib/text";
import type { JobStatus, Research, ResearchResult } from "../../lib/types";
import { ToneCard } from "../ui";
import { ResultsLayout } from "../ViewMode";

const CATEGORY_PREVIEW_LIMIT = 12;

type TecState = "conferida" | "incerta" | "indisponivel";

interface Occurrence {
  term: string;
  technique: string;
  excerpt: string;
  state: TecState;
  citation: string;
  source: string;
  row: number;
}

function tecStateOf(label: { incerto: boolean; estado?: TecState }): TecState {
  return label.estado ?? (label.incerto ? "incerta" : "conferida");
}

function tecStateBadge(state: TecState): string | null {
  if (state === "indisponivel") return "Verificação indisponível";
  if (state === "incerta") return "Classificação incerta";
  return null;
}

export function TecView({ inventories, openNotebook, status, research, onSaved }: {
  inventories: ResearchResult["inventarios"];
  openNotebook: () => void;
  status: JobStatus;
  research?: Pick<Research, "id" | "term" | "result">;
  onSaved?: (id: string) => Promise<void>;
}) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const terms = research?.result?.parts?.map((p) => p.term) ?? (research ? [research.term] : []);
  const [selectedTerm, setSelectedTerm] = useState(terms[0] ?? research?.term ?? "");
  const activeTerm = terms.includes(selectedTerm) ? selectedTerm : (terms[0] ?? research?.term ?? "");
  const addCitations = useAddCitations();
  const activeInv = activeTerm ? inventories?.[activeTerm] : undefined;
  const canExtract = Boolean(
    research && status === "done" && activeTerm
    && (!activeInv || !activeInv.tecVersion || activeInv.batches.length < activeInv.batchCount),
  );

  async function extractTec() {
    if (!research || !activeTerm || busy) return;
    setBusy(true);
    setError("");
    try {
      const restart = Boolean(activeInv && !activeInv.tecVersion);
      const resp = await api.advanceTechniqueInventory(research.id, activeTerm, true, restart, "canon");
      addCitations?.(resp.citations);
      if (onSaved) await onSaved(research.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const groups = new Map<string, Occurrence[]>();
  const saved = Object.values(inventories ?? {});
  for (const inventory of saved) {
    for (const item of inventory.itens) {
      for (const ref of item.evidencias) {
        for (const label of ref.tec ?? []) {
          const group = groups.get(label.funcao) ?? [];
          group.push({
            term: inventory.term, technique: item.nome, excerpt: label.excerto,
            state: tecStateOf(label), citation: ref.citation, source: ref.source, row: ref.row,
          });
          groups.set(label.funcao, group);
        }
      }
    }
  }

  return (
    <div className="space-y-4">
      {saved.map((inv) => (
        <p key={inv.term} className="text-sm text-muted">
          <strong className="text-ink">{inv.term}</strong> · {inv.acepcao} · {inv.tecVersion
            ? inv.state === "parcial" ? `Levantamento TEC parcial (${inv.tecVersion})` : `Levantamento TEC concluído (${inv.tecVersion})`
            : "Inventário realizado sem classificação TEC"} · {inv.examined} parágrafos examinados · {inv.pending} pendentes
        </p>
      ))}
      {groups.size === 0 && <p className="text-sm text-ink-soft">{status !== "done"
        ? status === "running" ? "Pesquisa em andamento. O inventário fica disponível no Caderno após a conclusão."
          : "A pesquisa terminou antes da conclusão do levantamento TEC."
        : saved.some((inv) => inv.tecVersion)
          ? "Nenhuma função TEC registrada nos parágrafos examinados."
          : saved.length ? "Nenhuma função TEC salva nesta pesquisa."
          : "Para criar os primeiros TEC, abra o Inventário de Técnicas no Caderno e marque “Incluir funções TEC” antes de iniciar."}</p>}
      {status === "done" && (
        <div className="flex flex-wrap items-center gap-2">
          {terms.length > 1 && (
            <select
              className="rounded-lg border border-line bg-paper px-2 py-1.5 text-sm text-ink"
              value={activeTerm}
              disabled={busy}
              onChange={(e) => setSelectedTerm(e.target.value)}
            >
              {terms.map((t) => <option key={t}>{t}</option>)}
            </select>
          )}
          {canExtract && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void extractTec()}
              className="rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3 py-1.5 text-sm font-medium text-[var(--tone)] hover:brightness-[0.97] disabled:opacity-50"
            >
              {busy
                ? "Extraindo funções TEC…"
                : activeInv?.tecVersion
                  ? "Ler próximo lote TEC"
                  : "Extrair funções TEC (Base Canônica)"}
            </button>
          )}
          <button type="button" onClick={openNotebook}
            className="rounded-lg border border-line px-3 py-1.5 text-sm text-clay hover:bg-line/50">Abrir Caderno</button>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-[var(--tone-rose-fg)]">{error}</p>}
      <ResultsLayout>
        {Array.from(groups).sort(([a], [b]) => a.localeCompare(b, "pt-BR")).map(([category, entries]) => {
          const isOpen = !!expanded[category];
          const shown = isOpen ? entries : entries.slice(0, CATEGORY_PREVIEW_LIMIT);
          return (
            <ToneCard key={category} tone="lav" title={category.charAt(0).toLocaleUpperCase("pt-BR") + category.slice(1)}
              aside={<span className="text-xs text-muted">{entries.length}</span>}>
              <ul className="divide-y divide-line">
                {shown.map((entry, index) => {
                  const badge = tecStateBadge(entry.state);
                  return (
                    <li key={index} className="space-y-1 py-3 first:pt-0 last:pb-0">
                      <h4 className="font-medium text-ink">{entry.technique}</h4>
                      <p className="text-xs text-muted">{entry.term}{badge && ` · ${badge}`}</p>
                      <blockquote className="border-l border-line pl-3 text-sm text-ink-soft">{entry.excerpt}</blockquote>
                      <p className="text-xs text-muted">{entry.source} · §{entry.row} <InlineCorpus text={`[${entry.citation}]`} /></p>
                    </li>
                  );
                })}
              </ul>
              {entries.length > CATEGORY_PREVIEW_LIMIT && (
                <button type="button" onClick={() => setExpanded((cur) => ({ ...cur, [category]: !cur[category] }))}
                  className="mt-3 text-xs text-clay hover:underline">
                  {isOpen ? "Mostrar menos" : `Mostrar todas (${entries.length})`}
                </button>
              )}
            </ToneCard>
          );
        })}
      </ResultsLayout>
    </div>
  );
}
