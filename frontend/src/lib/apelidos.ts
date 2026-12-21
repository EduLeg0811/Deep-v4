import { useSyncExternalStore } from "react";

/** O apelido de cada fonte do corpus (chave: `indexId` do catálogo léxico do MainServer): o nome curto dos menus,
 *  pills e chips. O nome completo fica na dica e onde há espaço. */
const APELIDOS: Record<string, string> = {
  "anotacoes-verbetes-edu": "EC-notes",
  "blog-tertulias": "Blog-tertulias",
  "book-700-exp": "700Exp",
  ccg: "CCG",
  "circulo-mentalsomatico": "CM",
  "curso-evoluciologos": "Curso-Evol",
  dac: "DAC",
  "dicionario-de-neologismos": "NEO",
  dupla: "Dupla",
  ecwv: "EC-WV",
  "ec-all": "EC-ALL",
  "entrevistas-zefiro": "Transcr-Zefiro",
  "glossary-en": "Glossary-EN",
  "glossary-pt": "Glossary-PT",
  hsp: "HSP",
  hsr: "HSR",
  "listas-conscienciologia": "Listas",
  "lo-intro": "LO-intro",
  "lo-tab": "LO-tab",
  "mini-arlindo": "Mini-Arlindo",
  "mini-edu": "Mini-Edu",
  mmt: "MMT-intro",
  "mmt-minidicionario": "MMT-minidic",
  mr: "REDAC",
  ne: "NE",
  oque: "OQueÉ",
  paraelencologia: "Paraelencologia",
  pc: "PC",
  pc1981: "PC1981",
  pillars: "Pilares",
  proj1986: "Proj1986",
  projeciologia: "Proj",
  prox: "Proexis",
  quest: "Quest",
  "quest-tab-ord": "Quest-tab",
  tc: "Temas",
  tea: "Teat",
  tnp: "Tnp",
  "transcricoes-tertulias": "Transcr-tertulias",
  zf: "Zefiro",
  "omnia-waldo-vieira": "Catalogo-WV",
  verbetografos: "Autores-bio",
  // os IDs das pesquisas salvas antes do catálogo oficial
  "200teat": "Teat",
  "700exp": "700Exp",
  lo: "LO",
  proexis: "Proexis",
  mini_arlindo: "Mini-Arlindo",
  proj: "Proj",
  temas: "Temas",
  zefiro: "Zefiro",
  ec_wv: "EC-WV",
  ec: "EC-ALL",
  ec_authors: "EC-AUT",
};

const ENCYCLOPEDIA_NAMES: Record<string, string> = {
  "ec-all": "Enciclopédia - Autores",
  ecwv: "Enciclopédia - WV",
};

export function sourceDisplayName(indexId: string, fallback: string): string {
  return ENCYCLOPEDIA_NAMES[indexId] ?? fallback;
}

/** O apelido da fonte pelo `indexId`; sem apelido, `fallback` ou o próprio ID. */
export function sourceNickname(indexId: string | undefined | null, fallback?: string): string {
  const id = String(indexId ?? "").toLowerCase();
  return APELIDOS[id] ?? fallback ?? String(indexId ?? "");
}

/** Chave, no navegador, de como o card Fontes dos Ajustes mostra as obras: apelido ou nome completo. */
const NAME_MODE_KEY = "dr.sourceNames";
const NAME_MODE_EVENT = "dr-source-names";

function readFullNames(): boolean {
  try { return localStorage.getItem(NAME_MODE_KEY) === "full"; } catch { return false; }
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(NAME_MODE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(NAME_MODE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** Se o card Fontes mostra os nomes completos (padrão: os apelidos), igual nos Ajustes da pesquisa e do BOT. */
export function useFullSourceNames(): [boolean, (full: boolean) => void] {
  const full = useSyncExternalStore(subscribe, readFullNames, () => false);
  const setFull = (value: boolean) => {
    try { localStorage.setItem(NAME_MODE_KEY, value ? "full" : "nick"); } catch { /* sem armazenamento */ }
    window.dispatchEvent(new Event(NAME_MODE_EVENT));
  };
  return [full, setFull];
}
