"""Invariantes das pesquisas salvas (sem rede): grafos sem conceitos duplicados nem ligações quebradas,
listas léxicas dentro do N pedido, trechos semânticos sem o termo literal.

Roda sempre sobre as pesquisas de exemplo em tests/fixtures/reports (um termo, vários conceitos em cada
modo). Com DEEPRESEARCH_CHECK_REPORTS=1, confere também as pesquisas locais em reports/."""
import json
import os
from pathlib import Path

import pytest

from app.associations import _key
from app.config import REPORTS_DIR
from app.textutil import contains_term, norm, term_regexes

DIRS = [Path(__file__).parent / "fixtures" / "reports"]
if os.getenv("DEEPRESEARCH_CHECK_REPORTS") == "1":
    DIRS.append(REPORTS_DIR)
RESULTS = sorted(p for d in DIRS for p in d.glob("*/result.json"))
GRAPHS = sorted(p for d in DIRS for p in d.glob("*/graph.json"))


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.skipif(not GRAPHS, reason="nenhum grafo salvo")
@pytest.mark.parametrize("path", GRAPHS, ids=[p.parent.name for p in GRAPHS])
def test_grafo_consistente(path):
    g = _load(path)
    ids = [n["id"] for n in g["nodes"]]
    assert len(ids) == len(set(ids)), "ids de nó repetidos"
    res_file = path.parent / "result.json"
    parts = ((_load(res_file).get("result") or {}).get("multi") or {}).get("parts") if res_file.exists() else None
    assert sum(1 for n in g["nodes"] if n["level"] == 0) == (len(parts) if parts else 1), "deve haver um único termo central (um por conceito, se multi)"
    names: dict[str, str] = {}
    for n in g["nodes"]:
        for name in [n["label"]] + (n.get("aliases") or []):
            k = _key(norm(name))
            assert k not in names or names[k] == n["id"], f"conceito em dois nós: {name} ({names.get(k)}, {n['id']})"
            names[k] = n["id"]
    idset = set(ids)
    for link in g["links"]:
        assert link["source"] in idset and link["target"] in idset, f"ligação quebrada: {link}"
        assert link["source"] != link["target"], "ligação de um nó com ele mesmo"
    clusters = {c["id"] for c in g.get("clusters") or []}
    for n in g["nodes"]:
        if n["level"] > 0 and clusters:
            assert n.get("cluster") in clusters, f"tema inexistente em {n['label']}"


@pytest.mark.skipif(not RESULTS, reason="nenhuma pesquisa salva")
@pytest.mark.parametrize("path", RESULTS, ids=[p.parent.name for p in RESULTS])
def test_pesquisa_consistente(path):
    data = _load(path)
    if data.get("status") != "done":
        pytest.skip(f"pesquisa {data.get('status')}")
    res, st = data["result"], data["settings"]
    lex = res.get("lexical") or {}
    for src in lex.get("sources") or []:
        assert 0 < src["shown"] <= st["lexicalPerSource"], src["label"]
        assert src["shown"] <= src["total"], src["label"]
        assert sorted(it["rank"] for it in src["items"]) == list(range(1, src["shown"] + 1)), src["label"]
    pats = term_regexes(data["query"])
    for it in (res.get("semantic") or {}).get("items") or []:
        assert not contains_term(it["text"], pats), f"semântico com o termo literal: {it['title']}"


def test_sinonimia_antiga_vira_sinonimologia_e_a_atual_fica():
    from app.prompts import legacy_modules

    old = {"sinonimia": {"label": "Sinonímia", "content": "01. Proéxis [T2]", "citations": ["T2"]}}
    assert list(legacy_modules(old)) == ["sinonimologia"] and legacy_modules(old)["sinonimologia"]["label"] == "Sinonimologia"
    # a de hoje (Terminologia, só a palavra), numa pesquisa em que a Sinonimologia não saiu: continua Sinonímia
    now = {"sinonimia": {"label": "Sinonímia", "content": "01. Programação existencial", "error": None},
           "definicao_lexicografica": {"content": "d"}}
    assert legacy_modules(now) is now
