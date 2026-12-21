import type { HybridItem } from "../../lib/hybrid";
import { CorpusText, formatEcAllParagraph } from "../../lib/text";
import type { UnitContext } from "../../lib/types";
import { MetaLine } from "../ui";

const CONTEXT_PARTS: [keyof UnitContext, string][] = [
  ["definition", "Definologia"],
  ["intro", "Enunciado"],
  ["group", "Grupo"],
  ["question", "Pergunta"],
  ["answer", "Resposta"],
];

const BADGE = "inline-block rounded-full border border-line px-1.5 py-px text-[10.5px] leading-4 text-muted";

export function lexicalContext({ leadRow, leadText, question, row }: Pick<HybridItem, "leadRow" | "leadText" | "question" | "row">): UnitContext {
  return {
    ...(leadText?.trim() && leadRow !== row ? { intro: { row: leadRow, text: leadText } } : {}),
    ...(question?.trim() ? { question: { text: question } } : {}),
  };
}

/** Textos de apoio guardados na pesquisa que o painel ainda não recebeu do corpus. */
export function UnitContextText({ context, shownRows, re }: { context?: UnitContext; shownRows: number[]; re?: RegExp | null }) {
  const parts = CONTEXT_PARTS.flatMap(([key, label]) => {
    const part = context?.[key];
    return part?.text.trim() && (part.row == null || !shownRows.includes(part.row)) ? [{ key, label, part }] : [];
  });
  if (!parts.length) return null;
  return (
    <div className="mt-[calc(0.75rem*var(--prose-pgap,1))] space-y-[calc(0.5rem*var(--prose-pgap,1))] border-t border-line/60 pt-[calc(0.75rem*var(--prose-pgap,1))]">
      {parts.map(({ key, label, part }) => (
        <div key={key} className="border-l-2 border-line bg-surface pl-2.5 text-ink">
          <div className="text-[11px] font-medium text-muted">{label}{part.row != null && ` · § ${part.row}`}</div>
          <CorpusText text={part.text} re={re} />
        </div>
      ))}
    </div>
  );
}

type Badge = { label: string; detail?: string; strict?: boolean };

function Indicator({ label, detail, strict }: Badge) {
  const className = strict
    ? BADGE + " border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)]/45 text-[var(--tone-amber-fg)]"
    : BADGE;
  return <span className={className} title={detail}>{label}</span>;
}

type ResultBadgeItem = Pick<HybridItem, "row" | "contextRows" | "leadRow" | "continuity" | "dependency" | "unit">;
type ResultBadgeContext = { item: ResultBadgeItem; context: UnitContext };

const STRICT_DEPS = new Set(["depends", "continues", "fragment"]);

/** Relações aparecem como rótulos curtos, com a direção disponível no título. */
function continuityBadge({ row, contextRows, leadRow, continuity, dependency }: Omit<ResultBadgeItem, "unit">): Badge | null {
  const cont = (continuity ?? "").trim().toLowerCase();
  const dep = (dependency ?? "").trim().toLowerCase();
  if (dep === "uncertain" && (!cont || cont === "independent")) return null;
  const rows = (contextRows ?? []).filter(Number.isFinite);
  const others = rows.filter((r) => r !== row && r !== leadRow);
  const prev = row != null ? others.filter((r) => r < row) : [];
  const next = row != null ? others.filter((r) => r > row) : [];

  if (STRICT_DEPS.has(dep)) {
    const label = dep === "continues" ? "Retoma" : "Depende de";
    const detail = `${dep === "continues" ? "Retoma o trecho anterior" : "Depende do trecho anterior"}${next.length ? " e segue no próximo" : ""}`;
    return { label, detail, strict: true };
  }

  if (dep === "develops" || cont === "to_next" || others.length) {
    const detail = prev.length && next.length ? "Ligado ao trecho anterior e ao próximo"
      : prev.length ? "Continua do trecho anterior"
      : next.length ? "Segue no próximo trecho"
      : dep === "develops" ? "Desenvolve a ideia anterior" : "Continua no próximo trecho";
    return { label: "Continuidade", detail };
  }
  return null;
}

export function ContinuityBadge(props: Omit<ResultBadgeItem, "unit">) {
  const badge = continuityBadge(props);
  return badge && <Indicator {...badge} />;
}

function resultBadges({ item, context }: ResultBadgeContext): Badge[] {
  const badges: Badge[] = [];
  if (item.unit?.layer === "L0") badges.push({ label: "Recorte", detail: "Parte de um parágrafo" });
  if (item.unit?.layer === "L2") badges.push({ label: "Bloco", detail: "Abre os parágrafos do bloco" });
  for (const [key, label] of CONTEXT_PARTS) {
    const part = context[key];
    const row = part?.row ?? (key === "intro" && item.leadRow !== item.row ? item.leadRow : undefined);
    if (part?.text.trim() || row != null) badges.push({ label });
  }
  const continuity = continuityBadge({ ...item, leadRow: context.intro?.row ?? item.leadRow });
  if (continuity) badges.push(continuity);
  return badges;
}

export function ResultBadges(props: ResultBadgeContext) {
  return (
    <div className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-1 empty:hidden">
      {resultBadges(props).map((badge) => <Indicator key={badge.label} {...badge} />)}
    </div>
  );
}

export function ListResultFooter({ parts, items }: { parts: string[]; items: ResultBadgeContext[] }) {
  const badges = new Map<string, Badge>();
  for (const badge of items.flatMap(resultBadges)) {
    const previous = badges.get(badge.label);
    if (!previous) badges.set(badge.label, badge);
    else if (previous.detail !== badge.detail) badges.set(badge.label, { ...previous, detail: undefined });
  }
  return (
    <footer className="min-w-0 pt-2">
      <div className="flex min-w-0 items-center gap-x-1.5 overflow-x-auto whitespace-nowrap [&>span]:shrink-0">
        {[...badges.values()].map((badge) => <Indicator key={badge.label} {...badge} />)}
      </div>
      <MetaLine parts={parts} />
    </footer>
  );
}

export function ResultText({ re, leadClass, ...paragraph }: Pick<HybridItem, "indexId" | "recordId" | "title" | "text" | "row"> & {
  re?: RegExp | null;
  leadClass?: string;
  startsAtParagraph?: boolean;
}) {
  return <CorpusText text={formatEcAllParagraph(paragraph)} re={re} leadClass={leadClass} />;
}

/** O recorte do resultado. No L2, o parágrafo pela posição citada, ou o primeiro quando a posição não veio. */
export function UnitText({ it, re }: { it: HybridItem; re?: RegExp | null }) {
  if (it.origin === "lexica") return <ResultText {...it} re={re} />;
  const spans = it.unit?.spans;
  if (it.unit?.layer !== "L2") return <ResultText {...it} re={re} startsAtParagraph={!spans?.[0]?.start} />;
  const paras = it.text.split(/\n\s*\n/).map((s) => s.trim()).filter(Boolean);
  const anchor = spans?.length === paras.length ? spans.findIndex((span) => span.row === it.row) : -1;
  const i = Math.max(anchor, 0);
  return <ResultText {...it} text={paras[i] ?? ""} re={re} startsAtParagraph={!spans?.[i]?.start} />;
}
