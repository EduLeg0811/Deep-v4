import { Check, Crown } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { AutoTerm } from "../lib/types";
import { fold } from "../lib/text";
import { toneVars, type Tone } from "../lib/tones";
import { cx } from "./ui";

type Group = { title: string; hint: string; tone: Tone; kinds: AutoTerm["kind"][] };

/** Os termos agrupados por tipo: os do mesmo conceito vêm marcados; sinônimos e glossário, desmarcados. */
const GROUPS: Group[] = [
  { title: "Termo digitado", hint: "", tone: "clay", kinds: ["typed"] },
  { title: "Variantes e siglas", hint: "Thesaurus · o mesmo conceito", tone: "sage", kinds: ["variant", "alias", "expansion"] },
  { title: "Entradas do glossário", hint: "podem ser conceitos vizinhos", tone: "sky", kinds: ["glossary"] },
  { title: "Sinônimos do corpus", hint: "a IA sugeriu, o corpus confirmou", tone: "lav", kinds: ["synonym"] },
  { title: "Sinônimos de outra raiz", hint: "Thesaurus · ampliam a busca", tone: "amber", kinds: ["neighbor"] },
  { title: "Família", hint: "prefixados e derivados · outros conceitos; com a ideia, mesmo desmarcados, o funil os lê como apoio", tone: "rose", kinds: ["family"] },
  { title: "Expressões irmãs", hint: "corpus · o mesmo complemento com outro núcleo (marcadas as frequentes) ou a palavra-chave qualificada", tone: "teal", kinds: ["sister", "qualified"] },
];

const CORE: AutoTerm["kind"][] = ["typed", "variant", "alias", "expansion"];
const KIND_LABEL: Partial<Record<AutoTerm["kind"], string>> = { alias: "sigla", expansion: "por extenso" };

/** Marcação inicial para uma cabeça: ela, o digitado e as variantes e siglas de ambos. */
export function defaults(terms: AutoTerm[], head: string, typed: string): Set<string> {
  return new Set(terms.filter((t) => t.term === head || ((t.of === head || t.of === typed) && CORE.includes(t.kind))).map((t) => t.term));
}

/** A marcação de partida: a que a porteira sugeriu. */
export const initialOn = (terms: AutoTerm[]) => new Set(terms.filter((t) => t.checked).map((t) => t.term));

/** A lista dos termos da busca (porteira em Auto): a coroa escolhe o termo-cabeça; as caixas, o que soma por OU.
 *  `out`: formas tiradas nas órbitas (sem acento), riscadas aqui; marcar uma delas a devolve à busca. */
export function TermSetPanel({ typed, terms, head, on, onHead, onToggle, out, compact }: {
  typed: string;
  terms: AutoTerm[];
  head: string;
  on: Set<string>;
  onHead: (t: string) => void;
  onToggle: (t: string) => void;
  out?: Set<string>;
  compact?: boolean;
}) {
  const row = (t: AutoTerm, tone: Tone) => {
    const isHead = t.term === head;
    const checked = isHead || on.has(t.term);
    const gone = !checked && !!out?.has(fold(t.term));
    return (
      <li key={t.term} style={toneVars(tone)}
        className={cx("flex items-center gap-3 rounded-xl border px-3 py-1.5 transition-colors",
          checked ? "border-[var(--tone-bd)] bg-surface" : "border-dashed border-line opacity-70")}>
        <button type="button" onClick={() => onHead(t.term)} aria-pressed={isHead} aria-label={`Usar ${t.term} como termo-cabeça`}
          title={isHead ? "Termo-cabeça" : "Usar como termo-cabeça"}
          className={cx("grid size-6 shrink-0 place-items-center rounded-full border transition-colors",
            isHead ? "border-[var(--tone)] bg-[var(--tone)] text-paper" : "border-line text-transparent hover:border-[var(--tone)] hover:text-[var(--tone)]")}>
          <Crown size={12} />
        </button>
        <input type="checkbox" checked={checked} disabled={isHead} onChange={() => onToggle(t.term)}
          aria-label={`Buscar também ${t.term}`} className="size-4 shrink-0 accent-[var(--tone)] disabled:opacity-60" />
        <span className="min-w-0 flex-1">
          <span className={cx("font-serif text-[15px] text-ink", isHead && "font-semibold", gone && "line-through")}>{t.term}</span>
          {KIND_LABEL[t.kind] && <span className="ml-2 text-[11.5px] text-muted">{KIND_LABEL[t.kind]}</span>}
          {t.of !== t.term && t.of !== typed && <span className="ml-2 text-[11.5px] text-muted">de {t.of}</span>}
          {t.contextual && <span className="ml-2 text-[11.5px] text-muted">não conferida no corpus</span>}
          {gone && <span className="ml-2 text-[11.5px] text-muted">tirada nas órbitas</span>}
        </span>
        <span className="shrink-0 text-[12px] text-muted tabular-nums" title="Parágrafos nas obras selecionadas">
          {t.docs != null ? `${t.docs.toLocaleString("pt-BR")} §` : "—"}
        </span>
      </li>
    );
  };
  return (
    <div className={cx(compact ? "grid gap-x-6 gap-y-4 md:grid-cols-2" : "space-y-4")}>
      {GROUPS.map((g) => {
        const items = terms.filter((t) => g.kinds.includes(t.kind));
        if (!items.length) return null;
        return (
          <section key={g.title} className="min-w-0">
            <h3 style={toneVars(g.tone)} className="mb-1.5 px-1 text-[12.5px] font-semibold text-[var(--tone)]">
              {g.title}{g.hint && <span className="ml-2 font-normal text-muted">{g.hint}</span>}
            </h3>
            <ul className="space-y-1.5">{items.map((t) => row(t, g.tone))}</ul>
          </section>
        );
      })}
    </div>
  );
}

/** Porteira em Auto, sem a pergunta «o que estudar»: a lista completa de termos; o usuário escolhe o termo-cabeça e
 *  quais compõem a busca. Com a pergunta, a lista vai para a tela das órbitas (FieldChoice › AutoOrbitChoice). */
export function TermSetChoice({ typed, head: initialHead, terms, onPick, onCancel }: {
  typed: string;
  head: string;
  terms: AutoTerm[];
  onPick: (head: string, terms: string[]) => void;
  onCancel: () => void;
}) {
  const [head, setHead] = useState(initialHead);
  const [on, setOn] = useState(() => initialOn(terms));
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => root.current?.focus(), []);

  const chooseHead = (t: string) => { setHead(t); setOn(defaults(terms, t, typed)); };
  const toggle = (t: string) => setOn((s) => { const n = new Set(s); if (n.has(t)) n.delete(t); else n.add(t); return n; });
  const extra = terms.filter((t) => t.term !== head && on.has(t.term)).map((t) => t.term);
  const submit = () => onPick(head, extra);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !(e.target instanceof HTMLButtonElement || e.target instanceof HTMLInputElement)) { e.preventDefault(); submit(); }
    else if (e.key === "Escape") { e.preventDefault(); onCancel(); }
  };

  return (
    <motion.div
      ref={root}
      tabIndex={-1}
      onKeyDown={onKey}
      role="dialog"
      aria-label="Escolher o termo-cabeça e os termos da busca"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.3 }}
      className="mx-auto flex min-h-full max-w-3xl flex-col justify-center px-6 py-16 outline-none"
    >
      <div className="mb-6 text-center">
        <div className="mb-2 text-xs font-medium tracking-wide text-clay uppercase">Antes de começar</div>
        <h1 className="font-serif text-[2rem] leading-tight font-medium tracking-tight">Quais termos vamos buscar?</h1>
        <p className="mt-2 text-[14.5px] text-muted">
          <Crown size={13} className="inline -translate-y-px" /> marca o termo-cabeça, que dá nome à pesquisa e guia a definição.
          As caixas marcadas compõem a busca léxica, somadas por OU.
        </p>
      </div>
      <TermSetPanel typed={typed} terms={terms} head={head} on={on} onHead={chooseHead} onToggle={toggle} />
      <div className="mt-7 flex flex-wrap items-center justify-center gap-4">
        <button type="button" onClick={submit} style={toneVars("sage")}
          className="inline-flex items-center gap-2 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-4 py-2 text-[14px] font-medium text-[var(--tone)] hover:brightness-95">
          <Check size={15} />
          Pesquisar «{head}»{extra.length > 0 && ` + ${extra.length} ${extra.length === 1 ? "termo" : "termos"}`}
        </button>
        <span className="text-[12px] text-muted">Enter pesquisar · Esc cancelar</span>
        <button type="button" onClick={onCancel} className="text-[12px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
          Cancelar
        </button>
      </div>
    </motion.div>
  );
}
