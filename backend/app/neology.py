"""Aba Neologia: o termo dentro do corpus da Conscienciologia (a Terminologia o analisa na língua comum, sem o corpus).

Sem IA, pelo corpus (MainServer e tesauro local):
- cronologia: em que obras o termo aparece, pela ordem da 1ª publicação de cada obra (`config.SOURCE_EDITIONS`, da
  planilha das datas; sem a obra na planilha, a data do registro: Questionário, Minitertúlia), com o primeiro parágrafo de cada obra na ordem dela;
- locuções: as expressões com o termo (a Fatologia do verbete, as locuções do tesauro e as que o corpus repete:
  «técnica da X», «binômio X-Y», «X de Y», «X grupal»), agrupadas pela palavra que as abre, com os parágrafos de cada uma;
- neologismos derivados: a família léxica (prefixos e sufixos), com o ano da obra mais antiga em que cada um aparece.

Com IA, uma chamada: a Etimologia conscienciológica, que lê a cronologia, os primeiros parágrafos e as definições, e cita
[T#]. As definições (card Definologia) vêm do Sentido pelo corpus (corpus_sense.py), que já julga cada parágrafo.

Tudo é refinamento: o que falhar (servidor, tesauro, IA) fica vazio e a pesquisa segue.
"""
from __future__ import annotations

import logging
import re
import time
from collections import Counter
from typing import Any, Callable

from . import mainserver as ms
from .config import SOURCE_EDITIONS
from .textutil import inline_runs, is_inflection, norm, plain

log = logging.getLogger("deepresearch.neology")

DATED = ("ecwv", "ec-all", "quest", "mini-arlindo")  # obras com a data de cada registro
DATED_SCAN = 200       # registros lidos para achar o mais antigo numa obra datada
FIRST_CHARS = 700      # texto guardado do primeiro parágrafo de cada obra
TEXTS_MAX = 1500       # parágrafos com o termo lidos para achar as locuções
LOC_MIN = 2            # trechos dos encontrados para uma locução genérica («dívida de gratidão») entrar
LOC_MAX = 60           # locuções devolvidas
LOC_WORDS = 6          # palavras de uma locução da Fatologia do verbete
DERIVED_MAX = 30
DEFS_MAX = 24          # definições listadas no card Definologia

_YEAR = re.compile(r"\b(1[89]\d\d|20\d\d)\b")
_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
# 1.4.161: os algarismos também são palavras («técnica das 3 cadeiras»): sem eles a locução extraída («técnica das
# cadeiras») não existia no texto e a busca pelos trechos a descartava
_TOK = re.compile(r"[^\W_]+(?:-[^\W_]+)*")
_CLAUSE = re.compile(r"[.;:!?()\[\]«»\"“”,—–]")

CONN = {"de", "da", "do", "das", "dos"}
ARTS = {"a", "o", "as", "os", "um", "uma"}
STOP = CONN | ARTS | {
    "e", "ou", "em", "no", "na", "nos", "nas", "com", "por", "para", "pela", "pelo", "pelas", "pelos", "que", "se", "ao",
    "aos", "sua", "seu", "suas", "seus", "mais", "muito", "muita", "sem", "sobre", "entre", "como", "quando", "onde",
    "este", "esta", "esse", "essa", "isso", "isto", "aquele", "aquela", "outro", "outra", "toda", "todo", "todos",
    "todas", "cada", "qual", "quais", "nao", "sim", "ja", "tambem", "ainda", "apenas", "ser", "estar", "ter", "haver",
    "pode", "podem", "deve", "devem", "faz", "fazer", "mesmo", "mesma", "propria", "proprio", "tal", "tais", "lhe",
    "ate", "desde", "apos", "contra", "segundo", "conforme", "nem", "pois", "porque", "assim", "logo", "bem", "mal",
    "vez", "vezes", "dia", "parte", "forma", "modo", "tipo", "caso", "exemplo", "ponto", "nivel", "base", "dentro",
    "fora", "qualquer", "quaisquer", "antes", "depois", "durante", "atraves", "alguma", "algum", "nenhum", "nenhuma",
    "varios", "varias", "demais", "maneira", "ambos", "ambas", "pessoa", "pessoas", "coisa", "coisas", "outros", "outras", "seja", "sendo", "sido", "foi", "era", "sao", "esta", "estao",
    "partir",  # 1.4.226: «a partir do paracérebro» não é locução
}
ADJ_END = ("al", "ais", "ico", "ica", "icos", "icas", "ivo", "iva", "ivos", "ivas", "ario", "aria", "arios", "arias",
           "ar", "ares", "ente", "entes", "ante", "antes", "oso", "osa", "osos", "osas", "ista", "istas", "ivel", "avel",
           "eis", "orio", "oria", "ico", "ifico", "ifica", "ado", "ada", "ados", "adas", "ido", "ida")

# os grupos de locuções, pela palavra que as abre (sem acento); o resto vai para «Outras locuções»
LOC_GROUPS: list[tuple[str, str, tuple[str, ...]]] = [
    ("tecnicas", "Técnicas", ("tecnica", "tecnicas")),
    ("nomios", "Binômios, trinômios e polinômios", ("binomio", "binomios", "trinomio", "trinomios", "tetranomio",
                                                     "pentanomio", "polinomio", "polinomios")),
    ("principios", "Princípios, leis, teorias e códigos", ("principio", "principios", "lei", "leis", "teoria", "teorias",
                                                           "teatica", "paradigma", "codigo", "codigos", "regra")),
    ("sindromes", "Síndromes, estados e condições", ("sindrome", "sindromes", "condicao", "estado", "estados")),
]
TYPED = {w: k for k, _l, ws in LOC_GROUPS for w in ws}
NOMIOS = set(LOC_GROUPS[1][2])
DERIVED_KINDS = ("prefixo", "sufixo", "composto")
PREFIXES = {"pre", "pos", "pro", "anti", "mini", "maxi", "mega", "auto", "hetero", "para", "inter", "intra", "extra",
            "semi", "super", "hiper", "micro", "macro", "multi", "poli", "mono", "neo", "pseudo", "proto", "contra",
            "ante", "sub", "sobre", "ultra", "omni", "cosmo", "trans", "re", "des"}

_REMEDIATION_STEMS = (
    "desassedi", "desbloquei", "desintrus", "desobss", "eliminac", "superac",
    "profilax", "autoterap", "terapeut", "antidot", "erradicac", "neutralizac",
    "libertac", "desconstruc", "combate a", "combate ao", "combate dos", "combate das"
)
_HOMEO_STEMS = (
    "orto", "cosmo", "mega", "maxi", "higio", "homeo", "amparo", "tar", "assist", "frater",
    "lucid", "teatic", "tares", "recin", "evoluc", "autodiscern", "desassombr", "reciclag",
    "autossuperac", "tarap", "apares"
)
_NOSO_STEMS = (
    "pato", "anti", "pseudo", "mono", "sub", "obss", "intrus", "trafar", "assedi", "bloquei",
    "fob", "toxic", "patol", "dissonan", "estagnac", "déficit", "deficit", "conflit"
)


def infer_item_polarity(form: str, group: str = "") -> str:
    """Classifica a polaridade evolutiva de uma locução ou derivado neológico:
    'homeostatico' (traço/processo evolutivo, ortopensênico ou de remediação),
    'nosografico' (patologia, assédio, trafar, bloqueio) ou 'neutro'."""
    f = norm(form).lower()
    if group == "sindromes":
        return "nosografico"
    for stem in _REMEDIATION_STEMS:
        if stem in f:
            return "homeostatico"
    for stem in _NOSO_STEMS:
        if stem in f:
            return "nosografico"
    for stem in _HOMEO_STEMS:
        if stem in f:
            return "homeostatico"
    if group == "principios":
        return "homeostatico"
    return "neutro"


_VALID_POLARITIES = frozenset({"homeostatico", "nosografico", "neutro"})


def classify_items_polarity(term: str, items: list[dict[str, Any]], key: str = "form") -> None:
    """D2: Classifica em lote via Decisions API a polaridade evolutiva ('homeostatico', 'nosografico' ou 'neutro')
    das locuções e derivados, mantendo o valor heurístico de `infer_item_polarity` como fallback offline."""
    if not items:
        return
    questions = [
        {
            "type": "choice",
            "name": f"p{i}",
            "instructions": (
                f"Na Conscienciologia (pesquisa sobre «{term}»), qual é a conotação evolutiva de «{it.get(key) or it.get('term')}»?"
            ),
            "choices": [
                {"value": "homeostatico", "description": "sadio, ortopensênico, evolutivo, interassistencial, terapêutico ou remediador"},
                {"value": "nosografico", "description": "patológico, patopensênico, assediador, trafaral, síndrome ou antievolutivo"},
                {"value": "neutro", "description": "descritivo, instrumental, agente, classe, especialidade ou sem carga axiológica marcada"},
            ],
        }
        for i, it in enumerate(items)
        if it.get(key) or it.get("term")
    ]
    if not questions:
        return
    try:
        answers = ms.decide(f"Classificação de polaridade evolutiva de termos derivados e locuções de «{term}».",
                            questions, timeout=ms.DECISIONS_FAST)
    except Exception:  # noqa: BLE001
        return
    by_name = {a.get("name"): a for a in answers if isinstance(a, dict)}
    for i, it in enumerate(items):
        ans = by_name.get(f"p{i}") or {}
        probs = ans.get("probabilities") or []
        valid = [p for p in probs if p.get("value") in _VALID_POLARITIES]
        if valid:
            best = max(valid, key=lambda p: float(p.get("probability") or 0))
            if float(best.get("probability") or 0) >= 0.5:
                it["polarity"] = str(best["value"])


# os numerais por extenso e em algarismo («três cadeiras» = «3 cadeiras»), sem acento
NUM_WORDS = {"dois": "2", "duas": "2", "tres": "3", "quatro": "4", "cinco": "5", "seis": "6", "sete": "7", "oito": "8",
             "nove": "9", "dez": "10", "doze": "12", "vinte": "20", "cem": "100"}
_NUM_BACK = {"2": "duas", "3": "três", "4": "quatro", "5": "cinco", "6": "seis", "7": "sete", "8": "oito", "9": "nove",
             "10": "dez", "12": "doze", "20": "vinte", "100": "cem"}


def _is_num(tok_f: str) -> bool:
    return tok_f.isdigit() or tok_f in NUM_WORDS


def num_variants(form: str) -> list[str]:
    """A forma e, se tiver numeral, a mesma com o numeral na outra grafia («técnica das 3 cadeiras» ↔ «técnica das
    três cadeiras»)."""
    words = form.split(" ")
    alt = [NUM_WORDS.get(norm(w), _NUM_BACK.get(w, w)) for w in words]
    return [form] + ([" ".join(alt)] if alt != words else [])


def lemma(key: str) -> str:
    """A chave da locução sem o plural, para juntar «proéxis grupal» e «proéxis grupais» («de/das/dos» viram «de»);
    o numeral por extenso vira algarismo («três» = «3»)."""
    out = []
    for w in key.split(" "):
        if w in NUM_WORDS:
            w = NUM_WORDS[w]
        elif w in CONN:
            w = "de"
        elif w.endswith("ais") and len(w) > 5:
            w = w[:-3] + "al"
        elif w.endswith("eis") and len(w) > 5:
            w = w[:-3] + "el"
        elif w.endswith("oes") and len(w) > 5:
            w = w[:-3] + "ao"
        elif w.endswith("s") and len(w) > 3:
            w = w[:-1]
        out.append(w)
    return " ".join(out)


def year_of(date: Any) -> int | None:
    m = _YEAR.search(str(date or ""))
    return int(m.group(1)) if m else None


def _date_key(date: Any) -> tuple[int, int, int]:
    m = _DATE.search(str(date or ""))
    if m:
        return int(m.group(3)), int(m.group(2)), int(m.group(1))
    y = year_of(date)
    return (y, 0, 0) if y else (9999, 0, 0)


def source_year(index_id: str) -> int | None:
    e = SOURCE_EDITIONS.get(index_id)
    return e[1] if e else None


def source_order(index_id: str) -> int:
    e = SOURCE_EDITIONS.get(index_id)
    return e[0] if e else 999


def source_edition(index_id: str) -> str:
    """A edição pesquisada, do catálogo do MainServer; vazia se ele não responde."""
    from . import fontes

    try:
        return str(fontes.descricao(index_id).get("edition") or "")
    except ms.SERVICE_ERRORS:
        return ""


# -- MainServer ---------------------------------------------------------------------------------------------------
def counts_by_source(forms: list[str], sources: list[str]) -> dict[str, dict[str, int]]:
    """Parágrafos com cada forma, obra por obra: as contagens da base de entrada (contagens.py)."""
    from . import contagens

    return contagens.counts_by_source(forms, sources)


def first_in(forms: list[str], source: str, label: str) -> dict[str, Any] | None:
    """O parágrafo mais antigo com o termo numa obra (na ordem dela; nas datadas, o de data mais antiga) e o total."""
    try:
        from . import contagens

        data = contagens.first_paragraph(forms, source, DATED_SCAN if source in DATED else 1)
    except Exception:  # noqa: BLE001
        log.warning("Neologia: primeiro parágrafo indisponível em %s", source, exc_info=True)
        return None
    rows = data.get("results") or []
    if not rows:
        return None
    if source in DATED:
        rows = sorted(rows, key=lambda x: _date_key((x.get("metadata") or {}).get("date")))
    raw = rows[0]
    md = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    date = str(md.get("date") or "")
    # o ano é o da 1ª publicação da obra (planilha); só o que não está nela usa a data do registro
    year = source_year(source) or (year_of(date) if source in DATED else None)
    text = str(raw.get("text") or "").strip()
    return {
        "indexId": source, "source": label, "docs": int(data.get("totalFound") or len(rows)), "year": year,
        **({"edition": source_edition(source)} if source_edition(source) else {}),
        **({"date": date} if date else {}),
        "title": plain(str(raw.get("title") or md.get("title") or "")), "page": str(raw.get("page") or md.get("page") or ""),
        "number": str(md.get("numverb") or md.get("number") or ""), "row": raw.get("row"),
        "author": str(md.get("author") or ""),
        "text": around(text, forms),
    }


def around(text: str, forms: list[str], chars: int = FIRST_CHARS) -> str:
    """O trecho do parágrafo em volta da primeira ocorrência do termo (o parágrafo inteiro, se couber)."""
    if len(text) <= chars:
        return text
    words = list(re.finditer(r"[^\W\d_]+", text))
    forms_f = {norm(f) for f in forms if f}
    hit = next((m.start() for m in words if norm(m.group(0)) in forms_f), 0)
    a = max(0, hit - chars // 3)
    a = text.rfind(" ", 0, a) + 1 if a else 0
    b = min(len(text), a + chars)
    piece = text[a:b] if b == len(text) else text[a:b].rsplit(" ", 1)[0]
    return ("[…] " if a else "") + piece + (" […]" if b < len(text) else "")


def _row_key(row: Any) -> int:
    try:
        return int(row)
    except (TypeError, ValueError):
        return 1 << 30


def def_chronology(defs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Cronologia das Definições (1.4.144): as obras com parágrafos que definem o termo, na ordem da 1ª publicação, cada
    uma com quantas definições traz e a mais antiga delas (nas obras datadas, a de data mais antiga; nas outras, a
    primeira na ordem da obra). Lê só as definições que a pesquisa já levantou (o verbete e as do Sentido pelo corpus).
    1.4.226: numa obra com definição de fato, a formulação por traço (a pensata, o atributo) não conta nem abre a obra;
    a obra só com traços entra com eles, marcada (`trait`)."""
    by: dict[str, list[dict[str, Any]]] = {}
    for d in defs:
        if d.get("indexId") and d.get("text"):
            by.setdefault(str(d["indexId"]), []).append(d)
    rows = []
    for sid, ds in by.items():
        dated = sid.lower() in DATED
        canon = [d for d in ds if not d.get("trait")]
        ds = canon or ds
        first = min(ds, key=lambda d: (_date_key(d.get("date")) if dated else (0, 0, 0),
                                       0.0 if (dated or canon) else -float(d.get("defines") or 0.0),
                                       _row_key(d.get("row"))))
        rows.append({k: first[k] for k in ("indexId", "source", "title", "page", "number", "row", "date", "author", "text",
                                           "cid", "verbete") if first.get(k)}
                    | {"docs": len(ds), "year": source_year(sid) or (year_of(first.get("date")) if dated else None),
                       **({} if canon else {"trait": True}),
                       **({"edition": source_edition(sid)} if source_edition(sid) else {})})
    rows.sort(key=lambda r: (r["year"] or 9999, source_order(r["indexId"]),
                             _date_key(r.get("date")) if r.get("date") else (0, 0, 0), -r["docs"]))
    return rows


def chronology(forms: list[str], sources: list[str], labels: dict[str, str],
               by_src: dict[str, dict[str, int]]) -> list[dict[str, Any]]:
    """As obras em que o termo aparece, da mais antiga à mais recente (sem ano, no fim), com o primeiro parágrafo."""
    present = [s for s in sources if any((by_src.get(s) or {}).get(f, 0) for f in forms)]
    if not present:
        return []
    rows = [r for r in ms.map_io(lambda s: first_in(forms, s, labels.get(s) or s.upper()), present) if r]
    # pela 1ª publicação da obra e, no mesmo ano, pela ordem de publicação da planilha
    rows.sort(key=lambda r: (r["year"] or 9999, source_order(r["indexId"]),
                             _date_key(r.get("date")) if r.get("date") else (0, 0, 0), -r["docs"]))
    return rows


# -- locuções -----------------------------------------------------------------------------------------------------
_VERB_NOT_ADJ = frozenset({
    "significa", "significam", "indica", "indicam", "implica", "implicam", "aplica", "aplicam",
    "explica", "explicam", "justifica", "qualifica", "modifica", "identifica", "verifica",
    "classifica", "exemplifica", "intensifica", "amplifica", "especifica", "retifica", "ratifica",
    "pratica", "comunica", "dedica", "publica", "critica", "constitui", "representa", "estabelece",
    "existe", "circunda", "envolve", "atua", "permite", "exige", "produz", "gera",
})


def _is_term(tok_f: str, forms_f: set[str]) -> bool:
    return tok_f in forms_f


def _content(tok_f: str) -> bool:
    return len(tok_f) >= 4 and tok_f not in STOP and tok_f not in _VERB_NOT_ADJ and not _is_num(tok_f)


def _loc_shape(fl: list[str], forms_f: set[str]) -> bool:
    """1.4.227: a frase destacada só vale como locução nos formatos que o extrator conhece: termo + modificador
    («paracérebro solto»), «X de termo» («depuração do paracérebro») e «termo de X»; com verbo ou mais longa, não
    («paracérebros potencializam paracérebros», «utilização evoluída do paracérebro»)."""
    t = [_is_term(f, forms_f) for f in fl]
    if len(fl) == 2:
        return t[0] and not t[1] and _content(fl[1])
    if len(fl) == 3 and fl[1] in CONN:
        return (t[2] and not t[0] and _content(fl[0])) or (t[0] and not t[2] and _content(fl[2]))
    return False


def extract_locutions(texts: list[str], forms: list[str]) -> dict[str, dict[str, Any]]:
    """Locuções com o termo nos parágrafos: chave sem acento → {"form", "paras", "typed"}. `paras` conta parágrafos."""
    forms_f = {norm(f) for f in forms if f and " " not in f.strip()}
    found: dict[str, dict[str, Any]] = {}
    for text in texts:
        seen: set[str] = set()
        for clause in _CLAUSE.split(plain(text)):
            toks = _TOK.findall(clause)
            if not toks:
                continue
            fl = [norm(t) for t in toks]
            for i, f in enumerate(fl):
                parts = f.split("-") if "-" in f else []
                hit = _is_term(f, forms_f)
                # «binômio gratidão-perdão» sim; «pré-proéxis» não (prefixado: vai para os derivados)
                chain = (bool(parts) and any(p in forms_f for p in parts)
                         and all(p in forms_f or (_content(p) and p not in PREFIXES) for p in parts))
                if not hit and not chain:
                    continue
                cands: list[tuple[int, int, bool]] = []  # (início, fim inclusive, tipada)
                if chain:
                    cands.append((i - 1, i, True) if i > 0 and fl[i - 1] in NOMIOS else (i, i, False))
                if hit:
                    # «técnica da gratidão», «princípio da descrença cosmoética»: a palavra-tipo até 3 palavras antes
                    for back in (2, 3, 4):
                        j = i - back
                        if j >= 0 and fl[j] in TYPED and fl[j + 1] in CONN and all(
                                fl[k] in CONN or fl[k] in ARTS or _is_num(fl[k]) or _content(fl[k]) for k in range(j + 2, i)):
                            cands.append((j, i, True))
                            break
                    if (i >= 2 and fl[i - 1] in CONN and _content(fl[i - 2]) and fl[i - 2] not in TYPED
                            and not fl[i - 2].endswith(ADJ_END)):
                        cands.append((i - 2, i, False))  # «dívida de gratidão»
                    if i + 2 < len(fl) and fl[i + 1] in CONN and _content(fl[i + 2]):
                        cands.append((i, i + 2, False))  # «gratidão da conscin»
                    if i + 1 < len(fl) and _content(fl[i + 1]) and len(fl[i + 1]) >= 5 and fl[i + 1].endswith(ADJ_END):
                        cands.append((i, i + 1, False))  # «proéxis grupal»
                for a, b, typed in cands:
                    if b - a < 1 and not chain:
                        continue
                    key = " ".join(fl[a:b + 1])
                    if key in seen:
                        continue
                    seen.add(key)
                    slot = found.setdefault(key, {"forms": Counter(), "paras": 0, "typed": typed})
                    slot["forms"][" ".join(toks[a:b + 1]).lower()] += 1
                    slot["paras"] += 1
                    slot["typed"] = slot["typed"] or typed
        # 1.4.226: a locução que o autor destaca em negrito ou itálico («*paracérebro purificado*», «**paracérebro
        # solto**») entra mesmo num parágrafo só; o destaque é a frase nominal curta, sem verbo nem artigo à frente
        for chunk, bold, italic in inline_runs(text):
            if not (bold or italic):
                continue
            for clause in _CLAUSE.split(plain(chunk)):
                toks = _TOK.findall(clause)
                fl = [norm(t) for t in toks]
                if not 2 <= len(fl) <= LOC_WORDS or not any(_is_term(f, forms_f) for f in fl):
                    continue
                if not _loc_shape(fl, forms_f):
                    continue
                key = " ".join(fl)
                slot = found.setdefault(key, {"forms": Counter(), "paras": 0, "typed": False})
                slot["emph"] = True
                if key not in seen:
                    seen.add(key)
                    slot["forms"][" ".join(toks).lower()] += 1
                    slot["paras"] += 1
    return {k: {"form": v["forms"].most_common(1)[0][0], "paras": v["paras"], "typed": v["typed"],
                **({"emph": True} if v.get("emph") else {})}
            for k, v in found.items()}


def verbete_locutions(verbete: dict[str, Any] | None, forms: list[str]) -> list[str]:
    """As locuções da Fatologia e da Parafatologia do verbete que contêm o termo («a dívida de gratidão»), sem o artigo."""
    data = (verbete or {}).get("data") or {}
    forms_f = {norm(f) for f in forms if f}
    out: list[str] = []
    for field in ("fatologia", "parafatologia"):
        for piece in re.split(r"[;.]", str(data.get(field) or "")):
            words = piece.strip().split()
            while words and norm(words[0]) in ARTS:
                words = words[1:]
            if not words or len(words) > LOC_WORDS or len(words) < 2:
                continue
            fl = [norm(w) for w in words]
            hits = [k for k, w in enumerate(fl) if w in forms_f or any(p in forms_f for p in w.split("-"))]
            if not hits:
                continue
            k = hits[0]
            # as formas de locução: «dívida de gratidão», «noção pessoal de gratidão», «gratidão intermissiva»,
            # «laços de gratidão», «binômio gratidão-perdão»; não as frases («a gratidão compartilha», «… como retorno»)
            ends = k == len(fl) - 1 and fl[k - 1] in CONN | {"a", "ao"} and all(
                w in CONN or (_content(w) and w not in STOP) for w in fl[:k - 1])
            adj = k == 0 and len(fl) == 2 and fl[1].endswith(ADJ_END)
            nomio = len(fl) == 2 and fl[0] in NOMIOS
            if ends or adj or nomio:
                out.append(re.sub(r"\s*\([^)]*\)\s*$", "", " ".join(words)).strip())
    return list(dict.fromkeys(out))


def group_of(form: str) -> str:
    first = norm(form).split(" ")[0] if form else ""
    return TYPED.get(first, "outras")


def validate_corpus_locutions(term: str, forms: list[str], texts: list[str]) -> set[str]:
    """D3: Valida via Decisions API os candidatos a locução extraídos apenas por padrão sintático do corpus (`via == 'corpus'`),
    descartando fragmentos com verbo ou colocações acidentais. Em falha da API, mantém todos."""
    if not forms:
        return set()
    questions = [
        {
            "type": "predicate",
            "name": f"l{i}",
            "instructions": (
                f"Na terminologia da Conscienciologia, a expressão «{f}» constitui uma LOCUÇÃO NOMINAL ou expressão "
                f"técnica coerente formada com «{term}» (e NÃO um fragmento truncado de frase com verbo ou preposição "
                f"acidental, como «{term} significa» ou «partir do {term}»)?"
            ),
        }
        for i, f in enumerate(forms)
    ]
    try:
        answers = ms.decide(f"Validação de locuções nominais do conceito «{term}».", questions, timeout=ms.DECISIONS_FAST)
    except Exception:  # noqa: BLE001
        return set(forms)
    by_name = {a.get("name"): a for a in answers if isinstance(a, dict)}
    kept: set[str] = set()
    for i, f in enumerate(forms):
        prob = (by_name.get(f"l{i}") or {}).get("probability")
        if not isinstance(prob, (int, float)) or prob >= 0.35:
            kept.add(f)
    return kept


def locutions(term: str, forms: list[str], verbete: dict[str, Any] | None, family_phrases: list[dict[str, Any]],
              texts: list[str], hits_of: Callable[[str], list[str]]) -> dict[str, Any]:
    """Os grupos de locuções, cada uma com os trechos dos encontrados da pesquisa em que aparece (`hits`: as chaves
    dadas por `hits_of`) e de onde veio (verbete, tesauro, os próprios trechos). `texts`: os textos dos encontrados."""
    head_f = norm(term)
    origin: dict[str, set[str]] = {}
    shown: dict[str, str] = {}

    def add(form: str, via: str) -> None:
        k = norm(form)
        if not k or k == head_f or " " not in k and "-" not in k:
            return
        origin.setdefault(k, set()).add(via)
        shown.setdefault(k, form.lower())

    for f in verbete_locutions(verbete, forms):
        add(f, "verbete")
    for p in family_phrases or []:
        add(str(p.get("term") or p.get("form") or ""), "tesauro")
    scanned = extract_locutions(texts, forms)
    ranked = sorted(scanned.items(), key=lambda kv: (-kv[1]["typed"], -kv[1]["paras"]))
    for k, v in ranked:
        if v["typed"] or v["paras"] >= LOC_MIN or v.get("emph"):
            add(v["form"], "corpus")
    merged: dict[str, dict[str, Any]] = {}
    for k in list(origin)[: LOC_MAX * 3]:
        hits = list(dict.fromkeys(h for v in num_variants(shown[k]) for h in hits_of(v)))
        if not hits and "verbete" not in origin[k]:
            continue
        slot = merged.get(lemma(k))
        if slot is None:
            merged[lemma(k)] = {"form": shown[k], "hits": list(hits), "via": set(origin[k]), "best": len(hits)}
            continue
        slot["hits"] += [h for h in hits if h not in slot["hits"]]  # as duas formas juntas, sem repetir o trecho
        slot["via"] |= origin[k]
        if len(hits) > slot["best"]:
            slot.update(form=shown[k], best=len(hits))
    corpus_only = [v["form"] for v in merged.values() if v["via"] == {"corpus"}]
    valid_corpus = validate_corpus_locutions(term, corpus_only, texts) if corpus_only else set()
    items = [{"form": v["form"], "docs": len(v["hits"]), "hits": v["hits"], "via": sorted(v["via"]),
              "group": group_of(v["form"]), "polarity": infer_item_polarity(v["form"], group_of(v["form"]))}
             for v in merged.values() if v["via"] != {"corpus"} or v["form"] in valid_corpus]
    items.sort(key=lambda x: (-x["docs"], x["form"]))
    items = items[:LOC_MAX]
    groups = []
    for key, label, _w in [*LOC_GROUPS, ("outras", "Outras locuções", ())]:
        its = [x for x in items if x["group"] == key]
        if its:
            groups.append({"key": key, "label": label, "items": its})
    return {"groups": groups, "scanned": len(texts), "total": len(items)}



LOC_NOTE_MAX = 6  # locuções na nota do sentido


def locutions_note(term: str, keyed: list[tuple[str, str]]) -> str:
    """1.5.002: para a lente dos cards, as locuções do termo nos trechos da canônica (`keyed`: ([T#], texto)), pela
    mesma extração por regras da Neologia, sem IA. Sem a nota, o dossiê de «decantação» tomou a definição do verbete
    «Decantação de Saberes» pela do termo e deixou de lado a «decantação das parapatologias» (memorial seção 7.26).
    Vazio para o termo de mais de uma palavra ou sem locução com trecho."""
    head = norm(term)
    if not head or " " in head or not keyed:
        return ""
    texts = [t for _k, t in keyed]
    toks = {norm(w) for t in texts for w in _TOK.findall(plain(t))}
    forms = [head, *sorted(w for w in toks if is_inflection(head, w))]
    hits_of = hits_index(keyed)
    merged: dict[str, dict[str, Any]] = {}
    for _k, v in sorted(extract_locutions(texts, forms).items(), key=lambda kv: -kv[1]["paras"]):
        if not (v["typed"] or v["paras"] >= LOC_MIN or v.get("emph")):
            continue
        hits = [h for x in num_variants(v["form"]) for h in hits_of(x)]
        if not hits:
            continue
        slot = merged.setdefault(lemma(norm(v["form"])), {"form": v["form"], "hits": []})
        slot["hits"] += [h for h in hits if h not in slot["hits"]]
    items = sorted(merged.values(), key=lambda x: -len(x["hits"]))[:LOC_NOTE_MAX]
    if not items:
        return ""
    names = "; ".join(f"«{x['form']}» ({', '.join(x['hits'])})" for x in items)
    return (f"\n\nLOCUÇÕES DO TERMO NA BASE: {names}. Cada uma aplica «{term}» a um objeto ou a um âmbito: a definição "
            "de uma delas (o verbete ou a Definologia de uma locução) define essa aplicação, não o termo sozinho. A "
            "definição do termo diz o que é comum a elas, e cada locução entra como uma das aplicações dele.")

# -- neologismos derivados -----------------------------------------------------------------------------------------
_NEO_PREFIXES = frozenset({
    "para", "auto", "hetero", "holo", "mega", "maxi", "mini", "orto", "pato",
    "cosmo", "pluri", "multi", "poli", "omni", "intra", "extra", "retro", "neo",
})
_NEO_SUFFIXES = frozenset({"ologia", "ologico", "ologo"})


def derived(term: str, fam: dict[str, Any], by_src: dict[str, dict[str, int]]) -> list[dict[str, Any]]:
    """Os parentes de forma que a família léxica classificou por prefixo ou sufixo, com a obra mais antiga (com ano)."""
    out = []
    base_word = str(fam.get("word") or "")
    head_member = next((m for m in (fam.get("members") or []) if m.get("head")), None)
    head_pre = list((head_member or {}).get("prefixes") or [])
    norm_term_oo = norm(term).replace("oo", "o")
    for m in fam.get("members") or []:
        if m.get("head") or m.get("kind") not in DERIVED_KINDS or int(m.get("docs") or 0) <= 0:
            continue
        form = str(m["form"])
        if is_inflection(term, form) or (base_word and is_inflection(base_word, form)) or m.get("hyphen"):
            continue  # flexão do termo ou da palavra-base, ou composto com hífen: não é neologismo derivado
        if norm(form).replace("oo", "o") == norm_term_oo:
            continue  # variante ortográfica com vogal dobrada («autooganização» vs «autorganização»)
        kind = str(m.get("kind") or "")
        pre = list(m.get("prefixes") or [])
        suf = m.get("suffix")
        if kind == "sufixo" and suf in (None, "?"):
            continue
        if head_pre:
            if pre == head_pre:
                if not suf or suf == "?":
                    continue  # flexão participial/adjetiva com o mesmo prefixo («autorganizada»)
                kind, pre = "sufixo", []
            elif not pre or not (any(p in _NEO_PREFIXES for p in pre) or (all(p in pre for p in head_pre) and suf in _NEO_SUFFIXES)):
                continue  # derivado da palavra-base sem o prefixo do termo («direitologia») ou derivado comum («desconexão»)
        if m.get("fromCorpus") and kind != "prefixo":
            # 1.5.000: a palavra comum da mesma raiz, só do vocabulário do corpus (decantar; «decantada», de exaltar),
            # não é neologismo; a prefixada que o tesauro não conhece (interparacerebralidade) é, e fica
            continue
        years = sorted((source_year(s), source_order(s), s) for s, c in by_src.items()
                       if (c or {}).get(form, 0) and source_year(s))
        out.append({"form": form, "term": m.get("term") or form, "docs": int(m["docs"]), "kind": kind,
                    "prefixes": pre, "suffix": suf if suf != "?" else None,
                    "polarity": infer_item_polarity(form),
                    **({"year": years[0][0], "firstSource": years[0][2]} if years else {})})
    out.sort(key=lambda x: -x["docs"])
    return out[:DERIVED_MAX]


def merge_inflections(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """1.4.226: a flexão de um derivado (o plural «paracerebrais», o feminino) junta-se a ele, com os trechos dos dois
    sem repetir; a forma que fica é a de mais trechos. Os itens já vêm com `hits` (with_hits)."""
    kept: list[dict[str, Any]] = []
    for x in sorted(items, key=lambda d: -int(d.get("docs") or 0)):
        base = next((k for k in kept if is_inflection(k["form"], x["form"]) or is_inflection(x["form"], k["form"])), None)
        if base is None:
            kept.append(dict(x))
            continue
        base["hits"] = list(dict.fromkeys([*(base.get("hits") or []), *(x.get("hits") or [])]))
        base["docs"] = len(base["hits"]) if base["hits"] else int(base.get("docs") or 0) + int(x.get("docs") or 0)
        base.setdefault("variants", []).append(x["form"])
    order = {id_: i for i, id_ in enumerate(d["form"] for d in items)}
    return sorted(kept, key=lambda d: (-int(d.get("docs") or 0), order.get(d["form"], 0)))


# -- formas, grafias e siglas --------------------------------------------------------------------------------------
SPELL_KINDS = {"variant": "flexão", "alias": "sigla", "expansion": "expansão"}


def spellings(term: str, sources: list[str]) -> list[dict[str, Any]]:
    """O termo, as flexões, as siglas e as expansões que o Thesaurus registra nas obras (os derivados têm card próprio),
    com a grafia acentuada."""
    from . import family
    from .thesaurus import service

    try:
        look = service.lookup(term, sources)
    except Exception:  # noqa: BLE001
        log.warning("Neologia: formas do Thesaurus indisponíveis", exc_info=True)
        return []
    if not look.get("found"):
        return []
    known = family.known_words()
    head = norm(term)

    def word(w: str) -> str:
        if w in known:
            v = known[w]
        elif w.endswith("s") and w[:-1] in known:
            v = known[w[:-1]] + "s"
        else:
            v = family.display(w, head, term, known)
        return re.sub(r"[^\w-]", "", v) or w

    def accent(form: str) -> str:
        return " ".join(word(w) for w in form.split())

    out = [{"form": term, "kind": "termo", "docs": int(look.get("docs") or 0)}]
    for g in look.get("groups") or []:
        kind = SPELL_KINDS.get(g["kind"])
        if not kind:
            continue
        for f in g["forms"]:
            docs = int(f.get("docs") or 0)
            if docs < 2 or norm(f["form"]) == head:
                continue
            if g["kind"] == "variant" and not is_inflection(term, f["form"]):
                continue  # «tenepessista» é derivado, não grafia do termo
            out.append({"form": accent(f["form"]), "kind": kind, "docs": docs})
    return out


# -- natureza do termo ----------------------------------------------------------------------------------------------
def nature(term: str) -> str:
    """«locucao» (mais de uma palavra), «comum» (palavra dicionarizada da língua geral) ou «neologismo» (criada no corpus).
    Uma pergunta fechada à Decisions API; sem ela, vazio (a Etimologia conscienciológica julga sozinha)."""
    if len(term.split()) > 1:
        return "locucao"
    q = {"type": "predicate", "name": "comum", "instructions": (
        f"A palavra «{term}» é DICIONARIZADA na língua portuguesa geral (consta nos dicionários comuns, como o Houaiss "
        "ou o Aurélio, com sentido corrente fora da Conscienciologia)? FALSO se é um neologismo criado no corpus da "
        "Conscienciologia (ex.: «proéxis», «tenepes», «conscin», «pensene», «paragenética»), mesmo que formado de "
        "elementos gregos ou latinos.")}
    try:
        ans = {a.get("name"): a for a in ms.decide(f"Termo: «{term}».", [q], timeout=ms.DECISIONS_FAST)}
        p = (ans.get("comum") or {}).get("probability")
    except Exception:  # noqa: BLE001
        log.warning("Neologia: natureza do termo indisponível para %r", term, exc_info=True)
        return ""
    if not isinstance(p, (int, float)):
        return ""
    return "comum" if p >= 0.5 else "neologismo"


NATURE_PT = {"locucao": "locução", "comum": "palavra da língua comum com acepção técnica no corpus",
             "neologismo": "neologismo da Conscienciologia (não é palavra dicionarizada da língua geral)"}


# -- Etimologia conscienciológica (IA) ------------------------------------------------------------------------------
ETYM_SYSTEM = """Você é terminólogo e historiador da Conscienciologia, especialista na formação dos neologismos de Waldo Vieira e dos demais autores.

Tarefa: redigir a ETIMOLOGIA CONSCIENCIOLÓGICA do TERMO: a origem e a história do termo DENTRO do corpus da Conscienciologia (não a etimologia da língua comum, que tem card próprio).

Você recebe, do próprio corpus:
- a NATUREZA do termo (neologismo, palavra comum com acepção técnica ou locução);
- a CRONOLOGIA: as obras indexadas em que o termo aparece, na ordem da 1ª publicação da obra, com o ano da 1ª edição, a edição que está no corpus e o número de parágrafos;
- os PRIMEIROS PARÁGRAFOS: o mais antigo de cada uma das primeiras obras, numerados [T#];
- as DEFINIÇÕES do corpus, numeradas [T#];
- os NEOLOGISMOS DERIVADOS que o termo gerou, com o ano da obra mais antiga em que aparecem;
- o VERBETE homônimo da Enciclopédia, se houver (número, data e autor).

Regras estritas:
- A CRONOLOGIA e o VERBETE servem de apoio à formação: cite uma obra, um ano ou uma data só quando a formação precisar dele (ex.: o elemento que já existia no corpus antes do termo), e então SÓ os da CRONOLOGIA e do VERBETE, dizendo «nas obras indexadas». Não invente edições, datas nem obras.
- Formação: decomponha o termo nos elementos que são termos ou prefixos do corpus (ex.: «tenepes» = tarefa energética pessoal; «pensene» = pen + sen + ene), com o sentido conscienciológico de cada um. Os prefixos e sufixos de uso consagrado no corpus têm esse sentido sem precisar de trecho: para- (além do físico, extrafísico: parapsiquismo, paracorpo), auto- (de si mesmo), hetero- (do outro), inter- (entre), intra- (dentro), mega-/maxi- (grande, máximo), mini- (pequeno), -logia (a especialidade que estuda). Quando a formação não for desse tipo e os trechos não a explicarem, diga só o que a forma sugere.
- Propósito epistemológico e desconstrução: sintetize em uma a duas frases por que o termo foi cunhado ou empregado tecnicamente no corpus: que viés místico, vulgar, ambíguo ou reducionista da língua comum ele busca superar/desconstruir, ou qual precisão paradigmática (holossomática, bioenergética, evolutiva) ele introduz.
- Proposições neológicas: quando pertinente, sugira 1 a 3 correlações neológicas ou formas derivadas potenciais segundo a matriz morfogenética da Conscienciologia (prefixos auto-, hetero-, inter-, orto-, para- etc. combinados com o núcleo do termo).
- Ortografia: revise a grafia dos compostos e neologismos em português (ex.: mantenha a vogal final de `auto-` e `hetero-` antes de consoante, como em «autoparaconexão», «heteroparaconexão» e «automolestação»; a elisão do `-o` ocorre APENAS antes de vogal, como em «autassédio», «heterassédio» e «autorganização»), evitando erros de digitação.
- Use sempre os rótulos em português exato (`**Natureza:**`, nunca `**Nature:**`).
- Cada afirmação apoiada num trecho termina com o número dele entre colchetes, ex.: [T3]. Só os números recebidos, e só no que o trecho de fato diz (o trecho que define o termo como «cérebro extrafísico» sustenta o para-; não cite trecho para o que ele não diz).
- Não comente a base nem os trechos: nada de «o corpus não explica», «os trechos não dizem», «não há registro»; o card fala do termo.
- Não redefina o conceito (a Definologia tem card próprio), não liste sinônimos nem cognatos.
- Sem preâmbulos nem marcadores 【...】.
- A lista das obras e o registro mais antigo têm card próprio (Cronologia do Termo): não narre a trajetória do termo pelas obras.

Formato exato de saída:
**Natureza:** {neologismo da Conscienciologia, palavra da língua comum com acepção técnica, ou locução; em uma frase}

**Formação no corpus:**
- **{elemento}**: {sentido do elemento no corpus e o papel dele no termo}

**Propósito epistemológico e desconstrução:**
{Uma a duas frases explicando o objetivo técnico da cunhagem e a desconstrução semântica/precisão paradigmática}

**Proposições e correlações neológicas:**
- **{neologismo 1}**: {sentido breve segundo a matriz morfogenética da Conscienciologia}
- **{neologismo 2}**: {sentido breve (1 a 3 proposições no máximo)}"""


_ETYM_HEAD = re.compile(r"^\s*\*\*([^*:]+):?\*\*:?")


def split_etymology(content: str) -> tuple[str, str]:
    """O texto da Etimologia → (a etimologia: Natureza e Formação, a síntese da Trajetória). As pesquisas de antes da
    1.4.139 traziam também a «Primeira ocorrência», que a Cronologia do Termo mostra pelos dados: sai do texto."""
    etym: list[str] = []
    traj: list[str] = []
    cur = etym
    for line in (content or "").splitlines():
        m = _ETYM_HEAD.match(line)
        if m:
            head = m.group(1).strip().lower()
            if head == "nature":
                line = re.sub(r"^\s*\*\*nature(:?)\*\*", r"**Natureza\1**", line, flags=re.I)
                head = "natureza"
            if head.startswith("primeira ocorr"):
                cur = []
                continue
            if head.startswith("trajet"):
                cur = traj
                line = line[m.end():].strip()
            else:
                cur = etym
        cur.append(line)
    return "\n".join(etym).strip(), "\n".join(traj).strip()


def etymology_input(term: str, data: dict[str, Any], defs: list[dict[str, Any]], verbete: dict[str, Any] | None) -> str:
    lines = [f"TERMO: {term}"]
    if data.get("nature"):
        lines.append(f"NATUREZA: {NATURE_PT.get(data['nature'], data['nature'])}")
    chrono = data.get("chronology") or []
    if chrono:
        lines.append("\nCRONOLOGIA (obras indexadas, da mais antiga):")
        for r in chrono:
            when = str(r["year"]) if r.get("year") else "sem ano registrado"
            ed = f" (no corpus: {r['edition']})" if r.get("edition") else ""
            rec = f"; registro mais antigo com o termo de {r['date']}" if r.get("date") else ""
            lines.append(f"- {when} · {r['source']}{ed}: {r['docs']} parágrafo(s){rec}")
    firsts = [r for r in chrono if r.get("cid")][:4]
    if firsts:
        lines.append("\nPRIMEIROS PARÁGRAFOS (o mais antigo de cada obra):")
        for r in firsts:
            lines.append(f"[{r['cid']}] {r['source']} ({r.get('year') or 's/ano'}): {plain(r['text'])}")
    if defs:
        lines.append("\nDEFINIÇÕES DO CORPUS:")
        for d in defs[:4]:
            lines.append(f"[{d['cid']}] {d['source']}: {plain(d['text'])[:600]}")
    der = data.get("derived") or []
    if der:
        lines.append("\nNEOLOGISMOS DERIVADOS: " + "; ".join(
            f"{d['term']}" + (f" ({d['year']})" if d.get("year") else "") for d in der[:20]))
    if verbete:
        lines.append(f"\nVERBETE: nº {verbete.get('numero') or '?'}, «{verbete.get('verbete') or term}», "
                     f"{verbete.get('data') or 'sem data'}, {verbete.get('autor') or 'autor não indicado'}")
    return "\n".join(lines)


def etymology_card(term: str, data: dict[str, Any], defs: list[dict[str, Any]], verbete: dict[str, Any] | None,
                   *, model: str, effort: str, trace: Any, cache: str, checked: Callable[[str], tuple[str, dict]]
                   ) -> dict[str, Any]:
    t0 = time.perf_counter()
    if not data.get("chronology") and not defs:
        return {"content": "", "note": "O termo não aparece nas obras selecionadas: não há história dele no corpus.",
                "error": None, "ms": 0}
    try:
        content = ms.llm(ETYM_SYSTEM, etymology_input(term, data, defs, verbete), model=model, effort=effort,
                         verbosity="medium", rag=False, trace=trace, cache=cache)
        content, cites = checked(content.strip())
        return {"content": content, "error": None, "ms": round(1000 * (time.perf_counter() - t0)), **cites}
    except Exception as exc:  # noqa: BLE001
        return {"content": "", "error": str(exc)[:300], "ms": round(1000 * (time.perf_counter() - t0))}


# -- os encontrados da pesquisa --------------------------------------------------------------------------------------
def hits_index(found: list[tuple[str, str]]) -> Callable[[str], list[str]]:
    """`found`: os encontrados do conceito, (chave, texto). Devolve forma → as chaves dos trechos em que ela aparece
    como palavra (ou frase) inteira, com a mesma normalização da busca do Thesaurus."""
    from .thesaurus.text import contains_form, normalize_for_match

    normed = [(k, normalize_for_match(t)) for k, t in found]
    memo: dict[str, list[str]] = {}

    def hits(form: str) -> list[str]:
        f = normalize_for_match(form or "")
        if f not in memo:
            memo[f] = [k for k, t in normed if contains_form(t, f)] if f else []
        return memo[f]

    return hits


def with_hits(items: list[dict[str, Any]], key: str, hits_of: Callable[[str], list[str]], keep: int = 0
              ) -> list[dict[str, Any]]:
    """Cada item com os trechos dos encontrados em que aparece (`hits`) e o número deles (`docs`); os que não
    aparecem saem, salvo os `keep` primeiros."""
    out = []
    for i, x in enumerate(items):
        h = hits_of(str(x.get(key) or ""))
        if h or i < keep:
            out.append({**x, "hits": h, "docs": len(h)})
    return out


GLOSS_SYSTEM = """Você é terminólogo da Conscienciologia. Para cada expressão das listas, escreva UMA frase breve (até 20 palavras) que diga o que ela é ou representa no corpus da Conscienciologia.

Regras:
- Apoie-se no trecho do corpus que acompanha a expressão e nas definições do termo; não invente.
- Não repita a expressão no início da frase nem comece por «É», «São» ou «Designa»: comece pelo que ela é («técnica de…», «especialidade que estuda…», «princípio segundo o qual…»).
- Formas e grafias: diga a relação com o termo («plural de…», «sigla de…», «forma por extenso de…»).
- Derivados: diga o que o prefixo ou o sufixo acrescenta ao termo.
- Sem o trecho ou sem base, descreva pela formação, com cautela («pela formação, …»).
- Português do Brasil, sem aspas nem marcadores; uma frase por expressão, todas as expressões recebidas.

DEFINIÇÕES (D1, D2…): para cada parágrafo recebido, verifique antes se ele de fato define ou caracteriza afirmativamente o PRÓPRIO termo pesquisado (e NÃO o seu contrário ou privação).
- ATENÇÃO CRÍTICA: se o parágrafo define ou descreve o **vácuo**, a **ausência**, a **falta**, a **carência**, a **negação**, a **distorção** ou o **oposto** do termo (ex.: «O vácuo do Paradireito é a ausência de algum princípio…»), ou se define outro conceito usando o termo apenas como complemento, NÃO o trate como traço nem definição do termo — devolva `sintese: ""` e `trecho: ""` para esse id.
- Quando o parágrafo de fato define ou traz uma formulação por traço do próprio termo, devolva o id e:
  - a SÍNTESE: 2 a 5 palavras, com inicial maiúscula, que dizem o que o conceito é segundo aquele parágrafo (o gênero ou o traço central afirmativo: «Conjunto de valores», «Especialidade da Conscienciologia», «Essência da higiene consciencial»); sem repetir o termo e sem inverter a polaridade do texto;
  - o TRECHO: a parte do parágrafo que define ou formula o traço do termo, copiada LITERALMENTE (as mesmas palavras, na mesma ordem, sem reticências, sem rótulos como «Definologia.» ou «Definição.»), de preferência uma frase só, até umas 40 palavras."""

GLOSS_SCHEMA = {
    "type": "object",
    "properties": {"itens": {"type": "array", "items": {
        "type": "object", "properties": {"expressao": {"type": "string"}, "frase": {"type": "string"}},
        "required": ["expressao", "frase"], "additionalProperties": False}},
        "definicoes": {"type": "array", "items": {
            "type": "object", "properties": {"id": {"type": "string"}, "sintese": {"type": "string"}, "trecho": {"type": "string"}},
            "required": ["id", "sintese", "trecho"], "additionalProperties": False}}},
    "required": ["itens", "definicoes"],
    "additionalProperties": False,
}


def _gloss_lists(data: dict[str, Any]) -> list[tuple[str, list[tuple[str, str, list[str]]]]]:
    """As três listas como a IA as lê: (rótulo, [(expressão exibida, forma buscada, chaves dos trechos)])."""
    locs = [(x["form"], x["form"], x.get("hits") or []) for g in (data.get("locutions") or {}).get("groups") or []
            for x in g["items"]]
    der = [(d.get("term") or d["form"], d["form"], d.get("hits") or []) for d in data.get("derived") or []]
    spl = [(f["form"], f["form"], f.get("hits") or []) for f in data.get("spellings") or [] if f.get("kind") != "termo"]
    return [("LOCUÇÕES", locs), ("NEOLOGISMOS DERIVADOS", der), ("FORMAS, GRAFIAS E SIGLAS", spl)]


_LABEL = re.compile(r"^\s*(defini[cç][aã]o|definologia|termo)\s*[.:]\s*", re.I)
_SENT = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-Ú«(])")


def _flat(text: str) -> str:
    """O parágrafo sem marcação nem rótulo de seção, com os espaços normalizados (para conferir o trecho)."""
    return re.sub(r"\s+", " ", _LABEL.sub("", plain(text).replace("_", ""))).strip()


def def_excerpt(text: str, forms: list[str], chars: int = 320) -> str:
    """Sem o trecho da IA: a primeira frase do parágrafo com o termo (ou a primeira), sem o rótulo, até `chars`."""
    flat = _flat(text)
    sents = [x.strip() for x in _SENT.split(flat) if x.strip()]
    if len(sents) > 1 and len(sents[0].split()) <= 4:  # o título da seção («Cosmoética.», «Definologia.»)
        sents = sents[1:]
    ff = {norm(f) for f in forms if f}
    hit = next((x for x in sents if any(f in norm(x) for f in ff)), sents[0] if sents else flat)
    return hit if len(hit) <= chars else hit[:chars].rsplit(" ", 1)[0] + " […]"


def glosses(term: str, data: dict[str, Any], defs: list[dict[str, Any]], texts: dict[str, str], *, model: str,
            effort: str, trace: Any, cache: str) -> dict[str, Any]:
    """Numa chamada só: uma frase por expressão das listas (locuções, derivados, formas), `items`: norm(expressão) →
    frase; e, 1.4.152, a síntese e o trecho de cada definição do card Definologia, `defs`: «D1» → {sintese, trecho}."""
    lists = _gloss_lists(data)
    if not any(xs for _l, xs in lists) and not defs:
        return {"items": {}, "defs": {}}
    kinds = {norm(f["form"]): f.get("kind") for f in data.get("spellings") or []}
    lines = [f"TERMO: {term}"]
    if defs:
        lines.append("\nDEFINIÇÕES:")
        lines += [f"- D{i + 1}: {_flat(d.get('text') or '')[:900]}" for i, d in enumerate(defs)]
    for label, xs in lists:
        if not xs:
            continue
        lines.append(f"\n{label}:")
        for shown, form, hits in xs:
            kind = kinds.get(norm(shown))
            ctx = around(plain(texts.get(hits[0], "")), [form], 260) if hits else ""
            lines.append(f"- {shown}" + (f" ({kind})" if kind and label.startswith("FORMAS") else "")
                         + (f" — trecho: «{ctx}»" if ctx else ""))
    raw = ms.llm(GLOSS_SYSTEM, "\n".join(lines), model=model, effort=effort, verbosity="low", rag=False,
                 response_schema=GLOSS_SCHEMA, trace=trace, cache=cache)
    import json
    got = json.loads(raw)
    out = {}
    for it in got.get("itens") or []:
        k, v = norm(str(it.get("expressao") or "")), str(it.get("frase") or "").strip()
        if k and v:
            out[k] = v
    dd = {str(it.get("id") or "").strip().upper(): {"sintese": str(it.get("sintese") or "").strip(),
                                                    "trecho": str(it.get("trecho") or "").strip()}
          for it in got.get("definicoes") or []}
    return {"items": out, "defs": dd}


def apply_defs(data: dict[str, Any], dd: dict[str, dict[str, str]], forms: list[str]) -> None:
    """Cada definição ganha a síntese (`synth`) e o trecho que define o termo (`excerpt`). O trecho da IA só vale se
    estiver no parágrafo, palavra por palavra (sem caixa nem espaços); senão, a primeira frase com o termo.
    Se a IA descartar explicitamente o D# (devolvendo síntese e trecho vazios, ex.: parágrafo sobre o vácuo ou a
    ausência do conceito), o item é removido da lista."""
    defs = data.get("definitions") or []
    kept: list[dict[str, Any]] = []
    for i, d in enumerate(defs):
        fid = f"D{i + 1}"
        if fid in dd:
            got = dd[fid] or {}
            synth = got.get("sintese", "").strip(" .:")
            cut = _LABEL.sub("", got.get("trecho", "")).strip(" «»\"")
            if not synth and not cut:
                continue
        else:
            synth, cut = "", ""
        flat = _flat(d.get("text") or "").lower()
        ok = len(cut) >= 15 and re.sub(r"\s+", " ", cut).lower().rstrip(".") in flat
        d["excerpt"] = cut if ok else def_excerpt(d.get("text") or "", forms)
        if synth and len(synth.split()) <= 8:
            d["synth"] = synth[0].upper() + synth[1:]
        kept.append(d)
    defs[:] = kept


def apply_glosses(data: dict[str, Any], gl: dict[str, Any], forms: list[str] | None = None) -> None:
    """Põe a frase de cada expressão (`gloss`) nos itens das três listas e a síntese e o trecho nas definições."""
    if "items" in gl or "defs" in gl:
        apply_defs(data, gl.get("defs") or {}, forms or [data.get("term") or ""])
        gl = gl.get("items") or {}
    if not gl:
        return
    for g in (data.get("locutions") or {}).get("groups") or []:
        for x in g["items"]:
            if norm(x["form"]) in gl:
                x["gloss"] = gl[norm(x["form"])]
    for d in data.get("derived") or []:
        k = norm(d.get("term") or d["form"])
        if k in gl or norm(d["form"]) in gl:
            d["gloss"] = gl.get(k) or gl[norm(d["form"])]
    for f in data.get("spellings") or []:
        if norm(f["form"]) in gl:
            f["gloss"] = gl[norm(f["form"])]
