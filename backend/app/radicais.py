"""Os radicais de uma palavra, num lugar só. Cada uso pede um corte diferente, e cada um tem o seu nome:

- `flexao`: o radical que recebe as terminações de gênero e número (lúcida → lúcid), para a busca de uma locução;
- `corte`: o começo da palavra, duas letras a menos e um mínimo (recéxis → recex), para casar títulos e candidatos;
- `derivado`: a forma sem a vogal final e o plural, a mesma para as flexões de um derivado (assediadores → assediador);
- `derivacional`: o radical sem o sufixo de derivação do catálogo (projeção → proje; assediadores → assed);
- `comum`: o começo comum da cabeça com as variantes (proéxis, proexologia → proex), ou o derivacional;
- `com_prefixo`: o radical que guarda o prefixo (dessomatologia → dessomat), para saber se uma forma é da família do
  próprio termo ou só da palavra sem o prefixo (soma, ressoma);
- `temas`: as formas da cabeça que o tesauro tenta como começo de derivados (proexis → proex).

As palavras chegam normalizadas (sem acento, minúsculas), menos em `flexao`, que guarda os acentos da locução.
"""
from __future__ import annotations

import re

from .textutil import norm

ROOT_MIN = 4          # radical mais curto que isso pega palavras demais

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
TERMINACOES = sorted(((e, key) for key, ends, _, _ in SUFFIXES for e in ends), key=lambda x: -len(x[0]))


def flexao(word: str) -> str:
    """O radical que recebe as terminações de gênero e número: lúcida → lúcid, consciencial → consciencia,
    projeção → projeç, conscin → conscin."""
    w = word.lower()
    if w.endswith(("ão", "ões", "ãos", "ães")):
        return re.sub(r"(ão|ões|ãos|ães)$", "", w)
    if re.search(r"[aeiou]l$", norm(w)):
        return w[:-1]
    return re.sub(r"(as|os|es|a|o|e|s)$", "", w) if len(w) > 4 else w


def corte(word: str, minimo: int) -> str:
    """O começo da palavra com duas letras a menos, sem ficar abaixo de `minimo` (a palavra curta fica inteira)."""
    return word if len(word) <= minimo else word[:max(minimo, len(word) - 2)]


def derivado(w: str) -> str:
    """A forma sem a vogal final e o plural: flexões do mesmo derivado têm o mesmo (assediador, assediadores)."""
    return re.sub(r"(?:[aeiou]+s?|s)$", "", w) or w


def singular(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def derivacional(word: str) -> str:
    """O radical sem o sufixo de derivação do catálogo (-ção, -mento, -dor, -al…) e sem as vogais finais, com ao menos
    ROOT_MIN + 1 letras (projeção → proje, não proj); "" se a palavra não termina num sufixo do catálogo."""
    w = singular(word)
    for end, _key in TERMINACOES:
        if w.endswith(end) and len(w) - len(end) >= ROOT_MIN + 1:
            stem = w[:-len(end)]
            r = re.sub(r"[aeiou]+$", "", stem)
            return r if len(r) >= ROOT_MIN + 1 else stem
    return ""


def comum(head: str, variants: list[str]) -> str:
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
        d = derivacional(head)
        if d and d != root and root.startswith(d):
            root = d
    return root


# os finais que `com_prefixo` tira, um por vez, do mais longo ao mais curto dentro de cada família de final
_FINAIS = [re.compile(f"(?:{x})$") for x in (
    "[aei]dor(?:a|es|as)?", "[aei]ntes?", "istic[oa]s?", "ologia", "ologic[oa]s?", "logia", "alidade", "icidade",
    "ividade", "idade", "amento", "imento", "acao", "icao", "cao", "ismo", "ista", "ica", "ico", "es", "is", "as", "os",
    "[aeiou]s?")]


def com_prefixo(term: str) -> str:
    """O radical do termo com o prefixo dele: dessoma → dessom, cosmoeticologia → cosmoet, governante → govern. Tira um
    final depois do outro, sem ficar abaixo de ROOT_MIN letras."""
    w = norm(term).replace(" ", "").replace("-", "")
    while True:
        for final in _FINAIS:
            stem = final.sub("", w)
            if stem != w and len(stem) >= ROOT_MIN:
                w = stem
                break
        else:
            return w


def da_familia(term: str, form: str) -> bool:
    """`form` (palavra ou expressão) contém o radical do termo com o prefixo: «dessomática» é da família de «dessoma»;
    «ressoma» e «soma» não são. Só decide para o termo de uma palavra: a família da locução tem regra própria."""
    if len(norm(term).split()) != 1:
        return True
    return com_prefixo(term) in norm(form).replace(" ", "").replace("-", "")


def temas(term: str, minimo: int) -> list[str]:
    """A cabeça e as formas dela sem o final -is/-es e sem a vogal final, cada uma com ao menos `minimo` letras."""
    out = [term]
    if term.endswith(("is", "es")) and len(term) - 2 >= minimo:
        out.append(term[:-2])
    if term[-1] in "aeiou" and len(term) - 1 >= minimo:
        out.append(term[:-1])
    return out
