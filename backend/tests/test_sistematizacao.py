"""Aba Sistematização: distribuição dos trechos pelas seções, roteiro, redação e remissiologia (sistematizacao.py)."""
import json

from app import sistematizacao as si
from app.citations import CitationBank


def _e(text, score=6.0, row=1):
    return {"source": "Léxico de Ortopensatas", "indexId": "lo",
            "item": {"text": text, "title": "T", "row": row, "relevance": score / 10, "meta": []}}


def _choice(best, p=0.8, other=None):
    probs = [{"value": best, "probability": p}]
    if other:
        probs.append({"value": other[0], "probability": other[1]})
    return {"probabilities": probs}


def test_cada_trecho_numa_secao_e_emprestimo_para_a_magra(monkeypatch):
    entries = [_e(f"trecho {i}", row=i) for i in range(6)]
    answers = [_choice("definologia"), _choice("definologia"), _choice("definologia"),
               _choice("paratecnologia", 0.6, ("exemplologia", 0.3)), _choice("nenhuma", 0.7),
               _choice("caracterologia", 0.5, ("exemplologia", 0.4))]
    monkeypatch.setattr(si.ms, "decide", lambda inp, qs, timeout=0: [{"name": q["name"], **a} for q, a in zip(qs, answers)])
    groups = si.assign("x", "credores", entries)
    texts = {k: [e["item"]["text"] for e in v] for k, v in groups.items()}
    assert texts["definologia"] == ["trecho 0", "trecho 1", "trecho 2"]
    assert "trecho 4" not in sum(texts.values(), [])  # «nenhuma»: fica fora
    # Exemplologia não teve nenhum como principal: pega emprestados os que também a servem (≥ 0,25)
    assert texts["exemplologia"] == ["trecho 5", "trecho 3"]
    assert texts["paratecnologia"] == ["trecho 3"] and texts["caracterologia"] == ["trecho 5"]


def test_sem_decisions_nao_redige(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("fora")
    monkeypatch.setattr(si.ms, "decide", boom)
    assert si.assign("x", "t", [_e("a")]) is None


def test_run_ponta_a_ponta(monkeypatch):
    base_entries = [_e("**Credores**. O livro dos credores registra quem nos ajudou.", 8, 1),
                    _e("Anote cada credor com data e motivo.", 7, 2)]
    base = {"entries": base_entries, "public": {"stats": {"pinned": 0}}}
    below = [_e("Exemplo: o pesquisador listou 300 credores.", 2.5, 3), _e("só menciona", 1.0, 4)]
    picks = {"Credores": "definologia", "Anote": "paratecnologia", "Exemplo": "exemplologia"}

    def decide(inp, qs, timeout=0):
        return [{"name": q["name"], **_choice(next(v for k, v in picks.items() if k in q["instructions"]))} for q in qs]

    calls = []

    def llm(system, user, **kw):
        calls.append(user)
        if "ROTEIRO" in user:
            return json.dumps({"secoes": [{"chave": "definologia", "foco": "Definologia: natureza do livro"},
                                          {"chave": "paratecnologia", "foco": "como registrar"},
                                          {"chave": "exemplologia", "foco": "casos"},
                                          {"chave": "taxologia", "foco": "sem trechos: sai"},
                                          {"chave": "remissiologia", "foco": "verbetes afins"}]})
        if "CANDIDATOS" in user:
            return json.dumps({"verbetes": [{"titulo": "Gratidão", "ligacao": "reconhecer o credor"},
                                            {"titulo": "Inventado", "ligacao": "x"}], "pensatas": []})
        return json.dumps({"itens": [{"tipo": "definicao", "texto": "O livro registra os credores [T1] [T99]."}]})

    found = [{"indexId": "ec", "item": {"title": "Gratidão", "text": "a gratidão aos credores", "relevance": 0.8}}]
    monkeypatch.setattr(si.ms, "decide", decide)
    monkeypatch.setattr(si.ms, "llm", llm)

    def no_search(*a, **k):
        raise AssertionError("a Sistematização não busca no corpus")

    for fn in ("occurrences", "boolean_search", "semantic_overview"):
        monkeypatch.setattr(si.ms, fn, no_search)
    bank = CitationBank()
    out = si.run("livro dos credores", "", base, below, {}, [], bank, "use", "x", found=found)
    keys = [s["key"] for s in out["sections"]]
    assert keys == ["definologia", "paratecnologia", "exemplologia", "remissiologia"]  # na ordem da aba
    d = out["sections"][0]
    assert d["focus"] == "natureza do livro" and d["items"][0]["kind"] == "definicao"
    assert "T99" not in d["items"][0]["text"] and d["citations"]  # citação inexistente sai
    assert out["pool"] == 3  # a base e o avaliado abaixo do corte; o que só menciona fica fora
    rem = out["sections"][-1]
    assert [x["title"] for x in rem["items"]] == ["Gratidão"]  # título inventado não entra


def test_trecho_emprestado_avisa_a_redacao(monkeypatch):
    seen = []
    monkeypatch.setattr(si.ms, "llm", lambda s, u, **k: seen.append(u) or json.dumps({"itens": []}))
    e = _e("A redução do livro evidencia ingratidão.")
    e["sistPrimary"] = "caracterologia"
    focos = {"caracterologia": "traços", "efeitologia": "efeitos"}
    si.write_section("efeitologia", "t", "", focos, [e], {}, [], CitationBank(), "use")
    assert "compartilhados com outra seção" in seen[0] and "(Caracterologia)" in seen[0]
    si.write_section("caracterologia", "t", "", focos, [e], {}, [], CitationBank(), "use")
    assert "compartilhados" not in seen[1]  # na seção dona, sem aviso


def test_compreensao_tenta_em_blocos_quando_a_chamada_unica_falha(monkeypatch):
    from app import steps

    calls = []

    def llm(system, user, **kw):
        calls.append(kw.get("effort"))
        if len(calls) == 1:
            raise RuntimeError("Read timed out")
        return "### Seção\n- **Item:** texto."

    monkeypatch.setattr(steps.ms, "llm", llm)
    text, note = steps._make_dossie("t", "base", 3, True, {"model": "m", "compEffort": "medium"}, [])
    assert text and not note and calls[0] == "medium" and set(calls[1:]) == {"low"}
