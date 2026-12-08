"""Família léxica de um termo (aba Família Léxica): o radical e todos os parentes de forma que o tesauro conhece,
classificados por prefixo e por sufixo, com os parágrafos de cada um nas obras dadas. Sem IA: o tesauro local e as
contagens do MainServer. A etimologia e os cognatos vêm dos cards da Terminologia (no navegador)."""
from __future__ import annotations

import logging
import re
import threading
from typing import Any

from .thesaurus.text import normalize_for_match

log = logging.getLogger("deepresearch.family")

ROOT_MIN = 4          # radical mais curto que isso pega palavras demais
WORDS_MAX = 120       # candidatos de uma palavra contados nas obras (os de mais parágrafos no corpus)
MEMBERS_MAX = 48      # membros de uma palavra devolvidos
PHRASES_MAX = 16      # locuções devolvidas
COMPOUNDS_MAX = 6     # junções de palavras (assedioextrafisico) que ficam, com 3 parágrafos ou mais
COMPOUND_MIN_DOCS = 3
JUNCTION = 3          # letras além do sufixo a partir das quais é junção de palavras, não derivado
HEAT_FORMS = 18       # formas no mapa Família × obras
HEAT_SOURCES = 12

# prefixos da Conscienciologia, com o sentido (normalizados, sem acento)
PREFIXES: dict[str, str] = {
    "anti": "contra, oposição", "auto": "a si mesmo", "hetero": "ao outro", "inter": "recíproco, entre",
    "intra": "dentro", "extra": "fora, além", "para": "extrafísico, paralelo", "pre": "antes", "pos": "depois",
    "pro": "a favor, adiante", "re": "de novo", "des": "desfazer, remover", "co": "junto, com",
    "mega": "muito grande", "maxi": "máximo", "mini": "mínimo", "micro": "muito pequeno", "macro": "amplo, grande",
    "multi": "muitos", "poli": "vários", "omni": "todos, total", "pseudo": "falso", "neo": "novo",
    "proto": "primeiro, original", "hiper": "excesso", "super": "acima", "sub": "abaixo", "semi": "metade",
    "ultra": "além do limite", "cosmo": "universal", "grafo": "escrita", "magno": "grande", "quadri": "quatro",
    "bi": "dois", "tri": "três", "uni": "um", "mono": "único", "holo": "integral, todo", "retro": "para trás",
    "contra": "oposição", "trans": "através", "infra": "abaixo", "cronos": "tempo", "crono": "tempo",
    "geo": "terra, lugar", "psico": "mente", "socio": "sociedade", "tele": "à distância", "onto": "ser",
    "in": "negação", "im": "negação", "i": "negação", "con": "junto, com", "com": "junto, com", "sobre": "acima, além",
    "bio": "vida", "dis": "separação, mau funcionamento", "ante": "antes", "orto": "correto", "pato": "doentio",
    "morfo": "forma", "gino": "feminino", "andro": "masculino",
}
# prefixos curtos que só valem diante de certas letras do radical (i-lógico, i-maturidade, i-rrealidade; im-possível)
PREFIX_BEFORE = {"i": "lmnr", "im": "pb", "com": "pb"}
_PREFIX_ORDER = sorted(PREFIXES, key=len, reverse=True)

# sufixos (finais normalizados, sem o -s do plural), do mais longo ao mais curto dentro de cada família de final
SUFFIXES: list[tuple[str, tuple[str, ...], str, str]] = [
    ("ologia", ("ologia",), "-logia", "ciência, especialidade"),
    ("ologico", ("ologico", "ologica"), "-lógico", "relativo à especialidade"),
    ("ologo", ("ologo", "ologa"), "-logo", "especialista"),
    ("grafia", ("grafia",), "-grafia", "escrita, registro"),
    ("grama", ("grama",), "-grama", "registro, plano"),
    ("metria", ("metria",), "-metria", "medida"),
    ("filia", ("filia",), "-filia", "afeição"),
    ("fobia", ("fobia",), "-fobia", "aversão"),
    ("patia", ("patia",), "-patia", "patologia"),
    ("terapia", ("terapia",), "-terapia", "tratamento"),
    ("idade", ("alidade", "idade"), "-idade", "qualidade, condição"),
    ("ismo", ("ismo",), "-ismo", "prática, doutrina"),
    ("istico", ("istico", "istica"), "-ístico", "relativo à prática"),
    ("ista", ("ista",), "-ista", "praticante, adepto"),
    ("mente", ("mente",), "-mente", "modo (advérbio)"),
    ("dor", ("dor", "dora", "dore"), "-dor", "agente, quem faz"),
    ("cao", ("cao", "coe"), "-ção", "ação, processo"),
    ("vel", ("avel", "ivel", "avei", "ivei"), "-vel", "possibilidade"),
    ("nte", ("ante", "ente"), "-nte", "que faz, que tem"),
    ("ndo", ("ando", "endo", "indo"), "-ndo", "ação em curso"),
    ("ado", ("ado", "ada", "ido", "ida"), "-ado", "quem recebe a ação"),
    ("issimo", ("issimo", "issima"), "-íssimo", "superlativo"),
    ("mento", ("amento", "imento", "mento"), "-mento", "ação, resultado"),
    ("ificar", ("ificar",), "-ificar", "tornar, fazer"),
    ("izar", ("izar",), "-izar", "tornar, fazer"),
    ("ario", ("ario", "aria", "arium"), "-ário", "lugar, agente, relativo a"),
    ("ivo", ("ivo", "iva"), "-ivo", "que tem a qualidade"),
    ("al", ("al", "ai"), "-al", "relativo a (adjetivo)"),
    ("ico", ("ico", "ica"), "-ico", "relativo a"),
    ("ar", ("ar", "er", "ir"), "-ar", "verbo, ação"),
]
_ENDINGS = sorted(((e, key) for key, ends, _, _ in SUFFIXES for e in ends), key=lambda x: -len(x[0]))
SUFFIX_INFO = {key: {"label": label, "meaning": meaning} for key, _, label, meaning in SUFFIXES}
SUFFIX_INFO["?"] = {"label": "outras", "meaning": "derivações sem sufixo catalogado"}

# acentos dos finais mais comuns (as formas do tesauro vêm sem acento)
_ACCENTS = sorted([
    ("ologico", "ológico"), ("ologica", "ológica"), ("ologo", "ólogo"), ("ologa", "óloga"),
    ("encia", "ência"), ("ancia", "ância"), ("cao", "ção"), ("coes", "ções"),
    ("xao", "xão"), ("xoes", "xões"), ("sao", "são"), ("soes", "sões"),
    ("istico", "ístico"), ("istica", "ística"), ("avel", "ável"), ("aveis", "áveis"), ("ivel", "ível"), ("iveis", "íveis"),
    ("edio", "édio"), ("exis", "éxis"), ("fisico", "físico"), ("fisica", "física"),
], key=lambda x: -len(x[0]))

# de que derivado sai cada sufixo (proexologia → proexológico; assistencial → assistencialidade); os demais saem da base
DERIVES = {"ologico": {"ologia"}, "ologo": {"ologia"}, "idade": {"al", "vel", "ico"}, "ismo": {"al", "ista"},
           "ista": {"ismo"}, "istico": {"ista", "ismo"}, "mente": {"al", "vel", "ico", "nte"}, "dor": {"ar"},
           "cao": {"ar"}, "vel": {"ar"}, "nte": {"ar"}, "ndo": {"ar"}, "ado": {"ar"}}

_lock = threading.Lock()
_cache: dict[tuple[Any, ...], dict[str, Any]] = {}
_words: tuple[int, dict[str, str]] | None = None
_vocab_cache: tuple[int, set[str]] | None = None
# prefixos opacos em palavras fusionadas do português (contudo ≠ tudo; procura ≠ cura)
_HEAD_OPAQUE = frozenset({"con", "com", "pro", "co"})
# prefixos curtos ou ambíguos que só destacam base quando a base é frequente e ligada/dominante
_HEAD_STRICT = frozenset({"in", "im", "i", "re", "pre", "bi", "tri", "uni", "sub", "dis"})
# substantivos que são apenas sufixos puros (evita "inter-ação" → "ação", "uni-dade" → "idade")
_SUFFIX_BASES = frozenset({
    "acao", "acoes", "idade", "idades", "logia", "logias", "ismo", "ismos",
    "ista", "istas", "mente", "mento", "mentos", "dor", "dora", "dores",
    "ador", "adora", "adores", "ivo", "iva", "ivos", "ivas", "avel", "ivel",
})
# substantivos gerais de enquadramento que, em locuções compostas («curso intermissivo», «estado vibracional»,
# «código pessoal de cosmoética»), não definem a família morfológica do conceito
_GENERIC_HEAD_NOUNS = frozenset({
    "curso", "cursos", "estado", "estados", "codigo", "codigos", "corpo", "corpos", "dupla", "duplas",
    "tarefa", "tarefas", "sinal", "sinais", "ficha", "fichas", "escola", "escolas", "periodo", "periodos",
    "nivel", "niveis", "efeito", "efeitos", "fator", "fatores", "ciclo", "ciclos", "escala", "escalas",
    "indice", "indices", "manual", "manuais", "metodo", "metodos", "modelo", "modelos", "padrao", "padroes",
    "plano", "planos", "principio", "principios", "processo", "processos", "programa", "programas",
    "projeto", "projetos", "quadro", "quadros", "regime", "regimes", "regra", "regras", "relacao", "relacoes",
    "senso", "serie", "series", "sistema", "sistemas", "tecnica", "tecnicas", "tempo", "tempos",
    "teoria", "teorias", "tipo", "tipos", "traco", "tracos", "valor", "valores", "zona", "zonas",
    "grupo", "grupos", "campo", "campos", "forma", "formas", "forca", "forcas", "grau", "graus",
    "meio", "meios", "modo", "modos", "obra", "obras", "onda", "ondas", "parte", "partes",
    "ponto", "pontos", "linha", "linhas", "rede", "redes", "ritmo", "ritmos", "sede", "setor", "setores",
    "tema", "temas", "teste", "testes", "vetor", "vetores", "vida", "vidas", "visao", "visoes",
    "estagio", "estagios", "pratica", "praticas", " fenomeno", "fenomenos", "atitude", "atitudes",
})
# adjetivos transversais amplos do corpus: quando acompanham um substantivo específico («comunidade extrafísica»,
# «assédio interconsciencial», «oficina extrafísica»), o núcleo específico continua sendo o substantivo
_BROAD_MODIFIERS = frozenset({
    "extrafisico", "extrafisica", "extrafisicos", "extrafisicas",
    "intrafisico", "intrafisica", "intrafisicos", "intrafisicas",
    "consciencial", "conscienciais", "interconsciencial", "interconscienciais", "intraconsciencial",
    "multidimensional", "multidimensionais", "pessoal", "pessoais", "grupal", "grupais",
    "evolutivo", "evolutiva", "evolutivos", "evolutivas", "lucido", "lucida", "lucidos", "lucidas",
    "humano", "humana", "humanos", "humanas", "geral", "gerais", "basico", "basica", "avancado", "avancada",
    "positivo", "positiva", "negativo", "negativa", "universal", "universais", "energetico", "energetica",
    "mental", "mentais", "emocional", "emocionais", "somatico", "somatica",
})


def _pick_head_word(head: str, th) -> tuple[str, bool]:
    """Escolhe a palavra-núcleo de `head` que realmente carrega a especificidade conceitual no corpus, e retorna
    `(word, allow_single_word_derivs)`. Em locuções compostas só por palavras gerais («dupla evolutiva»), evita
    explodir falsos cognatos de uma palavra só."""
    from .thesaurus.text import is_stopword

    parts = [w for w in head.split() if len(w) >= 4 and not is_stopword(w)]
    if not parts:
        w = max(head.split(), key=len)
        return w, " " not in head
    if " " not in head:
        return parts[0], True

    def specificity(w: str) -> tuple[int, int, int, int]:
        is_generic = w in _GENERIC_HEAD_NOUNS
        is_broad = w in _BROAD_MODIFIERS
        droot = derivational_root(w) or root_of(w, [])
        has_specialty = any(
            f"{droot}{suf}" in th.terms
            for suf in ("ologia", "iologia", "ista", "ivista", "ismo", "ivismo")
        ) if len(droot) >= 5 else False
        resolved = th.resolve(w) or w
        docs = int((th.terms.get(resolved) or {}).get("docs") or 0)
        # Prioridade: (1) não é substantivo genérico nem modificador transversal amplo,
        # (2) possui família neológica (-logia/-ista/-ismo) no Thesaurus,
        # (3) não é substantivo genérico isolado, (4) comprimento do radical, menor frequência genérica
        tier = 2 if (not is_generic and not is_broad) else (1 if not is_generic else 0)
        return (tier, 1 if has_specialty else 0, len(droot), -docs if docs else 0)

    chosen = max(parts, key=specificity)
    droot = derivational_root(chosen) or root_of(chosen, [])
    specific_enough = chosen not in _GENERIC_HEAD_NOUNS and chosen not in _BROAD_MODIFIERS and len(droot) >= 5
    return chosen, specific_enough



_rev_pref_cache: tuple[int, dict[str, set[str]]] | None = None


def _rev_prefixed(th) -> dict[str, set[str]]:
    """Mapa reverso: forma prefixada normalizada → bases no tesauro que a listam em forms."""
    global _rev_pref_cache
    if _rev_pref_cache is not None and _rev_pref_cache[0] == id(th):
        return _rev_pref_cache[1]
    rev: dict[str, set[str]] = {}
    for k, e in th.terms.items():
        if " " in k:
            continue
        for f in e.get("forms") or ():
            if f.get("kind") == "prefixed":
                rev.setdefault(f["form"], set()).add(k)
    _rev_pref_cache = (id(th), rev)
    return rev


def _prefix_splits(p: str, acc: tuple[str, ...] = ()) -> list[tuple[tuple[str, ...], str]]:
    """Partições (cadeia_de_prefixos, base) da palavra `p` mantendo base >= ROOT_MIN."""
    out: list[tuple[tuple[str, ...], str]] = []
    if acc and len(p) >= ROOT_MIN:
        out.append((acc, p))
    for c in _PREFIX_ORDER:
        cuts = (c, c[:-1]) if c[-1] in "aeiou" and len(c) > 2 else (c,)
        for cut in cuts:
            if not p.startswith(cut):
                continue
            rest = p[len(cut):]
            if len(rest) < ROOT_MIN:
                continue
            if cut != c and rest[:1] not in "aeiou":
                continue
            if c in PREFIX_BEFORE and rest[:1] not in PREFIX_BEFORE[c]:
                continue
            tails = [rest]
            if rest[:1] in "rs" and rest[:2] == rest[:1] * 2 and cut[-1] in "aeiou":
                tails.append(rest[1:])
            for r in tails:
                if len(r) >= ROOT_MIN:
                    out.extend(_prefix_splits(r, (*acc, c)))
    return out


def morph_base(word: str, th) -> str:
    """Resolve a base morfológica de palavra prefixada no tesauro, filtrando prefixos opacos ou ruído."""
    if " " in word or len(word) < ROOT_MIN + 2:
        return word
    w_entry = th.terms.get(word)
    w_docs = int((w_entry or {}).get("docs") or 0)
    listed_bases = _rev_prefixed(th).get(word, set())
    splits = _prefix_splits(word)
    if not splits:
        return word

    best: tuple[tuple[int, int, int, int], str] | None = None
    for pre, r in splits:
        if pre[0] in _HEAD_OPAQUE or r in _SUFFIX_BASES:
            continue
        r_entry = th.terms.get(r)
        if not r_entry or " " in r:
            continue
        r_docs = int(r_entry.get("docs") or 0)
        if r_docs < 2:
            continue
        listed = r in listed_bases
        if any(p in _HEAD_STRICT for p in pre):
            if r_docs < 50 or not (listed or r_docs >= max(50, w_docs // 3)):
                continue
        score = (1 if (r_docs >= 5 or listed) else 0, -len(r), 1 if listed else 0, r_docs)
        if best is None or score > best[0]:
            best = (score, r)
    if best is not None:
        return best[1]

    transparent = [
        r for pre, r in splits
        if len(r) >= 6 and r not in _SUFFIX_BASES
        and not any(p in _HEAD_OPAQUE or p in _HEAD_STRICT for p in pre)
    ]
    derivs = {d for r in transparent if len(d := derivational_root(r)) >= 5}
    if not derivs:
        return word
    fb_best: tuple[int, str] | None = None
    for bk, be in th.terms.items():
        if " " in bk or bk == word or bk in _SUFFIX_BASES:
            continue
        b_docs = int(be.get("docs") or 0)
        if b_docs < 10:
            continue
        if root_of(bk, []) in derivs and (fb_best is None or b_docs > fb_best[0]):
            fb_best = (b_docs, bk)
    return fb_best[1] if fb_best is not None else word


def _singular(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def derivative_stem(w: str) -> str:
    """A forma sem a vogal final e o plural: flexões do mesmo derivado têm o mesmo (assediador, assediadores)."""
    return re.sub(r"(?:[aeiou]+s?|s)$", "", w) or w


def root_of(head: str, variants: list[str]) -> str:
    """Radical: o começo comum da cabeça com as suas flexões principais, sem as vogais finais
    (assédio → assed; proéxis → proex, por proexologia; tenepes → tenepes)."""
    word = head
    common = word
    for v in variants:
        if v[:3] != word[:3]:
            continue
        n = 0
        while n < min(len(common), len(v)) and common[n] == v[n]:
            n += 1
        if n >= ROOT_MIN:
            common = common[:n]
    root = re.sub(r"[aeiou]+$", "", common)
    root = root if len(root) >= ROOT_MIN else common
    # 1.5.000: sem variante que o encurte, o radical sai pelo sufixo de derivação (decantação → decant, por decantar);
    # antes ficava «decantac», e «decantar» não entrava na família
    if root == re.sub(r"[aeiou]+$", "", head) or root == head:
        d = derivational_root(head)
        if d and d != root and root.startswith(d):
            root = d
    return root


def derivational_root(word: str) -> str:
    """O radical sem o sufixo de derivação do catálogo (-ção, -mento, -dor, -al…) e sem as vogais finais, com ao menos
    ROOT_MIN + 1 letras (projeção → proje, não proj); "" se a palavra não termina num sufixo do catálogo."""
    w = _singular(word)
    for end, _key in _ENDINGS:
        if w.endswith(end) and len(w) - len(end) >= ROOT_MIN + 1:
            stem = w[:-len(end)]
            r = re.sub(r"[aeiou]+$", "", stem)
            return r if len(r) >= ROOT_MIN + 1 else stem
    return ""


CORPUS_MAX = 30  # palavras do vocabulário do corpus com o radical que entram como candidatas (as de mais parágrafos)
_JUNK = re.compile(r"^[a-z]+$")


def _corpus_words(root: str, word: str) -> list[tuple[str, int]]:
    """1.5.000: as palavras do corpus inteiro com o radical (o vocabulário do MainServer, em cache no tesauro): as que
    começam por ele e as prefixadas (prefixo do catálogo + radical). Para raízes de 4 letras (ex.: «soma», «foco»),
    aceita apenas palavras com prefixo válido seguido da base ou plural («psicossoma», «megafocos»), evitando ruído."""
    if len(root) < ROOT_MIN:
        return []
    try:
        from . import contagens

        if len(root) == ROOT_MIN:
            ends = {word, _singular(word), word + "s"}
            out = contagens.words_with_suffix(ends, parse_prefixes)
        else:
            out = contagens.words_with_root(root, lambda before: parse_prefixes(before, root) is not None)
    except Exception:  # noqa: BLE001 — sem o MainServer, a família fica só com o tesauro
        log.warning("Vocabulário do corpus indisponível para o radical %r", root, exc_info=True)
        return []
    good = [(w, n) for w, n in out.items() if w != word and len(w) <= 30 and _JUNK.match(w)]
    return sorted(good, key=lambda x: -x[1])[:CORPUS_MAX]


def parse_prefixes(p: str, nxt: str = "") -> list[str] | None:
    """O que vem antes do radical, em prefixos do catálogo (a vogal final de um prefixo pode cair:
    megassédio = mega + assédio). `nxt`: o começo do radical; depois de prefixo terminado em vogal, o r e o s iniciais
    dobram (autorrecin = auto + recin, autossacrifício = auto + sacrifício), e a letra dobrada fica antes do radical.
    None se não se decompõe."""
    if not p:
        return []
    for c in _PREFIX_ORDER:
        for cut in ((c, c[:-1]) if c[-1] in "aeiou" and len(c) > 2 else (c,)):
            if not p.startswith(cut):
                continue
            tail = p[len(cut):]
            if c in PREFIX_BEFORE and (tail[:1] or nxt[:1]) not in tuple(PREFIX_BEFORE[c]):
                continue
            if tail and tail == nxt[:1] and tail in "rs" and cut[-1] in "aeiou":
                return [c]
            rest = parse_prefixes(tail, nxt)
            if rest is not None:
                return [c, *rest]
    return None


# o que pode vir entre o radical e o último sufixo: corpos de sufixos (ressom-átic-ológico, recex-ibil-idade,
# materi-al-iz-ado, exempl-ific-ar) e as vogais de ligação (consciênci-o-métrica)
_BODIES = sorted(["atic", "acion", "icion", "cion", "ic", "ibil", "abil", "al", "iz", "ific", "ament", "ment", "ist", "olog",
                  "metr", "centr", "terapeut", "graf", "gram", "iv", "ari", "io", "i", "o"], key=len, reverse=True)


def _chained(mid: str) -> bool:
    """O meio se decompõe em corpos de sufixo e vogais de ligação (a vogal temática «a», só no fim: exemplific-a-ção)."""
    if not mid or mid in ("a", "e"):
        return True
    return any(mid.startswith(b) and _chained(mid[len(b):]) for b in _BODIES)


def classify_suffix(tail: str, base_tails: set[str]) -> str | None:
    """Sufixo do que vem depois do radical: None = a própria base (ou flexão dela); "?" = derivado sem sufixo
    conhecido; "+" = junção com outra palavra. Sufixos encadeados valem pelo último (ressomaticológico → -lógico)."""
    t = _singular(tail)
    if t in base_tails or tail in base_tails:
        return None
    for end, key in _ENDINGS:
        if t.endswith(end):
            mid = t[:-len(end)]
            return key if len(mid) <= JUNCTION or _chained(mid) else "+"
    return "+" if len(t) > 6 else "?"


def _vocab() -> tuple[set[str], set[str]]:
    """As palavras do tesauro (cabeças, formas e as palavras dos nomes) e os radicais delas (5 letras ou mais),
    para conferir as junções."""
    global _vocab_cache
    from .thesaurus import service

    th = service.current()
    if _vocab_cache is None or _vocab_cache[0] != id(th):
        words = {k for k in th.terms if " " not in k} | {k for k in th.head_of if " " not in k} | set(known_words())
        stems = {st for st in map(derivative_stem, words) if len(st) >= 4}
        _vocab_cache = (id(th), (words, stems))
    return _vocab_cache[1]


# o que liga o radical à outra palavra de uma junção (grup-o-cármica, livr-e-arbítrio, ment-al-somática)
_JOINERS = ("", "a", "e", "i", "o", "al", "io")


def _is_word(w: str, words: set[str], stems: set[str]) -> bool:
    """Palavra do tesauro, ou derivado de uma (cármica, de carma; extrafisicamente, de física): o radical de uma
    palavra conhecida seguido de um final de sufixo."""
    if len(w) < 4:
        return False
    if w in words or _singular(w) in words:
        return True
    for k in range(len(w) - 1, 3, -1):
        if w[:k] in stems:
            rest = _singular(w[k:])
            if rest in ("a", "o", "e") or any(rest.endswith(e) and _chained(rest[:-len(e)]) for e, _ in _ENDINGS):
                return True
    return False


def joins_word(before: str, after: str, vocab: tuple[set[str], set[str]], whole: str = "", head: str = "") -> bool:
    """Junção de verdade: a palavra começa pela palavra-cabeça inteira (grupo + cármica), ou o que vem antes do
    radical, ou o que vem depois dele (sem a ligação e sem a consoante dobrada: energo-ssomática), é outra palavra
    do tesauro ou derivado de uma (mental + soma). Sem isso, a palavra só começa igual ao radical (fatos em Atos,
    estudo em Tudo, temperatura em Tempo)."""
    words, stems = vocab
    if before:
        # sem a consoante dobrada (sexo-ssomática, energo-ssoma) e sem a vogal de ligação (energ-o, de energia)
        if before[-1:] in ("r", "s") and whole[len(before):len(before) + 1] == before[-1] and before[-2:-1] in tuple("aeiou"):
            before = before[:-1]
        return len(before) >= 3 and (before in words or (before[-1] in "aeio" and len(before) >= 6 and before[:-1] in stems))
    if head and len(head) >= 4 and (whole.startswith(head) or whole.startswith(_singular(head))):
        return True
    for j in _JOINERS:
        if not after.startswith(j):
            continue
        w = after[len(j):]
        if _is_word(w, words, stems) or (w[:2] in ("ss", "rr") and _is_word(w[1:], words, stems)):
            return True
    return False


def known_words() -> dict[str, str]:
    """Palavra normalizada → grafia com acento, tiradas dos termos-cabeça do tesauro."""
    global _words
    from .thesaurus import service

    th = service.current()
    if _words is None or _words[0] != id(th):
        out: dict[str, str] = {}
        for entry in th.terms.values():
            for w in str(entry.get("term") or "").split():
                n = normalize_for_match(w)
                if n and " " not in n and n not in out and n != w.lower():
                    out[n] = w.lower()
        _words = (id(th), out)
    return _words[1]


def display(form: str, head_norm: str, head_term: str, known: dict[str, str]) -> str:
    """A forma com acento: a do tesauro, a da cabeça depois de um prefixo, ou a de um final comum."""
    if form in known:
        return known[form]
    if " " not in head_norm and form.endswith(head_norm) and len(head_term) == len(head_norm):
        return form[:-len(head_norm)] + head_term.lower()
    for plain, accented in _ACCENTS:
        for end in (plain, plain + "s"):
            if form.endswith(end):
                return form[:-len(end)] + accented + end[len(plain):]
    return form


def build(term: str, sources: list[str] | None = None) -> dict[str, Any]:
    """A família do termo nas obras dadas (vazio = corpus inteiro). Ver o docstring do módulo."""
    from .thesaurus import service

    th = service.current()
    sources = list(sources or [])
    norm = normalize_for_match(term)
    key = (id(th), norm, tuple(sorted(sources)))
    with _lock:
        if key in _cache:
            return _cache[key]
    head = th.resolve(norm) or th.resolve_expansion(norm) or norm
    entry = th.terms.get(head)
    if not entry and " " in norm:
        return _by_key_word(term, sources, th)
    if not entry or len(head) < ROOT_MIN:
        return {"found": False, "term": term}
    head_term = str(entry["term"])
    # num termo de várias palavras, escolhe a palavra de maior especificidade conceitual (ex.: «curso intermissivo» → «intermissivo»,
    # «comunidade extrafísica» → «comunidade»); se nenhuma palavra for específica («dupla evolutiva»), mantém apenas locuções
    word, allow_word_derivs = _pick_head_word(head, th)
    base_word = morph_base(word, th)
    base_entry = th.terms.get(base_word) or entry
    base_term = str(base_entry["term"]) if base_word != word and base_word in th.terms else head_term
    base_forms = base_entry.get("forms") or []
    forms = (entry.get("forms") or []) if base_entry is entry else [*base_forms, *(entry.get("forms") or [])]
    variants = [f["form"] for f in sorted(forms, key=lambda f: -int(f.get("docs") or 0))
                if f["kind"] == "variant" and int(f.get("docs") or 0) >= max(2, int(base_entry["docs"] or 0) // 100)]
    root = root_of(base_word, variants)
    head_tail = base_word[len(root):] if base_word.startswith(root) else ""
    base_tails = {head_tail, _singular(head_tail), head_tail + "s", ""}
    if head_tail.endswith("ao"):
        base_tails |= {head_tail[:-2] + "oes", head_tail[:-2] + "aes"}

    # candidatos: as formas da cabeça e da base (variantes, prefixados, derivados) e os termos-cabeça da mesma raiz
    cand: dict[str, dict[str, Any]] = {}
    if allow_word_derivs:
        for f in forms:
            if f["kind"] in ("variant", "prefixed", "compound") and " " not in f["form"] and root in f["form"]:
                cand.setdefault(f["form"], {"corpus": int(f.get("docs") or 0), "entry": False, "kind": f["kind"]})
    phrases: dict[str, int] = {}
    prefixed: dict[str, tuple[list[str], int]] = {}  # «proto-estado mundial» é o termo com prefixo, não uma locução
    for k, e in th.terms.items():
        if root not in k:
            continue
        if " " in k:
            if k != head and any(root in w for w in k.split()):
                pre = _prefixed_head(k, head)
                if pre:
                    prefixed[k] = (pre, int(e.get("docs") or 0))
                else:
                    phrases[k] = int(e.get("docs") or 0)
        elif allow_word_derivs:
            c = cand.setdefault(k, {"corpus": 0, "kind": "entry"})
            c["corpus"] = max(c["corpus"], int(e.get("docs") or 0))
            c["entry"] = True
    if " " not in head:
        cand.setdefault(head, {"corpus": int(entry["docs"] or 0), "kind": "entry"})["entry"] = True
    if allow_word_derivs and base_word != word and base_word in th.terms:
        cand.setdefault(base_word, {"corpus": int(base_entry["docs"] or 0), "kind": "entry"})["entry"] = True
    if allow_word_derivs:
        for w, n in _corpus_words(root, base_word):  # 1.5.000: as palavras comuns da mesma raiz (decantar)
            cand.setdefault(w, {"corpus": n, "kind": "corpus", "fromCorpus": True})
    words = sorted(cand, key=lambda k: -cand[k]["corpus"])[:WORDS_MAX]
    for keep in (head, base_word):
        if keep in cand and keep not in words:
            words.append(keep)
    top_phrases = sorted(phrases, key=lambda k: -phrases[k])[:PHRASES_MAX * 3]
    pref_keys = sorted(prefixed, key=lambda k: -prefixed[k][1])[:WORDS_MAX]
    if sources:
        from . import contagens  # as contagens da base de entrada (ADR 0001)

        counts = contagens.scoped_counts(words + top_phrases + pref_keys, sources)
    else:  # corpus inteiro: as contagens do tesauro
        counts = {**phrases, **{k: prefixed[k][1] for k in pref_keys}, **{w: cand[w]["corpus"] for w in words}}
    known = known_words()
    vocab = _vocab()

    members: list[dict[str, Any]] = []
    for w in words:
        i = w.find(root)
        pre = parse_prefixes(w[:i], root)
        suffix = classify_suffix(w[i + len(root):], base_tails)
        if pre is None:  # o que vem antes do radical não é prefixo conhecido: outra palavra
            pre, suffix = [], "+"
        if suffix == "+" and not pre and w not in (word, base_word) and not joins_word(w[:i], w[i + len(root):], vocab, w, base_word):
            continue  # nem derivado nem junção com outra palavra: só começa igual ao radical
        kind = "prefixo" if pre else "composto" if suffix == "+" else "sufixo" if suffix else "base"
        docs = int(counts.get(w) or 0)
        if w != word and docs <= 0:
            continue
        members.append({
            "form": w, "term": th.terms[w]["term"].lower() if w in th.terms and w != head else display(w, base_word, base_term, known),
            "docs": docs, "corpus": cand[w]["corpus"], "entry": bool(cand[w].get("entry")),
            "prefixes": pre, "suffix": suffix if suffix not in ("+", None) else None, "kind": kind, "head": w == word,
            **({"fromCorpus": True} if cand[w].get("fromCorpus") else {}),
        })
    for k in pref_keys:
        pre, corpus = prefixed[k]
        if int(counts.get(k) or 0) > 0:
            members.append({"form": k, "term": th.terms[k]["term"].lower(), "docs": int(counts[k]), "corpus": corpus,
                            "entry": True, "prefixes": pre, "suffix": None, "kind": "prefixo", "head": False})
    if word == head and not any(m["head"] for m in members):
        head_pre = parse_prefixes(word[:word.find(root)], root) if root in word else None
        head_pre = head_pre or []
        members.append({"form": head, "term": head_term, "docs": int(counts.get(head) or 0), "corpus": int(entry["docs"] or 0),
                        "entry": True, "prefixes": head_pre, "suffix": None,
                        "kind": "prefixo" if head_pre else "base", "head": True})
    for m in members:
        if m["head"]:
            m["term"] = head_term
    junctions = sorted((m for m in members if m["kind"] == "composto"), key=lambda m: -m["docs"])
    drop = {m["form"] for m in junctions[COMPOUNDS_MAX:]} | {m["form"] for m in junctions if m["docs"] < COMPOUND_MIN_DOCS}
    members = [m for m in members if m["form"] not in drop]
    members.sort(key=lambda m: (not m["head"], m["form"] != base_word, -m["docs"]))
    members = members[:MEMBERS_MAX]
    # as junções que o vocabulário colou («conscincobaia») voltam com o hífen do corpus, e a marca de gênero com os
    # parênteses, só na grafia exibida
    from .thesaurus import hyphen
    fix = hyphen.rejoin([m["form"] for m in members if not m["head"]], th)
    spell = hyphen.table(th)
    for m in members:
        if m["form"] in fix:
            m["term"] = "-".join(display(p, p, p, known) for p in fix[m["form"]].split("-"))
            m["hyphen"] = True
        elif "(" in ((spell.get(m["form"]) or {}).get("display") or ""):  # «paradireitólogo(a)»
            m["term"] = spell[m["form"]]["display"]
    _link(members)

    locs = [{"form": k, "term": th.terms[k]["term"], "docs": int(counts.get(k) or 0)} for k in top_phrases]
    locs = sorted((l for l in locs if l["docs"] > 0), key=lambda l: -l["docs"])[:PHRASES_MAX]

    out = {
        "found": True, "term": term, "head": head, "headTerm": head_term, "word": base_word,
        **({"baseTerm": base_term} if base_word != word else {}),
        "root": root, "rootDisplay": _root_display(root, base_word, base_term),
        "scope": sources, "members": members, "phrases": locs,
        "prefixes": _branches(members, "prefixo"), "suffixes": _branches(members, "sufixo"),
        "lineage": _lineage(members),
        "heat": _heat(members, sources),
    }
    with _lock:
        if len(_cache) > 64:
            _cache.clear()
        _cache[key] = out
    return out


def _prefixed_head(k: str, head: str) -> list[str] | None:
    """Os prefixos, se a frase `k` é a cabeça com prefixo colado por hífen na primeira palavra («proto-estado mundial»
    para «estado mundial»); None se for outra frase."""
    toks = k.split()
    if "-" not in toks[0]:
        return None
    pre, first = toks[0].split("-", 1)
    if [first, *toks[1:]] != head.split():
        return None
    return parse_prefixes(pre, first) or None


def _by_key_word(term: str, sources: list[str], th) -> dict[str, Any]:
    """Locução fora do Thesaurus («livro dos credores»): a família da palavra-chave, a palavra de conteúdo mais rara
    da frase que é termo-cabeça («Credores»), com as expressões irmãs do corpus entre as locuções (`via` diz isso)."""
    from . import compound

    try:
        key = compound.key_word(term, sources)
        head = th.resolve(normalize_for_match(key)) if key else None
        if not head or head not in th.terms:
            return {"found": False, "term": term}
        base = build(str(th.terms[head]["term"]), sources)
        if not base.get("found"):
            return {"found": False, "term": term}
        sisters = [{"form": normalize_for_match(x["term"]), "term": x["term"], "docs": x["docs"], "sister": True}
                   for x in compound.sister_phrases(term, sources)]
        own_term, own_docs = compound.phrase_display(term, sources)
    except Exception:  # noqa: BLE001  (sem a palavra-chave, sem família)
        log.warning("Família pela palavra-chave de %r indisponível", term, exc_info=True)
        return {"found": False, "term": term}
    # a própria locução pesquisada abre a lista, na grafia do corpus
    own = [{"form": normalize_for_match(term), "term": own_term, "docs": own_docs, "own": True}] if own_docs else []
    seen = {p["form"] for p in own + sisters}
    phrases = own + sisters + [p for p in base["phrases"] if p["form"] not in seen]
    return {**base, "term": term, "phrases": phrases[:PHRASES_MAX], "via": {"term": term, "key": base["headTerm"]}}


def _root_display(root: str, word: str, head_term: str) -> str:
    """O radical com a grafia da cabeça (assed → asséd)."""
    w = next((x for x in head_term.split() if normalize_for_match(x) == word), head_term)
    return w[:len(root)].lower() if len(w) == len(word) and word.startswith(root) else root


def _link(members: list[dict[str, Any]]) -> None:
    """Pai de cada membro na árvore de derivação: sem o primeiro prefixo (autodesassédio → desassédio) ou,
    sem prefixo, o derivado mais longo de que ele parte (assistencialidade → assistencial). Flexões do mesmo
    derivado (assediador, assediadores) são irmãs."""
    by_form = {m["form"]: m for m in members}
    head = next((m for m in members if m["head"]), None)
    root_m = next((m for m in members if m["kind"] == "base" and not m["prefixes"]), None) or head
    for m in members:
        m["parent"] = None
        if m is root_m:
            continue
        if m["prefixes"]:
            first = m["prefixes"][0]
            for cut in (first, first[:-1]):
                rest = m["form"][len(cut):]
                if not m["form"].startswith(cut):
                    continue
                # o r e o s dobrados depois do prefixo voltam a um só (autorrecinologia → recinologia)
                rest = next((x for x in (rest, rest[1:] if rest[:2] in ("rr", "ss") else "") if x in by_form), None)
                if rest:
                    m["parent"] = rest
                    break
        if m["parent"] is None:
            # entre os de mesmos prefixos: interassistenciológico → interassistenciologia
            best = _derived_from(m, [o for o in members if o is not m and o["prefixes"] == m["prefixes"]])
            m["parent"] = (best or root_m or {}).get("form")


def _derived_from(m: dict[str, Any], pool: list[dict[str, Any]]) -> dict[str, Any] | None:
    """O derivado mais longo de que `m` parte (o radical dele começa `m`, com um sufixo de que `m` pode sair)."""
    stem = derivative_stem(m["form"])
    best, best_len = None, -1
    for o in pool:
        s = derivative_stem(o["form"])
        if len(s) >= len(stem) or not stem.startswith(s):
            continue
        if o["suffix"] and o["suffix"] not in DERIVES.get(m["suffix"] or "", ()):
            continue
        if len(s) > best_len or (len(s) == best_len and o["docs"] > best["docs"]):
            best, best_len = o, len(s)
    return best


def _lineage(members: list[dict[str, Any]]) -> list[str]:
    """A cadeia de derivação mais longa a partir da base (desempate: a que termina no membro mais frequente)."""
    by_form = {m["form"]: m for m in members}
    root_form = next((m["form"] for m in members if m["parent"] is None), "")

    def chain(m: dict[str, Any]) -> list[str]:
        out, seen = [], set()
        while m and m["form"] not in seen:
            seen.add(m["form"])
            out.append(m["form"])
            m = by_form.get(m["parent"]) if m["parent"] else None
        return out[::-1]

    chains = [c for c in (chain(m) for m in members) if c and c[0] == root_form]
    if not chains:
        return []
    best = max(chains, key=lambda c: (len(c), by_form[c[-1]]["docs"]))
    return best if len(best) > 1 else []


def _branches(members: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    """Ramos do mapa: um por prefixo (o primeiro da cadeia) ou por sufixo, com os membros e os parágrafos somados."""
    out: dict[str, dict[str, Any]] = {}
    for m in members:
        if m["kind"] != kind:
            continue
        k = m["prefixes"][0] if kind == "prefixo" else m["suffix"]
        if not k:
            continue
        if kind == "prefixo":
            info = {"label": f"{k}-", "meaning": PREFIXES.get(k, "")}
        else:
            info = SUFFIX_INFO.get(k) or {"label": f"-{k}", "meaning": ""}
        b = out.setdefault(k, {"key": k, **info, "forms": [], "docs": 0})
        b["forms"].append(m["form"])
        b["docs"] += m["docs"]
    return sorted(out.values(), key=lambda b: -b["docs"])


def _heat(members: list[dict[str, Any]], sources: list[str]) -> dict[str, Any] | None:
    """Parágrafos de cada membro em cada obra (uma consulta por obra). None sem obras escolhidas."""
    if not sources or len(sources) > HEAT_SOURCES:
        return None
    from . import contagens  # as contagens da base de entrada (ADR 0001)

    forms = [m["form"] for m in sorted(members, key=lambda m: (not m["head"], -m["docs"])) if m["docs"] > 0][:HEAT_FORMS]
    if not forms:
        return None
    counts = {sid: contagens.scoped_counts(forms, [sid]) for sid in sources}
    return {"forms": forms, "sources": sources,
            "counts": {f: {sid: int(counts[sid].get(f) or 0) for sid in sources} for f in forms}}
