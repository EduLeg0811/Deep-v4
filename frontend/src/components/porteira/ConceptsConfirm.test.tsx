import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { TermField } from "../../lib/api";
import { registerFormDisplay } from "../../lib/forms";
import { ConceptBlock } from "./ConceptsConfirm";

const SAMPLE_FIELD: TermField = {
  term: "curso intermissivo",
  docs: 444,
  definition: "O Curso Intermissivo (CI) é o conjunto de disciplinas administradas à consciex antes da ressoma.",
  radical: { root: "intermiss", rootDisplay: "intermiss" },
  forms: [
    { form: "cursos intermissivos", layer: "nucleo", origin: "variant", docs: 44, inflection: true },
    { form: "ci", layer: "nucleo", origin: "expansion", docs: 324 },
    { form: "intermissivista", layer: "radical", origin: "radical", docs: 949, sense: "same" },
  ],
  synonyms: [
    { form: "estágio pré-proéxis", docs: 2, origin: "sinonimia" },
    { form: "curso pré-somático", docs: 1, origin: "ia" },
  ],
  triage: {
    classes: {
      "cursos intermissivos": "mesmo",
      ci: "mesmo",
      "estágio pré-proéxis": "mesmo",
      "curso pré-somático": "mesmo",
      intermissivista: "vizinho",
    },
  },
};

describe("ConceptsConfirm (Porteira multiconceito)", () => {
  it("exibe contadores por camada, Definologia e pílulas coloridas com selo de sigla no modo recolhido", () => {
    registerFormDisplay({ ci: "CI" });
    const html = renderToStaticMarkup(
      <ConceptBlock
        term="curso intermissivo"
        sources={["ecwv", "hsr"]}
        cache
        initialField={SAMPLE_FIELD}
        onAnswer={vi.fn()}
      />,
    );
    expect(html).toContain("3 equivalentes");
    expect(html).toContain("1 derivação");
    expect(html).toContain("O Curso Intermissivo (CI) é o conjunto de disciplinas");
    expect(html).toContain(">CI<");
    expect(html).toContain(">sigla<");
    expect(html).toContain("estágio pré-proéxis");
    expect(html).toContain("intermissivista");
  });

  it("exibe as 2 camadas semânticas enxutas, nuance opcional e abas de diagrama quando expandido", () => {
    registerFormDisplay({ ci: "CI" });
    const html = renderToStaticMarkup(
      <ConceptBlock
        term="curso intermissivo"
        sources={["ecwv", "hsr"]}
        cache
        initialField={SAMPLE_FIELD}
        defaultOpen
        onAnswer={vi.fn()}
      />,
    );
    expect(html).toContain("Mesmo conceito — siglas e sinônimos");
    expect(html).toContain("Família e derivações");
    expect(html).toContain("Explicar sentido ou nuance");
    expect(html).toContain("Órbitas");
    expect(html).toContain("Anatomia e família");
  });
});
