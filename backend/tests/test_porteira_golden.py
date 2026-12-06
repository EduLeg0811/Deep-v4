"""Golden Set da Porteira: valida determinística e offline (sem MainServer/LLM) o comportamento morfológico
e de resolução do Thesaurus nos 4 arquétipos críticos do corpus da Conscienciologia."""
from __future__ import annotations

import pytest

from app import family, radical
from app.thesaurus import hyphen, service


@pytest.fixture(autouse=True)
def _offline_thesaurus(monkeypatch):
    family._cache.clear()
    family._words = None
    monkeypatch.setattr(family, "_corpus_words", lambda root, word: [])
    monkeypatch.setattr(family, "_vocab", lambda: (set(), set()))
    monkeypatch.setattr(hyphen, "apply", lambda forms, th: None)
    monkeypatch.setattr(hyphen, "rejoin", lambda forms, th: {})
    monkeypatch.setattr(hyphen, "table", lambda th: {})


def _exige_thesaurus():
    """O Thesaurus (`data/thesaurus.json`) é versionado: vazio é defeito, não motivo para pular (STATUS, item 13)."""
    assert len(service.current()), f"Thesaurus local vazio ou ausente: {service.THESAURUS_PATH}"


def test_golden_locucoes_compostas_evitam_falsos_cognatos():
    _exige_thesaurus()

    ci = family.build("Curso Intermissivo")
    assert ci["found"] is True
    assert ci["word"] == "intermissivo" and ci["root"] == "intermiss"
    ci_forms = {m["form"] for m in ci["members"]}
    assert {"intermissivista", "intermissiologia"} <= ci_forms
    assert ci_forms.isdisjoint({"recurso", "recursos", "discurso", "precursor", "concurso", "transcurso"})

    ev = family.build("Estado Vibracional")
    assert ev["found"] is True and ev["word"] == "vibracional"

    dupla = family.build("Dupla Evolutiva")
    assert dupla["found"] is True and dupla["members"] == []

    fep = family.build("Ficha Evolutiva Pessoal")
    assert fep["found"] is True and fep["members"] == []


def test_golden_siglas_puras_resolvem_para_conceito_canonico():
    _exige_thesaurus()

    for sigla, expected_head in [
        ("CI", "curso intermissivo"),
        ("EV", "estado vibracional"),
        ("FEP", "fep"),
    ]:
        lk = service.lookup(sigla, [])
        assert lk["found"] is True, f"Sigla {sigla} deveria resolver no Thesaurus"
        assert lk["head"] == expected_head


def test_golden_acronimos_exis_e_prefixo_des_em_assedio():
    _exige_thesaurus()

    for term, expected_root in [("Proéxis", "proex"), ("Recéxis", "recex"), ("Ofiex", "ofiex")]:
        fam = family.build(term)
        assert fam["found"] is True and fam["root"] == expected_root
        lems = radical.lemmas(term, fam["members"])
        auto_same = [g["form"] for g in lems if not radical._needs_sense_check(g, fam["root"])]
        assert len(auto_same) >= 10

    ass = family.build("Assédio")
    assert ass["found"] is True and ass["root"] == "assed"
    lems = radical.lemmas("Assédio", ass["members"])
    by_key = {g["key"]: g for g in lems}
    assert "desassedio" in by_key
    assert radical._needs_sense_check(by_key["desassedio"], ass["root"]) is False
