"""A caixa do termo digitado (1.4.177). A busca não distingue maiúsculas de minúsculas (o Thesaurus e o MainServer
comparam sem caixa nem acento), mas o termo digitado vai para a chave do cache, o histórico e os pedidos à IA: «PROÉXIS»
e «Proéxis» gerariam duas pesquisas, e o dossiê abriria com «O *PROÉXIS* é…». Por isso o termo todo em maiúsculas é
normalizado na entrada; a caixa que a pessoa escolheu (minúsculas, nome próprio, misto) fica como está."""
from __future__ import annotations

import logging
import re

from .textutil import is_boolean

log = logging.getLogger(__name__)

UNKNOWN_SIGLA_MAX = 5  # sigla que o Thesaurus não conhece: até tantas letras, digitada em maiúsculas, fica assim
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def _norm(word: str) -> str:
    from .thesaurus.text import normalize_for_match

    return normalize_for_match(word)


def is_sigla(word: str, alone: bool = True) -> bool:
    """A palavra (digitada em maiúsculas) é sigla: o Thesaurus a tem como sigla/expansão de um termo (EV → Estado
    Vibracional) ou como termo-cabeça escrito em maiúsculas (CEAEC, IIPC); senão, uma palavra curta que o Thesaurus não
    conhece como palavra comum (sigla ainda não minerada) também fica em maiúsculas, mas só quando é o termo inteiro
    (`alone`): numa frase, a palavra desconhecida vai para minúsculas («WALDO VIEIRA» → «Waldo vieira», não «WALDO vieira»)."""
    letters = "".join(_WORD.findall(word))
    if len(letters) < 2:
        return False
    try:
        from .thesaurus import service

        th = service.current()
        if not len(th):
            return alone and len(letters) <= UNKNOWN_SIGLA_MAX
        n = _norm(word)
        head = th.resolve(n)
        if head:
            return str(th.get(head).get("term") or "").isupper() if th.get(head) else False
        if th.resolve_expansion(n):
            return True
        return alone and len(letters) <= UNKNOWN_SIGLA_MAX and not _is_plain_word(n, th)
    except Exception:  # noqa: BLE001  (sem o Thesaurus, vale só o tamanho)
        log.warning("Thesaurus indisponível para a caixa de %r", word, exc_info=True)
        return alone and len(letters) <= UNKNOWN_SIGLA_MAX


def _is_plain_word(n: str, th) -> bool:
    from .thesaurus.text import is_stopword

    return is_stopword(n) or n in th.terms or bool(th.resolve(n))


def normalize_term(term: str) -> str:
    """O termo com a caixa normalizada se veio todo em maiúsculas: as siglas ficam em maiúsculas e o resto em
    minúsculas, com a primeira letra do termo maiúscula («PROÉXIS» → «Proéxis», «ESTADO MUNDIAL» → «Estado mundial»,
    «EV» fica «EV»). Consulta booleana e termo que não vem todo em maiúsculas ficam como estão."""
    t = term.strip()
    if not t or is_boolean(t) or not t.isupper():
        return t
    toks = t.split()
    alone = len(toks) == 1
    out: list[str] = []
    for tok in toks:
        out.append(tok if is_sigla(tok, alone) else tok.lower())
    if out and not is_sigla(toks[0], alone):
        out[0] = out[0][:1].upper() + out[0][1:]
    return " ".join(out)
