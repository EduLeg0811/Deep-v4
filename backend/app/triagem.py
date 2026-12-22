"""Triagem dos candidatos da Porteira (ADR 0003).

Os candidatos a termo de busca de um conceito — as formas do Thesaurus (núcleo, família, vizinhança), a família pelo
radical e os sinônimos da IA — passam por uma pergunta só à Decisions API, cada uma com um trecho do corpus em que o
candidato aparece e o sentido do termo (a acepção, quando há): é o MESMO conceito, um conceito VIZINHO útil ao estudo,
ou está FORA do assunto? As flexões do próprio termo são «mesmo» sem pergunta. Sem trecho ou sem resposta, «incerto».

Leitura da língua (ADR 0001): os trechos vão só à Decisions, para a decisão sobre o vocabulário; nada chega a card,
tela ou citação."""
from __future__ import annotations

import logging
import time
from typing import Any

from . import mainserver as ms, radicais
from .rerank import sense_input
from .textutil import is_inflection, norm, plain

log = logging.getLogger("deepresearch.triagem")

MESMO, VIZINHO, FORA, INCERTO = "mesmo", "vizinho", "fora", "incerto"
# 1.5.032: o candidato que contém o termo (ou uma forma do núcleo) em palavras inteiras («sua programação existencial»,
# «consecução da programação existencial»): a busca do termo já traz os parágrafos dele; não se pergunta nem se mostra
CONTIDO = "contido"
# a expressão de uma seção de sinonímia que não é o mesmo conceito, ou sem veredito: começa fora da busca, e a pessoa
# pode incluí-la (a seção propõe candidatos, não prova sinonímia). Também a forma da família que só partilha a palavra
# sem o prefixo do termo (`radicais.da_familia`): em «dessoma», «ressoma» e «soma» são outros conceitos
RELACIONADO = "relacionado"
MESMO_MIN = 0.70
SYNONYM_MIN = 0.60
SYNONYM_MARGIN = 0.30
VIZINHO_MIN = 0.60
FORA_MIN = 0.5  # probabilidade de «fora» para a forma sair da busca
NOISE_RATIO, NOISE_MIN = 5, 300  # corte de ruído por frequência (o mesmo da tela: FieldOrbit.isNoisy)
MAX_CANDIDATES = 60  # o campo da porteira raramente passa de 40; o teto só segura o custo
SNIPPET_CHARS = 240

# 1.5.032: a família que o Thesaurus conhece é da mesma família na Conscienciologia, e derivação nunca é sinônimo
# (autoproéxis ⊃ proéxis): «vizinho» sem pergunta. Perguntada, a Decisions punha «conscienciologia» e
# «anticosmoeticologia» fora e dividia as flexões de um lema entre mesmo e vizinho. A pergunta fica onde há dúvida:
# o radical que só o corpus conhece (homônimos), a vizinhança e os sinônimos da IA.
BY_RULE = {"familia": VIZINHO}
# o radical já vem conferido (`radical.check_sense`: o mesmo sentido ou homônimo); derivação nunca é «mesmo».
# Perguntado de novo, saía «maxiproexista» mesmo e «cosmoeticológico» fora, e mudava de uma rodada para outra.
RADICAL_SENSE = {"same": VIZINHO, "other": FORA, "unknown": INCERTO}

# o que o anel da porteira supõe de cada camada (para medir a concordância na etapa 1)
EXPECTED = {"nucleo": MESMO, "vizinhanca": MESMO, "sinonimo": MESMO, "familia": VIZINHO, "radical": VIZINHO}

QUESTION = ("No corpus da Conscienciologia, como «{cand}» se relaciona com o termo pesquisado «{term}», no sentido "
            "de referência dado acima? Decida pelo uso nos trechos. Se os usos documentam apenas outro sentido, "
            "marque fora. Se o contexto não permite distinguir, marque incerto. "
            "Considere equivalentes no uso quando a fonte trata os dois nomes como alternativas "
            "para a mesma função relevante ao sentido estudado, mesmo que um nome seja mais específico. "
            "Mera coocorrência ou semelhança de assunto não demonstra equivalência. Trechos do corpus com «{cand}»:\n{snippets}")
CHOICES = [
    {"value": MESMO, "description": "o MESMO conceito do termo pesquisado: outra grafia, flexão, sigla, abreviação, "
                                    "sinônimo ou nome equivalente"},
    {"value": VIZINHO, "description": "OUTRO conceito, mas ligado ao estudo do termo: tipo, parte, derivado, "
                                      "especialidade, causa, efeito, meio, agente, atributo ou contraponto"},
    {"value": FORA, "description": "sem relação com o termo NESTE sentido: outro assunto, homônimo (mesma grafia, "
                                   "outro significado), palavra comum da língua ou fragmento solto"},
    {"value": INCERTO, "description": "evidência insuficiente ou usos conflitantes impedem classificar com segurança"},
]


def _has(text: str, phrase: str) -> bool:
    from .radical import has_words

    return has_words(text, phrase)


def _snippets(form: str, term: str, sources: list[str]) -> list[str]:
    """Até dois trechos com `form`, o primeiro com o termo junto (a mesma leitura da conferência do radical)."""
    from .radical import snippets

    return snippets(form, term, sources)


def verdict(answer: Any, *, proposed_synonym: bool = False) -> tuple[str, dict[str, float]]:
    """A classe pela probabilidade de cada opção, não pela escolha seca (1.5.034: entre «mesmo» e «vizinho» perto de
    meio a meio, a escolha virava de uma rodada para outra). Conservadora: «fora», a única que tira a forma da busca,
    só com FORA_MIN; «mesmo» e «vizinho» exigem evidência positiva. Nos demais casos, «incerto».
    Para equivalentes propostos, a classe «mesmo» também vale com uma vantagem clara sobre as alternativas.
    Sem probabilidades, uma escolha isolada não promove automaticamente forma ao núcleo."""
    if not isinstance(answer, dict):
        return INCERTO, {}
    p = {str(x.get("value")): float(x["probability"]) for x in answer.get("probabilities") or []
         if isinstance(x, dict) and isinstance(x.get("probability"), (int, float))}
    if p:
        if p.get(FORA, 0.0) >= FORA_MIN:
            return FORA, p
        same = p.get(MESMO, 0.0)
        alternative = max(p.get(k, 0.0) for k in (FORA, VIZINHO, INCERTO))
        if same >= MESMO_MIN or (proposed_synonym and same >= SYNONYM_MIN and same - alternative >= SYNONYM_MARGIN):
            return MESMO, p
        if p.get(VIZINHO, 0.0) >= VIZINHO_MIN:
            return VIZINHO, p
    return INCERTO, p


def _common(words: list[str]) -> set[str]:
    """As palavras comuns da língua entre `words` (`rerank.common_words`, com cache por palavra); vazio se falhar."""
    if not words:
        return set()
    from .rerank import common_words

    return common_words(words) or set()


def noisy(docs: Any, term_docs: Any) -> bool:
    """A forma traz ruído quando aparece em muito mais documentos que o termo (a mesma regra da tela, `isNoisy`)."""
    if not isinstance(docs, (int, float)) or not isinstance(term_docs, (int, float)):
        return False
    return docs >= max(NOISE_MIN, NOISE_RATIO * max(term_docs, 1))


def _section_synonyms(term: str, forms: list[str], sense: str) -> list[str]:
    """Das expressões das seções de sinonímia, as que são o mesmo conceito (a pergunta do Thesaurus, com o sentido
    estudado como definição do termo). Sem a Decisions, nenhuma."""
    from .thesaurus import equivalencia

    if not forms:
        return []
    try:
        got = equivalencia.julgar([(term, f) for f in forms], definicoes={term: plain(sense)[:420]} if sense else {},
                                  timeout=ms.DECISIONS_FAST)
    except ms.SERVICE_ERRORS:
        log.warning("Sinonímia das seções de %r sem conferência", term, exc_info=True)
        return []
    return [f for (_, f), v in got.items() if v["r"] == equivalencia.EQUIVALENTE]


@ms.decision_stage("porteira.triagem")
def triage(term: str, candidates: list[dict[str, Any]], sources: list[str], *, sense: str = "",
           term_docs: int | None = None) -> dict[str, Any]:
    """`candidates`: [{form, layer, snippet?, sense?, docs?}] (o primeiro de cada forma vale). `term_docs`: os documentos
    do termo, para o corte de ruído (a forma do núcleo nunca é cortada). Devolve
    {"classes": {forma: mesmo|vizinho|relacionado|fora|incerto|contido}, "asked", "ms", "disagree": [{form, layer, class}],
    "otherBase": as da família que só partilham a palavra sem o prefixo do termo}; com a
    Decisions fora do ar, as perguntadas ficam «incerto» e `error` diz por quê."""
    t0 = time.perf_counter()
    own = norm(term)
    seen: set[str] = {own}
    items: list[dict[str, Any]] = []
    for c in candidates:
        form = str(c.get("form") or "").strip()
        if form and norm(form) not in seen:
            seen.add(norm(form))
            items.append({**c, "form": form})
    # além do teto, o que ninguém provou ser sinônimo fica fora, sem pergunta
    classes: dict[str, str] = {c["form"]: RELACIONADO for c in items[MAX_CANDIDATES:] if c.get("origin") in ("sinonimia", "relacionada")}
    items = items[:MAX_CANDIDATES]
    noise: list[str] = []
    other_base: list[str] = []
    ask: list[dict[str, Any]] = []
    section: list[str] = []
    core = [c["form"] for c in items if c.get("layer") == "nucleo"]
    core_order = {f: (len(norm(f)), norm(f)) for f in core}
    for c in items:
        form = c["form"]
        earlier = (b for b in core if form not in core_order or core_order[b] < core_order[form])
        # Flexões e siglas/expansões atestadas no Thesaurus (origin alias/expansion) já são o mesmo conceito.
        if is_inflection(term, form) or any(is_inflection(b, form) for b in earlier):
            classes[form] = MESMO
        elif c.get("layer") == "nucleo" and c.get("origin") in ("alias", "expansion"):
            classes[form] = MESMO
    # o que a busca do termo já lê: o termo, as flexões e as formas do núcleo
    base = [term, *(f for f, v in classes.items() if v == MESMO), *core]
    for c in items:
        if c["form"] in classes:
            continue
        if any(norm(b) != norm(c["form"]) and _has(c["form"], b) for b in base):
            classes[c["form"]] = CONTIDO
        elif c.get("layer") != "nucleo" and noisy(c.get("docs"), term_docs):
            # 1.5.034: comum demais («você» na vizinhança de consciência): fora sem pergunta, como a tela já cortava
            classes[c["form"]] = FORA
            noise.append(c["form"])
        elif c.get("layer") == "sinonimo" and c.get("origin") == "sinonimia":
            section.append(c["form"])
            classes[c["form"]] = RELACIONADO
        elif c.get("origin") == "relacionada":
            classes[c["form"]] = RELACIONADO
        elif c.get("layer") in ("familia", "radical") and c.get("sense") != "other" and not radicais.da_familia(term, c["form"]):
            classes[c["form"]] = RELACIONADO
            other_base.append(c["form"])
        elif c.get("layer") in BY_RULE:
            classes[c["form"]] = BY_RULE[c["layer"]]
        elif c.get("layer") == "radical" and c.get("sense") in RADICAL_SENSE:
            classes[c["form"]] = RADICAL_SENSE[c["sense"]]
        else:
            ask.append(c)
    for form in _section_synonyms(term, section, sense):
        classes[form] = MESMO
    # O uso corrente na língua ajuda a cortar vizinhança vaga, mas nunca corta formas do núcleo (ex.: siglas curtas como CI, EV)
    # nem sinônimos propostos pela IA/acepção.
    common = _common([c["form"] for c in ask if c.get("layer") not in ("sinonimo", "nucleo") and len(c["form"].split()) == 1])
    if common:
        for form in (c["form"] for c in ask if c.get("layer") not in ("sinonimo", "nucleo") and c["form"] in common):
            classes[form] = FORA
            noise.append(form)
        ask = [c for c in ask if c["form"] not in classes]
    got = ms.map_io(lambda c: _snippets(c["form"], term, sources), ask)
    questions, asked = [], []
    for c, sn in zip(ask, got):
        sn = sn or ([c["snippet"]] if c.get("snippet") else [])
        if not sn:
            classes[c["form"]] = INCERTO
            continue
        asked.append(c)
        listed = "\n".join(f"{i}. «{plain(x)[:SNIPPET_CHARS]}»" for i, x in enumerate(sn, start=1))
        questions.append({"type": "choice", "name": f"t{len(questions)}", "choices": CHOICES,
                          "instructions": QUESTION.format(cand=c["form"], term=term, snippets=listed)})
    out: dict[str, Any] = {}
    probs: dict[str, dict[str, float]] = {}
    if questions:
        try:
            answers = ms.decide(sense_input(term, sense), questions, timeout=ms.DECISIONS_FAST)
        except Exception as exc:  # noqa: BLE001 — sem a triagem, a porteira segue igual
            log.warning("Triagem da porteira indisponível para %r", term, exc_info=True)
            answers, out["error"] = [{} for _ in questions], str(exc)[:200]
        for c, a in zip(asked, answers):
            cls, p = verdict(a, proposed_synonym=c.get("layer") == "sinonimo")
            classes[c["form"]] = cls
            if p:
                probs[c["form"]] = p
    disagree = [{"form": c["form"], "layer": c.get("layer"), "class": classes[c["form"]]} for c in items
                if c.get("layer") in EXPECTED and classes.get(c["form"]) not in (EXPECTED[c["layer"]], RELACIONADO, INCERTO, CONTIDO)]
    out.update(classes=classes, asked=len(questions) + len(section), ms=round((time.perf_counter() - t0) * 1000), disagree=disagree,
               probs=probs, noise=noise, otherBase=other_base)
    by = {k: [f for f, v in classes.items() if v == k] for k in (MESMO, VIZINHO, FORA, INCERTO, CONTIDO)}
    log.info("Triagem da porteira (%s): %d perguntas, %d ms · mesmo=%s · vizinho=%s · fora=%s · incerto=%s · "
             "contido=%s", term, out["asked"], out["ms"], by[MESMO], by[VIZINHO], by[FORA], by[INCERTO], by[CONTIDO])
    return out


def concept_field(term: str, synonyms: list[dict[str, Any]], sources: list[str], *, sense: str = "",
                  given: dict[str, Any] | None = None) -> dict[str, Any]:
    """ADR 0003, etapa 4: o campo de um conceito da pesquisa, pela mesma triagem da porteira, para qualquer entrada
    (relação, «cada conceito», pergunta). `given`: o conceito como a porteira o confirmou ({termo, apoio, fora}); com
    ele, vale o que a pessoa viu, sem pergunta nova. Sem ele, os sinônimos da IA e a Família e a Vizinhança do
    Thesaurus passam pela triagem, com o sentido da pesquisa (a intenção do plano). Devolve
    {"synonyms": os sinônimos que ficam, "off": {formas normalizadas fora da busca do conceito}, "info": o registro}."""
    from .run_common import LAYER_FORMS, LAYER_KINDS, thesaurus_funnel_forms

    if given is not None:
        fora = {norm(f) for f in given.get("fora") or [] if f}
        apoio = [str(f).strip() for f in given.get("apoio") or [] if str(f).strip() and norm(f) not in fora]
        from .rare import counts

        got = counts(apoio, sources) if apoio else {}
        syn = [{"form": f, "docs": got[f], "reason": "confirmado na porteira"} for f in apoio if got.get(f)]
        return {"synonyms": syn, "off": fora, "info": {"from": "porteira", "fora": sorted(fora), "asked": 0}}
    cands = [{"form": f, "layer": "nucleo"} for f in thesaurus_funnel_forms(term, sources)]
    for layer, kinds in LAYER_KINDS.items():
        cands += [{"form": f, "layer": layer} for f in thesaurus_funnel_forms(term, sources, kinds, LAYER_FORMS)]
    cands += [{"form": x["form"], "layer": "sinonimo", "docs": x.get("docs")} for x in synonyms if x.get("form")]
    out = triage(term, cands, sources, sense=sense)
    fora = {norm(f) for f, c in out["classes"].items() if c in (FORA, RELACIONADO)}
    syn = [x for x in synonyms if norm(x.get("form") or "") not in fora]
    info = {"from": "triagem", "fora": sorted(f for f, c in out["classes"].items() if c in (FORA, RELACIONADO)),
            "asked": out.get("asked", 0), **({"error": out["error"]} if out.get("error") else {})}
    return {"synonyms": syn, "off": fora, "info": info}


def candidates_of(preview: dict[str, Any]) -> list[dict[str, Any]]:
    """Os candidatos da resposta do `rare.field_preview`: as formas (com a camada, origem e o trecho, se já veio) e os
    sinônimos da IA."""
    rows = [{"form": x["form"], "layer": x.get("layer"), "docs": x.get("docs"),
             **({"origin": x["origin"]} if x.get("origin") else {}),
             **({"snippet": x["snippet"]} if x.get("snippet") else {}), **({"sense": x["sense"]} if x.get("sense") else {})}
            for x in preview.get("forms") or [] if (x.get("docs") or 0) > 0]
    rows += [{"form": x["form"], "layer": "sinonimo", "docs": x.get("docs"),
              **({"origin": x["origin"]} if x.get("origin") else {})} for x in preview.get("synonyms") or []
             if x.get("form")]
    return rows
