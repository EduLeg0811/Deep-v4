"""Testes das melhorias arquiteturais e de otimização pós-auditoria (sem rede)."""
from __future__ import annotations

import json
import threading
import time

from fastapi.testclient import TestClient

from app import tematica, main, mainserver as ms, pipeline
from app import mainserver_cache as ms_cache


def _entry(text: str, layer: str = "nucleo", aspects: dict[str, float] | None = None, row: int = 1):
    item = {"row": row, "text": text, "layer": layer}
    if aspects is not None:
        item["aspects"] = aspects
    return {"source": "LO", "indexId": "lo", "item": item}


def test_blocks_triage_deduplica_textos_e_filtra_por_aspecto_em_base_grande(monkeypatch, tematicas_de_teste):
    asked: list[dict] = []

    def fake_decide(_inp, questions, **k):
        asked.extend(questions)
        return [{"name": q["name"], "type": "score", "score": 3} for q in questions]

    monkeypatch.setattr(tematica.ms, "decide", fake_decide)
    n = tematica.ASPECT_FILTER_MIN_ENTRIES + 4
    entries = []
    for i in range(n):
        if i < 2:
            # Duplicata exata de texto + aspecto contrapontos dominante
            entries.append(_entry("Trecho repetido sobre antagonismo claro.", aspects={"contrapontos": 0.92, "definicao": 0.01}, row=i))
        elif i % 2 == 0:
            entries.append(_entry(f"Trecho exclusivo de definição {i}.", aspects={"definicao": 0.90, "contrapontos": 0.01}, row=i))
        else:
            entries.append(_entry(f"Trecho exclusivo de fenômeno {i}.", aspects={"fenomenos": 0.90, "definicao": 0.01}, row=i))

    got = tematica.triagem("sense", "Proéxis", entries, ["antonimologia"])
    assert got is not None
    # As duplicatas (i=0 e i=1) geram apenas 1 pergunta; os de definição e de fenômeno não vão à Antonimologia
    assert len(asked) == 1
    assert got["antonimologia"][0] == got["antonimologia"][1] == 7.5
    assert got["antonimologia"][2] == 0.0  # definicao-only filtrado para 0.0 sem gastar API


def test_mainserver_heuristica_hedging_e_semaforo_decisions():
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
        ms_cache.cache_decisions("off")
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

    # o marco 'canonica' grava checkpoint em disco automaticamente
    job.result["dossie"] = "### Definição nuclear\nTexto."
    job.step("canonica", "done", "1 trecho")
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
    graph.name_relations("paradireito", "", links, labels, {}, [], root_key="paradireit", dossie=dossie)
    # "parte de" -> target=paradireit, source=paradireitolog ("paradireito é parte de Paradireitologia")
    assert links[0]["source"] == "paradireitolog" and links[0]["target"] == "paradireit"
    assert links[0]["relation"] == "parte"
    # "inclui" -> target=paradev, source=paradireit ("Paradever é parte de paradireito")
    assert links[1]["source"] == "paradireit" and links[1]["target"] == "paradev"
    assert links[1]["relation"] == "parte"

    assert graph.is_noisy_locucao("paradireito significa", ["locução"]) is True
    assert graph.is_noisy_locucao("direito cósmico", ["locução"]) is False
    assert graph.is_noisy_locucao("paradireito significa", ["conceito"]) is False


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


def test_specialty_form_consistente_para_especialista_feminino_e_masculino(monkeypatch):
    from app.run_common import FUNNEL_KINDS, LAYER_KINDS, specialty_form, thesaurus_funnel_forms
    from app.thesaurus import service

    assert specialty_form("paradireito", "paradireitologo")
    assert specialty_form("paradireito", "paradireitologos")
    assert specialty_form("paradireito", "paradireitóloga")
    assert specialty_form("paradireito", "paradireitólogas")
    assert specialty_form("paradireito", "paradireitologia")
    assert not specialty_form("paradireito", "paradireitos")

    monkeypatch.setattr(service, "lookup", lambda term, sources: {
        "found": True,
        "groups": [{"kind": "variant", "forms": [
            {"form": "paradireitos", "docs": 4},
            {"form": "paradireitologia", "docs": 304},
            {"form": "paradireitologo", "docs": 3},
            {"form": "paradireitologa", "docs": 1},
            {"form": "paradireitologas", "docs": 1},
        ]}],
    })
    nucleo = thesaurus_funnel_forms("paradireito", [], FUNNEL_KINDS)
    familia = thesaurus_funnel_forms("paradireito", [], LAYER_KINDS["familia"])
    assert nucleo == ["paradireitos"]
    assert "paradireitologa" in familia and "paradireitologo" in familia and "paradireitologia" in familia


def test_cognatos_sem_forcar_e_com_foco():
    from app.prompts_cards import JSON_CARDS, MODULES, _cognatos_md, cognatos_focus

    sys_prompt = str(MODULES["cognatos"]["system"])
    fields_prompt = str(JSON_CARDS["cognatos"]["fields"])
    assert "Conscienciologia" not in sys_prompt
    assert "12 a 18" not in sys_prompt and "procure alcançar" not in sys_prompt
    assert "NUNCA force" in sys_prompt and "foco da pesquisa" in sys_prompt
    assert "mire de" not in fields_prompt and "nunca force" in fields_prompt.lower()
    assert cognatos_focus("ofiex") == ""
    focused = cognatos_focus(
        "ofiex",
        query="ofiex na interassistência",
        plan={"intencao": "examinar o papel assistencial da ofiex", "termos_foco": ["interassistência"]},
        sense="[LO] Oficina extrafísica voltada à assistência extrafísica.",
    )
    assert "FOCO DA PESQUISA" in focused and "ofiex na interassistência" in focused and "Oficina extrafísica" in focused
    assert _cognatos_md({"cognatos": []}) == ""
    data = {"cognatos": [{"vocabulo": f"Termo{i}", "nota": f"raiz {i}"} for i in range(1, 15)]}
    rendered = _cognatos_md(data)
    assert len(rendered.splitlines()) == 10


def test_variant_kind_semantic_routing(monkeypatch):
    from app.run_common import FUNNEL_KINDS, LAYER_KINDS, thesaurus_funnel_forms, variant_kind
    from app.thesaurus import service

    assert variant_kind("pessoa", {"form": "pessoas", "semantic": "flexao"}, "variant") == "variant"
    assert variant_kind("pessoa", {"form": "pessoal", "semantic": "ruido"}, "variant") == "noise"
    assert variant_kind("consciência", {"form": "consciencial", "semantic": "derivado"}, "variant") == "derived"
    assert variant_kind("termo", {"form": "sinon", "semantic": "ruido"}, "synonym") == "synonym"

    monkeypatch.setattr(service, "lookup", lambda term, sources: {
        "found": True,
        "groups": [{"kind": "variant", "forms": [
            {"form": "pessoas", "docs": 100, "semantic": "flexao"},
            {"form": "pessoal", "docs": 50, "semantic": "ruido"},
            {"form": "pessoalidade", "docs": 12, "semantic": "derivado"},
        ]}],
    })
    nucleo = thesaurus_funnel_forms("pessoa", [], FUNNEL_KINDS)
    familia = thesaurus_funnel_forms("pessoa", [], LAYER_KINDS["familia"])
    assert nucleo == ["pessoas"]
    assert familia == ["pessoalidade"]


def test_interdisciplinar_duas_etapas_e_web_search(monkeypatch):
    import json
    from app import interdisciplinar
    from app.citations import CitationBank
    from app.config import DEFAULTS

    assert DEFAULTS["interModel"] == "gpt-6.1-terra"
    assert DEFAULTS["interEffort"] == "medium" and DEFAULTS["interdisciplinar"] is False  # 1.6.000
    assert DEFAULTS["interWebSearch"] is True

    calls: list[dict] = []

    def fake_llm(system, user, **kw):
        calls.append({"system": system, "user": user, "kw": kw})
        props = (kw.get("response_schema") or {}).get("properties") or {}
        if "areas" in props:
            return json.dumps({"areas": [
                {"area": "Conscienciologia — Paradireitologia", "eixo": "conscienciologia",
                 "macrodominio": "conscienciologia", "equivalente": "", "foco": "Base consciencial",
                 "conceitos_alvo": "Cosmoética"},
                {"area": "Filosofia do Direito", "eixo": "nucleo", "macrodominio": "direito_etica",
                 "equivalente": "Direito natural", "foco": "Norma suprapositiva", "conceitos_alvo": "Jusnaturalismo"},
            ]})
        source = "https://example.org/kant"
        kw["web_documents"][source] = [
            "Immanuel Kant, A Paz Perpétua (1795), seção 3. "
            "O direito cosmopolita deve limitar-se às condições da hospitalidade universal."
        ]
        return json.dumps({
            "afirmacoes": [
                {"campo": "conceitos_analogos", "texto": "Kant formula condições para a hospitalidade universal.",
                 "excerto_fonte": "O direito cosmopolita deve limitar-se às condições da hospitalidade universal.",
                 "fonte": source, "fontes_corpus": []},
                {"campo": "convergencias", "texto": "O paradireito e o direito cosmopolita propõem normas.",
                 "excerto_fonte": "O direito cosmopolita deve limitar-se às condições da hospitalidade universal.",
                 "fonte": source, "fontes_corpus": ["T1"]},
                {"campo": "divergencias", "texto": "Atribuição sem fonte.",
                 "excerto_fonte": "Trecho que não está no documento.", "fonte": source, "fontes_corpus": ["T99"]},
            ],
            "autores": [{"nome": "Immanuel Kant", "contribuicao": "Razão prática e direito cosmopolita", "fonte": source}],
            "obras": [{"titulo": "A Paz Perpétua", "ano": "1795", "fonte": source}],
            "citacoes": [{"texto": "O direito cosmopolita deve limitar-se às condições da hospitalidade universal.",
                          "autor": "Immanuel Kant", "obra_ano": "A Paz Perpétua (1795)",
                          "fonte": source, "localizador": "seção 3"}],
            "pontes": "Articular direito cosmopolita com maxiproéxis grupal.",
        })

    monkeypatch.setattr(interdisciplinar.ms, "llm", fake_llm)
    monkeypatch.setattr(interdisciplinar.ms, "decide", lambda _, questions: [
        {"name": q["name"], "type": "choice", "probabilities": [{"value": "integral", "probability": 0.95}]}
        for q in questions])
    bank = CitationBank()
    bank.add("HSR — Waldo Vieira", {"text": "O paradireito é multidimensional e cosmoético.", "row": 10}, "hsr")

    out = interdisciplinar.run(
        "paradireito",
        {"interModel": "gpt-6.1-terra", "interEffort": "high", "interWebSearch": True},
        [],
        canon="BASE TEMÁTICA (1 trecho)",
        sense="Ciência da justiça multidimensional.",
        bank=bank,
        th_text="[T1] O paradireito é multidimensional.",
    )
    assert out["error"] is None
    assert out["webSearch"] is True
    # Conscienciologia retornada pelo planner é filtrada por ser redundante
    assert len(out["interAreas"]) == 1
    assert out["interAreas"][0]["area"] == "Filosofia do Direito"
    assert out["interAreas"][0]["sintese"]
    assert "[T1]" in out["interAreas"][0]["aproximacoes"]
    assert "https://example.org/kant" in out["interAreas"][0]["conceitos_analogos"]
    assert not out["interAreas"][0]["distincoes"]
    assert out["verificacao"] == {"candidatas": 3, "comFonte": 2, "confirmadas": 2,
                                  "areasPesquisadas": 1, "areasConfirmadas": 1, "verificacoesInconclusivas": 0}
    assert "Conscienciologia — Paradireitologia" not in out["content"]
    assert "### 01. Filosofia do Direito" in out["content"]
    assert "*A Paz Perpétua* (1795)" in out["content"]
    assert out["interAreas"][0]["citacoes"][0]["localizador"] == "seção 3"

    # Verifica que apenas áreas externas recebem pesquisa com web_search no modelo/esforço configurados
    ext_calls = [c for c in calls if "Filosofia do Direito" in c["user"] and "tools" in c["kw"]]
    cons_calls = [c for c in calls if "Conscienciologia — Paradireitologia" in c["user"]]
    assert len(cons_calls) == 0
    assert len(ext_calls) == 1
    assert ext_calls[0]["kw"].get("tools") == [{"type": "web_search"}]
    assert ext_calls[0]["kw"]["model"] == "gpt-6.1-terra"
    assert ext_calls[0]["kw"]["effort"] == "high"


def test_interdisciplinar_para_quando_o_primeiro_lote_nao_confirma_fontes(monkeypatch):
    from app import interdisciplinar

    areas = [{"area": f"Área {i}", "eixo": "nucleo", "macrodominio": "filosofia"} for i in range(5)]
    searches = []

    def llm(system, user, **kwargs):
        if not kwargs.get("tools"):
            return json.dumps({"areas": areas})
        searches.append(user)
        return json.dumps({"afirmacoes": []})

    monkeypatch.setattr(interdisciplinar.ms, "llm", llm)
    out = interdisciplinar.run("termo", {"interWebSearch": True}, [])
    assert out["error"] is None and out["interAreas"] == []
    assert len(searches) == out["verificacao"]["areasPesquisadas"] == 2
    assert out["verificacao"]["areasPlanejadas"] == 5
    assert out["verificacao"]["confirmadas"] == 0


def test_thesaurus_builder_preserva_prefixados_cabecas_elisao_e_curtas(tmp_path, monkeypatch):
    from app.thesaurus import builder as b
    from app.thesaurus.thesaurus import Thesaurus

    vocab = {
        "ofiex": 636,
        "autofiex": 151,
        "autofiexologia": 43,
        "retrofiexes": 3,
        "proofiex": 2,
        "soma": 2399,
        "psicossoma": 3040,
        "holossoma": 504,
    }

    class FakeStats:
        base = "fake"
        total_docs = 5000

        def vocab(self):
            return dict(vocab)

        def iter_texts(self):
            return iter([])

        def doc_counts(self, terms):
            return {t: vocab.get(t, 0) for t in terms}

        def words_with_prefix(self, stem):
            return [w for w in vocab if w.startswith(stem)]

    glossary = [{"termo": t.capitalize(), "aliases": []} for t in ("ofiex", "autofiex", "soma", "psicossoma")]
    old_path = tmp_path / "old.json"
    old_path.write_text(
        '{"meta":{"variant_semantic_classified_at":"2026-11-13T00:00:00Z"},"terms":{'
        '"ofiex":{"forms":[{"form":"ofiexes","kind":"variant","docs":37,"semantic":"flexao"}]}}}',
        encoding="utf-8",
    )
    vocab["ofiexes"] = 37
    data = b.build(FakeStats(), glossary, "fake")
    assert b.preserve_semantic(data, old_path) == 1
    assert data["meta"]["variant_semantic_classified_at"] == "2026-11-13T00:00:00Z"
    assert next(f["semantic"] for f in data["terms"]["ofiex"]["forms"] if f["form"] == "ofiexes") == "flexao"

    ofiex_pref = {f["form"] for f in data["terms"]["ofiex"]["forms"] if f["kind"] == "prefixed"}
    assert {"autofiex", "autofiexologia", "retrofiexes", "proofiex"} <= ofiex_pref
    soma_pref = {f["form"] for f in data["terms"]["soma"]["forms"] if f["kind"] == "prefixed"}
    assert {"psicossoma", "holossoma"} <= soma_pref

    th = Thesaurus(data["terms"])
    assert th.resolve("autofiex") == "autofiex"  # continua resolvendo para si mesmo


def test_porteira_field_off_head_e_erro_ia(monkeypatch):
    from types import SimpleNamespace
    from app import rare, run_lexical
    from app.thesaurus import service

    monkeypatch.setattr(run_lexical, "thesaurus_funnel_forms", lambda term, ids, *a, **k: ["ofiexes", "ofiexada"])
    fake_lex = SimpleNamespace(
        term="ofiex",
        query="ofiex",
        lex_srcs=[{"indexId": "ec"}],
        thesaurus_forms=[],
        compound=None,
        st={"fieldOff": ["ofiexes"]},
    )
    assert run_lexical.LexicalSteps.funnel_forms(fake_lex) == ["ofiexada"]

    monkeypatch.setattr(service, "lookup", lambda term, sources: {
        "found": True,
        "groups": [{"kind": "prefixed", "forms": [{"form": "autofiex", "docs": 151}, {"form": "paraofiex", "docs": 2}]}],
    })
    monkeypatch.setattr(service, "current", lambda: SimpleNamespace(terms={"autofiex": {"term": "Autofiex"}}))
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {"ofiex": 636, "autofiex": 151, "paraofiex": 2})
    monkeypatch.setattr(rare, "corpus_excerpts", lambda term, sources: [])
    monkeypatch.setattr(rare.ms, "llm", lambda *a, **k: (_ for _ in ()).throw(rare.ms.MainServerError("credit_balance_exhausted")))

    from app import radical, acepcao
    monkeypatch.setattr(radical, "options", lambda term, sources, **k: {"root": "ofiex", "groups": []})
    monkeypatch.setattr(acepcao, "sample", lambda term, sources: [])
    monkeypatch.setattr(acepcao, "propose", lambda *a, **k: None)
    from app import triagem  # ADR 0003: a triagem fica fora deste teste (sem rede)
    monkeypatch.setattr(triagem, "triage", lambda *a, **k: {"classes": {}})

    out = rare.field_preview("ofiex", ["ec"], ai=True)
    by_form = {f["form"]: f for f in out["forms"]}
    assert by_form["autofiex"].get("isHead") is True
    assert "isHead" not in by_form["paraofiex"]
    assert out.get("aiError")


def test_interdisciplinar_clean_text_remove_dominios_web_search():
    from app.interdisciplinar import _clean_text

    # Markdown citation inteira entre parênteses vira vazio (nunca sobra `(pubmed.ncbi.nlm.nih.gov)`)
    s1 = "Fenômenos de experiência de quase-morte ([pubmed.ncbi.nlm.nih.gov](https://pubmed.ncbi.nlm.nih.gov/123/?utm_source=openai))."
    assert _clean_text(s1) == "Fenômenos de experiência de quase-morte."

    # Tag residual só com domínio entre parênteses também sai (em obra_ano, prosa ou contribuição)
    s2 = "Near-Death Experiences (1975) (doi.org) e repositório (repositorio.ufpb.br) em terapia intensiva (UTI)."
    assert _clean_text(s2) == "Near-Death Experiences (1975) e repositório em terapia intensiva (UTI)."

    # Abreviações, anos e siglas legítimas ficam preservados
    s3 = "Unidade de Terapia Intensiva (UTI) segundo Moody (1975), DSM-5 (APA)."
    assert _clean_text(s3) == s3


def test_neology_apply_defs_descarta_vacuo_e_guardas_sistemicas():
    from app import corpus_sense, neology, prompts_common, prompts_multi

    data = {"definitions": [
        {"text": "**Vácuo.** O vácuo do Paradireito é a ausência de algum princípio fundamental da Paradireitologia.", "trait": True},
        {"text": "**Definição.** O Paradireito é a ciência aplicada à justiça cósmica e multidimensional.", "trait": False},
    ]}
    neology.apply_defs(data, {
        "D1": {"sintese": "", "trecho": ""},
        "D2": {"sintese": "Ciência da justiça cósmica", "trecho": "O Paradireito é a ciência aplicada à justiça cósmica e multidimensional"},
    }, ["paradireito"])
    assert len(data["definitions"]) == 1
    assert data["definitions"][0]["synth"] == "Ciência da justiça cósmica"

    assert "VÁCUO" in corpus_sense._def_q("paradireito")
    assert "vácuo" in neology.GLOSS_SYSTEM.lower()
    assert "vácuo" in prompts_common.CANON_SYSTEM.lower()
    assert "vácuo" in prompts_multi.RELACAO_SYSTEM.lower()
    assert "vácuo" in prompts_multi.TABELAS_SYSTEM.lower()


def test_synonym_base_inclui_marcadores_de_sinonimia_e_prompts_fortalecidos(monkeypatch):
    from types import SimpleNamespace
    from app import prompts_cards, run_concept

    assert "combinatórias" in prompts_cards.MODULES["sinonimia"]["system"]
    assert "também chamado" in prompts_cards.MODULES["sinonimologia"]["system"]

    fake = SimpleNamespace(
        synonym_forms=lambda term: [],
        bank=None,
    )
    entries = [
        {"item": {"id": "p0", "title": "Fixo", "text": "Fixo."}, "aspects": {"definicao": 0.9}},
        {"item": {"id": "p1", "title": "Uso", "text": "Texto comum sem sinônimo."}, "aspects": {"contextos": 0.9}},
        {"item": {"id": "p2", "title": "Sinonímia", "text": "Paradireito, também chamado Direito Cósmico."}, "aspects": {"relacoes": 0.9}},
    ]
    base = {"entries": entries, "ids": ["T1", "T2", "T3"], "public": {"stats": {"pinned": 1}}}
    monkeypatch.setattr(run_concept, "entries_text", lambda read, bank: "\n".join(e["item"]["text"] for e in read))
    out = run_concept.ConceptSteps.synonym_base(fake, "Paradireito", base)
    assert "T3" in out["ids"]
    assert out["weak"] is False


def test_decisions_api_aprimoramentos_d1_a_d7(monkeypatch):
    from app import (
        associations,
        mainserver as ms_mod,
        neology,
        prompts_common,
        sentido,
        synonyms,
    )

    # D1: classify_semantics_decisions filtra valores inválidos de choice e respeita confiança >= 0.45
    monkeypatch.setattr(ms_mod, "decide", lambda *a, **k: [
        {"name": "c0", "probabilities": [{"value": "processo", "probability": 0.92}, {"value": "ser", "probability": 0.05}]},
        {"name": "c1", "probabilities": [{"value": "homeostatico", "probability": 0.88}]},
    ])
    dec = sentido.classify_semantics_decisions("Ofiex", "Oficina extrafísica.")
    assert dec["natureza"] == "processo" and dec["polaridade"] == "homeostatico"

    # D2: classify_items_polarity atualiza polaridade de locuções/derivados em lote via Decisions API
    items_pol = [{"form": "exercício do paradireito", "polarity": "neutro"}]
    monkeypatch.setattr(neology.ms, "decide", lambda *a, **k: [
        {"name": "p0", "probabilities": [{"value": "homeostatico", "probability": 0.91}, {"value": "neutro", "probability": 0.09}]},
    ])
    neology.classify_items_polarity("paradireito", items_pol)
    assert items_pol[0]["polarity"] == "homeostatico"

    # D3: validate_corpus_locutions descarta fragmentos verbais/ruído mantendo locuções nominais válidas
    monkeypatch.setattr(neology.ms, "decide", lambda *a, **k: [
        {"name": "l0", "probability": 0.90},
        {"name": "l1", "probability": 0.10},
    ])
    kept_locs = neology.validate_corpus_locutions("paradireito", ["paradireito cósmico", "paradireito atua"], [])
    assert kept_locs == {"paradireito cósmico"}

    # D4: synonyms.check_card envia o contexto da base na pergunta da Decisions API
    asked_q: list[str] = []

    def decide_syn(_inp, qs, **k):
        asked_q.extend(q["instructions"] for q in qs)
        return [{"probability": 0.1} for _ in qs]

    monkeypatch.setattr(synonyms.ms, "decide", decide_syn)
    out_syn, _ = synonyms.check_card("Paradireito", "01. **Direito Cósmico** [T3]", base="o Direito Cósmico rege as consciências")
    assert "Direito Cósmico" in out_syn and any("Contexto na base:" in q for q in asked_q)

    # D5: flawed_items_decisions detecta erro semântico mesmo sem palavras literais da regex
    monkeypatch.setattr(associations.ms, "decide", lambda *a, **k: [
        {"name": "f0", "probability": 0.85},
        {"name": "f1", "probability": 0.15},
    ])
    bad = associations.flawed_items_decisions("paracérebro", [
        {"termo": "mentalsoma", "descricao": "Equivale ao próprio conceito em âmbito mental."},
        {"termo": "psicossoma", "descricao": "Veículo extrafísico que abriga o paracérebro."},
    ])
    assert [x["termo"] for x in bad] == ["mentalsoma"]

    # D6: article_from trata helenismos em -soma/-chacra como masculinos e consulta Decisions quando use_decisions=True
    assert prompts_common.article_from("mentalsoma", []) == "O"
    assert prompts_common.article_from("holochacra", []) == "O"
    monkeypatch.setattr(ms_mod, "decide", lambda *a, **k: [
        {"name": "art", "probabilities": [{"value": "A", "probability": 0.95}]},
    ])
    assert prompts_common.article_from("tenepes", [], use_decisions=True) == "A"


def test_interdisciplinar_aspas_exigem_correspondencia_na_fonte(monkeypatch):
    from app import interdisciplinar

    url = "https://example.org/obra"
    exact = "Este é o trecho exato da fonte"
    documents = {url: []}
    raw = {"area": "Filosofia", "convergencias": "Hipótese de aproximação.",
           "citacoes": [{"texto": exact, "autor": "Autor Exemplo", "obra_ano": "Obra (1800)",
                         "fonte": url, "localizador": "Parte I"},
                        {"texto": "Trecho inventado pelo modelo", "autor": "Autor Exemplo",
                         "obra_ano": "Obra (1800)", "fonte": url, "localizador": "Parte I"}]}
    called = []

    def read(source):
        called.append(source)
        return f"Autor Exemplo, Obra (1800), Parte I. {exact}"

    monkeypatch.setattr(interdisciplinar, "_read_public_source", read)
    assert not interdisciplinar._sanitize_area(raw, {})["citacoes"]
    interdisciplinar._complete_documents(raw, documents)
    assert called == [url]
    assert [item["texto"] for item in interdisciplinar._sanitize_area(raw, {}, documents)["citacoes"]] == [exact]


def test_comparacao_externa_nao_publica_oracao_dependente(monkeypatch):
    from app import interdisciplinar

    url = "https://example.org/artigo"
    excerpt = "O ensino por turnos organiza turmas menores."
    raw = {"afirmacoes": [{
        "campo": "convergencias", "fonte": url, "excerto_fonte": excerpt, "fontes_corpus": ["T1"],
        "texto": "Ambos os modelos exigem testes antes da aula. O modelo externo organiza turmas menores.",
    }]}

    def decide(_, questions):
        assert len(questions) == 1
        assert "exigem testes" in questions[0]["instructions"] and "organiza turmas" in questions[0]["instructions"]
        return [{"name": questions[0]["name"], "type": "choice",
                 "probabilities": [{"value": "parcial", "probability": 0.99}]}]

    monkeypatch.setattr(interdisciplinar.ms, "decide", decide)
    out, stats = interdisciplinar._ground_area(raw, {url: [excerpt]}, {"T1": "As turmas têm até dez alunos."})
    assert not out["convergencias"] and stats["confirmadas"] == 0
