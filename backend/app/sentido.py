"""O «Sentido» que a pesquisa usou, para o card da aba Canônica (1.5.003): o texto de base (o verbete; sem ele, os
parágrafos que definem o termo e o glossário), as notas que o completam (expressões irmãs, família, locuções) e quem
o lê.

O Sentido é a ficha de identificação do termo: o mesmo para todos que o recebem. Uns leem o Sentido inteiro, com as
notas, na instrução de sistema, junto com a base canônica. Outros, só o de base, nas perguntas à IA sobre os trechos.
O Grafo usa um sentido próprio. A lista abaixo segue o código: quem muda o caminho do Sentido muda também a lista.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from .textutil import norm, plain

log = logging.getLogger("deepresearch.sentido")

ORIGINS = {
    "verbete": "do verbete homônimo da Enciclopédia",
    "corpus": "dos parágrafos do corpus que definem o termo",
    "glossario": "do glossário",
}

READERS: list[dict[str, Any]] = [
    {"group": "completo", "label": "Leem o Sentido inteiro, com as notas", "items": [
        {"name": "Dossiê",
         "how": "na instrução de sistema, junto com a base canônica; a revisão do dossiê lê a mesma instrução"},
        {"name": "Cards sobre o conceito",
         "how": "Sinonimologia, Desambiguação, Especialidades e as Analogias (campos, parafatos, atributos e "
                "antagônicos), cada um com a sua base temática"},
        {"name": "Triagem das bases temáticas", "how": "a nota de 0 a 10 que cada trecho recebe para cada card"},
        {"name": "Conferência da Sinonimologia", "how": "os equivalentes do card são conferidos com os trechos e o Sentido"},
        {"name": "Ponte da Terminologia",
         "how": "diz a natureza do termo e a palavra comum que o resume; é por ela que o Sentido chega aos cards "
                "linguísticos"},
        {"name": "Sistematização e Foco", "how": "quando estão em foco nos Ajustes"},
    ]},
    {"group": "base", "label": "Leem só o Sentido de base, sem as notas", "items": [
        {"name": "Nota dos parágrafos da busca léxica", "how": "a IA dá nota e aspecto a cada parágrafo encontrado"},
        {"name": "Repetidos da canônica", "how": "julga se dois trechos dizem a mesma ideia com outra redação"},
        {"name": "Seleção da busca semântica", "how": "o trecho sem o termo literal fica se trata do mesmo sentido"},
        {"name": "Termos Associados", "how": "o filtro de ruído e as descrições dos termos"},
        {"name": "Grafo relacional",
         "how": "o filtro de ruído, os tipos de ligação e os temas usam o Sentido de base (verbete, corpus ou glossário)"},
    ]},
    {"group": "nao", "label": "Não leem", "items": [
        {"name": "Neologia", "how": "usa os parágrafos que definem o termo como fonte do card Definições, não como lente"},
        {"name": "Cards linguísticos da Terminologia", "how": "leem a palavra; o Sentido chega a eles só pela Ponte"},
    ]},
]

NOTES = {"irmas": "Expressões irmãs", "familia": "Formas da mesma família", "locucoes": "Locuções do termo",
         "sinonimos": "Trechos pelos sinônimos", "natureza": "Natureza ontológica",
         "polaridade": "Conotação evolutiva"}

NEAR_LAYERS = ("sinonimos", "vizinhanca")  # as camadas em que o trecho traz outra palavra, próxima do termo

# Gênero próximo na 1ª frase da definição (Definologia / Glossário / Corpus) → natureza ontológica do conceito
_SER_TERMS = {
    "consciencia", "conscin", "consciex", "psicossoma", "mentalsoma", "holossoma", "energossoma", "soma",
    "paracerebro", "holochacra", "serenao", "evoluciologo", "amparador", "paracerebelo", "ego",
}
_GENUS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ser", re.compile(
        r"\b(?:pr[oó]pri[oa]\s+ser|ser\s+consciencial|ser\s+intraf[ií]sico|ser\s+extraf[ií]sico|"
        r"consci[eê]ncia\s+intraf[ií]sica|consci[eê]ncia\s+extraf[ií]sica|princ[ií]pio\s+inteligente|"
        r"personalidade|indiv[ií]duo|entidade|ve[ií]culo\s+de\s+manifesta[cç][aã]o|corpo\s+energ[eé]tico|"
        r"corpo\s+emocional|corpo\s+mental|c[eé]rebro\s+extraf[ií]sico|c[eé]rebro\s+do\s+psicossoma|"
        r"c[eé]rebro\s+paraps[ií]quico|[oó]rg[aã]o\s+extraf[ií]sico|estrutura\s+parafisiol[oó]gica)\b", re.I)),
    ("fenomeno", re.compile(
        r"\b(?:fen[oô]meno|parafen[oô]meno|parafato|proje[cç][aã]o\s+consciente|proje[cç][aã]o\s+l[uú]cida|"
        r"sa[ií]da\s+da\s+consci[eê]ncia|descoincid[eê]ncia\s+dos\s+ve[ií]culos|clarivid[eê]ncia|telepatia|"
        r"retrocogni[cç][aã]o|precogni[cç][aã]o|ectoplasmia|estado\s+vibracional|sinal[eé]tica\s+energ[eé]tica)\b", re.I)),
    ("qualidade", re.compile(
        r"\b(?:qualidade|atributo|tra[cç]o|trafor|trafar|virtude|postura|atitude|capacidade|faculdade|"
        r"compet[eê]ncia|condi[cç][aã]o\s+[ií]ntima|condi[cç][aã]o\s+evolutiva|estado\s+de\s+lucidez|"
        r"grau\s+de\s+lucidez|predisposi[cç][aã]o|maturidade)\b", re.I)),
    ("processo", re.compile(
        r"\b(?:processo|pr[aá]tica|t[eé]cnica|tarefa|reciclagem|programa[cç][aã]o|reurbaniza[cç][aã]o|"
        r"mudan[cç]a|transforma[cç][aã]o|renova[cç][aã]o|transmigra[cç][aã]o|higieniza[cç][aã]o|"
        r"ato\s+de|a[cç][aã]o\s+de|m[eé]todo|procedimento|exerc[ií]cio|te[aá]tica|ciclo|assist[eê]ncia|"
        r"interassist[eê]ncia|ci[eê]ncia\s+aplicada|especialidade|estudo|pesquisa|opera[cç][aã]o|"
        r"transmiss[aã]o|mobiliza[cç][aã]o|desassimila[cç][aã]o|depura[cç][aã]o|decanta[cç][aã]o|"
        r"remiss[aã]o|autorremiss[aã]o|cura|recupera[cç][aã]o|autossupera[cç][aã]o|elimina[cç][aã]o|"
        r"desenvolvimento|constru[cç][aã]o|oficina|esta[cç][aã]o|posto\s+de\s+assist[eê]ncia|"
        r"sistema|c[oó]digo|disciplina|paradigma|instrumento|ferramenta|mecanismo|conjunto\s+de\s+normas)\b", re.I)),
)
_COPULA = re.compile(r"\b(?:[eé]|s[aã]o|constitui|consiste\s+em|designa|representa|significa|:)\s+([^.;]{3,160})", re.I)
_DEF_LEAD = re.compile(r"^\s*(?:definologia|defini[cç][aã]o)\s*[.:—-]\s*", re.I)
_TERM_PROCESS = re.compile(
    r"(?:\b(?:recin|recexis|reurbex|tenepes|invexis|proexis|ofiex|autofiex|paradireito)\b|(?:[cç][aã]o|mento|logia|terapia)$)",
    re.I,
)
_TERM_QUALITY = re.compile(r"(?:icidade|osidade|bilidade|ividade)$", re.I)


_POLARIDADE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("homeostatico", re.compile(
        r"\b(?:homeost[aá]tic[oa]|sadio|sadia|trafor|traforal|ortopensene|ortopens[eé]nico|"
        r"cosmo[eé]tic[oa]|evolutiv[oa]|positivo|positiva|interassist[eê]ncial|tar[ií]stic[oa]|"
        r"proexol[oó]gic[oa]|recinog[eê]nic[oa]|recinog[eê]nese|lucidez|autodiscernimento|"
        r"autocura|cura|remiss[aã]o|autorremiss[aã]o|recupera[cç][aã]o|higieniza[cç][aã]o|"
        r"profilaxia|autossupera[cç][aã]o|ant[ií]doto)\b", re.I)),
    ("nosografico", re.compile(
        r"\b(?:nosogr[aá]fic[oa]|patol[oó]gic[oa]|patopensene|patopens[eé]nico|anti-?cosmo[eé]tic[oa]|"
        r"trafar|trafaral|parapatolog(?:ia|ias)|assediad[oa]|assediador|antievocativo|intrus[aã]o|"
        r"parapsicopatia|megatrafar|desvio|autocorrup[cç][aã]o|subcerebralidade|doen[cç]a|"
        r"pert[uú]rbio|dist[uú]rbio)\b", re.I)),
    ("neutro", re.compile(
        r"\b(?:neutr[oa]|instrumental|fisiol[oó]gic[oa]|funcional|heur[ií]stic[oa]|estrutural)\b", re.I)),
)


def infer_polaridade(term: str, sense_text: str = "") -> str:
    """Deduz a conotação evolutiva / polaridade axiológica («homeostatico», «nosografico» ou «neutro»)
    a partir do termo e do texto de referência do Sentido (verbete/definição)."""
    text = f"{term} {plain(sense_text or '')}"
    scores = {"homeostatico": 0, "nosografico": 0, "neutro": 0}
    for pol, pat in _POLARIDADE_PATTERNS:
        scores[pol] = len(pat.findall(text))
    if scores["homeostatico"] > scores["nosografico"] and scores["homeostatico"] > 0:
        return "homeostatico"
    if scores["nosografico"] > scores["homeostatico"] and scores["nosografico"] > 0:
        return "nosografico"
    if scores["neutro"] > 0 and scores["homeostatico"] == 0 and scores["nosografico"] == 0:
        return "neutro"
    return ""


def polaridade_note(term: str, pol: str) -> str:
    """Nota curta no Sentido com a conotação evolutiva do conceito para orientar cards de Atributos, Antagônicos e Dossiê."""
    if not pol:
        return ""
    rules = {
        "homeostatico": "é uma condição ou realidade HOMEOSTÁTICA / EVOLUTIVA (traforal, ortopensênica ou interassistencial): nos Atributos enfatizam-se fatores sinérgicos e predisponentes; nos Antagônicos, os contrapontos e bloqueios nosográficos correspondentes.",
        "nosografico": "é uma condição NOSOGRÁFICA / PARAPATOLÓGICA (trafaral, patopensênica ou antievolutiva): nos Atributos apontam-se as raízes, predisposições ou consequências da patologia; nos Antagônicos, a terapêutica, a profilaxia e o trafor corretivo oposto.",
        "neutro": "é uma realidade NEUTRA / INSTRUMENTAL (veículo, fenômeno, princípio neutro ou ferramenta operativa): Atributos e Antagônicos devem considerar a finalidade do emprego cosmoético versus desvios de uso.",
    }
    desc = rules.get(pol)
    return f"\n\nCONOTAÇÃO EVOLUTIVA («{term}»): {pol} — {desc}" if desc else ""


def infer_natureza(term: str, sense_text: str = "") -> str:
    """Deduz a natureza ontológica do conceito («ser», «fenomeno», «qualidade» ou «processo») a partir do termo e do
    gênero próximo na primeira frase da definição técnica (Sentido). Vazio quando não há sinal inequívoco."""
    key = norm(term).strip()
    if key in _SER_TERMS:
        return "ser"
    first = _DEF_LEAD.sub("", plain(sense_text or "").strip().split("\n", 1)[0]).strip()
    if first:
        m = _COPULA.search(first[:320])
        pred = m.group(1) if m else first[:220]
        hits = [(hit.start(), nat) for nat, pat in _GENUS_PATTERNS if (hit := pat.search(pred))]
        if hits:
            return min(hits, key=lambda h: h[0])[1]
    for nat, pat in _GENUS_PATTERNS:
        if pat.search(term):
            return nat
    if len(key.split()) == 1:
        if _TERM_QUALITY.search(key):
            return "qualidade"
        if _TERM_PROCESS.search(key):
            return "processo"
    return ""


def classify_semantics_decisions(term: str, sense_text: str, warn: Any = None) -> dict[str, Any]:
    """Classifica semanticamente a natureza e a polaridade do conceito usando a Decisions API (gpt-6-luna),
    como refinamento de alta precisão sem tokens de saída gerados. Devolve {'natureza': ..., 'polaridade': ..., 'confianca': ...}."""
    if not term or not sense_text:
        return {"natureza": "", "polaridade": "", "confianca": {}}
    from . import mainserver as ms

    input_text = f"Termo pesquisado: «{term}».\nSentido técnico no corpus: {plain(sense_text)[:1200]}"
    questions = [
        {
            "name": "c0",
            "type": "choice",
            "instructions": "Qual é a natureza ontológica primária do conceito no paradigma consciencial?",
            "choices": [
                {"value": "processo", "description": "ação, prática, técnica, especialidade, remissão ou transformação"},
                {"value": "qualidade", "description": "traço, atributo, virtude ou condição íntima da consciência"},
                {"value": "ser", "description": "a consciência ou um veículo/órgão de manifestação dela"},
                {"value": "fenomeno", "description": "parafato vivenciável ou ocorrência parapsíquica"},
            ],
        },
        {
            "name": "c1",
            "type": "choice",
            "instructions": "Qual é a conotação evolutiva / polaridade do conceito?",
            "choices": [
                {"value": "homeostatico", "description": "sadio, traforal, ortopensênico, pró-evolutivo ou curativo"},
                {"value": "nosografico", "description": "patológico, trafaral, patopensênico, doentio ou antievolutivo"},
                {"value": "neutro", "description": "instrumental, fisiológico, funcional ou ferramenta operativa"},
            ],
        },
    ]
    name_map = {"c0": "natureza", "c1": "polaridade"}
    out: dict[str, Any] = {"natureza": "", "polaridade": "", "confianca": {}}
    valid = {
        "natureza": {"ser", "qualidade", "processo", "fenomeno"},
        "polaridade": {"homeostatico", "nosografico", "neutro"},
    }
    try:
        answers = ms.decide(input_text, questions, timeout=ms.DECISIONS_FAST)
        for a in answers:
            raw_name = a.get("name")
            name = name_map.get(raw_name, raw_name)
            probs = a.get("probabilities") or []
            if probs and name in valid:
                cand_probs = [x for x in probs if x.get("value") in valid[name]]
                if not cand_probs:
                    continue
                best = max(cand_probs, key=lambda x: x.get("probability", 0))
                prob = float(best.get("probability", 0))
                if prob >= 0.45:
                    out[name] = best.get("value", "")
                    out["confianca"][name] = round(prob * 100)
    except Exception:  # noqa: BLE001
        log.warning("Classificação via Decisions API indisponível para %r", term, exc_info=True)
        if warn:
            warn(f"Classificação ontológica de «{term}» (Decisions API) indisponível — usando heurística local.")
    return out


def natureza_note(term: str, nat: str) -> str:
    """Nota curta no Sentido quando a natureza ontológica do conceito é conhecida, orientando todos os cards."""
    if not nat:
        return ""
    rules = {
        "ser": "é um SER (a consciência ou um veículo/órgão dela): nos Atributos entram só os traços que o ser manifesta ou desenvolve («Decorre:», nunca «Predispõe:»); nos Antagônicos, só o que o corpus contrapõe ao ser («Opõe:», sem obstáculos evolutivos genéricos).",
        "processo": "é um PROCESSO, prática, técnica ou especialidade: nos Atributos distinguem-se os traços que o favorecem («Predispõe:») e os que resultam dele («Decorre:»); nos Antagônicos, o oposto («Opõe:») e o que o impede ou é por ele combatido («Bloqueia:»).",
        "qualidade": "é uma QUALIDADE, traço, atributo ou condição da consciência: nos Atributos e Antagônicos mantêm-se os dois tipos aplicáveis segundo os trechos.",
        "fenomeno": "é um FENÔMENO ou parafato vivenciável: nos Atributos e Antagônicos mantêm-se os dois tipos aplicáveis segundo os trechos.",
    }
    desc = rules.get(nat)
    return f"\n\nNATUREZA DO CONCEITO («{term}»): {nat} — {desc}" if desc else ""


def synonym_note(term: str, entries: list[dict[str, Any]], ids: list[str]) -> str:
    """1.5.005: para a lente dos cards, os trechos da canônica que vieram por um sinônimo ou palavra próxima (camadas
    «sinonimos» e «vizinhanca»), com a palavra de cada um. Sem a nota, o dossiê de «decantação» tomou «depuração» pelo
    termo e fez da «depuração idiomática» um contexto de uso dele (memorial seção 7.31). A semântica fica fora: os
    trechos dela já foram escolhidos pelo sentido. Vazio sem trecho dessas camadas."""
    by_form: dict[str, list[str]] = {}
    for e, cid in zip(entries, ids):
        it = e.get("item") or {}
        if cid and it.get("layer") in NEAR_LAYERS and it.get("via") != "semantic":
            by_form.setdefault(str(it.get("form") or "?"), []).append(cid)
    if not by_form:
        return ""
    names = "; ".join(f"«{f}» ({', '.join(c)})" for f, c in sorted(by_form.items(), key=lambda kv: -len(kv[1])))
    return (f"\n\nTRECHOS PELOS SINÔNIMOS NA BASE: {names}. Neles a palavra é outra, próxima de «{term}»: o que dizem "
            "do conceito entra nas Características, nas Relações, nos Fenômenos e nas demais seções, citado pelo [T#] e "
            f"com a palavra do trecho; só não são contextos de uso de «{term}». O que vale só para a palavra próxima "
            "fica de fora.")


def payload(base: str, origins: list[str], notes: list[tuple[str, str]]) -> dict[str, Any]:
    """{"base", "origins", "notes", "readers"}: o que o card mostra. `notes`: (chave de NOTES, texto da nota); as
    vazias saem."""
    return {
        "base": (base or "").strip(),
        "origins": [{"key": o, "label": ORIGINS[o]} for o in origins if o in ORIGINS],
        "notes": [{"key": k, "label": NOTES.get(k, k), "text": t.strip()} for k, t in notes if t and t.strip()],
        "readers": READERS,
    }
