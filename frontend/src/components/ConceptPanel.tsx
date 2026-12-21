import { useEffect, useMemo, useState, type ReactNode } from "react";
import { formLabel } from "../lib/forms";
import { api } from "../lib/api";
import { CorpusText, formatEcAllParagraph, termRegex } from "../lib/text";
import { toneVars, type Tone } from "../lib/tones";
import type { ExpandConcept, ExpandLayer, ParagraphsResult } from "../lib/types";
import { BookA, BookOpenText, Globe2, Layers, Library, Waypoints } from "lucide-react";
import { useFetch } from "../lib/useFetch";
import { useViewMode } from "../lib/viewMode";
import { cx, InfoTip, MetaLine, Pill, ToneCard } from "./ui";
import { useReveal } from "./ShowMore";

const TIER: Record<string, { name: string; hint?: string; tone: Tone }> = {
  exact: { name: "Raiz", hint: "termo original", tone: "clay" }, // no card Termo
  expansion: { name: "Sigla e forma por extenso", hint: "o mesmo conceito, nos dois sentidos", tone: "teal" },
  alias: { name: "Nomes alternativos", hint: "registrados no glossário", tone: "sky" },
  variant: { name: "Variantes", hint: "flexões e derivados com a mesma raiz", tone: "indigo" },
  prefixed: { name: "Com prefixo", hint: "auto-, mini-, hetero-…", tone: "sage" },
  synonym: { name: "Sinônimos", hint: "das seções «Sinonímia» das obras", tone: "plum" },
  related: { name: "Possivelmente relacionados", hint: "mais incertos", tone: "amber" },
  compound: { name: "Cunhagens compostas", hint: "pouco confiáveis: começam desmarcadas", tone: "olive" },
};
const TIER_ORDER = ["exact", "expansion", "alias", "variant", "prefixed", "synonym", "related", "compound"];

/** Indica se um resultado vale para o corpus inteiro ou para as obras selecionadas (e quais). */
export function ScopeBadge({ sources, labels }: { sources: string[]; labels: Record<string, string> }) {
  if (!sources.length)
    return (
      <Pill tone="sage" className="shrink-0">
        <Globe2 size={11} /> Corpus inteiro
      </Pill>
    );
  const codes = sources.map((s) => s.toUpperCase());
  const shown = codes.slice(0, 4).join(" · ") + (codes.length > 4 ? ` +${codes.length - 4}` : "");
  const full = sources.map((s) => labels[s] ?? s.toUpperCase()).join("; ");
  return (
    <Pill tone="sky" className="shrink-0">
      <span title={full} className="inline-flex items-center gap-1">
        <Library size={11} /> {sources.length} {sources.length === 1 ? "obra" : "obras"}: {shown}
      </span>
    </Pill>
  );
}

function Chip({ form, docs, tone, on, onToggle }: { form: string; docs: number; tone: Tone; on: boolean; onToggle: () => void }) {
  const zero = docs <= 0;
  return (
    <button
      type="button"
      style={toneVars(tone)}
      disabled={zero}
      aria-pressed={on}
      onClick={onToggle}
      title={zero ? "Não aparece no corpus" : on ? "Clique para retirar da leitura" : "Clique para incluir na leitura"}
      className={cx(
        "rounded-lg border px-2 py-0.5 text-[13px] transition-colors",
        on ? "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-ink" : "border-dashed border-line text-muted line-through",
        zero && "opacity-55",
      )}
    >
      {formLabel(form)}
      <small className="ml-1 tabular-nums text-muted">{docs.toLocaleString("pt-BR")}</small>
    </button>
  );
}

function TierRow({ layer, enabled, toggle }: { layer: ExpandLayer; enabled: Set<string>; toggle: (f: string) => void }) {
  const t = TIER[layer.kind];
  // todos os grupos abertos; uma linha fina separa um grupo do seguinte
  return (
    <div style={toneVars(t.tone)} className="border-t border-line/60 py-3.5 first:border-t-0 first:pt-0 last:pb-0">
      <div className="mb-1.5 flex items-center gap-2 text-[13px] text-muted">
        <i className="size-2.5 rounded-sm bg-[var(--tone)]" />
        <span className="font-medium text-ink-soft">{t.name}</span>
        {t.hint && <span className="text-xs">· {t.hint}</span>}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {layer.forms.map((f) => (
          <Chip key={f.form} form={f.form} docs={f.docs} tone={t.tone} on={enabled.has(f.form)} onToggle={() => toggle(f.form)} />
        ))}
      </div>
    </div>
  );
}

/** O que o painel de leitura mostra: parágrafos com as formas marcadas, ou com um par de termos (`alsoForms`: e ainda
 * com um terceiro, como o termo junto com os dois conceitos de uma relação). */
export type ReadSpec = { id: string; title: string; forms: string[]; withForms: string[]; alsoForms?: string[] };

export function ReadingPane({ spec, sources, footer, empty }: {
  spec: ReadSpec | null; sources: string[];
  /** Abaixo dos parágrafos (ex.: pesquisar o termo lido). */
  footer?: ReactNode;
  /** O convite antes de escolher o que ler. */
  empty?: string;
}) {
  const [limit, setLimit] = useState(10);
  const [specId, setSpecId] = useState(spec?.id);
  if (specId !== spec?.id) { setSpecId(spec?.id); setLimit(10); }  // outro termo: volta aos 10 primeiros
  const forms = spec?.forms ?? [];
  const withForms = spec?.withForms ?? [];
  const alsoForms = spec?.alsoForms ?? [];
  const key = forms.join("\u0001") + "|" + withForms.join("\u0001") + "|" + alsoForms.join("\u0001");
  // as formas mudam ao clicar nos chips: espera um instante para juntar cliques seguidos
  const { data: res, error } = useFetch<ParagraphsResult>(
    forms.length ? `${key}|${limit}|${sources.join(",")}` : null,
    () => api.thesaurusParagraphs(forms, withForms, limit, sources, alsoForms),
    { keep: true, delay: 250 },
  );
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const re = useMemo(() => termRegex([...forms, ...withForms, ...alsoForms].map((f) => `"${f}"`).join(" ")), [key]);
  const viewText = useViewMode() === "text";
  return (
    <ToneCard tone="amber" title={spec?.title ?? "Parágrafos"} icon={<BookOpenText size={14} />}>
      {!spec && (
        <p className="text-sm text-muted">{empty ?? "Clique numa forma ou num termo relacionado para ler os parágrafos do corpus em que ele aparece."}</p>
      )}
      {error && <p className="text-xs text-muted">{error}</p>}
      {spec && !forms.length && <p className="text-xs text-muted">Nenhuma forma em uso: marque ao menos uma forma.</p>}
      {forms.length > 0 && !res && !error && <p className="text-xs text-muted">Buscando no corpus…</p>}
      {res && forms.length > 0 && (
        <>
          <p className="mb-2 text-xs text-muted">
            {res.total.toLocaleString("pt-BR")} parágrafos{res.capped && " (entre os mais relevantes; há mais)"}
            {res.results.length < res.total && ` · mostrando ${res.results.length}`}
          </p>
          <ol className="space-y-3">
            {res.results.map((p, i) => (
              <li key={i} className={cx(viewText ? "border-b border-dashed border-line pb-3" : "rounded-xl border border-line px-4 py-3")}>
                <CorpusText text={formatEcAllParagraph({ ...p, indexId: p.sourceId, title: p.title ?? "" })} re={re} />
                <MetaLine parts={[p.source, p.title, p.page ? `p. ${p.page}` : null]} />
              </li>
            ))}
          </ol>
          {limit < 100 && res.results.length >= limit && (
            <button onClick={() => setLimit((n) => Math.min(100, n + 20))} className="mt-3 text-sm text-clay underline">
              Mostrar mais
            </button>
          )}
        </>
      )}
      {spec && footer}
    </ToneCard>
  );
}

export function ConceptPanel({ c, sources, active, onActivate, onRead, bridges, onBridge }: {
  c: ExpandConcept; sources: string[];
  /** Este conceito é o que alimenta o painel de leitura. */
  active: boolean; onActivate: () => void; onRead: (spec: ReadSpec) => void;
  /** Os termos que também são pontes entre os conceitos da pesquisa (selo que abre as Pontes). */
  bridges?: Set<string>; onBridge?: () => void;
}) {
  // em cada grupo, a forma mais frequente (nas obras do escopo) primeiro: vale também para pesquisas salvas
  const layers = (TIER_ORDER.map((k) => c.layers.find((l) => l.kind === k)).filter(Boolean) as ExpandLayer[])
    .map((l) => ({ ...l, forms: [...l.forms].sort((a, b) => b.docs - a.docs || a.form.localeCompare(b.form, "pt-BR")) }));
  const all = layers.flatMap((l) => l.forms);
  const exact = layers.find((l) => l.kind === "exact"); // fica no card Termo, não em Formas de uso
  const [enabled, setEnabled] = useState<Set<string>>(() => new Set(all.filter((f) => f.on).map((f) => f.form)));
  // o painel de leitura acompanha as formas marcadas em tempo real, ou um par com um termo relacionado
  const [pair, setPair] = useState<{ term: string; display: string } | null>(null);
  const toggle = (f: string) => {
    onActivate();
    setPair(null);
    setEnabled((s) => {
      const n = new Set(s);
      if (n.has(f)) n.delete(f); else n.add(f);
      return n;
    });
  };
  const inUse = [...enabled];
  const allRel = c.relations?.related ?? [];
  // 50 de início; "Mostrar mais" libera o resto (até o N dos Ajustes)
  const { visible: rel, footer: relFooter } = useReveal(allRel.slice(0, 50), allRel.slice(50));
  const max = Math.max(...allRel.map((r) => r.together), 1);
  const twoCols = rel.length > 20;

  const useKey = inUse.join("\u0001");
  useEffect(() => {
    if (!active) return;
    onRead(pair
      ? { id: `${c.head}|with|${pair.term}`, title: `${c.term} + ${pair.display}`, forms: inUse.length ? inUse : [c.head], withForms: [pair.term] }
      : { id: `${c.head}|use`, title: `Parágrafos com as formas marcadas (${inUse.length})`, forms: inUse, withForms: [] });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, useKey, pair?.term]);

  // cards soltos: o ThesaurusView os dispõe na coluna da esquerda
  return (
    <>
      <ToneCard tone="clay" title="Termo" icon={<BookA size={14} />}>
        <h3 className="font-serif text-2xl font-semibold text-ink">{c.term}</h3>
        {/* o próprio termo («Raiz»), no mesmo formato dos grupos de Formas de uso: liga e desliga a forma na leitura */}
        {!!exact?.forms.length && (
          <div className="mt-2">
            <TierRow layer={exact} enabled={enabled} toggle={toggle} />
          </div>
        )}
        {c.inScope === 0 && sources.length > 0 && (
          <p className="mt-2 text-xs text-[var(--tone-amber-fg)]">O termo exato não ocorre nas obras selecionadas; valem só as formas relacionadas abaixo.</p>
        )}
      </ToneCard>

      <ToneCard tone="sage" title="Formas de uso" icon={<Layers size={14} />}
        aside={
          <span className="flex items-center gap-2">
            <span className="text-xs text-muted">{inUse.length} de {all.length} marcadas</span>
            <InfoTip label="O que são estas formas">
              <p className="mb-1 font-semibold">O que são estas formas</p>
              <p className="text-muted">
                As grafias e palavras que o tesauro liga a este conceito (o próprio termo fica no card Termo), em grupos
                por grau de confiança: sigla e forma por extenso, nomes alternativos, variantes, prefixos, sinônimos, possivelmente relacionados
                e cunhagens compostas. Em cada grupo, da mais frequente para a menos frequente; o número é de
                parágrafos {sources.length ? "nas obras selecionadas" : "no corpus"}. Marcar ou desmarcar muda só os
                parágrafos lidos ao lado, não a busca léxica.
              </p>
            </InfoTip>
          </span>
        }>
        <div>
          <p className="mb-3 text-xs text-muted">
            Formas que o corpus usa para este conceito. Marque ou desmarque para ver, ao lado, os parágrafos em que aparecem; o número é de parágrafos {sources.length ? "nas obras selecionadas" : "no corpus"}.
            {!!c.hiddenForms && ` ${c.hiddenForms} ${c.hiddenForms === 1 ? "forma sem ocorrência nessas obras está oculta" : "formas sem ocorrência nessas obras estão ocultas"}.`}
          </p>
          {layers.filter((l) => l.kind !== "exact").map((l) => <TierRow key={l.kind} layer={l} enabled={enabled} toggle={toggle} />)}
        </div>
      </ToneCard>

      {rel.length > 0 && (
        <ToneCard tone="indigo" title={`Termos que andam com ${c.term}`} icon={<Waypoints size={14} />}
          aside={
            <span className="flex items-center gap-1.5">
              <InfoTip label="Como esta lista é ordenada">
                <p className="mb-1 font-semibold">Ordem: força da ligação, não frequência</p>
                <p className="text-muted">
                  Cada termo recebe uma nota que junta quantos parágrafos ele divide com o conceito (o número à direita)
                  e quanto isso supera o acaso. Assim, um termo característico do conceito pode vir antes de outro mais
                  frequente, mas que aparece com quase tudo.
                </p>
              </InfoTip>
            </span>
          }>
          <p className="mb-2 text-xs text-muted">
            Aparecem nos mesmos parágrafos bem mais do que o acaso explica. Clique para ler os parágrafos com os dois.
          </p>
          {/* mais de 20: duas colunas, lidas de cima para baixo (a ordem pela força segue descendo). Cada linha é
              compacta (nome, barra e número juntos, até 15rem) e o que sobra fica à direita, somando ao vão entre as
              colunas; sem largura para duas colunas de 16rem, volta a uma */}
          <ul className={twoCols ? "gap-x-64 [columns:2_16rem]" : "space-y-1.5"}>
            {rel.map((r) => (
              <li key={r.term} className={cx("grid items-center",
                twoCols ? "mb-1.5 max-w-[32rem] break-inside-avoid grid-cols-[minmax(0,1fr)_4rem_2rem] gap-3"
                  : "grid-cols-[minmax(7rem,15rem)_minmax(5rem,14rem)_2.5rem] gap-3")}>
                <span className="flex min-w-0 items-center gap-1.5">
                  <button
                    type="button"
                    title={`${r.together} parágrafos juntos; ${r.lift}× mais que o acaso`}
                    onClick={() => { onActivate(); setPair({ term: r.term, display: r.display }); }}
                    className={cx("min-w-0 truncate text-left text-sm hover:text-clay", active && pair?.term === r.term ? "font-semibold text-clay" : "text-ink")}
                  >
                    {r.display}
                  </button>
                  {/* pesquisa sobre a relação: o termo também anda com os outros conceitos (está nas Pontes) */}
                  {bridges?.has(r.term) && (
                    <button type="button" onClick={onBridge} title="Também anda com os outros conceitos: ver nas Pontes (aba Interrelações)"
                      className="shrink-0 rounded-full border border-[var(--tone-amber-bd)] bg-[var(--tone-amber-bg)] px-1.5 text-[10px] leading-4 text-[var(--tone-amber-fg)] hover:underline">
                      ponte
                    </button>
                  )}
                </span>
                <span className="h-1.5 overflow-hidden rounded-full bg-line/70">
                  <i className="block h-full rounded-full bg-[var(--tone)] opacity-70" style={{ width: `${(100 * r.together) / max}%` }} />
                </span>
                <span className="text-right text-xs tabular-nums text-muted" title="parágrafos juntos">{r.together}</span>
              </li>
            ))}
          </ul>
          {relFooter}
        </ToneCard>
      )}
    </>
  );
}
