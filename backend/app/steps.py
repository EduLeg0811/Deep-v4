"""Etapas auxiliares da pesquisa: consulta léxica, itens, definologia, dossiê, seções, tabelas, semântica e
resumo do LLM. Funções sem estado próprio; quem as encadeia é `research.ResearchRun`."""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from . import corpus_gate, mainserver as ms
from .citations import CitationBank
from .encyclopedia import EC, EC_LABELS, entry_key, is_definologia
from .config import DEFAULTS, effort_for, role_model
from .prompts_cards import JSON_CARDS, MODULES, module_task, module_user, task_text
from . import clusters, funnel, radicais
from .textutil import is_boolean, norm, query_matches, trim_list_paragraph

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


def with_rag(sem: dict[str, Any], items: dict[str, Any]) -> dict[str, Any]:
    """Trechos semânticos + a consulta expandida pela IA (cópia: o grafo lê em paralelo). Sem o `pool` (os aprovados
    que vão à base canônica): o resultado guarda só a lista exibida e a reserva."""
    rc = sem.get("ragContext") or {}
    rag = {k: rc[k] for k in ("disambiguatedQuery", "relatedTerms") if rc.get(k) is not None}
    return {**{k: v for k, v in items.items() if k != "pool"}, "ragContext": rag}


def semantic_as_sources(sem_result: dict[str, Any]) -> list[dict[str, Any]]:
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


def pretty_label(label: str) -> str:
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


def lexical_item(row: dict[str, Any], rank: int, pats) -> dict[str, Any]:
    md = row.get("metadata") or {}
    full = str(row.get("text") or md.get("text") or "")
    text, trimmed = trim_list_paragraph(full, pats)
    n = int(row.get("row") or 0)
    role = str(md.get("paragraph_role") or "").strip()
    intro = str(md.get("list_intro_text") or "").strip()
    cont = str(md.get("continuity") or "").strip()
    dep = str(md.get("dependency") or "").strip()
    q = str(md.get("question") or "").strip()
    # Só destaca `question` separadamente quando o texto do trecho ainda não começa com a própria pergunta.
    q_extra = q if q and not text.lstrip().startswith(q[:80]) else ""
    return {
        "id": str(row.get("id") or f"{row.get('index_id') or row.get('sourceId') or ''}#{n}"),  # o semântico não tem id
        "rank": rank,
        "row": n,
        "title": str(row.get("title") or md.get("title") or ""),
        "text": text,
        "trimmed": trimmed,
        "score": round(float(row.get("score") or 0), 3),
        "link": md.get("link"),
        "meta": _meta({**md, "page": row.get("page") or md.get("page")}),
        **({"recordId": str(md["id"])} if md.get("id") else {}),
        **({"entryId": str(md["entry_id"])} if md.get("entry_id") else {}),
        **({"kind": str(md["kind"])} if md.get("kind") else {}),
        **({"continuity": cont} if cont else {}),
        **({"dependency": dep} if dep else {}),
        **({"paragraphRole": role} if role else {}),
        **({"leadText": intro} if intro and role != "list_intro" else {}),
        **({"question": q_extra} if q_extra else {}),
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
    except ms.SERVICE_ERRORS:  # sem tesauro, procura só o termo
        log.warning("Thesaurus indisponível para a definologia de %r", term, exc_info=True)
    return titles


def find_definologia(term: str, query: str, ec: str = EC) -> dict[str, Any] | None:
    """O verbete homônimo do termo (ou de uma expansão dele) na Enciclopédia (a Seleta): o bloco da Definologia dele."""
    for title in _definologia_titles(term):
        found = _find_definologia_title(title, query if title == term else title, ec)
        if found:
            return {**found, **({"matchedTitle": title} if title != term else {})}
    return None


def _find_definologia_title(term: str, query: str, ec: str = EC) -> dict[str, Any] | None:
    target = norm(term)
    for q in dict.fromkeys([term] + ([] if is_boolean(query) else [query])):
        try:
            data = corpus_gate.conteudo.occurrences(q, ec, 60, "bm25")
        except ms.SERVICE_ERRORS:
            log.warning("Verbete de %r: busca na Enciclopédia indisponível", q, exc_info=True)
            continue
        rows = data.get("results") or []
        same = [x for x in rows if norm(x.get("title") or "") == target]
        best = next((x for x in same if is_definologia(x)), None)
        best = best or (same[0] if same else None)
        if best:
            md = best.get("metadata") or {}
            text = str(best.get("text") or "")
            text = re.sub(r"^\*\*Definologia\*\*\s*\.?\s*|^\*\*Definologia\.\*\*\s*", "", text).strip()
            return {
                "fonte": EC_LABELS[ec],
                "indexId": ec,
                **({"entryId": str(md["entry_id"])} if md.get("entry_id") else {}),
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


def pair_verbetes(parts: list[str], ec: str = EC) -> list[dict[str, Any]]:
    """Verbetes da Enciclopédia cujo título reúne todos os conceitos, sob qualquer moldura («Ciclo Recéxis-Recin»,
    «Crescendo Centrípeto Recéxis-Recin»): a definição deles trata da relação por inteiro. Blocos da Seleta, um por
    verbete (`entry_id`), no máximo PAIR_MAX; vazio se a busca falhar.
    Duas buscas: os conceitos juntos (E) e o par hifenizado, em cada ordem, porque o índice lê «recéxis-recin» como
    uma palavra só (a busca E não o acha por «recin*»)."""
    from itertools import permutations

    from .compound import piece
    from .thesaurus.text import is_stopword

    stems = [radicais.corte(norm(w), 5) for p in parts for w in re.findall(r"[^\W\d_]+", p)
             if len(w) > 2 and not is_stopword(norm(w))]
    if len(parts) < 2 or not stems:
        return []
    rows: list[dict[str, Any]] = []
    try:
        rows += corpus_gate.conteudo.boolean_search(" & ".join(piece(p, prefix=True) for p in parts), ec, 200).get("results") or []
        for seq in permutations(parts) if len(parts) <= 3 else [parts]:
            rows += corpus_gate.conteudo.occurrences("-".join(seq), ec, 20, "bm25").get("results") or []
    except ms.SERVICE_ERRORS:
        log.warning("Verbetes do par %s indisponíveis", parts, exc_info=True)
    by_entry: dict[str, dict[str, Any]] = {}
    for row in rows:
        title = str(row.get("title") or (row.get("metadata") or {}).get("title") or "")
        words = re.findall(r"[a-z0-9]+", norm(title))
        if not all(any(w.startswith(s) for w in words) for s in stems):
            continue
        key = norm(entry_key(row))
        if key not in by_entry or (is_definologia(row) and not is_definologia(by_entry[key])):
            by_entry[key] = row
    return list(by_entry.values())[:PAIR_MAX]


def multi_query(parts: list[str], st: dict[str, Any], mode: str) -> tuple[str, list[str]]:
    """Consulta léxica de uma pergunta com vários conceitos: cada conceito entra como o seu próprio termo
    (o «e» da frase não faz parte de nenhum). `each`: qualquer um deles (OU); `relation`: todos no mesmo parágrafo (E)."""
    pieces, forms = [], []
    for p in parts:
        q, f = lexical_query(p, p, st)
        forms += f
        pieces.append(f"({q})" if is_boolean(q) else (f'"{q}"' if " " in q else q))
    return (" & " if mode == "relation" else " | ").join(pieces), forms


def cache_mode(st: dict[str, Any]) -> str:
    """Respostas do LLM guardadas: com o cache desligado nos Ajustes, a pesquisa pede tudo de novo
    (e renova o que está guardado)."""
    return "use" if st.get("llmCache", DEFAULTS["llmCache"]) else "refresh"


NO_EVIDENCE_NOTE = ("Sem evidência no corpus para esta seção: ela não foi redigida "
                    "para não inventar.")


# Cards que exigem mais raciocínio: usam o modelo de raciocínio dos Ajustes (os demais, o modelo principal). A
# Desambiguação saiu na 1.4.215 (auditoria dos prompts, achado 4): é nota de palavras, como os demais cards de seção
REASONING_CARDS = ("relacao", "tabelas", "foco")


def card_model(card: str, st: dict[str, Any]) -> tuple[str, str]:
    """(modelo, esforço) de um card."""
    if card.startswith("analogias_"):  # os quatro blocos das analogias, cada um na sua chamada
        card = "analogias"
    if card == "especialidades":  # Relações Interdisciplinares têm modelo/esforço próprios (o papel «interdisciplinar», com web_search)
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


def module_payload(key: str, term: str, st: dict[str, Any], llm_trace: list[dict[str, Any]], *, canon: str = "",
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
                         cache=cache_mode(st), **({"response_schema": jc["schema"]} if jc else {}))
        meta: dict[str, Any] = {}
        if jc:  # saída estruturada: o código monta o Markdown no formato do card
            data = json.loads(content)
            content = jc["render"](data)
            meta = jc["meta"](data) if "meta" in jc else {}
        elif key in ("sinonimia", "sinonimologia"):
            content = _capitalize_items(content)
        content, cites = checked_citations(content, bank if concept else None)
        return {"label": spec["label"], "content": content, "error": None, "ms": round((time.perf_counter() - t0) * 1000),
                **({"focus": focus} if concept and focus else {}), **cites, **meta,
                # ADR 0004, fase 4a: o JSON vira bloco (bloco.capture o tira do payload antes da tela)
                **({"_json": data} if jc and key in BLOCO_CARDS and isinstance(data, dict) else {})}
    except Exception as exc:
        log.exception("Card %s falhou", spec["label"])
        return {"label": spec["label"], "content": "", "error": str(exc)[:300], "ms": round((time.perf_counter() - t0) * 1000)}


# os cards cujo JSON vira bloco (bloco._from_card): as Relações Interdisciplinares (ao bloco Campos)
BLOCO_CARDS = frozenset({"especialidades"})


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
    except ms.SERVICE_ERRORS:  # sem o tesauro, vale só a especialidade do verbete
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
    except ms.SERVICE_ERRORS:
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


def checked_citations(text: str, bank: CitationBank | None) -> tuple[str, dict[str, Any]]:
    """Texto com as citações conferidas e o registro (números citados, quantos saíram)."""
    if bank is None or not text:
        return text, {}
    out, weak = bank.support(text) if bank.check_support else (text, 0)  # o trecho sustenta a frase?
    out, cited, removed = bank.check(out)  # o número existe?
    bank.tally(removed, weak)
    return out, {"citations": cited, **({"citationsRemoved": removed} if removed else {}),
                 **({"citationsWeak": weak} if weak else {})}


UNIT_LAYERS = ("L0", "L1", "L2")
UNIT_CONTEXT = ("definition", "intro", "group", "question", "answer")


def unit_fields(m: dict[str, Any]) -> dict[str, Any]:
    """O que o índice semântico diz da unidade achada, quando diz: a camada (`unitLayer`: L0 é parte de um parágrafo,
    L1 o parágrafo ou item inteiro, L2 parágrafos consecutivos), a posição de cada parágrafo dela no texto
    (`unitSpans`: o nº do parágrafo e o recorte em code points, na ordem do texto) e o que a situa (`unitContext`:
    a Definologia, o enunciado e o grupo da lista, a pergunta ou a resposta). As chaves têm nome próprio: `layer`, nos
    itens, é a camada do léxico."""
    out: dict[str, Any] = {}
    if m.get("layer") in UNIT_LAYERS:
        out["unitLayer"] = m["layer"]
    spans = [{"row": int(c["row"]), "start": int(c.get("start") or 0), "end": int(c.get("end") or 0)}
             for c in m.get("citations") or [] if isinstance(c, dict) and isinstance(c.get("row"), int)]
    if spans:
        out["unitSpans"] = spans
    raw = m.get("context") if isinstance(m.get("context"), dict) else {}
    context = {k: {**({"row": int(v["row"])} if isinstance(v.get("row"), int) else {}), "text": str(v["text"])}
               for k in UNIT_CONTEXT if isinstance(v := raw.get(k), dict) and str(v.get("text") or "").strip()}
    if context:
        out["unitContext"] = context
    return out


def semantic_row(m: dict[str, Any]) -> int | None:
    """O número do parágrafo na obra, o da busca léxica: `lexical_row`; sem ele, o `number` dos metadados (no índice
    R3 o `number` é a numeração da própria obra, o § do livro ou o nº do verbete, e não serve de posição)."""
    if isinstance(m.get("lexical_row"), int):
        return int(m["lexical_row"])
    num = (m.get("metadata") or {}).get("number")
    return int(num) if num is not None and str(num).isdigit() else None


def semantic_items(sem, lex_sources, literal: str, m_total: int, label_by_index, rate_input: str = "",
                    term: str = "", warn=lambda _msg: None, min_relevance: float = SEMANTIC_MIN,
                    cand_factor: int = 2, pool_max: int = 0) -> dict[str, Any]:
    """Os trechos semânticos aprovados pela nota da IA: `items` (os `m_total` exibidos), `more` (a reserva do
    «Mostrar mais») e `pool` (todos os aprovados, até `pool_max` candidatos, que concorrem à base canônica).
    Saem os trechos que a léxica trouxe (`lex_sources`) e os que satisfazem a consulta `literal` inteira (vazia: nenhum)."""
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
        row = semantic_row(m)
        if (literal and query_matches(text, literal)) or any(nt in ln for ln in lex_norms) or (
            row is not None and (idx, row) in lex_keys
        ):
            dropped += 1
            continue
        seen.add(nt)
        if len(out) >= max(m_total * cand_factor, pool_max):
            break
        record_id = next((c["recordKey"] for c in m.get("citations") or []
                          if isinstance(c, dict) and c.get("row") == row and isinstance(c.get("recordKey"), str)),
                         None) if idx == "ec-all" else None
        out.append({
            "indexId": idx,
            "source": pretty_label(label_by_index.get(idx, m.get("index_label") or idx.upper())),
            "row": row,
            "title": str(md.get("title") or ""),
            "text": text,
            "score": round(float(m.get("score") or 0), 4),
            "semanticScore": round(float(m.get("semantic_score") or 0), 4),
            "meta": _meta({"number": md.get("number"), "pagina": md.get("pagina") or md.get("page"),
                           "area": md.get("area"), "author": md.get("author"), "date": md.get("date"),
                           "argumento": md.get("argumento")}),
            **({"recordId": record_id} if record_id else {}),
            **unit_fields(m),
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
    notes = (funnel.rate_and_tag(rate_input, EXPLAIN_Q.format(term=term),
                                 [clusters.item_text(it) for it in out], aspects=False) if rate_input and out else None)
    if rate_input and out:
        funnel.apply(out, notes)
    if rate_input and out and (notes is None or any(a.get("ratingStatus") == "indisponivel" for a in notes)):
        warn("Busca semântica: filtro de relevância da IA indisponível — trechos por similaridade, sem descarte.")
    if notes and any(it.get("relevance") is not None for it in out):
        top_sim = max(it["score"] for it in out) or 1
        for it in out:
            it.setdefault("relevance", None)
        ranked = sorted(out, key=lambda it: -(0.7 * (it["relevance"] or 0) + 0.3 * it["score"] / top_sim))
        pool = ranked  # a base de entrada recebe todos os avaliados: o corte é o da canônica, não o da aba
        out = [it for it in ranked if (it["relevance"] or 0) >= min_relevance]
        discarded = len(ranked) - len(out)
    else:
        pool = out = [it for it in out if it.get("ratingStatus") != "recusado"]
    more = out[m_total:m_total * 3]
    out = out[:m_total]
    return {
        "items": out,
        "more": more,
        "pool": pool,
        "candidates": len(candidates),
        "excludedLexical": int(sem.get("lexicalFilteredCount") or 0) + dropped,
        "discardedByAI": discarded,
    }

