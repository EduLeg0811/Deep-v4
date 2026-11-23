import { Brain, Check, ChevronDown, ChevronsDownUp, ChevronsUpDown, Cpu, Database, DoorOpen, GitBranch, Info, LayoutGrid, Library, List, Minus, PenLine, Plus, RotateCcw, Search } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import type { EncMode, GlossaryMode, Options, Settings, ShowcaseMode } from "../lib/types";
import { toneVars, type Tone } from "../lib/tones";
import { ENC_INDEX, hiddenEnc, menuSources, NO_SOURCES, shortSourceLabel } from "../lib/config";
import { AI_ROLES, allRoles, effortsFor, fitToOptions, PERFIS, resetRoles, useStoredState } from "../lib/settings";
import { VIEW_MODES } from "../lib/viewMode";
import { ALL_TABS, BLOCO_CARDS, CHOICE_TABS, ESSENTIAL_TABS, tabsOf, type ChoiceTab } from "../lib/tabs";
import { cx, InfoTip, Segmented } from "./ui";

type CardId = "sources" | "porteira" | "search" | "list" | "comp" | "tabs" | "base" | "writing" | "extra" | "models";
const PROFILE_KEYS: readonly (keyof Settings)[] = [
  ...AI_ROLES.flatMap(({ model, effort }) => [model, effort]),
  "interdisciplinar", "interWebSearch", "blocosConferencia", "cardsBlocos", "tabs", "aiCanon",
];

/** Ajustes de cada card (com o nome curto): o ponto no título acende quando algum difere do padrão. Os cards seguem
 * a ordem da pesquisa: fontes, porteira (antes da busca), busca, lista exibida, base canônica (o que a IA lê), redação
 * e abas extras. */
const CARD_KEYS: Record<CardId, [keyof Settings, string][]> = {
  sources: [["sources", "obras"], ["encMode", "Enciclopédia"], ["glossaryMode", "glossário"]],
  porteira: [["porteiraMode", "conferência do termo"], ["termScope", "o que estudar"], ["familyMax", "formas da família"]],
  search: [
    ["searchType", "tipo"], ["lexicalMatch", "correspondência"], ["lexicalStem", "prefixo"],
    ["semanticMinScore", "similaridade"], ["semanticGlossaryContext", "sentido do glossário"],
  ],
  comp: [
    ["cardsBlocos", "cards"], ["interdisciplinar", "Relações Interdisciplinares"], ["blocosConferencia", "conferência"],
    ["earlyCore", "definição antecipada"], ["interWebSearch", "web"], ["interModel", "modelo web"], ["interEffort", "esforço web"],
  ],
  tabs: [["tabs", "abas"]],
  list: [["lexicalPerSource", "trechos por obra"], ["ordering", "quais mostrar"], ["displayOrder", "ordem"], ["viewMode", "exibição"]],
  base: [
    ["aiPool", "avaliados por obra"], ["aiTotal", "teto somado"], ["aiCanonCut", "corte da nota"], ["aiCanon", "trechos na base"],
  ],
  writing: [["compItems", "itens por lista"], ["comparisonTables", "tabelas"]],
  extra: [
    ["showcaseTotal", "vitrines"], ["showcaseMode", "origem das vitrines"], ["showcaseCut", "corte das vitrines"],
    ["thesaurusRelated", "Thesaurus"], ["llmCache", "cache"],
  ],
  models: [
    ...AI_ROLES.filter((r) => r.id !== "web").flatMap((r): [keyof Settings, string][] => [[r.model, r.name], [r.effort, r.name]]),
  ],
};

/** Nomes do esforço de raciocínio (o valor enviado à OpenAI segue em inglês). */
const EFFORT_LABELS: Record<string, string> = { none: "nenhum", low: "baixo", medium: "médio", high: "alto" };

type RoleId = (typeof AI_ROLES)[number]["id"];
const ROLE_BY_ID = Object.fromEntries(AI_ROLES.map((r) => [r.id, r])) as Record<RoleId, (typeof AI_ROLES)[number]>;

/** Ajuste «Abas» (1.5.039): quais abas a pesquisa produz, além das essenciais (os Blocos têm o Ajuste deles); desmarcar
 *  uma aba poupa as chamadas à IA e a carga dela. */
function TabsChoice({ value, onChange, corpus, tables }: {
  value: ChoiceTab[]; onChange: (v: ChoiceTab[]) => void; corpus: boolean; tables: boolean;
}) {
  const choices = corpus ? CHOICE_TABS.filter((t) => t.id === "verbetes" || t.id === "pensatas") : CHOICE_TABS;
  const ids = choices.map((t) => t.id);
  const on = new Set(value);
  const count = ids.filter((t) => on.has(t)).length;
  const flip = (id: ChoiceTab) => onChange(ids.filter((t) => (t === id ? !on.has(t) : on.has(t))));
  const btn = "rounded-md px-1.5 py-0.5 text-[11px] text-[var(--tone)] hover:bg-[var(--tone-bg)] disabled:opacity-40";
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11.5px] text-muted">{count} de {ids.length} marcadas</span>
        <span className="flex gap-1">
          <button type="button" className={btn} disabled={count === ids.length} onClick={() => onChange(ids)}>Todas</button>
          <button type="button" className={btn} disabled={!count} onClick={() => onChange([])}>Nenhuma</button>
        </span>
      </div>
      <ul className="space-y-0.5">
        {choices.map((t) => (
          <li key={t.id}>
            <label className="flex cursor-pointer items-start gap-2 rounded-md px-1 py-0.5 hover:bg-[var(--tone-bg)]/50">
              <input type="checkbox" checked={on.has(t.id)} onChange={() => flip(t.id)} className="mt-[3px] accent-[var(--tone)]" />
              <span className="min-w-0 text-[12.5px] leading-snug">
                <span className="text-ink">{t.label}</span>
                <span className="block text-[11px] text-muted">{t.hint}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      <p className="flex items-start gap-1.5 text-[11px] leading-snug text-muted">
        <Check size={11} className="mt-[2px] shrink-0" aria-hidden />
        <span>{corpus ? "O Caderno Megacons usa os trechos encontrados e as vitrines que você marcar." :
          <>Abas essenciais: {ESSENTIAL_TABS.map((t) => t.label).join(", ")}. Em «A e B», inclui Relação{tables ? " e Tabelas comparativas" : ""}.</>}</span>
      </p>
    </div>
  );
}

/** Os Blocos (1.6.000, ADR 0005; 1.6.015: antes «Compreensão»): os cards montados dos blocos, escolhidos um a um. Cada card desmarcado poupa os
 *  lotes dos blocos dele, e o bloco pode ser gerado depois, na própria aba. */
/** 1.6.014: `cardsBlocos` = ["nenhum"] desliga os blocos (backend planejador.NENHUM). */
export const CARDS_NENHUM = "nenhum";

function CardsChoice({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const all = BLOCO_CARDS.map((c) => c.id);
  const none = value.length === 1 && value[0] === CARDS_NENHUM;
  const on = new Set(none ? [] : ["sintese", ...(value.length ? value : all)]);  // a Síntese, fixa fora do «Nenhum»
  const flip = (id: string) => {
    const next = all.filter((c) => (c === id ? !on.has(c) : on.has(c)));
    onChange(next.length === all.length ? [] : next);  // todos = vazio (o padrão)
  };
  // 1.6.015: o mesmo cabeçalho do Ajuste «Abas» (contagem à esquerda, Todos / Nenhum à direita)
  const btn = "rounded-md px-1.5 py-0.5 text-[11px] text-[var(--tone)] hover:bg-[var(--tone-bg)] disabled:opacity-40";
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11.5px] text-muted">{on.size} de {all.length} marcados</span>
        <span className="flex gap-1">
          <button type="button" className={btn} disabled={value.length === 0} onClick={() => onChange([])}>Todos</button>
          <button type="button" className={btn} disabled={none} onClick={() => onChange([CARDS_NENHUM])}>Nenhum</button>
        </span>
      </div>
      <ul className="space-y-0.5" aria-label="Cards dos blocos">
        {BLOCO_CARDS.map((c) => (
          <li key={c.id}>
            <label className={cx("flex items-start gap-2 rounded-md px-1 py-0.5", c.fixed && !none ? "" : "cursor-pointer hover:bg-[var(--tone-bg)]/50")}>
              <input type="checkbox" checked={c.fixed ? !none : on.has(c.id)} disabled={c.fixed && !none}
                onChange={() => (c.fixed ? onChange([c.id]) : none ? onChange([c.id]) : flip(c.id))}
                className="mt-[3px] accent-[var(--tone)]" />
              <span className="min-w-0 text-[12.5px] leading-snug">
                <span className="text-ink">{c.label}</span>
                <span className="block text-[11px] text-muted">{c.fixed && !none ? `${c.hint} · sempre (a lente dos outros)` : c.hint}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      <p className="text-[11px] leading-snug text-muted">
        {none
          ? "Sem blocos: nem a ficha do trecho nem os cards (o Foco, o Mapa e as relações do Grafo ficam sem eles; na relação «A e B», a Síntese de cada conceito sai mesmo assim). Para gerar depois, refaça a pesquisa."
          : "Etimologia, Sinônimos, Terminologia e Remissiologia vêm das abas Terminologia, Neologia, Verbetes e Pensatas, sem custo próprio. Um card desmarcado pode ser gerado depois, na própria aba."}
      </p>
    </div>
  );
}

function same(a: unknown, b: unknown): boolean {
  const k = (v: unknown) => JSON.stringify(Array.isArray(v) ? [...v].sort() : v ?? null);
  return k(a) === k(b);
}

function Group({ tone, icon, title, summary, changed, open, onToggle, children }: {
  tone: Tone; icon: ReactNode; title: string; summary?: string; changed: string[]; open: boolean; onToggle: () => void; children: ReactNode;
}) {
  return (
    <section style={toneVars(tone)} className="rounded-xl border border-line bg-surface/70 px-2.5 py-2">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className={cx("flex w-full items-center gap-1.5 text-left text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase", open && "mb-2")}
      >
        <span className="grid size-5 shrink-0 place-items-center rounded-md bg-[var(--tone-bg)]">{icon}</span>
        <span className="truncate">{title}</span>
        {changed.length > 0 && (
          <span
            title={`Diferente do padrão: ${changed.join(", ")}`}
            aria-label={`${changed.length} ${changed.length === 1 ? "ajuste diferente" : "ajustes diferentes"} do padrão`}
            className="size-1.5 shrink-0 rounded-full bg-[var(--tone)]"
          />
        )}
        {!open && summary && (
          <span className="ml-auto truncate text-[10.5px] font-normal tracking-normal text-muted normal-case">
            {summary}
          </span>
        )}
        <ChevronDown size={13} className={cx("shrink-0 opacity-60 transition-transform", !open && !summary && "ml-auto", !open && "-rotate-90")} />
      </button>
      {open && <div className="space-y-2">{children}</div>}
    </section>
  );
}

/** Divisão dentro de um card (ex.: Léxica × Semântica): o nome e, se houver, o ⓘ. */
function SubHead({ title, info }: { title: string; info?: ReactNode }) {
  return (
    <div className="border-b border-line/70 pt-1 pb-0.5 text-[10px] font-semibold tracking-wide text-[var(--tone)] uppercase first:pt-0">
      {title}
      {info && <span className="ml-0.5 inline-block align-middle normal-case"><InfoTip label={`Sobre: ${title}`}>{info}</InfoTip></span>}
    </div>
  );
}

/** Nome do ajuste, com o ⓘ quando há o que explicar. */
function Label({ label, info }: { label: string; info?: ReactNode }) {
  return (
    <span className="min-w-0 text-[12px] leading-tight text-ink-soft">
      {label}
      {info && <span className="ml-0.5 inline-block align-middle"><InfoTip label={`Sobre: ${label}`}>{info}</InfoTip></span>}
    </span>
  );
}

/** Nome à esquerda, controle à direita, na mesma linha. */
function Row({ label, info, children }: { label: string; info?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-7 items-center justify-between gap-1.5">
      <Label label={label} info={info} />
      <div className="shrink-0">{children}</div>
    </div>
  );
}

/** Nome em cima e controle na largura toda (seletores de 3 ou mais opções). */
function Block({ label, info, aside, children }: { label: string; info?: ReactNode; aside?: ReactNode; children: ReactNode }) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <Label label={label} info={info} />
        {aside}
      </div>
      {children}
    </div>
  );
}

function Switch({ label, info, checked, onChange }: { label: string; info?: ReactNode; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <Row label={label} info={info}>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        onClick={() => onChange(!checked)}
        className={cx("relative block h-6 w-10 rounded-full transition-colors", checked ? "bg-[var(--tone)]" : "bg-line-strong")}
      >
        <span className={cx("absolute left-1 top-1 size-4 rounded-full bg-white shadow-sm transition-transform", checked && "translate-x-4")} />
      </button>
    </Row>
  );
}

function Stepper({ label, value, min, max, step = 1, onChange }: {
  label: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void;
}) {
  const clamp = (v: number) => Math.max(min, Math.min(max, v));
  // o texto digitado fica livre enquanto a caixa tem o foco; o valor só é conferido ao sair dela ou com Enter
  const [draft, setDraft] = useState<string | null>(null);
  const commit = () => {
    if (draft === null) return;
    const n = Number(draft.replace(",", "."));
    if (draft.trim() && Number.isFinite(n)) {
      const snapped = step > 1 ? min + Math.round((n - min) / step) * step : Math.round(n);
      const v = clamp(snapped);
      if (v !== value) onChange(v);
    }
    setDraft(null);
  };
  return (
    <div className={cx("flex h-7 items-center rounded-lg border border-line bg-paper", max >= 10000 ? "w-[96px]" : "w-[84px]")}>
      <button type="button" aria-label={`Diminuir ${label}`} onClick={() => onChange(clamp(value - step))} className="h-full px-1.5 text-muted hover:text-ink">
        <Minus size={12} />
      </button>
      <input
        type="text"
        inputMode="numeric"
        value={draft ?? String(value)}
        onFocus={(e) => { setDraft(String(value)); e.currentTarget.select(); }}
        onChange={(e) => setDraft(e.target.value.replace(/[^\d.,-]/g, ""))}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
          else if (e.key === "Escape") { e.preventDefault(); setDraft(null); }
        }}
        aria-label={`${label} (${min}–${max})`}
        className="w-full min-w-0 bg-transparent text-center text-[12.5px] font-semibold tabular-nums"
      />
      <button type="button" aria-label={`Aumentar ${label}`} onClick={() => onChange(clamp(value + step))} className="h-full px-1.5 text-muted hover:text-ink">
        <Plus size={12} />
      </button>
    </div>
  );
}

/** Régua na largura toda, com o valor ao lado do nome. */
function Range({ value, min, max, step, shown, onChange, label, info }: {
  value: number; min: number; max: number; step: number; shown: string; onChange: (v: number) => void; label: string; info?: ReactNode;
}) {
  return (
    <Block label={label} info={info} aside={<span className="text-[11.5px] font-semibold tabular-nums text-ink-soft">{shown}</span>}>
      <input type="range" min={min} max={max} step={step} value={value} aria-label={label}
        onChange={(e) => onChange(Number(e.target.value))} className="block w-full accent-[var(--tone)]" />
    </Block>
  );
}

function MiniSelect<T extends string>({ value, options, onChange, label, className }: {
  value: T; options: readonly { value: T; label: string }[]; onChange: (v: T) => void; label: string; className?: string;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value as T)}
      className={cx("h-7 min-w-0 rounded-lg border border-line bg-paper px-1.5 text-[11.5px] text-ink outline-none focus:border-[var(--tone-bd)]", className)}
    >
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}

const GLOSSARY_MODES: { value: GlossaryMode; label: string }[] = [
  { value: "off", label: "Desligado" },
  { value: "canonical", label: "Canônicas" },
  { value: "full", label: "Completo" },
];

/** Glossário do MainServer (a versão ativa nele): modo de uso e a lista das definições que o corpus não sustentou. */
function GlossaryFields({ mode, onMode }: { mode: GlossaryMode; onMode: (v: GlossaryMode) => void }) {
  const [review, setReview] = useState<number | null>(null);
  useEffect(() => {
    api.glossaryReview().then((r) => setReview(r.items.length)).catch(() => setReview(null));
  }, []);
  return (
    <>
      <Block
        label="Uso do glossário"
        info={<>
          <b>Desligado:</b> o sentido do termo vem só dos parágrafos das obras que o definem (a IA os escolhe entre até 200).<br />
          <b>Canônicas:</b> prioriza definições literais verificadas no corpus, com autoria e citação; textos sem comprovação ficam de fora.<br />
          <b>Completo:</b> permite as definições disponíveis na versão escolhida; no glossário anterior, inclui redações de IA sem validação.
        </>}
        aside={!!review && (
          <a href={api.glossaryReviewCsv} title="Definições que o corpus não sustentou (CSV)"
            className="text-[11px] text-[var(--tone)] hover:underline">revisão ({review})</a>
        )}
      >
        <Segmented full compact value={mode} onChange={onMode} options={GLOSSARY_MODES} />
      </Block>
    </>
  );
}

export function SettingsPanel({
  options,
  settings,
  setSettings,
  defaults,
  advanced,
  onAdvanced,
  onRestore,
  onOpenCorpus,
}: {
  options: Options | null;
  settings: Settings;
  setSettings: (s: Settings) => void;
  defaults: Settings;
  /** Modo Avançado (o estado fica no App: a caixa de pesquisa também o usa). */
  advanced: boolean;
  onAdvanced: (advanced: boolean) => void;
  /** Chamado depois de "Restaurar padrões". */
  onRestore?: () => void;
  /** Abre o Mapa de Continuidade do Corpus no painel principal. */
  onOpenCorpus?: () => void;
}) {
  // cards dos ajustes: todos recolhidos ao abrir (não persiste)
  const [open, setOpen] = useState<Partial<Record<CardId, boolean>>>({ sources: true }); // só Obras abre já expandido
  const changed = (id: CardId) =>
    [...new Set(CARD_KEYS[id].filter(([k]) => !same(settings[k] ?? defaults[k], defaults[k])).map(([, name]) => name))];
  const gp = (id: CardId) => ({ open: !!open[id], changed: changed(id), onToggle: () => setOpen((o) => ({ ...o, [id]: !o[id] })) });
  const corpus = settings.researchMode === "corpus";
  const [profileInfo, setProfileInfo] = useState(false);
  const [personalized, setPersonalized] = useStoredState<Partial<Settings> | null>("dr.personalizedProfile", null);
  const [feedback, setFeedback] = useState<{ message: string; previous: Settings; applied: Settings; restore: boolean } | null>(null);
  const apply = (next: Settings, message: string, restore = false) => {
    setSettings(next);
    setFeedback({ message, previous: settings, applied: next, restore });
  };
  const undo = feedback && (Object.keys(settings) as (keyof Settings)[]).every((key) => same(settings[key], feedback.applied[key]));
  const feedbackNotice = undo && (
    <div className="flex items-center justify-between gap-2 rounded-lg bg-line/40 px-2 py-1 text-[11px] text-ink">
      <span role="status">{feedback.message}</span>
      <button type="button" className="min-h-6 font-medium text-clay hover:underline" onClick={() => {
        setSettings(feedback.previous);
        setFeedback(null);
      }}>Desfazer</button>
    </div>
  );
  const profile = PERFIS.find((pf) => {
    const next = pf.aplicar(settings, options);
    return (Object.keys(next) as (keyof Settings)[]).every((key) => same(next[key], settings[key]));
  });
  const chooseProfile = (pf: (typeof PERFIS)[number]) => {
    if (!profile) setPersonalized(Object.fromEntries(PROFILE_KEYS.map((key) => [key, settings[key]])));
    setFeedback(null);
    setSettings(pf.aplicar(settings, options));
  };
  const choosePersonalized = () => {
    if (!profile || !personalized) return;
    const next = { ...settings, ...personalized };
    setFeedback(null);
    setSettings(options ? fitToOptions(next, options) : next);
  };
  const groupIds: CardId[] = corpus ? ["sources", "porteira", "search", "list", "tabs", "extra", "models"]
    : advanced ? ["sources", "porteira", "search", "list", "comp", "tabs", "base", "writing", "extra", "models"]
      : ["sources", "porteira", "search", "list", "comp", "tabs"];
  const allOpen = groupIds.every((g) => open[g]);
  const toggleAll = () => setOpen(Object.fromEntries(groupIds.map((g) => [g, !allOpen])));
  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setSettings({ ...settings, [k]: v });
  const allSources = options?.sources ?? [];
  const noneSelected = settings.sources.includes(NO_SOURCES);
  const selected = noneSelected ? [] : settings.sources.length ? settings.sources : allSources.map((s) => s.indexId);
  const enc = settings.encMode ?? "all";
  const hidden = hiddenEnc(enc);
  const toggleSource = (id: string) => {
    const base = selected.filter((x) => !hidden.includes(x)); // a Enciclopédia oculta não fica marcada às escondidas
    const next = base.includes(id) ? base.filter((x) => x !== id) : [...base, id];
    set("sources", next.length === 0 ? [NO_SOURCES] : next.length === allSources.length ? [] : next);
  };
  const selectAllSources = () => {
    if (visibleSources.length) set("sources", visibleSources.map((s) => s.indexId));
  };
  // Autores: trocar a Enciclopédia leva a marcação junto (a que sai marcada passa a que entra)
  const setEnc = (mode: EncMode) => {
    const encIds = Object.values(ENC_INDEX);
    const rest = selected.filter((x) => !encIds.includes(x));
    const next = selected.some((x) => encIds.includes(x)) ? [...rest, ENC_INDEX[mode]] : rest;
    setSettings({ ...settings, encMode: mode, sources: next.length ? next : [NO_SOURCES] });
  };
  const visibleSources = menuSources(allSources, advanced, enc);
  const visibleSelected = visibleSources.filter((s) => selected.includes(s.indexId)).length;
  // os esforços que o modelo escolhido aceita; ao trocar de modelo, o esforço que ele não aceita vira o padrão
  const efforts = (model: string) => effortsFor(options, model).map((e) => ({ value: e, label: EFFORT_LABELS[e] ?? e }));
  const setGroupModel = (roleIds: readonly RoleId[]) => (v: string) => {
    if (v === "__mixed__") return;
    const next: Settings = { ...settings };
    for (const id of roleIds) next[ROLE_BY_ID[id].model] = v;
    setSettings(options ? fitToOptions(next, options) : next);
  };
  const setGroupEffort = (roleIds: readonly RoleId[]) => (v: string) => {
    if (v === "__mixed__") return;
    const next: Settings = { ...settings };
    for (const id of roleIds) next[ROLE_BY_ID[id].effort] = v;
    setSettings(options ? fitToOptions(next, options) : next);
  };
  const models = (options?.models ?? [settings.model]).map((m) => ({ value: m, label: m }));
  const type = settings.searchType;
  const chosenTabs = tabsOf(settings);
  const showcases = chosenTabs.filter((id) => id === "verbetes" || id === "pensatas");
  const webOn = !!settings.interdisciplinar && settings.interWebSearch !== false;
  const hiddenChanges = !advanced && !corpus && (["base", "writing", "extra", "models"] as const).some((id) => changed(id).length);
  const modelFields = (g: (typeof AI_ROLES)[number], label: string = g.name) => {
    const model = settings[g.model] ?? defaults[g.model] ?? "";
    const effort = settings[g.effort] ?? defaults[g.effort] ?? "";
    const modelOptions = models.some((m) => m.value === model) ? models : [{ value: model, label: model }, ...models];
    return (
      <Block key={g.id} label={label} info={corpus ? undefined : g.info}>
        <div className={cx("grid gap-1", corpus ? "grid-cols-1" : "grid-cols-[minmax(0,1fr)_82px]")}>
          <MiniSelect label={`Modelo · ${label}`} value={model} onChange={setGroupModel([g.id])} options={modelOptions} />
          {!corpus && <MiniSelect label={`Esforço · ${label}`} value={effort} onChange={setGroupEffort([g.id])} options={efforts(model)} />}
        </div>
      </Block>
    );
  };

  return (
    <div className="space-y-2 px-3 pb-4 [&_:focus-visible]:outline-2 [&_:focus-visible]:outline-offset-1 [&_:focus-visible]:outline-clay">
      <div className="sticky top-0 z-10 -mx-3 flex items-center justify-between gap-1.5 border-b border-line/70 bg-sidebar/95 px-3 py-1.5 backdrop-blur-xs">
        <div className="flex gap-0.5 rounded-lg bg-paper/80 p-0.5 text-[11px]" role="group" aria-label="Detalhamento dos ajustes">
          {([[false, "Básico"], [true, "Avançado"]] as const).map(([adv, label]) => (
            <button key={label} type="button" aria-pressed={advanced === adv} onClick={() => onAdvanced(adv)}
              className={cx("rounded-md px-2 py-0.5 transition-colors",
                advanced === adv ? "bg-surface font-medium text-ink shadow-xs" : "text-muted hover:text-ink")}>
              {label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-0.5">
          <button
            type="button"
            onClick={() => { apply({ ...defaults }, "Ajustes do modo restaurados", true); onRestore?.(); }}
            title="Restaurar os ajustes padrão deste modo"
            aria-label="Restaurar padrões"
            className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-line/60 hover:text-ink"
          >
            <RotateCcw size={13} />
          </button>
          <button
            type="button"
            onClick={toggleAll}
            title={allOpen ? "Recolher todos" : "Expandir todos"}
            aria-label={allOpen ? "Recolher todos os cards" : "Expandir todos os cards"}
            className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-line/60 hover:text-ink"
          >
            {allOpen ? <ChevronsDownUp size={14} /> : <ChevronsUpDown size={14} />}
          </button>
        </div>
      </div>

      {!corpus && (
        <div className="space-y-1">
          <div className="flex items-center gap-0.5" role="group" aria-label="Perfis de pesquisa">
            {PERFIS.map((pf) => (
              <button key={pf.id} type="button" aria-pressed={profile?.id === pf.id}
                onClick={() => chooseProfile(pf)}
                className={cx("min-h-7 flex-1 rounded-lg border border-line px-0.5 text-[10px] hover:bg-line/50 hover:text-ink",
                  profile?.id === pf.id ? "bg-line/60 font-semibold text-ink" : "text-muted")}>
                {pf.nome}
              </button>
            ))}
            <button type="button" aria-pressed={!profile} disabled={!!profile && !personalized}
              aria-label={hiddenChanges ? "Personalizado. Ajustes do Avançado fora do padrão estão ativos." : undefined}
              title={hiddenChanges ? "Ajustes do Avançado fora do padrão estão ativos" : undefined}
              onClick={choosePersonalized}
              className={cx("relative min-h-7 flex-1 rounded-lg border border-line px-0.5 text-[10px] enabled:hover:bg-line/50 enabled:hover:text-ink disabled:text-muted/70",
                !profile ? "bg-line/60 font-semibold text-ink" : "text-muted")}>
              Personalizado
              {hiddenChanges && <span aria-hidden className="absolute top-0.5 right-0.5 size-1.5 rounded-full bg-clay" />}
            </button>
            <button type="button" aria-label="Sobre os perfis" aria-expanded={profileInfo} aria-controls="research-profiles-info"
              onClick={() => setProfileInfo(!profileInfo)}
              className="grid size-5 shrink-0 place-items-center rounded-full text-muted hover:bg-line/60 hover:text-ink">
              <Info size={13} aria-hidden />
            </button>
          </div>
          <ul id="research-profiles-info" hidden={!profileInfo} className="space-y-1 rounded-lg bg-surface px-2 py-1.5 text-[11px] leading-snug text-muted">
            {PERFIS.map((pf) => <li key={pf.id}><b>{pf.nome}.</b> {pf.info}</li>)}
            <li><b>Personalizado.</b> Aparece quando você altera um ajuste do perfil. Se escolher outro perfil, use este botão para voltar aos seus ajustes personalizados.</li>
          </ul>
        </div>
      )}
      {!feedback?.restore && feedbackNotice}

      <Group tone="fontes" icon={<Library size={11} />} title={`Fontes · ${visibleSelected}/${visibleSources.length || "–"} obras`} {...gp("sources")}>
        <div className="flex flex-wrap gap-1">
          {visibleSources.map((s) => {
            const on = selected.includes(s.indexId);
            return (
              <button
                key={s.indexId}
                type="button"
                aria-pressed={on}
                onClick={() => toggleSource(s.indexId)}
                title={`${s.label} · ${s.records} registros`}
                className={cx(
                  "inline-flex min-h-6 max-w-full items-center gap-1 truncate rounded-full border px-2 py-0.5 text-[11px] transition-colors",
                  on ? "border-line-strong bg-sidebar font-medium text-ink"
                    : "border-line text-muted hover:border-line-strong hover:text-ink",
                )}
              >
                {on && <Check size={10} className="shrink-0 text-ink-soft" aria-hidden />}
                <span className="truncate">{shortSourceLabel(s.label)}</span>
              </button>
            );
          })}
        </div>
        <div className="flex gap-3 text-[11px] text-muted">
          <button type="button" disabled={!visibleSources.length} className="min-h-6 hover:text-ink hover:underline disabled:opacity-50" onClick={selectAllSources}>Todas as obras visíveis</button>
          <button type="button" className="min-h-6 hover:text-ink hover:underline" onClick={() => set("sources", [NO_SOURCES])}>Nenhuma</button>
        </div>
        <SubHead title="Enciclopédia" info={<>
          Que verbetes da Enciclopédia da Conscienciologia entram: <b>WV</b>, só os de Waldo Vieira; <b>Autores</b>, só os dos
          demais autores; <b>Todos</b>, os dois. Vale para a Enciclopédia marcada nas obras (busca, verbetes, Remissiologia e
          grafo); com ela desmarcada, não muda nada.
        </>} />
        <Segmented full compact value={enc} onChange={setEnc}
          options={[
            { value: "wv", label: "WV" },
            { value: "authors", label: "Autores" },
            { value: "all", label: "Todos" },
          ]} />
        {(advanced || corpus) && <>
          <SubHead title="Glossário" />
          <GlossaryFields mode={settings.glossaryMode ?? "canonical"} onMode={(v) => set("glossaryMode", v)} />
        </>}
        {onOpenCorpus && (
          <button
            type="button"
            onClick={onOpenCorpus}
            className="mt-1 flex w-full items-center justify-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-1.5 text-[11.5px] font-medium text-ink-soft transition-colors hover:border-clay/40 hover:text-clay"
          >
            <GitBranch size={12} /> Mapa de Continuidade do Corpus
          </button>
        )}
      </Group>

      {(
        <Group tone="clay" icon={<DoorOpen size={11} />} title="Porteira" {...gp("porteira")}>
          {corpus ? <p className="text-xs text-ink-soft">Grafia. A consulta segue direto para a busca depois da correção.</p> : <>
          {advanced && (
          <Block label="Conferência do termo" info={<>
            O que é conferido no termo antes de a pesquisa começar.<br />
            <b>Grafia:</b> só corrige erros de grafia; sem sinônimos, glossário nem pergunta (mais rápida).<br />
            <b>Variantes:</b> grafia, sinônimos do corpus e glossário; pergunta quando há outra forma.<br />
            Em Variantes, a porteira também:<br />
            · <b>lê a consulta</b> (IA): uma relação («interação recin-recéxis»), um contraponto, um conceito visto por uma
            área ou num contexto, uma pergunta; a busca segue os conceitos dessa leitura;<br />
            · passa ao <b>Orquestrador</b> (gpt-6.1-terra), que decide o que cada aba estuda, as perguntas que a pesquisa
            responde (cada uma escolhe os trechos da base que a respondem) e as lentes das bases temáticas; o código confere cada
            escolha, e sem resposta vale a tabela de regras;<br />
            · com o termo ausente das obras, sugere as <b>formas que o corpus usa</b> para o mesmo conceito (IA com busca
            nos arquivos), cada uma contada nas obras.
          </>}>
            <Segmented full compact value={settings.porteiraMode ?? "variantes"} onChange={(v) => set("porteiraMode", v)}
              options={[
                { value: "grafia", label: "Grafia" },
                { value: "variantes", label: "Variantes" },
              ]} />
          </Block>
          )}
          <Block label="O que estudar" info={<>
            <b>Campo Semântico:</b> a base canônica lê o termo literal, a <b>Família Léxica</b> (derivados do mesmo
            radical — prefixos, sufixos e compostos — no Thesaurus) e o <b>Campo Semântico</b> (sinônimos e equivalentes
            de outros radicais no corpus ou sugeridos pela IA), além da busca semântica pelo sentido.<br />
            <b>Termo literal:</b> apenas a expressão literal e as variantes diretas dela (plural, flexões, siglas).<br />
            <b>Perguntar:</b> a porteira abre os três níveis (<i>Termo literal</i> → <i>Família Léxica</i> →{" "}
            <i>Campo Semântico</i>) para você escolher e ajustar anel por anel.
          </>}>
            <Segmented full compact value={settings.termScope ?? "ask"} onChange={(v) => set("termScope", v)}
              options={[
                { value: "ask", label: "Perguntar" },
                { value: "campo", label: "Campo Semântico" },
                { value: "literal", label: "Termo literal" },
              ]} />
          </Block>
          {advanced && <Row label="Formas da família no funil" info="Quantas formas da Família Léxica (derivados do mesmo radical mostrados na porteira e na camada Família) o funil do backend lê como apoio no Campo Semântico. Na porteira, as excedentes ficam marcadas como «fora do teto». Padrão: 12.">
            <Stepper label="Formas da família no funil" value={settings.familyMax ?? 12} min={1} max={40} onChange={(v) => set("familyMax", v)} />
          </Row>}</>}
        </Group>
      )}

      <Group
        tone="teal"
        icon={<Search size={11} />}
        title="Busca nas obras"
        summary={type === "hybrid" ? "híbrida" : type === "semantic" ? "semântica" : "léxica"}
        {...gp("search")}
      >
        <Block label="Tipo" info={<>
          <b>Léxica:</b> os parágrafos com o termo, ordenados por BM25.<br />
          <b>Semântica:</b> trechos pelo significado do conceito, mesmo sem o termo literal.<br />
          <b>Híbrida:</b> os trechos com o termo e, de complemento, os de mesmo sentido.
        </>}>
          <Segmented full compact value={type} onChange={(v) => set("searchType", v)}
            options={[
              { value: "lexical", label: "Léxica" },
              { value: "semantic", label: "Semântica" },
              { value: "hybrid", label: "Híbrida" },
            ]} />
        </Block>
        {(advanced || corpus) && type !== "semantic" && <>
          <SubHead title="Léxica" />
          <Block label="Correspondência" info="Termo com várias palavras: automática, todas, alguma delas ou a frase exata.">
            <Segmented full compact value={settings.lexicalMatch} onChange={(v) => set("lexicalMatch", v)}
              options={[
                { value: "auto", label: "Auto" },
                { value: "all", label: "Todas" },
                { value: "any", label: "Alguma" },
                { value: "phrase", label: "Frase" },
              ]} />
          </Block>
          <Switch
            label="Prefixo das palavras"
            info="projeção astral → projeç* & astr* (curinga; a frase exata deixa de valer)."
            checked={settings.lexicalStem}
            onChange={(v) => set("lexicalStem", v)}
          />
        </>}

        {(advanced || corpus) && type !== "lexical" && <>
          <SubHead title="Semântica" />
          {corpus && (
            <Switch label="Usar o sentido do glossário"
              info="Quando há uma definição canônica verificada para o termo, combina 70% do vetor da consulta com 30% do vetor da definição. Se a definição estiver indisponível, a consulta segue pelo termo."
              checked={settings.semanticGlossaryContext ?? false} onChange={(v) => set("semanticGlossaryContext", v)} />
          )}
          <Range label="Similaridade mínima" info={corpus ? "Piso pedido à busca vetorial. O MainServer aplica também a calibração empírica por obra (~0,60 a 0,85), valendo o maior dos dois." : "Piso de entrada na busca vetorial (respeitando a calibração empírica por obra no MainServer). Depois, vale o corte da Base canônica (1–10, piso 1,5)."} value={settings.semanticMinScore}
            min={0.3} max={0.8} step={0.05} shown={settings.semanticMinScore.toFixed(2)} onChange={(v) => set("semanticMinScore", v)} />
        </>}
      </Group>

      <Group tone="olive" icon={<List size={11} />} title="Lista de resultados" {...gp("list")}>
        <Row label={type === "semantic" ? "Trechos" : "Trechos por obra"}
          info={<>Quantos trechos as abas Busca léxica e Busca semântica mostram de início; o «Mostrar mais» guarda até o triplo.
            {" "}{type === "lexical" ? "Por obra." : type === "semantic" ? "No total." : "Léxica: por obra. Semântica: no total."}
            {!corpus && " Não muda a Base canônica."}</>}>
          <Stepper label="Quantidade inicial de trechos" value={settings.lexicalPerSource} min={1} max={200} onChange={(v) => set("lexicalPerSource", v)} />
        </Row>
        {(advanced || corpus) && type !== "semantic" && <>
          <Block label="Quais mostrar" info={<>
            <b>IA:</b> os que mais explicam o conceito, pela nota da IA.{corpus && " Avalia até o triplo da quantidade exibida por obra."}<br />
            <b>BM25:</b> os mais relevantes por frequência de palavras.<br />
            <b>Início:</b> os primeiros na ordem da obra.
          </>}>
            <Segmented full compact value={settings.ordering} onChange={(v) => set("ordering", v)}
              options={[
                { value: "explain", label: "IA" },
                { value: "bm25", label: "BM25" },
                { value: "source_order", label: "Início" },
              ]} />
          </Block>
          <Block label="Exibição na ordem" info="Depois de escolhidos: na ordem em que aparecem na obra ou do mais relevante ao menos.">
            <Segmented full compact value={settings.displayOrder} onChange={(v) => set("displayOrder", v)}
              options={[{ value: "source", label: "Da obra" }, { value: "relevance", label: "Relevância" }]} />
          </Block>
        </>}
        {(advanced || corpus) && (
          <Block label="Exibição das abas" info="Linhas: um card por linha. Cards: vários por linha. Texto: corrido, sem cards. Vale para todas as abas, menos Grafos; cada aba tem seu próprio seletor.">
            <Segmented full compact value={settings.viewMode} onChange={(v) => set("viewMode", v)} options={VIEW_MODES} />
          </Block>
        )}
      </Group>

      {!corpus && <Group tone="lav" icon={<Brain size={11} />}
        title={`Blocos · ${settings.cardsBlocos?.[0] === CARDS_NENHUM ? 0 : new Set(["sintese", ...(settings.cardsBlocos?.length ? settings.cardsBlocos : BLOCO_CARDS.map((c) => c.id))]).size}/${BLOCO_CARDS.length}`} {...gp("comp")}>
        <CardsChoice value={settings.cardsBlocos ?? []} onChange={(v) => set("cardsBlocos", v)} />
        <Switch
          label="Pesquisar relações interdisciplinares na web"
          info="Pesquisa áreas fora da Conscienciologia para confirmar obras e citações. Aumenta o custo e o tempo e aparece em Interrelações e no card Campos."
          checked={webOn}
          onChange={(v) => setSettings({ ...settings, interdisciplinar: v, interWebSearch: v || defaults.interWebSearch })}
        />
        {webOn && modelFields(ROLE_BY_ID.web)}
        {advanced && (<>
          <Switch
            label="Definição antecipada"
            info="Mostra uma definição com citação na Visão geral enquanto os demais resultados são produzidos."
            checked={settings.earlyCore ?? true}
            onChange={(v) => set("earlyCore", v)}
          />
          <Switch
            label="Conferência dos blocos"
            info="Confere a sustentação das citações, elimina repetições, sinaliza itens fora do bloco e atribui uma nota. Um bloco refeito passa por nova conferência."
            checked={settings.blocosConferencia ?? true}
            onChange={(v) => set("blocosConferencia", v)}
          />
        </>)}
      </Group>}

      <Group tone="sage" icon={<LayoutGrid size={11} />} title={`Abas · ${corpus ? `${showcases.length}/2` : `${chosenTabs.length}/${ALL_TABS.length}`}`} {...gp("tabs")}>
        <TabsChoice value={chosenTabs} corpus={corpus} tables={settings.comparisonTables !== false}
          onChange={(v) => set("tabs", corpus ? ["caderno", ...v] : v)} />
      </Group>

      {advanced && !corpus && <>
        <Group tone="lav" icon={<Database size={11} />} title="Base canônica" {...gp("base")}>
          <Row label="Avaliados por obra" info="Parágrafos do termo que a IA (Decisions API: nota e aspecto, sem gerar texto) avalia em cada obra. Se a obra tem até tantos, todos; acima disso, os primeiros pelo BM25 e, mais fundo (até o dobro), os que trazem o termo no título, em negrito ou na Definologia. É a base de entrada: cada parágrafo dela recebe nota uma vez, e o custo da Decisions cresce com ela.">
            <Stepper label="Avaliados por obra" value={settings.aiPool ?? 1000} min={50} max={5000} step={50} onChange={(v) => set("aiPool", v)} />
          </Row>
          <Row label="Teto somado" info="Teto da base de entrada somadas as obras: com muitas obras, cada uma fica com a sua parte. Quando o teto deixa parágrafos de fora, a pesquisa avisa em quais obras.">
            <Stepper label="Teto somado" value={settings.aiTotal ?? 6000} min={1000} max={30000} step={1000} onChange={(v) => set("aiTotal", v)} />
          </Row>
          {selected.length * (settings.aiPool ?? 1000) > (settings.aiTotal ?? 6000) && (
            <p className="-mt-0.5 text-[11px] leading-snug text-muted">
              Com {selected.length} obras, o teto de {(settings.aiTotal ?? 6000).toLocaleString("pt-BR")} somadas deixa cada uma com até {Math.floor((settings.aiTotal ?? 6000) / selected.length)}.
            </p>
          )}
          <SubHead title="Escolha dos trechos" />
          <Row label="Corte da nota (1–10)" info="Nota contínua da IA: quanto o parágrafo acrescenta sobre o conceito (definição, taxologias/tipos, escalas, critérios, técnicas, repercussões, contrastes). Abaixo do corte o trecho fica de fora, mesmo que a base fique menor; o piso mínimo real do sistema é 1,5 (quem só menciona o termo sai sempre, portanto 1 equivale a 1,5). O padrão 2 aceita casos limítrofes na entrada para que os filtros finos de blocos, sistematização e síntese façam a seleção depois. O verbete, as definições do glossário, cabeçalhos estruturados sobre o termo e as fórmulas «Termo: …» entram sem corte. Vale também para a base da relação e para a aba Busca semântica.">
            <Stepper label="Corte da nota canônica" value={Math.max(1, settings.aiCanonCut ?? 2)} min={1} max={10} onChange={(v) => set("aiCanonCut", v)} />
          </Row>
          <Row label="Trechos na base" info="Teto da base canônica (aba Canônica), com mínimo por obra e por aspecto, e com parte do teto para cada camada do léxico (família 25%, vizinhança 15%); o verbete e o glossário entram fixos. Os blocos leem a base que a ficha do trecho dá a cada um (a Desambiguação, a Antonimologia e a Autopesquisa, a base temática que a triagem tira desta base). Teto maior dá mais trechos à ficha e à triagem e encarece a pesquisa. Cada vaga vai para a nota menos a semelhança com os trechos que já entraram: o que diz algo novo passa à frente da paráfrase. Com vários conceitos, a canônica da relação segue o mesmo teto; a base do card da Relação (até 60 parágrafos conjuntos e 10 de cada conceito) é fixa no registro dos cards.">
            <Stepper label="Trechos na base" value={settings.aiCanon ?? 400} min={10} max={2000} step={10} onChange={(v) => set("aiCanon", v)} />
          </Row>
        </Group>

        <Group tone="sage" icon={<PenLine size={11} />} title="Redação" {...gp("writing")}>
          <Row label="Itens por lista" info="Teto de itens de cada bloco. É teto, não meta: só entra item que a base do bloco sustenta.">
            <Stepper label="Itens por lista" value={settings.compItems ?? 12} min={4} max={30} onChange={(v) => set("compItems", v)} />
          </Row>
          <SubHead title="Vários conceitos" />
          <Switch
            label="Tabelas comparativas"
            info="Consulta «A e B»: cotejo entre os conceitos na aba Relação (uma chamada extra à IA)."
            checked={settings.comparisonTables ?? true}
            onChange={(v) => set("comparisonTables", v)}
          />
        </Group>

        <Group tone="teal" icon={<LayoutGrid size={11} />} title="Abas extras e sistema" {...gp("extra")}>
          <Row label="Verbetes e pensatas" info="Quantos sugerir em cada vitrine marcada em Abas. Zero desliga as vitrines.">
            <Stepper label="Itens por vitrine" value={settings.showcaseTotal ?? 12} min={0} max={60} onChange={(v) => set("showcaseTotal", v)} />
          </Row>
          <Block label="Origem das vitrines" info={<>
            <b>Base canônica:</b> escolhe entre os parágrafos já avaliados da Base canônica pela nota da IA (sem a obra entre as fontes, a vitrine fica vazia).<br />
            <b>Independente:</b> faz busca vetorial semântica específica na Enciclopédia (sempre usando a divisão escolhida em Autores: Waldo Vieira, Demais autores ou Inteira) e no Léxico de Ortopensatas, com a Similaridade mínima da busca semântica.
          </>}>
            <Segmented<ShowcaseMode> full compact value={settings.showcaseMode ?? "canon"} onChange={(v) => set("showcaseMode", v)}
              options={[{ value: "canon", label: "Base canônica" }, { value: "independent", label: "Independente" }]} />
          </Block>
          {(settings.showcaseMode ?? "canon") === "canon" && (
            <Row label="Corte das vitrines (0–10)" info="Nota mínima da IA (0–10) para um verbete ou pensata da Base canônica entrar nas vitrines (5 = «relacionado ao conceito» para cima; 0 = sem corte).">
              <Stepper label="Corte das vitrines" value={settings.showcaseCut ?? 5} min={0} max={10} onChange={(v) => set("showcaseCut", v)} />
            </Row>
          )}
          <Row label="Termos do Thesaurus" info="Máximo de termos que andam com o conceito, no mapa de relações (aba Formas).">
            <Stepper label="Termos do Thesaurus" value={settings.thesaurusRelated ?? 80} min={10} max={200} onChange={(v) => set("thesaurusRelated", v)} />
          </Row>
          <SubHead title="Sistema" />
          <Switch
            label="Respostas em cache"
            info="Vale para todas as chamadas à IA (porteira, base, redação, grafo), inclusive as notas da Decisions (cada trecho já avaliado com a mesma pergunta). Repetir a mesma pergunta ao modelo reaproveita a resposta guardada (sem custo). Desligue para pedir tudo de novo."
            checked={settings.llmCache ?? true}
            onChange={(v) => set("llmCache", v)}
          />
        </Group>
      </>}

      {corpus && (
        <Group tone="teal" icon={<LayoutGrid size={11} />} title="Abas extras e sistema" {...gp("extra")}>
          {showcases.length > 0 && (
            <Row label="Itens por vitrine" info="Busca vetorial com a similaridade mínima da Busca nas obras. Verbetes requer a Enciclopédia. Pensatas requer o Léxico de Ortopensatas. Zero desliga as vitrines.">
              <Stepper label="Itens por vitrine" value={settings.showcaseTotal ?? 12} min={0} max={60}
                onChange={(v) => set("showcaseTotal", v)} />
            </Row>
          )}
          {showcases.length > 0 && type === "lexical" && (
            <Range label="Similaridade mínima das vitrines" value={settings.semanticMinScore} min={0.3} max={0.8} step={0.05}
              shown={settings.semanticMinScore.toFixed(2)} onChange={(v) => set("semanticMinScore", v)} />
          )}
          <Switch label="Respostas em cache" info="Reaproveita correções, notas da IA e resultados da busca vetorial."
            checked={settings.llmCache !== false} onChange={(v) => set("llmCache", v)} />
        </Group>
      )}

      {(advanced || corpus) && (
        <Group
          tone="indigo"
          icon={<Cpu size={11} />}
          title={corpus ? "Modelo da grafia" : "Modelos e esforços"}
          summary={settings.reasoningModel || settings.model}
          {...gp("models")}
        >
          {corpus ? <>
            {modelFields(ROLE_BY_ID.rapido, "Correção de grafia")}
            <p className="text-[11px] leading-snug text-muted">
              A grafia usa o esforço mínimo do modelo. A semântica usa busca vetorial. Se você escolher IA para a lista léxica,
              as notas vêm do modelo fixo da Decisions API.
            </p>
          </> : <>
            <div className="grid grid-cols-2 gap-1">
              <button type="button" onClick={() => apply(allRoles(settings, options, "gpt-6-luna", "low"), "Modelos econômicos aplicados")}
                className="min-h-7 rounded-lg border border-line px-1.5 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
                Tudo em luna · baixo
              </button>
              <button type="button" onClick={() => apply(resetRoles(settings, options), "Modelos e esforços restaurados")}
                className="min-h-7 rounded-lg border border-line px-1.5 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
                Padrões indicados
              </button>
            </div>
            {modelFields(ROLE_BY_ID.rapido)}
            {modelFields(ROLE_BY_ID.raciocinio)}
            <p className="text-[11px] leading-snug text-muted">
              A Decisions API usa gpt-6-luna, fixo no MainServer. Nos Blocos, a segunda etapa da ficha usa gpt-6.1-terra com
              esforço baixo, a síntese usa gpt-6-luna e os lotes seguem o nível Rápido.
            </p>
          </>}
        </Group>
      )}

      <div className="space-y-1 border-t border-line pt-1">
        {feedback?.restore && feedbackNotice}
        <button
          type="button"
          onClick={() => { apply({ ...defaults }, "Ajustes do modo restaurados", true); onRestore?.(); }}
          title="Restaurar os ajustes padrão"
          className="flex w-full items-center justify-center gap-1.5 rounded-xl py-1.5 text-xs whitespace-nowrap text-muted hover:bg-line/50 hover:text-ink"
        >
          <RotateCcw size={13} /> Restaurar padrões deste modo
        </button>
      </div>
    </div>
  );
}
