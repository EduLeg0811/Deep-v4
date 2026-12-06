"""Mapa de relações do Thesaurus nas seções que situam o conceito entre outros."""
from app.prompts_cards import MODULES
from app.thesaurus import service as th_service

from .test_pipeline_offline import FakeMS

EXPAND = {"available": True, "concepts": [{"term": "Proéxis", "known": True, "relations": {"related": [
    {"display": "Completismo", "together": 30, "lift": 9.1},
    {"display": "Intermissiologia", "together": 12, "lift": 5.0},
]}}]}


class RelMS(FakeMS):
    def __init__(self):
        super().__init__()
        self.users: dict[str, str] = {}

    def install(self, mp):
        super().install(mp)
        mp.setattr(th_service, "lookup", lambda *a, **k: {"available": True, "found": False})
        mp.setattr(th_service, "expand", lambda *a, **k: EXPAND)

    def llm(self, system, user, **k):
        for key, spec in MODULES.items():
            task = f"TAREFA: {str(spec['label']).upper()}"
            if (isinstance(spec.get("system"), str) and system.startswith(spec["system"][:60])) or user.startswith(task):
                self.users[key] = user
        if user.startswith("TAREFA: CONSTELAÇÃO ANALÓGICA"):
            self.users["analogias"] = user
        return super().llm(system, user, **k)


