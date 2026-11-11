import { Compass } from "lucide-react";
import type { SenseInfo } from "../lib/types";
import { InfoTip, ToneCard } from "./ui";

/** Sem verbete, glossário nem parágrafo que defina o termo: o que a instrução dos cards diz no lugar do Sentido. */
export const EMPTY_SENSE = "Sem verbete, sem glossário e sem parágrafo do corpus que defina o termo: os cards tiram o sentido da própria base.";

/** A origem do Sentido de base, em uma frase. */
export function senseOrigin(sense: Pick<SenseInfo, "origins" | "base">): string {
  const labels = sense.origins.map((o) => o.label);
  if (!sense.base || !labels.length) return EMPTY_SENSE;
  return `Vem ${labels.join(" e ")}.`;
}

const GROUP_DOT: Record<SenseInfo["readers"][number]["group"], string> = {
  completo: "bg-[var(--tone)]", base: "bg-[var(--tone)] opacity-50", proprio: "bg-[var(--tone-amber-fg)]", nao: "bg-line",
};

/** 1.5.003: o card «Sentido» da aba Canônica: a ficha de identificação do termo que os cards leram, as notas que a
 *  completam e quem a lê. */
export function SenseCard({ sense }: { sense: SenseInfo }) {
  return (
    <ToneCard tone="indigo" icon={<Compass size={14} />} title="Sentido" collapsible
      aside={<InfoTip label="O que é o Sentido">
        A ficha de identificação do termo: o mesmo texto para todos que o recebem. Diz qual é o termo e em que sentido
        o corpus o usa, para os cards lerem a base por essa lente. Não é um resumo da base nem do dossiê. Os trechos de
        que ele vem também entram fixos na base canônica.
      </InfoTip>}>
      <p className="mb-2 text-[12.5px] leading-snug text-muted">{senseOrigin(sense)}</p>
      {!!sense.base && (
        <div className="max-h-64 overflow-y-auto rounded-md border border-[var(--tone-bd)] bg-surface p-3
          text-[13px] leading-relaxed whitespace-pre-line">{sense.base}</div>
      )}
      {!!sense.notes.length && (
        <div className="mt-3 space-y-2">
          <p className="text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">Notas que completam o Sentido</p>
          {sense.notes.map((n) => (
            <div key={n.key} className="rounded-md border border-dashed border-line p-2.5 text-[12.5px] leading-snug">
              <span className="font-semibold">{n.label}.</span> <span className="text-muted">{n.text}</span>
            </div>
          ))}
        </div>
      )}
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {sense.readers.map((g) => (
          <div key={g.group}>
            <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">
              <span className={`inline-block size-2 rounded-full ${GROUP_DOT[g.group]}`} aria-hidden />{g.label}
            </p>
            <ul className="space-y-1 text-[12.5px] leading-snug">
              {g.items.map((it) => (
                <li key={it.name}><span className="font-medium">{it.name}</span>
                  <span className="text-muted">: {it.how}</span></li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </ToneCard>
  );
}
