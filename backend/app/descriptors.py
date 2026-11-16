"""Auditoria e pós-processamento do card Descritores via Decisions API.

Enquanto a triagem da base temática do card ocorre em `blocks.py` (pergunta `score` na Decisions API sobre todos os
trechos da Base Canônica), este módulo confere os descritores extraídos (`check_card`) via pergunta fechada de predicado
(`ms.decide`), vetando itens que sejam apenas sinônimos nominais puros/siglas (Sinonimologia), conceitos autônomos sem
papel qualificativo (Termos Associados) ou palavras genéricas soltas.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from . import mainserver as ms
from .textutil import is_inflection, norm, plain

log = logging.getLogger("deepresearch.descriptors")

CARD_KEEP_MIN = 0.25
DESCRIPTORS_NONE_NOTE = "Os trechos da base não trazem descritores técnicos adicionais para este termo."
STAGE2_INPUT = (
    "Auditoria terminológica de descritores conceituais no corpus da Conscienciologia. "
    "Um descritor válido é um sintagma descritivo, epíteto técnico, qualificador essencial, predicado definicional "
    "curto ou fórmula caracterizadora que descreve o que o conceito é, como se qualifica ou qual a sua função."
)

_LINE_RE = re.compile(r"^\s*-\s*\*\*(.+?)\*\*\s*(?:\(([^)]+)\))?\s*:\s*(.+)$")
_CITES_RE = re.compile(r"\s*\[T\d+(?:\s*[,;]\s*T?\d+)*\]")


def check_card(
    term: str,
    content: str,
    base: str = "",
    *,
    synonyms_known: list[str] | tuple[str, ...] = (),
    warn: Any = None,
) -> tuple[str, list[str]]:
    """Audita cada item do card Descritores via Decisions API (`ms.decide`).
    Remove auto-referências ao próprio termo, duplicatas, sinônimos estritos já listados e itens vetados pela IA."""
    if not (content or "").strip():
        return content, []
    own = norm(term)
    syn_norm = {norm(s) for s in (synonyms_known or ()) if s}
    parsed: list[tuple[str, str, str, str]] = []
    removed: list[str] = []
    seen: set[str] = set()
    for raw in content.splitlines():
        ln = raw.strip()
        if not ln:
            continue
        m = _LINE_RE.match(ln)
        if not m:
            continue
        name = plain(m.group(1)).strip().rstrip(":").strip()
        tipo = (m.group(2) or "").strip()
        expl = m.group(3).strip()
        key = norm(name)
        if not key or key in seen:
            continue
        if key == own or is_inflection(term, name) or key in syn_norm:
            removed.append(name)
            continue
        seen.add(key)
        parsed.append((ln, name, tipo, expl))
    if not parsed:
        return "", removed

    questions = [
        {
            "type": "predicate",
            "name": f"d{i}",
            "instructions": (
                f"Na Conscienciologia, considerando o termo «{term}» e a explicação «{plain(_CITES_RE.sub('', expl))}», "
                f"a expressão «{name}» é um DESCRITOR válido de «{term}» (um sintagma descritivo, epíteto técnico, "
                f"qualificador essencial, predicado definicional ou fórmula caracterizadora que descreve o que «{term}» "
                f"é ou como se qualifica), e NÃO apenas uma sigla/sinônimo isolado ou outro conceito autônomo desconexo?"
            ),
        }
        for i, (_, name, _, expl) in enumerate(parsed)
    ]
    try:
        answers = ms.decide(STAGE2_INPUT, questions, timeout=ms.DECISIONS_FAST)
    except Exception:  # noqa: BLE001
        log.warning("Conferência dos Descritores indisponível; o card segue com os itens extraídos.", exc_info=True)
        if warn:
            warn("Descritores: conferência automática (Decisions API) indisponível — o card seguiu sem pós-filtro.")
        answers = [{} for _ in parsed]

    kept: list[str] = []
    for (ln, name, _, _), ans in zip(parsed, answers):
        prob = ans.get("probability") if isinstance(ans, dict) else None
        if isinstance(prob, (int, float)) and prob < CARD_KEEP_MIN:
            removed.append(name)
            continue
        kept.append(ln)
    if removed:
        log.info("Descritores de %r: fora %s", term, removed)
    return "\n".join(kept), removed
