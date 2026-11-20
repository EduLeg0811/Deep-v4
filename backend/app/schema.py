"""Contratos do resultado atual e da leitura de pesquisas arquivadas."""
from __future__ import annotations

from typing import Any

VERSAO = 4  # 4 (1.6.005): a Relação em blocos; aviso e composto no lugar de dossieNote e dossieComposite

# 1.6.007: o formato de um conceito é o mesmo nos dois lugares em que ele se grava: no topo do resultado (a pesquisa de
# um termo) e em cada `parts[i]` (a consulta de vários conceitos). As chaves abaixo são esse contrato; quem lê um
# conceito o pede a `conceito`/`conceitos`, sem saber onde ele está (tests/test_conceito.py confere os dois escritores).
CHAVES_CONCEITO = ("definologia", "glossary", "canon", "sense", "modules", "aviso", "neologia")


def conceitos(res: dict[str, Any], term: str) -> list[tuple[str, dict[str, Any]]]:
    """Os conceitos da pesquisa, (termo, onde estão os dados dele): as partes da consulta de vários conceitos ou, na de
    um termo, o próprio resultado com `term`."""
    parts = [(str(p.get("term") or ""), p) for p in res.get("parts") or []]
    return parts or [(term, res)]


def conceito(res: dict[str, Any], term: str) -> dict[str, Any]:
    """Os dados do conceito `term` (a parte dele; sem parte com esse termo, o próprio resultado)."""
    return next((p for p in res.get("parts") or [] if p.get("term") == term), res)


def atual(data: Any) -> bool:
    """A pesquisa gravada (o snapshot inteiro) é do esquema de hoje."""
    res = data.get("result") if isinstance(data, dict) else None
    return isinstance(res, dict) and res.get("schema") == VERSAO


def legado(data: Any) -> bool:
    if not isinstance(data, dict) or not all(isinstance(data.get(k), str) for k in ("id", "term", "status", "createdAt")):
        return False
    res = data.get("result")
    if not isinstance(res, dict):
        return False
    version = res.get("schema")
    return version is None or (type(version) is int and 1 <= version < VERSAO)


def leitura_legada(data: dict[str, Any]) -> dict[str, Any]:
    res = data["result"]
    sections = []
    for label, part in [(data["term"], res), *((p.get("term"), p) for p in res.get("parts") or [] if isinstance(p, dict))]:
        definition = part.get("definologia")
        for title, content in [("Definição", definition.get("text") if isinstance(definition, dict) else definition),
                               ("Dossiê", part.get("dossie"))]:
            if isinstance(content, str) and content.strip():
                sections.append({"title": f"{label} · {title}", "text": content})
        for key, module in (part.get("modules") or {}).items():
            if isinstance(module, dict) and isinstance(module.get("content"), str) and module["content"].strip():
                sections.append({"title": f"{label} · {module.get('title') or key}", "text": module["content"]})
    for label, blocks in (res.get("blocos") or {}).items():
        if not isinstance(blocks, dict):
            continue
        for key, block in blocks.items():
            if not isinstance(block, dict):
                continue
            lines = [block.get("markdown") or block.get("sintese") or ""]
            lines.extend(f"- **{it.get('titulo') or ''}** {it['texto']}" for it in block.get("itens") or []
                         if isinstance(it, dict) and it.get("texto"))
            if text := "\n\n".join(lines).strip():
                sections.append({"title": f"{label} · {block.get('nome') or key}", "text": text})
    return {**data, "result": {}, "archive": {"schema": res.get("schema"), "sections": sections, "docx": bool(res.get("docx"))}}
