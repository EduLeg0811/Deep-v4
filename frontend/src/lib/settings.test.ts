import { beforeEach, describe, expect, it, vi } from "vitest";
import { AI_ROLES, allRoles, DEFAULT_BOT_SETTINGS, DEFAULT_SETTINGS, fitToOptions, loadSettings, migrateBotLimits, resetRoles } from "./settings";
import { DEFAULT_TABS } from "./tabs";
import type { Options } from "./types";
import { defaultAllSourceIds, NO_SOURCES } from "./config";
import { migrateSourceIds, RETIRED_NOTICE, takeSourcesNotice } from "./fontes";

// localStorage de mentira (os testes rodam no Node)
let store: Map<string, string>;
beforeEach(() => {
  store = new Map();
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, String(v)),
    removeItem: (k: string) => void store.delete(k),
  });
});

const saved = () => JSON.parse(store.get("dr.settings") ?? "null");

describe("ajustes guardados", () => {
  it("atualiza uma vez os limites padrão do BOT e preserva a seleção e os ajustes personalizados", () => {
    const old = { ...DEFAULT_BOT_SETTINGS, funnelVersion: undefined, sources: ["dac"],
      lexLimit: 80, semLimit: 80, candidateBudget: 120, resultLimit: 34 };
    const updated = migrateBotLimits(old);
    expect(updated).toMatchObject({ lexLimit: 120, semLimit: 120, candidateBudget: 200, resultLimit: 32, sources: ["dac"] });
    expect(migrateBotLimits({ ...old, resultLimit: 20 })).toMatchObject({ lexLimit: 80, resultLimit: 20 });
    expect(migrateBotLimits({ ...old, funnelVersion: updated.funnelVersion }).resultLimit).toBe(34);
    const v3 = { ...DEFAULT_BOT_SETTINGS, funnelVersion: 3, resultLimit: 80 };
    expect(migrateBotLimits(v3).resultLimit).toBe(32);
  });
  it("1.5.038: a porteira em Auto salva vira Variantes", () => {
    store.set("dr.settings", JSON.stringify({ porteiraMode: "auto" }));
    expect(loadSettings().porteiraMode).toBe("variantes");
    expect(saved().porteiraMode).toBe("variantes");
  });

  it("1.5.039: a aba em foco salva vira a única aba marcada; «todas» vira o padrão novo", () => {
    store.set("dr.settings", JSON.stringify({ focusTab: "neo" }));
    expect(loadSettings().tabs).toEqual(["neo"]);
    expect(saved().focusTab).toBeUndefined();
    store.set("dr.settings", JSON.stringify({ focusTab: "" }));
    expect(loadSettings().tabs).toEqual(DEFAULT_TABS);
  });

  it("1.6.003: os ids antigos de aba e o card Dossiê ganham os nomes de hoje", () => {
    store.set("dr.settings", JSON.stringify({ tabs: ["cosmo", "mapa"], cardsBlocos: ["dossie_blocos", "valores"] }));
    const s = loadSettings();
    expect(s.tabs).toEqual(["terminologia", "mapa"]);
    expect(s.cardsBlocos).toEqual(["sintese", "valores"]);
    store.set("dr.settings", JSON.stringify({ focusTab: "cosmo" }));
    expect(loadSettings().tabs).toEqual(["terminologia"]);
  });

  it("sem nada salvo: os padrões, e o formato fica na versão atual", () => {
    expect(loadSettings()).toEqual(DEFAULT_SETTINGS);
    expect(DEFAULT_SETTINGS.sources).toEqual(["ecwv", "lo-tab", "dac"]);
    expect(DEFAULT_SETTINGS.glossaryMode).toBe("canonical");
    expect(Number(store.get("dr.settings.v"))).toBeGreaterThanOrEqual(1);
    expect([...store.keys()].filter((k) => k.startsWith("dr.migr.") || k === "dr.defaults.rev")).toEqual([]);
  });

  it("formato anterior: os passos da versão rodam uma vez e preservam o que não tocam", () => {
    store.set("dr.typo", JSON.stringify({ fontScale: 1.2, lineHeight: 1.7 }));
    store.set("dr.settings", JSON.stringify({ aiCanon: 80, sources: ["dac"], lexicalPerSource: 25, compSplit: true,
      graphInReport: true, viewMode: "cards" }));
    const s = loadSettings() as unknown as Record<string, unknown>;
    expect(s.aiCanon).toBe(DEFAULT_SETTINGS.aiCanon);  // passo 1: as bases voltam ao padrão
    expect(s.viewMode).toBe(DEFAULT_SETTINGS.viewMode);
    expect(s.sources).toEqual(["dac"]);
    expect(s.lexicalPerSource).toBe(25);
    for (const k of ["compSplit", "graphInReport"]) expect(k in s).toBe(false);
    expect(JSON.parse(store.get("dr.typo")!)).toMatchObject({ fontScale: 1.2, lineHeight: 1.7 });
    store.set("dr.settings", JSON.stringify({ aiCanon: 80 }));
    expect(loadSettings().aiCanon).toBe(80);  // na versão atual, o valor salvo vale
  });

  it("as marcas antigas, todas presentes, contam como a versão 1 e saem", () => {
    for (const k of ["explain", "viewlines", "blocos16", "blocos_off", "defaults_20261205", "terra", "relacao", "bases",
      "hybrid", "cut2"]) store.set(`dr.migr.${k}`, "1");
    store.set("dr.defaults.rev", "2026-11-13");
    store.set("dr.settings", JSON.stringify({ aiCanon: 120, reasoningModel: "gpt-6.2-sol" }));
    const s = loadSettings();
    expect([s.aiCanon, s.reasoningModel]).toEqual([120, "gpt-6.2-sol"]);
    expect(store.get("dr.settings.v")).toBe("1");
    expect([...store.keys()].filter((k) => k.startsWith("dr.migr.") || k === "dr.defaults.rev")).toEqual([]);
  });

  it("marcas antigas pela metade: os passos rodam", () => {
    store.set("dr.migr.explain", "1");
    store.set("dr.settings", JSON.stringify({ aiCanon: 120 }));
    expect(loadSettings().aiCanon).toBe(DEFAULT_SETTINGS.aiCanon);
    expect(store.has("dr.migr.explain")).toBe(false);
  });

  it("já migrado: o valor salvo vale e nada é regravado", () => {
    loadSettings();
    store.set("dr.settings", JSON.stringify({ aiCanon: 120, sources: ["lo-tab"] }));
    const s = loadSettings();
    expect(s.aiCanon).toBe(120);
    expect(s.sources).toEqual(["lo-tab"]);
    expect(saved()).toEqual({ aiCanon: 120, sources: ["lo-tab"] });
  });

  it("fontes antigas: os IDs oficiais, uma vez, na Pesquisa, na Busca Corpus e no BOT", () => {
    store.set("dr.settings", JSON.stringify({ sources: ["ec_wv", "lo", "200teat", "proexis", "dac"], encMode: "wv" }));
    store.set("dr.corpusSettings", JSON.stringify({ sources: ["proj", "temas", "zefiro", "mini_arlindo", "700exp"] }));
    store.set("dr.botSettings", JSON.stringify({ sources: ["ec_wv", "lo", "hsp"], encMode: "wv", style: "analitico" }));
    const s = loadSettings() as unknown as Record<string, unknown>;
    expect(s.sources).toEqual(["ecwv", "lo-tab", "tea", "prox", "dac"]);
    expect("encMode" in s).toBe(false);
    expect(JSON.parse(store.get("dr.corpusSettings")!).sources).toEqual(["projeciologia", "tc", "zf", "mini-arlindo", "book-700-exp"]);
    expect(JSON.parse(store.get("dr.botSettings")!)).toEqual({ sources: ["ecwv", "lo-tab", "hsp"], style: "analitico" });
    expect(takeSourcesNotice()).toBeNull();
    // a migração não roda de novo: um ID antigo gravado depois fica como está (o servidor o recusa)
    store.set("dr.settings", JSON.stringify({ sources: ["lo"] }));
    expect(loadSettings().sources).toEqual(["lo"]);
  });

  it("Enciclopédia retirada: sai da seleção, com aviso uma vez; sem outra fonte, a seleção fica vazia", () => {
    store.set("dr.settings", JSON.stringify({ sources: ["ec", "dac"] }));
    store.set("dr.botSettings", JSON.stringify({ sources: ["ec_authors"] }));
    expect(loadSettings().sources).toEqual(["dac"]);
    expect(JSON.parse(store.get("dr.botSettings")!).sources).toEqual([NO_SOURCES]);
    expect(takeSourcesNotice()).toBe(RETIRED_NOTICE);
    expect(takeSourcesNotice()).toBeNull();
  });

  it("migrateSourceIds: troca, tira repetidos e separa as retiradas", () => {
    expect(migrateSourceIds(["lo", "lo-tab", "lo-intro", "ec", "tnp"])).toEqual({ ids: ["lo-tab", "lo-intro", "tnp"], retired: ["ec"] });
  });

  it("ajustes retirados do menu voltam ao padrão", () => {
    loadSettings();
    store.set("dr.settings", JSON.stringify({ glossaryVersion: "legacy", defFirst: true, citations: false, lexicalMinChars: 200,
      lexiconLayers: ["nucleo"], porteiraMatchModel: "gpt-6.2-sol", lexicalPerSource: 25 }));
    const s = loadSettings() as unknown as Record<string, unknown>;
    for (const k of ["glossaryVersion", "defFirst", "citations", "lexicalMinChars", "lexiconLayers"]) expect(k in s).toBe(false);
    expect("porteiraMatchModel" in s).toBe(false); // 1.6.006: os pares por papel viraram três níveis
    expect(s.lexicalPerSource).toBe(25);
    expect("defFirst" in saved()).toBe(false); // gravado sem ele: o antigo não volta
  });

  it("a busca digitada não sobrevive à recarga", () => {
    loadSettings();
    store.set("dr.settings", JSON.stringify({ lexicalQuery: "recin" }));
    expect(loadSettings().lexicalQuery).toBe("");
  });

  it("JSON inválido: os padrões", () => {
    store.set("dr.settings", "{quebrado");
    expect(loadSettings()).toEqual(DEFAULT_SETTINGS);
  });
});

describe("modelos e esforços", () => {
  const opts: Options = {
    defaults: { effort: "low", dossieEffort: "medium" }, models: ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol"],
    efforts: ["none", "low", "medium", "high"], sources: [],
    modelEfforts: { "gpt-6-luna": ["none", "low", "medium", "high"], "gpt-6.1-terra": ["none", "low", "medium", "high"],
      "gpt-6.2-sol": ["low", "medium", "high"] },
  };

  it("a Desambiguação passa ao terra uma vez, sobre o valor salvo", () => {
    store.set("dr.settings", JSON.stringify({ reasoningModel: "gpt-6.2-sol", dossieEffort: "high", lexicalPerSource: 25 }));
    const s = loadSettings();
    expect([s.reasoningModel, s.dossieEffort, s.lexicalPerSource]).toEqual(["gpt-6.1-terra", "medium", 25]);
    store.set("dr.settings", JSON.stringify({ reasoningModel: "gpt-6.2-sol" }));
    expect(loadSettings().reasoningModel).toBe("gpt-6.2-sol"); // depois disso, a escolha do usuário vale
    store.set("dr.settings", JSON.stringify({ model: "gpt-6-luna", reasoningModel: "" }));
    expect(loadSettings().reasoningModel).toBe("gpt-6-luna"); // «o mesmo» salvo: gravado como o modelo das seções
  });

  it("o sol não aceita none: o esforço volta ao padrão ou a medium", () => {
    const s = fitToOptions({ ...DEFAULT_SETTINGS, model: "gpt-6.2-sol", effort: "none", interModel: "gpt-6.2-sol", interEffort: "none" }, opts);
    expect([s.effort, s.interEffort]).toEqual(["low", "medium"]);
  });

  it("«o mesmo» vira o modelo das seções; modelo que sumiu volta ao padrão; o esforço segue o modelo", () => {
    const s = fitToOptions({ ...DEFAULT_SETTINGS, model: "gpt-6-luna", reasoningModel: "", interModel: "gpt-5", dossieEffort: "none" }, opts);
    // «o mesmo» (raciocínio vazio) das versões antigas vira o modelo das seções, não o padrão terra
    expect([s.reasoningModel, s.interModel]).toEqual(["gpt-6-luna", DEFAULT_SETTINGS.interModel]);
    expect(AI_ROLES.map((r) => r.id)).toEqual(["rapido", "raciocinio", "web"]);
    expect(fitToOptions({ ...DEFAULT_SETTINGS, effort: "none" }, opts).effort).toBe("none"); // luna aceita none
  });

  it("os botões do bloco: tudo em luna/baixo e de volta aos padrões indicados", () => {
    const cheap = allRoles({ ...DEFAULT_SETTINGS }, opts, "gpt-6-luna", "low");
    for (const r of AI_ROLES) expect([cheap[r.model], cheap[r.effort]]).toEqual(["gpt-6-luna", "low"]);
    const back = resetRoles(cheap, opts);
    for (const r of AI_ROLES) {
      expect(back[r.model]).toBe(DEFAULT_SETTINGS[r.model]);
      expect(back[r.effort]).toBe(opts.defaults[r.effort] ?? DEFAULT_SETTINGS[r.effort]);
    }
    expect(cheap.lexicalPerSource).toBe(DEFAULT_SETTINGS.lexicalPerSource); // só os modelos e esforços mudam
    expect(DEFAULT_SETTINGS.interdisciplinar).toBe(false);  // 1.6.000: desligadas no padrão
    expect(DEFAULT_SETTINGS.familyMax).toBe(12);
    loadSettings();
    store.set("dr.settings", JSON.stringify({ aiPool: 10, aiCanonCut: 0, familyMax: 99 }));
    const clamped = loadSettings();
    expect([clamped.aiPool, clamped.aiCanonCut, clamped.familyMax]).toEqual([50, 1, 40]);
    expect(DEFAULT_SETTINGS.interModel).toBe("gpt-6.1-terra");
    expect(DEFAULT_SETTINGS.interEffort).toBe("medium");
    expect(DEFAULT_SETTINGS.interWebSearch).toBe(true);
    expect(AI_ROLES.some((r) => r.id === "web")).toBe(true);
    expect(DEFAULT_SETTINGS.aiCanonCut).toBe(2);
    // formato anterior: o corte 3 salvo volta ao padrão 2; depois, o valor salvo fica
    store.set("dr.settings.v", "0");
    store.set("dr.settings", JSON.stringify({ aiCanonCut: 3 }));
    expect(loadSettings().aiCanonCut).toBe(2);
    store.set("dr.settings", JSON.stringify({ aiCanonCut: 4 }));
    expect(loadSettings().aiCanonCut).toBe(4);
  });
});

describe("botão Todas das fontes", () => {
  it("marca a introdução do Léxico e as duas fontes da Enciclopédia, com as exclusões habituais", () => {
    const fontes = ["lo-tab", "lo-intro", "zf", "proj1986", "ecwv", "ec-all"].map((indexId) => ({ indexId, label: indexId }));
    expect(defaultAllSourceIds(fontes)).toEqual(["lo-tab", "lo-intro", "ecwv", "ec-all"]);
  });
});
