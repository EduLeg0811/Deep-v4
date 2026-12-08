"""O protocolo das etapas depois da canônica (app/etapa.py) e a catraca dos `getattr`/`hasattr` sobre a pesquisa.

A pesquisa (`ResearchRun`) cumpre o protocolo, e `etapa_falsa` monta só ele para os testes das etapas. Um
`getattr(self, "x")` ou `hasattr(run, "x")` no app diz que a interface não é conhecida: a catraca só baixa.
"""
from __future__ import annotations

import ast
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.etapa import EtapaRun
from app.handoff import Handoffs
from app.rerank import Warnings

APP = Path(__file__).resolve().parents[1] / "app"
MIXINS = ("research.py", "run_context.py", "run_lexical.py", "run_side.py", "run_concept.py", "run_focus.py",
          "run_multi.py", "run_neology.py")

TETO = 19  # 08/12/2026: getattr/hasattr(self|run, "…") no app


def etapa_falsa(**kw: Any) -> SimpleNamespace:
    """Uma pesquisa com só o que `EtapaRun` declara; `kw` troca o que o teste precisa."""
    base: dict[str, Any] = {
        "term": "termo", "st": {}, "r": {}, "warnings": Warnings(), "bank": None, "parts": None, "pool": None,
        "handoffs": Handoffs(), "job": SimpleNamespace(), "feed_lock": threading.Lock(), "blocos_futures": [],
        "tab": lambda _name: {}, "sense_text": lambda: "sentido",
    }
    return SimpleNamespace(**{**base, **kw})


def _membros() -> set[str]:
    return set(EtapaRun.__annotations__) | {n for n, v in vars(EtapaRun).items() if callable(v) and not n.startswith("_")}


def _gravados_na_pesquisa() -> set[str]:
    """Os `self.x = …` da pesquisa e dos mixins e os nomes de classe (descritores, métodos)."""
    out: set[str] = set()
    for nome in MIXINS:
        for n in ast.walk(ast.parse((APP / nome).read_text(encoding="utf-8"))):
            if isinstance(n, ast.ClassDef):
                out |= {x.name for x in n.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))}
                out |= {t.id for x in n.body if isinstance(x, ast.Assign) for t in x.targets if isinstance(t, ast.Name)}
            elif (isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name)
                  and n.value.id == "self"):
                out.add(n.attr)
    return out


def test_a_pesquisa_cumpre_o_protocolo_das_etapas():
    faltam = _membros() - _gravados_na_pesquisa()
    assert not faltam, f"EtapaRun pede o que a pesquisa não tem: {sorted(faltam)}"


def test_a_etapa_falsa_tem_o_protocolo_inteiro():
    assert _membros() <= set(vars(etapa_falsa()))


def _sondas() -> list[str]:
    out = []
    for f in sorted(APP.rglob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("getattr", "hasattr")
                    and len(n.args) >= 2 and isinstance(n.args[0], ast.Name) and n.args[0].id in ("self", "run")
                    and isinstance(n.args[1], ast.Constant)):
                out.append(f"{f.relative_to(APP)}:{n.lineno} {n.func.id}({n.args[0].id}, {n.args[1].value!r})")
    return out


def test_os_getattr_sobre_a_pesquisa_so_diminuem():
    sondas = _sondas()
    assert len(sondas) <= TETO, f"{len(sondas)} getattr/hasattr sobre a pesquisa (teto {TETO}):\n" + "\n".join(sondas)
    assert len(sondas) == TETO, f"{len(sondas)} getattr/hasattr sobre a pesquisa: baixe TETO para {len(sondas)}"
