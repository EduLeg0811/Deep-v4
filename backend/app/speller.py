"""Porteira ortográfica: corrige a grafia do termo digitado antes de a pesquisa começar.

Mesmo desenho do LexiCons, em duas etapas: (1) Decisions API, uma pergunta fechada e quase sem custo;
(2) só se houver o que corrigir, uma chamada estruturada ao LLM. Qualquer falha devolve o termo intacto.
Quem tem a última palavra é o vocabulário do corpus (`_is_typo_fix`): palavra que os textos usam não é erro de grafia.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
from concurrent.futures import TimeoutError as FuturesTimeout
from typing import Any

from . import corpus_gate, mainserver as ms
from .config import effort_for, role_model
from .textutil import is_boolean, norm

log = logging.getLogger("deepresearch.speller")

MAX_WORDS = 8  # acima disso não é um termo, é uma frase: segue como digitada
DEADLINE = 8.0  # s: a pesquisa não espera a porteira além disso
ATTESTED_DOCS = 20  # palavra em tantos parágrafos do corpus existe: não se troca por outra parecida
TYPO_RATIO = 50  # a palavra rara só é erro se a correção for tantas vezes mais frequente («desoma» 13 × «dessoma» 1.988)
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
    except ms.SERVICE_ERRORS:  # sem tesauro, vale o caminho normal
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
    except ms.SERVICE_ERRORS:  # sem tesauro, vale o caminho normal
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
    except ms.SERVICE_ERRORS:
        pass
    try:
        ctx = corpus_gate.lingua.term_context(cand, version=version)
        return bool(ctx.get("has_cons_meaning")) and norm(str(ctx.get("matched_term") or "")) == norm(cand)
    except ms.SERVICE_ERRORS:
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
    except ms.SERVICE_ERRORS:
        log.warning("Sinônimos do corpus indisponíveis", exc_info=True)
        return []
    seen, picked = {norm(raw)}, []
    for c in cands:
        if c and len(c) <= MAX_LEN and norm(c) not in seen:
            seen.add(norm(c))
            picked.append(c)
    if not picked:
        return []
    with ms.ContextPool(max_workers=len(picked)) as ex:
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
        ctx = glossary.admit(corpus_gate.lingua.term_context(raw, mode="full", version=version), "full") if mode != "off" else {}
    except ms.SERVICE_ERRORS:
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
    except ms.SERVICE_ERRORS:
        pass
    try:
        return bool(corpus_gate.lingua.term_context(text, version=version).get("has_cons_meaning"))
    except ms.SERVICE_ERRORS:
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
        with ms.ContextPool(max_workers=len(parts) + 1) as ex:
            whole = ex.submit(_is_concept, term, version)
            known = list(ex.map(lambda p: _is_concept(p, version), parts))
            if whole.result():
                return None
    except Exception:
        log.exception("Leitura dos conceitos de %r indisponível", term)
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
    except ms.SERVICE_ERRORS:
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
    corrige; «variantes» também oferece o glossário e os sinônimos («auto», a porteira em Auto que a 1.5.038 tirou,
    vale como «variantes»: ADR 0003). `interpret_query`:
    a IA lê o que a consulta pede (`plan`, ver interpret.plan). `st`: os Ajustes com os modelos da porteira (corretor e
    leitura da consulta)."""
    from . import interpret

    # a leitura da consulta pela IA corre em paralelo com o resto da porteira (ver interpret)
    reader = "leitura_pergunta" if "?" in term or len(term.split()) >= 4 else "leitura"
    reading = (_pool.submit(interpret.read, term, *role_model(st or {}, reader)) if interpret_query and porteira != "grafia" and interpret.wants(term)
               else None)
    out = check(term, st)
    out["presence"] = presence(out["term"], sources or [])
    if porteira == "grafia" or is_boolean(out["term"]):
        out["glossary"] = None
        out["multi"] = None
        return out
    # Curto-circuito: se o termo (e ao menos uma palavra substantiva dele) não existe no corpus inteiro,
    # não gasta dezenas de segundos em sinônimos/glossário/coesão/leitura sobre uma palavra inexistente.
    if (out["presence"] is not None and out["presence"]["corpus"] == 0
            and "?" not in out["term"] and len(out["term"].split()) <= 3):
        words = [w for w in out["term"].split() if len(w) >= 3]
        try:
            word_hits = form_counts(words, []) if words else {}
        except ms.SERVICE_ERRORS:
            word_hits = None
        if word_hits is not None and words and any(word_hits.get(w, (0, 0))[1] == 0 for w in words):
            out["glossary"] = None
            out["multi"] = None
            out["cohesion"] = None
            out["plan"] = None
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
            if out["plan"]:
                plan_obj = out["plan"]
                # contagens reais no corpus para os conceitos do plano e das sugestões (evita sugerir termo sem ocorrência)
                all_c = list(dict.fromkeys([
                    *(plan_obj.get("conceitos") or []),
                    *(c for s in (plan_obj.get("sugestoes") or []) for c in (s.get("conceitos") or [])),
                ]))
                if all_c:
                    try:
                        cnts = form_counts(all_c, sources or [])
                    except ms.SERVICE_ERRORS:
                        cnts = {}
                    if cnts:
                        plan_obj["conceptDocs"] = {k: int(v[0]) for k, v in cnts.items()}
                        if plan_obj.get("sugestoes"):
                            kept_sug = []
                            for sug in plan_obj["sugestoes"]:
                                cs = sug.get("conceitos") or []
                                if all((cnts.get(c, (0, 0))[1] > 0) for c in cs):
                                    docs_list = [int(cnts.get(c, (0, 0))[0]) for c in cs]
                                    kept_sug.append({**sug, "docs": min(docs_list) if len(cs) > 1 else docs_list[0]})
                            if kept_sug:
                                plan_obj["sugestoes"] = kept_sug
                            else:
                                plan_obj.pop("sugestoes", None)
                if plan_obj["mode"] == "relation" and not interpret.question_groups(plan_obj):
                    n = plan_obj["together"] = interpret.together(plan_obj["conceitos"], sources or [])
                    # quase nada reúne os conceitos nas obras marcadas: a porteira avisa e diz quantos há em todas
                    if n is not None and n < interpret.TOGETHER_FEW and sources:
                        plan_obj["togetherAll"] = interpret.together(plan_obj["conceitos"], [])
        except FuturesTimeout:
            log.warning("Leitura da consulta passou de %.0f s; seguindo sem ela", interpret.DEADLINE)
    return out


def _vocab() -> dict[str, int]:
    """Palavra (minúscula, sem acento) → parágrafos do corpus com ela; vazio se o MainServer não responder."""
    from .thesaurus import service

    try:
        return service.corpus_stats().vocab()
    except ms.SERVICE_ERRORS:
        log.warning("Vocabulário do corpus indisponível para a porteira", exc_info=True)
        return {}


def _edits(a: str, b: str) -> int:
    """Letras a trocar, pôr, tirar ou inverter (duas vizinhas) para ir de `a` a `b`."""
    before: list[int] = []
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i]
        for j, cb in enumerate(b, start=1):
            best = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                best = min(best, before[j - 2] + 1)
            cur.append(best)
        before, prev = prev, cur
    return prev[-1]


def _max_edits(word: str) -> int:
    return max(2, len(word) // 5)


def _is_typo_fix(raw: str, fixed: str, vocab: dict[str, int]) -> bool:
    """`fixed` corrige a grafia de `raw`, sem trocar de termo: só acento, hífen ou espaço; ou poucas letras, numa
    palavra que o corpus não usa (ou quase não usa, perto da correção). «Transmentor» (393 parágrafos) não vira
    «Transviamento», por mais que as letras coincidam."""
    from .thesaurus.text import is_stopword

    old, new = (norm(t).replace("-", "").split() for t in (raw, fixed))
    if "".join(old) == "".join(new):
        return True
    lost = [w for w in old if w not in new and not is_stopword(w)]
    added = [w for w in new if w not in old and not is_stopword(w)]
    if len(lost) != len(added):  # palavra a mais ou a menos muda o termo
        return False
    for w in lost:
        best = min(added, key=lambda a: _edits(w, a))
        docs = vocab.get(w, 0)
        if docs >= ATTESTED_DOCS or _edits(w, best) > _max_edits(w) or vocab.get(best, 0) < TYPO_RATIO * docs:
            return False
        added.remove(best)
    return True


def _vocab_candidates(raw: str, vocab: dict[str, int], limit: int = 4) -> list[str]:
    """Palavras do corpus (sem acento) a poucas letras de um termo de uma palavra, as mais próximas primeiro: o
    Thesaurus só tem os títulos, e «Tranzmentor» ficava sem «Transmentor» entre os candidatos."""
    w = norm(raw).replace("-", "")
    if " " in w or len(w) < 5 or vocab.get(w, 0) >= ATTESTED_DOCS:
        return []
    top = _max_edits(w)
    near = [(_edits(w, v), -n, v) for v, n in vocab.items()
            if n >= ATTESTED_DOCS and v != w and abs(len(v) - len(w)) <= top and len(set(w) ^ set(v)) <= 2 * top]
    return [v for d, _n, v in sorted(near) if d <= top][:limit]


def _fuzzy_candidates(raw: str, limit: int = 6) -> list[str]:
    """Candidatos ortograficamente próximos no vocabulário do tesauro (expressão inteira e por palavra)."""
    if not raw or is_boolean(raw) or len(raw.split()) > MAX_WORDS:
        return []
    try:
        from .thesaurus import service
        from .thesaurus.text import is_stopword, normalize_for_match

        th = service.current()
        if not len(th):
            return []
        keys = list(th.terms)
        out: list[str] = []
        seen = {norm(raw)}

        def add(cand: str) -> None:
            k = norm(cand)
            if k and k not in seen and len(cand) <= MAX_LEN:
                seen.add(k)
                out.append(cand)

        # 1. Expressão inteira próxima de um termo-cabeça do tesauro
        q_norm = normalize_for_match(raw)
        for match in difflib.get_close_matches(q_norm, keys, n=4, cutoff=0.68):
            entry = th.get(match)
            if entry and entry.get("term"):
                add(str(entry["term"]))

        # 2. Em expressões de várias palavras, repara cada palavra fora do vocabulário
        words = raw.split()
        if len(words) >= 2:
            single_keys = [k for k in keys if " " not in k]
            rebuilt: list[str] = []
            changed_any = False
            for w in words:
                wn = normalize_for_match(w)
                if is_stopword(wn) or th.get(wn) is not None:
                    entry = th.get(wn)
                    rebuilt.append(_match_case(w, str(entry["term"])) if entry else w)
                    continue
                close = difflib.get_close_matches(wn, single_keys, n=1, cutoff=0.65)
                if close:
                    entry = th.get(close[0])
                    rebuilt.append(_match_case(w, str(entry["term"])) if entry else close[0])
                    changed_any = True
                else:
                    rebuilt.append(w)
            if changed_any:
                add(" ".join(rebuilt))
        return out[:limit]
    except ms.SERVICE_ERRORS:
        return []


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
        vocab = _vocab()
        heads = [c for c in _fuzzy_candidates(raw) if _is_typo_fix(raw, c, vocab)]
        known = {norm(c) for c in heads}
        cands = heads + [c for c in _vocab_candidates(raw, vocab) if c not in known]
        user_msg = (
            f"Termo digitado: {raw}\n"
            f"Termos ortograficamente próximos no corpus: {', '.join(cands)}"
            if cands
            else f"Termo digitado (com provável erro de grafia): {raw}"
        )
        model, _ = role_model(st or {}, "corretor")
        out = json.loads(ms.llm(GUIDE, user_msg, model=model, effort=effort_for(model, "low"), verbosity="low",
                                max_output_tokens=200, response_schema=SCHEMA, hedge_after=6.0))
    except ms.SERVICE_ERRORS:
        log.warning("Porteira ortográfica indisponível; seguindo com o termo digitado", exc_info=True)
        return keep
    fixed = str(out.get("termo") or "").strip().strip("\"'“”.")
    if not out.get("corrigido") or not fixed or fixed.lower() == raw.lower():
        if heads and difflib.SequenceMatcher(None, norm(raw), norm(heads[0])).ratio() >= 0.78:
            return {"term": heads[0], "original": raw, "changed": True, "reason": "grafia próxima registrada no corpus"}
        return keep
    if len(fixed) > MAX_LEN or not _is_typo_fix(raw, fixed, vocab):
        log.info("Correção descartada (parece troca de termo): %r -> %r", raw, fixed)
        return keep
    return {"term": fixed, "original": raw, "changed": True, "reason": str(out.get("motivo") or "Ajuste ortográfico").strip()}


# ---------- presença no corpus e equivalentes literais ----------

MATCH_MODEL = role_model({}, "conferencia")[0]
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


def form_counts(forms: list[str], sources: list[str]) -> dict[str, tuple[int, int]]:
    """(parágrafos nas obras dadas, parágrafos no corpus todo) de cada forma; a contagem casa sem acento nem caixa."""
    from .thesaurus import service
    from .thesaurus.text import normalize_for_match

    corpus = service.corpus_stats()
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
        docs, whole = form_counts([raw], sources).get(raw, (0, 0))
    except ms.SERVICE_ERRORS:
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
    except ms.SERVICE_ERRORS:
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
    out = json.loads(corpus_gate.lingua.llm(MATCH_GUIDE, raw, model=model, effort=effort, verbosity="low",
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
            counts = form_counts([c["term"] for c in cands], sources)
        except ms.SERVICE_ERRORS:  # sem contagem não há como conferir: nada entra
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
            except ms.SERVICE_ERRORS:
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
