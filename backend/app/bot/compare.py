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

JUDGE_SYSTEM = """Você é um avaliador técnico e epistemológico rigoroso e imparcial. Compare duas respostas, «Resposta X»
e «Resposta Y», para a mesma pergunta sobre Conscienciologia. Você não sabe como cada uma foi produzida, e a ordem foi
sorteada: julgue só o texto.

Marcadores como [T#] remetem a trechos do corpus que o leitor pode abrir na interface; nenhuma das respostas foi
conferida para você. Avalie a rastreabilidade pelo que cada resposta permite ao leitor verificar e pelo risco de
extrapolação. Refira-se às respostas sempre como «Resposta X» e «Resposta Y».

Estruture a avaliação em Markdown limpo, nestas 5 seções curtas:
### 1. Veredito direto
Qual entregou a melhor resposta nesta pergunta e por quê (2 a 3 frases).

### 2. Comparação ponto a ponto
Tabela Markdown com as colunas «Critério», «Resposta X» e «Resposta Y», nota de 0 a 10 e uma frase de justificativa em:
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
PLACAR: X=<soma>; Y=<soma>"""

_SCORE_RE = re.compile(r"^\W*PLACAR:\s*X\s*=\s*(\d+(?:[.,]\d+)?)\s*;\s*Y\s*=\s*(\d+(?:[.,]\d+)?)\W*$", re.I | re.M)
JUDGE_LABELS = {"bot": "BOT Grounded", "standard": "BOT Padrão"}


def _unblind(content: str, order: tuple[str, str]) -> tuple[str, dict[str, float] | None]:
    """Troca os rótulos cegos pelos nomes e tira o placar do texto, devolvendo-o à parte."""
    scores = None
    if m := _SCORE_RE.search(content):
        x, y = (float(v.replace(",", ".")) for v in m.groups())
        scores = {order[0]: x, order[1]: y}
        content = (content[:m.start()] + content[m.end():]).rstrip()
    for label, side in zip(("X", "Y"), order):
        content = re.sub(rf"\bResposta {label}\b", JUDGE_LABELS[side], content)
    return content, scores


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
    order: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """Juiz cego: as duas respostas vão sem rótulo de origem e em ordem sorteada; o resultado volta com os nomes."""
    q = question.strip()
    if not q or not bot_answer.strip() or not standard_answer.strip():
        raise ValueError("Informe a pergunta e as duas respostas para avaliar.")

    default_model, default_effort = role_model({}, "raciocinio")
    use_model = model or default_model
    use_effort = effort_for(use_model, effort or default_effort)

    use_order = order or tuple(random.sample(("bot", "standard"), 2))
    answers = {"bot": bot_answer.strip(), "standard": standard_answer.strip()}
    user_prompt = (
        f"PERGUNTA DO USUÁRIO:\n{q}\n\n"
        f"---\nRESPOSTA X:\n{answers[use_order[0]]}\n\n"
        f"---\nRESPOSTA Y:\n{answers[use_order[1]]}"
    )

    t0 = time.perf_counter()
    trace: list[dict[str, Any]] = ms.LocalTrace("bot_judge")
    raw = ms.llm(
        JUDGE_SYSTEM,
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
    cost = round(usage_cost(use_model, tok), 6)

    content, scores = _unblind(str(raw or "").strip(), use_order)
    if scores:
        best = max(scores, key=scores.get) if scores["bot"] != scores["standard"] else None
        content += (
            f"\n\n**Placar (juiz cego, ordem sorteada):** {JUDGE_LABELS['bot']} {scores['bot']:g} · "
            f"{JUDGE_LABELS['standard']} {scores['standard']:g}. "
            + (f"Vencedor: {JUDGE_LABELS[best]}." if best else "Empate.")
        )
    return {
        "content": content,
        "scores": scores,
        "order": list(use_order),
        "model": use_model,
        "effort": use_effort,
        "ms": ms_elapsed,
        "costUsd": cost,
        "tokens": tok,
    }
