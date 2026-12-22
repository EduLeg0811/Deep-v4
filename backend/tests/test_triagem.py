"""Triagem dos candidatos da Porteira (ADR 0003, etapa 1) — sem rede, com a Decisions simulada."""
from app import mainserver as ms
from app import triagem


def _setup(monkeypatch, answers_by_form, snippets=None):
    asked = []
    snippets = snippets if snippets is not None else {}

    def decide(input_text, questions, timeout=30):
        asked.append((input_text, questions))
        out = []
        for q in questions:
            form = q["instructions"].split("«")[1].split("»")[0]
            choice = answers_by_form.get(form)
            out.append({"name": q["name"], "type": "choice", "choice": choice,
                        "probabilities": [{"value": choice, "probability": 0.95}] if choice else []})
        return out

    monkeypatch.setattr(ms, "decide", decide)
    monkeypatch.setattr(triagem, "_common", lambda words: set())
    monkeypatch.setattr(triagem, "_snippets", lambda form, term, sources: snippets.get(form, [f"trecho com {form}"]))
    return asked


def test_classifica_e_pergunta_uma_vez(monkeypatch):
    asked = _setup(monkeypatch, {"autoproéxis": "vizinho", "epopeia autobiográfica": "fora", "programação existencial": "mesmo"})
    cands = [{"form": "proéxis", "layer": "nucleo"},  # o próprio termo: fora da conta
             {"form": "autoproéxis", "layer": "radical"},
             {"form": "epopeia autobiográfica", "layer": "sinonimo"},
             {"form": "programação existencial", "layer": "vizinhanca"}]
    out = triagem.triage("proéxis", cands, ["lo"], sense="programação existencial")
    assert out["classes"] == {"autoproéxis": "vizinho", "epopeia autobiográfica": "fora", "programação existencial": "mesmo"}
    assert out["asked"] == 3 and len(asked) == 1
    assert "Sentido técnico de referência: programação existencial" in asked[0][0]
    assert out["disagree"] == [{"form": "epopeia autobiográfica", "layer": "sinonimo", "class": "fora"}]


def test_flexao_e_mesmo_sem_pergunta(monkeypatch):
    asked = _setup(monkeypatch, {})
    out = triagem.triage("cosmoética", [{"form": "cosmoéticas", "layer": "nucleo"}], ["lo"])
    assert out["classes"] == {"cosmoéticas": "mesmo"} and out["asked"] == 0 and asked == []


def test_contido_no_termo_ou_no_nucleo_nao_e_perguntado(monkeypatch):
    """1.5.032: «sua programação existencial» já vem pela busca de «programação existencial» (núcleo)."""
    asked = _setup(monkeypatch, {"programação existencial": "mesmo"})
    cands = [{"form": "programação existencial", "layer": "nucleo"},
             {"form": "sua programação existencial", "layer": "vizinhanca"},
             {"form": "consecução da programação existencial", "layer": "vizinhanca"},
             {"form": "proéxis grupal", "layer": "familia"},
             {"form": "autoproéxis", "layer": "radical"}]  # palavra inteira: autoproéxis não contém «proéxis»
    out = triagem.triage("proéxis", cands, ["lo"])
    assert out["classes"]["sua programação existencial"] == "contido"
    assert out["classes"]["consecução da programação existencial"] == "contido"
    assert out["classes"]["proéxis grupal"] == "contido"
    asked_forms = [q["instructions"].split("«")[1].split("»")[0] for q in asked[0][1]]
    assert asked_forms == ["programação existencial", "autoproéxis"]
    assert out["disagree"] == []  # contido não é discordância


def test_dois_trechos_vao_na_pergunta(monkeypatch):
    asked = _setup(monkeypatch, {"depuração": "mesmo"},
                   snippets={"depuração": ["a decantação, ou depuração, do saber", "a depuração das espécies"]})
    triagem.triage("decantação", [{"form": "depuração", "layer": "sinonimo"}], ["lo"])
    text = asked[0][1][0]["instructions"]
    assert "1. «a decantação, ou depuração, do saber»" in text and "2. «a depuração das espécies»" in text


def test_sem_trecho_ou_sem_resposta_fica_incerto(monkeypatch):
    _setup(monkeypatch, {"maxiproéxis": None}, snippets={"neoproéxis": []})
    out = triagem.triage("proéxis", [{"form": "neoproéxis", "layer": "radical"}, {"form": "maxiproéxis", "layer": "radical"}],
                         ["lo"])
    assert out["classes"] == {"neoproéxis": "incerto", "maxiproéxis": "incerto"}
    assert out["disagree"] == []


def test_sem_trecho_novo_usa_o_que_ja_veio(monkeypatch):
    asked = _setup(monkeypatch, {"decantada": "fora"}, snippets={"decantada": []})
    triagem.triage("decantação", [{"form": "decantada", "layer": "radical", "snippet": "decantada pelos poetas"}], ["lo"])
    assert "decantada pelos poetas" in asked[0][1][0]["instructions"]


def test_decisions_fora_do_ar_nao_derruba(monkeypatch):
    _setup(monkeypatch, {})

    def boom(*a, **k):
        raise ms.MainServerError("HTTP 503")

    monkeypatch.setattr(ms, "decide", boom)
    out = triagem.triage("proéxis", [{"form": "autoproéxis", "layer": "radical"}], ["lo"])
    assert out["classes"] == {"autoproéxis": "incerto"} and "503" in out["error"]


def test_trecho_com_o_termo_junto_vem_primeiro(monkeypatch):
    rows = [{"text": "A depuração das espécies pela seleção natural."},
            {"text": "Outro uso qualquer de depuração."},
            {"text": "A decantação, ou depuração, dos saberes."}]
    monkeypatch.setattr(ms, "occurrences_multi", lambda form, sources, n, order: {"results": rows})
    got = triagem._snippets("depuração", "decantação", ["lo"])
    assert got == ["A decantação, ou depuração, dos saberes.", "A depuração das espécies pela seleção natural."]


def test_candidatos_da_resposta_da_porteira():
    preview = {"forms": [{"form": "proexes", "layer": "nucleo", "docs": 4},
                         {"form": "sumida", "layer": "familia", "docs": 0},
                         {"form": "decantada", "layer": "radical", "docs": 2, "snippet": "x", "sense": "other"}],
               "synonyms": [{"form": "programação existencial", "docs": 9}]}
    assert triagem.candidates_of(preview) == [
        {"form": "proexes", "layer": "nucleo", "docs": 4},
        {"form": "decantada", "layer": "radical", "docs": 2, "snippet": "x", "sense": "other"},
        {"form": "programação existencial", "layer": "sinonimo", "docs": 9}]


def test_familia_do_thesaurus_e_vizinho_sem_pergunta(monkeypatch):
    """1.5.032: derivação nunca é sinônimo; perguntada, a Decisions punha «conscienciologia» fora."""
    asked = _setup(monkeypatch, {})
    out = triagem.triage("consciência", [{"form": "conscienciologia", "layer": "familia"}], ["lo"])
    assert out["classes"] == {"conscienciologia": "vizinho"} and asked == []


def test_flexao_do_nucleo_e_mesmo(monkeypatch):
    _setup(monkeypatch, {"tarefa energética pessoal": "mesmo"})
    out = triagem.triage("tenepes", [{"form": "tarefa energética pessoal", "layer": "nucleo"},
                                     {"form": "tarefas energéticas pessoais", "layer": "nucleo"}], ["lo"])
    assert out["classes"]["tarefas energéticas pessoais"] == "mesmo" and out["asked"] == 1


def test_sem_trecho_junto_vao_os_dois_primeiros(monkeypatch):
    rows = [{"text": "A depuração das espécies."}, {"text": "A depuração do paracérebro."}, {"text": "Terceiro."}]
    monkeypatch.setattr(ms, "occurrences_multi", lambda form, sources, n, order: {"results": rows})
    assert triagem._snippets("depuração", "decantação", ["lo"]) == ["A depuração das espécies.", "A depuração do paracérebro."]


def test_radical_usa_o_sentido_ja_conferido(monkeypatch):
    asked = _setup(monkeypatch, {})
    out = triagem.triage("decantação", [{"form": "decantada", "layer": "radical", "sense": "other"},
                                        {"form": "decantador", "layer": "radical", "sense": "same"},
                                        {"form": "decantável", "layer": "radical", "sense": "unknown"}], ["lo"])
    assert out["classes"] == {"decantada": "fora", "decantador": "vizinho", "decantável": "incerto"} and asked == []


def test_veredito_pelas_probabilidades():
    """1.5.034: mesmo só com folga; fora só com maioria; a incerteza mantém classe própria."""
    def ans(m, v, f):
        return {"choice": "x", "probabilities": [{"value": "mesmo", "probability": m}, {"value": "vizinho", "probability": v},
                                                 {"value": "fora", "probability": f}]}

    assert triagem.verdict(ans(0.52, 0.46, 0.02))[0] == "incerto"
    assert triagem.verdict(ans(0.8, 0.18, 0.02))[0] == "mesmo"
    assert triagem.verdict(ans(0.1, 0.45, 0.45))[0] == "incerto"
    assert triagem.verdict(ans(0.1, 0.82, 0.08))[0] == "vizinho"
    assert triagem.verdict(ans(0.0, 0.3, 0.7))[0] == "fora"
    assert triagem.verdict(ans(0.62, 0.20, 0.04), proposed_synonym=True)[0] == "mesmo"
    assert triagem.verdict(ans(0.62, 0.31, 0.04), proposed_synonym=True)[0] == "mesmo"
    assert triagem.verdict(ans(0.62, 0.33, 0.04), proposed_synonym=True)[0] == "incerto"
    assert triagem.verdict(ans(0.62, 0.20, 0.04))[0] == "incerto"
    assert triagem.verdict({"choice": "fora"}) == ("incerto", {})
    assert triagem.verdict(None) == ("incerto", {})



def test_ruido_por_frequencia_sai_sem_pergunta(monkeypatch):
    """1.5.034: a forma comum demais (fora do núcleo) é «fora» sem pergunta; a do núcleo nunca é cortada."""
    asked = _setup(monkeypatch, {"consciências": "mesmo"})
    out = triagem.triage("consciência", [{"form": "você", "layer": "vizinhanca", "docs": 4000},
                                         {"form": "seres", "layer": "nucleo", "docs": 4000}], ["lo"], term_docs=500)
    assert out["classes"]["você"] == "fora" and out["noise"] == ["você"]
    assert [q["instructions"].split("«")[1].split("»")[0] for q in asked[0][1]] == ["seres"]
    assert not triagem.noisy(1000, 500) and triagem.noisy(2500, 500) and not triagem.noisy(250, 10)



def test_palavra_comum_sai_sem_pergunta(monkeypatch):
    """1.5.034: «você» (vizinhança de consciência) é palavra comum: fora, sem a pergunta do sentido."""
    asked = _setup(monkeypatch, {"ser pensante": "mesmo"})
    seen = []
    monkeypatch.setattr(triagem, "_common", lambda words: seen.append(words) or {"você"})
    out = triagem.triage("consciência", [{"form": "você", "layer": "vizinhanca"},
                                         {"form": "ser pensante", "layer": "sinonimo"}], ["lo"])
    assert seen == [["você"]]  # só as palavras soltas vão ao filtro
    assert out["classes"] == {"você": "fora", "ser pensante": "mesmo"} and out["noise"] == ["você"]
    assert len(asked[0][1]) == 1


def test_sinonimo_comum_e_conferido_na_acepcao_antes_de_excluir(monkeypatch):
    asked = _setup(monkeypatch, {"poltrona": "mesmo"},
                   snippets={"poltrona": ["A cadeira e a poltrona são mais ergonômicas do que as almofadas."]})
    monkeypatch.setattr(triagem, "_common", lambda words: {"poltrona", "você"})
    candidates = [{"form": "poltrona", "layer": "sinonimo", "docs": 26},
                  {"form": "você", "layer": "vizinhanca", "docs": 30}]
    kept = triagem.triage("cadeira", candidates, ["lo"], sense="assento", term_docs=37)
    assert kept["classes"] == {"poltrona": "mesmo", "você": "fora"}
    assert kept["noise"] == ["você"]
    assert "assento" in asked[0][0]

    _setup(monkeypatch, {"poltrona": "fora"})
    rejected = triagem.triage("cadeira", candidates[:1], ["lo"], sense="disciplina", term_docs=37)
    assert rejected["classes"] == {"poltrona": "fora"} and rejected["asked"] == 1


# -- etapa 4: o campo de cada conceito da pesquisa ------------------------------------------------------------------

def _thesaurus(monkeypatch, layers):
    from app import run_common

    def forms(term, ids, kinds=run_common.FUNNEL_KINDS, limit=0):
        return layers.get("nucleo" if kinds == run_common.FUNNEL_KINDS else
                          next(k for k, v in run_common.LAYER_KINDS.items() if v == kinds), [])

    monkeypatch.setattr(run_common, "thesaurus_funnel_forms", forms)


def test_conceito_pela_triagem_tira_o_fora(monkeypatch):
    asked = _setup(monkeypatch, {"recinto": "fora", "renovação íntima": "mesmo"})
    _thesaurus(monkeypatch, {"nucleo": ["recins"], "familia": ["autorrecin"], "vizinhanca": ["recinto"]})
    syn = [{"form": "renovação íntima", "docs": 40}]
    got = triagem.concept_field("recin", syn, ["lo"], sense="a reciclagem intraconsciencial")
    assert got["synonyms"] == syn
    assert got["off"] == {"recinto"}
    assert got["info"] == {"from": "triagem", "fora": ["recinto"], "asked": 2}
    assert "a reciclagem intraconsciencial" in asked[0][0]


def test_conceito_da_porteira_sem_pergunta(monkeypatch):
    from app import rare

    asked = _setup(monkeypatch, {})
    monkeypatch.setattr(rare, "counts", lambda forms, sources: {"ética cósmica": 12, "sem uso": 0})
    got = triagem.concept_field("cosmoética", [], ["lo"],
                                given={"termo": "cosmoética", "apoio": ["ética cósmica", "sem uso", "moral"],
                                       "fora": ["Moral"]})
    assert got["synonyms"] == [{"form": "ética cósmica", "docs": 12, "reason": "confirmado na porteira"}]
    assert got["off"] == {"moral"} and got["info"]["from"] == "porteira" and asked == []


def test_conceito_sem_decisions_segue_com_tudo(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("fora do ar")

    _setup(monkeypatch, {})
    monkeypatch.setattr(ms, "decide", down)
    _thesaurus(monkeypatch, {"vizinhanca": ["recinto"]})
    syn = [{"form": "renovação íntima", "docs": 40}]
    got = triagem.concept_field("recin", syn, ["lo"])
    assert got["synonyms"] == syn and got["off"] == set() and "fora do ar" in got["info"]["error"]


def test_cada_conceito_tem_o_seu_fora():
    from concurrent.futures import Future

    from app.run_multi import MultiSteps

    class Run(MultiSteps):
        pass

    run = Run.__new__(Run)
    run.st = {"fieldOff": ["Ego"]}
    done: Future = Future()
    done.set_result([])
    run.part_syn = {"recin": done, "cosmoética": done}
    run.part_field = {"recin": {"off": {"recinto"}}, "cosmoética": {"off": set()}}
    assert run.concept_off("recin") == {"ego", "recinto"}
    assert run.concept_off("cosmoética") == {"ego"}


def test_sigla_do_nucleo_e_mesmo_conceito_e_nao_vira_ruido(monkeypatch):
    from app import rare

    asked = _setup(monkeypatch, {})
    monkeypatch.setattr(triagem, "_common", lambda words: {"ci"})  # mesmo se o filtro léxico achasse «ci» curto/comum
    cands = [
        {"form": "cursos intermissivos", "layer": "nucleo", "origin": "variant", "docs": 44},
        {"form": "ci", "layer": "nucleo", "origin": "expansion", "docs": 324},
    ]
    out = triagem.triage("curso intermissivo", cands, ["ec", "dac", "lo"], term_docs=444)
    assert out["classes"] == {"cursos intermissivos": "mesmo", "ci": "mesmo"}
    assert out["noise"] == [] and out["asked"] == 0 and asked == []
    assert rare._is_initialism("ci", "Curso Intermissivo") is True
    assert rare._is_initialism("ev", "Estado Vibracional") is True
    assert rare._is_initialism("cursos", "Curso Intermissivo") is False


def test_expressao_de_secao_de_sinonimia_so_entra_julgada(monkeypatch):
    from app.thesaurus import equivalencia

    asked = _setup(monkeypatch, {})
    pares = []

    def julgar(ps, **_kw):
        pares.extend(ps)
        return {p: {"r": "equivalente" if p[1] == "decesso" else "relacionado", "p": 0.5} for p in ps}

    monkeypatch.setattr(equivalencia, "julgar", julgar)
    cands = [
        {"form": "decesso", "layer": "sinonimo", "origin": "sinonimia", "docs": 5},
        {"form": "funeral", "layer": "sinonimo", "origin": "sinonimia", "docs": 5},
        {"form": "velorio", "layer": "sinonimo", "origin": "relacionada", "docs": 5},
        {"form": "morte", "layer": "sinonimo", "origin": "sinonimia", "docs": 984},
    ]
    out = triagem.triage("dessoma", cands, ["hsr"], term_docs=120)
    assert out["classes"] == {"decesso": "mesmo", "funeral": "relacionado", "velorio": "relacionado", "morte": "fora"}
    assert out["noise"] == ["morte"] and asked == []
    assert pares == [("dessoma", "decesso"), ("dessoma", "funeral")]

    # além do teto, a expressão não provada continua fora
    muitas = [{"form": f"forma{i} x", "layer": "sinonimo", "origin": "relacionada"} for i in range(triagem.MAX_CANDIDATES + 5)]
    assert set(triagem.triage("dessoma", muitas, ["hsr"])["classes"].values()) == {"relacionado"}

    def falha(*_a, **_kw):
        raise triagem.ms.MainServerError("fora do ar")

    monkeypatch.setattr(equivalencia, "julgar", falha)
    assert triagem.triage("dessoma", cands[:1], ["hsr"], term_docs=120)["classes"] == {"decesso": "relacionado"}


def test_forma_so_da_palavra_sem_o_prefixo_comeca_desmarcada(monkeypatch):
    """Em «dessoma», «ressoma» e «soma» partilham só a palavra sem o prefixo: relacionadas, fora da busca até a pessoa incluir."""
    asked = _setup(monkeypatch, {})
    cands = [{"form": "dessomática", "layer": "radical", "sense": "same", "docs": 249},
             {"form": "ressoma", "layer": "radical", "sense": "same", "docs": 374},
             {"form": "somática", "layer": "radical", "sense": "unknown", "docs": 359},
             {"form": "psicossoma", "layer": "radical", "sense": "other", "docs": 473},
             {"form": "Macrossoma Idiota", "layer": "familia", "origin": "locucao", "docs": 21},
             {"form": "autodessoma", "layer": "familia", "docs": 15}]
    out = triagem.triage("dessoma", cands, ["lo"], term_docs=667)
    assert out["classes"] == {"dessomática": "vizinho", "ressoma": "relacionado", "somática": "relacionado",
                              "psicossoma": "fora", "Macrossoma Idiota": "relacionado", "autodessoma": "vizinho"}
    assert out["otherBase"] == ["ressoma", "somática", "Macrossoma Idiota"]
    assert asked == [] and out["disagree"][0]["form"] == "psicossoma" and len(out["disagree"]) == 1


def test_familia_da_locucao_nao_passa_pela_regra_do_prefixo(monkeypatch):
    _setup(monkeypatch, {})
    out = triagem.triage("recuperação de cons", [{"form": "recuperar os cons", "layer": "familia"}], ["lo"])
    assert out["classes"] == {"recuperar os cons": "vizinho"} and out["otherBase"] == []
