import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CitationsProvider } from "../lib/citations";
import type { TechniqueInventory } from "../lib/types";
import { TechniqueInventoryView } from "./TechniqueInventoryView";
import { TecView } from "./results/TecView";

describe("Inventário no Caderno", () => {
  it("apresenta estado parcial e abre a evidência salva com uma marca acionável", () => {
    const text = "A Técnica da Vigília pode favorecer a lucidez em condições de repouso.";
    const inventory: TechniqueInventory = {
      term: "Consciência", acepcao: "lucidez", sources: ["obra"], state: "parcial", tecVersion: null,
      limit: "Base limitada aos trechos guardados.", examined: 1, pending: 1,
      batchCount: 2, batches: [{ number: 1 }], attempts: [{ state: "concluido" }],
      itens: [{ id: "technique", nome: "Técnica da Vigília", vinculo: "pode favorecer a lucidez", procedimento: "",
        evidencias: [{ citation: "T1", excerto: text, source: "Obra", indexId: "obra", row: 1, tec: [] }] }],
    };
    const research = { id: "fixture", term: "Consciência", result: { modules: {}, inventarios: { Consciência: inventory } } };
    const html = renderToStaticMarkup(
      <CitationsProvider items={[{ id: "T1", source: "Obra", title: "Método", text }]}>
        <TechniqueInventoryView research={research} onInventory={() => undefined} />
      </CitationsProvider>,
    );
    expect(html).toContain("Levantamento parcial");
    expect(html).toContain(text);
    expect(html).toContain('data-cite="T1"');
    expect(html).toContain("Ler próximo lote");
  });

  it("reúne conceitos no mesmo card da função e preserva excertos e incerteza", () => {
    function inventory(term: string, citation: string): TechniqueInventory {
      return { term, acepcao: term, sources: ["obra"], state: "parcial", tecVersion: "tec/1",
        limit: "", examined: 1, pending: 1, batchCount: 2, batches: [], attempts: [],
        itens: [{ id: "i", nome: "Técnica de " + term, vinculo: "", procedimento: "",
          evidencias: [{ citation, excerto: "Trecho geral", source: "Obra", indexId: "obra", row: 4,
            tec: [{ funcao: "processo", excerto: "Etapa de " + term, incerto: true },
              { funcao: "relação", excerto: "Vínculo de " + term, incerto: false }] }] }] };
    }
    const html = renderToStaticMarkup(
      <CitationsProvider items={["T1", "T2"].map((id) => ({ id, source: "Obra", text: "Trecho", title: "" }))}>
        <TecView inventories={{ A: inventory("A", "T1"), B: inventory("B", "T2") }}
          status="done" openNotebook={() => undefined} />
      </CitationsProvider>,
    );
    expect(html.match(/>Processo\s*<\/h3>/g)).toHaveLength(1);
    expect(html.match(/>Relação\s*<\/h3>/g)).toHaveLength(1);
    expect(html).toContain("Etapa de A");
    expect(html).toContain("Vínculo de B");
    expect(html).toContain("Classificação incerta");
    expect(html).toContain('data-cite="T2"');
  });

  it("orienta pesquisas anteriores à criação do inventário", () => {
    const html = renderToStaticMarkup(<TecView inventories={undefined} status="done" openNotebook={() => undefined} />);
    expect(html).toContain("Incluir funções TEC");
    expect(html).toContain("Abrir Caderno");
  });

  it("exibe estados tec/2 (conferida, incerta e indisponível) e limita categorias extensas", () => {
    const many = Array.from({ length: 14 }, (_, i) => ({
      funcao: "processo",
      excerto: `Etapa numerada ${i + 1}`,
      incerto: i === 1,
      estado: (i === 0 ? "indisponivel" : i === 1 ? "incerta" : "conferida") as "conferida" | "incerta" | "indisponivel",
    }));
    const inv: TechniqueInventory = {
      term: "Consciência", acepcao: "a lucidez", sources: ["ecwv"], state: "concluido", tecVersion: "tec/2",
      limit: "", examined: 5, pending: 0, batchCount: 1, batches: [{ number: 1 }], attempts: [{ state: "concluido" }],
      itens: [{
        id: "t1", nome: "Técnica da Vigília", vinculo: "mantém lucidez", procedimento: "",
        evidencias: [{ citation: "T1", excerto: "Excerto", source: "EC", indexId: "ecwv", row: 10, tec: many }],
      }],
    };
    const html = renderToStaticMarkup(
      <CitationsProvider items={[{ id: "T1", source: "EC", title: "", text: "Excerto" }]}>
        <TecView inventories={{ Consciência: inv }} status="done" openNotebook={() => undefined} />
      </CitationsProvider>,
    );
    expect(html).toContain("tec/2");
    expect(html).toContain("Verificação indisponível");
    expect(html).toContain("Classificação incerta");
    expect(html).toContain("Mostrar todas (14)");
    expect(html).not.toContain("Etapa numerada 14");
  });
});
