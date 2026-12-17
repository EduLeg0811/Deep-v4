"""Expressões compostas e alternativas da busca léxica.

«Comunex de Paraprocedência» não é verbete nem entrada do glossário, mas junta dois conceitos que são (Comunex,
Paraprocedência), e o corpus os traz juntos em dezenas de parágrafos. Antes, a pesquisa procurava só a frase
exata, não achava nada e recusava a compreensão aprofundada. Aqui:

- `ladder`: as consultas a tentar, da mais estrita à mais larga — a frase exata, os termos juntos no mesmo
  parágrafo (cada um em qualquer das formas que o Thesaurus lhe dá: «comunexes», «autoparaprocedência»), os termos
  juntos com variações (prefixo) e, por fim, cada termo separado;
- `fallback_note`: o texto que explica ao usuário qual delas foi usada;
- `classify`: o corpus diz se as palavras formam uma unidade. A coesão (a frase, em qualquer das suas formas, ÷
  parágrafos com as partes juntas) separa a locução («personalidade antigargalo»: 6 de 6) dos conceitos que só andam
  juntos («tenepes ofiex»: 3 de 25) e dos que quase nunca se encontram («amparador assédio»: 1 parágrafo). As formas
  da locução são as flexões e a preposição com ou sem artigo («recuperação de cons» e «recuperação dos cons»), e a
  coesão se mede no corpus todo: o que uma expressão é não muda com as obras marcadas.
"""
from __future__ import annotations

import logging
import re
import threading
from collections import Counter
from itertools import combinations
from typing import Any

from . import corpus_gate, mainserver as ms, radicais
from .textutil import is_boolean, is_inflection, norm

log = logging.getLogger("deepresearch.compound")

# do mais estrito ao mais largo; "exact" é a consulta original. "apart": nem a frase nem as partes juntas ocorrem
# (a busca fica com a frase, sem misturar os parágrafos de cada conceito como se fossem um só)
KINDS = ("exact", "together", "together_prefix", "apart")

LOCUTION_MIN = 3  # ocorrências da frase exata para ela valer como locução
# cortes calibrados no corpus inteiro (benchmarks/coesao.md): 23 de 25 locuções do Thesaurus ficam acima de 0,45, e
# nenhum de 30 pares de conceitos passa de 0,07
LOCUTION_COHESION = 0.45  # frase ÷ juntos a partir da qual as palavras formam uma unidade
CONCEPTS_COHESION = 0.15  # abaixo disso, conceitos que só andam juntos (entre os dois: a porteira pergunta)
SPARSE_TOGETHER = 3  # parágrafos com as partes juntas abaixo dos quais a relação não tem base
# «substantivo + de/do/da/dos/das + substantivo» é estrutura de locução («livro dos credores», «código pessoal de
# cosmoética»): com a frase literal nas obras, basta esta coesão (os pares de conceitos soltos ficam abaixo de 0,07)
LINKED_COHESION = 0.25
LINKS = {"de", "do", "da", "dos", "das", "d'"}
LINK_PATTERN = r"d(?:e|o|a|os|as)"  # a preposição da locução, com ou sem artigo: «de cons» e «dos cons»
UNIT_MIN = 40  # a frase (com as formas) em tantos parágrafos do corpus já é uso de unidade, com a coesão do meio
NEAR = 0.05  # coesão a menos disto do corte que decidiu: caso de fronteira (a porteira pergunta)


def _thesaurus_parts(term: str) -> list[str] | None:
    raw = (term or "").strip()
    if not raw or is_boolean(raw) or len(raw.split()) < 2:
        return None
    try:
        from .thesaurus import service
        from .thesaurus.expand import find_concepts
        from .thesaurus.text import normalize_for_match

        th = service.current()
        if not len(th):
            return None
        whole = normalize_for_match(raw)
        if whole in th or th.resolve(whole):
            return None
        heads, free = find_concepts(raw, th)
        if len(heads) < 2 or free:
            return None
        # cada conceito precisa estar escrito na frase: o Thesaurus resolve formas para a cabeça, e a cabeça de
        # outra palavra («consciencial» → «Consciençês») buscaria outra coisa
        typed = f" {whole} "
        if any(f" {normalize_for_match(h)} " not in typed for h in heads):
            return None
        parts = [th.terms[h]["term"] if h in th.terms else h for h in heads]
    except ms.SERVICE_ERRORS:  # sem Thesaurus, a pesquisa segue como antes
        log.warning("Thesaurus indisponível para reconhecer %r", raw, exc_info=True)
        return None
    try:  # há termos do glossário com preposição no nome: nesses, a frase é o próprio conceito
        ctx = corpus_gate.lingua.term_context(raw)
        if ctx.get("has_cons_meaning") and norm(ctx.get("matched_term") or "") == norm(raw):
            return None
    except ms.SERVICE_ERRORS:
        log.warning("Glossário de %r indisponível (leitura da expressão)", raw, exc_info=True)
        pass
    return parts


def _content_words(term: str) -> list[str]:
    from .thesaurus.text import is_stopword, normalize_for_match

    return [w for w in term.split() if len(w) > 2 and not is_stopword(normalize_for_match(w))]


FORM_LAYERS = ("exact", "variant", "prefixed")  # as formas do próprio conceito; sinônimo e relacionado ficam de fora
MAX_FORMS = 20  # por conceito, as mais frequentes


def concept_forms(part: str) -> list[str]:
    """As formas do conceito no Thesaurus (a própria, as variantes e as prefixadas ligadas por padrão), das mais
    frequentes às menos. Vazio se o Thesaurus não conhece o conceito."""
    try:
        from .thesaurus import service

        concepts = service.expand(part).get("concepts") or []
    except ms.SERVICE_ERRORS:
        log.warning("Thesaurus indisponível para as formas de %r", part, exc_info=True)
        return []
    forms = [f for c in concepts[:1] for layer in c.get("layers") or []
             if layer.get("kind") in FORM_LAYERS and layer.get("default")
             for f in layer.get("forms") or [] if f.get("on") and f.get("form")]
    ranked = sorted(forms, key=lambda f: -int(f.get("docs") or 0))
    return list(dict.fromkeys(str(f["form"]) for f in ranked))[:MAX_FORMS]


def piece_forms(p: str, forms: list[str] | None) -> str:
    """O conceito numa consulta: ele ou qualquer das suas formas («(comunex | comunexes)»)."""
    alts = {norm(p): piece(p)}
    for f in forms or []:
        alts.setdefault(norm(f), piece(f))
    return piece(p) if len(alts) == 1 else "(" + " | ".join(alts.values()) + ")"


def piece(p: str, prefix: bool = False) -> str:
    if " " in p:
        return f'"{p}"'  # frase não aceita curinga
    return p if not prefix or p.endswith("*") else p + "*"


def ladder(term: str, base_q: str, parts: list[str] | None,
           forms: dict[str, list[str]] | None = None) -> list[tuple[str, str]]:
    """[(tipo, consulta)], começando pela original. Sem alternativas para consulta booleana ou termo de uma palavra.
    `forms`: as formas de cada conceito no Thesaurus, que os termos juntos aceitam."""
    steps = [("exact", base_q)]
    if is_boolean(base_q):
        return steps
    pieces = parts or _content_words(term)
    if len(pieces) < 2:
        return steps
    together = " & ".join(piece_forms(p, (forms or {}).get(p)) for p in pieces)
    prefixed = " & ".join(piece(p, prefix=True) for p in pieces)
    steps.append(("together", together))
    if prefixed != together:
        steps.append(("together_prefix", prefixed))
    return steps


def count(q: str, index_id: str) -> int:
    """Parágrafos da consulta numa obra (0 se a obra não responder: a busca de verdade registra a falha)."""
    try:
        data = corpus_gate.lingua.boolean_search(q, index_id, 1) if is_boolean(q) else corpus_gate.lingua.occurrences(q, index_id, 1, "bm25")
        return int(data.get("totalFound") or 0)
    except ms.SERVICE_ERRORS:
        log.warning("Contagem de %r em %s indisponível", q, index_id, exc_info=True)
        return 0


def fallback_note(term: str, kind: str, pieces: list[str], total: int, corpus_total: int | None,
                  forms: bool = False) -> str:
    """Explica a consulta alternativa usada (vazio quando a frase exata bastou). `forms`: os termos juntos aceitaram
    as formas do Thesaurus."""
    if kind == "exact":
        return ""
    names = " e ".join(f"«{p}»" for p in pieces) if len(pieces) == 2 else ", ".join(f"«{p}»" for p in pieces)
    head = f"A expressão exata «{term}» não ocorre nas obras selecionadas; "
    body = {
        "together": f"a busca usou os parágrafos em que {names} aparecem juntos"
                    + (", em qualquer das suas formas" if forms else "") + f" ({total}).",
        "together_prefix": f"a busca usou os parágrafos em que {names} aparecem juntos, com variações ({total}).",
        "apart": f"{names} também não aparecem juntos em nenhum parágrafo delas. Para estudar cada conceito, "
                 "pesquise-os separados («A e B», na porteira: cada um).",
    }[kind]
    tail = f" No corpus inteiro há {corpus_total} parágrafos assim." if corpus_total and corpus_total > total else ""
    return head + body + tail


def pieces_of(term: str, parts: list[str] | None) -> list[str]:
    return parts or _content_words(term)


def choose(term: str, base_q: str, parts: list[str] | None, selected: list[str], all_ids: list[str],
           pool) -> dict[str, Any]:
    """A primeira consulta da escada que acha algo nas obras selecionadas. `pool`: executor para contar em paralelo.
    Devolve {kind, query, total, corpusTotal, note, pieces}."""
    pieces = pieces_of(term, parts)
    steps = ladder(term, base_q, parts, {p: concept_forms(p) for p in parts or []})
    chosen = {"kind": "exact", "query": base_q, "total": 0, "corpusTotal": None, "note": "", "pieces": pieces}
    if len(steps) == 1:
        return chosen
    for kind, q in steps:
        total = sum(pool.map(lambda sid, q=q: count(q, sid), selected))
        if total > 0:
            chosen.update(kind=kind, query=q, total=total)
            break
    else:  # nada ocorre: fica a frase (sem resultado), e a pesquisa não compõe o que o corpus não junta
        chosen["kind"] = "apart"
        return {**chosen, "note": fallback_note(term, "apart", pieces, 0, None)}
    if chosen["kind"] != "exact":
        others = [sid for sid in all_ids if sid not in selected]
        if others:
            chosen["corpusTotal"] = chosen["total"] + sum(pool.map(lambda sid: count(chosen["query"], sid), others))
        chosen["note"] = fallback_note(term, chosen["kind"], pieces, chosen["total"], chosen["corpusTotal"],
                                       forms=chosen["kind"] == "together" and "(" in chosen["query"])
    return chosen


def _all_ids() -> list[str]:
    return [str(s.get("indexId")) for s in ms.lexical_sources() if s.get("indexId")]


def phrase_query(term: str, forms: list[str]) -> str:
    """A frase e as suas formas, por OU («"recuperação de cons" | "recuperação dos cons"»)."""
    return " | ".join(f'"{f}"' for f in dict.fromkeys([term.strip(), *forms]))


def _tally(queries: list[str], ids: list[str]) -> list[int]:
    return [sum(ms.map_io(lambda sid, q=q: count(q, sid), ids)) for q in queries]


def _cohesion(term: str, parts: list[str], sources: list[str]) -> dict[str, Any]:
    """Contagens nas obras (vazio = todas): a frase em qualquer das suas formas, as partes juntas no parágrafo e cada
    parte; e a leitura delas no corpus todo: locução (a frase é a unidade), conceitos (só andam juntos) ou ambíguo.
    `phrase` e `together` são os das obras; `cohesion`, a do corpus, que decide."""
    every = _all_ids()
    ids = list(sources) or every
    forms = unit_forms(term)
    phrase_q, together_q = phrase_query(term, forms), " & ".join(piece(p) for p in parts)
    phrase, together, *each = _tally([phrase_q, together_q, *(piece(p) for p in parts)], ids)
    together = max(together, phrase)  # a frase já é um parágrafo com as partes juntas
    c_phrase, c_together = (phrase, together) if set(ids) >= set(every) else _tally([phrase_q, together_q], every)
    c_together = max(c_together, c_phrase)
    cohesion = round(c_phrase / c_together, 3) if c_together else 0.0
    linked = _linked(term)
    cut = LINKED_COHESION if linked else LOCUTION_COHESION
    attested = ""
    if c_phrase >= LOCUTION_MIN and cohesion >= cut:
        kind = "locution"
        borderline = cohesion - cut < NEAR
    elif cohesion >= CONCEPTS_COHESION and (c_phrase >= UNIT_MIN or (c_phrase >= LOCUTION_MIN
                                                                      and (attested := _attested(term)))):
        # presunção de unidade: a frase é de uso corrente no corpus, ou nomeia um termo do glossário
        kind, borderline = "locution", False
    elif cohesion < CONCEPTS_COHESION:
        kind = "concepts"
        borderline = CONCEPTS_COHESION - cohesion < NEAR and c_phrase >= LOCUTION_MIN
    else:
        kind = "ambiguous"
        borderline = True
    return {"kind": kind, "phrase": phrase, "together": together, "cohesion": cohesion, "forms": forms,
            "corpus": {"phrase": c_phrase, "together": c_together},
            "parts": [{"term": p, "docs": n} for p, n in zip(parts, each)], "sparse": together < SPARSE_TOGETHER,
            **({"linked": True} if linked else {}), **({"borderline": True} if borderline else {}),
            **({"attested": attested} if attested else {})}


def _attested(term: str) -> str:
    """O termo do glossário que contém a frase inteira («Efeito da Recuperação de Cons» para «recuperação de
    cons»): a frase é nome no corpus. Vazio se nenhum a contém ou o glossário não responder."""
    try:
        got = str(corpus_gate.lingua.term_context(term).get("matched_term") or "")
    except ms.SERVICE_ERRORS:
        log.warning("Glossário de %r indisponível (presunção de unidade)", term, exc_info=True)
        return ""
    return got if f" {norm(term)} " in f" {norm(got)} " else ""


def _linked(term: str) -> bool:
    """«X de/do/dos… Y»: a preposição liga duas palavras de conteúdo (a estrutura de uma locução)."""
    toks = [t.lower() for t in term.split()]
    return any(t in LINKS and 0 < i < len(toks) - 1 for i, t in enumerate(toks))


def reading(term: str, sources: list[str]) -> dict[str, Any]:
    """Como a pesquisa lê uma frase de várias palavras: {parts (os conceitos, se for composta), locution (o corpus a
    usa como unidade, ou o Thesaurus a registra), cohesion}. Uma palavra ou expressão booleana: sem partes nem
    locução; o termo do Thesaurus de várias palavras: locução, sem a coesão."""
    raw = (term or "").strip()
    out: dict[str, Any] = {"parts": None, "locution": False, "cohesion": None}
    if not raw or is_boolean(raw) or len(raw.split()) < 2:
        return out
    try:
        from .thesaurus import service
        from .thesaurus.text import normalize_for_match

        th = service.current()
        whole = normalize_for_match(raw)
        if len(th) and (whole in th or th.resolve(whole)):
            # o termo do Thesaurus de várias palavras é uma locução por registro: a busca não o parte
            return {**out, "locution": len(_content(raw)) >= 2}
        parts = _thesaurus_parts(raw)
        words = parts or _content_words(raw)
        if not 2 <= len(words) <= 4:
            return {**out, "parts": parts}
        coh = _cohesion(raw, words, sources)
    except ms.SERVICE_ERRORS:  # sem contagem, fica a leitura pelo Thesaurus
        log.warning("Leitura de %r indisponível", raw, exc_info=True)
        return {**out, "parts": _thesaurus_parts(raw)}
    locution = coh["kind"] == "locution"
    return {"parts": None if locution else parts, "locution": locution, "cohesion": coh}


def classify(term: str, sources: list[str], parts: list[str] | None = None, *,
             use_thesaurus: bool = True) -> dict[str, Any] | None:
    """Como pesquisar uma consulta de várias palavras, pelo que o corpus faz com elas. `parts`: os conceitos já
    separados pelo conector («Paradireito e Cosmoética»); sem eles, os conceitos do Thesaurus escritos na frase.
    {kind: locution | concepts | ambiguous, phrase, together, cohesion, parts: [{term, docs}], sparse, concepts}.
    `concepts`: cada parte é um conceito do corpus (só aí a porteira oferece estudá-las separadas). None para uma
    palavra só, expressão booleana, termo do Thesaurus ou se a contagem falhar."""
    raw = (term or "").strip()
    if not raw or is_boolean(raw) or len(raw.split()) < 2:
        return None
    try:
        if use_thesaurus and not parts:
            from .thesaurus import service
            from .thesaurus.text import normalize_for_match

            th = service.current()
            whole = normalize_for_match(raw)
            if len(th) and (whole in th or th.resolve(whole)):
                return None  # termo do Thesaurus («dupla evolutiva»): já é um conceito
            parts = _thesaurus_parts(raw) or _segment(raw, sources)
        concepts = bool(parts)
        if not parts:
            parts = _content_words(raw)
        if not 2 <= len(parts) <= 4:
            return None
        out = _cohesion(raw, parts, sources)
    except ms.SERVICE_ERRORS:  # sem contagem, a porteira segue como antes
        log.warning("Coesão de %r indisponível", raw, exc_info=True)
        return None
    return {**out, "concepts": concepts}


# ---------- flexões de uma locução (o que o Thesaurus faz pelos seus termos, calculado no corpus) ----------

FORM_SAMPLE = 200  # parágrafos lidos por obra para achar as flexões
FORM_MAX = 6
_ACC = {"a": "[aáàâã]", "e": "[eéê]", "i": "[ií]", "o": "[oóôõ]", "u": "[uúü]", "c": "[cç]"}
_ENDINGS = "(?:a|o|e|as|os|es|s|is|ão|ões|ãos|ães)?"


def _fuzzy(text: str) -> str:
    """A palavra sem acento casando com qualquer acentuação («lucid» → l[uúü][cç]...)."""
    return "".join(_ACC.get(ch, re.escape(ch)) for ch in norm(text))


def _endings(word: str) -> str:
    """As terminações aceitas depois do radical: em -al/-el só o singular e o plural (consciencial, conscienciais),
    para o radical não casar com outra palavra («consciência»)."""
    return "(?:l|is)" if re.search(r"[aeiou]l$", norm(word.lower())) else _ENDINGS


def locution_forms(term: str, sources: list[str]) -> list[str]:
    """As flexões de uma locução que o corpus usa («conscin lúcida» → «conscins lúcidas», «conscin lúcido»): os
    parágrafos com as palavras abertas (radical*) mostram quais pares aparecem lado a lado; cada um é contado como
    frase nas obras e só fica o que existe. Para a locução fora do Thesaurus, que não tem essas formas registradas.
    A preposição varia com o artigo («recuperação de cons» → «recuperação dos cons»)."""
    try:
        return _locution_candidates(term, list(sources) or _all_ids())
    except ms.SERVICE_ERRORS:
        log.warning("Flexões de %r indisponíveis", term, exc_info=True)
        return []


def _locution_candidates(term: str, ids: list[str]) -> list[str]:
    """`locution_forms`, levantando a falha do serviço."""
    from .thesaurus.text import is_stopword, normalize_for_match

    toks = (term or "").split()
    content = [t for t in toks if not is_stopword(normalize_for_match(t))]
    if len(content) < 2 or len(toks) > 4 or is_boolean(term):
        return []
    parts = [LINK_PATTERN if norm(t) in LINKS else _fuzzy(t) if is_stopword(normalize_for_match(t))
             else _fuzzy(radicais.flexao(t)) + _endings(t) for t in toks]
    pat = re.compile(r"(?<!\w)" + r"[\s*_]+".join(parts) + r"(?!\w)", re.I)
    q = " & ".join(radicais.flexao(t) + "*" for t in content)
    pages = ms.map_io(lambda sid: corpus_gate.lingua.boolean_search(q, sid, FORM_SAMPLE).get("results") or [], ids)
    seen: Counter[str] = Counter()
    for rows in pages:
        for row in rows:
            for m in pat.finditer(str(row.get("text") or "")):
                seen[re.sub(r"[\s*_]+", " ", m.group(0)).lower()] += 1
    own, kept = norm(term), {}
    for f, _n in seen.most_common():  # a grafia mais frequente de cada forma (com acento, em geral)
        if norm(f) != own:
            kept.setdefault(norm(f), f)
    cands = list(kept.values())[:FORM_MAX * 2]
    if not cands:
        return []
    totals = {f: sum(ms.map_io(lambda sid, f=f: count(f'"{f}"', sid), ids)) for f in cands}
    return [f for f in sorted(cands, key=lambda f: -totals[f]) if totals[f] > 0][:FORM_MAX]


_UNIT_FORMS: dict[str, list[str]] = {}
_UNIT_LOCK = threading.Lock()
UNIT_CACHE_MAX = 512


def unit_forms(term: str) -> list[str]:
    """As formas da locução no corpus todo que são flexões dela (`locution_forms`, guardadas por termo: a porteira e a
    pesquisa leem o mesmo corpus). Vazio para uma palavra, expressão booleana ou se a busca falhar (o vazio de uma
    falha não fica guardado)."""
    key = norm(term)
    with _UNIT_LOCK:
        if key in _UNIT_FORMS:
            return list(_UNIT_FORMS[key])
    try:
        got = [f for f in _locution_candidates(term, _all_ids()) if is_inflection(term, f)]
    except ms.SERVICE_ERRORS:
        log.warning("Formas da locução %r indisponíveis", term, exc_info=True)
        return []
    with _UNIT_LOCK:
        if len(_UNIT_FORMS) >= UNIT_CACHE_MAX:
            _UNIT_FORMS.clear()
        _UNIT_FORMS[key] = got
    return list(got)


# ---------- a família da locução: expressões com a unidade, nunca palavras soltas ----------

FAMILY_MIN = 2  # parágrafos para uma expressão da família valer
FAMILY_MAX = 12
_CONNECTOR = r"(?:(?:d[eoa]s?|[oa]s?|n[oa]s?|pel[oa]s?|com|para|por)[\s*_]+)?"


def _content(term: str) -> list[str]:
    from .thesaurus.text import is_stopword, normalize_for_match

    return [t for t in (term or "").split() if not is_stopword(normalize_for_match(t))]


def _head_root(word: str) -> str:
    """O radical do núcleo da locução, para os derivados dele (recuperação → recuper: recuperar, autorrecuperação)."""
    w = norm(word)
    root = radicais.derivacional(w) or radicais.flexao(w)
    return root if len(root) >= 4 else w


def _word_alts(word: str) -> list[str]:
    """As formas de uma palavra do complemento: ela e as do Thesaurus (cons → megacons, neocons)."""
    return list(dict.fromkeys([word.lower(), *(f.lower() for f in concept_forms(word) if " " not in f)]))


def contains_unit(term: str, form: str) -> bool:
    """A forma traz a locução inteira: um derivado do núcleo e cada palavra do complemento (flexionada ou com
    prefixo: «recuperar os megacons» contém «recuperação de cons»; «período de recuperação», não)."""
    words = _content(term)
    toks = [norm(t) for t in re.split(r"[\s-]+", form or "") if t]
    if len(words) < 2 or len(toks) < 2:
        return False
    head, rest = _head_root(words[0]), words[1:]
    if not any(head in t for t in toks):
        return False
    return all(any(re.fullmatch(r"\w*" + re.escape(norm(radicais.flexao(w))) + r"\w{0,4}", t) for t in toks)
               for w in rest)


def is_fragment(term: str, form: str) -> bool:
    """Uma palavra solta tirada da locução (ou derivada de uma palavra dela): «recuperados» para «recuperação de
    cons». Busca o pedaço, não a expressão."""
    toks = [t for t in re.split(r"[\s-]+", (form or "").strip()) if t]
    if len(toks) != 1 or len(_content(term)) < 2:
        return False
    t = norm(toks[0])
    return any(_head_root(w) in t or norm(radicais.flexao(w)) == norm(radicais.flexao(t)) for w in _content(term))


def unit_only(term: str, forms: list[str]) -> list[str]:
    """As formas que uma locução aceita na busca: sem os fragmentos dela."""
    return [f for f in forms if not is_fragment(term, f)]


def locution_family(term: str, sources: list[str]) -> list[dict[str, Any]]:
    """A família da locução no corpus: expressões com um derivado do núcleo e o complemento em qualquer das suas
    formas («recuperar os cons», «recuperação de megacons», «recuperando os cons magnos»), contadas nas obras.
    [{form, docs}], as mais frequentes primeiro, sem a própria locução nem as flexões dela."""
    words = _content(term)
    if len(words) < 2 or len(words) > 4 or is_boolean(term):
        return []
    head = _head_root(words[0])
    alts = [_word_alts(w) for w in words[1:]]
    pieces = [r"\w*" + _fuzzy(head) + r"\w*"]
    for group in alts:
        pieces.append("(?:" + "|".join(_fuzzy(radicais.flexao(a)) + _endings(a) for a in group) + ")")
    tail = r"(?:[\s*_]+(?!(?:e|ou|que|de|do|da|em|no|na)\b)\w{4,})?"  # um qualificador («cons magnos»)
    pat = re.compile(r"(?<!\w)" + r"[\s*_]+".join(f"{_CONNECTOR}{p}" if i else p for i, p in enumerate(pieces))
                     + tail + r"(?!\w)", re.I)
    q = " & ".join([head + "*", *("(" + " | ".join(dict.fromkeys(radicais.flexao(a) + "*" for a in g)) + ")"
                                  for g in alts)])
    ids = list(sources) or _all_ids()
    try:
        pages = ms.map_io(lambda sid: corpus_gate.lingua.boolean_search(q, sid, FORM_SAMPLE).get("results") or [], ids)
    except ms.SERVICE_ERRORS:
        log.warning("Família da locução %r indisponível", term, exc_info=True)
        return []
    seen: Counter[str] = Counter()
    for rows in pages:
        for row in rows:
            for m in pat.finditer(str(row.get("text") or "")):
                seen[re.sub(r"[\s*_]+", " ", m.group(0)).strip().lower()] += 1
    own, kept = norm(term), {}
    for f, _n in seen.most_common():
        k = norm(f)
        if k != own and not is_inflection(term, f) and contains_unit(term, f):
            kept.setdefault(k, f)
    cands = list(kept.values())[:FAMILY_MAX * 3]
    if not cands:
        return []
    totals = {f: sum(ms.map_io(lambda sid, f=f: count(f'"{f}"', sid), ids)) for f in cands}
    ranked = sorted((f for f in cands if totals[f] >= FAMILY_MIN), key=lambda f: -totals[f])
    return [{"form": f, "docs": totals[f]} for f in _drop_extended(ranked)][:FAMILY_MAX]


def _drop_extended(forms: list[str]) -> list[str]:
    """Sem a forma que só estende outra mais frequente com uma palavra solta do texto («recuperar os cons
    simples»), a não ser que ela mesma seja frequente: a ordem já põe a mais curta e comum antes."""
    out: list[str] = []
    for f in forms:
        if not any(norm(f).startswith(norm(g) + " ") for g in out):
            out.append(f)
    return out


# ---------- entradas mistas: 3 ou 4 palavras que juntam uma locução e um conceito ----------


def _segment(raw: str, sources: list[str]) -> list[str] | None:
    """3 ou 4 palavras de conteúdo divididas em 2 ou 3 unidades seguidas, cada uma um termo do Thesaurus ou uma
    locução do corpus: «projeção consciente assistencial» → [«projeção consciente», «assistencial»]. Vale a divisão com
    menos unidades (e, no empate, a de frases mais frequentes). None se nenhuma divisão fechar."""
    from .thesaurus import service
    from .thesaurus.text import is_stopword, normalize_for_match

    toks = raw.split()
    pos = [i for i, t in enumerate(toks) if not is_stopword(normalize_for_match(t))]
    if not 3 <= len(pos) <= 4:
        return None
    th = service.current()
    ids = list(sources) or _all_ids()
    memo: dict[str, int] = {}

    def unit(group: str) -> int:
        """0 se não é unidade; senão um peso (parágrafos da frase, ou 1 para o termo de uma palavra)."""
        if group in memo:
            return memo[group]
        key = normalize_for_match(group)
        if " " not in group:
            w = 1 if th.resolve(key) else 0
        elif key in th or th.resolve(key):
            w = 10_000
        else:
            words = [t for t in group.split() if not is_stopword(normalize_for_match(t))]
            c = _cohesion(group, words, ids)
            w = c["phrase"] if c["kind"] == "locution" else 0
        memo[group] = w
        return w

    best: tuple[int, int, list[str]] | None = None
    for k in (1, 2):
        for cuts in combinations(range(1, len(pos)), k):
            bounds = [0, *cuts, len(pos)]
            groups = [" ".join(toks[pos[a]:pos[b - 1] + 1]) for a, b in zip(bounds, bounds[1:])]
            weights = [unit(g) for g in groups]
            if all(weights):
                score = (len(groups), -sum(weights))
                if best is None or score < best[:2]:
                    best = (*score, groups)
        if best:
            break
    return best[2] if best else None


# ---------- expressões irmãs de uma locução fora do Thesaurus ----------
# «livro dos credores» e «Enciclopédia dos Credores» são tipos da mesma ideia: o mesmo complemento com outro núcleo.
# O corpus as mostra nos parágrafos da palavra-chave (a palavra de conteúdo mais rara da frase).

SISTER_SAMPLE = 200  # parágrafos lidos por obra
SISTER_MIN = 3  # parágrafos para a expressão valer
SISTER_MAX = 8
_WORD = r"[A-Za-zÀ-ÿ]{4,}"


def key_word(term: str, sources: list[str]) -> str | None:
    """A palavra de conteúdo mais rara da frase nas obras (a que distingue: «credores», não «livro»)."""
    words = [w for w in _content_words(term) if len(w) >= 4]
    if len(words) < 2:
        return None
    ids = list(sources) or _all_ids()
    docs = {w: sum(ms.map_io(lambda sid, w=w: count(w, sid), ids)) for w in words}
    found = [w for w in words if docs[w] > 0]
    return min(found, key=lambda w: docs[w]) if found else None


def sister_phrases(term: str, sources: list[str]) -> list[dict[str, Any]]:
    """Expressões do corpus com a palavra-chave da frase: o mesmo complemento com outro núcleo («Enciclopédia dos
    Credores», kind «sister») e a palavra-chave qualificada («credores evolutivos», kind «qualified»), com os
    parágrafos de cada uma nas obras (no mínimo SISTER_MIN); as irmãs primeiro, das mais às menos frequentes."""
    from .thesaurus.text import is_stopword, normalize_for_match

    key = key_word(term, sources)
    if not key:
        return []
    ids = list(sources) or _all_ids()
    stem = radicais.flexao(key)
    kpat = _fuzzy(stem) + r"[a-zà-ÿ]*"
    left = re.compile(r"(?<!\w)(" + _WORD + r")\s+(de|do|da|dos|das)\s+(" + kpat + r")(?!\w)", re.I)
    right = re.compile(r"(?<!\w)(" + kpat + r")\s+(" + _WORD + r")(?!\w)", re.I)
    own = norm(term)
    own_words = {norm(w) for w in term.split()}

    def rows(sid: str) -> list[str]:
        try:
            return [str(r.get("text") or "") for r in corpus_gate.lingua.boolean_search(stem + "*", sid, SISTER_SAMPLE).get("results") or []]
        except ms.SERVICE_ERRORS:
            log.warning("Amostra de %r em %s indisponível", stem, sid, exc_info=True)
            return []

    texts = [t.replace("*", "") for rs in ms.map_io(rows, ids) for t in rs]
    docs: dict[tuple[str, str], set[int]] = {}
    shown: dict[tuple[str, str], Counter[str]] = {}

    def add(kind: str, phrase: str, i: int) -> None:
        k = (kind, norm(phrase))
        docs.setdefault(k, set()).add(i)
        shown.setdefault(k, Counter())[phrase] += 1

    for i, t in enumerate(texts):
        for m in left.finditer(t):
            head = m.group(1)
            if not is_stopword(normalize_for_match(head)) and norm(head) not in own_words:
                add("sister", f"{head} {m.group(2).lower()} {m.group(3)}", i)
        for m in right.finditer(t):
            adj = m.group(2)
            if not is_stopword(normalize_for_match(adj)) and norm(adj) not in own_words:
                add("qualified", f"{m.group(1)} {adj}", i)
    out = [{"term": shown[k].most_common(1)[0][0], "kind": k[0], "docs": len(where)}
           for k, where in docs.items() if len(where) >= SISTER_MIN and k[1] != own]
    out.sort(key=lambda x: (x["kind"] != "sister", -x["docs"]))
    return out[:SISTER_MAX]


def phrase_display(term: str, sources: list[str]) -> tuple[str, int]:
    """A frase como o corpus a escreve («Livro dos Credores») e os parágrafos dela nas obras (vazio = todas)."""
    ids = list(sources) or _all_ids()
    q = '"' + term.strip() + '"'
    docs = sum(ms.map_io(lambda sid: count(q, sid), ids))
    pat = re.compile(r"(?<!\w)" + r"\s+".join(_fuzzy(w) for w in term.split()) + r"(?!\w)", re.I)
    seen: Counter[str] = Counter()
    for sid in ids:
        if docs == 0:
            break
        try:
            rows = corpus_gate.lingua.occurrences(term, sid, 5, "bm25").get("results") or []
        except ms.SERVICE_ERRORS:
            log.warning("Grafia de %r em %s indisponível", term, sid, exc_info=True)
            continue
        for r in rows:
            seen.update(m.group(0) for m in pat.finditer(str(r.get("text") or "").replace("*", "")))
    # a mais frequente; no empate, a de maiúscula (nome próprio de obra, técnica: «Livro dos Credores»)
    best = max(seen, key=lambda w: (seen[w], w[:1].isupper())) if seen else term
    return best, docs
