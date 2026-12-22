import { describe, expect, it } from "vitest";
import { classOf, conceptAnswer, conceptGroups, conceptWords, triageOff, type Triage } from "./concept";
import type { OrbWord } from "./FieldOrbit";

const W = (form: string, layer: OrbWord["layer"], docs: number, origin = "thesaurus"): OrbWord => ({ form, layer, docs, origin });

const words: OrbWord[] = [
  W("holomemórias", "infl", 20),
  W("memória holográfica", "infl", 8),
  W("paracérebro", "syn", 400, "ia"),
  W("megarrepertório", "syn", 30, "ia"),
  W("holomnemônica", "fam", 15),
  W("memória", "fam", 350, "radical"),
  W("memorando", "fam", 17, "radical-outro"),
  W("sua holomemória", "syn", 3),
];
const tri: Triage = {
  classes: { "paracérebro": "mesmo", "megarrepertório": "vizinho", "holomnemônica": "vizinho", "memória": "fora",
    "memorando": "fora", "sua holomemória": "contido" },
  noise: ["memória"],
};

describe("porteira: triagem", () => {
  it("acha a classe sem acento nem caixa", () => {
    expect(classOf(tri, "Paracerebro")).toBe("mesmo");
    expect(classOf(null, "x")).toBeUndefined();
  });

  it("começa fora só o que a triagem pôs «fora»", () => {
    expect(triageOff(tri).sort()).toEqual(["memorando", "memoria"]);
  });

  it("agrupa: flexões e «contido» somem; núcleo não-flexão e «mesmo» juntos; o resto é vizinho", () => {
    const off = new Set(triageOff(tri));
    const g = conceptGroups(words, off, tri, new Set(["holomemorias"]));
    expect(g.mesmo.map((w) => w.form)).toEqual(["paracérebro", "memória holográfica"]);
    expect(g.vizinho.map((w) => w.form)).toEqual(["megarrepertório", "holomnemônica"]);
    expect(g.fora.map((x) => [x.w.form, x.why])).toEqual([
      ["memória", "frequente demais: traria trechos de outros assuntos"],
      ["memorando", "outro sentido no corpus"],
    ]);
  });

  it("o que a pessoa tira vai para os deixados de fora; devolvido, volta ao grupo", () => {
    const g = conceptGroups(words, new Set(["megarrepertorio"]), tri, new Set());
    expect(g.fora.find((x) => x.w.form === "megarrepertório")?.why).toBe("tirado por você");
    expect(g.vizinho.map((w) => w.form)).not.toContain("megarrepertório");
  });

  it("sem a triagem (IA a caminho), tudo fora do núcleo é vizinho", () => {
    const g = conceptGroups(words, new Set(), null, new Set(["holomemorias"]));
    expect(g.mesmo.map((w) => w.form)).toEqual(["memória holográfica"]);
    expect(g.vizinho).toHaveLength(6);
  });

  it("sinônimo proposto pela IA com triagem incerta permanece em mesmo conceito", () => {
    const cands: OrbWord[] = [
      W("CI", "infl", 324, "expansion"),
      W("curso pré-ressomático", "syn", 3, "ia"),
      W("intermissivista", "fam", 949, "radical"),
    ];
    const t: Triage = {
      classes: { ci: "mesmo", "curso pré-ressomático": "incerto", intermissivista: "vizinho" },
    };
    const g = conceptGroups(cands, new Set(), t, new Set());
    expect(g.mesmo.map((w) => w.form)).toEqual(["CI", "curso pré-ressomático"]);
    expect(g.vizinho.map((w) => w.form)).toEqual(["intermissivista"]);
  });
});

describe("porteira: vários conceitos (etapa 4)", () => {
  const field = {
    docs: 50,
    forms: [
      { form: "recins", layer: "nucleo", docs: 10, inflection: true },
      { form: "autorrecin", layer: "familia", docs: 8 },
      { form: "recinto", layer: "radical", docs: 30, sense: "other" },
      { form: "reciclagem", layer: "vizinhanca", docs: 900 },
      { form: "zero", layer: "vizinhanca", docs: 0 },
    ],
    synonyms: [{ form: "renovação íntima", docs: 40 }, { form: "recins", docs: 10 }],
  };

  it("sem a triagem: radical de outro sentido e o comum demais começam fora; sem ocorrência não entra", () => {
    const { words, inflections, off } = conceptWords("recin", field);
    expect(words.map((w) => w.form)).toEqual(["recins", "autorrecin", "recinto", "reciclagem", "renovação íntima"]);
    expect([...inflections]).toEqual(["recins"]);
    expect([...off].sort()).toEqual(["reciclagem", "recinto"]);
  });

  it("com a triagem, só o «fora» dela (e o comum demais)", () => {
    const { off } = conceptWords("recin", { ...field, triage: { classes: { "renovação íntima": "fora" } } });
    expect([...off].sort()).toEqual(["reciclagem", "renovacao intima"]);
  });

  it("a resposta: os sinônimos da IA que ficaram são o apoio; o que está fora vai em «fora»", () => {
    const { words, off } = conceptWords("recin", field);
    expect(conceptAnswer("recin", words, off, "reciclagem intraconsciencial")).toEqual({
      termo: "recin", acepcao: "reciclagem intraconsciencial", apoio: ["renovação íntima"], familia: ["autorrecin"],
      fora: ["recinto", "reciclagem"],
    });
  });

  it("preserva origem de sigla (expansion) e inclui Sinonímia canônica em mesmo conceito e no apoio", () => {
    const richField = {
      docs: 444,
      forms: [
        { form: "cursos intermissivos", layer: "nucleo", origin: "variant", docs: 44, inflection: true },
        { form: "ci", layer: "nucleo", origin: "expansion", docs: 324 },
        { form: "intermissivista", layer: "radical", docs: 949, sense: "same" },
      ],
      synonyms: [
        { form: "estágio pré-proéxis", docs: 2, origin: "sinonimia" },
        { form: "curso pré-ressomático", docs: 3, origin: "ia" },
      ],
      triage: {
        classes: {
          "cursos intermissivos": "mesmo" as const,
          ci: "mesmo" as const,
          "estágio pré-proéxis": "mesmo" as const,
          "curso pré-ressomático": "incerto" as const,
          intermissivista: "vizinho" as const,
        },
      },
    };
    const { words, inflections, off } = conceptWords("curso intermissivo", richField);
    expect(words.find((w) => w.form === "ci")?.origin).toBe("expansion");
    const groups = conceptGroups(words, off, richField.triage, inflections);
    expect(groups.mesmo.map((w) => w.form)).toEqual(["ci", "curso pré-ressomático", "estágio pré-proéxis"]);
    expect(groups.vizinho.map((w) => w.form)).toEqual(["intermissivista"]);
    expect(conceptAnswer("curso intermissivo", words, off)).toEqual({
      termo: "curso intermissivo",
      apoio: ["estágio pré-proéxis", "curso pré-ressomático"],
      familia: ["intermissivista"],
      fora: [],
    });
  });

  it("a expressão relacionada começa fora, com o motivo, e a pessoa pode incluí-la", () => {
    const synonyms = [{ form: "morte biológica", docs: 5, origin: "sinonimia" }, { form: "funeral", docs: 4, origin: "relacionada" }];
    const classes = { "morte biológica": "mesmo" as const, funeral: "relacionado" as const };
    const { words, inflections, off } = conceptWords("dessoma", { docs: 9, forms: [], synonyms, triage: { classes } });
    const groups = conceptGroups(words, off, { classes }, inflections);
    expect(groups.mesmo.map((w) => w.form)).toEqual(["morte biológica"]);
    expect(groups.fora).toEqual([{ w: expect.objectContaining({ form: "funeral" }), why: "expressão relacionada, não sinônimo: inclua se quiser" }]);
    expect(conceptAnswer("dessoma", words, off)).toMatchObject({ apoio: ["morte biológica"], fora: ["funeral"] });
    expect(conceptAnswer("dessoma", words, new Set()).apoio).toEqual(["morte biológica", "funeral"]);
    // sem a triagem, nada das seções foi confirmado
    expect([...conceptWords("dessoma", { docs: 9, forms: [], synonyms }).off].sort()).toEqual(["funeral", "morte biologica"]);
  });

  it("a forma que só tem a raiz em comum começa fora, com o motivo, e entra na família se a pessoa incluir", () => {
    const forms = [{ form: "dessomática", layer: "radical", docs: 249, sense: "same" }, { form: "ressoma", layer: "radical", docs: 374, sense: "same" }];
    const triage: Triage = { classes: { "dessomática": "vizinho", ressoma: "relacionado" }, otherBase: ["ressoma"] };
    const { words, inflections, off } = conceptWords("dessoma", { docs: 667, forms, synonyms: [], triage });
    const groups = conceptGroups(words, off, triage, inflections);
    expect(groups.vizinho.map((w) => w.form)).toEqual(["dessomática"]);
    expect(groups.fora).toEqual([{ w: expect.objectContaining({ form: "ressoma" }), why: "só a raiz em comum com o termo: inclua se quiser" }]);
    expect(conceptAnswer("dessoma", words, off)).toMatchObject({ familia: ["dessomática"], fora: ["ressoma"] });
    expect(conceptAnswer("dessoma", words, new Set()).familia).toEqual(["ressoma", "dessomática"]);
  });
});
