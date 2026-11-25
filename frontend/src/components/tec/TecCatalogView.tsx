/** Catálogo Global TEC — agregador sistêmico de técnicas das pesquisas concluídas. */
import { ArrowLeft, BookOpenCheck, ExternalLink, Filter, Layers, Loader2, RefreshCw, Search, Sparkles } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import type {
  TecCoverageItem,
  TecOccurrenceItem,
  TecStats,
  TecTechniqueDetail,
  TecTechniqueSummary,
} from "../../lib/types";
import { cx, ToneCard } from "../ui";

type CatalogMode = "catalogo" | "funcoes" | "cobertura";

const STATUS_LABEL: Record<TecCoverageItem["statusTec"], { label: string; tone: string }> = {
  tec_concluido: { label: "TEC concluído", tone: "text-[var(--tone-sage-fg)] bg-[var(--tone-sage-bg)] border-[var(--tone-sage-bd)]" },
  tec_parcial: { label: "TEC parcial", tone: "text-[var(--tone-amber-fg)] bg-[var(--tone-amber-bg)] border-[var(--tone-amber-bd)]" },
  inventario_sem_tec: { label: "Inventário sem TEC", tone: "text-muted bg-paper border-line" },
  bloco: { label: "Bloco (Nível 1)", tone: "text-[var(--tone-indigo-fg)] bg-[var(--tone-indigo-bg)] border-[var(--tone-indigo-bd)]" },
  sem_tecnicas: { label: "Sem técnicas", tone: "text-muted bg-paper border-line" },
};

const STATE_BADGE: Record<string, string | null> = {
  conferida: null,
  incerta: "Classificação incerta",
  indisponivel: "Verificação indisponível",
};

function cap(s: string) {
  return s ? s.charAt(0).toLocaleUpperCase("pt-BR") + s.slice(1) : "";
}

export function TecCatalogView({
  onBack,
  onOpenResearch,
}: {
  onBack: () => void;
  onOpenResearch: (id: string) => void;
}) {
  const [mode, setMode] = useState<CatalogMode>("catalogo");
  const [stats, setStats] = useState<TecStats | null>(null);
  const [techniques, setTechniques] = useState<TecTechniqueSummary[]>([]);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [detail, setDetail] = useState<TecTechniqueDetail | null>(null);
  const [occurrences, setOccurrences] = useState<TecOccurrenceItem[]>([]);
  const [coverage, setCoverage] = useState<TecCoverageItem[]>([]);
  const [query, setQuery] = useState("");
  const [funcFilter, setFuncFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [rebuilding, setRebuilding] = useState(false);
  const [enrichingId, setEnrichingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async (q = query, fn = funcFilter) => {
    setError(null);
    try {
      const [st, techs, occs, cov] = await Promise.all([
        api.tecStats(),
        api.tecTechniques(q, fn),
        api.tecOccurrences(fn, q),
        api.tecCoverage(),
      ]);
      setStats(st);
      setTechniques(techs.items);
      setOccurrences(occs.items);
      setCoverage(cov.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [query, funcFilter]);

  useEffect(() => {
    const t = window.setTimeout(() => void loadAll(query, funcFilter), 120);
    return () => window.clearTimeout(t);
  }, [query, funcFilter, loadAll]);

  useEffect(() => {
    if (!selectedKey) return;
    let live = true;
    api.tecTechnique(selectedKey)
      .then((d) => { if (live) setDetail(d); })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : String(e)); });
    return () => { live = false; };
  }, [selectedKey]);

  const activeDetail = selectedKey && detail?.key === selectedKey ? detail : null;

  const handleRebuild = async () => {
    setRebuilding(true);
    setError(null);
    try {
      await api.tecRebuild();
      await loadAll();
      if (selectedKey) {
        const d = await api.tecTechnique(selectedKey).catch(() => null);
        setDetail(d);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRebuilding(false);
    }
  };

  const handleEnrich = async (item: TecCoverageItem) => {
    if (enrichingId) return;
    setEnrichingId(item.jobId);
    setError(null);
    try {
      const restart = item.statusTec === "inventario_sem_tec";
      await api.advanceTechniqueInventory(item.jobId, item.term, true, restart, "canon");
      await loadAll();
      if (selectedKey) {
        const d = await api.tecTechnique(selectedKey).catch(() => null);
        setDetail(d);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setEnrichingId(null);
    }
  };

  const functions = stats?.functions ?? [];

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-4 py-6 sm:px-6">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onBack}
              className="rounded-lg border border-line p-1.5 text-muted hover:bg-line/50 hover:text-ink"
              title="Voltar ao histórico"
              aria-label="Voltar ao histórico"
            >
              <ArrowLeft size={15} />
            </button>
            <BookOpenCheck size={20} className="text-clay" />
            <h1 className="font-serif text-2xl font-semibold text-ink">Catálogo Global TEC</h1>
          </div>
          <p className="text-sm text-muted">
            Base sistêmica cumulativa de técnicas agregada de todas as pesquisas concluídas (Nível 1 automático via blocos + Nível 2 sob demanda nas 8 funções TEC).
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleRebuild()}
          disabled={rebuilding}
          className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-3 py-2 text-xs font-medium text-ink shadow-xs hover:bg-line/40 disabled:opacity-50"
        >
          <RefreshCw size={13} className={rebuilding ? "animate-spin" : ""} />
          {rebuilding ? "Reconstruindo…" : "Reconstruir catálogo"}
        </button>
      </header>

      {stats && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            { label: "Técnicas catalogadas", value: stats.techniques },
            { label: "Pesquisas indexadas", value: stats.researches },
            { label: "Conceitos vinculados", value: stats.concepts },
            { label: "Ocorrências TEC", value: stats.occurrences },
          ].map((kpi) => (
            <div key={kpi.label} className="rounded-2xl border border-line bg-surface px-4 py-3">
              <div className="text-[11px] font-medium text-muted">{kpi.label}</div>
              <div className="mt-0.5 text-2xl font-semibold text-ink tabular-nums">{kpi.value}</div>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-line bg-paper p-0.5 text-xs">
          {([
            { id: "catalogo", label: "Catálogo de Técnicas" },
            { id: "funcoes", label: "Por Função TEC" },
            { id: "cobertura", label: "Cobertura & Enriquecimento" },
          ] as const).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setMode(t.id)}
              className={cx(
                "rounded-[10px] px-3 py-1.5 font-medium transition-colors",
                mode === t.id ? "bg-surface text-ink shadow-xs" : "text-muted hover:text-ink",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>

        {mode !== "cobertura" && (
          <div className="flex flex-wrap items-center gap-2">
            <label className="relative flex items-center">
              <Search size={13} className="pointer-events-none absolute left-2.5 text-muted" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filtrar técnica, conceito ou excerto…"
                className="w-56 rounded-xl border border-line bg-surface py-1.5 pr-3 pl-8 text-xs text-ink placeholder:text-muted focus:border-clay focus:outline-none"
              />
            </label>
            <label className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-xs text-muted">
              <Filter size={12} />
              <select
                value={funcFilter}
                onChange={(e) => setFuncFilter(e.target.value)}
                className="bg-transparent text-ink focus:outline-none"
                aria-label="Filtrar por função TEC"
              >
                <option value="">Todas as funções TEC</option>
                {functions.map((f) => (
                  <option key={f} value={f}>
                    {cap(f)} ({stats?.byFunction[f] ?? 0})
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-4 py-2.5 text-sm text-[var(--tone-rose-fg)]">
          {error}
        </div>
      )}

      {loading ? (
        <p className="flex items-center gap-2 py-8 text-sm text-muted">
          <Loader2 size={15} className="animate-spin" /> Carregando Catálogo Global TEC…
        </p>
      ) : mode === "catalogo" ? (
        <div className="grid gap-5 lg:grid-cols-[minmax(16rem,22rem)_1fr]">
          <div className="space-y-1.5">
            {techniques.length === 0 ? (
              <p className="rounded-2xl border border-dashed border-line p-5 text-sm text-muted">
                Nenhuma técnica encontrada com os filtros atuais. Conclua pesquisas ou clique em «Reconstruir catálogo».
              </p>
            ) : (
              techniques.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => setSelectedKey(t.key)}
                  className={cx(
                    "w-full rounded-xl border px-3.5 py-2.5 text-left transition-colors",
                    selectedKey === t.key
                      ? "border-clay bg-surface shadow-xs"
                      : "border-line/70 bg-surface/60 hover:border-line hover:bg-surface",
                  )}
                >
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-medium text-ink">{t.name}</span>
                    <span className="shrink-0 text-[11px] text-muted tabular-nums">
                      {t.functionCount}/8 TEC
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                    <span>{t.conceptCount} {t.conceptCount === 1 ? "conceito" : "conceitos"}</span>
                    {t.occurrenceCount > 0 && <span>· {t.occurrenceCount} excertos TEC</span>}
                  </div>
                  {t.concepts.length > 0 && (
                    <div className="mt-1 truncate text-[11px] text-ink-soft">
                      {t.concepts.slice(0, 4).join(" · ")}
                    </div>
                  )}
                </button>
              ))
            )}
          </div>

          <div>
            {!activeDetail ? (
              <div className="rounded-2xl border border-dashed border-line p-8 text-center text-sm text-muted">
                Selecione uma técnica à esquerda para inspecionar sua ficha sistêmica consolidada, pesquisas vinculadas e as 8 funções TEC.
              </div>
            ) : (
              <div className="space-y-4">
                <ToneCard
                  tone="lav"
                  icon={<BookOpenCheck size={14} />}
                  title={activeDetail.name}
                  aside={
                    <span className="text-xs text-muted tabular-nums">
                      {activeDetail.coveredCount}/{activeDetail.totalFunctions} funções TEC cobertas
                    </span>
                  }
                >
                  {activeDetail.aliases.length > 0 && (
                    <p className="mb-3 text-xs text-muted">
                      <strong className="text-ink">Nomes equivalentes:</strong>{" "}
                      {activeDetail.aliases.map((a) => a.name).join(", ")}
                    </p>
                  )}

                  {activeDetail.missingFunctions.length > 0 && (
                    <div className="mb-4 flex flex-wrap items-center gap-1.5 text-[11.5px]">
                      <span className="text-muted">Lacunas TEC:</span>
                      {activeDetail.missingFunctions.map((fn) => (
                        <span key={fn} className="rounded-full border border-line bg-paper px-2 py-0.5 text-muted">
                          {cap(fn)}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="space-y-2">
                    <h4 className="text-[11px] font-semibold tracking-wide text-muted uppercase">
                      Pesquisas e conceitos vinculados ({activeDetail.concepts.length})
                    </h4>
                    <ul className="divide-y divide-line">
                      {activeDetail.concepts.map((c, idx) => (
                        <li key={`${c.jobId}-${c.term}-${c.origin}-${idx}`} className="space-y-1 py-2.5 first:pt-0 last:pb-0">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-1.5 text-xs">
                              <strong className="text-ink">{c.term}</strong>
                              {c.role && (
                                <span className="rounded-full border border-[var(--tone-bd)] px-1.5 py-px text-[10.5px] text-[var(--tone)]">
                                  {c.role}
                                </span>
                              )}
                              <span className="rounded border border-line bg-paper px-1.5 py-px text-[10px] text-muted">
                                {c.origin === "bloco" ? "Bloco" : "Inventário"}
                              </span>
                            </div>
                            <button
                              type="button"
                              onClick={() => onOpenResearch(c.jobId)}
                              className="inline-flex items-center gap-1 text-[11.5px] text-clay hover:underline"
                            >
                              Abrir pesquisa <ExternalLink size={11} />
                            </button>
                          </div>
                          {c.vinculo && <p className="text-sm text-ink-soft">{c.vinculo}</p>}
                          {c.procedimento && <p className="text-xs text-muted">Procedimento: {c.procedimento}</p>}
                        </li>
                      ))}
                    </ul>
                  </div>
                </ToneCard>

                <div className="grid gap-3 md:grid-cols-2">
                  {functions.map((fn) => {
                    const items = activeDetail.occurrencesByFunction[fn] ?? [];
                    if (!items.length) return null;
                    return (
                      <ToneCard
                        key={fn}
                        tone="amber"
                        icon={<Layers size={13} />}
                        title={cap(fn)}
                        aside={<span className="text-xs text-muted tabular-nums">{items.length}</span>}
                      >
                        <ul className="divide-y divide-line">
                          {items.map((occ) => {
                            const badge = STATE_BADGE[occ.estado];
                            return (
                              <li key={occ.id} className="space-y-1 py-2.5 first:pt-0 last:pb-0">
                                <blockquote className="border-l-2 border-line pl-2.5 text-sm text-ink-soft">
                                  {occ.excerto}
                                </blockquote>
                                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
                                  <span>
                                    {occ.source} {occ.row ? `· §${occ.row}` : ""} · {occ.term}
                                    {badge ? ` · ${badge}` : ""}
                                  </span>
                                  <button
                                    type="button"
                                    onClick={() => onOpenResearch(occ.jobId)}
                                    className="text-clay hover:underline"
                                  >
                                    {occ.citationId || "ver pesquisa"}
                                  </button>
                                </div>
                              </li>
                            );
                          })}
                        </ul>
                      </ToneCard>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      ) : mode === "funcoes" ? (
        <div className="space-y-3">
          {occurrences.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-line p-6 text-sm text-muted">
              Nenhuma ocorrência TEC registrada para os filtros atuais. Use a aba «Cobertura &amp; Enriquecimento» para extrair funções TEC das pesquisas concluídas.
            </p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {occurrences.map((occ) => {
                const badge = STATE_BADGE[occ.estado];
                return (
                  <ToneCard
                    key={occ.id}
                    tone="lav"
                    title={occ.technique ?? occ.techKey ?? ""}
                    aside={
                      <span className="rounded-full border border-[var(--tone-bd)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--tone)]">
                        {cap(occ.funcao)}
                      </span>
                    }
                  >
                    <blockquote className="border-l-2 border-line pl-3 text-sm text-ink-soft">
                      {occ.excerto}
                    </blockquote>
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
                      <span>
                        {occ.term} · {occ.source} {occ.row ? `· §${occ.row}` : ""}
                        {badge ? ` · ${badge}` : ""}
                      </span>
                      <button
                        type="button"
                        onClick={() => onOpenResearch(occ.jobId)}
                        className="inline-flex items-center gap-1 text-clay hover:underline"
                      >
                        Abrir pesquisa <ExternalLink size={11} />
                      </button>
                    </div>
                  </ToneCard>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-2">
          {coverage.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-line p-6 text-sm text-muted">
              Nenhuma pesquisa concluída indexada ainda.
            </p>
          ) : (
            <div className="overflow-hidden rounded-2xl border border-line bg-surface">
              <ul className="divide-y divide-line">
                {coverage.map((item) => {
                  const st = STATUS_LABEL[item.statusTec];
                  const canAdvance = item.statusTec !== "tec_concluido";
                  const busy = enrichingId === item.jobId;
                  return (
                    <li key={item.jobId} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                      <div className="min-w-0 flex-1 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => onOpenResearch(item.jobId)}
                            className="font-medium text-ink hover:text-clay hover:underline"
                          >
                            {item.term}
                          </button>
                          <span className={cx("rounded-full border px-2 py-0.5 text-[10.5px] font-medium", st.tone)}>
                            {st.label}
                          </span>
                        </div>
                        <p className="text-xs text-muted">
                          {item.techniquesCount} técnicas · {item.occurrencesCount} excertos TEC
                          {item.examined > 0 && ` · ${item.examined} parágrafos examinados`}
                          {item.pending > 0 && ` · ${item.pending} pendentes`}
                        </p>
                      </div>
                      {canAdvance && (
                        <button
                          type="button"
                          disabled={Boolean(enrichingId)}
                          onClick={() => void handleEnrich(item)}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:bg-line/50 disabled:opacity-50"
                        >
                          {busy ? <Loader2 size={12} className="animate-spin" /> : <Sparkles size={12} className="text-clay" />}
                          {busy
                            ? "Processando lote…"
                            : item.statusTec === "tec_parcial"
                              ? "Ler próximo lote TEC"
                              : "Extrair TEC (Canônica)"}
                        </button>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
