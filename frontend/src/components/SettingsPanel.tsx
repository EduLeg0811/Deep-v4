import { Brain, Check, ChevronDown, GitBranch, Info, LayoutGrid, Library, Minus, Plus, RotateCcw, Search, SlidersHorizontal } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import type { EncMode, GlossaryMode, Options, Settings, ShowcaseMode } from "../lib/types";
import { toneVars, type Tone } from "../lib/tones";
import { ENC_INDEX, hiddenEnc, menuSources, NO_SOURCES, shortSourceLabel } from "../lib/config";
import { AI_ROLES, allRoles, effortsFor, fitToOptions, PERFIS, resetRoles, useStoredState } from "../lib/settings";
import { VIEW_MODES } from "../lib/viewMode";
import { ALL_TABS, BLOCO_CARDS, CHOICE_TABS, ESSENTIAL_TABS, tabsOf, type ChoiceTab } from "../lib/tabs";
import { cx, InfoTip, Segmented } from "./ui";

type GroupId = "sources" | "query" | "produce" | "advanced";

const PROFILE_KEYS: readonly (keyof Settings)[] = [
  ...AI_ROLES.flatMap(({ model, effort }) => [model, effort]),
  "interdisciplinar", "interWebSearch", "blocosConferencia", "cardsBlocos", "tabs", "aiCanon",
];

const GROUP_KEYS: Record<GroupId, [keyof Settings, string][]> = {
  sources: [["sources", "obras"], ["encMode", "Enciclopédia"]],
  query: [
    ["porteiraMode", "porteira"], ["termScope", "o que estudar"], ["searchType", "tipo de busca"],
    ["lexicalPerSource", "trechos por obra"], ["lexicalMatch", "correspondência"], ["ordering", "ordenação"],
  ],
  produce: [
    ["cardsBlocos", "blocos"], ["interdisciplinar", "web"], ["tabs", "abas"],
    ["viewMode", "exibição"], ["displayOrder", "ordem"],
  ],
  advanced: [
    ["glossaryMode", "glossário"], ["familyMax", "família"], ["lexicalStem", "prefixo"],
    ["semanticMinScore", "similaridade"], ["semanticGlossaryContext", "glossário semântico"],
    ["aiPool", "avaliados por obra"], ["aiTotal", "teto somado"], ["aiCanonCut", "corte"], ["aiCanon", "trechos na base"],
    ["compItems", "itens por lista"], ["comparisonTables", "tabelas"], ["blocosConferencia", "conferência"],
    ["earlyCore", "definição antecipada"], ["showcaseTotal", "vitrines"], ["showcaseMode", "origem das vitrines"],
    ["showcaseCut", "corte das vitrines"], ["thesaurusRelated", "Thesaurus"], ["llmCache", "cache"],
    ...AI_ROLES.flatMap((r): [keyof Settings, string][] => [[r.model, r.name], [r.effort, r.name]]),
  ],
};

const EFFORT_LABELS: Record<string, string> = { none: "nenhum", low: "baixo", medium: "médio", high: "alto" };
type RoleId = (typeof AI_ROLES)[number]["id"];
const ROLE_BY_ID = Object.fromEntries(AI_ROLES.map((r) => [r.id, r])) as Record<RoleId, (typeof AI_ROLES)[number]>;

export const CARDS_NENHUM = "nenhum";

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
  advanced,
  onAdvanced,
  onRestore,
  onOpenCorpus,
}: {
  options: Options | null;
  settings: Settings;
  setSettings: (s: Settings) => void;
  defaults: Settings;
  advanced: boolean;
  onAdvanced: (advanced: boolean) => void;
  onRestore?: () => void;
  onOpenCorpus?: () => void;
}) {
  const corpus = settings.researchMode === "corpus";
  const [open, setOpen] = useState<Partial<Record<GroupId, boolean>>>({ sources: true, query: true });
  const [profileInfo, setProfileInfo] = useState(false);
  const [personalized, setPersonalized] = useStoredState<Partial<Settings> | null>("dr.personalizedProfile", null);
  const [feedback, setFeedback] = useState<{ message: string; previous: Settings; applied: Settings; restore: boolean } | null>(null);

  const changed = (id: GroupId) =>
    [...new Set(GROUP_KEYS[id].filter(([k]) => !same(settings[k] ?? defaults[k], defaults[k])).map(([, name]) => name))];

  const gp = (id: GroupId) => ({
    open: id === "advanced" ? advanced : !!open[id],
    changed: changed(id),
    onToggle: () => {
      if (id === "advanced") onAdvanced(!advanced);
      else setOpen((o) => ({ ...o, [id]: !o[id] }));
    },
  });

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

  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setSettings({ ...settings, [k]: v });
  const allSources = options?.sources ?? [];
  const noneSelected = settings.sources.includes(NO_SOURCES);
  const selected = noneSelected ? [] : settings.sources.length ? settings.sources : allSources.map((s) => s.indexId);
  const enc = settings.encMode ?? "all";
  const hidden = hiddenEnc(enc);
  const toggleSource = (id: string) => {
    const base = selected.filter((x) => !hidden.includes(x));
    const next = base.includes(id) ? base.filter((x) => x !== id) : [...base, id];
    set("sources", next.length === 0 ? [NO_SOURCES] : next.length === allSources.length ? [] : next);
  };
  const selectAllSources = () => {
    if (visibleSources.length) set("sources", visibleSources.map((s) => s.indexId));
  };
  const setEnc = (mode: EncMode) => {
    const encIds = Object.values(ENC_INDEX);
    const rest = selected.filter((x) => !encIds.includes(x));
    const next = selected.some((x) => encIds.includes(x)) ? [...rest, ENC_INDEX[mode]] : rest;
    setSettings({ ...settings, encMode: mode, sources: next.length ? next : [NO_SOURCES] });
  };
  const visibleSources = menuSources(allSources, true, enc);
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
      {/* Cabeçalho enxuto: 1 única barra sem empilhar Básico/Avançado */}
      <div className="sticky top-0 z-10 -mx-3 flex items-center justify-between gap-1.5 border-b border-line/70 bg-sidebar/95 px-3 py-1.5 backdrop-blur-xs">
        <span className="text-[11px] font-semibold tracking-wide text-clay uppercase">
          {corpus ? "Ajustes · Busca Corpus" : "Ajustes · Deep Research"}
        </span>
        <button
          type="button"
          onClick={() => { apply({ ...defaults }, "Ajustes do modo restaurados", true); onRestore?.(); }}
          title="Restaurar os ajustes padrão deste modo"
          aria-label="Restaurar padrões"
          className="grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-line/60 hover:text-ink"
        >
          <RotateCcw size={13} />
        </button>
      </div>

      {/* Perfis rápidos (apenas Deep Research) */}
      {!corpus && (
        <div className="space-y-1">
          <div className="flex items-center gap-0.5" role="group" aria-label="Perfis de pesquisa">
            {PERFIS.map((pf) => (
              <button key={pf.id} type="button" aria-pressed={profile?.id === pf.id} onClick={() => chooseProfile(pf)}
                className={cx("min-h-7 flex-1 rounded-lg border border-line px-0.5 text-[10px] hover:bg-line/50 hover:text-ink",
                  profile?.id === pf.id ? "bg-line/60 font-semibold text-ink" : "text-muted")}>
                {pf.nome}
              </button>
            ))}
            <button type="button" aria-pressed={!profile} disabled={!!profile && !personalized} onClick={choosePersonalized}
              className={cx("min-h-7 flex-1 rounded-lg border border-line px-0.5 text-[10px] enabled:hover:bg-line/50 enabled:hover:text-ink disabled:text-muted/70",
                !profile ? "bg-line/60 font-semibold text-ink" : "text-muted")}>
              Custom
            </button>
            <button type="button" aria-label="Sobre os perfis" aria-expanded={profileInfo} aria-controls="research-profiles-info"
              onClick={() => setProfileInfo(!profileInfo)}
              className="grid size-5 shrink-0 place-items-center rounded-full text-muted hover:bg-line/60 hover:text-ink">
              <Info size={13} aria-hidden />
            </button>
          </div>
          <ul id="research-profiles-info" hidden={!profileInfo} className="space-y-1 rounded-lg bg-surface px-2 py-1.5 text-[11px] leading-snug text-muted">
            {PERFIS.map((pf) => <li key={pf.id}><b>{pf.nome}.</b> {pf.info}</li>)}
            <li><b>Custom.</b> Ativado quando você ajusta manualmente algum parâmetro.</li>
          </ul>
        </div>
      )}
      {feedbackNotice}

      {/* 1. Fontes */}
      <Group tone="fontes" icon={<Library size={11} />} title={`Fontes · ${visibleSelected}/${visibleSources.length || "–"} obras`} {...gp("sources")}>
        <div className="flex flex-wrap gap-1">
          {visibleSources.map((s) => {
            const on = selected.includes(s.indexId);
            return (
              <button key={s.indexId} type="button" aria-pressed={on} onClick={() => toggleSource(s.indexId)}
                title={`${s.label} · ${s.records} registros`}
                className={cx(
                  "inline-flex min-h-6 max-w-full items-center gap-1 truncate rounded-full border px-2 py-0.5 text-[11px] transition-colors",
                  on ? "border-line-strong bg-sidebar font-medium text-ink" : "border-line text-muted hover:border-line-strong hover:text-ink",
                )}>
                {on && <Check size={10} className="shrink-0 text-ink-soft" aria-hidden />}
                <span className="truncate">{shortSourceLabel(s.label)}</span>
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
        </div>
        <SubHead title="Enciclopédia" info="WV: só Waldo Vieira · Autores: demais autores · Todos: completa." />
        <Segmented full compact value={enc} onChange={setEnc} options={[{ value: "wv", label: "WV" }, { value: "authors", label: "Autores" }, { value: "all", label: "Todos" }]} />
      </Group>

      {/* 2. Consulta e Busca */}
      <Group tone="teal" icon={<Search size={11} />} title={corpus ? "Busca" : "Consulta e Busca"}
        summary={type === "hybrid" ? "híbrida" : type === "semantic" ? "semântica" : "léxica"} {...gp("query")}>
        {!corpus && <>
          <Block label="Porteira" info={<><b>Variantes:</b> grafia, sinônimos, acepção e leitura da consulta.<br /><b>Grafia:</b> apenas correção ortográfica rápida.</>}>
            <Segmented full compact value={settings.porteiraMode ?? "variantes"} onChange={(v) => set("porteiraMode", v)}
              options={[{ value: "variantes", label: "Variantes" }, { value: "grafia", label: "Grafia" }]} />
          </Block>
          <Block label="O que estudar" info="Perguntar abre a seleção de Família Léxica e Campo Semântico na porteira.">
            <Segmented full compact value={settings.termScope ?? "ask"} onChange={(v) => set("termScope", v)}
              options={[{ value: "ask", label: "Perguntar" }, { value: "campo", label: "Campo Sem." }, { value: "literal", label: "Literal" }]} />
          </Block>
        </>}
        <Block label="Tipo de busca" info="Léxica: ocorrências literais · Semântica: por significado · Híbrida: ambas.">
          <Segmented full compact value={type} onChange={(v) => set("searchType", v)}
            options={[{ value: "lexical", label: "Léxica" }, { value: "semantic", label: "Semântica" }, { value: "hybrid", label: "Híbrida" }]} />
        </Block>
        <Row label={type === "semantic" ? "Trechos iniciais" : "Trechos por obra"}>
          <Stepper label="Quantidade inicial de trechos" value={settings.lexicalPerSource} min={1} max={200} onChange={(v) => set("lexicalPerSource", v)} />
        </Row>
        {corpus && type !== "semantic" && <>
          <Block label="Correspondência">
            <Segmented full compact value={settings.lexicalMatch} onChange={(v) => set("lexicalMatch", v)}
              options={[{ value: "auto", label: "Auto" }, { value: "all", label: "Todas" }, { value: "any", label: "Alguma" }, { value: "phrase", label: "Frase" }]} />
          </Block>
          <Block label="Ordenação">
            <Segmented full compact value={settings.ordering} onChange={(v) => set("ordering", v)}
              options={[{ value: "bm25", label: "BM25" }, { value: "explain", label: "IA" }, { value: "source_order", label: "Início" }]} />
          </Block>
        </>}
      </Group>

      {/* 3. O que produzir / Vitrines e Exibição */}
      <Group tone={corpus ? "sage" : "lav"} icon={corpus ? <LayoutGrid size={11} /> : <Brain size={11} />}
        title={corpus ? `Vitrines e Exibição · ${showcases.length}/2` : "O que produzir"} {...gp("produce")}>
        {corpus ? <>
          <TabsChoice value={chosenTabs} corpus tables={false} onChange={(v) => set("tabs", ["caderno", ...v])} />
          <SubHead title="Exibição" />
          <Block label="Ordem na lista">
            <Segmented full compact value={settings.displayOrder} onChange={(v) => set("displayOrder", v)}
              options={[{ value: "source", label: "Da obra" }, { value: "relevance", label: "Relevância" }]} />
          </Block>
          <Block label="Formato das abas">
            <Segmented full compact value={settings.viewMode} onChange={(v) => set("viewMode", v)} options={VIEW_MODES} />
          </Block>
        </> : <>
          <SubHead title="Blocos de compreensão" />
          <CardsChoice value={settings.cardsBlocos ?? []} onChange={(v) => set("cardsBlocos", v)} />
          <Switch label="Relações interdisciplinares (web)"
            info="Pesquisa áreas externas na web e aparece em Interrelações e no card Campos."
            checked={webOn}
            onChange={(v) => setSettings({ ...settings, interdisciplinar: v, interWebSearch: v || defaults.interWebSearch })} />
          {webOn && modelFields(ROLE_BY_ID.web)}
          <SubHead title={`Abas extras (${chosenTabs.length}/${ALL_TABS.length})`} />
          <TabsChoice value={chosenTabs} corpus={false} tables={settings.comparisonTables !== false} onChange={(v) => set("tabs", v)} />
        </>}
      </Group>

      {/* 4. Gaveta única: Avançado (recolhida por padrão) */}
      <Group tone="indigo" icon={<SlidersHorizontal size={11} />} title="Avançado" {...gp("advanced")}>
        {type !== "lexical" && <>
          <SubHead title="Busca semântica" />
          {corpus && (
            <Switch label="Usar sentido do glossário"
              info="Combina 70% do vetor da consulta com 30% da definição canônica do glossário quando disponível."
              checked={settings.semanticGlossaryContext ?? true} onChange={(v) => set("semanticGlossaryContext", v)} />
          )}
          <Range label="Similaridade mínima" value={settings.semanticMinScore} min={0.3} max={0.8} step={0.05}
            shown={settings.semanticMinScore.toFixed(2)} onChange={(v) => set("semanticMinScore", v)} />
        </>}

        {type !== "semantic" && <>
          <SubHead title="Busca léxica" />
          {!corpus && (
            <Block label="Correspondência">
              <Segmented full compact value={settings.lexicalMatch} onChange={(v) => set("lexicalMatch", v)}
                options={[{ value: "auto", label: "Auto" }, { value: "all", label: "Todas" }, { value: "any", label: "Alguma" }, { value: "phrase", label: "Frase" }]} />
            </Block>
          )}
          <Switch label="Prefixo das palavras (*)" checked={settings.lexicalStem} onChange={(v) => set("lexicalStem", v)} />
          {!corpus && <>
            <Row label="Formas da família no funil">
              <Stepper label="Formas da família" value={settings.familyMax ?? 12} min={1} max={40} onChange={(v) => set("familyMax", v)} />
            </Row>
            <Block label="Ordenação da lista">
              <Segmented full compact value={settings.ordering} onChange={(v) => set("ordering", v)}
                options={[{ value: "explain", label: "IA" }, { value: "bm25", label: "BM25" }, { value: "source_order", label: "Início" }]} />
            </Block>
            <Block label="Exibição na ordem">
              <Segmented full compact value={settings.displayOrder} onChange={(v) => set("displayOrder", v)}
                options={[{ value: "source", label: "Da obra" }, { value: "relevance", label: "Relevância" }]} />
            </Block>
            <Block label="Formato das abas">
              <Segmented full compact value={settings.viewMode} onChange={(v) => set("viewMode", v)} options={VIEW_MODES} />
            </Block>
          </>}
        </>}

        {!corpus && <>
          <SubHead title="Base canônica" />
          <Row label="Avaliados por obra"><Stepper label="Avaliados por obra" value={settings.aiPool ?? 1000} min={50} max={5000} step={50} onChange={(v) => set("aiPool", v)} /></Row>
          <Row label="Teto somado"><Stepper label="Teto somado" value={settings.aiTotal ?? 6000} min={1000} max={30000} step={1000} onChange={(v) => set("aiTotal", v)} /></Row>
          <Row label="Corte da nota (1–10)"><Stepper label="Corte da nota" value={Math.max(1, settings.aiCanonCut ?? 2)} min={1} max={10} onChange={(v) => set("aiCanonCut", v)} /></Row>
          <Row label="Trechos na base"><Stepper label="Trechos na base" value={settings.aiCanon ?? 400} min={10} max={2000} step={10} onChange={(v) => set("aiCanon", v)} /></Row>

          <SubHead title="Redação e Conferência" />
          <Row label="Itens por lista"><Stepper label="Itens por lista" value={settings.compItems ?? 12} min={4} max={30} onChange={(v) => set("compItems", v)} /></Row>
          <Switch label="Conferência dos blocos" checked={settings.blocosConferencia ?? true} onChange={(v) => set("blocosConferencia", v)} />
          <Switch label="Definição antecipada" checked={settings.earlyCore ?? true} onChange={(v) => set("earlyCore", v)} />
          <Switch label="Tabelas comparativas («A e B»)" checked={settings.comparisonTables ?? true} onChange={(v) => set("comparisonTables", v)} />

          <SubHead title="Vitrines e Thesaurus" />
          <Row label="Itens por vitrine"><Stepper label="Itens por vitrine" value={settings.showcaseTotal ?? 12} min={0} max={60} onChange={(v) => set("showcaseTotal", v)} /></Row>
          <Block label="Origem das vitrines">
            <Segmented<ShowcaseMode> full compact value={settings.showcaseMode ?? "canon"} onChange={(v) => set("showcaseMode", v)}
              options={[{ value: "canon", label: "Canônica" }, { value: "independent", label: "Independente" }]} />
          </Block>
          {(settings.showcaseMode ?? "canon") === "canon" && (
            <Row label="Corte das vitrines (0–10)"><Stepper label="Corte das vitrines" value={settings.showcaseCut ?? 5} min={0} max={10} onChange={(v) => set("showcaseCut", v)} /></Row>
          )}
          <Row label="Termos do Thesaurus"><Stepper label="Termos do Thesaurus" value={settings.thesaurusRelated ?? 80} min={10} max={200} onChange={(v) => set("thesaurusRelated", v)} /></Row>
        </>}

        {corpus && showcases.length > 0 && <>
          <SubHead title="Vitrines" />
          <Row label="Itens por vitrine"><Stepper label="Itens por vitrine" value={settings.showcaseTotal ?? 12} min={0} max={60} onChange={(v) => set("showcaseTotal", v)} /></Row>
        </>}

        <SubHead title="Glossário e Sistema" />
        <GlossaryFields mode={settings.glossaryMode ?? "canonical"} onMode={(v) => set("glossaryMode", v)} />
        <Switch label="Respostas em cache" checked={settings.llmCache !== false} onChange={(v) => set("llmCache", v)} />

        <SubHead title={corpus ? "Modelo da grafia" : "Modelos e esforços"} />
        {corpus ? modelFields(ROLE_BY_ID.rapido, "Correção de grafia") : <>
          <div className="grid grid-cols-2 gap-1">
            <button type="button" onClick={() => apply(allRoles(settings, options, "gpt-6-luna", "low"), "Modelos econômicos aplicados")}
              className="min-h-7 rounded-lg border border-line px-1.5 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
              Tudo em luna · baixo
            </button>
            <button type="button" onClick={() => apply(resetRoles(settings, options), "Modelos restaurados")}
              className="min-h-7 rounded-lg border border-line px-1.5 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
              Padrões indicados
            </button>
          </div>
          {modelFields(ROLE_BY_ID.rapido)}
          {modelFields(ROLE_BY_ID.raciocinio)}
        </>}

        {onOpenCorpus && (
          <button type="button" onClick={onOpenCorpus}
            className="mt-1 flex w-full items-center justify-center gap-1.5 rounded-lg border border-line bg-paper px-2.5 py-1.5 text-[11.5px] font-medium text-ink-soft transition-colors hover:border-clay/40 hover:text-clay">
            <GitBranch size={12} /> Mapa de Continuidade do Corpus
          </button>
        )}
      </Group>
    </div>
  );
}
