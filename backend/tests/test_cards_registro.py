"""O registro dos cards (app/cards.py; ADR 0002, lote 1): todo card que aparece na tela está nele, com um contrato
coerente, e os cards que o backend produz passam pelo executor."""
import re
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import blocks, cards
from app.prompts import MODULE_ORDER

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def test_todo_card_tem_contrato_coerente():
    for c in cards.CARDS.values():
        assert c.categoria in cards.CATEGORIAS, c
        assert c.le in cards.LEITURAS, c
        assert c.selecao in cards.SELECOES, c
        assert set(c.conferencias) <= set(cards.CONFERENCIAS), c
        if c.selecao != "nenhuma":  # só o card de conteúdo escolhe uma base temática
            assert c.categoria == "conteudo", c
        if c.categoria == "conteudo":  # redige a partir das bases e confere as citações (Termos Associados: lista)
            assert c.le in ("tematica", "canonica"), c
        if c.categoria == "lingua":  # nunca lê trechos para redigir
            assert c.le in ("palavra", "contagens"), c
        assert c.minimo <= c.maximo or c.maximo == 0, c


def test_as_secoes_e_os_blocos_estao_no_registro_com_a_mesma_leitura():
    reads = {"word": "palavra", "thematic": "tematica", "base": "tematica", "corpus": "canonica"}
    for key in MODULE_ORDER:
        assert key in cards.CARDS, key
    for key, spec in blocks.CARDS.items():
        assert cards.CARDS[key].le == reads[spec["reads"]], key
    for key, b in blocks.BLOCKS.items():
        assert (cards.CARDS[key].minimo, cards.CARDS[key].maximo) == (b["min"], b["max"]), key


def test_as_secoes_que_a_tela_distribui_estao_no_registro():
    src = (FRONT / "components" / "results" / "modules.tsx").read_text(encoding="utf-8")
    for name in ("APROF_MODULES", "INTER_MODULES"):
        keys = re.findall(r'"(\w+)"', re.search(name + r"\s*=\s*\[([^\]]*)\]", src).group(1))
        assert keys and set(keys) <= set(cards.CARDS), (name, set(keys) - set(cards.CARDS))


def test_as_abas_da_tela_tem_cards_no_registro():
    src = (FRONT / "components" / "Results.tsx").read_text(encoding="utf-8")
    tabs = set(re.findall(r'\{tab === "(\w+)" &&', src)) - {"relatorio", "caderno", "blocos"}  # documentos; os blocos: app/arranjos.py
    assert tabs and tabs <= {c.aba for c in cards.CARDS.values()}, tabs - {c.aba for c in cards.CARDS.values()}


def test_ajuste_liga_e_desliga():
    assert cards.enabled("grafo", {"graphPrefetch": True})
    assert not cards.enabled("grafo", {"graphPrefetch": False})
    assert not cards.enabled("vitrine_verbetes", {"showcaseTotal": 0})
    assert cards.enabled("etimologia", {})


def _run():
    return SimpleNamespace(feed_lock=threading.Lock(), r={})


def test_executor_registra_cada_card_do_produtor():
    run = _run()
    assert cards.execute(run, "neologia", lambda: 7, part="recin") == 7
    neo = {k for k in run.r["cardRuns"] if k.startswith("recin::neo_")}
    assert len(neo) == 7 and all(run.r["cardRuns"][k]["status"] == "done" for k in neo)


def test_executor_registra_o_erro_e_o_devolve():
    run = _run()
    with pytest.raises(ValueError):
        cards.execute(run, "grafo", lambda: (_ for _ in ()).throw(ValueError("sem obras")))
    assert run.r["cardRuns"]["grafo"]["status"] == "error" and "sem obras" in run.r["cardRuns"]["grafo"]["error"]
    with pytest.raises(KeyError):
        cards.execute(run, "card_inexistente", lambda: 1)


def test_pesquisa_registra_os_cards_do_backend(tmp_path, monkeypatch):
    from .test_pipeline_offline import FakeMS, _run as run_pipeline

    job = run_pipeline(tmp_path, monkeypatch, FakeMS())
    assert job.status == "done", job.error
    runs = job.result["cardRuns"]
    assert {"etimologia", "traducao", "neo_formas"} <= set(runs), sorted(runs)
    assert all(v["categoria"] in cards.CATEGORIAS for v in runs.values())


def test_conferencias_dos_cards_de_conteudo():
    assert cards.alerts("desambiguacao", {"content": "", "note": ""}) == ["vazio"]
    assert cards.alerts("desambiguacao", {"content": "", "note": "sem base"}) == []
    assert cards.alerts("desambiguacao", {"content": "- **A:** b", "citations": []}) == ["sem_citacao"]
    assert cards.alerts("desambiguacao", {"content": "- **A:** b [T3]", "focus": ["T3"]}) == ["base_insuficiente"]
    assert cards.alerts("desambiguacao", {"content": "x [T3]", "citationsRemoved": 2,
                                          "focus": ["T1", "T2", "T3"]}) == ["citacoes_removidas"]
    assert cards.alerts("termos_associados", {"content": "- a"}) == []  # lista sem citação
    assert cards.alerts("dossie", {"content": "", "error": "x"}) == ["erro"]


def test_repeticao_entre_cards_so_sinalizada_e_fora_do_grupo():
    mods = {"desambiguacao": {"content": "- **Holopensene:** x [T1]"},
            "especialidades": {"content": "01. Holopensene [T2]"},
            "analogias_campos": {"content": "- **Holopensene:** y [T3]"},
            "analogias_atributos": {"content": "- **Holopensene:** z [T4]"},
            "etimologia": {"content": "- **Holopensene:** w"}}  # língua: não conta
    rep = cards.repeated(mods)
    assert set(rep) == {"desambiguacao", "especialidades", "analogias_campos", "analogias_atributos"}
    assert "analogias_atributos" not in rep["analogias_campos"]  # mesmo grupo: já sai na deduplicação
    run = _run()
    cards.flag_repeated(run, mods)
    assert "repete:especialidades" in mods["desambiguacao"]["alerts"]
    assert "repete:desambiguacao" in run.r["cardRuns"]["especialidades"]["alerts"]
    assert "alerts" not in mods["etimologia"]


def test_executor_confere_o_card_de_conteudo():
    run = _run()
    out = cards.execute(run, "desambiguacao", lambda: {"label": "D", "content": "", "note": ""})
    assert out["alerts"] == ["vazio"] and run.r["cardRuns"]["desambiguacao"]["alerts"] == ["vazio"]
    cards.execute(run, "dossie", lambda: ("texto sem número", ""), view=lambda res: {"content": res[0], "note": res[1]})
    assert run.r["cardRuns"]["dossie"]["alerts"] == ["sem_citacao"]


def test_sinonimologia_le_a_base_por_formas(tmp_path, monkeypatch):
    from .test_pipeline_offline import FakeMS, _run as run_pipeline

    job = run_pipeline(tmp_path, monkeypatch, FakeMS())
    assert job.status == "done", job.error
    syn = job.result["modules"]["sinonimologia"]
    assert syn["selection"] == "formas" and len(syn["focus"]) <= 120
    assert {"dossie", "sinonimologia", "desambiguacao", "foco"} & set(job.result["cardRuns"]) >= {"dossie", "sinonimologia"}


def test_relacao_tem_minimo_e_maximo_no_registro():
    """ADR 0002, decisão 6: os antigos Ajustes aiRelation e aiRelationDef viraram o contrato do card."""
    from app import cards
    from app.config import DEFAULTS

    c = cards.card("relacao")
    assert (c.minimo, c.maximo, cards.RELACAO_DEFS) == (4, 60, 10)
    assert "aiRelation" not in DEFAULTS and "aiRelationDef" not in DEFAULTS
    assert cards.alerts("relacao", {"content": "A relação [T1]", "focus": ["T1", "T2"]}) == ["base_insuficiente"]
