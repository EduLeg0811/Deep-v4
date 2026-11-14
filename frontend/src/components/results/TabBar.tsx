import { Loader2 } from "lucide-react";
import { motion } from "motion/react";
import { Fragment, type ReactNode } from "react";
import { toneVars, type Tone } from "../../lib/tones";
import type { ViewMode } from "../../lib/viewMode";
import type { GraphWatchState } from "../../lib/types";
import { cx } from "../ui";
import { ViewModeSelect } from "../ViewMode";
import type { Tab } from "./shared";

export interface TabSpec {
  id: Tab;
  label: string;
  icon: ReactNode;
  count?: number;
  tone: Tone;
  /** Bloco funcional: entre blocos diferentes entra uma divisória discreta. */
  group?: number;
  /** 1.5.004: a aba ficou sem material (fora de foco nos Ajustes ou vazia nesta pesquisa): esmaecida, com o motivo. */
  off?: string;
}

// as abas cujo número diz se há material (as outras, como a Visão geral e o Relatório, sempre têm o que mostrar)
const COUNTED: Tab[] = ["dossie", "cosmo", "neo", "aprof", "inter", "sist", "lexica", "lexexp", "semantica", "verbetes",
  "pensatas", "base"];

/** O motivo de a aba ficar esmaecida, ou nada. `focus`: a aba em foco nos Ajustes e o nome dela; `ai`: as abas que só
 *  saem com a aba em foco; `alsoCounted`: outras abas cujo número diz o material nesta pesquisa; `skip`: abas sem número
 *  por outro motivo (a relação escolhida na consulta «A e B»); `failed`: abas cuja etapa deu erro. Durante a pesquisa, só
 *  o foco conta. */
export function tabOff(t: Pick<TabSpec, "id" | "count">, o: { running: boolean; focus?: { id: string; label: string };
  ai: Tab[]; alsoCounted?: Tab[]; skip?: Tab[]; failed?: Tab[] }): string | undefined {
  if (o.focus && o.focus.id !== t.id && o.ai.includes(t.id))
    return `Fora de foco: a pesquisa foi feita com a aba «${o.focus.label}» em foco (Ajustes › Redação › Aba em foco)`;
  if (o.running || o.skip?.includes(t.id)) return undefined;
  if (o.failed?.includes(t.id) && !t.count) return "A etapa falhou nesta pesquisa (o erro está no painel da pesquisa)";
  if ((COUNTED.includes(t.id) || !!o.alsoCounted?.includes(t.id)) && !t.count) return "Sem material nesta pesquisa";
  return undefined;
}

/** Barra de abas fixa no topo e, abaixo dela, a exibição (linhas, cards, texto) própria da aba ativa. */
export function TabBar({ tabs, tab, onTab, graphState, mode, onMode, onResetMode }: {
  tabs: TabSpec[];
  tab: Tab;
  onTab: (t: Tab) => void;
  graphState: GraphWatchState;
  mode: ViewMode;
  onMode: (v: ViewMode) => void;
  /** Definido quando a aba tem exibição própria: volta a seguir o ajuste global. */
  onResetMode?: () => void;
}) {
  return (
    <>
    <div data-tabbar className="sticky top-0 z-10 -mx-2 bg-paper/85 px-2 py-2 backdrop-blur-md">
      <div className="flex flex-wrap gap-1 rounded-2xl border border-line bg-surface p-1">
        {tabs.map((t, i) => (
          <Fragment key={t.id}>
          {i > 0 && t.group !== tabs[i - 1].group && (
            <span aria-hidden className="mx-1 w-px self-stretch bg-gradient-to-b from-transparent via-line to-transparent" />
          )}
          <button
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
            {t.id === "grafo" && graphState === "building" && (
              <Loader2 size={12} className="relative animate-spin" aria-label="Construindo em segundo plano" />
            )}
          </button>
          </Fragment>
        ))}
      </div>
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
