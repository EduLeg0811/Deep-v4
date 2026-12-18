"""Os papéis de IA do backend (config.AI_ROLES) e do frontend (lib/settings.ts) são o mesmo mapa.

Um papel que existe num lado só some em silêncio: o valor escolhido nos Ajustes não chega à pesquisa, ou a
pesquisa usa um padrão que a tela não mostra (docs/historico/design_2026-11-08.md, item 4).
"""
import re
from pathlib import Path

from app.config import AI_ROLES, DEFAULTS, research_settings
from app.routes_research import ResearchRequest

SETTINGS_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "settings.ts"


def _ts() -> str:
    return SETTINGS_TS.read_text(encoding="utf-8")


def _ts_roles() -> dict[str, tuple[str, str]]:
    block = _ts().split("export const AI_ROLES = [", 1)[1].split("] as const", 1)[0]
    return {m[0]: (m[1], m[2]) for m in re.findall(r'id: "(\w+)".*?model: "(\w+)", effort: "(\w+)"', block, re.S)}


def _ts_defaults() -> dict[str, str]:
    block = _ts().split("export const DEFAULT_SETTINGS: Settings = {", 1)[1].split("\n};", 1)[0]
    return dict(re.findall(r'^\s*(\w+): "([^"]*)"', block, re.M))


def _ts_model_defaults() -> dict[str, str]:
    """Os modelos padrão do DEFAULT_SETTINGS são as constantes de lib/modelos.gerado.ts (de config.modelos_ts)."""
    block = _ts().split("export const DEFAULT_SETTINGS: Settings = {", 1)[1].split("\n};", 1)[0]
    return dict(re.findall(r'^\s*(\w+): (MODELO_\w+),', block, re.M))


def test_os_mesmos_papeis_nos_dois_lados():
    assert _ts_roles() == AI_ROLES


def test_a_pesquisa_aceita_cada_chave_dos_papeis():
    fields = ResearchRequest.model_fields
    for mk, ek in AI_ROLES.values():
        assert fields[mk].default == DEFAULTS[mk] and fields[ek].default == DEFAULTS[ek]


def test_os_padroes_do_frontend_sao_os_do_backend():
    ts = _ts_defaults()
    models = _ts_model_defaults()
    for nivel, (mk, ek) in AI_ROLES.items():
        assert (models.get(mk), ts.get(ek)) == (f"MODELO_{nivel.upper()}", DEFAULTS[ek]), (mk, ek)


def test_os_cards_dos_blocos_nos_ajustes_sao_os_do_backend():
    from app.receitas import RECEITAS, SEM_PRODUCAO

    tabs_ts = (SETTINGS_TS.parent / "tabs.ts").read_text(encoding="utf-8")
    block = tabs_ts.split("export const BLOCO_CARDS", 1)[1].split("];", 1)[0]
    assert re.findall(r'id: "(\w+)"', block) == [c.id for c in RECEITAS if c.id not in SEM_PRODUCAO]
    fields = ResearchRequest.model_fields
    assert "blocosConferencia" not in fields and "cardsBlocos" in fields


def test_a_conferencia_segue_os_blocos_e_nao_tem_ajuste():
    """DECISOES, regra 15: a conferência roda sempre que há blocos; o modo corpus não produz blocos."""
    assert "blocosConferencia" not in DEFAULTS
    assert research_settings({"researchMode": "corpus"})["cardsBlocos"] == ["nenhum"]


# só da tela: o modo de exibição, a ordem da lista, a consulta digitada e a divisão da Enciclopédia na tela
SO_DA_TELA = {"viewMode", "displayOrder", "lexicalQuery"}


def _ts_constantes() -> dict[str, str]:
    """As constantes que o DEFAULT_SETTINGS cita: os MODELO_* (modelos.gerado.ts) e DEFAULT_TABS (tabs.ts)."""
    lib = SETTINGS_TS.parent
    out = dict(re.findall(r'^export const (MODELO_\w+) = ("[^"]*");', (lib / "modelos.gerado.ts").read_text(encoding="utf-8"),
                          re.M))
    tabs = re.search(r"export const DEFAULT_TABS: \w+\[\] = (\[[^\]]*\]);", (lib / "tabs.ts").read_text(encoding="utf-8"))
    assert tabs
    out["[...DEFAULT_TABS]"] = tabs[1]
    return out


def _ts_todos_os_padroes() -> dict[str, object]:
    import json

    block = _ts().split("export const DEFAULT_SETTINGS: Settings = {", 1)[1].split("\n};", 1)[0]
    consts = _ts_constantes()
    out = {}
    for chave, valor in re.findall(r"^\s*(\w+): (.+?),$", block, re.M):
        out[chave] = json.loads(consts.get(valor, valor))
    return out


def test_cada_padrao_da_tela_e_o_do_backend():
    from app.config import TABS_PADRAO

    padroes = {**DEFAULTS, "tabs": list(TABS_PADRAO)}  # o conftest liga todas as abas nos testes
    ts = _ts_todos_os_padroes()
    assert len(ts) == _ts().split("export const DEFAULT_SETTINGS: Settings = {", 1)[1].split("\n};", 1)[0].count(": ")
    assert set(ts) - set(padroes) == SO_DA_TELA, "chave nova só na tela: ponha em SO_DA_TELA ou no config.DEFAULTS"
    diferentes = {k: (v, padroes[k]) for k, v in ts.items() if k in padroes and v != padroes[k]}
    assert not diferentes, f"padrões diferentes (tela, backend): {diferentes}"


def test_user_defaults_endpoints_salvam_e_removem_em_disco(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import config
    from app.main import app

    monkeypatch.setattr(config, "USER_DEFAULTS_PATH", tmp_path / "user_defaults.json")
    client = TestClient(app)

    assert client.get("/api/settings/defaults").json() == {"defaults": {}}
    r_put = client.put("/api/settings/defaults/corpus", json={"lexicalPerSource": 25, "showcaseTotal": 18})
    assert r_put.status_code == 200
    assert r_put.json()["defaults"] == {"corpus": {"lexicalPerSource": 25, "showcaseTotal": 18}}
    assert client.get("/api/settings/defaults").json() == {"defaults": {"corpus": {"lexicalPerSource": 25, "showcaseTotal": 18}}}

    r_del = client.delete("/api/settings/defaults/corpus")
    assert r_del.status_code == 200
    assert r_del.json()["defaults"] == {}
    assert client.put("/api/settings/defaults/invalido", json={}).status_code == 400
