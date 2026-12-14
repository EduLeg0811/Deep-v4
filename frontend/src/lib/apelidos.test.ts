import { describe, expect, it } from "vitest";
import { sourceNickname } from "./apelidos";

describe("sourceNickname", () => {
  it("dá o apelido das fontes do catálogo oficial, pelo indexId", () => {
    expect(sourceNickname("ecwv")).toBe("EC-WV");
    expect(sourceNickname("lo-tab")).toBe("LO-tab");
    expect(sourceNickname("entrevistas-zefiro")).toBe("Transcr-Zefiro");
    expect(sourceNickname("omnia-waldo-vieira")).toBe("Catalogo-WV");
    expect(sourceNickname("verbetografos")).toBe("Autores-bio");
    expect(sourceNickname("TNP")).toBe("Tnp");
  });

  it("dá aos IDs das pesquisas salvas o apelido da fonte que os substituiu", () => {
    expect(sourceNickname("lo")).toBe("LO");
    expect(sourceNickname("proexis")).toBe("Proexis");
    expect(sourceNickname("ec_wv")).toBe("EC-WV");
  });

  it("sem apelido, usa o rótulo dado ou o próprio ID", () => {
    expect(sourceNickname("obra-nova", "Obra Nova")).toBe("Obra Nova");
    expect(sourceNickname("obra-nova")).toBe("obra-nova");
  });
});
