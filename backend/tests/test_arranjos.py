"""Cards como receitas e arranjos (ADR 0004, fase 5): a declaração, a síntese (só com as citações dos blocos do card)
e as seções do Caderno, sem rede."""
import threading

from fastapi.testclient import TestClient

from app import arranjos, bloco
from app import mainserver as ms
from app.catalogo import POR_ID
from app.main import app
from app.report_docx import catalog, default_plan


def _it(titulo, texto, cit, rotulo=""):
    return {"titulo": titulo, "texto": texto, "tipo": "descricao", "citacoes": cit, "rotulo": rotulo, "origem": "novo"}


BLOCOS = {
    "definologia": {"itens": [_it("Natureza", "é memória integral [T1]", ["T1"])], "sintese": "o que é [T4]"},
    "caracterologia": {"itens": [_it("Permanência", "não se perde [T2]", ["T2"])]},
    "relacoes": {"itens": []},
    "atributologia": {"itens": [_it("Lucidez", "exige lucidez [T3]", ["T3"], "exige")]},
}


def test_declaracao_cobre_so_blocos_do_catalogo_e_a_rota_a_serve():
    for c in arranjos.CARDS:
        assert all(b in POR_ID or b in bloco.EXTRA for b in c.blocos), c.id
    for a in arranjos.ARRANJOS:
        if a.tipo != "megacons":
            assert all(c in arranjos.POR_CARD for c in a.cards), a.id
    data = TestClient(app).get("/api/arranjos").json()
    assert data["cards"][0]["id"] == "dossie_blocos" and data["blocos"]["relacoes"]["nome"]


def test_sintese_so_cita_os_T_dos_blocos_do_card(monkeypatch):
    seen = {}

    def llm(system, user, **kw):
        seen["user"] = user
        return "É memória integral [T1, T9]. Persiste [T2]. Lúcida [T3]. Nuclear [T4]."

    monkeypatch.setattr(ms, "llm", llm)
    out = arranjos.sintese("holomemória", BLOCOS, arranjos.POR_CARD["dossie_blocos"], {"llmCache": False})
    assert out["citacoes"] == ["T1", "T2", "T4"]  # T9 não existe; T3 é da Atributologia, fora do card
    assert "T9" not in out["texto"] and "T3" not in out["texto"] and out["removidas"] == 2
    assert "Definição nuclear: o que é [T4]" in seen["user"] and "Relações" not in seen["user"]  # bloco vazio sai


def test_sintese_sem_itens_nao_chama_o_llm(monkeypatch):
    monkeypatch.setattr(ms, "llm", lambda *a, **k: (_ for _ in ()).throw(AssertionError("chamou")))
    assert arranjos.sintese("t", {}, arranjos.POR_CARD["dossie_blocos"], {}) is None


def test_sintetizar_grava_por_conceito_so_com_o_ajuste(monkeypatch):
    monkeypatch.setattr(ms, "llm", lambda *a, **k: "Síntese [T1].")

    class Run:
        st = {"blocosNovos": True}
        r = {"blocos": {"holomemória": BLOCOS}}
        feed_lock = threading.Lock()
        pool = ms.ContextPool(2)

    arranjos.sintetizar(Run)
    assert Run.r["sinteses"]["holomemória"]["dossie_blocos"]["texto"] == "Síntese [T1]."
    Run.st, Run.r = {}, {"blocos": {"x": BLOCOS}}
    arranjos.sintetizar(Run)
    assert "sinteses" not in Run.r
    Run.pool.shutdown()


def test_markdown_do_card_e_secoes_opcionais_no_caderno():
    md = arranjos.markdown(arranjos.POR_CARD["consciencia"], BLOCOS)
    assert md == "### Atributologia\n\n- **Lucidez** (exige): exige lucidez [T3]"
    md = arranjos.markdown(arranjos.POR_CARD["dossie_blocos"], BLOCOS, {"texto": "Síntese [T1]."})
    assert md.startswith("Síntese [T1].") and "o que é [T4]" not in md and "Relações" not in md
    snap = {"term": "holomemória", "result": {"blocos": {"holomemória": BLOCOS}}}
    items = catalog(snap)
    ids = [c["id"] for c in items if c["tab"] == "blocos"]
    assert ids == ["bl:dossie_blocos@holomemória", "bl:consciencia@holomemória"]
    assert not set(ids) & set(default_plan(items))  # o caderno padrão não muda


# -- fase 6 --------------------------------------------------------------------------------------------------------
def test_planejador_parte_das_abas_e_poe_o_nucleo_primeiro():
    from app import planejador

    assert planejador.plano({})["cards"] == ["dossie_blocos"]  # sem a aba: só o núcleo
    full = planejador.plano({"tabs": ["blocos"]})
    assert "remissiologia" in full["cards"] and "verbetes_afins" not in full["blocos"]  # apoio: sem produção
    assert planejador.plano({"cardsBlocos": ["valores", "x"]})["blocos"] == [
        "terapeuticologia", "cosmoeticologia", "interassistenciologia"]
    assert planejador.lotes(["efeitologia", "exemplologia", "definologia"]) == [
        ("nucleo", ("definologia",)), ("dinamica", ("efeitologia",)), ("casos", ("exemplologia",))]


def test_gerar_sob_demanda_funde_o_bloco_e_refaz_a_sintese(monkeypatch):
    import json as _json

    import pytest

    users = []

    def llm(system, user, **kw):
        users.append(user)
        if "response_schema" in kw:
            return _json.dumps({b: {"itens": [{"titulo": "Novo", "texto": "diz [T2]", "tipo": "descricao", "rotulo": ""}],
                                    "sintese": ""} for b in kw["response_schema"]["required"]})
        return "Síntese nova [T2]."

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(ms, "decide", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sem Decisions")))
    monkeypatch.setattr(ms, "embed", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sem vetores")))
    data = {"term": "t", "settings": {}, "result": {
        "citations": [{"id": "T2", "text": "texto dois"}],
        "canon": {"items": [{"id": "T3", "text": "texto três, da canônica e nunca citado"}]},
        "sombra": {"ficha": {"t": {"trechos": [{"T": "T2", "rel": 3.5, "nota": 5, "blocos": ["caracterologia"]},
                                               {"T": "T3", "rel": 3.0, "nota": 4, "blocos": ["caracterologia"]}]}}},
        "blocos": {"t": {"caracterologia": {"bloco": "caracterologia", "nome": "C", "itens": [
            {"titulo": "Do card", "texto": "x [T9]", "tipo": "descricao", "citacoes": ["T9"], "origem": "descritores"},
            {"titulo": "Velho", "texto": "y [T2]", "tipo": "descricao", "citacoes": ["T2"], "origem": "novo"}],
            "base": [], "fraca": False, "origens": ["descritores", "novo"], "meta": {"vazio": "não pertinente"}}}}}}
    reg = arranjos.gerar(data, "t", ["caracterologia"])
    assert "nunca citado" in users[0]  # os textos vêm da canônica, não só das citações
    b = data["result"]["blocos"]["t"]["caracterologia"]
    assert [i["titulo"] for i in b["itens"]] == ["Do card", "Novo"] and "vazio" not in b["meta"]
    assert data["result"]["sinteses"]["t"]["dossie_blocos"]["texto"] == "Síntese nova [T2]."
    assert reg["sintesesRefeitas"] == ["dossie_blocos"] and data["result"]["blocosNovos"]["t"]["sobDemanda"]
    with pytest.raises(arranjos.SemFicha):
        arranjos.gerar({"result": {}}, "t", ["caracterologia"])


# -- fase 8 --------------------------------------------------------------------------------------------------------
def test_com_a_aba_os_blocos_substituem_os_cards_de_hoje():
    from app import cards
    from app.main import ResearchRequest

    on = {"tabs": ["aprof", "neo", "sist", "blocos"]}
    off = {"tabs": ["aprof", "neo", "sist"], "blocosNovos": True}
    for key in ("descritores", "analogias_atributos", "casuistica", "sistematizacao"):
        assert not cards.enabled(key, on) and cards.enabled(key, off), key
    assert cards.enabled("sinonimologia", on)  # a Sinonimologia segue (bloco em Markdown)
    for key in ("desambiguacao", "analogias_antagonicos", "autopesquisa"):  # sem base na ficha: seguem com o card
        assert cards.enabled(key, on), key
    assert ResearchRequest(term="x", tabs=["blocos"]).tabs == ["blocos"]
    lotaveis = bloco.LOTE_IDS | bloco.LOTE_CARDS_IDS
    assert set(POR_ID) - lotaveis == {"desambiguacao", "antonimologia", "autopesquisa"}  # os outros têm lote


def test_com_a_aba_os_blocos_entram_no_caderno_padrao():
    snap = {"term": "h", "settings": {"tabs": ["blocos"]}, "result": {"blocos": {"h": BLOCOS}}}
    items = catalog(snap)
    assert "bl:dossie_blocos@h" in default_plan(items)
