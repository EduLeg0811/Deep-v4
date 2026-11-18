import { Workflow } from "lucide-react";
import type { OrchTab, Orchestration } from "../../lib/types";
import { ToneCard } from "../ui";

const TABS: [OrchTab, string][] = [
  ["terminologia", "Terminologia"], ["familia", "Família Léxica"], ["compreensao", "Compreensão"],
  ["interrelacoes", "Interrelações"], ["semantica", "Busca semântica"], ["vitrines", "Verbetes e Pensatas"],
  ["perguntas", "Perguntas"], ["blocos", "Lentes dos blocos"],
];
// as lentes dos blocos (1.6.003); as das analogias são das pesquisas antigas
const BLOCKS: Record<string, string> = {
  desambiguacao: "Desambiguação", antonimologia: "Antonimologia", autopesquisa: "Autopesquisa",
  especialidades: "Especialidades", analogias_campos: "Especialidades conscienciológicas",
  analogias_parafatos: "Parafatos", analogias_atributos: "Atributos", analogias_antagonicos: "Antagônicos",
};

/** Visão geral: o que cada aba estudou, segundo o orquestrador (a tabela de regras e, por cima, o diretor de IA). */
export function OrchestrationCard({ orch }: { orch: Orchestration }) {
  const ai = orch.fonte === "diretor";
  const secs = ai && orch.ms ? ` · ${(orch.ms / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s` : "";
  return (
    <ToneCard tone="indigo" title="Como a pesquisa foi organizada" icon={<Workflow size={14} />} audit="orquestracao"
      aside={<span className="text-xs text-muted">{ai ? `Diretor de IA · ${orch.modelo ?? "gpt-6.1-sol"}` : "Tabela de regras"}{secs}</span>}>
      {orch.erro && <p className="mb-2 text-[12.5px] text-muted">Sem o diretor ({orch.erro}): valeu a tabela de regras.</p>}
      <dl className="grid gap-x-4 gap-y-2.5 text-[13px] sm:grid-cols-[10rem_1fr]">
        {TABS.map(([key, label]) => {
          const t = orch.abas[key];
          if (!t) return null;
          const lenses = Object.entries(t.lentes ?? {});
          if ((key === "perguntas" && !t.lista?.length) || (key === "blocos" && !lenses.length)) return null;
          const what = t.termos?.join(", ") || t.objetivo || t.consulta || t.foco || t.prioridades?.join(", ") || "";
          return (
            <div key={key} className="contents">
              <dt className="font-medium text-ink-soft">
                {label}
                {t.origem === "diretor" && <span className="ml-1.5 rounded-full bg-[var(--tone-bg)] px-1.5 py-px text-[10.5px] font-normal text-[var(--tone)]">IA</span>}
              </dt>
              <dd className="min-w-0 text-ink-soft">
                {t.escopo && <span className="text-muted">{t.escopo}{what ? " · " : ""}</span>}
                {what}
                {t.definicao && <span className="block text-[12.5px] text-ink-soft">{t.definicao}</span>}
                {!!t.lista?.length && (
                  <ol className="list-decimal pl-5">{t.lista.map((q) => <li key={q}>{q}</li>)}</ol>
                )}
                {lenses.map(([k, v]) => (
                  <span key={k} className="block"><span className="text-muted">{BLOCKS[k] ?? k}:</span> {v}</span>
                ))}
                {t.porque && <span className="block text-[12px] text-muted italic">{t.porque}</span>}
              </dd>
            </div>
          );
        })}
      </dl>
    </ToneCard>
  );
}
