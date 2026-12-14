"""Testes da Fase 2 do Modo BOT: roteamento adaptativo, Mini-Funil v2 (IA-first + continuidade + escopo estrito)."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app import clusters, config, interpret, main, mainserver as ms
from app.bot.context import format_excerpts
from app.bot.mini_funnel import classify_turn, run_mini_funnel


def test_classify_turn_roteamento_adaptativo_e_decisions(monkeypatch):
    # Fallback determinístico (use_ai=False)
    assert classify_turn("O que é pen?", has_history=False, use_ai=False) == "simples"
    assert classify_turn("Defina recin", has_history=False, use_ai=False) == "simples"
    assert classify_turn("Resuma em tabela os pontos principais", has_history=True, use_ai=False) == "followup"
    assert classify_turn("Resuma em tabela os pontos principais", has_history=False, use_ai=False) == "analitica"
    assert classify_turn(
        "Como diferenciar acoplamento energético áurico de assédio interconsciencial durante a tenepes?",
        has_history=False,
        use_ai=False,
    ) == "analitica"

    # Roteamento via Decisions API (IA-first)
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [{"name": "route", "value": "followup"}])
    assert classify_turn("Pode organizar isso por etapas?", has_history=True, use_ai=True) == "followup"
    # Sem histórico, followup nunca é aceito
    assert classify_turn("Pode organizar isso por etapas?", has_history=False, use_ai=True) == "analitica"


def test_mini_funnel_v2_ia_continuidade_filtro_e_escopo_estrito(monkeypatch):
    """Testa: leitura via interpret.read, escopo estrito, expansão de continuidade e filtro Decisions."""
    seen_lex_sources: list[list[str]] = []
    seen_sem_sources: list[list[str]] = []

    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: (
        [{"name": "route", "value": "analitica"}]
        if qs and qs[0].get("name") == "route"
        else [
            {"name": "r0", "score": 3},  # DAC #2306 (relevante)
            {"name": "r1", "score": 0},  # LO ruído sobre "cadeira democrática" → deve ser filtrado!
        ]
    ))
    monkeypatch.setattr(interpret, "read", lambda q: {
        "tipo": "pergunta",
        "conceitos": [{"termo": "Técnica das 3 Cadeiras", "papel": "alvo"}],
        "moldura": "",
        "sentido": "",
        "recorte": "",
        "intencao": "Explicar a técnica das 3 cadeiras.",
        "perguntas": [{"texto": q, "alvos": ["Técnica das 3 Cadeiras"]}],
        "termos_foco": ["cadeira", "etapas"],
    })
    monkeypatch.setattr(ms, "term_context", lambda term: {})

    def fake_occ(term, sources, limit, order):
        seen_lex_sources.append(list(sources))
        return {"results": [
            {"indexId": "dac", "source": "DAC", "row": 2306, "title": "Neoverbete",
             "text": "Sento na primeira cadeira e relaxo física e mentalmente."},
            {"indexId": "lo-tab", "source": "LO", "row": 4350, "title": "Cadeiras",
             "text": "Na liderança é melhor sentar numa cadeira democrática."},
        ]}

    def fake_sem(query, limit, min_score, **kw):
        seen_sem_sources.append(list(kw.get("source_ids") or []))
        return {"groups": []}

    def fake_enrich(source_id, items, **kw):
        for it in items:
            if source_id == "dac" and it.get("row") == 2306:
                it["contextRows"] = [2306, 2307, 2308, 2309]
                it["contextText"] = (
                    "Sento na primeira cadeira e relaxo.\n\n"
                    "Na segunda cadeira faço o rascunho.\n\n"
                    "Na terceira cadeira reviso o texto."
                )
        return items

    monkeypatch.setattr(ms, "occurrences_multi", fake_occ)
    monkeypatch.setattr(ms, "semantic_overview", fake_sem)
    monkeypatch.setattr(clusters, "enrich_items", fake_enrich)

    res = run_mini_funnel("Explique a técnica das 3 cadeiras", sources=["dac", "lo-tab"], has_history=False)
    assert res["route"] == "analitica"
    assert res["concepts"] == ["Técnica das 3 Cadeiras"]
    # Escopo estritamente preservado (nunca ampliado!)
    assert seen_lex_sources == [["dac", "lo-tab"]]
    assert seen_sem_sources == [["dac", "lo-tab"]]
    assert res["sourcesUsed"] == ["dac", "lo-tab"]
    # Ruído filtrado pela Decisions API, sobrou apenas o trecho expandido do DAC
    assert len(res["excerpts"]) == 1
    assert res["excerpts"][0]["indexId"] == "dac"
    assert res["excerpts"][0]["contextRows"] == [2306, 2307, 2308, 2309]
    assert res["continuityExpanded"] == 1
    # Menos de 3 trechos aprovados → sinaliza baixa cobertura sem ampliar obras
    assert res["lowCoverage"] is True

    # format_excerpts entrega o bloco expandido completo ao LLM
    formatted = format_excerpts([{**res["excerpts"][0], "id": "T1"}])
    assert "§2306–2309" in formatted
    assert "segunda cadeira" in formatted and "terceira cadeira" in formatted


def test_bot_aberto_mini_funil_e_followup_sem_pesquisa_previa(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")

    lex_calls: list[str] = []
    sem_calls: list[str] = []

    def fake_decide(inp, qs, **kw):
        if qs and qs[0].get("name") == "route":
            # Turno 1 tem pergunta longa; Turno 2 pede resumo
            return [{"name": "route", "value": "followup" if "Resuma" in qs[0]["instructions"] else "analitica"}]
        return [{"name": q["name"], "score": 3,
                 "probabilities": [{"value": "integral", "probability": 1}]} for q in qs]

    monkeypatch.setattr(ms, "decide", fake_decide)
    monkeypatch.setattr(interpret, "read", lambda q: {
        "tipo": "contraponto",
        "conceitos": [
            {"termo": "Acoplamento Energético", "papel": "alvo"},
            {"termo": "Assédio Interconsciencial", "papel": "alvo"},
            {"termo": "Tenepes", "papel": "alvo"},
        ],
        "moldura": "diferenciar",
        "sentido": "distinção",
        "recorte": "tenepes",
        "intencao": "Diferenciar acoplamento energético áurico de assédio durante a tenepes.",
        "perguntas": [{"texto": q, "alvos": ["Acoplamento Energético", "Assédio Interconsciencial", "Tenepes"]}],
        "termos_foco": [],
    })
    monkeypatch.setattr(ms, "term_context", lambda term: {"definition": f"Definição rápida de {term}."})
    monkeypatch.setattr(clusters, "enrich_items", lambda src, items, **kw: items)

    def fake_occ(term, sources, limit, order):
        lex_calls.append(term)
        return {"results": [
            {"indexId": "ecwv", "source": "EC", "row": 100, "title": "Tenepes",
             "text": "A tenepes exige horário fixo, local reservado e intencionalidade cosmoética.",
             "metadata": {"id": "ecwv:entry:9:p:1", "entry_id": "ecwv:entry:9",
                          "entry_context": {"date": "2006-05-01"}}},
        ]}

    def fake_sem(query, limit, min_score, **kw):
        sem_calls.append(query)
        return {"groups": [{
            "indexId": "dac", "label": "DAC",
            "matches": [
                {"row": 200, "title": "Assistência", "text": "O acoplamento áurico sadio difere do assédio por preservar o discernimento."},
                # Duplicata do mesmo (ec, 100) — deve ser deduplicada
                {"indexId": "ecwv", "row": 100, "title": "Tenepes", "text": "duplicata"},
            ],
        }]}

    monkeypatch.setattr(ms, "occurrences_multi", fake_occ)
    monkeypatch.setattr(ms, "semantic_overview", fake_sem)
    monkeypatch.setattr(ms, "verbete_full", lambda title: {"title": "Tenepes", "data": {
        "author": "Waldo Vieira", "date": "01/05/2006", "area": "Assistenciologia",
        "definologia": "A tenepes é a tarefa energética pessoal, diária, com horário fixo e o amparo técnico.",
        "fatologia": "O horário fixo; o local reservado; a intencionalidade cosmoética; a assistência anônima."}})
    monkeypatch.setattr(
        ms, "llm",
        lambda system, user, **kw: "A tenepes exige horário fixo [T1]. O acoplamento preserva discernimento [T2]. [T77]",
    )

    client = TestClient(main.app)

    # Cria sessão aberta (sem nenhuma pesquisa prévia)
    created = client.post("/api/bot/sessions", json={"sources": ["ecwv", "dac"]})
    assert created.status_code == 200
    chat_id = created.json()["session"]["id"]

    # Turno 1: pergunta complexa → rota analitica (Mini-Funil v2 ao vivo)
    t1 = client.post(f"/api/bot/sessions/{chat_id}/messages", json={
        "question": "Como diferenciar acoplamento energético áurico de assédio durante a tenepes?",
        "stream": False,
    })
    assert t1.status_code == 200
    body1 = t1.json()
    assert body1["message"]["route"] == "analitica"
    assert body1["message"]["removedCitations"] == 1  # [T77] removido
    assert set(body1["message"]["citations"]) == {"T1", "T2"}
    assert body1["message"]["lowCoverage"] is True  # apenas 2 trechos retornados
    assert body1["message"]["sourcesUsed"] == ["ecwv", "dac"]
    assert len(body1["citations"]) == 2
    assert len(lex_calls) >= 1 and len(sem_calls) == 1
    # o bloco da Seleta completado pela Verbetoteca: a citação e o relatório dizem de onde veio o texto
    seleta = next(c for c in body1["citations"] if c["indexId"] == "ecwv")
    assert (seleta["row"], seleta["recordId"], seleta["complemento"]) == (100, "ecwv:entry:9:p:1", "Verbetoteca")
    itens = body1["message"]["retrievalReport"]["items"]
    assert [i.get("complemento") for i in itens if i["indexId"] == "ecwv"] == ["Verbetoteca"]

    # Turno 2: follow-up → zero busca adicional no corpus!
    lex_before, sem_before = len(lex_calls), len(sem_calls)
    t2 = client.post(f"/api/bot/sessions/{chat_id}/messages", json={
        "question": "Resuma em 2 tópicos",
        "stream": False,
    })
    assert t2.status_code == 200
    assert t2.json()["message"]["route"] == "followup"
    assert len(lex_calls) == lex_before and len(sem_calls) == sem_before

    # GET recupera as liveCitations salvas na sessão
    got = client.get(f"/api/bot/sessions/{chat_id}")
    assert got.status_code == 200
    assert len(got.json()["citations"]) == 2


def test_bot_compare_e_judge_endpoints(monkeypatch):
    captured: list[dict] = []

    def fake_llm(system, user, **kw):
        captured.append({"system": system, "user": user, "vector_store": kw.get("vector_store")})
        return "### 1. Veredito direto\nResposta de teste."

    monkeypatch.setattr(ms, "llm", fake_llm)
    client = TestClient(main.app)

    # 1. Compare com Vector Store padrão do MainServer
    r1 = client.post("/api/bot/compare", json={
        "question": "Explique a técnica das 3 cadeiras",
        "vectorStore": "default",
    })
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["vectorStore"] == config.VECTOR_STORE_LABEL
    assert captured[-1]["vector_store"] == config.VECTOR_STORE_LABEL

    # 2. Compare sem Vector Store (modelo puro)
    r2 = client.post("/api/bot/compare", json={
        "question": "Explique a técnica das 3 cadeiras",
        "vectorStore": "none",
    })
    assert r2.status_code == 200
    assert r2.json()["vectorStore"] == "none"
    assert captured[-1]["vector_store"] is None

    # 3. Juiz imparcial compara as duas respostas
    rj = client.post("/api/bot/judge", json={
        "question": "Explique a técnica das 3 cadeiras",
        "botAnswer": "Resposta do BOT Grounded [T1].",
        "standardAnswer": "Resposta padrão da Responses API.",
    })
    assert rj.status_code == 200
    assert "Veredito" in rj.json()["content"]
    assert captured[-1]["vector_store"] is None


def test_mini_funnel_expande_capitulo_ancora_no_escopo(monkeypatch):
    """Quando encontra DAC · Inacabamentologia, puxa parágrafos extras do mesmo verbete (ex.: Holoteca)."""
    from app import corpus_context as cc

    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: (
        [{"name": "route", "value": "analitica"}]
        if qs and qs[0].get("name") == "route"
        else [{"name": q["name"], "score": 3} for q in qs]
    ))
    monkeypatch.setattr(interpret, "read", lambda q: {
        "tipo": "conceito",
        "conceitos": [{"termo": "Inacabamento a maior", "papel": "alvo"}],
        "moldura": "", "sentido": "", "recorte": "",
        "intencao": "Explicar inacabamento a maior.",
        "perguntas": [{"texto": q, "alvos": ["Inacabamento a maior"]}],
        "termos_foco": [],
    })
    monkeypatch.setattr(ms, "term_context", lambda _t: {})
    monkeypatch.setattr(ms, "occurrences_multi", lambda term, sources, limit, order: {"results": [
        {"indexId": "dac", "source": "DAC", "row": 500, "title": "Inacabamentologia",
         "text": "O inacabamento a maior é o ponto alto da autoproéxis."},
    ]})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **k: {"groups": []})
    monkeypatch.setattr(clusters, "enrich_items", lambda src, items, **kw: items)
    monkeypatch.setattr(cc, "fetch_paragraphs", lambda src, wanted: {
        501: {"paragraph": 501, "title": "Inacabamentologia",
              "text": "A Holoteca exemplifica a continuidade das pesquisas e o autorrevezamento multiexistencial."},
        502: {"paragraph": 502, "title": "Outro Verbete",
              "text": "Texto de outro capítulo que NÃO deve entrar."},
    })

    res = run_mini_funnel("Inacabamento a maior", sources=["dac"], has_history=False)
    assert res["anchorParagraphsAdded"] == 1
    rows = [e["row"] for e in res["excerpts"]]
    assert 500 in rows and 501 in rows
    assert 502 not in rows


def test_bot_benchmark_log_e_rotas(tmp_path: Path, monkeypatch):
    log_file = tmp_path / "bot_benchmark_log.jsonl"
    monkeypatch.setattr(config, "BOT_BENCHMARK_LOG", log_file)
    client = TestClient(main.app)

    # 1. Grava log manual
    posted = client.post("/api/bot/benchmark/log", json={
        "origin": "manual",
        "question": "O que é inacabamento a maior?",
        "style": "analitico",
        "sources": ["dac", "lo-tab"],
        "bot": {"answer": "Resposta BOT [T1].", "route": "analitica"},
        "standard": {"answer": "Resposta padrão.", "vectorStore": "CONS_LIBRARY"},
        "judge": {"content": "### 1. Veredito\nEmpate técnico."},
    })
    assert posted.status_code == 200
    assert posted.json()["stats"]["count"] == 1
    assert posted.json()["stats"]["withJudge"] == 1

    # 2. Lê logs e baixa JSONL
    got = client.get("/api/bot/benchmark/logs")
    assert got.status_code == 200
    assert len(got.json()["items"]) == 1
    dl = client.get("/api/bot/benchmark/logs/download")
    assert dl.status_code == 200
    assert "inacabamento a maior" in dl.text

    # 3. Limpa logs
    cleared = client.delete("/api/bot/benchmark/logs")
    assert cleared.status_code == 200
    assert cleared.json()["removed"] == 1
    assert cleared.json()["stats"]["count"] == 0


def test_mini_funnel_expande_verbete_enciclopedia_balanceia_fontes_e_nomes_legiveis(monkeypatch):
    """Testa Fase 1 da auditoria: expansão de verbete-âncora da EC, balanceamento contra monopólio de LO e nomes legíveis."""
    from app.bot.context import pretty_source_name
    from app.bot.mini_funnel import _balance_sources

    # 1. Nomes legíveis (nunca "lo-tab" cru)
    assert pretty_source_name("lo-tab", "lo-tab") == "Léxico de Ortopensatas"
    assert pretty_source_name("EC", "ecwv") == "Enciclopédia da Conscienciologia"
    assert pretty_source_name("DAC", "dac") == "Dicionário de Argumentos da Conscienciologia"
    # conversas salvas antes do catálogo oficial
    assert pretty_source_name("lo", "lo") == "Léxico de Ortopensatas"
    assert pretty_source_name("EC", "ec_wv") == "Enciclopédia da Conscienciologia"
    assert pretty_source_name("", "book-700-exp") == "700 Experimentos da Conscienciologia"

    # 2. Aprofundar/exemplificar não cai em followup sem busca
    assert classify_turn("Aprofunde isso com exemplos", has_history=True, use_ai=False) == "analitica"
    assert classify_turn("Dê um exemplo prático", has_history=True, use_ai=False) == "analitica"

    # 3. Balanceamento impede que 12 pensatas de LO expulsem EC e DAC
    approved = [
        *[(0.95 - i * 0.01, i, {"indexId": "lo-tab", "row": i, "text": f"LO {i}"}) for i in range(12)],
        (0.75, 20, {"indexId": "ecwv", "row": 1, "text": "EC 1"}),
        (0.74, 21, {"indexId": "ecwv", "row": 2, "text": "EC 2"}),
        (0.72, 22, {"indexId": "dac", "row": 1, "text": "DAC 1"}),
        (0.71, 23, {"indexId": "dac", "row": 2, "text": "DAC 2"}),
    ]
    balanced = _balance_sources(approved, max_final=12)
    by_src = [x["indexId"] for x in balanced]
    assert by_src.count("ecwv") == 2
    assert by_src.count("dac") == 2
    assert by_src.count("lo-tab") < 12

    # 4. Verbete-âncora da Enciclopédia enriquece `Paraconexão` da Seleta
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: (
        [{"name": "route", "value": "simples"}]
        if qs and qs[0].get("name") == "route"
        else [{"name": q["name"], "score": 4} for q in qs]
    ))
    monkeypatch.setattr(interpret, "read", lambda q: {
        "tipo": "conceito",
        "conceitos": [{"termo": "Paraconexão", "papel": "alvo"}],
        "moldura": "", "sentido": "", "recorte": "",
        "intencao": "Explicar paraconexão.",
        "perguntas": [{"texto": q, "alvos": ["Paraconexão"]}],
        "termos_foco": [],
    })
    monkeypatch.setattr(ms, "term_context", lambda _t: {})
    monkeypatch.setattr(ms, "occurrences_multi", lambda term, sources, limit, order: {"results": [
        {"indexId": "ecwv", "source": "EC", "row": 44893, "title": "Paraconexão",
         "text": "Definologia. A paraconexão é a ligação extra e intrafísica interconsciencial.",
         "metadata": {"id": "ecwv:entry:1065:p:1", "entry_id": "ecwv:entry:1065", "kind": "definologia",
                      "entry_context": {"date": "2008-12-28"}}},
    ]})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **k: {"groups": []})
    monkeypatch.setattr(ms, "verbete_full", lambda title: {
        "title": "Paraconexão",
        "data": {
            "author": "Waldo Vieira",
            "date": "28/12/2008",
            "area": "Interassistenciologia",
            "definologia": "A paraconexão é a ligação extra e intrafísica interconsciencial.",
            "fatologia": "A assistência mútua expande a autoconsciencialidade.",
            "argumentologia": "Exemplologia: vínculo assistencial prévio entre conscins e amparadores.",
        },
    })
    monkeypatch.setattr(clusters, "enrich_items", lambda src, items, **kw: items)

    res = run_mini_funnel("paraconexão", sources=["ecwv"], has_history=False)
    assert res["anchorParagraphsAdded"] >= 1
    bloco = res["excerpts"][0]  # o bloco oficial, completado: a posição e o ID nativo continuam os da Seleta
    assert (bloco["indexId"], bloco["row"], bloco["recordId"]) == ("ecwv", 44893, "ecwv:entry:1065:p:1")
    assert bloco["complemento"] == "Verbetoteca" and bloco["corpusRevision"] == ms.corpus_fingerprint()
    formatted = format_excerpts([{**res["excerpts"][0], "id": "T1"}])
    assert "Enciclopédia da Conscienciologia" in formatted
    assert "Interassistenciologia" in formatted
    assert "Fatologia" in formatted


def test_mini_funil_le_a_locucao_inteira_com_as_formas_e_sem_os_pedacos(monkeypatch):
    """Regra 27 no BOT: a frase que o corpus usa como unidade fica um conceito só, mesmo que a IA a divida, e a
    léxica busca as formas dela («dos cons»), nunca as palavras soltas («recuperação», «cons»)."""
    from app import compound

    searched: list[str] = []
    monkeypatch.setattr(compound, "classify", lambda term, sources, parts=None: {"kind": "locution", "borderline": False})
    monkeypatch.setattr(compound, "unit_forms", lambda term: ["recuperação dos cons", "recuperações de cons"])
    monkeypatch.setattr(interpret, "read", lambda q: {
        "tipo": "relacao",
        "conceitos": [{"termo": "recuperação", "papel": "alvo"}, {"termo": "cons", "papel": "alvo"}],
        "termos_foco": [],
    })
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [{"name": q["name"], "score": 4} for q in qs])
    monkeypatch.setattr(ms, "term_context", lambda _t: {})
    monkeypatch.setattr(ms, "occurrences_multi", lambda term, sources, limit, order: searched.append(term) or {"results": []})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **k: {"groups": []})
    monkeypatch.setattr(clusters, "enrich_items", lambda src, items, **kw: items)

    res = run_mini_funnel("recuperação de cons", sources=["lo-tab"], has_history=False)
    assert res["concepts"] == ["recuperação de cons"]
    assert sorted(searched) == ["recuperação de cons", "recuperação dos cons", "recuperações de cons"]


def test_juiz_cego_nao_revela_a_origem_e_devolve_o_placar_com_os_nomes(monkeypatch):
    from app.bot import compare

    sent: dict[str, str] = {}

    def fake_llm(system, prompt, **_kw):
        sent["system"], sent["prompt"] = system, prompt
        return ("### 1. Veredito direto\nA Resposta B foi melhor que a Resposta A.\n\n"
                "| Critério | Resposta A | Resposta B |\nPLACAR: A=29; B=33")

    monkeypatch.setattr(compare.ms, "llm", fake_llm)
    res = compare.run_judge("como recuperar cons?", bot_answer="Resposta do BOT [T1].",
                            standard_answer="Resposta padrão.", order=["standard", "bot"])
    for leak in ("Grounded", "Padrão", "Mini-Funil", "Vector Store"):
        assert leak not in sent["system"] and leak not in sent["prompt"]
    assert sent["prompt"].index("Resposta padrão.") < sent["prompt"].index("Resposta do BOT")
    assert res["scores"] == {"standard": 29, "bot": 33} and res["order"] == ["standard", "bot"]
    assert "BOT Grounded foi melhor que a BOT Padrão" in res["content"]
    assert "PLACAR" not in res["content"] and "Vencedor: BOT Grounded." in res["content"]


def test_verbetoteca_nao_vira_trecho_da_seleta_nem_completa_homonimo(monkeypatch):
    """O verbete que só a Verbetoteca tem não entra na base do BOT (ela não é fonte do catálogo); o homônimo de outra
    data ou de outro autor não completa o bloco da Seleta."""
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [{"name": q["name"], "score": 4} for q in qs])
    monkeypatch.setattr(interpret, "read", lambda q: {"tipo": "conceito", "conceitos": [{"termo": "Recin", "papel": "alvo"}],
                                                      "termos_foco": []})
    monkeypatch.setattr(ms, "term_context", lambda _t: {})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **k: {"groups": []})
    monkeypatch.setattr(clusters, "enrich_items", lambda src, items, **kw: items)

    def verbete(author: str, date: str):
        return lambda title: {"title": title, "data": {
            "author": author, "date": date, "area": "Experimentologia",
            "definologia": "A recin é a reciclagem intraconsciencial, a renovação das ideias e da conduta.",
            "fatologia": "A mudança de hábitos; a revisão das prioridades; a autocrítica cosmoética aplicada."}}

    # 1. só na Verbetoteca: nenhum bloco da Seleta com o título
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **k: {"results": [
        {"indexId": "dac", "row": 7, "title": "Outro", "text": "A recin aparece num argumento qualquer do dicionário."}]})
    monkeypatch.setattr(ms, "verbete_full", verbete("Waldo Vieira", "08/08/2006"))
    res = run_mini_funnel("recin", sources=["ecwv", "dac"], has_history=False)
    assert not [e for e in res["excerpts"] if e["indexId"] == "ecwv" or e.get("complemento")]

    # 2. homônimo: o bloco da Seleta é de outra data, ou o verbete da Verbetoteca é de outro autor
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **k: {"results": [
        {"indexId": "ecwv", "row": 900, "title": "Recin", "text": "Definologia. A recin é a reciclagem intraconsciencial.",
         "metadata": {"id": "ecwv:entry:308:p:1", "entry_id": "ecwv:entry:308",
                      "entry_context": {"date": "2006-08-08"}}}]})
    for author, date in (("Waldo Vieira", "01/01/2015"), ("Outro Autor", "08/08/2006")):
        monkeypatch.setattr(ms, "verbete_full", verbete(author, date))
        res = run_mini_funnel("recin", sources=["ecwv"], has_history=False)
        assert res["anchorParagraphsAdded"] == 0
        assert [e.get("complemento") for e in res["excerpts"]] == [None]

    # 3. o mesmo verbete (mesmo título, autor e data): completa o bloco, que segue com a sua posição
    monkeypatch.setattr(ms, "verbete_full", verbete("Waldo Vieira", "08/08/2006"))
    res = run_mini_funnel("recin", sources=["ecwv"], has_history=False)
    assert [(e["row"], e.get("complemento")) for e in res["excerpts"]] == [(900, "Verbetoteca")]
