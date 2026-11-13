"""Leitura do `thesaurus.json` gerado por `scripts/build_thesaurus.py`."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import KIND_ORDER, THESAURUS_PATH, WEAK_ORIGINS

_ORDER = {k: i for i, k in enumerate(KIND_ORDER)}


def sort_forms(forms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ordem de exibição: (tipo, -docs, forma)."""
    return sorted(forms, key=lambda f: (_ORDER.get(f["kind"], 99), -int(f.get("docs", 0)), f["form"]))


class Thesaurus:
    def __init__(self, terms: dict[str, dict[str, Any]] | None = None, meta: dict[str, Any] | None = None) -> None:
        self.terms = terms or {}
        self.meta = meta or {}
        self.max_words = max((k.count(" ") + 1 for k in self.terms), default=1)
        self.head_of = self._build_head_of()
        self.expanded_of = self._build_expanded_of()

    @classmethod
    def load(cls, path: Path | str = THESAURUS_PATH) -> "Thesaurus":
        p = Path(path)
        if not p.exists():
            return cls()
        data = json.loads(p.read_text(encoding="utf-8"))
        return cls(data.get("terms") or {}, data.get("meta") or {})

    def get(self, norm: str) -> dict[str, Any] | None:
        return self.terms.get(norm)

    def __contains__(self, norm: str) -> bool:
        return norm in self.terms

    def __len__(self) -> int:
        return len(self.terms)

    def resolve(self, norm: str) -> str | None:
        """Cabeça do termo: ele mesmo, ou a cabeça de que é flexão (`amparadores` -> `amparador`)."""
        if norm in self.terms:
            return norm
        return self.head_of.get(norm)

    def resolve_expansion(self, norm: str) -> str | None:
        """Cabeça de que `norm` é a forma por extenso ou um alias (`programacao existencial` -> `proexis`)."""
        return self.expanded_of.get(norm)

    def is_field_term(self, norm: str) -> bool:
        entry = self.terms.get(norm)
        return bool(entry) and any(o not in WEAK_ORIGINS for o in entry.get("origins", []))

    def _build_head_of(self) -> dict[str, str]:
        best: dict[str, tuple[int, str]] = {}
        for head, entry in self.terms.items():
            for f in entry.get("forms", []):
                if f["kind"] != "variant" or f["form"] in self.terms or f.get("semantic") in ("derivado", "ruido"):
                    continue
                if f["form"] not in best or f.get("docs", 0) > best[f["form"]][0]:
                    best[f["form"]] = (f.get("docs", 0), head)
        return {form: head for form, (_, head) in best.items()}

    def _build_expanded_of(self) -> dict[str, str]:
        best: dict[str, tuple[int, str]] = {}
        for head, entry in self.terms.items():
            for f in entry.get("forms", []):
                if f["kind"] not in ("expansion", "alias") or f["form"] in self.terms:
                    continue
                if f["form"] not in best or f.get("docs", 0) > best[f["form"]][0]:
                    best[f["form"]] = (f.get("docs", 0), head)
        return {form: head for form, (_, head) in best.items()}
