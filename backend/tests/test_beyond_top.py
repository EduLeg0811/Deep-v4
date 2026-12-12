"""Funil além do top do BM25: abaixo dos primeiros, só entram parágrafos com sinal de definição."""
from .test_pipeline_offline import FakeMS, _row, _run


class DeepMS(FakeMS):
    def __init__(self, total=150):
        super().__init__()
        self.sizes: list[int] = []
        self.total = total

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        if sid == "ec":
            return {"totalFound": 0, "results": []}
        self.sizes.append(size)
        rows = [_row(sid, i, "outra coisa") for i in range(1, 151)]
        rows[119]["text"] = "**Definologia**. A proéxis é a programação existencial."  # linha 120
        rows[129]["title"] = "Proéxis grupal"  # linha 130: o termo no título
        rows[139]["text"] = "Texto com a **proéxis** em destaque."  # linha 140: o termo em negrito
        return {"totalFound": self.total, "results": rows[:min(size, self.total)]}


def test_termo_frequente_paragrafos_que_definem_entram_mesmo_abaixo_do_top(tmp_path, monkeypatch):
    fake = DeepMS(total=5000)  # acima dos avaliados por obra: o BM25 corta, e abaixo do corte só vem o que define
    job = _run(tmp_path, monkeypatch, fake, aiPool=100)
    assert job.status == "done", job.error
    assert 200 in fake.sizes  # a busca olhou além dos 100
    reading = job.result["reading"]
    assert reading["candidates"] == 2 * (100 + 3)  # por obra: os 100 primeiros e os 3 com sinal
    assert reading["beyondTop"] == 6


def test_obra_que_cabe_no_ajuste_a_ia_avalia_todos_os_paragrafos(tmp_path, monkeypatch):
    fake = DeepMS(total=150)
    job = _run(tmp_path, monkeypatch, fake, aiPool=150)
    assert job.status == "done", job.error
    reading = job.result["reading"]
    assert reading["candidates"] == 2 * 150  # nenhum corte pelo BM25
    assert not reading.get("beyondTop")


def test_obra_acima_do_ajuste_avalia_os_primeiros_e_os_que_definem(tmp_path, monkeypatch):
    fake = DeepMS(total=150)
    job = _run(tmp_path, monkeypatch, fake, aiPool=100)
    assert job.status == "done", job.error
    assert job.result["reading"]["candidates"] == 2 * (100 + 3)
    assert not any("teto de" in w for w in job.result.get("warnings") or [])


def test_teto_somado_que_corta_vira_aviso(tmp_path, monkeypatch):
    fake = DeepMS(total=150)  # aiTotal 200, 2 obras: cada uma fica com 100, abaixo dos 150 pedidos
    job = _run(tmp_path, monkeypatch, fake, aiPool=150, aiTotal=200)
    assert job.status == "done", job.error
    warn = [w for w in job.result.get("warnings") or [] if "teto de 200" in w]
    assert len(warn) == 1 and "no máximo 100" in warn[0] and "em vez de 150" in warn[0]


def test_maximo_de_trechos_acima_de_60_e_respeitado(tmp_path, monkeypatch):
    fake = DeepMS(total=150)
    job = _run(tmp_path, monkeypatch, fake, lexicalPerSource=100)
    assert job.status == "done", job.error
    assert [s["shown"] for s in job.result["lexical"]["sources"]] == [100, 100]


def test_com_800_avaliados_a_busca_olha_ate_1600(tmp_path, monkeypatch):
    fake = DeepMS(total=5000)
    job = _run(tmp_path, monkeypatch, fake, aiPool=800)
    assert job.status == "done", job.error
    assert 1600 in fake.sizes  # abaixo dos 800, a busca dos que definem cobre as posições 801 a 1.600
