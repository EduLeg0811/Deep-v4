/** ADR 0003, etapa 4: a porteira de vários conceitos (relação, «cada conceito»). Um bloco por conceito, com o campo
 *  dele pela mesma triagem do termo isolado (o `term-field` com a IA): a acepção, o resumo do que entra e, aberto, as
 *  pílulas para tirar e devolver. O que não carregou a tempo vai sem contrato: a pesquisa faz a triagem dele. */
import { ChevronDown, Loader2, Plus } from "lucide-react";
import { useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, type TermField } from "../../lib/api";
import { fmt, fold } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import type { ConceptAnswer } from "../../lib/types";
import { FieldModels } from "../FieldChoice";
import { cx } from "../ui";
import { PorteiraCancel } from "./FieldOrbit";
import { Group } from "./ConceptConfirm";
import { conceptAnswer, conceptGroups, conceptWords } from "./concept";

function ConceptBlock({ term, sources, cache, onAnswer }: {
  term: string; sources: string[]; cache: boolean; onAnswer: (a: ConceptAnswer | null) => void;
}) {
  const models = useContext(FieldModels);
  const [field, setField] = useState<TermField | null>(null);
  const [failed, setFailed] = useState(false);
  const [off, setOff] = useState<Set<string> | null>(null);
  const [acep, setAcep] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  const ids = sources.join(",");
  useEffect(() => {
    let live = true;
    api.termField(term, ids ? ids.split(",") : [], cache, true, models)
      .then((r) => { if (live) setField(r); })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [term, ids, cache, models]);
  const base = field ? conceptWords(term, field) : null;
  const offNow = off ?? base?.off ?? new Set<string>();
  const acepIdx = acep ?? field?.acepcoes?.estudada ?? 0;
  const acepText = field?.acepcoes ? `${field.acepcoes.lista[acepIdx].rotulo}: ${field.acepcoes.lista[acepIdx].descricao}` : undefined;
  const answer = base ? conceptAnswer(term, base.words, offNow, acepText) : null;
  const key = JSON.stringify(answer);
  useEffect(() => { onAnswer(answer); }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const toggle = (f: string) => setOff(() => {
    const n = new Set(offNow);
    const k = fold(f);
    if (n.has(k)) n.delete(k); else n.add(k);
    return n;
  });
  const g = base ? conceptGroups(base.words, offNow, field?.triage, base.inflections) : null;
  return (
    <section className="w-full rounded-2xl border border-line bg-paper px-4 py-3 text-left">
      <header className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-serif text-[1.15rem] italic">{term}</span>
        {field && <span className="text-[12.5px] text-muted tabular-nums">{fmt(field.docs)} parágrafos</span>}
        {!field && !failed && <Loader2 size={13} className="animate-spin text-muted" aria-label="Conferindo o campo" />}
        {g && (
          <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
            className="ml-auto inline-flex items-center gap-1 text-[12.5px] text-muted hover:text-ink">
            também buscando {g.mesmo.length + g.vizinho.length}
            {g.fora.length > 0 && ` · ${g.fora.length} de fora`}
            <ChevronDown size={13} aria-hidden className={cx("transition", open && "rotate-180")} />
          </button>
        )}
      </header>
      {failed && <p className="mt-1 text-[12.5px] text-muted">O campo não carregou: a pesquisa confere os sinônimos dele.</p>}
      {field?.acepcoes && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[12.5px]">
          <span className="text-muted">Acepção:</span>
          {field.acepcoes.lista.map((x, i) => (
            <button key={x.rotulo} type="button" title={x.descricao} onClick={() => setAcep(i)} aria-pressed={i === acepIdx}
              className={cx("rounded-full border px-2.5 py-0.5", i === acepIdx
                ? "border-[var(--tone-bd)] bg-[var(--tone-bg)] font-semibold text-[var(--tone)]" : "border-line text-muted hover:text-ink")}>
              {x.rotulo}
            </button>
          ))}
        </div>
      )}
      {g && !open && (g.mesmo.length + g.vizinho.length > 0) && (
        <p className="mt-1.5 line-clamp-2 text-[12.5px] text-muted">
          {[...g.mesmo, ...g.vizinho].slice(0, 8).map((w) => formLabel(w.form)).join(" · ")}
          {g.mesmo.length + g.vizinho.length > 8 && " …"}
        </p>
      )}
      {g && open && (
        <div className="mt-3 flex flex-col gap-4">
          <Group title="O mesmo conceito" hint="outra grafia, sigla, sinônimo" words={g.mesmo} tone="mesmo" onToggle={toggle} />
          <Group title="Conceitos vizinhos" hint="apoio ao estudo" words={g.vizinho} tone="vizinho" onToggle={toggle} />
          {g.fora.length > 0 && (
            <ul className="flex flex-col gap-1 text-[12.5px] text-muted">
              {g.fora.map(({ w, why }) => (
                <li key={w.form} className="flex flex-wrap items-baseline gap-x-2">
                  <button type="button" onClick={() => toggle(w.form)} aria-label={`Devolver «${formLabel(w.form)}» à busca`}
                    className="inline-flex items-center gap-1 rounded-full border border-line px-2.5 py-0.5 text-ink hover:border-[var(--line-strong)]">
                    <Plus size={11} aria-hidden /> {formLabel(w.form)}
                  </button>
                  <span>{why}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

export function ConceptsConfirm({ concepts, sources, cache, frame, action, onConfirm, onBack }: {
  concepts: string[];
  sources: string[];
  cache: boolean;
  /** A leitura da consulta (a intenção, a moldura da relação). */
  frame?: ReactNode;
  action: string;
  onConfirm: (cs: ConceptAnswer[]) => void;
  onBack: () => void;
}) {
  const cancel = useContext(PorteiraCancel);
  const answers = useRef(new Map<string, ConceptAnswer>());
  const confirm = () => onConfirm(concepts.map((c) => answers.current.get(c)).filter((x): x is ConceptAnswer => !!x));
  return (
    <div className="flex w-full max-w-3xl flex-col items-center gap-3">
      {frame && <div className="mb-2 max-w-2xl text-center font-serif text-[15px] leading-snug text-ink-soft">{frame}</div>}
      {concepts.map((c) => (
        <ConceptBlock key={c} term={c} sources={sources} cache={cache}
          onAnswer={(a) => { if (a) answers.current.set(c, a); else answers.current.delete(c); }} />
      ))}
      <div className="sticky bottom-3 z-10 mt-6 flex w-full items-center justify-end gap-4 rounded-2xl border border-line bg-surface/95 px-4 py-2.5 backdrop-blur sm:px-5">
        <button type="button" onClick={onBack} className="mr-auto text-[13px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
          Voltar aos caminhos
        </button>
        {cancel && (
          <button type="button" onClick={cancel} className="text-[13px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
            Cancelar
          </button>
        )}
        <button type="button" onClick={confirm}
          className="inline-flex grow items-baseline justify-center gap-2 rounded-full bg-ink px-6 py-2.5 text-[14px] font-medium text-paper transition hover:opacity-90 sm:grow-0">
          {action}
        </button>
      </div>
    </div>
  );
}
