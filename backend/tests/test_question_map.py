"""Trechos por pergunta (funnel.question_map) e a lente na triagem das bases temáticas (tematica.triagem). Sem rede."""
from app import tematica, funnel
from app import mainserver as ms


def _e(text):
    return {"source": "LO", "indexId": "lo", "item": {"text": text}}


def test_trechos_de_cada_pergunta(monkeypatch):
    def decide(input_text, questions, **k):
        # nota alta quando o trecho tem a palavra da pergunta (escala de 5 níveis: 0–4)
        out = []
        for q in questions:
            ask, trecho = q["instructions"].split("\nTrecho: ")
            word = "antecede" if "antecede" in ask else "consolida"
            out.append({"name": q["name"], "score": 4 if word in trecho else 1})
        return out

    monkeypatch.setattr(ms, "decide", decide)
    entries = [_e("A recin antecede a recéxis."), _e("A recéxis consolida a recin."), _e("Outra coisa.")]
    qmap = funnel.question_map("x", ["Como a recin antecede?", "A recéxis consolida?"], entries, ["T1", "T2", "T3"])
    assert [x["ids"] for x in qmap] == [["T1"], ["T2"]] and qmap[0]["scores"] == {"T1": 10.0, "T2": 2.5, "T3": 2.5}
    text = funnel.questions_text(qmap + [{"pergunta": "Sem base?", "ids": [], "scores": {}}])
    assert "1. Como a recin antecede? — [T1]" in text and "3. Sem base? — nenhum trecho da base responde" in text
    public = {"items": [{"id": "T1"}, {"id": "T2", "blocks": ["x"]}, {"id": "T3"}]}
    funnel.mark_questions(public, qmap)
    assert public["questions"][0] == {"key": "p1", "text": "Como a recin antecede?", "n": 1}
    assert public["items"][0]["blocks"] == ["p1"] and public["items"][1]["blocks"] == ["x", "p2"]
    assert public["items"][2]["blocks"] == [] and public["items"][2]["blockScores"] == {"p1": 2.5, "p2": 2.5}
    monkeypatch.setattr(ms, "decide", lambda *a, **k: (_ for _ in ()).throw(funnel.ms.MainServerError("fora")))
    assert funnel.question_map("x", ["Q?"], entries, ["T1", "T2", "T3"]) is None
    assert funnel.question_map("x", [], entries, []) == []


def test_lente_na_triagem(monkeypatch):
    seen = []
    monkeypatch.setattr(ms, "decide", lambda i, qs, **k: seen.extend(qs) or [{"name": q["name"], "score": 2} for q in qs])
    tematica.triagem("x", "Recin", [_e("A recin.")], ["especialidades", "desambiguacao"], {"especialidades": "a Psicologia"})
    esp = [q for q in seen if q["name"].startswith("especialidades")]
    des = [q for q in seen if q["name"].startswith("desambiguacao")]
    assert all("Nesta pesquisa, o bloco procura: a Psicologia" in q["instructions"] for q in esp)
    assert not any("Nesta pesquisa" in q["instructions"] for q in des)


def test_definologia_de_verbete_derivado_nao_define_o_conceito():
    from app.run_multi import derived_definologia
    assert derived_definologia({"title": "Recin Grupal", "text": "**Definologia**. A recin grupal é…"}, "Recin")
    assert derived_definologia({"title": "Recin Intermissiva", "text": "Definologia. A recin intermissiva…"}, "Recin")
    assert not derived_definologia({"title": "Recin", "text": "Definologia. A recin é…"}, "Recin")  # o próprio
    assert not derived_definologia({"title": "Recin Grupal", "text": "Fatologia: a recin…"}, "Recin")  # outra seção
    assert not derived_definologia({"title": "Surtologia", "text": "Definologia. O surto…"}, "Recin")
