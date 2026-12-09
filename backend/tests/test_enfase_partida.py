"""A ênfase Markdown que parte uma palavra ao meio não chega à IA (STATUS, item 61): no T117 de Proéxis, o
`autotraf*****o*****r` do corpus foi lido «autotrafar» pelos blocos e aprovado pela conferência."""
from app import mainserver as ms
from app.textutil import sem_enfase_partida

T117 = ("**Desviacionismo**. A conscin intermissivista erudita, por exacerbar o **autotraf*****o*****r intelectual,** "
        "desvia-se da proéxis pelo processo mentalsomático.")


def test_a_palavra_partida_pela_enfase_volta_inteira():
    assert sem_enfase_partida(T117) == (
        "**Desviacionismo**. A conscin intermissivista erudita, por exacerbar o **autotrafor intelectual,** "
        "desvia-se da proéxis pelo processo mentalsomático.")


def test_a_enfase_so_no_prefixo_ou_no_sufixo_nao_deixa_marca_solta():
    """Casos do corpus (auditoria de 09/12) e da revisão: uma marca só dentro da palavra fecharia a ênfase aberta
    na borda, e a outra marca ficaria solta no resto do parágrafo."""
    casos = {
        "*reci*clagem *in*traconsciencial (recin)": "reciclagem intraconsciencial (recin)",
        "o ag*ouro* e o criad*ouro*": "o agouro e o criadouro",
        "***mega****bolsão": "megabolsão",
        "**abated*****ouro***": "abatedouro",
        "**auto**consciência": "autoconsciência",
        "proéxis**s**": "proéxiss",
    }
    for text, esperado in casos.items():
        assert sem_enfase_partida(text) == esperado


def test_a_enfase_que_parte_a_palavra_dos_dois_lados_conserva_a_da_palavra():
    assert sem_enfase_partida("os **autotraf*****a*****res** e o *megatraf**o**r*") == (
        "os **autotrafares** e o *megatrafor*")
    assert sem_enfase_partida("**Traf*o*rologia.** Os traf*o*res") == "**Traforologia.** Os trafores"


def test_a_enfase_da_palavra_inteira_fica():
    for text in ("O *Paradireito* é a Ciência", "**Cosmoética.** O código", "os ***megafocos*** da tarefa",
                 "pensenes**,** e", "2*3 itens", "[T1] texto"):
        assert sem_enfase_partida(text) == text


def test_o_pedido_ao_llm_leva_a_palavra_inteira(monkeypatch):
    sent = []

    def post(_url, json, **_kwargs):
        sent.append(json)
        return {"model": "gpt-6-luna", "content": "ok", "usage": {"input_tokens": 1}}

    monkeypatch.setattr(ms, "_check", lambda data, _label: data)
    monkeypatch.setattr(ms._session, "post", post)
    ms.llm("Sistema com *ênfase* inteira", f"[T117] {T117}", model="gpt-6-luna", cache="off", hedge_after=None)
    assert "autotrafor intelectual" in sent[0]["messages"][0]["content"]
    assert "*****" not in sent[0]["messages"][0]["content"]
    assert sent[0]["systemPrompt"] == "Sistema com *ênfase* inteira"


def test_o_pedido_a_decisions_leva_a_palavra_inteira(monkeypatch):
    sent = []

    def post(_url, json, timeout):
        sent.append(json)
        return {"answers": [{"name": q["name"], "type": "predicate", "probability": .9} for q in json["questions"]]}

    monkeypatch.setattr(ms, "_check", lambda data, _label: data)
    monkeypatch.setattr(ms._session, "post", post)
    questions = [{"name": "a", "type": "predicate", "instructions": f"Trecho: {T117} Sustenta a afirmação?"},
                 {"name": "b", "type": "predicate", "instructions": "O material sustenta?"}]
    out = ms.decide(f"Item: {T117}", questions, passages={"b": T117})
    assert [o["name"] for o in out] == ["a", "b"]
    wire = str(sent)
    assert "autotrafor intelectual" in wire and "*****" not in wire
