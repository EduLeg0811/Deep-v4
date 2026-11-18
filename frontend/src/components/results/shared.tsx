
export type Tab = "geral" | "mapa" | "compreensao" | "interrelacoes" | "terminologia" | "neo" | "lexica" | "expandida" | "semantica" | "base" | "thesaurus" | "familia" | "verbetes" | "pensatas" | "grafo" | "relatorio" | "caderno";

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
