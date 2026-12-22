"""Candidatos a sinônimo dos termos técnicos que ainda não têm nenhum.

A IA de texto propõe os nomes do mesmo conceito a partir da definição e de trechos de uso; as seções «Sinonimologia» e
«Antonimologia» do verbete entram no pedido só como contexto, com o que são: expressões relacionadas e termos
divergentes. Nada daqui é sinônimo: quem decide é `equivalencia.julgar`, com o corte `MIN_IA`, e depois um segundo modelo
(`conferir`); a contagem no corpus diz se a forma existe."""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Iterable

from ..textutil import plain
from .equivalencia import DUVIDA, EQUIVALENTE, Par
from .text import normalize_for_match

VERBETES = ("ecwv",)  # a EC-ALL no corpus não traz o título destas seções
SECOES = {"sinonimologia": "relacionadas", "antonimologia": "divergentes"}
MAX_ITENS = 40
MAX_PALAVRAS = 5
TRECHOS = 6
MIN_IA = 0.60  # a nota mínima do sinônimo que só a IA propôs; abaixo, fica como expressão relacionada
FREQUENTE_DOCS, MIN_FREQUENTE = 300, 0.75  # a forma frequente muda muito a busca: exige nota maior
LOTE_CONFERENCIA = 20
TRECHO_CHARS = 320

SISTEMA = """Você é lexicógrafo da Conscienciologia e conhece o vocabulário das obras de Waldo Vieira.
Para o TERMO dado, liste os outros nomes do MESMO conceito que um texto da Conscienciologia, da Projeciologia ou da língua
comum usaria no lugar dele: sigla, nome por extenso, neologismo, nome técnico de outra área, nome histórico ou popular.

Teste de cada nome: trocado pelo termo numa frase, o assunto continua o mesmo. Não passam no teste: o conceito mais amplo
ou mais restrito, a causa, o efeito, a parte, o agente, a especialidade que o estuda (-logia), o derivado (com auto-,
mega-, para-…), o contrário e a flexão do próprio termo.

As EXPRESSÕES RELACIONADAS e os TERMOS DIVERGENTES vêm das seções «Sinonimologia» e «Antonimologia» do verbete. Elas não
são listas de sinônimos nem de antônimos: use-as para entender o conceito, e aproveite delas só o que passa no teste.

Até 8 nomes, de 1 a 5 palavras, em minúsculas, do mais seguro ao menos. Muitos termos não têm nenhum: nesse caso, devolva a
lista vazia."""
ESQUEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["nomes"],
    "properties": {"nomes": {"type": "array", "items": {"type": "string"}}},
}

CONFERENCIA = """Você é lexicógrafo da Conscienciologia (Waldo Vieira). Para cada par, diga se a FORMA é outro nome do
MESMO conceito do TERMO (sigla, nome por extenso, sinônimo, nome técnico ou histórico), de modo que um trecho que só usa a
forma trate do mesmo assunto. Responda "nao" para conceito mais amplo, mais restrito, derivado, apenas relacionado,
divergente, palavra ambígua cujo uso comum é outro, ou fragmento. As definições, quando há, são do glossário."""
ESQUEMA_CONFERENCIA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["pares"],
    "properties": {"pares": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["i", "mesmo"],
        "properties": {"i": {"type": "integer"}, "mesmo": {"type": "string", "enum": ["sim", "nao"]}}}}},
}

_TITULO = re.compile(r"^\W*([A-ZÀ-Ý][a-zà-ÿ]+logia)\s*[.:]")
_ITENS = re.compile(r"(?:^|\s)\d{1,2}[.)]\s+|[;.](?:\s+|$)")


def secoes(paragrafos: Iterable[tuple[str, str, str]]) -> dict[str, dict[str, list[str]]]:
    """{termo: {"relacionadas": [...], "divergentes": [...]}} das seções dos verbetes, lidas na ordem do corpus: os itens
    seguem o título da seção, no mesmo parágrafo ou nos seguintes."""
    out: dict[str, dict[str, list[str]]] = {}
    atual, dono = None, ""
    for _fonte, titulo, texto in paragrafos:
        termo, corpo = normalize_for_match(titulo), plain(texto).strip()
        if termo != dono:
            atual, dono = None, termo
        if m := _TITULO.match(corpo):
            atual, corpo = SECOES.get(m[1].lower()), corpo[m.end():]
        if not atual or not termo:
            continue
        itens = out.setdefault(termo, {}).setdefault(atual, [])
        for parte in _ITENS.split(corpo):
            item = normalize_for_match(re.sub(r"\([^)]*\)", " ", parte or ""))
            if len(item) > 2 and len(item.split()) <= MAX_PALAVRAS and item != termo and item not in itens and len(itens) < MAX_ITENS:
                itens.append(item)
    return out


def pedido(termo: str, definicao: str, trechos: list[str], listas: dict[str, list[str]]) -> str:
    partes = [f"TERMO: {termo}"]
    if definicao:
        partes.append(f"DEFINIÇÃO: {definicao}")
    if trechos:
        partes.append("TRECHOS DE USO:\n" + "\n".join(f"- {plain(t)[:TRECHO_CHARS]}" for t in trechos[:TRECHOS]))
    for chave, rotulo in (("relacionadas", "EXPRESSÕES RELACIONADAS"), ("divergentes", "TERMOS DIVERGENTES")):
        if listas.get(chave):
            partes.append(f"{rotulo}: " + "; ".join(listas[chave]))
    return "\n\n".join(partes)


def nomes(resposta: str, termo: str) -> list[str]:
    """Os nomes da resposta da IA, normalizados e sem o próprio termo."""
    out: list[str] = []
    for nome in json.loads(resposta).get("nomes") or []:
        n = normalize_for_match(str(nome))
        if n and n != termo and n not in out and len(n.split()) <= MAX_PALAVRAS:
            out.append(n)
    return out


def propor(termos: list[str], *, llm: Callable[[str, str], str], mapear: Callable[..., list[Any]],
           trechos: Callable[[str], list[str]], grafia: Callable[[str], str], definicoes: dict[str, str],
           listas: dict[str, dict[str, list[str]]]) -> list[tuple[str, str, str]]:
    """Os candidatos [(termo, forma, "ia")]."""
    def um(termo: str) -> list[tuple[str, str, str]]:
        texto = pedido(grafia(termo), definicoes.get(termo, ""), trechos(termo), listas.get(termo) or {})
        return [(termo, f, "ia") for f in nomes(llm(SISTEMA, texto), termo)]

    return [c for grupo in mapear(um, termos) for c in grupo or []]


def conferir(vereditos: dict[Par, dict[str, Any]], *, llm: Callable[[str, str], str], mapear: Callable[..., list[Any]],
             grafia: Callable[[str], str], definicoes: dict[str, str], docs: dict[str, int]) -> dict[Par, dict[str, Any]]:
    """Os vereditos das propostas da IA depois dos dois filtros: «equivalente» exige a nota mínima (`MIN_IA`, ou
    `MIN_FREQUENTE` para a forma frequente nos `docs`) e o «sim» do segundo modelo. O resto, com as dúvidas, vira «relacionado». O par sem resposta do segundo modelo não aparece."""
    out = {par: {**v, "r": "relacionado"} if v["r"] in (EQUIVALENTE, DUVIDA) else v for par, v in vereditos.items()}
    pares = [par for par, v in vereditos.items() if v["r"] == EQUIVALENTE
             and v["p"] >= (MIN_FREQUENTE if docs.get(par[1], 0) >= FREQUENTE_DOCS else MIN_IA)]

    def um(inicio: int) -> dict[int, str]:
        linhas = []
        for i, (a, b) in enumerate(pares[inicio:inicio + LOTE_CONFERENCIA], start=inicio):
            linhas.append(f"{i}. TERMO: {grafia(a)} | FORMA: {grafia(b)}")
            linhas += [f"   Definição de «{grafia(x)}»: {definicoes[x]}" for x in (a, b) if definicoes.get(x)]
        return {int(x["i"]): x["mesmo"] for x in json.loads(llm(CONFERENCIA, "\n".join(linhas)))["pares"]}

    respostas: dict[int, str] = {}
    for parte in mapear(um, range(0, len(pares), LOTE_CONFERENCIA)):
        respostas.update(parte or {})
    for i, par in enumerate(pares):
        if i not in respostas:
            del out[par]
        elif respostas[i] == "sim":
            out[par] = vereditos[par]
    return out
