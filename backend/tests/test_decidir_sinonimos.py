"""A página de decisões grava a escolha da pessoa na linha do par, e o Thesaurus a lê."""
from __future__ import annotations

from app.thesaurus import equivalencia
from tools import decidir_sinonimos as d

TEXTO = """# Suas decisões
# ? proexis = autoproexis
# ? autoproexis = proexis
- ato = acao  # nota

# Formas frequentes com nota baixa
# ? conscin = ser humano
"""


def test_a_decisao_vale_para_o_par_e_o_inverso_e_volta_a_aberto(tmp_path):
    pares = d.ler_pares(TEXTO)
    assert [(p["a"], p["b"], p["estado"], p["grupo"]) for p in pares] == [
        ("proexis", "autoproexis", "aberto", "outros"), ("ato", "acao", "nao", "outros"),
        ("conscin", "ser humano", "aberto", "frequentes")]
    novo = d.decidir(TEXTO, "autoproexis", "proexis", "sim")
    arquivo = tmp_path / "dono.txt"
    arquivo.write_text(novo, encoding="utf-8")
    assert equivalencia.ler_dono(arquivo) == {
        ("proexis", "autoproexis"): True, ("autoproexis", "proexis"): True, ("ato", "acao"): False}
    assert "- ato = acao  # nota" in novo
    assert d.decidir(novo, "proexis", "autoproexis", "aberto") == TEXTO
    assert d.decidir(TEXTO, "nada", "disso", "sim") is None


def test_recorte_marca_a_forma_com_acento():
    assert d.recorte("A **programação existencial** é única.", "programacao existencial") == "A ⟦programação existencial⟧ é única."
