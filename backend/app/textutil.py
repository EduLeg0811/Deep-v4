"""Utilidades de texto: normalização, casamento do termo e Markdown inline do corpus."""
from __future__ import annotations

import re
import unicodedata

_OPERATORS = {"and", "or", "not", "e", "ou", "nao"}


def strip_accents(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", value) if unicodedata.category(c) != "Mn")


def norm(value: str) -> str:
    """Minúsculas, sem acentos, sem marcação Markdown, espaços colapsados."""
    value = strip_accents(str(value or "").lower()).replace("*", "")
    value = re.sub(r"[^\w\s-]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


_BOOL_CHARS = re.compile(r'[&|!*()"]')


def term_and_inflections(query: str) -> list[str] | None:
    """«Consciência | consciencias»: o termo e as suas flexões unidos por OU (a consulta que o Thesaurus monta), que o
    MainServer pontua como um termo só. None para qualquer outra consulta: palavras diferentes por OU («proéxis |
    tenepes»), E, NÃO, frase, curinga, parênteses ou palavra só."""
    words = [w.strip() for w in query.split("|")]
    if len(words) < 2 or any(not w or not re.fullmatch(r"[\w'-]+", w) for w in words):
        return None
    return words if all(is_inflection(words[0], w) for w in words[1:]) else None


def to_engine_syntax(query: str) -> str:
    """Aceita também AND/OR/NOT (E/OU/NÃO) e converte para & | ! do MainServer."""
    q = re.sub(r"\s+(AND|E)\s+", " & ", query)
    q = re.sub(r"\s+(OR|OU)\s+", " | ", q)
    q = re.sub(r"(^|\s|\()(NOT|NÃO|NAO)\s+", r"\1!", q)
    return q.strip()


def is_boolean(query: str) -> bool:
    return bool(_BOOL_CHARS.search(query))


_SPLIT_PREFIXES = (
    "auto", "para", "inter", "intra", "multi", "anti", "retro", "super", "hiper",
    "holo", "mega", "mini", "poli", "proto", "pseudo", "trans", "ultra", "des", "neo", "re", "de",
)


def _word_pat(w: str) -> str:
    """Padrão regex de uma palavra normalizada; tolera espaço/hífen acidental após prefixo («de puração» no corpus)."""
    for pref in _SPLIT_PREFIXES:
        if w.startswith(pref) and len(w) - len(pref) >= 6:
            return re.escape(pref) + r"[\s-]?" + re.escape(w[len(pref):])
    return re.escape(w)


def term_regexes(query: str) -> list[re.Pattern[str]]:
    """Padrões (sobre texto normalizado) para os termos positivos de uma consulta booleana."""
    phrases = re.findall(r'"([^"]+)"', query)
    rest = re.sub(r'"[^"]+"', " ", query)
    rest = re.sub(r"[()&|]", " ", rest)
    rest = re.sub(r"!\s*\S+", " ", rest)  # termos negados não são destacados
    tokens = [t for t in rest.split() if t]
    words: list[str] = []
    for tok in tokens:
        star = tok.endswith("*")
        low = norm(tok)
        if not low or low in _OPERATORS:
            continue
        words.append(low + ("*" if star else ""))
    pats: list[re.Pattern[str]] = []
    for ph in phrases:
        pats.append(re.compile(r"\b" + re.escape(norm(ph)) + r"\b"))
    if len(words) > 1 and not phrases and not is_boolean(query):
        # Termo composto simples: tratado como frase (mesma regra do MainServer).
        pats.append(re.compile(r"\b" + re.escape(" ".join(w.replace("*", "") for w in words)) + r"\b"))
        return pats
    for w in words:
        if "*" in w:
            body = re.escape(w.replace("*", "\u0000")).replace("\u0000", r"\w*")
            pats.append(re.compile(r"\b" + body + r"\b"))
        else:
            pats.append(re.compile(r"\b" + _word_pat(w) + r"\b"))
    return pats


def contains_term(text: str, pats: list[re.Pattern[str]]) -> bool:
    n = norm(text)
    return any(p.search(n) for p in pats)


_QUERY_TOKEN = re.compile(r'"[^"]+"|[()&|!]|[^\s()&|!"]+')


def query_matches(text: str, query: str) -> bool:
    """Se o texto satisfaz a consulta inteira, como a busca léxica a lê: `&` (e também palavras lado a lado) pede
    todas as partes, `|` uma delas, `!` nega, parênteses agrupam, `"..."` é frase e `*` curinga. A consulta sem
    operador é o termo (o composto, como frase). Consulta malformada: basta uma das partes ocorrer."""
    query = str(query or "").strip()
    if not query:
        return False
    n = norm(text)
    if not is_boolean(query):
        return contains_term(text, term_regexes(query))
    tokens = _QUERY_TOKEN.findall(query)
    pos = 0

    def peek() -> str | None:
        return tokens[pos] if pos < len(tokens) else None

    def atom() -> bool:
        nonlocal pos
        tok = peek()
        if tok is None or tok in (")", "&", "|"):
            raise ValueError(query)
        pos += 1
        if tok == "!":
            return not atom()
        if tok == "(":
            got = alternatives()
            if peek() != ")":
                raise ValueError(query)
            pos += 1
            return got
        pats = term_regexes(tok if tok.startswith('"') or "*" in tok else f'"{tok}"')
        return any(p.search(n) for p in pats)

    def conjunction() -> bool:
        nonlocal pos
        got = atom()
        while (tok := peek()) is not None and tok not in ("|", ")"):
            if tok == "&":
                pos += 1
            got = atom() and got
        return got

    def alternatives() -> bool:
        nonlocal pos
        got = conjunction()
        while peek() == "|":
            pos += 1
            got = conjunction() or got
        return got

    try:
        got = alternatives()
        if pos != len(tokens):
            raise ValueError(query)
        return got
    except ValueError:
        return contains_term(text, term_regexes(query))


GAP = "[…]"


def _keep_units(parts: list[str], keep: list[int], sep: str) -> str:
    out: list[str] = []
    last = -1
    for i in keep:
        if (last >= 0 and i != last + 1) or (last < 0 and i > 0):
            out.append(GAP)
        out.append(parts[i])
        last = i
    if keep and keep[-1] != len(parts) - 1:
        out.append(GAP)
    return sep.join(out)


def trim_list_paragraph(text: str, pats: list[re.Pattern[str]], max_chars: int = 1400) -> tuple[str, bool]:
    """Recorta parágrafos muito longos em torno do termo. Devolve (texto, foi_resumido).

    - Parágrafo-lista (itens separados por ' | '): abertura + itens com o termo.
    - Transcrição (linhas com '\\n'): linhas com o termo e uma linha vizinha de cada lado.
    - Bloco corrido: frases com o termo e uma frase vizinha de cada lado.
    """
    text = text.replace("\r\n", "\n").strip()
    if len(text) <= max_chars:
        return text, False
    if " | " in text:
        parts = [p.strip() for p in text.split(" | ")]
        keep = [0] + [i for i, p in enumerate(parts) if i > 0 and contains_term(p, pats)]
        if len(keep) == len(parts):
            return text, False
        return _keep_units(parts, keep, " | "), True
    if "\n" not in text:
        focused = _focus_sentences(text, pats)
        return focused, focused != text
    # Transcrição: só as linhas com o termo; linhas longas são recortadas por frases.
    lines = [p.strip() for p in text.split("\n") if p.strip()]
    hits = [i for i, p in enumerate(lines) if contains_term(p, pats)]
    if not hits:
        return text, False
    parts = [(_focus_sentences(lines[i], pats) if len(lines[i]) > 450 else lines[i]) for i in range(len(lines))]
    out = _keep_units(parts, hits, "\n")
    if len(out) > max_chars * 2:
        out = _keep_units(parts, hits[:6], "\n")
        if not out.endswith(GAP):
            out += "\n" + GAP
    return out, True


_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÀ-Ý0-9*\"“(])")


def _focus_sentences(text: str, pats: list[re.Pattern[str]]) -> str:
    """Frases com o termo e uma frase vizinha de cada lado; lacunas viram ' […] '."""
    sents = [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]
    hits = [i for i, s in enumerate(sents) if contains_term(s, pats)]
    if not hits:
        return text
    keep = sorted({j for i in hits for j in (i - 1, i, i + 1) if 0 <= j < len(sents)})
    if len(keep) == len(sents):
        return text
    return _keep_units(sents, keep, " ").replace(f" {GAP} ", f" {GAP} ")


_STAR_RUN = re.compile(r"\*{1,3}")


def inline_runs(text: str) -> list[tuple[str, bool, bool]]:
    """Converte o Markdown inline do corpus em segmentos (texto, negrito, itálico).

    Máquina de estados por corridas de asteriscos: '*' alterna itálico, '**' alterna
    negrito, '***' alterna ambos. Funciona com aninhamentos como
    '**Acesso ao *Conselho*** (IC)' e com ênfases intrapalavra ('Traf*a*rologia').
    """
    runs: list[tuple[str, bool, bool]] = []
    bold = italic = False
    pos = 0
    for m in _STAR_RUN.finditer(text):
        if m.start() > pos:
            runs.append((text[pos:m.start()], bold, italic))
        k = len(m.group())
        if k == 3:
            bold, italic = not bold, not italic
        elif k == 2:
            bold = not bold
        else:
            italic = not italic
        pos = m.end()
    if pos < len(text):
        runs.append((text[pos:], bold, italic))
    return [r for r in runs if r[0]]


def plain(text: str) -> str:
    return re.sub(r"\*+", "", str(text or ""))


_ENFASE_PARTIDA = re.compile(r"(?<=[^\W\d_])\*+(?=[^\W\d_])")
_PALAVRA_PARTIDA = re.compile(r"\**[^\W\d_]+(?:\*+[^\W\d_]+)+\**")


def _junta_palavra(m: re.Match[str]) -> str:
    word = m.group(0)
    whole = _ENFASE_PARTIDA.sub("", word)
    if len(_ENFASE_PARTIDA.findall(word)) % 2:  # ênfase só no prefixo ou no sufixo: a marca da borda ficaria solta
        whole = whole.strip("*")
    return whole


def sem_enfase_partida(text: str) -> str:
    """Junta a palavra que a ênfase Markdown parte ao meio, para a IA ler a palavra inteira: `autotraf*****o*****r` →
    `autotrafor`, `*reci*clagem` → `reciclagem`, `ag*ouro*` → `agouro`. A ênfase da palavra inteira (`**termo**`,
    `*termo*`) fica, e a que abre numa palavra e fecha noutra (`**autotraf*****o*****r intelectual,**`) também."""
    return _PALAVRA_PARTIDA.sub(_junta_palavra, text)


_DEGREE = ("inho", "inha", "zinho", "zinha", "issimo", "issima", "ona", "zao")


_PREPOSITION_FORMS = {"de", "do", "da", "dos", "das"}


def is_inflection(term: str, form: str) -> bool:
    """Flexão em qualquer direção, inclusive em locuções (a preposição com ou sem artigo: «recuperação de cons» e
    «recuperação dos cons»), ou grafia com hífen."""
    t, f = norm(term), norm(form)
    a, b = t.replace("-", " ").split(), f.replace("-", " ").split()
    return bool(t != f and a and len(a) == len(b)
                and all(x == y or _inflection(x, y) or _inflection(y, x)
                        or (len(a) > 1 and x in _PREPOSITION_FORMS and y in _PREPOSITION_FORMS)
                        for x, y in zip(a, b)))


def _inflection(t: str, f: str) -> bool:
    """Flexão de número, gênero ou grau a partir da forma de referência."""
    if not t or not f:
        return False
    plural = {t + "s", t + "es"}
    if t.endswith("ao"):
        plural |= {t[:-2] + "oes", t[:-2] + "aes", t[:-2] + "aos"}
    if t.endswith("l"):
        plural |= {t[:-1] + "is", t[:-1] + "eis"}
    if t.endswith("m"):
        plural.add(t[:-1] + "ns")
    if f in plural:
        return True
    gender = set()
    if t[-1:] in ("o", "a"):
        gender |= {t[:-1] + ("a" if t.endswith("o") else "o")}
    if len(t) >= 4 and t[-2:] in ("os", "as"):
        gender |= {t[:-2] + ("as" if t.endswith("os") else "os"), t[:-2] + "o", t[:-2] + "a"}
    if t.endswith("or"):
        gender.add(t + "a")
    if f in gender or f in {g + "s" for g in gender}:
        return True
    stem = t[:-1] if t[-1:] in "aeo" else t
    base = f[:-1] if f.endswith("s") else f
    return base.startswith(stem) and base[len(stem):] in _DEGREE


NAMED_TECHNIQUE = re.compile(r"\*{1,2}((?:técnica|método|protocolo)\s+[^*\n]{3,110})\*{1,2}", re.IGNORECASE)


def name_mentions(name: str, term: str) -> bool:
    """O nome contém o termo inteiro ou uma de suas flexões."""
    key, label = norm(term), norm(name)
    return bool(key and (f" {key} " in f" {label} " or any(is_inflection(key, word) for word in label.split())))
