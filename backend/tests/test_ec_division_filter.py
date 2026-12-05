"""Testes garantindo que a divisão da Enciclopédia (`ec_wv` / `ec_authors`) nunca vaza na Busca Semântica nem na Definologia."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import mainserver as ms
from app.run_common import definologia_entry


SAMPLE_OVERVIEW = {
    "groups": [
        {
            "index_id": "ec",
            "matches": [
                {"index_id": "ec", "score": 0.91, "text": "Verbete de WV.", "metadata": {"title": "Cosmovisão", "author": "Waldo Vieira"}},
                {"index_id": "ec", "score": 0.89, "text": "Verbete de outro autor.", "metadata": {"title": "Ponto Cosmovisiológico", "author": "Maria Silva"}},
            ],
        },
        {
            "index_id": "lo",
            "matches": [
                {"index_id": "lo", "score": 0.85, "text": "Ortopensata sobre cosmovisão.", "metadata": {"title": "Cosmovisão", "author": "Waldo Vieira"}},
            ],
        },
    ]
}


def test_filter_ec_semantic_mantem_apenas_ec_wv_e_reetiqueta():
    out = ms._filter_ec_semantic(SAMPLE_OVERVIEW, "ec_wv")
    ec_matches = out["groups"][0]["matches"]
    assert len(ec_matches) == 1
    assert ec_matches[0]["metadata"]["title"] == "Cosmovisão"
    assert ec_matches[0]["index_id"] == "ec_wv"
    assert out["groups"][0]["index_id"] == "ec_wv"
    # Outras obras (LO) permanecem intactas
    assert len(out["groups"][1]["matches"]) == 1
    assert out["groups"][1]["matches"][0]["index_id"] == "lo"


def test_filter_ec_semantic_mantem_apenas_ec_authors_e_reetiqueta():
    out = ms._filter_ec_semantic(SAMPLE_OVERVIEW, "ec_authors")
    ec_matches = out["groups"][0]["matches"]
    assert len(ec_matches) == 1
    assert ec_matches[0]["metadata"]["title"] == "Ponto Cosmovisiológico"
    assert ec_matches[0]["index_id"] == "ec_authors"


def test_definologia_entry_preserva_index_id_da_divisao():
    e = definologia_entry({"fonte": "Enciclopédia da Conscienciologia", "indexId": "ec_wv", "verbete": "Cosmovisão", "text": "Def."})
    assert e["indexId"] == "ec_wv"
    e_default = definologia_entry({"verbete": "Cosmovisão", "text": "Def."})
    assert e_default["indexId"] == "ec"
