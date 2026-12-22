import { BookMarked, GitMerge, Layers, Lightbulb, PenLine, Sparkles } from "lucide-react";
import { useState } from "react";
import type { Cohesion, ConceptAnswer, MultiMode, QueryPlan, ResearchMode, SearchPreview } from "../lib/types";
import { formsUnused } from "../lib/porteira";
import { fold } from "../lib/text";
import { OrbitChoice, PorteiraShell, type FieldAnswer } from "./FieldChoice";
import { ConceptsConfirm } from "./porteira/ConceptsConfirm";
import { RelationChoice } from "./porteira/RelationChoice";
import { PorteiraTree, type Branch } from "./porteira/Tree";
import { cx } from "./ui";

/** `contextual`: entrada do glossário não conferida no corpus (só o nome, como sugestão; o digitado vem primeiro). */
export type GlossaryOption = { term: string; note: string; recommended: boolean; kind?: "glossary" | "synonym"; contextual?: boolean };

const SHOWN_FORMS = 6;

const PLAN_LABEL: Record<QueryPlan["tipo"], string> = {
  conceito: "Conceito", relacao: "Relação", contraponto: "Contraponto", area: "Abordagem por área",
  contexto: "Conceito em contexto", pergunta: "Pergunta",
};

const KIND_TEXT = {
  glossary: { explain: "Uma entrada do glossário próxima do que você digitou.", goodFor: "um recorte específico do tema" },
  contextual: { explain: "Entrada contextual do glossário: sugerida pelo nome, não conferida no corpus.", goodFor: "um recorte específico do tema" },
  synonym: { explain: "Um sinônimo que o corpus usa para o mesmo conceito.", goodFor: "a forma que as obras preferem" },
};

/** Formas que o Thesaurus acrescenta a um termo, numa linha discreta. */
function FormsLine({ p }: { p?: SearchPreview }) {
  if (!p) return null;
  const all = [...p.forms, ...p.funnel];
  if (!all.length) return null;
  const shown = all.slice(0, SHOWN_FORMS);
  const title = [
    p.forms.length ? `Somadas à busca léxica: ${p.forms.join(", ")}` : "",
    p.funnel.length ? `Lidas também no funil: ${p.funnel.join(", ")}` : "",
  ].filter(Boolean).join("\n");
  return (
    <span title={title} className="mt-1 block text-[11.5px] leading-snug text-muted">
      <span className="text-[var(--tone)] opacity-80">+ Thesaurus:</span> {shown.join(" · ")}
      {all.length > SHOWN_FORMS && ` · +${all.length - SHOWN_FORMS}`}
    </span>
  );
}

/** Um termo exato que será buscado (com as formas do Thesaurus embaixo). */
function Term({ children, p, hint }: { children: React.ReactNode; p?: SearchPreview; hint?: string }) {
  return (
    <span className="min-w-0 rounded-xl border border-[var(--tone-bd)] bg-[var(--tone-bg)]/60 px-2.5 py-1">
      <span className="font-serif text-[14px] font-semibold text-ink">{children}</span>
      {hint && <span className="ml-1.5 text-[11px] text-muted">{hint}</span>}
      <FormsLine p={p} />
    </span>
  );
}

/** O foco da leitura: a moldura da relação, o recorte e as perguntas que a pesquisa deve responder. */
function PlanFocus({ plan }: { plan: QueryPlan }) {
  const tags = [
    plan.moldura && { k: "Moldura", v: plan.sentido ? `${plan.moldura} · ${plan.sentido}` : plan.moldura },
    plan.recorte && { k: plan.tipo === "area" ? "Área" : "Recorte", v: plan.recorte },
  ].filter(Boolean) as { k: string; v: string }[];
  if (!tags.length && !plan.perguntas.length) return null;
  return (
    <div className="space-y-1.5 border-t border-dashed border-[var(--tone-bd)] pt-2">
      {tags.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {tags.map((t) => (
            <span key={t.k} className="rounded-full border border-[var(--tone-bd)] bg-[var(--tone-bg)] px-2 py-0.5 text-[11.5px] text-ink-soft">
              <b className="font-semibold text-[var(--tone)]">{t.k}:</b> {t.v}
            </span>
          ))}
        </div>
      )}
      {plan.perguntas.length > 0 && (
        <ul className="space-y-0.5 text-[12px] leading-snug text-muted">
          {plan.perguntas.map((q) => <li key={q} className="before:mr-1.5 before:text-[var(--tone)] before:content-['?']">{q}</li>)}
        </ul>
      )}
    </div>
  );
}

type Props = {
  typed: string;
  options: GlossaryOption[];
  /** A Decisions API julgou que o digitado já é o próprio conceito (ele vem como primeira opção). */
  typedFirst?: boolean;
  /** Por que o digitado vem primeiro: "contextual" = a sugestão do glossário não foi conferida no corpus. */
  typedReason?: "contextual";
  /** Conceitos reconhecidos na consulta («Paradireito e Cosmoética» → [Paradireito, Cosmoética]). */
  multi?: string[];
  /** Contagens no corpus: a frase exata, as partes juntas e cada parte (e se a frase pode ser a unidade). */
  cohesion?: Cohesion | null;
  /** Os conceitos foram digitados sem conector («tenepes ofiex»). */
  joined?: boolean;
  /** A frase é uma locução do corpus cujas palavras também são conceitos: lida como unidade, as partes a um clique. */
  unit?: Cohesion | null;
  /** O Tipo de busca: com uma locução só na léxica, a porteira sugere a híbrida (os trechos afins sem a expressão). */
  searchType?: "lexical" | "semantic" | "hybrid";
  onHybrid?: () => void;
  /** A leitura da consulta pela IA: vem primeiro, como recomendação. */
  plan?: QueryPlan | null;
  /** `answer`: com a pergunta «o que estudar» (Ajustes em «perguntar»), a ideia ou só o termo, já respondida aqui. */
  onPick: (term: string, mode?: MultiMode, answer?: FieldAnswer) => void;
  onPlan?: (answer?: FieldAnswer, override?: { term?: string; mode?: MultiMode; conceitos?: string[] }) => void;
  /** A mesma leitura, em todas as obras (a relação quase não aparece nas marcadas). */
  onPlanAll?: (answer?: FieldAnswer, override?: { term?: string; mode?: MultiMode; conceitos?: string[] }) => void;
  onCancel: () => void;
  researchMode?: ResearchMode;
  /** Parágrafos com o termo digitado (nas obras marcadas e no corpus todo): o termo raro ganha um aviso. */
  presence?: { docs: number; corpus: number } | null;
  /** O que a busca usaria para cada termo (chave: termo em minúsculas); chega depois, sem segurar a pergunta. */
  preview?: Record<string, SearchPreview>;
  /** Os Ajustes perguntam o que estudar: os galhos do termo digitado são «só o termo» e «a ideia». */
  askField?: boolean;
  sources: string[];
  cache: boolean;
  familyMax?: number;
  /** A leitura da IA não chegou a tempo para uma frase (1.4.158): a árvore com a frase como um termo e «ler de novo». */
  readMissed?: boolean;
  onRetry?: () => void;
  /** Barra de parâmetros rápidos da Porteira (Busca Corpus / Deep Research). */
  controls?: React.ReactNode;
};

/** A porteira: um termo só, com a pergunta «o que estudar», em órbitas (o termo literal e a ideia dele); relações,
 *  múltiplos conceitos ou sugestões curadas da leitura profunda em `RelationChoice`; demais casos na árvore. */
export function TermChoice(props: Props) {
  const group = !!props.multi?.length || props.plan?.mode === "relation";
  const hasCurated = (props.plan?.sugestoes?.length ?? 0) >= 2 || Boolean(props.plan?.translated && props.plan?.sugestoes?.length);
  if ((group || hasCurated) && !props.readMissed) {
    return <RelationChoice {...props} />;
  }
  return props.askField && !group && !props.readMissed ? <TermOrbit {...props} /> : <TermTree {...props} />;
}

/** Um termo: as órbitas dele; as sugestões do glossário com o termo dentro («Recin grupal») já estão na família; as
 *  de outro conceito viram uma linha «Você quis dizer…?», que troca o termo do centro.
 *  1.4.157: com a leitura da IA (uma pergunta ou um contexto sobre um conceito), as órbitas são do conceito que ela
 *  leu, não da frase digitada; o botão segue a leitura, e a frase como digitada fica num link. */
function TermOrbit({ typed, options, typedFirst, unit, searchType, onHybrid, plan, onPick, onPlan, onCancel, sources, cache, familyMax, controls, researchMode }: Props) {
  const read = plan?.term;  // o conceito que a IA leu
  const base = read ?? typed;
  const own = (t: string) => fold(t).includes(fold(base));
  const others = options.filter((o) => !own(o.term));
  const extras = options.filter((o) => own(o.term) && fold(o.term) !== fold(base)).map((o) => o.term);
  const main = options.find((o) => o.recommended) ?? options[0];
  // o glossário recomenda outro conceito: ele vem ao centro, e o digitado fica a um clique
  const [center, setCenter] = useState(read ?? (!typedFirst && main && !own(main.term) ? main.term : typed));
  // com a leitura, a frase digitada não é um termo a pôr no centro: ela tem o seu link
  const alts = [...(read ? [read] : [typed]), ...others.map((o) => o.term)].filter((t) => fold(t) !== fold(center));
  const onRead = !!read && fold(center) === fold(read);
  const above = (
    <>
      {controls}
      <div className="mb-7 flex max-w-2xl flex-col items-center gap-3 text-center">
      {plan && (
        <p className="font-serif text-[15.5px] leading-snug text-ink-soft">
          <span className="text-muted">A IA leu:</span> {plan.intencao}
        </p>
      )}
      {alts.length > 0 && (
        <p className="text-[13.5px] text-muted">
          {fold(center) === fold(base) ? "Você quis dizer " : read ? "A IA leu " : "Você digitou "}
          {alts.slice(0, 3).map((t, i) => (
            <span key={t}>
              {i > 0 && (i === Math.min(alts.length, 3) - 1 ? " ou " : ", ")}
              <button type="button" onClick={() => setCenter(t)}
                className="font-serif text-[15px] text-ink italic underline decoration-[var(--line-strong)] underline-offset-4 hover:decoration-ink">
                {t}
              </button>
            </span>
          ))}
          {fold(center) === fold(base) ? "?" : ""}
        </p>
      )}
      {read && (
        <button type="button" onClick={() => onPick(typed, undefined, { scope: "literal" })}
          className="text-[12.5px] text-muted underline decoration-muted/40 underline-offset-2 hover:text-ink">
          Pesquisar a frase como digitada: «{typed}»
        </button>
      )}
      {unit && !read && <UnitNote typed={typed} unit={unit} onPick={onPick} searchType={searchType} onHybrid={onHybrid} />}
    </div>
    </>
  );
  return (
    <PorteiraShell heading="O que vamos estudar?" label="Escolher o que a pesquisa estuda" onCancel={onCancel}>
      <OrbitChoice key={center} term={center} sources={sources} cache={cache} familyMax={familyMax} onHybrid={onHybrid}
        formsUnused={formsUnused({ researchMode, searchType: searchType ?? "hybrid" })} extras={fold(center) === fold(base) ? extras : []}
        onAnswer={(a, h) => (onRead && onPlan && fold(h) === fold(read!) ? onPlan(a) : onPick(h || center, undefined, a))} above={above} />
    </PorteiraShell>
  );
}

/** A locução lida como unidade: quantos parágrafos a usam (com as suas formas) e as partes a um clique. */
function UnitNote({ typed, unit, onPick, searchType, onHybrid }: {
  typed: string; unit: Cohesion; onPick: Props["onPick"]; searchType?: Props["searchType"]; onHybrid?: () => void;
}) {
  const parts = unit.parts.map((p) => p.term);
  const forms = (unit.forms ?? []).slice(0, 3);
  return (
    <span className="block text-[12.5px] text-muted">
      Expressão do corpus: «{typed}» em {unit.phrase.toLocaleString("pt-BR")} parágrafo{unit.phrase === 1 ? "" : "s"} das obras marcadas
      {forms.length > 0 && <>, contadas as formas {forms.map((f) => `«${f}»`).join(", ")}</>}.{" "}
      {parts.length > 1 && (
        <button type="button" onClick={() => onPick(parts.join(" e "), "each")}
          className="underline decoration-muted/40 underline-offset-2 hover:text-ink">
          Estudar as partes separadas ({parts.join(" e ")})
        </button>
      )}
      {searchType === "lexical" && onHybrid && (
        <span className="mt-1 block">
          Só a busca léxica acha a expressão escrita; os trechos que dizem o mesmo com outras palavras vêm da semântica.{" "}
          <button type="button" onClick={onHybrid}
            className="underline decoration-muted/40 underline-offset-2 hover:text-ink">
            Usar a busca Híbrida
          </button>
        </span>
      )}
    </span>
  );
}

/** A árvore de caminhos: vários conceitos (cada um, a relação, a frase) ou a leitura da IA de uma relação. */
function TermTree({
  typed, options, typedFirst, typedReason, multi, cohesion, joined, unit, searchType, onHybrid, plan, onPick, onPlan, onPlanAll, onCancel, preview, presence,
  askField, readMissed, onRetry, sources, cache,
}: Props) {
  const pv = (t: string) => preview?.[t.toLowerCase()];
  const fmt = (n: number) => n.toLocaleString("pt-BR");
  const pars = (n: number) => `${fmt(n)} parágrafo${n === 1 ? "" : "s"}`;
  const docsOf = (p: string) => cohesion?.parts.find((x) => x.term.toLowerCase() === p.toLowerCase())?.docs;
  const group = !!multi?.length || plan?.mode === "relation";
  const [scope, setScope] = useState<"campo" | "literal">("campo");
  const ans = (s?: FieldAnswer["scope"]): FieldAnswer | undefined => (askField ? { scope: s ?? (group ? scope : "campo") } : undefined);
  // 1.5.037 (ADR 0003, etapa 4): vários conceitos com a ideia: antes de pesquisar, o campo de cada um
  const [confirm, setConfirm] = useState<{ concepts: string[]; action: string; go: (cs: ConceptAnswer[]) => void } | null>(null);
  const viaConfirm = (concepts: string[], action: string, go: (a?: FieldAnswer) => void) => () => {
    const a = ans();
    if (a?.scope === "campo" && concepts.length > 1) setConfirm({ concepts, action, go: (cs) => go({ ...a, concepts: cs }) });
    else go(a);
  };
  // ambíguo: a frase digitada também é plausível como unidade, e vem primeiro
  const typedLeads = !!multi?.length && cohesion?.kind === "ambiguous";
  const few = plan?.mode === "relation" && plan.together != null && plan.together < 5;
  const more = few && plan!.togetherAll != null && plan!.togetherAll > plan!.together!;
  const chips = (list: string[], joint: boolean) => (
    <div className="flex flex-wrap items-start gap-1.5">
      {list.map((p, i) => (
        <span key={p} className="flex items-start gap-1.5">
          {joint && i > 0 && <span className="pt-1 font-serif text-[14px] text-[var(--tone)]">+</span>}
          <Term p={pv(p)} hint={!joint && docsOf(p) != null ? pars(docsOf(p)!) : undefined}>{p}</Term>
        </span>
      ))}
    </div>
  );

  const planBranch: Branch | null = plan ? {
    key: "plan", tone: "teal", icon: <Lightbulb size={16} />, kicker: PLAN_LABEL[plan.tipo],
    title: plan.mode === "relation" ? plan.conceitos.join(" + ") : plan.term,
    explain: "",
    body: (
      <div className="space-y-2">
        <p className="line-clamp-3 leading-snug text-ink-soft">{plan.intencao}</p>
        {chips(plan.conceitos, plan.mode === "relation")}
        <PlanFocus plan={plan} />
        {few && (
          <p className="rounded-lg bg-[var(--tone-clay-bg)] px-2.5 py-1.5 leading-snug text-[var(--tone-clay-fg)]">
            {plan.together === 0 ? "Nenhum parágrafo das obras marcadas reúne os conceitos"
              : `Só ${pars(plan.together!)} das obras marcadas ${plan.together === 1 ? "reúne" : "reúnem"} os conceitos`}
            : a relação será lida sobretudo do que as obras dizem de cada um.
          </p>
        )}
      </div>
    ),
    recommended: true, action: "Seguir a leitura",
    onPick: plan.mode === "relation" ? viaConfirm(plan.conceitos, "Seguir a leitura", (a) => onPlan?.(a)) : () => onPlan?.(ans()),
    secondary: askField && plan.mode !== "relation" ? { label: "só o termo", onPick: () => onPlan?.({ scope: "literal" }) } : undefined,
  } : null;

  let branches: Branch[];
  if (multi?.length) {
    const list = multi.slice(0, -1).join(", ") + " e " + multi[multi.length - 1];
    const each: Branch = {
      key: "each", tone: "sage", icon: <Layers size={16} />, kicker: "Cada um e juntos", title: list,
      explain: "Cada conceito por si (compreensão, seções, termos associados) e a relação deles onde aparecem juntos.",
      body: chips(multi, false), goodFor: "comparar e relacionar conceitos", recommended: !plan && !typedLeads,
      action: "Pesquisar assim", onPick: viaConfirm(multi, "Pesquisar cada um e juntos", (a) => onPick(typed, "each", a)),
    };
    const relation: Branch = {
      key: "relation", tone: "sky", icon: <GitMerge size={16} />, kicker: "Só a relação", title: multi.join(" + "),
      explain: cohesion?.sparse
        ? `Só ${cohesion.together === 1 ? "1 parágrafo reúne" : `${fmt(cohesion.together)} parágrafos reúnem`} os conceitos: pouca base para a relação.`
        : "Só os parágrafos que reúnem os conceitos, sem as seções de cada um.",
      body: <>{chips(multi, true)}{cohesion && <p className="mt-1 text-muted">juntos em {pars(cohesion.together)}</p>}</>,
      goodFor: "como os conceitos se articulam", action: "Pesquisar assim",
      onPick: viaConfirm(multi, "Pesquisar a relação", (a) => onPick(typed, "relation", a)),
    };
    const phrase: Branch = {
      key: "phrase", tone: "neutral", icon: <PenLine size={16} />, kicker: joined ? "Expressão" : "A frase como um termo", title: <>«{typed}»</>,
      explain: !cohesion ? "A frase inteira como um termo só; costuma não existir assim no corpus."
        : cohesion.phrase > 0 ? `A frase inteira como um termo só: aparece literalmente em ${pars(cohesion.phrase)}.`
          : "A frase inteira como um termo só. Ela não aparece assim nas obras.",
      body: <FormsLine p={pv(typed)} />, goodFor: "expressões fixas do corpus", recommended: !plan && typedLeads,
      action: "Pesquisar assim", onPick: () => onPick(typed, "single", ans()),
    };
    branches = typedLeads ? [phrase, each, relation] : [each, relation, phrase];
  } else {
    const main = options.find((o) => o.recommended) ?? options[0];
    const typedRec = !plan && (!!typedFirst || !options.length);
    const own: Branch[] = [{
        key: "typed", tone: "neutral", icon: <PenLine size={16} />, kicker: "Como digitado", title: <>«{typed}»</>,
        explain: readMissed ? "A frase inteira como um termo só, sem a leitura da IA." : !typedFirst ? "A expressão como foi digitada." : typedReason === "contextual"
          ? "As sugestões do glossário são entradas contextuais, não conferidas no corpus: o digitado segue como padrão."
          : "A IA julgou que o termo digitado já é o próprio conceito.",
        body: <FormsLine p={pv(typed)} />, goodFor: "estudar o termo como você o escreveu", recommended: typedRec,
        // sem a leitura, a frase não tem campo a escolher nas órbitas: segue literal
        action: "Pesquisar este", onPick: () => onPick(typed, undefined, readMissed && askField ? { scope: "literal" } : undefined),
      }];
    const opts = main ? [main, ...options.filter((o) => o !== main)] : [];
    const optBranches = opts.map((o): Branch => {
      const t = o.kind === "synonym" ? KIND_TEXT.synonym : o.contextual ? KIND_TEXT.contextual : KIND_TEXT.glossary;
      return {
        key: `opt-${o.term}`, tone: o.kind === "synonym" ? "lav" : "sky",
        icon: o.kind === "synonym" ? <Sparkles size={16} /> : <BookMarked size={16} />,
        kicker: o.kind === "synonym" ? "Sinônimo no corpus" : "Glossário", title: o.term, explain: t.explain,
        body: <>{o.note && <p className="line-clamp-3 leading-snug text-ink-soft">{o.note}</p>}<FormsLine p={pv(o.term)} /></>,
        goodFor: t.goodFor, recommended: !plan && !typedFirst && o === main,
        action: askField ? "Estudar a ideia" : "Pesquisar este", onPick: () => onPick(o.term, undefined, ans("campo")),
        secondary: askField ? { label: "só o termo", onPick: () => onPick(o.term, undefined, { scope: "literal" }) } : undefined,
      };
    });
    branches = askField || typedRec ? [...own, ...optBranches] : [...optBranches.slice(0, 1), ...own, ...optBranches.slice(1)];
  }
  if (planBranch) branches = [planBranch, ...branches];

  const docs = presence?.docs;
  const rootNote = multi?.length ? (
    <>
      {joined ? "junta" : "reúne"} {multi.length} conceitos do corpus
      {cohesion && <> · a frase exata em {pars(cohesion.phrase)}; os conceitos juntos em {pars(cohesion.together)}</>}
      {typedLeads && <span className="block">A frase pode ser a própria unidade: confira antes de separar.</span>}
      {cohesion?.sparse && <span className="block">Quase não aparecem juntos: estudar cada um é o caminho mais seguro.</span>}
    </>
  ) : (
    <>
      {readMissed ? "A leitura da IA não respondeu a tempo." : plan ? "A IA leu a consulta: confirme ou escolha outro caminho." : docs != null ? `aparece em ${pars(docs)} nas obras marcadas` : ""}
      {!plan && options.length > 0 && <span className="block">O corpus também conhece o termo sob outra forma.</span>}
      {unit && !plan && <span className="mt-1 block"><UnitNote typed={typed} unit={unit} onPick={onPick} searchType={searchType} onHybrid={onHybrid} /></span>}
      {!group && presence && presence.docs > 0 && presence.docs < 30 && (
        <span className="mt-1 block text-[var(--tone-clay-fg)]">
          Termo raro{presence.corpus > presence.docs ? ` (${pars(presence.corpus)} no corpus todo)` : ""}: a base lê também os sinônimos e a busca semântica dele.
        </span>
      )}
    </>
  );
  const toggle = askField && group ? (
    <div className="flex flex-wrap items-center justify-center gap-1.5 text-[12.5px]">
      <span className="text-muted">Estudar:</span>
      {(["campo", "literal"] as const).map((v) => (
        <button key={v} type="button" onClick={() => setScope(v)}
          className={cx("rounded-full border px-3 py-1", scope === v
            ? "border-[var(--tone-sage-bd)] bg-[var(--tone-sage-bg)] font-semibold text-[var(--tone-sage-fg)]"
            : "border-line text-muted hover:text-ink")}>
          {v === "campo" ? "a ideia de cada conceito" : "só os termos"}
        </button>
      ))}
    </div>
  ) : undefined;

  if (confirm) {
    return (
      <PorteiraShell heading="O que vamos estudar?" label="Confirmar o campo de cada conceito" onCancel={onCancel}>
        <ConceptsConfirm concepts={confirm.concepts} sources={sources} cache={cache} action={confirm.action}
          frame={plan ? <><span className="text-muted">A IA leu:</span> {plan.intencao}</> : undefined}
          onConfirm={confirm.go} onBack={() => setConfirm(null)} />
      </PorteiraShell>
    );
  }
  return (
    <PorteiraTree label={multi?.length ? "Escolher como pesquisar os conceitos" : "Escolher o termo a pesquisar"}
      heading={group || plan ? "Como vamos pesquisar?" : askField ? "O que vamos estudar?" : "Qual termo vamos pesquisar?"}
      root={<>«{typed}»</>} rootNote={rootNote} extra={toggle} branches={branches} onCancel={onCancel}
      below={readMissed && onRetry ? (
        <div className="mt-4 text-center">
          <button type="button" onClick={onRetry}
            className="rounded-full border border-[var(--tone-teal-bd)] px-3.5 py-1.5 text-[13px] text-[var(--tone-teal-fg)] hover:bg-[var(--tone-teal-bg)]">
            Tentar a leitura da IA de novo
          </button>
        </div>
      ) : more && onPlanAll ? (
        <div className="mt-4 text-center">
          <button type="button" onClick={() => onPlanAll(ans())}
            className="rounded-full border border-[var(--tone-clay-bd)] px-3.5 py-1.5 text-[13px] text-[var(--tone-clay-fg)] hover:bg-[var(--tone-clay-bg)]">
            Pesquisar a leitura da IA em todas as obras · {pars(plan!.togetherAll!)} com os conceitos juntos
          </button>
        </div>
      ) : undefined} />
  );
}
