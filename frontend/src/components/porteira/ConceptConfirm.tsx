/** ADR 0003, etapa 3: a porteira do termo isolado em uma tela. A pessoa confirma o que estudar (o termo, a acepção, a
 *  ideia ou só o termo); os termos de busca vêm da triagem, cada um removível. As órbitas ficam em «ver o campo». */
import { Loader2, Plus, X } from "lucide-react";
import { useContext, useEffect, useState, type ReactNode } from "react";
import { fmt } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import { cx } from "../ui";
import { PorteiraCancel, originNote, type OrbWord } from "./FieldOrbit";
import type { ConceptGroups } from "./concept";

export type ConceptStep = "amplo" | "literal";

function Pill({ w, tone, onToggle }: { w: OrbWord; tone: "mesmo" | "vizinho"; onToggle: (f: string) => void }) {
  const label = formLabel(w.form);
  return (
    <button type="button" onClick={() => onToggle(w.form)} aria-label={`Tirar «${label}» da busca`}
      title={`${w.docs != null ? `${fmt(w.docs)} parágrafos` : "sem contagem"}${originNote(w)} · tocar tira da busca`}
      className={cx("group inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[13.5px] transition hover:opacity-80",
        w.origin === "ia" && "border-dashed",
        tone === "mesmo" ? "border-[var(--tone-bd)] bg-[var(--tone-bg)] text-[var(--tone)]" : "border-line text-ink")}>
      <span>{label}</span>
      {w.docs != null && <span className="text-[11.5px] tabular-nums opacity-60">{fmt(w.docs)}</span>}
      <X size={12} aria-hidden className="opacity-40 group-hover:opacity-90" />
    </button>
  );
}

export function Group({ title, hint, words, tone, onToggle }: {
  title: string; hint: string; words: OrbWord[]; tone: "mesmo" | "vizinho"; onToggle: (f: string) => void;
}) {
  if (!words.length) return null;
  return (
    <section className="w-full">
      <h2 className="mb-2 text-[13px] text-muted"><span className="font-medium text-ink">{title}</span> · {hint}</h2>
      <div className="flex flex-wrap gap-1.5">
        {words.map((w) => <Pill key={w.form} w={w} tone={tone} onToggle={onToggle} />)}
      </div>
    </section>
  );
}

export function ConceptConfirm({ term, termDocs, groups, step, onStep, onToggle, onConfirm, onShowField, loading, checking,
  aiError, onRetryAi, above }: {
  term: string;
  termDocs?: number;
  groups: ConceptGroups;
  step: ConceptStep;
  onStep: (s: ConceptStep) => void;
  onToggle: (form: string) => void;
  onConfirm: () => void;
  onShowField: () => void;
  loading: boolean;
  checking: boolean;
  aiError?: string | null;
  onRetryAi?: () => void;
  above?: ReactNode;
}) {
  const cancel = useContext(PorteiraCancel);
  const [showOut, setShowOut] = useState(false);
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Enter" && !(e.target instanceof HTMLButtonElement) && !(e.target instanceof HTMLInputElement)) {
        e.preventDefault();
        onConfirm();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onConfirm]);
  const idea = step === "amplo";
  const shown = groups.mesmo.length + groups.vizinho.length;
  return (
    <div className="flex w-full max-w-3xl flex-col items-center">
      {above}
      <p className="mb-5 text-center font-serif text-[1.6rem] leading-tight">
        <span className="italic">{term}</span>
        {termDocs != null && <span className="ml-2 align-middle font-sans text-[13px] text-muted tabular-nums">{fmt(termDocs)} parágrafos</span>}
      </p>

      <div role="radiogroup" aria-label="O que a pesquisa estuda" className="mb-7 inline-flex rounded-full border border-line p-0.5 text-[13.5px]">
        {([["amplo", "a ideia"], ["literal", "só o termo"]] as const).map(([s, label]) => (
          <button key={s} type="button" role="radio" aria-checked={step === s} onClick={() => onStep(s)}
            className={cx("rounded-full px-4 py-1.5 transition", step === s ? "bg-ink text-paper" : "text-muted hover:text-ink")}>
            {label}
          </button>
        ))}
      </div>

      {idea ? (
        <div className="flex w-full flex-col gap-5 text-left">
          {loading ? (
            <p className="flex items-center justify-center gap-2 text-[13px] text-muted"><Loader2 size={13} className="animate-spin" aria-hidden /> lendo o Thesaurus…</p>
          ) : (
            <>
              <p className="text-[13.5px] text-muted">Também buscando{shown ? ":" : " só o termo e as flexões."}</p>
              <Group title="O mesmo conceito" hint="outra grafia, sigla, sinônimo" words={groups.mesmo} tone="mesmo" onToggle={onToggle} />
              <Group title="Conceitos vizinhos" hint="apoio ao estudo: derivados, tipos, ideias ligadas" words={groups.vizinho} tone="vizinho" onToggle={onToggle} />
              {checking && (
                <p role="status" className="flex items-center gap-2 text-[12.5px] text-muted">
                  <Loader2 size={12} className="animate-spin" aria-hidden /> conferindo o campo com a IA (sinônimos e sentido de cada termo)…
                </p>
              )}
              {aiError && (
                <p role="status" className="text-[12.5px] text-muted">
                  {aiError}{" "}
                  {onRetryAi && <button type="button" onClick={onRetryAi} className="font-medium text-ink underline underline-offset-2">Tentar novamente</button>}
                </p>
              )}
              {groups.fora.length > 0 && (
                <div className="text-[12.5px] text-muted">
                  <button type="button" onClick={() => setShowOut((v) => !v)} aria-expanded={showOut}
                    className="underline decoration-[var(--line-strong)] underline-offset-2 hover:text-ink">
                    {showOut ? "esconder" : "ver"} os deixados de fora ({groups.fora.length})
                  </button>
                  {showOut && (
                    <ul className="mt-2 flex flex-col gap-1">
                      {groups.fora.map(({ w, why }) => (
                        <li key={w.form} className="flex flex-wrap items-baseline gap-x-2">
                          <button type="button" onClick={() => onToggle(w.form)} aria-label={`Devolver «${formLabel(w.form)}» à busca`}
                            className="inline-flex items-center gap-1 rounded-full border border-line px-2.5 py-0.5 text-[12.5px] text-ink hover:border-[var(--line-strong)]">
                            <Plus size={11} aria-hidden /> {formLabel(w.form)}
                          </button>
                          <span>{why}{w.docs != null ? ` · ${fmt(w.docs)} parágrafos` : ""}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      ) : (
        <p className="text-center text-[13.5px] text-muted">A pesquisa busca só «{term}» e as flexões, sem sinônimos nem família.</p>
      )}

      <button type="button" onClick={onShowField} className="mt-7 text-[12.5px] text-muted underline decoration-[var(--line-strong)] underline-offset-2 hover:text-ink">
        ver o campo (órbitas)
      </button>

      <div className="sticky bottom-3 z-10 mt-6 flex w-full items-center justify-end gap-4 rounded-2xl border border-line bg-surface/95 px-4 py-2.5 backdrop-blur sm:px-5">
        {cancel && (
          <button type="button" onClick={cancel} className="text-[13px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
            Cancelar
          </button>
        )}
        <button type="button" onClick={onConfirm} title="Enter começa · Esc cancela"
          className="inline-flex grow items-baseline justify-center gap-2 rounded-full bg-ink px-6 py-2.5 text-[14px] font-medium text-paper transition hover:opacity-90 sm:grow-0">
          Pesquisar {idea ? "a ideia" : "o termo"}
        </button>
      </div>
    </div>
  );
}
