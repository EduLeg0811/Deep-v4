import { motion } from "motion/react";
import { BookOpen, Check, CircleSlash2, Compass, Link2, Puzzle, Quote, Sparkles, type LucideIcon } from "lucide-react";
import { Fragment, type ReactNode } from "react";
import { fold, InlineCorpus } from "../lib/text";
import { type Tone } from "../lib/tones";
import { Markdown, ToneCard } from "./ui";
import { ResultsLayout } from "./ViewMode";

/**
 * "Dossiê" estruturado: cada seção do dossiê ganha o formato que
 * combina com o seu conteúdo (citação, grade de atributos, glossário de relações,
 * lista de obras, cards de "não confundir"), cada uma no seu próprio card. Se o
 * texto não vier no formato esperado, volta ao Markdown comum num card só.
 */

interface Section {
  title: string;
  paragraphs: string[];
  items: string[];
}

function parse(text: string): Section[] {
  const sections: Section[] = [];
  let cur: Section | null = null;
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const h = line.match(/^#{1,6}\s+(.*)$/);
    if (h) {
      cur = { title: h[1].replace(/\*+/g, "").trim(), paragraphs: [], items: [] };
      sections.push(cur);
      continue;
    }
    if (!cur) {
      cur = { title: "", paragraphs: [], items: [] };
      sections.push(cur);
    }
    const li = line.match(/^[-*•]\s+(.*)$/) ?? line.match(/^\d+[.)]\s+(.*)$/);
    if (li) cur.items.push(li[1]);
    else cur.paragraphs.push(line);
  }
  return sections;
}


export type Kind = "definicao" | "atributos" | "contextos" | "relacoes" | "distincoes" | "outro";

function kindOf(title: string): Kind {
  const t = fold(title);
  if (t.includes("definic")) return "definicao";
  if (t.includes("caracter") || t.includes("atribut")) return "atributos";
  if (t.includes("contexto") || t.includes("uso")) return "contextos";
  if (t.includes("relac")) return "relacoes";
  if (t.includes("distinc") || t.includes("confund")) return "distincoes";
  return "outro";
}

const META: Record<Kind, { tone: Tone; icon: LucideIcon }> = {
  definicao: { tone: "lav", icon: Quote },
  atributos: { tone: "sage", icon: Check },
  contextos: { tone: "sky", icon: BookOpen },
  relacoes: { tone: "indigo", icon: Link2 },
  distincoes: { tone: "rose", icon: CircleSlash2 },
  outro: { tone: "amber", icon: Sparkles },
};

/** "**Termo:** explicação" ou "Termo: explicação" → [termo, explicação]. */
function splitTerm(item: string): [string, string] | null {
  const m = item.match(/^\*\*(.+?)\*\*\s*[:—–-]?\s*(.*)$/) ?? item.match(/^([^:]{2,60}):\s+(.*)$/);
  if (!m) return null;
  return [m[1].replace(/[:*]+$/g, "").trim(), m[2].replace(/^[:—–-]\s*/, "").trim()];
}

/** Extrai (tipo, explicação) de uma relação conceitual (ex.: "**veículo/instrumento** — ...") para renderizar badge semântico. */
function splitRelation(text: string): { type: string; body: string } | null {
  const m = text.match(/^\*{0,2}([^*—–,.;:]{2,40}?)\*{0,2}\s*[—–-]\s+(.+)$/);
  if (!m) return null;
  const type = m[1].trim();
  if (type.split(/\s+/).length > 4) return null;
  return { type, body: m[2].trim() };
}

function relBadgeClass(type: string): string {
  const t = fold(type);
  if (/^(parte|inclui|hiper|hipo)/.test(t)) {
    return "border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-indigo-800/50 dark:bg-indigo-950/40 dark:text-indigo-300";
  }
  if (/^(causa|efeito|pre-requisito|condic)/.test(t)) {
    return "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800/50 dark:bg-amber-950/40 dark:text-amber-300";
  }
  return "border-teal-200 bg-teal-50 text-teal-700 dark:border-teal-800/50 dark:bg-teal-950/40 dark:text-teal-300";
}

function countCitations(text: string): number {
  const matches = text.match(/\[T\d+\]/g);
  return matches ? new Set(matches).size : 0;
}

function isResearchableContext(term: string): boolean {
  const clean = term.trim();
  if (!clean || clean.split(/\s+/).length > 4) return false;
  return !/^(na|no|nas|nos|em|durante|ap[oó]s|antes|com|sem|para|pelo|pela|entre|sobre|quando|como|a\s+partir|ao)\b/i.test(clean);
}

function Block({ kind, title, children, delay, aside }: { kind: Kind; title: string; children: ReactNode; delay: number; aside?: ReactNode }) {
  const { tone, icon: Icon } = META[kind];
  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay, duration: 0.3 }}>
      <ToneCard tone={tone} title={title} icon={<Icon size={14} />} aside={aside} audit={`dossie:${kind}|${title}`}>
        <div className="pt-1">{children}</div>
      </ToneCard>
    </motion.div>
  );
}

/** Quantos cards a compreensão ocupa: um por seção, ou um só se ela não vier dividida (a regra do DossieView).
 *  `kinds`: conta só as seções desses tipos (sem divisão, o card único fica com quem não filtra). */
export function dossieCardCount(text: string, kinds?: Kind[], omit?: Kind[]): number {
  if (!text.trim()) return 0;
  const sections = parse(text);
  if (sections.filter((s) => s.title).length < 2) return kinds ? 0 : 1;
  return sections.filter((s) => (!kinds || kinds.includes(kindOf(s.title))) && !omit?.includes(kindOf(s.title))
    && (s.paragraphs.length || s.items.length)).length;
}

// ordem de leitura: definir › situar no corpus › ligar à rede conceitual › delimitar (distinções); o resto no fim
const ORDER: Kind[] = ["definicao", "atributos", "contextos", "relacoes", "distincoes", "outro"];

/** A nota da definição composta, já dentro do card da definição: o rótulo «Definição composta:» sai e a frase começa
 *  pelo que importa (de onde veio o texto), com o motivo depois. */
function compositeText(note: string): string {
  const m = note.match(/^Definição composta:\s*(.+?) não é verbete nem entrada do glossário\.\s*O texto foi composto a partir (.+?)\.?$/);
  return m ? `Composta a partir ${m[2]}, porque ${m[1]} não é verbete nem entrada do glossário.` : note;
}

export function CompositeNote({ note, inCard }: { note: string; inCard?: boolean }) {
  return (
    <p className={inCard
      ? "mt-3 flex items-start gap-1.5 border-t border-line/60 pt-2.5 text-[12px] italic leading-snug text-muted"
      : "flex items-start gap-1.5 px-1 text-xs text-muted"}>
      <Puzzle size={13} className="mt-px shrink-0 not-italic" /> {inCard ? compositeText(note) : note}
    </p>
  );
}

const TEATICO_RE = /^\*{0,2}S[ií]ntese\s+te[aá]tica[.:]*\*{0,2}\s*(.*)$/i;

/** O quadro da Definição nuclear (fundo e barra lateral no tom do card), com destaque visual para a Síntese teática. */
function NuclearBox({ paragraphs, onResearch }: { paragraphs: string[]; onResearch?: (term: string) => void }) {
  const main: string[] = [];
  const teatico: string[] = [];
  for (const p of paragraphs) {
    const m = p.match(TEATICO_RE);
    if (m) teatico.push(m[1]);
    else main.push(p);
  }
  return (
    <div className="rounded-r-2xl border-l-[3px] border-[var(--tone)] bg-[var(--tone-bg)] px-5 py-4">
      {main.map((p, j) => (
        <p key={j} className="font-serif text-[1.02rem] leading-[var(--prose-lh,1.7)] text-ink [&+p]:mt-3">
          <InlineCorpus text={p} onResearch={onResearch} />
        </p>
      ))}
      {teatico.length > 0 && (
        <div className="mt-3.5 border-t border-[var(--tone-bd)]/50 pt-3">
          <div className="mb-1 flex items-center gap-1.5 text-[11.5px] font-semibold tracking-wide text-[var(--tone)] uppercase">
            <Compass size={13} />
            <span>Síntese teática e papel evolutivo</span>
          </div>
          {teatico.map((t, j) => (
            <p key={j} className="font-serif text-[0.98rem] leading-[var(--prose-lh,1.7)] text-ink-soft [&+p]:mt-2">
              <InlineCorpus text={t} onResearch={onResearch} />
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

/** Resumo da Definição nuclear do Dossiê para a aba Visão geral, com atalho para o Dossiê completo. */
export function DossieSummaryCard({ text, defNote, onOpenDossie }: {
  text: string;
  defNote?: string;
  onOpenDossie: () => void;
}) {
  const sec = parse(text).find((s) => kindOf(s.title) === "definicao");
  if (!sec || (!sec.paragraphs.length && !sec.items.length)) return null;
  const cites = countCitations(text);
  return (
    <ToneCard tone="indigo" title={sec.title || "Definição nuclear"} icon={<Quote size={14} />}
      audit={`dossie:definicao|${sec.title}`}
      aside={
        <div className="flex items-center gap-2">
          {cites > 0 && (
            <span className="hidden text-[11.5px] text-muted sm:inline">{cites} {cites === 1 ? "trecho" : "trechos"}</span>
          )}
          <button type="button" onClick={onOpenDossie}
            className="rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--tone)] transition-colors hover:brightness-95">
            Abrir Dossiê completo →
          </button>
        </div>
      }>
      <div className="pt-1">
        <NuclearBox paragraphs={[...sec.paragraphs, ...sec.items]} />
        {defNote && <CompositeNote note={defNote} inCard />}
      </div>
    </ToneCard>
  );
}

export function DossieView({ text, extra, before, after, only, omit, defNote, onResearch }: {
  text: string;
  /** Nota da definição composta (o termo não é verbete nem glossário): rodapé do card Definição Nuclear. */
  defNote?: string;
  extra?: ReactNode;
  /** Cards encaixados antes das seções de um tipo (no mesmo lugar, se a seção não vier). */
  before?: Partial<Record<Kind, ReactNode>>;
  /** Cards encaixados depois das seções de um tipo (no mesmo lugar, se a seção não vier). */
  after?: Partial<Record<Kind, ReactNode>>;
  /** Só as seções destes tipos (aba Interrelações); sem divisão, o card único não entra. */
  only?: Kind[];
  /** Todas as seções menos as destes tipos (aba Compreensão). */
  omit?: Kind[];
  /** Inicia uma nova pesquisa ao clicar num conceito relacionado. */
  onResearch?: (term: string) => void;
}) {
  const all = parse(text);
  const sections = all.filter((s) => (!only || only.includes(kindOf(s.title))) && !omit?.includes(kindOf(s.title)));
  // sem o card Definição Nuclear (texto num card só, ou a seção não veio), a nota fica acima dos cards
  const loose = defNote && !sections.some((s) => kindOf(s.title) === "definicao") ? <CompositeNote note={defNote} /> : null;
  if (all.filter((s) => s.title).length < 2) {
    if (only) return <ResultsLayout>{extra}</ResultsLayout>;
    return (
      <ResultsLayout>
        {defNote && <CompositeNote note={defNote} />}
        <ToneCard tone="lav" title="Dossiê" icon={<Quote size={14} />} audit="dossie:outro">
          <Markdown>{text}</Markdown>
        </ToneCard>
        {ORDER.map((k) => <Fragment key={k}>{before?.[k]}{after?.[k]}</Fragment>)}
        {extra}
      </ResultsLayout>
    );
  }
  const groups = ORDER.map((k) => sections.filter((s) => kindOf(s.title) === k));
  const start = groups.map((_, j) => groups.slice(0, j).reduce((a, g) => a + g.length, 0));

  const renderSection = (sec: Section, i: number) => {
    const kind = kindOf(sec.title);
    const delay = 0.05 + i * 0.06;

    // título sem corpo (a IA não trouxe nada para a seção): não vira card vazio
    if (!sec.paragraphs.length && !sec.items.length) return null;

    if (kind === "definicao") {
      const totalCites = countCitations(text);
      return (
        <Block key={i} kind={kind} title={sec.title} delay={delay}
          aside={totalCites > 0 ? <span className="text-[11px] text-muted">{totalCites} {totalCites === 1 ? "trecho citado" : "trechos citados"} no dossiê</span> : null}>
          <NuclearBox paragraphs={[...sec.paragraphs, ...sec.items]} onResearch={onResearch} />
          {defNote && <CompositeNote note={defNote} inCard />}
        </Block>
      );
    }

    if (kind === "atributos" && sec.items.length) {
      return (
        <Block key={i} kind={kind} title={sec.title} delay={delay}>
          <ul className="space-y-2">
            {sec.items.map((it, j) => {
              const pair = splitTerm(it);
              return (
                <li key={j} className="flex gap-2.5">
                  <Check size={14} strokeWidth={2.5} className="mt-[0.4em] shrink-0 text-[var(--tone)]" />
                  <span className="font-serif text-[1.02rem] leading-[var(--prose-lh,1.7)] text-ink-soft">
                    {pair ? (
                      <>
                        <b className="font-semibold text-ink">{pair[0]}:</b> <InlineCorpus text={pair[1]} onResearch={onResearch} />
                      </>
                    ) : (
                      <InlineCorpus text={it} onResearch={onResearch} />
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
        </Block>
      );
    }

    if (kind === "relacoes" && sec.items.length) {
      return (
        <Block key={i} kind={kind} title={sec.title} delay={delay}>
          <dl className="divide-y divide-dashed divide-line overflow-hidden rounded-xl border border-line">
            {sec.items.map((it, j) => {
              const pair = splitTerm(it);
              const rel = pair ? splitRelation(pair[1]) : null;
              return (
                <div key={j} className="grid gap-x-4 gap-y-1 px-4 py-3 sm:grid-cols-[minmax(9rem,13rem)_1fr]">
                  <dt>
                    {pair ? (
                      onResearch ? (
                        <button type="button" onClick={() => onResearch(pair[0])} title={`Pesquisar «${pair[0]}»`}
                          className="inline-block rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-left text-[13px] font-semibold text-[var(--tone)] transition-colors hover:brightness-95">
                          {pair[0]}
                        </button>
                      ) : (
                        <span className="inline-block rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-[13px] font-semibold text-[var(--tone)]">
                          {pair[0]}
                        </span>
                      )
                    ) : null}
                  </dt>
                  <dd className="font-serif text-[1.02rem] leading-[var(--prose-lh,1.7)] text-ink-soft">
                    {rel ? (
                      <>
                        <span className={`mr-2 inline-flex items-center rounded-full border px-2 py-0.5 font-sans text-[11px] font-medium align-middle ${relBadgeClass(rel.type)}`}>
                          {rel.type}
                        </span>
                        <InlineCorpus text={rel.body} onResearch={onResearch} />
                      </>
                    ) : (
                      <InlineCorpus text={pair ? pair[1] : it} onResearch={onResearch} />
                    )}
                  </dd>
                </div>
              );
            })}
          </dl>
        </Block>
      );
    }

    if (kind === "contextos" && sec.items.length) {
      return (
        <Block key={i} kind={kind} title={sec.title} delay={delay}>
          <ul className="space-y-2">
            {sec.items.map((it, j) => {
              const pair = splitTerm(it);
              const canSearch = pair && onResearch && isResearchableContext(pair[0]);
              return (
                <li key={j} className="flex gap-2.5">
                  <BookOpen size={14} className="mt-[0.4em] shrink-0 text-[var(--tone)]" />
                  <span className="font-serif text-[1.02rem] leading-[var(--prose-lh,1.7)] text-ink-soft">
                    {pair ? (
                      <>
                        {canSearch ? (
                          <button type="button" onClick={() => onResearch(pair[0])} title={`Pesquisar «${pair[0]}»`}
                            className="font-semibold text-ink underline decoration-[var(--tone-bd)] underline-offset-2 transition-colors hover:text-[var(--tone)]">
                            {pair[0]}:
                          </button>
                        ) : (
                          <b className="font-semibold text-ink">{pair[0]}:</b>
                        )}{" "}
                        <InlineCorpus text={pair[1]} onResearch={onResearch} />
                      </>
                    ) : (
                      <InlineCorpus text={it} onResearch={onResearch} />
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
        </Block>
      );
    }

    if (kind === "distincoes" && sec.items.length) {
      return (
        <Block key={i} kind={kind} title={sec.title} delay={delay}>
          <ul className="space-y-2">
            {sec.items.map((it, j) => {
              const pair = splitTerm(it);
              return (
                <li key={j} className="flex gap-2.5">
                  <CircleSlash2 size={14} className="mt-[0.4em] shrink-0 text-[var(--tone)]" />
                  <span className="font-serif text-[1.02rem] leading-[var(--prose-lh,1.7)] text-ink-soft">
                    {pair ? (
                      <>
                        <b className="font-semibold text-ink">{pair[0]}:</b> <InlineCorpus text={pair[1]} />
                      </>
                    ) : (
                      <InlineCorpus text={it} />
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
        </Block>
      );
    }

    const md = [...sec.paragraphs, ...sec.items.map((x) => `- ${x}`)].join("\n\n");
    return (
      <Block key={i} kind="outro" title={sec.title || "Notas"} delay={delay}>
        <Markdown>{md}</Markdown>
      </Block>
    );
  };

  return (
    <ResultsLayout>
      {loose}
      {ORDER.map((k, j) => (
        <Fragment key={k}>
          {before?.[k]}
          {groups[j].map((sec, n) => renderSection(sec, start[j] + n))}
          {after?.[k]}
        </Fragment>
      ))}
      {extra}
    </ResultsLayout>
  );
}
