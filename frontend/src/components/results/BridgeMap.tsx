import { useState } from "react";
import { cx } from "../ui";

/** Uma ponte no gráfico: o termo, os números com cada conceito e para qual deles pende (-1: sem diferença clara). */
export type BridgeRow = { term: string; display: string; a: { together: number; lift: number }; b: { together: number; lift: number }; lean: number; pri: boolean };

/** Que parte dos parágrafos do conceito traz o termo, em %. A razão entre os dois lados é a mesma das ligações
 *  acima do acaso (o acaso do termo é o mesmo nos dois), então a barra mais longa é a do conceito para o qual ele pende. */
export function share(together: number, paragraphs: number): number {
  return paragraphs ? (100 * together) / paragraphs : 0;
}

const pct = (v: number) => `${v.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
const nf = (n: number) => n.toLocaleString("pt-BR", { maximumFractionDigits: 1 });
const SIDE = ["clay", "teal"] as const;

/** A leitura de uma ponte por extenso (o quadro que aparece ao passar o mouse ou focar). */
export function bridgeSentence(r: BridgeRow, names: [string, string], totals: [number, number]): string {
  const side = (i: 0 | 1) => {
    const x = i ? r.b : r.a;
    return `em ${nf(x.together)} dos ${nf(totals[i])} parágrafos de ${names[i]} (${pct(share(x.together, totals[i]))}, ${nf(x.lift)}× o acaso)`;
  };
  const near = Math.max(r.a.lift, r.b.lift) < 1.5 * Math.min(r.a.lift, r.b.lift);
  const lean = r.lean !== -1 ? `anda mais com ${names[r.lean]}`
    : near ? "anda por igual com os dois"
    : `a diferença é pequena demais para dizer com qual anda mais (${nf(r.a.together)} e ${nf(r.b.together)} parágrafos)`;
  return `aparece ${side(0)} e ${side(1)}: ${lean}.`;
}

/** Pontes entre dois conceitos em barras espelhadas: o nome no centro, à esquerda a parte dos parágrafos do primeiro
 *  conceito que traz o termo, à direita a do segundo. A ordem de cima para baixo é a da lista (força ou A–Z). */
export function BridgeMap({ names, totals, rows, open, onPick }: {
  names: [string, string]; totals: [number, number]; rows: BridgeRow[]; open?: string; onPick: (term: string) => void;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const most = Math.max(0.1, ...rows.flatMap((r) => [share(r.a.together, totals[0]), share(r.b.together, totals[1])]));
  const shown = rows.find((r) => r.term === (hover ?? open));

  const bar = (r: BridgeRow, i: 0 | 1) => {
    const v = share((i ? r.b : r.a).together, totals[i]);
    const weak = r.lean !== -1 && r.lean !== i;  // o lado para o qual o termo não pende fica mais claro
    return (
      <div className={cx("flex items-center gap-1.5", !i && "flex-row-reverse")}>
        <div className="h-3 rounded-[3px]"
          style={{ width: `${(v / most) * 82}%`, minWidth: 2, background: `var(--tone-${SIDE[i]}-fg)`, opacity: weak ? 0.4 : 0.85 }} />
        <span className="shrink-0 text-[11px] text-muted tabular-nums">{pct(v)}</span>
      </div>
    );
  };

  return (
    <div onMouseLeave={() => setHover(null)}>
      <div className="mb-1 grid grid-cols-[minmax(0,1fr)_minmax(7rem,11rem)_minmax(0,1fr)] items-end gap-x-2 text-[12px] text-muted">
        <div className="text-right">
          % dos parágrafos de <b style={{ color: "var(--tone-clay-fg)" }}>{names[0]}</b> ({nf(totals[0])})
        </div>
        <div />
        <div>
          % dos parágrafos de <b style={{ color: "var(--tone-teal-fg)" }}>{names[1]}</b> ({nf(totals[1])})
        </div>
      </div>
      <div role="list">
        {rows.map((r, i) => {
          const on = open === r.term;
          // nas últimas linhas o quadro abre para cima: abaixo, o card o cortava
          const up = i >= 3 && i >= rows.length - 3;
          return (
            <div key={r.term} role="listitem" className="relative">
              <button type="button" onClick={() => onPick(r.term)}
                onMouseEnter={() => setHover(r.term)} onFocus={() => setHover(r.term)} onBlur={() => setHover(null)}
                aria-label={`${r.display}: ${bridgeSentence(r, names, totals)} Clique para ler os parágrafos.`}
                className={cx("grid w-full grid-cols-[minmax(0,1fr)_minmax(7rem,11rem)_minmax(0,1fr)] items-center gap-x-2 rounded-md py-[3px] text-left",
                  "hover:bg-[var(--tone-bg)] focus-visible:bg-[var(--tone-bg)] focus-visible:outline-none", on && "bg-[var(--tone-bg)]")}>
                {bar(r, 0)}
                <span className={cx("truncate text-center text-[13px]", r.pri || on ? "font-semibold" : "", on ? "text-[var(--tone)]" : "text-ink")}>
                  {r.display}
                </span>
                {bar(r, 1)}
              </button>
              {/* flutua sob a linha, sem empurrar as de baixo (as linhas não pulam enquanto o mouse passa) */}
              {shown?.term === r.term && (
                <p className={cx(up ? "bottom-full mb-0.5" : "top-full mt-0.5", "pointer-events-none absolute left-1/2 z-10 w-[min(36rem,100%)] -translate-x-1/2 rounded-lg border border-[var(--tone-bd)] bg-surface px-3 py-2 text-[12.5px] leading-snug text-ink-soft shadow-md")}>
                  <b className="font-semibold text-ink">{r.display}</b> {bridgeSentence(r, names, totals)}
                  {r.pri && <span className="text-[var(--tone)]"> Prioridade do orquestrador.</span>}
                  {!on && <span className="text-muted"> Clique para ler os parágrafos.</span>}
                </p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
