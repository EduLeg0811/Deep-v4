import { useEffect, useState } from "react";
import { api } from "./api";
import { foldWords } from "./text";
import type { FamilyResult } from "./types";

const cache = new Map<string, Promise<FamilyResult>>();

/** A família do termo nas obras dadas (uma consulta por termo e obras, guardada enquanto a página vive). */
export function useFamily(term: string | null, sources: string[], enabled = true) {
  const key = term ? `${foldWords(term)}|${[...sources].sort().join(",")}` : "";
  const [state, setState] = useState<{ key: string; data?: FamilyResult; error?: string }>({ key: "" });
  useEffect(() => {
    if (!term || !enabled) return;
    let alive = true;
    let p = cache.get(key);
    if (!p) {
      p = api.family(term, sources);
      cache.set(key, p);
      p.catch(() => cache.delete(key));
    }
    p.then((data) => alive && setState({ key, data }), (e: Error) => alive && setState({ key, error: e.message }));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` já resume termo e obras
  }, [key, enabled]);
  return state.key === key ? state : { key };
}

/** Quantos membros a família tem (o número da aba). */
export function familyCount(f?: FamilyResult): number | undefined {
  return f?.found ? (f.members?.length ?? 0) + (f.phrases?.length ?? 0) || undefined : undefined;
}
