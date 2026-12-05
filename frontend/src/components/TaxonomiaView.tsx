import { ChevronDown, ChevronRight, FolderTree, Layers, Sparkles } from "lucide-react";
import { useMemo, useState } from "react";
import { CiteChip, citeNum, CiteText, useCitationsMap } from "../lib/citations";
import { InlineCorpus } from "../lib/text";
import { toneVars, type Tone } from "../lib/tones";
import type { CanonBase, CanonItem, Citation, TaxonomiaGrupo, TaxonomiaResult, TaxonomiaSingular } from "../lib/types";
import { Skeleton } from "./results/shared";
import { cx, InfoTip, Pill, ToneCard } from "./ui";

const BLOCK_TONES: Tone[] = ["teal", "sky", "indigo", "lav", "olive", "sage", "clay", "plum"];

type PassageData = {
  id: string;
  source: string;
  title?: string;
  page?: string;
  text: string;
  score?: number;
  level?: number;
};

function fmtPct(n: number, total: number): string {
  if (!total) return "0%";
  return `${Math.round((n / total) * 100)}%`;
}

function resolvePassage(
  id: string,
  canonById: Map<string, CanonItem>,
  citeMap: Map<string, Citation>,
): PassageData | null {
  const c = canonById.get(id);
  if (c) {
    return {
      id: c.id,
      source: c.source,
      title: c.title,
      page: c.page,
      text: c.text,
      score: c.score ?? undefined,
      level: c.level ?? undefined,
    };
  }
  const cit = citeMap.get(id);
  if (cit) {
    return {
      id: cit.id,
      source: cit.source,
      title: cit.title,
      page: cit.page,
      text: cit.text,
    };
  }
  return null;
}

function PassageRow({
  id,
  passage,
  re,
}: {
  id: string;
  passage: PassageData | null;
  re?: RegExp | null;
}) {
  return (
    <div className="rounded-lg border border-line/80 bg-surface/60 px-3 py-2.5 text-[13px] leading-relaxed">
      <div className="mb-1 flex flex-wrap items-center gap-1.5 text-[11.5px] text-muted">
        <CiteChip id={id} />
        {passage ? (
          <>
            <span className="font-medium text-ink-soft">{passage.source}</span>
            {passage.title && <span>· {passage.title}</span>}
            {passage.page && <span>· p. {passage.page}</span>}
            {passage.score != null && (
              <span className="ml-auto tabular-nums text-[11px] text-muted">
                nota {passage.score.toFixed(1).replace(".", ",")}
              </span>
            )}
          </>
        ) : (
          <span>Trecho {citeNum(id)}</span>
        )}
      </div>
      {passage ? (
        <p className="text-ink-soft">
          <InlineCorpus text={passage.text} re={re} />
        </p>
      ) : (
        <p className="text-[12px] italic text-muted">Texto original indisponível nesta visualização.</p>
      )}
    </div>
  );
}

function GrupoCard({
  grupo,
  tone,
  total,
  canonById,
  citeMap,
  re,
}: {
  grupo: TaxonomiaGrupo;
  tone: Tone;
  total: number;
  canonById: Map<string, CanonItem>;
  citeMap: Map<string, Citation>;
  re?: RegExp | null;
}) {
  const [openPassages, setOpenPassages] = useState(false);
  const count = grupo.items.length;

  return (
    <div id={`tax-grupo-${grupo.id}`} className="scroll-mt-20">
      <ToneCard
        tone={tone}
        icon={<Layers size={15} />}
        title={grupo.titulo}
        aside={
          <span className="flex items-center gap-1.5 text-[11.5px] tabular-nums text-muted">
            <Pill tone={tone}>
              {count} {count === 1 ? "trecho" : "trechos"} · {fmtPct(count, total)}
            </Pill>
          </span>
        }
      >
        <div className="space-y-3">
          {/* Critério de fronteira */}
          {grupo.criterio && (
            <p className="rounded-lg bg-[var(--tone-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-fg)]">
              <span className="font-semibold">Critério de fronteira:</span> {grupo.criterio}
            </p>
          )}

          {/* Síntese citando [T#] */}
          {grupo.sintese && (
            <p className="text-[14px] leading-relaxed text-ink">
              <CiteText text={grupo.sintese} />
            </p>
          )}

          {/* Subgrupos internos para blocos densos */}
          {!!grupo.subgrupos?.length && (
            <div className="space-y-2 pt-1">
              <p className="text-[11px] font-semibold tracking-wide text-muted uppercase">
                Subdivisões internas ({grupo.subgrupos.length})
              </p>
              <div className="grid gap-2 sm:grid-cols-2">
                {grupo.subgrupos.map((sg, idx) => (
                  <div
                    key={`${sg.titulo}-${idx}`}
                    className="rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)]/45 px-3 py-2.5"
                  >
                    <div className="mb-1 flex flex-wrap items-center justify-between gap-1.5">
                      <span className="text-[13px] font-semibold text-ink">{sg.titulo}</span>
                      <span className="text-[11px] tabular-nums text-muted">
                        {sg.items.length} {sg.items.length === 1 ? "trecho" : "trechos"}
                      </span>
                    </div>
                    {sg.descricao && (
                      <p className="mb-1.5 text-[12.5px] leading-snug text-ink-soft">
                        <CiteText text={sg.descricao} />
                      </p>
                    )}
                    {!!sg.items.length && (
                      <div className="flex flex-wrap items-center gap-1">
                        {sg.items.map((id) => (
                          <CiteChip key={id} id={id} />
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Trechos originais expansíveis */}
          {count > 0 && (
            <div className="border-t border-line/70 pt-2.5">
              <button
                type="button"
                onClick={() => setOpenPassages((v) => !v)}
                aria-expanded={openPassages}
                className="flex items-center gap-1.5 text-[12.5px] font-medium text-[var(--tone)] hover:underline"
              >
                {openPassages ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                {openPassages ? "Ocultar" : "Ver"} {count} {count === 1 ? "trecho original" : "trechos originais"}
              </button>
              {openPassages && (
                <div className="mt-2.5 space-y-2">
                  {grupo.items.map((id) => (
                    <PassageRow
                      key={id}
                      id={id}
                      passage={resolvePassage(id, canonById, citeMap)}
                      re={re}
                    />
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </ToneCard>
    </div>
  );
}

function SingularRow({
  item,
  passage,
  re,
}: {
  item: TaxonomiaSingular;
  passage: PassageData | null;
  re?: RegExp | null;
}) {
  const [open, setOpen] = useState(false);

  return (
    <div className="rounded-xl border border-[var(--tone-amber-bd)] bg-surface/75 px-3.5 py-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <Pill tone="amber">{item.rotulo}</Pill>
        <CiteChip id={item.id} />
        {passage && (
          <span className="text-[11.5px] text-muted">
            {passage.source}
            {passage.title ? ` · ${passage.title}` : ""}
          </span>
        )}
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="ml-auto flex items-center gap-1 text-[11.5px] font-medium text-[var(--tone-amber-fg)] hover:underline"
        >
          {open ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
          {open ? "Ocultar trecho" : "Ler trecho"}
        </button>
      </div>
      {item.nota && (
        <p className="mt-1.5 text-[13px] leading-snug text-ink-soft">
          <CiteText text={item.nota} />
        </p>
      )}
      {open && passage && (
        <div className="mt-2 rounded-lg border border-line/80 bg-surface px-3 py-2 text-[12.5px] leading-relaxed text-ink-soft">
          <InlineCorpus text={passage.text} re={re} />
        </div>
      )}
    </div>
  );
}

export function taxonomiaCount(tax?: TaxonomiaResult): number | undefined {
  if (!tax) return undefined;
  const n = (tax.grupos?.length ?? 0) + (tax.singulares?.length ? 1 : 0);
  return n > 0 ? n : undefined;
}

export function TaxonomiaView({
  taxonomia,
  canon,
  running,
  disabled,
  re,
}: {
  taxonomia?: TaxonomiaResult;
  canon?: CanonBase;
  running?: boolean;
  disabled?: boolean;
  re?: RegExp | null;
}) {
  const citeMap = useCitationsMap();
  const canonById = useMemo(
    () => new Map((canon?.items ?? []).map((it) => [it.id, it])),
    [canon],
  );

  if (disabled && !taxonomia) {
    return (
      <p className="text-sm text-muted">
        A aba <b>Taxonomia</b> estava desligada nesta pesquisa. Ative-a em <b>Ajustes › Abas › Taxonomia</b> (Deep Research) para estratificar a Base Canônica em blocos por afinidade semântica.
      </p>
    );
  }

  if (!taxonomia) {
    return running ? (
      <Skeleton lines={6} />
    ) : (
      <p className="text-sm text-muted">
        Nenhuma taxonomia gerada nesta pesquisa.
      </p>
    );
  }

  if (taxonomia.error) {
    return (
      <p className="rounded-lg bg-[var(--tone-rose-bg)] px-3.5 py-2.5 text-sm text-[var(--tone-rose-fg)]">
        Não foi possível gerar a Taxonomia: {taxonomia.error}
      </p>
    );
  }

  const grupos = taxonomia.grupos ?? [];
  const singulares = taxonomia.singulares ?? [];
  const total = taxonomia.totalItems || (grupos.reduce((s, g) => s + g.items.length, 0) + singulares.length);

  if (!grupos.length && !singulares.length) {
    return (
      <p className="text-sm text-muted">
        {taxonomia.note ?? "A Base Canônica não possui trechos suficientes para estratificação taxonômica."}
      </p>
    );
  }

  const scrollTo = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="space-y-4">
      {/* Panorama da estratificação */}
      <ToneCard
        tone="teal"
        icon={<FolderTree size={15} />}
        title="Mapa taxonômico da Base Canônica"
        aside={
          <span className="flex items-center gap-2 text-[11.5px] text-muted">
            <span className="tabular-nums">
              {total} {total === 1 ? "trecho" : "trechos"} · {grupos.length} {grupos.length === 1 ? "bloco" : "blocos"}
              {singulares.length > 0 ? ` · ${singulares.length} ${singulares.length === 1 ? "aporte singular" : "aportes singulares"}` : ""}
            </span>
            <InfoTip label="Como a Taxonomia é montada">
              <p className="mb-1 font-semibold">Estratificação emergente em 3 etapas</p>
              <p className="text-muted">
                Primeiro a IA lê toda a Base Canônica para descobrir as categorias reais que emergem do material (sem rótulos fixos). Em seguida, cada trecho é classificado com rigor pela Decisions API nas categorias descobertas — e os ângulos únicos vão para <b>Aportes Singulares</b> com microrrótulo próprio. Por fim, cada bloco ganha síntese citando [T#] e subdivisões quando é muito denso.
              </p>
            </InfoTip>
          </span>
        }
      >
        <div className="space-y-3">
          {taxonomia.criterioGeral && (
            <p className="text-[13.5px] leading-relaxed text-ink">
              <span className="font-semibold text-[var(--tone)]">Eixo organizador:</span> {taxonomia.criterioGeral}
            </p>
          )}

          {/* Barra proporcional */}
          {total > 0 && (
            <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-[var(--tone-bg)]">
              {grupos.map((g, i) => {
                const tone = BLOCK_TONES[i % BLOCK_TONES.length];
                const pct = (g.items.length / total) * 100;
                return (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => scrollTo(`tax-grupo-${g.id}`)}
                    style={{ ...toneVars(tone), width: `${pct}%` }}
                    title={`${g.titulo}: ${g.items.length} trechos (${fmtPct(g.items.length, total)})`}
                    className="h-full bg-[var(--tone)] opacity-75 transition-opacity hover:opacity-100"
                  />
                );
              })}
              {singulares.length > 0 && (
                <button
                  type="button"
                  onClick={() => scrollTo("tax-aportes-singulares")}
                  style={{ ...toneVars("amber"), width: `${(singulares.length / total) * 100}%` }}
                  title={`Aportes Singulares: ${singulares.length} trechos (${fmtPct(singulares.length, total)})`}
                  className="h-full bg-[var(--tone)] opacity-60 transition-opacity hover:opacity-100"
                />
              )}
            </div>
          )}

          {/* Navegação rápida por pills */}
          <div className="flex flex-wrap gap-1.5">
            {grupos.map((g, i) => {
              const tone = BLOCK_TONES[i % BLOCK_TONES.length];
              return (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => scrollTo(`tax-grupo-${g.id}`)}
                  style={toneVars(tone)}
                  className={cx(
                    "inline-flex items-center gap-1.5 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--tone-fg)] transition-opacity hover:opacity-85",
                  )}
                >
                  <span>{g.titulo}</span>
                  <span className="tabular-nums opacity-75">{g.items.length}</span>
                </button>
              );
            })}
            {singulares.length > 0 && (
              <button
                type="button"
                onClick={() => scrollTo("tax-aportes-singulares")}
                style={toneVars("amber")}
                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--tone-fg)] transition-opacity hover:opacity-85"
              >
                <Sparkles size={11} />
                <span>Aportes Singulares</span>
                <span className="tabular-nums opacity-75">{singulares.length}</span>
              </button>
            )}
          </div>
        </div>
      </ToneCard>

      {/* Blocos emergentes */}
      <div className="space-y-4">
        {grupos.map((g, i) => (
          <GrupoCard
            key={g.id}
            grupo={g}
            tone={BLOCK_TONES[i % BLOCK_TONES.length]}
            total={total}
            canonById={canonById}
            citeMap={citeMap}
            re={re}
          />
        ))}
      </div>

      {/* Aportes Singulares */}
      {singulares.length > 0 && (
        <div id="tax-aportes-singulares" className="scroll-mt-20">
          <ToneCard
            tone="amber"
            icon={<Sparkles size={15} />}
            title="Aportes Singulares"
            aside={
              <Pill tone="amber">
                {singulares.length} {singulares.length === 1 ? "trecho" : "trechos"} · {fmtPct(singulares.length, total)}
              </Pill>
            }
          >
            <div className="space-y-2.5">
              <p className="text-[12.5px] leading-snug text-muted">
                Trechos relevantes da Base Canônica que trazem ângulos únicos ou pouco recorrentes — sem volume suficiente para formar um bloco coletivo, preservados aqui com microrrótulo próprio.
              </p>
              <div className="space-y-2">
                {singulares.map((item) => (
                  <SingularRow
                    key={item.id}
                    item={item}
                    passage={resolvePassage(item.id, canonById, citeMap)}
                    re={re}
                  />
                ))}
              </div>
            </div>
          </ToneCard>
        </div>
      )}
    </div>
  );
}
