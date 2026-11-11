import { useEffect, useState } from "react";

type Got<T> = { key: string; data: T | null; error: string | null };

/**
 * Busca ligada a uma chave (null = nada a buscar). O resultado guarda a chave de que veio: trocada a chave, volta a
 * «carregando» sem apagar o estado dentro do efeito. `keep` mantém o resultado anterior à vista enquanto o novo chega
 * (o erro, não). `delay` junta mudanças seguidas (cliques nos chips) numa busca só.
 */
export function useFetch<T>(key: string | null, run: () => Promise<T>, { keep = false, delay = 0 } = {}) {
  const [got, setGot] = useState<Got<T> | null>(null);
  useEffect(() => {
    if (key === null) return;
    let alive = true;
    const go = () => {
      run()
        .then((data) => alive && setGot({ key, data, error: null }))
        .catch((e) => alive && setGot({ key, data: null, error: e instanceof Error ? e.message : String(e) }));
    };
    const timer = setTimeout(go, delay);
    return () => { alive = false; clearTimeout(timer); };
    // a chave resume tudo de que `run` depende
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, delay]);
  const fresh = got !== null && got.key === key;
  return {
    data: fresh ? got.data : keep && key !== null ? got?.data ?? null : null,
    error: fresh ? got.error : null,
  };
}
