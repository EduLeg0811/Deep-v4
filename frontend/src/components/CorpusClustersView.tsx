import { ArrowLeft, CheckCircle2, Layers, Loader2, Play, RefreshCw, Shield, Sliders, Square, TriangleAlert } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import type { ClusterConfig, ClusterStatus, SourceOption } from "../lib/types";
import { CorpusIntegrityView } from "./CorpusIntegrityView";
import { ToneCard } from "./ui";

const SOURCE_LABELS: Record<string, string> = {
  hsp: "Homo sapiens pacificus",
  hsr: "Homo sapiens reurbanisatus",
  projeciologia: "Projeciologia",
  proj1986: "Projeciologia (1986)",
  dac: "Dicionário de Argumentos da Conscienciologia",
  "book-700-exp": "700 Experimentos da Conscienciologia",
  tea: "200 Teáticas da Conscienciologia",
  tc: "Temas da Conscienciologia",
  dupla: "Manual da Dupla Evolutiva",
  prox: "Manual da Proéxis",
  tnp: "Manual da Tenepes",
  zf: "Zéfiro",
  "lo-tab": "Léxico de Ortopensatas — pensatas",
  "lo-intro": "Léxico de Ortopensatas — introdução",
  ecwv: "Enciclopédia - Seleta WV",
  "ec-all": "Enciclopédia - Todos autores",
  "mini-arlindo": "Minitertúlia — Arlindo",
  quest: "Questões Mini",
  ccg: "Conscienciograma",
}

function fmtTime(iso?: string | null) {
  if (!iso) return "Nunca";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short", year: "2-digit" })
    + " · " + d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

function ToggleRow({
  label,
  hint,
  checked,
  disabled,
  onChange,
}: {
  label: string;
  hint: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (next: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 rounded-xl border border-line/70 bg-paper/70 px-3 py-2.5">
      <div>
        <div className="text-[13px] font-medium text-ink">{label}</div>
        <div className="text-[11.5px] leading-snug text-muted">{hint}</div>
      </div>
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-1 size-4 accent-[var(--tone-amber-fg)]"
      />
    </label>
  );
}

/** Aba exclusiva «Corpus»: construtor offline/sob demanda do mapa de continuidade entre parágrafos, ajustes dos
 *  parâmetros e reconstrução quando os arquivos JSON do corpus forem atualizados no MainServer. */
export function CorpusClustersView({ sources, onBack }: { sources: SourceOption[]; onBack: () => void }) {
  const [status, setStatus] = useState<ClusterStatus | null>(null);
  const [draft, setDraft] = useState<ClusterConfig | null>(null);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const labelOf = useMemo(() => {
    const map: Record<string, string> = { ...SOURCE_LABELS };
    for (const s of sources) {
      if (s.indexId && s.label) map[s.indexId] = s.label;
    }
    return (id: string) => map[id] || id;
  }, [sources]);

  const refresh = useCallback(async (syncDraft = false) => {
    try {
      const next = await api.clustersStatus();
      setStatus(next);
      setErr(null);
      if (syncDraft) setDraft(next.config);
      else setDraft((prev) => prev ?? next.config);
    } catch (e) {
      setErr((e as Error).message);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    api.clustersStatus()
      .then((next) => {
        if (!alive) return;
        setStatus(next);
        setErr(null);
        setDraft(next.config);
      })
      .catch((e) => {
        if (alive) setErr((e as Error).message);
      });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    if (!status?.job.running) return;
    const id = setInterval(() => { refresh(false); }, 1200);
    return () => clearInterval(id);
  }, [status?.job.running, refresh]);

  const saveConfig = async (next: ClusterConfig) => {
    setDraft(next);
    setSaving(true);
    setNote(null);
    try {
      const res = await api.clustersConfig(next);
      setStatus((prev) => (prev ? { ...prev, config: res.config } : prev));
      setErr(null);
      setNote("Parâmetros salvos.");
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const patch = (p: Partial<ClusterConfig>) => {
    if (!draft) return;
    saveConfig({ ...draft, ...p });
  };

  const runBuild = async (targetSources: string[], rebuild: boolean) => {
    setNote(null);
    setErr(null);
    try {
      const next = await api.clustersBuild(targetSources, rebuild);
      setStatus(next);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const cancelBuild = async () => {
    try {
      await api.clustersCancel();
      refresh(false);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const job = status?.job;
  const cfg = draft ?? status?.config;
  // um mapa de outra revisão do corpus não vale (as posições mudaram): conta como nada mapeado
  const stale = !!status && status.currentCorpus === false && Object.keys(status.meta.sources ?? {}).length > 0;
  const metaSources = stale ? {} : status?.meta.sources ?? {};
  const seqSources = status?.sequentialSources ?? [];
  const atomSources = status?.atomicSources ?? [];
  const mappedCount = seqSources.filter((s) => Boolean(metaSources[s])).length;
  const totalLinks = seqSources.reduce((acc, s) => acc + (metaSources[s]?.links ?? 0), 0);
  const totalLists = seqSources.reduce((acc, s) => acc + (metaSources[s]?.listItems ?? 0), 0);

  const toggleSource = (sid: string) => {
    if (!cfg) return;
    const has = cfg.sources.includes(sid);
    const next = has ? cfg.sources.filter((x) => x !== sid) : [...cfg.sources, sid];
    patch({ sources: next });
  };

  return (
    <div className="mx-auto max-w-5xl px-6 py-10 lg:px-10">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <button
            type="button"
            onClick={onBack}
            className="mb-3 inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs font-medium text-muted hover:text-ink"
          >
            <ArrowLeft size={13} /> Voltar às pesquisas
          </button>
          <h1 className="font-serif text-3xl font-semibold tracking-tight text-ink">
            Mapa de Continuidade do Corpus
          </h1>
          <p className="mt-1.5 max-w-2xl text-[13.5px] leading-relaxed text-muted">
            Analisa previamente as obras discursivas (com IA Decisions ou heurística local) para identificar parágrafos
            encadeados dentro de cada capítulo e listagens multi-parágrafo (enunciado + item correspondente). Fontes
            atômicas como o <em>Léxico de Ortopensatas</em> permanecem sempre isoladas.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {job?.running ? (
            <button
              type="button"
              onClick={cancelBuild}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-3.5 py-2 text-xs font-semibold text-[var(--tone-rose-fg)] hover:opacity-90"
            >
              <Square size={13} /> Cancelar construção
            </button>
          ) : (
            <>
              <button
                type="button"
                disabled={!cfg || !cfg.sources.length}
                onClick={() => runBuild([], false)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-line/40 disabled:opacity-45"
                title="Processar somente obras selecionadas que ainda não possuem mapa salvo"
              >
                <Play size={13} /> Construir pendentes
              </button>
              <button
                type="button"
                disabled={!cfg || !cfg.sources.length}
                onClick={() => runBuild([], true)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-clay px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:opacity-95 disabled:opacity-45"
                title="Reconstruir todas as obras sequenciais selecionadas (use após atualizar os JSONs do corpus)"
              >
                <RefreshCw size={13} /> Reconstruir mapa
              </button>
            </>
          )}
        </div>
      </div>

      <div className="mb-5"><CorpusIntegrityView sources={sources} /></div>

      {err && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-[var(--tone-rose-bd)] bg-[var(--tone-rose-bg)] px-4 py-2.5 text-xs text-[var(--tone-rose-fg)]">
          <TriangleAlert size={15} className="shrink-0" />
          <span>{err}</span>
        </div>
      )}

      {job?.running && (
        <div className="mb-5 rounded-2xl border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)]/45 p-4">
          <div className="flex items-center justify-between gap-3 text-xs font-medium text-ink">
            <span className="inline-flex items-center gap-2">
              <Loader2 size={14} className="animate-spin text-[var(--tone-amber-fg)]" />
              Construindo: <strong>{labelOf(job.currentSource)}</strong> ({job.doneSources}/{job.totalSources} obras)
            </span>
            <span className="tabular-nums text-muted">
              {job.totalPairs ? `${job.donePairs} / ${job.totalPairs} pares avaliados` : "Lendo parágrafos do MainServer…"}
            </span>
          </div>
          <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-line/60">
            <div
              className="h-full rounded-full bg-[var(--tone-amber-fg)] transition-all duration-300"
              style={{
                width: `${Math.min(100, Math.round((((job.doneSources + (job.totalPairs ? job.donePairs / job.totalPairs : 0)) / Math.max(1, job.totalSources)) * 100)))}%`,
              }}
            />
          </div>
        </div>
      )}

      {!job?.running && job?.error && (
        <div className="mb-5 flex items-center gap-2 rounded-xl border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-4 py-2.5 text-xs text-[var(--tone-amber-fg)]">
          <TriangleAlert size={14} className="shrink-0" />
          <span>{job.error}</span>
        </div>
      )}

      {stale && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-line bg-[var(--tone-rose-bg)] px-3 py-2 text-[12px] text-[var(--tone-rose-fg)]">
          <TriangleAlert size={14} className="shrink-0" />
          <span>O mapa gravado é de outra revisão do corpus e fica fora da pesquisa. Reconstrua as obras.</span>
        </div>
      )}

      <div className="mb-5 grid gap-3 sm:grid-cols-4">
        {[
          { label: "Obras mapeadas", value: `${mappedCount} / ${seqSources.length}` },
          { label: "Vínculos contínuos", value: totalLinks.toLocaleString("pt-BR") },
          { label: "Itens de listagem", value: totalLists.toLocaleString("pt-BR") },
          { label: "Última gravação", value: fmtTime(status?.updatedAt) },
        ].map((card) => (
          <div key={card.label} className="rounded-2xl border border-line bg-surface px-4 py-3">
            <div className="text-[11px] text-muted">{card.label}</div>
            <div className="mt-0.5 text-lg font-semibold tabular-nums text-ink">{card.value}</div>
          </div>
        ))}
      </div>

      {cfg && (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-5">
            <ToneCard
              tone="amber"
              icon={<Sliders size={14} />}
              title="Parâmetros e limites"
              aside={saving ? <span className="text-[11px] text-muted">Salvando…</span> : note ? <span className="text-[11px] text-[var(--tone-sage-fg)]">{note}</span> : undefined}
            >
              <div className="space-y-2.5">
                <ToggleRow
                  label="Usar continuidade nas pesquisas"
                  hint="Une parágrafos vizinhos vinculados ao avaliar notas na Decisions API e ao citar nos cards (mantém a Busca léxica limpa)."
                  checked={cfg.enabled}
                  onChange={(v) => patch({ enabled: v })}
                />
                <ToggleRow
                  label="Consolidar janelas sobrepostas"
                  hint="Na Base Canônica, mescla itens da mesma lista (1 único enunciado + itens achados) e janelas contíguas repetidas."
                  checked={cfg.consolidateOverlaps}
                  onChange={(v) => patch({ consolidateOverlaps: v })}
                />
                <ToggleRow
                  label="Fallback heurístico se faltar mapa"
                  hint="Para obras novas ou ainda não reconstruídas, detecta anáforas, conectivos e enunciados de lista em tempo real."
                  checked={cfg.heuristicFallback}
                  onChange={(v) => patch({ heuristicFallback: v })}
                />

                <div className="rounded-xl border border-line/70 bg-paper/70 p-3">
                  <div className="text-[12.5px] font-medium text-ink">Modo da construção do mapa</div>
                  <select
                    value={cfg.aiMode}
                    disabled={job?.running}
                    onChange={(e) => {
                      const mode = e.target.value as ClusterConfig["aiMode"];
                      patch({ aiMode: mode, useAi: mode !== "heuristic" });
                    }}
                    className="mt-1.5 w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-ink outline-none focus:border-[var(--tone-amber-bd)]"
                  >
                    <option value="all">IA Decisions em todos os pares intra-capítulo (maior precisão)</option>
                    <option value="hybrid">Híbrido: IA Decisions só em candidatos + obras narrativas</option>
                    <option value="heuristic">Só heurística linguística local (custo zero, instantâneo)</option>
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <label className="rounded-xl border border-line/70 bg-paper/70 p-2.5 text-xs">
                    <div className="font-medium text-ink">Limiar atrás (0,30–0,95)</div>
                    <div className="text-[10.5px] text-muted">Prob. Decisions B ← A</div>
                    <input
                      type="number"
                      min={0.3}
                      max={0.95}
                      step={0.05}
                      value={cfg.prevMin}
                      onChange={(e) => patch({ prevMin: Number(e.target.value) })}
                      className="mt-1.5 w-full rounded-lg border border-line bg-surface px-2 py-1 tabular-nums text-ink"
                    />
                  </label>
                  <label className="rounded-xl border border-line/70 bg-paper/70 p-2.5 text-xs">
                    <div className="font-medium text-ink">Limiar à frente (0,30–0,95)</div>
                    <div className="text-[10.5px] text-muted">Prob. Decisions A → B</div>
                    <input
                      type="number"
                      min={0.3}
                      max={0.95}
                      step={0.05}
                      value={cfg.nextMin}
                      onChange={(e) => patch({ nextMin: Number(e.target.value) })}
                      className="mt-1.5 w-full rounded-lg border border-line bg-surface px-2 py-1 tabular-nums text-ink"
                    />
                  </label>
                  <label className="rounded-xl border border-line/70 bg-paper/70 p-2.5 text-xs">
                    <div className="font-medium text-ink">Passos atrás (0–4)</div>
                    <div className="text-[10.5px] text-muted">Máx. vizinhos anteriores</div>
                    <input
                      type="number"
                      min={0}
                      max={4}
                      step={1}
                      value={cfg.maxPrevSteps}
                      onChange={(e) => patch({ maxPrevSteps: Number(e.target.value) })}
                      className="mt-1.5 w-full rounded-lg border border-line bg-surface px-2 py-1 tabular-nums text-ink"
                    />
                  </label>
                  <label className="rounded-xl border border-line/70 bg-paper/70 p-2.5 text-xs">
                    <div className="font-medium text-ink">Passos à frente (0–4)</div>
                    <div className="text-[10.5px] text-muted">Máx. vizinhos seguintes</div>
                    <input
                      type="number"
                      min={0}
                      max={4}
                      step={1}
                      value={cfg.maxNextSteps}
                      onChange={(e) => patch({ maxNextSteps: Number(e.target.value) })}
                      className="mt-1.5 w-full rounded-lg border border-line bg-surface px-2 py-1 tabular-nums text-ink"
                    />
                  </label>
                  <label className="rounded-xl border border-line/70 bg-paper/70 p-2.5 text-xs">
                    <div className="font-medium text-ink">Teto do bloco (chars)</div>
                    <div className="text-[10.5px] text-muted">600 – 4000 caracteres</div>
                    <input
                      type="number"
                      min={600}
                      max={4000}
                      step={100}
                      value={cfg.maxMergedChars}
                      onChange={(e) => patch({ maxMergedChars: Number(e.target.value) })}
                      className="mt-1.5 w-full rounded-lg border border-line bg-surface px-2 py-1 tabular-nums text-ink"
                    />
                  </label>
                  <label className="rounded-xl border border-line/70 bg-paper/70 p-2.5 text-xs">
                    <div className="font-medium text-ink">Itens por lista (1–10)</div>
                    <div className="text-[10.5px] text-muted">Enunciado + só achados</div>
                    <input
                      type="number"
                      min={1}
                      max={10}
                      step={1}
                      value={cfg.listMaxItems}
                      onChange={(e) => patch({ listMaxItems: Number(e.target.value) })}
                      className="mt-1.5 w-full rounded-lg border border-line bg-surface px-2 py-1 tabular-nums text-ink"
                    />
                  </label>
                </div>
              </div>
            </ToneCard>

            <ToneCard tone="sky" icon={<Shield size={14} />} title="Fontes sempre isoladas (atômicas)">
              <p className="mb-2 text-[11.5px] text-muted">
                Por estrutura editorial, estas obras jamais unem parágrafos vizinhos (além de toda troca de capítulo nas obras sequenciais):
              </p>
              <div className="flex flex-wrap gap-1.5">
                {atomSources.map((sid) => (
                  <span key={sid} className="rounded-lg border border-line bg-paper px-2 py-1 text-[11.5px] text-ink">
                    {labelOf(sid)}
                  </span>
                ))}
              </div>
            </ToneCard>
          </div>

          <div className="lg:col-span-7">
            <ToneCard tone="indigo" icon={<Layers size={14} />} title={`Obras sequenciais (${seqSources.length})`}>
              <div className="space-y-2">
                {seqSources.map((sid) => {
                  const m = metaSources[sid];
                  const active = cfg.sources.includes(sid);
                  const buildingThis = job?.running && job.currentSource === sid;
                  return (
                    <div
                      key={sid}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line/70 bg-paper/70 px-3 py-2.5"
                    >
                      <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2.5">
                        <input
                          type="checkbox"
                          checked={active}
                          disabled={job?.running}
                          onChange={() => toggleSource(sid)}
                          className="size-4 accent-[var(--tone-indigo-fg)]"
                        />
                        <div className="min-w-0">
                          <div className="truncate text-[13px] font-medium text-ink">{labelOf(sid)}</div>
                          <div className="text-[11px] text-muted">
                            {m ? (
                              <>
                                {m.records.toLocaleString("pt-BR")} parágrafos · <strong>{m.links}</strong> vínculos ·{" "}
                                <strong>{m.listItems}</strong> itens de lista · atualizado em {fmtTime(m.builtAt)}
                              </>
                            ) : (
                              "Ainda sem mapa salvo (usará fallback heurístico)"
                            )}
                          </div>
                        </div>
                      </label>
                      <div className="flex items-center gap-2">
                        {m && !buildingThis && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[var(--tone-sage-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--tone-sage-fg)]">
                            <CheckCircle2 size={11} /> Mapeada
                          </span>
                        )}
                        <button
                          type="button"
                          disabled={job?.running}
                          onClick={() => runBuild([sid], true)}
                          className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-line/40 disabled:opacity-45"
                        >
                          {buildingThis ? <Loader2 size={11} className="animate-spin" /> : <RefreshCw size={11} />}
                          {m ? "Reconstruir" : "Construir"}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </ToneCard>
          </div>
        </div>
      )}
    </div>
  );
}
