"""Etapas de IA e Decisions API do Grafo Relacional: temas, descrições e tipos de relação."""
from __future__ import annotations

import json
import logging
import math
import re
from typing import Any

from .associations import SENT, inflection_key, flawed, sense_block
from .graph_extract import keystr
from .rerank import sense_input
from .textutil import norm, plain

log = logging.getLogger("deepresearch.graph")

THEMES_SYSTEM = """Você é terminólogo especialista na Conscienciologia (obra de Waldo Vieira).
Recebe o TERMO CENTRAL e a lista de TERMOS RELACIONADOS levantados no corpus (com trecho de contexto quando houver).
Proponha 3 a 6 TEMAS coesos e mutuamente distintos que, juntos, cubram todos os termos: nome curto (1–3 palavras),
esclarecedor do ponto de vista conscienciológico (ex.: "Modalidades", "Especialidades", "Agentes evolutivos",
"Fenômenos", "Atributos", "Contrapontos"), e descrição de 1 frase. Não liste os termos."""

THEMES_SCHEMA = {
    "type": "object",
    "properties": {
        "temas": {"type": "array", "items": {
            "type": "object",
            "properties": {"nome": {"type": "string"}, "descricao": {"type": "string"}},
            "required": ["nome", "descricao"], "additionalProperties": False}},
    },
    "required": ["temas"],
    "additionalProperties": False,
}

DESCRIBE_CHUNK = 8  # termos por chamada de descrição (as chamadas correm em paralelo)
SYNONYMS_OFF = "Grafo: verificação de sinônimos indisponível — o mesmo conceito pode aparecer em dois nós."

# Tipo de cada ligação: o que o termo de destino é em relação ao de origem (lido como «destino é <rótulo> origem»).
RELATIONS = [
    ("espécie", "é um tipo, modalidade ou caso particular de"),
    ("gênero", "é o todo ou categoria mais ampla que abrange"),
    ("parte", "é parte, componente ou etapa de"),
    ("causa", "causa, gera ou favorece"),
    ("efeito", "é consequência ou resultado de"),
    ("instrumento", "é meio, técnica ou recurso para"),
    ("agente", "é quem pratica, vive ou sofre"),
    ("atributo", "é qualidade, traço ou condição de"),
    ("contraponto", "se opõe a, ou é o antagonista de"),
    ("afinidade", "é tema afim, que aparece junto, sem relação mais específica com"),
]
RELATIONS_OFF = "Grafo: tipos de ligação indisponíveis — as ligações aparecem sem nome."
EVIDENCE_MAX = 420  # caracteres do trecho que justifica o tipo da ligação


def themes_and_descriptions(term: str, nodes: list[dict[str, Any]], model: str, effort: str, warn=lambda _msg: None, sense: str = ""):
    """Temas e descrições ao mesmo tempo. Temas: o LLM só nomeia (saída curta, sem acervo) e a
    Decisions API põe cada termo no seu tema (~0,5 s). Descrições: lotes paralelos, pelos trechos do corpus."""
    from . import graph as _g

    copies = [dict(n) for n in nodes]  # describe escreve em `description`
    with _g.ms.ContextPool(max_workers=1 + math.ceil(len(copies) / DESCRIBE_CHUNK)) as ex:
        described = [ex.submit(_g.describe, term, copies[i:i + DESCRIBE_CHUNK], model, effort, warn, sense)
                     for i in range(0, len(copies), DESCRIBE_CHUNK)]
        clusters, assigned = _g.assign_themes(term, nodes, model, effort, warn, sense)
        for f in described:
            f.result()
    descr = {c["id"]: {"cluster": assigned[c["id"]], "description": c.get("description") or ""}
             for c in copies if c["id"] in assigned}
    return clusters, descr


def assign_themes(term: str, nodes: list[dict[str, Any]], model: str, effort: str, warn=lambda _msg: None,
                   sense: str = ""):
    from . import graph as _g

    fallback_names = {"família": "Família do termo", "locução": "Locuções", "ênfase": "Conceitos destacados",
                      "semântico": "Vizinhança semântica"}
    try:
        lines = [f"- {n['label']}" + (f" — «{n['snippet']}»" if n.get("snippet") else "") for n in nodes]
        raw = _g.ms.llm(THEMES_SYSTEM, f"TERMO CENTRAL: {term}\n\n" + sense_block(term, sense)  # 1.4.230: com o sentido
                        + "TERMOS RELACIONADOS:\n" + "\n".join(lines),
                        model=model, effort=effort, verbosity="low", rag=False, response_schema=THEMES_SCHEMA)
        themes = [t for t in json.loads(raw).get("temas") or [] if str(t.get("nome") or "").strip()]
        names = list(dict.fromkeys(t["nome"].strip() for t in themes))
        clusters = [{"id": i, "name": name, "description": next(
            (t["descricao"].strip() for t in themes if t["nome"].strip() == name), "")} for i, name in enumerate(names)]
        if len(clusters) >= 2:
            legend = "; ".join(f"{c['name']} ({c['description']})" for c in clusters)
            questions = [{
                "type": "choice",
                "name": f"t{i}",
                "instructions": f"Em qual tema se encaixa melhor o termo «{n['label']}»"
                                + (f" (contexto: «{plain(n['snippet'])[:200]}»)" if n.get("snippet") else "") + "?",
                "choices": [{"value": c["name"], "description": c["description"]} for c in clusters],
            } for i, n in enumerate(nodes)]
            answers = _g.ms.decide(f"Mapa conceitual da Conscienciologia em torno do termo «{term}». Temas: {legend}",
                                   questions)
            index = {c["name"]: c["id"] for c in clusters}
            # recusa (sem resposta) → primeiro tema; a cor ainda vem do grupo mais provável
            assigned = {n["id"]: index.get(a.get("choice"), 0) for n, a in zip(nodes, answers)}
            return clusters, assigned
    except Exception:  # noqa: BLE001
        log.warning("Temas do grafo indisponíveis; usando tipos como grupos.", exc_info=True)
    warn("Grafo: temas indisponíveis — os termos foram agrupados por tipo (família, locução, destaque).")
    kinds = sorted({n.get("kind") or "ênfase" for n in nodes})
    clusters = [{"id": i, "name": fallback_names.get(k, k), "description": ""} for i, k in enumerate(kinds)]
    idx = {k: i for i, k in enumerate(kinds)}
    return clusters, {n["id"]: idx[n.get("kind") or "ênfase"] for n in nodes}


def has(ks: str, forms: list[str]) -> bool:
    return any(f" {f} " in ks for f in forms)


def pair_evidence(fa: list[str], fb: list[str], pool_paras: list[tuple[dict[str, Any], str]]) -> dict[str, Any] | None:
    """Trecho em que os dois termos aparecem juntos: a frase que tem os dois ou, sem ela, as duas frases mais próximas
    (uma de cada) do primeiro parágrafo com ambos."""
    fallback = None
    for p, ks in pool_paras:
        if not (has(ks, fa) and has(ks, fb)):
            continue
        sents = [s.strip() for s in SENT.split(plain(p["text"]).replace(" | ", ". ")) if s.strip()]
        keyed = [keystr(s) for s in sents]
        for s, sk in zip(sents, keyed):
            if has(sk, fa) and has(sk, fb) and len(s) <= EVIDENCE_MAX:
                return {"text": s, "ref": p.get("ref")}
        if fallback is None:
            ia = [i for i, sk in enumerate(keyed) if has(sk, fa)]
            ib = [i for i, sk in enumerate(keyed) if has(sk, fb)]
            if ia and ib:
                i, j = min(((i, j) for i in ia for j in ib), key=lambda x: abs(x[0] - x[1]))
                a, b = sents[min(i, j)][:EVIDENCE_MAX // 2], sents[max(i, j)][:EVIDENCE_MAX // 2]
                fallback = {"text": a if i == j else f"{a} […] {b}", "ref": p.get("ref")}
    return fallback


# Mapeamento de `### Relações conceituais` do Dossiê → (tipo_grafo, inverter_direcao).
# Na UI, toda aresta é lida como «target <verbo> source». Quando `flip=True`, o termo-raiz é o sujeito (target)
# e o termo relacionado é o objeto (source); quando `flip=False`, o termo relacionado é o sujeito (target).
DOSSIE_TO_GRAPH_REL: dict[str, tuple[str, bool]] = {
    "parte de": ("parte", True),          # raiz é parte de termo → target=raiz, source=termo
    "inclui": ("parte", False),           # raiz inclui termo → termo é parte de raiz
    "hiperônimo": ("gênero", False),      # termo é gênero de raiz
    "hipônimo": ("espécie", False),       # termo é espécie de raiz
    "causa": ("causa", False),            # termo é causa de raiz
    "efeito": ("efeito", False),          # termo é efeito de raiz
    "derivado conceitual": ("efeito", False),
    "veículo/instrumento": ("instrumento", False),
    "aplicação": ("instrumento", True),   # raiz é meio/aplicação para termo
    "pré-requisito": ("afinidade", False),
    "condição": ("afinidade", False),
}
DOSSIE_REL_LINE = re.compile(r"^\s*[-*•]\s+\*\*(.+?):\*\*\s+\*\*([^*]+?)\*\*\s+[—–-]\s+(.+)$")


def dossie_relations(dossie_md: str) -> dict[str, tuple[str, str, str, bool]]:
    """Extrai de `### Relações conceituais` do Dossiê `{norm(termo): (termo, tipo_grafo, explicacao, flip)}`."""
    in_rel = False
    out: dict[str, tuple[str, str, str, bool]] = {}
    for line in (dossie_md or "").splitlines():
        s = line.strip()
        if s.startswith("### "):
            in_rel = "rela" in norm(s)
            continue
        if not in_rel:
            continue
        m = DOSSIE_REL_LINE.match(line)
        if not m:
            continue
        termo, raw_type, expl = m.group(1).strip(), m.group(2).strip().lower(), m.group(3).strip()
        mapped = DOSSIE_TO_GRAPH_REL.get(raw_type)
        if termo and mapped:
            out[norm(termo)] = (termo, mapped[0], expl, mapped[1])
    return out


def name_relations(term: str, sense: str, links: list[dict[str, Any]], labels: dict[str, str],
                    forms: dict[str, list[str]], pool_paras: list[tuple[dict[str, Any], str]], warn=lambda _msg: None,
                    *, root_key: str = "", dossie: str = "") -> None:
    """Grava em cada ligação o tipo de relação (`relation`) e o trecho que o mostra (`evidence`), aproveitando as
    relações já tipadas pelo Dossiê (com orientação corrigida) quando disponíveis e consultando a Decisions API para as demais."""
    from . import graph as _g

    dossie_map = _g.dossie_relations(dossie) if dossie else {}
    dossie_by_key = {inflection_key(norm(v[0])): v for v in dossie_map.values()}
    asked: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for lk in links:
        a, b = lk["source"], lk["target"]
        other = b if a == root_key else (a if b == root_key else "")
        hit = None
        if other and dossie_map:
            hit = dossie_map.get(norm(labels.get(other, ""))) or dossie_by_key.get(other)
        ev = _g.pair_evidence(forms[a], forms[b], pool_paras) if a in forms and b in forms else None
        if hit:
            _d_label, rel, expl, flip = hit
            lk["source"] = other if flip else root_key
            lk["target"] = root_key if flip else other
            lk["relation"] = rel
            lk["evidence"] = ev or {"text": expl, "ref": {"source": "Dossiê"}}
            continue
        if ev:
            asked.append((lk, ev))
    if not asked:
        return
    questions = []
    for i, (lk, ev) in enumerate(asked):
        a, b = labels[lk["source"]], labels[lk["target"]]
        questions.append({
            "type": "choice",
            "name": f"l{i}",
            "instructions": f"Pelo trecho do corpus, qual é a relação de «{b}» com «{a}»? Trecho: «{ev['text']}»",
            "choices": [{"value": v, "description": f"«{b}» {d} «{a}»"} for v, d in RELATIONS],
        })
    try:
        answers = _g.ms.decide(sense_input(term, sense), questions)
    except Exception:  # noqa: BLE001
        log.warning("Tipos de ligação indisponíveis", exc_info=True)
        warn(RELATIONS_OFF)
        return
    valid = {v for v, _ in RELATIONS}
    for (lk, ev), ans in zip(asked, answers):
        if ans.get("choice") in valid:
            lk["relation"] = ans["choice"]
            lk["evidence"] = ev


DESCRIBE_SYSTEM = """Você é terminólogo especialista na Conscienciologia (obra de Waldo Vieira).
Recebe um TERMO DE ORIGEM e TERMOS VIZINHOS levantados no corpus (com trecho de contexto).
Para cada termo vizinho, escreva uma descrição de no máximo 18 palavras, no sentido técnico do corpus,
explicitando a relação com o termo de origem quando possível. Use os termos exatamente como recebidos.
O vizinho é OUTRO conceito, não outro nome do termo de origem: «A, ou seja, B», «A ou B» e «em A, ou mais
apropriadamente, em B» entre o termo e um veículo, uma faculdade ou um atributo são analogia, continência ou o lugar
em que algo ocorre; diga a relação (contém, abriga, é o veículo de, ocorre em…). Descreva o conceito sem narrar a fonte
(nada de «segundo o trecho», «o trecho não explicita»)."""

DESCRIBE_SCHEMA = {
    "type": "object",
    "properties": {"termos": {"type": "array", "items": {
        "type": "object",
        "properties": {"termo": {"type": "string"}, "descricao": {"type": "string"}},
        "required": ["termo", "descricao"], "additionalProperties": False}}},
    "required": ["termos"],
    "additionalProperties": False,
}


def describe(origin: str, nodes: list[dict[str, Any]], model: str, effort: str, warn=lambda _msg: None,
              sense: str = "") -> None:
    """Preenche `description` dos nós com uma única chamada ao LLM (na falha, avisa por `warn`). 1.4.230: com o sentido
    do termo de origem; a descrição que faz do vizinho um nome do termo, ou narra a fonte (`flawed`), fica vazia."""
    from . import graph as _g

    if not nodes:
        return
    try:
        lines = [f"- {n['label']}" + (f" — «{n['snippet']}»" if n.get("snippet") else "") for n in nodes]
        user = f"TERMO DE ORIGEM: {origin}\n\n" + sense_block(origin, sense) + "TERMOS VIZINHOS:\n" + "\n".join(lines)
        raw = _g.ms.llm(DESCRIBE_SYSTEM, user,
                        model=model, effort=effort, verbosity="low", response_schema=DESCRIBE_SCHEMA)  # sem vector store
        by_key = {inflection_key(norm(n["label"])): n for n in nodes}
        for t in json.loads(raw).get("termos") or []:
            n = by_key.get(inflection_key(norm(str(t.get("termo") or ""))))
            if n is not None:
                d = str(t.get("descricao") or "").strip()
                n["description"] = "" if flawed(d) else d
    except Exception:  # noqa: BLE001
        log.warning("Descrições indisponíveis", exc_info=True)
        warn("Grafo: descrições indisponíveis para parte dos termos.")
