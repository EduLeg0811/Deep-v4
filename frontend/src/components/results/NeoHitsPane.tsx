import { BookOpenText, X } from "lucide-react";
import { useMemo, useState } from "react";
import { CiteChip, citedEcAllRecordId, useCitationsMap } from "../../lib/citations";
import { CorpusText, formatEcAllParagraph, termRegex } from "../../lib/text";
import type { CanonBase, CanonItem } from "../../lib/types";
import { ToneCard } from "../ui";

/** O que o pill de ocorrências da Neologia abre: a forma e as chaves dos trechos dos encontrados em que ela aparece
 *  ([T#] na base canônica; «r<i>», a posição em canon.rated, fora dela). */
export type NeoHitsSpec = {
  id: string; form: string; keys: string[];
  /** 1.4.153: parágrafos dados pelo card (as definições da Definologia, que nem sempre estão na base canônica), com a
   *  marca [T#] em `cid`; `highlight`: o que realçar (o termo); `note`: a linha sob o título. */
  items?: (Omit<CanonItem, "id" | "indexId"> & { indexId?: string; cid?: string })[];
  highlight?: string; note?: string;
};

const STEP = 10;

type Hit = { key: string; x: Omit<CanonItem, "id">; inBase: boolean };

function resolve(canon: CanonBase | undefined, keys: string[]): Hit[] {
  if (!canon) return [];
  const byId = new Map(canon.items.map((x) => [x.id, x]));
  const out: Hit[] = [];
  for (const k of keys) {
    const m = /^r(\d+)$/.exec(k);
    if (m) {
      const r = canon.rated?.[Number(m[1])];
      if (!r) continue;
      if (r.status === "base") {
        const x = byId.get(r.ref);
        if (x) out.push({ key: r.ref, x, inBase: true });
      } else out.push({ key: k, x: r, inBase: false });
    } else {
      const x = byId.get(k);
      if (x) out.push({ key: k, x, inBase: true });
    }
  }
  return out;
}

/** Painel lateral da aba Neologia: os trechos dos encontrados da pesquisa (a base ampla avaliada) com a forma. */
export function NeoHitsPane({ spec, canon, onClose }: { spec: NeoHitsSpec; canon?: CanonBase; onClose: () => void }) {
  const citations = useCitationsMap();
  const [shown, setShown] = useState(STEP);
  const [specId, setSpecId] = useState(spec.id);
  if (specId !== spec.id) { setSpecId(spec.id); setShown(STEP); }  // outra forma: volta aos primeiros
  const hits = useMemo(() => spec.items
    ? spec.items.map((x, i): Hit => ({ key: x.cid ?? `i${i}`, x: { indexId: "", ...x }, inBase: true }))
    : resolve(canon, spec.keys), [canon, spec.keys, spec.items]);
  const re = useMemo(() => termRegex(`"${spec.highlight ?? spec.form}"`), [spec.form, spec.highlight]);
  const inBase = hits.filter((h) => h.inBase).length;
  return (
    <ToneCard tone="amber" fixedTone icon={<BookOpenText size={14} />} title="Trechos da base canônica"
      aside={
        <button type="button" onClick={onClose} aria-label="Fechar o painel"
          className="rounded-md p-1 text-muted hover:bg-line/60 hover:text-ink"><X size={14} /></button>
      }>
      <div className="mb-3 border-b border-line/60 pb-3">
        <div className="font-serif text-[15px] font-semibold leading-snug text-ink">{spec.form}</div>
        <div className="text-[12px] text-muted">
          {spec.note ?? <>
            {hits.length} {hits.length === 1 ? "trecho" : "trechos"} da base canônica da pesquisa
            {inBase ? ` · ${inBase} na base canônica` : ""}
          </>}
        </div>
      </div>
      {!hits.length ? <p className="text-sm text-muted">Os trechos não estão nesta pesquisa.</p> : (
        <ol className="-mr-3 space-y-4 overflow-y-auto overscroll-contain pr-3" style={{ maxHeight: "calc(100vh - 18rem)" }}>
          {hits.slice(0, shown).map((h) => (
            <li key={h.key} className={h.inBase ? "border-l-2 border-[var(--tone-indigo-bd)] pl-3" : "border-l-2 border-line pl-3"}>
              <div className="mb-1 flex items-baseline gap-1.5 text-[11.5px] text-muted">
                <span className="min-w-0 flex-1 truncate">
                  {[h.x.source, h.x.title && h.x.title !== h.x.source ? h.x.title : null, h.x.page ? `p. ${h.x.page}` : null,
                    h.x.number ? `nº ${h.x.number}` : null].filter(Boolean).join(" · ")}
                </span>
                {h.inBase && /^T\d+$/.test(h.key) ? <span className="text-[15px] leading-none"><CiteChip id={h.key} /></span>
                  : !h.inBase ? <span title="Avaliado, mas fora da base canônica">fora da base</span> : null}
              </div>
              <CorpusText text={formatEcAllParagraph({ ...h.x, recordId: citedEcAllRecordId(h.x, citations.get(h.key)) })
                + (h.x.trimmed ? " […]" : "")} re={re} />
            </li>
          ))}
          {hits.length > shown && (
            <li>
              <button type="button" onClick={() => setShown((v) => v + STEP)}
                className="text-[12px] text-muted underline hover:text-ink">
                mais {Math.min(STEP, hits.length - shown)} de {hits.length - shown}
              </button>
            </li>
          )}
        </ol>
      )}
    </ToneCard>
  );
}
