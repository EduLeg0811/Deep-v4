/** Porteira do termo isolado. O Thesaurus aparece enquanto a acepção e a ampliação são conferidas. */
import { motion } from "motion/react";
import { GitFork, Orbit, Sparkles, X } from "lucide-react";
import { createContext, useContext, useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { api, type TermField } from "../lib/api";
import { fold } from "../lib/text";
import type { ConceptAnswer } from "../lib/types";
import { cx } from "./ui";
import { fieldTotals, isNoisy, OrbitFigure, PorteiraCancel, type Layer, type OrbWord, type Step } from "./porteira/FieldOrbit";
import { PorteiraFamilyMap } from "./porteira/PorteiraFamilyMap";
import { ConceptConfirm } from "./porteira/ConceptConfirm";
import { conceptGroups, triageOff, type Triage } from "./porteira/concept";

/** Formas da Família que o funil lê como apoio (o mesmo teto do backend, `FAMILY_MAX`). */
const FAMILY_MAX = 12;

/** `familyForms` (1.4.149): a Família que a tela mostrou, da mais frequente à menos; com a ideia, o funil a lê como
 *  apoio. `head`: quando o usuário promoveu outro termo-cabeça da família. */
export interface FieldAnswer { scope: "campo" | "literal"; fieldForms?: string[]; fieldOff?: string[]; familyForms?: string[];
  /** A acepção confirmada (descrição) e as outras (rótulos), quando o termo tem mais de uma no corpus. */
  acepcao?: string; acepcaoOutras?: string[]; head?: string;
  /** Explicação/nuance opcional informada pelo pesquisador na porteira. */
  userSense?: string;
  /** 1.5.037: vários conceitos (relação, «cada conceito»): o campo de cada um, confirmado na porteira. */
  concepts?: ConceptAnswer[] }

/** 1.5.000: a origem da palavra da família pelo radical, pelo sentido conferido no corpus. */
export function radicalOrigin(sense?: string): string {
  return sense === "same" ? "radical" : sense === "other" ? "radical-outro" : "radical-incerto";
}

/** A dica e as flexões da palavra pelo radical: o trecho da conferência, quando o sentido é outro. */
export function radicalExtra(x: { sense?: string; snippet?: string; variants?: string[] }, root: string): Partial<OrbWord> {
  const by = root ? `pelo radical ${root}-` : "pelo radical";
  const note = x.sense === "same" ? by
    : x.sense === "other" ? `${by}, com outro sentido no corpus${x.snippet ? `: «${x.snippet}»` : ""}`
    : `${by}, sentido não conferido`;
  return { note, ...(x.variants?.length ? { variants: x.variants } : {}) };
}

/** As palavras com as flexões que vão junto à busca (decantada → decantada, decantados). */
export function withVariants(ws: OrbWord[]): { form: string; docs?: number }[] {
  return ws.flatMap((w) => [w, ...(w.variants ?? []).map((v) => ({ form: v, docs: w.docs }))]);
}

/** 1.5.025: empacota os lemas da Família (até `max`) antes das flexões de radical, para uma flexão não expulsar outro
 *  lema no teto `FAMILY_MAX = 12` do backend; com menos de 12 lemas, as flexões completam as vagas restantes. */
export function packFamilyForms(famOn: OrbWord[], max = FAMILY_MAX): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  const push = (f: string) => {
    const k = fold(f);
    if (!f.trim() || seen.has(k)) return;
    seen.add(k);
    out.push(f);
  };
  const top = [...famOn].sort((a, b) => (b.docs ?? 0) - (a.docs ?? 0)).slice(0, max);
  top.forEach((w) => push(w.form));
  top.forEach((w) => (w.variants ?? []).forEach(push));
  return out.slice(0, Math.max(40, max * 2));
}

/** A nota do anel da Família: o radical e o teto do funil. */
export function famNote(on: number, root: string, max = FAMILY_MAX): Partial<Record<Layer, string>> | undefined {
  const bits = [root ? `radical ${root}-` : "", on > max ? `o funil lê as ${max} mais frequentes` : ""].filter(Boolean);
  return bits.length ? { fam: bits.join(" · ") } : undefined;
}

/** Formas únicas (sem acento), da mais frequente à menos. */
export function byDocs(xs: { form: string; docs?: number | null }[], off: Set<string>): string[] {
  const seen = new Set<string>();
  return [...xs].sort((a, b) => (b.docs ?? 0) - (a.docs ?? 0)).map((x) => x.form)
    .filter((f) => { const k = fold(f); if (off.has(k) || seen.has(k)) return false; seen.add(k); return true; });
}

export interface RingCandidate {
  form: string;
  docs?: number | null;
  origin: string;
  note?: string;
  variants?: string[];
  isHead?: boolean;
}

/** Deduplica candidatas na ordem de prioridade das fontes (`seen` global + ordem de entrada) e ordena por docs desc. */
export function mergeRingItems<T extends RingCandidate>(xs: T[], seen: Set<string>): T[] {
  const localSeen = new Set<string>();
  const uniq = xs.filter((x) => {
    const k = fold(x.form);
    if (!x.form.trim() || seen.has(k) || localSeen.has(k)) return false;
    localSeen.add(k);
    return true;
  });
  return uniq.sort((a, b) => (b.docs ?? 0) - (a.docs ?? 0));
}

/** O campo de um termo na porteira: o Thesaurus chega logo; os sinônimos da IA (até ~30 s), depois. `extras`: formas do
 *  glossário com o termo dentro («Recin grupal»), na Família. Sai com as palavras de cada anel, o que está fora da busca e a resposta pronta. */
/** O modelo e o esforço dos sinônimos da IA (Ajustes › Modelos e esforços › Sinônimos do conceito), dados pelo App. */
export const FieldModels = createContext<Record<string, string>>({});

/** Largura e tipografia da tela da Porteira, sincronizadas com o ViewToolbar do canto superior direito. */
export const PorteiraDisplay = createContext<{ widthClass: string; fontScale: number; lineHeight: number; paraSpacing: number }>({
  widthClass: "max-w-6xl",
  fontScale: 1,
  lineHeight: 1.7,
  paraSpacing: 1,
});

function useOrbit(term: string, sources: string[], cache: boolean, extras: string[] = [], familyMax = FAMILY_MAX) {
  const models = useContext(FieldModels);
  const key = sources.join(",");
  const [thes, setThes] = useState<TermField | null>(null);
  const [syn, setSyn] = useState<TermField["synonyms"] | null>(null);
  const [acep, setAcep] = useState<TermField["acepcoes"] | null>(null);
  const [acepPick, setAcepPick] = useState<number | null>(null);
  // 1.5.000: a família pelo radical (vem com a chamada da IA, com o sentido conferido)
  const [rad, setRad] = useState<{ forms: TermField["forms"]; root: string } | null>(null);
  const [definition, setDefinition] = useState<string>("");
  const [aiError, setAiError] = useState<string | null>(null);
  const [aiTry, setAiTry] = useState(0);
  // fora da busca: o que foi tirado (1.4.161: os sinônimos começam dentro, mas só o passo «campo ampliado» os lê)
  const [triageExcluded, setTriageExcluded] = useState<Set<string>>(() => new Set());
  const [overrides, setOverrides] = useState<Map<string, boolean>>(() => new Map());
  // 1.5.035 (ADR 0003): a triagem dos candidatos, que vem com a chamada da IA
  const [tri, setTri] = useState<Triage | null>(null);
  // explicação/nuance opcional digitada pelo usuário na porteira
  const [userSense, setUserSense] = useState("");
  const [appliedUserSense, setAppliedUserSense] = useState("");

  useEffect(() => {
    if (thes) return;
    let live = true;
    const ids = key ? key.split(",") : [];
    api.termField(term, ids, cache, false)
      .then((r) => live && setThes(r))
      .catch(() => live && setThes({ term, docs: 0, forms: [], synonyms: [] }));
    return () => { live = false; };
  }, [term, key, cache, thes]);

  const acepIdx = acepPick ?? acep?.estudada ?? 0;
  const selected = acep?.lista[acepIdx];
  const acepSense = selected ? `${selected.rotulo}: ${selected.descricao}` : "";
  const sense = [acepSense, appliedUserSense].filter(Boolean).join(" — ") || undefined;
  useEffect(() => {
    if (syn || aiError || (acep && !sense)) return;
    let live = true;
    const ids = key ? key.split(",") : [];
    api.termField(term, ids, cache, true, models, { chooseSense: true, sense }).then((r) => {
        if (!live) return;
        if (r.definition) setDefinition(r.definition);
        if (r.acepcoes) {
          setAcep(r.acepcoes);
          return;
        }
        setSyn(r.synonyms);
        setAiError(r.aiError ?? null);
        const forms = r.forms.filter((x) => x.layer === "radical");
        setRad({ forms, root: r.radical?.rootDisplay ?? "" });
        setTri(r.triage ?? null);
        // com a triagem (1.5.035), começa fora só o que ela pôs «fora» (o incerto vai como apoio: o funil ainda filtra
        // o trecho); sem ela, o de outro sentido ou não conferido, como antes
        const outside = r.triage ? triageOff(r.triage)
          : forms.filter((x) => x.sense !== "same").map((x) => fold(x.form));
        setTriageExcluded(new Set(outside));
      }).catch(() => {
        if (!live) return;
        setSyn([]);
        setRad((prev) => prev ?? { forms: [], root: "" });
        setAiError("Sem sugestões da IA agora. Usando as formas disponíveis no corpus.");
      });
    return () => { live = false; };
  }, [term, key, cache, models, aiTry, syn, aiError, acep, sense, appliedUserSense]);

  const retryAi = () => { setAiError(null); setSyn(null); setAiTry((n) => n + 1); };
  const pickSense = (i: number) => {
    if (i === acepIdx) return;
    setAcepPick(i);
    setSyn(null);
    setAiError(null);
    setRad(null);
    setTri(null);
    setTriageExcluded(new Set());
  };
  const applyUserSense = (nextText: string) => {
    const cleaned = nextText.trim();
    if (cleaned === appliedUserSense) return;
    setUserSense(cleaned);
    setAppliedUserSense(cleaned);
    setSyn(null);
    setAiError(null);
    setRad(null);
    setTri(null);
    setTriageExcluded(new Set());
    setOverrides(new Map());
  };

  // cada forma num anel só (o de dentro vence) e nunca o próprio termo
  const seen = new Set([fold(term)]);
  const words: OrbWord[] = [];
  const headSet = new Set([...(thes?.forms ?? []), ...(rad?.forms ?? [])].filter((x) => x.isHead).map((x) => fold(x.form)));
  const add = (layer: Layer, form: string, docs: number | null | undefined, origin: string, extra: Partial<OrbWord> = {}) => {
    const k = fold(form);
    if (!form.trim() || seen.has(k)) return;
    seen.add(k);
    words.push({ form, docs: docs ?? undefined, layer, origin, ...extra, ...(headSet.has(k) ? { isHead: true } : {}) });
  };
  const forms = thes?.forms ?? [];
  const ring = (layer: Layer, xs: RingCandidate[]) => {
    mergeRingItems(xs, seen).forEach((x) =>
      add(layer, x.form, x.docs, x.origin, {
        ...(x.note ? { note: x.note } : {}),
        ...(x.variants?.length ? { variants: x.variants } : {}),
        ...(x.isHead ? { isHead: true } : {}),
      }),
    );
  };
  const radFam = (rad?.forms ?? []).map((x) => ({
    form: x.form,
    docs: x.docs,
    origin: radicalOrigin(x.sense),
    ...(x.isHead ? { isHead: true } : {}),
    ...radicalExtra(x, rad?.root ?? ""),
  }));
  ring("infl", [...forms.filter((x) => x.layer === "nucleo")]);
  ring("fam", [...forms.filter((x) => x.layer === "familia"), ...extras.map((x) => ({ form: x, docs: null, origin: "glossary" })), ...radFam]);
  ring("syn", [...forms.filter((x) => x.layer === "vizinhanca"), ...(syn ?? []).map((x) => ({ ...x, origin: x.origin ?? "ia" }))]);

  const inflections = new Set(forms.filter((x) => x.layer === "nucleo" && x.inflection).map((x) => fold(x.form)));
  const autoCut = new Set(thes ? words.filter((w) => w.layer !== "infl" && isNoisy(w.docs, thes.docs))
    .map((w) => fold(w.form)) : []);
  const off = new Set([...triageExcluded, ...autoCut]);
  for (const [k, excluded] of overrides) {
    if (excluded) off.add(k); else off.delete(k);
  }
  for (const key of inflections) off.delete(key);
  const toggle = (f: string) => {
    const k = fold(f);
    if (!inflections.has(k)) setOverrides((s) => new Map(s).set(k, !off.has(k)));
  };
  const isOn = (w: OrbWord) => !off.has(fold(w.form));
  const famOn = words.filter((w) => w.layer === "fam" && isOn(w));
  // a acepção: a proposta da IA até a pessoa escolher outra; e a explicação/nuance do usuário (se digitada)
  const acepAnswer = acep && acepSense ? { acepcao: acepSense,
    acepcaoOutras: acep.lista.filter((_, i) => i !== acepIdx).map((x) => x.rotulo) } : {};
  const finalUserSense = (appliedUserSense || userSense).trim();
  const userSenseAnswer = finalUserSense ? { userSense: finalUserSense } : {};
  const answer = (step: Step): FieldAnswer => ({ ...answerOf(step), ...acepAnswer, ...userSenseAnswer });
  const answerOf = (step: Step): FieldAnswer => {
    const out = (w: OrbWord) => !isOn(w);
    const fieldOff = words.filter(out).map((w) => w.form).slice(0, 120);
    if (step === "literal") return { scope: "literal", fieldOff };
    // os sinônimos postos aqui (os da IA, do corpus e do glossário); a lista vai sempre, mesmo vazia: assim a
    // pesquisa não pede outros à IA
    const chosen = words.filter((w) => w.layer === "syn" && isOn(w) && w.origin !== "synonym").map((w) => w.form).slice(0, 30);
    return { scope: "campo", fieldOff, fieldForms: chosen,
      ...(thes ? { familyForms: packFamilyForms(famOn, familyMax) } : {}) };
  };
  return { thes, syn, aiError, retryAi, words, off, toggle, answer, acep, acepIdx, pickSense, tri, inflections, autoCut,
    root: rad?.root ?? "", definition, userSense, setUserSense, appliedUserSense, applyUserSense };
}

export function OrbitChoice({ term, sources, cache, extras, onAnswer, above, familyMax = FAMILY_MAX }: {
  term: string;
  sources: string[];
  cache: boolean;
  extras?: string[];
  onAnswer: (a: FieldAnswer, head: string) => void;
  above?: ReactNode;
  familyMax?: number;
}) {
  const [step, setStep] = useState<Step>("amplo");
  const [hover, setHover] = useState<string | null>(null);
  const [nuanceOpen, setNuanceOpen] = useState(false);
  const [diagram, setDiagram] = useState<"orbits" | "family">("orbits");
  const senseId = useId();
  const nuanceId = useId();
  const f = useOrbit(term, sources, cache, extras, familyMax);
  const checking = f.syn === null && !f.aiError;
  const { mesmo, vizinho, fora } = conceptGroups(f.words, f.off, f.tri, f.inflections, f.autoCut);
  const automatic = f.words.filter((w) => f.inflections.has(fold(w.form)));
  const active = f.words.filter((w) => !f.inflections.has(fold(w.form)) && !f.off.has(fold(w.form)));
  // 2 camadas semânticas enxutas para os gráficos: Anel 1 (infl) = Mesmo Conceito (siglas + sinônimos), Anel 2 (fam) = Família/Derivações
  const semanticWords: OrbWord[] = [
    ...mesmo.map((w) => ({ ...w, layer: "infl" as const })),
    ...vizinho.map((w) => ({ ...w, layer: "fam" as const })),
  ];
  const dirtyNuance = f.userSense.trim() !== f.appliedUserSense;
  const sense = (
    <div className="space-y-3">
      {f.acep && (
        <fieldset className="min-w-0 border-y border-line py-3">
          <legend className="pr-2 text-[12px] font-semibold text-ink-soft">Sentido estudado</legend>
          <div className="flex flex-wrap gap-1.5">
            {f.acep.lista.map(({ rotulo, descricao }, i) => (
              <label key={rotulo} className={cx("cursor-pointer rounded-full border px-3 py-1.5 text-[13px] focus-within:outline-2 focus-within:outline-ink",
                i === f.acepIdx ? "border-[var(--tone-clay-bd)] bg-[var(--tone-clay-bg)] font-semibold text-ink" : "border-line text-muted hover:text-ink")}>
                <input className="sr-only" type="radio" name={senseId} checked={i === f.acepIdx}
                  onChange={() => f.pickSense(i)} aria-describedby={i === f.acepIdx ? senseId : undefined} title={descricao} />
                {rotulo}
              </label>
            ))}
          </div>
          <p id={senseId} className="mt-2 text-[12px] leading-snug text-muted">{f.acep.lista[f.acepIdx]?.descricao}</p>
        </fieldset>
      )}
      <div className="rounded-xl border border-line bg-surface/80 px-3 py-2.5">
        {!nuanceOpen && !f.appliedUserSense ? (
          <button
            type="button"
            onClick={() => setNuanceOpen(true)}
            className="flex w-full items-center gap-2 text-left text-[12.5px] text-muted transition-colors hover:text-ink"
          >
            <Sparkles size={13} className="shrink-0 text-clay" aria-hidden />
            <span>Explicar sentido ou nuance no corpus <span className="opacity-70">(opcional)</span></span>
          </button>
        ) : (
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor={nuanceId} className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-soft">
                <Sparkles size={12} className="text-clay" aria-hidden />
                Explicação / nuance do termo
              </label>
              <button
                type="button"
                onClick={() => {
                  f.setUserSense("");
                  if (f.appliedUserSense) f.applyUserSense("");
                  setNuanceOpen(false);
                }}
                title="Remover explicação"
                className="rounded-md p-0.5 text-muted hover:bg-paper hover:text-ink"
              >
                <X size={13} />
              </button>
            </div>
            <textarea
              id={nuanceId}
              rows={2}
              maxLength={600}
              value={f.userSense}
              onChange={(e) => f.setUserSense(e.target.value)}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                  e.preventDefault();
                  f.applyUserSense(f.userSense);
                }
              }}
              placeholder="Ex.: sentido técnico na Conscienciologia, abordagem específica ou como diferenciar de conceitos vizinhos…"
              className="w-full resize-none rounded-lg border border-line bg-paper px-2.5 py-2 text-[12.5px] leading-relaxed text-ink outline-none placeholder:text-muted/65 focus:border-clay/45"
            />
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
              <span>
                {f.appliedUserSense && !dirtyNuance
                  ? "Aplicada · filtrando órbitas e orientando a busca semântica"
                  : "Refina sinônimos, triagem e busca semântica (Ctrl+Enter)"}
              </span>
              <button
                type="button"
                disabled={!dirtyNuance || checking}
                onClick={() => f.applyUserSense(f.userSense)}
                className={cx(
                  "rounded-lg px-2.5 py-1 text-[11.5px] font-medium transition-colors",
                  dirtyNuance && !checking
                    ? "bg-clay text-white hover:brightness-105"
                    : "border border-line bg-paper text-muted opacity-50",
                )}
              >
                {f.appliedUserSense && !f.userSense.trim() ? "Limpar filtro" : "Aplicar à Porteira"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
  return (
    <ConceptConfirm term={term} termDocs={f.thes?.docs} definition={f.definition} step={step} onStep={setStep}
      words={active} semanticGroups={{ mesmo, vizinho }} automatic={automatic} outside={fora} onToggle={f.toggle}
      onConfirm={() => onAnswer(f.answer(step), term)}
      loading={!f.thes} checking={checking}
      pendingText={f.appliedUserSense ? "Refinando órbitas com a sua explicação…" : f.acep ? "Buscando sinônimos e equivalentes no corpus…" : "Identificando os sentidos no corpus…"}
      aiError={f.aiError} onRetryAi={f.retryAi} above={above} sense={sense} familyMax={familyMax}
      hover={hover} onHover={setHover} total={fieldTotals(f.words, f.off, f.thes?.docs, step, familyMax)}
      figure={
        <div className="flex h-full w-full flex-col items-center justify-center gap-3">
          <div role="tablist" aria-label="Visualização do campo" className="inline-flex shrink-0 rounded-full border border-line bg-surface p-0.5 text-[11.5px]">
            <button
              type="button"
              role="tab"
              aria-selected={diagram === "orbits"}
              onClick={() => setDiagram("orbits")}
              className={cx(
                "inline-flex items-center gap-1.5 rounded-full px-3 py-1 transition-colors",
                diagram === "orbits" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink",
              )}
            >
              <Orbit size={12} aria-hidden /> Órbitas
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={diagram === "family"}
              onClick={() => setDiagram("family")}
              className={cx(
                "inline-flex items-center gap-1.5 rounded-full px-3 py-1 transition-colors",
                diagram === "family" ? "bg-ink font-medium text-paper" : "text-muted hover:text-ink",
              )}
            >
              <GitFork size={12} aria-hidden /> Anatomia e família
            </button>
          </div>
          {diagram === "orbits" ? (
            <OrbitFigure term={term} words={semanticWords} step={step} off={f.off} onToggle={f.toggle}
              loading={!f.thes} loadingSyn={checking && (!!f.acep || !!f.appliedUserSense)} famCap={familyMax}
              semanticTwoRings hover={hover} onHover={setHover}
              className="w-full max-w-full max-h-[calc(100dvh-16.5rem)] object-contain lg:w-[50vw]" />
          ) : (
            <PorteiraFamilyMap term={term} root={f.root} words={semanticWords} step={step} off={f.off} onToggle={f.toggle}
              loading={!f.thes} loadingSyn={checking && (!!f.acep || !!f.appliedUserSense)}
              hover={hover} onHover={setHover}
              svgClassName="max-h-[calc(100dvh-18rem)] w-full" />
          )}
        </div>
      } />
  );
}

/** A moldura da porteira: a pergunta no alto, Esc cancela; o «Cancelar» fica na barra de ação das órbitas. */
export function PorteiraShell({ heading, label, onCancel, children }: { heading: string; label: string; onCancel: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const display = useContext(PorteiraDisplay);
  useEffect(() => ref.current?.focus(), []);
  const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); onCancel(); } };
  return (
    <motion.div ref={ref} tabIndex={-1} onKeyDown={onKey} role="dialog" aria-label={label}
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}
      style={{
        zoom: display.fontScale,
        ["--prose-lh" as string]: display.lineHeight,
        ["--prose-pgap" as string]: display.paraSpacing,
      }}
      className={cx("mx-auto flex min-h-full w-full flex-col items-center px-4 pt-12 pb-3 outline-none transition-[max-width] duration-300 sm:px-8 sm:pb-4", display.widthClass)}>
      <h1 className="mb-4 shrink-0 text-center font-serif text-[1.75rem] leading-tight font-medium tracking-tight sm:mb-5 sm:text-[2rem]">{heading}</h1>
      <PorteiraCancel.Provider value={onCancel}>{children}</PorteiraCancel.Provider>
    </motion.div>
  );
}

export function FieldChoice({ term, sources, cache, familyMax, above, onPick, onCancel }: {
  term: string;
  sources: string[];
  cache: boolean;
  familyMax?: number;
  above?: ReactNode;
  onPick: (a: FieldAnswer) => void;
  onCancel: () => void;
}) {
  return (
    <PorteiraShell heading="O que vamos estudar?" label="Escolher o que a pesquisa estuda" onCancel={onCancel}>
      <OrbitChoice term={term} sources={sources} cache={cache} familyMax={familyMax} above={above}
        onAnswer={(a, h) => onPick(fold(h) !== fold(term) ? { ...a, head: h } : a)} />
    </PorteiraShell>
  );
}
