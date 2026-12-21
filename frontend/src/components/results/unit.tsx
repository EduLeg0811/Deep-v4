import { CornerDownRight, Link2 } from "lucide-react";
import { useState } from "react";
import type { HybridItem } from "../../lib/hybrid";
import { CorpusText, formatEcAllParagraph } from "../../lib/text";
import type { UnitContext, UnitContextPart } from "../../lib/types";

/** As partes do contexto de um trecho semântico, na ordem em que a tela as mostra, com o rótulo de cada uma. */
export const CONTEXT_PARTS: [keyof UnitContext, string][] = [
  ["definition", "Definologia"],
  ["intro", "Enunciado"],
  ["group", "Grupo"],
  ["question", "Pergunta"],
  ["answer", "Resposta"],
];

/** Até quantos caracteres uma parte do contexto aparece aberta; acima disso, recolhida com «ver mais». */
export const CONTEXT_OPEN_MAX = 200;

/** O começo do texto, até `max` caracteres (contados por code point), cortado no último espaço e com reticências. */
export function clip(text: string, max: number): string {
  const chars = Array.from(text);
  if (chars.length <= max) return text;
  const head = chars.slice(0, max).join("");
  const cut = head.lastIndexOf(" ");
  return `${(cut > max / 2 ? head.slice(0, cut) : head).trimEnd()}…`;
}

function ContextPart({ label, part, re }: { label: string; part: UnitContextPart; re?: RegExp | null }) {
  const [open, setOpen] = useState(false);
  const long = Array.from(part.text.replace(/\*+/g, "")).length > CONTEXT_OPEN_MAX;
  return (
    <div className="unit-ctx border-l-2 border-line pl-2.5 text-muted">
      <span className="block text-[10.5px] font-semibold tracking-wide uppercase"
        title={part.row != null ? `§ ${part.row}` : undefined}>{label}</span>
      <CorpusText text={long && !open ? clip(part.text, CONTEXT_OPEN_MAX) : part.text} re={re} />
      {long && (
        <button type="button" className="text-[11px] text-muted underline decoration-dotted hover:text-clay"
          onClick={() => setOpen((o) => !o)}>{open ? "ver menos" : "ver mais"}</button>
      )}
    </div>
  );
}

/** O que situa o trecho (a Definologia, o enunciado da lista, a pergunta…), acima dele e subordinado a ele. */
export function UnitContextLines({ context, re }: { context?: UnitContext; re?: RegExp | null }) {
  const parts = CONTEXT_PARTS.filter(([k]) => context?.[k]?.text.trim());
  if (!parts.length) return null;
  return (
    <div className="mb-1.5 space-y-1">
      {parts.map(([k, label]) => <ContextPart key={k} label={label} part={context![k]!} re={re} />)}
    </div>
  );
}

/** O selo da camada: «trecho» na parte de um parágrafo, «bloco» nos parágrafos consecutivos; o parágrafo inteiro
 *  não tem selo. */
export function UnitBadge({ unit }: { unit?: HybridItem["unit"] }) {
  const rows = (unit?.spans ?? []).map((s) => s.row);
  const badge = "inline-flex items-center rounded-full border border-line px-2 py-0.5 text-[10.5px] text-muted";
  if (unit?.layer === "L0") {
    return (
      <span className={badge} title="O trecho é parte de um parágrafo mais longo">
        trecho{rows.length ? ` · parte do § ${rows[0]}` : ""}
      </span>
    );
  }
  if (unit?.layer === "L2") {
    const first = rows[0], last = rows[rows.length - 1];
    return (
      <span className={badge} title="O trecho junta parágrafos consecutivos da obra">
        bloco{rows.length ? ` · §§ ${first}${last !== first ? `–${last}` : ""}` : ""}
      </span>
    );
  }
  return null;
}

/** Formata um conjunto ordenado de números de parágrafo de forma compacta (§ 12 ou §§ 12–14). */
function fmtRows(rows: number[]): string {
  const sorted = [...new Set(rows)].sort((a, b) => a - b);
  if (sorted.length <= 1) return sorted.length ? `§ ${sorted[0]}` : "";
  const first = sorted[0], last = sorted[sorted.length - 1];
  return last - first === sorted.length - 1 ? `§§ ${first}–${last}` : `§§ ${sorted.join(", ")}`;
}

const STRICT_DEPS = new Set(["depends", "continues", "fragment"]);

/** Indicador discreto de ligação do parágrafo no corpus, distinguindo dependência estrita de continuidade de ideia. */
export function ContinuityBadge({ row, contextRows, leadRow, hasLeadText = false, continuity, dependency, className = "" }: {
  row?: number | null;
  contextRows?: number[];
  leadRow?: number;
  hasLeadText?: boolean;
  continuity?: string;
  dependency?: string;
  className?: string;
}) {
  const cont = (continuity ?? "").trim().toLowerCase();
  const dep = (dependency ?? "").trim().toLowerCase();
  if (dep === "uncertain" && (!cont || cont === "independent")) return null;

  const rows = (contextRows ?? []).filter((r) => Number.isFinite(r));
  const isListItem = leadRow != null && leadRow !== row;
  const others = rows.filter((r) => r !== row && r !== leadRow);
  const prev = row != null ? others.filter((r) => r < row) : [];
  const next = row != null ? others.filter((r) => r > row) : [];

  const depBadge = `inline-flex items-center gap-1 rounded-full border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)]/80 px-2 py-0.5 text-[10.5px] font-medium text-[var(--tone-amber-fg)] tabular-nums ${className}`.trim();
  const contBadge = `inline-flex items-center gap-1 rounded-full border border-line/85 bg-paper/75 px-2 py-0.5 text-[10.5px] font-medium text-muted tabular-nums ${className}`.trim();

  // 1. Dependência estrita: o parágrafo precisa do anterior para ser plenamente entendido.
  if (STRICT_DEPS.has(dep)) {
    const base = dep === "continues"
      ? `retoma ${prev.length ? fmtRows(prev) : "§ anterior"}`
      : `depende de ${prev.length ? fmtRows(prev) : "§ anterior"}`;
    const label = next.length ? `${base} · segue no ${fmtRows(next)}` : base;
    const tip = "Este parágrafo depende do anterior para compreensão plena. Clique para ler o contexto no painel.";
    return (
      <span className={depBadge} title={tip}>
        <CornerDownRight size={10} className="shrink-0 opacity-85" aria-hidden />
        <span>{label}</span>
      </span>
    );
  }

  // 2. Continuidade / desenvolvimento de ideia: parágrafo autônomo em sequência.
  if (dep === "develops") {
    const label = prev.length && next.length
      ? `desenvolve ideia · ${fmtRows(rows)}`
      : prev.length
        ? `desenvolve ${fmtRows(prev)}`
        : "desenvolve ideia anterior";
    const tip = "Continuidade de ideia: desenvolve o parágrafo anterior, mantendo leitura autônoma. Clique para ler a sequência no painel.";
    return (
      <span className={contBadge} title={tip}>
        <Link2 size={10} className="shrink-0 opacity-75" aria-hidden />
        <span>{label}</span>
      </span>
    );
  }

  if (cont === "to_next" && !prev.length) {
    const label = next.length ? `segue no ${fmtRows(next)}` : "continua no próximo §";
    return (
      <span className={contBadge} title="A ideia deste parágrafo continua no próximo. Clique para ler a sequência no painel.">
        <Link2 size={10} className="shrink-0 opacity-75" aria-hidden />
        <span>{label}</span>
      </span>
    );
  }

  if (others.length > 0) {
    const label = prev.length && next.length
      ? `continuidade · ${fmtRows(rows)}`
      : prev.length
        ? `continua de ${fmtRows(prev)}`
        : next.length
          ? `segue no ${fmtRows(next)}`
          : `continuidade · ${fmtRows(rows)}`;
    const tip = `Parágrafo ligado a outros por continuidade (${fmtRows(rows)}). Clique para ler a sequência no painel.`;
    return (
      <span className={contBadge} title={tip}>
        <Link2 size={10} className="shrink-0 opacity-75" aria-hidden />
        <span>{label}</span>
      </span>
    );
  }

  // 3. Item de listagem sem texto de enunciado disponível (pesquisas antigas).
  if (isListItem && !hasLeadText) {
    return (
      <span className={contBadge} title={`Item de listagem ligado ao enunciado (§ ${leadRow}). Clique para ler no painel.`}>
        <Link2 size={10} className="shrink-0 opacity-75" aria-hidden />
        <span>listagem · enunciado § {leadRow}</span>
      </span>
    );
  }
  return null;
}

export function ResultText({ re, leadClass, ...paragraph }: Pick<HybridItem, "indexId" | "recordId" | "title" | "text" | "row"> & {
  re?: RegExp | null;
  leadClass?: string;
  startsAtParagraph?: boolean;
}) {
  return <CorpusText text={formatEcAllParagraph(paragraph)} re={re} leadClass={leadClass} />;
}

/** O texto do trecho; no bloco (L2), um parágrafo por vez, separados e com o número de cada um. */
export function UnitText({ it, re }: { it: HybridItem; re?: RegExp | null }) {
  if (it.origin === "lexica") return <ResultText {...it} re={re} />;
  if (it.unit?.layer !== "L2") return <ResultText {...it} re={re} startsAtParagraph={!it.unit?.spans?.[0]?.start} />;
  const paras = it.text.split(/\n\s*\n/).map((s) => s.trim()).filter(Boolean);
  const spans = it.unit.spans?.length === paras.length ? it.unit.spans : undefined;
  const rows = spans?.map((s) => s.row);
  const anchor = rows?.findIndex((row) => row === it.row) ?? -1;
  return (
    <div className="space-y-2">
      {paras.map((p, i) => (
        <div key={i} className={i > 0 ? "border-t border-dashed border-line pt-2" : undefined}>
          {rows && <div className="text-[10.5px] text-muted tabular-nums">§ {rows[i]}</div>}
          <ResultText {...it} recordId={i === Math.max(anchor, 0) ? it.recordId : undefined}
            text={p} re={re} startsAtParagraph={!spans?.[i]?.start} />
        </div>
      ))}
    </div>
  );
}
