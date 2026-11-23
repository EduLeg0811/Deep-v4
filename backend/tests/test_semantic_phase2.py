"""Testes da Fase 2 da Base Semântica: MMR vetorial na borda da canônica e zero descarte abaixo do teto."""
from __future__ import annotations

import numpy as np

from app import funnel, mainserver as ms


def _entry(row: int, rel: float, text: str) -> funnel.Entry:
    return {"indexId": "ec", "source": "EC", "item": {"row": row, "relevance": rel, "text": text, "rank": row}}


def test_mmr_diversifica_com_vetores_e_nao_descarta_abaixo_do_teto(monkeypatch):
    vec_by_row = {
        1: np.array([1.0, 0.0], dtype=np.float32),
        2: np.array([0.99, 0.14], dtype=np.float32),  # paráfrase vetorial de 1 (com outras palavras)
        3: np.array([0.0, 1.0], dtype=np.float32),    # ângulo complementar (ortogonal!)
    }
    monkeypatch.setattr(
        ms, "vectors",
        lambda items, row_base="lexical": {(s.lower(), int(r)): vec_by_row.get(r) for s, r in items},
    )

    cands = [
        _entry(1, 0.90, "Trecho principal sobre o tema central da pesquisa."),
        _entry(2, 0.85, "Formulação alternativa distinta nas palavras mas idêntica no vetor."),
        _entry(3, 0.70, "Ângulo complementar diferente sobre critério técnico."),
    ]
    # Com teto apertado (k=2), o ângulo ortogonal (3) vence a paráfrase vetorial (2)
    picked = funnel._mmr(cands, 2, term="tema")
    assert [e["item"]["row"] for e in picked] == [1, 3]

    # Abaixo ou igual ao teto (k=3), nada é descartado (zero perda de recall)
    all_kept = funnel._mmr(cands, 3, term="tema")
    assert [e["item"]["row"] for e in all_kept] == [1, 2, 3]
