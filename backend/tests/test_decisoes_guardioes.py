"""Guardiões das regras de `docs/DECISOES.md` que não tinham teste: cada teste diz a regra que guarda.

Sem rede: os padrões leem `config`, o Orquestrador e as Relações Interdisciplinares rodam com a IA simulada, e o BOT
conversa sobre uma pesquisa gravada num diretório temporário.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app import config, interdisciplinar, interpret, main, mainserver as ms, orchestrator, pipeline
from app.config import DEFAULTS

BACKEND = Path(__file__).resolve().parents[1]


# -- regras 3 e 19: o padrão é barato ------------------------------------------------------------------------------

def test_regra_3_os_caros_vem_desligados_no_padrao():
    assert DEFAULTS["cardsBlocos"] == ["nenhum"]  # blocos
    assert DEFAULTS["interdisciplinar"] is False  # Relações Interdisciplinares
    assert DEFAULTS["comparisonTables"] is False  # Tabelas comparativas


def test_regra_19_relacoes_interdisciplinares_pesquisam_ate_6_areas(monkeypatch):
    """Um plano da IA com 10 áreas vira, no máximo, 6 buscas na web."""
    web: list[str] = []

    def llm(system, user, **kw):
        if kw.get("response_schema") is interdisciplinar.MAP_SCHEMA:
            return json.dumps({"areas": [{"area": f"Área {i}", "eixo": "nucleo"} for i in range(10)]})
        web.append(user)
        raise ms.MainServerError("sem rede no teste")

    monkeypatch.setattr(ms, "llm", llm)
    monkeypatch.setattr(interdisciplinar, "AREA_BATCH_SIZE", 100)  # todas as áreas planejadas num lote só
    interdisciplinar.run("Recin", {**DEFAULTS, "interWebSearch": True}, [])  # nenhuma área confirmada: card vazio
    assert interdisciplinar.MAX_AREAS == 6 and len(web) == 6


# -- regras 21 e 23: BOT ligado e TEC desligado no padrão ----------------------------------------------------------

def _bot_e_tec(**extra: str) -> str:
    """Num processo novo, sem as duas variáveis (os testes as ligam no conftest) e com `extra`: as chaves e as rotas."""
    env = {k: v for k, v in os.environ.items() if k not in ("DEEPRESEARCH_BOT_ENABLED", "DEEPRESEARCH_TEC_ENABLED")}
    code = ("from app import config, main; "
            "print(config.BOT_ENABLED, config.TEC_ENABLED, "
            "sorted({p.split('/')[2] for p in main.app.openapi()['paths'] if p.startswith(('/api/bot', '/api/tec'))}))")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env={**env, **extra}, capture_output=True,
                         text=True, timeout=120, check=True)
    return out.stdout.strip().splitlines()[-1]


def test_regras_21_e_23_bot_ligado_e_tec_desligado_sem_a_variavel_de_ambiente():
    assert _bot_e_tec() == "True False ['bot']"


def test_regra_21_bot_desliga_com_a_variavel_em_zero():
    assert _bot_e_tec(DEEPRESEARCH_BOT_ENABLED="0") == "False False []"


# -- regras 8 e 16: o Orquestrador só dá lentes --------------------------------------------------------------------

# o que o diretor pode mudar em cada aba; tamanhos, cortes e cards não estão em nenhuma
DIRETOR = {"compreensao": {"objetivo"}, "interrelacoes": {"prioridades"}, "semantica": {"consulta"},
           "vitrines": {"foco"}, "perguntas": {"lista"}, "blocos": set(orchestrator.LENS_BLOCKS)}


def test_regras_8_e_16_o_esquema_do_diretor_nao_tem_tamanho_corte_nem_card():
    campos = {tab: set(spec["properties"]) - {"porque"} for tab, spec in orchestrator.SCHEMA["properties"].items()}
    assert campos == DIRETOR


def test_regras_8_e_16_o_que_o_diretor_manda_alem_das_lentes_e_ignorado(monkeypatch):
    monkeypatch.setattr(interpret, "_canonical", lambda c: c)
    plan = {"tipo": "area", "conceitos": ["Recin"], "moldura": "Psicologia", "termos_foco": []}
    base = orchestrator.table(plan, "Recin na Psicologia", [])
    data = {
        "compreensao": {"objetivo": "Estudar a recin pela ótica da Psicologia.", "aiCanon": 10, "aiPool": 20},
        "blocos": {"especialidades": "a ligação da recin com a Psicologia e os seus conceitos", "pular": "analogias"},
        "cards": {"pular": ["analogias", "casuistica"]},
        "limites": {"aiCanon": 10, "cardsBlocos": ["nenhum"]},
    }
    out = orchestrator.review(data, base, plan, {}, [])
    permitidos = {"origem", "porque"} | {k for v in base["abas"].values() for k in v}
    assert set(out["abas"]) == set(base["abas"])  # nenhuma aba nova («cards», «limites»)
    for tab, campos in out["abas"].items():
        assert set(campos) <= permitidos | DIRETOR.get(tab, set()), tab
    assert out["abas"]["blocos"]["lentes"] == {"especialidades": data["blocos"]["especialidades"]}


# -- regra 22: o BOT só lê as pesquisas anexadas -------------------------------------------------------------------

def _hashes(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}


def test_regra_22_o_bot_nao_altera_a_pesquisa_anexada(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    monkeypatch.setattr(pipeline, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")
    rid = "20261207-090000-aaaaaa"
    item = {"id": "T1", "source": "EC", "indexId": "ec", "row": 10, "title": "Recin",
            "text": "A recin é a reciclagem intraconsciencial promovida pela vontade."}
    (reports / rid).mkdir(parents=True)
    (reports / rid / "result.json").write_text(json.dumps({
        "id": rid, "term": "Recin", "query": "Recin", "status": "done", "createdAt": "2026-12-07T09:00:00",
        "settings": {"sources": ["ec_wv"]},
        "result": {"schema": 4, "canon": {"items": [item]}, "citations": [item],
                   "blocos": {"Recin": {"definologia": {"nome": "Definologia", "itens": [
                       {"titulo": "Definição", "texto": "a recin é a reciclagem [T1].", "sustentacao": "conferida"}]}}},
                   "sinteses": {"Recin": {"sintese": {"texto": "Recin é reciclagem [T1]."}}}},
    }, ensure_ascii=False), encoding="utf-8")
    antes = _hashes(reports)
    assert antes
    monkeypatch.setattr(ms, "embed", lambda _t: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(ms, "decide", lambda _p, qs: [
        {"name": q["name"], "probabilities": [{"value": "integral", "probability": 1}]} for q in qs])
    monkeypatch.setattr(ms, "llm", lambda system, user, **kw: "A recin é a reciclagem intraconsciencial [T1].")

    client = TestClient(main.app)
    chat = client.post("/api/bot/sessions", json={"researchIds": [rid]})
    assert chat.status_code == 200
    chat_id = chat.json()["session"]["id"]
    turn = client.post(f"/api/bot/sessions/{chat_id}/messages", json={"question": "O que é a recin?", "stream": False})
    assert turn.status_code == 200 and "[T1]" in turn.json()["message"]["content"]
    assert client.delete(f"/api/bot/sessions/{chat_id}").status_code == 200
    assert _hashes(reports) == antes
