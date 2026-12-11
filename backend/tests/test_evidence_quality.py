"""Casos sintéticos com julgamento humano a partir das fontes explícitas."""
import pytest

from app import evidence, mainserver


@pytest.mark.parametrize("source, claim, judgement, preserve", [
    ("A biblioteca empresta livros por sete dias.", "O empréstimo de livros dura sete dias.", "integral", True),
    ("A biblioteca empresta livros por sete dias.", "A multa é de dois reais.", "sem_evidencia", False),
    ("O município financia a coleta por meio de taxas.", "As taxas financiam a coleta por meio do município.", "contradicao", False),
    ("A regra vale apenas para moradores.", "A regra vale para todos.", "contradicao", False),
    ("O programa atende crianças.", "O programa atende crianças e idosos.", "parcial", False),
])
def test_publicacao_respeita_os_casos_de_referencia(monkeypatch, source, claim, judgement, preserve):
    def decide(_, questions):
        assert len(questions) == 1
        assert source in questions[0]["instructions"]
        assert claim in questions[0]["instructions"]
        return [{"name": questions[0]["name"], "type": "choice",
                 "probabilities": [{"value": judgement, "probability": 0.99}]}]

    monkeypatch.setattr(mainserver, "decide", decide)
    checked = evidence.check_texts([(f"{claim} [T1]", ["T1"])], {"T1": source})
    assert bool(checked[0]["text"]) is preserve
    assert evidence.publication_state(checked) == ("respondida" if preserve else "insuficiente")


def test_unidade_integral_nao_publica_fragmento_semi_verificado(monkeypatch):
    asked = []

    def decide(_, questions):
        asked.extend(q["instructions"] for q in questions)
        return [{"name": q["name"], "type": "choice", "probabilities": [
            {"value": "parcial" if "automaticamente" in q["instructions"] else "integral", "probability": 0.99}
        ]} for q in questions]

    monkeypatch.setattr(mainserver, "decide", decide)
    text = "A biblioteca renova os empréstimos automaticamente [T1]; limita o prazo a sete dias [T1]."
    source = {"T1": "A renovação é sob pedido. O prazo é de sete dias."}
    result = evidence.check_texts([(text, ["T1"])], source, joint=True, whole=True)
    assert len(asked) == 1 and "automaticamente" in asked[0] and "limita o prazo" in asked[0]
    assert result[0]["text"] == "" and result[0]["claims"] == {"parcial": 1}


def test_o_minimo_de_apoio_dispensa_margem():
    """As quatro classes somam 1: com o mínimo em 0,50, a classe do topo é a maioria e só o empate exato a iguala.
    Por isso `classify_support` não tem margem entre o topo e a segunda classe, só a regra do empate."""
    assert evidence.SUPPORT_MIN == 0.50
    assert evidence.classify_support({"integral": 0.50, "parcial": 0.30, "sem_evidencia": 0.20}) == "integral"
    assert evidence.classify_support({"integral": 0.49, "parcial": 0.31, "sem_evidencia": 0.20}) == "incerto"
    assert evidence.classify_support({}) == "indisponivel"
