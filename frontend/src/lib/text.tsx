import { Fragment, type ReactNode } from "react";
import { CITE_TEST, CiteGroup, splitCites } from "./citations";

/** Minúsculas sem acento, para comparar termos e buscas («Recéxis» → «recexis»). */
/** Número no formato brasileiro (1.234). */
export const fmt = (n: number) => n.toLocaleString("pt-BR");

/** Primeira letra em maiúscula. */
export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export const fold = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** `fold` só com letras e números, o resto vira um espaço («Auto-Recin» → «auto recin»): a chave de uma forma. */
export const foldWords = (text: string) => fold(text).replace(/[^a-z0-9]+/g, " ").trim();

/** Minúsculas sem acento, preservando o comprimento (1 caractere → 1 caractere). */
export function foldChars(text: string): string {
  let out = "";
  for (const ch of text) {
    if (ch.length !== 1) {
      out += ch;
      continue;
    }
    const base = fold(ch);
    const lower = ch.toLowerCase();
    out += base.length === 1 ? base : lower.length === 1 ? lower : ch;
  }
  return out;
}

const LOWER_WORDS = new Set(["e", "ou", "x", "vs", "versus", "de", "da", "do", "das", "dos"]);

/** Inicial maiúscula em cada palavra, menos nos conectores («Paradireito e Cosmoética», não «… E …»). */
export function titleCase(text: string): string {
  return text.replace(/(^|\s)(\p{L})(\p{L}*)/gu, (m, sp: string, first: string, rest: string, offset: number) =>
    offset > 0 && LOWER_WORDS.has((first + rest).toLowerCase()) ? m : sp + first.toUpperCase() + rest);
}

const STEM_MIN = 5; // radical mais curto que isto pegaria palavras demais (ego → eg…)

/** Regex (sobre texto "dobrado") para os termos positivos da consulta. Com `variants` (as formas que a busca somou,
 *  ex.: as do Thesaurus), as variações também casam, no grupo `v`: as formas dadas e, num termo de uma palavra, as
 *  palavras com o mesmo radical (assédio → assédios, miniassédios, desassédio, assedialidade). O termo idêntico
 *  (sem acento nem caixa) fica no grupo `m` e tem precedência. */
export function termRegex(query: string, variants: string[] = []): RegExp | null {
  const main = termPattern(query);
  if (!main) return null;
  const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const vparts = [...new Set(variants.map((f) => foldChars(f.trim())).filter(Boolean))].map(esc);
  const word = foldChars(query.trim());
  if (/^[\p{L}]+$/u.test(word)) {
    const stem = word.replace(/[aeiou]+s?$/, "");
    if (stem.length >= STEM_MIN) vparts.push(`[\\p{L}]*${esc(stem)}[\\p{L}]*`);
  }
  const edge = (s: string) => `(?<![\\p{L}\\p{N}])(?:${s})(?![\\p{L}\\p{N}])`;
  if (!vparts.length) return new RegExp(edge(`(?<m>${main})`), "gu");
  // o termo idêntico primeiro: «assedio» casa como termo; «assedios» falha a borda e cai nas variações
  return new RegExp(edge(`(?<m>${main})|(?<v>${vparts.join("|")})`), "gu");
}

/** As alternativas (sem bordas) para os termos positivos da consulta. */
function termPattern(query: string): string | null {
  const phrases = [...query.matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  const rest = query.replace(/"[^"]+"/g, " ").replace(/[()]/g, " ");
  const words: string[] = [];
  let skip = false;
  for (const tok of rest.split(/\s+/).filter(Boolean)) {
    const low = foldChars(tok);
    if (low === "not" || low === "nao" || tok.startsWith("-")) {
      skip = low === "not" || low === "nao";
      continue;
    }
    if (skip) {
      skip = false;
      continue;
    }
    if (["and", "or", "e", "ou"].includes(low)) continue;
    words.push(low);
  }
  const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const parts: string[] = phrases.map((p) => esc(foldChars(p)));
  if (words.length > 1 && !phrases.length && !/\b(AND|OR|NOT)\b/.test(query)) {
    parts.push(esc(words.map((w) => w.replace(/\*/g, "")).join(" ")));
  } else {
    for (const w of words) parts.push(esc(w.replace(/\*/g, "")).replace(//g,"[\\p{L}\\p{N}]*"));
  }
  return parts.length ? parts.join("|") : null;
}

function highlight(text: string, re: RegExp | null, key: string): ReactNode {
  if (!re) return text;
  const folded = foldChars(text);
  const out: ReactNode[] = [];
  let last = 0;
  re.lastIndex = 0;
  for (const m of folded.matchAll(re)) {
    const start = m.index ?? 0;
    const end = start + m[0].length;
    if (start > last) out.push(text.slice(last, start));
    out.push(
      <mark key={`${key}-${start}`} className={m.groups?.v !== undefined ? "term term-var" : "term"}>
        {text.slice(start, end)}
      </mark>,
    );
    last = end;
  }
  if (!out.length) return text;
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Markdown inline do corpus: '*' itálico, '**' negrito, '***' ambos (máquina de estados). */
/** Remove marcas de citação/arquivo que o LLM embute no texto (ex.: "fileciteturn0file5turn0file4"). */
export function stripCitations(text: string): string {
  if (!/cite|[\ue200-\ue206]|【/i.test(text)) return text;
  return text
    .replace(/【[^】]*】|\ue200[^\ue201]*\ue201?|[\ue200-\ue206]/g, "")
    .replace(/\(?file[ _-]?cite(?:turn\d+(?:file|search|view)\d+)+\)?/gi, "")
    .replace(/[ \t]{2,}/g, " ");
}

const _SKIP_RESEARCH = /^(defini[cç][aã]o|s[ií]ntese\s+te[aá]tica|parte\s+de|inclui|hiper[oô]nimo|hip[oô]nimo|causa|efeito|pr[eé]-requisito|condi[cç][aã]o|ve[ií]culo\/instrumento|derivado\s+conceitual|aplica[cç][aã]o)\.?$/i;

export function InlineCorpus({ text: raw, re, leadClass, onResearch }: {
  text: string; re?: RegExp | null; leadClass?: string; onResearch?: (term: string) => void;
}) {
  const text = stripCitations(raw);
  const nodes: ReactNode[] = [];
  let bold = false;
  let italic = false;
  let pos = 0;
  let leadDone = false;
  const push = (chunk: string, i: number) => {
    if (!chunk) return;
    let node: ReactNode = CITE_TEST.test(chunk)
      ? splitCites(chunk).map((p, j) =>
          typeof p === "string" ? <Fragment key={j}>{highlight(p, re ?? null, `h${i}-${j}`)}</Fragment> : <CiteGroup key={j} ids={p} />,
        )
      : highlight(chunk, re ?? null, `h${i}`);
    if (italic) node = <em>{node}</em>;
    if (bold) {
      const isLead = leadClass && !leadDone;
      const clean = chunk.trim().replace(/[.:;]+$/, "");
      const words = clean.split(/\s+/).filter(Boolean);
      const canResearch = Boolean(
        onResearch && !isLead && !CITE_TEST.test(chunk) && !chunk.trim().endsWith(":")
        && clean.length >= 3 && clean.length <= 45 && words.length >= 1 && words.length <= 4
        && !_SKIP_RESEARCH.test(clean),
      );
      if (canResearch && onResearch) {
        node = (
          <button
            type="button"
            onClick={() => onResearch(clean)}
            className="font-semibold text-ink underline decoration-dotted decoration-[var(--tone-bd)] underline-offset-2 transition-colors hover:text-[var(--tone)]"
            title={`Pesquisar «${clean}»`}
          >
            {node}
          </button>
        );
      } else {
        node = <strong className={isLead ? leadClass : undefined}>{node}</strong>;
      }
    } else if (chunk.trim()) {
      leadDone = true;
    }
    nodes.push(<Fragment key={i}>{node}</Fragment>);
  };
  let i = 0;
  for (const m of text.matchAll(/\*{1,3}/g)) {
    const start = m.index ?? 0;
    push(text.slice(pos, start), i++);
    const k = m[0].length;
    if (k === 3) {
      bold = !bold;
      italic = !italic;
    } else if (k === 2) bold = !bold;
    else italic = !italic;
    pos = start + k;
  }
  push(text.slice(pos), i);
  return <>{nodes}</>;
}

/** Parágrafo do corpus: ' | ' separa itens internos; '\n' separa linhas; '[…]' marca recortes. */
export function CorpusText({ text, re, leadClass }: { text: string; re?: RegExp | null; leadClass?: string }) {
  const isList = text.includes(" | ");
  const parts = (isList ? text.split(" | ") : text.split("\n")).map((s) => s.trim()).filter(Boolean);
  return (
    <div className="prose-cons">
      {parts.map((part, idx) =>
        part === "[…]" ? (
          <p key={idx} className="text-muted select-none text-sm">
            […]
          </p>
        ) : (
          <p key={idx} className={idx > 0 && isList ? "pl-4 text-[0.95rem]" : undefined}>
            <InlineCorpus text={part} re={re} leadClass={idx === 0 ? leadClass : undefined} />
          </p>
        ),
      )}
    </div>
  );
}

export function plain(text: string): string {
  return stripCitations(text).replace(/\*+/g, "");
}
