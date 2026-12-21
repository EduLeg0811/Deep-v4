import { ArrowRight, FolderTree, Layers, Sparkles } from "lucide-react";
import { useMemo } from "react";
import { CiteChip, citedEcAllRecordId, citeNum, CiteText, formatCitationText, splitCites, useCitationsMap } from "../lib/citations";
import { sourceNickname } from "../lib/apelidos";
import { InlineCorpus } from "../lib/text";
import { sourceTone, toneVars, type Tone } from "../lib/tones";
import type {
  CanonBase,
  CanonItem,
  Citation,
  TaxonomiaGrupo,
  TaxonomiaItemNote,
  TaxonomiaResult,
  TaxonomiaSingular,
} from "../lib/types";
import { Skeleton } from "./results/shared";
import type { SubTabSpec } from "./results/TabBar";
import { InfoTip, Pill, ToneCard } from "./ui";

const TAXONOMIA_BLOCK_TONES: Tone[] = ["teal", "sky", "indigo", "lav", "olive", "sage", "clay", "plum"];

type PassageData = {
  id: string;
  source: string;
  indexId?: string;
  recordId?: string;
  row?: Citation["row"];
  contextRows?: number[];
  title: string;
  page?: string;
  text: string;
  score?: number;
  level?: number;
};

function fmtPct(n: number, total: number): string {
  if (!total) return "0%";
  return `${Math.round((n / total) * 100)}%`;
}

/** Garante epígrafe limpa terminada exatamente em um ponto final. */
function formatEpigraph(raw?: string): string {
  const clean = (raw ?? "").trim().replace(/[.:;\-\s]+$/, "");
  return clean ? `${clean}.` : "";
}

function resolvePassage(
  id: string,
  canonById: Map<string, CanonItem>,
  citeMap: Map<string, Citation>,
): PassageData | null {
  const c = canonById.get(id);
  const cit = citeMap.get(id);
  if (c) {
    return {
      id: c.id,
      source: c.source,
      indexId: c.indexId,
      recordId: citedEcAllRecordId(c, cit),
      row: c.row,
      title: c.title,
      page: c.page,
      text: c.text,
      score: c.score ?? undefined,
      level: c.level ?? undefined,
    };
  }
  if (cit) {
    return {
      id: cit.id,
      source: cit.source,
      indexId: cit.indexId,
      recordId: cit.recordId,
      row: cit.row,
      contextRows: cit.contextRows,
      title: cit.title,
      page: cit.page,
      text: cit.text,
    };
  }
  return null;
}

function stableSourceIdx(key: string): number {
  let h = 0;
  for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) | 0;
  return Math.abs(h);
}

function resolveSourcesForItem(
  id: string,
  sintese: string | undefined,
  canonById: Map<string, CanonItem>,
  citeMap: Map<string, Citation>,
  sourceIndex?: Map<string, number>,
): { key: string; abbr: string; label: string; tone: Tone }[] {
  const ids = [id];
  if (sintese) {
    for (const part of splitCites(sintese)) {
      if (Array.isArray(part)) {
        for (const cid of part) {
          if (!ids.includes(cid)) ids.push(cid);
        }
      }
    }
  }
  const out: { key: string; abbr: string; label: string; tone: Tone }[] = [];
  const seen = new Set<string>();
  for (const cid of ids) {
    const p = resolvePassage(cid, canonById, citeMap);
    if (!p) continue;
    const key = (p.indexId || p.source || "").toLowerCase();
    if (!key || seen.has(key)) continue;
    seen.add(key);
    const abbr = p.indexId ? sourceNickname(p.indexId, p.source) : p.source;
    const idx = p.indexId && sourceIndex?.has(p.indexId)
      ? sourceIndex.get(p.indexId)!
      : stableSourceIdx(key);
    out.push({ key, abbr, label: p.source || abbr, tone: sourceTone(idx) });
  }
  return out;
}

/** Monta a lista de sub-abas dinâmicas da 2ª linha do TabBar quando a aba Taxonomia está ativa. */
export function taxonomiaSubTabs(tax?: TaxonomiaResult): SubTabSpec[] {
  if (!tax || tax.error) return [];
  const grupos = tax.grupos ?? [];
  const singulares = tax.singulares ?? [];
  if (!grupos.length && !singulares.length) return [];
  const total = tax.totalItems || (grupos.reduce((s, g) => s + g.items.length, 0) + singulares.length);
  const out: SubTabSpec[] = [
    { id: "mapa", label: "Mapa", icon: <FolderTree size={14} />, tone: "teal", count: total },
    ...grupos.map((g, i): SubTabSpec => ({
      id: g.id,
      label: g.titulo,
      icon: <Layers size={14} />,
      tone: TAXONOMIA_BLOCK_TONES[i % TAXONOMIA_BLOCK_TONES.length],
      count: g.items.length,
    })),
  ];
  if (singulares.length > 0) {
    out.push({
      id: "singulares",
      label: "Aportes Singulares",
      icon: <Sparkles size={14} />,
      tone: "amber",
      count: singulares.length,
    });
  }
  return out;
}

export function taxonomiaCount(tax?: TaxonomiaResult): number | undefined {
  if (!tax) return undefined;
  const n = (tax.grupos?.length ?? 0) + (tax.singulares?.length ? 1 : 0);
  return n > 0 ? n : undefined;
}

/** Linha de item referenciado [T#]: **Epígrafe.** Frase sintética + chip [T#] e pills das fontes no canto direito. */
function EpigraphItemRow({
  id,
  epigrafe,
  sintese,
  passage,
  sources,
  re,
}: {
  id: string;
  epigrafe?: string;
  sintese?: string;
  passage: PassageData | null;
  sources: { key: string; abbr: string; label: string; tone: Tone }[];
  re?: RegExp | null;
}) {
  const ep = formatEpigraph(epigrafe || passage?.title || `Trecho ${citeNum(id)}`);
  const body = sintese?.trim() || "";

  return (
    <li className="flex items-start justify-between gap-3 rounded-xl border border-line/75 bg-surface/65 px-3.5 py-2.5 text-[13.5px] leading-relaxed text-ink">
      <div className="min-w-0 flex-1">
        <strong className="font-semibold text-ink">{ep}</strong>
        {body ? (
          <>
            {" "}
            <CiteText text={body} />
          </>
        ) : passage ? (
          <>
            {" "}
            <span className="text-ink-soft">
              <InlineCorpus text={formatCitationText({ ...passage, text: passage.text.slice(0, 220) })
                + (passage.text.length > 220 ? "…" : "")} re={re} />
            </span>
          </>
        ) : null}{" "}
        <span className="inline-flex align-baseline">
          <CiteChip id={id} />
        </span>
      </div>
      {sources.length > 0 && (
        <div className="mt-0.5 flex shrink-0 flex-wrap items-center justify-end gap-1">
          {sources.map((src) => (
            <span key={src.key} title={src.label}>
              <Pill tone={src.tone}>{src.abbr}</Pill>
            </span>
          ))}
        </div>
      )}
    </li>
  );
}

/** Sub-aba de um grupo emergente: síntese + critério no topo e cada subdivisão interna como um card próprio. */
function GrupoSubTab({
  grupo,
  tone,
  total,
  canonById,
  citeMap,
  sourceIndex,
  re,
}: {
  grupo: TaxonomiaGrupo;
  tone: Tone;
  total: number;
  canonById: Map<string, CanonItem>;
  citeMap: Map<string, Citation>;
  sourceIndex?: Map<string, number>;
  re?: RegExp | null;
}) {
  const count = grupo.items.length;
  const notes: Record<string, TaxonomiaItemNote> = grupo.itemNotes ?? {};
  const subgrupos = grupo.subgrupos ?? [];

  // Garante que nenhum trecho [T#] do grupo se perca caso os subgrupos não cubram 100% dos itens
  const covered = new Set(subgrupos.flatMap((sg) => sg.items));
  const uncovered = subgrupos.length > 0 ? grupo.items.filter((id) => !covered.has(id)) : [];

  return (
    <div className="space-y-4">
      {/* Cabeçalho do grupo: critério de fronteira + síntese */}
      <ToneCard
        tone={tone}
        icon={<Layers size={15} />}
        title={grupo.titulo}
        aside={
          <Pill tone={tone}>
            {count} {count === 1 ? "trecho" : "trechos"} · {fmtPct(count, total)}
          </Pill>
        }
      >
        <div className="space-y-2.5">
          {grupo.criterio && (
            <p className="rounded-lg bg-[var(--tone-bg)] px-3 py-2 text-[12.5px] leading-snug text-[var(--tone-fg)]">
              <span className="font-semibold">Critério de fronteira:</span> {grupo.criterio}
            </p>
          )}
          {grupo.sintese && (
            <p className="text-[14px] leading-relaxed text-ink">
              <CiteText text={grupo.sintese} />
            </p>
          )}
        </div>
      </ToneCard>

      {/* Cada subdivisão interna vira um card próprio nesta sub-aba */}
      {subgrupos.length > 0 ? (
        <div className="space-y-4">
          {subgrupos.map((sg, idx) => (
            <ToneCard
              key={`${sg.titulo}-${idx}`}
              tone={tone}
              icon={<Layers size={14} />}
              title={sg.titulo}
              aside={
                <Pill tone={tone}>
                  {sg.items.length} {sg.items.length === 1 ? "trecho" : "trechos"}
                </Pill>
              }
            >
              <div className="space-y-3">
                {sg.descricao && (
                  <p className="text-[13px] leading-snug text-muted">
                    <CiteText text={sg.descricao} />
                  </p>
                )}
                <ul className="space-y-2">
                  {sg.items.map((id) => (
                    <EpigraphItemRow
                      key={id}
                      id={id}
                      epigrafe={notes[id]?.epigrafe}
                      sintese={notes[id]?.sintese}
                      passage={resolvePassage(id, canonById, citeMap)}
                      sources={resolveSourcesForItem(id, notes[id]?.sintese, canonById, citeMap, sourceIndex)}
                      re={re}
                    />
                  ))}
                </ul>
              </div>
            </ToneCard>
          ))}

          {uncovered.length > 0 && (
            <ToneCard
              tone={tone}
              icon={<Layers size={14} />}
              title="Demais trechos do grupo"
              aside={
                <Pill tone={tone}>
                  {uncovered.length} {uncovered.length === 1 ? "trecho" : "trechos"}
                </Pill>
              }
            >
              <ul className="space-y-2">
                {uncovered.map((id) => (
                  <EpigraphItemRow
                    key={id}
                    id={id}
                    epigrafe={notes[id]?.epigrafe}
                    sintese={notes[id]?.sintese}
                    passage={resolvePassage(id, canonById, citeMap)}
                    sources={resolveSourcesForItem(id, notes[id]?.sintese, canonById, citeMap, sourceIndex)}
                    re={re}
                  />
                ))}
              </ul>
            </ToneCard>
          )}
        </div>
      ) : (
        /* Grupo sem subdivisões internas: card único com os itens [T#] formatados por epígrafe */
        <ToneCard
          tone={tone}
          icon={<Layers size={14} />}
          title={`Trechos do grupo (${count})`}
        >
          <ul className="space-y-2">
            {grupo.items.map((id) => (
              <EpigraphItemRow
                key={id}
                id={id}
                epigrafe={notes[id]?.epigrafe}
                sintese={notes[id]?.sintese}
                passage={resolvePassage(id, canonById, citeMap)}
                sources={resolveSourcesForItem(id, notes[id]?.sintese, canonById, citeMap, sourceIndex)}
                re={re}
              />
            ))}
          </ul>
        </ToneCard>
      )}
    </div>
  );
}

/** Sub-aba «Aportes Singulares». */
function SingularesSubTab({
  singulares,
  total,
  canonById,
  citeMap,
  sourceIndex,
  re,
}: {
  singulares: TaxonomiaSingular[];
  total: number;
  canonById: Map<string, CanonItem>;
  citeMap: Map<string, Citation>;
  sourceIndex?: Map<string, number>;
  re?: RegExp | null;
}) {
  return (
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
      <div className="space-y-3">
        <p className="text-[12.5px] leading-snug text-muted">
          Trechos relevantes da Base Canônica que trazem ângulos únicos ou pouco recorrentes — sem volume suficiente para formar um grupo coletivo, preservados aqui com epígrafe e síntese próprias.
        </p>
        <ul className="space-y-2">
          {singulares.map((item) => (
            <EpigraphItemRow
              key={item.id}
              id={item.id}
              epigrafe={item.rotulo}
              sintese={item.nota}
              passage={resolvePassage(item.id, canonById, citeMap)}
              sources={resolveSourcesForItem(item.id, item.nota, canonById, citeMap, sourceIndex)}
              re={re}
            />
          ))}
        </ul>
      </div>
    </ToneCard>
  );
}

export function TaxonomiaView({
  taxonomia,
  canon,
  sourceIndex,
  running,
  disabled,
  re,
  activeSubTab = "mapa",
  onSelectSubTab,
}: {
  taxonomia?: TaxonomiaResult;
  canon?: CanonBase;
  /** Mapa indexId -> posição da obra (mesmo código de cores de Panorama / Semântica). */
  sourceIndex?: Map<string, number>;
  running?: boolean;
  disabled?: boolean;
  re?: RegExp | null;
  /** Sub-aba ativa na 2ª linha do TabBar: "mapa", id de um grupo ou "singulares". */
  activeSubTab?: string;
  onSelectSubTab?: (id: string) => void;
}) {
  const citeMap = useCitationsMap();
  const canonById = useMemo(
    () => new Map((canon?.items ?? []).map((it) => [it.id, it])),
    [canon],
  );

  if (disabled && !taxonomia) {
    return (
      <p className="text-sm text-muted">
        A aba <b>Taxonomia</b> estava desligada nesta pesquisa. Ative-a em <b>Ajustes › Abas › Taxonomia</b> (Deep Research) para estratificar a Base Canônica em grupos por afinidade semântica.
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

  // Sub-aba de Aportes Singulares
  if (activeSubTab === "singulares" && singulares.length > 0) {
    return (
      <SingularesSubTab
        singulares={singulares}
        total={total}
        canonById={canonById}
        citeMap={citeMap}
        sourceIndex={sourceIndex}
        re={re}
      />
    );
  }

  // Sub-aba de um grupo emergente específico
  const groupIdx = grupos.findIndex((g) => g.id === activeSubTab);
  if (groupIdx >= 0) {
    const grupo = grupos[groupIdx];
    const tone = TAXONOMIA_BLOCK_TONES[groupIdx % TAXONOMIA_BLOCK_TONES.length];
    return (
      <GrupoSubTab
        grupo={grupo}
        tone={tone}
        total={total}
        canonById={canonById}
        citeMap={citeMap}
        sourceIndex={sourceIndex}
        re={re}
      />
    );
  }

  // Sub-aba padrão: Mapa taxonômico panorâmico com acesso direto a cada sub-aba
  return (
    <div className="space-y-4">
      <ToneCard
        tone="teal"
        icon={<FolderTree size={15} />}
        title="Mapa taxonômico da Base Canônica"
        aside={
          <span className="flex items-center gap-2 text-[11.5px] text-muted">
            <span className="tabular-nums">
              {total} {total === 1 ? "trecho" : "trechos"} · {grupos.length} {grupos.length === 1 ? "grupo" : "grupos"}
              {singulares.length > 0
                ? ` · ${singulares.length} ${singulares.length === 1 ? "aporte singular" : "aportes singulares"}`
                : ""}
            </span>
            <InfoTip label="Como a Taxonomia é montada">
              <p className="mb-1 font-semibold">Estratificação emergente em 3 etapas</p>
              <p className="text-muted">
                Primeiro a IA lê toda a Base Canônica para descobrir as categorias reais que emergem do material (sem rótulos fixos). Em seguida, cada trecho é classificado pela Decisions API — e os ângulos únicos vão para <b>Aportes Singulares</b>. Por fim, cada grupo ganha sub-aba própria com subdivisões em cards e epígrafes sintéticas para cada trecho [T#].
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

          {/* Barra proporcional clicável */}
          {total > 0 && (
            <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-[var(--tone-bg)]">
              {grupos.map((g, i) => {
                const tone = TAXONOMIA_BLOCK_TONES[i % TAXONOMIA_BLOCK_TONES.length];
                const pct = (g.items.length / total) * 100;
                return (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => onSelectSubTab?.(g.id)}
                    style={{ ...toneVars(tone), width: `${pct}%` }}
                    title={`${g.titulo}: ${g.items.length} trechos (${fmtPct(g.items.length, total)})`}
                    className="h-full bg-[var(--tone)] opacity-75 transition-opacity hover:opacity-100"
                  />
                );
              })}
              {singulares.length > 0 && (
                <button
                  type="button"
                  onClick={() => onSelectSubTab?.("singulares")}
                  style={{ ...toneVars("amber"), width: `${(singulares.length / total) * 100}%` }}
                  title={`Aportes Singulares: ${singulares.length} trechos (${fmtPct(singulares.length, total)})`}
                  className="h-full bg-[var(--tone)] opacity-60 transition-opacity hover:opacity-100"
                />
              )}
            </div>
          )}
        </div>
      </ToneCard>

      {/* Índice clicável de sub-abas (cada grupo + Aportes Singulares) */}
      <div className="grid gap-3 sm:grid-cols-2">
        {grupos.map((g, i) => {
          const tone = TAXONOMIA_BLOCK_TONES[i % TAXONOMIA_BLOCK_TONES.length];
          return (
            <button
              key={g.id}
              type="button"
              onClick={() => onSelectSubTab?.(g.id)}
              style={toneVars(tone)}
              className="group flex flex-col gap-1.5 rounded-2xl border border-[var(--tone-bd)] bg-surface/80 p-3.5 text-left transition-colors hover:bg-[var(--tone-bg)]/50"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-[14px] font-semibold text-[var(--tone)]">
                  <Layers size={14} className="shrink-0" />
                  <span>{g.titulo}</span>
                </span>
                <span className="inline-flex items-center gap-1 text-[11.5px] tabular-nums text-muted">
                  <span>{g.items.length} · {fmtPct(g.items.length, total)}</span>
                  <ArrowRight size={13} className="transition-transform group-hover:translate-x-0.5" />
                </span>
              </div>
              {g.criterio && (
                <p className="text-[12.5px] leading-snug text-ink-soft">{g.criterio}</p>
              )}
              {!!g.subgrupos?.length && (
                <p className="text-[11.5px] text-muted">
                  {g.subgrupos.length} subdivisões: {g.subgrupos.map((s) => s.titulo).join(" · ")}
                </p>
              )}
            </button>
          );
        })}

        {singulares.length > 0 && (
          <button
            type="button"
            onClick={() => onSelectSubTab?.("singulares")}
            style={toneVars("amber")}
            className="group flex flex-col gap-1.5 rounded-2xl border border-[var(--tone-bd)] bg-surface/80 p-3.5 text-left transition-colors hover:bg-[var(--tone-bg)]/50"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-[14px] font-semibold text-[var(--tone)]">
                <Sparkles size={14} className="shrink-0" />
                <span>Aportes Singulares</span>
              </span>
              <span className="inline-flex items-center gap-1 text-[11.5px] tabular-nums text-muted">
                <span>{singulares.length} · {fmtPct(singulares.length, total)}</span>
                <ArrowRight size={13} className="transition-transform group-hover:translate-x-0.5" />
              </span>
            </div>
            <p className="text-[12.5px] leading-snug text-ink-soft">
              Ângulos únicos ou raros preservados individualmente com epígrafe e síntese próprias.
            </p>
          </button>
        )}
      </div>
    </div>
  );
}
