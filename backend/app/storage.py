"""Gravação atômica: o arquivo nunca fica pela metade (queda do backend no meio da gravação, leitura
concorrente). Grava num temporário ao lado e troca de uma vez."""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any


def replace_atomic(tmp: Path, path: Path) -> None:
    """`os.replace` com novas tentativas: no Windows a troca falha enquanto outra thread lê o destino."""
    for attempt in range(8):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 7:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.05 * (attempt + 1))


def temp_beside(path: Path) -> Path:
    return path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")


def write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_beside(path)
    try:
        tmp.write_text(text, encoding="utf-8")
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    replace_atomic(tmp, path)


def write_json_atomic(path: Path, data: Any, indent: int | None = None) -> None:
    write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=indent))
