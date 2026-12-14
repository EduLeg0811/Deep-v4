"""Grade 2×2 do benchmark: recuperação (Vector Store × Mini-Funil) cruzada com redação (padrão × Grounded)."""
from __future__ import annotations

from app import mainserver as ms
from app.bot import compare, engine, grade


def _fake_world(monkeypatch, calls: list[dict]):
    def fake_llm(system, prompt, **kw):
        calls.append({"system": system, "prompt": prompt, **kw})
        if kw.get("file_search_results") is not None:
            kw["file_search_results"].extend([
                {"filename": "700 Experimentos.pdf", "score": 0.84, "text": "Recursos para recuperar os cons."},
                {"filename": "200 Teaticas.pdf", "score": 0.73, "text": "A autocrítica recupera cons."},
            ])
            return "Resposta um."
        if "avaliador" in system:
            return "### 1. Veredito direto\nA Resposta C venceu.\nPLACAR: A=30; B=31; C=34; D=28"
        if system == compare.STANDARD_SYSTEM:
            return "Resposta dois."
        return "Os cons se recuperam pela autocrítica [T2]."

    monkeypatch.setattr(ms, "llm", fake_llm)
    monkeypatch.setattr(grade, "run_mini_funnel", lambda q, sources, **kw: {
        "route": "analitica", "concepts": ["Cons"], "glossary": [], "lowCoverage": False, "sourcesUsed": ["700exp"],
        "excerpts": [
            {"indexId": "700exp", "row": 1, "source": "700exp", "title": "Cons", "text": "Definição de con."},
            {"indexId": "700exp", "row": 2, "source": "700exp", "title": "Cons", "text": "A autocrítica recupera cons."},
        ],
    })
    monkeypatch.setattr(engine.evidence, "check_texts", lambda jobs, _p, **_kw: [
        {"claims": {"integral": 1}, "text": text, "citations": refs} for text, refs in jobs
    ])


def test_a_grade_gera_as_quatro_celulas_com_os_mesmos_pedacos_do_vector_store(monkeypatch):
    calls: list[dict] = []
    _fake_world(monkeypatch, calls)
    res = grade.run_grid("como recuperar cons?", style="analitico", model="gpt-6-luna", effort="low",
                         sources=["700exp"])

    assert list(res["cells"]) == list(grade.CELLS)
    assert res["cells"]["vs_padrao"]["answer"] == "Resposta um."
    assert res["cells"]["mf_padrao"]["answer"] == "Resposta dois."
    # o Grounded sobre o Vector Store recebe, como [T#], os pedaços que a busca padrão trouxe
    vs_grounded = next(c for c in calls if "Recursos para recuperar os cons." in c["prompt"]
                       and c["system"] != compare.STANDARD_SYSTEM)
    assert "[T1] (700 Experimentos)" in vs_grounded["prompt"] and "[T2] (200 Teaticas)" in vs_grounded["prompt"]
    assert res["cells"]["vs_grounded"]["citations"] == 1 and res["cells"]["vs_grounded"]["excerpts"] == 2
    # o prompt padrão sobre o Mini-Funil recebe os trechos dele, sem Vector Store
    mf_padrao = next(c for c in calls if c["system"] == compare.STANDARD_SYSTEM and "TRECHOS DO ACERVO" in c["prompt"])
    assert "Definição de con." in mf_padrao["prompt"] and not mf_padrao.get("vector_store")
    # o mesmo modelo e esforço em todas as chamadas
    assert {(c["model"], c["effort"]) for c in calls} == {("gpt-6-luna", "low")}
    # o juiz é cego: nenhuma origem no pedido, e o placar volta para as células
    judge = next(c for c in calls if "avaliador" in c["system"])
    for leak in ("Vector Store", "Mini-Funil", "Grounded", "padrão"):
        assert leak not in judge["prompt"]
    order = res["judge"]["order"]
    assert res["cells"][order[2]]["score"] == 34 and res["cells"][order[0]]["score"] == 30


def test_o_resumo_da_grade_mede_o_efeito_de_cada_eixo():
    def entry(vp, vg, mp, mg):
        return {"grid": {"cells": {"vs_padrao": {"score": vp}, "vs_grounded": {"score": vg},
                                   "mf_padrao": {"score": mp}, "mf_grounded": {"score": mg}}}}

    summary = grade.grid_summary([entry(28, 30, 31, 33), entry(30, 30, 32, 34), {"origin": "manual"}])
    assert summary["questions"] == 2
    assert summary["cells"]["mf_grounded"] == {"label": grade.CELLS["mf_grounded"], "mean": 33.5, "wins": 2}
    assert summary["efeitoRecuperacao"] == 3.0  # Mini-Funil − Vector Store
    assert summary["efeitoRedacao"] == 1.5  # Grounded − padrão
    assert grade.grid_summary([{"origin": "manual"}]) is None


def test_o_mainserver_devolve_os_pedacos_do_file_search():
    data = {"raw": {"output": [
        {"type": "file_search_call", "results": [{"filename": "a.pdf", "score": 0.9, "text": "pedaço"},
                                                 {"filename": "b.pdf", "score": 0.5, "text": "  "}]},
        {"type": "message"},
    ]}}
    assert ms._file_search_results(data) == [{"filename": "a.pdf", "score": 0.9, "text": "pedaço"}]
    assert ms._file_search_results({}) == []
