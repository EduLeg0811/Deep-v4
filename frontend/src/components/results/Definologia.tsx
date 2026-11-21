import { BookMarked } from "lucide-react";
import { CITE_TEST } from "../../lib/citations";
import { InlineCorpus } from "../../lib/text";
import type { Citation, GlossaryInfo, RelationDefinition } from "../../lib/types";
import { cx, MetaLine, Pill, ToneCard } from "../ui";
import { Skeleton } from "./shared";

/** A definição sem o rótulo da seção que abre o parágrafo no corpus («**Definição.**», «**Definologia**.»): o card
 *  já diz o que ela é. */
export const unlabeled = (text: string) => text.replace(/^\s*\*\*(Definição|Definologia)\.?\*\*\s*\.?\s*/u, "");

/** O trecho numerado [T#] de uma definição literal (verbete, glossário ou corpus): o pill abre no painel de citações. */
export function LiteralPill({ text, citations }: { text?: string; citations?: Citation[] }) {
  // o trecho do banco traz o rótulo da seção; a definição exibida, não: os dois sem ele
  const key = (t: string) => unlabeled(t).replace(/[*_\s]+/g, " ").trim().toLowerCase().slice(0, 120);
  const k = text ? key(text) : "";
  const id = k ? citations?.find((c) => { const ck = key(c.text); return !!ck && (ck.startsWith(k) || k.startsWith(ck)); })?.id : undefined;
  return id ? <> <InlineCorpus text={`[${id}]`} /></> : null;
}

export function GlossaryDefinitionCard({ definition, citations, usedInSearch }: {
  definition: NonNullable<GlossaryInfo["primary"]>; citations?: Citation[]; usedInSearch?: boolean;
}) {
  const text = unlabeled(definition.text);
  if (!text.trim()) return null;
  return (
    <ToneCard tone="olive" title="Definição do glossário" icon={<BookMarked size={14} />}>
      <blockquote className="font-serif text-[1.15rem] leading-relaxed text-ink">
        «<InlineCorpus text={text} />»{!CITE_TEST.test(text) && <LiteralPill text={text} citations={citations} />}
      </blockquote>
      <MetaLine parts={[definition.citation || definition.source]} />
      {usedInSearch && <div className="mt-2"><Pill tone="sage">Usada na busca vetorial</Pill></div>}
    </ToneCard>
  );
}

/** Na relação, o card Definologia: a definição da relação inteira (a IA, dos verbetes do par ou do sentido de cada
 *  conceito), como o corpus a nomeia e, abaixo, a definição literal de cada conceito (o verbete homônimo ou o glossário). */
export function RelationDefinitionCard({ def, waiting, citations }: {
  def?: RelationDefinition; waiting: boolean; citations?: Citation[];
}) {
  const pill = (text?: string) => <LiteralPill text={text} citations={citations} />;
  if (!def && !waiting) return null;
  return (
    <ToneCard tone="olive" title="Definologia conscienciológica" icon={<BookMarked size={14} />} audit="relDef">
      {def?.text ? (
        <>
          <blockquote className="font-serif text-[1.15rem] leading-relaxed text-ink"><InlineCorpus text={def.text} /></blockquote>
          {def.names && (
            <p className="mt-3 text-[13.5px] leading-relaxed text-ink-soft">
              <span className="mr-1.5 text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">Como o corpus a nomeia</span>
              <InlineCorpus text={def.names} />
            </p>
          )}
          <p className="mt-2 text-[12.5px] text-muted">
            {def.pair.length
              ? <>Definição da relação a partir {def.pair.length > 1 ? "dos verbetes" : "do verbete"} {def.pair.map((t) => `«${t}»`).join(" e ")}, da Enciclopédia.</>
              : <>Definição composta: nenhum verbete trata do par; o texto parte do sentido de cada conceito e dos parágrafos em que aparecem juntos.</>}
          </p>
        </>
      ) : def?.resumo ? (
        <p className="text-[13.5px] leading-relaxed text-ink-soft">
          <span className="mr-1.5 font-semibold">Relação documentada</span>
          <InlineCorpus text={def.resumo} />
        </p>
      ) : waiting ? <Skeleton lines={3} /> : null}
      {!!def?.literal.length && (
        <div className={cx("space-y-4", def.text || def.resumo || waiting ? "mt-5 border-t border-line/60 pt-4" : "")}>
          <div className="text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase">
            Cada conceito
            <span className="ml-2 font-normal tracking-normal text-muted normal-case">a definição literal no corpus</span>
          </div>
          {def.literal.map((x) => {
            const ai = def.parts.find((p) => p.term.toLowerCase() === x.term.toLowerCase())?.text;
            const text = x.definologia?.text || x.glossary?.text || "";
            return (
              <div key={x.term}>
                <div className="mb-1 font-serif text-[1.02rem] font-semibold text-ink">{x.term}</div>
                {text ? (
                  <>
                    <blockquote className="font-serif text-[1.02rem] leading-relaxed text-ink">«<InlineCorpus text={unlabeled(text)} />»{pill(text)}</blockquote>
                    <MetaLine parts={x.definologia
                      ? [x.definologia.fonte, `Verbete: ${x.definologia.verbete}`, x.definologia.numero && `Nº ${x.definologia.numero}`]
                      : [x.glossary?.citation || x.glossary?.source]} />
                  </>
                ) : ai ? (
                  <p className="text-[14px] leading-relaxed text-ink-soft"><InlineCorpus text={ai} />
                    <span className="ml-1 text-[12px] text-muted">(síntese da IA: sem definição literal)</span></p>
                ) : <p className="text-sm text-muted">Não foi encontrada definição literal no corpus.</p>}
              </div>
            );
          })}
        </div>
      )}
    </ToneCard>
  );
}
