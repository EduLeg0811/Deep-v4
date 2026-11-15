"""Porteira ortográfica: corrige a grafia do termo digitado antes de a pesquisa começar.

Mesmo desenho do LexiCons, em duas etapas: (1) Decisions API, uma pergunta fechada e quase sem custo;
(2) só se houver o que corrigir, uma chamada estruturada ao LLM. Qualquer falha devolve o termo intacto.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from typing import Any

from . import mainserver as ms
from .config import DEFAULTS, effort_for, role_model
from .run_common import FAMILY_MAX
from .textutil import is_boolean, norm

log = logging.getLogger("deepresearch.speller")

MAX_WORDS = 8  # acima disso não é um termo, é uma frase: segue como digitada
DEADLINE = 8.0  # s: a pesquisa não espera a porteira além disso
MIN_SIMILARITY = 0.6  # uma correção de grafia se parece com o original; outra coisa é troca de termo
MAX_LEN = 120  # limite do termo na API de pesquisa
# ContextPool: leva às threads o modo do cache da Decisions que o pedido marcou (main.check_term)
_pool = ms.ContextPool(max_workers=4, thread_name_prefix="speller")

GUIDE = """Você é um corretor ortográfico para uma pesquisa na terminologia da Conscienciologia e no português geral.
Corrija apenas grafia: erro de digitação, letras trocadas ou omitidas, acentuação, cedilha, hifenização indevida.
Nunca traduza, nunca troque por sinônimo e nunca mude o conceito. Grafias canônicas e variantes aceitas não se corrigem.
Neologismos da Conscienciologia aglutinam sem hífen: "auto-pesquisa" -> "autopesquisa", "para-percepção" -> "parapercepção", "cosmo-ética" -> "cosmoética".
Acrônimos em -éxis: "morex" -> "moréxis", "proex" -> "proéxis", "invex" -> "invéxis", "recex" -> "recéxis", "duplex" -> "dupléxis", "grupex" -> "grupéxis".
Outras grafias canônicas: "teneps"/"teneppes" -> "tenepes", "rezoma"/"resoma" -> "ressoma", "olossoma" -> "holossoma", "dezoma"/"desoma" -> "dessoma", "parpsiquismo" -> "parapsiquismo", "holomemoria" -> "holomemória", "projeçiologia" -> "projeciologia".
Se a grafia já estiver correta, devolva o termo exatamente como veio."""

SCHEMA = {
    "type": "object",
    "properties": {
        "termo": {"type": "string", "description": "O termo com a grafia correta, sem aspas nem pontuação final; igual ao original se já estava correto."},
        "corrigido": {"type": "boolean", "description": "Verdadeiro só se a grafia original tinha erro."},
        "motivo": {"type": "string", "description": "Explicação curta do ajuste (ex.: 'Acrônimo canônico: moréxis'). Vazio se não houve correção."},
    },
    "required": ["termo", "corrigido", "motivo"],
    "additionalProperties": False,
}


def _known_spelling(raw: str) -> bool:
    """O termo (ou cada palavra dele) está escrito exatamente como um termo-cabeça do tesauro, que sai
    dos títulos das obras e do glossário: grafia canônica, não precisa perguntar à IA. A comparação é
    sensível a acento (cosmoetica ≠ cosmoética), que é justamente o que a porteira corrige."""
    try:
        from .thesaurus import service
        from .thesaurus.text import is_stopword, normalize_for_match

        th = service.current()
        if not len(th):
            return False

        def canonical(text: str) -> bool:
            entry = th.get(normalize_for_match(text))
            return bool(entry) and str(entry["term"]).casefold() == text.casefold()

        if canonical(raw):
            return True
        words = raw.split()
        return len(words) > 1 and all(canonical(w) or is_stopword(normalize_for_match(w)) for w in words)
    except Exception:  # noqa: BLE001  (sem tesauro, vale o caminho normal)
        return False


def _match_case(typed: str, canon: str) -> str:
    """A grafia do corpus na caixa do que foi digitado: «assedio» → «assédio», «Assedio» → «Assédio»; sigla fica."""
    if canon.isupper():
        return canon
    if len(typed) > 1 and typed.isupper():
        return canon.upper()
    if typed[:1].islower():
        return canon.lower()
    return canon[:1].upper() + canon[1:]


def _corpus_spelling(raw: str) -> str | None:
    """A grafia do termo-cabeça do tesauro quando o digitado difere dela só por acento ou caixa («assedio» →
    «assédio»): correção sem IA, que pode deixar passar (o corpus também traz grafias sem acento). Em termo de
    várias palavras, cada uma precisa ser termo-cabeça ou palavra vazia. None se não houver o que corrigir."""
    if not raw or is_boolean(raw) or len(raw.split()) > MAX_WORDS:
        return None
    try:
        from .thesaurus import service
        from .thesaurus.text import is_stopword, normalize_for_match

        th = service.current()
        if not len(th):
            return None
        out: list[str] = []
        for w in raw.split():
            n = normalize_for_match(w)
            entry = th.get(n)
            canon = str(entry["term"]) if entry else ""
            if canon and " " not in canon and norm(canon) == norm(w):
                out.append(_match_case(w, canon))
            elif is_stopword(n):
                out.append(w)
            else:
                return None
        fixed = " ".join(out)
        return fixed if fixed.casefold() != raw.casefold() else None  # só caixa («ev» → «EV») não é correção
    except Exception:  # noqa: BLE001  (sem tesauro, vale o caminho normal)
        return None


def check(term: str, st: dict[str, Any] | None = None) -> dict[str, Any]:
    """{"term", "original", "changed", "reason"}; `term` é o que deve ser pesquisado. Nunca passa de
    DEADLINE segundos: se a IA demorar, a pesquisa segue com o termo como foi digitado."""
    raw = (term or "").strip()
    keep = {"term": raw, "original": raw, "changed": False, "reason": ""}
    fixed = _corpus_spelling(raw)
    if fixed:
        return {"term": fixed, "original": raw, "changed": True, "reason": "grafia registrada no corpus"}
    if raw and _known_spelling(raw):
        return keep  # grafia canônica: nem pergunta à IA
    try:
        return _pool.submit(_check, raw, keep, st).result(timeout=DEADLINE)
    except FuturesTimeout:
        log.warning("Porteira ortográfica passou de %.0f s; seguindo com o termo digitado", DEADLINE)
        return keep


MAX_GLOSSARY_OPTIONS = 3  # outras entradas do glossário oferecidas além da principal
MAX_SYNONYMS = 4  # sinônimos do corpus oferecidos
SYN_DEADLINE = 7.0
NOTE_LEN = 220

SYN_GUIDE = """Você conhece a terminologia da Conscienciologia (obra de Waldo Vieira).
Dado um termo, liste sinônimos estritos usados NO CORPUS DA CONSCIENCIOLOGIA: a forma por extenso de uma sigla ou acrônimo (e vice-versa), neologismos equivalentes, variantes consagradas e a forma latina. Exemplo: "Comunex" -> "Comunidade Extrafísica"; "Serenão" -> "Homo sapiens serenissimus".
Nunca dê sinônimos da língua comum, termos apenas relacionados, derivados, subtipos nem hiperônimos. Se não houver sinônimo conscienciológico seguro, devolva a lista vazia. No máximo 6 itens, sem repetir o termo."""

SYN_SCHEMA = {
    "type": "object",
    "properties": {"sinonimos": {"type": "array", "items": {"type": "string"}}},
    "required": ["sinonimos"],
    "additionalProperties": False,
}


def _in_corpus(cand: str, version: str = "active") -> bool:
    """O candidato existe como termo do corpus: cabeça do tesauro ou entrada do glossário com esse mesmo nome."""
    try:
        from .thesaurus import service
        from .thesaurus.text import normalize_for_match

        th = service.current()
        if len(th) and th.resolve(normalize_for_match(cand)) is not None:
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        ctx = ms.term_context(cand, version=version)
        return bool(ctx.get("has_cons_meaning")) and norm(str(ctx.get("matched_term") or "")) == norm(cand)
    except Exception:  # noqa: BLE001
        log.warning("Glossário de %r indisponível (grafia)", cand, exc_info=True)
        return False


def corpus_synonyms(term: str, version: str = "active", st: dict[str, Any] | None = None) -> list[str]:
    """Sinônimos do termo na terminologia da Conscienciologia, só os que existem no corpus (a IA sugere, o corpus
    confirma). Qualquer falha devolve lista vazia."""
    raw = (term or "").strip()
    if not raw or is_boolean(raw) or len(raw.split()) > MAX_WORDS:
        return []
    model, effort = role_model(st or {}, "corretor")
    try:
        out = json.loads(ms.llm(SYN_GUIDE, raw, model=model, effort=effort, verbosity="low",
                                max_output_tokens=200, response_schema=SYN_SCHEMA, hedge_after=5.0))
        cands = [str(x).strip().strip("\"'“”.") for x in out.get("sinonimos") or []]
    except Exception:  # noqa: BLE001
        log.warning("Sinônimos do corpus indisponíveis", exc_info=True)
        return []
    seen, picked = {norm(raw)}, []
    for c in cands:
        if c and len(c) <= MAX_LEN and norm(c) not in seen:
            seen.add(norm(c))
            picked.append(c)
    if not picked:
        return []
    with ThreadPoolExecutor(max_workers=len(picked)) as ex:
        ok = list(ex.map(lambda c: _in_corpus(c, version), picked))
    return [c for c, good in zip(picked, ok) if good][:MAX_SYNONYMS]


_NUMBERED = re.compile(r"^\s*\d+\s*[.)\-–—:]?\s+")


def _tidy(term: str) -> str:
    """O nome de uma entrada como termo: sem hífen invisível, sem a numeração de título de capítulo («288. ») e,
    se vier todo em maiúsculas (título de obra), na caixa normal. Sigla de uma palavra só (EV) fica."""
    t = _NUMBERED.sub("", str(term or "").replace("­", "")).strip()
    if " " in t and t.isupper():
        t = t[:1] + t[1:].lower()
    return t


def glossary_choice(term: str, synonyms: list[str] | None = None, mode: str = "canonical", version: str = "active") -> dict[str, Any] | None:
    """Quando o corpus conhece o termo sob outra forma, devolve as opções para o usuário escolher; senão, None.
    Glossário: sursum -> Sursum Conscientia; energia -> Energia Consciencial Gasta. Sinônimos do corpus
    (`synonyms`): comunex -> Comunidade Extrafísica. Diferença só de acento, caixa ou pontuação não conta: é o
    mesmo termo. `mode` é o do glossário nos Ajustes (ver glossary.py): «off» não o consulta; «canonical» ignora as
    entradas redigidas pela IA e mostra as contextuais (não conferidas no corpus) só como sugestão, marcada
    `contextual`, sem a definição: a porteira as oferece e o termo digitado segue como padrão (ver
    `check_with_glossary`). É só uma escolha de termo: o sentido usado na pesquisa continua sujeito ao modo.
    Qualquer falha devolve None (a pesquisa segue)."""
    from . import glossary
    raw = (term or "").strip()
    if not raw or is_boolean(raw) or len(raw.split()) > MAX_WORDS:
        return None
    clean = _tidy
    options: list[dict[str, Any]] = []
    seen = {norm(raw)}
    try:
        # os nomes das entradas valem como sugestão em qualquer modo: consulta o glossário completo
        ctx = glossary.admit(ms.term_context(raw, mode="full", version=version), "full") if mode != "off" else {}
    except Exception:  # noqa: BLE001
        log.warning("Glossário indisponível para a escolha do termo", exc_info=True)
        ctx = {}
    literal = glossary.literal_verified(ctx)
    if mode == "canonical" and not literal and glossary.kind(ctx) == "ia":
        ctx = {}  # redação da IA: nem como sugestão
    contextual = mode == "canonical" and not literal
    main = clean(ctx.get("matched_term")) if glossary.usable(ctx) else ""
    if main and norm(main) != norm(raw):
        note = str(ctx.get("context") or "").replace("­", "").strip() if not contextual else ""
        # o glossário abre com uma frase padrão; interessa a definição que vem depois dela
        note = re.sub(r"^.*?Definição conceitual representativa \([^)]*\):\s*\.?\s*", "", note, flags=re.S).replace("*", "").strip()
        note = (note[:NOTE_LEN].rsplit(" ", 1)[0] + "…") if len(note) > NOTE_LEN else note
        options.append({"term": main, "note": note, "recommended": True, "kind": "glossary",
                        **({"contextual": True} if contextual else {})})
        seen.add(norm(main))
        for t in ctx.get("related_terms") or []:
            t = clean(t)
            if t and norm(t) not in seen and len(options) <= MAX_GLOSSARY_OPTIONS:
                seen.add(norm(t))
                options.append({"term": t, "note": "", "recommended": False, "kind": "glossary",
                                **({"contextual": True} if contextual else {})})
    syn_opts = []
    for t in synonyms or []:
        if norm(t) not in seen:
            seen.add(norm(t))
            syn_opts.append({"term": t, "note": "", "recommended": False, "kind": "synonym"})
    # um sinônimo do corpus vale mais que uma entrada só parecida do glossário (comunex -> Comunexologia);
    # mas se o próprio termo do glossário é um dos sinônimos, ele segue na frente, com a sua nota
    if syn_opts and not (main and norm(main) in {norm(x) for x in synonyms or []}):
        options = syn_opts + options
    else:
        options += syn_opts
    if not options:
        return None
    for i, opt in enumerate(options):
        opt["recommended"] = i == 0
    return {"original": raw, "options": options}


_CONNECTORS = re.compile(r"\s+(?:e|x|versus|vs\.?)\s+|\s*[,;]\s*|\s+\+\s+", re.I)
MAX_CONCEPTS = 4
MAX_CONCEPT_WORDS = 4


def split_concepts(term: str) -> list[str]:
    """«Paradireito e Cosmoética» -> ["Paradireito", "Cosmoética"]. Só separa pelo conector (e, x, versus, vírgula,
    +); não diz se cada parte é mesmo um conceito (ver `multi_concepts`). Expressão booleana não se separa."""
    raw = (term or "").strip()
    if not raw or is_boolean(raw):
        return [raw]
    parts = [p.strip(" .") for p in _CONNECTORS.split(raw) if p and p.strip(" .")]
    seen: set[str] = set()
    uniq = [p for p in parts if not (norm(p) in seen or seen.add(norm(p)))]
    if not 2 <= len(uniq) <= MAX_CONCEPTS or any(len(p) < 2 or len(p.split()) > MAX_CONCEPT_WORDS for p in uniq):
        return [raw]
    return uniq


def _is_concept(text: str, version: str = "active") -> bool:
    """Termo do corpus: cabeça do tesauro ou entrada do glossário."""
    try:
        from .thesaurus import service
        from .thesaurus.text import normalize_for_match

        th = service.current()
        if len(th) and th.resolve(normalize_for_match(text)) is not None:
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        return bool(ms.term_context(text, version=version).get("has_cons_meaning"))
    except Exception:  # noqa: BLE001
        log.warning("Glossário de %r indisponível (conceito)", text, exc_info=True)
        return False


def multi_concepts(term: str, version: str = "active") -> list[str] | None:
    """Os conceitos da consulta quando ela reúne dois ou mais («Paradireito e Cosmoética»); None se for um só.
    Cada parte precisa ser um termo do corpus e a frase inteira não pode ser, ela mesma, um termo conhecido
    (há termos que levam «e» no nome)."""
    parts = split_concepts(term)
    if len(parts) < 2:
        return None
    try:
        with ThreadPoolExecutor(max_workers=len(parts) + 1) as ex:
            whole = ex.submit(_is_concept, term, version)
            known = list(ex.map(lambda p: _is_concept(p, version), parts))
            if whole.result():
                return None
    except Exception:  # noqa: BLE001
        log.warning("Leitura dos conceitos de %r indisponível", term, exc_info=True)
        return None
    return parts if all(known) else None


SAME_MIN = 0.5  # abaixo disso, nenhuma opção é o mesmo conceito: o termo digitado vem primeiro


def _same_q(typed: str, option: str) -> str:
    # redação testada: a versão com exemplos e «e não um termo mais específico…» dava FALSO até para siglas
    return (f"Na terminologia da Conscienciologia, «{typed}» e «{option}» designam o mesmo conceito (uma é sigla, "
            "abreviação, sinônimo ou grafia da outra)?")


def rank_choice(choice: dict[str, Any]) -> dict[str, Any]:
    """Ordena as opções pela probabilidade (Decisions API, uma pergunta por opção, ~1 s) de serem o mesmo conceito
    do que foi digitado. Se nenhuma for, o digitado vem primeiro (`typedFirst`). Falha: a ordem fica como veio."""
    typed, options = choice["original"], choice["options"]
    try:
        answers = ms.decide("Pesquisa terminológica no corpus da Conscienciologia, considerando todos os autores.",
                            [{"type": "predicate", "name": f"o{i}", "instructions": _same_q(typed, o["term"])}
                             for i, o in enumerate(options)], timeout=6)
        by = {a.get("name"): a.get("probability") for a in answers if isinstance(a, dict)}
        probs = {o["term"]: float(by[f"o{i}"]) for i, o in enumerate(options) if isinstance(by.get(f"o{i}"), (int, float))}
    except Exception:  # noqa: BLE001
        log.warning("Escolha da forma pela Decisions API indisponível; ordem mantida", exc_info=True)
        return choice
    if not probs:
        return choice
    ranked = sorted(options, key=lambda o: -probs.get(o["term"], 0.0))  # estável: empate mantém a ordem anterior
    for i, o in enumerate(ranked):
        o["recommended"] = i == 0
        o["fit"] = round(probs.get(o["term"], 0.0), 3)
    out = {**choice, "options": ranked, "ranked": True}
    if ranked[0]["fit"] < SAME_MIN:
        out["typedFirst"] = True
    return out


def cohesion_of(term: str, sources: list[str], parts: list[str] | None) -> dict[str, Any] | None:
    """Locução, conceitos ou ambíguo, pelas contagens nas obras (ver compound.classify); None se não se aplica."""
    from .compound import classify

    return classify(term, sources, parts)


def check_with_glossary(term: str, mode: str = "canonical", version: str = "active", porteira: str = "variantes",
                        sources: list[str] | None = None, interpret_query: bool = False,
                        st: dict[str, Any] | None = None) -> dict[str, Any]:
    """Porteira ortográfica + escolha (glossário e sinônimos do corpus) sobre o termo já corrigido; a ordem das
    opções é decidida pela Decisions API (`rank_choice`). `porteira` (Ajustes › Busca nas obras): «grafia» só
    corrige; «variantes» também oferece o glossário e os sinônimos; «auto» ainda devolve em `auto` a lista completa
    de termos (ver `auto_terms`), em que o usuário escolhe o termo-cabeça e o conjunto de busca. `interpret_query`:
    a IA lê o que a consulta pede (`plan`, ver interpret.plan). `st`: os Ajustes com os modelos da porteira (corretor e
    leitura da consulta)."""
    from . import interpret

    # a leitura da consulta pela IA corre em paralelo com o resto da porteira (ver interpret)
    reading = (_pool.submit(interpret.read, term, *role_model(st or {}, "leitura")) if interpret_query and porteira != "grafia" and interpret.wants(term)
               else None)
    out = check(term, st)
    out["presence"] = presence(out["term"], sources or [])
    if porteira == "grafia" or is_boolean(out["term"]):
        out["glossary"] = None
        out["multi"] = None
        return out
    fut = _pool.submit(corpus_synonyms, out["term"], version, st)  # em paralelo com a consulta ao glossário
    try:
        syn = fut.result(timeout=SYN_DEADLINE)
    except FuturesTimeout:
        log.warning("Sinônimos do corpus passaram de %.0f s; seguindo sem eles", SYN_DEADLINE)
        syn = []
    choice = glossary_choice(out["term"], syn, mode, version)
    g = rank_choice(choice) if choice else None
    if g and g["options"][0].get("contextual"):
        # a primeira opção é uma entrada contextual (não conferida no corpus): o digitado segue como padrão
        g = {**g, "typedFirst": True, "typedReason": "contextual"}
    out["glossary"] = g
    parts = multi_concepts(out["term"], version)
    # o corpus diz se as palavras são uma locução ou conceitos que só andam juntos (compound.classify): com conector,
    # as contagens acompanham a pergunta; sem conector, conceitos que o corpus não junta numa frase também perguntam
    coh = cohesion_of(out["term"], sources or [], parts)
    out["cohesion"] = coh
    if parts:
        out["multi"] = {"parts": parts, "cohesion": coh}
    elif coh and coh.get("concepts") and (coh["kind"] in ("concepts", "ambiguous") or coh.get("borderline")):
        # a locução por pouco (coesão a menos de NEAR do corte) também pergunta: a decisão fica com o usuário
        parts = [p["term"] for p in coh["parts"]]
        out["multi"] = {"parts": parts, "cohesion": coh, "joined": True}
    else:
        out["multi"] = None
    out["plan"] = None
    if reading is not None:
        try:
            out["plan"] = interpret.plan(reading.result(timeout=interpret.DEADLINE), term, coh)
            if out["plan"] and out["plan"]["mode"] == "relation":
                n = out["plan"]["together"] = interpret.together(out["plan"]["conceitos"], sources or [])
                # quase nada reúne os conceitos nas obras marcadas: a porteira avisa e diz quantos há em todas
                if n is not None and n < interpret.TOGETHER_FEW and sources:
                    out["plan"]["togetherAll"] = interpret.together(out["plan"]["conceitos"], [])
        except FuturesTimeout:
            log.warning("Leitura da consulta passou de %.0f s; seguindo sem ela", interpret.DEADLINE)
    # Auto: a lista de termos da frase digitada; com conceitos sem conector, ela fica para quando o usuário escolhe
    # a frase como um termo só (a porteira pergunta primeiro como pesquisar)
    if porteira == "auto" and (not parts or (out["multi"] or {}).get("joined")):
        family_max = max(1, int((st or {}).get("familyMax") or FAMILY_MAX))
        out["auto"] = auto_terms(out["term"], g, sources or [], family_max=family_max)
    return out


AUTO_KINDS = ("variant", "alias", "expansion", "synonym")  # formas do tesauro oferecidas no modo Auto
AUTO_CHECKED = ("typed", "variant", "alias", "expansion")  # marcadas de início: o mesmo conceito
AUTO_PER_HEAD = 10
AUTO_MAX = 36
FAMILY_KINDS = ("prefixed", "compound", "derived")  # Família: outros conceitos da mesma raiz, oferecidos desmarcados
FAMILY_MIN_DOCS = 2
FAMILY_TAIL = 8  # composto com mais que isto além da raiz é junção de palavras («assediadoreslideres»), não derivado
ROOT_MIN = 5  # raiz mais curta que isto acharia palavras sem parentesco
ROOT_HEADS = 30  # cabeças da mesma raiz contadas nas obras (as de mais parágrafos no corpus)


def _tail(head: str, form: str) -> int:
    """Letras do derivado além do radical comum com a cabeça: assédio → assediadoras = 6 («adoras»)."""
    a, b = norm(head), norm(form)
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return len(b) - n


def _root_heads(head: str, sources: list[str]) -> list[dict[str, Any]]:
    """Termos-cabeça do tesauro da mesma raiz (Assistência → Interassistência, Interassistenciologia; Soma → Psicossoma):
    são verbetes próprios, por isso podem ser cabeças ligadas ao termo-base. Só os de uma palavra, com a grafia do
    tesauro e os parágrafos nas obras dadas."""
    from .family import ROOT_MIN as FAM_ROOT_MIN, parse_prefixes
    from .thesaurus import service

    th = service.current()
    if not len(th):
        return []
    root = re.sub(r"[aeiou]+$", "", head)
    if len(root) >= ROOT_MIN:
        cands = [k for k in th.terms if " " not in k and k != head and root in k and th.resolve(k) != head]
    elif " " not in head and len(head) >= FAM_ROOT_MIN:
        ends = {head, head + "s"}
        cands = [
            k for k in th.terms
            if " " not in k and k != head and th.resolve(k) != head
            and any(k.endswith(t) and len(k) > len(t) and parse_prefixes(k[:-len(t)], t) is not None for t in ends)
        ]
    else:
        return []
    found = sorted(cands, key=lambda k: -int(th.terms[k].get("docs") or 0))[:ROOT_HEADS]
    if not found:
        return []
    counts = service._corpus().scoped_counts(found, sources) if sources else {k: th.terms[k].get("docs") for k in found}
    return [{"term": th.terms[k]["term"], "kind": "family", "docs": counts.get(k)} for k in found]


def auto_terms(typed: str, glossary: dict[str, Any] | None, sources: list[str],
               family_max: int = FAMILY_MAX) -> dict[str, Any] | None:
    """Porteira em Auto: todos os termos que a busca poderia usar, com os parágrafos de cada um nas obras
    selecionadas. Os candidatos a termo-cabeça (o digitado, as entradas do glossário e os sinônimos do corpus) e as
    formas do tesauro de cada um (variantes, siglas, expansões e, como «neighbor», sinônimos de outra raiz;
    `of` = de qual candidato).
    A Família do digitado (prefixados e derivados e as cabeças da mesma raiz, `family`) vem por último e desmarcada; os compostos que são
    junção de palavras ficam de fora (`FAMILY_TAIL`).
    `head`: o candidato sugerido como cabeça (o recomendado pela escolha do glossário). None se não há o que escolher."""
    from .run_common import variant_kind
    from .thesaurus import service

    opts = (glossary or {}).get("options") or []
    heads = [{"term": typed, "kind": "typed"}] + [
        {"term": o["term"], "kind": "synonym" if o.get("kind") == "synonym" else "glossary",
         **({"contextual": True} if o.get("contextual") else {})} for o in opts]
    seen = {norm(h["term"]) for h in heads}
    rows: list[dict[str, Any]] = []
    for h in heads:
        rows.append({**h, "of": h["term"], "docs": None})
        try:
            look = service.lookup(h["term"], sources)
        except Exception:  # noqa: BLE001  (sem tesauro, só os candidatos)
            log.warning("Formas do tesauro indisponíveis para a porteira", exc_info=True)
            continue
        if not look.get("found"):
            if h["kind"] == "typed" and len(h["term"].split()) > 1:
                # locução fora do Thesaurus: as flexões que o corpus usa («conscins lúcidas») entram como variantes
                from .compound import locution_forms

                for f in locution_forms(h["term"], sources):
                    if norm(f) not in seen and len(rows) < AUTO_MAX:
                        seen.add(norm(f))
                        rows.append({"term": f, "kind": "variant", "docs": None, "of": h["term"]})
                rows.extend(_sister_rows(h["term"], sources, seen))
            continue
        if look.get("docs") is not None:
            rows[-1]["docs"] = look["docs"]
        # sinônimo do tesauro (outra raiz) vira «neighbor», para não se confundir com o sinônimo do corpus (candidato);
        # derivados e especialidades marcados em `variant` pertencem à Família, nunca ao núcleo, e ruídos saem
        forms = [{"term": f["form"], "kind": "neighbor" if g["kind"] == "synonym" else g["kind"], "docs": f.get("docs")}
                 for g in look.get("groups") or [] for f in g["forms"]
                 if variant_kind(h["term"], f, g["kind"]) in AUTO_KINDS
                 and not any(c.isdigit() for c in f["form"])]
        forms.sort(key=lambda f: -(f["docs"] or 0))
        n = 0
        for f in forms:
            if n < AUTO_PER_HEAD and norm(f["term"]) not in seen and len(rows) < AUTO_MAX:
                seen.add(norm(f["term"]))
                rows.append({**f, "of": h["term"]})
                n += 1
        if h["kind"] == "typed":  # a família só do termo digitado: a das outras cabeças alongaria demais a lista
            fam = [{"term": f["form"], "kind": "family", "docs": f.get("docs")}
                   for g in look.get("groups") or [] for f in g["forms"]
                   if (f.get("docs") or 0) >= FAMILY_MIN_DOCS and not any(c.isdigit() for c in f["form"])
                   and ((vk := variant_kind(h["term"], f, g["kind"])) in ("prefixed", "derived")
                        or (vk == "compound" and _tail(look.get("head") or h["term"], f["form"]) <= FAMILY_TAIL))]
            try:
                fam += [f for f in _root_heads(look.get("head") or norm(h["term"]), sources)
                        if (f["docs"] or 0) >= FAMILY_MIN_DOCS]
            except Exception:  # noqa: BLE001  (sem as contagens, a família fica só com as formas)
                log.warning("Cabeças da mesma raiz indisponíveis para a porteira", exc_info=True)
            fam.sort(key=lambda f: -(f["docs"] or 0))
            for f in fam[:max(1, family_max)]:
                if norm(f["term"]) not in seen:
                    seen.add(norm(f["term"]))
                    rows.append({**f, "of": h["term"]})
    missing = [r["term"] for r in rows if r["docs"] is None]
    if missing:
        try:
            counts = service._corpus().scoped_counts(missing, sources)
            for r in rows:
                if r["docs"] is None and r["term"] in counts:
                    r["docs"] = counts[r["term"]]
        except Exception:  # noqa: BLE001  (sem contagem, a linha fica sem número)
            log.warning("Contagens da porteira indisponíveis", exc_info=True)
    if len(rows) < 2:
        return None
    try:  # as formas do tesauro vêm sem acento («assedios»): a grafia que o corpus usa («assédios»)
        spelled = corpus_spellings([r["term"] for r in rows if r["kind"] != "typed" and r["term"] == norm(r["term"])],
                                   sources)
        for r in rows:
            r["term"] = spelled.get(r["term"], r["term"])
    except Exception:  # noqa: BLE001  (sem a grafia do corpus, fica a do tesauro)
        log.warning("Grafias do corpus indisponíveis para a porteira", exc_info=True)
    first = typed if not glossary or glossary.get("typedFirst") else opts[0]["term"]
    for r in rows:
        # o digitado e as variantes e siglas dele ficam marcados mesmo com outra cabeça: é o termo do usuário
        r["checked"] = r["kind"] in AUTO_CHECKED and r["of"] in (first, typed) or r["term"] == first or bool(r.pop("strong", None))
    return {"head": first, "terms": rows}


def _sister_rows(typed: str, sources: list[str], seen: set[str]) -> list[dict[str, Any]]:
    """Expressões irmãs de uma locução fora do Thesaurus (compound.sister_phrases): marcadas de início as do mesmo
    complemento com outro núcleo que têm ao menos um quarto dos parágrafos da locução."""
    from .compound import SISTER_MIN, count, sister_phrases

    try:
        found = sister_phrases(typed, sources)
        if not found:
            return []
        ids = list(sources)
        phrase = sum(count(f'"{typed}"', sid) for sid in ids) if ids else 0
    except Exception:  # noqa: BLE001  (sem as irmãs, a lista segue)
        log.warning("Expressões irmãs indisponíveis para a porteira", exc_info=True)
        return []
    floor = max(SISTER_MIN, -(-phrase // 4))
    out = []
    for x in found:
        if norm(x["term"]) not in seen:
            seen.add(norm(x["term"]))
            out.append({"term": x["term"], "kind": x["kind"], "docs": x["docs"], "of": typed,
                        **({"strong": True} if x["kind"] == "sister" and x["docs"] >= floor else {})})
    return out


def _similar(a: str, b: str) -> bool:
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio() >= MIN_SIMILARITY


def _check(raw: str, keep: dict[str, Any], st: dict[str, Any] | None = None) -> dict[str, Any]:
    if not raw or is_boolean(raw) or len(raw.split()) > MAX_WORDS:
        return keep
    try:
        answers = ms.decide(raw, [{
            "type": "predicate", "name": "ajuste",
            "instructions": GUIDE + "\n\nA entrada contém erro de grafia que precise de correção?",
        }], timeout=6)
        prob = answers[0].get("probability") if answers else None
        if isinstance(prob, (int, float)) and prob < 0.5:
            return keep  # bem grafado: não gasta geração
        model, effort = role_model(st or {}, "corretor")
        out = json.loads(ms.llm(GUIDE, raw, model=model, effort=effort, verbosity="low",
                                max_output_tokens=150, response_schema=SCHEMA, hedge_after=6.0))
    except Exception:  # noqa: BLE001
        log.warning("Porteira ortográfica indisponível; seguindo com o termo digitado", exc_info=True)
        return keep
    fixed = str(out.get("termo") or "").strip().strip("\"'“”.")
    if not out.get("corrigido") or not fixed or fixed.lower() == raw.lower():
        return keep
    if len(fixed) > MAX_LEN or not _similar(raw, fixed):
        log.info("Correção descartada (parece troca de termo): %r -> %r", raw, fixed)
        return keep
    return {"term": fixed, "original": raw, "changed": True, "reason": str(out.get("motivo") or "Ajuste ortográfico").strip()}


# ---------- presença no corpus e equivalentes literais ----------

MATCH_MODEL = DEFAULTS["porteiraMatchModel"]
MATCH_MAX = 5

MATCH_GUIDE = """Você liga a consulta de um pesquisador aos termos que existem LITERALMENTE no corpus da Conscienciologia (obras de Waldo Vieira e de outros autores).
A consulta pode estar numa forma que o corpus não usa: hífen indevido ("anti-gargalo"), palavra genérica no lugar da canônica ("conscin anti-gargalo" -> "personalidade antigargalo"), sinônimo informal ou uma descrição do conceito.
Use a busca nos arquivos e devolva até 5 termos ou expressões que aparecem nos textos exatamente como você os escreve (títulos de verbete, neologismos, expressões compostas), do mais equivalente ao menos.
Copie a grafia dos textos. Nunca invente nem ajuste uma forma; prefira o termo mais curto que nomeia o mesmo conceito. Se nada no corpus corresponder, devolva a lista vazia."""

MATCH_SCHEMA = {
    "type": "object",
    "properties": {"termos": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "termo": {"type": "string", "description": "A forma literal, como está nos textos."},
            "motivo": {"type": "string", "description": "Por que corresponde à consulta, numa frase curta."},
        },
        "required": ["termo", "motivo"],
        "additionalProperties": False,
    }}},
    "required": ["termos"],
    "additionalProperties": False,
}


def _counts(forms: list[str], sources: list[str]) -> dict[str, tuple[int, int]]:
    """(parágrafos nas obras dadas, parágrafos no corpus todo) de cada forma; a contagem casa sem acento nem caixa."""
    from .thesaurus import service
    from .thesaurus.text import normalize_for_match

    corpus = service._corpus()
    keys = {f: normalize_for_match(f) for f in forms}
    uniq = [k for k in dict.fromkeys(keys.values()) if k]
    whole = corpus.doc_counts(uniq)
    scoped = corpus.scoped_counts(uniq, sources) if sources else whole
    return {f: (int(scoped.get(k) or 0), int(whole.get(k) or 0)) for f, k in keys.items() if k}


def presence(term: str, sources: list[str]) -> dict[str, Any] | None:
    """Quantos parágrafos têm o termo literal (frase exata, se tiver várias palavras): `docs` nas obras dadas e
    `corpus` no corpus todo. None para expressão booleana ou se a contagem falhar (a porteira segue sem o aviso)."""
    raw = (term or "").strip()
    if not raw or is_boolean(raw) or len(raw.split()) > MAX_WORDS:
        return None
    try:
        docs, whole = _counts([raw], sources).get(raw, (0, 0))
    except Exception:  # noqa: BLE001
        log.warning("Contagem de presença indisponível para a porteira", exc_info=True)
        return None
    return {"docs": docs, "corpus": whole}


def _head_spelling(form: str) -> str:
    """A grafia do termo-cabeça do tesauro, se a forma for um («antigargalo» → «Antigargalo»); senão, a forma."""
    try:
        from .thesaurus import service
        from .thesaurus.text import normalize_for_match

        entry = service.current().get(normalize_for_match(form))
        if entry and norm(str(entry["term"])) == norm(form):
            return str(entry["term"])
    except Exception:  # noqa: BLE001
        pass
    return form


def _lexical_variants(raw: str) -> tuple[list[str], list[str]]:
    """Variações óbvias, sem IA: o hífen aglutinado («anti-gargalo» → «antigargalo») na frase inteira e, numa
    frase, na palavra isolada (`parts`, que vêm depois das sugestões da IA: são só um pedaço da consulta)."""
    if "-" not in raw:
        return [], []
    whole = re.sub(r"\s*-\s*", "", raw)
    parts = [w.replace("-", "") for w in raw.split() if "-" in w.strip("-")] if " " in raw else []
    return [whole], [w for w in parts if norm(w) != norm(whole)]


def _ai_equivalents(raw: str, model: str, effort: str = "low") -> list[dict[str, str]]:
    out = json.loads(ms.llm(MATCH_GUIDE, raw, model=model, effort=effort, verbosity="low", rag=True,
                            max_output_tokens=700, response_schema=MATCH_SCHEMA, hedge_after=None))
    found = []
    for t in out.get("termos") or []:
        term = _tidy(str(t.get("termo") or "").strip().strip("\"'“”.«»"))
        if term and len(term) <= MAX_LEN:
            found.append({"term": term, "reason": str(t.get("motivo") or "").strip()})
    return found[:MATCH_MAX]


def corpus_match(term: str, sources: list[str], model: str = MATCH_MODEL, use_ai: bool = True,
                 effort: str = "low", fallback: tuple[str, str] | None = None) -> dict[str, Any]:
    """Equivalentes literais de um termo que não aparece nas obras: primeiro as variações sem IA, depois a IA com
    busca nos arquivos (o acervo da Conscienciologia), que diz qual forma do corpus corresponde à consulta
    («conscin anti-gargalo» → «personalidade antigargalo»). Cada sugestão é contada nas obras e no corpus; as que
    não existem saem. Se nenhuma existir nas obras selecionadas, tenta a 2ª tentativa (`fallback`: modelo e esforço;
    o padrão é o da conferência2 dos Ajustes), quando o modelo dela é outro.
    `options`: {term, docs, corpus, reason, source: lexical|ai, model?}, as que existem nas obras primeiro."""
    raw = (term or "").strip()
    out: dict[str, Any] = {"term": raw, "options": [], "models": []}
    if not raw or is_boolean(raw) or len(raw.split()) > MAX_WORDS:
        return out
    seen = {norm(raw)}
    options: list[dict[str, Any]] = []

    def keep(cands: list[dict[str, Any]]) -> None:
        cands = [c for c in cands if not (norm(c["term"]) in seen or seen.add(norm(c["term"])))]
        if not cands:
            return
        try:
            counts = _counts([c["term"] for c in cands], sources)
        except Exception:  # noqa: BLE001  (sem contagem não há como conferir: nada entra)
            log.warning("Contagem dos equivalentes indisponível", exc_info=True)
            return
        for c in cands:
            docs, whole = counts.get(c["term"], (0, 0))
            if whole:
                options.append({**c, "term": _head_spelling(c["term"]), "docs": docs, "corpus": whole})

    whole, parts = _lexical_variants(raw)
    keep([{"term": v, "reason": "o hífen aglutinado, como o corpus escreve", "source": "lexical"} for v in whole])
    if use_ai:
        second = fallback or role_model({}, "conferencia2")
        tries = [(model, effort)] + ([second] if second[0] != model else [])
        for m, e in tries:
            try:
                found = _ai_equivalents(raw, m, effort_for(m, e))  # o sol não aceita "none"
            except Exception:  # noqa: BLE001
                log.warning("Equivalentes por file search indisponíveis (%s)", m, exc_info=True)
                found = []
            out["models"].append(m)
            keep([{**f, "source": "ai", "model": m} for f in found])
            if any(o["docs"] for o in options if o["source"] == "ai"):
                break
    keep([{"term": v, "reason": "uma palavra da consulta, com o hífen aglutinado", "source": "lexical"} for v in parts])
    # estável: a frase aglutinada, a ordem da IA (do mais equivalente ao menos), as palavras; nas obras antes
    options.sort(key=lambda o: 0 if o["docs"] else 1)
    for i, o in enumerate(options):
        o["recommended"] = i == 0 and bool(o["docs"])
    out["options"] = options
    return out


SPELL_PAGE = 5  # parágrafos lidos por forma para achar a grafia


def corpus_spellings(forms: list[str], sources: list[str]) -> dict[str, str]:
    """A grafia com que o corpus escreve cada forma sem acento («assedios» → «assédios»): a palavra inteira que casa
    com a forma, em qualquer acentuação, nos primeiros parágrafos em que ela ocorre. Fica de fora a forma que o corpus
    escreve igual (sem acento)."""
    from .compound import _all_ids, _fuzzy

    ids = list(sources) or _all_ids()

    def one(form: str) -> tuple[str, str]:
        pat = re.compile(r"(?<!\w)" + _fuzzy(form) + r"(?!\w)", re.I)
        for sid in ids:
            try:
                rows = ms.occurrences(form, sid, SPELL_PAGE, "bm25").get("results") or []
            except Exception:  # noqa: BLE001
                log.warning("Grafias de %r em %s indisponíveis", form, sid, exc_info=True)
                continue
            seen = Counter(m.group(0).lower() for row in rows for m in pat.finditer(str(row.get("text") or "")))
            if seen:
                return form, seen.most_common(1)[0][0]
        return form, form

    forms = list(dict.fromkeys(f for f in forms if f and " " not in f))
    if not forms:
        return {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        return {f: w for f, w in ex.map(one, forms) if w != f}
