"""O que resta do Dossiê conceitual (saiu na 1.6.000, ADR 0005): a definição nuclear das pesquisas antigas e a
instrução da expressão composta."""
from __future__ import annotations


def dossie_nuclear(dossie_md: str) -> str:
    """Extrai o texto da seção Definição nuclear (incluindo Síntese teática, se houver) de um Dossiê em Markdown."""
    in_def = False
    lines: list[str] = []
    for raw in (dossie_md or "").splitlines():
        s = raw.strip()
        if s.startswith("### "):
            if in_def:
                break
            in_def = "definic" in s.lower() or "definiç" in s.lower()
            continue
        if in_def and s:
            lines.append(s)
    return "\n".join(lines)


def dossie_composite(term: str, parts: list[str], together: bool) -> str:
    """Instrução extra do dossiê para a expressão composta, que não tem verbete nem entrada de glossário."""
    names = " e ".join(f"«{p}»" for p in parts)
    where = (f"nos trechos, {names} aparecem juntos (a frase exata não ocorre)" if together
             else "os trechos trazem a expressão")
    return (f"EXPRESSÃO COMPOSTA: «{term}» não é verbete nem entrada do glossário; reúne conceitos que são ({names}). "
            f"Componha a definição a partir do sentido de cada conceito (SENTIDO, na instrução) e dos trechos — {where}. "
            "Na definição nuclear (depois de «A *expressão* é»), diga que se trata de expressão composta e como "
            "os conceitos se articulam nela; "
            "não atribua à expressão sentido que os trechos não sustentem.")
