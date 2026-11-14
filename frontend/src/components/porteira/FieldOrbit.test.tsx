import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { FieldOrbit, type OrbWord, type Step } from "./FieldOrbit";

const WORDS: OrbWord[] = [
  { form: "ofiexs", docs: 5, layer: "infl", origin: "thesaurus" },
  { form: "autofiex", docs: 24, layer: "fam", origin: "radical" },
  { form: "intercambialidade", docs: 300, layer: "syn", origin: "ia" },
];

function renderOrbit(step: Step, words = WORDS) {
  return renderToStaticMarkup(
    <FieldOrbit
      term="ofiex"
      words={words}
      termDocs={12}
      loading={false}
      loadingSyn={false}
      step={step}
      onStep={vi.fn()}
      onConfirm={vi.fn()}
      off={new Set()}
      onToggle={vi.fn()}
      onRing={vi.fn()}
    />,
  );
}

describe("FieldOrbit", () => {
  it("renders the three ordered Porteira scope labels with subtitles and InfoTip", () => {
    const html = renderOrbit("campo");
    const posLiteral = html.indexOf("Termo literal");
    const posFam = html.indexOf("Família Léxica");
    const posSem = html.indexOf("Campo Semântico");

    expect(posLiteral).toBeGreaterThan(-1);
    expect(posFam).toBeGreaterThan(posLiteral);
    expect(posSem).toBeGreaterThan(posFam);

    expect(html).toContain("«ofiex» e flexões");
    expect(html).toContain("+ derivados do radical");
    expect(html).toContain("+ sinônimos e equivalentes");
    expect(html).toContain("Como funcionam Termo literal, Família Léxica e Campo Semântico");
    expect(html).toContain("Estudar família léxica de «ofiex»");
  });

  it("explains the active step and points noisy Campo Semântico warnings back to Família Léxica", () => {
    const htmlLiteral = renderOrbit("literal");
    expect(htmlLiteral).toContain("Termo literal: apenas «ofiex», suas flexões e eventuais siglas.");
    expect(htmlLiteral).toContain("Estudar termo literal «ofiex»");

    const htmlCampo = renderOrbit("campo");
    expect(htmlCampo).toContain("Família Léxica: soma palavras do mesmo radical");
    expect(htmlCampo).toContain("Família Léxica — mesmo radical");

    const htmlAmplo = renderOrbit("amplo");
    expect(htmlAmplo).toContain("Campo Semântico: acrescenta sinônimos e expressões equivalentes de outros radicais");
    expect(htmlAmplo).toContain("Campo Semântico — outros radicais");
    expect(htmlAmplo).toContain("Estudar campo semântico de «ofiex»");
    expect(htmlAmplo).toContain("Ficar na Família Léxica");
  });

  it("omite elementos, listas e anéis vazios na porteira", () => {
    const htmlNoInfl = renderOrbit("campo", [{ form: "autofiex", docs: 24, layer: "fam", origin: "radical" }]);
    expect(htmlNoInfl).not.toContain("nenhuma forma");
    expect(htmlNoInfl).not.toContain("nenhuma outra forma com ocorrência");
    expect(htmlNoInfl).not.toContain('aria-label="Flexões e variantes"');
    expect(htmlNoInfl).toContain('aria-label="Família Léxica — mesmo radical"');

    const htmlEmpty = renderOrbit("campo", []);
    expect(htmlEmpty).not.toContain("nenhuma forma");
    expect(htmlEmpty).not.toContain("nenhuma outra forma com ocorrência");
    expect(htmlEmpty).not.toContain('aria-label="Família Léxica — mesmo radical"');
  });
});
