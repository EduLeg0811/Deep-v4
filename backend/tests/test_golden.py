"""O golden set editorial (benchmarks/golden.json; STATUS, item 18) e a conferência `benchmark.py golden`."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import benchmark  # noqa: E402

GOLDEN = json.loads(benchmark.GOLDEN.read_text(encoding="utf-8"))


def test_o_golden_set_cobre_os_termos_do_banco_e_tem_chaves_validas():
    assert list(GOLDEN["termos"]) == [t for t, _ in benchmark.TERMS]
    assert isinstance(GOLDEN["tolerancia"], int) and GOLDEN["tolerancia"] >= 0
    for term, entry in GOLDEN["termos"].items():
        assert set(entry) == {"anotado", "naCanonica", "citados", "nota"}, term
        for key in entry["naCanonica"] + entry["citados"]:
            assert re.fullmatch(r"[a-z0-9_]+/[A-Za-z0-9_-]+", key), f"{term}: «{key}» não é obra/parágrafo"


@pytest.mark.parametrize(("row", "key"), [(101, "ec/101"), (101.0, "ec/101"), ("402:0-398", "ec/402"), (None, None)])
def test_a_chave_do_trecho_e_obra_e_paragrafo(row, key):
    assert benchmark.passage_key("ec", row) == key


def _pesquisa(tmp_path, canon, cited, term="Proéxis"):
    data = {"term": term, "result": {
        "canon": {"items": [{"indexId": "ec", "row": r} for r in canon]},
        "citations": [{"indexId": "ec", "row": r} for r in cited]}}
    path = tmp_path / f"{term}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _golden(**entry):
    return {"tolerancia": 0, "termos": {"Proéxis": {"anotado": True, "naCanonica": [], "citados": [], **entry}}}


def test_a_conferencia_acusa_trecho_perdido_e_respeita_a_tolerancia(tmp_path, capsys):
    path = _pesquisa(tmp_path, canon=[101, 102], cited=["102:0-50"])
    golden = _golden(naCanonica=["ec/101", "ec/103"], citados=["ec/102"])
    assert benchmark.cmd_golden([path], golden) == 1
    assert "ec/103" in capsys.readouterr().out
    assert benchmark.cmd_golden([path], golden, tolerance=1) == 0
    assert benchmark.cmd_golden([path], _golden(naCanonica=["ec/101"], citados=["ec/102"])) == 0


def test_termo_nao_anotado_ou_sem_pesquisa_nao_falha(tmp_path, capsys):
    path = _pesquisa(tmp_path, canon=[], cited=[])
    assert benchmark.cmd_golden([path], {"termos": {"Proéxis": {"anotado": False, "naCanonica": ["ec/1"]}}}) == 0
    golden = {"termos": {"Tenepes": {"anotado": True, "naCanonica": ["ec/1"], "citados": []}}}
    assert benchmark.cmd_golden([path], golden) == 0
    assert "Tenepes: anotado, mas sem pesquisa" in capsys.readouterr().out


def test_a_conferencia_le_as_canonicas_de_varios_conceitos_e_da_relacao(tmp_path):
    data = {"term": "Proéxis", "result": {"parts": [{"canon": {"items": [{"indexId": "ec", "row": 1}]}}],
                                          "relation": {"canon": {"items": [{"indexId": "lo", "row": 2}]}}}}
    row = benchmark.golden_check(data, {"naCanonica": ["ec/1", "lo/2", "dac/3"]})
    assert row["faltamNaCanonica"] == ["dac/3"]


def test_a_definologia_fixada_conta_pelo_paragrafo_do_verbete():
    fixada = {"indexId": "ec_wv", "row": "verbete:402", "number": "402"}
    data = {"term": "Paradireito", "result": {
        "canon": {"items": [fixada], "rated": [{"indexId": "ec_wv", "row": 398, "number": "402", "status": "repetido"}]},
        "citations": [fixada]}}
    row = benchmark.golden_check(data, {"naCanonica": ["ec_wv/398"], "citados": ["ec_wv/398"]})
    assert row["perdas"] == 0


def test_a_folha_de_anotacao_vira_o_golden_set():
    import golden_folha

    cab = golden_folha.COLUNAS
    aba = [["Termo:", "Proéxis", "", "busca léxica"], cab,
           ["ec/101", "EC", "", "texto", None, "—", "—", "x", "", "essencial"],
           ["lo/7", "LO", "", "texto", None, "—", "—", "", "X", None],
           ["dac/3", "DAC", "", "texto", None, "—", "—", None, None, None]]
    vazia = [["Termo:", "Tenepes", "", ""], cab, ["tnp/15", "", "", "", None, "sim", "sim", "", "", ""]]
    marcadas = golden_folha.marcas_da_folha({"Como anotar": [["guia"]], "Proéxis": aba, "Tenepes": vazia})
    assert marcadas == {"Proéxis": {"naCanonica": ["ec/101"], "citados": ["lo/7"], "nota": "ec/101: essencial"}}
    golden = json.loads(json.dumps(GOLDEN))
    assert golden_folha.aplicar(golden, marcadas) == ["Proéxis"]
    assert golden["termos"]["Proéxis"] == {"anotado": True, "naCanonica": ["ec/101"], "citados": ["lo/7"],
                                           "nota": "ec/101: essencial"}
    assert golden["termos"]["Tenepes"] == GOLDEN["termos"]["Tenepes"]
    with pytest.raises(SystemExit):
        golden_folha.aplicar(golden, {"Inexistente": marcadas["Proéxis"]})


def test_o_consenso_dos_juizes_grava_so_o_que_os_dois_marcaram():
    import golden_juiz

    chave = {"G1": {"termo": "Proéxis", "chave": "ec/1", "origem": "canonica"},
             "G2": {"termo": "Proéxis", "chave": "dac/2", "origem": "lexica"},
             "G3": {"termo": "Proéxis", "chave": "lo/3", "origem": "ambas"}}
    a = {"G1": {"essencial": True, "citar": True}, "G2": {"essencial": True, "citar": False},
         "G3": {"essencial": False, "citar": False}}
    b = {"G1": {"essencial": True, "citar": True}, "G2": {"essencial": False, "citar": False},
         "G3": {"essencial": False, "citar": False}}
    feito = golden_juiz.consenso(chave, a, b)["Proéxis"]
    assert feito["naCanonica"] == ["ec/1"] and feito["citados"] == ["ec/1"]
    assert feito["jaccard_essencial"] == 0.5 and feito["jaccard_citar"] == 1.0
    assert golden_juiz.kappa(chave, a, a, "essencial") == 1.0
    assert [golden_juiz._sim(v) for v in ("Sim", "não", "x", "talvez")] == [True, False, True, None]
