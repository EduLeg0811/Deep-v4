"""Duração típica aprendida e estimativa do andamento das etapas sem medida por dentro."""
from app import durations
from app.pipeline import Job


def test_typical_comeca_no_padrao_e_aprende_pela_media_movel():
    assert durations.typical("dossie:m:low", 25_000) == 25_000
    durations.record("dossie:m:low", 40_000)
    assert durations.typical("dossie:m:low", 25_000) == 40_000  # 1ª medição vale inteira
    durations.record("dossie:m:low", 20_000)
    assert durations.typical("dossie:m:low", 25_000) == 34_000  # 0,7 × 40 000 + 0,3 × 20 000
    durations._cache = None  # relê do arquivo
    assert durations.typical("dossie:m:low", 25_000) == 34_000


def test_estimate_parte_do_marco_e_some_com_medida_real_ou_fim_da_etapa():
    job = Job("x", {})
    job.step("grafo", "running", "")
    job.progress("grafo", 0.2)
    job.estimate("grafo", 0.1, 5000, to=0.6)  # marco atrás do andamento: parte de onde já está
    s = next(s for s in job.steps if s["id"] == "grafo")
    assert s["estimate"]["from"] == 0.2 and s["estimate"]["to"] == 0.6 and s["estimate"]["typicalMs"] == 5000
    job.progress("grafo", 0.3)
    assert "estimate" not in s
    job.estimate("grafo", 0.4, 5000)
    job.step("grafo", "done", "ok")
    assert "estimate" not in s and "progress" not in s


def test_pill_nunca_recua_ao_refazer_a_estimativa(monkeypatch):
    from app import pipeline

    clock = [1_000.0]
    monkeypatch.setattr(pipeline.time, "time", lambda: clock[0])
    job = Job("x", {})
    job.step("modulos", "running", "")
    job.estimate("modulos", 0.0, 10_000)  # 10 s típicos
    clock[0] += 5.0  # metade do tempo: o pill está em 0,95 × 0,45 = 0,4275
    s = next(s for s in job.steps if s["id"] == "modulos")
    job.estimate("modulos", 1 / 11, 5_000)  # 1ª seção pronta (0,09): parte de 0,4275, não de 0,09
    assert abs(s["estimate"]["from"] - 0.4275) < 1e-3
    job.progress("modulos", 0.2)  # medida real atrás do pill: fica onde estava
    assert abs(s["progress"] - 0.4275) < 1e-3 and "estimate" not in s


def test_gravacoes_atomicas_uma_falha_no_meio_deixa_o_arquivo_anterior_inteiro(tmp_path, monkeypatch):
    """STATUS, item 26: as durações típicas e a tabela de grafias se gravam por `storage.write_text_atomic`."""
    from app import storage
    from app.thesaurus import hyphen

    durations.record("k", 1000)
    antes = durations.PATH.read_text(encoding="utf-8")
    tabela = tmp_path / "grafias.json"
    tabela.write_text('{"signature": "velha", "forms": {}}', encoding="utf-8")
    monkeypatch.setattr(hyphen, "TABLE_PATH", tabela)
    monkeypatch.setattr(hyphen, "_table", None)
    monkeypatch.setattr(hyphen, "build_table", lambda th: {"x": {"display": "X"}})

    def falha(tmp, path):
        tmp.unlink()
        raise OSError("disco cheio")

    monkeypatch.setattr(storage, "replace_atomic", falha)
    durations.record("k", 5000)
    assert hyphen.table(_Th()) == {"x": {"display": "X"}}
    assert durations.PATH.read_text(encoding="utf-8") == antes
    assert tabela.read_text(encoding="utf-8") == '{"signature": "velha", "forms": {}}'
    assert sorted(p.name for p in tmp_path.iterdir() if p.name != "durations.json") == ["grafias.json"]


class _Th(dict):
    meta: dict = {}
