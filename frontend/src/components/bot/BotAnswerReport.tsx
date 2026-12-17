import { motion } from "motion/react";
import { AlertCircle, BookOpen, CheckCircle2, Filter, Layers, Link2, Sparkles, Search, Zap } from "lucide-react";
import { useMemo, useState } from "react";
import { sourceNickname } from "../../lib/apelidos";
import type { BotMessage, Citation } from "../../lib/types";
import { sourceTone, toneVars, type Tone } from "../../lib/tones";
import { cx } from "../ui";

type ItemFilter = "all" | "cited" | "semantica" | "lexica";

const VIA_META: Record<string, { label: string; tone: Tone }> = {
  lexica: { label: "Léxica", tone: "sky" },
  semantica: { label: "Semântica", tone: "lav" },
  verbete_ancora: { label: "Verbete-âncora", tone: "amber" },
  capitulo_ancora: { label: "Capítulo-âncora", tone: "amber" },
  ontologia: { label: "Ontologia", tone: "sage" },
  canonica: { label: "Base Canônica", tone: "teal" },
};

function StagePill({
  tone,
  icon,
  label,
  value,
  sub,
}: {
  tone: Tone;
  icon: React.ReactNode;
  label: string;
  value: number | string;
  sub?: string;
}) {
  return (
    <div
      style={toneVars(tone)}
      className="flex flex-col justify-between rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-2"
    >
      <div className="flex items-center gap-1 text-[10px] font-semibold tracking-wide text-[var(--tone)] uppercase">
        {icon}
        <span className="truncate">{label}</span>
      </div>
      <div className="mt-1 flex items-baseline gap-1.5">
        <span className="text-lg leading-none font-bold text-ink tabular-nums">{value}</span>
        {sub && <span className="truncate text-[10px] text-muted">{sub}</span>}
      </div>
    </div>
  );
}

export function BotAnswerReport({
  message,
  citations,
  onPickCitation,
}: {
  message: BotMessage;
  citations: Citation[];
  onPickCitation?: (id: string) => void;
}) {
  const [filter, setFilter] = useState<ItemFilter>("all");
  const report = message.retrievalReport;

  const fallbackItems = useMemo(() => {
    const citedSet = new Set(message.citations ?? []);
    const ids = message.retrievedIds?.length ? message.retrievedIds : (message.citations ?? []);
    const byId = new Map(citations.map((c) => [c.id, c]));
    return ids
      .map((id) => byId.get(id))
      .filter((c): c is Citation => Boolean(c))
      .map((c) => ({
        id: c.id,
        indexId: String(c.indexId ?? "").toLowerCase(),
        source: c.source || String(c.indexId ?? "").toUpperCase(),
        title: c.title || "",
        via: "canonica",
        relevance: typeof (c as Citation & { relevance?: number }).relevance === "number"
          ? (c as Citation & { relevance?: number }).relevance!
          : null,
        cited: citedSet.has(c.id),
        expanded: false,
        snippet: (c.text || "").slice(0, 200),
        ...(c.complemento ? { complemento: c.complemento } : {}),
      }));
  }, [message.citations, message.retrievedIds, citations]);

  const items = report?.items ?? fallbackItems;
  const bySource = useMemo(() => {
    if (report?.bySource?.length) return report.bySource;
    const map = new Map<string, { indexId: string; label: string; retrieved: number; cited: number }>();
    for (const it of items) {
      const k = it.indexId || it.source.toLowerCase();
      const cur = map.get(k) ?? { indexId: it.indexId, label: it.source, retrieved: 0, cited: 0 };
      cur.retrieved += 1;
      if (it.cited) cur.cited += 1;
      map.set(k, cur);
    }
    return [...map.values()].sort((a, b) => b.cited - a.cited || b.retrieved - a.retrieved);
  }, [report?.bySource, items]);

  const filteredItems = useMemo(() => {
    if (filter === "cited") return items.filter((i) => i.cited);
    if (filter === "semantica") return items.filter((i) => i.via === "semantica");
    if (filter === "lexica") return items.filter((i) => i.via === "lexica" || i.via.includes("ancora"));
    return items;
  }, [items, filter]);

  const ch = report?.channels;
  const pl = report?.pipeline;
  const lim = report?.limits;

  const lexTotal = (ch?.lexical ?? 0) + (ch?.lexicalEc ?? 0);
  const semTotal = (ch?.semantic ?? 0) + (ch?.semanticBoost ?? 0);
  const followup = message.route === "followup";
  const evaluated = followup ? 0 : pl?.evaluated ?? message.candidatesBeforeFilter ?? items.length;
  const sent = (followup ? pl?.reused : pl?.approved) ?? message.retrievedCount ?? items.length;
  const rejected = followup ? 0 : pl?.rejected ?? Math.max(0, evaluated - sent);
  const cited = pl?.cited ?? message.citations?.length ?? 0;
  const maxSourceCount = Math.max(1, ...bySource.map((s) => s.retrieved));

  const semItemsCount = items.filter((i) => i.via === "semantica").length;
  const lexItemsCount = items.filter((i) => i.via === "lexica" || i.via.includes("ancora")).length;

  return (
    <div className="space-y-4 text-xs">
      {/* Cabeçalho do Raio-X */}
      <div className="flex flex-wrap items-center gap-2 pr-10">
        <span
          style={toneVars("indigo")}
          className="inline-flex items-center gap-1.5 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[10.5px] font-semibold tracking-wide text-[var(--tone)] uppercase"
        >
          <Layers size={11} /> Raio-X da Recuperação
        </span>
        {message.concepts && message.concepts.length > 0 && (
          <div className="flex flex-wrap items-center gap-1">
            {message.concepts.map((c) => (
              <span
                key={c}
                className="rounded-full border border-clay/30 bg-clay-soft/60 px-2 py-0.5 text-[10.5px] font-medium text-clay"
              >
                {c}
              </span>
            ))}
          </div>
        )}
        <div className="ml-auto flex items-center gap-2 text-[11px] text-muted tabular-nums">
          {message.ms != null && <span>{(message.ms / 1000).toFixed(1)}s</span>}
          {message.costUsd != null && <span>US$ {message.costUsd.toFixed(4)}</span>}
        </div>
      </div>

      {/* Funil visual colorido em etapas */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        <StagePill
          tone="sky"
          icon={<Search size={10} />}
          label="Léxica"
          value={followup ? 0 : ch ? lexTotal : lexItemsCount}
          sub={ch?.lexicalEc ? `+${ch.lexicalEc} EC` : lim?.lexLimit ? `teto ${lim.lexLimit}` : undefined}
        />
        <StagePill
          tone="lav"
          icon={<Sparkles size={10} />}
          label="Semântica"
          value={followup ? 0 : ch ? semTotal : semItemsCount}
          sub={ch?.semanticBoost ? `+${ch.semanticBoost} reforço` : lim?.semLimit ? `teto ${lim.semLimit}` : undefined}
        />
        <StagePill
          tone="indigo"
          icon={<Filter size={10} />}
          label="Candidatos avaliados"
          value={evaluated}
          sub={rejected > 0 ? `-${rejected} filtrados` : lim?.minRelevance != null ? `corte ≥ ${lim.minRelevance}` : undefined}
        />
        <StagePill
          tone="teal"
          icon={<Zap size={10} />}
          label={followup ? "Reutilizados" : "Ao LLM"}
          value={sent}
          sub={
            pl && (pl.anchorExpanded > 0 || pl.continuityChains > 0)
              ? `${pl.anchorExpanded} âncora · ${pl.continuityChains} cont.`
              : lim?.resultLimit ? `teto ${lim.resultLimit}` : undefined
          }
        />
        <StagePill
          tone="sage"
          icon={<CheckCircle2 size={10} />}
          label="Citados [T#]"
          value={cited}
          sub={sent > 0 ? `${Math.round((cited / sent) * 100)}% uso` : undefined}
        />
      </div>

      {/* Notas de verificação (quando houver ressalvas sem poluir a prosa) */}
      {message.verificationNotices && message.verificationNotices.length > 0 && (
        <div className="rounded-xl border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)]/60 p-3">
          <div className="mb-2 flex items-center gap-1.5 text-[10.5px] font-semibold tracking-wide text-[var(--tone-amber-fg)] uppercase">
            <AlertCircle size={11} /> Notas de verificação ({message.verificationNotices.length})
          </div>
          <ul className="space-y-1.5">
            {message.verificationNotices.map((n, idx) => (
              <li key={`${idx}-${n.status}`} className="flex flex-wrap items-baseline gap-1.5 text-[11px] leading-snug text-ink-soft">
                <span className="rounded bg-surface/90 px-1.5 py-0.5 text-[9.5px] font-semibold text-[var(--tone-amber-fg)]">
                  {n.label}
                </span>
                <span className="min-w-0 flex-1">{n.text}</span>
                {n.citations.map((cid) => (
                  <button
                    key={cid}
                    type="button"
                    onClick={() => onPickCitation?.(cid)}
                    className="rounded bg-clay-soft px-1.5 py-0.5 font-mono text-[10px] font-semibold text-clay hover:brightness-95"
                  >
                    {cid}
                  </button>
                ))}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Distribuição por Obra (barras horizontais animadas) */}
      {bySource.length > 0 && (
        <div className="rounded-xl border border-line/70 bg-paper/60 p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-[10.5px] font-semibold tracking-wide text-muted uppercase">
              <BookOpen size={11} className="text-clay" /> Distribuição por Obra ({bySource.length})
            </span>
            <span className="text-[10px] text-muted">barra forte = citados · barra suave = enviados ao LLM</span>
          </div>
          <div className="space-y-2">
            {bySource.map((src, idx) => {
              const tone = sourceTone(idx);
              const pctTotal = Math.max(8, Math.round((src.retrieved / maxSourceCount) * 100));
              const pctCited = Math.round((src.cited / maxSourceCount) * 100);
              return (
                <div key={src.indexId || src.label} style={toneVars(tone)} className="space-y-1">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="truncate font-medium text-ink">{src.label}</span>
                    <span className="shrink-0 tabular-nums text-muted">
                      <strong className="font-semibold text-[var(--tone)]">{src.cited}</strong> cit. / {src.retrieved} rec.
                    </span>
                  </div>
                  <div className="relative h-2 w-full overflow-hidden rounded-full bg-line/45">
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${pctTotal}%` }}
                      transition={{ duration: 0.45, delay: idx * 0.04, ease: "easeOut" }}
                      className="absolute inset-y-0 left-0 rounded-full bg-[var(--tone-bd)]"
                    />
                    {pctCited > 0 && (
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${pctCited}%` }}
                        transition={{ duration: 0.55, delay: idx * 0.04 + 0.08, ease: "easeOut" }}
                        className="absolute inset-y-0 left-0 rounded-full bg-[var(--tone)]"
                      />
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Lista interativa de trechos recuperados */}
      <div className="rounded-xl border border-line/70 bg-paper/60 p-3">
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-[10.5px] font-semibold tracking-wide text-muted uppercase">
            <Link2 size={11} className="text-clay" /> {followup ? "Trechos reutilizados" : "Trechos Recuperados"} ({filteredItems.length})
          </span>
          <div className="flex flex-wrap items-center gap-1">
            {(
              [
                { id: "all", label: `Todos (${items.length})` },
                { id: "cited", label: `Citados (${items.filter((i) => i.cited).length})` },
                { id: "semantica", label: `Semântica (${semItemsCount})` },
                { id: "lexica", label: `Léxica (${lexItemsCount})` },
              ] as { id: ItemFilter; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={cx(
                  "rounded-full border px-2 py-0.5 text-[10.5px] transition-colors",
                  filter === tab.id
                    ? "border-clay/40 bg-clay-soft font-medium text-clay"
                    : "border-line bg-surface text-muted hover:text-ink",
                )}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {filteredItems.length === 0 ? (
          <p className="py-3 text-center text-[11px] text-muted">Nenhum trecho neste filtro.</p>
        ) : (
          <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
            {filteredItems.map((it) => {
              const via = VIA_META[it.via] ?? VIA_META.canonica;
              const score10 = it.relevance != null ? (it.relevance * 10).toFixed(1) : null;
              return (
                <div
                  key={it.id}
                  className="rounded-lg border border-line/60 bg-surface/90 px-2.5 py-2 transition-colors hover:border-clay/35"
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => onPickCitation?.(it.id)}
                      title="Abrir trecho completo no painel lateral"
                      className="rounded bg-clay-soft px-1.5 py-0.5 font-mono text-[10.5px] font-semibold text-clay hover:brightness-95"
                    >
                      {it.id}
                    </button>
                    <span
                      style={toneVars(via.tone)}
                      className="rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-1.5 py-0.5 text-[9.5px] font-semibold text-[var(--tone)]"
                    >
                      {via.label}
                    </span>
                    {it.expanded && (
                      <span
                        style={toneVars("amber")}
                        className="rounded-full bg-[var(--tone-bg)] px-1.5 py-0.5 text-[9.5px] font-medium text-[var(--tone)]"
                      >
                        expandido
                      </span>
                    )}
                    <span className="min-w-0 flex-1 truncate text-[11px] text-ink">
                      <strong className="font-medium" title={it.source}>{sourceNickname(it.indexId, it.source)}</strong>
                      {it.title ? <span className="text-muted"> · {it.title}</span> : null}
                      {it.complemento ? <span className="text-muted"> · completado pela {it.complemento}</span> : null}
                    </span>
                    {score10 && (
                      <span
                        title="Nota de relevância atribuída pela Decisions API (0–10)"
                        className="rounded bg-paper px-1.5 py-0.5 text-[10px] font-semibold text-ink-soft tabular-nums"
                      >
                        {score10}
                      </span>
                    )}
                    <span
                      style={toneVars(it.cited ? "sage" : "clay")}
                      className={cx(
                        "rounded-full px-1.5 py-0.5 text-[9.5px] font-semibold",
                        it.cited
                          ? "bg-[var(--tone-bg)] text-[var(--tone)]"
                          : "bg-line/40 text-muted",
                      )}
                    >
                      {it.cited ? "Citado" : "Apoio"}
                    </span>
                  </div>
                  {it.snippet && (
                    <p className="mt-1 line-clamp-2 text-[11px] leading-snug text-muted">
                      {it.snippet}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {!report && (
        <p className="text-[10.5px] text-muted">
          Nota: esta resposta foi gerada antes da telemetria detalhada do funil; novas perguntas exibem todos os contadores de entrada (léxica, semântica, reforço e descartes).
        </p>
      )}
    </div>
  );
}
