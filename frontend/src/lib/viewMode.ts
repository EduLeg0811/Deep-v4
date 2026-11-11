import { createContext, useContext } from "react";

/** Como os resultados de uma aba aparecem: um card por linha, vários cards por linha ou texto corrido. */
export type ViewMode = "lines" | "cards" | "text";

export const VIEW_MODES: { value: ViewMode; label: string }[] = [
  { value: "lines", label: "Linhas" },
  { value: "cards", label: "Cards" },
  { value: "text", label: "Texto" },
];
export const DEFAULT_VIEW_MODE: ViewMode = "lines";

/** Modo da aba que está sendo exibida; sem provedor, vale o visual de linhas (o de sempre). */
export const ViewModeContext = createContext<ViewMode>("lines");
export const useViewMode = () => useContext(ViewModeContext);

