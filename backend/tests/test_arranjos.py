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
    assert data["cards"][0]["id"] == "sintese" and data["blocos"]["relacoes"]["nome"]


def test_sintese_so_cita_os_T_dos_blocos_do_card(monkeypatch):
    seen = {}

    def llm(system, user, **kw):
        seen["user"] = user
        return "É memória integral [T1, T9]. Persiste [T2]. Lúcida [T3]. Nuclear [T4]."

    monkeypatch.setattr(ms, "llm", llm)
    out = arranjos.sintese("holomemória", BLOCOS, arranjos.POR_CARD["sintese"], {"llmCache": False})
    assert out["citacoes"] == ["T1", "T2", "T4"]  # T9 não existe; T3 é da Atributologia, fora do card
    assert "T9" not in out["texto"] and "T3" not in out["texto"] and out["removidas"] == 2
    assert "Definição nuclear: o que é [T4]" in seen["user"] and "Relações" not in seen["user"]  # bloco vazio sai


def test_sintese_sem_itens_nao_chama_o_llm(monkeypatch):
    monkeypatch.setattr(ms, "llm", lambda *a, **k: (_ for _ in ()).throw(AssertionError("chamou")))
    assert arranjos.sintese("t", {}, arranjos.POR_CARD["sintese"], {}) is None


def test_sintetizar_grava_por_conceito(monkeypatch):
    monkeypatch.setattr(ms, "llm", lambda *a, **k: "Síntese [T1].")

    class Run:
        st = {"blocosNovos": True}
        r = {"blocos": {"holomemória": BLOCOS}}
        feed_lock = threading.Lock()
        pool = ms.ContextPool(2)

    arranjos.sintetizar(Run)
    assert Run.r["sinteses"]["holomemória"]["sintese"]["texto"] == "Síntese [T1]."
    Run.pool.shutdown()


def test_markdown_do_card_e_secoes_opcionais_no_caderno():
    md = arranjos.markdown(arranjos.POR_CARD["consciencia"], BLOCOS)
    assert md == "### Atributologia\n\n- **Lucidez** (exige): exige lucidez [T3]"
    md = arranjos.markdown(arranjos.POR_CARD["sintese"], BLOCOS, {"texto": "Síntese [T1]."})
    assert md.startswith("Síntese [T1].") and "o que é [T4]" not in md and "Relações" not in md
    snap = {"term": "holomemória", "result": {"blocos": {"holomemória": BLOCOS}}}
    items = catalog(snap)
    ids = [c["id"] for c in items if c["tab"] == "blocos"]
    assert ids == ["bl:sintese@holomemória", "bl:consciencia@holomemória"]
    assert set(ids) <= set(default_plan(items))  # 1.6.000: a Compreensão (os blocos) entra no caderno padrão


# -- fase 6 --------------------------------------------------------------------------------------------------------
def test_planejador_parte_das_abas_e_poe_o_nucleo_primeiro():
    from app import planejador

    full = planejador.plano({})  # 1.6.000: todos os cards, sem depender de aba
    assert full["cards"][0] == "sintese" and len(full["cards"]) == len(arranjos.CARDS)
    assert "remissiologia" in full["cards"] and "verbetes_afins" not in full["blocos"]  # apoio: sem produção
    assert planejador.plano({"cardsBlocos": ["valores", "x"]})["blocos"] == [  # o Dossiê (núcleo) sempre
        "definologia", "caracterologia", "relacoes", "terapeuticologia", "cosmoeticologia", "interassistenciologia"]
    assert planejador.lotes(["efeitologia", "exemplologia", "definologia", "antonimologia"]) == [
        ("nucleo", ("definologia",)), ("dinamica", ("efeitologia",)), ("casos", ("exemplologia",)),
        ("limites", ("antonimologia",))]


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
    def decide(inp, questions, **kwargs):
        return [{"name": q["name"], "probabilities": [{"value": "integral", "probability": .95}]}
                for q in questions if q["name"].startswith("s")]

    monkeypatch.setattr(ms, "decide", decide)
    monkeypatch.setattr(ms, "embed", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sem vetores")))
    data = {"term": "t", "settings": {}, "result": {
        "citations": [{"id": "T2", "text": "texto dois"}],
        "canon": {"items": [{"id": "T3", "text": "texto três, da canônica e nunca citado"}]},
        "ficha": {"conceitos": {"t": {"trechos": [{"T": "T2", "rel": 3.5, "nota": 5, "blocos": ["caracterologia"]},
                                               {"T": "T3", "rel": 3.0, "nota": 4, "blocos": ["caracterologia"]}]}}},
        "blocos": {"t": {"caracterologia": {"bloco": "caracterologia", "nome": "C", "itens": [
            {"titulo": "Do card", "texto": "x [T9]", "tipo": "descricao", "citacoes": ["T9"], "origem": "descritores"},
            {"titulo": "Velho", "texto": "y [T2]", "tipo": "descricao", "citacoes": ["T2"], "origem": "novo"}],
            "base": [], "fraca": False, "origens": ["descritores", "novo"], "meta": {"vazio": "não pertinente"}}}}}}
    reg = arranjos.gerar(data, "t", ["caracterologia"])
    assert "nunca citado" in users[0]  # os textos vêm da canônica, não só das citações
    b = data["result"]["blocos"]["t"]["caracterologia"]
    assert [i["titulo"] for i in b["itens"]] == ["Do card", "Novo"] and "vazio" not in b["meta"]
    assert data["result"]["sinteses"]["t"]["sintese"]["texto"] == "Síntese nova [T2]."
    assert reg["sintesesRefeitas"] == ["sintese"] and data["result"]["blocosProducao"]["t"]["sobDemanda"]
    with pytest.raises(arranjos.SemFicha):
        arranjos.gerar({"result": {}}, "t", ["caracterologia"])


# -- fase 8 --------------------------------------------------------------------------------------------------------


def test_com_a_aba_os_blocos_entram_no_caderno_padrao():
    snap = {"term": "h", "settings": {"tabs": ["blocos"]}, "result": {"blocos": {"h": BLOCOS}}}
    items = catalog(snap)
    assert "bl:sintese@h" in default_plan(items)


def test_cards_dos_blocos_escolhidos_nos_ajustes():
    from app import bloco, planejador

    st = {"cardsBlocos": ["valores"]}
    assert planejador.cards_do_plano(st) == ["sintese", "valores"]  # o Dossiê sempre: é a lente dos outros
    assert planejador.cards_do_plano({}) == list(arranjos.POR_ARRANJO["compreensao_blocos"].cards)  # vazio = todos
    # os relacionais têm lote e a base da triagem temática
    assert set(bloco.RELACIONAIS) <= bloco.LOTE_IDS


def test_blocos_relacionais_leem_as_notas_da_ficha():
    """1.6.003: a base dos relacionais sai das notas deles na 1ª etapa da ficha (0–4), sem uma segunda leitura."""
    from app import bloco

    rows = [{"T": "T1", "rel": 3, "relac": {"desambiguacao": 4}}, {"T": "T2", "rel": 2, "relac": {"desambiguacao": 3}},
            {"T": "T3", "rel": 3, "relac": {"desambiguacao": 1}}, {"T": "T4", "rel": 0, "relac": {"desambiguacao": 4}},
            {"T": None, "rel": 4, "relac": {"desambiguacao": 4}}, {"T": "T5", "rel": 4, "relac": {"antonimologia": 2}}]
    got = bloco.bases_relacionais(rows)
    assert got["desambiguacao"] == ["T1", "T2"]  # sem a nota baixa, sem o que não fala do conceito, sem o sem [T#]
    assert got["antonimologia"] == ["T5"]  # a base fraca completa o mínimo com a nota ≥ 2
    assert bloco.bases_relacionais([{"T": "T1", "rel": 3}]) == {}


def test_conferencia_dos_blocos_desligada(monkeypatch):
    from app import conferencia

    class _R:
        st = {"tabs": ["blocos"], "blocosConferencia": False}
        r = {"blocos": {"t": {}}}

    monkeypatch.setattr(conferencia, "textos", lambda run: (_ for _ in ()).throw(AssertionError("rodou")))
    conferencia.rodar(_R())


def test_gerar_sob_demanda_acrescenta_os_trechos_citados_so_pelos_blocos_novos():
    """1.6.013: o «Gerar» redige fora do banco; os trechos da canônica que só ele cita entram em result.citations."""
    res = {"term": "x", "canon": {"items": [{"id": "T1", "text": "a"}, {"id": "T2", "text": "b"}, {"id": "T3", "text": "c"}]},
           "citations": [{"id": "T1", "text": "a"}],
           "blocos": {"x": {"atributologia": {"itens": [{"texto": "exige [T1, T2]", "citacoes": ["T1", "T2"]}]}}},
           "sinteses": {"x": {"consciencia": {"texto": "card [T3]"}}}}
    assert [c["id"] for c in arranjos.citacoes_novas(res, "x")] == ["T2", "T3"]


def test_nenhum_desliga_os_blocos_menos_na_relacao():
    from app import planejador

    """1.6.014: Ajustes › Compreensão · Nenhum. Na relação «A e B», a Síntese de cada conceito segue (o núcleo dela)."""
    assert planejador.plano({"cardsBlocos": ["nenhum"]}) == {"cards": [], "blocos": []}
    rel = planejador.plano({"cardsBlocos": ["nenhum"], "multiMode": "relation"})
    assert rel["cards"] == ["sintese"] and "definologia" in rel["blocos"]


def test_sem_blocos_nao_roda_a_ficha_e_libera_quem_espera_o_nucleo():
    from types import SimpleNamespace

    from app import blocos_run

    class Pool:
        def submit(self, fn):
            raise AssertionError("a ficha não deveria rodar")

    run = SimpleNamespace(pool=Pool(), st={"cardsBlocos": ["nenhum"]}, term="x", sense_text=lambda: "s")
    blocos_run.start(run, "x", [], [])
    assert blocos_run.nucleo(run, "x", timeout=0.01) is None and not run.__dict__.get("blocos_futures")
