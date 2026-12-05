import { ArrowRight, Compass, Filter, GitFork, Layers, Lightbulb, Network, Orbit, Search, Sparkles, X } from "lucide-react";
import { useState } from "react";
import { NO_SOURCES } from "../../lib/config";
import { formLabel } from "../../lib/forms";
import { fold, fmt } from "../../lib/text";
import type { Research } from "../../lib/types";
import { OrbitFigure, type OrbWord } from "../porteira/FieldOrbit";
import { PorteiraFamilyMap } from "../porteira/PorteiraFamilyMap";
import { cx, Pill, ToneCard } from "../ui";
import { canonCounts, equivalentsOf, ORIGIN, type EqOrigin } from "./Equivalents";

type XrayWord = OrbWord & { kind: EqOrigin; base: number };

const MATCH_LABEL: Record<string, string> = {
  auto: "Automática",
  all: "Todas as palavras (E)",
  any: "Alguma palavra (OU)",
  phrase: "Frase exata",
};

const ORDER_LABEL: Record<string, string> = {
  bm25: "Relevância léxica (BM25)",
  explain: "Poder explicativo (IA)",
  source_order: "Ordem na obra",
};

const SEARCH_TYPE_LABEL: Record<string, string> = {
  lexical: "Léxica",
  semantic: "Semântica",
  hybrid: "Híbrida (Léxica + Semântica)",
};

const LAYER_META: Record<"infl" | "fam", { label: string; hint: string; pill: string; dot: string }> = {
  infl: {
    label: "Mesmo conceito — termo, siglas e sinônimos",
    hint: "Equivalência direta na busca (OU)",
    pill: "border border-[var(--orb-infl-ring)] bg-surface text-ink",
    dot: "border border-[var(--orb-infl)]",
  },
  fam: {
    label: "Família e derivações",
    hint: "Derivados do radical técnico e locuções de apoio",
    pill: "border border-[var(--orb-fam)]/40 bg-[var(--orb-fam-fill)] text-[var(--orb-fam-ink)]",
    dot: "bg-[var(--orb-fam)]",
  },
};

const EMPTY_OFF = new Set<string>();

/** Aba Bases › Porteira: Raio-X visual e didático de como a pesquisa foi montada e executada. */
export function PorteiraXray({ research, totalSources = 0 }: { research: Research; totalSources?: number }) {
  const [hover, setHover] = useState<string | null>(null);
  const [diagram, setDiagram] = useState<"orbits" | "family">("orbits");
  const st = research.settings;
  const r = research.result;
  const lex = r?.lexical;
  const sem = r?.semantic;
  const multi = r?.multi;
  const head = research.term;
  const typed = st.porteiraTyped;
  const scope = lex?.field?.scope ?? (st.termScope === "literal" ? "literal" : "campo");
  const isLiteral = scope === "literal";
  const searchType = st.searchType ?? "hybrid";
  const noneSelected = st.sources.includes(NO_SOURCES);
  const selectedSourcesCount = noneSelected ? 0 : st.sources.length || totalSources;

  // Reconstrói as órbitas finais usadas a partir do resultado da pesquisa
  const eq = !multi && r ? equivalentsOf(head, r, r)[0] : undefined;
  const { byForm, semantic: semBase } = canonCounts(r?.canon);
  const inflSet = new Set(
    [head, ...(lex?.thesaurusForms ?? []), ...(lex?.funnelForms ?? []), ...(lex?.field?.inflections ?? [])].map(fold),
  );
  const vizSet = new Set(
    [...(lex?.layerForms?.vizinhanca ?? []), ...(lex?.field?.synonyms ?? []).map((x) => x.form)].map(fold),
  );
  const offList = st.fieldOff ?? [];
  const offSet = new Set(offList.map(fold));

  const words: XrayWord[] = (eq?.forms ?? [])
    .filter((f) => f.origin === "termo" || !offSet.has(fold(f.form)))
    .map((f) => {
      const k = fold(f.form);
      // 2 camadas semânticas enxutas: Mesmo Conceito (termo, flexões, siglas e sinônimos) vs Família/Derivações
      const layer: "infl" | "fam" = f.origin === "termo" || inflSet.has(k) || f.origin === "ia" || vizSet.has(k) ? "infl" : "fam";
      return { form: f.form, docs: f.docs, layer, origin: f.origin, kind: f.origin, base: byForm.get(k) ?? 0 };
    });

  // Formas que vão ao diagrama OrbitFigure (exclui o termo-centro, que já aparece no sol)
  const orbitWords: OrbWord[] = words.filter((w) => fold(w.form) !== fold(head));
  const byLayer = (l: "infl" | "fam") => words.filter((w) => w.layer === l);
  const sumDocs = (l: "infl" | "fam") => byLayer(l).reduce((acc, w) => acc + (w.docs ?? 0), 0);

  const lexExecuted = Boolean(lex && !lex.skipped);
  const semExecuted = Boolean(sem && !sem.skipped && searchType !== "lexical");
  const isHybrid = searchType === "hybrid" && lexExecuted && semExecuted;
  const qMeta = sem?.queryMeta;
  const semShownCount = (sem?.items?.length ?? 0) + (sem?.more?.length ?? 0);
  const expandedCount = lex?.alsoRead?.reduce((acc, s) => acc + s.total, 0) ?? 0;
  const canonCount = r?.canon?.items?.length ?? 0;

  return (
    <div className="space-y-5">
      {/* 1. Identidade da consulta: o que entrou na Porteira */}
      <ToneCard
        tone="clay"
        title="O que entrou na Porteira"
        icon={<Compass size={14} />}
        aside={
          <span className="text-xs text-muted">
            {selectedSourcesCount} {selectedSourcesCount === 1 ? "obra" : "obras"} · {SEARCH_TYPE_LABEL[searchType] ?? searchType}
          </span>
        }
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1 space-y-1.5">
            <p className="text-[11px] font-medium tracking-wide text-muted uppercase">
              {multi ? (multi.mode === "relation" ? "Relação de conceitos" : "Múltiplos conceitos") : isLiteral ? "Termo literal" : "Campo semântico ampliado"}
            </p>
            <p className="font-serif text-[1.6rem] leading-tight text-ink">{head}</p>
            {!multi && typed && fold(typed) !== fold(head) && (
              <p className="inline-flex flex-wrap items-center gap-1.5 text-[12.5px] text-muted">
                <span>Digitado:</span>
                <span className="font-serif italic text-ink-soft">«{typed}»</span>
                <ArrowRight size={12} aria-hidden />
                <span className="font-serif text-ink">«{head}»</span>
                {st.porteiraReason && <span className="text-[11.5px]">({st.porteiraReason})</span>}
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Pill tone="sky">{SEARCH_TYPE_LABEL[searchType] ?? searchType}</Pill>
            <Pill tone={isLiteral ? "amber" : "sage"}>{isLiteral ? "Só o termo" : "A ideia (órbitas)"}</Pill>
            {st.researchMode === "corpus" ? (
              <Pill tone="clay">Busca Corpus</Pill>
            ) : (
              <Pill tone="lav">{st.model}</Pill>
            )}
          </div>
        </div>

        {(st.acepcao || st.userSense || st.queryPlan?.intencao) && (
          <div className="mt-4 space-y-2 rounded-xl border border-line/80 bg-paper/70 px-3.5 py-3 text-[12.5px] leading-relaxed">
            {st.acepcao && (
              <p className="text-ink-soft">
                <span className="font-semibold text-ink">Acepção selecionada:</span> {st.acepcao}
                {!!st.acepcaoOutras?.length && (
                  <span className="ml-1.5 text-[11.5px] text-muted">
                    (excluindo: {st.acepcaoOutras.join(", ")})
                  </span>
                )}
              </p>
            )}
            {st.userSense && (
              <p className="text-ink-soft">
                <Sparkles size={12} className="mr-1 inline align-[-1px] text-clay" aria-hidden />
                <span className="font-semibold text-ink">Explicação / nuance do pesquisador:</span> {st.userSense}
              </p>
            )}
            {st.queryPlan?.intencao && (
              <p className="text-ink-soft">
                <Lightbulb size={12} className="mr-1 inline align-[-1px] text-clay" aria-hidden />
                <span className="font-semibold text-ink">Leitura da consulta pela IA:</span> {st.queryPlan.intencao}
                {st.queryPlan.recorte && <span className="text-muted"> · recorte: {st.queryPlan.recorte}</span>}
              </p>
            )}
          </div>
        )}
      </ToneCard>

      {/* 2. Órbitas finais usadas na pesquisa */}
      {!multi ? (
        <ToneCard
          tone="indigo"
          title="Órbitas finais usadas"
          icon={<Filter size={14} />}
          aside={
            <span className="text-xs text-muted tabular-nums">
              {words.length} {words.length === 1 ? "forma ativa" : "formas ativas"}
              {offList.length > 0 ? ` · ${offList.length} fora da busca` : ""}
            </span>
          }
        >
          <div className="grid items-center gap-8 xl:grid-cols-[minmax(480px,640px)_minmax(0,1fr)] lg:grid-cols-[minmax(420px,560px)_minmax(0,1fr)]">
            <div className="mx-auto flex w-full max-w-[640px] flex-col items-center gap-3">
              <div role="tablist" aria-label="Visualização das órbitas" className="inline-flex rounded-full border border-line bg-paper p-0.5 text-[11.5px]">
                <button
                  type="button"
                  role="tab"
                  aria-selected={diagram === "orbits"}
                  onClick={() => setDiagram("orbits")}
                  className={cx(
                    "inline-flex items-center gap-1.5 rounded-full px-3 py-1 transition-colors",
                    diagram === "orbits" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink",
                  )}
                >
                  <Orbit size={12} aria-hidden /> Órbitas
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={diagram === "family"}
                  onClick={() => setDiagram("family")}
                  className={cx(
                    "inline-flex items-center gap-1.5 rounded-full px-3 py-1 transition-colors",
                    diagram === "family" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink",
                  )}
                >
                    <GitFork size={12} aria-hidden /> Anatomia e família
                </button>
              </div>
              {diagram === "orbits" ? (
                <div className="w-full rounded-2xl border border-line/70 bg-paper/45 p-3 sm:p-4">
                  <OrbitFigure
                    term={head}
                    words={orbitWords}
                    step={isLiteral ? "literal" : "amplo"}
                    off={EMPTY_OFF}
                    onToggle={() => undefined}
                    loading={false}
                    loadingSyn={false}
                    famCap={st.familyMax ?? 12}
                    semanticTwoRings
                    hover={hover}
                    onHover={setHover}
                    className="w-full"
                  />
                </div>
              ) : (
                <PorteiraFamilyMap
                  term={head}
                  root={lex?.field?.rootDisplay ?? r?.neologia?.root}
                  words={orbitWords}
                  step={isLiteral ? "literal" : "amplo"}
                  off={EMPTY_OFF}
                  hover={hover}
                  onHover={setHover}
                  interactive={false}
                />
              )}
            </div>

            <div className="space-y-4">
              {(["infl", "fam"] as const).map((layer) => {
                if (isLiteral && layer !== "infl") return null;
                const list = byLayer(layer);
                const meta = LAYER_META[layer];
                return (
                  <div key={layer} className="space-y-2.5">
                    <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line/70 pb-1.5">
                      <div className="flex items-center gap-2">
                        <span aria-hidden className={cx("size-2.5 shrink-0 rounded-full", meta.dot)} />
                        <span className="text-[13.5px] font-semibold text-ink">{meta.label}</span>
                        <span className="text-[12px] text-muted">· {meta.hint}</span>
                      </div>
                      <span className="text-[12px] tabular-nums text-muted">
                        {list.length} {list.length === 1 ? "forma" : "formas"}
                        {sumDocs(layer) > 0 ? ` · ~${fmt(sumDocs(layer))} ¶` : ""}
                      </span>
                    </div>
                    {list.length > 0 ? (
                      <div className="flex flex-wrap gap-2">
                        {list.map((w) => {
                          const lit = !!hover && fold(hover) === fold(w.form);
                          const o = ORIGIN[w.kind] ?? ORIGIN.thesaurus;
                          return (
                            <span
                              key={w.form}
                              onMouseEnter={() => setHover(w.form)}
                              onMouseLeave={() => setHover(null)}
                              title={`${formLabel(w.form)} · ${o.label}${w.docs != null ? ` · ${fmt(w.docs)} parágrafos` : ""}${w.base ? ` · ${fmt(w.base)} na base canônica` : ""}`}
                              className={cx(
                                "inline-flex items-baseline gap-1.5 rounded-full px-3 py-1 text-[13.5px] transition-shadow",
                                meta.pill,
                                lit && "ring-2 ring-clay/45",
                              )}
                            >
                              <span className="font-serif">{formLabel(w.form)}</span>
                              {w.docs != null && <span className="text-[11.5px] tabular-nums opacity-75">{fmt(w.docs)}</span>}
                              {w.base > 0 && <span className="text-[10.5px] font-medium opacity-80">({w.base} base)</span>}
                              {w.kind === "ia" && <Sparkles size={11} className="self-center opacity-80" aria-label="sugerido pela IA" />}
                            </span>
                          );
                        })}
                      </div>
                    ) : (
                      <p className="text-[12.5px] text-muted">Nenhuma forma nesta órbita para as obras selecionadas.</p>
                    )}
                  </div>
                );
              })}

              {offList.length > 0 && (
                <details className="rounded-xl border border-line bg-paper/60 px-3 py-2 text-[12px] text-muted">
                  <summary className="cursor-pointer font-medium text-ink-soft">
                    Fora da busca ({offList.length} {offList.length === 1 ? "forma descartada" : "formas descartadas"} na Porteira)
                  </summary>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {offList.map((f) => (
                      <span key={f} className="inline-flex items-center gap-1 rounded-full border border-line bg-surface px-2 py-0.5 font-serif line-through">
                        <X size={10} aria-hidden />
                        {formLabel(f)}
                      </span>
                    ))}
                  </div>
                </details>
              )}
            </div>
          </div>
        </ToneCard>
      ) : (
        <ToneCard tone="indigo" title="Conceitos da consulta" icon={<Filter size={14} />}>
          <div className="flex flex-wrap gap-2">
            {multi.parts.map((p) => (
              <Pill key={p} tone="sky">{p}</Pill>
            ))}
          </div>
          <p className="mt-2 text-[12.5px] text-muted">
            Modo: {multi.mode === "relation" ? "Relação entre os conceitos no mesmo parágrafo" : "Cada conceito isolado e em conjunto"}.
          </p>
        </ToneCard>
      )}

      {/* 3. Raio-X da Execução: Léxica, Semântica e Híbrida */}
      <div className={cx("grid gap-5", lexExecuted && semExecuted && "lg:grid-cols-2")}>
        {lexExecuted && (
          <ToneCard
            tone="sky"
            title="Raio-X da busca léxica"
            icon={<Search size={14} />}
            aside={<span className="text-xs text-muted tabular-nums">{fmt(lex?.totalFound ?? 0)} parágrafos</span>}
          >
            <div className="space-y-3 text-[12.5px]">
              <div>
                <p className="mb-1 text-[11px] font-medium tracking-wide text-muted uppercase">Expressão enviada ao motor</p>
                <code className="block overflow-x-auto rounded-xl border border-line bg-paper px-3 py-2 font-mono text-[12px] text-ink">
                  {lex?.query || research.query || head}
                </code>
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-[12px]">
                <div>
                  <dt className="text-muted">Correspondência</dt>
                  <dd className="font-medium text-ink">{MATCH_LABEL[st.lexicalMatch] ?? st.lexicalMatch}</dd>
                </div>
                <div>
                  <dt className="text-muted">Ordenação</dt>
                  <dd className="font-medium text-ink">{ORDER_LABEL[st.ordering] ?? st.ordering}</dd>
                </div>
                <div>
                  <dt className="text-muted">Prefixo (*)</dt>
                  <dd className="font-medium text-ink">{st.lexicalStem ? "Ativado" : "Desativado"}</dd>
                </div>
                <div>
                  <dt className="text-muted">Obras com achados</dt>
                  <dd className="font-medium text-ink tabular-nums">
                    {lex?.sources?.length ?? 0} {lex?.sources?.length === 1 ? "obra" : "obras"}
                  </dd>
                </div>
              </dl>
              {lex?.fallback?.note && (
                <p className="rounded-lg bg-paper px-2.5 py-1.5 text-[12px] text-muted">{lex.fallback.note}</p>
              )}
              {st.lexicalQuery?.trim() && (
                <p className="rounded-lg bg-paper px-2.5 py-1.5 text-[12px] text-muted">
                  Expressão léxica manual definida nos Ajustes.
                </p>
              )}
            </div>
          </ToneCard>
        )}

        {semExecuted && (
          <ToneCard
            tone="teal"
            title={isHybrid ? "Raio-X da busca semântica (camada híbrida)" : "Raio-X da busca semântica"}
            icon={<Network size={14} />}
            aside={<span className="text-xs text-muted tabular-nums">{fmt(semShownCount)} trechos</span>}
          >
            <div className="space-y-3 text-[12.5px]">
              <div>
                <p className="mb-1 text-[11px] font-medium tracking-wide text-muted uppercase">Consulta vetorizada</p>
                <div className="rounded-xl border border-line bg-paper px-3 py-2 font-serif text-[13.5px] text-ink">
                  {qMeta?.query || head}
                </div>
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-[12px]">
                <div>
                  <dt className="text-muted">Composição do vetor</dt>
                  <dd className="font-medium text-ink">
                    {qMeta?.composedVector
                      ? "Composto (70% termo + 30% contexto)"
                      : sem?.glossaryContext === "used" || st.acepcao || st.userSense
                        ? "Composto com contexto local"
                        : "Vetor direto da consulta"}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted">Limiar de similaridade</dt>
                  <dd className="font-medium text-ink tabular-nums">
                    {qMeta?.calibrated ? "Calibrado por obra" : `≥ ${(qMeta?.minScore ?? st.semanticMinScore ?? 0.35).toFixed(2)}`}
                  </dd>
                </div>
                {qMeta?.contextSources && qMeta.contextSources.length > 0 && (
                  <div className="col-span-2">
                    <dt className="text-muted">Fontes do contexto vetorial</dt>
                    <dd className="mt-1 flex flex-wrap gap-1.5">
                      {qMeta.contextSources.map((src) => <Pill key={src} tone="teal">{src}</Pill>)}
                    </dd>
                  </div>
                )}
                {sem?.candidates != null && (
                  <div>
                    <dt className="text-muted">Candidatos vetoriais</dt>
                    <dd className="font-medium text-ink tabular-nums">{fmt(sem.candidates)}</dd>
                  </div>
                )}
                {isHybrid && (
                  <div>
                    <dt className="text-muted">Deduplicação híbrida</dt>
                    <dd className="font-medium text-ink">
                      {sem?.excludedLexical != null ? `${fmt(sem.excludedLexical)} já na léxica` : "Sem repetir a léxica"}
                    </dd>
                  </div>
                )}
              </dl>
              {isHybrid && (
                <p className="rounded-lg bg-[var(--tone-teal-bg)]/60 px-2.5 py-1.5 text-[12px] text-ink-soft">
                  Modo híbrido: a busca semântica traz parágrafos que tratam da ideia <b>sem usar o termo literal</b>, complementando a busca léxica.
                </p>
              )}
            </div>
          </ToneCard>
        )}
      </div>

      {/* 4. Fluxo até a base (resumo quantitativo) */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl border border-line bg-surface px-4 py-3 text-[12px] text-muted">
        <span className="inline-flex items-center gap-1.5 font-semibold text-ink-soft">
          <Layers size={13} className="text-clay" aria-hidden />
          Resumo do fluxo:
        </span>
        {lexExecuted && <span>Léxica: <b className="text-ink tabular-nums">{fmt(lex?.totalFound ?? 0)}</b> ¶</span>}
        {expandedCount > 0 && <span>· Expandida: <b className="text-ink tabular-nums">{fmt(expandedCount)}</b> ¶</span>}
        {semExecuted && <span>· Semântica: <b className="text-ink tabular-nums">{fmt(semShownCount)}</b> trechos</span>}
        {canonCount > 0 && (
          <span>
            · Base canônica: <b className="text-ink tabular-nums">{fmt(canonCount)}</b> trechos [T#]
            {semBase > 0 ? ` (${fmt(semBase)} pela semântica)` : ""}
          </span>
        )}
      </div>
    </div>
  );
}
