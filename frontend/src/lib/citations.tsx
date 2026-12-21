import { BookOpen, X } from "lucide-react";
import { createContext, Fragment, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { CorpusText, formatEcAllParagraph } from "./text";
import type { Citation } from "./types";

/** [T3] · [T3, T7] — as citações que o backend já conferiu contra os trechos da pesquisa. */
const CITE_RE = /\[\s*(T\d+(?:\s*[,;]\s*T?\d+)*)\s*\]/g;
/** Teste rápido (sem estado, ao contrário do CITE_RE global). */
export const CITE_TEST = /\[\s*T\d+/;

type CitationsValue = {
  map: Map<string, Citation>;
  /** 1.6.013: acrescenta trechos (os que o «Gerar» sob demanda cita), para a marca e o painel os abrirem. */
  add?: (items: Citation[]) => void;
  /** Abre o trecho no painel de citações (abas com o painel); sem ele, o trecho abre numa janela junto à marca. */
  onOpen?: (id: string) => void;
  /** O trecho aberto no painel. */
  active?: string | null;
};

const CitationsCtx = createContext<CitationsValue>({ map: new Map() });

export function useCitationsMap(): Map<string, Citation> {
  return useContext(CitationsCtx).map;
}

/** Acrescenta trechos ao mapa das citações do provedor mais próximo. */
export function useAddCitations(): ((items: Citation[]) => void) | undefined {
  return useContext(CitationsCtx).add;
}

export function CitationsProvider({ items, onOpen, active, children }: {
  items?: Citation[]; onOpen?: (id: string) => void; active?: string | null; children: ReactNode;
}) {
  const [extra, setExtra] = useState<Citation[]>([]);
  const map = useMemo(() => new Map([...extra, ...(items ?? [])].map((c) => [c.id, c])), [items, extra]);
  const add = useCallback((more: Citation[]) => { if (more.length) setExtra((x) => [...x, ...more]); }, []);
  const value = useMemo(() => ({ map, add, onOpen, active }), [map, add, onOpen, active]);
  return <CitationsCtx.Provider value={value}>{children}</CitationsCtx.Provider>;
}

/** O painel lateral só existe em tela larga (o SidePanelLayout o põe ao lado do texto a partir de lg). */
export const wideScreen = () => typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches;

export function citeIds(group: string): string[] {
  return [...group.matchAll(/T?(\d+)/g)].map((m) => `T${m[1]}`);
}

/** Texto → pedaços de texto e grupos de citação, na ordem. */
export function splitCites(text: string): (string | string[])[] {
  const out: (string | string[])[] = [];
  let pos = 0;
  for (const m of text.matchAll(CITE_RE)) {
    const start = m.index ?? 0;
    if (start > pos) out.push(text.slice(pos, start).replace(/\s+$/, "")); // a marca cola na palavra anterior
    out.push(citeIds(m[1]));
    pos = start + m[0].length;
  }
  if (pos < text.length) out.push(text.slice(pos));
  return out;
}

/** Markdown: [T3, T7] → um link interno por grupo, que o componente `a` do Markdown troca por CiteGroup. */
export function citeLinks(md: string): string {
  // o espaço antes da marca sai: ela cola na palavra, como no texto do dossiê
  return md.replace(/[ \t]*\[\s*(T\d+(?:\s*[,;]\s*T?\d+)*)\s*\]/g, (_m, g: string) => {
    const ids = citeIds(g);
    return `[${ids[0]}](#cite-${ids.join(",")})`;
  });
}

/** Rótulo exibido: só o número do trecho («T12» → «12»); o id interno segue com o T. */
export const citeNum = (id: string) => id.replace(/^T/, "");

/** Grupos a partir deste tamanho aparecem recolhidos: «3 +3». */
const GROUP_COLLAPSE = 3;

// discreta em repouso; azul ao passar o mouse ou com o trecho aberto (sinal de que é clicável)
const CHIP = "cursor-pointer rounded-md border px-[3px] font-sans text-[0.6em] leading-[1.3] font-medium no-underline transition-colors";
const CHIP_IDLE = "border-line bg-transparent text-muted hover:border-[var(--tone-indigo-bd)] hover:text-[var(--tone-indigo-fg)]";
const CHIP_OPEN = "border-[var(--tone-indigo-bd)] bg-transparent text-[var(--tone-indigo-fg)]";

/** Texto simples (célula de tabela) com as citações como marcas clicáveis. */
export function CiteText({ text }: { text: string }) {
  return (
    <>
      {splitCites(text).map((p, i) =>
        typeof p === "string" ? <Fragment key={i}>{p}</Fragment> : <CiteGroup key={i} ids={p} />,
      )}
    </>
  );
}

export function CiteGroup({ ids }: { ids: string[] }) {
  const [all, setAll] = useState(false);
  const collapsed = !all && ids.length >= GROUP_COLLAPSE;
  const shown = collapsed ? ids.slice(0, 1) : ids;
  return (
    <span className="ml-0.5 inline-flex gap-0.5 align-super">
      {shown.map((id) => (
        <CiteChip key={id} id={id} />
      ))}
      {collapsed && (
        <button
          type="button"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setAll(true);
          }}
          title={`Mostrar as outras ${ids.length - 1} referências: ${ids.slice(1).map(citeNum).join(", ")}`}
          className={`${CHIP} ${CHIP_IDLE}`}
        >
          +{ids.length - 1}
        </button>
      )}
    </span>
  );
}

/** Marca de citação: clique abre o parágrafo citado (obra, título, página e texto), no painel de citações ou, sem ele
 *  (ou em tela estreita), numa janela junto à marca. */
export function CiteChip({ id }: { id: string }) {
  const { map, onOpen, active } = useContext(CitationsCtx);
  const c = map.get(id);
  const [open, setOpen] = useState(false);
  const btn = useRef<HTMLButtonElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number; maxH: number } | null>(null);
  // altura natural da janela, medida ao abrir (antes de qualquer limite de altura)
  const natural = useRef<number | null>(null);

  // junto ao badge: abaixo ou acima (onde couber), sem sair da tela; false quando o badge saiu da tela
  const place = useCallback(() => {
    if (!btn.current) return false;
    const r = btn.current.getBoundingClientRect();
    if (r.bottom < 0 || r.top > window.innerHeight) return false;
    const w = Math.min(420, window.innerWidth - 24);
    const left = Math.max(12, Math.min(r.left - w / 2 + r.width / 2, window.innerWidth - w - 12));
    natural.current ??= card.current?.offsetHeight ?? 260;
    const below = window.innerHeight - r.bottom - 20, above = r.top - 20;
    const down = natural.current <= below || below >= above;
    const maxH = Math.max(120, down ? below : above);
    const h = Math.min(natural.current, maxH);
    setPos({ left, maxH, top: down ? r.bottom + 8 : Math.max(12, r.top - 8 - h) });
    return true;
  }, []);

  useLayoutEffect(() => {
    if (open) place();
    else natural.current = null;
  }, [open, place]);

  useEffect(() => {
    if (!open) return;
    const close = (e: Event) => {
      if (e.type === "keydown" && (e as KeyboardEvent).key !== "Escape") return;
      if (e.type === "mousedown" && (card.current?.contains(e.target as Node) || btn.current?.contains(e.target as Node))) return;
      setOpen(false);
    };
    // rolar a página leva a janela junto com o badge; a rolagem do próprio trecho não conta
    const follow = (e: Event) => {
      if (e.target instanceof Node && card.current?.contains(e.target)) return;
      if (!place()) setOpen(false);
    };
    window.addEventListener("mousedown", close);
    window.addEventListener("keydown", close);
    window.addEventListener("resize", follow);
    document.addEventListener("scroll", follow, true);
    return () => {
      window.removeEventListener("mousedown", close);
      window.removeEventListener("keydown", close);
      window.removeEventListener("resize", follow);
      document.removeEventListener("scroll", follow, true);
    };
  }, [open, place]);

  if (!c) {
    return <span className="font-sans text-[0.6em] font-semibold text-muted">{citeNum(id)}</span>;
  }
  const loc = [c.page && `Pág. ${c.page}`, c.number && `Nº ${c.number}`].filter(Boolean).join(" · ");
  return (
    <>
      <button
        ref={btn}
        type="button"
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          if (onOpen && wideScreen()) onOpen(id);
          else { setPos(null); setOpen((v) => !v); } // sem posição: ao abrir, a janela é medida na altura natural
        }}
        data-cite={id}
        title={`${c.source} — ${c.title}${loc ? ` (${loc})` : ""}`}
        aria-expanded={open || active === id}
        className={`${CHIP} ${open || active === id ? CHIP_OPEN : CHIP_IDLE}`}
      >
        {citeNum(id)}
      </button>
      {open &&
        createPortal(
          <div
            ref={card}
            role="dialog"
            aria-label={`Trecho ${citeNum(id)}`}
            style={{ top: pos?.top ?? -9999, left: pos?.left ?? -9999, maxHeight: pos?.maxH, width: Math.min(420, window.innerWidth - 24) }}
            className="fixed z-[80] flex flex-col rounded-2xl border border-line bg-surface p-4 text-left shadow-[0_18px_50px_-20px_rgba(0,0,0,0.35)]"
          >
            <div className="mb-2 flex items-start gap-2">
              <span className="mt-0.5 rounded-md bg-[var(--tone-indigo-bg)] px-1.5 text-[11px] font-semibold text-[var(--tone-indigo-fg)]">{citeNum(id)}</span>
              <div className="min-w-0 flex-1 text-[12px] leading-snug text-muted">
                <div className="flex items-center gap-1 font-semibold text-ink">
                  <BookOpen size={12} className="shrink-0" /> {c.source}
                </div>
                {c.title && <div className="truncate">{c.title}</div>}
                {loc && <div>{loc}</div>}
              </div>
              <button type="button" onClick={() => setOpen(false)} className="rounded-md p-0.5 text-muted hover:bg-line/60 hover:text-ink" aria-label="Fechar">
                <X size={14} />
              </button>
            </div>
            <div className="cite-card max-h-64 min-h-0 overflow-y-auto overscroll-contain">
              {/* o mesmo formato dos parágrafos nas outras abas: negrito, itálico, rótulo inicial, listas */}
              <CorpusText text={formatCitationText(c) + (c.trimmed ? (c.text.includes(" | ") ? " | […]" : "\n[…]") : "")} />
            </div>
          </div>,
          document.body,
        )}
    </>
  );
}

/** Confirma que a citação identifica o mesmo parágrafo do EC-ALL. */
export function citedEcAllRecordId(paragraph: { indexId?: string; row?: Citation["row"] }, citation?: Citation): string | undefined {
  if (paragraph.indexId !== "ec-all" || paragraph.row == null || citation?.indexId !== paragraph.indexId
    || String(citation.row) !== String(paragraph.row)) return undefined;
  return citation.recordId;
}

/** Texto salvo para exibição. Em trechos unidos, só o primeiro parágrafo pode receber a epígrafe inicial. */
export function formatCitationText(c: Citation, startsAtParagraph = true): string {
  const first = c.contextRows?.[0];
  return formatEcAllParagraph({ ...c, startsAtParagraph: startsAtParagraph && (first == null || String(first) === String(c.row).split(":")[0]) });
}

/** O trecho citado pelo número (painel de citações). */
export function useCitation(id: string | null): Citation | undefined {
  const { map } = useContext(CitationsCtx);
  return id ? map.get(id) : undefined;
}
