import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SuggestedEntry } from "../lib/types";
import { ViewModeContext } from "../lib/viewMode";
import { EntriesShowcase, EntryPane } from "./Showcase";

const verbete: SuggestedEntry = {
  id: "ecwv:atitude-antiproexis",
  title: "ATITUDE ANTIPROÉXIS",
  definition: "**Definologia**. A atitude antiproéxis é uma ação que contraria a proéxis.",
  exemplologia: "miniatitude antiproéxis = a minidissidência; *maxiatitude antiproéxis* = o binômio incompléxis-melin",
  area: "Proexologia",
  theme: "",
  author: "Waldo Vieira",
  date: "01/12/2005",
  number: "94",
  link: "",
  emphatic: "",
  questionologia: "",
  fatologia: "",
  parafatologia: "",
  argumentologia: "",
  score: 1,
  by: ["lexical"],
};

describe("formatação dos verbetes na Vitrine", () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each(["cards", "lines", "text", "painel"] as const)("exibe título, autoria e ênfases no modo %s", (mode) => {
    if (mode === "painel") vi.stubGlobal("document", { querySelectorAll: () => [{ dataset: { item: verbete.id } }] });
    const html = renderToStaticMarkup(mode === "painel"
      ? <EntryPane id={verbete.id} items={[verbete]} onPick={() => {}} onClose={() => {}} />
      : <ViewModeContext.Provider value={mode}>
          <EntriesShowcase items={[verbete]} zoom={1} />
        </ViewModeContext.Provider>);

    expect(html).toContain(">Atitude Antiproéxis<");
    expect(html).toContain("Waldo Vieira");
    expect(html).toContain("<strong>Definologia.</strong> A <em>atitude antiproéxis</em> é");
    expect(html).toContain("<em>miniatitude antiproéxis</em> = a minidissidência; <em>maxiatitude antiproéxis</em> =");
  });
});
