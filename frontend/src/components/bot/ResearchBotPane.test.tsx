import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CitationsProvider } from "../../lib/citations";
import { ResearchBotPane } from "./ResearchBotPane";

describe("ResearchBotPane", () => {
  it("renderiza estilos epistemológicos, sugestões e campo de pergunta", () => {
    const html = renderToStaticMarkup(
      <CitationsProvider items={[{ id: "T1", source: "EC", title: "Consciência", text: "Princípio inteligente." }]}>
        <ResearchBotPane
          researchId="20261123-090000-aaaaaa"
          term="Consciência"
          onClose={() => undefined}
        />
      </CitationsProvider>,
    );
    expect(html).toContain("Conversar com esta pesquisa");
    expect(html).toContain("Analítico");
    expect(html).toContain("Enciclopédico");
    expect(html).toContain("Autopesquisa");
    expect(html).toContain("Consciência");
    expect(html).toContain("Base Canônica verificada");
  });

  it("na Busca Corpus fala dos trechos da busca, não da Base Canônica", () => {
    const html = renderToStaticMarkup(
      <ResearchBotPane researchId="20261212-100000-cccccc" term="recin" corpus onClose={() => undefined} />,
    );
    expect(html).toContain("Trechos da busca verificados");
    expect(html).toContain("os trechos que a busca encontrou para");
    expect(html).not.toContain("Base Canônica");
  });
});
