"""Etapas auxiliares da pesquisa: consulta léxica, itens, definologia, dossiê, seções, tabelas, semântica e
resumo do LLM. Funções sem estado próprio; quem as encadeia é `research.ResearchRun`."""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from . import mainserver as ms
from .citations import CitationBank
from .citations import head as cite_head
from .config import DEFAULTS, effort_for, role_model
from .usage import (  # noqa: F401
    PROMPTS_VERSION,
    USAGE_KEYS,
    _by_card,
    _llm_summary,
    _safe_filename,
    _tally,
    _usage_totals,
    add_graph_usage,
)
from .prompts import (ANALOGIAS_FIELDS, ANALOGIAS_SCHEMA, ANALOGIAS_TIPOS, NATUREZAS, SER_EMPTY_NOTE, typed_lines,
                      JSON_CARDS, MODULES, TABELAS_CITE, TABELAS_SCHEMA, TABELAS_SYSTEM,
                      DOSSIE_FIELDS, DOSSIE_MAX_ITEMS, DOSSIE_SECTION_NAMES, analogias_task, dossie_markdown,
                      dossie_part_user, dossie_schema, dossie_user, fix_article,
                      module_task, module_user, tabelas_user, task_text)
from . import clusters, funnel
from .textutil import contains_term, is_boolean, norm, plain, trim_list_paragraph

log = logging.getLogger("deepresearch.pipeline")

# Notas da IA (Decisions API) para escolher trechos — ver rerank.py
EXPLAIN_POOL = 30   # candidatos por obra (melhores por BM25) avaliados quanto ao que acrescentam sobre o conceito
# a base canônica serve a todos os cards e seções (definição, características, taxologia/escalas, critérios,
# técnicas, holossoma, relações, contextos, fenômenos, profilaxia e contrastes): vale o que o trecho acrescenta na
# régua CONTRIB_LEVELS (rerank.py)
EXPLAIN_Q = ("Quanto este trecho ACRESCENTA sobre o conceito «{term}» — o que é, traços, tipos/modalidades (taxologia), "
             "escalas ou níveis, critérios, funcionamento, técnicas/procedimentos, repercussões nos veículos (holossoma), "
             "relações com outros conceitos, contextos de uso, exemplos, fenômenos, efeitos, profilaxia ou contrastes —, "
             "em vez de apenas mencioná-lo ou usá-lo sem dizer nada sobre ele?")
# 1.5.008: o trecho que veio por um sinônimo escolhido na porteira (ou pela IA) usa outra palavra; sem dizer isso, a IA
# dava nota de menção a «a catarse cosmoética é a depuração intencional da consciência» em «decantação» (seção 7.36)
EXPLAIN_SYN_Q = ("O trecho usa «{form}», que nesta pesquisa vale como outro nome de «{term}», no sentido dado acima. "
                 "Quanto ele ACRESCENTA sobre esse conceito — o que é, traços, tipos/modalidades (taxologia), escalas ou "
                 "níveis, critérios, funcionamento, técnicas, repercussões nos veículos (holossoma), relações com outros "
                 "conceitos, contextos de uso, exemplos, fenômenos, efeitos, profilaxia ou contrastes —, em vez de apenas "
                 "mencioná-lo? Se usa «{form}» em outro sentido (o comum, ou o de outra área), é só menção.")


def explain_questions(term: str, items: list[dict[str, Any]]) -> list[str]:
    """A pergunta da nota de cada trecho: a do sinônimo (com a palavra dele) no que veio pela camada dos sinônimos; a
    do termo nos demais."""
    return [EXPLAIN_SYN_Q.format(form=it["form"], term=term) if it.get("layer") == "sinonimos" and it.get("form")
            else EXPLAIN_Q.format(term=term) for it in items]


SEMANTIC_MIN = 0.4  # nota mínima (0–1) para o trecho semântico aparecer na aba Semântica (a canônica tem o seu corte)

# Metadados exibidos por item, na ordem: (chave no registro, rótulo).
META_FIELDS = [
    ("argumento", "Argumento"),
    ("area", "Especialidade"),
    ("theme", "Tema"),
    ("author", "Autor"),
    ("date", "Data"),
    ("number", "Nº"),
    ("page", "Pág."),
    ("pagina", "Pág."),
    ("paragraph_number", "§"),
]


class Cancelled(Exception):
    pass


def lexical_query(term: str, base: str, st: dict[str, Any]) -> tuple[str, list[str]]:
    """Consulta léxica efetiva e as formas acrescentadas a ela (nenhuma: as formas do Thesaurus entram pelo funil).

    `base` já é a consulta do usuário (ou o termo). Uma expressão digitada à mão não é alterada;
    o modo de correspondência só age sobre o termo simples."""
    q = base
    words = term.split()
    if not st.get("lexicalQuery") and len(words) > 1 and not is_boolean(q):
        match = st.get("lexicalMatch") or "auto"
        if st.get("lexicalStem"):  # prefixos: projeç* & astr*; "frase" não aceita curinga, então vira E
            joiner = " | " if match == "any" else " & "
            q = joiner.join(w if w.endswith("*") else w + "*" for w in words)
        elif match == "all":
            q = " & ".join(words)
        elif match == "any":
            q = " | ".join(words)
        elif match == "phrase":
            q = f'"{term}"'
    elif st.get("lexicalStem") and not st.get("lexicalQuery") and len(words) == 1 and not is_boolean(q):
        q = q if q.endswith("*") else q + "*"
    return q, []


def or_forms(q: str, forms: list[str]) -> str:
    """A consulta `q` somada às formas por OU (as de várias palavras como frase)."""
    if not forms:
        return q
    extra = " | ".join(f'"{f}"' if " " in f else f for f in forms)
    if is_boolean(q):
        return f"({q}) | {extra}"
    # termo simples ou composto (o composto vira frase)
    return f'"{q}" | {extra}' if " " in q else f"{q} | {extra}"


def _with_rag(sem: dict[str, Any], items: dict[str, Any]) -> dict[str, Any]:
    """Trechos semânticos + a consulta expandida pela IA (cópia: o grafo lê em paralelo). Sem o `pool` (os aprovados
    que vão à base canônica): o resultado guarda só a lista exibida e a reserva."""
    rc = sem.get("ragContext") or {}
    return {**{k: v for k, v in items.items() if k != "pool"}, "ragContext": {k: rc.get(k) for k in ("disambiguatedQuery", "relatedTerms", "definitions")}}


def _semantic_as_sources(sem_result: dict[str, Any]) -> list[dict[str, Any]]:
    """Trechos semânticos no formato das obras léxicas, para o dossiê quando não há busca léxica."""
    by_src: dict[str, dict[str, Any]] = {}
    for rank, it in enumerate(sem_result.get("items") or [], start=1):
        s = by_src.setdefault(it["indexId"], {"indexId": it["indexId"], "label": it["source"], "items": []})
        s["items"].append({**it, "rank": rank})
    return list(by_src.values())


def _capitalize_items(text: str) -> str:
    """Lista numerada ("01. item" / "**01.** item"): a primeira letra de cada item em maiúscula."""
    def fix(m: re.Match[str]) -> str:
        head, body = m.group(1), m.group(2)
        k = next((i for i, ch in enumerate(body) if ch.isalpha()), None)
        if k is None or body[:k].strip("*_ \"«“'(") != "":
            return m.group(0)
        return head + body[:k] + body[k].upper() + body[k + 1:]
    return re.sub(r"^(\s*\**\s*\d{1,2}[.)]\s*\**\s*)(.*)$", fix, text, flags=re.M)


def _pretty_label(label: str) -> str:
    fixes = {
        "Dicionario de Argumentos da Conscienciologia": "Dicionário de Argumentos da Conscienciologia",
        "Enciclopedia da Conscienciologia": "Enciclopédia da Conscienciologia",
        "Lexico de Ortopensatas": "Léxico de Ortopensatas",
        "200 Teaticas da Conscienciologia": "200 Teáticas da Conscienciologia",
        "Manual da Proexis": "Manual da Proéxis",
        "Minitertulia - Arlindo": "Minitertúlias (Arlindo)",
        "Questoes Mini": "Questões das Minitertúlias",
    }
    return fixes.get(label, label)


def _meta(md: dict[str, Any]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen_labels: set[str] = set()
    for key, label in META_FIELDS:
        value = md.get(key)
        if value in (None, "") or label in seen_labels:
            continue
        seen_labels.add(label)
        out.append({"key": key, "label": label, "value": str(value)})
    return out


def _lexical_item(row: dict[str, Any], rank: int, pats) -> dict[str, Any]:
    md = row.get("metadata") or {}
    full = str(row.get("text") or md.get("text") or "")
    text, trimmed = trim_list_paragraph(full, pats)
    return {
        "id": row.get("id"),
        "rank": rank,
        "row": int(row.get("row") or 0),
        "title": str(row.get("title") or md.get("title") or ""),
        "text": text,
        "trimmed": trimmed,
        "score": round(float(row.get("score") or 0), 3),
        "link": md.get("link"),
        "meta": _meta({**md, "page": row.get("page") or md.get("page")}),
    }


def _definologia_titles(term: str) -> list[str]:
    """Títulos de verbete a procurar: o termo e, se for outra grafia, flexão ou a forma por extenso de uma sigla
    («Programação Existencial» → «Proéxis»), o termo-cabeça do Thesaurus."""
    titles = [term]
    try:
        from .thesaurus import service
        from .thesaurus.text import normalize_for_match

        th = service.current()
        key = normalize_for_match(term)
        head = (th.resolve(key) or th.resolve_expansion(key)) if len(th) else None
        name = str(th.terms[head]["term"]) if head else ""
        if name and norm(name) != norm(term):
            titles.append(name)
        # sigla e forma por extenso que são termos-cabeça à parte («CPC» × «Código Pessoal de Cosmoética»)
        for f in (th.terms[head].get("forms") or [] if head else []):
            if f["kind"] == "expansion" and f["form"] in th.terms:
                other = str(th.terms[f["form"]]["term"])
                if norm(other) not in {norm(t) for t in titles}:
                    titles.append(other)
    except Exception:  # noqa: BLE001  (sem tesauro, procura só o termo)
        log.warning("Thesaurus indisponível para a definologia de %r", term, exc_info=True)
    return titles


def _find_definologia(term: str, query: str, ec: str = "ec") -> dict[str, Any] | None:
    """O verbete homônimo do termo (ou de uma expansão dele) na divisão `ec` da Enciclopédia."""
    for title in _definologia_titles(term):
        found = _find_definologia_title(title, query if title == term else title, ec)
        if found:
            return {**found, **({"matchedTitle": title} if title != term else {})}
    return None


def _find_definologia_title(term: str, query: str, ec: str = "ec") -> dict[str, Any] | None:
    target = norm(term)
    for q in dict.fromkeys([term] + ([] if is_boolean(query) else [query])):
        try:
            data = ms.occurrences(q, ec, 60, "bm25")
        except Exception:  # noqa: BLE001
            log.warning("Verbete de %r: busca na Enciclopédia indisponível", q, exc_info=True)
            continue
        rows = data.get("results") or []
        same = [x for x in rows if norm(x.get("title") or "") == target]
        best = next((x for x in same if plain(x.get("text") or "").lower().startswith("definologia")), None)
        best = best or (same[0] if same else None)
        if best:
            md = best.get("metadata") or {}
            text = str(best.get("text") or "")
            text = re.sub(r"^\*\*Definologia\*\*\s*\.?\s*|^\*\*Definologia\.\*\*\s*", "", text).strip()
            return {
                "fonte": "Enciclopédia da Conscienciologia",
                "verbete": md.get("title") or best.get("title"),
                "especialidade": md.get("area") or "",
                "tema": md.get("theme") or "",
                "autor": md.get("author") or "",
                "numero": md.get("numverb") or md.get("number") or "",
                "data": md.get("date") or "",
                "link": md.get("link") or "",
                "text": text,
            }
    return None


PAIR_MAX = 4  # verbetes do par lidos na relação


def _title_stem(word: str) -> str:
    """O começo da palavra que o título precisa trazer: «recéxis» → «recex» (casa «Recexologia»), «recin» → «recin»
    (não casa «Reciclofilia»)."""
    w = norm(word)
    return w if len(w) <= 5 else w[:max(5, len(w) - 2)]


def pair_verbetes(parts: list[str], ec: str = "ec") -> list[dict[str, Any]]:
    """Verbetes da Enciclopédia cujo título reúne todos os conceitos, sob qualquer moldura («Ciclo Recéxis-Recin»,
    «Crescendo Centrípeto Recéxis-Recin»): a definição deles trata da relação por inteiro. Linhas do índice `ec` (a
    divisão da Enciclopédia escolhida; a Definologia de cada verbete), no máximo PAIR_MAX; vazio se a busca falhar.
    Duas buscas: os conceitos juntos (E) e o par hifenizado, em cada ordem, porque o índice lê «recéxis-recin» como
    uma palavra só (a busca E não o acha por «recin*»)."""
    from itertools import permutations

    from .compound import _piece
    from .thesaurus.text import is_stopword

    stems = [_title_stem(w) for p in parts for w in re.findall(r"[^\W\d_]+", p)
             if len(w) > 2 and not is_stopword(norm(w))]
    if len(parts) < 2 or not stems:
        return []
    rows: list[dict[str, Any]] = []
    try:
        rows += ms.boolean_search(" & ".join(_piece(p, prefix=True) for p in parts), ec, 200).get("results") or []
        for seq in permutations(parts) if len(parts) <= 3 else [parts]:
            rows += ms.occurrences("-".join(seq), ec, 20, "bm25").get("results") or []
    except Exception:  # noqa: BLE001
        log.warning("Verbetes do par %s indisponíveis", parts, exc_info=True)
    out, seen = [], set()
    for row in rows:
        title = str(row.get("title") or (row.get("metadata") or {}).get("title") or "")
        words = re.findall(r"[a-z0-9]+", norm(title))
        if title in seen or not all(any(w.startswith(s) for w in words) for s in stems):
            continue
        seen.add(title)
        out.append(row)
    return out[:PAIR_MAX]


def _multi_query(parts: list[str], st: dict[str, Any], mode: str) -> tuple[str, list[str]]:
    """Consulta léxica de uma pergunta com vários conceitos: cada conceito entra como o seu próprio termo
    (o «e» da frase não faz parte de nenhum). `each`: qualquer um deles (OU); `relation`: todos no mesmo parágrafo (E)."""
    pieces, forms = [], []
    for p in parts:
        q, f = lexical_query(p, p, st)
        forms += f
        pieces.append(f"({q})" if is_boolean(q) else (f'"{q}"' if " " in q else q))
    return (" & " if mode == "relation" else " | ").join(pieces), forms


def _cache_mode(st: dict[str, Any]) -> str:
    """Respostas do LLM guardadas: com o cache desligado nos Ajustes, a pesquisa pede tudo de novo
    (e renova o que está guardado)."""
    return "use" if st.get("llmCache", DEFAULTS["llmCache"]) else "refresh"


NO_EVIDENCE_NOTE = ("Sem evidência no corpus para esta seção: como o dossiê, ela não foi redigida "
                    "para não inventar.")


# Cards que exigem mais raciocínio: usam o modelo de raciocínio dos Ajustes (os demais, o modelo principal). A
# Desambiguação saiu na 1.4.215 (auditoria dos prompts, achado 4): é nota de palavras, como os demais cards de seção
REASONING_CARDS = ("dossie", "relacao", "tabelas", "foco")


def card_model(card: str, st: dict[str, Any]) -> tuple[str, str]:
    """(modelo, esforço) de um card."""
    if card.startswith("analogias_"):  # os quatro blocos das analogias, cada um na sua chamada
        card = "analogias"
    if card == "dossie":  # o Dossiê tem ajuste próprio
        return role_model(st, "compreensao")
    if card == "especialidades":  # Relações Interdisciplinares têm modelo/esforço próprios (gpt-6.1-terra · high + web_search)
        return role_model(st, "interdisciplinar")
    if card in REASONING_CARDS:
        return role_model(st, "raciocinio")
    return role_model(st, "secoes")


def comp_items(st: dict[str, Any]) -> int:
    """Teto de itens por lista do dossiê e por bloco das analogias (Ajustes)."""
    try:
        return max(1, int(st.get("compItems") or DEFAULTS["compItems"]))
    except (TypeError, ValueError):
        return int(DEFAULTS["compItems"])


def _filter_tautological_antonyms(term: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """D7: Quando um item de Antonimologia menciona o próprio `term` (ex.: «Desvio da paraconexão»),
    consulta a Decisions API para vetar meras paráfrases tautológicas de privação/negação do termo."""
    own = norm(term)
    if not own or not items:
        return items
    suspects = [i for i, it in enumerate(items) if own in norm(str(it.get("termo") or "")) and norm(str(it.get("termo") or "")) != own]
    if not suspects:
        return items
    questions = [
        {
            "type": "predicate",
            "name": f"n{i}",
            "instructions": (
                f"Na pesquisa sobre «{term}», o termo «{items[i].get('termo')}» é apenas uma paráfrase tautológica "
                f"de privação, negação, vácuo ou falta do próprio «{term}» (e NÃO um conceito/patologia autônoma oposta)?"
            ),
        }
        for i in suspects
    ]
    try:
        answers = ms.decide(f"Filtro de negações tautológicas na Antonimologia de «{term}».", questions,
                            timeout=ms.DECISIONS_FAST)
    except Exception:  # noqa: BLE001
        return items
    by_name = {a.get("name"): a for a in answers if isinstance(a, dict)}
    drop = {
        i for i in suspects
        if isinstance((p := (by_name.get(f"n{i}") or {}).get("probability")), (int, float)) and p >= 0.75
    }
    return [it for i, it in enumerate(items) if i not in drop]


def _module_payload(key: str, term: str, st: dict[str, Any], llm_trace: list[dict[str, Any]], *, canon: str = "",
                    sense: str = "", extra: str = "", focus: list[str] | None = None, bank: CitationBank | None = None,
                    no_evidence: bool = False) -> dict[str, Any]:
    """Uma seção (abas Compreensão, Interrelações e Terminologia). As que falam do conceito (spec["cite"]) leem a base canônica (`canon`, a instrução
    de sistema comum) e citam [T#], conferidos antes de guardar; as da Terminologia (análise linguística: definição
    lexicográfica, etimologia, sinonímia, tradução, cognatos) recebem só o termo.
    `no_evidence`: o dossiê foi recusado por falta de evidência; as seções sobre o conceito também não são redigidas,
    e as sobre a palavra seguem."""
    spec = MODULES[key]
    concept = bool(spec.get("cite"))
    if no_evidence and concept:
        return {"label": spec["label"], "content": "", "note": NO_EVIDENCE_NOTE, "error": None, "ms": 0}
    t0 = time.perf_counter()
    model, effort = card_model(key, st)
    if concept and effort == DEFAULTS["effort"]:
        effort = effort_for(model, "medium")
    try:
        if concept:
            system, user = canon, module_task(key, term, extra, focus, cite=bank is not None)
        else:
            # a palavra (Terminologia): só o termo e, no neologismo e na sigla, a ponte (`extra`; 1.4.161)
            system, user = task_text(key, key in JSON_CARDS), module_user(key, term, extra)
        jc = JSON_CARDS.get(key)
        content = ms.llm(system, user, model=model, effort=effort, verbosity="medium", rag=False, trace=llm_trace,
                         cache=_cache_mode(st), **({"response_schema": jc["schema"]} if jc else {}))
        meta: dict[str, Any] = {}
        if jc:  # saída estruturada: o código monta o Markdown no formato do card
            data = json.loads(content)
            if isinstance(data, dict) and "natureza" in jc["schema"].get("properties", {}):
                from . import sentido
                m_nat = re.search(r"NATUREZA DO CONCEITO \([^)]+\):\s*(ser|qualidade|processo|fenomeno)\b", sense) if sense else None
                nat_sense = m_nat.group(1) if m_nat else (sentido.infer_natureza(term, sense) if sense else "")
                if nat_sense in NATUREZAS and (
                    nat_sense == "ser"
                    or data.get("natureza") not in NATUREZAS
                    or (data.get("natureza") == "ser" and nat_sense != "ser")
                ):
                    data["natureza"] = nat_sense
            if key == "analogias_antagonicos" and isinstance(data, dict) and isinstance(data.get("itens"), list):
                data["itens"] = _filter_tautological_antonyms(term, data["itens"])
            content = jc["render"](data)
            meta = jc["meta"](data) if "meta" in jc else {}  # a natureza do conceito e os itens que saíram pelo tipo
        elif key in ("sinonimia", "sinonimologia"):
            content = _capitalize_items(content)
        content, cites = _checked(content, bank if concept else None)
        return {"label": spec["label"], "content": content, "error": None, "ms": round((time.perf_counter() - t0) * 1000),
                **({"focus": focus} if concept and focus else {}), **cites, **meta,
                # ADR 0004, fase 4a: o JSON vira bloco (bloco.capture o tira do payload antes da tela)
                **({"_json": data} if jc and key in BLOCO_CARDS and isinstance(data, dict) else {})}
    except Exception as exc:  # noqa: BLE001
        return {"label": spec["label"], "content": "", "error": str(exc)[:300], "ms": round((time.perf_counter() - t0) * 1000)}


# os cards cujo JSON vira bloco (bloco._from_card); as analogias guardam o seu em _analogias_payload
BLOCO_CARDS = frozenset({"casuistica", "autopesquisa", "descritores", "desambiguacao", "especialidades",
                         "analogias_atributos", "analogias_antagonicos"})


def _analogias_payload(term: str, st: dict[str, Any], llm_trace: list[dict[str, Any]], *, canon: str, extra: str = "",
                       focus: list[str] | None = None, bank: CitationBank | None = None,
                       no_evidence: bool = False, sense: str = "") -> dict[str, dict[str, Any]]:
    """Os quatro blocos da constelação analógica numa chamada só (saída estruturada); no resultado, quatro seções.
    Sem evidência, cada bloco leva só o aviso."""
    labels = {k: str(MODULES[k]["label"]) for k in ANALOGIAS_FIELDS}
    if no_evidence:
        return {k: {"label": lb, "content": "", "note": NO_EVIDENCE_NOTE, "error": None, "ms": 0} for k, lb in labels.items()}
    t0 = time.perf_counter()
    model, effort = card_model("analogias", st)
    if effort == DEFAULTS["effort"]:
        effort = effort_for(model, "medium")
    try:
        raw = ms.llm(canon, analogias_task(term, extra, focus, bank is not None, comp_items(st)), model=model, effort=effort,
                     verbosity="medium", rag=False, trace=llm_trace, response_schema=ANALOGIAS_SCHEMA, cache=_cache_mode(st))
        data = json.loads(raw)
        ms_ = round((time.perf_counter() - t0) * 1000)
        out = {}
        nat = str(data.get("natureza") or "")
        if sense:
            from . import sentido
            m_nat = re.search(r"NATUREZA DO CONCEITO \([^)]+\):\s*(ser|qualidade|processo|fenomeno)\b", sense)
            nat_sense = m_nat.group(1) if m_nat else sentido.infer_natureza(term, sense)
            if nat_sense in NATUREZAS and (
                nat_sense == "ser"
                or nat not in NATUREZAS
                or (nat == "ser" and nat_sense != "ser")
            ):
                nat = nat_sense
        for key, field in ANALOGIAS_FIELDS.items():
            lines = []
            removed = 0
            if key in ANALOGIAS_TIPOS:  # o rótulo e a ordem pelo tipo de cada item (1.4.212)
                raw_items = data.get(field) or []
                if key == "analogias_antagonicos":
                    raw_items = _filter_tautological_antonyms(term, raw_items)
                lines, removed = typed_lines(key, raw_items, nat)
            else:
                for it in data.get(field) or []:
                    name = str(it.get("termo") or "").strip().rstrip(":")
                    if name:
                        lines.append(f"- **{name[:1].upper() + name[1:]}:** {str(it.get('explicacao') or '').strip()}")
            content, cites = _checked("\n".join(lines), bank)
            typed = key in ANALOGIAS_TIPOS
            out[key] = {"label": labels[key], "content": content, "error": None, "ms": ms_,
                        "_json": {"natureza": nat, "itens": data.get(field) or []},  # fase 4a (bloco.capture)
                        **({"focus": focus} if focus else {}), **cites,
                        **({"natureza": nat} if typed and nat in NATUREZAS else {}),
                        **({"tipoRemoved": removed} if removed else {}),
                        **({"note": SER_EMPTY_NOTE} if removed and not lines else {})}
        dedupe_analogias(out, term)
        return out
    except Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001
        ms_ = round((time.perf_counter() - t0) * 1000)
        return {k: {"label": lb, "content": "", "error": str(exc)[:300], "ms": ms_} for k, lb in labels.items()}


def dedupe_analogias(out: dict[str, dict[str, Any]], term: str, extra_terms: set[str] | None = None) -> int:
    """Os quatro blocos das analogias redigidos em chamadas separadas: o item cujo termo já saiu num bloco anterior
    (na ordem de ANALOGIAS_FIELDS), ou que é o próprio termo, sai. `extra_terms` permite remover termos já usados
    no Dossiê conceitual. Devolve quantos saíram."""
    keys = [k for k in ANALOGIAS_FIELDS if (out.get(k) or {}).get("content")]
    block_set = {norm(term)} | {norm(t) for t in (extra_terms or ())}
    texts, removed = dedupe_items([out[k]["content"] for k in keys], block_set)
    for k, text in zip(keys, texts):
        out[k]["content"] = text
    return removed


SPECIALTY_MIN_DOCS = 5  # ocorrências mínimas da forma em -logia para valer como a especialidade do próprio conceito


def main_specialty(term: str) -> str:
    """A especialidade do próprio conceito: a forma em -logia do termo mais usada no corpus, pelo tesauro
    (Paradireito → Paradireitologia, Proéxis → Proexologia); vazio se o corpus não a usa."""
    if norm(term).endswith("logia") and " " not in term.strip():
        return term.strip()[:1].upper() + term.strip()[1:]
    try:
        from .thesaurus import service
        from .thesaurus.text import normalize_for_match

        th = service.current()
        key = normalize_for_match(term)
        head = th.resolve(key) or th.resolve_expansion(key)
        if head is None:
            return ""
        forms = [f for f in th.terms[head]["forms"] if f.get("kind") == "variant" and " " not in f["form"]
                 and f["form"].endswith("logia") and int(f.get("docs") or 0) >= SPECIALTY_MIN_DOCS]
    except Exception:  # noqa: BLE001  (sem o tesauro, vale só a especialidade do verbete)
        log.warning("Tesauro indisponível para a especialidade de %r", term, exc_info=True)
        return ""
    if not forms:
        return ""
    best = max(forms, key=lambda f: int(f.get("docs") or 0))["form"]
    return best[:1].upper() + best[1:]


def thesaurus_equivalents(term: str, limit: int = 5) -> list[str]:
    """Os equivalentes do termo registrados no tesauro do corpus (forma por extenso, sigla, sinônimo de verbete):
    «programação existencial» para Proéxis. Sem acentos, como o tesauro os guarda."""
    try:
        from .thesaurus import service
        from .thesaurus.builder import phrase_plural
        from .thesaurus.text import normalize_for_match

        th = service.current()
        key = normalize_for_match(term)
        head = th.resolve(key) or th.resolve_expansion(key)
        if head is None:
            return []
        forms = [f for f in th.terms[head]["forms"] if f.get("kind") in ("expansion", "alias", "synonym")]
        out: list[str] = [] if head == key else [normalize_for_match(th.terms[head]["term"])]
    except Exception:  # noqa: BLE001
        log.warning("Tesauro indisponível para os equivalentes de %r", term, exc_info=True)
        return []
    for f in sorted(forms, key=lambda f: -int(f.get("docs") or 0)):
        known = [key, head, *out]  # sem o plural nem a forma alongada («… pessoal») de um que já está
        if not any(f["form"] in (o, phrase_plural(o)) or f["form"].startswith(o + " ") for o in known):
            out.append(f["form"])
    return out[:limit]


def equivalents_line(term: str, candidates: list[str] | tuple[str, ...] = ()) -> str:
    eq = list(dict.fromkeys(x for x in [*thesaurus_equivalents(term), *(candidates or ())] if x and x.strip()))
    return ("\n\nEQUIVALENTES REGISTRADOS NO TESAURO DO CORPUS E CANDIDATOS DA PORTEIRA (sem acentos: escreva-os com a "
            "grafia correta; valem só os que passam no teste da substituição e que algum trecho da base usa; sem trecho, "
            "não entram): " + "; ".join(eq)) if eq else ""


def lead_specialties(content: str, term: str, main: str, verbete: str = "") -> str:
    """Especialidades Conscienciológicas: a especialidade do próprio conceito em primeiro e a do verbete (se for
    outra) em segundo; a que a IA não trouxe entra com uma explicação curta."""
    wanted = [(n, why) for n, why in ((main, f"especialidade que tem o conceito «{term}» como objeto de estudo"),
                                      (verbete, f"especialidade em que a Enciclopédia da Conscienciologia classifica o "
                                                f"verbete «{term}»")) if n.strip()]
    wanted = [w for i, w in enumerate(wanted) if norm(w[0]) not in {norm(x[0]) for x in wanted[:i]}]
    if not wanted:
        return content
    lines = [ln for ln in content.splitlines() if ln.strip()]
    head = []
    for name, why in wanted:
        hit = next((ln for ln in lines if item_name(ln) == norm(name)), None)
        if hit is not None:
            lines.remove(hit)
        head.append(hit or f"- **{name}:** {why}")
    return "\n".join(head + lines)


def _comparison_tables(parts: list[str], r: dict[str, Any], excerpts: str, st: dict[str, Any],
                       llm_trace: list[dict[str, Any]], bank: CitationBank | None = None) -> dict[str, Any]:
    """Tabelas comparativas entre os conceitos (aba Relação): uma chamada com saída estruturada."""
    t0 = time.perf_counter()
    rel = r.get("relation") or {}
    per_part: dict[str, str] = {}
    for slot in r.get("parts") or []:
        text = slot.get("dossie") or (slot.get("glossary") or {}).get("context") or ""
        if not text and slot.get("definologia"):
            text = plain(slot["definologia"]["text"])
        if text:
            per_part[slot["term"]] = str(text)[:2600]
    if not per_part and not excerpts:
        gl = (r.get("glossary") or {}).get("context") or ""
        if not gl:
            return {"tabelas": [], "tabelasMs": 0, "tabelasNote": "Sem evidência no corpus para cotejar os conceitos."}
    try:
        system = f"{TABELAS_SYSTEM}\n\n{TABELAS_CITE}" if bank is not None else TABELAS_SYSTEM
        model, effort = card_model("tabelas", st)
        raw = ms.llm(system, tabelas_user(parts, per_part, rel.get("dossie") or "", excerpts),
                     model=model, effort=effort, verbosity="medium",
                     rag=False, trace=llm_trace, response_schema=TABELAS_SCHEMA, hedge_after=60, cache=_cache_mode(st))
        tables: list[dict[str, Any]] = []
        for t in json.loads(raw).get("tabelas") or []:
            rows = []
            for row in t.get("linhas") or []:
                cells = [_checked(str(c).strip(), bank)[0].strip() or "—" for c in (row.get("celulas") or [])][:len(parts)]
                cells += ["—"] * (len(parts) - len(cells))
                if str(row.get("criterio") or "").strip() and any(c != "—" for c in cells):
                    rows.append({"criterio": str(row["criterio"]).strip(), "celulas": cells})
            if rows and str(t.get("titulo") or "").strip():
                tables.append({"titulo": str(t["titulo"]).strip(), "linhas": rows})
        return {"tabelas": tables, "tabelasMs": round((time.perf_counter() - t0) * 1000)}
    except Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001
        log.warning("Tabelas comparativas de %s falharam", parts, exc_info=True)
        return {"tabelas": [], "tabelasMs": round((time.perf_counter() - t0) * 1000), "tabelasError": str(exc)[:300]}


def _make_dossie(term: str, canon: str, found: int, has_sense: bool, st: dict[str, Any],
                 llm_trace: list[dict[str, Any]], bank: CitationBank | None = None, composite: str = "",
                 techs: list[str] | None = None) -> tuple[str, str]:
    """(dossiê, aviso). `canon` é a instrução de sistema com a base canônica; `found`, quantos trechos da busca
    entraram nela (além do verbete e do glossário). Sem trecho, verbete nem glossário não há o que sintetizar: o aviso
    substitui o texto, em vez de a IA redigir uma definição de memória que pareceria extraída do corpus. Na expressão
    composta (`composite`), sem trecho a articulação entre os conceitos seria inventada."""
    if not (found or has_sense) or (composite and not found):
        return "", (f"Sem evidência no corpus: nenhum trecho, verbete ou entrada de glossário traz «{term}». "
                    "O dossiê não foi redigido para não inventar.")
    model, effort = card_model("dossie", st)
    dossie_cap = min(comp_items(st), DOSSIE_MAX_ITEMS)
    try:
        raw = ms.llm(
            canon,
            dossie_user(term, composite, dossie_cap, techs),
            model=model,
            effort=effort,
            verbosity="medium",
            rag=False,
            trace=llm_trace,
            hedge_after=60,  # o dossiê é naturalmente mais longo (13–42 s)
            cache=_cache_mode(st),
            response_schema=dossie_schema(),
        )
        text = _dossie_text(raw, dossie_cap, term)
    except Cancelled:
        raise
    except Exception:  # noqa: BLE001
        # segunda via (a chamada longa esgotou o tempo ou falhou): em blocos, chamadas mais curtas em paralelo, com
        # esforço baixo; se esta também falhar, o erro segue para a etapa
        log.warning("Compreensão: chamada única falhou; tentando em blocos", exc_info=True)
        low = {**st, "compEffort": "low", "dossieEffort": "low"}
        return _checked(_dossie_split(term, canon, low, llm_trace, composite, techs=techs), bank)[0], ""
    return _checked(text, bank)[0], ""


# 1.4.225: na 1.4.224, a refação das Relações de «Paracérebro» tirou 3 itens que a revisão não apontou
CURRENT_RULE = ("VERSÃO ATUAL DESTA SEÇÃO (a revisão apontou defeitos nela): mude só o que a instrução da revisão "
                "pede. Os demais itens ficam, com os mesmos trechos [T#]; um item só sai se a instrução mandar tirá-lo.")


def _dossie_part(term: str, canon: str, st: dict[str, Any], llm_trace: list[dict[str, Any]], i: int,
                 nuclear: str = "", composite: str = "", techs: list[str] | None = None, said: str = "",
                 current: str = "") -> str:
    """Uma parte da compreensão (0 = a definição nuclear), com o título certo mesmo se o modelo trocar ou esquecer.
    `said`: as outras seções, já redigidas, que esta parte não deve repetir (refação por seção, 1.4.222).
    `current`: a versão atual desta seção, que a refação corrige sem cortar o que a revisão não apontou (1.4.225)."""
    model, effort = card_model("dossie", st)
    dossie_cap = min(comp_items(st), DOSSIE_MAX_ITEMS)
    user = dossie_part_user(term, i, nuclear, composite, dossie_cap, techs)
    if current.strip():
        user += f"\n\n{CURRENT_RULE}\n{current.strip()}"
    if said.strip():
        user += ("\n\nJÁ DITO NAS OUTRAS SEÇÕES DO DOSSIÊ (ficam como estão): não repita estes itens nem use os mesmos "
                 "trechos para dizer o mesmo. Isso não é motivo para cortar item desta seção que diga outra coisa."
                 f"\n{said.strip()}")
    raw = ms.llm(canon, user, model=model, effort=effort,
                 verbosity="medium", rag=False, trace=llm_trace, hedge_after=45, cache=_cache_mode(st),
                 response_schema=dossie_schema([DOSSIE_FIELDS[i]]))
    text = _dossie_text(raw, dossie_cap, term)
    body = re.sub(r"^###[^\n]*\n?", "", text.strip()).strip()
    return f"### {DOSSIE_SECTION_NAMES[i]}\n{body}" if body else ""


def _dossie_text(raw: str, items: int, term: str = "") -> str:
    """A resposta em JSON da compreensão (ou de uma parte dela) como o Markdown gravado; se não vier JSON, o texto
    como veio (o formato antigo, em Markdown). Com `term`, o artigo da definição é corrigido (1.5.005)."""
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return raw
    if not isinstance(data, dict):
        return raw
    if term and isinstance(data.get("definicao"), str):
        data["definicao"] = fix_article(data["definicao"], term)
    return dossie_markdown(data, items)


def _dossie_split(term: str, canon: str, st: dict[str, Any], llm_trace: list[dict[str, Any]], composite: str = "",
                  nuclear: str = "", techs: list[str] | None = None) -> str:
    """Compreensão em blocos: a definição nuclear numa chamada curta e, com ela como
    eixo, as três listas ao mesmo tempo, cada uma lendo a base inteira com o mesmo modelo e esforço. O item repetido
    entre listas fica na primeira."""

    def part(i: int, nuclear: str = "") -> str:
        return _dossie_part(term, canon, st, llm_trace, i, nuclear, composite, techs)

    nuclear = nuclear or part(0)
    n = len(DOSSIE_SECTION_NAMES) - 1
    with ms.ContextPool(max_workers=n, thread_name_prefix="dr-dossie") as ex:
        futs = [ex.submit(part, i, nuclear) for i in range(1, n + 1)]
        lists: list[str] = []
        for i, f in enumerate(futs, start=1):
            try:
                text = f.result()
            except Exception:  # noqa: BLE001  (uma lista que falha não derruba as outras)
                log.warning("Compreensão em blocos: «%s» falhou", DOSSIE_SECTION_NAMES[i], exc_info=True)
                continue
            lists.append(text)
    return tidy_lists(nuclear, lists)


# 1.4.223: sem a junção das Distinções às Relações (merge_distinctions, 1.4.221): as Distinções importantes saíram do
# dossiê e foram para o card Desambiguação


def dossie_sections(text: str) -> dict[str, str]:
    """{nome da seção: bloco «### Nome\\n…»} de uma compreensão gravada, na ordem dela."""
    out: dict[str, str] = {}
    for block in re.split(r"(?m)^(?=### )", text or ""):
        if block.startswith("### "):
            out[block.splitlines()[0][4:].strip()] = block.strip()
    return out


def _dossie_redo_parts(term: str, canon: str, st: dict[str, Any], llm_trace: list[dict[str, Any]], old: str,
                       names: list[str], bank: CitationBank | None = None, composite: str = "",
                       techs: list[str] | None = None) -> str:
    """A compreensão refeita só nas seções `names` (1.4.220: a revisão do Orquestrador aponta as seções com defeito;
    antes, a compreensão inteira era redigida de novo, ~46 s): cada seção numa chamada, em paralelo, com a definição
    nuclear atual como eixo; as demais ficam como estavam. O item repetido entre listas fica na primeira."""
    have = dossie_sections(old)
    idx = [i for i, n in enumerate(DOSSIE_SECTION_NAMES) if n in names]
    if not have or not idx:
        return ""
    nuclear = "" if 0 in idx else have.get(DOSSIE_SECTION_NAMES[0], "")
    # as listas que ficam como estão: cada seção refeita as lê, para não repeti-las (1.4.222; na 1.4.221 o T8 saiu em
    # quatro seções do dossiê de «Paracérebro», porque cada uma só via a definição)
    said = "\n\n".join(have[n] for i, n in enumerate(DOSSIE_SECTION_NAMES) if i and i not in idx and n in have)
    with ms.ContextPool(max_workers=len(idx), thread_name_prefix="dr-dossie-redo") as ex:
        futs = {i: ex.submit(_dossie_part, term, canon, st, llm_trace, i, nuclear, composite, techs, said,
                             have.get(DOSSIE_SECTION_NAMES[i], "")) for i in idx}
        fresh = {}
        for i, f in futs.items():
            try:
                fresh[i] = f.result()
            except Exception:  # noqa: BLE001 — a seção que falha fica como estava
                log.warning("Compreensão refeita: «%s» falhou", DOSSIE_SECTION_NAMES[i], exc_info=True)
    blocks_ = [fresh.get(i) or have.get(n, "") for i, n in enumerate(DOSSIE_SECTION_NAMES)]
    return _checked(tidy_lists(blocks_[0], blocks_[1:]), bank)[0]


def tidy_lists(head: str, lists: list[str]) -> str:
    """A compreensão montada de partes: o item repetido entre listas fica na primeira, e a seção que fica só com o
    título sai."""
    lists, _ = dedupe_items(list(dossie_sections("\n\n".join(x for x in lists if x)).values()))
    lists = [x for x in lists if any(item_name(line) for line in x.splitlines())]
    return "\n\n".join(x for x in [head, *lists] if x)


_ITEM_LINE = re.compile(r"^\s*(?:-|\*\*\d+\.\*\*)\s*\*\*(.+?):?\*\*")


def item_name(line: str) -> str:
    """O termo em negrito que abre um item de lista («- **Termo:** …» ou «**01.** **Termo:** …»), normalizado."""
    m = _ITEM_LINE.match(line)
    return norm(plain(m.group(1)).strip().rstrip(":")) if m else ""


def dedupe_items(texts: list[str], seen: set[str] | None = None) -> tuple[list[str], int]:
    """Listas redigidas em chamadas separadas: o item cujo termo já saiu numa lista anterior sai. Devolve as listas
    e quantos itens saíram."""
    seen = set() if seen is None else seen
    out, removed = [], 0
    for text in texts:
        kept = []
        for line in text.splitlines():
            name = item_name(line)
            if name and name in seen:
                removed += 1
                continue
            if name:
                seen.add(name)
            kept.append(line)
        out.append("\n".join(kept))
    return out, removed


def _same_item(a: str, b: str) -> bool:
    """O mesmo termo, ou um deles abrindo o outro numa palavra inteira («direito humano» × «direito humano e …»)."""
    return a == b or a.startswith(b + " ") or b.startswith(a + " ")


# lista da compreensão → blocos irmãos que tratam do mesmo assunto (o item fica no bloco, o especializado)
# lista da compreensão → cards especializados da mesma aba: o item repetido fica no card especializado
_APROF_CARDS = ("analogias_atributos", "analogias_parafatos", "desambiguacao", "analogias_antagonicos")
DOSSIE_SIBLINGS = {"Características": _APROF_CARDS,
                   "Contextos de uso no corpus": _APROF_CARDS,
                   "Distinções importantes": _APROF_CARDS,
                   "Relações conceituais": ("especialidades", "analogias_campos")}


def dedupe_dossie(dossie: str, modules: dict[str, dict[str, Any]]) -> tuple[str, int]:
    """Tira da compreensão o item que repete um item de um bloco irmão (DOSSIE_SIBLINGS). Devolve o texto e quantos
    itens saíram."""
    removed = 0
    chunks = re.split(r"(?m)^(?=### )", dossie)
    for n, chunk in enumerate(chunks):
        head = chunk.splitlines()[0][4:].strip() if chunk.startswith("### ") else ""
        names = [item_name(line) for k in DOSSIE_SIBLINGS.get(head, ())
                 for line in ((modules.get(k) or {}).get("content") or "").splitlines()]
        names = [x for x in names if x]
        if not names:
            continue
        kept = []
        for line in chunk.splitlines():
            name = item_name(line)
            if name and any(_same_item(name, x) for x in names):
                removed += 1
                continue
            kept.append(line)
        chunks[n] = "\n".join(kept) + ("\n" if chunk.endswith("\n") else "")
    return "".join(chunks), removed


def dedupe_dossie_internal(dossie: str, modules: dict[str, dict[str, Any]] | None = None) -> tuple[str, int]:
    """1.5.013: deduplica entre as próprias seções internas do dossiê e remove de «Contextos de uso» especialidades
    (-logias) já cobertas pelo card Especialidades (antes da Revisão do Orquestrador)."""
    secs = dossie_sections(dossie)
    if not secs:
        return dossie, 0
    removed = 0
    esp = ((modules or {}).get("especialidades") or {}).get("content") or ""
    if esp and "Contextos de uso no corpus" in secs:
        esp_names = {n for ln in esp.splitlines() if (n := item_name(ln)) and n.endswith("logia")}
        if esp_names:
            kept = []
            for ln in secs["Contextos de uso no corpus"].splitlines():
                name = item_name(ln)
                if name and any(e in name for e in esp_names) and "logia" in name:
                    removed += 1
                    continue
                kept.append(ln)
            secs["Contextos de uso no corpus"] = "\n".join(kept)
    head = secs.pop("Definição nuclear", "")
    lists, n = dedupe_items(list(secs.values()))
    return tidy_lists(head, lists), removed + n


def _entries_text(entries: list[dict[str, Any]], bank: CitationBank | None, chars: int = 2200,
                  ids_out: list[str] | None = None) -> str:
    """Trechos escolhidos pelo funil (funnel.Entry) no formato que o modelo lê; com `bank`, numerados [T#]."""
    chunks: list[str] = []
    for e in entries:
        it = e["item"]
        if bank is not None:
            # trecho já numerado (definição literal do glossário): o mesmo número, qualquer que seja a chave do banco
            cid = it["cid"] if it.get("cid") and bank.get(it["cid"]) else bank.add(e["source"], it, e.get("indexId") or "")
            if ids_out is not None:
                ids_out.append(cid or "")  # "" mantém o alinhamento com `entries`
            if not cid:  # depois das canônicas, trecho de fora delas não tem número nem vai ao modelo (ADR 0001)
                continue
            head = cite_head(bank.get(cid))  # type: ignore[arg-type]
        else:
            loc = ", ".join(f"{m['label']} {m['value']}" for m in it.get("meta") or [] if m["label"] in ("Pág.", "Nº"))
            head = f"[{e['source']} — {plain(it.get('title') or '')}{(' — ' + loc) if loc else ''}]"
        body = plain(clusters.item_text(it)).replace(" | ", " / ")
        if len(body) > chars:
            body = body[:chars].rsplit(" ", 1)[0] + " […]"
        chunks.append(f"{head}\n{body}")
    return "\n\n".join(chunks)


def _checked(text: str, bank: CitationBank | None) -> tuple[str, dict[str, Any]]:
    """Texto com as citações conferidas e o registro (números citados, quantos saíram)."""
    if bank is None or not text:
        return text, {}
    out, weak = bank.support(text) if bank.check_support else (text, 0)  # o trecho sustenta a frase?
    out, cited, removed = bank.check(out)  # o número existe?
    bank.tally(removed, weak)
    return out, {"citations": cited, **({"citationsRemoved": removed} if removed else {}),
                 **({"citationsWeak": weak} if weak else {})}


def _semantic_items(sem, lex_sources, pats, m_total: int, label_by_index, rate_input: str = "",
                    term: str = "", warn=lambda _msg: None, min_relevance: float = SEMANTIC_MIN,
                    cand_factor: int = 2, pool_max: int = 0) -> dict[str, Any]:
    """Os trechos semânticos aprovados pela nota da IA: `items` (os `m_total` exibidos), `more` (a reserva do
    «Mostrar mais») e `pool` (todos os aprovados, até `pool_max` candidatos, que concorrem à base canônica)."""
    lex_norms = [norm(it["text"]) for s in lex_sources for it in s["items"]]
    lex_keys = {(s["indexId"], it["row"]) for s in lex_sources for it in s["items"]}
    candidates = [m for g in sem.get("groups") or [] for m in (g.get("matches") or g.get("results") or [])]
    candidates.sort(key=lambda m: -float(m.get("score") or 0))
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    dropped = 0
    for m in candidates:
        text = str(m.get("text") or "").strip()
        nt = norm(text)
        if len(nt) < 60 or nt in seen:
            dropped += 1
            continue
        md = m.get("metadata") or {}
        idx = str(m.get("index_id") or "").lower()
        num = md.get("number")
        if contains_term(text, pats) or any(nt in ln for ln in lex_norms) or (
            num is not None and (idx, int(num) if str(num).isdigit() else -1) in lex_keys
        ):
            dropped += 1
            continue
        seen.add(nt)
        if len(out) >= max(m_total * cand_factor, pool_max):
            break
        out.append({
            "indexId": idx,
            "source": _pretty_label(label_by_index.get(idx, m.get("index_label") or idx.upper())),
            "row": int(num) if num is not None and str(num).isdigit() else None,
            "title": str(md.get("title") or ""),
            "text": text,
            "score": round(float(m.get("score") or 0), 4),
            "semanticScore": round(float(m.get("semantic_score") or 0), 4),
            "meta": _meta({"number": md.get("number"), "pagina": md.get("pagina") or md.get("page"),
                           "area": md.get("area"), "author": md.get("author"), "date": md.get("date"),
                           "argumento": md.get("argumento")}),
        })
    # Nota da IA (Decisions API), a mesma da busca léxica (1.4.195, ADR 0001): a pergunta EXPLAIN_Q, a escala
    # CONTRIB_LEVELS e o aspecto, para o trecho semântico concorrer à base canônica nas mesmas condições. Descarta o
    # que fica abaixo de `min_relevance` e reordena pela combinação nota × similaridade. Sem a API, fica a ordem por
    # similaridade.
    by_idx: dict[str, list[dict[str, Any]]] = {}
    for it in out:
        if it.get("row"):
            by_idx.setdefault(it["indexId"], []).append(it)
    for idx, grp in by_idx.items():
        clusters.enrich_items(idx, grp)
    discarded = 0
    notes = funnel.rate_and_tag(rate_input, EXPLAIN_Q.format(term=term), [clusters.item_text(it) for it in out]) if rate_input and out else None
    if notes is None and rate_input and out:
        warn("Busca semântica: filtro de relevância da IA indisponível — trechos por similaridade, sem descarte.")
    if notes:
        top_sim = max(it["score"] for it in out) or 1
        funnel.apply(out, notes)
        for it in out:
            it.setdefault("relevance", None)
        ranked = sorted(out, key=lambda it: -(0.7 * (it["relevance"] or 0) + 0.3 * it["score"] / top_sim))
        pool = ranked  # a base de entrada recebe todos os avaliados: o corte é o da canônica, não o da aba
        out = [it for it in ranked if (it["relevance"] or 0) >= min_relevance]
        discarded = len(ranked) - len(out)
    else:
        pool = out
    more = out[m_total:m_total * 3]
    out = out[:m_total]
    return {
        "items": out,
        "more": more,
        "pool": pool,
        "candidates": len(candidates),
        "excludedLexical": int(sem.get("lexicalFilteredCount") or 0) + dropped,
        "discardedByAI": discarded,
        "minScore": None,
    }

