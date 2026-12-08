"""O que as rotas da API (main.py e routes_*.py) compartilham."""
from __future__ import annotations

from typing import Annotated

from fastapi import Path

from .research_store import JOB_ID_PATTERN

JobId = Annotated[str, Path(pattern=JOB_ID_PATTERN)]  # o id de uma pesquisa no caminho da rota
