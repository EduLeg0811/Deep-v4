"""Terminologia (1.4.56): análise linguística pura do termo, sem o corpus; a Sinonimologia (corpus) vai à Compreensão."""
from app import tematica
from app import mainserver as ms
from app.prompts_cards import MODULES
from app.steps import _module_payload

WORD = ("definicao_lexicografica", "etimologia", "sinonimia", "traducao", "cognatos")


def test_cards_da_terminologia_leem_so_o_termo():
    for k in WORD:
        assert tematica.CARDS[k]["reads"] == "word" and not MODULES[k].get("cite")
        assert "Conscienciologia" not in str(MODULES[k]["system"])
    assert tematica.CARDS["sinonimologia"]["reads"] == "base" and MODULES["sinonimologia"]["cite"]
    assert "sinonimologia" not in tematica.TEMATICAS and "sinonimia" not in tematica.TEMATICAS


def test_chamada_sem_sentido_do_corpus_nem_busca_de_arquivos(monkeypatch):
    calls = []

    def llm(system, user, **k):
        calls.append((system, user, k))
        return "01. Equivalente"

    monkeypatch.setattr(ms, "llm", llm)
    out = _module_payload("sinonimia", "Livro dos Credores", {"model": "m"}, [], sense="Sentido técnico.",
                          no_evidence=True)
    assert out["content"] == "01. Equivalente" and "citations" not in out
    system, user, k = calls[0]
    assert "Sentido técnico" not in system + user and "SENTIDO" not in user
    assert not k.get("vector_store") and k.get("rag") is False
