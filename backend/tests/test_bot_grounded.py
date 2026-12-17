"""Regressões da base da conversa e da conferência do BOT Grounded."""
import json

import pytest

from app import config, mainserver as ms
from app.bot import engine, mini_funnel, planejamento, routes
from app.bot.prompts import DEFINITION_LIMIT, VOICE
from app.thesaurus import service


def _trecho(n):
    return {"id": f"T{n}", "indexId": "dac", "row": n, "text": f"Texto do tema {n}."}


@pytest.mark.parametrize("base", [[], [_trecho(1)]])
def test_bot_sem_citacao_nao_publica_afirmacao(monkeypatch, base):
    monkeypatch.setattr(ms, "llm", lambda *a, **kw: "O fenômeno ocorre sempre pela manhã.")
    res = engine.write_grounded("Quando?", base, by_id={t["id"]: t for t in base},
                                style="analitico", route="simples", model="", effort="")
    assert res["evidenceState"] == "insuficiente"
    assert not res["published"] and not res["citations"]
    assert "manhã" not in res["content"] and "trechos" in res["content"]


def test_bot_preserva_pergunta_e_sugestao_em_resposta_citada(monkeypatch):
    def decidir(inp, qs, **kwargs):
        assert len(qs) == 1
        return [_integral(qs[0])]

    monkeypatch.setattr(ms, "decide", decidir)
    texto = "Como observar esse fenômeno? Para começar, anote suas dúvidas. Primeira ideia [T1]."
    final, _, ids, estado, *_ = engine._verify_bot_draft(texto, {"T1": "Primeira ideia."}, {"T1": _trecho(1)})
    assert final == texto and ids == ["T1"] and estado == "respondida"


@pytest.fixture
def conversa(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")
    return routes.create_session(routes.CreateSessionRequest(sources=["dac"]))["session"]["id"]


def _funil(q, *args, **kwargs):
    base = {"A": [_trecho(1)], "B": [_trecho(2)], "AB": [_trecho(1), _trecho(2)]}
    return {"route": "followup" if q == "Resuma" else "simples", "concepts": [], "excerpts": base.get(q, [])}


def _integral(q):
    return {"name": q["name"], "probabilities": [{"value": "integral", "probability": 1}]}


@pytest.mark.parametrize(("veredito", "aviso"), [
    ("sem_evidencia", "Sem apoio direto nos trechos citados"),
    ("parcial", ""),
    ("incerto", ""),
    ("integral", ""),
    ("contradicao", ""),
])
def test_bot_distingue_definicao_da_afirmacao_que_empresta_citacao(monkeypatch, conversa, veredito, aviso):
    definicao = "Multicompléxis é o completismo em várias vidas."
    acessoria = "Compléxis é o completismo existencial [T1]."
    base = [dict(_trecho(1), text="A maxiproéxis pode exigir multicompléxis. Compléxis é o completismo existencial.")]
    monkeypatch.setattr(engine, "run_mini_funnel", lambda *a, **kw: dict(_funil("A"), excerpts=base))
    monkeypatch.setattr(ms, "llm", lambda *a, **kw: f"{definicao} {acessoria}")
    consultas = []

    def decidir(inp, qs, **kw):
        respostas = []
        for q in qs:
            central = "várias vidas" in q["instructions"]
            consultas.append(central)
            if not central:
                respostas.append(_integral(q))
                continue
            probs = [{"value": veredito, "probability": 1}]
            if veredito == "incerto":
                probs = [{"value": v, "probability": 0.5} for v in ("parcial", "integral")]
            respostas.append({"name": q["name"], "probabilities": probs})
        return respostas

    monkeypatch.setattr(ms, "decide", decidir)
    msg = engine.run_turn(conversa, "Multicompléxis")["message"]
    assert sorted(consultas) == [False, True]
    assert msg["content"].endswith(acessoria)
    assert msg["content"].count("[T1]") == 1
    assert msg["evidenceState"] == ("parcial" if veredito in ("sem_evidencia", "contradicao") else "respondida")
    assert msg["evidenceClaims"][veredito] >= 1
    assert (definicao in msg["content"]) == (veredito != "contradicao")
    # Prosa limpa: sem prefixo em negrito inline; definição sem apoio vai em verificationNotices.
    assert "**Apoio" not in msg["content"] and "**Sem apoio" not in msg["content"]
    notices = msg.get("verificationNotices") or []
    if aviso:
        assert any(n["label"] == aviso and n["text"] == definicao for n in notices)
    else:
        assert not notices
    saved = routes.get_session(conversa)["session"]["messages"][-1]
    assert saved["content"] == msg["content"]
    assert (saved.get("verificationNotices") or []) == notices


def test_bot_sinaliza_apoio_parcial_explicito_sem_poluir_prosa(monkeypatch):
    def decidir(inp, qs, **kw):
        return [{"name": qs[0]["name"], "probabilities": [{"value": "parcial", "probability": 1}]},
                _integral(qs[1])]

    monkeypatch.setattr(ms, "decide", decidir)
    texto = "Primeira afirmação [T1]. Outra afirmação [T1]."
    final, _, _, estado, claims, _ = engine._verify_bot_draft(texto, {"T1": "Outra afirmação."}, {"T1": _trecho(1)})
    assert estado == "parcial"
    assert final == texto
    assert len(claims.notices) == 1
    assert claims.notices[0]["label"] == "Apoio parcial" and "Primeira afirmação" in claims.notices[0]["text"]


def test_bot_preserva_limite_da_definicao_sem_liberar_fato_na_mesma_linha(monkeypatch):
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [_integral(q) for q in qs])
    citada = "Multicompléxis pode ser exigido em certas maxiproéxis [T1]."
    texto = f"{DEFINITION_LIMIT}\n\n{citada}\n\n{DEFINITION_LIMIT} É um fato inventado."
    final, _, _, estado, *_ = engine._verify_bot_draft(texto, {"T1": citada}, {"T1": _trecho(1)})
    assert estado == "parcial"
    assert final == f"{DEFINITION_LIMIT}\n\n{citada}"


@pytest.mark.parametrize("plano", [{"conceitos": ["recin"]}, {}])
def test_bot_nao_acessa_tesauro_na_leitura_fallback_ou_locucao(monkeypatch, plano):
    def proibido(*args, **kwargs):
        pytest.fail("O BOT não deve consultar o tesauro")

    monkeypatch.setattr(service, "current", proibido)
    monkeypatch.setattr(service, "expand", proibido)
    monkeypatch.setattr(planejamento, "planejar", lambda q: plano)
    monkeypatch.setattr(mini_funnel.compound, "_cohesion", lambda *a: {"kind": "locution"})
    monkeypatch.setattr(mini_funnel.compound, "unit_forms", lambda t: ["recuperação dos cons"])
    monkeypatch.setattr(ms, "decide", lambda *a, **kw: [])
    monkeypatch.setattr(ms, "term_context", lambda *a: {})
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **kw: {})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **kw: {})
    assert mini_funnel.run_mini_funnel("recin", ["dac"])["concepts"] == ["recin"]
    assert mini_funnel.run_mini_funnel("recuperação de cons", ["dac"])["concepts"] == ["recuperação de cons"]


@pytest.mark.parametrize("estado", ["indisponivel", "parcial"])
def test_bot_avisa_falha_na_frase_e_ao_reabrir(monkeypatch, conversa, estado):
    monkeypatch.setattr(engine, "run_mini_funnel", _funil)
    monkeypatch.setattr(ms, "llm", lambda *a, **kw: "Primeira ideia [T1]. Segunda ideia [T2].")
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [_integral(qs[0])] if estado == "parcial" else [])
    msg = engine.run_turn(conversa, "AB")["message"]
    assert msg["evidenceState"] == estado
    assert ("verificação de sustentação está indisponível" in msg["content"]) == (estado == "indisponivel")
    notices = msg.get("verificationNotices") or []
    assert any(n["label"] == "Sem conferência" and "Segunda ideia" in n["text"] for n in notices)
    assert any(n["label"] == "Sem conferência" and "Primeira ideia" in n["text"] for n in notices) == (estado == "indisponivel")
    assert routes.get_session(conversa)["session"]["messages"][-1] == msg


def test_bot_avisa_falha_na_frase_que_herda_citacao(monkeypatch, conversa):
    monkeypatch.setattr(engine, "run_mini_funnel", _funil)
    monkeypatch.setattr(ms, "llm", lambda *a, **kw: "A ideia tem duas partes. Primeira ideia [T1].")
    # Lote único: devolve apenas o parecer da 1ª (citada), deixando a 2ª (herdada) indisponível.
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [_integral(qs[0])])
    msg = engine.run_turn(conversa, "A")["message"]
    assert msg["evidenceState"] == "parcial"
    notices = msg.get("verificationNotices") or []
    assert any(n["label"] == "Sem conferência" and "A ideia" in n["text"] for n in notices)
    assert msg["evidenceClaims"]["indisponivel"] == 1


@pytest.mark.parametrize("tema", ["B", "sem base"])
def test_bot_resuma_so_usa_o_ultimo_turno(monkeypatch, conversa, tema):
    prompts = []

    def redigir(system, prompt, **kwargs):
        prompts.append(prompt)
        return "Segunda ideia [T2]." if "Texto do tema 2" in prompt else "Primeira ideia [T1]."

    monkeypatch.setattr(engine, "run_mini_funnel", _funil)
    monkeypatch.setattr(ms, "llm", redigir)
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [_integral(q) for q in qs])
    engine.run_turn(conversa, "A")
    engine.run_turn(conversa, tema)
    prompts.clear()
    msg = engine.run_turn(conversa, "Resuma")["message"]
    assert len(routes.get_session(conversa)["session"]["messages"]) == 6
    if tema == "sem base":
        assert not prompts and not msg["retrievedIds"] and not msg["citations"]
        assert msg["evidenceState"] == "insuficiente" and "resposta anterior" in msg["content"]
    else:
        assert msg["retrievedIds"] == msg["citations"] == ["T2"]
        assert len(prompts) == 1 and "[T1]" not in prompts[0]


def test_bot_relatorio_por_turno_e_reutilizacao(monkeypatch, conversa):
    def funil(q, *args, **kwargs):
        res = _funil(q)
        if q == "B":
            res["excerpts"] = [dict(_trecho(1), via="semantica", relevance=0.4)]
        elif q == "A":
            res["excerpts"] = [dict(_trecho(1), via="lexica", relevance=0.9)]
        return res

    monkeypatch.setattr(engine, "run_mini_funnel", funil)
    monkeypatch.setattr(ms, "llm", lambda *a, **kw: "Primeira ideia [T1].")
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [_integral(q) for q in qs])
    for pergunta in ("A", "B", "Resuma"):
        engine.run_turn(conversa, pergunta)
    sessao = routes.get_session(conversa)["session"]
    assert len(sessao["liveCitations"]) == 1
    relatorios = [m["retrievalReport"] for m in sessao["messages"] if m["role"] == "assistant"]
    assert [(i["id"], i["via"], i["relevance"]) for r in relatorios for i in r["items"]] == [
        ("T1", "lexica", 0.9), ("T1", "semantica", 0.4), ("T1", "semantica", 0.4),
    ]
    assert relatorios[1]["pipeline"]["approved"] == 1
    assert relatorios[1]["pipeline"]["reused"] == 0
    resumo = relatorios[2]
    assert not any(resumo["channels"].values())
    assert resumo["pipeline"]["reused"] == resumo["pipeline"]["cited"] == 1
    assert all(resumo["pipeline"][k] == 0 for k in ("rawTotal", "fused", "evaluated", "approved", "rejected"))


@pytest.mark.parametrize(("pergunta", "rota", "limites"), [
    ("Como recuperar cons?", "analitica", (120, 120, 200, 32)),
    ("O que são cons?", "simples", (120, 120, 200, 32)),
])
def test_bot_rota_e_limites_com_um_conceito(monkeypatch, pergunta, rota, limites):
    monkeypatch.setattr(mini_funnel, "_locution", lambda *a: None)
    monkeypatch.setattr(mini_funnel, "_read_query_ai", lambda *a: (["cons"], {}, "conceito"))
    monkeypatch.setattr(ms, "decide", lambda *a, **kw: [{"name": "route", "value": "analitica"}])
    monkeypatch.setattr(ms, "term_context", lambda *a: {})
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **kw: {})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **kw: {})
    res = mini_funnel.run_mini_funnel(pergunta, ["dac"])
    assert res["route"] == rota
    valores = res["funnelStats"]["limits"]
    assert tuple(valores[k] for k in ("lexLimit", "semLimit", "candidateBudget", "resultLimit")) == limites


def test_bot_sintese_com_uma_busca_e_uma_redacao(monkeypatch, conversa):
    buscas, redacoes, conferencias = [], [], []

    def buscar(q, *args, **kwargs):
        buscas.append(q)
        return {**_funil("AB"), "route": "analitica", "lowCoverage": True, "glossary": ["Apoio lexical"]}

    def redigir(system, prompt, **kwargs):
        redacoes.append((system, prompt))
        assert kwargs["rag"] is False
        return "Uma interpretação possível aproxima as duas ideias [T1, T2]."

    def conferir(inp, qs, **kwargs):
        conferencias.extend(qs)
        return [_integral(q) for q in qs]

    monkeypatch.setattr(engine, "run_mini_funnel", buscar)
    monkeypatch.setattr(ms, "llm", redigir)
    monkeypatch.setattr(ms, "decide", conferir)
    msg = engine.run_turn(conversa, "Qual a relação?")["message"]
    assert buscas == ["Qual a relação?"]
    [(system, prompt)] = redacoes
    assert VOICE in system and "planeje em silêncio" in system
    assert "premissas na própria frase" in system
    assert "Apoio lexical" in prompt and "Cobertura limitada" in prompt
    assert "sinalize brevemente ao usuário" not in prompt
    [conferencia] = conferencias
    assert all(t["text"] in conferencia["instructions"] for t in (_trecho(1), _trecho(2)))
    assert msg["citations"] == ["T1", "T2"] and msg["evidenceClaims"] == {"integral": 1}


def test_bot_reparo_preserva_voz_e_reconfere_sem_nova_busca(monkeypatch, conversa):
    buscas, redacoes = [], []

    def buscar(q, *args, **kwargs):
        buscas.append(q)
        return _funil("A")

    def redigir(system, prompt, **kwargs):
        redacoes.append(system)
        if len(redacoes) == 1:
            return "Isso ajuda a organizar a rotina [T1]. Afirmação inválida [T99]."
        assert "Afirmação inválida" not in prompt
        return "Organizar a rotina ajuda [T1]. Outra afirmação inválida [T98]."

    monkeypatch.setattr(engine, "run_mini_funnel", buscar)
    monkeypatch.setattr(ms, "llm", redigir)
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [_integral(q) for q in qs])
    msg = engine.run_turn(conversa, "Como organizar a rotina?")["message"]
    assert len(buscas) == 1 and len(redacoes) == 2
    assert all(VOICE in system for system in redacoes)
    assert msg["content"] == "Organizar a rotina ajuda [T1]."
    assert msg["removedCitations"] == 2


@pytest.mark.parametrize("solta", ["**Multicompléxis** é o completismo em várias vidas consecutivas.", "X é Y."])
def test_bot_definicao_nao_herda_citacao_de_outro_paragrafo(monkeypatch, solta):
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [_integral(q) for q in qs])
    citada = "Compléxis significa completismo existencial [T1]."
    texto, _, refs, estado, notas, _ = engine._verify_bot_draft(
        f"{solta}\n\n{citada}\n\nPara começar: anote suas dúvidas. O que deseja estudar?",
        {"T1": "Compléxis significa completismo existencial."}, {"T1": _trecho(1)},
    )
    assert solta not in texto and citada in texto
    assert "Para começar" in texto and "estudar?" in texto
    assert refs == ["T1"] and estado == "parcial" and notas["sem_evidencia"] == 1


def test_bot_porteira_unica_complementos_e_escopo(monkeypatch):
    chamadas, lexica, semantica = [], [], []

    def planejar(system, question, **kw):
        chamadas.append((kw["model"], kw["effort"]))
        return json.dumps({"tipo": "conceito", "conceitos": ["holossoma"],
                           "explicacao": ["energossoma", "Energossoma"], "relacao": ["psicossoma"],
                           "aplicacao": ["autodomínio holossomático"]})

    def buscar(term, sources, limit, order):
        lexica.append((term, sources, limit))
        return {"results": [{"indexId": "lo-tab", "row": 5, "text": "Obra fora da seleção."},
                            {"indexId": "dac", "row": 6, "text": "O energossoma é um veículo."}]}

    def sem(query, *args, **kwargs):
        semantica.append((query, kwargs["source_ids"]))
        return {}

    monkeypatch.setattr(ms, "llm", planejar)
    monkeypatch.setattr(ms, "decide", lambda inp, qs, **kw: [{"name": q["name"], "score": 4} for q in qs])
    monkeypatch.setattr(ms, "term_context", lambda *a: {})
    monkeypatch.setattr(ms, "occurrences_multi", buscar)
    monkeypatch.setattr(ms, "semantic_overview", sem)
    monkeypatch.setattr(mini_funnel, "_expand_continuity", lambda rows: (rows, 0))
    res = mini_funnel.run_mini_funnel("holossoma", ["dac"])
    assert chamadas == [(config.DEFAULTS["model"], "none")]
    assert sorted(t.lower() for t, _, _ in lexica) == [
        "autodomínio holossomático", "energossoma", "holossoma", "psicossoma"]
    assert len(semantica) == 2 and any("energossoma" in q for q, _ in semantica)
    assert all(s == ["dac"] for _, s, _ in lexica) and all(s == ["dac"] for _, s in semantica)
    assert [x["row"] for x in res["excerpts"]] == [6]
    assert res["funnelStats"]["channels"]["lexical"] == 4


def test_bot_plano_invalido_e_locucao(monkeypatch):
    monkeypatch.setattr(ms, "llm", lambda *a, **kw: "sem JSON")
    assert planejamento.planejar("recin") == {}
    assert planejamento.complementos({"explicacao": ["cons", "recuperação", "lucidez"]},
                                     ["recuperação de cons"]) == {"lucidez": "explicacao"}


def test_bot_diversifica_sem_duplicar_nem_ultrapassar_orcamento():
    textos = ["núcleo", "detalhe", "detalhe", "outro", "mecanismo", "contraste", "técnica"]
    itens = [(1, i, dict(_trecho(i), text=t)) for i, t in enumerate(textos)]
    dims = {"mecanismo": "explicacao", "contraste": "relacao", "técnica": "aplicacao"}
    assert [x["text"] for x in mini_funnel._selecionar(itens, 4, dims)] == [
        "núcleo", "mecanismo", "contraste", "técnica"]
    assert len(mini_funnel._selecionar(itens, 8, dims)) == 6
    longos = [(1, i, dict(_trecho(i), text=str(i).zfill(4) + "x" * 996)) for i in range(80)]
    assert len(mini_funnel._selecionar(longos, 80, {})) == 32


def test_bot_balance_sources_respeita_indice_de_importancia():
    # Com 3 obras e 12 vagas: obra peso 5 recebe teto maior que obra peso 2.
    approved = [
        *[(0.9 - i * 0.01, i, {"indexId": "blog-tertulias", "text": f"b{i}"}) for i in range(10)],
        *[(0.8 - i * 0.01, 20 + i, {"indexId": "dac", "text": f"d{i}"}) for i in range(10)],
        *[(0.7 - i * 0.01, 40 + i, {"indexId": "ecwv", "text": f"e{i}"}) for i in range(10)],
    ]
    picked = mini_funnel._balance_sources(approved, 12)
    counts = {s: sum(1 for x in picked if x["indexId"] == s) for s in ("dac", "ecwv", "blog-tertulias")}
    assert counts["dac"] >= counts["ecwv"] > counts["blog-tertulias"]

    # Peso customizado invertendo a prioridade altera a distribuição de vagas.
    custom = mini_funnel._balance_sources(approved, 12, source_weights={"blog-tertulias": 5, "dac": 1, "ecwv": 1})
    c_counts = {s: sum(1 for x in custom if x["indexId"] == s) for s in ("dac", "ecwv", "blog-tertulias")}
    assert c_counts["blog-tertulias"] > c_counts["dac"]


def test_bot_preserva_paragrafos_ancora_quando_fusao_atinge_teto(monkeypatch):
    monkeypatch.setattr(mini_funnel, "_locution", lambda *a: None)
    monkeypatch.setattr(mini_funnel, "_read_query_ai", lambda *a: (["paraprocedencia"], {}, "pergunta"))
    monkeypatch.setattr(ms, "term_context", lambda *a: {})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **kw: {})
    monkeypatch.setattr(
        ms, "occurrences_multi",
        lambda *a, **kw: {"results": [{"indexId": "dac", "row": i, "text": f"Trecho {i}"} for i in range(1, 25)]},
    )
    monkeypatch.setattr(
        mini_funnel, "_expand_anchor_chapters",
        lambda cands, concepts, seen: ([*cands, {"indexId": "dac", "row": 999, "text": "Âncora essencial", "anchorChapter": True}], 1),
    )
    monkeypatch.setattr(mini_funnel, "_expand_continuity", lambda rows: (rows, 0))
    seen_texts: list[str] = []

    def decide(inp, qs, **kw):
        seen_texts.extend(q["instructions"] for q in qs)
        return [{"name": q["name"], "score": 4} for q in qs]

    monkeypatch.setattr(ms, "decide", decide)
    mini_funnel.run_mini_funnel("paraprocedencia", ["dac"], candidate_budget=20, result_limit=10)
    assert any("Âncora essencial" in t for t in seen_texts)


def test_bot_frase_de_fechamento_apos_citacao_no_mesmo_paragrafo_herda_e_corta_contradicao(monkeypatch):
    def decidir(inp, qs, **kw):
        out = []
        for q in qs:
            val = "contradicao" if "contraditória" in q["instructions"] else "integral"
            out.append({"name": q["name"], "probabilities": [{"value": val, "probability": 1}]})
        return out

    monkeypatch.setattr(ms, "decide", decidir)
    draft = (
        "A paraconexão é o vínculo prévio entre consciências [T1]. "
        "Na prática, isso explica a continuidade assistencial. "
        "Essa ligação é contraditória ao paradigma."
    )
    final, _, ids, estado, claims, _ = engine._verify_bot_draft(draft, {"T1": "Vínculo prévio."}, {"T1": _trecho(1)})
    assert "continuidade assistencial" in final
    assert "contraditória" not in final
    assert ids == ["T1"] and estado == "parcial" and claims["contradicao"] == 1


def test_bot_contexto_complementar_exige_base_citada_e_corta_contradicao(monkeypatch):
    def decidir(inp, qs, **kw):
        out = []
        for q in qs:
            val = "contradicao" if "contradiz" in q["instructions"] else "integral"
            out.append({"name": q["name"], "probabilities": [{"value": val, "probability": 1}]})
        return out

    monkeypatch.setattr(ms, "decide", decidir)
    draft = (
        "Paraconexão é a ligação prévia entre consciências [T1].\n\n"
        "### Contexto complementar\n"
        "Em termos amplos, o tema dialoga com a convivência interconsciencial. "
        "Esta frase contradiz o corpus."
    )
    final, _, ids, estado, claims, _ = engine._verify_bot_draft(
        draft, {"T1": "Ligação prévia."}, {"T1": _trecho(1)}, allow_complementary=True,
    )
    assert "### Contexto complementar" in final
    assert "convivência interconsciencial" in final
    assert "contradiz o corpus" not in final
    assert ids == ["T1"] and claims["contradicao"] == 1

    # No estilo enciclopédico, a seção complementar não entra.
    enc, *_ = engine._verify_bot_draft(
        draft, {"T1": "Ligação prévia."}, {"T1": _trecho(1)}, allow_complementary=False,
    )
    assert "Contexto complementar" not in enc and "convivência interconsciencial" not in enc

    # Sem citação válida na resposta, contexto complementar sozinho continua insuficiente.
    sem_base = "### Contexto complementar\nTexto livre sem citação."
    vazio, pub, _, st, *_ = engine._verify_bot_draft(
        sem_base, {"T1": "Ligação prévia."}, {"T1": _trecho(1)}, allow_complementary=True,
    )
    assert vazio == "" and not pub and st == "insuficiente"


def test_bot_format_excerpts_agrupa_por_obra():
    from app.bot.context import format_excerpts

    formatted = format_excerpts([
        {"id": "T1", "indexId": "dac", "title": "Termo A", "text": "Primeiro."},
        {"id": "T2", "indexId": "ecwv", "title": "Verbete B", "text": "Segundo."},
        {"id": "T3", "indexId": "dac", "title": "Termo C", "text": "Terceiro."},
    ])
    assert "### Dicionário de Argumentos da Conscienciologia" in formatted
    assert "### Enciclopédia da Conscienciologia" in formatted
    assert formatted.index("[T1]") < formatted.index("[T3]") < formatted.index("[T2]")


def test_bot_reconhece_distincao_sustentada_e_sinaliza_causalidade_inventada(monkeypatch):
    t1 = dict(_trecho(1), title="Paraconexão",
              text="A paraconexão é o vínculo extra e intrafísico prévio entre consciências que embasa a assistencialidade.")
    t15 = dict(_trecho(15), title="Acoplamento Energético",
               text="O acoplamento energético é a interfusão das energias conscienciais entre duas ou mais consciências.")
    presented = {"T1": t1["text"], "T15": t15["text"]}
    by_id = {"T1": t1, "T15": t15}
    seen_rules: list[str] = []
    seen_instructions: dict[str, str] = {}

    def decidir(rules, qs, **kw):
        seen_rules.append(rules)
        out = []
        for q in qs:
            inst = q["instructions"]
            seen_instructions[inst.splitlines()[0]] = inst
            if "causa o acoplamento" in inst:
                out.append({"name": q["name"], "probabilities": [{"value": "sem_evidencia", "probability": 1}]})
            else:
                out.append(_integral(q))
        return out

    monkeypatch.setattr(ms, "decide", decidir)

    # 1. Distinção sustentada pelas duas definições no mesmo parágrafo recebe [T1] e [T15] juntos e sai sem aviso.
    distincao = (
        "Paraconexão e acoplamento energético são conceitos distintos. "
        "A paraconexão é um vínculo prévio ligado à assistencialidade [T1]. "
        "Já o acoplamento energético é a interfusão de energias conscienciais [T15]."
    )
    final_ok, _, ids_ok, estado_ok, claims_ok, _ = engine._verify_bot_draft(distincao, presented, by_id)
    assert estado_ok == "respondida" and not claims_ok.notices
    assert ids_ok == ["T1", "T15"] and "conceitos distintos" in final_ok
    assert any("conceitos distintos" in r and "relação causal" in r for r in seen_rules)
    inst_dist = next(v for k, v in seen_instructions.items() if "conceitos distintos" in k)
    assert "[T1]" in inst_dist and "[T15]" in inst_dist

    # 2. Relação causal inventada com os mesmos trechos é sinalizada (herdada) e cortada (citada).
    causal_herdada = (
        "A paraconexão sempre causa o acoplamento energético. "
        "A paraconexão é um vínculo prévio [T1]. "
        "O acoplamento energético é a interfusão de energias [T15]."
    )
    _, _, _, estado_ch, claims_ch, _ = engine._verify_bot_draft(causal_herdada, presented, by_id)
    assert estado_ch == "parcial"
    assert any(n["status"] == "sem_evidencia" and "causa o acoplamento" in n["text"] for n in claims_ch.notices)

    causal_citada = (
        "A paraconexão é um vínculo prévio [T1]. "
        "A paraconexão sempre causa o acoplamento energético [T1, T15]."
    )
    final_cc, _, _, estado_cc, claims_cc, _ = engine._verify_bot_draft(causal_citada, presented, by_id)
    assert estado_cc == "parcial" and "causa o acoplamento" not in final_cc and claims_cc.dropped == 1


def test_bot_porteira_aceita_conceito_corrigido_de_erro_de_digitacao():
    assert mini_funnel._anchored_or_typo("autoparaprocedência cursista", "autoparaprcedencia cursista")
    assert mini_funnel._anchored_or_typo("curso intermissivo", "cvurco intermibivo")
    assert not mini_funnel._anchored_or_typo("projeciologia", "cvurco intermibivo")
