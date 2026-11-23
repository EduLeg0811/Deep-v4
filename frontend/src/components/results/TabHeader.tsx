import type { ReactNode } from "react";
import { toneVars } from "../../lib/tones";
import type { TabSpec } from "./TabBar";
import { TAB_REGISTRY } from "./tabsRegistry";

/** Cabeçalho no topo de cada aba: ícone e título na cor da aba, e a explicação em letra menor. `aside`: à direita
 *  da linha do título (ex.: o botão Megacons do Caderno). */
export function TabHeader({ spec, aside, text, title }: { spec?: TabSpec; aside?: ReactNode; text?: string; title?: string }) {
  const intro = spec && TAB_REGISTRY[spec.id]?.intro;
  if (!spec || !intro) return null;
  return (
    <header style={toneVars(spec.tone)} className="space-y-1.5">
      <div className="flex items-center gap-3">
        <h2 className="flex items-center gap-2.5 text-[13px] font-semibold tracking-wide text-[var(--tone)] uppercase">
          <span className="grid size-7 place-items-center rounded-lg border border-[var(--tone-bd)] bg-[var(--tone-bg)] [&_svg]:size-3.5">{spec.icon}</span>
          {title ?? intro.title}
        </h2>
        {aside && <div className="ml-auto">{aside}</div>}
      </div>
      {/* sem largura máxima: só quebra se não couber na largura da aba */}
      <p className="text-[12.5px] leading-snug text-muted">{text ?? intro.text}</p>
    </header>
  );
}
