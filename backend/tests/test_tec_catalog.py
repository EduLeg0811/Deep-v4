"""Testes do Catálogo Global TEC (`backend/app/tec/`)."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import config, main, pipeline, schema
from app.tec import catalog


def _write_done(root: Path, job_id: str, term: str, *, bloco_itens=None, inv_itens=None, tec_version="tec/2"):
    folder = root / job_id
    folder.mkdir(parents=True, exist_ok=True)
    res: dict = {"schema": schema.VERSAO, "modules": {}, "citations": []}
    if bloco_itens is not None:
        res["blocos"] = {
            term: {
                "tecnicas_conscienciologia": {
                    "bloco": "tecnicas_conscienciologia",
                    "nome": "Técnicas da Conscienciologia",
                    "itens": bloco_itens,
                }
            }
        }
    if inv_itens is not None:
        res["inventarios"] = {
            term: {
                "term": term,
                "acepcao": f"acepção de {term}",
                "tecVersion": tec_version,
                "state": "concluido",
                "examined": 10,
                "pending": 0,
                "itens": inv_itens,
            }
        }
    payload = {
        "id": job_id,
        "term": term,
        "status": "done",
        "schema": schema.VERSAO,
        "settings": {},
        "result": res,
    }
    (folder / "result.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_tec_catalog_aggregates_deduplicates_and_serves_routes(tmp_path: Path, monkeypatch):
    reports = tmp_path / "reports"
    db = tmp_path / "tec_catalog.sqlite3"
    monkeypatch.setattr(pipeline, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "TEC_CATALOG_DB", db)

    rid1 = "20261124-100000-111111"
    rid2 = "20261124-100500-222222"

    # Pesquisa 1: bloco (Nível 1) + inventário TEC (Nível 2) com alias e 2 funções TEC
    _write_done(
        reports,
        rid1,
        "Energossoma",
        bloco_itens=[
            {
                "titulo": "Técnica do Estado Vibracional",
                "texto": "mobiliza energias no energossoma [T1].",
                "rotulo": "instrumento",
                "sustentacao": "conferida",
            }
        ],
        inv_itens=[
            {
                "id": "ev1",
                "nome": "Técnica do Estado Vibracional",
                "vinculo": "dinamiza o energossoma",
                "procedimento": "impulsionar energias da cabeça aos pés",
                "evidencias": [
                    {
                        "citation": "T1",
                        "source": "EC",
                        "indexId": "ec_wv",
                        "row": 412,
                        "excerto": "A Técnica do Estado Vibracional consiste na mobilização máxima das energias.",
                        "nomesEquivalentes": [
                            {"nome": "EV", "excerto": "Estado Vibracional (EV)"}
                        ],
                        "tec": [
                            {
                                "funcao": "definição",
                                "excerto": "A Técnica do Estado Vibracional consiste na mobilização máxima das energias.",
                                "estado": "conferida",
                                "incerto": False,
                            },
                            {
                                "funcao": "processo",
                                "excerto": "Impulsionar o bloco energético da cabeça aos pés em ciclos crescentes.",
                                "estado": "conferida",
                                "incerto": False,
                            },
                        ],
                    }
                ],
            }
        ],
    )

    # Pesquisa 2: cita o MESMO parágrafo de definição (deve deduplicar!) + uma causalidade nova
    _write_done(
        reports,
        rid2,
        "Desassédio",
        inv_itens=[
            {
                "id": "ev2",
                "nome": "Técnica do Estado Vibracional",
                "vinculo": "promove autodefesa energética",
                "procedimento": "",
                "evidencias": [
                    {
                        "citation": "T4",
                        "source": "EC",
                        "indexId": "ec_wv",
                        "row": 412,
                        "excerto": "A Técnica do Estado Vibracional consiste na mobilização máxima das energias.",
                        "tec": [
                            {
                                "funcao": "definição",
                                "excerto": "A Técnica do Estado Vibracional consiste na mobilização máxima das energias.",
                                "estado": "conferida",
                                "incerto": False,
                            },
                            {
                                "funcao": "causalidade",
                                "excerto": "A instalação do EV resulta em autodefesa energética imediata.",
                                "estado": "conferida",
                                "incerto": False,
                            },
                        ],
                    }
                ],
            }
        ],
    )

    client = TestClient(main.app)

    # Auto-bootstrap via /api/tec/stats
    st = client.get("/api/tec/stats")
    assert st.status_code == 200
    body = st.json()
    assert body["researches"] == 2
    assert body["techniques"] == 1
    assert body["concepts"] == 2
    # 3 ocorrências únicas (a definição duplicada no mesmo index/row/hash foi deduplicada!)
    assert body["occurrences"] == 3
    assert body["byFunction"]["definição"] == 1
    assert body["byFunction"]["processo"] == 1
    assert body["byFunction"]["causalidade"] == 1

    # Listagem e busca
    listed = client.get("/api/tec/techniques", params={"q": "EV"})
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    tech_key = items[0]["key"]
    assert items[0]["functionCount"] == 3
    assert set(items[0]["concepts"]) == {"Energossoma", "Desassédio"}

    # Ficha sistêmica detalhada
    det = client.get(f"/api/tec/techniques/{tech_key}")
    assert det.status_code == 200
    d = det.json()
    assert d["coveredCount"] == 3
    assert d["totalFunctions"] == 8
    assert len(d["missingFunctions"]) == 5
    assert any(a["name"] == "EV" for a in d["aliases"])

    # Cobertura
    cov = client.get("/api/tec/coverage")
    assert cov.status_code == 200
    assert len(cov.json()["items"]) == 2

    # Remoção de uma pesquisa limpa apenas o que veio dela e preserva o resto
    catalog.remove_research(rid2, db_path=db)
    st2 = catalog.stats(db_path=db)
    assert st2["researches"] == 1
    assert st2["occurrences"] == 2
    assert st2["byFunction"]["causalidade"] == 0
