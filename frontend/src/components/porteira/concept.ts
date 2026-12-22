/** ADR 0003, etapa 3: a porteira do termo isolado lê a triagem (backend `triagem.py`). As palavras das órbitas se
 *  dividem em «o mesmo conceito» e «conceitos vizinhos» (os dois vão à busca), e o que fica fora dela, com o porquê.
 *  As flexões ativas e os «contido» não aparecem no resumo da ideia: a busca do termo já os traz. */
import { fold } from "../../lib/text";
import type { OrbWord } from "./FieldOrbit";

export type TriageClass = "mesmo" | "vizinho" | "fora" | "incerto" | "contido" | "relacionado";
export interface Triage {
  classes: Record<string, TriageClass>;
  noise?: string[];
  /** As da família que só partilham com o termo a palavra sem o prefixo (dessoma: ressoma, soma). */
  otherBase?: string[];
  asked?: number;
  error?: string;
}

export interface OutWord { w: OrbWord; why: string }
interface ConceptGroups { mesmo: OrbWord[]; vizinho: OrbWord[]; fora: OutWord[] }

/** A classe da forma na triagem (sem acento e sem caixa: a grafia da órbita pode não ser a do Thesaurus). */
export function classOf(t: Triage | null | undefined, form: string): TriageClass | undefined {
  if (!t) return undefined;
  const k = fold(form);
  for (const [f, c] of Object.entries(t.classes)) if (fold(f) === k) return c;
  return undefined;
}

/** As formas que começam fora da busca pela triagem: as «fora» e as só relacionadas. */
export function triageOff(t: Triage | null | undefined): string[] {
  return t ? Object.entries(t.classes).filter(([, c]) => c === "fora" || c === "relacionado").map(([f]) => fold(f)) : [];
}

/** Sem a triagem, o que uma seção de sinonímia ou o Thesaurus traz como relacionado começa fora: nada o confirmou. */
export const isUnproved = (w: { origin?: string }) => w.origin === "sinonimia" || w.origin === "relacionada";

const byDocsDesc = (a: OrbWord, b: OrbWord) => (b.docs ?? 0) - (a.docs ?? 0);

/** Os grupos da tela. `inflections`: as formas do núcleo que são só flexões do termo (ocultas enquanto ativas); `off`: o que está fora
 *  da busca (pela triagem, pelo corte de ruído ou pela pessoa); `noisy`: as cortadas por frequência. */
export function conceptGroups(words: OrbWord[], off: Set<string>, triage: Triage | null | undefined,
  inflections: Set<string>, noisy: Set<string> = new Set()): ConceptGroups {
  const noise = new Set((triage?.noise ?? []).map(fold));
  const otherBase = new Set((triage?.otherBase ?? []).map(fold));
  const out: ConceptGroups = { mesmo: [], vizinho: [], fora: [] };
  for (const w of words) {
    const k = fold(w.form);
    const c = classOf(triage, w.form);
    if (inflections.has(k)) continue;
    if (off.has(k)) {
      const why = noise.has(k) || noisy.has(k) ? "frequente demais: traria trechos de outros assuntos"
        : otherBase.has(k) ? "só a raiz em comum com o termo: inclua se quiser"
        : c === "relacionado" || (!triage && isUnproved(w)) ? "expressão relacionada, não sinônimo: inclua se quiser"
        : c === "fora" ? (w.origin === "radical-outro" ? "outro sentido no corpus" : "outro assunto")
        : w.origin === "radical-outro" ? "outro sentido no corpus (homônimo)"
        : "tirado por você";
      out.fora.push({ w, why });
    } else if (c === "contido") continue;
    else if (w.layer === "infl" || c === "mesmo" || (w.layer === "syn" && w.origin === "ia" && c === "incerto")) out.mesmo.push(w);
    else out.vizinho.push(w);
  }
  out.mesmo.sort(byDocsDesc);
  out.vizinho.sort(byDocsDesc);
  out.fora.sort((a, b) => byDocsDesc(a.w, b.w));
  return out;
}

/** O campo de um conceito como o `term-field` o devolve (só o que a tela de vários conceitos lê). */
interface FieldLike {
  docs: number;
  forms: { form: string; layer: string; docs: number; origin?: string; inflection?: boolean; sense?: string }[];
  synonyms: { form: string; docs: number; origin?: string; reason?: string }[];
  triage?: Triage | null;
}

const LAYER_OF: Record<string, OrbWord["layer"]> = { nucleo: "infl", familia: "fam", radical: "fam", vizinhanca: "syn" };

/** 1.5.037 (ADR 0003, etapa 4): as palavras de um conceito (cada forma uma vez, o próprio termo fora), as flexões
 *  e o que começa fora da busca — as «fora» da triagem; sem ela, o radical de outro sentido ou não conferido e o
 *  comum demais, como nas órbitas. */
export function conceptWords(term: string, f: FieldLike): { words: OrbWord[]; inflections: Set<string>; off: Set<string> } {
  const seen = new Set([fold(term)]);
  const words: OrbWord[] = [];
  const add = (w: OrbWord) => {
    const k = fold(w.form);
    if (!w.form.trim() || seen.has(k)) return;
    seen.add(k);
    words.push(w);
  };
  f.forms.filter((x) => (x.docs ?? 0) > 0).forEach((x) => add({
    form: x.form,
    docs: x.docs,
    layer: LAYER_OF[x.layer] ?? "syn",
    origin: x.layer === "radical"
      ? (x.sense === "same" ? "radical" : x.sense === "other" ? "radical-outro" : "radical-incerto")
      : (x.origin ?? "thesaurus"),
  }));
  f.synonyms.forEach((x) => add({ form: x.form, docs: x.docs, layer: "syn", origin: x.origin ?? "ia" }));
  const inflections = new Set(f.forms.filter((x) => x.layer === "nucleo" && x.inflection).map((x) => fold(x.form)));
  const noisy = (w: OrbWord) => w.layer !== "infl" && (w.docs ?? 0) >= Math.max(300, 5 * Math.max(f.docs, 1));
  const off = new Set(f.triage ? triageOff(f.triage)
    : words.filter((w) => w.origin === "radical-outro" || w.origin === "radical-incerto" || isUnproved(w)).map((w) => fold(w.form)));
  words.filter(noisy).forEach((w) => off.add(fold(w.form)));
  for (const key of inflections) off.delete(key);
  return { words, inflections, off };
}

/** O contrato com a pesquisa (`concepts[i]`): os sinônimos (das seções dos livros e da IA) e as relacionadas que ficaram vão de apoio, e a
 *  Família marcada (Thesaurus e radical), da mais frequente à menos, em `familia`; tudo o que
 *  está fora da busca, de qualquer camada, vai em `fora` (a pesquisa os tira do funil deste conceito). */
export function conceptAnswer(term: string, words: OrbWord[], off: Set<string>, acepcao?: string) {
  return {
    termo: term,
    ...(acepcao ? { acepcao } : {}),
    apoio: words.filter((w) => (w.origin === "ia" || isUnproved(w)) && !off.has(fold(w.form))).map((w) => w.form).slice(0, 40),
    familia: words.filter((w) => w.layer === "fam" && !off.has(fold(w.form))).sort(byDocsDesc).map((w) => w.form).slice(0, 40),
    fora: words.filter((w) => off.has(fold(w.form))).map((w) => w.form).slice(0, 120),
  };
}
