import { Check, Copy, Table2 } from "lucide-react";
import { motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { CiteText } from "../lib/citations";
import type { ComparisonTable } from "../lib/types";
import { conceptTone, toneVars } from "../lib/tones";
import { cx, ToneCard } from "./ui";
import { cap } from "../lib/text";

const MISSING_CELL = "— Sem evidência confirmada para esta célula.";

function toMarkdown(parts: string[], t: ComparisonTable) {
  const head = `| Critério | ${parts.map(cap).join(" | ")} |`;
  const sep = `|---|${parts.map(() => "---").join("|")}|`;
  const rows = t.linhas.map((l) => `| ${l.criterio} | ${l.celulas.map((c) => c.replace(/\|/g, "\\|")).join(" | ")} |`);
  const legend = t.linhas.some((row) => row.celulas.includes("—")) ? ["", MISSING_CELL] : [];
  return [`**${t.titulo}**`, "", head, sep, ...rows, ...legend].join("\n");
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      title="Copiar a tabela (Markdown)"
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1400);
        });
      }}
      className="rounded-lg p-1 text-muted transition-colors hover:bg-line/60 hover:text-ink"
    >
      {done ? <Check size={14} className="text-[var(--tone-sage-fg)]" /> : <Copy size={14} />}
    </button>
  );
}

/** Tabelas de cotejo entre os conceitos: critério na 1ª coluna, um conceito por coluna (na cor do conceito). */
export function ComparisonTables({ parts, tables, ms, error, note, skeleton }: {
  parts: string[];
  tables?: ComparisonTable[];
  ms?: number;
  error?: string;
  note?: string;
  /** Se informado e ainda não há tabelas, mostra este esqueleto (a geração está em curso). */
  skeleton?: ReactNode;
}) {
  if (!tables?.length) {
    if (skeleton) {
      return (
        <ToneCard tone="indigo" title="Tabelas comparativas" icon={<Table2 size={14} />}>
          {skeleton}
        </ToneCard>
      );
    }
    const msg = error ? `Tabelas comparativas indisponíveis: ${error}` : note;
    return msg ? <p className="px-1 text-sm text-muted">{msg}</p> : null;
  }
  return (
    <div className="space-y-3">
      {tables.map((t, ti) => (
        <motion.div key={t.titulo} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: ti * 0.05 }}>
          <ToneCard
            tone="indigo"
            title={t.titulo}
            icon={<Table2 size={14} />}
            audit="tabelas"
            aside={
              <span className="flex items-center gap-2">
                {ti === 0 && ms ? <span className="text-[11px] text-muted">{tables.length} tabelas</span> : null}
                <CopyButton text={toMarkdown(parts, t)} />
              </span>
            }
          >
            <div className="-mx-1 overflow-x-auto px-1 pb-1">
              <table className="w-full min-w-[34rem] border-separate border-spacing-0 text-left text-[0.95rem] leading-relaxed">
                <thead>
                  <tr>
                    <th className="sticky left-0 z-10 w-[9.5rem] rounded-tl-xl bg-paper px-3 py-2 text-[11px] font-semibold tracking-wider text-muted uppercase">
                      Critério
                    </th>
                    {parts.map((p, i) => (
                      <th
                        key={p}
                        style={toneVars(conceptTone(i))}
                        className={cx(
                          "border-t-[3px] border-[var(--tone)] bg-[var(--tone-bg)] px-3 py-2 text-[13px] font-semibold text-[var(--tone)]",
                          i === parts.length - 1 && "rounded-tr-xl",
                        )}
                      >
                        <span className="inline-flex items-center gap-2">
                          <span className="size-2 rounded-full bg-[var(--tone)]" />
                          {cap(p)}
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {t.linhas.map((l, li) => (
                    <tr key={l.criterio} className="group/row">
                      <th
                        scope="row"
                        className={cx(
                          "sticky left-0 z-10 px-3 py-2.5 align-top text-[12.5px] font-semibold text-ink",
                          li % 2 ? "bg-paper" : "bg-surface",
                          li === t.linhas.length - 1 && "rounded-bl-xl",
                        )}
                      >
                        {cap(l.criterio)}
                      </th>
                      {l.celulas.map((c, ci) => (
                        <td
                          key={ci}
                          style={toneVars(conceptTone(ci))}
                          className={cx(
                            "border-l border-[var(--tone-bd)]/60 px-3 py-2.5 align-top transition-colors group-hover/row:bg-[var(--tone-bg)]/60",
                            li % 2 ? "bg-paper" : "bg-surface",
                            c === "—" && "text-muted",
                          )}
                        >
                          <CiteText text={c} />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {t.linhas.some((row) => row.celulas.includes("—")) && <p className="mt-2 text-xs text-muted">{MISSING_CELL}</p>}
          </ToneCard>
        </motion.div>
      ))}
    </div>
  );
}
