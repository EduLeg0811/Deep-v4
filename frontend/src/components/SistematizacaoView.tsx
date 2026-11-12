import { BookMarked, FileSearch, ListTree } from "lucide-react";
import { InlineCorpus } from "../lib/text";
import type { SistItem, SistSection, Sistematizacao } from "../lib/types";
import { Skeleton } from "./results/shared";
import { ToneCard } from "./ui";
import { ResultsLayout } from "./ViewMode";

// o tipo de cada afirmação: o que as fontes definem, descrevem ou orientam; a interpretação vem à parte
const KIND: Record<string, { label: string; tone: string }> = {
  definicao: { label: "Definição", tone: "clay" },
  descricao: { label: "Descrição", tone: "sky" },
  orientacao: { label: "Orientação", tone: "sage" },
  interpretacao: { label: "Interpretação", tone: "plum" },
};

/** Um item: a etiqueta à direita diz o tipo (sem o filete colorido da margem, 1.4.165); o parágrafo abre com a expressão-síntese em
 *  negrito, terminada por ponto (as pesquisas anteriores à 1.4.63 não a têm). */
function Item({ it, files, onResearch }: { it: SistItem; files?: boolean; onResearch?: (term: string) => void }) {
  const k = KIND[it.kind] ?? KIND.descricao;
  return (
    <li className="flow-root font-serif text-[1.02rem] leading-[var(--prose-lh,1.7)] text-ink-soft">
      <span className="float-right mt-[0.3em] ml-2 rounded px-1 font-sans text-[9.5px] leading-[1.5] font-semibold tracking-wide uppercase"
        style={{ color: `var(--tone-${k.tone}-fg)`, background: `var(--tone-${k.tone}-bg)` }}>
        {k.label}
      </span>
      {it.head && <strong className="text-ink">{it.head}. </strong>}
      <InlineCorpus text={it.text} onResearch={onResearch} />
      {files && it.source && <span className="ml-1 font-sans text-[11.5px] text-muted">({it.source})</span>}
    </li>
  );
}

function Section({ s, onResearch }: { s: SistSection; onResearch?: (term: string) => void }) {
  const facts = s.items.filter((it) => it.kind !== "interpretacao");
  const inferred = s.items.filter((it) => it.kind === "interpretacao");
  const remiss = s.key === "remissiologia";
  return (
    <div id={`sist-${s.key}`} className="scroll-mt-20">
      <ToneCard tone="plum" title={s.label} icon={remiss ? <BookMarked size={14} /> : <ListTree size={14} />} audit={`sist:${s.key}`}
        aside={s.read ? <span className="text-[11px] text-muted tabular-nums">{s.read} {s.read === 1 ? "trecho" : "trechos"}</span> : undefined}>
        {s.focus && <p className="mb-3 font-serif text-[1.02rem] italic text-ink">{s.focus}</p>}
        {s.fileSearch && (
          <p className="mb-3 flex items-start gap-1.5 rounded-md bg-[var(--tone-amber-bg)] px-2 py-1 text-[11.5px] text-[var(--tone-amber-fg)]">
            <FileSearch size={13} className="mt-px shrink-0" />
            Redigida com a busca nos arquivos do corpus: a pesquisa não tinha trechos para esta seção. Sem trecho
            conferido; a obra de cada item vem entre parênteses.
          </p>
        )}
        {s.error ? <p className="text-sm text-[var(--tone-rose-fg)]">{s.error}</p>
          : !s.items.length ? <p className="text-sm text-muted">As fontes não sustentaram itens nesta seção.</p>
          : remiss ? (
            <div className="space-y-3">
              {(["verbetes", "pensatas"] as const).map((kind) => {
                const list = s.items.filter((it) => it.kind === kind);
                if (!list.length) return null;
                return (
                  <div key={kind}>
                    <div className="mb-1 text-[11px] font-semibold tracking-wide text-muted uppercase">
                      {kind === "verbetes" ? "Verbetes da Enciclopédia" : "Pensatas do Léxico de Ortopensatas"}
                    </div>
                    <ul className="space-y-1.5">
                      {list.map((it) => {
                        const rawTitle = it.title ?? "";
                        const cleanTitle = rawTitle.replace(/\s*\([^)]*\)$/, "").trim();
                        const canClick = kind === "verbetes" && Boolean(onResearch && cleanTitle);
                        return (
                          <li key={rawTitle} className="font-serif text-[1.02rem] leading-snug text-ink-soft">
                            {canClick && onResearch ? (
                              <button
                                type="button"
                                onClick={() => onResearch(cleanTitle)}
                                className="font-semibold text-ink underline decoration-dotted decoration-[var(--tone-bd)] underline-offset-2 transition-colors hover:text-[var(--tone)]"
                                title={`Pesquisar «${cleanTitle}»`}
                              >
                                {rawTitle}
                              </button>
                            ) : (
                              <strong className="text-ink">{rawTitle}</strong>
                            )}
                            {it.text && <> — <InlineCorpus text={it.text} onResearch={onResearch} /></>}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                );
              })}
            </div>
          ) : (
            <>
              <ul className="space-y-3">{facts.map((it, i) => <Item key={i} it={it} files={s.fileSearch} onResearch={onResearch} />)}</ul>
              {!!inferred.length && (
                // a inferência da IA fica separada do que as fontes dizem
                <div className={facts.length ? "mt-4 border-t border-dashed border-line pt-3" : undefined}>
                  <div className="mb-1.5 text-[11px] text-muted">Inferências a partir dos trechos</div>
                  <ul className="space-y-3">{inferred.map((it, i) => <Item key={i} it={it} files={s.fileSearch} onResearch={onResearch} />)}</ul>
                </div>
              )}
            </>
          )}
      </ToneCard>
    </div>
  );
}

/** Quantos cards a aba mostra (para o contador da aba). */
export function sistCount(s?: Sistematizacao): number {
  return s?.sections?.filter((x) => x.items.length).length ?? 0;
}

export function SistematizacaoView({ data, running, onResearch }: { data?: Sistematizacao; running: boolean; onResearch?: (term: string) => void }) {
  if (!data) {
    return running ? (
      <ResultsLayout>
        <ToneCard tone="plum" title="Em preparação…" icon={<ListTree size={14} />}><Skeleton lines={5} /></ToneCard>
      </ResultsLayout>
    ) : <p className="px-1 text-sm text-muted">Sistematização indisponível nesta pesquisa.</p>;
  }
  if (data.error || data.note || !data.sections.length) {
    return <p className="px-1 text-sm text-muted">{data.error || data.note || "As fontes não sustentaram nenhuma seção."}</p>;
  }
  return (
    <div className="space-y-3">
      {!!data.pool && (
        <p className="px-1 text-xs text-muted">
          {data.assigned} de {data.pool} trechos distribuídos pelas seções (cada trecho na seção a que mais serve), da base
          canônica e dos avaliados que ficaram fora dela{data.reinforced ? `; ${data.reinforced} vieram do reforço semântico das seções magras` : ""}.
        </p>
      )}
      {data.sections.length > 2 && (
        <nav aria-label="Seções da sistematização" className="flex flex-wrap gap-1.5 px-1">
          {data.sections.map((s) => (
            <button
              key={s.key}
              type="button"
              onClick={() => document.getElementById(`sist-${s.key}`)?.scrollIntoView({ behavior: "smooth", block: "start" })}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2.5 py-0.5 text-[11.5px] font-medium text-[var(--tone)] transition-colors hover:brightness-95"
            >
              <span>{s.label}</span>
              {s.items.length > 0 && (
                <span className="text-[10.5px] opacity-75 tabular-nums">{s.items.length}</span>
              )}
            </button>
          ))}
        </nav>
      )}
      <ResultsLayout>
        {data.sections.map((s) => <Section key={s.key} s={s} onResearch={onResearch} />)}
      </ResultsLayout>
    </div>
  );
}
