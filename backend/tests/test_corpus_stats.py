"""Acesso ao corpus pelo MainServer (thesaurus/corpus_stats.py), com uma sessão HTTP falsa: paginação, cache e lotes."""
from app.thesaurus import corpus_stats
from app.thesaurus.corpus_stats import CorpusStats


class _Res:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class FakeSession:
    """O MainServer em memória: duas páginas de vocabulário, três de parágrafos e contagens de frases."""

    def __init__(self):
        self.calls: list[tuple[str, dict]] = []

    def get(self, url, params=None, timeout=None):
        path = url.split("8000", 1)[1]
        self.calls.append((path, params or {}))
        if path == "/api/lexical/sources":
            return _Res({"sources": [{"indexId": "LO", "recordCount": 10}, {"indexId": "dac", "recordCount": 5}]})
        if path == "/api/lexical/vocab":
            pages = {"": {"words": [["recin", 7], ["recexis", 4]], "nextAfter": "recexis"},
                     "recexis": {"words": [["recinologia", 2], ["proexis", 9]], "nextAfter": None}}
            return _Res(pages[params["after"]])
        if path == "/api/lexical/paragraphs":
            after = params["afterId"]
            rows = [{"sourceId": "lo", "title": f"t{after + k}", "text": f"p{after + k}"} for k in (1, 2)]
            return _Res({"results": rows, "nextAfterId": after + 2 if after < 4 else None})
        raise AssertionError(path)

    def post(self, url, json=None, timeout=None):
        path = url.split("8000", 1)[1]
        self.calls.append((path, json))
        if path == "/api/lexical/counts":
            return _Res({"counts": {f: len(f) for f in json["forms"]}})
        if path == "/api/lexical/occurrences":
            page = int(json["cursor"] or 0)
            return _Res({"results": [{"text": f"o{page}-{k}"} for k in range(3)], "totalFound": 7,
                         "nextCursor": str(page + 1) if page < 2 else ""})
        raise AssertionError(path)


def _stats():
    cs = CorpusStats("http://x:8000/")
    cs._session = FakeSession()
    return cs


def test_vocabulario_em_paginas_e_em_cache():
    cs = _stats()
    assert cs.vocab() == {"recin": 7, "recexis": 4, "recinologia": 2, "proexis": 9}
    cs.vocab()
    assert sum(1 for p, _ in cs._session.calls if p == "/api/lexical/vocab") == 2  # duas páginas, uma vez só
    assert cs.words_with_prefix("recin") == ["recin", "recinologia"]
    assert cs.words_with_prefix("zzz") == []


def test_contagens_palavra_pelo_vocabulario_frase_pelo_servidor(monkeypatch):
    monkeypatch.setattr(corpus_stats, "_BATCH", 2)
    cs = _stats()
    out = cs.doc_counts(["recin", "a b", "c d", "e f", "nada", "recin"])
    assert out == {"recin": 7, "a b": 3, "c d": 3, "e f": 3, "nada": 0}
    posts = [j["forms"] for p, j in cs._session.calls if p == "/api/lexical/counts"]
    assert posts == [["a b", "c d"], ["e f"]]  # só as frases, em lotes
    assert cs.doc_counts(["a b"])["a b"] == 3 and len([p for p, _ in cs._session.calls if p == "/api/lexical/counts"]) == 2


def test_totais_e_recorte_por_obra():
    cs = _stats()
    assert cs.total_docs == 15
    assert cs.scope_docs([]) == 15 and cs.scope_docs(["lo"]) == 10  # a obra sem distinguir maiúsculas
    assert cs.scoped_counts(["recin"], ["lo"]) == {"recin": 5}
    assert cs.scoped_counts(["recin"], []) == {"recin": 7}  # sem recorte: o vocabulário


def test_paragrafos_em_paginas():
    assert [t for _, t, _ in _stats().iter_texts(["lo"])] == ["t1", "t2", "t3", "t4", "t5", "t6"]


def test_textos_com_as_formas_ate_o_limite():
    cs = _stats()
    seen: list[float] = []
    out = cs.matching_texts(["recin", "recins"], limit=7, on_progress=seen.append)
    assert out == ["o0-0", "o0-1", "o0-2", "o1-0", "o1-1", "o1-2", "o2-0"]
    assert seen[-1] == 1.0 and cs.last_total == 7
    first = next(j for p, j in cs._session.calls if p == "/api/lexical/occurrences")
    assert first["term"] == "recin" and first["variants"] == ["recins"]
    assert cs.matching_texts([]) == []
