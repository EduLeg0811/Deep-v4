/** ADR 0003, etapa 4: a porteira de vários conceitos (relação, «cada conceito»). Um bloco por conceito, com o campo
 *  dele nas mesmas 2 camadas semânticas enxutas do termo isolado (Mesmo conceito + Família e derivações): a definição
 *  canônica, a acepção/nuance opcional, os contadores por camada, as pílulas e os diagramas visuais (Órbitas / Anatomia). */
import { ChevronDown, GitFork, List, Loader2, Orbit, Sparkles, X } from "lucide-react";
import { useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { api, type TermField } from "../../lib/api";
import { formLabel } from "../../lib/forms";
import { fmt, fold } from "../../lib/text";
import type { ConceptAnswer } from "../../lib/types";
import { FieldModels } from "../FieldChoice";
import { cx } from "../ui";
import { Group, OutsideGroup } from "./ConceptConfirm";
import { conceptAnswer, conceptGroups, conceptWords } from "./concept";
import { OrbitFigure, PorteiraCancel, type OrbWord } from "./FieldOrbit";
import { PorteiraFamilyMap } from "./PorteiraFamilyMap";

export function ConceptBlock({ term, sources, cache, initialField, defaultOpen = false, onAnswer }: {
  term: string;
  sources: string[];
  cache: boolean;
  initialField?: TermField;
  defaultOpen?: boolean;
  onAnswer: (a: ConceptAnswer | null) => void;
}) {
  const models = useContext(FieldModels);
  const nuanceId = useId();
  const [field, setField] = useState<TermField | null>(initialField ?? null);
  const [acepList, setAcepList] = useState<TermField["acepcoes"] | undefined>(initialField?.acepcoes);
  const [loading, setLoading] = useState(!initialField);
  const [failed, setFailed] = useState(false);
  const [off, setOff] = useState<Set<string> | null>(null);
  const [acep, setAcep] = useState<number | null>(null);
  const [userSense, setUserSense] = useState("");
  const [appliedSense, setAppliedSense] = useState("");
  const [nuanceOpen, setNuanceOpen] = useState(false);
  const [open, setOpen] = useState(defaultOpen);
  const [view, setView] = useState<"list" | "orbits" | "family">("list");
  const [hover, setHover] = useState<string | null>(null);

  const ids = sources.join(",");
  const acepIdx = acep ?? acepList?.estudada ?? 0;
  const selectedAcep = acepList?.lista[acepIdx];
  const acepText = selectedAcep ? `${selectedAcep.rotulo}: ${selectedAcep.descricao}` : "";
  const effectiveSense = [acep !== null ? acepText : "", appliedSense].filter(Boolean).join(" — ") || undefined;

  // um pedido novo do campo começa carregando: ajustado no render, quando a chave muda (não dentro do efeito)
  const skipFetch = Boolean(initialField && !effectiveSense);
  const fetchKey = JSON.stringify([term, ids, cache, models, effectiveSense, skipFetch]);
  const [prevFetchKey, setPrevFetchKey] = useState(fetchKey);
  if (prevFetchKey !== fetchKey) {
    setPrevFetchKey(fetchKey);
    if (!skipFetch) {
      setLoading(true);
      setFailed(false);
    }
  }

  useEffect(() => {
    if (initialField && !effectiveSense) return;
    let live = true;
    api.termField(term, ids ? ids.split(",") : [], cache, true, models, effectiveSense ? { sense: effectiveSense } : undefined)
      .then((r) => {
        if (!live) return;
        setField(r);
        if (r.acepcoes) setAcepList(r.acepcoes);
        setOff(null);
        setLoading(false);
      })
      .catch(() => {
        if (!live) return;
        setFailed(true);
        setLoading(false);
      });
    return () => { live = false; };
  }, [term, ids, cache, models, effectiveSense, initialField]);

  const base = field ? conceptWords(term, field) : null;
  const offNow = off ?? base?.off ?? new Set<string>();
  const finalSense = [acepText, (appliedSense || userSense).trim()].filter(Boolean).join(" — ") || undefined;
  const answer = base ? conceptAnswer(term, base.words, offNow, finalSense) : null;
  const key = JSON.stringify(answer);
  useEffect(() => { onAnswer(answer); }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = (f: string) => setOff(() => {
    const n = new Set(offNow);
    const k = fold(f);
    if (n.has(k)) n.delete(k); else n.add(k);
    return n;
  });

  const g = base ? conceptGroups(base.words, offNow, field?.triage, base.inflections) : null;
  const semanticWords: OrbWord[] = g ? [
    ...g.mesmo.map((w) => ({ ...w, layer: "infl" as const })),
    ...g.vizinho.map((w) => ({ ...w, layer: "fam" as const })),
  ] : [];
  const dirtyNuance = userSense.trim() !== appliedSense;

  return (
    <section className="w-full rounded-2xl border border-line bg-paper px-4 py-3.5 text-left">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className="font-serif text-[1.2rem] font-medium italic">{term}</span>
        {field && (
          <span className="text-[12px] text-muted tabular-nums">
            {fmt(field.docs)} {field.docs === 1 ? "parágrafo" : "parágrafos"}
          </span>
        )}
        {loading && <Loader2 size={13} className="animate-spin text-muted" aria-label="Conferindo o campo" />}
        {g && (
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="ml-auto inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-[12px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
          >
            <span className="inline-flex items-center gap-1.5">
              {g.mesmo.length > 0 && (
                <span className="inline-flex items-center gap-1 font-medium text-ink">
                  <span className="size-2 rounded-full border border-[var(--orb-infl)] bg-[var(--orb-sun-edge)]" aria-hidden />
                  {g.mesmo.length} {g.mesmo.length === 1 ? "equivalente" : "equivalentes"}
                </span>
              )}
              {g.mesmo.length > 0 && g.vizinho.length > 0 && <span className="text-muted">·</span>}
              {g.vizinho.length > 0 && (
                <span className="inline-flex items-center gap-1 text-[var(--orb-fam-ink)]">
                  <span className="size-2 rounded-full bg-[var(--orb-fam)]" aria-hidden />
                  {g.vizinho.length} {g.vizinho.length === 1 ? "derivação" : "derivações"}
                </span>
              )}
              {g.mesmo.length === 0 && g.vizinho.length === 0 && <span className="text-muted">só o termo</span>}
              {g.fora.length > 0 && <span className="text-muted">· {g.fora.length} fora</span>}
            </span>
            <ChevronDown size={13} aria-hidden className={cx("text-muted transition-transform", open && "rotate-180")} />
          </button>
        )}
      </header>

      {field?.definition && (
        <p title={field.definition} className="mt-1.5 line-clamp-2 text-[12px] leading-relaxed text-muted">
          {field.definition}
        </p>
      )}

      {failed && <p className="mt-1.5 text-[12.5px] text-muted">O campo não carregou: a pesquisa confere os sinônimos dele.</p>}

      {acepList && (
        <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[12.5px]">
          <span className="text-muted">Sentido:</span>
          {acepList.lista.map((x, i) => (
            <button key={x.rotulo} type="button" title={x.descricao} onClick={() => setAcep(i)} aria-pressed={i === acepIdx}
              className={cx("rounded-full border px-2.5 py-0.5 transition-colors", i === acepIdx
                ? "border-[var(--tone-clay-bd)] bg-[var(--tone-clay-bg)] font-semibold text-ink" : "border-line text-muted hover:text-ink")}>
              {x.rotulo}
            </button>
          ))}
        </div>
      )}

      {g && !open && (g.mesmo.length + g.vizinho.length > 0) && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          {g.mesmo.slice(0, 6).map((w) => {
            const label = formLabel(w.form);
            const isSigla = w.origin === "alias" || w.origin === "expansion" || (w.origin === "sinonimia" && /^[A-Z0-9]{2,5}$/.test(label));
            return (
              <span
                key={w.form}
                title="Mesmo conceito · busca direta (OU)"
                className="inline-flex items-center gap-1 rounded-full border border-[var(--orb-infl-ring)] bg-surface px-2.5 py-0.5 text-[11.5px] font-medium text-ink"
              >
                <span>{label}</span>
                {isSigla && label.length <= 6 && (
                  <span className="rounded bg-paper px-1 py-px text-[9.5px] font-semibold tracking-wide text-muted uppercase">
                    sigla
                  </span>
                )}
              </span>
            );
          })}
          {g.vizinho.slice(0, Math.max(2, 8 - Math.min(g.mesmo.length, 6))).map((w) => (
            <span
              key={w.form}
              title="Família e derivações · apoio no funil"
              className="inline-flex items-center rounded-full border border-[var(--orb-fam)]/35 bg-[var(--orb-fam-fill)] px-2.5 py-0.5 text-[11.5px] text-[var(--orb-fam-ink)]"
            >
              {formLabel(w.form)}
            </span>
          ))}
          {g.mesmo.length + g.vizinho.length > 8 && (
            <button type="button" onClick={() => setOpen(true)} className="px-1 text-[11.5px] text-muted hover:text-ink">
              +{g.mesmo.length + g.vizinho.length - 8} termos
            </button>
          )}
        </div>
      )}

      {g && open && (
        <div tabIndex={-1} data-porteira-terms className="mt-3.5 flex flex-col gap-3 border-t border-line/70 pt-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            {!nuanceOpen && !appliedSense ? (
              <button
                type="button"
                onClick={() => setNuanceOpen(true)}
                className="inline-flex items-center gap-1.5 text-[12px] text-muted transition-colors hover:text-ink"
              >
                <Sparkles size={12} className="text-clay" aria-hidden />
                <span>Explicar sentido ou nuance <span className="opacity-70">(opcional)</span></span>
              </button>
            ) : <span />}

            {semanticWords.length > 0 && (
              <div role="tablist" aria-label={`Visualização de ${term}`} className="inline-flex rounded-full border border-line bg-surface p-0.5 text-[11px]">
                <button
                  type="button"
                  role="tab"
                  aria-selected={view === "list"}
                  onClick={() => setView("list")}
                  className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 transition-colors",
                    view === "list" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink")}
                >
                  <List size={11} aria-hidden /> Camadas
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={view === "orbits"}
                  onClick={() => setView("orbits")}
                  className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 transition-colors",
                    view === "orbits" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink")}
                >
                  <Orbit size={11} aria-hidden /> Órbitas
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={view === "family"}
                  onClick={() => setView("family")}
                  className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 transition-colors",
                    view === "family" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink")}
                >
                  <GitFork size={11} aria-hidden /> Anatomia e família
                </button>
              </div>
            )}
          </div>

          {(nuanceOpen || !!appliedSense) && (
            <div className="rounded-xl border border-line bg-surface/80 px-3 py-2">
              <div className="mb-1.5 flex items-center justify-between gap-2">
                <label htmlFor={nuanceId} className="flex items-center gap-1.5 text-[11.5px] font-semibold text-ink-soft">
                  <Sparkles size={11} className="text-clay" aria-hidden />
                  Explicação / nuance de «{term}»
                </label>
                <button
                  type="button"
                  onClick={() => {
                    setUserSense("");
                    if (appliedSense) setAppliedSense("");
                    setNuanceOpen(false);
                  }}
                  title="Remover explicação"
                  className="rounded-md p-0.5 text-muted hover:bg-paper hover:text-ink"
                >
                  <X size={12} />
                </button>
              </div>
              <div className="flex gap-2">
                <input
                  id={nuanceId}
                  type="text"
                  value={userSense}
                  maxLength={400}
                  onChange={(e) => setUserSense(e.target.value)}
                  placeholder="Ex.: foco na aplicação evolutiva ou acepção específica…"
                  className="min-w-0 flex-1 rounded-lg border border-line bg-paper px-2.5 py-1 text-[12px] text-ink placeholder:text-muted/70 focus:border-line-strong focus:outline-none"
                />
                {dirtyNuance && (
                  <button
                    type="button"
                    onClick={() => setAppliedSense(userSense.trim())}
                    className="shrink-0 rounded-full bg-ink px-3 py-1 text-[11.5px] font-medium text-paper hover:opacity-90"
                  >
                    Refinar
                  </button>
                )}
              </div>
            </div>
          )}

          {view === "orbits" && semanticWords.length > 0 && (
            <div className="mx-auto w-full max-w-[480px]">
              <OrbitFigure
                term={term}
                words={semanticWords}
                step="amplo"
                off={offNow}
                onToggle={toggle}
                loading={loading}
                loadingSyn={false}
                semanticTwoRings
                hover={hover}
                onHover={setHover}
              />
            </div>
          )}

          {view === "family" && semanticWords.length > 0 && (
            <PorteiraFamilyMap
              term={term}
              root={field?.radical?.rootDisplay}
              words={semanticWords}
              step="amplo"
              off={offNow}
              onToggle={toggle}
              loading={loading}
              hover={hover}
              onHover={setHover}
            />
          )}

          <Group
            layer="infl"
            title="Mesmo conceito — siglas e sinônimos"
            subtitle="busca direta (OU)"
            words={g.mesmo}
            onToggle={toggle}
            hover={hover}
            onHover={setHover}
          />
          <Group
            layer="fam"
            title="Família e derivações"
            subtitle="apoio no funil"
            words={g.vizinho}
            onToggle={toggle}
            hover={hover}
            onHover={setHover}
          />
          <OutsideGroup words={g.fora} onToggle={toggle} hover={hover} onHover={setHover} />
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
    <div className="flex w-full max-w-4xl flex-col items-center gap-3">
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
