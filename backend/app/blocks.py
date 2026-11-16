"""Blocos ideativos: cada card que cita o corpus lê só a sua base temática (docs/BLOCOS_IDEATIVOS.md).

1. Triagem: a Decisions API faz a pergunta de cada bloco a todos os trechos da base canônica (uma rodada só,
   em lotes paralelos), com escala de 5 níveis própria do bloco; a nota de 0 a 10 é o valor esperado da escala.
2. Base temática: os trechos fixos (verbete, glossário) e os que passam no corte do bloco, do melhor ao pior, até o
   teto; abaixo do mínimo, completa com os melhores logo abaixo do corte (até FILL_DROP pontos a menos, nunca abaixo
   de FILL_FLOOR) e marca a base como fraca.

Sem a Decisions API, triage devolve None e os cards voltam a ler a base inteira com a dica por aspecto.
"""
from __future__ import annotations

import logging
import re
from collections import Counter
from typing import Any, Iterable

from . import mainserver as ms
from .clusters import item_text
from .rerank import _excerpt
from .textutil import norm

log = logging.getLogger("deepresearch.blocks")

Entry = dict[str, Any]

FILL_DROP = 2.0  # quanto abaixo do corte a base ainda completa o mínimo
FILL_FLOOR = 3.0  # nota abaixo da qual o trecho nunca entra numa base temática
ASPECT_FILTER_MIN_ENTRIES = 25  # bases maiores filtram triagem pelos aspectos já anotados em tag_aspects
BLOCK_ASPECT_MIN = 0.08  # probabilidade mínima de algum aspecto compatível para o trecho ir à triagem do bloco


def _levels(*descs: str) -> list[dict[str, str]]:
    return [{"label": str(i), "description": d} for i, d in enumerate(descs, start=1)]


# bloco → perguntas (vale a maior nota), escala, camadas do léxico que aceita (etapa 2: as camadas sempre ligadas;
# os trechos da Família e da Vizinhança só entram nos blocos que as aceitam), corte, mínimo e teto (sem os fixos)
# (a Sinonimologia não tem bloco: os nomes do conceito aparecem de passagem, em trechos que a pergunta por trecho
# não destaca, e a triagem deixava de fora os que os trazem; o card lê a base inteira e a lista é conferida depois)
BLOCKS: dict[str, dict[str, Any]] = {
    "desambiguacao": {
        "questions": ["Este trecho DISTINGUE «{term}» de outro termo ou noção com que se confunde (diz a diferença, o "
                      "que não é, ou compara os dois)?",
                      "Este trecho separa o sentido técnico de «{term}» no corpus do sentido comum da palavra?",
                      # 1.4.223: a Desambiguação absorveu as Distinções importantes do dossiê: as noções vizinhas
                      "Este trecho aproxima «{term}» de um conceito ou fenômeno vizinho (o veículo que o contém, a "
                      "faculdade que exerce, o fenômeno que produz, a condição em que aparece) e diz o que os separa?"],
        "levels": _levels("nenhum contraste", "menciona outro termo, sem comparar", "contraste implícito",
                          "diferença dita", "critério de distinção explícito"),
        "aspects": ("contrapontos", "relacoes", "definicao", "caracteristicas", "taxologia"),
        "layers": ("nucleo", "familia"), "cut": 5, "min": 3, "max": 40,
    },
    "especialidades": {
        "questions": ["Este trecho relaciona «{term}» a uma área do conhecimento, ciência, autor ou teoria de FORA da "
                      "Conscienciologia, ou o compara com a visão da ciência convencional?"],
        "levels": _levels("nenhuma", "menciona uma área de passagem", "aproxima o conceito de uma área",
                          "compara com uma área", "trata o conceito na área externa"),
        "aspects": ("contextos", "relacoes", "definicao"),
        "layers": ("nucleo",), "cut": 5, "min": 0, "max": 10,
    },
    "analogias_campos": {
        "questions": ["Este trecho situa «{term}» numa ESPECIALIDADE da Conscienciologia (neologismo em -logia, como "
                      "Mentalsomatologia ou Projeciologia) ou campo de pesquisa interno?"],
        "levels": _levels("nenhuma", "especialidade só citada, sem ligação", "ligação implícita", "ligação dita",
                          "o conceito é tratado como objeto da especialidade"),
        # diverse: vagas que vão primeiro a um trecho por especialidade citada (os que só falam da própria
        # especialidade do conceito tiravam nota alta e ocupavam todas as vagas, e as outras não chegavam ao card)
        "aspects": ("relacoes", "contextos", "definicao", "taxologia"),
        "layers": ("nucleo", "familia"), "cut": 5, "min": 3, "max": 12, "diverse": 8,
    },
    "analogias_parafatos": {
        "questions": ["Este trecho descreve um PARAFATO ou FENÔMENO que acompanha, desencadeia ou resulta de «{term}»: "
                      "parapsíquico, projetivo, energético ou perceptivo, ou uma vivência ou ocorrência extrafísica ou "
                      "multidimensional (atuação de amparador ou de consciex, projeção, visita extrafísica, assédio, "
                      "inspiração, sincronicidade)?"],
        "levels": _levels("nenhum", "fenômeno citado de passagem", "fenômeno ligado ao conceito", "fenômeno descrito",
                          "fenômeno descrito com a ligação ao conceito"),
        "aspects": ("fenomenos", "contextos"),
        "layers": ("nucleo", "familia"), "cut": 5, "min": 3, "max": 40,
    },
    "analogias_atributos": {
        # a pergunta pede a relação (pré-requisito ou efeito), não só um atributo citado ao lado do conceito: com a
        # pergunta ampla («predispõe ou decorre?»), quase toda a base passava, mesmo com corte 7,5
        "questions": ["Este trecho nomeia um TRAFOR, competência, postura ou atitude da consciência e diz que ele é "
                      "PRÉ-REQUISITO de «{term}» (predispõe, favorece, é condição) ou EFEITO dele (decorre, resulta, "
                      "é desenvolvido por ele)? Atributo só citado ao lado do conceito, sem essa relação, não conta."],
        "levels": _levels("nenhum atributo", "atributo citado, sem relação com o conceito", "relação só sugerida",
                          "pré-requisito ou efeito dito", "pré-requisito ou efeito dito e explicado"),
        "aspects": ("atributos", "caracteristicas"),
        "layers": ("nucleo", "familia"), "cut": 5, "min": 3, "max": 40,
    },
    "analogias_antagonicos": {
        # os dois tipos do card (1.4.207): o oposto do conceito («Opõe:») e o que o bloqueia («Bloqueia:»)
        "questions": ["Este trecho aponta o OPOSTO de «{term}» (a noção contrária, o avesso) ou algo que o BLOQUEIA "
                      "(impede, atrasa, desvia ou combate: trafar, erro, condição, força)?"],
        "levels": _levels("nenhum", "oposição só sugerida", "contraponto implícito", "oposição dita",
                          "antagonismo nomeado e explicado"),
        "aspects": ("contrapontos",),
        "layers": ("nucleo", "familia"), "cut": 5, "min": 3, "max": 40,
    },
    "descritores": {
        "questions": ["Este trecho atribui a «{term}» um DESCRITOR, epíteto técnico, qualificador essencial, predicado "
                      "definicional ou fórmula caracterizadora (o que «{term}» é, significa, representa ou como é "
                      "qualificado na estrutura ou vivência consciencial)?"],
        "levels": _levels("nenhum descritor", "menciona o termo sem qualificar", "qualificação implícita",
                          "descritor ou qualificador explícito", "fórmula descritiva ou predicado definicional claro"),
        "aspects": ("definicao", "caracteristicas", "taxologia", "atributos"),
        "layers": ("nucleo", "familia"), "cut": 5, "min": 3, "max": 40,
    },
    "casuistica": {
        "questions": ["Este trecho traz um EXEMPLO CONCRETO, fato histórico, caso prático intrafísico, personalidade, "
                      "episódio de casuística ou ilustração prática associada a «{term}»?"],
        "levels": _levels("nenhum exemplo", "menciona contexto genérico", "exemplo implícito",
                          "exemplo ou caso citado", "casuística ou exemplo concreto detalhado"),
        "aspects": ("contextos", "caracteristicas", "fenomenos"),
        "layers": ("nucleo", "familia"), "cut": 5, "min": 0, "max": 25,
    },
    "autopesquisa": {
        "questions": ["Este trecho apresenta PERGUNTA DE AUTOPESQUISA, critério diagnóstico, indicador de "
                      "autavaliação, questionamento conscienciométrico ou parâmetro prático para a conscin aferir a "
                      "própria vivência quanto a «{term}»?"],
        "levels": _levels("nenhum indicador", "conselho genérico", "critério implícito",
                          "indicador ou critério diagnóstico explícito", "pergunta ou parâmetro de autopesquisa claro"),
        "aspects": ("atributos", "contextos", "caracteristicas", "taxologia"),
        "layers": ("nucleo", "familia"), "cut": 5, "min": 0, "max": 25,
    },
}


# Registro dos cards (etapa 3): o que cada um lê e o que recebe além disso. O orquestrador (research.cards) só segue
# o registro; um card novo entra aqui (e em prompts.MODULES), sem mexer na orquestração.
#   reads: "word" (só o termo: análise linguística da aba Terminologia, sem o sentido do corpus), "corpus"
#          (levantamento próprio no corpus, sem a base), "thematic" (a sua base temática; sem a triagem, a base inteira)
#          ou "base" (a base inteira, com a dica por aspecto)
#   extras: "relations" (termos que andam com o conceito), "specialty" (a especialidade do verbete), "items" (o teto
#           de itens por lista), "equivalents" (os equivalentes do termo confirmados pelo tesauro),
#           "specialties" (as especialidades que a sua base cita, com quantos trechos da base canônica as trazem),
#           "near" (as formas candidatas a termo próximo: núcleo, família, vizinhança e sinônimos da porteira)
#   group: cards redigidos juntos e sem repetir item entre si (as quatro analogias)
CARDS: dict[str, dict[str, Any]] = {
    "definicao_lexicografica": {"reads": "word"},
    "etimologia": {"reads": "word"},
    "sinonimia": {"reads": "word"},
    "sinonimologia": {"reads": "base", "extras": ("equivalents",)},
    "analogias_campos": {"reads": "thematic", "group": "analogias",
                         "extras": ("relations", "specialty", "items", "specialties")},
    "analogias_parafatos": {"reads": "thematic", "group": "analogias", "extras": ("relations", "items")},
    "analogias_atributos": {"reads": "thematic", "group": "analogias", "extras": ("relations", "items")},
    "analogias_antagonicos": {"reads": "thematic", "group": "analogias", "extras": ("relations", "items")},
    "descritores": {"reads": "thematic", "extras": ("items", "equivalents")},
    "casuistica": {"reads": "thematic", "extras": ("items",)},
    "autopesquisa": {"reads": "thematic", "extras": ("items",)},
    "termos_associados": {"reads": "corpus"},
    "desambiguacao": {"reads": "thematic", "extras": ("relations", "near")},
    "especialidades": {"reads": "thematic", "extras": ("relations", "specialty")},
    "traducao": {"reads": "word"},
    "cognatos": {"reads": "word"},
}


def card_units(order: list[str]) -> list[str]:
    """As unidades de trabalho na ordem dada: cada card sozinho, e cada grupo uma vez só (no lugar do primeiro)."""
    units: list[str] = []
    for k in order:
        unit = CARDS.get(k, {}).get("group") or k
        if unit not in units:
            units.append(unit)
    return units


def group_members(group: str, order: list[str]) -> list[str]:
    return [k for k in order if CARDS.get(k, {}).get("group") == group]


def accepted_layers(key: str) -> tuple[str, ...]:
    """Camadas do léxico aceitas pelo bloco `key` (em `thematic` e `triage`)."""
    accepted = tuple(BLOCKS[key].get("layers") or ("nucleo",))
    return (*accepted, "sinonimos") if "familia" in accepted else accepted


def _aspect_compatible(entry: Entry, compat: tuple[str, ...]) -> bool:
    """True se o trecho ainda não tem distribuição confiável de aspectos ou se algum aspecto compatível atinge o piso."""
    aspects = entry["item"].get("aspects")
    if not isinstance(aspects, dict) or not compat:
        return True
    if sum(float(v) for v in aspects.values() if isinstance(v, (int, float))) < 0.5:
        return True
    return any(float(aspects.get(a) or 0.0) >= BLOCK_ASPECT_MIN for a in compat)


def triage(input_text: str, term: str, entries: list[Entry],
           keys: list[str] | None = None, lenses: dict[str, str] | None = None) -> dict[str, list[float | None]] | None:
    """Nota de 0 a 10 de cada trecho (na ordem de `entries`) para cada bloco; None se a API falhar. `lenses`: o que,
    nesta pesquisa, cada bloco procura (o Orquestrador, num conceito com recorte); a pergunta do bloco segue a mesma.
    Só pergunta pelos trechos cuja camada (`layer`) é aceita pelo bloco, deduplica trechos repetidos e, em bases acima
    de `ASPECT_FILTER_MIN_ENTRIES`, filtra previamente pelos aspectos já classificados em `tag_aspects`."""
    keys = [k for k in (keys or list(BLOCKS)) if k in BLOCKS]
    if not entries or not keys:
        return {k: [] for k in keys}
    excerpts = [_excerpt(item_text(e["item"]), term) for e in entries]
    norm_keys = [norm(ex)[:300] or ex for ex in excerpts]
    layers = [e["item"].get("layer") or "nucleo" for e in entries]
    use_aspect_filter = len(entries) > ASPECT_FILTER_MIN_ENTRIES
    questions: list[dict[str, Any]] = []
    uniq_name: dict[tuple[str, int, str], str] = {}
    ref_name: dict[tuple[str, int, int], str] = {}
    aspect_skipped: set[tuple[str, int]] = set()
    for k in keys:
        spec = BLOCKS[k]
        acc = accepted_layers(k)
        compat = tuple(spec.get("aspects") or ())
        eligible: list[int] = []
        for i in range(len(entries)):
            if layers[i] not in acc:
                continue
            if use_aspect_filter and not _aspect_compatible(entries[i], compat):
                aspect_skipped.add((k, i))
                continue
            eligible.append(i)
        for q, text in enumerate(spec["questions"]):
            ask = text.format(term=term)
            if (lenses or {}).get(k):
                ask += f"\nNesta pesquisa, o bloco procura: {lenses[k]}"
            for i in eligible:
                uk = (k, q, norm_keys[i])
                qname = uniq_name.get(uk)
                if qname is None:
                    qname = f"{k}|{q}|{i}"
                    uniq_name[uk] = qname
                    questions.append({"type": "score", "name": qname, "levels": spec["levels"],
                                      "instructions": f"{ask}\nTrecho: «{excerpts[i]}»"})
                ref_name[(k, q, i)] = qname
    if not questions:
        return {k: [0.0 if (k, i) in aspect_skipped else None for i in range(len(entries))] for k in keys}
    answers = None
    for attempt in range(2):  # a Decisions API às vezes falha por um instante («inference is unavailable»)
        try:
            answers = ms.decide(input_text, questions, timeout=ms.DECISIONS_FAST)
            break
        except Exception:  # noqa: BLE001
            if attempt:
                log.warning("Triagem por bloco indisponível; os cards leem a base inteira.", exc_info=True)
                return None
    got: dict[str, float] = {}
    for a in answers:
        if isinstance(a, dict) and isinstance(a.get("score"), (int, float)) and a.get("name"):
            got[a["name"]] = float(a["score"])
    out: dict[str, list[float | None]] = {}
    for k in keys:
        top = len(BLOCKS[k]["levels"]) - 1
        row: list[float | None] = []
        n_q = len(BLOCKS[k]["questions"])
        for i in range(len(entries)):
            if (k, i) in aspect_skipped:
                row.append(0.0)
                continue
            vals = [got[n] for q in range(n_q) if (n := ref_name.get((k, q, i))) and n in got]
            row.append(round(max(vals) / top * 10, 2) if vals else None)
        out[k] = row
    if not any(v is not None for row in out.values() for v in row):
        log.warning("Triagem por bloco sem nenhuma nota; os cards leem a base inteira.")
        return None
    return out


# rubricas das seções do verbete e ciências convencionais: em -logia, mas não especialidades vizinhas do conceito
NOT_SPECIALTY = frozenset({
    "Definologia", "Etimologia", "Sinonimologia", "Antonimologia", "Neologia", "Fraseologia", "Tipologia",
    "Holotecologia", "Interdisciplinologia", "Fatologia", "Parafatologia", "Exemplologia", "Culturologia",
    "Enumerologia", "Conscienciologia", "Tecnologia", "Sociologia", "Biologia", "Psicologia", "Teologia",
    "Zoologia", "Criminologia", "Antropologia", "Ecologia", "Ideologia", "Metodologia", "Mitologia", "Fisiologia",
    "Patologia", "Cronologia", "Terminologia", "Analogia", "Astrologia", "Ufologia", "Parapsicologia",
})
_LOGIA = re.compile(r"\b[A-ZÁÉÍÓÚÂÊÔ][a-záéíóúâêôãõçàü]+logia\b")


def specialties_in(text: str, skip: Iterable[str] = ()) -> set[str]:
    """As especialidades (em -logia) que o trecho cita, fora as rubricas e as de `skip`. Os asteriscos saem antes
    (o corpus às vezes quebra a palavra no meio do negrito: «Traf***o***rologia»)."""
    drop = NOT_SPECIALTY | {s.lower() for s in skip} | set(skip)
    return {w for w in _LOGIA.findall(re.sub(r"\*+", "", text)) if w not in drop and w.lower() not in drop}


def specialty_counts(entries: list[Entry], skip: Iterable[str] = ()) -> Counter[str]:
    """Em quantos trechos cada especialidade aparece: o apoio que a base canônica dá a ela."""
    skip = tuple(skip)
    return Counter(w for e in entries for w in specialties_in(item_text(e["item"]), skip))


def thematic(entries: list[Entry], scores: list[float | None], key: str,
             skip: Iterable[str] = (), cut: float | None = None) -> tuple[list[Entry], bool]:
    """Os trechos de um bloco (sem os fixos), do melhor ao pior, e se a base é fraca (completada abaixo do corte).
    Os trechos de uma camada do léxico que o bloco não aceita ficam de fora. Num bloco com `diverse`, as primeiras
    vagas vão a um trecho por especialidade citada (as de mais apoio na base primeiro; `skip`: a do próprio
    conceito, que está em quase todos)."""
    spec = BLOCKS[key]
    accepted = accepted_layers(key)
    keep = [n for n, e in enumerate(entries) if (e["item"].get("layer") or "nucleo") in accepted]
    entries, scores = [entries[n] for n in keep], [scores[n] for n in keep]
    # `cut`: a base ampliada do card refeito pela revisão (o corte mais baixo, até o da canônica; ADR 0002, decisão 10)
    cut, k_min, k_max = (float(spec["cut"]) if cut is None else min(float(spec["cut"]), cut)), int(spec["min"]), int(spec["max"])
    rated = sorted(((s, n, e) for n, (e, s) in enumerate(zip(entries, scores)) if s is not None),
                   key=lambda x: (-x[0], x[1]))
    passed = [e for s, _, e in rated if s >= cut]
    chosen: list[Entry] = []
    if spec.get("diverse"):
        skip = tuple(skip)
        support = specialty_counts(entries, skip)
        names = {id(e): specialties_in(item_text(e["item"]), skip) for e in passed}
        covered: set[str] = set()
        for name, _ in sorted(support.items(), key=lambda x: (-x[1], x[0])):
            if len(chosen) >= min(int(spec["diverse"]), k_max):
                break
            if name in covered:
                continue
            best = next((e for e in passed if name in names[id(e)]), None)  # o de maior nota que a cita
            if best is not None:
                chosen.append(best)
                covered |= names[id(best)]
    taken = {id(e) for e in chosen}
    chosen += [e for e in passed if id(e) not in taken][:k_max - len(chosen)]
    rank = {id(e): n for n, (_, _, e) in enumerate(rated)}
    chosen.sort(key=lambda e: rank[id(e)])  # do melhor ao pior
    weak = len(chosen) < k_min
    if weak:
        chosen += [e for s, _, e in rated if max(FILL_FLOOR, cut - FILL_DROP) <= s < cut][:k_min - len(chosen)]
    return chosen, weak and bool(chosen)
