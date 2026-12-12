"""Fiação do pipeline conferida pelo comportamento (docs/STATUS.md, item 13).

Antes, testes procuravam texto no código-fonte (`inspect.getsource`): «run_concept chama radical.family_note»,
«run_multi grava slot["sense"]». Aqui a pesquisa roda sem rede (o FakeMS de `test_pipeline_offline`) com espiões
nessas funções, e o que se confere é o efeito: quem é chamado, com que termo, e o que chega ao resultado e aos pedidos.
"""
import pytest

from app import neology, pipeline, radical, schema, sentido
from tests.test_pipeline_offline import FakeMS, FormsMS, _run

MULTI = "Paradireito e Cosmoética"


class PromptMS(FakeMS):
    """O FakeMS guardando o pedido inteiro (o sistema e o usuário) de cada chamada à IA."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.prompts: list[tuple[str, str]] = []

    def llm(self, system, user, **k):
        with self.lock:
            self.prompts.append((system, user))
        return super().llm(system, user, **k)


@pytest.fixture
def espioes(monkeypatch):
    """Envolve as notas e o card do sentido: cada chamada fica registrada com o termo, e a função de verdade roda."""
    calls: dict[str, list[str]] = {}

    def espiar(mod, name):
        real = getattr(mod, name)

        def spy(*a, **k):
            calls.setdefault(name, []).append(a[0] if a else "")
            return real(*a, **k)

        monkeypatch.setattr(mod, name, spy)

    for mod, name in ((radical, "family_note"), (neology, "locutions_note"), (sentido, "synonym_note"),
                      (sentido, "payload")):
        espiar(mod, name)
    return calls


def test_o_sentido_da_pesquisa_unica_le_as_notas_da_base(tmp_path, monkeypatch, espioes):
    job = _run(tmp_path, monkeypatch, FakeMS(), term="Proéxis", cardsBlocos=[])
    assert job.status == "done", job.error
    for name in ("family_note", "locutions_note", "synonym_note"):
        assert espioes[name] == ["Proéxis"], name
    assert len(espioes["payload"]) == 1
    assert job.result["sense"] and "origins" in job.result["sense"]


def test_cada_conceito_tem_o_sentido_pelo_mesmo_nucleo(tmp_path, monkeypatch, espioes):
    job = _run(tmp_path, monkeypatch, FakeMS(), term=MULTI, multiMode="each", cardsBlocos=[])
    assert job.status == "done", job.error
    terms = [p["term"] for p in job.result["parts"]]
    assert terms == ["Paradireito", "Cosmoética"]
    for name in ("family_note", "locutions_note", "synonym_note"):
        assert sorted(espioes[name]) == sorted(terms), name
    assert all(p.get("sense") and "origins" in p["sense"] for p in job.result["parts"])


def test_os_dois_escritores_gravam_as_mesmas_chaves_do_conceito(tmp_path, monkeypatch):
    """Um conceito tem o mesmo formato no topo do resultado (um termo) e em `parts[i]` (vários conceitos)."""
    contrato = set(schema.CHAVES_CONCEITO) - {"neologia", "aviso"}  # a Neologia (aba própria) e o aviso, à parte
    um = _run(tmp_path, monkeypatch, FakeMS(), term="Proéxis", cardsBlocos=[]).result
    varios = _run(tmp_path, monkeypatch, FakeMS(), term=MULTI, multiMode="each", cardsBlocos=[]).result
    assert contrato <= set(um), sorted(contrato - set(um))
    for part in varios["parts"]:
        assert contrato <= set(part), (part["term"], sorted(contrato - set(part)))


def test_a_sinonimologia_le_o_sentido_do_conceito(tmp_path, monkeypatch):
    fake = PromptMS()
    job = _run(tmp_path, monkeypatch, fake, term="Proéxis", cardsBlocos=[])
    assert job.status == "done", job.error
    sistemas = [s for s, u in fake.prompts if "listar TODOS os sinônimos" in u]  # o pedido da Sinonimologia
    assert len(sistemas) == 1
    # o sentido (o texto e as notas, como a de natureza) vai ao sistema; a nota dos sinônimos, não (ali eles são a tarefa)
    assert "NATUREZA DO CONCEITO («Proéxis»)" in sistemas[0]
    assert "TRECHOS PELOS SINÔNIMOS NA BASE:" not in sistemas[0]


def test_os_parágrafos_das_formas_entram_nos_dois_caminhos(tmp_path, monkeypatch):
    """A busca das formas do Thesaurus (`collect_source_extras`) serve à pesquisa única e a cada conceito."""
    from app import run_lexical, run_multi

    seen: list[str] = []
    real = run_lexical.LexicalSteps.collect_source_extras

    def spy(self, src, term, *a, **k):
        seen.append(term)
        return real(self, src, term, *a, **k)

    monkeypatch.setattr(pipeline.ResearchRun, "collect_source_extras", spy)
    monkeypatch.setattr(run_multi, "thesaurus_funnel_forms",
                        lambda term, ids, *a: ["paradireitologia"] if term == "Paradireito" and not a else [])
    monkeypatch.setattr(run_lexical, "thesaurus_funnel_forms",
                        lambda term, ids, *a: ["paradireitologia"] if not a else [], raising=False)
    job = _run(tmp_path, monkeypatch, FormsMS(), term=MULTI, multiMode="each", cardsBlocos=[])
    assert job.status == "done", job.error
    assert "Paradireito" in seen
    seen.clear()
    job = _run(tmp_path, monkeypatch, FormsMS(), term="Paradireito", cardsBlocos=[])
    assert job.status == "done", job.error
    assert seen and set(seen) == {"Paradireito"}


def test_os_temas_do_grafo_leem_o_sentido(monkeypatch):
    from app import graph, graph_ai

    users = []

    def llm(system, user, **k):
        users.append(user)
        return '{"temas": []}'

    monkeypatch.setattr(graph.ms, "llm", llm)
    graph_ai.assign_themes("paracérebro", [{"id": "n1", "label": "psicossoma"}], "m", "low",
                            sense="Paracérebro: cérebro extrafísico.")
    assert "SENTIDO DE «paracérebro»" in users[0] and "cérebro extrafísico" in users[0]


class SemanticMS(FakeMS):
    """O FakeMS com a busca semântica devolvendo trechos que não citam o termo (o conceito dito com outras palavras),
    até o limite pedido: a do conceito raro (`rare.semantic`) pede menos que a etapa semântica da pesquisa."""

    def install(self, mp):
        super().install(mp)
        rows = [{"index_id": "lo", "score": 0.95 - i / 200, "text": f"Trecho semântico {i}: o tema dito com outras "
                 "palavras, sem a forma literal, com texto suficiente para a nota.", "metadata": {"number": 100 + i,
                 "title": f"Semântico {i}"}} for i in range(1, 61)]
        mp.setattr(pipeline.ms, "semantic_overview", lambda q, limit, *a, **k: {"groups": [{"matches": rows[:limit]}]})


def _semanticos(canon: dict) -> set[str]:
    return {x["text"] for x in [*(canon.get("items") or []), *(canon.get("rated") or [])]
            if x.get("via") == "semantic" and x.get("text")}


def test_o_conceito_de_cada_um_recebe_a_semantica_que_teria_sozinho(tmp_path, monkeypatch):
    """DECISOES, regra 9: a busca semântica do conceito entra na base de entrada dele, como na pesquisa do termo
    sozinho; a da consulta inteira só lhe dava os trechos que citam a forma dele."""
    so = _run(tmp_path, monkeypatch, SemanticMS(), term="Paradireito", cardsBlocos=[], searchType="hybrid")
    assert so.status == "done", so.error
    esperado = _semanticos(so.result["canon"])
    assert esperado
    varios = _run(tmp_path, monkeypatch, SemanticMS(), term=MULTI, multiMode="each", cardsBlocos=[], searchType="hybrid")
    assert varios.status == "done", varios.error
    parte = next(p for p in varios.result["parts"] if p["term"] == "Paradireito")
    assert _semanticos(parte["canon"]) == esperado


def test_o_conceito_de_cada_um_e_avaliado_com_a_pergunta_que_teria_sozinho(tmp_path, monkeypatch):
    """DECISOES, regra 9 (STATUS, item 24): as notas da base de entrada do conceito usam o texto-base do termo
    sozinho (o termo e o sentido dele, que sem verbete homônimo vem do Sentido pelo corpus do conceito), não o da
    consulta inteira com o sentido dos dois conceitos."""
    from app import funnel

    pedidos: list[tuple[str, str]] = []
    real = funnel.rate_and_tag

    def espiao(sense, question, *a, **k):
        pedidos.append((sense, str(question)))
        return real(sense, question, *a, **k)

    monkeypatch.setattr(funnel, "rate_and_tag", espiao)

    def textos_do_conceito() -> set[str]:
        return {s for s, q in pedidos if "Paradireito" in q and "Cosmoética" not in q}

    so = _run(tmp_path, monkeypatch, SemanticMS(), term="Paradireito", cardsBlocos=[], searchType="hybrid")
    assert so.status == "done", so.error
    sozinho = textos_do_conceito()
    assert sozinho
    pedidos.clear()
    varios = _run(tmp_path, monkeypatch, SemanticMS(), term=MULTI, multiMode="each", cardsBlocos=[], searchType="hybrid")
    assert varios.status == "done", varios.error
    no_conceito = textos_do_conceito()
    assert no_conceito and all("«Paradireito»" in s and "Cosmoética" not in s for s in no_conceito), no_conceito
    # sem verbete homônimo, o sentido é o do corpus (os parágrafos que definem o conceito), como o do termo sozinho
    assert no_conceito == sozinho, (sozinho, no_conceito)
    assert all("[Lexico de Ortopensatas, p. 1]" in t for t in no_conceito)


class QueryMS(FakeMS):
    """O FakeMS guardando as consultas léxicas pedidas às obras."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.queries: list[str] = []
        self.booleanas: list[str] = []
        self.ordens: list[tuple[str, str]] = []

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        with self.lock:
            self.queries.append(term)
            self.ordens.append((term, ordering))
        return super().occurrences(term, sid, size, ordering)

    def boolean_search(self, q, sid, limit):
        with self.lock:
            self.booleanas.append(q)
        return super().boolean_search(q, sid, limit)


def test_o_termo_com_as_formas_do_tesauro_busca_por_relevancia(tmp_path, monkeypatch):
    """STATUS, item 98: o termo somado às formas do Thesaurus («Cosmoética | cosmoeticos») ia à busca booleana, que
    devolve os parágrafos na ordem da obra; a IA avaliava só o começo de cada obra. Agora vai à busca por BM25."""
    from app import research

    monkeypatch.setattr(research, "thesaurus_funnel_forms",
                        lambda term, ids, kinds=(): ["cosmoeticos"] if term == "Cosmoética" and kinds == ("variant",) else [])
    ms_ = QueryMS()
    assert _run(tmp_path, monkeypatch, ms_, term="Cosmoética", cardsBlocos=[]).status == "done"
    assert ("Cosmoética | cosmoeticos", "bm25") in ms_.ordens
    assert not [q for q in ms_.booleanas if "cosmoeticos" in q]


def test_o_conceito_de_cada_um_busca_com_as_variantes_que_teria_sozinho(tmp_path, monkeypatch):
    """DECISOES, regra 9 (STATUS, item 24): o conceito busca nas obras a mesma consulta do termo sozinho, com as
    variantes do Thesaurus (plural, gênero, grau); antes buscava só a palavra, e os Encontrados dele eram outros."""
    from app import research

    monkeypatch.setattr(research, "thesaurus_funnel_forms",
                        lambda term, ids, kinds=(): ["cosmoeticos"] if term == "Cosmoética" and kinds == ("variant",) else [])
    so = QueryMS()
    assert _run(tmp_path, monkeypatch, so, term="Cosmoética", cardsBlocos=[]).status == "done"
    sozinho = {q for q in so.queries if "cosmoeticos" in q}
    assert sozinho
    varios = QueryMS()
    assert _run(tmp_path, monkeypatch, varios, term=MULTI, multiMode="each", cardsBlocos=[]).status == "done"
    assert sozinho <= set(varios.queries), (sozinho, varios.queries)


class VariantSemanticMS(SemanticMS):
    """A busca semântica com metade dos trechos citando só a variante «cosmoéticos» (não a forma «Cosmoética»)."""

    def install(self, mp):
        super().install(mp)
        rows = [{"index_id": "lo", "score": 0.95 - i / 200, "text": (f"Trecho semântico {i}: os cosmoéticos agem "
                 if i % 2 else f"Trecho semântico {i}: o tema dito ") + "com outras palavras, com texto suficiente "
                 "para a nota.", "metadata": {"number": 100 + i, "title": f"Semântico {i}"}} for i in range(1, 61)]
        mp.setattr(pipeline.ms, "semantic_overview", lambda q, limit, *a, **k: {"groups": [{"matches": rows[:limit]}]})


@pytest.mark.parametrize("search_type", ["hybrid", "semantic"])
def test_a_semantica_do_conceito_corta_as_variantes_como_o_termo_sozinho(tmp_path, monkeypatch, search_type):
    """DECISOES, regra 9 (STATUS, item 33): o conceito tira da semântica os trechos que citam a consulta dele com as
    variantes, e só na híbrida, como o termo sozinho."""
    from app import research

    monkeypatch.setattr(research, "thesaurus_funnel_forms",
                        lambda term, ids, kinds=(): ["cosmoeticos"] if term == "Cosmoética" and kinds == ("variant",) else [])
    so = _run(tmp_path, monkeypatch, VariantSemanticMS(), term="Cosmoética", cardsBlocos=[], searchType=search_type)
    assert so.status == "done", so.error
    esperado = _semanticos(so.result["canon"])
    assert esperado
    varios = _run(tmp_path, monkeypatch, VariantSemanticMS(), term=MULTI, multiMode="each", cardsBlocos=[],
                  searchType=search_type)
    assert varios.status == "done", varios.error
    parte = next(p for p in varios.result["parts"] if p["term"] == "Cosmoética")
    assert _semanticos(parte["canon"]) == esperado
