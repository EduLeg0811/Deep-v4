"""A relação entre um termo e uma expressão candidata a sinônimo, pela Decisions API.

A seção «Sinonimologia» (ou «Sinonímia») de um livro lista expressões relacionadas ao termo, e a «Antonimologia», termos
divergentes: as duas propõem candidatos e nenhuma prova sinonímia. Todo par passa pela mesma pergunta, seja qual for a
origem: uma escolha entre cinco relações, nos dois sentidos (termo → forma e forma → termo), sem e com as definições do
glossário; vale a média. O par perto do corte fica «duvida», para a pessoa decidir, e até lá não entra na busca.

A pergunta não leva trechos do corpus: com eles, a coocorrência passava por equivalência (medido em
`benchmarks/sinonimos/`)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Iterable

from .text import normalize_for_match

Par = tuple[str, str]
EQUIVALENTE, DUVIDA, NAO_SERVE = "equivalente", "duvida", "nao_serve"
MIN = 0.45      # média de «equivalente» a partir da qual a forma é o mesmo conceito
INCERTEZA = 0.05  # a esta distância de MIN, a pessoa decide
LOTE = 1000  # pares por pedido ao cliente, que os reparte em chamadas simultâneas
TIMEOUT = 60
VERSAO = 1      # sobe quando a pergunta muda: os vereditos guardados deixam de valer

ENTRADA = ("Tesauro da Conscienciologia (obra de Waldo Vieira). Cada pergunta traz um termo e uma forma candidata a "
           "sinônimo. A forma aprovada será somada à busca do termo no corpus: trechos só com a forma passam a contar "
           "como trechos sobre o termo.")
PERGUNTA = "Qual é a relação da forma «{b}» com o termo «{a}»?"
OPCOES = [
    {"value": EQUIVALENTE, "description": "dois nomes para o mesmo conceito: sigla, nome por extenso, sinônimo ou nome "
                                          "técnico; um substitui o outro sem mudar o assunto"},
    {"value": "mais_amplo", "description": "a forma nomeia algo mais geral, de que o termo é um tipo, parte ou caso"},
    {"value": "mais_restrito", "description": "a forma nomeia um tipo, parte, grau ou caso particular do termo"},
    {"value": "relacionado", "description": "outro conceito do mesmo assunto: causa, efeito, meio, agente, condição ou "
                                            "contraponto"},
    {"value": NAO_SERVE, "description": "fragmento, palavra vazia ou comum, ou assunto sem relação com o termo"},
]


def _probs(answer: dict[str, Any]) -> dict[str, float] | None:
    if answer.get("type") != "choice":
        return None
    return {str(x["value"]): float(x["probability"]) for x in answer.get("probabilities") or []} or None


def _perguntar(pares: list[Par], decide: Callable[..., list[dict[str, Any]]], grafia: Callable[[str], str],
               definicoes: dict[str, str], timeout: float) -> dict[Par, tuple[float, str]]:
    """{par: (média de «equivalente» nos dois sentidos, a relação mais provável de termo → forma)}; o par sem as duas
    respostas fica de fora."""
    out: dict[Par, tuple[float, str]] = {}
    for start in range(0, len(pares), LOTE):
        lote = pares[start:start + LOTE]
        perguntas = []
        for i, (a, b) in enumerate(lote):
            extra = "".join(f"\nDefinição de «{grafia(x)}»: {definicoes[x]}" for x in (a, b) if definicoes.get(x))
            for lado, (x, y) in (("d", (a, b)), ("i", (b, a))):
                perguntas.append({"type": "choice", "name": f"{lado}{i}", "choices": OPCOES,
                                  "instructions": PERGUNTA.format(a=grafia(x), b=grafia(y)) + extra})
        respostas = decide(ENTRADA, perguntas, timeout=timeout)
        for i, par in enumerate(lote):
            direto, inverso = _probs(respostas[2 * i]), _probs(respostas[2 * i + 1])
            if direto and inverso:
                out[par] = ((direto.get(EQUIVALENTE, 0.0) + inverso.get(EQUIVALENTE, 0.0)) / 2,
                            max(direto, key=lambda k: direto[k]))
    return out


def julgar(pares: Iterable[Par], *, decide: Callable[..., list[dict[str, Any]]] | None = None,
           grafia: Callable[[str], str] = str, definicoes: dict[str, str] | None = None,
           timeout: float = TIMEOUT) -> dict[Par, dict[str, Any]]:
    """{par: {"r": relação, "p": probabilidade de equivalência}}. `r` é uma das opções ou «duvida». O par sem resposta
    não aparece: sem veredito, a forma não vale como sinônimo."""
    if decide is None:
        from .. import mainserver as ms

        decide = ms.decide
    definicoes = definicoes or {}
    pares = list(dict.fromkeys(pares))
    notas = _perguntar(pares, decide, grafia, {}, timeout)
    com_definicao = [p for p in notas if definicoes.get(p[0]) or definicoes.get(p[1])]
    for par, (p, r) in _perguntar(com_definicao, decide, grafia, definicoes, timeout).items():
        notas[par] = ((notas[par][0] + p) / 2, r)
    out: dict[Par, dict[str, Any]] = {}
    for par, (p, r) in notas.items():
        if abs(p - MIN) < INCERTEZA:
            r = DUVIDA
        elif p >= MIN:
            r = EQUIVALENTE
        elif r == EQUIVALENTE:
            r = "relacionado"
        out[par] = {"r": r, "p": round(p, 2)}
    return out


# ---------------------------------------------------------------- vereditos guardados
def ler(path: Path) -> dict[Par, dict[str, Any]]:
    """Os vereditos guardados desta versão da pergunta: {(termo, forma): {"r", "p", "o"}}."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("versao") != VERSAO:
        return {}
    return {(a, b): {"r": r, "p": p, "o": o} for a, b, r, p, o in data.get("pares") or []}


def gravar(path: Path, vereditos: dict[Par, dict[str, Any]]) -> None:
    from ..storage import write_text_atomic

    linhas = [json.dumps([a, b, v["r"], v["p"], v.get("o") or ""], ensure_ascii=False)
              for (a, b), v in sorted(vereditos.items())]
    write_text_atomic(path, f'{{"versao": {VERSAO}, "pares": [\n' + ",\n".join(linhas) + "\n]}\n")


def ler_dono(path: Path) -> dict[Par, bool]:
    """As decisões da pessoa, que prevalecem sobre a IA: «+ termo = forma» é sinônimo, «- termo = forma» não é
    (`#` comenta)."""
    if not path.exists():
        return {}
    out: dict[Par, bool] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        texto = line.partition("#")[0].strip()
        termo, sep, forma = texto[1:].partition("=")
        if sep and texto[0] in "+-":
            out[(normalize_for_match(termo), normalize_for_match(forma))] = texto[0] == "+"
    return out


def grafia_do_corpus(forma: str) -> str:
    """A forma com os acentos que o tesauro conhece («programacao existencial» → «programação existencial»)."""
    from .. import family

    conhecidas = family.known_words()
    return " ".join(family.display(w, "\0", "", conhecidas) for w in forma.split())


def definicoes_do_glossario(glossario: Iterable[dict[str, Any]], limite: int = 420) -> dict[str, str]:
    from ..textutil import plain

    return {normalize_for_match(g.get("termo") or ""): plain(str(g.get("definicao") or ""))[:limite] for g in glossario}
