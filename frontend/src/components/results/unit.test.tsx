import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CitationsProvider } from "../../lib/citations";
import { fuseHybrid } from "../../lib/hybrid";
import type { SemanticItem } from "../../lib/types";
import { splitSpan } from "../CitationPane";
import { HybridSourceBlock, hybridGroups } from "./hybrid";
import { NeoHitsPane } from "./NeoHitsPane";
import { semCitations, semKey } from "./semantic";
import { CONTEXT_OPEN_MAX, CONTEXT_PARTS, ContinuityBadge, ResultText, clip } from "./unit";

const item = (row: number, extra: Partial<SemanticItem> = {}, text = "A **proéxis** é a programação existencial."): SemanticItem => ({
  indexId: "lo", source: "LO", title: "Proexologia", text, score: 0.8, semanticScore: 0.8,
  meta: [{ key: "number", label: "Nº", value: String(row) }], row, ...extra,
});

/** A aba Semântica desenhada com os trechos, todos abertos. */
function draw(items: SemanticItem[]): string {
  const [group] = hybridGroups(fuseHybrid([], items));
  return renderToStaticMarkup(<HybridSourceBlock group={group} semantic index={0} open onToggle={() => {}} lexRe={null} re={null} />);
}

describe("epígrafes dos resultados do EC-ALL", () => {
  it("exibe apenas os quatro rótulos permitidos no primeiro parágrafo da seção", () => {
    const labels = [
      ["definologia", "Definologia"], ["questionologia", "Questionologia"],
      ["fatologia", "Fatologia"], ["parafatologia", "Parafatologia"],
    ];
    const text = "A subjetividade objetiva parapsíquica é pesquisável.";
    const title = "Subjetividade Objetiva Parapsíquica";
    for (const [kind, label] of labels) {
      const html = renderToStaticMarkup(<ResultText indexId="ec-all" recordId={`ec-all:v1680:${kind}`} title={title} text={text} />);
      expect(html).toContain(`<strong>${label}.</strong>`);
      expect(html.includes("<em>subjetividade objetiva parapsíquica</em>")).toBe(kind === "definologia");
    }
    for (const id of ["fatologia:p2", "tematologia", "argumentologia", "enfatica"]) {
      const html = renderToStaticMarkup(<ResultText indexId="ec-all" recordId={`ec-all:v1680:${id}`} title={title} text={text} />);
      expect(html).not.toMatch(/<strong>|<em>/);
      expect(html).toContain(text);
    }
    const other = renderToStaticMarkup(<ResultText indexId="ecwv" recordId="ec-all:v1680:definologia" title={title} text={text} />);
    expect(other).not.toMatch(/<strong>|<em>/);
  });

  it("formata a epígrafe da Argumentologia só quando o recorte do R3 começa no parágrafo", () => {
    const source = { indexId: "ec-all", recordId: "ec-all:v1680:argumentologia:p2", unitLayer: "L1" } as const;
    const text = "Culturologia: o estudo da cultura.";
    const whole = item(12, { ...source, unitSpans: [{ row: 12, start: 0, end: text.length }] }, text);
    const excerpt = item(12, { ...source, unitSpans: [{ row: 12, start: 20, end: 20 + text.length }] }, text);
    expect(draw([whole])).toContain("<strong>Culturologia:</strong> o estudo da cultura.");
    expect(draw([excerpt])).not.toContain("<strong>Culturologia:</strong>");
  });

  it("renderiza a epígrafe e o título no R3 com o texto e o recorte originais", () => {
    const text = "A subjetividade objetiva parapsíquica é pesquisável.";
    const spans = [{ row: 12, start: 0, end: text.length }];
    const result = item(12, {
      indexId: "ec-all", title: "Subjetividade Objetiva Parapsíquica",
      recordId: "ec-all:v1680:definologia", unitLayer: "L1", unitSpans: spans,
    }, text);
    const html = draw([result]);
    expect(html).toMatch(/<strong>Definologia\.<\/strong> A <em>subjetividade objetiva parapsíquica<\/em> é pesquisável\./);
    expect(semCitations([result]).get(semKey(0))).toMatchObject({ text });
    expect(result.unitSpans).toEqual(spans);
  });
});

it("na Neologia, formata o parágrafo integral quando a citação confirma sua posição", () => {
  const text = "Culturologia: a cultura da experimentação.";
  const record = { id: "T1", indexId: "ec-all", row: 12, source: "EC-ALL", title: "Verbete", text };
  const citation = { ...record, recordId: "ec-all:v1680:argumentologia:p2" };
  const drawHits = (row: number) => renderToStaticMarkup(<CitationsProvider items={[citation]}>
    <NeoHitsPane spec={{ id: "hits", form: "experimentação", keys: [],
      items: [{ ...record, row, cid: "T1", page: "", number: "" }] }} onClose={() => {}} />
  </CitationsProvider>);
  expect(drawHits(12)).toContain("<strong>Culturologia:</strong>");
  expect(drawHits(13)).not.toContain("<strong>Culturologia:</strong>");
});

describe("trechos semânticos com a unidade do índice", () => {
  it("o item de lista mostra o enunciado acima dele; a seção de verbete, a Definologia; a resposta, a pergunta", () => {
    const html = draw([
      item(120, { unitLayer: "L1", unitContext: { intro: { row: 118, text: "As **3 condições** frágeis:" } } }),
      item(140, { unitContext: { definition: { row: 100, text: "A *proéxis* é a programação existencial." } } },
        "A seção do verbete trata da proéxis grupal."),
      item(51, { unitContext: { question: { row: 50, text: "O que é a proéxis?" } } }, "É o planejamento da vida intrafísica."),
    ]);
    expect(html).toContain("Enunciado");
    expect(html).toContain("<strong>3 condições</strong>");  // a marcação do corpus, como no texto
    expect(html).toContain("Definologia");
    expect(html).toContain("Pergunta");
    expect(html.indexOf("Enunciado")).toBeLessThan(html.indexOf("A <strong>proéxis</strong> é a programação"));
  });

  it("L0 e L2 têm selo; o bloco mostra a faixa e separa os parágrafos; L1 não tem selo", () => {
    const html = draw([
      item(300, { unitLayer: "L0", unitSpans: [{ row: 300, start: 10, end: 52 }] }),
      item(130, { unitLayer: "L2", unitSpans: [{ row: 130, start: 0, end: 60 }, { row: 132, start: 0, end: 60 }] },
        "O primeiro parágrafo do bloco fala da proéxis.\n\nO segundo parágrafo do bloco continua o assunto."),
      item(150, { unitLayer: "L1" }, "Um parágrafo inteiro sobre a proéxis, sem selo nenhum."),
    ]);
    expect(html).toContain("trecho · parte do § 300");
    expect(html).toContain("bloco · §§ 130–132");
    expect(html).toContain("§ 132</div>");
    expect(html.match(/trecho · |bloco · /g)).toHaveLength(2);
  });

  it("sem os campos novos, o trecho sai como antes: sem selo nem contexto", () => {
    const html = draw([item(120)]);
    expect(html).not.toMatch(/Enunciado|Definologia|trecho · |bloco · /);
    expect(html).toContain("A <strong>proéxis</strong> é a programação existencial.");
  });

  it("o contexto longo aparece recolhido, com «ver mais»", () => {
    const long = `O enunciado ${"muito ".repeat(60)}longo.`;
    const html = draw([item(120, { unitContext: { intro: { row: 118, text: long } } })]);
    expect(html).toContain("ver mais");
    expect(html).not.toContain("longo.");
    expect(Array.from(clip(long, CONTEXT_OPEN_MAX)).length).toBeLessThanOrEqual(CONTEXT_OPEN_MAX + 1);
    expect(clip("curto", CONTEXT_OPEN_MAX)).toBe("curto");
    expect(CONTEXT_PARTS.map(([, label]) => label)).toEqual(["Definologia", "Enunciado", "Grupo", "Pergunta", "Resposta"]);
  });
});

describe("o recorte do trecho no parágrafo (painel lateral)", () => {
  it("conta code points, não unidades UTF-16", () => {
    const text = "𝒜 antes **do trecho achado** e depois.";
    const start = Array.from(text).indexOf("*"), end = start + Array.from("**do trecho achado**").length;
    expect(splitSpan(text, { row: 1, start, end }, "**do trecho achado**")).toEqual(["𝒜 antes ", "**do trecho achado**", " e depois."]);
  });

  it("o pedaço começa com a marcação que vinha aberta", () => {
    const text = "**Proexologia. A consciex** faz o levantamento.";
    const start = Array.from(text).indexOf("A");
    const [before, mid, after] = splitSpan(text, { row: 1, start, end: start + 14 }, "A consciex** f")!;
    expect(before).toBe("**Proexologia. **");
    expect(mid).toBe("**A consciex** f");
    expect(after).toBe("az o levantamento.");
  });

  it("recorte que não é o trecho, ou parágrafo com itens: sem marcação", () => {
    expect(splitSpan("Um parágrafo qualquer.", { row: 1, start: 0, end: 5 }, "outra coisa")).toBeNull();
    expect(splitSpan("Enunciado | item um | item dois", { row: 1, start: 12, end: 20 }, "item um ")).toBeNull();
  });

  it("o painel recebe o recorte (L0), os parágrafos do bloco (L2) e o enunciado da lista", () => {
    const m = semCitations([
      item(300, { unitLayer: "L0", unitSpans: [{ row: 300, start: 10, end: 52 }] }),
      item(130, { unitLayer: "L2", unitSpans: [{ row: 130, start: 0, end: 9 }, { row: 131, start: 0, end: 9 }] }),
      item(120, { unitContext: { intro: { row: 118, text: "As condições:" } } }),
      item(90),
    ]);
    expect(m.get(semKey(0))!.span).toEqual({ row: 300, start: 10, end: 52 });
    expect(m.get(semKey(1))!.contextRows).toEqual([130, 131]);
    expect(m.get(semKey(2))).toMatchObject({ contextRows: [118, 120], leadRow: 118 });
    expect(m.get(semKey(3))).toMatchObject({ contextRows: undefined, leadRow: undefined });
    expect(m.get(semKey(3))!.span).toBeUndefined();
  });

  it("a posição é o parágrafo da léxica (`row`), não a numeração da obra (`number`)", () => {
    const c = semCitations([{ ...item(22344), meta: [{ key: "number", label: "Nº", value: "27156" }] }]).get(semKey(0))!;
    expect(c).toMatchObject({ row: 22344, number: "27156" });
  });
});

describe("ContinuityBadge: distinção entre dependência estrita e continuidade de ideia", () => {
  it("destaca dependência estrita (depends/continues/fragment) em tom âmbar", () => {
    const dep = renderToStaticMarkup(<ContinuityBadge row={12} contextRows={[11, 12]} continuity="from_previous" dependency="depends" />);
    expect(dep).toContain("depende de § 11");
    expect(dep).toContain("tone-amber");

    const cont = renderToStaticMarkup(<ContinuityBadge row={12} contextRows={[11, 12, 13]} continuity="both" dependency="continues" />);
    expect(cont).toContain("retoma § 11 · segue no § 13");
    expect(cont).toContain("tone-amber");
  });

  it("mostra develops e to_next em estilo discreto e ignora uncertain independente", () => {
    const dev = renderToStaticMarkup(<ContinuityBadge row={12} contextRows={[11, 12]} continuity="from_previous" dependency="develops" />);
    expect(dev).toContain("desenvolve § 11");
    expect(dev).not.toContain("tone-amber");

    const next = renderToStaticMarkup(<ContinuityBadge row={12} contextRows={[12, 13]} continuity="to_next" />);
    expect(next).toContain("segue no § 13");

    const unc = renderToStaticMarkup(<ContinuityBadge row={12} continuity="independent" dependency="uncertain" />);
    expect(unc).toBe("");
  });
});
