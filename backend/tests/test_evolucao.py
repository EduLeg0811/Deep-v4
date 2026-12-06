"""Regressões determinísticas da entrega de evolução."""
from copy import deepcopy

from app import config, corpus_integrity, research_compare
from tools import proposition_pilot
from app.bot import editorial
from app.bot.mini_funnel import fuse_candidates


def test_comparacao_ignora_rotulo_local_e_distingue_mudancas():
    source = {"id": "T1", "indexId": "a", "row": 7, "text": "Há repouso."}
    item = {"titulo": "Condição", "texto": "Em repouso [T1].", "citacoes": ["T1"], "sustentacao": "conferida"}
    old = {"id": "old", "term": "Consciência", "settings": {"sources": ["a"]},
           "result": {"citations": [source], "blocos": {"Consciência": {"efeitos": {"itens": [item]}}}}}
    new = deepcopy(old)
    new["id"] = "new"
    row = new["result"]["blocos"]["Consciência"]["efeitos"]["itens"][0]
    row.update(texto="Em repouso [T4].", citacoes=["T4"])
    new["result"]["citations"][0]["id"] = "T4"
    assert not research_compare.compare(old, new)["events"]
    new["result"]["citations"][0]["indexId"] = "b"
    assert research_compare.compare(old, new)["events"][0]["changes"] == ["fontes"]
    row["texto"] = "Em movimento [T4]."
    assert research_compare.compare(old, new)["events"][0]["changes"] == ["conclusao", "fontes"]


def test_relato_editorial_idempotente_preserva_a_resposta(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path)
    chat = {"id": "chat", "sources": ["a"], "messages": [{"role": "user", "content": "Qual a condição?"},
            {"role": "assistant", "content": "Em repouso [T1].", "citations": ["T1"],
             "publishedClaims": [{"id": "c1", "text": "Em repouso [T1].", "citations": ["T1"]}]}]}
    sources = [{"id": "T1", "indexId": "a", "row": 7, "text": "Há repouso."}]
    got = editorial.submit(chat, sources, 1, "c1", "fonte_inadequada", "§9")
    again = editorial.submit(chat, sources, 1, "c1", "fonte_inadequada", "§9")
    reviewed = editorial.review(got["id"], "aprovado", "Conferir também a seção de condições.")
    assert got == again and len(editorial.list_reports()) == 1
    assert reviewed["regression"]["suggestedPassage"] == "§9"
    assert chat["messages"][1]["content"] == "Em repouso [T1]."


def test_integridade_identifica_tres_divergencias():
    report = corpus_integrity.diagnosis(
        {"indexId": "a", "recordCount": 2, "sourceRevision": "2"},
        {"sourceRows": 2, "sourceRevision": "1"},
        [{"paragraph": 2, "text": ""}, {"paragraph": 4, "text": "Em repouso."}],
        [{"id": "T1", "row": 3, "text": "Em repouso."}],
    )
    assert report["pageUnknown"] == 2
    assert report["vector"] == "indice_vetorial_desatualizado"
    assert report["issues"] == [{"type": "texto_vazio", "row": "2"}]
    assert report["citations"][0]["status"] == "renumerada" and report["citations"][0]["matches"] == ["4"]


def test_fusao_registra_origens_sem_exceder_orcamento():
    lex = [{"indexId": "a", "row": i, "text": f"lex {i}"} for i in range(3)]
    sem = [{"indexId": "a", "row": 2, "text": "fragmento semântico mais longo"},
           {"indexId": "b", "row": 4, "text": "ideia exclusiva"}]
    rankings = {"lexica": lex, "semantica": sem}
    baseline = fuse_candidates(rankings, 2)
    pilot = fuse_candidates(rankings, 2, reciprocal=True)
    assert [r["row"] for r in baseline] == [0, 1]
    assert len(pilot) == 2 and pilot[0]["row"] == 2
    assert pilot[0]["retrievalRanks"] == {"lexica": 3, "semantica": 1}


def test_piloto_preserva_modalidade_e_revisao():
    base = {"id": "extra", "corpusRevision": "r1", "term": "Consciência", "sense": "lucidez",
            "nature": "extracao", "text": "Pode favorecer a lucidez em repouso.", "verification": "integral",
            "extractor": "test/1", "batch": "1", "embedding": [1, 0],
            "evidence": [{"paragraph": "a:2", "text": "Pode favorecer a lucidez em repouso."}]}
    capture = {"corpusRevision": "r1", "embedding": {"model": "gravado", "dimensions": 2},
               "paragraphs": [{"id": "a:2", "text": base["text"]}],
               "propositions": [base,
                                {**base, "id": "negacao", "text": "Causa lucidez.", "verification": "contradicao"},
                                {**base, "id": "velho", "corpusRevision": "r0"}],
               "queries": [{"id": "q", "term": "Consciência", "sense": "lucidez", "sources": ["a"],
                            "embedding": [1, 0], "limit": 2, "baseline": ["a:1", "a:3"],
                            "ideas": {"condição": ["a:2"]}}]}
    result = proposition_pilot.rank(capture)
    assert result["eligible"] == 1 and len(result["excluded"]) == 2
    assert result["queries"][0]["newIdeas"] == ["condição"]


def test_avaliacao_auditoria_offline_separa_modalidades_cache_e_portoes():
    import json
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "scripts"))
    import evolucao  # noqa: E402

    capture = json.loads((root / "backend/tests/fixtures/editorial/avaliacao_auditoria.json").read_text(encoding="utf-8"))
    report = evolucao.compare_variants(capture)
    assert report["validacaoTecnicaOffline"] == "aprovada"
    assert report["avaliacaoEditorialIndependente"] == "pendente"
    assert all(report["criteriosMinimos"].values())
    by_case = {row["caso"]: row for row in report["porPergunta"]}
    assert "manifestacao_veiculos" in by_case["dr-polissemia-consciencia"]["ideiasGanhas"]
    assert by_case["dr-polissemia-consciencia"]["editorialBaseline"]["foraAcepcao"] == 1
    assert by_case["dr-polissemia-consciencia"]["editorialVariante"]["foraAcepcao"] == 0
    assert by_case["dr-relacao-energossoma-psicossoma"]["ideiasGanhas"] == ["distincao_veicular"]
    assert by_case["dr-tecnicas-nomeadas-tec"]["editorialVariante"]["tecIncorretas"] == 0
    assert by_case["bot-parecer-tenepes"]["modalidade"] == "bot"
    caches = {g["cache"] for g in report["agregados"]}
    assert {"frio", "quente"} <= caches
