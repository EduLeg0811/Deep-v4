"""Expressão composta («Comunex de Paraprocedência») e alternativas da busca léxica, sem rede."""
from app import compound, pipeline, research
from app.steps import NO_EVIDENCE_NOTE, module_payload

from .test_pipeline_offline import FakeMS, _row, _run


class FakeTh:
    """Thesaurus mínimo: dois conceitos, nenhum com preposição no nome."""
    terms = {"comunex": {"term": "Comunex"}, "paraprocedencia": {"term": "Paraprocedência"}}
    max_words = 3

    def __len__(self):
        return len(self.terms)

    def __contains__(self, k):
        return k in self.terms

    def resolve(self, k):
        return k if k in self.terms else None


def test_reconhece_a_composta_pelo_thesaurus(monkeypatch):
    from app.thesaurus import service

    monkeypatch.setattr(service, "current", lambda: FakeTh())
    monkeypatch.setattr(compound.ms, "term_context", lambda t: {"has_cons_meaning": False})
    assert compound._thesaurus_parts("Comunex de Paraprocedência") == ["Comunex", "Paraprocedência"]
    assert compound._thesaurus_parts("Comunex") is None  # uma palavra só
    assert compound._thesaurus_parts("Comunex de Marte") is None  # sobra palavra fora dos conceitos
    # termo do glossário com preposição no nome: a frase é o próprio conceito
    monkeypatch.setattr(compound.ms, "term_context",
                        lambda t: {"has_cons_meaning": True, "matched_term": "Comunex de Paraprocedência"})
    assert compound._thesaurus_parts("Comunex de Paraprocedência") is None


def test_escada_de_consultas():
    steps = compound.ladder("Comunex de Paraprocedência", "comunex de paraprocedência", ["Comunex", "Paraprocedência"])
    assert steps == [("exact", "comunex de paraprocedência"), ("together", "Comunex & Paraprocedência"),
                     ("together_prefix", "Comunex* & Paraprocedência*")]  # sem «cada um por OU»: não mistura
    assert compound.ladder("Proéxis", "Proéxis", None) == [("exact", "Proéxis")]  # uma palavra: nada a tentar
    assert compound.ladder("a & b", "a & b", None) == [("exact", "a & b")]  # booleana digitada: intocada
    # sem Thesaurus: as palavras de conteúdo (a preposição fica de fora)
    assert compound.ladder("projeção de energia", "projeção de energia", None)[1] == ("together", "projeção & energia")


def test_os_termos_juntos_aceitam_as_formas_do_tesauro():
    forms = {"Comunex": ["comunex", "comunexes"], "Paraprocedência": ["paraprocedencia", "autoparaprocedencia"]}
    steps = compound.ladder("Comunex de Paraprocedência", "x", ["Comunex", "Paraprocedência"], forms)
    assert steps[1] == ("together", "(Comunex | comunexes) & (Paraprocedência | autoparaprocedencia)")
    assert steps[2] == ("together_prefix", "Comunex* & Paraprocedência*")
    note = compound.fallback_note("Comunex de Paraprocedência", "together", ["Comunex", "Paraprocedência"], 28, None,
                                  forms=True)
    assert "juntos, em qualquer das suas formas (28)" in note


def test_secao_sobre_o_conceito_sem_evidencia_nao_e_redigida(monkeypatch):
    def only_editorial(system, user, **k):
        assert k.get("vector_store"), "sem evidência, só a interpretação editorial chama o LLM"
        return "—"

    monkeypatch.setattr(pipeline.ms, "llm", only_editorial)
    out = module_payload("sinonimologia", "x", {"model": "m"}, [], no_evidence=True)
    assert out["content"] == "" and out["note"] == NO_EVIDENCE_NOTE and not out["error"] and "editorial" not in out


class CompoundMS(FakeMS):
    """A frase exata não ocorre; os dois termos juntos ocorrem (ou não, com `together=False`)."""

    def __init__(self, together=True):
        super().__init__()
        self.together = together
        self.users: list[str] = []
        self.systems: list[str] = []

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        if " de " in term.lower():
            return {"totalFound": 0, "results": []}
        return super().occurrences(term, sid, size, ordering)

    def boolean_search(self, q, sid, limit):
        if "&" in q and not self.together:
            return {"totalFound": 0, "results": []}
        return {"totalFound": 3, "results": [_row(sid, i, "comunex e paraprocedência") for i in range(1, 4)]}

    def term_context(self, t, **kwargs):
        """No modo canônico só entra a definição literal, conferida no corpus, com fonte e citação."""
        text = f"{t}: sentido técnico."
        return {"has_cons_meaning": True, "context": text, "matched_term": t, "kind": "canonica",
                "verification": "exact", "definitions": [{"id": t, "text": text, "citation": "Obra · p. 1",
                                                          "source": {"work_title": "Obra", "page": "1"}}]}

    def llm(self, system, user, **k):
        self.users.append(user)
        self.systems.append(system)
        return super().llm(system, user, **k)


def _compound(monkeypatch):
    monkeypatch.setattr(research, "compound_reading", lambda t, sources=None: {"parts": ["Comunex", "Paraprocedência"], "locution": False})


def test_composta_compoe_a_definicao_com_os_termos_juntos(tmp_path, monkeypatch):
    _compound(monkeypatch)
    fake = CompoundMS()
    job = _run(tmp_path, monkeypatch, fake, term="Comunex de Paraprocedência")
    assert job.status == "done", job.error
    r = job.result
    assert r["lexical"]["fallback"]["kind"] == "together" and r["lexical"]["totalFound"] == 6
    assert "não ocorre" in r["lexical"]["fallback"]["note"]
    assert not r.get("aviso")
    assert r["composto"]["parts"] == ["Comunex", "Paraprocedência"]  # 1.6.000: a nota da Compreensão
    assert all(m["content"] for m in r["modules"].values())


def test_termos_que_nunca_aparecem_juntos_nao_inventam(tmp_path, monkeypatch):
    _compound(monkeypatch)
    job = _run(tmp_path, monkeypatch, CompoundMS(together=False), term="Comunex de Paraprocedência")
    assert job.status == "done", job.error
    r = job.result
    assert r["lexical"]["fallback"]["kind"] == "apart"
    assert r["lexical"]["totalFound"] == 0  # os parágrafos de cada conceito não se misturam como se fossem um
    assert "não aparecem juntos" in r["aviso"]
    mods = r["modules"]
    assert mods["sinonimologia"]["note"] == NO_EVIDENCE_NOTE and not mods["sinonimologia"]["content"]
    assert "definicao_editorial" not in mods
    assert mods["etimologia"]["content"]  # a palavra segue: etimologia, tradução, cognatos


