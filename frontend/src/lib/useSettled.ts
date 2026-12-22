import { useEffect, useState } from "react";

/** O valor depois de `ms` sem mudar: marcar várias obras em seguida pede uma leitura só. */
export function useSettled<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return settled;
}
