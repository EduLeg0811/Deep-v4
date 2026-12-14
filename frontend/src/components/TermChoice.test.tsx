import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { QueryPlan } from "../lib/types";
import type { Branch } from "./porteira/Tree";
import { RelationChoice } from "./porteira/RelationChoice";
import { TermChoice } from "./TermChoice";

// A árvore guarda os galhos que recebeu: o teste de clique aciona o galho escolhido como o clique da tela faria.
const tree = vi.hoisted(() => ({ branches: [] as Branch[] }));
vi.mock("./porteira/Tree", () => ({
  PorteiraTree: ({ label, heading, branches }: { label: string; heading: string; branches: Branch[] }) => {
    tree.branches = branches;
    return <div role="dialog" aria-label={label}>{heading}</div>;
  },
}));

type Props = Parameters<typeof TermChoice>[0];

const base = (over: Partial<Props> = {}): Props => ({
  typed: "Recin", options: [], onPick: vi.fn(), onCancel: vi.fn(), sources: ["ecwv"], cache: true, ...over,
});

const relationPlan = { mode: "relation", conceitos: ["Paradireito", "Cosmoética"], sugestoes: [] } as unknown as QueryPlan;

const formOf = (props: Props) => {
  const el = TermChoice(props) as ReactElement;
  return el.type === RelationChoice ? "relação" : (el.type as { name: string }).name;
};

describe("TermChoice (regra 11: a forma da Porteira)", () => {
  beforeEach(() => { tree.branches = []; });

  it("escolhe a relação, as órbitas ou a árvore", () => {
    expect(formOf(base({ multi: ["Paradireito", "Cosmoética"] }))).toBe("relação");
    expect(formOf(base({ plan: relationPlan }))).toBe("relação");
    expect(formOf(base({ askField: true }))).toBe("TermOrbit");
    expect(formOf(base())).toBe("TermTree");
    // a leitura da IA não chegou: vários conceitos e a pergunta «o que estudar» caem na árvore
    expect(formOf(base({ multi: ["Paradireito", "Cosmoética"], readMissed: true }))).toBe("TermTree");
    expect(formOf(base({ askField: true, plan: relationPlan, readMissed: true }))).toBe("TermTree");
  });

  it("as órbitas e a árvore montam as suas telas", () => {
    expect(renderToStaticMarkup(<TermChoice {...base({ askField: true })} />)).toContain('aria-label="Escolher o que a pesquisa estuda"');
    const html = renderToStaticMarkup(<TermChoice {...base()} />);
    expect(html).toContain('aria-label="Escolher o termo a pesquisar"');
    expect(html).toContain("Qual termo vamos pesquisar?");
  });

  it("um clique no galho do glossário confirma a consulta num passo", () => {
    const onPick = vi.fn();
    const options = [{ term: "Recin grupal", note: "", recommended: true }];
    renderToStaticMarkup(<TermChoice {...base({ options, onPick })} />);
    expect(tree.branches.map((b) => b.key)).toEqual(["opt-Recin grupal", "typed"]);
    expect(tree.branches[0].recommended).toBe(true);
    tree.branches[0].onPick();
    expect(onPick).toHaveBeenCalledTimes(1);
    expect(onPick).toHaveBeenCalledWith("Recin grupal", undefined, undefined);
  });

  it("um clique no digitado pesquisa a frase literal quando a leitura não chegou", () => {
    const onPick = vi.fn();
    renderToStaticMarkup(<TermChoice {...base({ onPick, askField: true, readMissed: true })} />);
    tree.branches.find((b) => b.key === "typed")!.onPick();
    expect(onPick).toHaveBeenCalledExactlyOnceWith("Recin", undefined, { scope: "literal" });
  });
});
