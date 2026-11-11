"""Formas que o vocabulário do MainServer colou: o hífen («paradireitoparadever») e os parênteses
(«paradireitologoa») voltam na grafia; as palavras de fato unidas, não."""
from app.thesaurus import hyphen

KNOWN = frozenset({"paradireito", "paradever", "assedio", "extrafisico", "tenepes", "paradireitologo", "comeco"})
COUNTS = {"paradireitoparadever": 2, "paradireito paradever": 2,
          "assedioextrafisico": 18, "assedio extrafisico": 11,  # escrito junto no corpus: fica
          "tenepessografia": 2}


def test_decide_hifen():
    fix = hyphen._decide(["paradireitoparadever", "assedioextrafisico", "tenepessografia"], KNOWN,
                         lambda forms: {f: COUNTS.get(f, 0) for f in forms})
    assert fix == {"paradireitoparadever": "paradireito-paradever"}


def test_juncao_de_tres_palavras():
    known = frozenset({"reurbex", "ofiex", "transmigrex", "reurbin"})
    counts = {"reurbexofiextransmigrex": 1, "reurbex ofiex transmigrex": 1, "reurbexreurbin": 3, "reurbex reurbin": 5}
    fix = hyphen._decide(["reurbexofiextransmigrex", "reurbexreurbin"], known,
                         lambda forms: {f: counts.get(f, 0) for f in forms})
    assert fix == {"reurbexofiextransmigrex": "reurbex-ofiex-transmigrex", "reurbexreurbin": "reurbex-reurbin"}


def test_genero_conferido_no_texto(monkeypatch):
    from app import mainserver as ms

    texts = {"paradireitologoa": "O *paradireitólogo(a)* atua com cosmoética.",
             "comecoa": "No começo a consciência hesita."}  # «começo a»: não é marca de gênero
    monkeypatch.setattr(ms, "occurrences_forms",
                        lambda term, variants, page_size=100, **k: {"results": [{"text": texts[term]}]})
    assert hyphen._gender(["paradireitologoa", "comecoa"], KNOWN) == {"paradireitologoa": "paradireitologo(a)"}


def test_apply_e_mapa(monkeypatch):
    tab = {"paradireitoparadever": {"form": "paradireito-paradever", "display": "paradireito-paradever"},
           "conscincobaia": {"form": "conscin-cobaia", "display": "conscin-cobaia"},
           "conscin-lider": {"display": "conscin-líder"},
           "paradireitologoa": {"display": "paradireitólogo(a)"}}
    monkeypatch.setattr(hyphen, "table", lambda th: tab)
    forms = [{"form": "paradireitoparadever"}, {"form": "paradireitologoa"}, {"form": "tenepessografia"}]
    hyphen.apply(forms, object())
    assert forms[0] == {"form": "paradireito-paradever", "glued": "paradireitoparadever"}
    assert forms[1] == {"form": "paradireitologoa", "display": "paradireitólogo(a)"}  # busca segue com a colada
    assert forms[2] == {"form": "tenepessografia"}
    result = {"lexical": {"field": {"forms": ["conscin-lider", "paradireitologoa", "proexis"]},
                          "termCounts": {"paradireitologoa": 3}}}
    assert hyphen.display_map(result, object()) == {"conscin-lider": "conscin-líder",
                                                    "paradireitologoa": "paradireitólogo(a)"}
