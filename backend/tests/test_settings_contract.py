"""Os papéis de IA do backend (config.AI_ROLES) e do frontend (lib/settings.ts) são o mesmo mapa.

Um papel que existe num lado só some em silêncio: o valor escolhido nos Ajustes não chega à pesquisa, ou a
pesquisa usa um padrão que a tela não mostra (docs/historico/design_2026-11-08.md, item 4).
"""
import re
from pathlib import Path

from app.config import AI_ROLES, DEFAULTS, research_settings
from app.main import ResearchRequest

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
    assert fields["blocosConferencia"].default is True and "cardsBlocos" in fields


def test_a_conferencia_segue_os_blocos_e_o_pedido_nao_a_desliga():
    """DECISOES, regra 15: com blocos, a conferência roda; só o modo corpus (sem blocos) a desliga."""
    assert research_settings({"blocosConferencia": False, "cardsBlocos": []})["blocosConferencia"] is True
    assert research_settings({"researchMode": "corpus"})["blocosConferencia"] is False
