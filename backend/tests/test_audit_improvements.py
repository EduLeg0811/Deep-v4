"""Testes das melhorias arquiteturais e de otimização pós-auditoria (sem rede)."""
from __future__ import annotations

import json
import threading
import time

from fastapi.testclient import TestClient

from app import blocks, cards, main, mainserver as ms, pipeline, run_concept, sistematizacao as si, steps


def _entry(text: str, layer: str = "nucleo", aspects: dict[str, float] | None = None, row: int = 1):
    item = {"row": row, "text": text, "layer": layer}
    if aspects is not None:
        item["aspects"] = aspects
    return {"source": "LO", "indexId": "lo", "item": item}


def test_blocks_triage_deduplica_textos_e_filtra_por_aspecto_em_base_grande(monkeypatch):
    asked: list[dict] = []

    def fake_decide(_inp, questions, **k):
        asked.extend(questions)
        return [{"name": q["name"], "type": "score", "score": 3} for q in questions]

    monkeypatch.setattr(blocks.ms, "decide", fake_decide)
    n = blocks.ASPECT_FILTER_MIN_ENTRIES + 4
    entries = []
    for i in range(n):
        if i < 2:
            # Duplicata exata de texto + aspecto contrapontos dominante
            entries.append(_entry("Trecho repetido sobre antagonismo claro.", aspects={"contrapontos": 0.92, "definicao": 0.01}, row=i))
        elif i % 2 == 0:
            entries.append(_entry(f"Trecho exclusivo de definição {i}.", aspects={"definicao": 0.90, "contrapontos": 0.01}, row=i))
        else:
            entries.append(_entry(f"Trecho exclusivo de fenômeno {i}.", aspects={"fenomenos": 0.90, "definicao": 0.01}, row=i))

    got = blocks.triage("sense", "Proéxis", entries, ["analogias_antagonicos", "analogias_parafatos"])
    assert got is not None
    # As duplicatas (i=0 e i=1) geram apenas 1 pergunta; os trechos exclusivos de definicao não vão a nenhum dos dois blocos
    assert len(asked) == 1 + sum(1 for i in range(2, n) if i % 2 == 1)
    assert got["analogias_antagonicos"][0] == got["analogias_antagonicos"][1] == 7.5
    assert got["analogias_antagonicos"][2] == 0.0  # definicao-only filtrado para 0.0 sem gastar API
    assert got["analogias_parafatos"][2] == 0.0
    assert got["analogias_parafatos"][3] == 7.5


def test_sistematizacao_assign_deduplica_trechos_repetidos(monkeypatch):
    asked: list[dict] = []

    def fake_decide(_inp, qs, timeout=0):
        asked.extend(qs)
        return [{"name": q["name"], "probabilities": [{"value": "definologia", "probability": 0.85}]} for q in qs]

    monkeypatch.setattr(si.ms, "decide", fake_decide)
    entries = [
        _entry("A tenepes é a tarefa energética pessoal diária.", row=1),
        _entry("A tenepes é a tarefa energética pessoal diária.", row=2),
        _entry("Outro parágrafo distinto sobre tenepes.", row=3),
    ]
    groups = si.assign("base", "tenepes", entries)
    assert groups is not None
    assert len(asked) == 2  # 3 entradas com 2 textos únicos -> apenas 2 perguntas enviadas
    assert len(groups["definologia"]) == 3
    assert all(e.get("sistPrimary") == "definologia" for e in entries)


def test_mainserver_heuristica_hedging_e_semaforo_decisions():
    assert ms.HEDGE_DECISIONS_AFTER >= 6.0  # calibrado empiricamente (>10x p95 medido de 572 ms)
    assert ms.DECISIONS_MAX <= 250
    assert isinstance(ms._decisions_slots, type(threading.BoundedSemaphore(1)))

    in_flight = 0
    peak = 0
    lock = threading.Lock()

    class Res:
        ok = True

        def __init__(self, body):
            self.body = body

        def json(self):
            return self.body

    def slow_post(_url, json, timeout):
        nonlocal in_flight, peak
        with lock:
            in_flight += 1
            peak = max(peak, in_flight)
        time.sleep(0.05)
        with lock:
            in_flight -= 1
        return Res({"answers": [{"name": q["name"], "type": "score", "score": 2} for q in json["questions"]], "durationMs": 5})

    old_post = ms._session.post
    old_slots = ms._decisions_slots
    old_max = ms.DECISIONS_MAX
    try:
        ms._session.post = slow_post  # type: ignore[method-assign]
        ms._decisions_slots = threading.BoundedSemaphore(2)
        ms.DECISIONS_MAX = 1
        ms.cache_decisions("off")
        qs = [{"type": "score", "name": f"s{i}", "instructions": f"q{i}"} for i in range(6)]
        out = ms.decide("x", qs)
        assert len(out) == 6
        assert peak <= 2
    finally:
        ms._session.post = old_post  # type: ignore[method-assign]
        ms._decisions_slots = old_slots
        ms.DECISIONS_MAX = old_max


def test_pipeline_snapshot_leve_sse_checkpoints_e_prompts_deduplicados(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "JOBS", {})

    job = pipeline.Job("Proéxis", {"searchType": "lexical"})
    job.checkpoints_enabled = True
    calls = {"deepcopy": 0}
    real_deepcopy = pipeline.copy.deepcopy

    def counted_deepcopy(x):
        calls["deepcopy"] += 1
        return real_deepcopy(x)

    monkeypatch.setattr(pipeline.copy, "deepcopy", counted_deepcopy)
    job.result["canon"] = {"items": [{"id": "T1", "text": "texto"}]}
    job.step("lexica", "running", "Lendo obras…")
    job.progress("lexica", 0.5)
    light = job.snapshot(full=False)
    assert "result" not in light and calls["deepcopy"] == 0

    # list_history não clona job.result em execução
    pipeline.JOBS[job.id] = job
    hist = pipeline.list_history()
    assert len(hist) == 1 and hist[0]["id"] == job.id and calls["deepcopy"] == 0

    # Milestone 'dossie' grava checkpoint em disco automaticamente
    job.result["dossie"] = "### Definição nuclear\nTexto."
    job.step("dossie", "done", "1 trecho")
    assert (tmp_path / job.id / "result.json").is_file()

    # Prompts repetidos são compactados em v2 e lidos transparentemente
    big_sys = "BASE CANÔNICA " * 40
    job.prompts = [
        {"step": "dossie", "model": "m", "effort": "low", "system": big_sys, "user": "u1"},
        {"step": "secao:sinonimologia", "card": "sinonimologia", "model": "m", "effort": "low", "system": big_sys, "user": "u2"},
    ]
    assert pipeline._persist(job)
    raw = json.loads((tmp_path / job.id / "prompts.json").read_text(encoding="utf-8"))
    assert raw["version"] == 2 and len(raw["texts"]) == 1
    assert "systemRef" in raw["rows"][0] and "system" not in raw["rows"][0]

    pipeline.JOBS.pop(job.id, None)
    loaded = pipeline.load_prompts(job.id, "dossie,sinonimologia")
    assert loaded and len(loaded) == 2 and loaded[0]["system"] == big_sys and loaded[1]["system"] == big_sys


def test_sse_emite_evento_steps_quando_so_progresso_muda(monkeypatch):
    monkeypatch.setattr(pipeline, "JOBS", {})
    job = pipeline.Job("Proéxis", {"searchType": "lexical"})
    pipeline.JOBS[job.id] = job
    client = TestClient(main.app)

    def driver():
        time.sleep(0.05)
        job.step("lexica", "running", "Varrendo")
        job.progress("lexica", 0.5)
        time.sleep(0.05)
        job.result["dossie"] = "ok"
        job.status = "done"
        job.touch_result()

    t = threading.Thread(target=driver)
    t.start()
    with client.stream("GET", f"/api/research/{job.id}/events") as r:
        body = "".join(r.iter_text())
    t.join()
    pipeline.JOBS.pop(job.id, None)
    assert "event: steps\n" in body
    assert '"dossie": "ok"' in body


def test_higiene_dedupe_e_contrato_cards():
    assert run_concept.dedupe_dossie is steps.dedupe_dossie_internal
    assert cards.card_units(["analogias_campos", "analogias_parafatos", "desambiguacao"]) == ["analogias", "desambiguacao"]
    assert cards.group_members("analogias", ["analogias_campos", "desambiguacao", "analogias_atributos"]) == [
        "analogias_campos", "analogias_atributos",
    ]
    assert cards.extras_of("desambiguacao") == ("relations", "near")
    assert cards.reads_of("definicao_lexicografica") == "word"
    assert cards.reads_of("sinonimologia") == "base"


def test_neologia_polaridade_locucoes_e_derivados():
    from app import neology

    assert neology.infer_item_polarity("ortopensene") == "homeostatico"
    assert neology.infer_item_polarity("patopensene") == "nosografico"
    assert neology.infer_item_polarity("autossuperação da interprisão") == "homeostatico"
    assert neology.infer_item_polarity("eliminação dos autassédios") == "homeostatico"
    assert neology.infer_item_polarity("autodesassédio") == "homeostatico"
    assert neology.infer_item_polarity("superação do autassédio") == "homeostatico"
    assert neology.infer_item_polarity("condição de autassédio", "sindromes") == "nosografico"
    assert neology.infer_item_polarity("autassédio mentalsomático") == "nosografico"
    assert neology.infer_item_polarity("síndrome da ectopia consciencial", "sindromes") == "nosografico"
    assert neology.infer_item_polarity("princípio da descrença", "principios") == "homeostatico"
    assert neology.infer_item_polarity("técnica da assistencialidade", "tecnicas") == "homeostatico"
    assert neology.infer_item_polarity("técnica das 3 cadeiras", "tecnicas") == "neutro"
    assert neology.infer_item_polarity("paracérebro", "outras") == "neutro"


def test_bridge_com_neossinonimo():
    from app import bridge

    # Termo comum com neossinônimo técnico canônico no corpus
    parsed = bridge.parse({
        "natureza": "comum",
        "neossinonimo": "dessoma",
        "expansao": "",
        "ponte": "",
        "sentido": "morte biológica da conscin",
    })
    assert parsed is not None
    assert parsed["nature"] == "comum"
    assert parsed["neossinonimo"] == "dessoma"

    # Termo comum sem neossinônimo: None
    assert bridge.parse({"natureza": "comum", "expansao": "", "ponte": "", "neossinonimo": ""}) is None


def test_sinonimologia_marca_neossinonimo_limpa_para_verificacao():
    from app import synonyms

    content = "01. **Dessoma** (neossinônimo) [T1]\n02. **Descarte do soma** [T2]"
    # Simulando conferência que mantém ambos
    checked, removed = synonyms.check_card("Morte", content, base="o descarte do soma ou dessoma da conscin")
    assert "01." in checked and "Dessoma" in checked
    assert "(neossinônimo)" in checked
    assert not removed


def test_traducao_md_nao_duplica_transliteracao():
    from app import prompts_cards

    md = prompts_cards._traducao_md({
        "ingles": {"traducao": "self-harassment", "transliteracao": ""},
        "chines": {
            "traducao": "自我毁灭性的思维反刍 (zìwǒ huǐmièxìng de sīwéi fǎnchú)",
            "transliteracao": "zìwǒ huǐmièxìng de sīwéi fǎnchú",
        },
        "grego": {"traducao": "αυτοκαταστροφικός", "transliteracao": "autokatastrophikós"},
    })
    assert md.count("zìwǒ huǐmièxìng de sīwéi fǎnchú") == 1
    assert "(autokatastrophikós)" in md


def test_decisions_falha_emite_aviso_ao_usuario(monkeypatch):
    from app import mainserver as ms_mod, sentido, synonyms

    def boom(*_a, **_k):
        raise ms_mod.MainServerError("Decisions API: HTTP 502 — Decision inference is unavailable.")

    monkeypatch.setattr(ms_mod, "decide", boom)
    seen: list[str] = []
    sentido.classify_semantics_decisions("paradireito", "Ciência das paraleis.", warn=seen.append)
    synonyms.check_card("paradireito", "01. **Paralei** [T1]", base="paralei", warn=seen.append)
    assert len(seen) == 2
    assert any("Classificação ontológica" in w for w in seen)
    assert any("Sinonimologia" in w for w in seen)


def test_bridge_with_expansion_promove_acronimo_neologico():
    from app import bridge

    # Caso Equipex: bridge.find deu bridge="equipe extrafísica" mas expansion=""
    b1 = bridge.with_expansion({"nature": "neologismo", "expansion": "", "bridge": "equipe extrafísica", "sense": ""},
                               "Equipex", [])
    assert b1 is not None and b1["expansion"] == "equipe extrafísica"
    assert bridge.shown("etimologia", b1)["read"] == "equipe extrafísica"
    assert bridge.shown("cognatos", b1)["read"] == "equipe extrafísica"

    # Caso Equipin: sem bridge da IA, mas com forma entre parênteses do glossário
    b2 = bridge.with_expansion(None, "Equipin", ["equipes intrafísicas"])
    assert b2 is not None and b2["expansion"] == "equipes intrafísicas"
    assert b2["bridge"] == "equipes intrafísicas"
    assert bridge.shown("traducao", b2)["read"] == "equipes intrafísicas"
    assert bridge.shown("cognatos", b2)["read"] == "equipes intrafísicas"


def test_graph_dossie_relations_direcao_e_ruido_locucao():
    from app import graph

    dossie = """### Relações conceituais
- **Paradireitologia:** **parte de** — Paradireito é parte da Paradireitologia [T1].
- **Paradever:** **inclui** — Paradireito inclui o paradever [T2].
- **Cosmoética:** **hiperônimo** — Cosmoética abrange o Paradireito [T3].
- **Interassistência:** **aplicação** — Paradireito é aplicado na interassistência [T4].
"""
    dmap = graph.dossie_relations(dossie)
    assert dmap["paradireitologia"][1:] == ("parte", "Paradireito é parte da Paradireitologia [T1].", True)
    assert dmap["paradever"][1:] == ("parte", "Paradireito inclui o paradever [T2].", False)
    assert dmap["cosmoetica"][1:] == ("gênero", "Cosmoética abrange o Paradireito [T3].", False)
    assert dmap["interassistencia"][1:] == ("instrumento", "Paradireito é aplicado na interassistência [T4].", True)

    links = [
        {"source": "paradireit", "target": "paradireitolog", "weight": 0.8, "type": "árvore"},
        {"source": "paradireit", "target": "paradev", "weight": 0.8, "type": "árvore"},
    ]
    labels = {"paradireit": "paradireito", "paradireitolog": "Paradireitologia", "paradev": "Paradever"}
    graph._name_relations("paradireito", "", links, labels, {}, [], root_key="paradireit", dossie=dossie)
    # "parte de" -> target=paradireit, source=paradireitolog ("paradireito é parte de Paradireitologia")
    assert links[0]["source"] == "paradireitolog" and links[0]["target"] == "paradireit"
    assert links[0]["relation"] == "parte"
    # "inclui" -> target=paradev, source=paradireit ("Paradever é parte de paradireito")
    assert links[1]["source"] == "paradireit" and links[1]["target"] == "paradev"
    assert links[1]["relation"] == "parte"

    assert graph._is_noisy_locucao("paradireito significa", ["locução"]) is True
    assert graph._is_noisy_locucao("direito cósmico", ["locução"]) is False
    assert graph._is_noisy_locucao("paradireito significa", ["conceito"]) is False


def test_mainserver_occurrences_nao_entra_em_loop_e_filtra_ec_wv(monkeypatch):
    from app import mainserver as ms

    calls = []

    class FakeResp:
        ok = True
        status_code = 200

        def __init__(self, data):
            self._data = data

        def json(self):
            return self._data

    def fake_post(url, json=None, timeout=None):
        calls.append((url, json))
        if len(calls) <= 2:
            # Simula resposta com 0 resultados mas nextCursor repetido (loop infinito antigo)
            return FakeResp({"totalFound": 266, "results": [], "nextCursor": "same-cursor"})
        return FakeResp({"totalFound": 2, "results": [
            {"sourceId": "ec", "title": "A", "metadata": {"author": "Waldo Vieira"}},
            {"sourceId": "ec", "title": "B", "metadata": {"author": "Outro Autor"}},
        ], "nextCursor": ""})

    monkeypatch.setattr(ms._session, "post", fake_post)
    out = ms.occurrences("paradireito", "ec_wv", 5)
    assert len(calls) == 1  # para imediatamente quando raw_rows vem vazio
    assert out["results"] == []

    calls.clear()
    # Agora força o 3º retorno direto:
    def fake_post_ec(url, json=None, timeout=None):
        calls.append((url, json))
        return FakeResp({"totalFound": 2, "results": [
            {"sourceId": "ec", "title": "A", "metadata": {"author": "Waldo Vieira"}},
            {"sourceId": "ec", "title": "B", "metadata": {"author": "Outro Autor"}},
        ], "nextCursor": ""})

    monkeypatch.setattr(ms._session, "post", fake_post_ec)
    out2 = ms.occurrences("paradireito", "ec_wv", 5)
    assert calls[0][1]["sourceIds"] == ["ec"]
    assert [r["title"] for r in out2["results"]] == ["A"]
    assert out2["totalFound"] == 1


