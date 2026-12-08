"""Termos associados: levantamento estatístico no corpus + seleção e descrição pelo LLM.

Método (tudo sobre os parágrafos que contêm o termo literal):

1. Candidatos, contados por parágrafo (frequência documental):
   - *família* — palavras que contêm o radical do termo (proéxis → maxiproéxis, miniproéxis…);
   - *locução* — termo/derivado seguido de palavra plena (proéxis → "proéxis grupal");
   - *ênfase* — trechos em negrito/itálico (no corpus, o autor destaca assim os conceitos-chave),
     exceto o rótulo inicial do parágrafo (Definologia., Taxologia. …) e fragmentos intrapalavra.
2. Flexões agrupadas (proexológico/proexológica/proexológicas → uma entrada).
3. Associação = coocorrências × √(coocorrências ÷ ocorrências do candidato no corpus inteiro):
   favorece termos frequentes junto ao termo pesquisado *e* específicos dele (penaliza genéricos).
4. Sobre a base canônica da pesquisa (1.4.197, ADR 0001); o total de cada candidato, nas obras selecionadas. Com
   poucos candidatos, o resultado avisa (`few`).
5. O LLM escolhe até 20 dentre os candidatos (nunca fora deles) e escreve uma descrição breve;
   os demais candidatos bem pontuados vão, sem descrição, para o "Mostrar mais" (`more`).
"""
from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter, defaultdict
from typing import Any

from . import mainserver as ms
from .textutil import inline_runs, norm, plain

log = logging.getLogger("deepresearch.associations")

MIN_DF = 2
MIN_GOOD = 12        # abaixo disso, o resultado avisa que há poucos candidatos
TOP_FOR_TOTALS = 90   # candidatos cujo total no corpus é consultado
TOP_FOR_LLM = 50
PICK = 20             # descritos pelo LLM
MORE_MAX = 40         # reserva do "Mostrar mais", sem descrição

STOP = set("""
a à ao aos as às até com como contra da das de dela dele deles do dos e é ela elas ele eles em entre era
essa esse esta este eu foi for há isso isto já la lhe mais mas me mesmo muito na nas não nem no nos nós num numa
o os ou para pela pelas pelo pelos por quais qual quando que quem se sem ser seu seus si sob sobre sua suas também
te tem ter todo toda todos todas tu um uma umas uns vez você vocês ainda além apenas assim cada depois desde
durante onde outra outro outros outras pois porque pode podem quanto seja sendo são ser será sido sempre só tal tanto
tão tendo toda tudo vai vem via deste desta destes destas neste nesta nestes nestas daquele daquela isso aquilo
""".split())

WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ-]+")
SENT = re.compile(r"(?<=[.!?…])\s+")
# Locução = termo + adjetivo (proéxis grupal, maxiproéxis avançada…): sufixos adjetivais comuns,
# sobre o texto sem acentos. Evita "proexista deve", "reproéxis altera", "proexista cujo".
_ADJ = re.compile(
    r"(al|ais|ar|ares|ico|ica|icos|icas|ivo|iva|ivos|ivas|ario|aria|arios|arias|ado|ada|ados|adas|ido|ida|idos|idas"
    r"|ista|istas|oso|osa|osos|osas|vel|veis|ente|entes|ante|antes|ior|iores|imo|ima|unto|unta|ual|uais|eo|ea|ino|ina)$"
)
_NOT_ADJ = set("""cada nada vida ainda toda todas sobre entre durante antes depois mesmo mesma
quando enquanto contra ante perante desde jamais demais apenas idade verdade""".split())
_CLAUSE = re.compile(r"[.,;:!?…()\[\]\"“”«»—–|/]+")


def inflection_key(folded: str) -> str:
    """Chave de agrupamento de flexões (gênero/número), palavra a palavra."""
    def one(w: str) -> str:
        w = re.sub(r"ais$", "al", w)
        w = re.sub(r"eis$", "el", w)
        w = re.sub(r"(oes|aes)$", "ao", w)
        # inclui "e" final: holopensene/holopensenes → holopensen
        return re.sub(r"(as|os|es|a|o|e|s)$", "", w) or w

    return " ".join(one(w) for w in folded.split())


def _stem(folded_term: str) -> str | None:
    if " " in folded_term or len(folded_term) < 5:
        return None
    return folded_term[: max(4, len(folded_term) - 2)]


def sentence_snippet(paragraph: str, folded_cand: str) -> str:
    for sent in SENT.split(plain(paragraph).replace(" | ", ". ")):
        if folded_cand in norm(sent):
            s = sent.strip()
            return s if len(s) <= 240 else s[:237].rsplit(" ", 1)[0] + "…"
    return ""


def mine(paragraphs: list[str], term: str, refs: list[Any] | None = None,
          snippet_refs: dict[str, Any] | None = None,
          hit_refs: dict[str, list] | None = None) -> tuple[Counter, dict, dict, dict]:
    """`refs` (paralela a `paragraphs`) e `snippet_refs` (saída) registram de que parágrafo veio cada trecho;
    `hit_refs` (saída), todos os parágrafos em que cada candidato aparece."""
    fterm = norm(term)
    tkey = inflection_key(fterm)
    stem = _stem(fterm)
    df: Counter = Counter()
    forms: dict[str, Counter] = defaultdict(Counter)
    kinds: dict[str, set] = defaultdict(set)
    snippets: dict[str, str] = {}

    def add(found: dict, display: str, kind: str) -> None:
        f = norm(display)
        if not f or len(f) < 4 or len(f) > 48:
            return
        k = inflection_key(f)
        if k == tkey or all(w in STOP for w in f.split()):
            return
        found.setdefault(k, (display, f))
        kinds[k].add(kind)

    for pidx, para in enumerate(paragraphs):
        found: dict[str, tuple[str, str]] = {}
        text = para.replace(" | ", ". ")
        folded_para = f" {norm(text)} "

        # família morfológica e locuções (locução nunca atravessa pontuação)
        for clause in _CLAUSE.split(plain(text)):
            words = WORD.findall(clause)
            fwords = [norm(w) for w in words]
            for i, fw in enumerate(fwords):
                is_term = fw == fterm or inflection_key(fw) == tkey
                in_family = bool(stem and stem in fw)
                if in_family and not is_term:
                    add(found, words[i].lower(), "família")
                if (is_term or in_family) and i + 1 < len(words):
                    nxt = fwords[i + 1]
                    if (nxt not in STOP and len(nxt) >= 4 and not (stem and stem in nxt)
                            and _ADJ.search(nxt) and nxt not in _NOT_ADJ):
                        add(found, f"{words[i].lower()} {words[i + 1].lower()}", "locução")

        # destaques do autor (negrito/itálico), sem o rótulo inicial e sem fragmentos intrapalavra
        runs = inline_runs(para)
        lead_skipped = False
        for idx, (chunk, bold, italic) in enumerate(runs):
            if not (bold or italic):
                if chunk.strip():
                    lead_skipped = True
                continue
            if not lead_skipped and idx == 0 and para.lstrip().startswith("*"):
                lead_skipped = True
                continue
            span = re.sub(r"^\d+[.)]?\s*", "", chunk.strip()).strip(" .,:;!?()[]\"“”'-–—|")  # 1.4.226: «X. |»
            fs = norm(span)
            if not fs or not (1 <= len(fs.split()) <= 4):
                continue
            if f" {fs} " not in folded_para:  # fragmento dentro de palavra (ex.: traf*a*r)
                continue
            add(found, span, "ênfase")

        for k, (display, f) in found.items():
            df[k] += 1
            if hit_refs is not None and refs is not None:
                hit_refs.setdefault(k, []).append(refs[pidx])
            forms[k][display] += 1
            if k not in snippets:
                sn = sentence_snippet(para, f)
                if sn:
                    snippets[k] = sn
                    if snippet_refs is not None and refs is not None:
                        snippet_refs[k] = refs[pidx]
    return df, forms, kinds, snippets


# Totais no corpus inteiro. O MainServer atende essas consultas em fila (~35 ms cada, sem ganho com
# paralelismo), e Termos Associados, anel 1 e anel 2 pedem muitos totais repetidos: o cache vale para
# todo o processo (o corpus não muda com o backend no ar). Falhas não entram no cache.
def form_corpus_total(form: str, sources: tuple[str, ...] = ()) -> int:
    """Parágrafos com `form` nas obras `sources`: as contagens da base de entrada (contagens.py; 1.4.198 sem a sessão
    privada do cliente, A20)."""
    from . import contagens

    return contagens.form_total(form, sources)


def score_candidate(key: str, term: str, cooccurrences: int, corpus_total: int, kinds, snippet: str = "") -> dict[str, Any]:
    """Pontuação de um candidato associado (Termos Associados e grafo usam a mesma):
    coocorrências × √(coocorrências ÷ total no corpus) × bônus do tipo — favorece termos frequentes
    junto do termo pesquisado *e* específicos dele."""
    total = max(corpus_total or 0, cooccurrences)
    bonus = 1.5 if "família" in kinds else 1.3 if "locução" in kinds else 1.0
    return {
        "key": key,
        "term": term,
        "cooccurrences": cooccurrences,
        "corpusTotal": total,
        "kinds": sorted(kinds),
        "score": round(cooccurrences * math.sqrt(cooccurrences / total) * bonus, 3),
        "snippet": snippet or "",
    }


def rank_candidates(term: str, selected: list[str], all_ids: list[str],
                    found: list[tuple[str, str]] | None = None) -> dict[str, Any]:
    """`found`: a base canônica da pesquisa, ([T#], texto): o levantamento lê esses trechos (1.4.197; sem eles, nada:
    não há busca própria no corpus, ADR 0001); cada candidato traz `hits`, os trechos em que aparece. O total de cada
    candidato (a medida do genérico) é contado nas obras selecionadas (contagens.py)."""
    hit_refs: dict[str, list] = {}
    paras = [t for _k, t in found or []]
    df, forms, kinds, snippets = (mine(paras, term, [k for k, _t in found], hit_refs=hit_refs) if found
                                  else ({}, {}, {}, {}))
    pool = [(k, c) for k, c in df.items() if c >= MIN_DF]
    pool.sort(key=lambda x: -x[1])
    pool = pool[:TOP_FOR_TOTALS]
    displays = {k: forms[k].most_common(1)[0][0] for k, _ in pool}
    scope_ids = () if not selected or set(selected) >= set(all_ids) else tuple(sorted(selected))
    totals = dict(zip([k for k, _ in pool], ms.map_io(lambda f: form_corpus_total(f, scope_ids), [displays[k] for k, _ in pool])))

    ranked = [score_candidate(k, displays[k], c, totals.get(k) or 0, kinds[k], snippets.get(k, "")) for k, c in pool]
    if hit_refs:
        for c in ranked:
            c["hits"] = hit_refs.get(c["key"], [])
    ranked.sort(key=lambda x: -x["score"])
    return {"scope": "base canônica da pesquisa", "paragraphs": len(paras), "candidates": ranked, "hitRefs": hit_refs,
            "few": len(pool) < MIN_GOOD}


def _balanced(ranked: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    """Intercala os melhores de cada tipo (família, ênfase, locução) para nenhum dominar a lista."""
    buckets: dict[str, list[dict[str, Any]]] = {"família": [], "ênfase": [], "locução": []}
    for c in ranked:
        kind = "família" if "família" in c["kinds"] else "ênfase" if "ênfase" in c["kinds"] else "locução"
        buckets[kind].append(c)
    out: list[dict[str, Any]] = []
    while len(out) < n and any(buckets.values()):
        for kind in ("família", "ênfase", "locução"):
            if buckets[kind] and len(out) < n:
                out.append(buckets[kind].pop(0))
    return sorted(out, key=lambda c: -c["score"])


SYSTEM = """Você é terminólogo especialista na Conscienciologia e na obra de Waldo Vieira.
Recebe o TERMO pesquisado e uma lista de CANDIDATOS levantados estatisticamente nos trechos do corpus sobre o termo
(coocorrências = nº de trechos com o candidato; total = ocorrências do candidato no corpus inteiro; tipo = família morfológica,
locução ou destaque do autor; contexto = trecho real do corpus).

Tarefa: escolher ATÉ 20 termos mais frequente e caracteristicamente associados ao termo pesquisado e descrever cada um.

Critérios:
- Escolha SOMENTE dentre os candidatos (pode ajustar maiúsculas/acentos para a grafia canônica do neologismo).
- Prefira conceitos técnicos e específicos (derivados, variantes, subtipos, locuções consagradas, conceitos correlatos)
  a palavras genéricas, rótulos editoriais ou nomes próprios sem relevância conceitual.
- Não repita flexões do mesmo termo nem o próprio termo pesquisado.
- Ordene do mais ao menos associado, considerando coocorrências e especificidade.
- Descrição: 1 frase objetiva (máx. 25 palavras), no sentido técnico do corpus, explicitando a relação com o termo pesquisado
  quando pertinente. Não invente; apoie-se nos trechos de contexto dados e não diga mais do que eles dizem.
- Associado não é sinônimo: o candidato é OUTRO conceito que anda com o termo. Não o descreva como outro nome, denominação
  ou forma técnica do termo. «A, ou seja, B», «A é B», «A ou B» e «em A, ou mais tecnicamente, em B» entre o termo e um
  veículo, uma faculdade ou um atributo são analogia, continência ou o lugar em que algo ocorre, não sinonímia; diga a
  relação que o trecho mostra (contém, abriga, é o veículo de, ocorre em…).
- Descreva o conceito diretamente, sem narrar a fonte: nada de «segundo o trecho», «conforme o trecho», «o trecho
  apresenta», «o corpus ressalta»."""

# 1.4.228: a descrição que iguala o associado ao termo («mais apropriadamente denominado paracérebro», «outro nome»)
# ou que narra a fonte («segundo o trecho»), conferida no código depois da IA
_FLAW = re.compile(
    r"\b(?:denomina\w*|outro nome|outra designa\w*|nome (?:mais )?tecnico|mais (?:apropriadamente|tecnicamente|precisamente|propriamente)|"
    r"tambem chamad\w*|sinonim\w*|(?:segundo|conforme|de acordo com) o (?:trecho|corpus|contexto)|"
    r"o (?:trecho|corpus|contexto) (?:apresenta|ressalta|diz|mostra|descreve|indica)\w*)\b")
RETRY_NOTE = ("\n\nREESCREVA as descrições destes candidatos: o candidato é OUTRO conceito, não outro nome do termo "
              "(nada de «denominação», «denominado», «outro nome», «mais apropriadamente»), e a descrição fala do "
              "conceito sem narrar a fonte («segundo o trecho», «o trecho apresenta»).")


SENSE_MAX = 1500  # caracteres do sentido no pedido (as definições de referência)


def sense_block(term: str, sense: str) -> str:
    """1.4.230: o sentido do termo (o verbete, ou os parágrafos que o definem e o glossário), a mesma lente que os
    blocos e a Sinonimologia recebem: com a definição à vista, «o mentalsoma, ou mais apropriadamente, o paracérebro»
    não vira outro nome do termo. Não é base: não se cita."""
    s = " ".join((sense or "").split())
    if not s:
        return ""
    s = s if len(s) <= SENSE_MAX else s[:SENSE_MAX].rsplit(" ", 1)[0] + " […]"
    return (f"SENTIDO DE «{term}» (a definição de referência, do corpus: serve para distinguir o termo dos outros "
            f"conceitos; não se cita):\n{s}\n\n")


def flawed(description: str) -> bool:
    """A descrição faz do associado um nome do termo, ou narra a fonte (1.4.228)."""
    return bool(_FLAW.search(norm(description)))


def flawed_items_decisions(term: str, picked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """D5: Audita em lote via Decisions API se alguma descrição gerada iguala o termo associado a outro nome do
    termo pesquisado ou narra a fonte («segundo o trecho»); defeitos explícitos de `flawed()` já são reprovados
    diretamente e os demais passam pela Decisions API."""
    if not picked:
        return []
    bad: list[dict[str, Any]] = []
    check: list[tuple[int, dict[str, Any]]] = []
    for i, it in enumerate(picked):
        if flawed(str(it.get("descricao") or "")):
            bad.append(it)
        else:
            check.append((i, it))
    if not check:
        return bad
    questions = [
        {
            "type": "predicate",
            "name": f"f{i}",
            "instructions": (
                f"Na descrição do termo associado «{it.get('termo')}» para a pesquisa sobre «{term}»: "
                f"«{it.get('descricao')}» — essa frase comete o erro de (a) apresentar «{it.get('termo')}» como "
                f"sinônimo/outro nome ou denominação mais técnica de «{term}», ou (b) narrar a fonte («segundo o trecho», "
                f"«o corpus apresenta») em vez de descrever diretamente a relação conceitual?"
            ),
        }
        for i, it in check
    ]
    try:
        answers = ms.decide(f"Auditoria das descrições de Termos Associados de «{term}».", questions,
                            timeout=ms.DECISIONS_FAST)
    except Exception:  # noqa: BLE001
        return bad
    by_name = {a.get("name"): a for a in answers if isinstance(a, dict)}
    for i, it in check:
        prob = (by_name.get(f"f{i}") or {}).get("probability")
        if isinstance(prob, (int, float)) and prob >= 0.7:
            bad.append(it)
    return bad


SCHEMA = {
    "type": "object",
    "properties": {
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "termo": {"type": "string"},
                    "descricao": {"type": "string"},
                },
                "required": ["termo", "descricao"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["itens"],
    "additionalProperties": False,
}


def associated_terms(term: str, selected: list[str], all_ids: list[str], *, model: str, effort: str,
                     trace: list[dict[str, Any]] | None = None, warn=lambda _msg: None,
                     cache: str = "use",
                     found: list[tuple[str, str]] | None = None, exclude: set[str] | None = None,
                     extra: str = "", sense: str = "") -> dict[str, Any]:
    """`exclude` (1.4.155): formas que outros cards já mostram (os derivados, as locuções e as formas da Neologia),
    sem acento; saem dos candidatos antes da IA, que escolhe e descreve só os termos novos."""
    ranked = rank_candidates(term, selected, all_ids, found)
    if exclude:
        ranked["candidates"] = [c for c in ranked["candidates"] if norm(c["term"]) not in exclude]
    refs: dict[str, list] = ranked.get("hitRefs") or {}  # com os encontrados: chave do candidato → trechos
    scope = {"scope": ranked["scope"], "few": ranked.get("few", False)}
    # sinônimos estritos (Decisions API): variantes do mesmo conceito não ocupam duas posições,
    # e sinônimos do próprio termo pesquisado saem da lista (não são "associados", são o mesmo).
    # Em paralelo, a mesma API remove o ruído (palavras comuns ou genéricas demais).
    from .rerank import TERM_MIN, parallel, relevant_terms
    from .synonyms import find_synonyms  # import tardio: synonyms importa este módulo

    pool = ranked["candidates"][:70]
    syn, rel = parallel(
        (lambda: find_synonyms([term] + [c["term"] for c in pool], root=term,
                               weight={c["term"]: c["corpusTotal"] for c in pool}),),
        (lambda: relevant_terms(term, pool, sense=sense),),  # 1.4.230: o filtro de ruído com o sentido
    )
    canon, alias_map = syn["canonical"], syn["aliases"]
    if syn.get("failed"):
        warn("Termos Associados: verificação de sinônimos indisponível — variantes do mesmo conceito podem aparecer separadas.")
    if rel is None:
        warn("Termos Associados: filtro de ruído indisponível — a lista pode incluir palavras genéricas.")
    root_synonyms = alias_map.get(term, [])
    noise = {t for t, p in (rel or {}).items() if p < TERM_MIN and not alias_map.get(t)}
    if noise:
        log.info("Termos Associados — ruído removido: %s", ", ".join(sorted(noise)))
    ranked["candidates"] = [c for c in ranked["candidates"]
                            if canon.get(c["term"], c["term"]) == c["term"] and c["term"] not in noise]
    cands = _balanced(ranked["candidates"], TOP_FOR_LLM)
    if not cands:
        return {"content": "", "items": [], "candidates": [], "paragraphs": ranked["paragraphs"], **scope}
    lines = [
        f"- {c['term']} (coocorrências: {c['cooccurrences']}; total: {c['corpusTotal']}; tipo: {', '.join(c['kinds'])})"
        + (f" — contexto: «{c['snippet']}»" if c["snippet"] else "")
        for c in cands
    ]
    head = f"TERMO PESQUISADO: {term}\n\n" + sense_block(term, sense) + "CANDIDATOS:\n"
    user = head + "\n".join(lines) + extra  # extra: a instrução da revisão
    # sem o vector store: cada candidato já vem com o trecho do corpus em que aparece (nada de fonte não conferida)
    raw = ms.llm(SYSTEM, user, model=model, effort=effort, verbosity="low", response_schema=SCHEMA,
                 trace=trace, cache=cache)
    picked = json.loads(raw).get("itens") or []
    # 1.4.228 / D5: a descrição que faz de um o nome do outro, ou que narra a fonte (Decisions API + fallback regex),
    # volta uma vez à IA; se insistir, o item sai da lista descrita (fica no «Mostrar mais», sem descrição)
    if bad := flawed_items_decisions(term, picked[:PICK]):
        names = {norm(str(it.get("termo") or "")) for it in bad}
        again = [ln for c, ln in zip(cands, lines) if norm(c["term"]) in names]
        try:
            raw2 = ms.llm(SYSTEM, head + "\n".join(again or lines) + RETRY_NOTE,
                          model=model, effort=effort, verbosity="low", response_schema=SCHEMA, trace=trace, cache=cache)
            fixed = {norm(str(x.get("termo") or "")): x for x in json.loads(raw2).get("itens") or []}
        except Exception:  # noqa: BLE001
            log.warning("Termos Associados: a nova descrição falhou; os itens com defeito saem", exc_info=True)
            fixed = {}
        out = []
        for it in picked[:PICK]:
            k = norm(str(it.get("termo") or ""))
            if k not in names:
                out.append(it)
            elif (x := fixed.get(k)) and not flawed(str(x.get("descricao") or "")):
                out.append({"termo": it.get("termo"), "descricao": x.get("descricao")})
            else:
                log.info("Termos Associados de %r: fora (descrição com defeito) %s", term, it.get("termo"))
        picked = out

    by_key = {c["key"]: c for c in ranked["candidates"]}
    items = []
    for it in picked[:PICK]:
        name = str(it.get("termo") or "").strip()
        if not name:
            continue
        cand = by_key.get(inflection_key(norm(name))) or next(
            (c for c in cands if norm(c["term"]) in norm(name) or norm(name) in norm(c["term"])), None
        )
        if not cand:
            continue
        aliases = alias_map.get(cand["term"], [])
        hits: list = []
        for k in [cand["key"]] + [inflection_key(norm(a)) for a in aliases]:
            hits += [h for h in refs.get(k, []) if h not in hits]
        items.append({
            "term": cand["term"],
            **({"hits": hits} if refs else {}),
            "aliases": aliases,
            "description": str(it.get("descricao") or "").strip(),
            "cooccurrences": cand["cooccurrences"],
            "corpusTotal": cand["corpusTotal"],
        })
    content = "\n".join(
        f"**{i:02d}.** **{it['term']}**"
        + (f" (também: {', '.join(it['aliases'])})" if it["aliases"] else "")
        + f" — {it['description']}"
        + (f" *({it['cooccurrences']} coocorrências)*" if it["cooccurrences"] and not refs else "")
        for i, it in enumerate(items, start=1)
    )
    # reserva: os candidatos seguintes, na ordem da nota, sem os já escolhidos (nem suas variantes)
    taken = {norm(it["term"]) for it in items}
    rest = [c for c in ranked["candidates"]
            if norm(c["term"]) not in taken and not any(norm(c["term"]) in t or t in norm(c["term"]) for t in taken)]
    more = "\n".join(
        f"**{i:02d}.** **{c['term']}**" + ("" if refs else f" *({c['cooccurrences']} coocorrências)*")
        for i, c in enumerate(rest[:MORE_MAX], start=len(items) + 1)
    )
    # o pill de cada item (o card e o .docx): os trechos dos encontrados com o termo associado ou um sinônimo dele
    hits_map = ({it["term"]: it["hits"] for it in items if it.get("hits")}
                | {c["term"]: c["hits"] for c in rest[:MORE_MAX] if c.get("hits")}) if refs else {}
    return {"content": content, "contentMore": more, "items": items, "rootSynonyms": root_synonyms,
            **({"hits": hits_map} if refs else {}),
            "paragraphs": ranked["paragraphs"], **scope,
            "candidates": [{k: c[k] for k in ("term", "cooccurrences", "corpusTotal", "score")} for c in cands]}
