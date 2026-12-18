import { Brain, Check, ChevronDown, ChevronsDownUp, ChevronsUpDown, LayoutGrid, Library, Minus, Pin, Plus, RotateCcw, Search, SlidersHorizontal, Tags } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import type { GlossaryMode, Options, Settings, ShowcaseMode } from "../lib/types";
import { toneVars, type Tone } from "../lib/tones";
import { sourceNickname, useFullSourceNames } from "../lib/apelidos";
import { defaultAllSourceIds, menuSources, NO_SOURCES } from "../lib/config";
import { AI_ROLES, allRoles, effortsFor, fitToOptions, resetRoles } from "../lib/settings";
import { VIEW_MODES } from "../lib/viewMode";
import { ALL_TABS, BLOCO_CARDS, CHOICE_TABS, ESSENTIAL_TABS, tabsOf, type ChoiceTab } from "../lib/tabs";
import { cx, InfoTip, Segmented } from "./ui";
import { MODELO_RAPIDO } from "../lib/modelos.gerado";

export type SettingsGroupId = "sources" | "query" | "produce" | "advanced";
type GroupId = SettingsGroupId;

const GROUP_KEYS: Record<GroupId, [keyof Settings, string][]> = {
  sources: [["sources", "obras"]],
  query: [
    ["porteiraMode", "porteira"], ["termScope", "o que estudar"], ["corpusExpandView", "variantes e sinônimos"],
    ["searchType", "tipo de busca"], ["lexicalPerSource", "trechos por obra"], ["lexicalMatch", "correspondência"],
    ["ordering", "ordenação"],
  ],
  produce: [
    ["cardsBlocos", "blocos"], ["interdisciplinar", "web"], ["tabs", "abas"],
    ["showcaseTotal", "vitrines"], ["viewMode", "exibição"], ["displayOrder", "ordem"],
  ],
  advanced: [
    ["glossaryMode", "glossário"], ["familyMax", "família"], ["lexicalStem", "prefixo"],
    ["semanticMinScore", "similaridade"], ["semanticGlossaryContext", "glossário semântico"],
    ["aiPool", "avaliados por obra"], ["aiTotal", "teto somado"], ["aiCanonCut", "corte"], ["aiCanon", "trechos na base"],
    ["compItems", "itens por lista"], ["comparisonTables", "tabelas"],
    ["earlyCore", "definição antecipada"], ["showcaseTotal", "vitrines"], ["showcaseMode", "origem das vitrines"],
    ["showcaseCut", "corte das vitrines"], ["thesaurusRelated", "Thesaurus"], ["llmCache", "cache"],
    ...AI_ROLES.flatMap((r): [keyof Settings, string][] => [[r.model, r.name], [r.effort, r.name]]),
  ],
};

const EFFORT_LABELS: Record<string, string> = { none: "nenhum", low: "baixo", medium: "médio", high: "alto" };
type RoleId = (typeof AI_ROLES)[number]["id"];
const ROLE_BY_ID = Object.fromEntries(AI_ROLES.map((r) => [r.id, r])) as Record<RoleId, (typeof AI_ROLES)[number]>;

const CARDS_NENHUM = "nenhum";

function same(a: unknown, b: unknown): boolean {
  const k = (v: unknown) => JSON.stringify(Array.isArray(v) ? [...v].sort() : v ?? null);
  return k(a) === k(b);
}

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
          <>Essenciais: {ESSENTIAL_TABS.map((t) => t.label).join(", ")}. Em «A e B», inclui Relação{tables ? " e Tabelas" : ""}.</>}</span>
      </p>
    </div>
  );
}

function CardsChoice({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const all = BLOCO_CARDS.map((c) => c.id);
  const none = value.length === 1 && value[0] === CARDS_NENHUM;
  const on = new Set(none ? [] : ["sintese", ...(value.length ? value : all)]);
  const flip = (id: string) => {
    const next = all.filter((c) => (c === id ? !on.has(c) : on.has(c)));
    onChange(next.length === all.length ? [] : next);
  };
  const btn = "rounded-md px-1.5 py-0.5 text-[11px] text-[var(--tone)] hover:bg-[var(--tone-bg)] disabled:opacity-40";
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11.5px] text-muted">{on.size} de {all.length} blocos</span>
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
                <span className="block text-[11px] text-muted">{c.fixed && !none ? `${c.hint} · fixo` : c.hint}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Group({ id, tone, icon, title, summary, changed, open, onToggle, children }: {
  id?: string; tone: Tone; icon: ReactNode; title: string; summary?: string; changed: string[]; open: boolean; onToggle: () => void; children: ReactNode;
}) {
  return (
    <section id={id} style={toneVars(tone)} className="scroll-mt-12 rounded-xl border border-line bg-surface/70 px-2.5 py-2">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className={cx("flex w-full items-center gap-1.5 text-left text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase", open && "mb-2")}
      >
        <span className="grid size-5 shrink-0 place-items-center rounded-md bg-[var(--tone-bg)]">{icon}</span>
        <span className="truncate">{title}</span>
        {changed.length > 0 && (
          <span title={`Diferente do padrão: ${changed.join(", ")}`} className="size-1.5 shrink-0 rounded-full bg-[var(--tone)]" />
        )}
        {!open && summary && (
          <span className="ml-auto truncate text-[10.5px] font-normal tracking-normal text-muted normal-case">{summary}</span>
        )}
        <ChevronDown size={13} className={cx("shrink-0 opacity-60 transition-transform", !open && !summary && "ml-auto", !open && "-rotate-90")} />
      </button>
      {open && <div className="space-y-2">{children}</div>}
    </section>
  );
}

function SubHead({ title, info }: { title: string; info?: ReactNode }) {
  return (
    <div className="border-b border-line/70 pt-1.5 pb-0.5 text-[10px] font-semibold tracking-wide text-[var(--tone)] uppercase first:pt-0">
      {title}
      {info && <span className="ml-0.5 inline-block align-middle normal-case"><InfoTip label={`Sobre: ${title}`}>{info}</InfoTip></span>}
    </div>
  );
}

function Label({ label, info }: { label: string; info?: ReactNode }) {
  return (
    <span className="min-w-0 text-[12px] leading-tight text-ink-soft">
      {label}
      {info && <span className="ml-0.5 inline-block align-middle"><InfoTip label={`Sobre: ${label}`}>{info}</InfoTip></span>}
    </span>
  );
}

function Row({ label, info, children }: { label: string; info?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-7 items-center justify-between gap-1.5">
      <Label label={label} info={info} />
      <div className="shrink-0">{children}</div>
    </div>
  );
}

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
        type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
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
        type="text" inputMode="numeric" value={draft ?? String(value)}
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
    <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value as T)}
      className={cx("h-7 min-w-0 rounded-lg border border-line bg-paper px-1.5 text-[11.5px] text-ink outline-none focus:border-[var(--tone-bd)]", className)}>
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}

const GLOSSARY_MODES: { value: GlossaryMode; label: string }[] = [
  { value: "off", label: "Desligado" },
  { value: "canonical", label: "Canônicas" },
  { value: "full", label: "Completo" },
];

function GlossaryFields({ mode, onMode }: { mode: GlossaryMode; onMode: (v: GlossaryMode) => void }) {
  const [review, setReview] = useState<number | null>(null);
  useEffect(() => {
    api.glossaryReview().then((r) => setReview(r.items.length)).catch(() => setReview(null));
  }, []);
  return (
    <Block
      label="Uso do glossário"
      info={<>
        <b>Desligado:</b> o sentido vem só dos parágrafos do corpus.<br />
        <b>Canônicas:</b> prioriza definições literais verificadas no corpus.<br />
        <b>Completo:</b> inclui todas as definições disponíveis no glossário.
      </>}
      aside={!!review && (
        <a href={api.glossaryReviewCsv} title="Definições não sustentadas (CSV)" className="text-[11px] text-[var(--tone)] hover:underline">
          revisão ({review})
        </a>
      )}
    >
      <Segmented full compact value={mode} onChange={onMode} options={GLOSSARY_MODES} />
    </Block>
  );
}

export function SettingsPanel({
  options,
  settings,
  setSettings,
  defaults,
  hasPinnedDefaults = false,
  onPinDefaults,
  onResetFactoryDefaults,
  advanced,
  onAdvanced,
  onRestore,
  focusGroup,
}: {
  options: Options | null;
  settings: Settings;
  setSettings: (s: Settings) => void;
  defaults: Settings;
  hasPinnedDefaults?: boolean;
  onPinDefaults?: (s: Settings) => void;
  onResetFactoryDefaults?: () => void;
  advanced: boolean;
  onAdvanced: (advanced: boolean) => void;
  onRestore?: () => void;
  /** Quando definido, abre e rola suavemente até o card indicado (ex.: Fontes ou Vitrines). */
  focusGroup?: { id: SettingsGroupId; seq: number } | null;
}) {
  const corpus = settings.researchMode === "corpus";
  const [open, setOpen] = useState<Partial<Record<GroupId, boolean>>>({});
  const lastFocusSeq = useRef<number>(0);
  useEffect(() => {
    if (!focusGroup || focusGroup.seq === lastFocusSeq.current) return;
    lastFocusSeq.current = focusGroup.seq;
    setOpen((o) => ({ ...o, [focusGroup.id]: true }));
    requestAnimationFrame(() => {
      document.getElementById(`settings-group-${focusGroup.id}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  }, [focusGroup]);
  const [feedback, setFeedback] = useState<{ message: string; previous: Settings; applied: Settings; restore: boolean } | null>(null);
  const [pinNote, setPinNote] = useState<string | null>(null);

  const changed = (id: GroupId) =>
    [...new Set(GROUP_KEYS[id].filter(([k]) => !same(settings[k] ?? defaults[k], defaults[k])).map(([, name]) => name))];

  const gp = (id: GroupId) => ({
    id: `settings-group-${id}`,
    open: !!open[id],
    changed: changed(id),
    onToggle: () => setOpen((o) => ({ ...o, [id]: !o[id] })),
  });
  const allExpanded = Boolean(open.sources && open.query && open.produce && open.advanced);
  const anyExpanded = Boolean(open.sources || open.query || open.produce || open.advanced);
  const expandAll = () => setOpen({ sources: true, query: true, produce: true, advanced: true });
  const collapseAll = () => setOpen({});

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

  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setSettings({ ...settings, [k]: v });
  const allSources = options?.sources ?? [];
  const noneSelected = settings.sources.includes(NO_SOURCES);
  const selected = noneSelected ? [] : settings.sources.length ? settings.sources : allSources.map((s) => s.indexId);
  const toggleSource = (id: string) => {
    const base = selected;
    const next = base.includes(id) ? base.filter((x) => x !== id) : [...base, id];
    set("sources", next.length === 0 ? [NO_SOURCES] : next.length === allSources.length ? [] : next);
  };
  const selectAllSources = () => {
    if (!visibleSources.length) return;
    const ids = defaultAllSourceIds(visibleSources);
    set("sources", ids.length ? ids : [NO_SOURCES]);
  };
  const visibleSources = menuSources(allSources, true);
  const [fullNames, setFullNames] = useFullSourceNames();
  const shownName = (s: { indexId: string; label: string }) => (fullNames ? s.label : sourceNickname(s.indexId, s.label));
  const shownSources = [...visibleSources].sort((a, b) => shownName(a).localeCompare(shownName(b), "pt", { sensitivity: "base" }));
  const visibleSelected = visibleSources.filter((s) => selected.includes(s.indexId)).length;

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
      {/* Cabeçalho enxuto: 1 única barra com controles sutis de expandir/colapsar todos */}
      <div className="sticky top-0 z-10 -mx-3 flex items-center justify-between gap-1.5 border-b border-line/70 bg-sidebar/95 px-3 py-1.5 backdrop-blur-xs">
        <span className="text-[11px] font-semibold tracking-wide text-clay uppercase">
          {corpus ? "Ajustes · Busca Corpus" : "Ajustes · Deep Research"}
        </span>
        <div className="flex items-center gap-0.5">
          <button
            type="button"
            disabled={allExpanded}
            onClick={expandAll}
            title="Expandir todos os cards"
            aria-label="Expandir todos os cards"
            className="grid size-6 shrink-0 place-items-center rounded-md text-muted transition-colors hover:bg-line/60 hover:text-ink disabled:opacity-35"
          >
            <ChevronsUpDown size={13} />
          </button>
          <button
            type="button"
            disabled={!anyExpanded}
            onClick={collapseAll}
            title="Colapsar todos os cards"
            aria-label="Colapsar todos os cards"
            className="grid size-6 shrink-0 place-items-center rounded-md text-muted transition-colors hover:bg-line/60 hover:text-ink disabled:opacity-35"
          >
            <ChevronsDownUp size={13} />
          </button>
        </div>
      </div>

      {feedbackNotice}

      {/* 1. Fontes */}
      <Group tone="fontes" icon={<Library size={11} />} title={`Fontes · ${visibleSelected}/${visibleSources.length || "–"} obras`} {...gp("sources")}>
        <div className="flex flex-wrap gap-1">
          {shownSources.map((s) => {
            const on = selected.includes(s.indexId);
            return (
              <button key={s.indexId} type="button" aria-pressed={on} onClick={() => toggleSource(s.indexId)}
                title={`${fullNames ? sourceNickname(s.indexId, s.label) : s.label} · ${s.records} trechos`}
                className={cx(
                  "inline-flex min-h-6 max-w-full items-center gap-1 truncate rounded-full border px-2 py-0.5 text-[11px] transition-colors",
                  on ? "border-line-strong bg-sidebar font-medium text-ink" : "border-line text-muted hover:border-line-strong hover:text-ink",
                )}>
                {on && <Check size={10} className="shrink-0 text-ink-soft" aria-hidden />}
                <span className="truncate">{shownName(s)}</span>
              </button>
            );
          })}
        </div>
        {visibleSelected === 0 && (
          <p className="rounded-lg bg-[var(--tone-rose-bg)] px-2 py-1 text-[11px] text-[var(--tone-rose-fg)]">
            Nenhuma obra selecionada — a busca não trará parágrafos.
          </p>
        )}
        <div className="flex gap-3 text-[11px] text-muted">
          <button type="button" disabled={!visibleSources.length} className="min-h-6 hover:text-ink hover:underline disabled:opacity-50" onClick={selectAllSources}>Todas</button>
          <button type="button" className="min-h-6 hover:text-ink hover:underline" onClick={() => set("sources", [NO_SOURCES])}>Nenhuma</button>
          <button type="button" onClick={() => setFullNames(!fullNames)} aria-pressed={fullNames}
            aria-label={fullNames ? "Mostrar os apelidos das obras" : "Mostrar os nomes completos das obras"}
            title={fullNames ? "Mostrar os apelidos" : "Mostrar os nomes completos"}
            className="ml-auto grid size-6 place-items-center rounded-md text-muted/70 transition-colors hover:bg-line/60 hover:text-ink">
            <Tags size={12} aria-hidden />
          </button>
        </div>
      </Group>

      {/* 2. Consulta e Busca */}
      <Group tone="teal" icon={<Search size={11} />} title="Consulta e Busca"
        summary={type === "hybrid" ? "híbrida" : type === "semantic" ? "semântica" : "léxica"} {...gp("query")}>
        {advanced && (
          <>
            <Block label="Porteira" info={<><b>Variantes:</b> grafia, variantes da raiz, sinônimos, acepção e leitura da consulta.<br /><b>Grafia:</b> apenas correção ortográfica rápida.<br /><b>Desligada:</b> envia a consulta direto, sem abrir a porteira.</>}>
              <Segmented full compact value={settings.porteiraMode ?? "variantes"} onChange={(v) => set("porteiraMode", v)}
                options={[{ value: "variantes", label: "Variantes" }, { value: "grafia", label: "Grafia" }, { value: "off", label: "Desligada" }]} />
            </Block>
            <Block label="O que estudar" info="Perguntar abre a seleção de Família Léxica (variantes da raiz) e Sinônimos na porteira.">
              <Segmented full compact value={settings.termScope ?? "ask"} onChange={(v) => set("termScope", v)}
                options={[{ value: "ask", label: "Perguntar" }, { value: "campo", label: "Campo Sem." }, { value: "literal", label: "Literal" }]} />
            </Block>
            {corpus && type !== "semantic" && (
              <Block label="Variantes e sinônimos" info={<><b>Unificados:</b> soma variantes da raiz e sinônimos na mesma lista da Busca léxica.<br /><b>Separados:</b> mantém termo e flexões na Busca léxica e exibe variantes da raiz e sinônimos na aba Léxica expandida.</>}>
                <Segmented full compact value={settings.corpusExpandView ?? "unified"} onChange={(v) => set("corpusExpandView", v)}
                  options={[{ value: "unified", label: "Unificados" }, { value: "separated", label: "Separados" }]} />
              </Block>
            )}
          </>
        )}
        <Block label="Tipo de busca" info="Léxica: ocorrências literais · Semântica: por significado · Híbrida: ambas.">
          <Segmented full compact value={type} onChange={(v) => set("searchType", v)}
            options={[{ value: "lexical", label: "Léxica" }, { value: "semantic", label: "Semântica" }, { value: "hybrid", label: "Híbrida" }]} />
        </Block>
        {advanced && (
          <>
            <Row
              label={type === "semantic" ? "Trechos iniciais" : "Trechos por obra"}
              info={type === "semantic"
                ? "Quantidade inicial de trechos exibidos na busca semântica (mais trechos podem ser carregados sob demanda)."
                : "Quantidade inicial de parágrafos exibidos por obra na busca léxica (com reserva para «Mostrar mais»)."}
            >
              <Stepper label="Quantidade inicial de trechos" value={settings.lexicalPerSource} min={1} max={200} onChange={(v) => set("lexicalPerSource", v)} />
            </Row>
            {corpus && type !== "semantic" && <>
              <Block label="Correspondência" info={<><b>Auto:</b> escolhe conforme o tamanho da consulta.<br /><b>Todas:</b> exige todas as palavras no mesmo parágrafo (E).<br /><b>Alguma:</b> aceita qualquer palavra da consulta (OU).<br /><b>Frase:</b> busca a expressão exata entre aspas.</>}>
                <Segmented full compact value={settings.lexicalMatch} onChange={(v) => set("lexicalMatch", v)}
                  options={[{ value: "auto", label: "Auto" }, { value: "all", label: "Todas" }, { value: "any", label: "Alguma" }, { value: "phrase", label: "Frase" }]} />
              </Block>
              <Block label="Ordenação" info={<><b>BM25:</b> relevância léxica clássica por frequência e densidade do termo.<br /><b>IA:</b> prioriza parágrafos com maior poder explicativo.<br /><b>Início:</b> ordem sequencial em que aparecem na obra.</>}>
                <Segmented full compact value={settings.ordering} onChange={(v) => set("ordering", v)}
                  options={[{ value: "bm25", label: "BM25" }, { value: "explain", label: "IA" }, { value: "source_order", label: "Início" }]} />
              </Block>
            </>}
          </>
        )}
      </Group>

      {/* 3. O que produzir / Vitrines e Exibição */}
      <Group tone={corpus ? "sage" : "lav"} icon={corpus ? <LayoutGrid size={11} /> : <Brain size={11} />}
        title={corpus ? `Vitrines e Exibição · ${showcases.length}/2` : "O que produzir"} {...gp("produce")}>
        {corpus ? <>
          <TabsChoice value={chosenTabs} corpus tables={false} onChange={(v) => set("tabs", ["caderno", ...v])} />
          {advanced && <>
            {showcases.length > 0 && (
              <Row
                label="Itens por vitrine"
                info="Quantidade máxima de Verbetes e Pensatas exibidos inicialmente em cada vitrine (0 desliga a coleta)."
              >
                <Stepper label="Itens por vitrine" value={settings.showcaseTotal ?? 12} min={0} max={60} onChange={(v) => set("showcaseTotal", v)} />
              </Row>
            )}
            <SubHead title="Exibição" info="Controla como os resultados encontrados são organizados e renderizados nas abas." />
            <Block label="Ordem na lista" info={<><b>Da obra:</b> mantém a sequência natural das obras e capítulos.<br /><b>Relevância:</b> agrupa e ordena primeiro os trechos de maior pontuação.</>}>
              <Segmented full compact value={settings.displayOrder} onChange={(v) => set("displayOrder", v)}
                options={[{ value: "source", label: "Da obra" }, { value: "relevance", label: "Relevância" }]} />
            </Block>
            <Block label="Formato das abas" info={<><b>Linhas:</b> lista corrida com barra lateral colorida.<br /><b>Cards:</b> grade visual em cartões.<br /><b>Texto:</b> leitura limpa estilo documento contínuo.</>}>
              <Segmented full compact value={settings.viewMode} onChange={(v) => set("viewMode", v)} options={VIEW_MODES} />
            </Block>
          </>}
        </> : <>
          {advanced && (
            <>
              {(() => {
                const cb = settings.cardsBlocos ?? [CARDS_NENHUM];
                const blocosOff = cb.length === 1 && cb[0] === CARDS_NENHUM;
                return (
                  <>
                    <Switch
                      label="Blocos de compreensão"
                      info="Produz os eixos analíticos estruturados (Síntese, Tipos e Limites, Funcionamento, Prática, etc.) a partir da Base Canônica. Desligado por padrão."
                      checked={!blocosOff}
                      onChange={(v) => set("cardsBlocos", v ? [] : [CARDS_NENHUM])}
                    />
                    {!blocosOff && (
                      <CardsChoice value={cb} onChange={(v) => set("cardsBlocos", v)} />
                    )}
                  </>
                );
              })()}
              <Switch label="Relações interdisciplinares (web)"
                info="Pesquisa áreas externas na web e aparece em Interrelações e no card Campos."
                checked={webOn}
                onChange={(v) => setSettings({ ...settings, interdisciplinar: v, interWebSearch: v || defaults.interWebSearch })} />
              {webOn && modelFields(ROLE_BY_ID.web)}
            </>
          )}
          <SubHead title={`Abas extras (${chosenTabs.length}/${ALL_TABS.length})`} info="Ative ou desative seções complementares (Neologia, Terminologia, Vitrines, Grafo, etc.) para equilibrar profundidade e tempo." />
          <TabsChoice value={chosenTabs} corpus={false} tables={settings.comparisonTables !== false} onChange={(v) => set("tabs", v)} />
        </>}
      </Group>

      {/* 4. Gaveta única: Avançado (recolhida por padrão) */}
      <Group tone="indigo" icon={<SlidersHorizontal size={11} />} title="Avançado" {...gp("advanced")}>
        {type !== "lexical" && <>
          <SubHead title="Busca semântica" info="Parâmetros da busca por similaridade vetorial no corpus." />
          {corpus && (
            <Switch label="Usar sentido do glossário"
              info="Soma aos exemplos do corpus a definição literal do glossário, quando o termo tem uma: na busca e na nota da IA. Depende de «Uso do glossário» não estar desligado."
              checked={settings.semanticGlossaryContext ?? true} onChange={(v) => set("semanticGlossaryContext", v)} />
          )}
          <Range label="Similaridade mínima"
            info="Pontuação vetorial mínima (0,30 a 0,80) para um trecho entrar na busca semântica. Valores maiores trazem menos trechos, porém mais próximos."
            value={settings.semanticMinScore} min={0.3} max={0.8} step={0.05}
            shown={settings.semanticMinScore.toFixed(2)} onChange={(v) => set("semanticMinScore", v)} />
        </>}

        {advanced && type !== "semantic" && <>
          <SubHead title="Busca léxica" info="Regras de correspondência, expansão radical e ordenação da busca literal." />
          {!corpus && (
            <Block label="Correspondência" info={<><b>Auto:</b> escolhe conforme o tamanho da consulta.<br /><b>Todas:</b> exige todas as palavras no parágrafo (E).<br /><b>Alguma:</b> aceita qualquer palavra (OU).<br /><b>Frase:</b> expressão exata.</>}>
              <Segmented full compact value={settings.lexicalMatch} onChange={(v) => set("lexicalMatch", v)}
                options={[{ value: "auto", label: "Auto" }, { value: "all", label: "Todas" }, { value: "any", label: "Alguma" }, { value: "phrase", label: "Frase" }]} />
            </Block>
          )}
          <Switch label="Prefixo das palavras (*)"
            info="Uso técnico no modo Literal ou com Porteira desligada: adiciona curinga (*) à direita das palavras (ex.: projeç*). Quando ligado, substitui a expansão da Família Léxica na Busca Corpus."
            checked={settings.lexicalStem} onChange={(v) => set("lexicalStem", v)} />
          <Row label="Formas da família"
            info="Número máximo de termos da Família Léxica (mesmo radical) que entram como apoio no funil da pesquisa.">
            <Stepper label="Formas da família" value={settings.familyMax ?? 12} min={1} max={40} onChange={(v) => set("familyMax", v)} />
          </Row>
          {!corpus && <>
            <Block label="Ordenação da lista" info={<><b>IA:</b> prioriza parágrafos com maior poder explicativo.<br /><b>BM25:</b> relevância léxica clássica.<br /><b>Início:</b> ordem sequencial na obra.</>}>
              <Segmented full compact value={settings.ordering} onChange={(v) => set("ordering", v)}
                options={[{ value: "explain", label: "IA" }, { value: "bm25", label: "BM25" }, { value: "source_order", label: "Início" }]} />
            </Block>
            <Block label="Exibição na ordem" info={<><b>Da obra:</b> mantém a sequência natural dos capítulos e verbetes.<br /><b>Relevância:</b> exibe primeiro os parágrafos com maior nota.</>}>
              <Segmented full compact value={settings.displayOrder} onChange={(v) => set("displayOrder", v)}
                options={[{ value: "source", label: "Da obra" }, { value: "relevance", label: "Relevância" }]} />
            </Block>
            <Block label="Formato das abas" info={<><b>Linhas:</b> lista corrida.<br /><b>Cards:</b> grade visual em cartões.<br /><b>Texto:</b> leitura limpa estilo documento.</>}>
              <Segmented full compact value={settings.viewMode} onChange={(v) => set("viewMode", v)} options={VIEW_MODES} />
            </Block>
          </>}
        </>}

        {advanced && !corpus && <>
          <SubHead title="Base canônica" info="Controla quantos parágrafos são avaliados pela IA e selecionados como base [T#] para redigir os cards." />
          <Row label="Avaliados por obra" info="Limite de parágrafos por obra enviados para avaliação de poder explicativo pela IA."><Stepper label="Avaliados por obra" value={settings.aiPool ?? 1000} min={50} max={5000} step={50} onChange={(v) => set("aiPool", v)} /></Row>
          <Row label="Teto somado" info="Limite total de parágrafos avaliados somando todas as obras selecionadas."><Stepper label="Teto somado" value={settings.aiTotal ?? 6000} min={1000} max={30000} step={1000} onChange={(v) => set("aiTotal", v)} /></Row>
          <Row label="Corte da nota (1–10)" info="Nota mínima de poder explicativo (1 a 10) para um parágrafo poder entrar na Base canônica."><Stepper label="Corte da nota" value={Math.max(1, settings.aiCanonCut ?? 2)} min={1} max={10} onChange={(v) => set("aiCanonCut", v)} /></Row>
          <Row label="Trechos na base" info="Quantidade máxima de trechos [T#] selecionados para compor a Base canônica lida pelos cards."><Stepper label="Trechos na base" value={settings.aiCanon ?? 400} min={10} max={2000} step={10} onChange={(v) => set("aiCanon", v)} /></Row>

          <SubHead title="Redação e Conferência" info="Ajustes de extensão, revisão e recursos extras da redação por IA." />
          <Row label="Itens por lista" info="Quantidade alvo de itens nas listas estruturadas dos blocos de compreensão."><Stepper label="Itens por lista" value={settings.compItems ?? 12} min={4} max={30} onChange={(v) => set("compItems", v)} /></Row>
          <Switch label="Definição antecipada" info="Exibe uma prévia da definição do termo na Visão geral enquanto os demais cards ainda estão sendo gerados." checked={settings.earlyCore ?? true} onChange={(v) => set("earlyCore", v)} />
          <Switch label="Tabelas comparativas («A e B»)" info="Gera tabelas cotejando os conceitos lado a lado quando a consulta envolve relação entre dois ou mais termos." checked={settings.comparisonTables ?? true} onChange={(v) => set("comparisonTables", v)} />

          <SubHead title="Vitrines e Thesaurus" info="Configuração das vitrines de Verbetes/Pensatas e da expansão do Thesaurus." />
          <Row label="Itens por vitrine" info="Quantidade máxima de Verbetes e Pensatas exibidos inicialmente em cada vitrine (0 desliga a coleta)."><Stepper label="Itens por vitrine" value={settings.showcaseTotal ?? 12} min={0} max={60} onChange={(v) => set("showcaseTotal", v)} /></Row>
          <Block label="Origem das vitrines" info={<><b>Canônica:</b> seleciona Verbetes e Pensatas a partir dos melhores trechos da própria Base canônica.<br /><b>Independente:</b> faz uma busca vetorial semântica dedicada para cada vitrine.</>}>
            <Segmented<ShowcaseMode> full compact value={settings.showcaseMode ?? "canon"} onChange={(v) => set("showcaseMode", v)}
              options={[{ value: "canon", label: "Canônica" }, { value: "independent", label: "Independente" }]} />
          </Block>
          {(settings.showcaseMode ?? "canon") === "canon" && (
            <Row label="Corte das vitrines (0–10)" info="Nota mínima (0 a 10) na Base canônica para um Verbete ou Pensata entrar nas vitrines."><Stepper label="Corte das vitrines" value={settings.showcaseCut ?? 5} min={0} max={10} onChange={(v) => set("showcaseCut", v)} /></Row>
          )}
          <Row label="Termos do Thesaurus" info="Quantidade máxima de termos relacionados carregados na aba Formas (Thesaurus)."><Stepper label="Termos do Thesaurus" value={settings.thesaurusRelated ?? 80} min={10} max={200} onChange={(v) => set("thesaurusRelated", v)} /></Row>
        </>}

        <SubHead title={advanced ? "Glossário e Sistema" : "Sistema"} info={advanced ? "Uso do glossário técnico e reaproveitamento de chamadas anteriores à IA." : "Reaproveitamento de chamadas anteriores à IA."} />
        {advanced && <GlossaryFields mode={settings.glossaryMode ?? "canonical"} onMode={(v) => set("glossaryMode", v)} />}
        <Switch label="Respostas em cache" info="Reaproveita respostas idênticas já salvas em cache local para economizar tempo e custo. Desligue para forçar novas chamadas à IA." checked={settings.llmCache !== false} onChange={(v) => set("llmCache", v)} />

        {!corpus && <>
          <SubHead title="Modelos e esforços" info="Define o modelo de IA e o nível de esforço de raciocínio para tarefas rápidas e de síntese profunda." />
          <div className="grid grid-cols-2 gap-1">
            <button type="button" onClick={() => apply(allRoles(settings, options, MODELO_RAPIDO, "low"), "Modelos econômicos aplicados")}
              className="min-h-7 rounded-lg border border-line px-1.5 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
              Tudo em {MODELO_RAPIDO.split("-").pop()} · baixo
            </button>
            <button type="button" onClick={() => apply(resetRoles(settings, options), "Modelos restaurados")}
              className="min-h-7 rounded-lg border border-line px-1.5 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
              Padrões indicados
            </button>
          </div>
          {modelFields(ROLE_BY_ID.rapido)}
          {modelFields(ROLE_BY_ID.raciocinio)}
        </>}
      </Group>

      <div className="space-y-1 border-t border-line/60 pt-2">
        <button
          type="button"
          onClick={() => onAdvanced(!advanced)}
          aria-pressed={advanced}
          title={advanced ? "Alternar menu de ajustes para o modo Básico" : "Alternar menu de ajustes para o modo Avançado"}
          className="flex w-full items-center justify-between gap-2 px-1 py-1 text-[11.5px] text-muted transition-colors hover:text-ink"
        >
          <span>Menu de ajustes: <b className="font-semibold text-ink-soft">{advanced ? "Avançado" : "Básico"}</b></span>
          <SlidersHorizontal size={13} className={cx("shrink-0", advanced ? "text-clay" : "opacity-75")} />
        </button>
        {onPinDefaults && (
          <button
            type="button"
            onClick={() => {
              onPinDefaults({ ...settings });
              setPinNote("Padrões fixados");
              window.setTimeout(() => setPinNote(null), 1800);
            }}
            title="Fixar os ajustes atuais como padrão deste modo (salvo no servidor)"
            className="flex w-full items-center justify-between gap-2 px-1 py-1 text-[11.5px] text-muted transition-colors hover:text-ink"
          >
            <span>{pinNote ?? "Fixar atuais como default"}</span>
            <Pin size={13} className={cx("shrink-0", hasPinnedDefaults ? "text-clay" : "opacity-75")} />
          </button>
        )}
        <button
          type="button"
          onClick={() => { apply({ ...defaults }, "Ajustes do modo restaurados", true); onRestore?.(); }}
          title="Restaurar os ajustes padrão deste modo"
          className="flex w-full items-center justify-between gap-2 px-1 py-1 text-[11.5px] text-muted transition-colors hover:text-ink"
        >
          <span>Restaurar padrões deste modo</span>
          <RotateCcw size={13} className="shrink-0 opacity-75" />
        </button>
        {hasPinnedDefaults && onResetFactoryDefaults && (
          <button
            type="button"
            onClick={() => {
              onResetFactoryDefaults();
              setPinNote("Padrão de fábrica");
              window.setTimeout(() => setPinNote(null), 1800);
            }}
            title="Remover os padrões fixados e voltar ao padrão de fábrica do sistema"
            className="flex w-full items-center justify-between gap-2 px-1 py-0.5 text-[11px] text-muted/80 transition-colors hover:text-ink"
          >
            <span>Desafixar (voltar ao padrão de fábrica)</span>
          </button>
        )}
      </div>
    </div>
  );
}
