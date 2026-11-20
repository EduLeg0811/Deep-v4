import { Crosshair } from "lucide-react";
import type { FocusResult } from "../../lib/types";
import { Markdown, ToneCard } from "../ui";
import { Skeleton } from "./shared";

/** Visão geral: a resposta ao foco da consulta (área, contexto ou pergunta), pelos trechos do corpus que tratam dele. */
export function FocusCard({ focus, running }: { focus: FocusResult; running: boolean }) {
  const reading = focus.reading;
  const read = reading && ("blocos" in reading
    ? (reading.blocos > 0 ? `${reading.blocos} blocos lidos` : "")
    : (reading.chosen > 0 ? `${reading.chosen} trechos sobre o foco` : ""));
  return (
    <ToneCard tone="teal" title="Foco da pesquisa" icon={<Crosshair size={14} />} audit="foco"
      aside={read ? <span className="text-xs text-muted">{read}</span> : undefined}>
      <p className="mb-3 text-[13.5px] leading-relaxed text-ink-soft italic">
        {focus.intencao}
        {focus.recorte && <span className="ml-2 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-[11.5px] text-[var(--tone)] not-italic">{focus.recorte}</span>}
      </p>
      {focus.content ? <Markdown>{focus.content}</Markdown>
        : !focus.done && running ? <Skeleton lines={5} />
          : <p className="text-sm text-muted">{focus.note || focus.error || "Indisponível."}</p>}
    </ToneCard>
  );
}
