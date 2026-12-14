"""Grava uma resposta real do MainServer para cada rota do contrato (tests/fixtures/mainserver_contrato.json), em
tests/fixtures/mainserver_respostas/. Antes de gravar, confere se a resposta traz os campos que o app lê. O teste
offline `test_mainserver_respostas.py` passa cada resposta gravada pela função do cliente que a lê.

As rotas marcadas «pago» chamam a OpenAI e só são gravadas com DEEPRESEARCH_CONTRATO_PAGO=1. As marcadas «semantico»
pedem um índice semântico: com o inventário do MainServer vazio, ficam de fora e a resposta gravada delas não muda.

Uso (na pasta backend, com o MainServer no ar): python -m tools.gravar_respostas
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import requests

from app import config

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
CONTRATO = FIXTURES / "mainserver_contrato.json"
RESPOSTAS = FIXTURES / "mainserver_respostas"


def arquivo(endpoint: str) -> Path:
    """«POST /api/lexical/search» → mainserver_respostas/post_lexical_search.json."""
    metodo, caminho = endpoint.split(" ", 1)
    return RESPOSTAS / f"{metodo.lower()}_{caminho.removeprefix('/api/').replace('/', '_')}.json"


def faltam(dado: Any, campo: str) -> list[str]:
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


ITENS = 5  # itens guardados de cada lista: a forma da resposta fica, o arquivo não cresce


def aparada(dado: Any) -> Any:
    """A resposta com cada lista cortada em `ITENS`."""
    if isinstance(dado, dict):
        return {k: aparada(v) for k, v in dado.items()}
    if isinstance(dado, list):
        return [aparada(x) for x in dado[:ITENS]]
    return dado


VETOR_DE_EXEMPLO = {"sourceId": "lo", "row": 20049}  # o parágrafo do índice semântico gravado


def tem_indice_semantico(sess: requests.Session) -> bool:
    """Se o MainServer tem algum índice semântico no inventário."""
    res = sess.get(config.MAINSERVER_URL + "/api/semantic/indexes", timeout=60)
    res.raise_for_status()
    return bool(res.json().get("indexes"))


def vetor_de_exemplo(sess: requests.Session) -> str:
    """O vetor de um parágrafo já no índice, para a busca semântica do contrato não chamar a OpenAI (o «@VETOR»)."""
    res = sess.post(config.MAINSERVER_URL + "/api/semantic/vectors", timeout=60,
                    json={"items": [VETOR_DE_EXEMPLO], "rowBase": "lexical"})
    res.raise_for_status()
    vetor = res.json()["items"][0].get("vector")
    if not vetor:
        raise RuntimeError(f"sem o vetor de {VETOR_DE_EXEMPLO} no índice semântico")
    return vetor


def pedido_resolvido(spec: dict[str, Any], sess: requests.Session) -> dict[str, Any]:
    """O pedido do contrato com «@DECISIONS_MODEL» e «@VETOR» trocados pelos valores reais."""
    pedido = json.loads(json.dumps(spec["pedido"]).replace('"@DECISIONS_MODEL"', json.dumps(config.DECISIONS_MODEL)))
    if pedido.get("vector") == "@VETOR":
        pedido["vector"] = vetor_de_exemplo(sess)
    return pedido


def gravar(pago: bool) -> int:
    endpoints = json.loads(CONTRATO.read_text(encoding="utf-8"))["endpoints"]
    RESPOSTAS.mkdir(exist_ok=True)
    sess = requests.Session()
    erros = 0
    semantico = tem_indice_semantico(sess)
    for endpoint, spec in sorted(endpoints.items()):
        if spec.get("pago") and not pago:
            print(f"pulado (pago): {endpoint}")
            continue
        if spec.get("semantico") and not semantico:
            print(f"pulado (sem índice semântico no MainServer; fica a resposta gravada): {endpoint}")
            continue
        metodo, caminho = endpoint.split(" ", 1)
        pedido = pedido_resolvido(spec, sess)
        url = config.MAINSERVER_URL + caminho
        res = sess.get(url, params=pedido, timeout=60) if metodo == "GET" else sess.post(url, json=pedido, timeout=180)
        if not res.ok:
            print(f"ERRO {endpoint}: HTTP {res.status_code} {res.text[:200]}")
            erros += 1
            continue
        dado = res.json()
        ausentes = [f for campo in spec["campos"] for f in faltam(dado, campo)]
        if ausentes:
            print(f"ERRO {endpoint}: campos que o app lê e não vieram: {ausentes}")
            erros += 1
            continue
        arquivo(endpoint).write_text(json.dumps({"endpoint": endpoint, "resposta": aparada(dado)}, ensure_ascii=False)
                                     + "\n", encoding="utf-8", newline="\n")
        print(f"gravado: {arquivo(endpoint).name}")
    return erros


if __name__ == "__main__":
    sys.exit(1 if gravar(os.getenv("DEEPRESEARCH_CONTRATO_PAGO") == "1") else 0)
