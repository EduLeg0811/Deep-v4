import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { OpenBotView } from "./OpenBotView";

describe("OpenBotView", () => {
  it("renderiza cabeçalho, estilos e sugestões, sem anexar pesquisas", () => {
    const html = renderToStaticMarkup(
      <OpenBotView
        sources={["ec_wv", "dac"]}
        onDeepResearch={() => undefined}
        onBack={() => undefined}
      />,
    );
    expect(html).toContain("BOT Ontológico");
    expect(html).toContain("via rápida");
    expect(html).toContain("Mini-Funil ao vivo");
    expect(html).not.toContain("Anexar pesquisas salvas");
  });
});
