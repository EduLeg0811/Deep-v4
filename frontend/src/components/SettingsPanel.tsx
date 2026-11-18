import { Brain, Check, ChevronDown, ChevronsDownUp, ChevronsUpDown, Cpu, Database, DoorOpen, LayoutGrid, Library, List, Minus, PenLine, Plus, RotateCcw, Search } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import type { EncMode, GlossaryMode, Options, Settings, ShowcaseMode } from "../lib/types";
import { toneVars, type Tone } from "../lib/tones";
import { allButtonSources, ENC_INDEX, hiddenEnc, menuSources, NO_SOURCES, shortSourceLabel } from "../lib/config";
import { AI_ROLES, allRoles, effortsFor, fitToOptions, PERFIS, resetRoles } from "../lib/settings";
import { VIEW_MODES } from "../lib/viewMode";
import { ALL_TABS, BLOCO_CARDS, CHOICE_TABS, ESSENTIAL_TABS, tabsOf, type ChoiceTab } from "../lib/tabs";
import { cx, InfoTip, Segmented } from "./ui";

type CardId = "sources" | "porteira" | "search" | "list" | "comp" | "tabs" | "base" | "writing" | "extra" | "models";

/** Ajustes de cada card (com o nome curto): o ponto no título acende quando algum difere do padrão. Os cards seguem
 * a ordem da pesquisa: fontes, porteira (antes da busca), busca, lista exibida, base canônica (o que a IA lê), redação
 * e abas extras. */
const CARD_KEYS: Record<CardId, [keyof Settings, string][]> = {
  sources: [["sources", "obras"], ["encMode", "Enciclopédia"], ["glossaryMode", "glossário"]],
  porteira: [["porteiraMode", "conferência do termo"], ["termScope", "o que estudar"], ["familyMax", "formas da família"]],
  search: [
    ["searchType", "tipo"], ["lexicalMatch", "correspondência"], ["lexicalStem", "prefixo"],
    ["semanticMinScore", "similaridade"],
  ],
  comp: [["cardsBlocos", "cards"], ["interdisciplinar", "Relações Interdisciplinares"], ["blocosConferencia", "conferência"]],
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
    ...AI_ROLES.flatMap((r): [keyof Settings, string][] => [[r.model, r.name], [r.effort, r.name]]),
    ["interWebSearch", "Relações Interdisciplinares"],
  ],
};

/** Nomes do esforço de raciocínio (o valor enviado à OpenAI segue em inglês). */
const EFFORT_LABELS: Record<string, string> = { none: "nenhum", low: "baixo", medium: "médio", high: "alto" };

type RoleId = (typeof AI_ROLES)[number]["id"];
const ROLE_BY_ID = Object.fromEntries(AI_ROLES.map((r) => [r.id, r])) as Record<RoleId, (typeof AI_ROLES)[number]>;

/** Agrupamento dos 12 papéis: apenas os que compartilham o mesmo modelo e esforço padrão ficam juntos;
 * os que têm modelo ou esforço próprio ficam em controles separados (zero «Misto» no padrão). */
const MODEL_GROUPS: { id: string; name: string; roles: readonly RoleId[]; adjusts?: string; info: string }[] = [
  {
    id: "sintese",
    name: "Raciocínio",
    roles: ["raciocinio"],
    adjusts: "Foco, Relação e Tabelas",
    info: "O Foco da pesquisa e a comparação entre conceitos na consulta «A e B» (padrão: gpt-6.1-terra · médio).",
  },
  {
    id: "interdisciplinar",
    name: "Relações Interdisciplinares",
    roles: ["interdisciplinar"],
    info: ROLE_BY_ID.interdisciplinar.info,
  },
  {
    id: "cards",
    name: "Cards e Grafo",
    roles: ["secoes", "grafo"],
    adjusts: "Blocos da Compreensão, cards das abas e Grafo",
    info: "Os lotes dos blocos da Compreensão (com o esforço baixo do padrão, eles sobem a médio), os cards da Terminologia e da Neologia, os Termos Associados e os temas e descrições do Grafo (padrão: gpt-6-luna · baixo).",
  },
  {
    id: "orquestrador",
    name: "Orquestrador",
    roles: ["orquestrador"],
    info: ROLE_BY_ID.orquestrador.info,
  },
  {
    id: "porteira_aux",
    name: "Porteira, ponte e sinônimos",
    roles: ["leitura", "conferencia", "ponte", "raro"],
    adjusts: "Leitura da consulta, Conferência (1ª), Ponte e Sinônimos",
    info: "Etapas rápidas de interpretação na Porteira, 1ª conferência no corpus, ponte terminológica e sinônimos do conceito (padrão: gpt-6-luna · baixo).",
  },
  {
    id: "corretor",
    name: "Corretor e sinônimos",
    roles: ["corretor"],
    info: ROLE_BY_ID.corretor.info,
  },
  {
    id: "conferencia2",
    name: "Conferência · 2ª tentativa",
    roles: ["conferencia2"],
    info: ROLE_BY_ID.conferencia2.info,
  },
];

/** Ajuste «Abas» (1.5.039): quais abas a pesquisa produz, além das essenciais (a Compreensão sai sempre); desmarcar
 *  uma aba poupa as chamadas à IA e a carga dela. */
function TabsChoice({ value, onChange }: { value: ChoiceTab[]; onChange: (v: ChoiceTab[]) => void }) {
  const on = new Set(value);
  const flip = (id: ChoiceTab) => onChange(ALL_TABS.filter((t) => (t === id ? !on.has(t) : on.has(t))));
  const btn = "rounded-md px-1.5 py-0.5 text-[11px] text-[var(--tone)] hover:bg-[var(--tone-bg)] disabled:opacity-40";
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11.5px] text-muted">{value.length} de {ALL_TABS.length} marcadas</span>
        <span className="flex gap-1">
          <button type="button" className={btn} disabled={value.length === ALL_TABS.length} onClick={() => onChange([...ALL_TABS])}>Todas</button>
          <button type="button" className={btn} disabled={!value.length} onClick={() => onChange([])}>Nenhuma</button>
        </span>
      </div>
      <ul className="space-y-0.5">
        {CHOICE_TABS.map((t) => (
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
        <span>Sempre: {ESSENTIAL_TABS.map((t) => t.label).join(", ")}. Na consulta «A e B», a Relação e as Tabelas comparativas também.</span>
      </p>
    </div>
  );
}

/** A Compreensão (1.6.000, ADR 0005): os cards montados dos blocos, escolhidos um a um. Cada card desmarcado poupa os
 *  lotes dos blocos dele, e o bloco pode ser gerado depois, na própria aba. */
function CardsChoice({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const all = BLOCO_CARDS.map((c) => c.id);
  const on = new Set(value.length ? value : all);
  const flip = (id: string) => {
    const next = all.filter((c) => (c === id ? !on.has(c) : on.has(c)));
    onChange(next.length === all.length ? [] : next);  // todos = vazio (o padrão)
  };
  return (
    <div className="space-y-1">
      <ul className="space-y-0.5" aria-label="Cards da Compreensão">
        {BLOCO_CARDS.map((c) => (
          <li key={c.id}>
            <label className={cx("flex items-start gap-2 rounded-md px-1 py-0.5", c.fixed ? "" : "cursor-pointer hover:bg-[var(--tone-bg)]/50")}>
              <input type="checkbox" checked={c.fixed || on.has(c.id)} disabled={c.fixed} onChange={() => flip(c.id)}
                className="mt-[3px] accent-[var(--tone)]" />
              <span className="min-w-0 text-[12.5px] leading-snug">
                <span className="text-ink">{c.label}</span>
                <span className="block text-[11px] text-muted">{c.fixed ? `${c.hint} · sempre (a lente dos outros)` : c.hint}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      <p className="px-1 text-[11px] leading-snug text-muted">
        Etimologia, Sinônimos, Terminologia e Remissiologia vêm das abas Terminologia, Neologia, Verbetes e Pensatas, sem
        custo próprio. Um card desmarcado pode ser gerado depois, na própria aba.
      </p>
    </div>
  );
}

function same(a: unknown, b: unknown): boolean {
  const k = (v: unknown) => JSON.stringify(Array.isArray(v) ? [...v].sort() : v ?? null);
  return k(a) === k(b);
}

function Group({ tone, icon, title, changed, open, onToggle, children }: {
  tone: Tone; icon: ReactNode; title: string; changed: string[]; open: boolean; onToggle: () => void; children: ReactNode;
}) {
  return (
    <section style={toneVars(tone)} className="rounded-xl border border-line bg-surface/70 px-2.5 py-2">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className={cx("flex w-full items-center gap-1.5 text-left text-[11px] font-semibold tracking-wide text-[var(--tone)] uppercase", open && "mb-2")}
      >
        <span className="grid size-5 place-items-center rounded-md bg-[var(--tone-bg)]">{icon}</span>
        <span className="truncate">{title}</span>
        {changed.length > 0 && (
          <span
            title={`Diferente do padrão: ${changed.join(", ")}`}
            aria-label={`${changed.length} ${changed.length === 1 ? "ajuste diferente" : "ajustes diferentes"} do padrão`}
            className="size-1.5 shrink-0 rounded-full bg-[var(--tone)]"
          />
        )}
        <ChevronDown size={13} className={cx("ml-auto shrink-0 opacity-60 transition-transform", !open && "-rotate-90")} />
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
        className={cx("relative block h-5 w-9 rounded-full transition-colors", checked ? "bg-[var(--tone)]" : "bg-line-strong")}
      >
        <span className={cx("absolute top-0.5 size-4 rounded-full bg-white shadow-sm transition-all", checked ? "left-[18px]" : "left-0.5")} />
      </button>
    </Row>
  );
}

function Stepper({ value, min, max, step = 1, onChange }: { value: number; min: number; max: number; step?: number; onChange: (v: number) => void }) {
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
      <button type="button" aria-label="Diminuir" onClick={() => onChange(clamp(value - step))} className="px-1.5 text-muted hover:text-ink">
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
          else if (e.key === "Escape") { setDraft(null); e.currentTarget.blur(); }
        }}
        aria-label={`Valor (${min}–${max})`}
        className="w-full min-w-0 [appearance:textfield] bg-transparent text-center text-[12.5px] font-semibold tabular-nums outline-none [&::-webkit-inner-spin-button]:appearance-none"
      />
      <button type="button" aria-label="Aumentar" onClick={() => onChange(clamp(value + step))} className="px-1.5 text-muted hover:text-ink">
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
}) {
  // cards dos ajustes: todos recolhidos ao abrir (não persiste)
  const [open, setOpen] = useState<Partial<Record<CardId, boolean>>>({ sources: true }); // só Obras abre já expandido
  const changed = (id: CardId) =>
    [...new Set(CARD_KEYS[id].filter(([k]) => !same(settings[k] ?? defaults[k], defaults[k])).map(([, name]) => name))];
  const gp = (id: CardId) => ({ open: !!open[id], changed: changed(id), onToggle: () => setOpen((o) => ({ ...o, [id]: !o[id] })) });
  // aviso breve de que os padrões voltaram
  const [restored, setRestored] = useState(false);
  useEffect(() => {
    if (!restored) return;
    const t = setTimeout(() => setRestored(false), 3500);
    return () => clearTimeout(t);
  }, [restored]);
  const groupIds: CardId[] = advanced ? ["sources", "porteira", "search", "list", "comp", "tabs", "base", "writing", "extra", "models"]
    : ["sources", "search", "list", "comp", "tabs", "models"];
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
    // "todos" = todas menos as ocultas do Básico (Minitertúlias, Projeciologia 1986, Zéfiro), também no Avançado
    const ids = allButtonSources(allSources, enc).map((s) => s.indexId);
    set("sources", ids.length === allSources.length ? [] : ids);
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

  return (
    <div className="space-y-2 px-3 pb-4">
      <div className="relative flex justify-center gap-0.5 text-[11.5px]" role="tablist" aria-label="Modo dos ajustes">
        <button
          type="button"
          onClick={toggleAll}
          title={allOpen ? "Retrair todos" : "Expandir todos"}
          aria-label={allOpen ? "Retrair todos os cards" : "Expandir todos os cards"}
          className="absolute top-0 right-0 rounded-md p-1 text-muted/70 hover:bg-line/60 hover:text-ink"
        >
          {allOpen ? <ChevronsDownUp size={14} /> : <ChevronsUpDown size={14} />}
        </button>
        {([[false, "Básico"], [true, "Avançado"]] as const).map(([adv, label]) => (
          <button
            key={label}
            role="tab"
            aria-selected={advanced === adv}
            onClick={() => onAdvanced(adv)}
            className={cx(
              "rounded-md px-2.5 py-0.5 transition-colors",
              advanced === adv ? "bg-line/70 font-medium text-ink" : "text-muted hover:text-ink",
            )}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-3 gap-1" role="group" aria-label="Perfis">
        {PERFIS.map((pf) => (
          <button key={pf.id} type="button" title={pf.info}
            onClick={() => setSettings(pf.aplicar(settings, options))}
            className="rounded-lg border border-line px-1.5 py-1 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
            {pf.nome}
          </button>
        ))}
      </div>

      <Group tone="fontes" icon={<Library size={11} />} title={`Fontes · ${visibleSelected}/${visibleSources.length || "–"} obras`} {...gp("sources")}>
        <div className="flex flex-wrap gap-1">
          {visibleSources.map((s) => {
            const on = selected.includes(s.indexId);
            return (
              <button
                key={s.indexId}
                type="button"
                onClick={() => toggleSource(s.indexId)}
                title={`${s.label} · ${s.records} registros`}
                className={cx(
                  "inline-flex max-w-full items-center gap-1 truncate rounded-full border px-2 py-0.5 text-[11px] transition-all",
                  on ? "border-[var(--fontes-pill-bd)] bg-[var(--fontes-pill-bg)] font-medium text-[var(--fontes-pill-fg)]"
                    : "border-line text-muted hover:border-line-strong hover:text-ink",
                )}
              >
                {on && <Check size={10} className="shrink-0" />}
                <span className="truncate">{shortSourceLabel(s.label)}</span>
              </button>
            );
          })}
        </div>
        <div className="flex gap-3 text-[11px] text-muted">
          <button className="hover:text-ink hover:underline" onClick={selectAllSources}>Todos</button>
          <button className="hover:text-ink hover:underline" onClick={() => set("sources", [NO_SOURCES])}>Nenhum</button>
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
        {advanced && <>
          <SubHead title="Glossário" />
          <GlossaryFields mode={settings.glossaryMode ?? "canonical"} onMode={(v) => set("glossaryMode", v)} />
        </>}
      </Group>

      {advanced && (
        <Group tone="clay" icon={<DoorOpen size={11} />} title="Porteira" {...gp("porteira")}>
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
          <Row label="Formas da família no funil" info="Quantas formas da Família Léxica (derivados do mesmo radical mostrados na porteira e na camada Família) o funil do backend lê como apoio no Campo Semântico. Na porteira, as excedentes ficam marcadas como «fora do teto». Padrão: 12.">
            <Stepper value={settings.familyMax ?? 12} min={1} max={40} onChange={(v) => set("familyMax", v)} />
          </Row>
        </Group>
      )}

      <Group tone="teal" icon={<Search size={11} />} title="Busca nas obras" {...gp("search")}>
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
        {advanced && type !== "semantic" && <>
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

        {advanced && type !== "lexical" && <>
          <SubHead title="Semântica" />
          <Range label="Similaridade mínima" info="Semelhança de sentido (embeddings) para o trecho virar candidato; o corte de relevância da IA é unificado com o «Corte da nota (0–10)» da Base canônica." value={settings.semanticMinScore}
            min={0.3} max={0.8} step={0.05} shown={settings.semanticMinScore.toFixed(2)} onChange={(v) => set("semanticMinScore", v)} />
        </>}
      </Group>

      <Group tone="olive" icon={<List size={11} />} title="Lista de resultados" {...gp("list")}>
        <Row label={type === "semantic" ? "Trechos" : "Trechos por obra"}
          info={<>Quantos trechos as abas Busca léxica e Busca semântica mostram de início; o «Mostrar mais» guarda até o triplo.
            {" "}{type === "lexical" ? "Por obra." : type === "semantic" ? "No total." : "Léxica: por obra. Semântica: no total."}
            {" "}Não muda o que a IA lê (Base canônica).</>}>
          <Stepper value={settings.lexicalPerSource} min={1} max={200} onChange={(v) => set("lexicalPerSource", v)} />
        </Row>
        {advanced && type !== "semantic" && <>
          <Block label="Quais mostrar" info={<>
            <b>IA:</b> os que mais explicam o conceito, pela nota da IA, entre todos os parágrafos avaliados.<br />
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
        {advanced && (
          <Block label="Exibição das abas" info="Linhas: um card por linha. Cards: vários por linha. Texto: corrido, sem cards. Vale para todas as abas, menos Grafos; cada aba tem seu próprio seletor.">
            <Segmented full compact value={settings.viewMode} onChange={(v) => set("viewMode", v)} options={VIEW_MODES} />
          </Block>
        )}
      </Group>

      <Group tone="lav" icon={<Brain size={11} />}
        title={`Compreensão · ${(settings.cardsBlocos?.length || BLOCO_CARDS.length)}/${BLOCO_CARDS.length} cards`} {...gp("comp")}>
        <CardsChoice value={settings.cardsBlocos ?? []} onChange={(v) => set("cardsBlocos", v)} />
        <Switch
          label="Relações Interdisciplinares"
          info="Áreas do conhecimento fora da Conscienciologia (3 a 6), cada uma pesquisada com busca na internet: a etapa mais cara e demorada da pesquisa. Desligadas no padrão; ligadas, saem na aba Interrelações e nos Campos da Compreensão. Modelo e esforço em Modelos e esforços."
          checked={settings.interdisciplinar ?? false}
          onChange={(v) => set("interdisciplinar", v)}
        />
        {advanced && (
          <Switch
            label="Conferência dos blocos"
            info="No fim, cada citação de cada item é conferida (a que não sustenta sai), os itens repetidos entre blocos saem, o item de outro bloco fica marcado «fronteira?» e cada bloco recebe uma nota; o bloco reprovado é refeito uma vez. Perguntas à Decisions API e, no máximo, uma chamada a mais por bloco reprovado."
            checked={settings.blocosConferencia ?? true}
            onChange={(v) => set("blocosConferencia", v)}
          />
        )}
      </Group>

      <Group tone="sage" icon={<LayoutGrid size={11} />} title={`Abas · ${tabsOf(settings).length}/${ALL_TABS.length}`} {...gp("tabs")}>
        <TabsChoice value={tabsOf(settings)} onChange={(v) => set("tabs", v)} />
      </Group>

      {advanced && <>
        <Group tone="lav" icon={<Database size={11} />} title="Base canônica" {...gp("base")}>
          <Row label="Avaliados por obra" info="Parágrafos do termo que a IA (Decisions API: nota e aspecto, sem gerar texto) avalia em cada obra. Se a obra tem até tantos, todos; acima disso, os primeiros pelo BM25 e, mais fundo (até o dobro), os que trazem o termo no título, em negrito ou na Definologia. É a base de entrada: cada parágrafo dela recebe nota uma vez, e o custo da Decisions cresce com ela.">
            <Stepper value={settings.aiPool ?? 1000} min={50} max={5000} step={50} onChange={(v) => set("aiPool", v)} />
          </Row>
          <Row label="Teto somado" info="Teto da base de entrada somadas as obras: com muitas obras, cada uma fica com a sua parte. Quando o teto deixa parágrafos de fora, a pesquisa avisa em quais obras.">
            <Stepper value={settings.aiTotal ?? 6000} min={1000} max={30000} step={1000} onChange={(v) => set("aiTotal", v)} />
          </Row>
          {selected.length * (settings.aiPool ?? 1000) > (settings.aiTotal ?? 6000) && (
            <p className="-mt-0.5 text-[11px] leading-snug text-muted">
              Com {selected.length} obras, o teto de {(settings.aiTotal ?? 6000).toLocaleString("pt-BR")} somadas deixa cada uma com até {Math.floor((settings.aiTotal ?? 6000) / selected.length)}.
            </p>
          )}
          <SubHead title="Escolha dos trechos" />
          <Row label="Corte da nota (1–10)" info="Nota contínua da IA: quanto o parágrafo acrescenta sobre o conceito (definição, taxologias/tipos, escalas, critérios, técnicas, repercussões, contrastes). Abaixo do corte o trecho fica de fora, mesmo que a base fique menor; o piso mínimo real do sistema é 1,5 (quem só menciona o termo sai sempre, portanto 1 equivale a 1,5). O padrão 2 aceita casos limítrofes na entrada para que os filtros finos de blocos, sistematização e síntese façam a seleção depois. O verbete, as definições do glossário, cabeçalhos estruturados sobre o termo e as fórmulas «Termo: …» entram sem corte. Vale também para a base da relação e para a aba Busca semântica.">
            <Stepper value={Math.max(1, settings.aiCanonCut ?? 2)} min={1} max={10} onChange={(v) => set("aiCanonCut", v)} />
          </Row>
          <Row label="Trechos na base" info="Teto da base canônica (aba Canônica), com mínimo por obra e por aspecto, e com parte do teto para cada camada do léxico (família 25%, vizinhança 15%); o verbete e o glossário entram fixos. Os blocos da Compreensão leem a base que a ficha do trecho dá a cada um (a Desambiguação, a Antonimologia e a Autopesquisa, a base temática que a triagem tira desta base). Teto maior dá mais trechos à ficha e à triagem e encarece a pesquisa. Cada vaga vai para a nota menos a semelhança com os trechos que já entraram: o que diz algo novo passa à frente da paráfrase. Com vários conceitos, a canônica da relação segue o mesmo teto; a base do card da Relação (até 60 parágrafos conjuntos e 10 de cada conceito) é fixa no registro dos cards.">
            <Stepper value={settings.aiCanon ?? 400} min={10} max={2000} step={10} onChange={(v) => set("aiCanon", v)} />
          </Row>
        </Group>

        <Group tone="sage" icon={<PenLine size={11} />} title="Redação" {...gp("writing")}>
          <Row label="Itens por lista" info="Teto de itens de cada bloco da Compreensão. É teto, não meta: só entra item que a base do bloco sustenta.">
            <Stepper value={settings.compItems ?? 12} min={4} max={30} onChange={(v) => set("compItems", v)} />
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
          <Row label="Verbetes e pensatas" info="Quantos sugerir em cada vitrine. As vitrines saem com as abas Verbetes e Pensatas marcadas (Abas).">
            <Stepper value={Math.max(1, settings.showcaseTotal ?? 12)} min={1} max={60} onChange={(v) => set("showcaseTotal", v)} />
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
              <Stepper value={settings.showcaseCut ?? 5} min={0} max={10} onChange={(v) => set("showcaseCut", v)} />
            </Row>
          )}
          <Row label="Termos do Thesaurus" info="Máximo de termos que andam com o conceito, no mapa de relações (aba Thesaurus).">
            <Stepper value={settings.thesaurusRelated ?? 80} min={10} max={200} onChange={(v) => set("thesaurusRelated", v)} />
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

      <Group tone="indigo" icon={<Cpu size={11} />} title="Modelos e esforços" {...gp("models")}>
        <div className="grid grid-cols-2 gap-1">
          <button type="button" onClick={() => setSettings(allRoles(settings, options, "gpt-6-luna", "low"))}
            title="Todos os papéis no gpt-6-luna, esforço baixo (o mais barato e rápido)"
            className="rounded-lg border border-line px-1.5 py-1 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
            Tudo em luna · baixo
          </button>
          <button type="button" onClick={() => setSettings(resetRoles(settings, options))}
            title="Os modelos e esforços indicados para cada papel (os padrões do app)"
            className="rounded-lg border border-line px-1.5 py-1 text-[11px] text-muted hover:bg-line/50 hover:text-ink">
            Padrões indicados
          </button>
        </div>
        {MODEL_GROUPS.map((g) => {
          const groupModels = [...new Set(g.roles.map((id) => settings[ROLE_BY_ID[id].model] ?? defaults[ROLE_BY_ID[id].model] ?? ""))];
          const groupEfforts = [...new Set(g.roles.map((id) => settings[ROLE_BY_ID[id].effort] ?? defaults[ROLE_BY_ID[id].effort] ?? ""))];
          const mixedModel = groupModels.length > 1;
          const mixedEffort = groupEfforts.length > 1;
          const modelVal = mixedModel ? "__mixed__" : groupModels[0];
          const effortVal = mixedEffort ? "__mixed__" : groupEfforts[0];
          const effortRefModel = mixedModel ? (settings[ROLE_BY_ID[g.roles[0]].model] ?? defaults[ROLE_BY_ID[g.roles[0]].model] ?? "") : modelVal;
          const modelOpts = mixedModel ? [{ value: "__mixed__", label: "Misto (padrão)" }, ...models] : models;
          const effortOpts = mixedEffort ? [{ value: "__mixed__", label: "Misto" }, ...efforts(effortRefModel)] : efforts(effortRefModel);
          if (g.id === "interdisciplinar" && !(settings.interdisciplinar ?? false)) return null;  // desligadas: sem modelo
          return (
            <Block key={g.id} label={g.name} info={g.info}>
              {g.adjusts && <p className="-mt-0.5 text-[10.5px] leading-snug text-muted">Ajusta: {g.adjusts}</p>}
              <div className="grid grid-cols-[minmax(0,1fr)_82px] gap-1">
                <MiniSelect label={`Modelo · ${g.name}`} value={modelVal} onChange={setGroupModel(g.roles)} options={modelOpts} />
                <MiniSelect label={`Esforço · ${g.name}`} value={effortVal} onChange={setGroupEffort(g.roles)} options={effortOpts} />
              </div>
              {g.id === "interdisciplinar" && (
                <div className="pt-1">
                  <Switch
                    label="Busca na web"
                    info="Consulta a internet em cada área externa para confirmar obras (título e ano) e citações literais. A OpenAI cobra US$ 10 por mil buscas, além do texto lido, e cada área leva 1–2 min. As Relações Interdisciplinares saem com a aba Interrelações marcada (Abas)."
                    checked={settings.interWebSearch ?? true}
                    onChange={(v) => set("interWebSearch", v)}
                  />
                </div>
              )}
            </Block>
          );
        })}
        <p className="text-[11px] leading-snug text-muted">
          A Decisions API (notas, triagens, perguntas fechadas e a ficha dos trechos) usa o gpt-6-luna, fixo no
          MainServer. Na Compreensão (os blocos), a 2ª etapa da ficha usa o gpt-6.1-terra · baixo e a síntese dos
          cards o gpt-6-luna, calibrados na medição; os lotes seguem as Seções.
        </p>
      </Group>

      <div className="space-y-1 pt-1">
        <button
          onClick={() => { setSettings({ ...defaults }); onRestore?.(); setRestored(true); }}
          title="Restaurar os ajustes padrão"
          className="flex w-full items-center justify-center gap-1.5 rounded-xl py-1.5 text-xs whitespace-nowrap text-muted hover:bg-line/50 hover:text-ink"
        >
          <RotateCcw size={13} /> Restaurar
        </button>
        {restored && (
          <p role="status" className="flex items-center justify-center gap-1.5 text-xs text-[var(--tone-sage-fg)]">
            <Check size={13} /> Ajustes restaurados aos padrões
          </p>
        )}
      </div>
    </div>
  );
}
