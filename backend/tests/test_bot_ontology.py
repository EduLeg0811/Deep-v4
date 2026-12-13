"""Testes da Fase 3 do Modo BOT: Ontologia Viva (ingestão, consulta multi-salto, remoção e API)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, main, mainserver as ms, pipeline
from app.bot import ontology


def _write_research(root: Path, job_id: str, term: str) -> None:
    folder = root / job_id
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "id": job_id,
        "term": term,
        "query": term,
        "status": "done",
        "createdAt": "2026-11-23T10:00:00",
        "settings": {"acepcao": "técnica energética"},
        "result": {
            "schema": 4,
            "corpusRevision": "2026-11",
            "canon": {"items": [
                {"id": "T1", "indexId": "ec_wv", "source": "EC", "row": 55, "title": term,
                 "text": f"{term} exige intenção cosmoética e promove desassédio energético."},
            ]},
            "citations": [],
            "blocos": {
                term: {
                    "definologia": {
                        "nome": "Definologia",
                        "sintese": f"{term} é a prática diária de assistência energética [T1].",
                        "itens": [
                            {"titulo": "Definição", "texto": f"{term} é prática diária [T1].",
                             "tipo": "definicao", "citacoes": ["T1"], "sustentacao": "conferida"},
                        ],
                    },
                    "criteriologia": {
                        "nome": "Criteriologia",
                        "itens": [
                            {"titulo": "Intenção cosmoética", "texto": f"{term} exige intenção cosmoética [T1].",
                             "tipo": "descricao", "rotulo": "exige", "citacoes": ["T1"], "sustentacao": "conferida"},
                            {"titulo": "Sem apoio", "texto": "descartado [T1].",
                             "tipo": "descricao", "citacoes": ["T1"], "sustentacao": "indisponivel"},
                        ],
                    },
                },
            },
        },
    }
    (folder / "result.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_ontologia_ingestao_consulta_remocao_e_api(tmp_path: Path, monkeypatch):
    reports = tmp_path / "reports"
    db = tmp_path / "ontology.sqlite3"
    chats = tmp_path / "chats"
    monkeypatch.setattr(pipeline, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "BOT_ONTOLOGY_DB", db)
    monkeypatch.setattr(config, "BOT_CHATS_DIR", chats)

    jid = "20261123-100000-112233"
    _write_research(reports, jid, "Tenepes")

    client = TestClient(main.app)

    # 1. Rebuild via API
    reb = client.post("/api/bot/ontology/rebuild")
    assert reb.status_code == 200
    assert reb.json()["indexed"]["researches"] == 1
    assert reb.json()["stats"]["concepts"] == 1
    assert reb.json()["stats"]["assertions"] == 3
    assert reb.json()["stats"]["eligible"] == 2
    assert reb.json()["stats"]["edges"] == 2  # incl. a candidata de um item indisponível

    # 2. Consulta traz itens conferidos e o trecho, sem promover a aresta candidata.
    got = ontology.query_ontology(["Tenepes"], db_path=db)
    assert "Tenepes" in got["summary"]
    assert "exige" in got["summary"]
    assert "Relação ontológica" not in got["summary"]
    assert len(got["excerpts"]) == 1 and got["excerpts"][0]["row"] == 55

    # 3. BOT aberto usa a Ontologia Viva mesmo se busca ao vivo não trouxer nada
    def decide(_prompt, questions, **_k):
        return [{"name": q["name"], "probabilities": [{"value": "integral", "probability": 1}]}
                for q in questions if q["name"].startswith("s")]

    monkeypatch.setattr(ms, "decide", decide)
    monkeypatch.setattr(ms, "term_context", lambda _t, **k: {})
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **k: {"results": []})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **k: {"groups": []})
    seen_system: list[str] = []
    monkeypatch.setattr(
        ms, "llm",
        lambda system, user, **kw: seen_system.append(system) or "A tenepes exige intenção cosmoética [T1].",
    )
    created = client.post("/api/bot/sessions", json={"mode": "open"})
    cid = created.json()["session"]["id"]
    turn = client.post(f"/api/bot/sessions/{cid}/messages", json={
        "question": "Quais critérios a tenepes exige na prática?",
        "stream": False,
    })
    assert turn.status_code == 200, turn.text
    assert any("ONTOLOGIA VIVA" in s for s in seen_system)
    assert turn.json()["message"]["citations"] == ["T1"]
    assert turn.json()["message"]["evidenceState"] == "respondida"

    monkeypatch.setattr(ms, "llm", lambda *args, **kw: "A tenepes prescinde de intenção cosmoética [T1].")

    def contradict(_prompt, questions, **_k):
        return [{"name": q["name"], "probabilities": [{"value": "contradicao", "probability": 1}]}
                for q in questions if q["name"].startswith("s")]

    monkeypatch.setattr(ms, "decide", contradict)
    rejected = client.post(f"/api/bot/sessions/{cid}/messages", json={
        "question": "A tenepes prescinde de intenção cosmoética?", "stream": False,
    }).json()["message"]
    assert rejected["evidenceState"] == "insuficiente" and not rejected["citations"]
    assert "prescinde" not in rejected["content"]

    # 4. Exportação da conversa para .docx
    docx_resp = client.get(f"/api/bot/sessions/{cid}/docx")
    assert docx_resp.status_code == 200
    assert docx_resp.content.startswith(b"PK")  # zip/docx válido

    # 5. Exclusão da pesquisa pela API remove da Ontologia Viva automaticamente
    del_resp = client.delete(f"/api/research/{jid}")
    assert del_resp.status_code == 200 and del_resp.json()["ok"] is True
    st = client.get("/api/bot/ontology/stats").json()
    assert st["assertions"] == 0 and st["edges"] == 0 and st["concepts"] == 0


def test_ontologia_escopo_acepcao_e_estados(tmp_path: Path):
    db = tmp_path / "ontology.sqlite3"
    _write_research(tmp_path, "a", "Consciência")
    data = json.loads((tmp_path / "a" / "result.json").read_text(encoding="utf-8"))
    data["settings"]["acepcao"] = "Lucidez"
    result = data["result"]
    blocks = result["blocos"]["Consciência"]
    item = blocks["definologia"]["itens"][0]
    result["canon"]["items"].extend([
        {"id": "T2", "indexId": "dac", "row": 1, "text": "Evidência exclusiva do DAC"},
        {"id": "T3", "indexId": "ec_wv", "row": 2, "text": ""},
    ])
    blocks["definologia"]["itens"] = [
        item,
        {**item, "texto": "Síntese mista [T1, T2]", "citacoes": ["T1", "T2"]},
        {**item, "texto": "Sem registro [T1]", "sustentacao": None},
        {**item, "texto": "Parcial [T1]", "sustentacao": "parcial"},
        {**item, "texto": "Referência vazia [T3]", "citacoes": ["T3"]},
        {**item, "texto": "Referência ausente [T4]", "citacoes": ["T4"]},
    ]
    before = ontology.ingest_research("a", data, db_path=db)
    assert before == ontology.ingest_research("a", data, db_path=db)
    assert before["states"] == {"conferida": 5, "desconhecida": 1, "parcial": 1, "indisponivel": 1}
    assert before["exclusions"]["trecho_vazio"] == before["exclusions"]["referencia_inexistente"] == 1
    data["settings"]["acepcao"] = "O ser"
    ontology.ingest_research("b", data, db_path=db)
    got = ontology.query_ontology(["Consciência"], sources=["ec_wv"], acepcao="lucidez", db_path=db)
    assert got["assertions"] and {a["researchId"] for a in got["assertions"]} == {"a"}
    assert {e["indexId"] for e in got["excerpts"]} == {"ec_wv"}
    assert "Síntese mista" not in got["summary"] and "Sem registro" not in got["summary"]
    ontology.remove_research("b", db_path=db)
    assert ontology.stats(db_path=db)["concepts"] == 1


def test_reconstrucao_interrompida_preserva_a_base_ativa_e_os_originais(tmp_path: Path, monkeypatch):
    reports = tmp_path / "reports"
    db = tmp_path / "active.sqlite3"
    job_id = "20261123-100000-112233"
    _write_research(reports, job_id, "Tenepes")
    original = (reports / job_id / "result.json").read_bytes()
    docx = reports / job_id / "original.docx"
    docx.write_bytes(b"original")
    ontology.rebuild_all(reports_dir=reports, db_path=db)
    before = ontology.stats(db_path=db)
    replace = Path.replace

    def fail_before_publication(self, target):
        if self.name == "candidate.sqlite3":
            assert ontology_without_publication == before["eligible"]
            raise OSError("troca interrompida")
        return replace(self, target)

    ontology_without_publication = len(ontology.query_ontology(["Tenepes"], db_path=db)["assertions"])
    monkeypatch.setattr(Path, "replace", fail_before_publication)
    with pytest.raises(OSError, match="troca interrompida"):
        ontology.rebuild_all(reports_dir=reports, db_path=db)
    assert ontology.stats(db_path=db) == before
    assert ontology.stats(db_path=db.with_suffix(".sqlite3.previous")) == before
    assert (reports / job_id / "result.json").read_bytes() == original and docx.read_bytes() == b"original"


def test_ontologia_composta_preserva_acepcao_revisao_e_complementares(tmp_path: Path):
    db = tmp_path / "ontology_multi.sqlite3"
    data = {
        "id": "20261123-193000-abcdef",
        "term": "Consciência e Energossoma",
        "query": "Consciência e Energossoma",
        "status": "done",
        "settings": {
            "concepts": [
                {"termo": "Consciência", "acepcao": "o ser"},
                {"termo": "Energossoma", "acepcao": "veículo energético"},
            ],
        },
        "result": {
            "provenance": {
                "sources": [
                    {"indexId": "ec", "sourceRevision": "ec-rev-2"},
                    {"indexId": "lo", "sourceRevision": "lo-rev-1"},
                ],
            },
            "citations": [
                {"id": "T1", "indexId": "ec", "source": "EC", "row": 10, "text": "Consciência é o ser."},
                {"id": "T2", "indexId": "ec", "source": "EC", "row": 11, "text": "Percepção cosmoética."},
                {"id": "T3", "indexId": "lo", "source": "LO", "row": 20, "text": "Energossoma é o veículo energético."},
            ],
            "blocos": {
                "Consciência": {
                    "definologia": {
                        "itens": [
                            {"titulo": "O ser", "texto": "é o ser [T1]", "citacoes": ["T1"], "sustentacao": "conferida"},
                            {"titulo": "Percepção Cosmoética", "texto": "aplica senso [T2]", "citacoes": ["T2"],
                             "sustentacao": "conferida", "enquadramento": "complementar"},
                        ],
                    },
                },
                "Energossoma": {
                    "definologia": {
                        "itens": [
                            {"titulo": "Veículo", "texto": "é o veículo energético [T3]", "citacoes": ["T3"], "sustentacao": "conferida"},
                        ],
                    },
                },
            },
        },
    }
    counts = ontology.ingest_research(data["id"], data, db_path=db)
    assert counts["concepts"] == 2
    assert counts["exclusions"].get("enquadramento_complementar") == 1

    got_e = ontology.query_ontology(["Energossoma"], acepcao="veículo energético", db_path=db)
    assert len(got_e["assertions"]) == 1
    assert got_e["assertions"][0]["acepcao"] == "veículo energético"
    assert "ec=ec-rev-2" in (got_e["excerpts"][0]["corpusRevision"] or "")

    got_c = ontology.query_ontology(["Consciência"], acepcao="o ser", db_path=db)
    assert [a["text"] for a in got_c["assertions"]] == ["é o ser"]


def test_bot_preserva_prosa_markdown_subtitulos_e_remove_apenas_contradicao(monkeypatch):
    from app.bot import engine

    draft = (
        "### Quem é a Serenona Monja\n\n"
        "No verbete *Holocarmologia*, do *Dicionário de Argumentos*, a Serenona Monja dedica-se à assistência [T1]. "
        "Ela atua de forma cosmoética com mulheres e crianças [T1, T2].\n\n"
        "- A Serenona Monja nunca existiu [T1].\n"
        "- Para ilustrar, pense na assistência discreta do dia a dia.\n\n"
        "### Autopesquisa\n\n"
        "1. Como você qualifica sua assistência diária?"
    )
    excerpts = {
        "T1": {"id": "T1", "indexId": "dac", "source": "Dicionário de Argumentos", "title": "Holocarmologia",
               "row": 10, "text": "A Serenona Monja faz assistência dedicada às mulheres e crianças."},
        "T2": {"id": "T2", "indexId": "dac", "source": "Dicionário de Argumentos", "title": "Interessologia",
               "row": 20, "text": "Atuação cosmoética da Serenona Monja."},
    }
    presented = {k: engine._presented_text(v) for k, v in excerpts.items()}
    assert "Dicionário de Argumentos · Holocarmologia" in presented["T1"]

    def fake_decide(_rules, questions):
        out = []
        for q in questions:
            inst = q["instructions"]
            if "nunca existiu" in inst:
                out.append({"name": q["name"], "probabilities": [{"value": "contradicao", "probability": 0.99}]})
            elif "mulheres e crianças" in inst:
                out.append({"name": q["name"], "probabilities": [{"value": "parcial", "probability": 0.85}]})
            else:
                out.append({"name": q["name"], "probabilities": [{"value": "integral", "probability": 0.98}]})
        return out

    monkeypatch.setattr(ms, "decide", fake_decide)
    text, published, cited, state, claims, removed = engine._verify_bot_draft(draft, presented, excerpts)
    assert removed == 0
    assert "### Quem é a Serenona Monja\n\n" in text
    assert "### Autopesquisa\n\n1. Como você qualifica sua assistência diária?" in text
    assert "Para ilustrar, pense na assistência discreta do dia a dia." in text
    assert "nunca existiu" not in text
    assert "mulheres e crianças" in text  # apoio parcial preservado sem amputar o parágrafo
    assert state == "parcial"  # porque houve 1 contradição removida
    assert cited == ["T1", "T2"]
    assert claims["contradicao"] == 1


def test_ontologia_aprende_da_sintese_sem_blocos_e_da_relacao(tmp_path: Path):
    """Com os blocos desligados, a memória aprende da síntese conferida do conceito (bloco «sintese», sem aresta); a
    relação «A e B» entra pelos blocos dela, sob a consulta da relação."""
    db = tmp_path / "ontology.sqlite3"
    canon = [{"id": "T1", "indexId": "dac", "row": 9, "text": "A recin precede a recéxis."}]
    data = {"id": "r", "term": "recin e recéxis", "status": "done", "settings": {}, "result": {
        "canon": {"items": canon}, "citations": canon,
        "sinteses": {
            "recin": {"sintese": {"texto": "A recin prepara a recéxis [T1].", "citacoes": ["T1"],
                                  "sustentacao": {"integral": 2}}},
            "recéxis": {"sintese": {"texto": "A recéxis vem depois [T1].", "citacoes": ["T1"],
                                    "sustentacao": {"integral": 1, "parcial": 1}}},
        },
        "relation": {"query": "recin e recéxis", "blocos": {"contatos": {"nome": "Contatos", "itens": [
            {"titulo": "Sequência", "texto": "a recin antecede a recéxis [T1].", "citacoes": ["T1"],
             "sustentacao": "conferida"},
        ]}}},
    }}
    counts = ontology.ingest_research("r", data, db_path=db)
    assert counts["concepts"] == 3 and counts["edges"] == 0
    assert counts["states"] == {"conferida": 2, "parcial": 1}
    got = ontology.query_ontology(["recin"], sources=["dac"], db_path=db)
    assert "A recin prepara a recéxis" in got["summary"]
