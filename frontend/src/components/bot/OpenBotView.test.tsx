import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { BotAnswerReport } from "./BotAnswerReport";
import { OpenBotView } from "./OpenBotView";

describe("OpenBotView", () => {
  it("renderiza cabeçalho, estilos e sugestões, sem anexar pesquisas", () => {
    const html = renderToStaticMarkup(
      <OpenBotView
        sources={["ecwv", "dac"]}
        onDeepResearch={() => undefined}
        onBack={() => undefined}
      />,
    );
    expect(html).toContain("BOT Grounded");
    expect(html).toContain("via rápida");
    expect(html).toContain("Mini-Funil ao vivo");
    expect(html).not.toContain("Anexar pesquisas salvas");
  });
});

describe("BotAnswerReport", () => {
  it("separa reutilização de avaliação no acompanhamento", () => {
    const html = renderToStaticMarkup(
      <BotAnswerReport
        citations={[]}
        message={{
          role: "assistant", content: "Resumo", at: "", route: "followup", citations: ["T1"],
          retrievalReport: {
            channels: { lexical: 0, lexicalEc: 0, semantic: 0, semanticBoost: 0 },
            pipeline: {
              rawTotal: 0, fused: 0, anchorExpanded: 0, continuityChains: 0,
              evaluated: 0, approved: 0, reused: 2, rejected: 0, cited: 1,
            },
            items: [], bySource: [],
          },
        }}
      />,
    ).replace(/<[^>]+>/g, "");
    expect(html).toContain("Candidatos avaliados0");
    expect(html).toContain("Reutilizados2");
    expect(html).toContain("50% uso");
  });

  it("exibe notas de verificação no verso do card quando presentes", () => {
    const html = renderToStaticMarkup(
      <BotAnswerReport
        citations={[]}
        message={{
          role: "assistant",
          content: "Prosa limpa [T1].",
          at: "",
          citations: ["T1"],
          verificationNotices: [
            { text: "Frase com nuance [T1].", status: "parcial", label: "Apoio parcial", citations: ["T1"] },
          ],
        }}
      />,
    );
    expect(html).toContain("Notas de verificação (1)");
    expect(html).toContain("Apoio parcial");
    expect(html).toContain("Frase com nuance [T1].");
  });
});
