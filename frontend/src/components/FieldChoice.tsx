/** Porteira, «o que vamos estudar?» (ADR 0003): o termo isolado abre na tela de uma página (`porteira/ConceptConfirm`,
 *  1.5.036), que lê a triagem dos candidatos — a ideia ou só o termo, e os termos de busca agrupados em o mesmo conceito
 *  e conceitos vizinhos, cada um removível. 1.5.040: a figura das órbitas fica ao lado do resumo, com o mesmo estado e
 *  o realce ligado; as listas completas (porteira/FieldOrbit) abrem no canto dela: três anéis em volta do termo-cabeça — as flexões e variantes (o núcleo, somado por OU), a Família Léxica
 *  (prefixados, sufixados e compostos; apoio no funil) e o Campo Semântico (sinônimos de outros radicais; apoio). Cada
 *  palavra, ou o anel inteiro, entra ou sai da busca. 1.5.038: sem a porteira em Auto e sem os três passos. */
import { Search } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { createContext, useContext, useEffect, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import { api, type TermField } from "../lib/api";
import { fold } from "../lib/text";
import type { ConceptAnswer } from "../lib/types";
import { fieldTotals, isNoisy, OrbitFigure, PorteiraCancel, type Layer, type OrbWord, type Step } from "./porteira/FieldOrbit";
import { ConceptConfirm } from "./porteira/ConceptConfirm";
import { conceptGroups, triageOff, type Triage } from "./porteira/concept";

/** Formas da Família que o funil lê como apoio (o mesmo teto do backend, `FAMILY_MAX`). */
const FAMILY_MAX = 12;

/** `familyForms` (1.4.149): a Família que a tela mostrou, da mais frequente à menos; com a ideia, o funil a lê como
 *  apoio. `head`: quando o usuário promoveu outro termo-cabeça da família. */
export interface FieldAnswer { scope: "campo" | "literal"; fieldForms?: string[]; fieldOff?: string[]; familyForms?: string[];
  /** A acepção confirmada (descrição) e as outras (rótulos), quando o termo tem mais de uma no corpus. */
  acepcao?: string; acepcaoOutras?: string[]; head?: string;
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

interface OrbitSnapshot {
  thes: TermField | null;
  syn: TermField["synonyms"] | null;
  acep: TermField["acepcoes"] | null;
  acepPick: number | null;
  rad: { forms: TermField["forms"]; root: string } | null;
  aiError: string | null;
  offSet: Set<string>;
  overrides: Map<string, boolean>;
  autoCut: Set<string>;
  tri: Triage | null;
}

function useOrbit(term: string, sources: string[], cache: boolean, extras: string[] = [],
  store?: RefObject<Map<string, OrbitSnapshot>>, familyMax = FAMILY_MAX) {
  const models = useContext(FieldModels);
  const key = sources.join(",");
  const cacheKey = `${fold(term)}|${key}`;
  const [initSnap] = useState(() => store?.current.get(cacheKey));
  const [thes, setThes] = useState<TermField | null>(() => initSnap?.thes ?? null);
  const [syn, setSyn] = useState<TermField["synonyms"] | null>(() => initSnap?.syn ?? null);
  const [acep, setAcep] = useState<TermField["acepcoes"] | null>(() => initSnap?.acep ?? null);
  const [acepPick, setAcepPick] = useState<number | null>(() => initSnap?.acepPick ?? null);
  // 1.5.000: a família pelo radical (vem com a chamada da IA, com o sentido conferido)
  const [rad, setRad] = useState<{ forms: TermField["forms"]; root: string } | null>(() => initSnap?.rad ?? null);
  const [aiError, setAiError] = useState<string | null>(() => initSnap?.aiError ?? null);
  const [aiTry, setAiTry] = useState(0);
  // fora da busca: o que foi tirado (1.4.161: os sinônimos começam dentro, mas só o passo «campo ampliado» os lê)
  const [offSet, setOffSet] = useState<Set<string>>(() => initSnap?.offSet ?? new Set());
  const [overrides, setOverrides] = useState<Map<string, boolean>>(() => initSnap?.overrides ?? new Map());
  // as formas que o corte automático do ruído já tirou da busca (uma vez cada: a pessoa pode devolvê-las)
  const [autoCut, setAutoCut] = useState<Set<string>>(() => (initSnap?.autoCut ? new Set(initSnap.autoCut) : new Set()));
  // 1.5.035 (ADR 0003): a triagem dos candidatos, que vem com a chamada da IA
  const [tri, setTri] = useState<Triage | null>(() => initSnap?.tri ?? null);

  useEffect(() => {
    store?.current.set(cacheKey, { thes, syn, acep, acepPick, rad, aiError, offSet, overrides, autoCut, tri });
  }, [store, cacheKey, thes, syn, acep, acepPick, rad, aiError, offSet, overrides, autoCut, tri]);

  useEffect(() => {
    if (thes) return;
    let live = true;
    const ids = key ? key.split(",") : [];
    api.termField(term, ids, cache, false)
      .then((r) => live && setThes(r))
      .catch(() => live && setThes({ term, docs: 0, forms: [], synonyms: [] }));
    return () => { live = false; };
  }, [term, key, cache, thes]);

  const selected = acepPick == null ? undefined : acep?.lista[acepPick];
  const sense = selected ? `${selected.rotulo}: ${selected.descricao}` : undefined;
  useEffect(() => {
    if (syn || aiError || (acep && !sense)) return;
    let live = true;
    const ids = key ? key.split(",") : [];
    api.termField(term, ids, cache, true, models, { chooseSense: true, sense }).then((r) => {
        if (!live) return;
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
        if (outside.length) setOffSet((s) => new Set([...s, ...outside.filter((k) => !overrides.has(k))]));
      }).catch(() => {
        if (!live) return;
        setSyn([]);
        setRad((prev) => prev ?? { forms: [], root: "" });
        setAiError("Ampliação por IA indisponível; exibindo apenas o Thesaurus local.");
      });
    return () => { live = false; };
  }, [term, key, cache, models, aiTry, syn, aiError, acep, sense, overrides]);

  const retryAi = () => { setAiError(null); setSyn(null); setAiTry((n) => n + 1); };
  const pickSense = (i: number) => {
    if (i === acepPick) return;
    setAcepPick(i);
    setSyn(null);
    setAiError(null);
    setRad(null);
    setTri(null);
    setAutoCut(new Set());
    setOffSet(new Set([...overrides].filter(([, isOff]) => isOff).map(([k]) => k)));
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

  // Formas detectadas como possível ruído já iniciam cortadas da busca (uma vez por forma; o usuário pode habilitar)
  const noisyPending = thes
    ? words.filter((w) => w.layer !== "infl" && !autoCut.has(fold(w.form)) && !overrides.has(fold(w.form)) && isNoisy(w.docs, thes.docs))
        .map((w) => fold(w.form))
    : [];
  if (noisyPending.length) {
    // 1.5.030: na própria renderização (antes: ref lido na renderização e setState num effect, 1 render a mais)
    setAutoCut((s) => new Set([...s, ...noisyPending]));
    setOffSet((s) => new Set([...s, ...noisyPending]));
  }

  const off = offSet;
  const setExcluded = (keys: string[], isOff: boolean) => {
    setOverrides((s) => new Map([...s, ...keys.map((k) => [k, isOff] as const)]));
    setOffSet((s) => {
      const next = new Set(s);
      keys.forEach((k) => isOff ? next.add(k) : next.delete(k));
      return next;
    });
  };
  const toggle = (f: string) => setExcluded([fold(f)], !off.has(fold(f)));
  // o anel inteiro: todo na busca → sai todo; senão, entra todo
  const toggleRing = (l: Layer) => {
    const ks = words.filter((w) => w.layer === l).map((w) => fold(w.form));
    const allOn = ks.every((k) => !off.has(k));
    setExcluded(ks, allOn);
  };
  const isOn = (w: OrbWord) => !off.has(fold(w.form));
  const famOn = words.filter((w) => w.layer === "fam" && isOn(w));
  // a acepção: a proposta da IA até a pessoa escolher outra
  const acepIdx = acepPick ?? acep?.estudada ?? 0;
  const acepAnswer = acep && sense ? { acepcao: sense,
    acepcaoOutras: acep.lista.filter((_, i) => i !== acepIdx).map((x) => x.rotulo) } : {};
  const answer = (step: Step): FieldAnswer => ({ ...answerOf(step), ...acepAnswer });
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
  // as formas do núcleo que são só flexões do termo (a tela da ideia não as mostra)
  const inflections = new Set(forms.filter((x) => x.layer === "nucleo" && x.inflection).map((x) => fold(x.form)));
  return { thes, syn, aiError, retryAi, words, off, toggle, toggleRing, answer, acep, acepIdx, acepPick, pickSense,
    root: rad?.root ?? "", tri, inflections, autoCut };
}

/** O termo literal ou a ideia dele (1.5.038, ADR 0003): a tela de resumo, que lê a triagem; as órbitas ficam em «ver o
 *  campo», com o mesmo estado. Focar um termo da família como principal troca o termo do centro (e «Você digitou»
 *  volta). */
export function OrbitChoice({ term, sources, cache, extras, onAnswer, above, familyMax = FAMILY_MAX }: {
  term: string;
  sources: string[];
  cache: boolean;
  extras?: string[];
  onAnswer: (a: FieldAnswer, head: string) => void;
  above?: ReactNode;
  familyMax?: number;
}) {
  const [head, setHead] = useState(term);
  const [step, setStep] = useState<Step>("amplo");
  const store = useRef(new Map<string, OrbitSnapshot>());
  const focusHead = (next: string) => { setHead(next); setStep("amplo"); };
  const choose = fold(head) !== fold(term) && (
    <p className="mb-5 text-center text-[13.5px] text-muted">
      Você digitou{" "}
      <button type="button" onClick={() => focusHead(term)}
        className="font-serif text-[15px] text-ink italic underline decoration-[var(--line-strong)] underline-offset-4 hover:decoration-ink">{term}</button>
    </p>
  );
  return (
    <Orbit key={head} term={head} sources={sources} cache={cache} extras={extras} store={store}
      step={step} onStep={setStep} onFocusHead={focusHead} familyMax={familyMax} onAnswer={(a) => onAnswer(a, head)} above={<>{above}{choose}</>} />
  );
}

function Orbit({ term, sources, cache, extras, store, step, onStep, onFocusHead, familyMax = FAMILY_MAX, onAnswer, above }: {
  term: string; sources: string[]; cache: boolean; extras?: string[];
  store: RefObject<Map<string, OrbitSnapshot>>;
  step: Step; onStep: (s: Step) => void; onFocusHead?: (f: string) => void; familyMax?: number; onAnswer: (a: FieldAnswer) => void; above?: ReactNode;
}) {
  const f = useOrbit(term, sources, cache, extras, store, familyMax);
  const cancel = useContext(PorteiraCancel);
  const reduceMotion = useReducedMotion();
  const [hover, setHover] = useState<string | null>(null);
  const [editingSense, setEditingSense] = useState(false);
  const [draftSense, setDraftSense] = useState<number | null>(null);
  if (f.acep && (f.acepPick == null || editingSense)) {
    const draft = draftSense ?? f.acepIdx;
    return (
      <form className="w-full max-w-lg" onSubmit={(event) => {
        event.preventDefault();
        f.pickSense(draft);
        setEditingSense(false);
        setDraftSense(null);
      }}>
        {above}
        <fieldset>
          <legend className="mb-3 text-lg font-medium text-ink">Em que sentido você quer estudar «{term}»?</legend>
          <div className="divide-y divide-line border-y border-line">
            {f.acep.lista.map(({ rotulo, descricao }, i) => (
              <label key={rotulo} className="flex cursor-pointer items-start gap-3 px-2 py-3 hover:bg-surface">
                <input type="radio" name="study-sense" checked={draft === i} onChange={() => setDraftSense(i)}
                  className="mt-1 shrink-0 accent-current" />
                <span>
                  <span className="block font-medium text-ink">{rotulo}</span>
                  <span className="block text-[13px] leading-snug text-muted">{descricao}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="mt-4 flex flex-wrap items-center justify-end gap-3">
          {editingSense && (
            <button type="button" onClick={() => { setEditingSense(false); setDraftSense(null); }}
              className="text-[13px] text-muted underline-offset-2 hover:underline">Voltar à revisão</button>
          )}
          {!editingSense && cancel && <button type="button" onClick={cancel}
            className="text-[13px] text-muted underline-offset-2 hover:underline">Cancelar</button>}
          <button type="submit" className="rounded-full bg-ink px-5 py-2 text-[13px] font-medium text-paper">
            Revisar termos da busca
          </button>
        </div>
      </form>
    );
  }

  if (!f.syn && !f.aiError) {
    return (
      <div className="grid w-full max-w-lg gap-4 text-center">
        {above}
        <div role="status" className="grid justify-items-center gap-3">
          <div aria-hidden className="grid size-12 place-items-center rounded-2xl border border-line bg-surface text-ink-soft">
            <Search size={21} strokeWidth={1.6} />
          </div>
          <p className="text-[14px] font-medium text-ink-soft">
            {f.acep ? `Buscando sinônimos e equivalentes para «${f.acep.lista[f.acepIdx].rotulo}»…`
              : `Identificando os sentidos de «${term}» no corpus…`}
          </p>
          <div aria-hidden className="h-1 w-28 overflow-hidden rounded-full bg-line">
            <motion.div className="h-full w-1/3 rounded-full bg-ink-soft"
              initial={false}
              animate={reduceMotion ? { x: "100%" } : { x: ["-100%", "300%"] }}
              transition={reduceMotion ? { duration: 0 } : { duration: 1.65, repeat: Infinity, ease: "easeInOut" }} />
          </div>
        </div>
        <div className="flex justify-center gap-4 text-[13px]">
          {cancel && <button type="button" onClick={cancel} className="text-muted hover:text-ink">Cancelar</button>}
          {f.acep && <button type="button" onClick={() => setEditingSense(true)}
            className="text-ink underline underline-offset-2">Alterar sentido</button>}
        </div>
      </div>
    );
  }

  const acepRow = f.acep && step !== "literal" && (
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-y border-line py-2 text-[13px]">
      <p className="min-w-0 wrap-anywhere"><span className="text-muted">Sentido estudado</span> <strong>{f.acep.lista[f.acepIdx].rotulo}</strong></p>
      <button type="button" onClick={() => setEditingSense(true)}
        className="text-[12px] text-ink underline underline-offset-2">Alterar sentido</button>
    </div>
  );
  const { fora } = conceptGroups(f.words, f.off, f.tri, f.inflections, f.autoCut);
  return (
    <ConceptConfirm term={term} termDocs={f.thes?.docs} step={step} onStep={onStep}
      words={f.words} off={f.off} outside={fora} onToggle={f.toggle} onFocusHead={onFocusHead}
      onConfirm={() => onAnswer(f.answer(step))}
      loading={!f.thes} checking={!f.syn && !f.aiError} aiError={f.aiError} onRetryAi={f.retryAi} above={above} sense={acepRow}
      hover={hover} onHover={setHover} total={fieldTotals(f.words, f.off, f.thes?.docs, step, familyMax)}
      figure={<OrbitFigure term={term} words={f.words} step={step} off={f.off} onToggle={f.toggle} onRing={f.toggleRing}
        loading={!f.thes} loadingFam={!f.syn && !f.aiError} loadingSyn={!f.syn && !f.aiError} famCap={familyMax}
        hover={hover} onHover={setHover} />} />
  );
}

/** A moldura da porteira: a pergunta no alto, Esc cancela; o «Cancelar» fica na barra de ação das órbitas. */
export function PorteiraShell({ heading, label, onCancel, children }: { heading: string; label: string; onCancel: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.focus(), []);
  const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); onCancel(); } };
  return (
    <motion.div ref={ref} tabIndex={-1} onKeyDown={onKey} role="dialog" aria-label={label}
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}
      className="mx-auto flex min-h-full max-w-6xl flex-col items-center justify-center px-4 py-8 outline-none sm:px-8 sm:py-14">
      <h1 className="mb-6 text-center font-serif text-[1.75rem] leading-tight font-medium tracking-tight sm:mb-8 sm:text-[2rem]">{heading}</h1>
      <PorteiraCancel.Provider value={onCancel}>{children}</PorteiraCancel.Provider>
    </motion.div>
  );
}

export function FieldChoice({ term, sources, cache, familyMax, onPick, onCancel }: {
  term: string;
  sources: string[];
  cache: boolean;
  familyMax?: number;
  onPick: (a: FieldAnswer) => void;
  onCancel: () => void;
}) {
  return (
    <PorteiraShell heading="O que vamos estudar?" label="Escolher o que a pesquisa estuda" onCancel={onCancel}>
      <OrbitChoice term={term} sources={sources} cache={cache} familyMax={familyMax}
        onAnswer={(a, h) => onPick(fold(h) !== fold(term) ? { ...a, head: h } : a)} />
    </PorteiraShell>
  );
}
