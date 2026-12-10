from app import graph, graph_ai, graph_extract


class _Th:
    """Thesaurus mínimo: cabeças, flexões e origens."""
    max_words = 3
    terms = {
        "dividas": {"term": "Dívidas", "docs": 27, "origins": ["lo"]},
        "divida": {"term": "Dívida", "docs": 30, "origins": ["lo"]},
        "banco de dados": {"term": "Banco de Dados", "docs": 74, "origins": ["ec", "glossary"]},
        "credores": {"term": "Credores", "docs": 123, "origins": ["lo"]},
        "voce": {"term": "Você", "docs": 6831, "origins": ["lo"]},
    }
    head_of = {"credor": "credores"}

    def __len__(self):
        return len(self.terms)

    def resolve(self, norm):
        return norm if norm in self.terms else self.head_of.get(norm)

    def is_field_term(self, norm):
        return any(o != "lo" for o in self.terms.get(norm, {}).get("origins", []))


def _paras(*texts):
    return [{"id": str(i), "text": t, "ref": {"sourceId": "lo", "title": f"T{i}"}} for i, t in enumerate(texts)]


def test_concepts_from_thesaurus(monkeypatch):
    from app.thesaurus import service
    monkeypatch.setattr(service, "current", lambda: _Th())
    paras = _paras(
        "O livro dos credores lista as dívidas com cada credor. Você anota no banco de dados.",
        "As dívidas do livro dos credores e o banco de dados pessoal. Você revisa.",
        "Uma dívida antiga no livro dos credores.",
    )
    out = graph_extract.thesaurus_concepts("livro dos credores", paras, set())
    labels = [c["term"] for c in out]
    assert "Banco de Dados" in labels  # n-grama inteiro, não «banco» e «dados»
    assert sum(1 for t in labels if t.startswith("Dív")) == 1  # flexões viram um só conceito
    assert "Credores" not in labels  # palavra do próprio termo
    assert "Você" not in labels  # frequente demais no corpus
    assert all(c["kinds"] == ["conceito"] for c in out)
    assert next(c for c in out if c["term"] == "Banco de Dados")["snippet"]


def test_evidence_prefers_sentence_with_both():
    paras = _paras("Primeira frase sem nada. A tenepes ajuda o livro dos credores. Outra frase.")
    pool = [(p, graph.keystr(p["text"])) for p in paras]
    ev = graph_ai.pair_evidence(["livr d credor"], ["tenep"], pool)
    assert ev["text"] == "A tenepes ajuda o livro dos credores."
    assert ev["ref"]["title"] == "T0"


def test_evidence_joins_nearest_sentences():
    paras = _paras("O livro dos credores é pessoal. Nada aqui. A tenepes é diária.")
    pool = [(p, graph.keystr(p["text"])) for p in paras]
    ev = graph_ai.pair_evidence(["livr d credor"], ["tenep"], pool)
    assert "[…]" in ev["text"] and "tenepes" in ev["text"]


def test_name_relations(monkeypatch):
    asked = {}

    def decide(_input, questions):
        asked["q"] = questions
        return [{"choice": "instrumento"}, {"type": "refusal"}]

    monkeypatch.setattr(graph.ms, "decide", decide)
    paras = _paras("A tenepes ajuda o livro dos credores e o grupocarma.", "Sem relação.")
    pool = [(p, graph.keystr(p["text"])) for p in paras]
    links = [{"source": "livr d credor", "target": "tenep", "weight": 1, "type": "árvore"},
             {"source": "livr d credor", "target": "grupocarm", "weight": 1, "type": "árvore"},
             {"source": "livr d credor", "target": "ofiex", "weight": 1, "type": "árvore"}]  # sem trecho: não pergunta
    labels = {"livr d credor": "livro dos credores", "tenep": "Tenepes", "grupocarm": "Grupocarma", "ofiex": "Ofiex"}
    forms = {k: [k] for k in labels}
    graph.name_relations("livro dos credores", "", links, labels, forms, pool)
    assert len(asked["q"]) == 2
    assert "«Tenepes» é meio, técnica ou recurso para «livro dos credores»" in [
        c["description"] for c in asked["q"][0]["choices"]]
    assert links[0]["relation"] == "instrumento" and links[0]["evidence"]["text"].startswith("A tenepes")
    assert "relation" not in links[1] and "relation" not in links[2]


def test_name_relations_reaproveita_relacoes_do_dossie(monkeypatch):
    from app import graph, mainserver as ms

    dossie_md = (
        "### Relações conceituais\n"
        "- **Psicossoma:** **parte de** — o paracérebro é o cérebro extrafísico do psicossoma. [T1]\n"
    )
    called = []
    monkeypatch.setattr(ms, "decide", lambda *a, **k: (called.append(a), [{"choice": "afinidade"}])[1])
    links = [{"source": "paracerebro", "target": "psicossoma"}]
    labels = {"paracerebro": "Paracérebro", "psicossoma": "Psicossoma"}
    forms = {"paracerebro": ["paracerebro"], "psicossoma": ["psicossoma"]}
    graph.name_relations("paracérebro", "", links, labels, forms, [], root_key="paracerebro", dossie=dossie_md)
    assert called == []  # não gastou Decisions API porque já veio tipado do Dossiê
    assert links[0]["relation"] == "parte"
    assert links[0]["evidence"]["ref"]["source"] == "Dossiê"
