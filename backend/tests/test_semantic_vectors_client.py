"""Cliente das rotas de vetores do MainServer (ADR 0004, fase 2): `vectors`, `embed` e `semantic_overview(vector=…)`."""
import base64
import contextvars

import numpy as np

from app import mainserver as ms
from app import mainserver_cache as ms_cache


def _vec(*xs: float) -> np.ndarray:
    v = np.asarray(xs, dtype=np.float32)
    return v / np.linalg.norm(v)


def _fake(monkeypatch):
    calls: list[tuple[str, dict]] = []

    def post(url, json, timeout):
        calls.append((url.rsplit("/", 1)[-1], json))
        if url.endswith("/vectors"):
            return {"items": [
                {**it, "vector": ms.encode_vector(_vec(it["row"], 1, 0)) if it["row"] < 100 else None,
                 **({} if it["row"] < 100 else {"error": "parágrafo sem vetor no índice"})}
                for it in json["items"]]}
        if url.endswith("/embed"):
            return {"vectors": [ms.encode_vector(_vec(len(t), 1, 1)) for t in json["texts"]]}
        return {"groups": [], "echo": json}

    monkeypatch.setattr(ms, "_check", lambda res, label: res)
    monkeypatch.setattr(ms._session, "post", post)
    return calls


def _in_mode(mode: str, fn):
    def run():
        ms_cache.cache_decisions(mode)
        return fn()
    return contextvars.copy_context().run(run)


def test_vectors_decodifica_e_guarda_por_paragrafo(monkeypatch):
    calls = _fake(monkeypatch)
    first = _in_mode("use", lambda: ms.vectors([("LO", 3), ("lo", 3), ("lo", 200)]))
    assert np.allclose(first[("lo", 3)], _vec(3, 1, 0), atol=1e-3)
    assert first[("lo", 200)] is None
    assert calls[0][1]["items"] == [{"sourceId": "lo", "row": 3}, {"sourceId": "lo", "row": 200}]
    again = _in_mode("use", lambda: ms.vectors([("lo", 3), ("lo", 200), ("dac", 5)]))
    assert calls[1][1]["items"] == [{"sourceId": "dac", "row": 5}]  # o resto veio do cache, o «sem vetor» também
    assert again[("lo", 200)] is None and again[("dac", 5)] is not None


def test_embed_mantem_a_ordem_e_usa_o_cache(monkeypatch):
    calls = _fake(monkeypatch)
    out = _in_mode("use", lambda: ms.embed(["ab", "c", "ab"]))
    assert len(out) == 3 and np.allclose(out[0], out[2])
    _in_mode("use", lambda: ms.embed(["c", "def"]))
    assert [c[1]["texts"] for c in calls] == [["ab", "c"], ["def"]]


def test_overview_com_vetor_nao_expande_a_consulta(monkeypatch):
    calls = _fake(monkeypatch)
    _in_mode("off", lambda: ms.semantic_overview("termo", 10, 0.5, use_rag=True, vector=_vec(1, 2, 3)))
    sent = calls[0][1]
    assert sent["useRagContext"] is False and sent["vectorStoreIds"] == []
    assert np.allclose(np.frombuffer(base64.b64decode(sent["vector"]), dtype="<f2"), _vec(1, 2, 3),
                       atol=1e-3)
    _in_mode("off", lambda: ms.semantic_overview("termo", 10, 0.5, use_rag=True))
    assert "vector" not in calls[1][1] and calls[1][1]["useRagContext"] is True
