/** As pesquisas salvas com estruturas de antes (só leitura): tudo o que o app ainda faz por elas fica aqui, e o
 *  resto do código lê só a estrutura de hoje. O backend traduz os ids (schema.py); aqui ficam os conteúdos que não
 *  têm equivalente atual — o dossiê e os cards anteriores aos blocos (1.6.000), os cards pulados pelo Orquestrador
 *  (até a 1.6.002), as Analogias num módulo só e a Sinonímia que lia o corpus. */
import { type ReactNode } from "react";
import { DossieView } from "../DossieView";
import { ResultsLayout } from "../ViewMode";
import { fold } from "../../lib/text";
import type { ModuleResult } from "../../lib/types";

/** Pesquisas anteriores à 1.4.56: a Sinonímia lia o corpus e citava [T#]; é a atual Sinonimologia (Compreensão). */
export function legacySinonimia(mods: Record<string, ModuleResult>): Record<string, ModuleResult> {
  if (!mods.sinonimia || mods.sinonimologia) return mods;
  const { sinonimia, ...rest } = mods;
  return { ...rest, sinonimologia: { ...sinonimia, label: "Sinonimologia" } };
}

/** Pesquisas antigas guardam as Analogias num módulo só, com um título `###` por bloco: separa nos 4 atuais. */
export function splitLegacyAnalogias(mods: Record<string, ModuleResult>): Record<string, ModuleResult> {
  const old = mods.analogias;
  if (!old?.content || Object.keys(mods).some((k) => k.startsWith("analogias_"))) return mods;
  const keyOf = (h: string) => {
    const t = fold(h);
    return t.includes("especialidade") || t.includes("campo") ? "analogias_campos"
      : t.includes("parafato") ? "analogias_parafatos" : t.includes("atribut") ? "analogias_atributos"
      : t.includes("antagon") ? "analogias_antagonicos" : null;
  };
  const labels: Record<string, string> = {
    analogias_campos: "Especialidades Conscienciológicas", analogias_parafatos: "Parafatos e Fenômenos Correlatos",
    analogias_atributos: "Atributos Conscienciais e Posturas", analogias_antagonicos: "Antonimologia",
  };
  const out: Record<string, ModuleResult> = { ...mods };
  delete out.analogias;
  for (const part of old.content.split(/^#{1,6}\s+/m).slice(1)) {
    const nl = part.indexOf("\n");
    const key = keyOf(nl < 0 ? part : part.slice(0, nl));
    if (key) out[key] = { ...old, label: labels[key], content: (nl < 0 ? "" : part.slice(nl + 1)).trim() };
  }
  return Object.keys(out).some((k) => k.startsWith("analogias_")) ? out : mods;
}

/** Os módulos de uma pesquisa salva, na forma de hoje (as duas traduções acima). */
export function modulosDeHoje(mods: Record<string, ModuleResult>): Record<string, ModuleResult> {
  return splitLegacyAnalogias(legacySinonimia(mods));
}

/** A Compreensão de uma pesquisa anterior aos blocos: o dossiê e os cards de antes, com o aviso. */
export function LegadoCompreensao({ dossie, cards, onResearch }: {
  dossie?: string;
  cards: ReactNode;
  onResearch?: (term: string) => void;
}) {
  return (
    <>
      <ResultsLayout><p className="px-1 text-[12.5px] text-muted">Pesquisa anterior à 1.6.000: o dossiê e os cards de antes. Refaça-a para ter a Compreensão em blocos.</p></ResultsLayout>
      {dossie && <DossieView text={dossie} onResearch={onResearch} />}
      <ResultsLayout>{cards}</ResultsLayout>
    </>
  );
}

/** O card que o Orquestrador pulou (pesquisas até a 1.6.002). */
export function LegadoPulado({ motivo }: { motivo: string }) {
  return <p className="text-sm text-muted">Não gerado: o Orquestrador julgou este card irrelevante para a consulta. <i>{motivo}</i></p>;
}
