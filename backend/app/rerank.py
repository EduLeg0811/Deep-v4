"""Notas e filtros por IA com a OpenAI Decisions API (via MainServer): perguntas fechadas,
~1 s por lote, sem tokens de saída. Tudo aqui é refinamento: se a API falhar, cada função
devolve None/vazio e quem chama mantém a ordem e a lista originais.

- `rate_passages` — nota 0–1 para trechos, segundo uma pergunta (ex.: "define ou explica o
  conceito?"); usada para escolher os N trechos léxicos por obra e filtrar a busca semântica.
- `relevant_terms` — probabilidade de cada candidato ser termo técnico relevante para o termo
  pesquisado; usada para limpar ruído do grafo e dos Termos Associados.
"""
from __future__ import annotations

import logging
import re
import threading
import unicodedata
from typing import Any, Callable

from . import mainserver as ms
from .textutil import plain

log = logging.getLogger("deepresearch.rerank")

Warn = Callable[[str], None]


def _no_warn(_msg: str) -> None:
    pass


class Warnings:
    """Avisos de uma pesquisa ou grafo: etapas que seguiram sem um refinamento da IA (falha da
    Decisions API ou do LLM). Thread-safe e sem repetição; `add` serve de `warn` para as funções."""

    def __init__(self) -> None:
        self._items: list[str] = []
        self._lock = threading.Lock()

    def add(self, msg: str) -> None:
        with self._lock:
            if msg not in self._items:
                self._items.append(msg)

    def list(self) -> list[str]:
        with self._lock:
            return list(self._items)

# Avisos (texto para o usuário) quando um refinamento da IA não pôde ser aplicado
NOISE_FILTER_OFF = "Grafo: filtro de ruído indisponível — pode haver palavras genéricas entre os termos."

PASSAGE_CHARS = 1500
TERM_MIN = 0.35  # abaixo disso o candidato é ruído (palavra comum, genérica ou fora do tema)

LEVELS = [
    {"label": "1", "description": "só menciona o termo, de passagem"},
    {"label": "2", "description": "usa o termo sem explicá-lo"},
    {"label": "3", "description": "acrescenta algum traço do conceito"},
    {"label": "4", "description": "explica aspectos importantes do conceito"},
    {"label": "5", "description": "define ou explica o conceito com clareza"},
]
# funil da base canônica: quanto o trecho ACRESCENTA sobre o conceito, em qualquer aspecto (a base serve à definição,
# mas também às características, taxologia/escalas, critérios, técnicas, holossoma, relações, contextos, fenômenos e contrastes)
CONTRIB_LEVELS = [
    {"label": "1", "description": "só menciona o termo de passagem, em referência bibliográfica ou em tópico solto sem conteúdo conceitual"},
    {"label": "2", "description": "usa a palavra no sentido comum ou de passagem, sem traço, tipo, escala, critério, caso nem efeito do conceito"},
    {"label": "3", "description": "traz uma informação relevante sobre o conceito: um traço, tipo ou modalidade, grau em uma escala, critério, técnica, "
                                  "relação, contexto, repercussão holossomática, exemplo, efeito, profilaxia ou contraste; "
                                  "também quando aplica o conceito a um caso ou objeto («o duplismo é a depuração das relações do passado»: "
                                  "diz a que ele se aplica) ou diz o que ele produz"},
    {"label": "4", "description": "traz várias informações sobre o conceito (ex.: enumera modalidades ou categorias, detalha uma escala ou tipologia, "
                                  "critérios, técnicas ou múltiplas relações), ou uma explicação importante"},
    {"label": "5", "description": "define, classifica sistematicamente ou explica o conceito com clareza"},
]
def sense_input(term: str, sense: str = "", parts: list[str] | tuple[str, ...] = ()) -> str:
    """Texto comum a todas as perguntas de uma pesquisa (igual entre lotes → cache de prompt). As linhas «Fonte: …»
    do glossário saem (só gastavam o limite). Com vários conceitos (`parts`), cada um tem a sua parte do limite:
    antes, as definições do primeiro o ocupavam e as do segundo eram cortadas inteiras. Cada conceito tem o limite
    inteiro (SENSE_CHARS): dividido, 750 caracteres cortavam a Definologia de cada um no meio."""
    head = f"Pesquisa terminológica no corpus da Conscienciologia, considerando todos os autores. Termo pesquisado: «{term}»."
    sense = _SOURCE_LINE.sub("", sense or "")
    blocks = concept_blocks(sense, parts)
    if blocks:
        text = " ".join(f"{p}: {_cut(plain(b), SENSE_CHARS)}" for p, b in blocks)
    else:
        text = _cut(plain(sense), SENSE_CHARS)
    return head + (f"\nSentido técnico de referência: {text}" if text.strip() else "")


_SOURCE_LINE = re.compile(r"^[ \t]*Fonte:.*(?:\n|$)", re.M)  # «Fonte: [T1] autor · obra · …»


def concept_blocks(sense: str, parts: list[str] | tuple[str, ...]) -> list[tuple[str, str]]:
    """O sentido de vários conceitos («Conceito: …», um bloco por conceito) em blocos; vazio se não tiver
    o bloco de pelo menos dois deles."""
    if len(parts) < 2:
        return []
    starts = sorted((m.start(), m.end(), p) for p in parts
                    if (m := re.search(rf"(?:^|\n){re.escape(p)}:[ \t]*", sense, re.I)))
    if len(starts) < 2:
        return []
    return [(p, sense[end:starts[i + 1][0] if i + 1 < len(starts) else len(sense)])
            for i, (_, end, p) in enumerate(starts)]


SENSE_CHARS = 1500  # a definologia inteira cabe quase sempre (antes, 700 cortava no meio)


def _cut(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " […]"


_INPUT_TERM = re.compile(r"Termo pesquisado:\s*«([^»]+)»")


def input_term(input_text: str) -> str:
    """Extrai o termo pesquisado do preâmbulo padrão (`sense_input`) para centrar excertos longos."""
    m = _INPUT_TERM.search(input_text or "")
    return m.group(1).strip() if m else ""


def _fold_chars(text: str) -> str:
    """Normaliza acentos mantendo exatamente o mesmo número de caracteres de `text` (índice 1:1)."""
    return "".join(
        next((c for c in unicodedata.normalize("NFD", ch) if unicodedata.category(c) != "Mn"), ch).lower()
        for ch in text
    )


def _best_window_start(folded: str, words: list[str], head_len: int, body_budget: int, limit: int) -> int | None:
    """Quando a busca exata falha numa afirmação longa, escolhe a janela que cobre mais palavras substantivas."""
    opening = folded[:limit]
    best_score = sum(len(w) for w in words if w in opening)
    best_start: int | None = None
    step = 120
    for start in range(head_len, max(head_len + 1, len(folded) - body_budget // 2), step):
        end = min(len(folded), start + body_budget)
        window = folded[:head_len] + " " + folded[start:end]
        score = sum(len(w) for w in words if w in window)
        if score > best_score:
            best_score = score
            best_start = start
    return best_start


def passage_excerpt(text: str, term: str = "", *, limit: int = PASSAGE_CHARS) -> str:
    """Recorte para a Decisions API: preserva até `limit`; se passar disso e o termo ou a maior parte da afirmação
    estiver adiante, mantém o cabeçalho inicial (ex.: Taxologia., Escala…) + janela centrada na evidência."""
    t = plain(text).replace(" | ", " / ").strip()
    if len(t) <= limit:
        return t
    q = _fold_chars((term or "").strip())
    head_budget = 460
    head = t[:head_budget].rsplit(" ", 1)[0] or t[:head_budget]
    body_budget = max(400, limit - len(head) - 10)
    start: int | None = None
    if q:
        hay = _fold_chars(t)
        idx = hay.find(q)
        if idx >= 0:
            if idx + len(q) > limit - 120:
                start = max(len(head), idx - body_budget // 3)
        else:
            words = sorted({w for w in re.findall(r"\w+", q) if len(w) >= 4}, key=len, reverse=True)
            if len(words) >= 2:
                start = _best_window_start(hay, words, len(head), body_budget, limit)
            elif len(words) == 1:
                p = hay.find(words[0])
                if p >= 0 and p + len(words[0]) > limit - 120:
                    start = max(len(head), p - body_budget // 3)
    if start is not None:
        end = min(len(t), start + body_budget)
        if end == len(t):
            start = max(len(head), len(t) - body_budget)
        mid = t[start:end]
        if start > len(head) and " " in mid:
            mid = mid.split(" ", 1)[1]
        if end < len(t) and " " in mid:
            mid = mid.rsplit(" ", 1)[0]
        return f"{head} […] {mid}" + (" […]" if end < len(t) else "")
    return t[:limit].rsplit(" ", 1)[0] + " […]"


@ms.decision_stage("busca.relevancia")
def rate_passages(input_text: str, question: str, texts: list[str], *,
                  levels: list[dict[str, str]] | None = None, term: str = "") -> list[float | None] | None:
    """Nota 0–1 (valor esperado da escala) para cada trecho; None no item recusado,
    None no todo se a API falhar."""
    if not texts:
        return []
    lv = levels or LEVELS
    anchor = term or input_term(input_text)
    questions = [{"type": "score", "name": f"s{i}", "levels": lv,
                  "instructions": f"{question}\nTrecho: «{passage_excerpt(t, anchor)}»"} for i, t in enumerate(texts)]
    try:
        answers = ms.decide(input_text, questions)
    except Exception:  # noqa: BLE001
        log.warning("Notas de trechos indisponíveis; mantida a ordem original.", exc_info=True)
        return None
    top = len(lv) - 1
    return [round(float(a["score"]) / top, 3) if isinstance(a.get("score"), (int, float)) else None
            for a in answers]


@ms.decision_stage("termo.relevancia")
def relevant_terms(term: str, candidates: list[dict[str, Any]] | list[str], *,
                   sense: str = "") -> dict[str, float] | None:
    """{candidato: probabilidade de ser termo técnico relevante para `term`}. Candidatos podem vir
    como dicts com "term" e "snippet" (contexto do corpus). None se a API falhar."""
    items = [c if isinstance(c, dict) else {"term": c} for c in candidates]
    items = [c for c in items if c.get("term")]
    if not items:
        return {}
    questions = []
    for i, c in enumerate(items):
        ctx = f" Contexto no corpus: «{plain(c['snippet'])[:220]}»" if c.get("snippet") else ""
        questions.append({
            "type": "predicate",
            "name": f"r{i}",
            "instructions": (
                f"«{c['term']}» é um termo ou expressão TÉCNICA, de sentido próprio, conceitualmente ligada a "
                f"«{term}» na Conscienciologia? FALSO para palavra comum ou genérica (ex.: rotinas, líder, maior "
                "mal, causa-efeito), expressão do dia a dia, adjetivo ou fragmento solto, nome próprio sem valor "
                "conceitual, palavra que é só parte do título de uma obra (ex.: Manual, Tratado, Dicionário), ou "
                "termo tão amplo que caberia em qualquer tema (ex.: consciência, extrafísico)." + ctx
            ),
        })
    try:
        answers = ms.decide(sense_input(term, sense), questions)
    except Exception:  # noqa: BLE001
        log.warning("Filtro de relevância indisponível; candidatos mantidos.", exc_info=True)
        return None
    out = {}
    for c, a in zip(items, answers):
        p = a.get("probability")
        out[c["term"]] = float(p) if isinstance(p, (int, float)) else 0.0  # recusa conta como não relevante
    return out


COMMON_VETO = 0.5  # acima disso, palavra comum (os termos da Conscienciologia ficam perto de 0)
COMMON_Q = ("No vocabulário da Conscienciologia, «{t}» é só uma palavra ou expressão COMUM da língua portuguesa, de uso "
            "geral em qualquer assunto (como efeito, assim, meio, técnica, maior, questão), e NÃO um termo técnico, "
            "neologismo, sigla, especialidade ou conceito com sentido próprio na Conscienciologia?")
COMMON_INPUT = ("Vocabulário do corpus da Conscienciologia (obras de Waldo Vieira e demais autores): separar as palavras "
                "comuns da língua dos termos próprios da Conscienciologia.")
_common_seen: dict[str, bool] = {}  # a resposta não depende da pesquisa: cada palavra é perguntada uma vez só
_common_lock = threading.Lock()


def common_words(words: list[str]) -> set[str] | None:
    """As palavras comuns da língua entre `words` (efeito, assim, meio, êxito), pela pergunta pelo defeito: o filtro
    de termos técnicos (`relevant_terms`) e o de conceitos (`concept_terms`) também reprovavam termos legítimos
    (Policarma, Tacon, Acoplamento Áurico). None se a API falhar."""
    with _common_lock:
        ask = [w for w in dict.fromkeys(words) if w and w not in _common_seen]
    if ask:
        try:
            answers = ms.decide(COMMON_INPUT, [{"type": "predicate", "name": f"g{i}", "instructions": COMMON_Q.format(t=w)}
                                               for i, w in enumerate(ask)])
        except Exception:  # noqa: BLE001
            log.warning("Filtro de palavras comuns indisponível; termos mantidos.", exc_info=True)
            return None
        with _common_lock:
            for w, a in zip(ask, answers):
                p = a.get("probability")
                _common_seen[w] = isinstance(p, (int, float)) and p >= COMMON_VETO  # recusa: fica
    return {w for w in words if _common_seen.get(w)}


def concept_terms(term: str, candidates: list[dict[str, Any]], *, sense: str = "") -> dict[str, float] | None:
    """Como `relevant_terms`, para os conceitos do grafo: aceita ideia da língua comum que ajuda a entender o
    termo (dívida, perdão, reconciliação para «credores»), não só termo técnico. None se a API falhar."""
    items = [c for c in candidates if c.get("term")]
    if not items:
        return {}
    questions = []
    for i, c in enumerate(items):
        ctx = f" Contexto no corpus: «{plain(c['snippet'])[:220]}»" if c.get("snippet") else ""
        questions.append({
            "type": "predicate",
            "name": f"c{i}",
            "instructions": (
                f"No assunto de «{term}», «{c['term']}» é uma IDEIA ou CONCEITO com conteúdo próprio, técnico ou da "
                "língua comum (ex.: perdão, maturidade, amparador, ciclo multiexistencial, holopensene), que se liga a "
                f"«{term}» como tipo, parte, causa, efeito, meio, agente, atributo, contraponto ou tema vizinho? FALSO só "
                "para: verbo ou palavra de uso geral sem conteúdo próprio (ex.: falar, estudar, coisa, questão, maiores, "
                "começo, cara, grupo, equipe); nome de obra, seção, formato ou atividade de estudo (ex.: Pensatas, Léxico "
                "de Ortopensatas, Questionamentos, Especialidade, Enciclopédia); nome próprio ou palavra fora do assunto."
                + ctx
            ),
        })
    try:
        answers = ms.decide(sense_input(term, sense), questions)
    except Exception:  # noqa: BLE001
        log.warning("Filtro de conceitos indisponível.", exc_info=True)
        return None
    return {c["term"]: float(a["probability"]) if isinstance(a.get("probability"), (int, float)) else 0.0
            for c, a in zip(items, answers)}


def keep_relevant(term: str, candidates: list[dict[str, Any]], *, sense: str = "", limit: int | None = None,
                  key: str = "term", warn: Warn = _no_warn) -> list[dict[str, Any]]:
    """Remove o ruído dos primeiros `limit` candidatos (os demais seguem sem verificação)."""
    head = candidates[:limit] if limit else candidates
    probs = relevant_terms(term, [{"term": c[key], "snippet": c.get("snippet")} for c in head], sense=sense)
    if probs is None:
        warn(NOISE_FILTER_OFF)
        return candidates
    if not probs:
        return candidates
    dropped = [c[key] for c in head if probs.get(c[key], 1) < TERM_MIN]
    if dropped:
        log.info("Ruído removido (%s): %s", term, ", ".join(dropped))
    for c in head:
        c["relevance"] = round(probs.get(c[key], 1), 2)
    return [c for c in head if probs.get(c[key], 1) >= TERM_MIN] + candidates[len(head):]


def parallel(*calls):
    """Executa chamadas independentes (ex.: sinônimos e relevância) ao mesmo tempo."""
    with ms.ContextPool(max_workers=len(calls)) as ex:
        futures = [ex.submit(fn, *args) for fn, *args in calls]
        return [f.result() for f in futures]
