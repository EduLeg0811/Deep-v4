import { Loader2 } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";
import { toneVars, type Tone } from "../../lib/tones";
import type { ViewMode } from "../../lib/viewMode";
import type { GraphWatchState } from "../../lib/types";
import { cx } from "../ui";
import { ViewModeSelect } from "../ViewMode";
import { type Tab } from "./shared";
import { REGISTRY_COUNTED, REGISTRY_GROUPS } from "./tabsRegistry";

export interface TabSpec {
  id: Tab;
  label: string;
  icon: ReactNode;
  count?: number;
  tone: Tone;
  /** 1.5.004: a aba ficou sem material (fora de foco nos Ajustes ou vazia nesta pesquisa): esmaecida, com o motivo. */
  off?: string;
}

// as abas cujo número diz se há material (derivado do registro único em tabsRegistry.ts)
const COUNTED: Tab[] = REGISTRY_COUNTED;

/** 1.6.008: os grupos da barra, na ordem do pipeline (das bases ao que se entrega). A 1ª linha mostra os grupos; a 2ª, as
 *  abas do grupo escolhido. Aba fora de todo grupo não aparece: toda aba nova entra num deles. */
export const TAB_GROUPS: { id: string; label: string; tabs: Tab[] }[] = REGISTRY_GROUPS;

/** O grupo de uma aba. */
export function groupOf(tab: Tab): string | undefined {
  return TAB_GROUPS.find((g) => g.tabs.includes(tab))?.id;
}

/** As abas presentes, por grupo (na ordem de TAB_GROUPS), sem os grupos vazios. */
export function groupTabs(tabs: TabSpec[]): { id: string; label: string; tabs: TabSpec[] }[] {
  const by = new Map(tabs.map((t) => [t.id, t]));
  return TAB_GROUPS.map((g) => ({ ...g, tabs: g.tabs.flatMap((id) => (by.has(id) ? [by.get(id)!] : [])) }))
    .filter((g) => g.tabs.length);
}

export const TAB_OFF_MSG = "Desligada nesta pesquisa (Ajustes › Abas): marque-a e pesquise de novo para produzi-la";

/** O motivo de a aba ficar esmaecida, ou nada. `disabled`: as abas desligadas nos Ajustes (› Abas) nesta pesquisa;
 *  `alsoCounted`: outras abas cujo número diz o material nesta pesquisa; `skip`: abas sem número por outro motivo (a
 *  relação escolhida na consulta «A e B»); `failed`: abas cuja etapa deu erro. Durante a pesquisa, só as desligadas
 *  contam. */
export function tabOff(t: Pick<TabSpec, "id" | "count">, o: { running: boolean; disabled?: Tab[]; alsoCounted?: Tab[];
  skip?: Tab[]; failed?: Tab[] }): string | undefined {
  if (o.disabled?.includes(t.id)) return TAB_OFF_MSG;
  if (o.running || o.skip?.includes(t.id)) return undefined;
  if (o.failed?.includes(t.id) && !t.count) return "A etapa falhou nesta pesquisa (o erro está no painel da pesquisa)";
  if ((COUNTED.includes(t.id) || !!o.alsoCounted?.includes(t.id)) && !t.count) return "Sem material nesta pesquisa";
  return undefined;
}

export interface SubTabSpec {
  id: string;
  label: string;
  icon?: ReactNode;
  count?: number;
  tone: Tone;
}

/** Barra de abas fixa no topo, em dois níveis (1.6.008): os grupos e, abaixo, as abas do grupo da aba ativa; abaixo
 *  dela, a exibição (linhas, cards, texto) própria da aba ativa. */
export function TabBar({ tabs, tab, onTab, subTabs, subTab, onSubTab, graphState, mode, onMode, onResetMode }: {
  tabs: TabSpec[];
  tab: Tab;
  onTab: (t: Tab) => void;
  /** Sub-abas dinâmicas na 2ª linha (ex.: sub-abas da Taxonomia). */
  subTabs?: SubTabSpec[];
  subTab?: string;
  onSubTab?: (id: string) => void;
  graphState: GraphWatchState;
  mode: ViewMode;
  onMode: (v: ViewMode) => void;
  /** Definido quando a aba tem exibição própria: volta a seguir o ajuste global. */
  onResetMode?: () => void;
}) {
  const groups = groupTabs(tabs);
  const active = groups.find((g) => g.tabs.some((t) => t.id === tab)) ?? groups[0];
  // a última aba vista em cada grupo: voltar ao grupo volta a ela
  const last = useRef<Record<string, Tab>>({});
  const activeId = active?.id;
  useEffect(() => { if (activeId) last.current[activeId] = tab; }, [activeId, tab]);
  const openGroup = (g: (typeof groups)[number]) => {
    const seen = g.tabs.find((t) => t.id === last.current[g.id]);
    onTab((seen ?? g.tabs.find((t) => !t.off) ?? g.tabs[0]).id);
  };
  const building = graphState === "building";
  return (
    <>
    <div data-tabbar className="sticky top-0 z-10 -mx-2 space-y-1 bg-paper/85 px-2 py-2 backdrop-blur-md">
      <div role="tablist" aria-label="Grupos" className="flex flex-wrap gap-1 rounded-2xl border border-line bg-surface p-1">
        {groups.map((g) => {
          const on = g.id === active?.id;
          const allOff = g.tabs.every((t) => t.off);
          return (
            <button key={g.id} role="tab" aria-selected={on} onClick={() => openGroup(g)}
              title={g.tabs.map((t) => t.label).join(" · ")}
              className={cx(
                "relative inline-flex items-center gap-1.5 rounded-xl px-3 py-1 text-[13px] font-semibold tracking-wide transition-colors",
                on ? "text-ink" : allOff ? "text-muted opacity-40 hover:opacity-70" : "text-muted hover:text-ink",
              )}>
              {on && (
                <motion.span layoutId="tabgroup-bg" className="absolute inset-0 rounded-xl bg-[var(--line)]"
                  transition={{ type: "spring", bounce: 0.15, duration: 0.4 }} />
              )}
              <span className="relative">{g.label}</span>
              {g.tabs.some((t) => t.id === "grafo") && building && (
                <Loader2 size={11} className="relative animate-spin" aria-label="Grafo em construção" />
              )}
            </button>
          );
        })}
      </div>
      {active && (
        <div role="tablist" aria-label={active.label} className="flex flex-wrap gap-1 px-1">
          {subTabs && subTabs.length > 0 && onSubTab ? (
            subTabs.map((st) => (
              <button
                key={st.id}
                role="tab"
                aria-selected={subTab === st.id}
                onClick={() => onSubTab(st.id)}
                style={toneVars(st.tone)}
                className={cx(
                  "relative inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-sm font-medium transition-colors",
                  subTab === st.id ? "text-[var(--tone)]" : "text-muted hover:text-ink",
                )}
              >
                {subTab === st.id && (
                  <motion.span layoutId="tab-bg" className="absolute inset-0 rounded-xl bg-[var(--tone-bg)]"
                    transition={{ type: "spring", bounce: 0.15, duration: 0.4 }} />
                )}
                {st.icon && <span className="relative">{st.icon}</span>}
                <span className="relative">{st.label}</span>
                {!!st.count && (
                  <span className="relative rounded-md bg-surface/80 px-1.5 text-[11px] tabular-nums">{st.count}</span>
                )}
              </button>
            ))
          ) : (
            active.tabs.map((t) => (
              <button
                key={t.id}
                role="tab"
                aria-selected={tab === t.id}
                onClick={() => onTab(t.id)}
                style={toneVars(t.tone)}
                title={t.off}
                aria-disabled={t.off ? true : undefined}
                className={cx(
                  "relative inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-sm font-medium transition-colors",
                  tab === t.id ? "text-[var(--tone)]" : t.off ? "text-muted opacity-40 hover:opacity-70" : "text-muted hover:text-ink",
                )}
              >
                {tab === t.id && (
                  <motion.span layoutId="tab-bg" className="absolute inset-0 rounded-xl bg-[var(--tone-bg)]"
                    transition={{ type: "spring", bounce: 0.15, duration: 0.4 }} />
                )}
                <span className="relative">{t.icon}</span>
                <span className="relative">{t.label}</span>
                {!!t.count && ( /* zero não aparece: aba sem resultado fica sem número */
                  <span className="relative rounded-md bg-surface/80 px-1.5 text-[11px] tabular-nums">{t.count}</span>
                )}
                {t.id === "grafo" && building && (
                  <Loader2 size={12} className="relative animate-spin" aria-label="Construindo em segundo plano" />
                )}
              </button>
            ))
          )}
        </div>
      )}
    </div>
    {/* a exibição fica fora da barra, logo abaixo dela, e rola com o conteúdo */}
    {tab !== "grafo" && (
      <div className="-mt-4 flex justify-end pr-1" title="Exibição desta aba">
        <ViewModeSelect compact value={mode} onChange={onMode} onReset={onResetMode} />
      </div>
    )}
    </>
  );
}
