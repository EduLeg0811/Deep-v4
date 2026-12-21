"""Painel de citações: o entorno do trecho citado na ordem do corpus (corpus_context)."""
from app import corpus_context as cc, corpus_gate

# obra «lo-tab» com ids globais a partir de 101 (parágrafo 1 = id 101)
PARAS = [{"id": 100 + i, "sourceId": "lo-tab", "paragraph": i, "title": f"T{i}", "text": f"texto {i}"} for i in range(1, 21)]


def _fake(monkeypatch, paras=PARAS):
    cc._first.clear()
    monkeypatch.setattr(corpus_gate.ms, "paragraphs", lambda sid, after, limit: [p for p in paras if p["id"] > after][:limit])


def test_row_formats():
    assert cc.parse_row(6610) == (6610, None)
    assert cc.parse_row("402:0-398") == (402, (0, 398))
    assert cc.parse_row("15") == (15, None)
    assert cc.parse_row("verbete:402") is None and cc.parse_row(None) is None and cc.parse_row(0) is None


def _atual() -> str:
    return corpus_gate.ms.corpus_fingerprint()


def test_entorno_nos_dois_lados(monkeypatch):
    _fake(monkeypatch)
    out = cc.context("lo-tab", 10, 2, revision=_atual())
    assert out["available"] and [p["paragraph"] for p in out["paragraphs"]] == [8, 9, 10, 11, 12]
    assert [p["cited"] for p in out["paragraphs"]] == [False, False, True, False, False]
    assert [p["paragraph"] for p in cc.context("lo-tab", 1, 3, revision=_atual())["paragraphs"]] == [1, 2, 3, 4]
    assert cc.context("lo-tab", "5:3-9", 0, revision=_atual())["span"] == [3, 9]


def test_ec_all_envia_id_nativo_dos_paragrafos_inclusive_os_unidos(monkeypatch):
    paras = [{**p, "sourceId": "ec-all", "recordId": f"ec-all:v{p['paragraph']}:definologia"} for p in PARAS]
    _fake(monkeypatch, paras)
    monkeypatch.setattr(cc.ms, "confirmed_fingerprint", lambda *_: "rev")
    monkeypatch.setattr(cc.ms, "lexical_catalog", lambda: {"ids": {"ec-all"}})
    out = cc.context("ec-all", "10:0-5", 1, extra=[15], revision="rev", record_id="ec-all:v10:definologia")
    assert out["span"] == [0, 5]
    assert [p["recordId"] for p in out["paragraphs"]] == [f"ec-all:v{n}:definologia" for n in (9, 10, 11, 15)]
    assert [p["text"] for p in out["paragraphs"]] == [f"texto {n}" for n in (9, 10, 11, 15)]


def test_sem_posicao_ou_numero_que_nao_bate(monkeypatch):
    _fake(monkeypatch)
    assert not cc.context("lo-tab", "verbete:3", revision=_atual())["available"]
    _fake(monkeypatch, [{**p, "paragraph": p["paragraph"] + 10} if p["paragraph"] > 5 else p for p in PARAS])
    assert not cc.context("lo-tab", 10, 1, revision=_atual())["available"]  # numeração com buraco: não arrisca


def test_citacao_de_outra_revisao_ou_de_outro_registro_nao_abre(monkeypatch):
    """A posição (`row`) só vale na revisão em que o trecho foi lido; na mesma revisão, o `recordId` do trecho tem de
    ser exatamente o do parágrafo na posição. A fonte fora do catálogo não chega ao MainServer."""
    com_id = [{**p, "recordId": f"lo:tab:{p['paragraph']:04X}"} for p in PARAS]
    _fake(monkeypatch, com_id)
    atual = _atual()
    assert cc.context("lo-tab", 10, 1)["reason"] == cc.SEM_REVISAO  # citação histórica, sem revisão
    assert cc.context("lo-tab", 10, 1, revision="revisao-antiga")["reason"] == cc.OUTRA_REVISAO
    assert cc.context("lo-tab", 10, 1, revision=atual, record_id="lo:tab:000A")["available"]  # o caso válido
    assert cc.context("lo-tab", 10, 1, revision=atual, record_id="lo:tab:0063")["reason"] == cc.OUTRO_REGISTRO
    assert cc.context("lo", 10, 1, revision=atual)["reason"] == cc.FORA_DO_CATALOGO

    _fake(monkeypatch)  # o corpus não devolve o ID nativo na posição: não dá para confirmar o trecho citado
    assert cc.context("lo-tab", 10, 1, revision=atual, record_id="lo:tab:000A")["reason"] == cc.OUTRO_REGISTRO
    # trecho sem ID nativo, lido na revisão confirmada: a posição vale
    assert cc.context("lo-tab", 10, 1, revision=atual)["available"]


class _Servidor:
    """O MainServer de mentira: `/api/lexical/sources` responde a revisão de `self.revisao` (None: fora do ar). O
    catálogo em cache do cliente fica com a revisão que o teste semeou."""

    def __init__(self, monkeypatch, revisao: str | None):
        from app import mainserver as ms

        self.revisao, self.consultas = revisao, 0
        catalogo = ms.lexical_catalog()
        self.fontes = [{"indexId": i} for i in sorted(catalogo["ids"])]
        monkeypatch.setattr(ms._session, "get", self.get)

    def get(self, url, **_kw):
        import requests

        if not url.endswith("/api/lexical/sources"):
            raise AssertionError(f"chamada inesperada: {url}")
        self.consultas += 1
        if self.revisao is None:
            raise requests.ConnectionError("fora do ar")
        servidor = self

        class Resposta:
            ok, status_code = True, 200

            def json(self):
                return {"sources": servidor.fontes, "documents": [], "corpusFingerprint": servidor.revisao}
        return Resposta()


def _cache_com(monkeypatch, revisao: str):
    import time

    from app import mainserver as ms

    data = {**ms.lexical_catalog(), "corpusFingerprint": revisao}
    monkeypatch.setattr(ms, "_catalog", {"at": time.monotonic(), "data": data})


def test_revisao_confirmada_no_mainserver_e_nao_no_cache(monkeypatch, revisao_no_mainserver):
    """O cache comum ainda diz `rev-antiga`, o MainServer já está em `rev-nova`: a posição antiga não abre, sem limpar o
    cache à mão; a da revisão nova abre. Sem o MainServer, não abre."""
    from app import mainserver as ms

    _fake(monkeypatch)
    _cache_com(monkeypatch, "rev-antiga")
    servidor = _Servidor(monkeypatch, "rev-nova")
    out = cc.context("lo-tab", 10, 1, revision="rev-antiga")  # sem ID nativo: só a revisão protege
    assert not out["available"] and out["reason"] == cc.OUTRA_REVISAO
    assert ms.corpus_fingerprint() == "rev-nova"  # a confirmação renovou o cache comum
    assert cc.context("lo-tab", 10, 1, revision="rev-nova")["available"]
    assert servidor.consultas >= 3  # antes e depois da leitura

    servidor.revisao = None
    out = cc.context("lo-tab", 10, 1, revision="rev-nova")
    assert not out["available"] and out["reason"] == cc.SEM_CONFIRMACAO


def test_troca_de_revisao_durante_a_leitura_descarta_o_entorno(monkeypatch, revisao_no_mainserver):
    _cache_com(monkeypatch, "rev-a")
    servidor = _Servidor(monkeypatch, "rev-a")
    cc._first.clear()

    def ler(sid, after, limit):
        servidor.revisao = "rev-b"  # o corpus troca enquanto os parágrafos são lidos
        return [p for p in PARAS if p["id"] > after][:limit]
    monkeypatch.setattr(corpus_gate.ms, "paragraphs", ler)
    out = cc.context("lo-tab", 10, 1, revision="rev-a")
    assert not out["available"] and out["reason"] == cc.MUDOU_NA_LEITURA


def test_record_id_esperado_e_ausente_no_retorno_nao_abre(monkeypatch, revisao_no_mainserver):
    _cache_com(monkeypatch, "rev-a")
    _Servidor(monkeypatch, "rev-a")
    _fake(monkeypatch)  # os parágrafos vêm sem recordId
    out = cc.context("lo-tab", 10, 1, revision="rev-a", record_id="lo:tab:000A")
    assert not out["available"] and out["reason"] == cc.OUTRO_REGISTRO
    _fake(monkeypatch, [{**p, "recordId": f"lo:tab:{p['paragraph']:04X}"} for p in PARAS])
    assert cc.context("lo-tab", 10, 1, revision="rev-a", record_id="lo:tab:000A")["available"]


def test_falha_do_mainserver_na_leitura_deixa_o_entorno_indisponivel(monkeypatch):
    import requests

    cc._first.clear()

    def fora(*_a, **_k):
        raise requests.ConnectTimeout("tempo esgotado")
    monkeypatch.setattr(corpus_gate.ms, "paragraphs", fora)
    out = cc.context("lo-tab", 10, 1, revision=_atual())
    assert not out["available"] and out["reason"] == cc.SEM_LEITURA
