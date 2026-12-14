import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CorpusIntegrityView } from "./CorpusIntegrityView";

describe("CorpusIntegrityView", () => {
  it("renderiza seletor de obras e ação de conferência", () => {
    const html = renderToStaticMarkup(
      <CorpusIntegrityView sources={[
        { indexId: "ecwv", label: "Enciclopédia da Conscienciologia", code: "EC", records: 1000 },
        { indexId: "lo-tab", label: "Léxico de Ortopensatas", code: "LO", records: 500 },
      ]} />,
    );
    expect(html).toContain("Integridade por obra");
    expect(html).toContain("Enciclopédia da Conscienciologia");
    expect(html).toContain("Léxico de Ortopensatas");
    expect(html).toContain("Conferir amostra");
  });
});
