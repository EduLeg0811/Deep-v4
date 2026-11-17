"""Família pelo radical na porteira (1.5.000): as palavras do corpus formadas pelo radical do termo (com prefixo e
sufixo), agrupadas por lema e conferidas no sentido.

O radical vem da família léxica (`family.build`: o sufixo de derivação tirado, decantação → decant-) e as palavras, do
vocabulário do corpus inteiro, além das que o tesauro conhece. A forma, sozinha, traz homônimos: no corpus, «decantar o
paracérebro» é a mesma ideia de «decantação», mas «a tão decantada maternidade» é exaltada. Por isso, cada lema que só o
corpus conhece passa por uma pergunta à Decisions API com um trecho em que aparece. O de outro sentido (ou não
conferido) volta marcado, e a porteira o mostra fora da busca, para a pessoa decidir.
"""
from __future__ import annotations

import logging
import threading
from typing import Any

from . import mainserver as ms
from .textutil import is_inflection, norm, plain

log = logging.getLogger("deepresearch.radical")

GROUPS_MAX = 16    # lemas devolvidos
SNIPPET = 240      # caracteres do trecho que vai à pergunta
SAME_MIN = 0.5     # probabilidade de «a mesma ideia» para o lema entrar marcado

_TAILS = ("", "a", "o", "as", "os", "s", "es")  # gênero e número: o que junta as flexões num lema

_lock = threading.Lock()
_cache: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {}


def lemmas(term: str, members: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Os membros da família agrupados por lema: as flexões juntas (decantada, decantados → decantad-), cada grupo
    com a forma de mais parágrafos à frente e as demais em `variants`. Fora: a cabeça, as flexões do próprio termo e as
    junções com outra palavra (compostos)."""
    from .family import _stem

    head = norm(term)
    head_pre = next((tuple(m.get("prefixes") or ()) for m in members if m.get("head") or m.get("form") == head), ())
    groups: dict[str, dict[str, Any]] = {}
    for m in members:
        f = str(m.get("form") or "")
        if not f or m.get("head") or f == head or is_inflection(head, f) or m.get("kind") == "composto":
            continue
        key = _stem(f)
        if f[len(key):] not in _TAILS:  # «decantare» (latim) não é flexão de «decantar»: grupo próprio
            key = f
        if key == _stem(head):
            continue
        pre = tuple(m.get("prefixes") or ())
        same_pre = bool(head_pre) and pre[:len(head_pre)] == head_pre
        g = groups.setdefault(key, {"forms": [], "docs": 0, "corpus": False, "kind": m.get("kind"), "same_pre": False})
        g["forms"].append((f, int(m.get("docs") or 0), str(m.get("term") or f)))
        g["docs"] += int(m.get("docs") or 0)
        g["corpus"] = g["corpus"] or bool(m.get("fromCorpus"))
        g["same_pre"] = g["same_pre"] or same_pre
    out = []
    for g in sorted(groups.values(), key=lambda x: (not x["same_pre"], -x["docs"]))[:GROUPS_MAX]:
        g["forms"].sort(key=lambda x: -x[1])
        lead = g["forms"][0]
        out.append({"form": lead[2], "key": lead[0], "variants": [x[2] for x in g["forms"][1:]], "docs": g["docs"],
                    "kind": g["kind"], "fromCorpus": g["corpus"]})
    return out


SNIPPETS = 2  # trechos por forma na pergunta
POOL = 10  # parágrafos lidos por forma para achar o trecho com o termo junto


def has_words(text: str, phrase: str) -> bool:
    """`phrase` como palavras inteiras em `text` (sem acento nem caixa)."""
    p = norm(phrase)
    return bool(p) and f" {p} " in f" {norm(text)} "


def snippets(form: str, term: str, sources: list[str]) -> list[str]:
    """Até SNIPPETS trechos do corpus com `form`: primeiro o parágrafo em que ela aparece junto do termo (o que melhor
    mostra a relação entre os dois), depois os mais característicos dela (BM25). 1.5.033: com um trecho só, a
    conferência se enganava («cosmoetificador» e «autoconscienciometrológico» lidos fora do sentido)."""
    from .neology import around

    try:
        rows = ms.occurrences_multi(form, sources, POOL, "bm25").get("results") or []
    except Exception:  # noqa: BLE001
        log.warning("Trechos de %r indisponíveis", form, exc_info=True)
        return []
    # 1.5.033: só o parágrafo que traz a forma no texto (a busca acha também pelos metadados: «primeiro sentido.»
    # vinha como trecho de «autoconscienciometrológico», e a conferência julgava sem evidência)
    key = norm(form)
    texts = [t for t in (plain(r.get("text") or "") for r in rows) if t and key in norm(t)]
    together = next((t for t in texts if has_words(t, term)), None)
    picked = list(dict.fromkeys([*([together] if together else []), *texts]))[:SNIPPETS]
    return [around(t, [term, *form.split()], SNIPPET) for t in picked]


_snippets = snippets  # o nome que a conferência usa (os testes o trocam)


def check_sense(term: str, groups: list[dict[str, Any]], sources: list[str], context: str = "") -> None:
    """Põe `sense` em cada lema que só o corpus conhece: «same» (a mesma ideia do termo, em outra classe ou com
    prefixo), «other» (homônimo, outro sentido) ou «unknown» (sem trecho ou sem a Decisions API). O que o tesauro
    conhece é termo da Conscienciologia da mesma família: «same» sem a pergunta."""
    ask = [g for g in groups if g.get("fromCorpus")]
    for g in groups:
        if not g.get("fromCorpus"):
            g["sense"] = "same"
    if not ask:
        return
    got = ms.map_io(lambda g: _snippets(g["key"], term, sources), ask)
    questions, idx = [], []
    for i, (g, sn) in enumerate(zip(ask, got)):
        g["snippet"] = sn[0] if sn else ""
        if not sn:
            g["sense"] = "unknown"
            continue
        idx.append(i)
        listed = "\n".join(f"{k}. «{x}»" for k, x in enumerate(sn, start=1))
        # a pergunta compara os significados (a de «a mesma palavra em outra classe?» dizia sim ao homônimo: o
        # particípio «decantada», de exaltar, é a mesma forma de «decantar», de depurar). 1.5.033: até dois trechos,
        # o primeiro com o termo junto; e a pergunta é a do campo de ideia, não a do sinônimo: «o mesmo significado»
        # reprovava o derivado legítimo («silêncio cosmoetificador»: o que torna cosmoético), e «formada a partir da
        # mesma ideia… com sufixo» aprovava o homônimo pela grafia («decantada», exaltada). Medida em 7 casos
        # conhecidos (homônimos e derivados), esta redação acertou todos
        questions.append({"type": "predicate", "name": f"r{i}", "instructions": (
            "Ignore a grafia e a etimologia: compare só o que as palavras SIGNIFICAM. Nos trechos abaixo, o significado "
            f"de «{g['form']}» pertence ao MESMO CAMPO DE IDEIA que «{term}» tem no trecho de referência (a mesma ação "
            "ou ideia, quem a faz, o que a produz, a sua falta ou o seu estudo)? Responda não se nos trechos a palavra "
            "significa outra coisa sem ligação com essa ideia (homônimo: a mesma grafia de outra palavra), se é de outra "
            f"língua ou de expressão fixa.\n{listed}")})
    if not questions:
        return
    base = f"Termo pesquisado: «{term}»." + (f" Sentido dele no corpus (trecho de referência): «{context}»" if context else "")
    try:
        answers = ms.decide(base, questions, timeout=ms.DECISIONS_FAST)
    except Exception:  # noqa: BLE001
        log.warning("Conferência do sentido pelo radical indisponível", exc_info=True)
        answers = [{} for _ in questions]
    for i, ans in zip(idx, answers):
        prob = ans.get("probability") if isinstance(ans, dict) else None
        ask[i]["sense"] = "unknown" if not isinstance(prob, (int, float)) else "same" if prob >= SAME_MIN else "other"


def options(term: str, sources: list[str]) -> dict[str, Any]:
    """{"root", "rootDisplay", "groups"}: a família pelo radical para a porteira, com o sentido conferido; vazio se a
    família não sair (termo fora do tesauro, sem o MainServer)."""
    key = (norm(term), tuple(sorted(sources)))
    with _lock:
        if key in _cache:
            return _cache[key]
    from . import family

    try:
        fam = family.build(term, sources)
    except Exception:  # noqa: BLE001
        log.warning("Família pelo radical indisponível para %r", term, exc_info=True)
        return {"root": "", "groups": []}
    if not fam.get("found"):
        return {"root": "", "groups": []}
    groups = [g for g in lemmas(term, fam.get("members") or []) if g["docs"] > 0]
    context = ""
    if any(g.get("fromCorpus") for g in groups):
        from .rare import corpus_excerpts

        got = corpus_excerpts(term, sources, n=1, chars=SNIPPET)
        context = got[0] if got else ""
    check_sense(term, groups, sources, context)
    out = {"root": fam.get("root") or "", "rootDisplay": fam.get("rootDisplay") or "", "groups": groups}
    with _lock:
        if len(_cache) > 64:
            _cache.clear()
        _cache[key] = out
    return out


def family_note(term: str, entries: list[dict[str, Any]]) -> str:
    """1.5.001: para a lente dos cards, as formas da família que entraram na base (as da camada «familia»), com os
    parágrafos de cada uma. Sem a nota, os cards tomavam «decantar o paracérebro» por outra palavra e deixavam os trechos
    de lado (medição da 1.5.000, memorial seção 7.23). A que só muda de classe (o verbo, o adjetivo: começa pelo
    radical) é a mesma ideia; a prefixada é da mesma família, mas o prefixo muda o alcance, e a diferença se diz."""
    from collections import Counter

    from .family import _morph_base, parse_prefixes, root_of

    got: Counter = Counter()
    shown: dict[str, str] = {}
    for e in entries:
        it = e.get("item") or {}
        f = str(it.get("form") or "").strip()
        if it.get("layer") == "familia" and f:
            got[norm(f)] += 1
            shown.setdefault(norm(f), f)
    if not got:
        return ""
    try:  # a grafia com acento (as formas do tesauro vêm sem: «autodecantacao» → «autodecantação»)
        from .family import _known_words, display

        known = _known_words()
        shown = {k: display(k, norm(term), term.lower(), known) if v == k else v for k, v in shown.items()}
    except Exception:  # noqa: BLE001
        pass
    words = [w for w in norm(term).split() if len(w) >= 5] or norm(term).split()
    head_w = words[0] if words else ""
    base_w = head_w
    try:
        from .thesaurus import service

        if head_w:
            base_w = _morph_base(head_w, service.current())
    except Exception:  # noqa: BLE001
        pass
    root = root_of(base_w, []) if base_w else ""
    head_pre = tuple(parse_prefixes(head_w[:head_w.find(root)], root) or ()) if root and base_w != head_w and root in head_w else ()
    if head_pre:
        same = [k for k in got if root in k and tuple(parse_prefixes(k[:k.find(root)], root) or ()) == head_pre]
    else:
        same = [k for k in got if root and k.startswith(root)]
    pref = [k for k in got if k not in same]
    def say(ks: list[str]) -> str:
        return ", ".join(f"«{shown[k]}» ({got[k]} {'parágrafo' if got[k] == 1 else 'parágrafos'})" for k in ks)
    parts = []
    if same:
        parts.append(f"{say(same)}: a mesma ideia de «{term}» em outra classe de palavra (a especialidade, o adjetivo, "
                     "o verbo, o particípio); os trechos delas fazem parte do tema: trate-os como trechos do termo")
    if pref:
        parts.append(f"{say(pref)}: da mesma família, com um prefixo que muda o alcance; os trechos fazem parte do "
                     "tema: trate-os junto com o termo, dizendo a diferença quando o corpus a disser")
    return "\n\nFORMAS DA MESMA FAMÍLIA NA BASE: " + "; ".join(parts) + "."
