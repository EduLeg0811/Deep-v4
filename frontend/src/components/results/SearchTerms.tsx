import { ArrowRight, Filter, Lightbulb, Sparkles, X } from "lucide-react";
import { useState } from "react";
import { fold, fmt } from "../../lib/text";
import { formLabel } from "../../lib/forms";
import { toneVars, type Tone } from "../../lib/tones";
import type { Research } from "../../lib/types";
import type { OrbWord } from "../porteira/FieldOrbit";
import { cx, ToneCard } from "../ui";
import { canonCounts, equivalentsOf, ORIGIN, type EqOrigin } from "./Equivalents";

/** Quantas formas cada categoria mostra antes do «+N». */
const SHOW = 5;
/** As origens que merecem uma marca no pill (as demais ficam só no título, ao passar o mouse). */
const TAG: Partial<Record<EqOrigin, string>> = { alias: "sigla", expansion: "expansão", irma: "irmã" };

type Layer = OrbWord["layer"];
type Word = OrbWord & { kind: EqOrigin; base: number };

/** Um termo com os parágrafos dele nas obras lidas (consulta com vários conceitos). */
function Chip({ term, n, tone }: { term: string; n?: number; tone: Tone }) {
  return (
    <span style={toneVars(tone)}
      className="inline-flex items-baseline gap-1.5 rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-[13px] text-ink">
      <span className="font-serif">{term}</span>
      {n != null && <span className="text-[11px] tabular-nums text-muted">{fmt(n)}</span>}
    </span>
  );
}

const PILL: Record<Layer, string> = {
  infl: "border border-[var(--orb-infl-ring)] text-ink",
  fam: "bg-[var(--orb-fam-fill)] text-[var(--orb-fam-ink)]",
  syn: "border border-dashed border-[var(--orb-syn)] text-[var(--orb-syn-ink)]",
};
const MARK: Record<Layer, string> = {
  infl: "border border-[var(--orb-infl)]",
  fam: "bg-[var(--orb-fam)]",
  syn: "border border-dashed border-[var(--orb-syn)]",
};
const LINE: Record<Layer, string> = { infl: "var(--orb-infl)", fam: "var(--orb-fam)", syn: "var(--orb-syn)" };

/** Uma forma: o nome em destaque e, discretos, os parágrafos dela, a marca da origem e o ✦ da IA. */
function FormPill({ w }: { w: Word }) {
  const o = ORIGIN[w.kind] ?? ORIGIN.thesaurus;
  const tip = [formLabel(w.form), o.label, w.docs != null ? `${fmt(w.docs)} parágrafos nas obras` : null, `${fmt(w.base)} na base`]
    .filter(Boolean).join(" · ");
  return (
    <span title={tip} className={cx("inline-flex items-baseline gap-1.5 rounded-full px-2.5 py-0.5", PILL[w.layer])}>
      <span className="font-serif text-[13.5px]">{formLabel(w.form)}</span>
      {TAG[w.kind] && <span className="text-[10.5px] opacity-75">{TAG[w.kind]}</span>}
      {w.docs != null && <span className="text-[11px] tabular-nums opacity-70">{fmt(w.docs)}</span>}
      {w.kind === "ia" && <Sparkles size={10} className="self-center opacity-80" aria-label="sugerido pela IA" />}
    </span>
  );
}

/** Uma categoria (órbita): a marca, o nome, um fio na escala da pesquisa inteira, o total discreto e as formas. */
function Group({ layer, label, words, n, total, approx }: {
  layer: Layer; label: string; words: Word[]; n: number; total: number; approx?: boolean;
}) {
  const [all, setAll] = useState(false);
  const shown = all ? words : words.slice(0, SHOW);
  const pct = total ? Math.max((n / total) * 100, n ? 2 : 0) : 0;
  return (
    <div>
      <div className="flex items-center gap-2.5 text-[12.5px] text-ink-soft">
        <span aria-hidden className={cx("size-2.5 shrink-0 rounded-full", MARK[layer])} />
        <span className="whitespace-nowrap">{label}</span>
        <span aria-hidden className="relative h-px flex-1 bg-line">
          <span className="absolute inset-y-0 left-0" style={{ width: `${pct}%`, background: LINE[layer] }} />
        </span>
        <span className="text-[11.5px] tabular-nums text-muted" aria-label={`${fmt(n)} parágrafos`}>{approx ? "~" : ""}{fmt(n)}</span>
      </div>
      {shown.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {shown.map((w) => <FormPill key={w.form} w={w} />)}
          {words.length > SHOW && (
            <button type="button" onClick={() => setAll((a) => !a)}
              className={cx("rounded-full px-2.5 py-0.5 text-[12px] hover:opacity-80", PILL[layer])}>
              {all ? "menos" : `+${words.length - SHOW}`}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/** Visão geral: o que a pesquisa estudou. No alto, em destaque, o termo central (ou a pergunta, ou a relação) e a
 *  escolha da porteira; abaixo, as formas de cada camada — de onde vieram, os parágrafos nas obras e os trechos que
 *  levaram à base (o antigo card «Equivalentes» da aba Thesaurus, na consulta de um termo). 1.4.161: sem as órbitas. */
export function SearchTerms({ research }: { research: Research }) {
  const st = research.settings;
  const r = research.result;
  const lex = r?.lexical;
  if (!r || !lex || lex.skipped) return null;
  const head = research.term;
  const typed = st.porteiraTyped;
  const multi = r.multi;
  const manual = !!st.lexicalQuery?.trim();
  const fb = lex.fallback;
  const field = lex.field;
  const scope = field?.scope ?? (st.termScope === "literal" ? "literal" : "campo");

  // as formas por órbita: o termo e as flexões; a família (núcleo e família do Thesaurus, irmãs); os sinônimos
  // (do Thesaurus e da IA); de cada uma, a origem e os trechos que levou à base
  const eq = multi ? undefined : equivalentsOf(head, r, r)[0];
  const { byForm, semantic: semBase } = canonCounts(r.canon);
  // os grupos são os anéis da porteira (1.4.160): o núcleo da busca (o termo, as flexões e as variantes que somam por
  // OU), a Família (a camada do funil) e os Sinônimos (a vizinhança do Thesaurus e os da IA)
  const infl = new Set([head, ...(lex.thesaurusForms ?? []), ...(lex.funnelForms ?? []), ...(field?.inflections ?? [])].map(fold));
  const viz = new Set([...(lex.layerForms?.vizinhanca ?? []), ...(field?.synonyms ?? []).map((x) => x.form)].map(fold));
  // o que foi tirado na porteira não entra nas órbitas nem nos grupos (1.4.159: pesquisas anteriores o registravam
  // entre as formas lidas, embora a busca o deixasse de fora)
  const offSet = new Set((st.fieldOff ?? []).map(fold));
  const words: Word[] = (eq?.forms ?? []).filter((f) => f.origin === "termo" || !offSet.has(fold(f.form))).map((f) => {
    const k = fold(f.form);
    const layer: Layer = f.origin === "termo" || infl.has(k) ? "infl"
      : f.origin === "ia" || viz.has(k) ? "syn" : "fam";
    return { form: f.form, docs: f.docs, layer, origin: f.origin, kind: f.origin, base: byForm.get(k) ?? 0 };
  });
  const by = (l: Layer) => words.filter((w) => w.layer === l);
  const sum = (l: Layer) => by(l).reduce((n, w) => n + (w.docs ?? 0), 0);
  const lit = sum("infl"), fam = sum("fam"), syn = sum("syn");
  const total = lit + fam + syn;
  const orbit = words.filter((w) => w.kind !== "termo");
  const off = st.fieldOff ?? [];
  const semantic = field?.semanticRead ?? lex.rare?.semanticRead ?? (semBase || undefined);
  const inBase = r.canon?.items.length;

  return (
    <ToneCard tone="clay" title="Termos da pesquisa" icon={<Filter size={14} />} audit="termos"
      aside={!multi && (
        <span className="text-xs text-muted tabular-nums">
          {words.length} {words.length === 1 ? "forma" : "formas"} · {orbit.length ? "~" : ""}{fmt(total)} parágrafos
          {inBase ? ` · ${fmt(inBase)} na base` : ""}
        </span>
      )}>
      {/* 1.4.161: em destaque, só o termo central (ou a pergunta, ou a relação); abaixo, o que entra na busca */}
      <div className="mt-1 rounded-r-xl border-l-[3px] border-[var(--tone-bd)] bg-[var(--tone-bg)] px-4 py-3"
        title={typed ? "Escolha feita na porteira" : "Escolha dos Ajustes"}>
        <p className="text-[11.5px] tracking-wide text-muted uppercase">
          {multi ? (multi.mode === "relation" ? "A relação" : "Os conceitos") : scope !== "campo" ? "Termo literal" : by("syn").length ? "Campo ampliado de" : "Campo semântico de"}
        </p>
        <p className="mt-0.5 font-serif text-[1.35rem] leading-snug text-ink">{multi ? research.query || head : head}</p>
        {!multi && typed && fold(typed) !== fold(head) && (
          <p className="mt-0.5 inline-flex items-center gap-1.5 text-[12px] text-muted">
            digitado <span className="font-serif italic">«{typed}»</span><ArrowRight size={11} aria-label="virou" /><span className="font-serif">{head}</span>
          </p>
        )}
      </div>
      {multi ? (
        <>
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            {multi.parts.map((p) => <Chip key={p} term={p} tone="sky" />)}
            <span className="text-[12px] text-muted">{multi.mode === "relation" ? "todos no mesmo parágrafo" : "cada um e juntos"}</span>
          </div>
          <p className="mt-2 text-[12px] text-muted">As formas de cada conceito estão na aba Thesaurus.</p>
        </>
      ) : (
        <div className="mt-4 space-y-5">
          <Group layer="infl" label="Termo e flexões" words={by("infl")} n={lit} total={total} approx={by("infl").length > 1} />
          {scope === "campo" ? (
            <>
              {by("fam").length > 0 && <Group layer="fam" label="Família" words={by("fam")} n={fam} total={total} approx={by("fam").length > 1} />}
              {by("syn").length > 0 && <Group layer="syn" label="Sinônimos" words={by("syn")} n={syn} total={total} approx={by("syn").length > 1} />}
              {!by("fam").length && !by("syn").length && (
                <p className="text-[12.5px] text-muted">Nem o Thesaurus nem a IA acharam outras formas com ocorrência nas obras.</p>
              )}
            </>
          ) : (
            <p className="text-[12.5px] text-muted">Só o termo: a família e os sinônimos ficaram de fora.</p>
          )}
          {!!semantic && (
            <div className="flex items-center gap-2.5 text-[12.5px] text-ink-soft">
              <span aria-hidden className="size-2.5 shrink-0 rounded-full border border-dotted border-[var(--orb-infl)]" />
              <span className="whitespace-nowrap">Pelo sentido</span>
              <span aria-hidden className="h-px flex-1 bg-line" />
              <span className="text-[11.5px] tabular-nums text-muted">{fmt(semantic)} na base</span>
            </div>
          )}
          {(off.length > 0 || (eq && !eq.known)) && (
            <div className="space-y-1 text-[12px] text-muted">
              {off.length > 0 && (
                <p className="flex flex-wrap items-center gap-x-1.5">
                  <X size={12} aria-hidden />
                  fora da busca:
                  {off.map((f, i) => <span key={f} className="font-serif line-through">{f}{i < off.length - 1 ? "," : ""}</span>)}
                </p>
              )}
              {eq && !eq.known && (
                <p>«{head}» não é termo do Thesaurus (nem verbete, pensata ou entrada do DAC): não tem variantes nem sinônimos registrados.</p>
              )}
            </div>
          )}
        </div>
      )}

      {st.porteiraReason && <p className="mt-3 text-[12px] text-muted">{st.porteiraReason}</p>}
      {st.queryPlan?.intencao && (
        <p className="mt-4 border-t border-dashed border-line pt-3 text-[13px] leading-relaxed text-ink-soft">
          <Lightbulb size={12} className="mr-1.5 inline align-[-1px] text-clay" />
          <span className="text-muted">A IA leu:</span> {st.queryPlan.intencao}
          {st.queryPlan.moldura && <span className="text-muted"> · moldura «{st.queryPlan.moldura}»{st.queryPlan.sentido ? `: ${st.queryPlan.sentido}` : ""}</span>}
          {st.queryPlan.recorte && <span className="text-muted"> · recorte: {st.queryPlan.recorte}</span>}
        </p>
      )}
      {(manual || fb) && (
        <p className="mt-3 rounded-lg bg-paper px-2.5 py-1.5 text-[12.5px] text-muted">
          {manual ? "Expressão léxica escrita nos Ajustes: substituiu a consulta pelo termo." : fb?.note}
        </p>
      )}
    </ToneCard>
  );
}
