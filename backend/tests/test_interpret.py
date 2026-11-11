"""Leitura da consulta pela IA na porteira (interpret.py): o plano conferido no Thesaurus e na consulta, sem rede."""
import json

from app import interpret, speller


class FakeTh:
    terms = {"interacao": {"term": "Interação"}, "recin": {"term": "Recin"}, "recexis": {"term": "Recéxis"},
             "dupla evolutiva": {"term": "Dupla Evolutiva"}, "publico alvo": {"term": "Público-Alvo"},
             "tenepes": {"term": "Tenepes"}, "proexis": {"term": "Proéxis"}}
    max_words = 3

    def __len__(self):
        return len(self.terms)

    def __contains__(self, k):
        return k in self.terms

    def resolve(self, k):
        return k if k in self.terms else {"recins": "recin"}.get(k)

    def resolve_expansion(self, k):
        return {"reciclagem intraconsciencial": "recin"}.get(k)


def _th(monkeypatch):
    from app.thesaurus import service

    monkeypatch.setattr(service, "current", lambda: FakeTh())


def _ai(**over):
    return {"tipo": "relacao", "conceitos": ["Recin", "Recéxis"], "moldura": "interação",
            "sentido": "influência mútua, nos dois sentidos", "recorte": "",
            "intencao": "Estudar como a recin e a recéxis se influenciam mutuamente.",
            "perguntas": ["Como a recin influi na recéxis?", "Como a recéxis influi na recin?"], **over}


def test_quando_a_ia_le_a_consulta(monkeypatch):
    _th(monkeypatch)
    assert interpret.wants("interação recin-recéxis")
    assert interpret.wants("recin-recéxis") and interpret.wants("como começar a recin?")
    assert not interpret.wants("recin")  # uma palavra
    assert not interpret.wants("Público-Alvo") and not interpret.wants("dupla evolutiva")  # termos do Thesaurus
    assert not interpret.wants("recin & recéxis")  # expressão booleana


def test_relacao_com_moldura_busca_so_os_conceitos(monkeypatch):
    _th(monkeypatch)
    p = interpret.plan(_ai(), "interação recin-recéxis")
    assert p["mode"] == "relation" and p["term"] == "Recin e Recéxis" and p["conceitos"] == ["Recin", "Recéxis"]
    assert p["moldura"] == "interação" and p["intencao"].startswith("Estudar") and len(p["perguntas"]) == 2


def test_conceito_que_a_ia_acrescentou_sai(monkeypatch):
    _th(monkeypatch)
    p = interpret.plan(_ai(conceitos=["Recin", "Recéxis", "Proéxis"]), "interação recin-recéxis")
    assert p["conceitos"] == ["Recin", "Recéxis"]  # «Proéxis» não está na consulta
    assert interpret.plan(_ai(conceitos=["Proéxis"]), "interação recin-recéxis") is None


def test_grafia_do_thesaurus_e_tolerancia(monkeypatch):
    _th(monkeypatch)
    p = interpret.plan(_ai(conceitos=["recins", "recex"]), "interação recins-recex")
    assert p["conceitos"] == ["Recin", "Recex"]  # flexão resolvida; sem entrada, fica como a IA escreveu
    p = interpret.plan(_ai(tipo="pergunta", conceitos=["Reciclagem Intraconsciencial"]),
                       "como começar a reciclagem intraconsciencial?")
    assert p["mode"] == "single" and p["term"] == "Recin"  # a forma por extenso vai para a cabeça


def test_area_e_contexto(monkeypatch):
    _th(monkeypatch)
    p = interpret.plan(_ai(tipo="area", conceitos=["Recin"], recorte="Psicologia", moldura=""), "recin segundo a Psicologia")
    assert p["mode"] == "single" and p["term"] == "Recin" and p["recorte"] == "Psicologia"
    p = interpret.plan(_ai(tipo="contexto", conceitos=["Recin", "Dupla Evolutiva"], moldura=""), "recin na dupla evolutiva")
    assert p["mode"] == "relation" and p["term"] == "Recin e Dupla Evolutiva"


def test_sem_mudanca_ou_locucao_nao_ha_plano(monkeypatch):
    _th(monkeypatch)
    assert interpret.plan(_ai(tipo="conceito", conceitos=["Recin"]), "recin") is None
    # a IA dividiu um conceito em palavras: a coesão do corpus decide, como antes
    assert interpret.plan(_ai(tipo="conceito", conceitos=["Recin", "Tenepes"]), "recin tenepes") is None
    assert interpret.plan(_ai(), "interação recin-recéxis", {"kind": "locution"}) is None
    assert interpret.plan(_ai(), "interação recin-recéxis", {"kind": "locution", "borderline": True}) is not None
    assert interpret.plan(None, "interação recin-recéxis") is None


def test_ia_recebe_os_termos_reconhecidos(monkeypatch):
    _th(monkeypatch)
    seen = {}

    def llm(system, user, **k):
        seen.update(k, user=user)
        return json.dumps(_ai())

    monkeypatch.setattr(interpret.ms, "llm", llm)
    assert interpret.read("interação recin-recéxis")["tipo"] == "relacao"
    assert seen["response_schema"] is interpret.SCHEMA and seen["model"] == "gpt-6-luna"
    assert "Interação, Recin, Recéxis" in seen["user"]
    monkeypatch.setattr(interpret.ms, "llm", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("fora do ar")))
    assert interpret.read("interação recin-recéxis") is None


def test_porteira_devolve_o_plano(monkeypatch):
    _th(monkeypatch)
    monkeypatch.setattr(speller, "check", lambda t, st=None: {"term": t, "original": t, "changed": False, "reason": ""})
    monkeypatch.setattr(speller, "presence", lambda t, s: {"docs": 0, "corpus": 0})
    monkeypatch.setattr(speller, "corpus_synonyms", lambda t, v="active", st=None: [])
    monkeypatch.setattr(speller, "glossary_choice", lambda *a: None)
    monkeypatch.setattr(speller, "multi_concepts", lambda t, v="active": None)
    monkeypatch.setattr(speller, "cohesion_of", lambda t, s, p: None)
    monkeypatch.setattr(interpret.ms, "llm", lambda *a, **k: json.dumps(_ai()))
    monkeypatch.setattr(interpret, "together", lambda c, s: 135)
    out = speller.check_with_glossary("interação recin-recéxis", interpret_query=True)
    assert out["plan"]["term"] == "Recin e Recéxis" and out["plan"]["together"] == 135
    assert speller.check_with_glossary("interação recin-recéxis")["plan"] is None  # desligada: sem IA
    assert "plan" not in speller.check_with_glossary("interação recin-recéxis", porteira="grafia", interpret_query=True)


def test_pesquisa_recebe_a_leitura_confirmada(monkeypatch):
    from app.main import ResearchRequest

    _th(monkeypatch)
    plan = interpret.plan(_ai(), "interação recin-recéxis")
    st = ResearchRequest(term=plan["term"], multiMode=plan["mode"], queryPlan=plan).model_dump()
    assert st["queryPlan"]["moldura"] == "interação" and st["multiMode"] == "relation"


def test_conceito_colado_na_consulta_volta(monkeypatch):
    # «interaçãorecin - recéxis»: a IA leu Recin na intenção, mas a conferência só achou Recéxis escrita à parte
    monkeypatch.setattr(interpret, "heads", lambda t: ["Recin", "Recéxis"] if "Recin" in t else ["Recéxis"])
    monkeypatch.setattr(interpret, "_canonical", lambda c: c)
    d = {"tipo": "relacao", "conceitos": ["Recéxis"], "moldura": "interação", "sentido": "", "recorte": "",
         "intencao": "Estudar como a Recin e a Recéxis se influenciam.", "perguntas": [], "termos_foco": []}
    p = interpret.plan(d, "interaçãorecin - recéxis")
    assert p["conceitos"] == ["Recin", "Recéxis"] and p["mode"] == "relation"
    # o conceito citado que não está escrito na consulta não entra
    assert interpret.plan({**d, "intencao": "Estudar a Recin e a Recéxis."}, "interação recéxis") is None or \
        interpret.plan({**d, "intencao": "Estudar a Recin e a Recéxis."}, "interação recéxis")["conceitos"] == ["Recéxis"]
