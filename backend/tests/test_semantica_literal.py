"""A semântica da busca híbrida tira só o que a consulta léxica inteira acharia, e o MainServer recebe essa consulta
para tirar os repetidos antes de escolher os candidatos («recuperação de cons» com o radical ligado)."""
from types import SimpleNamespace

from app import steps
from app.run_side import SideSteps
from app.textutil import query_matches

STEM = "recuperação* & de* & cons*"


def test_a_consulta_inteira_decide_o_literal():
    assert query_matches("A recuperação dos cons depende de esforço.", STEM)
    assert not query_matches("A holoteca guarda o acervo de ideias.", STEM)  # só «de*»
    assert not query_matches("Recuperar a lucidez exige esforço.", STEM)  # sem «cons*»
    assert query_matches("A recuperação de cons é prioridade.", "recuperação de cons")
    assert not query_matches("A recuperação dos cons magnos.", "recuperação de cons")
    assert query_matches("O tenepessista assiste.", '"proéxis" | tenepes*')
    assert not query_matches("A proéxis grupal.", "proéxis & !grupal")
    assert query_matches("A proéxis pessoal.", "(proéxis | tenepes) & pessoal")
    assert query_matches("A proéxis.", "proéxis & (")  # malformada: basta uma parte


def _cand(text: str, row: int) -> dict:
    return {"text": text, "index_id": "lo", "score": 0.7, "metadata": {"number": row}}


def test_palavra_comum_da_consulta_nao_esvazia_a_semantica():
    textos = [
        "A memória cultivada de modo lúcido amplia as unidades de lucidez extrafísica da pessoa.",
        "A recuperação dos cons magnos depende da autorretrocognição e da holoteca bem estudada.",
    ]
    sem = {"groups": [{"matches": [_cand(t, i + 1) for i, t in enumerate(textos)]}], "lexicalFilteredCount": 288}
    out = steps.semantic_items(sem, [], STEM, 10, {"lo": "LO"})
    assert [it["text"] for it in out["items"]] == [textos[0]]
    assert out["excludedLexical"] == 289


def _side(*, lex_filter: str, term: str = "recuperação de cons") -> SideSteps:
    side = SideSteps.__new__(SideSteps)
    side.__dict__.update(SimpleNamespace(term=term, sem_lex_filter=lex_filter).__dict__)
    return side


def test_o_mainserver_recebe_a_consulta_lexica_para_tirar_os_repetidos():
    side = _side(lex_filter=STEM)
    vetor = object()
    assert side._filter_term("recuperação de cons", vetor) == STEM
    # sem vetor o MainServer vetoriza o termo; com outra consulta (a frase do orquestrador), ela fica
    assert side._filter_term("recuperação de cons", None) == "recuperação de cons"
    assert side._filter_term("como recuperar cons", vetor) == "como recuperar cons"
    # só semântica: nada a tirar
    assert _side(lex_filter="")._filter_term("recuperação de cons", vetor) == "recuperação de cons"
