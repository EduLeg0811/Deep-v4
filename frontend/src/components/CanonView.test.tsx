import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { CitationsProvider } from "../lib/citations";
import { CanonView } from "./CanonView";
import type { CanonBase } from "../lib/types";

const item = (id: string, pinned = false) => ({ id, source: "700EXP", indexId: "book-700-exp", title: "T", page: "9", number: "",
  text: "A recin e a recéxis.", level: 4, score: 8, via: "lexical", ...(pinned ? { pinned } : {}) });

// sem DOM: só o que o primeiro desenho lê (a largura da janela e a largura guardada do painel)
vi.stubGlobal("window", { innerWidth: 1200 });
vi.stubGlobal("localStorage", { getItem: () => null, setItem: () => {} });

it("exibe a epígrafe da Base Canônica pelo ID nativo da citação da mesma posição", () => {
  const trecho = { ...item("T1"), indexId: "ec-all", row: 12, title: "Subjetividade Objetiva",
    text: "A subjetividade objetiva é pesquisável." };
  const canon: CanonBase = {
    term: trecho.title, items: [trecho], numbered: true, max: 30,
    stats: { candidates: 1, rated: 1, belowMin: 0, duplicates: 0, canon: 1, pinned: 0 },
  };
  const citation = { ...trecho, recordId: "ec-all:v1680:definologia" };
  const draw = (row: number) => renderToStaticMarkup(<CitationsProvider items={[{ ...citation, row }]}>
    <CanonView canon={canon} modules={{}} running={false} />
  </CitationsProvider>);
  expect(draw(12)).toContain("<strong>Definologia.</strong> A <em>subjetividade objetiva</em> é pesquisável.");
  expect(draw(13)).not.toContain("<strong>Definologia.</strong>");
});

describe("base da relação na aba Canônica", () => {
  it("sem corte de nota, sem aspecto e com o nome da relação", () => {
    const canon: CanonBase = {
      term: "Recin e Recéxis", kind: "relation", items: [item("T1", true), item("T2")], numbered: true, max: 30,
      rated: [{ status: "base", ref: "T2" }, { status: "fora", ...item("x"), id: undefined } as never],
      stats: { candidates: 2, rated: 2, belowMin: 0, duplicates: 0, canon: 2, pinned: 1 },
    };
    const html = renderToStaticMarkup(<CanonView canon={canon} modules={{}} running={false} />);
    expect(html).toContain("Base da relação");
    expect(html).toContain("Fora das vagas");
    expect(html).not.toContain("Abaixo do corte");
    expect(html).not.toContain("Filtrar por aspecto");
  });

  it("exibe o selo e o filtro de parágrafos unidos quando há continuidade ou listagem", () => {
    const canon: CanonBase = {
      term: "Ofiex",
      items: [
        { ...item("T1"), contextRows: [3864, 3865], leadRow: 3864 },
        { ...item("T2"), contextRows: [4516, 4517] },
      ],
      numbered: true, max: 30,
      stats: { candidates: 2, rated: 2, belowMin: 0, duplicates: 0, canon: 2, pinned: 0 },
    };
    const html = renderToStaticMarkup(<CanonView canon={canon} modules={{}} running={false} />);
    expect(html).toContain("lista · §§ 3864–3865");
    expect(html).toContain("unidos · §§ 4516–4517");
    expect(html).toContain("só unidos (2)");
  });
});
