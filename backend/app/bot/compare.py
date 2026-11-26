"""Comparação A/B (Responses API padrão) e Juiz imparcial para auditoria do BOT Ontológico.

Módulo estritamente analítico/benchmark: nunca alimenta cards, Base Canônica, citações `[T#]` nem Ontologia Viva.
Permite comparar lado a lado a resposta do BOT Ontológico contra uma chamada direta à Responses API
(com Vector Store padrão do MainServer ou modelo puro) e pedir uma avaliação crítica sincera entre ambas.
"""
from __future__ import annotations

import time
from typing import Any, Literal

from .. import mainserver as ms
from ..config import VECTOR_STORE_LABEL, effort_for, role_model, usage_cost

VectorStoreMode = Literal["default", "none"]

STANDARD_SYSTEM = """Você é um pesquisador especialista em Conscienciologia (obra de Waldo Vieira e demais autores).
Responda à pergunta do usuário com clareza, profundidade técnica, fidelidade terminológica e boa estrutura em Markdown.
Quando houver consulta aos arquivos do acervo, fundamente a explicação nos conteúdos encontrados; quando não houver certeza, sinalize com transparência."""

JUDGE_SYSTEM = """Você é um avaliador técnico e epistemológico rigoroso, totalmente imparcial, encarregado de comparar
duas respostas para a mesma pergunta sobre Conscienciologia:

- **Resposta A — BOT Ontológico:** gerada pelo pipeline proprietário (Mini-Funil v2: leitura semântica + busca híbrida
  em escopo controlado de obras + expansão de verbete/capítulo-âncora e Mapa de Continuidade + filtro via Decisions API
  + citações [T#] verificadas). Nota importante: na interface do sistema, cada marcador [T#] da Resposta A é um link
  clicável e auditado que abre o parágrafo original exato da obra — ainda assim, citar o nome da obra/verbete na prosa
  melhora a leitura direta.
- **Resposta B — BOT Padrão (Responses API):** gerada por chamada direta à Responses API (com Vector Store do MainServer
  ou conhecimento puro do modelo).

SEJA COMPLETAMENTE SINCERO E CRÍTICO. Não favoreça o BOT Ontológico por padrão: se o BOT Padrão foi mais completo,
mais didático ou encontrou informações que o BOT Ontológico perdeu, diga isso claramente.

Estruture sua avaliação em Markdown limpo exatamente nestas 5 seções curtas:
### 1. Veredito direto
Quem entregou a melhor resposta global nesta pergunta e por quê (2–3 frases objetivas).

### 2. Comparação ponto a ponto
Tabela Markdown avaliando de 0 a 10 (com 1 frase de justificativa) em:
- Precisão terminológica conscienciológica
- Profundidade e completude
- Rastreabilidade e confiabilidade (evidências vs. risco de extrapolação)
- Clareza e organização didática

### 3. Onde o BOT Ontológico venceu
Bullets objetivos do que o BOT Ontológico fez melhor.

### 4. Onde o BOT Padrão superou (lacunas do BOT Ontológico)
Bullets sinceros do que o BOT Padrão trouxe de melhor ou que faltou no BOT Ontológico.

### 5. Sugestões práticas de melhoria para o BOT Ontológico
3 a 5 sugestões concretas e acionáveis (ex.: leitura de consulta, expansão de continuidade, filtro Decisions, escopo de busca,
ou redação/prompt) para o BOT Ontológico superar com folga o BOT Padrão neste tipo de pergunta."""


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
    bot_meta: dict[str, Any] | None = None,
    standard_meta: dict[str, Any] | None = None,
    model: str | None = None,
    effort: str | None = None,
) -> dict[str, Any]:
    """Avalia criticamente as duas respostas via Responses API e sugere melhorias concretas ao BOT Ontológico."""
    q = question.strip()
    if not q or not bot_answer.strip() or not standard_answer.strip():
        raise ValueError("Informe a pergunta e as duas respostas para avaliar.")

    default_model, default_effort = role_model({}, "raciocinio")
    use_model = model or default_model
    use_effort = effort_for(use_model, effort or default_effort)

    bm = bot_meta or {}
    sm = standard_meta or {}
    meta_a = (
        f"Rota: {bm.get('route') or '—'} | Conceitos: {', '.join(bm.get('concepts') or []) or '—'} | "
        f"Trechos: {bm.get('retrievedCount', '—')} | Citações [T#]: {bm.get('citationsCount', '—')} | "
        f"Escopo: {', '.join(bm.get('sourcesUsed') or []) or 'padrão'}"
    )
    meta_b = (
        f"Modelo: {sm.get('model') or '—'} ({sm.get('effort') or '—'}) | "
        f"Vector Store: {sm.get('vectorStore') or '—'} | Buscas file_search: {sm.get('fileSearches', 0)}"
    )

    user_prompt = (
        f"PERGUNTA DO USUÁRIO:\n{q}\n\n"
        f"---\nRESPOSTA A — BOT ONTOLÓGICO ({meta_a}):\n{bot_answer.strip()}\n\n"
        f"---\nRESPOSTA B — BOT PADRÃO / RESPONSES API ({meta_b}):\n{standard_answer.strip()}"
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

    return {
        "content": str(raw or "").strip(),
        "model": use_model,
        "effort": use_effort,
        "ms": ms_elapsed,
        "costUsd": cost,
        "tokens": tok,
    }
