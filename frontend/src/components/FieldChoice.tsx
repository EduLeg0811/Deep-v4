/** Porteira, «o que vamos estudar?»: Termo literal, Família Léxica (mesmo radical) ou Campo Semântico (sinônimos e
 *  equivalentes), numa órbita só que se abre em três passos (porteira/FieldOrbit, 1.4.161). 1.4.150: a figura é a única
 *  forma de escolher. Três anéis em volta do termo-cabeça, cada um com o seu papel na busca: as flexões e variantes (o
 *  núcleo, somado por OU), a Família Léxica — prefixados, sufixados e compostos (apoio no funil) e os sinônimos de outros
 *  radicais no Campo Semântico (apoio). Na porteira em Auto, a lista de termos entra nos anéis (a família da mesma raiz e
 *  as expressões irmãs na Família; os sinônimos do corpus, de outra raiz e as entradas do glossário no Campo Semântico),
 *  e os outros candidatos a termo-cabeça ficam no «Você quis dizer…?». Cada palavra, ou o anel inteiro, entra ou sai da busca. */
import { motion } from "motion/react";
import { createContext, useContext, useEffect, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import { api, type TermField } from "../lib/api";
import { fold } from "../lib/text";
import type { AutoTerm } from "../lib/types";
import { FieldOrbit, isNoisy, PorteiraCancel, type Layer, type OrbWord, type Step } from "./porteira/FieldOrbit";

/** Formas da Família que o funil lê como apoio (o mesmo teto do backend, `FAMILY_MAX`). */
const FAMILY_MAX = 12;

/** `familyForms` (1.4.149): a Família que a tela mostrou, da mais frequente à menos; com a ideia, o funil a lê como
 *  apoio. `core` (1.4.150): as palavras do anel das flexões e variantes que ficaram (na porteira em Auto, somam por
 *  OU com o termo-cabeça). `head`: quando o usuário promoveu outro termo-cabeça da família. */
export interface FieldAnswer { scope: "campo" | "literal"; fieldForms?: string[]; fieldOff?: string[]; familyForms?: string[]; core?: string[];
  /** A acepção confirmada (descrição) e as outras (rótulos), quando o termo tem mais de uma no corpus. */
  acepcao?: string; acepcaoOutras?: string[]; head?: string }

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

// os tipos da lista do Auto em cada anel (o termo-cabeça e os candidatos a ele ficam fora: vão ao «Você quis dizer»)
const AUTO_LAYER: Partial<Record<AutoTerm["kind"], Layer>> = {
  variant: "infl", alias: "infl", expansion: "infl",
  family: "fam", sister: "fam", qualified: "fam",
  synonym: "syn", neighbor: "syn", glossary: "syn",
};

/** O campo de um termo na porteira: o Thesaurus chega logo; os sinônimos da IA (até ~30 s), depois. `extras`: formas do
 *  glossário com o termo dentro («Recin grupal»), na Família. `auto`: os termos da porteira em Auto que são deste
 *  termo-cabeça. Sai com as palavras de cada anel, o que está fora da busca e a resposta pronta. */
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
  autoCut: Set<string>;
}

function useOrbit(term: string, sources: string[], cache: boolean, extras: string[] = [], auto: AutoTerm[] = [],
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
  // as formas que o corte automático do ruído já tirou da busca (uma vez cada: a pessoa pode devolvê-las)
  const [autoCut, setAutoCut] = useState<Set<string>>(() => (initSnap?.autoCut ? new Set(initSnap.autoCut) : new Set()));

  useEffect(() => {
    store?.current.set(cacheKey, { thes, syn, acep, acepPick, rad, aiError, offSet, autoCut });
  }, [store, cacheKey, thes, syn, acep, acepPick, rad, aiError, offSet, autoCut]);

  useEffect(() => {
    if (thes && (syn || aiError)) return;
    let live = true;
    const ids = key ? key.split(",") : [];
    if (!thes) {
      api.termField(term, ids, cache, false)
        .then((r) => live && setThes(r))
        .catch(() => live && setThes({ term, docs: 0, forms: [], synonyms: [] }));
    }
    if (!syn && !aiError) {
      api.termField(term, ids, cache, true, models).then((r) => {
        if (!live) return;
        setSyn(r.synonyms);
        setAcep(r.acepcoes ?? null);
        setAiError(r.aiError ?? null);
        const forms = r.forms.filter((x) => x.layer === "radical");
        setRad({ forms, root: r.radical?.rootDisplay ?? "" });
        // o de outro sentido, ou não conferido, começa fora da busca: a pessoa decide
        const outside = forms.filter((x) => x.sense !== "same").map((x) => fold(x.form));
        if (outside.length) setOffSet((s) => new Set([...s, ...outside]));
      }).catch(() => {
        if (!live) return;
        setSyn([]);
        setRad((prev) => prev ?? { forms: [], root: "" });
        setAiError("Ampliação por IA indisponível; exibindo apenas o Thesaurus local.");
      });
    }
    return () => { live = false; };
  }, [term, key, cache, models, aiTry, thes, syn, aiError]);

  const retryAi = () => { setAiError(null); setSyn(null); setAiTry((n) => n + 1); };

  // cada forma num anel só (o de dentro vence) e nunca o próprio termo; no empate, a grafia da lista do Auto (com
  // acento) vence a do Thesaurus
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
  const fromAuto = (l: Layer) => auto.filter((t) => AUTO_LAYER[t.kind] === l).map((t) => ({ form: t.term, docs: t.docs, origin: `auto-${t.kind}` }));
  const radFam = (rad?.forms ?? []).map((x) => ({
    form: x.form,
    docs: x.docs,
    origin: radicalOrigin(x.sense),
    ...(x.isHead ? { isHead: true } : {}),
    ...radicalExtra(x, rad?.root ?? ""),
  }));
  ring("infl", [...fromAuto("infl"), ...forms.filter((x) => x.layer === "nucleo")]);
  ring("fam", [...fromAuto("fam"), ...forms.filter((x) => x.layer === "familia"), ...extras.map((x) => ({ form: x, docs: null, origin: "glossary" })), ...radFam]);
  ring("syn", [...forms.filter((x) => x.layer === "vizinhanca"), ...(syn ?? []).map((x) => ({ ...x, origin: "ia" })), ...fromAuto("syn")]);

  // Formas detectadas como possível ruído já iniciam cortadas da busca (uma vez por forma; o usuário pode habilitar)
  const noisyPending = thes
    ? words.filter((w) => w.layer !== "infl" && !autoCut.has(fold(w.form)) && isNoisy(w.docs, thes.docs))
        .map((w) => fold(w.form))
    : [];
  if (noisyPending.length) {
    // 1.5.030: na própria renderização (antes: ref lido na renderização e setState num effect, 1 render a mais)
    setAutoCut((s) => new Set([...s, ...noisyPending]));
    setOffSet((s) => new Set([...s, ...noisyPending]));
  }

  const off = offSet;
  const toggle = (f: string) => setOffSet((s) => { const n = new Set(s); const k = fold(f); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  // o anel inteiro: todo na busca → sai todo; senão, entra todo
  const toggleRing = (l: Layer) => {
    const ks = words.filter((w) => w.layer === l).map((w) => fold(w.form));
    const allOn = ks.every((k) => !off.has(k));
    setOffSet((s) => { const n = new Set(s); ks.forEach((k) => (allOn ? n.add(k) : n.delete(k))); return n; });
  };
  const isOn = (w: OrbWord) => !off.has(fold(w.form));
  const famOn = words.filter((w) => w.layer === "fam" && isOn(w));
  // a acepção: a proposta da IA até a pessoa escolher outra
  const acepIdx = acepPick ?? acep?.estudada ?? 0;
  const acepAnswer = acep ? { acepcao: `${acep.lista[acepIdx].rotulo}: ${acep.lista[acepIdx].descricao}`,
    acepcaoOutras: acep.lista.filter((_, i) => i !== acepIdx).map((x) => x.rotulo) } : {};
  const answer = (step: Step): FieldAnswer => ({ ...answerOf(step), ...acepAnswer });
  const answerOf = (step: Step): FieldAnswer => {
    // no campo semântico (sem os sinônimos), o anel dos Sinônimos fica todo fora da busca
    const out = (w: OrbWord) => !isOn(w) || (step !== "amplo" && w.layer === "syn");
    const fieldOff = words.filter(out).map((w) => w.form).slice(0, 120);
    const core = words.filter((w) => w.layer === "infl" && isOn(w)).map((w) => w.form);
    if (step === "literal") return { scope: "literal", fieldOff, core };
    // os sinônimos postos aqui (os da IA, do corpus e do glossário); a lista vai sempre, mesmo vazia: assim a
    // pesquisa não pede outros à IA
    const chosen = step === "amplo"
      ? words.filter((w) => w.layer === "syn" && isOn(w) && w.origin !== "synonym").map((w) => w.form).slice(0, 30) : [];
    return { scope: "campo", fieldOff, core, fieldForms: chosen,
      ...(thes ? { familyForms: packFamilyForms(famOn, familyMax) } : {}) };
  };
  return { thes, syn, aiError, retryAi, words, off, toggle, toggleRing, answer, famOn: famOn.length, acep, acepIdx, setAcepPick, root: rad?.root ?? "" };
}

/** O termo literal ou a ideia dele, em órbitas, com a resposta pronta para a pesquisa. Com `auto` (porteira em Auto),
 *  a lista de termos entra nos anéis e os candidatos a termo-cabeça aparecem acima, no «Você quis dizer…?». */
export function OrbitChoice({ term, sources, cache, extras, onAnswer, above, initial = "amplo", auto, familyMax = FAMILY_MAX }: {
  term: string;
  sources: string[];
  cache: boolean;
  extras?: string[];
  onAnswer: (a: FieldAnswer, head: string) => void;
  above?: ReactNode;
  initial?: Step;
  auto?: { typed: string; head: string; terms: AutoTerm[] };
  familyMax?: number;
}) {
  const [head, setHead] = useState(auto?.head ?? term);
  const [step, setStep] = useState<Step>(initial);
  const store = useRef(new Map<string, OrbitSnapshot>());
  const focusHead = (next: string) => { setHead(next); setStep(initial); };
  // os candidatos a termo-cabeça: o digitado, os que a lista do Auto propõe e o retorno ao termo inicial após focar outro
  const baseHead = auto?.typed ?? term;
  const heads = auto
    ? [...new Set([auto.typed, ...auto.terms.filter((t) => t.of === t.term).map((t) => t.term)])]
    : [term];
  const alts = heads.filter((t) => fold(t) !== fold(head));
  const mine = auto ? auto.terms.filter((t) => fold(t.term) !== fold(head) && !heads.some((h) => fold(h) === fold(t.term))
    && (fold(t.of) === fold(head) || (fold(head) === fold(auto.typed) && AUTO_LAYER[t.kind] === "fam"))) : [];
  const choose = alts.length > 0 && (
    <p className="mb-5 text-center text-[13.5px] text-muted">
      {fold(head) === fold(baseHead) ? "Você quis dizer " : "Você digitou "}
      {alts.slice(0, 4).map((t, i) => (
        <span key={t}>
          {i > 0 && (i === Math.min(alts.length, 4) - 1 ? " ou " : ", ")}
          <button type="button" onClick={() => focusHead(t)}
            className="font-serif text-[15px] text-ink italic underline decoration-[var(--line-strong)] underline-offset-4 hover:decoration-ink">{t}</button>
        </span>
      ))}
      {fold(head) === fold(baseHead) ? "?" : ""}
    </p>
  );
  return (
    <Orbit key={head} term={head} sources={sources} cache={cache} extras={auto ? [] : extras} auto={mine} store={store}
      step={step} onStep={setStep} onFocusHead={focusHead} familyMax={familyMax} onAnswer={(a) => onAnswer(a, head)} above={<>{above}{choose}</>} />
  );
}

function Orbit({ term, sources, cache, extras, auto, store, step, onStep, onFocusHead, familyMax = FAMILY_MAX, onAnswer, above }: {
  term: string; sources: string[]; cache: boolean; extras?: string[]; auto: AutoTerm[];
  store: RefObject<Map<string, OrbitSnapshot>>;
  step: Step; onStep: (s: Step) => void; onFocusHead?: (f: string) => void; familyMax?: number; onAnswer: (a: FieldAnswer) => void; above?: ReactNode;
}) {
  const f = useOrbit(term, sources, cache, extras, auto, store, familyMax);
  // o termo com mais de uma acepção no corpus: a que a pesquisa estuda (a da IA, até a pessoa escolher outra)
  const acepRow = f.acep && step !== "literal" && (
    <div className="mb-5 flex flex-wrap items-center justify-center gap-1.5 text-[13px]">
      <span className="mr-1 text-muted">Acepção estudada:</span>
      {f.acep.lista.map((x, i) => (
        <button key={x.rotulo} type="button" title={x.descricao} onClick={() => f.setAcepPick(i)} aria-pressed={i === f.acepIdx}
          className={`rounded-full border px-2.5 py-0.5 ${i === f.acepIdx
            ? "border-[var(--tone-bd)] bg-[var(--tone-bg)] font-semibold text-[var(--tone)]" : "border-line text-muted hover:text-ink"}`}>
          {x.rotulo}
        </button>
      ))}
      <span className="basis-full text-center text-[12px] text-muted">{f.acep.lista[f.acepIdx].descricao}</span>
    </div>
  );
  return (
    <FieldOrbit term={term} words={f.words} termDocs={f.thes?.docs} loading={!f.thes} loadingFam={!f.syn && !f.aiError} loadingSyn={!f.syn && !f.aiError}
      aiError={f.aiError} onRetryAi={f.retryAi} onFocusHead={onFocusHead}
      step={step} onStep={onStep} onConfirm={() => onAnswer(f.answer(step))} off={f.off} onToggle={f.toggle}
      onRing={f.toggleRing} above={<>{above}{acepRow}</>}
      notes={famNote(f.famOn, f.root, familyMax)} familyMax={familyMax} />
  );
}

/** Porteira em Auto com a pergunta «o que estudar»: a lista de termos dentro das órbitas (1.4.150). */
export function AutoOrbitChoice({ typed, head, terms, sources, cache, familyMax, onPick, above }: {
  typed: string;
  head: string;
  terms: AutoTerm[];
  sources: string[];
  cache: boolean;
  familyMax?: number;
  onPick: (head: string, extra: string[], a: FieldAnswer) => void;
  above?: ReactNode;
}) {
  return (
    <OrbitChoice term={head} sources={sources} cache={cache} auto={{ typed, head, terms }} familyMax={familyMax} above={above}
      onAnswer={(a, h) => onPick(h, a.core ?? [], a)} />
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
      className="mx-auto flex min-h-full max-w-6xl flex-col items-center justify-center px-4 py-14 outline-none sm:px-8">
      <h1 className="mb-8 text-center font-serif text-[2rem] leading-tight font-medium tracking-tight">{heading}</h1>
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
