"""Vitrines: a escolha entre os encontrados da pesquisa e o formato das pensatas, sem rede."""
from app import showcase


def test_pensata_ganha_titulo_em_negrito_com_ponto():
    assert showcase._with_title("**Amor**. O amor é sempre o mesmo.", "Amor") == "**Amor.** O amor é sempre o mesmo."
    assert showcase._with_title("O amor é sempre o mesmo.", "Amor") == "**Amor.** O amor é sempre o mesmo."
    assert showcase._with_title("**17/01/2015**: **Amor**. Texto.", "Amor") == "**Amor.** Texto."


def test_exemplologia_sai_da_argumentologia():
    assert showcase._argumento({"argumentologia": "Exemplologia: a = b; c = d"}) == ("a = b; c = d", "")
    assert showcase._argumento({"argumentologia": "Outra coisa"}) == ("", "Outra coisa")


def test_vitrine_busca_as_secoes_do_verbete_na_versao_escolhida(monkeypatch):
    found = _found("ec-all", "ATITUDE ANTIPROÉXIS")
    found["item"].update(kind="definologia", entryId="ec-all:v94", text="A atitude antiproéxis é toda ação.")
    calls = []

    def full(title, source, *, entry_id):
        calls.append((title, source, entry_id))
        return {"title": "Atitude Antiproéxis", "data": {
            "author": "Waldo Vieira", "date": "01/12/2005", "exemplologia": "miniatitude = minidissidência",
        }}

    monkeypatch.setattr(showcase.corpus_gate.apoio, "verbete_full", full)
    entry, = showcase.suggested_entries([found], 1, source="ec-all")
    assert calls == [("ATITUDE ANTIPROÉXIS", "ec-all", "ec-all:v94")]
    assert entry["title"] == "Atitude Antiproéxis"
    assert entry["author"] == "Waldo Vieira"
    assert entry["exemplologia"] == "miniatitude = minidissidência"
    assert showcase.suggested_entries([found], 1) == []


def _found(sid, title, rel=None, via="lexical", row=1, score=0.0, author=""):
    """Um encontrado da pesquisa (a base ampla avaliada pelo funil)."""
    meta = [{"key": "number", "label": "Nº", "value": str(row)}] + ([{"key": "author", "label": "Autor", "value": author}]
                                                                     if author else [])
    item = {"row": row, "title": title, "text": f"texto de {title}", "score": score, "via": via, "meta": meta,
            **({"relevance": rel} if rel is not None else {})}
    return {"source": sid.upper(), "indexId": sid, "item": item}


def test_vitrine_omite_card_sem_conteudo_quando_o_verbete_esta_indisponivel(monkeypatch):
    found = _found("ecwv", "Soma")
    found["item"].update(kind="argumentologia", entryId="ecwv:entry:0804")

    def unavailable(*args, **kwargs):
        raise showcase.ms.MainServerError("indisponível")

    monkeypatch.setattr(showcase.corpus_gate.apoio, "verbete_full", unavailable)
    assert showcase.suggested_entries([found], 1) == []
    found["item"].update(kind="definologia", text="**Definologia.** O soma é o corpo humano.")
    entry, = showcase.suggested_entries([found], 1)
    assert entry["definition"] == "O soma é o corpo humano."


def test_vitrine_le_os_encontrados_pela_nota_e_descarta_os_fracos():
    found = [_found("ecwv", "Interpretação", 0.25, row=1), _found("ecwv", "Interprisão Grupocármica", 1.0, row=2),
             _found("ecwv", "Escravagismo", 0.75, row=3), _found("lo-tab", "Pensata", 1.0, row=9)]
    out = showcase.from_found(found, showcase.EC)
    assert [s["row"]["title"] for s in out] == ["Interprisão Grupocármica", "Escravagismo"]  # abaixo de RATE_MIN sai
    assert out[0]["score"] == 1.0 and out[1]["score"] == 0.75 and out[0]["relevance"] == 1.0


def test_o_mesmo_verbete_achado_pelas_duas_buscas_conta_uma_vez():
    found = [_found("ecwv", "Recin", 0.5, row=1), _found("ecwv", "Recin", 0.9, via="semantic", row=7)]
    out = showcase.from_found(found, showcase.EC)
    assert len(out) == 1 and out[0]["relevance"] == 0.9 and out[0]["by"] == ["lexical", "semantic"]


def test_sem_notas_fica_a_ordem_da_busca_sem_descarte():
    found = [_found("lo-tab", "A", score=1.0, row=1), _found("lo-tab", "B", score=3.0, row=2)]
    out = showcase.from_found(found, showcase.LO)
    assert [s["row"]["title"] for s in out] == ["B", "A"] and "relevance" not in out[0]


def test_sem_a_obra_entre_os_encontrados_a_vitrine_fica_vazia():
    assert showcase.from_found([_found("dac", "X", 1.0)], showcase.EC) == []
    assert showcase.selected_thoughts([_found("dac", "X", 1.0)], 5) == []


def test_pensatas_saem_com_titulo_e_sem_repetidas():
    found = [_found("lo-tab", "Amor", 1.0, row=1), _found("lo-tab", "Amor", 0.9, row=2)]  # mesmo texto em dois registros
    out = showcase.selected_thoughts(found, 5)
    assert [t["text"] for t in out] == ["**Amor.** texto de Amor"]


def test_vitrines_vao_para_a_pesquisa_ao_fechar_a_etapa(tmp_path, monkeypatch):
    """As abas ganham verbetes e pensatas junto com o fim do pill, não só no fim da pesquisa."""
    from app import pipeline, run_side

    from .test_pipeline_offline import FakeMS, _run

    monkeypatch.setattr(run_side, "suggested_entries", lambda *a, **k: [{"title": f"V{i}"} for i in range(5)])
    monkeypatch.setattr(run_side, "selected_thoughts", lambda *a, **k: [{"title": "P"}])
    seen = {}
    step = pipeline.Job.step

    def spy(self, sid, status, detail=""):
        if sid == "vitrines" and status == "done":
            seen.update(verbetes=self.result.get("verbetes"), more=self.result.get("verbetesMore"),
                        pensatas=self.result.get("pensatas"), detail=detail)
        step(self, sid, status, detail)

    monkeypatch.setattr(pipeline.Job, "step", spy)
    job = _run(tmp_path, monkeypatch, FakeMS(), showcaseTotal=2)
    assert job.status == "done", job.error
    assert [v["title"] for v in seen["verbetes"]] == ["V0", "V1"] and len(seen["more"]) == 3
    assert seen["pensatas"] == [{"title": "P"}] and seen["detail"] == "2 verbetes · 1 pensatas"
    assert job.result["verbetes"] == seen["verbetes"]


def test_nota_zero_vale_mais_que_sem_nota_entre_repetidos():
    """1.4.188: a nota 0 não é «sem nota» (falsy-zero) ao escolher o registro de um verbete achado duas vezes."""
    found = [_found("ecwv", "Recin", None, via="semantic", row=7), _found("ecwv", "Recin", 0.0, row=1),
             _found("ecwv", "Outro", 0.9, row=2)]
    out = showcase.from_found(found, showcase.EC)
    assert [s["row"]["title"] for s in out] == ["Outro"]  # o Recin ficou com a nota 0 (abaixo do mínimo), não sem nota


def test_corte_configuravel_nas_vitrines():
    found = [_found("ecwv", "Alto", 0.7, row=1), _found("ecwv", "Medio", 0.42, row=2), _found("ecwv", "Baixo", 0.1, row=3)]
    assert [s["row"]["title"] for s in showcase.from_found(found, showcase.EC)] == ["Alto"]
    assert [s["row"]["title"] for s in showcase.from_found(found, showcase.EC, min_rate=0.4)] == ["Alto", "Medio"]
    assert [s["row"]["title"] for s in showcase.from_found(found, showcase.EC, min_rate=0.0)] == ["Alto", "Medio", "Baixo"]


def test_semantic_entries_da_seleta_sem_divisao_por_autor():
    """Na Seleta os blocos não têm autor próprio: a vitrine lê todos os verbetes, um por `entry_id`."""
    sem = {
        "groups": [{
            "matches": [
                {"index_id": "ecwv", "text": "def recin", "score": 0.62,
                 "metadata": {"title": "Recin", "author": "", "number": 10, "area": "Invexologia", "entry_id": "recin",
                              "kind": "definologia"}},
                {"index_id": "ecwv", "text": "def recin grupal", "score": 0.78,
                 "metadata": {"title": "Recin Grupal", "author": "", "number": 11, "entry_id": "recin-grupal",
                              "kind": "definologia"}},
            ]
        }]
    }
    entries = showcase.semantic_entries(sem, showcase.EC)
    assert [s["row"]["title"] for s in showcase.from_found(entries, showcase.EC)] == ["Recin Grupal", "Recin"]


def test_vitrine_modo_canonico_passa_corte_e_modo_independente_usa_semantica_vetorial(tmp_path, monkeypatch):
    from app import pipeline, run_side
    from .test_pipeline_offline import FakeMS, _run

    calls: list[dict] = []

    class SpyMS(FakeMS):
        def install(self, mp):
            super().install(mp)
            mp.setattr(pipeline.ms, "semantic_overview", lambda term, limit, min_score, use_rag=True,
                       context_model=None, context_effort=None, source_ids=None, exclude_lexical=True, vector=None:
                       calls.append({"term": term, "source_ids": source_ids, "min_score": min_score,
                                     "use_rag": use_rag, "exclude_lexical": exclude_lexical, "vector": vector}) or {"groups": []})

    seen_canon = {}
    monkeypatch.setattr(run_side, "suggested_entries",
                        lambda found, n, min_rate=showcase.RATE_MIN, **kw:
                        seen_canon.update(min_rate=min_rate) or [{"title": "C1"}])
    monkeypatch.setattr(run_side, "selected_thoughts",
                        lambda found, n, min_rate=showcase.RATE_MIN: [{"title": "P1"}])

    # 1) Base canônica passa showcaseCut / 10.0 como min_rate
    calls.clear()
    job_canon = _run(tmp_path, monkeypatch, SpyMS(), showcaseTotal=4, showcaseMode="canon", showcaseCut=3, sources=["ecwv"])
    assert job_canon.status == "done", job_canon.error
    assert seen_canon == {"min_rate": 0.3}
    assert all(not (c["use_rag"] and c["exclude_lexical"] is False) for c in calls)

    # 2) Independente chama semantic_overview para a Seleta e o Léxico, mesmo sem a Seleta nas obras
    calls.clear()
    seen_ind = {}
    monkeypatch.setattr(run_side, "suggested_entries",
                        lambda found, n, min_rate=showcase.RATE_MIN, **kw: seen_ind.update(ok=True) or [{"title": "I1"}])
    job_ind = _run(tmp_path, monkeypatch, SpyMS(), showcaseTotal=4, showcaseMode="independent",
                   sources=["lo-tab"], semanticMinScore=0.55)
    assert job_ind.status == "done", job_ind.error
    assert seen_ind == {"ok": True}
    ind_calls = [c for c in calls if not c["use_rag"] and c["exclude_lexical"] is False and c["min_score"] == 0.55]
    assert sorted(c["source_ids"] for c in ind_calls) == [["ecwv"], ["lo-tab"]]


def test_score_candidates_usa_showcase_q_sem_mutar_base_canonica(monkeypatch):
    from app import funnel

    seen: dict = {}

    def fake_rate(rate_input, question, texts, *, aspects=True, levels=None, term=""):
        seen["question"] = question
        seen["levels"] = levels
        seen["texts"] = list(texts)
        return [{"relevance": 0.9, "aspects": {}} for _ in texts]

    monkeypatch.setattr(funnel, "rate_and_tag", fake_rate)
    orig = {
        "indexId": "lo",
        "item": {"row": 1, "title": "Paraprocedenciologia", "text": "A paraprocedência é o megamagistério.", "relevance": 0.43},
    }
    scored = showcase.score_candidates([orig], "Paraprocedência", "lo", "Conceito: Paraprocedência")
    assert len(scored) == 1
    assert scored[0]["item"]["relevance"] == 0.9
    assert orig["item"]["relevance"] == 0.43  # nunca muta a nota original da Base Canônica
    assert "AFINIDADE TEMÁTICA REAL" in seen["question"]
    assert seen["levels"] == showcase.SHOWCASE_LEVELS
