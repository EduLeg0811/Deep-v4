"""As correções da auditoria de «Paracérebro» (1.4.219), sem rede."""
from app import bases
from app.config import DEFAULTS
from app.run_common import specialty_form


def test_nome_da_especialidade_e_da_familia_nao_flexao():
    assert specialty_form("Paracérebro", "paracerebrologia")
    assert specialty_form("Paracérebro", "paracerebrologica")
    assert specialty_form("consciência", "conscienciologia")
    assert not specialty_form("Paracérebro", "paracerebral")
    assert not specialty_form("Paracérebro", "paracerebros")
    assert not specialty_form("Paracerebrologia", "paracerebrologico")  # o termo já é a especialidade


def _e(text, score):
    return {"item": {"text": text, "level": None}, "score": score}


def test_tematica_geral_deixa_o_aforismo_curto_de_nota_baixa_por_ultimo(monkeypatch):
    monkeypatch.setattr(bases.funnel, "score10", lambda e: e["score"])
    monkeypatch.setattr(bases.funnel, "pick_balanced", lambda es, k, term="": es[:k])
    monkeypatch.setattr(bases.funnel, "_order", lambda es: sorted(es, key=lambda e: -e["score"]))
    longs = [_e("L" * 200, 5.0) for _ in range(bases.GERAL_MAX - 2)]
    shorts = [_e("curto", 4.0), _e("curto bom", 6.0), _e("curto ótimo", 8.0), _e("curto 3", 3.0)]
    got = bases.geral(longs + shorts, "x")
    assert len(got) == bases.GERAL_MAX
    texts = [e["item"]["text"] for e in got]
    assert "curto ótimo" in texts  # nota alta: concorre como os demais
    assert "curto bom" in texts and "curto" not in texts and "curto 3" not in texts  # só a melhor das curtas fracas


def test_hibrida_por_padrao():
    assert DEFAULTS["searchType"] == "hybrid"


# --- 1.4.220: os pontos da medição real da 1.4.219 ---------------------------------------------------------------


# --- 1.4.222: a medição da 1.4.221 e a observação do usuário sobre as nuances ------------------------------------


def test_muitas_secoes_apontadas_refazem_em_paralelo():
    from app import run_concept

    assert run_concept.SECTIONS_WHOLE >= 5  # todas as seções apontadas com `secs` usam refação paralela por seção


