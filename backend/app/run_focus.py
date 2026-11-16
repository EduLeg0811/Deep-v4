"""O card «Foco da pesquisa» (área, contexto, pergunta) e a aba Sistematização."""
from __future__ import annotations

import json
import re
import time
from typing import Any

from . import bases, cards as cards_mod, durations, funnel, orchestrator, sistematizacao
from . import mainserver as ms
from .config import role_model
from .prompts import FOCO_SCHEMA, FOCO_SYSTEM, foco_markdown, foco_user, plan_focus, with_citations
from .rerank import sense_input
from .run_common import FOCUS_K, FOCUS_KINDS, FOCUS_MIN, FOCUS_PER_SOURCE, FOCUS_POOL, FOCUS_Q, SIST_TYPICAL_MS, log
from .steps import _cache_mode, _checked, _entries_text, Cancelled, card_model
from .textutil import norm


def sist_view(sist: dict[str, Any] | None) -> dict[str, Any]:
    """A Sistematização como as conferências a leem: o texto das seções, as citações e o erro (se todas falharam)."""
    secs = (sist or {}).get("sections") or []
    text = "\n".join(str(x.get("items") or "") for x in secs if x.get("items"))
    cited = [c for x in secs for c in x.get("citations") or []]
    errs = [x.get("error") for x in secs if x.get("error")]
    return {"content": text, "citations": cited, "note": (sist or {}).get("note") or "",
            "error": (sist or {}).get("error") or (errs[0] if secs and len(errs) == len(secs) else None)}


class FocusSteps:
    """Etapas da `ResearchRun` (research.py); o estado é o dela."""

    # -- foco da pesquisa --------------------------------------------------------------
    @property
    def focus_on(self) -> bool:
        """O card «Foco da pesquisa»: num conceito só, com a leitura confirmada de área, contexto ou pergunta."""
        p = self.plan
        return bool(p and p.get("tipo") in FOCUS_KINDS and p.get("intencao") and self.multi_mode == "single")


    def focus_literal(self, terms: list[str], entries: list[funnel.Entry]) -> list[funnel.Entry]:
        """Os trechos da base canônica que trazem algum termo do foco: a frase inteira ou a palavra pelo começo (o
        radical), até FOCUS_PER_SOURCE por obra, na ordem da nota da IA."""
        if not terms:
            return []
        pats = [re.compile(r"(?<!\w)" + re.escape(norm(t)) + r"(?!\w)") if " " in t.strip()
                else re.compile(r"(?<!\w)" + re.escape(norm(t)[:max(5, len(norm(t)) - 2)]))
                for t in terms if norm(t)]
        from .clusters import item_text

        per: dict[str, int] = {}
        out: list[funnel.Entry] = []
        for e in funnel._order(entries):
            text = norm(item_text(e["item"]))
            if not any(p.search(text) for p in pats) or per.get(e["indexId"], 0) >= FOCUS_PER_SOURCE:
                continue
            per[e["indexId"]] = per.get(e["indexId"], 0) + 1
            out.append(e)
        return out


    def focus_job(self, term: str, sense: str, no_evidence: bool) -> None:
        """O card «Foco da pesquisa» pelo executor dos cards (cards.py: tempo, estado e conferências)."""
        cards_mod.execute(self, "foco", lambda: self._focus_job(term, sense, no_evidence),
                          view=lambda _: self.r.get("focus"))

    def _focus_job(self, term: str, sense: str, no_evidence: bool) -> None:
        """O card «Foco da pesquisa» (r["focus"]): a base temática dele sai da base canônica (1.4.197, ADR 0001): os
        trechos com os termos do foco, depois os demais (na ordem da nota), recebem nota pela intenção; os melhores
        respondem ao foco, numa chamada em JSON. Sem trechos do foco na canônica, o card diz isso."""
        job, st, r, bank, plan = self.job, self.st, self.r, self.bank, self.plan
        assert plan is not None
        out: dict[str, Any] = {"intencao": plan["intencao"], "recorte": plan.get("recorte") or "",
                               "perguntas": plan.get("perguntas") or [], "content": "", "note": "", "done": False}
        r["focus"] = out
        try:
            if no_evidence:
                out["note"] = "Sem evidência no corpus: o foco não foi redigido para não inventar."
                return
            canon = (self.handoffs.get(bases.CANONICA, term) or {}).get("entries") or []
            literal = self.focus_literal(plan.get("termos_foco") or [], canon)
            seen = {(e["indexId"], e["item"].get("row")) for e in literal}
            # cópias: a nota pelo foco não pode trocar a nota da base canônica, que os cards leem
            rest = [e for e in funnel._order(canon) if (e["indexId"], e["item"].get("row")) not in seen]
            pool = [{**e, "item": dict(e["item"])} for e in (literal + rest)[:FOCUS_POOL]]
            ratings = funnel.rate_and_tag(self.focused(sense_input(term, sense)),
                                          FOCUS_Q.format(term=term, intent=plan["intencao"]),
                                          [e["item"]["text"] for e in pool], aspects=False) if pool else []
            if ratings is None:
                self.warnings.add("Foco: notas da IA indisponíveis — o foco leu os primeiros trechos da base canônica.")
            funnel.apply([e["item"] for e in pool], ratings)
            good = [e for e in pool if ratings is None or funnel._rel(e) >= FOCUS_MIN]
            chosen = funnel.pick_top(good, FOCUS_K)
            out["reading"] = {"literal": len(literal), "candidates": len(pool), "chosen": len(chosen)}
            if not chosen:
                out["note"] = ("Nenhum trecho da base canônica trata do foco desta pesquisa. O conceito foi estudado "
                               "por inteiro nas outras abas; para estudar o foco, faça uma pesquisa com ele na consulta.")
                return
            ids: list[str] = []
            excerpts = _entries_text(chosen, bank, ids_out=ids)
            # as perguntas do Orquestrador: os trechos do foco que respondem a cada uma
            questions = list(self.tab("perguntas").get("lista") or [])
            qmap = (funnel.question_map(self.focused(sense_input(term, sense)), questions, chosen, ids) or []
                    if questions else [])
            if qmap:
                out["perguntas"] = questions
                out["perguntasTrechos"] = [{"pergunta": x["pergunta"], "ids": x["ids"]} for x in qmap]
            model, effort = card_model("foco", st)
            text = ms.llm(with_citations(FOCO_SYSTEM, True),
                          foco_user(term, sense, plan_focus({**plan, "perguntas": questions} if questions else plan,
                                                            st.get("porteiraTyped") or ""),
                                    excerpts, questions=funnel.questions_text(qmap)),
                          model=model, effort=effort, verbosity="medium", rag=False, trace=self.tagged("foco"),
                          hedge_after=60, response_schema=FOCO_SCHEMA, cache=_cache_mode(st))
            out["content"] = _checked(foco_markdown(json.loads(text)), bank)[0]
        except Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("Foco de %r falhou", term, exc_info=True)
            out["error"] = str(exc)[:300]
        finally:
            out["done"] = True
            job.touch_result()


    # -- sistematização --------------------------------------------------------------
    @property
    def sist_on(self) -> bool:
        return cards_mod.enabled("sistematizacao", self.st) and self.multi_mode != "relation"


    def sistema_job(self, term: str, sense: str, base: dict[str, Any], slot: dict[str, Any], no_evidence: bool) -> None:
        """A Sistematização pelo executor dos cards (cards.py: tempo, estado e conferências)."""
        cards_mod.execute(self, "sistematizacao", lambda: self._sistema_job(term, sense, base, slot, no_evidence),
                          part=term if self.parts else "", view=lambda _: sist_view(slot.get("sistematizacao")))

    def _sistema_job(self, term: str, sense: str, base: dict[str, Any], slot: dict[str, Any], no_evidence: bool) -> None:
        """A aba Sistematização de um conceito (sistematizacao.py), guardada em slot["sistematizacao"]."""
        job = self.job
        with self.feed_lock:
            if not any(s["id"] == "sistema" and s["status"] == "running" for s in job.steps):
                job.step("sistema", "running", "Distribuindo os trechos pelas seções e redigindo…")
                self.sist_key = "sistema:" + ":".join(role_model(self.st, "sistematizacao"))
                self.sist_t0 = time.perf_counter()
                job.estimate("sistema", 0.0, durations.typical(self.sist_key, SIST_TYPICAL_MS))
        if no_evidence:
            slot["sistematizacao"] = {"sections": [], "note": "Sem evidência no corpus: a sistematização não foi "
                                                              "redigida para não inventar.", "ms": 0}
            return
        if term == self.term:  # o objetivo da consulta (orquestrador) orienta as seções
            sense = "\n\n".join(x for x in (sense, orchestrator.objective_line(self.tab("compreensao").get("objetivo") or "")) if x)
        sense_obj = (slot.get("sense") or self.r.get("sense") or {})
        nat = sense_obj.get("natureza") or ""
        pol = sense_obj.get("polaridade") or ""
        if nat or pol:
            ont_hint = f"PERFIL ONTOLÓGICO DO CONCEITO: natureza={nat or 'geral'}, polaridade={pol or 'neutra'}."
            if pol == "nosografico":
                ont_hint += " Como o conceito é nosográfico/patológico, dê atenção especial à seção Terapeuticologia e Profilaxia (superação, autoterapia e antídotos) e Cosmoeticologia."
            elif nat == "processo":
                ont_hint += " Como o conceito é um processo/técnica, dê atenção especial à Paratecnologia, Criteriologia e Efeitologia."
            elif nat == "ser":
                ont_hint += " Como o conceito é um ser ou veículo consciencial, dê atenção especial à Holossomatologia e Caracterologia."
            sense = "\n\n".join(x for x in (sense, ont_hint) if x)
        try:
            slot["sistematizacao"] = sistematizacao.run(
                # 1.4.197 (ADR 0001): só a base canônica, sem os avaliados abaixo do corte; a Remissiologia também
                term, sense, base, [], self.st, self.tagged("sistema"), self.bank,
                _cache_mode(self.st), sense_input(term, sense),
                sources=[x for x in self.works() if x != "__none__"], found=list(base["entries"]))
            if err := slot["sistematizacao"].get("error"):
                self.warnings.add(f"Sistematização: {str(err)[:160]}")
            for sec in slot["sistematizacao"].get("sections") or []:
                if sec.get("error"):
                    self.warnings.add(f"Sistematização ({sec.get('label') or sec.get('key')}): falha na redação ({str(sec['error'])[:120]}).")
        except Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("Sistematização de %r falhou", term, exc_info=True)
            slot["sistematizacao"] = {"sections": [], "error": str(exc)[:300], "ms": 0}
            self.warnings.add(f"Sistematização: falha na execução ({str(exc)[:120]}).")
        job.touch_result()


    def sistema_step(self) -> None:
        """Fecha a etapa: quantas seções saíram (somando os conceitos) e as falhas."""
        slots = [self.r] if not self.parts else [p for p in self.r.get("parts") or []]
        res = [s.get("sistematizacao") or {} for s in slots]
        n = sum(len(x.get("sections") or []) for x in res)
        errors = [x["error"] for x in res if x.get("error")]
        if not errors and n and hasattr(self, "sist_t0"):
            durations.record(self.sist_key, 1000 * (time.perf_counter() - self.sist_t0))
        self.job.step("sistema", "error" if errors and not n else "done",
                      f"{n} seções" + (f" · {len(slots)} conceitos" if self.parts else "")
                      + (f" · falha: {errors[0][:120]}" if errors else ""))
