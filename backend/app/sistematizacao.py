"""Aba Sistematização: o tema organizado nas seções técnicas da Conscienciologia (Definologia … Remissiologia).

Chamadas próprias, sem reaproveitar o texto dos outros cards:

1. Distribuição: a Decisions API pergunta, de cada trecho (base canônica e os avaliados que ficaram abaixo do corte
   ou fora do teto), a que seção ele MAIS serve. Cada trecho vai para uma seção só (os excertos não se repetem); a
   seção com poucos trechos pega emprestados os que também a servem bem.
2. Roteiro (LLM, o modelo e o esforço da Sistematização nos Ajustes): quais seções as fontes sustentam e o foco de
   cada uma neste tema.
3. Redação (LLM, uma chamada por seção, em paralelo): itens marcados pelo tipo (definição, descrição, orientação,
   interpretação), com as citações [T#] conferidas como nos outros cards.
4. Remissiologia: verbetes da Enciclopédia e pensatas do Léxico de Ortopensatas entre os encontrados da pesquisa;
   a LLM só escolhe os pertinentes e diz a ligação, sem inventar títulos.

Sem busca própria no corpus (1.4.179): sem o reforço semântico das seções magras nem a busca nos arquivos.
"""
from __future__ import annotations

import json
import logging
import time
from collections import Counter
from typing import Any

from . import clusters, funnel
from . import mainserver as ms
from .citations import CitationBank
from .config import role_model
from .encyclopedia import EC_INDEXES, ec_index, in_division
from .rerank import _excerpt
from .textutil import is_inflection, norm, plain

log = logging.getLogger("deepresearch.sistematizacao")


def _ai(st: dict[str, Any]) -> dict[str, str]:
    """Modelo e esforço de todas as chamadas da aba (Ajustes › Modelos e esforços › Sistematização)."""
    model, effort = role_model(st, "sistematizacao")
    return {"model": model, "effort": effort}

Entry = dict[str, Any]

# seção → (rótulo, o que ela reúne); a ordem é a da aba
SECTIONS: dict[str, tuple[str, str]] = {
    "definologia": ("Definologia", "natureza, conteúdo e finalidade: o que o conceito é, segundo as fontes"),
    "caracterologia": ("Caracterologia", "traços, propriedades e características distintivas"),
    "holossomatologia": ("Holossomatologia", "manifestação e repercussões nos veículos do holossoma (soma/físico, energossoma/energético/chacras, psicossoma/emocional, mentalsoma/intelectual)"),
    "taxologia": ("Taxologia", "tipos, variantes, modalidades e classificações"),
    "criteriologia": ("Criteriologia", "critérios, condições, abrangência e requisitos"),
    "paratecnologia": ("Paratecnologia", "técnicas, procedimentos, modos de elaborar, aplicar e organizar"),
    "cosmoeticologia": ("Cosmoeticologia", "dimensão cosmoética: qualificação, autocrítica, valores e limites"),
    "terapeuticologia": ("Terapeuticologia e Profilaxia", "superação de patologias, desvios ou assédios, profilaxia e autoterapia evolutiva"),
    "interassistenciologia": ("Interassistenciologia", "relação com a assistência, a tenepes, o grupocarma e o "
                                                       "ressarcimento"),
    "efeitologia": ("Efeitologia", "efeitos, resultados, consequências e benefícios"),
    "exemplologia": ("Exemplologia", "casos, exemplos e práticas descritos nas fontes"),
    "remissiologia": ("Remissiologia", "verbetes e pensatas correlatos"),
}
TRIAGED = [k for k in SECTIONS if k != "remissiologia"]  # a Remissiologia sai dos verbetes e pensatas encontrados
NONE = "nenhuma"

BELOW_MAX = 150  # avaliados fora da base (abaixo do corte ou do teto) que também concorrem
BELOW_FLOOR = funnel.MENTION_FLOOR  # abaixo desta nota o trecho só menciona o termo
NONE_P = 0.5  # «nenhuma» com esta probabilidade: o trecho fica fora
SECTION_MIN = 3  # abaixo disso a seção pega emprestados trechos que também a servem
BORROW_P = 0.25  # probabilidade mínima de um trecho emprestado
SECTION_MAX = 18  # trechos por seção (os fixos à parte)
SECTION_ITEMS = 8  # itens por seção (teto)
SECTION_ITEMS_BY = {"definologia": 5}  # a Definologia só define e delimita (o resto é das outras seções)
INTERPRETATION_MAX = 2  # itens de inferência da IA por seção
OUTLINE_SNIPPETS = 4  # trechos de amostra por seção no roteiro
REMISS_CANDIDATES = 60
KINDS = ("definicao", "descricao", "orientacao", "interpretacao")
TECH_MAX = 6  # técnicas nomeadas com o termo que a Paratecnologia cobre por obrigação
TECH_ENTRIES = 5  # trechos de cada técnica nomeada (e os vizinhos que a descrevem) levados à Paratecnologia

OUTLINE_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["secoes"],
    "properties": {"secoes": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["chave", "foco"],
        "properties": {"chave": {"type": "string", "enum": list(SECTIONS)}, "foco": {"type": "string"}}}}},
}
SECTION_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["itens"],
    "properties": {"itens": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["tipo", "sintese", "texto"],
        "properties": {"tipo": {"type": "string", "enum": list(KINDS)}, "sintese": {"type": "string"},
                       "texto": {"type": "string"}}}}},
}
REMISS_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["verbetes", "pensatas"],
    "properties": {k: {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["titulo", "ligacao"],
        "properties": {"titulo": {"type": "string"}, "ligacao": {"type": "string"}}}} for k in ("verbetes", "pensatas")},
}

SYSTEM = """Você é pesquisador sênior do corpus da Conscienciologia, considerando todos os seus autores, e redige a \
SISTEMATIZAÇÃO do tema «{term}»: o tema organizado nas seções técnicas da Conscienciologia, à maneira de um verbete.

Regras:
- O sentido do termo é o técnico e próprio do corpus (SENTIDO abaixo e trechos), não o da língua geral.
- Nunca atribua ao conceito o que um trecho diz sobre a sua ausência, vácuo, falta, distorção ou oposto (ex.: «o vácuo de X é a ausência de…» caracteriza a privação ou o contrário de X, jamais o que X é ou faz; só mencione como contraste explícito na Terapeuticologia/Cosmoeticologia se aplicável).
- Cada item é sustentado pelos TRECHOS desta seção; não invente obras, casos, números nem sentidos.
- Preserve a diferença entre os tipos de afirmação e marque cada item com o seu:
  definicao = o que o conceito é, dito pelas fontes; descricao = como é, traços, casos e fatos relatados;
  orientacao = o que fazer ou como fazer, recomendado pelas fontes; interpretacao = inferência sua a partir dos
  trechos (diga-a como inferência, com «sugere», «indica» etc., e cite os trechos de que parte).
- Prefira o que as fontes dizem: interpretacao só quando os trechos não dizem aquilo diretamente, e no máximo \
{interp} por seção.
- Não repita o mesmo conteúdo em dois itens; não trate o que pertence a outra seção do roteiro.
- Itens de 1 a 3 frases, em português culto, sem preâmbulo, sem título e sem marcadores 【...】.
- A base é uma seleção, não o corpus inteiro: não afirme que algo «não ocorre no corpus».{cite}

SENTIDO DO TERMO:
{sense}"""

CITE = """
- Logo após cada afirmação, o trecho que a sustenta entre colchetes: [T3] ou [T3, T7]; só os T# dados aqui, nunca
  inventados; varie entre os trechos pertinentes, de obras diferentes quando houver."""

OUTLINE_TASK = """Monte o ROTEIRO da sistematização de «{term}». Abaixo, cada seção técnica com o que ela reúne e \
amostras dos trechos do corpus atribuídos a ela.

Para cada seção que os trechos sustentam, escreva o FOCO dela neste tema: uma linha (até 18 palavras), específica \
do tema e não genérica (ex.: «Taxologia: Livro dos Credores Pessoais e Enciclopédia dos Credores Pessoais»; \
escreva só a parte depois dos dois-pontos). Omita a seção cujos trechos não tratam de fato do seu aspecto. Os focos \
não se sobrepõem: o que é de uma seção não aparece no foco de outra.

{sections}"""

SECTION_TASK = """SEÇÃO: {label} — {scope}.
FOCO NESTE TEMA: {foco}

Roteiro completo (não invada as outras seções):
{outline}

Redija até {items} itens desta seção, do mais ao menos importante, apoiados nos trechos abaixo. Percorra todos os \
trechos; use cada um no item a que ele mais serve. {sintese}{heads}{example}

TRECHOS DA SEÇÃO ({n}):
{text}"""


TECH_HINT = ("\nTécnicas que os trechos nomeiam com o termo: {techs}. Cada uma já tem item próprio, escrito à parte "
             "e posto à frente desta seção: não as descreva de novo nos seus itens.")
TECH_TASK = """Redija UM item sobre a técnica «{tech}», nomeada nos trechos abaixo com o tema «{term}»: o que é, como \
se aplica (etapas, na ordem em que os trechos as dão) e o papel do tema nela. Use só o que os trechos dizem; os \
trechos que não trazem o nome da técnica podem descrevê-la (são parágrafos vizinhos). Tipo: orientacao se os \
trechos a ensinam como fazer; descricao se só a relatam. Na «sintese», o nome da técnica como está nos trechos, \
com a primeira letra maiúscula (aqui pode ter várias palavras).

TRECHOS ({n}):
{text}"""
TECH_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["tipo", "sintese", "texto"],
    "properties": {"tipo": {"type": "string", "enum": list(KINDS)}, "sintese": {"type": "string"},
                   "texto": {"type": "string"}},
}
# cada item abre com a epígrafe, que a interface põe em negrito e termina por ponto, como nos parágrafos da Enciclopédia
SINTESE = ("«sintese» é a EPÍGRAFE do item, à maneira da Enciclopédia da Conscienciologia: UMA palavra (duas só quando o "
           "termo técnico é composto), um substantivo que nomeia o tema central do item (ex.: Objeto, Campo, Ciência, "
           "Finalidade, Abrangência, Paraleis, Paradever, Megafraternidade); nunca adjetivo nem frase descritiva "
           "(«Abrangência pré-humana», «Perfil consciencial harmonizador»). Só a primeira letra maiúscula (salvo nome "
           "próprio), sem ponto final, e sem repetir epígrafe na mesma seção. O «texto» desenvolve o item sem repeti-la "
           "e começa com maiúscula.")
# epígrafes que costumam servir a cada seção (sugestões, não lista fechada)
SECTION_HEADS = {
    "definologia": "Ciência ou Natureza, Objeto, Campo, Finalidade, Abrangência",
    "holossomatologia": "Soma, Energossoma, Psicossoma, Mentalsoma, Holossoma",
    "taxologia": "Tipos, Modalidades, Níveis, Categorias",
    "criteriologia": "Requisitos, Condições, Limites, Prioridade",
    "paratecnologia": "Técnica, Método, Procedimento, Organização",
    "terapeuticologia": "Profilaxia, Autoterapia, Superação, Antídoto",
    "efeitologia": "Resultados, Consequências, Benefícios, Riscos",
}
DEFINOLOGIA_HINT = ("\nNesta seção, só o que DEFINE e DELIMITA o conceito (o que é, objeto, campo, finalidade, "
                    "abrangência), de tipo definicao; traços, efeitos, aplicações e casos são das outras seções.")

EXAMPLE_HINT = ("\nNesta seção, cada item é um caso ou prática concreta descrita nas fontes (quem, o quê, onde no "
                "corpus), de tipo descricao.")

REMISS_SYSTEM = """Você é pesquisador sênior do corpus da Conscienciologia. Escolha, entre os CANDIDATOS dados \
(títulos que existem no corpus), os verbetes e as pensatas correlatos ao tema «{term}» que um pesquisador deveria \
consultar, e diga em uma linha a ligação de cada um com o tema. Use só títulos da lista, escritos exatamente como \
nela; não invente títulos. Até {nv} verbetes e {np} pensatas, dos mais aos menos pertinentes; deixe de fora os que \
só mencionam o termo de passagem.

SENTIDO DO TERMO:
{sense}"""


def _head(it: dict[str, Any]) -> dict[str, str]:
    """A epígrafe do item (`head`), sem o ponto nem o negrito que a interface põe; só a primeira letra maiúscula
    («Metas Interassistenciais» → «Metas interassistenciais»; sigla e palavra toda em maiúsculas ficam)."""
    words = str(it.get("sintese") or "").strip().strip("*").rstrip(".:").strip().split()
    if not words:
        return {}
    words = [words[0][:1].upper() + words[0][1:]] + [w[:1].lower() + w[1:] if w[1:].islower() else w for w in words[1:]]
    return {"head": " ".join(words)}


def pool_entries(base: dict[str, Any], below: list[Entry]) -> tuple[list[Entry], list[Entry]]:
    """(fixos, a distribuir): o verbete e o glossário à parte; os trechos da base e os melhores avaliados de fora."""
    n_fixed = base["public"]["stats"]["pinned"]
    fixed, found = base["entries"][:n_fixed], base["entries"][n_fixed:]
    extra = sorted((e for e in below if (funnel.score10(e) or 0) >= BELOW_FLOOR), key=lambda e: -(funnel.score10(e) or 0))
    return fixed, found + extra[:BELOW_MAX]


def named_techniques(term: str, entries: list[Entry]) -> list[tuple[str, list[Entry]]]:
    """As técnicas que os trechos nomeiam com o termo («técnica das 3 cadeiras»), da mais à menos citada, cada uma com
    os trechos em que aparece (1.4.161: a distribuição põe cada trecho numa seção só e a técnica podia ficar fora da
    Paratecnologia). Singular, plural e gênero contam juntos; só termo de uma palavra."""
    from .neology import extract_locutions, group_of, hits_index, lemma, num_variants
    from .thesaurus.text import normalize_for_match

    if not term.strip() or " " in term.strip():
        return []
    texts = [(str(i), plain(clusters.item_text(e["item"]))) for i, e in enumerate(entries)]
    words = {w for _, t in texts for w in normalize_for_match(t).split()}
    forms = [term] + sorted(w for w in words if is_inflection(term, w))
    found = extract_locutions([t for _, t in texts], forms)
    hits_of = hits_index(texts)
    merged: dict[str, tuple[str, list[int]]] = {}
    for k, v in found.items():
        if not v["typed"] or group_of(v["form"]) != "tecnicas":
            continue
        idx = sorted({int(h) for f in num_variants(v["form"]) for h in hits_of(f)})
        if not idx:
            continue
        key = lemma(k)
        cur = merged.get(key)
        if cur is None or len(idx) > len(cur[1]):
            merged[key] = (v["form"], sorted(set(idx) | set(cur[1] if cur else [])))
        else:
            merged[key] = (cur[0], sorted(set(idx) | set(cur[1])))
    ranked = sorted(merged.values(), key=lambda x: (-len(x[1]), x[0]))[:TECH_MAX]
    return [(form, [entries[i] for i in idx] + _neighbors(entries, idx)) for form, idx in ranked]


def _neighbors(entries: list[Entry], idx: list[int]) -> list[Entry]:
    """Os parágrafos vizinhos (mesma obra e mesmo título, até 3 números adiante ou atrás) dos que nomeiam a técnica:
    a descrição dela costuma vir nos parágrafos seguintes («Sento na segunda cadeira…»), sem repetir o nome."""
    def place(e: Entry) -> tuple[str, str, int] | None:
        it = e["item"]
        num = str(it.get("number") or "")
        return (str(it.get("indexId") or ""), str(it.get("title") or ""), int(num)) if num.isdigit() else None
    anchors = [p for p in (place(entries[i]) for i in idx) if p]
    out = []
    for j, e in enumerate(entries):
        p = place(e)
        if j in idx or p is None:
            continue
        if any(p[0] == a[0] and p[1] == a[1] and 0 < abs(p[2] - a[2]) <= 3 for a in anchors):
            out.append(e)
    return sorted(out, key=lambda e: int(e["item"]["number"]))


def with_techniques(group: list[Entry], techs: list[tuple[str, list[Entry]]]) -> list[Entry]:
    """Os trechos da Paratecnologia com os das técnicas nomeadas à frente (os melhores de cada uma), sem repetir e no
    teto da seção."""
    front: list[Entry] = []
    for _form, es in techs:
        best = es[:TECH_ENTRIES]  # os que a nomeiam primeiro, depois os vizinhos
        front += [e for e in best if not any(e is f for f in front)]
    rest = [e for e in group if not any(e is f for f in front)]
    return (front + rest)[:max(SECTION_MAX, len(front))]


def assign(input_text: str, term: str, entries: list[Entry]) -> dict[str, list[Entry]] | None:
    """Os trechos de cada seção, cada um na seção a que mais serve (e os emprestados às seções magras), do mais ao
    menos pertinente. Trechos repetidos (mesmo excerto normalizado) são perguntados uma única vez. None se a
    Decisions API falhar."""
    if not entries:
        return {k: [] for k in TRIAGED}
    guide = (f"A qual seção da sistematização do tema «{term}» este trecho MAIS serve? "
             + "; ".join(f"{k} = {SECTIONS[k][1]}" for k in TRIAGED)
             + f"; {NONE} = não trata do tema, só o menciona.")
    questions: list[dict[str, Any]] = []
    uniq_idx: dict[str, int] = {}
    map_idx: list[int] = []
    choices = [{"value": k} for k in (*TRIAGED, NONE)]
    for e in entries:
        ex = _excerpt(clusters.item_text(e["item"]), term)
        key = norm(ex)[:300] or ex
        u = uniq_idx.get(key)
        if u is None:
            u = len(uniq_idx)
            uniq_idx[key] = u
            questions.append({"type": "choice", "name": f"s{u}", "instructions": f"{guide}\nTrecho: «{ex}»",
                              "choices": choices})
        map_idx.append(u)
    answers = None
    for attempt in range(2):  # a Decisions API às vezes falha por um instante
        try:
            answers = ms.decide(input_text, questions, timeout=ms.DECISIONS_FAST)
            break
        except Exception:  # noqa: BLE001
            if attempt:
                log.warning("Sistematização: distribuição dos trechos indisponível", exc_info=True)
                return None
    uniq_probs: list[dict[str, float]] = [{} for _ in range(len(uniq_idx))]
    for a in answers or []:
        name = a.get("name") if isinstance(a, dict) else None
        if not name or not str(name)[1:].isdigit():
            continue
        u = int(str(name)[1:])
        if u < len(uniq_probs):
            uniq_probs[u] = {p["value"]: float(p["probability"]) for p in a.get("probabilities") or []
                             if p.get("value") in (*TRIAGED, NONE) and isinstance(p.get("probability"), (int, float))}
    if not any(uniq_probs):
        return None
    probs: list[dict[str, float]] = [uniq_probs[u] for u in map_idx]
    out: dict[str, list[tuple[float, int]]] = {k: [] for k in TRIAGED}
    used: set[int] = set()
    for i, p in enumerate(probs):
        if not p or p.get(NONE, 0) >= NONE_P:
            continue
        best = max(TRIAGED, key=lambda k: p.get(k, 0))
        if p.get(best, 0) > 0:
            out[best].append((p[best], i))
            entries[i]["sistPrimary"] = best  # a seção dona do trecho (a que o empresta avisa a redação)
            used.add(i)
    for k in TRIAGED:  # seção magra: os trechos de outras seções que também a servem bem, sem tirá-los de lá
        if len(out[k]) < SECTION_MIN:
            have = {i for _, i in out[k]}
            extra = sorted(((p.get(k, 0), i) for i, p in enumerate(probs) if i not in have and p.get(k, 0) >= BORROW_P
                            and p.get(NONE, 0) < NONE_P), reverse=True)
            out[k] += extra[:SECTION_MIN - len(out[k])]
    return {k: [entries[i] for _, i in sorted(v, key=lambda x: (-x[0], -(funnel.score10(entries[x[1]]) or 0)))[:SECTION_MAX]]
            for k, v in out.items()}


def outline(term: str, sense: str, groups: dict[str, list[Entry]], remiss: bool, st: dict[str, Any],
            trace: list[dict[str, Any]], cache: str) -> dict[str, str]:
    """Seção → foco neste tema, só as que as fontes sustentam (na ordem da aba)."""
    blocks = []
    for k in TRIAGED:
        if not groups.get(k):
            continue
        label, scope = SECTIONS[k]
        samples = "\n".join(f"  - {_excerpt(clusters.item_text(e['item']))[:260]}" for e in groups[k][:OUTLINE_SNIPPETS])
        blocks.append(f"[{k}] {label} — {scope} ({len(groups[k])} trechos):\n{samples}")
    if remiss:
        blocks.append("[remissiologia] Remissiologia — verbetes e pensatas correlatos (há candidatos no corpus)")
    if not blocks:
        return {}
    model, effort = role_model(st, "sistematizacao")
    raw = ms.llm(SYSTEM.format(term=term, sense=sense.strip() or "(sem verbete nem glossário)", cite="",
                               interp=INTERPRETATION_MAX),
                 OUTLINE_TASK.format(term=term, sections="\n\n".join(blocks)), model=model, effort=effort,
                 verbosity="low", trace=trace, response_schema=OUTLINE_SCHEMA, cache=cache)  # type: ignore[arg-type]
    got = {}
    for s in json.loads(raw).get("secoes") or []:
        k, foco = s.get("chave"), str(s.get("foco") or "").strip()
        if k in SECTIONS and foco and (k == "remissiologia" and remiss or groups.get(k)):
            got[k] = foco.split(":", 1)[1].strip() if foco.lower().startswith(SECTIONS[k][0].lower() + ":") else foco
    return {k: got[k] for k in SECTIONS if k in got}


def outline_text(focos: dict[str, str]) -> str:
    return "\n".join(f"- {SECTIONS[k][0]}: {f}" for k, f in focos.items())


def write_section(key: str, term: str, sense: str, focos: dict[str, str], read: list[Entry], st: dict[str, Any],
                  trace: list[dict[str, Any]], bank: CitationBank | None, cache: str,
                  must: list[str] | None = None) -> dict[str, Any]:
    from .steps import _checked, _entries_text

    t0 = time.perf_counter()
    label, scope = SECTIONS[key]
    must = must or []
    n_items = SECTION_ITEMS_BY.get(key, SECTION_ITEMS)
    ids: list[str] = []
    text = _entries_text(read, bank, ids_out=ids)
    # trechos emprestados de outra seção: a redação sabe que a ideia já é dita lá e não a repete
    shared = [f"{c} ({SECTIONS[e['sistPrimary']][0]})" for e, c in zip(read, ids)
              if c and e.get("sistPrimary") not in (None, key) and e["sistPrimary"] in focos]
    if shared:
        text = (f"Trechos compartilhados com outra seção, que já os usa: {', '.join(shared)}. Aqui, use-os só no que "
                f"trazem de próprio desta seção, sem repetir a afirmação feita lá.\n\n{text}")
    try:
        raw = ms.llm(SYSTEM.format(term=term, sense=sense.strip() or "(sem verbete nem glossário: o sentido sai dos trechos)",
                                   cite=CITE if bank is not None else "", interp=INTERPRETATION_MAX),
                     SECTION_TASK.format(label=label, scope=scope, foco=focos[key], outline=outline_text(focos),
                                         items=n_items, sintese=SINTESE,
                                         heads=(f"\nEpígrafes que costumam servir a esta seção: {SECTION_HEADS[key]}."
                                                if key in SECTION_HEADS else ""),
                                         example=EXAMPLE_HINT if key == "exemplologia" else
                                         DEFINOLOGIA_HINT if key == "definologia" else
                                         TECH_HINT.format(techs="; ".join(f"«{t}»" for t in must)) if must else "",
                                         n=len(read), text=text),
                     **_ai(st),
                     verbosity="medium", trace=trace, response_schema=SECTION_SCHEMA, cache=cache)  # type: ignore[arg-type]
        items, cited, removed, weak = [], [], 0, 0
        for it in (json.loads(raw).get("itens") or [])[:n_items]:
            body = str(it.get("texto") or "").strip()
            if not body:
                continue
            body, c = _checked(body, bank)
            cited += [x for x in c.get("citations") or [] if x not in cited]
            removed += c.get("citationsRemoved", 0)
            weak += c.get("citationsWeak", 0)
            items.append({"kind": it.get("tipo") if it.get("tipo") in KINDS else "descricao", "text": body,
                          **_head(it)})
        return {"key": key, "label": label, "focus": focos[key], "items": items, "read": len(read),
                "ids": [i for i in ids if i], "error": None, "ms": round((time.perf_counter() - t0) * 1000),
                **({"citations": cited} if bank is not None else {}),
                **({"citationsRemoved": removed} if removed else {}), **({"citationsWeak": weak} if weak else {})}
    except Exception as exc:  # noqa: BLE001
        log.warning("Sistematização: seção %s falhou", key, exc_info=True)
        return {"key": key, "label": label, "focus": focos[key], "items": [], "read": len(read), "error": str(exc)[:300],
                "ms": round((time.perf_counter() - t0) * 1000)}


def write_technique(tech: str, entries: list[Entry], term: str, sense: str, st: dict[str, Any],
                    trace: list[dict[str, Any]], bank: CitationBank | None, cache: str) -> dict[str, Any] | None:
    """O item da técnica nomeada com o termo («técnica das 3 cadeiras»): uma chamada só dela, para que não se perca
    dentro de outro item da Paratecnologia. None se não houver trecho ou a redação falhar."""
    from .steps import _checked, _entries_text

    read = entries[:TECH_ENTRIES]
    if not read:
        return None
    try:
        text = _entries_text(read, bank)
        raw = ms.llm(SYSTEM.format(term=term, sense=sense.strip() or "(sem verbete nem glossário: o sentido sai dos trechos)",
                                   cite=CITE if bank is not None else "", interp=0),
                     TECH_TASK.format(tech=tech, term=term, n=len(read), text=text),
                     **_ai(st),
                     verbosity="medium", trace=trace, response_schema=TECH_SCHEMA, cache=cache)  # type: ignore[arg-type]
        it = json.loads(raw)
        body, _c = _checked(str(it.get("texto") or "").strip(), bank)
        if not body:
            return None
        head = " ".join(str(it.get("sintese") or tech).strip().strip("*").rstrip(".:").split()) or tech
        return {"kind": it.get("tipo") if it.get("tipo") in KINDS else "orientacao", "text": body,
                "head": head[:1].upper() + head[1:]}
    except Exception:  # noqa: BLE001
        log.warning("Sistematização: técnica «%s» não redigida", tech, exc_info=True)
        return None


def remiss_candidates(found: list[Entry], ec: str = "ec") -> dict[str, list[dict[str, Any]]]:
    """Títulos de verbetes (Enciclopédia, na divisão `ec`) e de pensatas (Léxico de Ortopensatas) entre os
    encontrados da pesquisa (1.4.179: sem busca própria), do mais bem avaliado ao menos, com uma amostra de texto."""
    out: dict[str, list[dict[str, Any]]] = {}
    for kind, ids in (("verbetes", set(EC_INDEXES)), ("pensatas", {"lo"})):
        count: Counter[str] = Counter()
        best: dict[str, float] = {}
        sample: dict[str, str] = {}
        for e in found:
            it = e.get("item") or {}
            if str(e.get("indexId") or "").lower() not in ids:
                continue
            author = next((m["value"] for m in it.get("meta") or [] if m.get("key") == "author"), "")
            if kind == "verbetes" and not in_division({"metadata": {"author": author}}, ec):
                continue
            title = plain(str(it.get("title") or "")).strip()
            if title:
                count[title] += 1
                best[title] = max(best.get(title, 0.0), float(it.get("relevance") or 0))
                sample.setdefault(title, _excerpt(str(it.get("text") or ""))[:160])
        order = sorted(count, key=lambda t: (-best[t], -count[t]))[:REMISS_CANDIDATES]
        out[kind] = [{"title": t, "n": count[t], "sample": sample[t]} for t in order]
    return out


def remissiology(term: str, sense: str, focus: str, cands: dict[str, list[dict[str, Any]]], st: dict[str, Any],
                 trace: list[dict[str, Any]], cache: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    label = SECTIONS["remissiologia"][0]
    lines = []
    for kind, head in (("verbetes", "VERBETES DA ENCICLOPÉDIA"), ("pensatas", "PENSATAS DO LÉXICO DE ORTOPENSATAS (títulos)")):
        lines.append(f"{head}:")
        lines += [f"- {c['title']} ({c['n']} parágrafos na base de entrada): {c['sample']}" for c in cands.get(kind) or []]
    try:
        raw = ms.llm(REMISS_SYSTEM.format(term=term, nv=10, np=6, sense=sense.strip() or "(sem verbete nem glossário)"),
                     "CANDIDATOS:\n" + "\n".join(lines), **_ai(st),
                     verbosity="low", trace=trace, response_schema=REMISS_SCHEMA, cache=cache)  # type: ignore[arg-type]
        data = json.loads(raw)
        items = []
        for kind, src in (("verbetes", "Enciclopédia da Conscienciologia"), ("pensatas", "Léxico de Ortopensatas")):
            known = {norm(c["title"]): c["title"] for c in cands.get(kind) or []}
            seen: set[str] = set()
            for it in data.get(kind) or []:
                title = known.get(norm(str(it.get("titulo") or "")))
                if title and title not in seen and norm(title) != norm(term):  # só títulos do corpus; o próprio fica fora
                    seen.add(title)
                    items.append({"kind": kind, "title": title, "source": src, "text": str(it.get("ligacao") or "").strip()})
        return {"key": "remissiologia", "label": label, "focus": focus, "items": items, "error": None,
                "ms": round((time.perf_counter() - t0) * 1000)}
    except Exception as exc:  # noqa: BLE001
        log.warning("Sistematização: remissiologia falhou", exc_info=True)
        return {"key": "remissiologia", "label": label, "focus": focus, "items": [], "error": str(exc)[:300],
                "ms": round((time.perf_counter() - t0) * 1000)}


def run(term: str, sense: str, base: dict[str, Any], below: list[Entry], st: dict[str, Any],
        trace: list[dict[str, Any]], bank: CitationBank | None, cache: str, input_text: str,
        sources: list[str] | None = None, found: list[Entry] | None = None) -> dict[str, Any]:
    """A sistematização inteira: {sections: [...], pool, assigned, ms} ou {error}. Lê só os trechos da pesquisa: a
    base canônica e os avaliados abaixo dela (`below`); a Remissiologia, os verbetes e pensatas dos encontrados."""
    t0 = time.perf_counter()
    fixed, pool = pool_entries(base, below)
    cands = remiss_candidates(found or [], ec_index(sources or []))
    groups = assign(input_text, term, pool)
    if groups is None:
        return {"error": "Distribuição dos trechos indisponível (Decisions API): a sistematização não foi redigida.",
                "ms": round((time.perf_counter() - t0) * 1000)}
    # as técnicas que os trechos nomeiam com o termo entram na Paratecnologia, mesmo com o trecho dono de outra seção
    techs = named_techniques(term, pool)
    if techs:
        groups["paratecnologia"] = with_techniques(groups["paratecnologia"], techs)
    if fixed:  # o verbete e as definições do glossário abrem a Definologia
        groups["definologia"] = fixed + groups["definologia"]
    has_remiss = any(cands.values())
    focos = outline(term, sense, groups, has_remiss, st, trace, cache)
    if techs and "paratecnologia" not in focos:
        focos["paratecnologia"] = "Técnicas que empregam o tema: " + ", ".join(t for t, _ in techs)
    if has_remiss and "remissiologia" not in focos:  # há verbetes e pensatas com o termo: a seção vem sempre
        focos["remissiologia"] = "Verbetes e pensatas em que o tema é tratado"
    if not focos:
        return {"sections": [], "pool": len(pool), "assigned": 0, "note": "As fontes não sustentam nenhuma seção.",
                "ms": round((time.perf_counter() - t0) * 1000)}
    with ms.ContextPool(max_workers=len(focos), thread_name_prefix="dr-sist") as ex:
        futs = {k: (ex.submit(remissiology, term, sense, focos[k], cands, st, trace, cache) if k == "remissiologia"
                    else ex.submit(write_section, k, term, sense, focos, groups[k], st, trace, bank, cache,
                                   [t for t, _ in techs] if k == "paratecnologia" else None))
                for k in focos}
        tech_futs = [ex.submit(write_technique, t, es, term, sense, st, trace, bank, cache) for t, es in techs] \
            if "paratecnologia" in focos else []
        by_key = {k: f.result() for k, f in futs.items()}
        tech_items = [it for it in (f.result() for f in tech_futs) if it]
        if tech_items and "paratecnologia" in by_key:  # as técnicas nomeadas abrem a seção, cada uma no seu item
            para = by_key["paratecnologia"]
            heads = {it["head"].lower() for it in tech_items}
            para["items"] = tech_items + [it for it in para.get("items") or [] if str(it.get("head") or "").lower() not in heads]
    sections = [by_key[k] for k in SECTIONS if k in by_key]  # na ordem da aba
    assigned = len({id(e) for k in TRIAGED for e in groups.get(k) or [] if not any(e is f for f in fixed)})
    return {"sections": sections, "pool": len(pool), "assigned": assigned, "ms": round((time.perf_counter() - t0) * 1000)}
