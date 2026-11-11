"""Normalização de texto: sem acentos, minúsculas; `normalize_for_match` também troca pontuação por espaço."""
from __future__ import annotations

import re

from ..textutil import strip_accents
from .config import STOPWORDS

_INVISIBLE = re.compile("[​-‍⁠﻿­]")
_SPACES = re.compile(r"\s+")
_PUNCT = re.compile(r"[^\w\s]|_", re.UNICODE)


def clean(text: str) -> str:
    """Tira caracteres invisíveis e normaliza espaços."""
    return _SPACES.sub(" ", _INVISIBLE.sub("", (text or "").replace(" ", " "))).strip()


def normalize(text: str) -> str:
    return strip_accents(clean(text)).lower()


def normalize_for_match(text: str) -> str:
    """Como `normalize`, mas pontuação vira espaço ("Ano-Base" -> "ano base"), para casar com o tokenizador."""
    return _SPACES.sub(" ", _PUNCT.sub(" ", normalize(text))).strip()


def is_stopword(word: str) -> bool:
    return word in STOPWORDS


def contains_form(normalized_text: str, form: str) -> bool:
    """A forma ocorre como palavra inteira (ou frase de palavras inteiras) no texto já normalizado."""
    if not form:
        return False
    return re.search(r"(?<!\w)" + re.escape(form) + r"(?!\w)", normalized_text) is not None
