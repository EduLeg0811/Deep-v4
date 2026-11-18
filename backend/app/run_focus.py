"""O card «Foco da pesquisa» (área, contexto, pergunta): desde a 1.6.003, uma síntese sobre os blocos do conceito.

Não relê a base canônica: lê os itens dos blocos (já redigidos, conferidos e com as citações [T#]) e responde ao foco
e às perguntas da pesquisa, citando só os [T#] desses itens. Roda no fim, depois da conferência dos blocos.
"""
from __future__ import annotations

import json
from typing import Any

from . import bloco, cards as cards_mod
from . import mainserver as ms
from .catalogo import POR_ID
from .citations import verify
from .prompts import FOCO_SCHEMA, FOCO_SYSTEM, foco_markdown, foco_user, plan_focus, with_citations
from .run_common import FOCUS_KINDS, log
from .steps import _cache_mode, _checked, Cancelled, card_model

FOCO_ITENS_POR_BLOCO = 8  # itens de cada bloco que o Foco lê (os primeiros, na ordem do bloco)


def itens_dos_blocos(blocos: dict[str, Any]) -> tuple[str, set[str]]:
    """Os itens dos blocos do conceito em texto (um título por bloco) e os [T#] que o Foco pode citar."""
    parts: list[str] = []
    valid: set[str] = set()
    for bid, blk in (blocos or {}).items():
        its = [it for it in (blk.get("itens") or []) if str(it.get("texto") or "").strip()][:FOCO_ITENS_POR_BLOCO]
        if not its:
            continue
        nome = POR_ID[bid].nome if bid in POR_ID else (bloco.EXTRA.get(bid) or (bid,))[0]
        parts.append(f"## {nome}\n" + "\n".join(f"- {it.get('titulo') or ''}: {it['texto']}" for it in its))
        for it in its:
            valid |= set(it.get("citacoes") or []) | set(bloco._CITE.findall(str(it["texto"])))
    return "\n\n".join(parts), valid


class FocusSteps:
    """Etapas da `ResearchRun` (research.py); o estado é o dela."""

    @property
    def focus_on(self) -> bool:
        """O card «Foco da pesquisa»: num conceito só, com a leitura confirmada de área, contexto ou pergunta."""
        p = self.plan
        return bool(p and p.get("tipo") in FOCUS_KINDS and p.get("intencao") and self.multi_mode == "single")

    def focus_job(self) -> None:
        """O card «Foco da pesquisa» pelo executor dos cards (cards.py: tempo, estado e conferências)."""
        if not self.focus_on:
            return
        cards_mod.execute(self, "foco", self._focus_job, view=lambda _: self.r.get("focus"))

    def _focus_job(self) -> None:
        """r["focus"]: a resposta ao foco, numa chamada em JSON, a partir dos itens dos blocos. Sem blocos com itens
        (sem evidência, falha), o card diz isso."""
        job, st, r, bank, plan, term = self.job, self.st, self.r, self.bank, self.plan, self.term
        assert plan is not None
        out: dict[str, Any] = {"intencao": plan["intencao"], "recorte": plan.get("recorte") or "",
                               "perguntas": plan.get("perguntas") or [], "content": "", "note": "", "done": False}
        r["focus"] = out
        try:
            texto, valid = itens_dos_blocos((r.get("blocos") or {}).get(term) or {})
            out["reading"] = {"blocos": texto.count("## "), "citacoes": len(valid)}
            if not texto:
                out["note"] = ("Sem blocos da Compreensão para este conceito: o foco não foi redigido para não "
                               "inventar.")
                return
            model, effort = card_model("foco", st)
            raw = ms.llm(with_citations(FOCO_SYSTEM, True),
                         foco_user(term, self.sense_text(), plan_focus(plan, st.get("porteiraTyped") or ""), texto),
                         model=model, effort=effort, verbosity="medium", rag=False, trace=self.tagged("foco"),
                         hedge_after=60, response_schema=FOCO_SCHEMA, cache=_cache_mode(st))
            md, _, removed = verify(foco_markdown(json.loads(raw)), valid)
            if removed:
                out["citacoesRemovidas"] = removed
            out["content"] = _checked(md, bank)[0]
        except Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("Foco de %r falhou", term, exc_info=True)
            out["error"] = str(exc)[:300]
        finally:
            out["done"] = True
            job.touch_result()
