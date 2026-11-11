"""A acepção do termo na porteira (1.4.211): quando o corpus usa o termo em mais de um sentido («consciência»: o ser
— a conscin, a consciex — e a lucidez, o estado de estar consciente), a IA lista as acepções e propõe a que a
pesquisa estuda; a pessoa confirma na porteira. A acepção escolhida vai ao sentido que todos os cards leem e ao
objetivo da revisão do Orquestrador; a nota da base canônica não muda (a base e o cache da Decisions continuam os
mesmos)."""
from __future__ import annotations

import json
import logging
from typing import Any

from . import mainserver as ms
from .config import role_model
from .prompts import _obj

log = logging.getLogger("deepresearch.acepcao")

MAX = 4

SYSTEM = """Você é terminólogo da Conscienciologia. Recebe um TERMO e trechos do corpus em que ele aparece.

Diga se o corpus usa o termo em MAIS DE UM sentido técnico distinto, de modo que estudar um ou outro daria
pesquisas diferentes («consciência»: o ser, a conscin ou consciex, × a lucidez, o estado de estar consciente).
Variações de ênfase, aspectos, locuções especificadas («termo de X») ou aplicações do mesmo conceito/processo a
objetos diferentes NÃO são acepções distintas: nesses casos, devolva «acepcoes» vazia.

- «acepcoes»: vazia se o termo tem um sentido só no corpus; senão, 2 a 4, cada uma com «rotulo» (1 a 3 palavras,
  minúsculas: «o ser», «a lucidez») e «descricao» (uma frase curta, em português comum, que um leitor use para saber
  de qual se trata).
- «estudada»: o índice (a partir de 0) da acepção principal no corpus, a que uma pesquisa sobre o termo, sem outra
  indicação, deve estudar.
Apoie-se nos trechos e no uso do termo na Conscienciologia; não invente acepções que o corpus não usa."""

SCHEMA = _obj({"acepcoes": {"type": "array", "items": _obj({"rotulo": {"type": "string"},
                                                            "descricao": {"type": "string"}})},
               "estudada": {"type": "integer"}})


SAMPLE_PER_SOURCE, SAMPLE_POOL, SAMPLE_MIN_CHARS, SAMPLE_CHARS = 10, 80, 160, 420


def sample(term: str, sources: list[str]) -> list[str]:
    """Parágrafos variados com o termo: de cada obra, espalhados pela ordem do BM25 e com algum corpo (o topo do BM25
    são frases curtas e densas no termo, quase sempre num sentido só)."""
    from .textutil import plain

    out: list[str] = []
    for sid in sources:
        try:
            rows = ms.occurrences(term, sid, SAMPLE_POOL, "bm25").get("results") or []
        except Exception:  # noqa: BLE001 — a obra fora do ar não impede a leitura das outras
            log.warning("Trechos de %r em %s indisponíveis para as acepções", term, sid, exc_info=True)
            continue
        texts = [t for r in rows if len(t := plain(r.get("text") or "")) >= SAMPLE_MIN_CHARS]
        step = max(1, len(texts) // SAMPLE_PER_SOURCE)
        out += [t[:SAMPLE_CHARS] for t in texts[::step][:SAMPLE_PER_SOURCE]]
    return out


def propose(term: str, excerpts: list[str], st: dict[str, Any] | None = None, cache: Any = "use") -> dict[str, Any] | None:
    """{lista: [{rotulo, descricao}], estudada}, ou None (um sentido só, sem trechos, ou a IA falhou)."""
    if not term.strip() or not excerpts:
        return None
    user = f"TERMO: {term}\n\nTRECHOS DO CORPUS:\n" + "\n".join(f"- {x}" for x in excerpts)
    model, effort = role_model(st or {}, "raro")
    try:
        data = json.loads(ms.llm(SYSTEM, user, model=model, effort=effort, verbosity="low", rag=False,
                                 max_output_tokens=500, response_schema=SCHEMA, cache=cache))
    except Exception:  # noqa: BLE001 — sem a acepção, a pesquisa segue como antes
        log.warning("Acepções de %r indisponíveis", term, exc_info=True)
        return None
    return clean(data)


def clean(data: dict[str, Any]) -> dict[str, Any] | None:
    items = [{"rotulo": r, "descricao": d} for x in data.get("acepcoes") or []
             if (r := str(x.get("rotulo") or "").strip()[:40]) and (d := str(x.get("descricao") or "").strip()[:240])][:MAX]
    if len(items) < 2:
        return None
    k = data.get("estudada")
    return {"lista": items, "estudada": k if isinstance(k, int) and 0 <= k < len(items) else 0}


def line(st: dict[str, Any]) -> str:
    """O que os cards leem da acepção escolhida na porteira (vazio sem ela)."""
    chosen = str(st.get("acepcao") or "").strip()
    if not chosen:
        return ""
    others = [str(x).strip() for x in st.get("acepcaoOutras") or [] if str(x).strip()]
    return (f"\n\nACEPÇÃO ESTUDADA (confirmada na porteira): {chosen}."
            + (f" Não trate das outras acepções do termo ({'; '.join(others)}): o trecho que fala delas não sustenta "
               "item deste card." if others else ""))
