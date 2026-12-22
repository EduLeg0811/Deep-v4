import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ConceptConfirm, OutsideGroup } from "./ConceptConfirm";
import { FieldOrbit, OrbitFigure, type OrbWord, type Step } from "./FieldOrbit";

const WORDS: OrbWord[] = [
  { form: "ofiexs", docs: 5, layer: "infl", origin: "thesaurus" },
  { form: "autofiex", docs: 24, layer: "fam", origin: "radical" },
  { form: "intercambialidade", docs: 300, layer: "syn", origin: "ia" },
];

function renderOrbit(
  step: Step,
  words = WORDS,
  flags: { loading?: boolean; loadingFam?: boolean; loadingSyn?: boolean } = {},
) {
  return renderToStaticMarkup(
    <FieldOrbit
      term="ofiex"
      words={words}
      termDocs={12}
      loading={flags.loading ?? false}
      loadingFam={flags.loadingFam}
      loadingSyn={flags.loadingSyn ?? false}
      step={step}
      onConfirm={vi.fn()}
      off={new Set()}
      onToggle={vi.fn()}
      onRing={vi.fn()}
    />,
  );
}

describe("FieldOrbit", () => {
  it("mostra os termos no gráfico sem contagens, mesmo com realce", () => {
    const html = renderToStaticMarkup(
      <OrbitFigure term="ofiex" words={WORDS} step="literal" off={new Set()} hover="ofiexs"
        onToggle={vi.fn()} onRing={vi.fn()} loading={false} loadingSyn={false} />,
    );
    expect(html).toContain(">ofiex</tspan>");
    expect(html).toContain(">ofiexs</text>");
    expect(html).not.toMatch(/parágrafos|Sem contagem|¶/);
  });

  it("1.5.038: sem o seletor de passos; o texto e o botão seguem a chave do resumo", () => {
    const htmlLiteral = renderOrbit("literal");
    expect(htmlLiteral).toContain("Só o termo: «ofiex», as flexões e eventuais siglas.");
    expect(htmlLiteral).toContain("Pesquisar o termo «ofiex»");
    expect(htmlLiteral).not.toContain('role="radiogroup"');
    expect(htmlLiteral).not.toContain("Família Léxica — mesmo radical");

    const htmlAmplo = renderOrbit("amplo");
    expect(htmlAmplo).toContain("A ideia: o termo, a Família Léxica");
    expect(htmlAmplo).toContain("Família Léxica — mesmo radical");
    expect(htmlAmplo).toContain("Campo Semântico — outros radicais");
    expect(htmlAmplo).toContain("Pesquisar a ideia de «ofiex»");
    expect(htmlAmplo).not.toContain("Ficar na Família Léxica");
  });

  it("omite elementos, listas e anéis vazios na porteira", () => {
    const htmlNoInfl = renderOrbit("amplo", [{ form: "autofiex", docs: 24, layer: "fam", origin: "radical" }]);
    expect(htmlNoInfl).not.toContain("nenhuma forma");
    expect(htmlNoInfl).not.toContain("nenhuma outra forma com ocorrência");
    expect(htmlNoInfl).not.toContain('aria-label="Flexões e variantes"');
    expect(htmlNoInfl).toContain('aria-label="Família Léxica — mesmo radical"');

    const htmlEmpty = renderOrbit("amplo", []);
    expect(htmlEmpty).not.toContain("nenhuma forma");
    expect(htmlEmpty).not.toContain("nenhuma outra forma com ocorrência");
    expect(htmlEmpty).not.toContain('aria-label="Família Léxica — mesmo radical"');
  });

  it("exibe animação orbital apenas enquanto as órbitas estão sendo montadas", () => {
    const htmlLoading = renderOrbit("amplo", [], { loading: true });
    expect(htmlLoading).toContain('data-orb-building="true"');
    expect(htmlLoading).toContain("montando órbitas…");

    const htmlFam = renderOrbit("amplo", [], { loading: false, loadingFam: true, loadingSyn: false });
    expect(htmlFam).toContain('data-orb-building="true"');
    expect(htmlFam).toContain("ampliando família…");

    const htmlSyn = renderOrbit("amplo", WORDS, { loading: false, loadingFam: false, loadingSyn: true });
    expect(htmlSyn).toContain('data-orb-building="true"');
    expect(htmlSyn).toContain("buscando sinônimos…");

    const htmlDone = renderOrbit("amplo", WORDS, { loading: false, loadingFam: false, loadingSyn: false });
    expect(htmlDone).not.toContain('data-orb-building="true"');
  });

  it("avisa quando o possível ruído já está cortado e oferece botão para habilitar", () => {
    const htmlCut = renderToStaticMarkup(
      <FieldOrbit
        term="ofiex"
        words={WORDS}
        termDocs={12}
        loading={false}
        loadingSyn={false}
        step="amplo"
          onConfirm={vi.fn()}
        off={new Set(["intercambialidade"])}
        onToggle={vi.fn()}
        onRing={vi.fn()}
      />,
    );
    expect(htmlCut).toContain("Possível ruído (já cortado da busca):");
    expect(htmlCut).toContain("Habilitar «intercambialidade»");
    expect(htmlCut).not.toContain("Tirar «intercambialidade»");
  });
});

describe("Resumo da porteira", () => {
  it("na Busca Corpus só semântica avisa que as formas não entram e as desativa", () => {
    const props = { term: "ofiex", termDocs: 12, step: "amplo" as const, onStep: vi.fn(), words: [WORDS[1]], outside: [],
      onToggle: vi.fn(), onConfirm: vi.fn(), loading: false, checking: false };
    const html = renderToStaticMarkup(<ConceptConfirm {...props} formsUnused onHybrid={vi.fn()} />);
    expect(html).toContain("não usa variantes nem sinônimos");
    expect(html).toContain("Usar a busca Híbrida");
    expect(html).toContain("inert");
    expect(html).toContain("por significado");
    expect(html).not.toContain("O que a pesquisa estuda");
    const normal = renderToStaticMarkup(<ConceptConfirm {...props} />);
    expect(normal).not.toContain("não usa variantes nem sinônimos");
    expect(normal).not.toContain("inert");
  });

  it("omite a seção de sinônimos no modo só o termo", () => {
    const html = renderToStaticMarkup(
      <ConceptConfirm term="ofiex" termDocs={12} step="literal" onStep={vi.fn()}
        words={WORDS.slice(1)} automatic={[WORDS[0]]} outside={[]} onToggle={vi.fn()}
        onConfirm={vi.fn()} loading={false} checking={false} />,
    );
    expect(html).toContain("Inclui flexões");
    expect(html).not.toContain("Sinônimos e equivalentes");
    expect(html).not.toContain(WORDS[2].form);
  });

  it("mostra a contagem do termo principal e os excluídos com estado e contagem", () => {
    const html = renderToStaticMarkup(
      <ConceptConfirm term="ofiex" termDocs={12} step="amplo" onStep={vi.fn()}
        words={[WORDS[1]]} automatic={[WORDS[0]]} outside={[{ w: WORDS[2], why: "tirado por você" }]}
        onToggle={vi.fn()} onConfirm={vi.fn()} loading={false} checking={false} />,
    );
    expect(html).toContain("Termo central");
    expect(html).toContain("12 parágrafos");
    expect(html).toContain("Sempre na busca");
    expect(html).toContain("Fora da busca");
    expect(html).not.toContain("Ver campo completo");
    expect(html).toContain("ofiexs");
    expect(html).not.toContain('data-porteira-term="ofiexs"');
    expect(html).toContain('aria-pressed="false" data-porteira-term="intercambialidade" aria-label="intercambialidade, 300 parágrafos, fora da busca, tirado por você"');
  });

  it("distingue zero de contagem desconhecida em uma gaveta que começa fechada", () => {
    const words = Array.from({ length: 6 }, (_, i) => ({
      w: { ...WORDS[2], form: `alternativa-${i}`, docs: i === 1 ? undefined : i }, why: "tirado por você",
    }));
    const html = renderToStaticMarkup(<OutsideGroup words={words} onToggle={vi.fn()} />);
    expect(html).toContain("alternativa-0, 0 parágrafos, fora da busca");
    expect(html).toContain("alternativa-1, contagem indisponível, fora da busca");
    expect(html).toContain("alternativa-4");
    expect(html).toContain("alternativa-5");
    expect(html).toContain("<details");
    expect(html).not.toMatch(/<details[^>]*\bopen=""/);
  });

  it("renderiza as 2 camadas semânticas enxutas (Mesmo conceito + Família e derivações) e selo de sigla", () => {
    const ci: OrbWord = { form: "CI", docs: 324, layer: "infl", origin: "expansion" };
    const syn: OrbWord = { form: "curso pré-somático", docs: 2, layer: "syn", origin: "ia" };
    const fam: OrbWord = { form: "intermissivista", docs: 949, layer: "fam", origin: "radical" };
    const html = renderToStaticMarkup(
      <ConceptConfirm
        term="curso intermissivo"
        definition="O Curso Intermissivo (CI) é o conjunto de disciplinas..."
        termDocs={444}
        step="amplo"
        onStep={vi.fn()}
        words={[ci, syn, fam]}
        semanticGroups={{ mesmo: [ci, syn], vizinho: [fam] }}
        automatic={[]}
        outside={[]}
        onToggle={vi.fn()}
        onConfirm={vi.fn()}
        loading={false}
        checking={false}
        figure={
          <OrbitFigure
            term="curso intermissivo"
            words={[{ ...ci, layer: "infl" }, { ...syn, layer: "infl" }, { ...fam, layer: "fam" }]}
            step="amplo"
            off={new Set()}
            onToggle={vi.fn()}
            loading={false}
            loadingSyn={false}
            semanticTwoRings
          />
        }
      />,
    );
    expect(html).toContain("Mesmo conceito — siglas e sinônimos");
    expect(html).toContain("Família e derivações");
    expect(html).toContain(">sigla<");
    expect(html).toContain("O Curso Intermissivo (CI) é o conjunto de disciplinas...");
  });
});
