"""Comparação A/B (Responses API padrão) e Juiz imparcial para auditoria do BOT Grounded.

Módulo estritamente analítico/benchmark: nunca alimenta cards, Base Canônica nem citações `[T#]`.
Permite comparar lado a lado a resposta do BOT Grounded contra uma chamada direta à Responses API
(com Vector Store padrão do MainServer ou modelo puro) e pedir uma avaliação crítica sincera entre ambas.
"""
from __future__ import annotations

import random
import re
import time
from typing import Any, Literal

from .. import mainserver as ms
from ..config import VECTOR_STORE_LABEL, effort_for, role_model, usage_cost

VectorStoreMode = Literal["default", "none"]

STANDARD_SYSTEM = """Você é um pesquisador especialista em Conscienciologia (obra de Waldo Vieira e demais autores).
Responda à pergunta do usuário com clareza, profundidade técnica, fidelidade terminológica e boa estrutura em Markdown.
Quando houver consulta aos arquivos do acervo, fundamente a explicação nos conteúdos encontrados; quando não houver certeza, sinalize com transparência."""

_JUDGE_SYSTEM = """Você é um avaliador técnico e epistemológico rigoroso e imparcial. Compare {n} respostas ({rotulos})
para a mesma pergunta sobre Conscienciologia. Você não sabe como cada uma foi produzida, e a ordem foi sorteada: julgue
só o texto.

Marcadores como [T#] remetem a trechos do corpus que o leitor pode abrir na interface; nenhuma das respostas foi
conferida para você. Avalie a rastreabilidade pelo que cada resposta permite ao leitor verificar e pelo risco de
extrapolação. Refira-se às respostas sempre como {rotulos}.

Estruture a avaliação em Markdown limpo, nestas 5 seções curtas:
### 1. Veredito direto
Qual entregou a melhor resposta nesta pergunta e por quê (2 a 3 frases).

### 2. Comparação ponto a ponto
Tabela Markdown com a coluna «Critério» e uma coluna por resposta, nota de 0 a 10 e uma frase de justificativa em:
- Precisão terminológica conscienciológica
- Profundidade e completude
- Rastreabilidade e confiabilidade (evidências vs. risco de extrapolação)
- Clareza e organização didática

### 3. Pontos fortes de cada resposta
Bullets objetivos, separados por resposta.

### 4. O que faltou em cada resposta
Bullets sinceros, separados por resposta.

### 5. Como melhorar cada resposta
2 a 3 sugestões concretas para cada uma.

Na última linha, sozinha, escreva o placar com a soma das quatro notas de cada resposta, exatamente neste formato:
PLACAR: {placar}"""

_LETTERS = "ABCD"
JUDGE_LABELS = {"bot": "BOT Grounded", "standard": "BOT Padrão"}


def _judge_system(n: int) -> str:
    letters = _LETTERS[:n]
    return _JUDGE_SYSTEM.format(
        n=n,
        rotulos=", ".join(f"«Resposta {x}»" for x in letters),
        placar="; ".join(f"{x}=<soma>" for x in letters),
    )


def _unblind(content: str, order: list[str], names: dict[str, str]) -> tuple[str, dict[str, float] | None]:
    """Troca os rótulos cegos pelos nomes e tira o placar do texto, devolvendo-o à parte."""
    scores = None
    if m := re.search(r"^\W*PLACAR:(.*)$", content, re.I | re.M):
        found = {k.upper(): float(v.replace(",", "."))
                 for k, v in re.findall(r"\b([A-D])\s*=\s*(\d+(?:[.,]\d+)?)", m.group(1))}
        if set(found) == set(_LETTERS[:len(order)]):
            scores = {key: found[_LETTERS[i]] for i, key in enumerate(order)}
            content = (content[:m.start()] + content[m.end():]).rstrip()
    for i, key in enumerate(order):
        content = re.sub(rf"\bResposta {_LETTERS[i]}\b", names[key], content)
    return content, scores


def judge_blind(
    question: str,
    answers: dict[str, str],
    names: dict[str, str],
    *,
    model: str | None = None,
    effort: str | None = None,
    order: list[str] | None = None,
) -> dict[str, Any]:
    """Juiz cego de 2 a 4 respostas: sem rótulo de origem, em ordem sorteada; o resultado volta com os nomes."""
    q = question.strip()
    if not q or len(answers) < 2 or len(answers) > len(_LETTERS) or not all(str(a).strip() for a in answers.values()):
        raise ValueError("Informe a pergunta e de 2 a 4 respostas para avaliar.")

    default_model, default_effort = role_model({}, "raciocinio")
    use_model = model or default_model
    use_effort = effort_for(use_model, effort or default_effort)

    use_order = list(order) if order else random.sample(list(answers), len(answers))
    user_prompt = f"PERGUNTA DO USUÁRIO:\n{q}" + "".join(
        f"\n\n---\nRESPOSTA {_LETTERS[i]}:\n{answers[key].strip()}" for i, key in enumerate(use_order)
    )

    t0 = time.perf_counter()
    trace: list[dict[str, Any]] = ms.LocalTrace("bot_judge")
    raw = ms.llm(
        _judge_system(len(use_order)),
        user_prompt,
        model=use_model,
        effort=use_effort,
        verbosity="medium",
        rag=False,
        trace=trace,
        cache="use",
    )
    ms_elapsed = round((time.perf_counter() - t0) * 1000)
    tok = {
        k: sum(int(t.get(k) or 0) for t in trace)
        for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens")
    }

    content, scores = _unblind(str(raw or "").strip(), use_order, names)
    if scores:
        ranked = sorted(scores, key=lambda k: -scores[k])
        tie = len(ranked) > 1 and scores[ranked[0]] == scores[ranked[1]]
        content += (
            "\n\n**Placar (juiz cego, ordem sorteada):** "
            + " · ".join(f"{names[k]} {scores[k]:g}" for k in ranked) + ". "
            + ("Empate no topo." if tie else f"Vencedor: {names[ranked[0]]}.")
        )
    return {
        "content": content,
        "scores": scores,
        "order": use_order,
        "model": use_model,
        "effort": use_effort,
        "ms": ms_elapsed,
        "costUsd": round(usage_cost(use_model, tok), 6),
        "tokens": tok,
    }


def _format_history(history: list[dict[str, str]]) -> str:
    tail = [m for m in history[-12:] if m.get("content")]
    if not tail:
        return ""
    lines = []
    for m in tail:
        role = "Usuário" if m.get("role") == "user" else "Assistente"
        lines.append(f"{role}: {str(m.get('content') or '').strip()}")
    return "HISTÓRICO RECENTE:\n" + "\n\n".join(lines) + "\n\n---\n\n"


def run_compare(
    question: str,
    *,
    history: list[dict[str, str]] | None = None,
    model: str | None = None,
    effort: str | None = None,
    vector_store_mode: VectorStoreMode = "default",
    vector_max_results: int = 24,
) -> dict[str, Any]:
    """Executa uma resposta padrão via Responses API (com ou sem Vector Store do MainServer)."""
    q = question.strip()
    if not q:
        raise ValueError("A pergunta não pode estar vazia.")

    default_model, default_effort = role_model({}, "raciocinio")
    use_model = model or default_model
    use_effort = effort_for(use_model, effort or default_effort)
    use_vs = vector_store_mode == "default"
    max_res = max(1, min(int(vector_max_results or 24), 50))

    t0 = time.perf_counter()
    trace: list[dict[str, Any]] = ms.LocalTrace("bot_compare")
    user_prompt = f"{_format_history(history or [])}{q}"
    raw = ms.llm(
        STANDARD_SYSTEM,
        user_prompt,
        model=use_model,
        effort=use_effort,
        verbosity="medium",
        rag=False,
        vector_store=VECTOR_STORE_LABEL if use_vs else None,
        vector_max_results=max_res,
        trace=trace,
        cache="use",
    )
    ms_elapsed = round((time.perf_counter() - t0) * 1000)

    tok = {
        k: sum(int(t.get(k) or 0) for t in trace)
        for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens", "fileSearches")
    }
    cost = round(usage_cost(use_model, tok), 6)

    return {
        "content": str(raw or "").strip(),
        "model": use_model,
        "effort": use_effort,
        "vectorStore": VECTOR_STORE_LABEL if use_vs else "none",
        "vectorMaxResults": max_res if use_vs else 0,
        "fileSearches": tok["fileSearches"],
        "ms": ms_elapsed,
        "costUsd": cost,
        "tokens": tok,
    }


def run_judge(
    question: str,
    *,
    bot_answer: str,
    standard_answer: str,
    model: str | None = None,
    effort: str | None = None,
    order: list[str] | None = None,
) -> dict[str, Any]:
    """Juiz cego da comparação A/B: o BOT Grounded contra o BOT Padrão."""
    return judge_blind(question, {"bot": bot_answer, "standard": standard_answer}, JUDGE_LABELS,
                       model=model, effort=effort, order=order)
