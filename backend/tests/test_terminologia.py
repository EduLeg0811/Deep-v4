"""Terminologia (1.4.56): análise linguística pura do termo, sem o corpus; a Sinonimologia (corpus) vai à Compreensão."""
from app import tematica
from app import mainserver as ms
from app.prompts import MODULES, legacy_modules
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


def test_sinonimia_antiga_vira_sinonimologia():
    old = {"sinonimia": {"label": "Sinonímia", "content": "01. X [T1]"}, "etimologia": {"content": "e"}}
    got = legacy_modules(old)
    assert "sinonimia" not in got and got["sinonimologia"]["content"] == "01. X [T1]"
    assert got["sinonimologia"]["label"] == "Sinonimologia" and got["etimologia"] == {"content": "e"}
    new = {"sinonimia": {"content": "a"}, "sinonimologia": {"content": "b"}}
    assert legacy_modules(new) is new


def test_sinonimia_antiga_sem_citacoes_tambem_vira_sinonimologia():
    """1.4.188: pesquisa anterior à 1.4.56 com as citações desligadas (sem [T#]) — o sinal é não ter a Definição
    lexicográfica, que chegou junto com a Sinonímia linguística; a de hoje, sem citar, fica como está."""
    old = {"sinonimia": {"content": "01. Autocrítica."}, "etimologia": {"content": "e"}}
    assert "sinonimologia" in legacy_modules(old)
    new = {"sinonimia": {"content": "01. Autocrítica."}, "definicao_lexicografica": {"content": "d"}}
    assert legacy_modules(new) is new
