"""A ponte da Terminologia (1.4.161): quando o termo é neologismo ou sigla da Conscienciologia, não está nos
dicionários gerais e os cards linguísticos (Definição lexicográfica, Sinonímia, Tradução…) vinham vazios.

1. Uma chamada barata à IA lê o termo e o sentido dele no corpus e diz a natureza (palavra comum, neologismo, sigla,
   locução comum ou técnica), a forma por extenso da sigla e a PONTE: a palavra ou expressão do português comum que
   resume a ideia («proéxis» → «missão de vida»).
2. Cada card linguístico recebe a instrução que lhe cabe: a Sinonímia e a Tradução trabalham sobre a ponte; a
   Definição lexicográfica diz que o termo não é dicionarizado e dá as acepções pela ponte; a Etimologia e os Cognatos
   ficam no próprio termo (na sigla, na forma por extenso), porque a origem de «missão» não é a de «proéxis».
3. O card guarda a ponte, e a interface avisa: «lido como «missão de vida»».

Palavra comum (ou locução de palavras comuns): sem ponte, os cards seguem como antes.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from . import mainserver as ms
from .config import role_model
from .textutil import norm

log = logging.getLogger("deepresearch.bridge")

CARDS = ("definicao_lexicografica", "sinonimia", "traducao", "etimologia", "cognatos")
NATURES = ("comum", "neologismo", "sigla", "locucao_comum", "locucao_tecnica")
NEEDS = ("neologismo", "sigla", "locucao_tecnica")
ONTOLOGIAS = ("ser", "processo", "qualidade", "fenomeno")
SENSE_CHARS = 1500

SYSTEM = """Você é terminólogo da Conscienciologia e lexicógrafo da língua portuguesa.

Dado um TERMO e o sentido dele no corpus da Conscienciologia, diga:
- «natureza»: «comum» (palavra dicionarizada da língua geral, mesmo com acepção técnica no corpus, ex.: «cadeira», «gratidão»); «neologismo» (palavra criada no corpus, fora dos dicionários gerais, ex.: «proéxis», «tenepes», «conscin»); «sigla» (ex.: «CCCI», «EV»); «locucao_comum» (expressão de palavras comuns com sentido composto pelo das palavras, ex.: «cadeira elétrica»); «locucao_tecnica» (expressão cunhada no corpus, cujo sentido os dicionários não dão, ex.: «técnica das 3 cadeiras», «estado vibracional»);
- «ontologia»: categoria ontológica do conceito no paradigma consciencial: «ser» (consciência ou veículo/órgão dela), «processo» (ação, prática, técnica, especialidade), «qualidade» (traço, atributo, condição íntima) ou «fenomeno» (parafato, vivência parapsíquica);
- «expansao»: na sigla, a forma por extenso como o corpus a usa; senão, vazio;
- «ponte»: a palavra ou expressão curta do PORTUGUÊS COMUM (de dicionário, fora do jargão da Conscienciologia) que melhor resume a ideia do termo segundo o sentido dado (ex.: «proéxis» → «missão de vida»; «tenepes» → «assistência energética diária»; «conscin» → «pessoa viva»); 1 a 4 palavras, sem aspas; na natureza comum ou locucao_comum, vazio;
- «neossinonimo»: quando o termo for uma palavra da língua geral (natureza «comum» ou «locucao_comum»), o neologismo técnico ou locução neológica correspondente consagrada no corpus da Conscienciologia, se houver (ex.: «morte» → «dessoma»; «reencarnação» → «ressoma»; «alma» → «conscin / consciex»; «aura» → «holopensene / penosfera»; «mente» → «mentalsoma»; «projeção astral» → «projeção consciencial»); se o próprio termo já for neologismo técnico ou não houver neologismo correspondente consagrado no corpus, deixe vazio;
- «sentido»: o sentido do termo no corpus, numa frase curta (até 25 palavras), em português comum.

Não invente: apoie-se no sentido dado; sem base para a ponte ou neossinônimo, deixe-os vazios."""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["natureza", "ontologia", "expansao", "ponte", "neossinonimo", "sentido"],
    "properties": {"natureza": {"type": "string", "enum": list(NATURES)},
                   "ontologia": {"type": "string", "enum": list(ONTOLOGIAS)},
                   "expansao": {"type": "string"},
                   "ponte": {"type": "string"},
                   "neossinonimo": {"type": "string"},
                   "sentido": {"type": "string"}},
}


def find(term: str, sense: str, st: dict[str, Any], trace: list[dict[str, Any]] | None = None,
         cache: Any = "use") -> dict[str, str] | None:
    """A ponte do termo: {nature, expansion, bridge, sense}, ou None (palavra comum, sem base, ou a IA falhou)."""
    if not term.strip():
        return None
    user = f"TERMO: {term}\n\nSENTIDO NO CORPUS:\n{(sense or '(não informado: só a forma do termo)').strip()[:SENSE_CHARS]}"
    model, effort = role_model(st, "ponte")
    try:
        raw = ms.llm(SYSTEM, user, model=model, effort=effort, verbosity="low",
                     trace=trace, response_schema=SCHEMA, cache=cache)
        data = json.loads(raw)
    except Exception:  # noqa: BLE001  (sem a ponte, os cards seguem só com o termo)
        log.warning("Ponte da Terminologia indisponível para %r", term, exc_info=True)
        return None
    return parse(data)


def parse(data: dict[str, Any]) -> dict[str, str] | None:
    nature = str(data.get("natureza") or "")
    if nature not in NATURES:
        return None
    bridge = str(data.get("ponte") or "").strip().strip("«»\"'").strip()
    expansion = str(data.get("expansao") or "").strip()
    ontologia = str(data.get("ontologia") or "").strip()
    neossinonimo = str(data.get("neossinonimo") or "").strip().strip("«»\"'").strip()
    if nature not in NEEDS:
        if not neossinonimo or nature not in ("comum", "locucao_comum"):
            return None
    elif not (bridge or expansion):
        return None
    res: dict[str, str] = {"nature": nature, "expansion": expansion if nature == "sigla" else "",
                           "bridge": bridge, "sense": str(data.get("sentido") or "").strip()}
    if neossinonimo and nature in ("comum", "locucao_comum"):
        res["neossinonimo"] = neossinonimo
    if ontologia in ONTOLOGIAS:
        res["ontologia"] = ontologia
    return res


ABBREV_SKIP = {"a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "em", "na", "no", "nas", "nos"}


def abbreviates(term: str, form: str) -> bool:
    """O termo é a abreviação da forma: o começo de cada palavra dela, em ordem («recin» ← «REClagem
    INtraconsciencial»; «tenepes» ← «TEarefa NEnergética PESsoal»; «proéxis» ← «PROgramação EXIStencial»). Sem IA:
    o Thesaurus traz a forma por extenso entre as do termo (1.4.209)."""
    t = "".join(ch for ch in norm(term) if ch.isalnum())
    words = [w for w in "".join(ch if ch.isalnum() else " " for ch in norm(form)).split() if w not in ABBREV_SKIP]
    if len(words) < 2 or len(t) < len(words) or t == "".join(words):
        return False

    def match(i: int, j: int) -> bool:
        if j == len(words):
            return i == len(t)
        w = words[j]
        return any(t[i:i + k] == w[:k] and match(i + k, j + 1) for k in range(min(len(w), len(t) - i), 0, -1))

    return match(0, 0)


def expansion_of(term: str, forms: list[str]) -> str:
    """A forma por extenso do termo entre as formas do Thesaurus (a primeira que ele abrevia), ou vazio."""
    return next((f for f in forms if abbreviates(term, f)), "")


def with_expansion(b: dict[str, str] | None, term: str, forms: list[str]) -> dict[str, str] | None:
    """A ponte com a forma por extenso do Thesaurus (ou da própria ponte/glosa) quando a IA não a deu:
    a etimologia e os cognatos passam a ler a forma por extenso."""
    if b and b.get("expansion"):
        return b
    cands = [*(forms or ())]
    if b and b.get("bridge"):
        cands.append(b["bridge"])
    full = expansion_of(term, cands)
    if not full:
        return b
    base = dict(b) if b else {"nature": "neologismo", "bridge": full, "sense": ""}
    if not base.get("bridge"):
        base["bridge"] = full
    return {**base, "expansion": full}


NATURE_PT = {"neologismo": "neologismo da Conscienciologia", "sigla": "sigla da Conscienciologia",
             "locucao_tecnica": "locução técnica da Conscienciologia"}


def line(key: str, b: dict[str, str] | None, term: str) -> str:
    """O que o card linguístico `key` recebe além do termo (vazio: o card segue só com o termo)."""
    if not b or key not in CARDS or b.get("nature") not in NATURE_PT:
        return ""
    of = "sigla" if b["nature"] == "sigla" else "abreviação"
    what = NATURE_PT[b["nature"]] + (f", {of} de «{b['expansion']}»" if b["expansion"] else "")
    head = (f"ATENÇÃO: «{term}» é {what}; não está nos dicionários gerais."
            + (f" Sentido no corpus: {b['sense']}" if b["sense"] else ""))
    ponte = b["bridge"]
    if key == "definicao_lexicografica":
        tail = ("Diga isso na classe gramatical e dê as acepções do termo pelo que ele significa, "
                + (f"apoiado no equivalente da língua comum, «{ponte}»." if ponte else "pela forma por extenso."))
    elif key in ("sinonimia", "traducao"):
        if not ponte:
            return ""
        verb = "Liste os sinônimos" if key == "sinonimia" else "Traduza"
        tail = (f"{verb} do equivalente na língua comum, «{ponte}», que resume a ideia do termo (o termo mesmo não tem "
                f"{'sinônimos consagrados' if key == 'sinonimia' else 'tradução consagrada'}).")
    elif b["expansion"]:  # etimologia e cognatos: na sigla, a forma por extenso
        tail = (f"Analise a formação da forma por extenso, «{b['expansion']}», e diga que «{term}» é a {of} dela."
                if key == "etimologia" else f"Liste os cognatos da palavra principal da forma por extenso, «{b['expansion']}».")
    else:
        return ""  # neologismo: a etimologia e os cognatos são do próprio termo
    return f"{head}\n{tail}"


def shown(key: str, b: dict[str, str] | None) -> dict[str, str] | None:
    """A ponte que a interface mostra no card (o que ele leu no lugar do termo), ou None."""
    if not b or key not in CARDS:
        return None
    if key in ("sinonimia", "traducao", "definicao_lexicografica") and b["bridge"]:
        return {"read": b["bridge"], "nature": b["nature"], "kind": "bridge"}
    if key in ("etimologia", "cognatos") and b["expansion"]:
        return {"read": b["expansion"], "nature": b["nature"], "kind": "expansion"}
    return None
