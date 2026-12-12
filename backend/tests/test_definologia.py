"""Definologia: sem verbete de título igual ao termo, vale o do termo-cabeça do Thesaurus; sentido mais longo."""
from app import steps
from app.rerank import sense_input
from app.thesaurus import service as th_service


class FakeTh:
    terms = {"proexis": {"term": "Proéxis"}}

    def __len__(self):
        return 1

    def resolve(self, key):
        return "proexis" if key in ("proexis", "proexis grupal", "proex") else None


def _ec(asked):
    def occurrences(q, sid, size, ordering="bm25", whole=0, variants=None):
        q = " | ".join([q, *variants]) if variants else q
        asked.append(q)
        if q == "Proéxis":
            return {"results": [{"title": "Proéxis", "text": "**Definologia**. A proéxis é a programação.",
                                 "metadata": {"title": "Proéxis", "numverb": 77}}]}
        return {"results": []}
    return occurrences


def test_definologia_pelo_termo_cabeca(monkeypatch):
    asked: list[str] = []
    monkeypatch.setattr(th_service, "current", lambda: FakeTh())
    monkeypatch.setattr(steps.ms, "occurrences", _ec(asked))
    d = steps.find_definologia("Proex", "Proex")
    assert d and d["numero"] == 77 and d["matchedTitle"] == "Proéxis" and d["text"].startswith("A proéxis")
    assert asked[0] == "Proex"  # o próprio termo primeiro


def test_definologia_do_proprio_termo_sem_marca(monkeypatch):
    monkeypatch.setattr(th_service, "current", lambda: FakeTh())
    monkeypatch.setattr(steps.ms, "occurrences", _ec([]))
    d = steps.find_definologia("Proéxis", "Proéxis")
    assert d and "matchedTitle" not in d


def test_sentido_de_referencia_mais_longo():
    sense = "palavra " * 400
    out = sense_input("Proéxis", sense)
    body = out.split("Sentido técnico de referência: ", 1)[1]
    assert 1400 <= len(body) <= 1510 and body.endswith("[…]")
