import { Activity, BookOpenText, Brackets, Flag, GitBranch, History, Link2, ListOrdered, Quote, Scale, Spline, Sprout, Wrench } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useState, type ReactNode } from "react";
import { CiteChip } from "../../lib/citations";
import { fold, InlineCorpus, cap } from "../../lib/text";
import type { NeoChronoRow, NeoDefinition, Neologia, NeoLocution } from "../../lib/types";
import { cx, Markdown, MetaLine, ToneCard } from "../ui";
import { unlabeled } from "./Definologia";
import type { NeoHitsSpec } from "./NeoHitsPane";
import { Skeleton } from "./shared";

const n = (x: number) => x.toLocaleString("pt-BR");
const SHOW = 12;

const NATURE: Record<string, string> = {
  neologismo: "neologismo da Conscienciologia",
  comum: "palavra da língua comum, com acepção técnica no corpus",
  locucao: "locução",
};

/** Quantos cards da aba Neologia têm o que mostrar (o número da aba). */
export function neologiaCount(neo: Neologia | undefined, moved: number): number | undefined {
  if (!neo) return moved || undefined;
  const hasChrono = Boolean(neo.chronology?.length || defRows(neo).length);
  const c = [neo.definitions?.length, splitEtymology(neo.etymology?.content).etym, hasChrono, neo.locutions?.total,
    neo.derived?.length, (neo.spellings?.length ?? 0) > 1].filter(Boolean).length;
  return c + moved || undefined;
}

/** O texto da Etimologia → a etimologia (Natureza e Formação) e a síntese da Trajetória, que vai para a Cronologia do
 *  Termo. As pesquisas de antes da 1.4.139 traziam também a «Primeira ocorrência»: sai (a Cronologia a mostra pelos dados). */
export function splitEtymology(content?: string): { etym: string; traj: string } {
  const etym: string[] = [];
  const traj: string[] = [];
  let cur: string[] | null = etym;
  for (let line of (content ?? "").split("\n")) {
    const m = /^\s*\*\*([^*:]+):?\*\*:?/.exec(line);
    if (m) {
      const head = m[1].trim().toLowerCase();
      if (head.startsWith("primeira ocorr")) { cur = null; continue; }
      if (head.startsWith("trajet")) { cur = traj; line = line.slice(m[0].length).trim(); }
      else cur = etym;
    }
    cur?.push(line);
  }
  return { etym: etym.join("\n").trim(), traj: traj.join("\n").trim() };
}

const where = (x: { source: string; title?: string; page?: string; number?: string; date?: string }) => [
  x.source, x.title && x.title !== x.source ? x.title : null, x.number ? `nº ${x.number}` : null,
  x.page ? `p. ${x.page}` : null, x.date || null,
];

/** O trecho que define o termo, sem o que veio pronto (pesquisas anteriores à 1.4.152): a primeira frase com o termo,
 *  sem o rótulo da seção nem o título curto («Cosmoética.»), até 320 caracteres. */
export function defExcerpt(d: NeoDefinition, term: string): string {
  if (d.excerpt) return d.excerpt;
  const flat = unlabeled(d.text).replace(/[*_]/g, "").replace(/^\s*(Definição|Definologia|Termo)\s*[.:]\s*/i, "").replace(/\s+/g, " ").trim();
  let sents = flat.split(/(?<=[.!?;])\s+(?=[A-ZÀ-Ú«(])/).filter(Boolean);
  if (sents.length > 1 && sents[0].split(" ").length <= 4) sents = sents.slice(1);
  const t = fold(term);
  const hit = sents.find((x) => fold(x).includes(t)) ?? sents[0] ?? flat;
  return hit.length <= 320 ? hit : hit.slice(0, 320).replace(/\s+\S*$/, "") + " […]";
}

/** Um item da Definologia: a síntese em negrito, «:», o trecho entre aspas e a marca de citação. `canon` (1.4.172): as
 *  definições canônicas levam o parágrafo original integral; as por traço, só o trecho que define. */
function DefItem({ d, term, canon }: { d: NeoDefinition; term: string; canon?: boolean }) {
  return (
    <li className="flex items-baseline gap-2">
      <span aria-hidden className="text-muted">•</span>
      <span className={cx("prose-cons min-w-0 flex-1", canon && "canon-def")}>
        {d.synth && <><strong className={cx("font-semibold", !canon && "text-ink")}>{d.synth}</strong>: </>}
        «<InlineCorpus text={canon ? d.text.trim() : defExcerpt(d, term).replace(/[.;]$/, "")} />»{d.cid && <InlineCorpus text={` [${d.cid}]`} />}
        {d.verbete && <span className="ml-1.5 font-sans text-[11.5px] text-muted">verbete da Enciclopédia</span>}
      </span>
    </li>
  );
}

/** O subtítulo de um bloco da Definologia: em destaque e clicável, abre no painel os parágrafos inteiros do bloco. */
/** Card com mais de um bloco de dados: os blocos se separam com respiro e uma linha fina (padrão da Definologia). */
const BLOCKS = "space-y-5 [&>*+*]:border-t [&>*+*]:border-[var(--line)] [&>*+*]:pt-5";
const HEAD = "mb-1.5 flex items-center gap-2 font-serif text-[15.5px] font-semibold text-ink";

function HeadInner({ icon: Icon, label, count }: { icon: LucideIcon; label: string; count?: number }) {
  return (
    <>
      <Icon size={15} className="shrink-0 text-[var(--tone)]" />
      <span>{label}</span>
      {count != null && <span className="font-sans text-[12px] font-normal text-muted tabular-nums">· {count}</span>}
    </>
  );
}

/** O título de um bloco dentro do card: ícone na cor do card, nome e contagem. */
function BlockHead(props: Parameters<typeof HeadInner>[0]) {
  return <h4 className={HEAD}><HeadInner {...props} /></h4>;
}

function DefHead({ id, label, defs, term, onHits, open, extra = 0 }: {
  id: string; label: string; defs: NeoDefinition[]; term: string; onHits?: OnHits; open?: boolean; extra?: number;
}) {
  const inner = <HeadInner icon={BookOpenText} label={label} count={defs.length + extra} />;
  const cls = HEAD;
  if (!onHits || !defs.length) return <h4 className={cls}>{inner}</h4>;
  return (
    <h4>
      <button type="button" aria-pressed={open} title={`${label}: abrir os parágrafos inteiros no painel`}
        onClick={() => onHits({
          id, form: label, keys: [], highlight: term,
          note: defs.length === 1 ? `1 parágrafo inteiro que define «${term}»` : `${defs.length} parágrafos inteiros que definem «${term}»`,
          items: defs.map((d) => ({ source: d.source, title: d.title ?? "", page: d.page ?? "", number: d.number ?? "", text: d.text, cid: d.cid })),
        })}
        className={cx(cls, "rounded-md px-1 -mx-1 hover:underline decoration-[var(--tone-bd)] underline-offset-4",
          open && "bg-[var(--tone-bg)]")}>
        {inner}
      </button>
    </h4>
  );
}

/** «2 definições · 6 por traço» (1.4.226: a formulação por traço não conta como definição). */
export function defCount(canon: number, traits: number): string {
  return [canon ? `${canon} ${canon === 1 ? "definição" : "definições"}` : "", traits ? `${traits} por traço` : ""]
    .filter(Boolean).join(" · ");
}

function DefinitionsCard({ defs, waiting, term, onHits, open, glossary }: {
  defs?: NeoDefinition[]; waiting: boolean; term: string; onHits?: OnHits; open?: string | null;
  /** A definição do glossário (sem verbete homônimo), já com o pill: o primeiro item das canônicas (1.4.156). */
  glossary?: ReactNode;
}) {
  const main = (defs ?? []).filter((d) => !d.trait);
  const traits = (defs ?? []).filter((d) => d.trait);
  return (
    <ToneCard tone="lav" icon={<Quote size={14} />} title="Definologia conscienciológica"
      aside={defs && main.length + (glossary ? 1 : 0) + traits.length ? <span className="text-[11px] text-muted">{defCount(main.length + (glossary ? 1 : 0), traits.length)}</span> : null}>
      {!defs ? (waiting ? <Skeleton lines={4} /> : <p className="text-sm text-muted">Refaça a pesquisa para ver as definições do corpus.</p>)
        : !defs.length && !glossary ? <p className="text-sm text-muted">Nenhum parágrafo das obras selecionadas define o termo.</p> : (
          <div className={BLOCKS}>
            {(main.length > 0 || !!glossary) && (
              <div>
                <DefHead id="def:canon" label="Definições canônicas" defs={main} term={term} onHits={onHits} open={open === "def:canon"}
                  extra={glossary ? 1 : 0} />
                <ul className="space-y-1.5">
                  {glossary && (
                    <li className="flex items-baseline gap-2">
                      <span aria-hidden className="text-muted">•</span>
                      <span className="prose-cons canon-def min-w-0 flex-1"><strong className="font-semibold">Glossário</strong>: {glossary}</span>
                    </li>
                  )}
                  {main.map((d, i) => <DefItem key={i} d={d} term={term} canon />)}
                </ul>
              </div>
            )}
            {traits.length > 0 && (
              <div>
                <DefHead id="def:trait" label="Formulações por traço" defs={traits} term={term} onHits={onHits} open={open === "def:trait"} />
                <ul className="space-y-1.5">{traits.map((d, i) => <DefItem key={i} d={d} term={term} />)}</ul>
              </div>
            )}
          </div>
        )}
      {!!defs?.length && (
        <p className="mt-3 text-[11.5px] text-muted">
          O verbete homônimo e os parágrafos que a IA julgou definirem o termo (dizem o que o conceito é), os mais explícitos primeiro; depois, as formulações por traço: o autor diz o conceito por um ângulo (uma pensata, um atributo, uma analogia, a continência), sem defini-lo; por isso não contam como definições.
          Em negrito, a síntese do que o conceito é; entre aspas, nas definições canônicas, o parágrafo original inteiro e, nas por traço, só o trecho da formulação. A marca abre o parágrafo com a obra.
        </p>
      )}
    </ToneCard>
  );
}

function Chronology({ rows, unit }: { rows: NeoChronoRow[]; unit: readonly [string, string] }) {
  const max = Math.max(1, ...rows.map((r) => r.docs));
  return (
    <ol className="space-y-1">
      {rows.map((r, i) => (
        <li key={r.indexId} className="grid grid-cols-[1.6rem_3rem_minmax(0,1fr)_auto_1.6rem] items-center gap-2 text-[13px]">
          <span className="font-serif text-muted">{String(i + 1).padStart(2, "0")}.</span>
          <span className="font-serif tabular-nums text-ink">{r.year ?? "—"}</span>
          <span className="flex min-w-0 items-center gap-2">
            <span className="truncate text-ink-soft" title={r.edition ? `no corpus: ${r.edition}` : undefined}>{r.source}</span>
            <span aria-hidden className="h-px min-w-6 flex-1 bg-[var(--line)]">
              <span className="block h-px bg-[var(--tone)]" style={{ width: `${Math.max(4, (100 * r.docs) / max)}%` }} />
            </span>
          </span>
          <span className="tabular-nums text-muted" title={`${n(r.docs)} ${r.docs === 1 ? unit[0] : unit[1]}`}>{n(r.docs)}</span>
          {/* o primeiro parágrafo da obra com o termo, no painel de citações */}
          <span className="text-[15px] leading-none">{r.cid ? <CiteChip id={r.cid} /> : null}</span>
        </li>
      ))}
    </ol>
  );
}

function EtymologyCard({ neo, waiting, onResearch }: { neo?: Neologia; waiting: boolean; onResearch?: (term: string) => void }) {
  const et = neo?.etymology;
  const { etym } = splitEtymology(et?.content);
  return (
    <ToneCard tone="amber" icon={<Sprout size={14} />} title="Etimologia conscienciológica">
      {!neo ? (waiting ? <Skeleton lines={5} /> : <p className="text-sm text-muted">Refaça a pesquisa para ver a origem do termo no corpus.</p>) : (
        <div className="space-y-3">
          {neo.neossinonimo && (
            <div className="flex items-center gap-2 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-3.5 py-2 text-[13px] text-ink">
              <span className="font-medium text-muted">Neossinônimo técnico no corpus:</span>
              {onResearch ? (
                <button
                  type="button"
                  onClick={() => onResearch(neo.neossinonimo!)}
                  className="font-semibold text-[var(--tone)] underline decoration-dotted underline-offset-4 hover:brightness-95"
                  title={`Pesquisar «${neo.neossinonimo}»`}
                >
                  {neo.neossinonimo}
                </button>
              ) : (
                <strong className="font-semibold text-[var(--tone)]">{neo.neossinonimo}</strong>
              )}
            </div>
          )}
          {/* a natureza do termo abre o texto da IA; sem ele (erro, sem ocorrência), a pergunta fechada a diz */}
          {!etym && neo.nature && NATURE[neo.nature] && (
            <p className="text-[12.5px] text-muted">«{neo.term}» é {NATURE[neo.nature]}.</p>
          )}
          {etym ? <Markdown onResearch={onResearch}>{etym}</Markdown>
            : et?.error ? <p className="text-sm text-[var(--tone-rose-fg)]">{et.error}</p>
              : et?.note ? <p className="text-sm text-muted">{et.note}</p>
                : waiting ? <Skeleton lines={4} /> : null}
        </div>
      )}
    </ToneCard>
  );
}

const DEF_COPY = {
  title: "Cronologia das Definições", oldest: "A definição mais antiga nas obras indexadas",
  list: "Nas obras, pela 1ª publicação · parágrafos que definem o termo · a marca abre o mais antigo",
  note: "Só os parágrafos que a pesquisa reconheceu como definições do termo (o verbete homônimo e os que dizem o que o conceito é; a obra só com formulações por traço entra com elas), " +
    "contados por obra e ordenados pela 1ª edição de cada obra; o texto é o da edição que está no corpus.",
  empty: "Refaça a pesquisa para ver a cronologia das definições.", unit: ["definição", "definições"] as const,
};
const TERM_COPY = {
  title: "Cronologia do Termo", oldest: "O registro mais antigo nas obras indexadas",
  list: "Nas obras, pela 1ª publicação · parágrafos com o termo · a marca abre o primeiro",
  note: "Ordem pela 1ª edição de cada obra (tabela das datas de publicação); o texto é o da edição que está no corpus. " +
    "A primeira ocorrência aqui é a primeira entre as obras indexadas, não necessariamente a da história do termo.",
  empty: "Refaça a pesquisa para ver a cronologia do termo.", unit: ["parágrafo", "parágrafos"] as const,
};

/** As obras com definições do termo. Antes da 1.4.144 não vinham prontas: saem das definições do card Definologia, com
 *  o ano da obra tirado da Cronologia do Termo (a mesma obra); a mais antiga da obra é a de data ou posição menor. */
export function defRows(neo?: Neologia): NeoChronoRow[] {
  if (!neo) return [];
  if (neo.defChronology) return neo.defChronology;
  const years = new Map((neo.chronology ?? []).map((r) => [r.indexId, r] as const));
  const by = new Map<string, NeoDefinition[]>();
  for (const d of neo.definitions ?? []) if (d.indexId && d.text) by.set(d.indexId, [...(by.get(d.indexId) ?? []), d]);
  const key = (d: NeoDefinition) => {
    const m = (d.date ?? "").match(/(\d{1,2})\/(\d{1,2})\/(\d{4})/);
    return (m ? +m[3] * 1e4 + +m[2] * 100 + +m[1] : 0) * 1e7 + (Number(d.row) || 9e6);
  };
  return [...by].map(([sid, ds]) => {
    const first = ds.reduce((a, b) => (key(b) < key(a) ? b : a));
    const c = years.get(sid);
    const y = (first.date ?? "").match(/\b(1[89]\d\d|20\d\d)\b/);  // obra fora da Cronologia do Termo: o ano do registro
    return { ...first, docs: ds.length, year: c?.year ?? (y ? +y[1] : null), ...(c?.edition ? { edition: c.edition } : {}) };
  }).sort((a, b) => (a.year ?? 9999) - (b.year ?? 9999) || b.docs - a.docs);
}

function CombinedChronologyCard({ neo, waiting }: { neo?: Neologia; waiting: boolean }) {
  const termRows = neo?.chronology ?? [];
  const defChrono = defRows(neo);
  if (neo && !termRows.length && !defChrono.length) return null;
  const oldestTerm = termRows.find((r) => r.year);
  const oldestDef = defChrono.find((r) => r.year) ?? defChrono[0];
  const since = oldestTerm?.year ?? oldestDef?.year;
  return (
    <ToneCard tone="amber" icon={<History size={14} />} title="Cronologia no corpus"
      aside={termRows.length ? <span className="text-[11px] text-muted">{since ? `desde ${since} · ` : ""}{termRows.length} {termRows.length === 1 ? "obra" : "obras"}</span> : null}>
      {!neo ? (waiting ? <Skeleton lines={5} /> : <p className="text-sm text-muted">{TERM_COPY.empty}</p>) : (
        <div className={BLOCKS}>
          {termRows.length > 0 && (
            <div className="space-y-4">
              {oldestTerm && (
                <div>
                  <BlockHead icon={Flag} label={TERM_COPY.oldest} />
                  <p className="font-serif text-[15px] leading-relaxed text-ink">
                    {oldestTerm.text
                      ? <InlineCorpus text={oldestTerm.text + (oldestTerm.cid ? ` [${oldestTerm.cid}]` : "")} />
                      : <span className="text-[13px] italic text-muted">O primeiro parágrafo desta obra não está na base canônica.</span>}
                  </p>
                  <MetaLine parts={[...where(oldestTerm), oldestTerm.edition ? `texto da ${oldestTerm.edition}` : null]} />
                </div>
              )}
              <div>
                <BlockHead icon={ListOrdered} label={TERM_COPY.list} count={termRows.length} />
                <Chronology rows={termRows} unit={TERM_COPY.unit} />
                <p className="mt-1.5 text-[11.5px] text-muted">{TERM_COPY.note}</p>
              </div>
            </div>
          )}
          {defChrono.length > 0 && (
            <div className="space-y-4">
              {oldestDef && (
                <div>
                  <BlockHead icon={Quote} label={DEF_COPY.oldest} />
                  <p className="font-serif text-[15px] leading-relaxed text-ink">
                    {oldestDef.text
                      ? <InlineCorpus text={unlabeled(oldestDef.text) + (oldestDef.cid ? ` [${oldestDef.cid}]` : "")} />
                      : <span className="text-[13px] italic text-muted">O primeiro parágrafo desta obra não está na base canônica.</span>}
                  </p>
                  <MetaLine parts={[...where(oldestDef), oldestDef.edition ? `texto da ${oldestDef.edition}` : null]} />
                </div>
              )}
              <div>
                <BlockHead icon={ListOrdered} label={DEF_COPY.list} count={defChrono.length} />
                <Chronology rows={defChrono} unit={DEF_COPY.unit} />
                <p className="mt-1.5 text-[11.5px] text-muted">{DEF_COPY.note}</p>
              </div>
            </div>
          )}
        </div>
      )}
    </ToneCard>
  );
}

const VIA: Record<string, string> = { verbete: "da Fatologia do verbete", tesauro: "do Thesaurus", corpus: "repetida nos trechos" };
const KIND: Record<string, string> = { prefixo: "derivado por prefixo", sufixo: "derivado por sufixo", composto: "composto" };
const SPELL: Record<string, string> = { termo: "o próprio termo", "flexão": "flexão do termo", sigla: "sigla", "expansão": "forma por extenso" };

export type OnHits = (spec: NeoHitsSpec) => void;

/** O número de trechos dos encontrados com a forma: abre esses trechos no painel lateral. Pill arredondado na cor do
 *  card, com o ícone do livro: não se confunde com a marca [T#] (pequena, cinza, sobrescrita). */
export function HitsPill({ id, form, docs, hits, onHits, open, onlyVerbete }: {
  id: string; form: string; docs: number; hits?: string[]; onHits?: OnHits; open?: boolean; onlyVerbete?: boolean;
}) {
  const base = "inline-flex items-center gap-1 rounded-full border px-2 py-px font-sans text-[11.5px] font-medium tabular-nums";
  if (!docs) {
    return onlyVerbete
      ? <span className={cx(base, "border-dashed border-[var(--line-strong)] text-muted")} title="Só na Fatologia do verbete">verbete</span>
      : null;
  }
  const label = `${n(docs)} ${docs === 1 ? "trecho" : "trechos"} da base canônica da pesquisa`;
  if (!hits?.length || !onHits) {
    return <span className={cx(base, "border-[var(--tone-bd)] text-muted")} title={label}><BookOpenText size={11} />{n(docs)}</span>;
  }
  return (
    <button type="button" onClick={() => onHits({ id, form, keys: hits })} title={`${label}: abrir no painel`}
      aria-pressed={open}
      className={cx(base, "cursor-pointer border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)] hover:brightness-95",
        open && "ring-2 ring-[var(--tone-bd)]")}>
      <BookOpenText size={11} />{n(docs)}
    </button>
  );
}

/** Um item das listas: o termo em negrito, «:» e a frase do que ele é; o pill de trechos à direita. */
function Row({ head, extra, gloss, pill, polarity }: { head: string; extra?: ReactNode; gloss: string; pill: ReactNode; polarity?: "homeostatico" | "nosografico" | "neutro" }) {
  return (
    <li className="flex items-baseline gap-2">
      <span aria-hidden className="text-muted">•</span>
      <span className="prose-cons min-w-0 flex-1">
        <strong className="font-semibold text-ink">{cap(head)}</strong>{extra}: {gloss}
        {polarity === "homeostatico" && (
          <span className="ml-1.5 inline-flex items-center rounded-full bg-emerald-50 px-1.5 py-0.5 text-[10.5px] font-medium text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300" title="Polaridade evolutiva homeostática (ortopensênica)">
            orto
          </span>
        )}
        {polarity === "nosografico" && (
          <span className="ml-1.5 inline-flex items-center rounded-full bg-rose-50 px-1.5 py-0.5 text-[10.5px] font-medium text-rose-700 dark:bg-rose-950/40 dark:text-rose-300" title="Polaridade evolutiva nosográfica (patopensênica)">
            pato
          </span>
        )}
      </span>
      <span className="shrink-0">{pill}</span>
    </li>
  );
}

function List<T>({ items, render, show = SHOW }: { items: T[]; render: (x: T, i: number) => ReactNode; show?: number }) {
  const [all, setAll] = useState(false);
  const list = all ? items : items.slice(0, show);
  return (
    <ul className="space-y-1.5">
      {list.map(render)}
      {items.length > show && (
        <li>
          <button type="button" onClick={() => setAll(!all)} className="pl-4 text-[12px] text-muted hover:text-ink">
            {all ? "mostrar menos" : `+${items.length - show} (mostrar todas)`}
          </button>
        </li>
      )}
    </ul>
  );
}

const sentence = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);
/** A primeira letra do item em maiúscula (só na exibição; a forma buscada fica como está). */

function LocutionsCard({ neo, waiting, onHits, open }: { neo?: Neologia; waiting: boolean; onHits?: OnHits; open?: string | null }) {
  const groups = neo?.locutions?.groups ?? [];
  const row = (x: NeoLocution, i: number) => (
    <Row key={i} head={x.form} gloss={x.gloss ? sentence(x.gloss) : `expressão ${x.via.map((v) => VIA[v]).join(", ")}.`}
      polarity={x.polarity}
      pill={<HitsPill id={`loc:${x.form}`} form={x.form} docs={x.docs} hits={x.hits} onHits={onHits}
        open={open === `loc:${x.form}`} onlyVerbete={x.via.includes("verbete")} />} />
  );
  return (
    <ToneCard tone="teal" icon={<Brackets size={14} />} title="Locuções conscienciológicas"
      aside={neo?.locutions?.total ? <span className="text-[11px] text-muted">{neo.locutions.total} locuções</span> : null}>
      {!neo ? (waiting ? <Skeleton lines={4} /> : <p className="text-sm text-muted">Refaça a pesquisa para ver as locuções.</p>)
        : !groups.length ? <p className="text-sm text-muted">Nenhuma locução com o termo na base canônica da pesquisa.</p> : (
          <div className={BLOCKS}>
            {groups.map((g) => (
              <div key={g.key}>
                <BlockHead icon={LOC_ICON[g.key] ?? Brackets} label={g.label} count={g.items.length} />
                <List items={g.items} render={row} />
              </div>
            ))}
            <p className="text-[11.5px] text-muted">
              Expressões com o termo: as da Fatologia do verbete, as do Thesaurus e as que se repetem nos {n(neo.locutions?.scanned ?? 0)} trechos
              da base canônica da pesquisa. O pill dá quantos desses trechos trazem a locução e os abre no painel.
            </p>
          </div>
        )}
    </ToneCard>
  );
}

/** Ícone de cada grupo de locuções (backend/app/neology.py, LOC_GROUPS). */
const LOC_ICON: Record<string, LucideIcon> = { tecnicas: Wrench, nomios: Link2, principios: Scale, sindromes: Activity, outras: Brackets };

function DerivedCard({ neo, waiting, onHits, open }: { neo?: Neologia; waiting: boolean; onHits?: OnHits; open?: string | null }) {
  const items = neo?.derived ?? [];
  if (neo && !items.length) return null;
  return (
    <ToneCard tone="olive" icon={<GitBranch size={14} />} title="Neologismos derivados"
      aside={items.length ? <span className="text-[11px] text-muted">{items.length} formas{neo?.root ? ` · radical ${neo.root}` : ""}</span> : null}>
      {!neo ? (waiting ? <Skeleton lines={3} /> : <p className="text-sm text-muted">Refaça a pesquisa para ver os derivados.</p>) : (
        <>
          <List items={items} render={(d, i) => (
            <Row key={i} head={d.term}
              extra={d.year ? <span className="font-sans text-[12px] font-normal text-muted"> (desde {d.year})</span> : null}
              gloss={d.gloss ? sentence(d.gloss)
                : `${KIND[d.kind] ?? d.kind}${d.prefixes.length ? ` (${d.prefixes.join("-")}-)` : d.suffix ? ` (-${d.suffix})` : ""}.`}
              polarity={d.polarity}
              pill={<HitsPill id={`der:${d.form}`} form={d.term} docs={d.docs} hits={d.hits} onHits={onHits} open={open === `der:${d.form}`} />} />
          )} />
          <p className="mt-3 text-[11.5px] text-muted">
            As formas criadas a partir do termo, por prefixo e por sufixo (a família léxica), com o ano da obra mais antiga em que aparecem.
            O pill dá quantos trechos da base canônica trazem a forma e os abre no painel.
          </p>
        </>
      )}
    </ToneCard>
  );
}

function FormsCard({ forms, onHits, open }: { forms: NonNullable<Neologia["spellings"]>; onHits?: OnHits; open?: string | null }) {
  if (forms.length < 2) return null;
  return (
    <ToneCard tone="sky" icon={<Spline size={14} />} title="Formas, grafias e siglas"
      aside={<span className="text-[11px] text-muted">{forms.length} formas</span>}>
      <List items={forms} render={(f, i) => (
        <Row key={i} head={f.form} gloss={f.gloss ? sentence(f.gloss) : `${SPELL[f.kind] ?? f.kind}.`}
          pill={<HitsPill id={`form:${f.form}`} form={f.form} docs={f.docs} hits={f.hits} onHits={onHits} open={open === `form:${f.form}`} />} />
      )} />
      <p className="mt-3 text-[11.5px] text-muted">
        O termo, as flexões, as siglas e as expansões que o Thesaurus registra (os derivados estão no card acima). O pill dá quantos
        trechos da base canônica trazem a forma e os abre no painel.
      </p>
    </ToneCard>
  );
}

/** Os termos que os cards da Neologia já mostram (derivados, locuções, formas), sem acento: os Termos Associados os
 *  tiram (1.4.154), para não repetir. */
export function neoShown(neo?: Neologia): Set<string> | undefined {
  if (!neo) return undefined;
  return new Set([
    ...(neo.derived ?? []).flatMap((d) => [d.term, d.form]),
    ...(neo.locutions?.groups ?? []).flatMap((g) => g.items.map((x) => x.form)),
    ...(neo.spellings ?? []).map((f) => f.form),
  ].filter(Boolean).map(fold));
}

/** Aba Neologia: o termo dentro do corpus (a Terminologia o vê na língua comum). Os cards movidos (Sinonimologia,
 *  Antonimologia, Termos Associados) chegam prontos de `Results` em `moved`. */
export function NeologiaView({ neo, running, moved, onHits, hitsOpen, glossary, onResearch }: {
  neo?: Neologia; running: boolean;
  /** A definição do glossário, sem verbete homônimo (1.4.156): entra na Definologia. */
  glossary?: ReactNode;
  moved: { sinonimologia: ReactNode; antonimologia: ReactNode; descritores?: ReactNode; associados: ReactNode };
  /** Abre no painel lateral os trechos dos encontrados com a forma (o pill das listas); `hitsOpen`: o aberto. */
  onHits?: OnHits; hitsOpen?: string | null;
  /** Dispara pesquisa do termo ao clicar */
  onResearch?: (term: string) => void;
}) {
  const waiting = running && !neo;
  return (
    <>
      {neo?.error && !neo.chronology && <p className="text-sm text-[var(--tone-rose-fg)]">{neo.error}</p>}
      <DefinitionsCard defs={neo?.definitions} waiting={waiting} term={neo?.term ?? ""} onHits={onHits} open={hitsOpen} glossary={glossary} />
      <EtymologyCard neo={neo} waiting={waiting || (running && !neo?.etymology)} onResearch={onResearch} />
      {moved.sinonimologia}
      {moved.antonimologia}
      {moved.descritores}
      <LocutionsCard neo={neo} waiting={waiting} onHits={onHits} open={hitsOpen} />
      <DerivedCard neo={neo} waiting={waiting} onHits={onHits} open={hitsOpen} />
      <FormsCard forms={neo?.spellings ?? []} onHits={onHits} open={hitsOpen} />
      <CombinedChronologyCard neo={neo} waiting={waiting} />
      {moved.associados}
    </>
  );
}
