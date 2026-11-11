import { Expand, Loader2, Search, X } from "lucide-react";
import type { GraphLink } from "../../lib/types";
import { KIND_LABEL, RELATION, RELATIONS, refLine, type N, type Tone } from "./util";

/** Uma ligação do termo selecionado: o vizinho, a ligação e se o vizinho é o sujeito da frase
 *  («vizinho é parte de termo») ou o objeto («termo é parte de vizinho»). */
export type NodeRelation = { node: N; link: GraphLink; subject: boolean };

/** Detalhes do termo selecionado no grafo: tema, números, descrição, trecho, relações e ações. */
export function NodePanel({
  node, clusterName, connections, relations, colorOf, allSources, onSelect, onExpand, expanding, onResearch,
}: {
  node: N;
  clusterName?: string;
  connections: number;
  relations: NodeRelation[];
  colorOf: (n: N) => Tone;
  allSources: { indexId: string; label: string }[];
  onSelect: (n: N | null) => void;
  onExpand: () => void;
  expanding: boolean;
  onResearch?: (term: string) => void;
}) {
  const c = colorOf(node);
  const ref = refLine(node.ref, allSources);
  // ligações com tipo primeiro (na ordem da legenda; «afim» por último), depois as sem tipo
  const order = (r: NodeRelation) => RELATIONS.findIndex((x) => x.key === r.link.relation);
  const typed = relations.filter((r) => RELATION[r.link.relation ?? ""]).sort((a, b) => order(a) - order(b));
  const untyped = relations.filter((r) => !RELATION[r.link.relation ?? ""]);
  const pill = (nb: N) => {
    const nc = colorOf(nb);
    return (
      <button key={String(nb.id)} onClick={() => onSelect(nb)}
        className="rounded-full border px-2 py-0.5 text-[11.5px] transition-transform hover:-translate-y-0.5"
        style={{ borderColor: nc.bd, background: nc.bg, color: nc.fg }}>
        {nb.label}
      </button>
    );
  };
  return (
    <>
      <div className="h-1.5" style={{ background: c.fg }} />
      <div className="flex items-start gap-2 px-4 pt-3">
        <div className="min-w-0 flex-1">
          <div className="text-[10.5px] font-semibold tracking-wide uppercase" style={{ color: c.fg }}>
            {node.level === 0 ? "Termo central" : clusterName ?? "Termo"}
          </div>
          <h3 className="font-serif text-2xl leading-tight font-semibold">{node.label}</h3>
          {node.aliases?.length ? (
            <div className="mt-0.5 text-[12px] text-muted" title="Sinônimos fundidos neste termo">
              também: <span className="italic">{node.aliases.join(" · ")}</span>
            </div>
          ) : null}
        </div>
        <button onClick={() => onSelect(null)} className="rounded-lg p-1 text-muted hover:bg-line/60 hover:text-ink">
          <X size={16} />
        </button>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto px-4 pt-2 pb-4 text-sm">
        <div className="flex flex-wrap gap-1.5 text-[11px]">
          <span className="rounded-full px-2 py-0.5" style={{ background: c.bg, color: c.fg }}>
            {KIND_LABEL[node.kind ?? ""] ?? node.kind}
          </span>
          {node.level > 0 && (
            <span className="rounded-full bg-paper px-2 py-0.5 text-muted">anel {node.level}</span>
          )}
          {node.verbete && node.kind !== "verbete" && (
            <span className="rounded-full bg-paper px-2 py-0.5 text-muted">também verbete da Enciclopédia</span>
          )}
          {node.expandedFrom && (
            <span className="rounded-full bg-paper px-2 py-0.5 text-muted">expandido de «{node.expandedFrom}»</span>
          )}
        </div>
        <div className="grid grid-cols-3 gap-2 text-center">
          {[
            ["no corpus", node.corpusTotal],
            ["coocorrências", node.cooccurrences],
            ["conexões", connections],
          ].map(([k, v]) => (
            <div key={String(k)} className="rounded-xl bg-paper px-1 py-2">
              <div className="font-serif text-lg font-semibold tabular-nums">{v ?? "—"}</div>
              <div className="text-[10.5px] text-muted">{k}</div>
            </div>
          ))}
        </div>
        {node.description && <p className="font-serif leading-relaxed text-ink-soft">{node.description}</p>}
        {node.snippet && (
          <div>
            <blockquote className="border-l-2 pl-3 font-serif text-[13.5px] leading-relaxed text-muted italic"
              style={{ borderColor: c.bd }}>
              «{node.snippet}»
            </blockquote>
            {ref && <p className="mt-1 pl-3 text-[10.5px] leading-snug text-muted/70">{ref}</p>}
          </div>
        )}
        {typed.length > 0 && (
          <div>
            <div className="mb-1.5 text-[11px] font-medium tracking-wide text-muted uppercase">Relações</div>
            <ul className="space-y-2">
              {typed.map(({ node: nb, link, subject }) => {
                const rel = RELATION[link.relation ?? ""];
                const ev = link.evidence;
                const evRef = ev ? refLine(ev.ref, allSources) : "";
                const me = <span className="font-semibold text-ink">{node.label}</span>;
                const other = pill(nb);
                return (
                  <li key={String(nb.id)} className="leading-snug">
                    <div className="text-[12.5px] text-ink-soft">
                      {subject ? other : me}{" "}
                      <span className="rounded px-1 text-[11.5px] font-medium" style={{ background: c.bg, color: c.fg }}>
                        {rel.verb}
                      </span>{" "}
                      {subject ? me : other}
                    </div>
                    {ev && (
                      <p className="mt-0.5 line-clamp-2 font-serif text-[12px] text-muted italic"
                        title={evRef ? `${ev.text}\n— ${evRef}` : ev.text}>
                        «{ev.text}»
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        )}
        {untyped.length > 0 && (
          <div>
            <div className="mb-1.5 text-[11px] font-medium tracking-wide text-muted uppercase">
              {typed.length ? "Outras conexões" : "Conectado a"}
            </div>
            <div className="flex flex-wrap gap-1">{untyped.map((r) => pill(r.node))}</div>
          </div>
        )}
      </div>
      <div className="space-y-1.5 border-t border-line p-3">
        <button onClick={onExpand} disabled={expanding}
          className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-line py-2 text-[13px] font-medium text-ink-soft hover:bg-paper disabled:opacity-60">
          {expanding ? <Loader2 size={14} className="animate-spin" /> : <Expand size={14} />}
          {expanding ? "Buscando vizinhos no corpus…" : "Expandir vizinhança"}
        </button>
        {onResearch && node.level > 0 && (
          <button onClick={() => onResearch(node.label)}
            className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-clay py-2 text-[13px] font-medium text-white hover:brightness-105">
            <Search size={14} /> Pesquisar «{node.label}»
          </button>
        )}
      </div>
    </>
  );
}
