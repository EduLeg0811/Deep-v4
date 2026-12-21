import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CitationsProvider } from "../../lib/citations";
import { fuseHybrid } from "../../lib/hybrid";
import type { LexicalSource, SemanticItem } from "../../lib/types";
import { splitSpan } from "../CitationPane";
import { HybridSourceBlock, hybridGroups } from "./hybrid";
import { lexCitation, lexKey, SourceBlock } from "./lexical";
import { NeoHitsPane } from "./NeoHitsPane";
import { hybridCitation, semCitations, semKey } from "./semantic";
import { ContinuityBadge, ResultText, UnitContextText } from "./unit";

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

it.each(["Léxica", "Semântica", "Híbrida"] as const)(
  "na %s, reúne os indicadores no rodapé e mantém cada item acessível pelo próprio trecho",
  (tab) => {
    const intro = { row: 118, text: "Enunciado da lista." };
    const definition = { row: 110, text: "Definição de apoio." };
    const question = { text: "Pergunta associada ao segundo item." };
    const source: LexicalSource = {
      indexId: "ec-all", code: "EC-ALL", label: "Enciclopédia", total: 2, shown: 2,
      items: [120, 124].map((row, i) => ({
        id: String(row), row, title: "Verbete", text: i === 0 ? "Primeiro item." : "Segundo item.",
        rank: i + 1, score: 1, trimmed: false, meta: [], leadRow: intro.row, leadText: intro.text,
        contextRows: [119, row], ...(i === 1 ? { question: question.text } : {}),
      })),
    };
    const semantic = source.items.map((lex, i) => item(lex.row!, {
      indexId: source.indexId, source: source.label, title: lex.title, contextRows: lex.contextRows,
      unitContext: { intro, definition, ...(i === 1 ? { question } : {}) },
    }, lex.text));
    const [group] = hybridGroups(fuseHybrid(tab === "Híbrida" ? [source] : [], semantic));
    const props = { index: 0, re: null, open: true, onToggle: () => {}, onRead: () => {} };
    const html = renderToStaticMarkup(tab === "Léxica" ? <SourceBlock src={source} {...props} />
      : <HybridSourceBlock group={group} lexRe={null} semantic={tab === "Semântica"} {...props} />);
    const [body, footer] = html.split("<footer");
    const keys = tab === "Semântica" ? [semKey(0), semKey(1)] : source.items.map((lex) => lexKey(source, lex));
    expect([...body.matchAll(/data-item="([^"]+)" tabindex="0"/g)].map((match) => match[1])).toEqual(keys);
    expect(body).toContain("Primeiro item.");
    expect(body).toContain("Segundo item.");
    const labels = ["Enunciado", "Pergunta", "Continuidade", ...(tab === "Léxica" ? [] : ["Definologia"])];
    const row = footer.match(/<div class="[^"]*whitespace-nowrap[^"]*">(.*?)<\/div>/)?.[1] ?? "";
    for (const label of labels) {
      expect(body).not.toContain(">" + label + "<");
      expect(row.split(">" + label + "<")).toHaveLength(2);
    }
  },
);

it.each([
  ["ecwv", "Enciclopédia - WV", "Recexologia", "Waldo Vieira"],
  ["ec-all", "Enciclopédia - Autores", "RECEXOLOGIA", "Outra Autora"],
] as const)("padroniza o card de %s nas três abas e preserva os metadados da citação",
  (indexId, name, area, author) => {
    const meta = [
      { key: "area", label: "Especialidade", value: "RECEXOLOGIA" },
      ...(indexId === "ec-all" ? [{ key: "author", label: "Autor", value: "Outra Autora" }] : []),
      { key: "date", label: "Data", value: "2006-08-24" },
      { key: "page", label: "Pág.", value: "42" },
    ];
    const hit = {
      id: "trecho", row: 12, title: "Verbete", text: "Trecho do verbete.", rank: 1, score: 1, trimmed: false, meta,
    };
    const src: LexicalSource = {
      indexId, code: indexId, label: "Nome anterior da fonte", total: 1, shown: 1, items: [hit],
    };
    const sem = item(hit.row, { indexId, title: hit.title, source: src.label, meta }, hit.text);
    const [hybrid] = hybridGroups(fuseHybrid([src], [sem]));
    const props = { index: 0, re: null, open: true, onToggle: () => {} };
    const rendered = [
      renderToStaticMarkup(<SourceBlock {...props} src={src} />),
      draw([sem]),
      renderToStaticMarkup(<HybridSourceBlock {...props} group={hybrid} lexRe={null} />),
    ];
    for (const html of rendered) {
      expect(html).toContain(name);
      expect(html).toContain("Especialidade: " + area);
      expect(html).toContain("Autor: " + author);
      expect(html).toContain("Data: 2006-08-24");
      expect(html).not.toContain("Pág.");
    }
    expect(lexCitation(src, hit)).toMatchObject({ indexId, page: "42" });
  },
);

describe("trechos semânticos com a unidade do índice", () => {
  it("mantém os indicadores sem mostrar os textos de apoio no card", () => {
    const html = draw([
      item(120, { unitLayer: "L1", unitContext: { intro: { row: 118, text: "As **3 condições** frágeis:" } } }),
      item(140, { unitContext: { definition: { row: 100, text: "Definição de apoio da proéxis." } } },
        "A seção do verbete trata da proéxis grupal."),
      item(51, { unitContext: { question: { row: 50, text: "O que é a proéxis?" } } }, "É o planejamento da vida intrafísica."),
    ]);
    expect(html).toContain("Enunciado");
    expect(html).not.toContain("3 condições");
    expect(html).not.toContain("Definição de apoio da proéxis.");
    expect(html).not.toContain("O que é a proéxis?");
    expect(html).toContain("Definologia");
    expect(html).toContain("Pergunta");
    expect(html.indexOf("Enunciado")).toBeGreaterThan(html.indexOf("A <strong>proéxis</strong> é a programação"));
  });

  it("mostra só o parágrafo de entrada do bloco e conserva o indicador", () => {
    const html = draw([
      item(300, { unitLayer: "L0", unitSpans: [{ row: 300, start: 10, end: 52 }] }),
      item(130, { unitLayer: "L2", unitSpans: [{ row: 130, start: 0, end: 60 }, { row: 132, start: 0, end: 60 }] },
        "O primeiro parágrafo do bloco fala da proéxis.\n\nO segundo parágrafo do bloco continua o assunto."),
      item(150, { unitLayer: "L1" }, "Um parágrafo inteiro sobre a proéxis, sem selo nenhum."),
    ]);
    expect(html).toContain("Recorte");
    expect(html).toContain("Bloco");
    expect(html).not.toContain("§");
    expect(html).toContain("O primeiro parágrafo do bloco");
    expect(html).not.toContain("O segundo parágrafo do bloco");
  });

  it("sem os campos novos, o trecho sai como antes: sem selo nem contexto", () => {
    const html = draw([item(120)]);
    expect(html).not.toMatch(/Enunciado|Definologia|Recorte|Bloco/);
    expect(html).toContain("A <strong>proéxis</strong> é a programação existencial.");
  });

  it("usa o parágrafo da posição citada quando o bloco começa antes dele", () => {
    const html = draw([item(132, {
      unitLayer: "L2", unitSpans: [{ row: 130, start: 0, end: 30 }, { row: 132, start: 0, end: 32 }],
    }, "O parágrafo anterior do bloco.\n\nO parágrafo citado pela busca.")]);
    expect(html).toContain("O parágrafo citado pela busca.");
    expect(html).not.toContain("O parágrafo anterior do bloco.");
  });

  it("agrupa itens semânticos pelo enunciado, na ordem da lista, com um rodapé comum", () => {
    const intro = { row: 118, text: "Enunciado da primeira lista." };
    const html = draw([
      item(124, { unitContext: { intro }, meta: [{ key: "number", label: "Nº", value: "404" }] }, "6. Sexto item."),
      item(130, { unitContext: { intro: { row: 129, text: "Enunciado de outra lista." } } }, "1. Item de outra lista."),
      item(120, { unitContext: { intro }, meta: [{ key: "number", label: "Nº", value: "404" }] }, "2. Segundo item."),
    ]);
    expect(html.match(/>Enunciado</g)).toHaveLength(2);
    expect(html.match(/Nº 404/g)).toHaveLength(1);
    expect(html).toMatch(/2\. Segundo item\..*6\. Sexto item\..*>Enunciado<.*1\. Item de outra lista\./s);
  });

  it("o painel mostra o contexto guardado que ainda não está entre os parágrafos exibidos", () => {
    const context = {
      intro: { row: 118, text: "Enunciado já mostrado no corpus." },
      definition: { row: 100, text: "Definição guardada na pesquisa." },
      question: { text: "Pergunta guardada na pesquisa." },
    };
    const html = renderToStaticMarkup(<UnitContextText context={context} shownRows={[118, 120]} />);
    expect(html).not.toContain("Enunciado já mostrado");
    expect(html).toContain("Definição guardada");
    expect(html).toContain("Pergunta guardada");
  });

  it("a Híbrida abre o bloco completo mesmo quando o card conserva a chave léxica", () => {
    const sem = item(130, {
      unitLayer: "L2", unitSpans: [{ row: 130, start: 0, end: 12 }, { row: 132, start: 0, end: 10 }],
    }, "Trecho encontrado.\n\nOutro parágrafo.");
    const lex = { id: "lex", row: 130, title: "", rank: 1, score: 1, trimmed: false, meta: [],
      text: "Trecho encontrado.", contextRows: [129, 130] };
    const source = { indexId: "lo", code: "LO", label: "LO", total: 1, shown: 1, items: [lex] };
    const [hybrid] = fuseHybrid([source], [sem]);
    const lexical = lexCitation(source, lex);
    const cite = hybridCitation(hybrid, lexical, semCitations([sem]));
    expect(cite).toMatchObject({ id: lexical.id, text: "Trecho encontrado.\n\nOutro parágrafo." });
    expect(cite?.contextRows).toEqual(expect.arrayContaining([129, 130, 132]));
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
    expect(dep).toContain("Depende do trecho anterior");
    expect(dep).toContain("tone-amber");

    const cont = renderToStaticMarkup(<ContinuityBadge row={12} contextRows={[11, 12, 13]} continuity="both" dependency="continues" />);
    expect(cont).toContain("Retoma o trecho anterior e segue no próximo");
    expect(cont).toContain("tone-amber");
  });

  it("mostra develops e to_next em estilo discreto e ignora uncertain independente", () => {
    const dev = renderToStaticMarkup(<ContinuityBadge row={12} contextRows={[11, 12]} continuity="from_previous" dependency="develops" />);
    expect(dev).toContain("Continua do trecho anterior");
    expect(dev).toContain("Continuidade");
    expect(dev).not.toContain("tone-amber");

    const next = renderToStaticMarkup(<ContinuityBadge row={12} contextRows={[12, 13]} continuity="to_next" />);
    expect(next).toContain("Segue no próximo trecho");

    const unc = renderToStaticMarkup(<ContinuityBadge row={12} continuity="independent" dependency="uncertain" />);
    expect(unc).toBe("");
  });
});
