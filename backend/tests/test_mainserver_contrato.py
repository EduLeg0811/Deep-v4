"""O contrato do MainServer (tests/fixtures/mainserver_contrato.json; STATUS, item 20): os endpoints que o app chama e
os campos da resposta que ele lê. Offline, confere que todo endpoint chamado está no contrato; com o MainServer no
ar, chama cada um com o pedido de exemplo e confere os campos. Uma mudança do lado de lá aparece aqui, não numa
pesquisa que termina com abas vazias."""
import json
import os
import re
from pathlib import Path

import pytest
import requests

from app import config

APP = Path(__file__).resolve().parents[1] / "app"
CONTRATO = json.loads((Path(__file__).parent / "fixtures" / "mainserver_contrato.json").read_text(encoding="utf-8"))
ENDPOINTS = CONTRATO["endpoints"]
PAGO = os.getenv("DEEPRESEARCH_CONTRATO_PAGO") == "1"
# Gateway e serviço indisponíveis: o MainServer ou a OpenAI fora do ar ou lentos. Um 500 continua falha.
PASSAGEIROS = {502, 503, 504}


def _caminhos_chamados() -> set[str]:
    """Os caminhos /api/… que os clientes do MainServer (mainserver.py e o do Thesaurus) chamam."""
    fontes = [APP / "mainserver.py", APP / "thesaurus" / "corpus_stats.py"]
    texto = "\n".join(p.read_text(encoding="utf-8") for p in fontes)
    return set(re.findall(r"""["'](?:\{self\.base\})?(/api/[a-z_/]+)["']""", texto))


def faltam(dado, campo: str) -> list[str]:
    """Os pedaços de `campo` («a[].b», ou «a[x].b» para o item de «name» x) ausentes em `dado`."""
    cabeca, _, resto = campo.partition(".")
    if m := re.fullmatch(r"(\w+)\[(\w+)\]", cabeca):  # o item da lista com esse nome
        chave, nome = m.groups()
        itens = dado.get(chave) if isinstance(dado, dict) else None
        item = next((x for x in itens or [] if isinstance(x, dict) and x.get("name") == nome), None)
        if item is None:
            return [f"{chave}[{nome}]"]
        return [f"{chave}[{nome}].{f}" for f in faltam(item, resto)] if resto else []
    lista = cabeca.endswith("[]")
    chave = cabeca[:-2] if lista else cabeca
    if not isinstance(dado, dict) or chave not in dado:
        return [campo]
    valor = dado[chave]
    if not lista:
        return faltam(valor, resto) if resto else []
    if not isinstance(valor, list) or not valor:
        return [f"{chave}[] (lista vazia ou ausente)"]
    return [f"{chave}[{i}].{f}" for i, item in enumerate(valor) for f in (faltam(item, resto) if resto else [])]


def test_todo_endpoint_chamado_esta_no_contrato():
    chamados = _caminhos_chamados()
    no_contrato = {k.split(" ", 1)[1] for k in ENDPOINTS}
    assert chamados, "nenhum caminho /api/ achado nos clientes"
    assert chamados <= no_contrato, f"endpoints fora do contrato: {sorted(chamados - no_contrato)}"
    assert no_contrato <= chamados, f"endpoints no contrato que o app não chama mais: {sorted(no_contrato - chamados)}"


def test_a_conferencia_dos_campos():
    dado = {"a": [{"b": 1, "c": {"d": 2}}, {"b": 3}], "e": None}
    assert faltam(dado, "a[].b") == [] and faltam(dado, "e") == []
    assert faltam(dado, "a[].c.d") == ["a[1].c.d"]
    assert faltam({"a": []}, "a[].b") == ["a[] (lista vazia ou ausente)"]
    assert faltam({}, "x") == ["x"]
    respostas = {"answers": [{"name": "q", "probability": 0.9}, {"name": "c", "choice": "a",
                                                                 "probabilities": [{"value": "a"}]}]}
    assert faltam(respostas, "answers[q].probability") == []
    assert faltam(respostas, "answers[c].probabilities[].value") == []
    assert faltam(respostas, "answers[c].probabilities[].probability") == ["answers[c].probabilities[0].probability"]
    assert faltam(respostas, "answers[s].score") == ["answers[s]"]


def test_a_decisions_do_contrato_cobre_os_tres_tipos_de_pergunta():
    """O app pergunta `predicate`, `score` (as notas da base de entrada) e `choice` (o aspecto) à Decisions, e lê os
    campos de cada uma: o contrato pede as três e confere cada campo (STATUS, item 35)."""
    spec = ENDPOINTS["POST /api/decisions"]
    tipos = {q["name"]: q["type"] for q in spec["pedido"]["questions"]}
    assert set(tipos.values()) == {"predicate", "score", "choice"}
    lidos = {"predicate": "probability", "score": "score", "choice": "choice"}
    for nome, tipo in tipos.items():
        assert f"answers[{nome}].{lidos[tipo]}" in spec["campos"], (nome, tipo)
    assert "answers[c].probabilities[].probability" in spec["campos"]


def _vetor(sess) -> str:
    """O vetor de um parágrafo, já no índice: a busca semântica o usa sem chamar a OpenAI."""
    res = sess.post(config.MAINSERVER_URL + "/api/semantic/vectors", timeout=60,
                    json={"items": [{"sourceId": "lo", "row": 20049}], "rowBase": "lexical"})
    assert res.ok, f"vetor do pedido: HTTP {res.status_code} {res.text[:200]}"
    return res.json()["items"][0]["vector"]


@pytest.mark.parametrize("endpoint", sorted(ENDPOINTS))
def test_o_mainserver_cumpre_o_contrato(mainserver, endpoint):
    spec = ENDPOINTS[endpoint]
    if spec.get("pago") and not PAGO:
        pytest.skip("chama a OpenAI: rode com DEEPRESEARCH_CONTRATO_PAGO=1")
    metodo, caminho = endpoint.split(" ", 1)
    pedido = json.loads(json.dumps(spec["pedido"]).replace('"@DECISIONS_MODEL"', json.dumps(config.DECISIONS_MODEL)))
    url = config.MAINSERVER_URL + caminho
    sess = mainserver._session
    if pedido.get("vector") == "@VETOR":
        pedido["vector"] = _vetor(sess)
    try:
        res = sess.get(url, params=pedido, timeout=60) if metodo == "GET" else sess.post(url, json=pedido, timeout=120)
    except (requests.Timeout, requests.ConnectionError) as exc:  # falha passageira, não quebra do contrato
        pytest.skip(f"{endpoint}: MainServer sem resposta ({exc.__class__.__name__})")
    if res.status_code in PASSAGEIROS:
        pytest.skip(f"{endpoint}: falha passageira do MainServer ou da OpenAI (HTTP {res.status_code} {res.text[:120]})")
    assert res.ok, f"{endpoint}: HTTP {res.status_code} {res.text[:300]}"
    dado = res.json()
    ausentes = [f for campo in spec["campos"] for f in faltam(dado, campo)]
    assert not ausentes, f"{endpoint}: campos que o app lê e não vieram: {ausentes}"
