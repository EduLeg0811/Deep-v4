/** As fontes do corpus oficial do MainServer nas preferências guardadas: a migração única dos IDs antigos e o aviso
 *  da Enciclopédia retirada. O mesmo mapa do backend (`backend/app/fontes.py`, LEGADO e RETIRADAS). */
import { NO_SOURCES } from "./config";

/** Os IDs antigos com correspondência clara no catálogo oficial. */
const LEGACY_SOURCE_IDS: Record<string, string> = {
  "200teat": "tea",
  "700exp": "book-700-exp",
  ec_wv: "ecwv",
  lo: "lo-tab",
  mini_arlindo: "mini-arlindo",
  proexis: "prox",
  proj: "projeciologia",
  temas: "tc",
  zefiro: "zf",
};

/** A Enciclopédia inteira e a dos demais autores não estão no corpus oficial. */
const RETIRED_SOURCE_IDS = new Set(["ec", "ec_authors"]);

export const RETIRED_NOTICE =
  "A Enciclopédia anterior (inteira ou dos demais autores) não está mais disponível no corpus. " +
  "A Enciclopédia agora é a Seleta: escolha as fontes de novo nos Ajustes.";

const MIGRATION_KEY = "dr.fontes.v";
const NOTICE_KEY = "dr.fontesAviso";
const PREF_KEYS = ["dr.settings", "dr.corpusSettings", "dr.botSettings"];

/** Os IDs com os antigos trocados pelos oficiais (sem repetir) e os retirados que saíram da lista. */
export function migrateSourceIds(ids: string[]): { ids: string[]; retired: string[] } {
  const out: string[] = [];
  const retired: string[] = [];
  for (const raw of ids) {
    const id = String(raw ?? "").trim();
    if (!id) continue;
    if (RETIRED_SOURCE_IDS.has(id.toLowerCase())) {
      retired.push(id.toLowerCase());
      continue;
    }
    const next = LEGACY_SOURCE_IDS[id] ?? LEGACY_SOURCE_IDS[id.toLowerCase()] ?? id;
    if (!out.includes(next)) out.push(next);
  }
  return { ids: out, retired };
}

/** Uma vez por navegador: leva as fontes salvas da Pesquisa, da Busca Corpus e do BOT aos IDs oficiais e tira o
 *  ajuste da Enciclopédia por autores. Se sobrou só a Enciclopédia retirada, a seleção fica vazia (a pesquisa pede
 *  uma nova) e o aviso espera a tela (`takeSourcesNotice`). */
export function migrateSourcePrefs(): void {
  try {
    if (localStorage.getItem(MIGRATION_KEY) === "1") return;
    let retiredAny = false;
    for (const key of PREF_KEYS) {
      const raw = localStorage.getItem(key);
      if (!raw) continue;
      const stored = JSON.parse(raw) as { sources?: unknown; encMode?: unknown };
      if (!stored || typeof stored !== "object") continue;
      delete stored.encMode;
      if (Array.isArray(stored.sources)) {
        const { ids, retired } = migrateSourceIds(stored.sources.map(String));
        retiredAny ||= retired.length > 0;
        const real = ids.filter((id) => id !== NO_SOURCES);
        stored.sources = real.length ? real : retired.length ? [NO_SOURCES] : ids;
      }
      localStorage.setItem(key, JSON.stringify(stored));
    }
    if (retiredAny) localStorage.setItem(NOTICE_KEY, RETIRED_NOTICE);
    localStorage.setItem(MIGRATION_KEY, "1");
  } catch {
    /* sem armazenamento */
  }
}

/** O aviso da migração, uma vez só (null se não há). */
export function takeSourcesNotice(): string | null {
  try {
    const msg = localStorage.getItem(NOTICE_KEY);
    if (msg) localStorage.removeItem(NOTICE_KEY);
    return msg;
  } catch {
    return null;
  }
}
