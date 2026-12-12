"""Thesaurus no funil: parágrafos das variantes do termo entram como candidatos, sem aparecer na aba léxica."""
from app.thesaurus import service as th_service

from .test_pipeline_offline import FakeMS, _row, _run

LOOKUP = {"available": True, "found": True, "groups": [
    {"kind": "variant", "forms": [{"form": "proexologia", "docs": 5}, {"form": "proexis2", "docs": 3}]},
    {"kind": "compound", "forms": [{"form": "proexologista", "docs": 9}]},  # composta: fica de fora
]}


class FormsMS(FakeMS):
    def __init__(self):
        super().__init__()
        self.queries: list[str] = []

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        self.queries.append(term)
        if term == "proexologia" and sid != "ec":  # parágrafos novos (linhas 11–12) e um repetido (linha 1)
            return {"totalFound": 3, "results": [_row(sid, i, term) for i in (1, 11, 12)]}
        return super().occurrences(term, sid, size, ordering)


def _install_lookup(monkeypatch):
    orig = FakeMS.install

    def install(self, mp):
        orig(self, mp)
        mp.setattr(th_service, "lookup", lambda *a, **k: LOOKUP)
    monkeypatch.setattr(FakeMS, "install", install)


def test_variantes_entram_no_funil(tmp_path, monkeypatch):
    _install_lookup(monkeypatch)
    fake = FormsMS()
    job = _run(tmp_path, monkeypatch, fake)
    assert job.status == "done", job.error
    lex = job.result["lexical"]
    assert lex["funnelForms"] == ["proexologia"]  # a composta e a forma com dígito ficam de fora
    assert lex["funnelExtra"] == 4  # 2 parágrafos novos em cada uma das 2 obras; o repetido sai
    shown = {it["row"] for s in lex["sources"] for it in s["items"] + s["more"]}
    assert not shown & {11, 12}  # a aba Busca léxica segue só com o termo
    assert job.result["reading"]["candidates"] == 6 + 4
    assert job.result["reading"]["thesaurusExtra"] == 4


def test_canonica_guarda_a_forma_que_trouxe_cada_trecho(tmp_path, monkeypatch):
    _install_lookup(monkeypatch)
    job = _run(tmp_path, monkeypatch, FormsMS())
    assert job.status == "done", job.error
    canon = job.result["canon"]
    base = {x["id"]: x for x in canon["items"]}
    forms = [base[r["ref"]].get("form") if r["status"] == "base" else r.get("form") for r in canon["rated"]]
    assert set(forms) >= {"Proéxis", "proexologia"}  # o termo pesquisado e a variante do núcleo


def test_family_layer_follows_porteira(monkeypatch):
    """1.4.149: com a Família que a porteira mostrou, a camada Família do funil é ela (até FAMILY_MAX, sem o termo nem
    repetidas), inclusive os verbetes da mesma raiz; sem ela, o Thesaurus, como antes."""
    from types import SimpleNamespace
    from app import run_lexical

    def _run(**kw):  # o termo simples: o filtro da locução não age
        return SimpleNamespace(**kw, unit_filter=lambda forms, layer="": forms)
    from app.run_common import FAMILY_MAX
    cls = next(v for k, v in vars(run_lexical).items() if isinstance(v, type) and hasattr(v, "layer_forms"))
    monkeypatch.setattr(run_lexical, "thesaurus_funnel_forms", lambda term, ids, kinds, n: ["do-thesaurus"])
    shown = ["Anticosmoética", "cosmoética", "anticosmoética", *[f"forma{i}" for i in range(20)]]
    me = _run(st={"familyForms": shown}, term="cosmoética")
    got = cls.layer_forms(me, "familia", [])
    assert got[0] == "Anticosmoética" and len(got) == FAMILY_MAX and "cosmoética" not in got
    assert cls.layer_forms(me, "vizinhanca", []) == ["do-thesaurus"]
    assert cls.layer_forms(_run(st={}, term="x"), "familia", []) == ["do-thesaurus"]
    # as marcadas (núcleo) saem antes do teto: o apoio continua com FAMILY_MAX formas
    got = cls.layer_forms(me, "familia", [], {"anticosmoetica", "forma0"})
    assert "Anticosmoética" not in got and "forma0" not in got and len(got) == FAMILY_MAX
    # com familyMax personalizado nos Ajustes, o funil respeita o novo teto (com e sem Porteira)
    assert len(cls.layer_forms(_run(st={"familyForms": shown, "familyMax": 5}, term="cosmoética"), "familia", [])) == 5
    assert len(cls.layer_forms(_run(st={"familyForms": shown, "familyMax": 18}, term="cosmoética"), "familia", [])) == 18
    seen_limits: list[tuple[str, int]] = []
    monkeypatch.setattr(run_lexical, "thesaurus_funnel_forms", lambda term, ids, kinds, n: seen_limits.append((term, n)) or [f"f{i}" for i in range(n)])
    assert len(cls.layer_forms(_run(st={"familyMax": 20}, term="x"), "familia", [])) == 20
    assert seen_limits[-1] == ("x", 20)
    cls.layer_forms(_run(st={"familyMax": 20}, term="x"), "vizinhanca", [])
    assert seen_limits[-1] == ("x", 6)  # vizinhanca segue LAYER_FORMS = 6
