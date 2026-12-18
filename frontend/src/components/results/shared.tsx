
/** 1.6.009: a Compreensão virou uma aba por card de blocos (os ids de lib/tabs BLOCO_CARDS e de backend
 *  arranjos.CARDS, no grupo Blocos da barra). */
export const BLOCO_TABS = ["sintese", "tipos_limites", "funcionamento", "manifestacao", "consciencia", "pratica", "valores",
  "campos_blocos"] as const;
export type BlocoTab = (typeof BLOCO_TABS)[number];
export const isBlocoTab = (t: string): t is BlocoTab => (BLOCO_TABS as readonly string[]).includes(t);

export type Tab = BlocoTab | "dimensoes" | "geral" | "porteira" | "mapa" | "interrelacoes" | "terminologia" | "neo" | "hibrida" | "lexica" | "expandida" | "semantica" | "base" | "taxonomia" | "formas" | "verbetes" | "pensatas" | "grafo" | "relatorio" | "tec" | "artigo" | "caderno";

export function metaParts(meta: { key: string; label: string; value: string }[], skip: string[] = []) {
  return meta
    .filter((m) => !skip.includes(m.key))
    .map((m) => (["Pág.", "Nº", "§"].includes(m.label) ? `${m.label} ${m.value}` : `${m.label}: ${m.value}`));
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="space-y-2 py-1">
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className="shimmer h-3 rounded-full bg-line/60" style={{ width: `${92 - i * 14}%` }} />
      ))}
    </div>
  );
}
