"""Grava o registro dos cards para a tela (frontend/src/lib/registro.gerado.ts), a partir de app/cards.py.

Uso (na pasta backend): python -m tools.exportar_registro
"""
from __future__ import annotations

from pathlib import Path

from app import cards

if __name__ == "__main__":
    out = Path(__file__).resolve().parents[2] / cards.REGISTRO_TS
    out.write_text(cards.registro_ts(), encoding="utf-8", newline="\n")
    print(f"gravado: {out}")
