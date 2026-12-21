import type { KeyboardEvent, MouseEvent } from "react";
/** 1.6.009: a Compreensão virou uma aba por card de blocos (os ids de lib/tabs BLOCO_CARDS e de backend
 *  arranjos.CARDS, no grupo Blocos da barra). */
export const BLOCO_TABS = ["sintese", "tipos_limites", "funcionamento", "manifestacao", "consciencia", "pratica", "valores",
  "campos_blocos"] as const;
export type BlocoTab = (typeof BLOCO_TABS)[number];
export const isBlocoTab = (t: string): t is BlocoTab => (BLOCO_TABS as readonly string[]).includes(t);

export type Tab = BlocoTab | "dimensoes" | "geral" | "porteira" | "mapa" | "interrelacoes" | "terminologia" | "neo" | "hibrida" | "lexica" | "expandida" | "semantica" | "base" | "taxonomia" | "formas" | "verbetes" | "pensatas" | "grafo" | "relatorio" | "tec" | "artigo" | "caderno";

export function metaParts(meta: { key: string; label: string; value: string }[], indexId: string, skip: string[] = []) {
  const isWv = indexId === "ecwv";
  const hidePage = isWv || indexId === "ec-all";
  const fields = meta.filter((m) => m.key !== "paragraph_number" && m.label !== "§" && !skip.includes(m.key)
    && !(hidePage && (m.key === "page" || m.key === "pagina" || m.label === "Pág."))
    && !(isWv && m.key === "author"));
  if (isWv) {
    const afterAuthor = fields.findIndex((m) => m.key === "date" || m.key === "number");
    fields.splice(afterAuthor < 0 ? fields.length : afterAuthor, 0, { key: "author", label: "Autor", value: "Waldo Vieira" });
  }
  return fields
    .map((m) => {
      if (!isWv || m.key !== "area") return m;
      const area = m.value.trim();
      return { ...m, value: area.charAt(0).toUpperCase() + area.slice(1).toLowerCase() };
    })
    .map((m) => (["Pág.", "Nº"].includes(m.label) ? `${m.label} ${m.value}` : `${m.label}: ${m.value}`));
}

type ListPosition = { title: string; row?: number | null; leadRow?: number; unit?: { context?: { intro?: { row?: number } } } };

export function listIntroKey({ title, row, leadRow, unit }: ListPosition): string | undefined {
  const intro = unit?.context?.intro?.row ?? leadRow;
  return intro != null && row != null && intro !== row ? `list:${JSON.stringify([title, intro])}` : undefined;
}

/** Dentro de uma obra, o enunciado identifica a lista. O grupo ocupa a posição do primeiro resultado. */
export function groupListHits<T>(items: T[], position: (item: T) => ListPosition): T[][] {
  const groups: T[][] = [];
  const byIntro = new Map<string, T[]>();
  for (const item of items) {
    const key = listIntroKey(position(item));
    if (!key) {
      groups.push([item]);
      continue;
    }
    const group = byIntro.get(key);
    if (group) group.push(item);
    else {
      const first = [item];
      groups.push(first);
      byIntro.set(key, first);
    }
  }
  for (const group of byIntro.values()) group.sort((a, b) => position(a).row! - position(b).row!);
  return groups;
}

export function commonMeta(parts: string[][]): string[] {
  return parts[0].filter((part) => parts.every((row) => row.includes(part)));
}

export function readResult(key: string, active?: string | null, onRead?: (key: string | null) => void) {
  if (!onRead) return {};
  const read = () => onRead(active === key ? null : key);
  return {
    "data-item": key,
    tabIndex: 0,
    title: "Abrir em Trecho no corpus",
    onClick: (event: MouseEvent<HTMLElement>) => {
      if (!window.getSelection()?.toString().trim() && !(event.target as HTMLElement).closest("a, button")) read();
    },
    onKeyDown: (event: KeyboardEvent<HTMLElement>) => {
      if (event.target !== event.currentTarget || (event.key !== "Enter" && event.key !== " ")) return;
      event.preventDefault();
      read();
    },
  };
}

export const resultCard = "min-w-0 rounded-xl border border-[var(--tone-bd)] bg-paper/60 p-4";
export const resultSpacing = { paddingTop: "calc(0.6rem * max(var(--prose-pgap, 1), 0.5))" };
export const resultAction = "cursor-pointer rounded-lg transition-colors hover:bg-[var(--tone-bg)]/50 focus-visible:outline-2 focus-visible:outline-[var(--tone)]";
export const listRow = "px-2 py-1";

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="space-y-2 py-1">
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className="shimmer h-3 rounded-full bg-line/60" style={{ width: `${92 - i * 14}%` }} />
      ))}
    </div>
  );
}
