"""Grava os arquivos que a tela lê do backend: o registro dos cards (frontend/src/lib/registro.gerado.ts, de
app/cards.py), o contrato do resultado (frontend/src/lib/resultado.gerado.ts, de app/contrato.py) e os nomes de
modelo (frontend/src/lib/modelos.gerado.ts, de app/config.py).

Uso (na pasta backend): python -m tools.exportar_registro
"""
from __future__ import annotations

from pathlib import Path

from app import cards, config, contrato

if __name__ == "__main__":
    raiz = Path(__file__).resolve().parents[2]
    for destino, texto in ((cards.REGISTRO_TS, cards.registro_ts()), (contrato.RESULTADO_TS, contrato.resultado_ts()),
                           (config.MODELOS_TS, config.modelos_ts())):
        out = raiz / destino
        out.write_text(texto, encoding="utf-8", newline="\n")
        print(f"gravado: {out}")
