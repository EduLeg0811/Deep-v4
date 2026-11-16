"""Funil de leitura (sem rede): nota + aspecto, duplicatas, mínimo por obra, intercalação e escolha por seção."""
import time

from app import funnel, pipeline

from .test_pipeline_offline import FakeMS, _run


def _e(src, rank, text, rel=None, aspects=None):
    it = {"rank": rank, "row": rank, "text": text}
    if rel is not None:
        it["relevance"] = rel
    if aspects:
        it["aspects"] = aspects
    return {"source": src.upper(), "indexId": src, "item": it}


def test_duplicatas_saem():
    a = _e("lo", 1, "A tenepes é a tarefa energética pessoal diária assistencial.")
    b = _e("dac", 1, "A tenepes é a tarefa energética pessoal diária assistencial.")
    c = _e("lo", 2, "Outro trecho bem diferente sobre a ofiex.")
    assert funnel.dedupe([a, b, c]) == [a, c]


def test_top_com_minimo_por_obra_e_intercalado():
    lo = [_e("lo", i, f"lo texto número {i} sobre o assunto x{i}", rel=0.9 - i / 100) for i in range(1, 11)]
    dac = [_e("dac", i, f"dac texto número {i} sobre outra coisa y{i}", rel=0.2) for i in range(1, 5)]
    chosen = funnel.pick_top(lo + dac, k=6, min_per_source=2)
    assert len(chosen) == 6
    assert sum(1 for e in chosen if e["indexId"] == "dac") == 2  # nota baixa, mas o mínimo da obra entra
    assert [e["indexId"] for e in chosen[:4]] == ["lo", "dac", "lo", "dac"]  # intercaladas


def test_base_prefere_o_trecho_original_a_parafrase():
    ideia = ("a programação existencial planejada antes do renascimento orienta a vida intrafísica da consciência "
             "com metas assistenciais tarefas evolutivas compromissos grupais")
    top = _e("lo", 1, "Proéxis: " + ideia + " definidas.", rel=0.95)
    para = _e("dac", 2, "Na proéxis, " + " e ".join(reversed(ideia.split())) + ".", rel=0.9)  # a mesma ideia, outra redação
    novo = _e("lo", 3, "A proéxis falha quando a consciência se dispersa em interesses mundanos, perde o rumo, "
                       "acumula frustrações, adia decisões e esquece os acordos feitos na intermissão", rel=0.8)
    outros = [_e("ec", 10 + i, f"texto curto {i}", rel=0.1) for i in range(3)]
    chosen = funnel.pick_top([top, para, novo] + outros, k=2, min_per_source=0, term="proéxis")
    assert top in chosen and novo in chosen and para not in chosen
    so_nota = funnel.pick_top([top, para, novo] + outros, k=2, min_per_source=0, term="proéxis", lam=0)
    assert top in so_nota and para in so_nota  # sem o desconto, a paráfrase de nota maior entra


def test_mmr_sem_notas_mantem_a_ordem_da_busca():
    pool = [_e("lo", i, f"trecho {i} " + "palavra comum repetida várias vezes aqui " * 3) for i in range(1, 6)]
    assert funnel._mmr(pool, 3) == pool[:3]


def test_secao_escolhe_pelo_aspecto():
    pool = [_e("lo", i, f"trecho {i} com conteúdo único {i}", rel=0.8,
                aspects={"definicao": 0.9} if i < 5 else {"contrapontos": 0.8}) for i in range(1, 15)]
    chosen = funnel.pick_for_section(pool, "analogias_antagonicos", k=8)
    tags = [max(e["item"]["aspects"], key=e["item"]["aspects"].get) for e in chosen]
    assert tags.count("contrapontos") >= 3 and tags.count("definicao") <= funnel.SECTION_BASE


def test_sem_aspectos_usa_os_melhores():
    pool = [_e("lo", i, f"trecho distinto número {i}") for i in range(1, 30)]
    assert len(funnel.pick_for_section(pool, "sinonimologia", k=10)) == 10


def test_decide_sem_perguntas_nao_chama_a_api(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("não deveria chamar o MainServer")

    monkeypatch.setattr(funnel.ms._session, "post", boom)
    assert funnel.ms.decide("x", []) == []


def test_rate_and_tag_falha_devolve_none(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("fora do ar")

    monkeypatch.setattr(funnel.ms, "decide", boom)
    assert funnel.rate_and_tag("x", "q", ["a"]) is None


class ManyMS(FakeMS):
    """Obras com 30 parágrafos distintos cada: o funil tem de onde escolher."""

    def occurrences(self, term, sid, size, ordering="bm25", whole=0):
        if sid in self.down:
            raise RuntimeError(f"{sid} fora do ar")
        if sid == "ec":
            return {"totalFound": 0, "results": []}
        rows = [{"id": f"{sid}:{i}", "row": i, "title": f"T{i}", "page": str(i),
                 "text": f"A {term} aparece no parágrafo {i} da obra {sid} com conteúdo próprio número {i * 7}.",
                 "metadata": {}} for i in range(1, min(size, 30) + 1)]
        return {"totalFound": 30, "results": rows}


def test_cards_leem_a_base_tematica(tmp_path, monkeypatch):
    calls: list[tuple[str, str]] = []
    fake = ManyMS()
    real_llm = fake.llm

    def llm(system, user, **k):
        calls.append((system, user))
        return real_llm(system, user, **k)

    fake.llm = llm
    job = _run(tmp_path, monkeypatch, fake, aiCanon=12)
    assert job.status == "done", job.error
    r = pipeline.load_saved(job.id)["result"]
    reading = r["reading"]
    assert reading["candidates"] == 60 and reading["rated"] == 60 and reading["canon"] == 12
    assert len(r["canon"]["items"]) == 12 and r["canon"]["items"][0]["id"] == "T1"
    # todos os avaliados, com o destino: os da base só apontam o trecho; os demais levam o texto encurtado
    rated = r["canon"]["rated"]
    ids = {x["id"] for x in r["canon"]["items"]}
    assert len(rated) == 60 and sum(x["status"] == "base" for x in rated) == 12
    scores = [x["score"] for x in r["canon"]["items"] + rated if "score" in x]  # nota contínua, de 0 a 10
    assert len(scores) == 60 and all(0 <= s <= 10 for s in scores)
    assert all(x["ref"] in ids for x in rated if x["status"] == "base")
    assert all(len(x["text"]) <= 700 and x["status"] in ("abaixo", "repetido", "fora") for x in rated if x["status"] != "base")
    # o dossiê lê a base canônica inteira (das duas obras)
    whole = [s for s, u in calls if "BASE CANÔNICA (12 trechos)" in s and "DOSSIÊ CONCEITUAL" in u]
    assert len(whole) == 1
    assert whole[0].count("[T") >= 12 and ("Lexico" in whole[0] or "Léxico" in whole[0]) and "Dicionário" in whole[0]
    # cada card sobre o conceito lê a sua base temática (a triagem dá nota alta a todos: o teto de cada bloco)
    thematic = [(s, u) for s, u in calls if "BASE TEMÁTICA (" in s]
    # desambiguação, especialidades, descritores, casuística, autopesquisa, as quatro analogias (uma chamada cada) e a Sinonimologia (por formas)
    assert len(thematic) == 10
    # a Sinonimologia lê a sua base temática por formas (ADR 0002, decisão 5), não a triagem por pergunta
    assert any("sinônimos ou equivalentes" in u for _, u in thematic)
    assert not any("MAIS PERTINENTES" in u or "CONSTELAÇÃO ANALÓGICA" in u for _, u in thematic)
    assert reading["sections"]["analogias_campos"] == 12 and reading["sections"]["especialidades"] == 10
    assert r["modules"]["sinonimologia"]["selection"] == "formas" and r["modules"]["desambiguacao"]["thematic"]
    # a aba Canônica guarda em quais bases cada trecho entrou e a nota de cada bloco
    assert all("desambiguacao" in x["blocks"] and len(x["blockScores"]) == 9 for x in r["canon"]["items"])
    rule = r["canon"]["blocks"]["desambiguacao"]  # a regra de cada bloco, para a aba Canônica
    assert len(r["canon"]["blocks"]) == 9 and rule["cut"] == 5 and rule["chosen"] == 12 and "DISTINGUE" in rule["questions"][0]
    # o item repetido entre os blocos das analogias sai dos blocos seguintes
    assert r["modules"]["analogias_campos"]["content"]
    # as seções sobre a palavra não leem a base
    assert not any("BASE" in s and "Termo a analisar etimologicamente" in u for s, u in calls)


class TriageMS(ManyMS):
    """Triagem por bloco: parafatos sem trecho; o resto com nota alta."""

    def decide(self, input_text, questions, **k):
        out = super().decide(input_text, questions, **k)
        return [dict(a, score=0) if a["name"].startswith("analogias_parafatos|") else a for a in out]


def test_bloco_sem_trecho_nao_e_redigido(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, TriageMS(), aiCanon=12)
    assert job.status == "done", job.error
    mods = job.result["modules"]
    assert mods["analogias_parafatos"]["note"] and not mods["analogias_parafatos"]["content"]
    assert mods["analogias_parafatos"]["focus"] == [] and mods["analogias_atributos"]["content"]


def test_bloco_sem_trecho_fica_so_com_o_aviso(tmp_path, monkeypatch):
    fake = TriageMS()
    real_llm, editorial = fake.llm, []

    def llm(system, user, **k):
        if k.get("vector_store"):  # 1.4.179: sem a interpretação editorial pelo acervo CONSTECA
            editorial.append(user)
        return real_llm(system, user, **k)

    fake.llm = llm
    job = _run(tmp_path, monkeypatch, fake, aiCanon=12)
    assert job.status == "done", job.error
    mod = job.result["modules"]["analogias_parafatos"]
    assert mod["note"] and "editorial" not in mod and editorial == []


class SlowTriageMS(ManyMS):
    """Triagem demorada: as seções sobre a palavra não a esperam."""

    def __init__(self):
        super().__init__()
        self.events: list[str] = []

    def decide(self, input_text, questions, **k):
        if any("|" in q["name"] for q in questions):
            time.sleep(0.4)
            self.events.append("triagem")
        return super().decide(input_text, questions, **k)


def test_secoes_sobre_a_palavra_nao_esperam_a_triagem(tmp_path, monkeypatch):
    fake = SlowTriageMS()
    real_llm = fake.llm

    def llm(system, user, **k):
        if "Termo a analisar etimologicamente" in user:
            fake.events.append("etimologia")
        return real_llm(system, user, **k)

    fake.llm = llm
    job = _run(tmp_path, monkeypatch, fake, aiCanon=12)
    assert job.status == "done", job.error
    assert fake.events.index("etimologia") < fake.events.index("triagem")
    assert job.result["modules"]["desambiguacao"]["thematic"]  # os blocos seguem lendo a base temática


class NoTriageMS(ManyMS):
    def decide(self, input_text, questions, **k):
        if any("|" in q["name"] for q in questions):
            raise RuntimeError("fora do ar")
        return super().decide(input_text, questions, **k)


def test_sem_triagem_cards_leem_a_base_inteira(tmp_path, monkeypatch):
    calls: list[str] = []
    fake = NoTriageMS()
    real_llm = fake.llm
    fake.llm = lambda system, user, **k: (calls.append(system), real_llm(system, user, **k))[1]
    job = _run(tmp_path, monkeypatch, fake, aiCanon=12)
    assert job.status == "done", job.error
    concept = [s for s in calls if "BASE CANÔNICA (12 trechos)" in s]
    # dossiê, desambiguação, especialidades, analogias, descritores, casuística, autopesquisa; a Sinonimologia lê a sua base por formas (não depende da triagem)
    assert len(set(concept)) == 1 and len(concept) == 7
    assert job.result["reading"]["sections"]["analogias"] == 6  # a dica por aspecto, como antes
    assert any("Triagem" in w for w in job.result["warnings"])


def test_base_canonica_corta_nota_baixa_e_fixa_o_verbete():
    def e(src, i, rel):
        return {"source": src, "indexId": src, "item": {"text": f"texto {src} {i} " + "único " * i, "rank": i,
                                                       "relevance": rel}}

    entries = [e("lo", i, 0.75) for i in range(1, 6)] + [e("dac", i, 0.25) for i in range(1, 4)]
    verbete = {"source": "Enciclopédia", "indexId": "ec", "item": {"text": "definição do verbete", "via": "verbete"}}
    chosen, stats = funnel.build_canon(entries, 4, 3, [verbete])
    assert chosen[0] is verbete and len(chosen) == 4
    assert stats["belowMin"] == 3 and all(x["indexId"] != "dac" for x in chosen)
    assert stats == {**stats, "candidates": 8, "rated": 8, "canon": 4, "pinned": 1}


def test_base_canonica_registra_o_destino_de_cada_candidato():
    def e(i, rel, text=None):
        return {"source": "lo", "indexId": "lo", "item": {"text": text or f"texto {i} " + "único " * i, "rank": i,
                                                         "relevance": rel}}

    orig, dup, low, extra = e(1, 0.75, "o mesmo parágrafo repetido aqui"), e(2, 0.75, "o mesmo parágrafo repetido aqui"), e(3, 0.25), e(4, 0.5)
    fate: dict = {}
    chosen, stats = funnel.build_canon([orig, dup, low, extra], 1, 3, None, "", fate)
    assert chosen == [orig]
    assert fate[id(orig)] == ("base", None) and fate[id(dup)] == ("repetido", orig)
    assert fate[id(low)] == ("abaixo", None) and fate[id(extra)] == ("fora", None)
    assert stats["duplicates"] == 1 and stats["belowMin"] == 1


def test_formula_do_termo():
    """«Termo: predicado», com ou sem o cabeçalho, e o termo como sujeito; não outro termo nem parágrafo longo."""
    assert funnel.is_formula("**Tenepes**. *Tenepes: seguro evolutivo.*", "Tenepes")
    assert funnel.is_formula("**Cosmoética**. Cosmoética: Estética suprema. Anticosmoética: Estática suprema.",
                             "cosmoetica")
    assert funnel.is_formula("Holopensenes: atmosferas pensênicas.", "Holopensene")
    assert not funnel.is_formula("**Tenepes**. Tenepes: teática da **interassistencialidade.**", "Interassistencialidade")
    assert not funnel.is_formula("**Simpatia**. Simpatia: afinidade cosmoética.", "Cosmoética")
    assert not funnel.is_formula("Tenepes: " + "palavra " * 60, "Tenepes")
    assert not funnel.is_formula("**Tenepes**. Tenepes: seguro evolutivo.", "")


def test_base_reserva_vaga_para_as_formulas_com_nota_baixa():
    def e(src, i, rel, text=None):
        return {"source": src, "indexId": src, "item": {"text": text or f"texto {src} {i} " + "único " * i,
                                                       "rank": i, "relevance": rel}}

    entries = [e("lo", i, 0.75) for i in range(1, 6)]
    forms = [e("lo", 10 + i, 0.1, f"**Tenepes**. Tenepes: fórmula {w}.") for i, w in
             enumerate(["seguro evolutivo", "megaportal interdimensional"])]
    verbete = {"source": "Enciclopédia", "indexId": "ec", "item": {"text": "definição do verbete", "via": "verbete"}}
    chosen, stats = funnel.build_canon(entries + forms, 5, 3, [verbete], "Tenepes")
    assert chosen[0] is verbete and chosen[1:3] == forms  # logo após os fixos
    assert len(chosen) == 5 and stats["formulas"] == 2 and stats["belowMin"] == 0
    # sem o termo, nada é fórmula: a nota baixa as tira
    chosen, stats = funnel.build_canon(entries + forms, 5, 3, [verbete])
    assert not any(x in chosen for x in forms) and stats["formulas"] == 0 and stats["belowMin"] == 2


def test_formulas_alem_da_reserva_disputam_com_nota_minima(monkeypatch):
    monkeypatch.setattr(funnel, "FORMULA_MAX", 1)
    forms = [{"source": "lo", "indexId": "lo", "item": {"text": f"Tenepes: fórmula {w}.", "rank": i, "relevance": r}}
             for i, (w, r) in enumerate([("alta", 0.75), ("baixa", 0.1), ("media", 0.5)], start=1)]
    chosen, stats = funnel.build_canon(forms, 10, 3, None, "Tenepes")
    assert chosen[0] is forms[0] and stats["formulas"] == 1
    assert forms[2] in chosen and forms[1] not in chosen  # a de nota baixa, fora da reserva, sai


def test_definicao_do_glossario_mantem_o_numero_na_base():
    """A base reaproveita o número que a definição literal já recebeu, mesmo que o banco a registrasse por outra
    chave (ex.: campo de origem ou posição da citação)."""
    from app.citations import CitationBank
    from app.research import bank_entries
    from app.steps import _entries_text

    bank = CitationBank()
    cid = bank.add("Obra — Autora", {"text": "Definição literal.", "row": 5, "provenance": {"unit_id": "u:5:a"}}, "ec")
    pinned = bank_entries(f"Definição literal.\nFonte: [{cid}] Autora", bank)
    pinned[0]["item"]["row"] = "outra-chave"  # o banco a numeraria de novo
    ids: list[str] = []
    _entries_text(pinned, bank, ids_out=ids)
    assert ids == [cid] and len(bank.export()) == 1


def test_base_com_todas_as_obras_e_rapida_e_representa_cada_obra():
    """3.400 candidatos (17 obras × 200): só os melhores passam pela remoção de repetidos, que compara pares."""
    import time

    entries = [{"source": f"o{i % 17}", "indexId": f"o{i % 17}",
                "item": {"text": f"trecho {i} " + " ".join(f"p{i}x{j}" for j in range(60)), "rank": i,
                         "relevance": 0.5 + (i % 3) * 0.25}} for i in range(3400)]
    t0 = time.perf_counter()
    chosen, _ = funnel.build_canon(entries, 80, 3)
    assert time.perf_counter() - t0 < 3 and len(chosen) == 80
    assert len({e["indexId"] for e in chosen}) == 17  # o mínimo por obra segue valendo


def test_teto_de_candidatos_somadas_as_obras(tmp_path, monkeypatch):
    """Cada obra fica com até aiPool candidatos, mas o total, somadas as obras, tem teto (aiTotal)."""
    sizes: list[int] = []

    class SpyMS(ManyMS):
        def occurrences(self, term, sid, size, ordering="bm25", whole=0):
            if sid != "ec":
                sizes.append(size)
            return super().occurrences(term, sid, size, ordering)

    job = _run(tmp_path, monkeypatch, SpyMS(), aiPool=200, aiTotal=100, sistematizacao=False)  # 2 obras: 50 por obra; a remissiologia lê 200
    assert job.status == "done", job.error
    assert max(sizes) == 100  # a busca olha 2× além dos 50, à procura de parágrafos com sinal de definição


def _ent(i, rel, aspect, text=None, src="lo"):
    return {"source": src, "indexId": src, "item": {"text": text or f"parágrafo {i} " + f"palavra{i} " * 12,
                                                    "rank": i, "relevance": rel, "aspects": {aspect: 1.0}}}


def test_piso_tira_quem_so_menciona_mesmo_com_corte_zero():
    so_menciona, informa = _ent(1, 0.1, "contextos"), _ent(2, 0.3, "contextos")  # 1,0 e 3,0 de 10
    chosen, stats = funnel.build_canon([so_menciona, informa], 10, 0)
    assert chosen == [informa] and stats["belowMin"] == 1


def test_base_reserva_vagas_por_aspecto_quando_o_teto_aperta():
    defs = [_ent(i, 0.9, "definicao", src=f"o{i % 3}") for i in range(1, 21)]
    ctx = [_ent(100 + i, 0.5, "contextos", src=f"o{i % 3}") for i in range(1, 6)]
    chosen, _ = funnel.build_canon(defs + ctx, 10, 3)
    assert sum(funnel.main_aspect(e) == "contextos" for e in chosen) == funnel.aspect_quota(10)
    chosen, _ = funnel.build_canon(defs[:4] + ctx, 10, 3)  # cabem todos: nada muda
    assert len(chosen) == 9


def test_mesma_ideia_confirmada_sai_como_repetido():
    a = _ent(1, 0.8, "definicao", "A parapatologia estuda a patologia dos veículos de manifestação da consciência "
                                  "holossoma holochacra psicossoma mentalsoma excluindo o soma")
    b = _ent(2, 0.7, "definicao", "Pela holossomática a parapatologia é a patologia dos veículos de manifestação da "
                                  "consciência holossoma holochacra psicossoma mentalsoma exceto o soma")
    assert funnel.idea_pairs([a, b], "holossoma") == [(a, b)]
    fate: dict = {}
    chosen, stats = funnel.build_canon([a, b], 10, 3, None, "", fate, {frozenset((id(a), id(b)))})
    assert chosen == [a] and fate[id(b)] == ("repetido", a) and stats["duplicates"] == 1
    chosen, _ = funnel.build_canon([a, b], 10, 3)  # sem confirmação, ficam os dois
    assert len(chosen) == 2
