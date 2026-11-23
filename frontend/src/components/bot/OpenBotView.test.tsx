import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { OpenBotView } from "./OpenBotView";

describe("OpenBotView", () => {
  it("renderiza cabeçalho, estilos, pesquisas anexáveis e sugestões", () => {
    const html = renderToStaticMarkup(
      <OpenBotView
        sources={["ec_wv", "dac"]}
        history={[
          { id: "20261123-090000-aaaaaa", term: "Consciência", status: "done", createdAt: "2026-11-23T09:00:00" },
        ]}
        onDeepResearch={() => undefined}
        onBack={() => undefined}
      />,
    );
    expect(html).toContain("BOT Ontológico");
    expect(html).toContain("via rápida");
    expect(html).toContain("Mini-Funil ao vivo");
    expect(html).toContain("Anexar pesquisas salvas");
    expect(html).toContain("Consciência");
  });
});
