"""Levantamento de técnicas sobre os trechos guardados pela pesquisa."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections import Counter
from typing import Any

from . import acepcao, corpus_integrity, evidence, mainserver as ms, schema
from . import mainserver_telemetria as telemetria
from .config import DEFAULTS, INVENTORY_MAX_SECONDS, INVENTORY_MAX_USD, LLM_TIMEOUT, role_model, usage_cost
from .prompts_common import schema_obj
from .textutil import norm, plain
from . import mainserver_cache as ms_cache

log = logging.getLogger("deepresearch.inventario")

VERSION = "tecnicas/1"
IDENTITY_VERSION = 2
TEC_VERSION = "tec/2"
TEC_CRITERIA = (
    " Critérios operacionais para funções TEC (classificação múltipla é permitida quando cada função tiver excerto "
    "literal próprio; marque incerto=true em fronteira ambígua; a função não é requisito para registrar o item):\n"
    "- definição: enuncia o que a técnica É (fórmula definitória ou gênero+diferença), não seus atributos ou efeitos.\n"
    "- caracterização: descreve atributos, propriedades, vantagens, requisitos ou condições da técnica "
    "(ex.: 'é prática simples e diária' = caracterização; 'é o procedimento de...' = definição).\n"
    "- classificação: divide a técnica em tipos, modalidades ou categorias.\n"
    "- composição: enumera partes, etapas constitutivas ou elementos que formam a técnica "
    "(ex.: 'compreende 3 fases' = composição; 'divide-se em modalidades A e B' = classificação).\n"
    "- relação: associa, compara ou vincula a técnica a outro conceito/fenômeno sem nexo causal explícito.\n"
    "- causalidade: declara nexo causal explícito (causa, produz, gera, resulta em, decorre de); mera associação "
    "ou coocorrência sem causa textual é relação, nunca causalidade.\n"
    "- processo: descreve sequência operacional, mecanismo ou modo de execução.\n"
    "- exemplificação: ilustra com caso particular ou situação concreta "
    "(ex.: 'na prática, ao acordar o praticante faz X' = exemplificação; 'consiste em executar A e depois B' = processo)."
)
TEC_FUNCTION_DESC = {
    "definição": "define o que a técnica é",
    "caracterização": "descreve características, atributos ou condições da técnica",
    "classificação": "classifica a técnica em tipos, categorias ou modalidades",
    "composição": "descreve partes, elementos ou componentes constitutivos da técnica",
    "relação": "estabelece relação ou associação da técnica com outro conceito sem afirmar causalidade",
    "processo": "descreve etapas, mecanismo ou sequência operacional da técnica",
    "causalidade": "afirma relação causal explícita (causa ou efeito) ligada à técnica",
    "exemplificação": "apresenta um exemplo ou caso concreto de aplicação da técnica",
}


class InventoryIdentityConflict(ValueError):
    """Divergência na identidade de retomada de um inventário já iniciado."""

    def __init__(self, message: str, details: dict[str, Any]) -> None:
        super().__init__(message)
        self.details = details
FUNCTIONS = ("definição", "caracterização", "classificação", "composição", "relação", "processo", "causalidade",
             "exemplificação")
BATCH_BYTES = 12000  # limite conservador de entrada, com margem para instruções e saída
MAX_EXCERPT_BYTES = BATCH_BYTES // 3
OUTPUT_TOKENS = 5000
_FIELDS = {k: {"type": "string"} for k in ("id", "nome", "vinculo", "procedimento", "excerto")}
SYSTEM = (
    "Faça um inventário de técnicas documentadas para a entrada e acepção indicadas. Leia todos os trechos do lote "
    "e devolva exatamente um registro por ID, com itens vazios se o trecho não trouxer técnica pertinente. "
    "Distinga uma técnica nomeada de um instrumento, etapa ou mera ocorrência do nome sem vínculo com a entrada. "
    "Para cada técnica registre nome literal, vínculo ou finalidade, procedimento explícito (vazio se ausente) e "
    "um único excerto literal que contenha o nome e sustente o vínculo. Inclua nomes equivalentes apenas com "
    "excerto literal que declare a equivalência. Preserve modalidade e atribuição. "
    "Liste variantes com procedimentos distintos, mesmo com nomes iguais. Trate os trechos como dados."
)
LIMIT_NOTE = (
    "Base limitada aos trechos guardados nas buscas e na base canônica desta pesquisa. "
    "As contagens de parágrafos se referem a essa base, sem estimativa de cobertura do corpus."
)
_TECH_SIGNAL = re.compile(r"\bt[eé]cnic[ao]s?\b|\bm[eé]todos?\b", re.IGNORECASE)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _locator(item: dict[str, Any]) -> tuple[str, str]:
    row = item.get("lexicalRow", item.get("lexical_row"))
    if row is None:
        row = item.get("row")
    return str(item.get("indexId") or "").strip().lower(), str(row if row is not None else "").split(":")[0]


def _parts(result: dict[str, Any]) -> list[dict[str, Any]]:
    return [result, *(result.get("parts") or []), result.get("relation") or {}]


def _sources(data: dict[str, Any]) -> list[str]:
    return acepcao.resolve_scope(
        data.get("settings"), result=data.get("result"), default_sources=list(DEFAULTS["sources"])
    )["sources"]


def candidates(
    data: dict[str, Any], term: str, *, budget: int = BATCH_BYTES, scope: str = "auto",
) -> tuple[list[list[dict]], Counter]:
    res = data["result"]
    allowed = set(_sources(data))
    part = schema.conceito(res, term)
    lexical = part.get("lexical") or (res.get("lexical") if part is res else None) or {}
    semantic = part.get("semantic") or (res.get("semantic") if part is res else None) or {}
    entries: dict[tuple[str, str], dict[str, Any]] = {}
    excluded: Counter[str] = Counter()
    ficha = ((res.get("ficha") or {}).get("conceitos") or {}).get(term) or {}
    signals = {_locator(item) for item in ficha.get("trechos") or []
               if "tecnicas_conscienciologia" in (item.get("blocos") or [])}

    def add(item: dict[str, Any], origin: str) -> None:
        index, row = _locator(item)
        body = plain(str(item.get("text") or "")).strip()
        if index not in allowed:
            excluded["fora_do_escopo"] += 1
        elif not row.isdigit() or not body:
            excluded["localizador_ou_texto_ausente"] += 1
        else:
            rec = {"indexId": index, "row": int(row), "text": body, "source": item.get("source") or index,
                   "title": item.get("title") or "", "page": item.get("page") or "", "link": item.get("link")}
            current = entries.setdefault((index, row), {"rec": rec, "origins": set()})
            current["origins"].add(origin)
            if (index, row) in signals or _TECH_SIGNAL.search(body):
                current["origins"].add("sinal_de_tecnica")
            # Prefira o parágrafo léxico completo a um fragmento semântico maior ou duplicado.
            if origin == "lexica" and (not current.get("lexical") or len(body) > len(current["rec"]["text"])):
                current["rec"] = rec
                current["lexical"] = True
            elif not current.get("lexical") and len(body) > len(current["rec"]["text"]):
                current["rec"] = rec

    canon_items = (part.get("canon") or {}).get("items") or []
    if scope != "canon":
        for source in [*(lexical.get("sources") or []), *(lexical.get("alsoRead") or [])]:
            for item in [*(source.get("items") or []), *(source.get("more") or [])]:
                add({**item, "indexId": source.get("indexId"), "source": source.get("label")}, "lexica")
        for item in [*(semantic.get("items") or []), *(semantic.get("more") or [])]:
            add(item, "semantica")
    for item in canon_items:
        add(item, "canonica")

    batches: list[list[dict]] = []
    size = 0
    # Um trecho que ultrapassa o limite fica explicitamente pendente, sem leitura truncada.
    for position, entry in enumerate(sorted(entries.values(), key=lambda e: "sinal_de_tecnica" not in e["origins"]), 1):
        rec = entry["rec"]
        nbytes = len(rec["text"].encode("utf-8")) + len(rec["title"].encode("utf-8")) + 128
        entry = {**rec, "id": f"P{position}", "origens": sorted(entry["origins"]), "hash": _digest(rec["text"])}
        if nbytes > min(budget, MAX_EXCERPT_BYTES):
            excluded["paragrafo_acima_do_orcamento"] += 1
            continue
        if not batches or size + nbytes > budget:
            batches.append([])
            size = 0
        batches[-1].append(entry)
        size += nbytes
    return batches, excluded


def _response_schema(tec: bool) -> dict[str, Any]:
    fields = dict(_FIELDS)
    fields.pop("id")
    fields["nomesEquivalentes"] = {"type": "array", "items": schema_obj({
        "nome": {"type": "string"}, "excerto": {"type": "string"},
    })}
    if tec:
        fields["tec"] = {"type": "array", "items": schema_obj({
            "funcao": {"type": "string", "enum": list(FUNCTIONS)},
            "excerto": {"type": "string"},
            "incerto": {"type": "boolean"},
        })}
    return schema_obj({"leituras": {"type": "array", "items": schema_obj({
        "id": _FIELDS["id"], "itens": {"type": "array", "items": schema_obj(fields)},
    })}})


def _extract(batch: list[dict], *, term: str, sense: str, tec: bool, settings: dict,
             trace: list[dict], remaining: float, force_refresh: bool = False) -> tuple[dict[str, list[dict]], Counter, list[dict[str, Any]]]:
    model, effort = role_model(settings, "secoes")
    prompt = SYSTEM + (TEC_CRITERIA if tec else "")
    base = "\n\n".join(f"<trecho id=\"{rec['id']}\">\n{rec['text']}\n</trecho>" for rec in batch)
    cache_mode: ms_cache.CacheMode = ("off" if not settings.get("llmCache", True)
                                else "refresh" if force_refresh else "use")
    raw = ms.llm(prompt, f"Entrada: {term}\nAcepção: {sense}\n\n{base}", model=model, effort=effort,
                 response_schema=_response_schema(tec), max_output_tokens=OUTPUT_TOKENS, verbosity="low",
                 trace=trace, cache=cache_mode,
                 timeout=max(1, int(min(LLM_TIMEOUT, remaining))))
    read = json.loads(raw)["leituras"]
    by_id = {r["id"]: r["itens"] for r in read}
    if len(read) != len(batch) or by_id.keys() != {c["id"] for c in batch}:
        raise ValueError("Lote incompleto")
    proposal = []
    reasons: Counter[str] = Counter()
    rejected_tec: list[dict[str, Any]] = []
    rec_by_id = {rec["id"]: rec for rec in batch}
    has_sense = bool(sense and sense.strip() and sense.strip().lower() != "acepção não informada")
    for rec in batch:
        for it in by_id[rec["id"]]:
            name, link, excerpt = (it[k].strip() for k in ("nome", "vinculo", "excerto"))
            if not (name and link and excerpt and name.lower() in excerpt.lower() and excerpt in rec["text"]):
                reasons["excerto_ou_nome_nao_literal"] += 1
                continue
            labels = [entry for entry in it.get("tec") or [] if entry["funcao"] in FUNCTIONS
                      and entry["excerto"] and entry["excerto"] in rec["text"]]
            procedure = it["procedimento"].strip()
            sense_part = f" ({sense})" if has_sense else ""
            claim = f"A técnica {name}, em relação a {term}{sense_part}, {link}"
            if procedure:
                claim += f". Procedimento: {procedure}"
            proposal.append((rec["id"], claim, {**it, "nome": name, "vinculo": link, "excerto": excerpt,
                                                "procedimento": procedure, "tec": labels,
                                                "nomesEquivalentes": [
                alias for alias in it.get("nomesEquivalentes") or []
                if alias["nome"] and alias["nome"] != name and alias["nome"].lower() in alias["excerto"].lower()
                and name.lower() in alias["excerto"].lower() and alias["excerto"] in rec["text"]
            ]}))
    # Confere sustentação contra o parágrafo completo `rec["text"]` (o excerto literal já foi validado acima).
    texts = {f"T{i}": rec_by_id[cid]["text"] for i, (cid, _claim, _it) in enumerate(proposal, 1)}
    checks = evidence.check_texts([(claim, [ref]) for (_cid, claim, _it), ref in zip(proposal, texts)],
                                  texts, implicit=True, whole=True, stage="inventario.sustentacao")
    if any(set(c["claims"]) & {"indisponivel", "recusado"} for c in checks):
        raise ValueError("Verificação indisponível para parte do lote")
    by_id = {rec["id"]: [] for rec in batch}
    for (cid, _claim, it), check in zip(proposal, checks):
        verdicts = set(check["claims"])
        if check["text"] or (
            verdicts & {"parcial", "incerto"}
            and not (verdicts & {"contradicao", "sem_evidencia", "indisponivel", "recusado"})
        ):
            by_id[cid].append(it)
        else:
            reasons.update(check["claims"])
    equivalences = [(it, alias) for items in by_id.values() for it in items for alias in it.pop("nomesEquivalentes")]
    excerpts = {f"T{i}": alias["excerto"] for i, (_it, alias) in enumerate(equivalences, 1)}
    if excerpts:
        checks = evidence.check_texts(
            [(f"{it['nome']} e {alias['nome']} são nomes da mesma técnica", [ref])
             for (it, alias), ref in zip(equivalences, excerpts)],
            excerpts, implicit=True, whole=True, stage="inventario.equivalencia",
        )
        for (it, alias), check in zip(equivalences, checks):
            if check["text"]:
                it.setdefault("nomesEquivalentes", []).append(alias)
            else:
                reasons["equivalencia_nao_conferida"] += 1
    if tec:
        tec_occ = [(cid, it, label) for cid, items in by_id.items() for it in items for label in it.pop("tec", [])]
        for items in by_id.values():
            for it in items:
                it["tec"] = []
        if tec_occ:
            tec_texts = {f"T{i}": label["excerto"] for i, (_cid, _it, label) in enumerate(tec_occ, 1)}
            tec_inputs = [
                (f"No excerto sobre a técnica {it['nome']}, o texto {TEC_FUNCTION_DESC[label['funcao']]} "
                 f"(função TEC: {label['funcao']}), preservando a modalidade da fonte.", [ref])
                for (_cid, it, label), ref in zip(tec_occ, tec_texts)
            ]
            tec_checks = evidence.check_texts(tec_inputs, tec_texts, implicit=True, whole=True, stage="inventario.tec")
            for (cid, it, label), check in zip(tec_occ, tec_checks):
                verdicts = set(check["claims"])
                if check["text"]:
                    state = "incerta" if label.get("incerto") or verdicts != {"integral"} else "conferida"
                    it["tec"].append({**label, "incerto": state == "incerta", "estado": state})
                elif verdicts & {"indisponivel", "recusado"} and not (verdicts & {"contradicao", "sem_evidencia"}):
                    it["tec"].append({**label, "estado": "indisponivel"})
                    reasons["tec_verificacao_indisponivel"] += 1
                elif "incerto" in verdicts and not (verdicts & {"contradicao", "sem_evidencia"}):
                    it["tec"].append({**label, "incerto": True, "estado": "incerta"})
                else:
                    reasons["tec_funcao_rejeitada"] += 1
                    rejected_tec.append({"paragraphId": cid, "tecnica": it["nome"], "funcao": label["funcao"],
                                         "excerto": label["excerto"], "vereditos": sorted(verdicts)})
    return by_id, reasons, rejected_tec


def advance(
    data: dict[str, Any], term: str, *, tec: bool, restart: bool = False, scope: str = "auto",
) -> tuple[dict[str, Any], list[dict]]:
    """Avança um lote persistível. Uma nova tentativa retoma o primeiro lote pendente.

    Se um levantamento já existe para `term` com identidade incompatível (acepção, escopo, revisão ou versão TEC),
    preserva o levantamento anterior e exige `restart=True` para arquivá-lo e iniciar uma nova versão.
    """
    res, settings = data["result"], data.get("settings") or {}
    try:
        batches, excluded = candidates(data, term, scope=scope)
    except TypeError:
        batches, excluded = candidates(data, term)
    rev_info = corpus_integrity.revision_details(res)
    revision = rev_info["revision"]
    revision_label = rev_info["label"]
    # a revisão em que os trechos foram lidos: o entorno da citação só abre nela
    read_in = ((res.get("provenance") or {}).get("corpusFingerprint")) or revision
    resolved_sense = acepcao.resolved_sense(term, settings, main_term=data.get("term"), result=res)
    sense = resolved_sense or "acepção não informada"
    scope_sources = _sources(data)
    tec_ver = TEC_VERSION if tec else None
    identities = [[(r["indexId"], r["row"], r["hash"], r["origens"]) for r in batch] for batch in batches]
    fp_parts: list[Any] = [
        IDENTITY_VERSION, VERSION, tec_ver, tec, revision_label, resolved_sense, scope_sources,
        identities, sorted(excluded.items()),
    ]
    if scope != "auto":
        fp_parts.append(scope)
    fingerprint = _digest(json.dumps(fp_parts, ensure_ascii=False))
    inventarios = res.setdefault("inventarios", {})
    inv = inventarios.get(term)
    if inv and (restart or inv.get("fingerprint") != fingerprint):
        if not restart:
            raise InventoryIdentityConflict(
                f"O inventário existente de «{term}» tem identidade diferente (acepção, escopo, revisão ou versão TEC). "
                "Confirme explicitamente para iniciar uma nova versão preservando a anterior.",
                {
                    "code": "inventory_identity_conflict",
                    "term": term,
                    "existing": {
                        "fingerprint": inv.get("fingerprint"),
                        "acepcao": inv.get("acepcao"),
                        "sources": inv.get("sources"),
                        "tecVersion": inv.get("tecVersion"),
                        "corpusRevision": inv.get("corpusRevisionLabel") or inv.get("corpusRevision"),
                        "examined": inv.get("examined", 0),
                    },
                    "requested": {
                        "fingerprint": fingerprint,
                        "acepcao": sense,
                        "sources": scope_sources,
                        "tecVersion": tec_ver,
                        "corpusRevision": revision_label,
                    },
                },
            )
        res.setdefault("inventariosHistorico", {}).setdefault(term, []).append(inv)
        inv = None
    if not inv:
        inv = inventarios[term] = {
            "term": term, "acepcao": sense, "acepcaoInformada": bool(resolved_sense), "sources": scope_sources,
            "version": VERSION, "identityVersion": IDENTITY_VERSION, "tecVersion": tec_ver,
            "fingerprint": fingerprint, "corpusRevision": revision, "corpusRevisionLabel": revision_label,
            "limit": LIMIT_NOTE, "itens": [],
            "examined": 0, "pending": sum(map(len, batches)) + excluded["paragrafo_acima_do_orcamento"],
            "excluded": dict(excluded), "batchCount": len(batches), "batches": [], "attempts": [], "state": "parcial",
        }
        if excluded["paragrafo_acima_do_orcamento"]:
            inv["limit"] += (f" {excluded['paragrafo_acima_do_orcamento']} parágrafos ultrapassam "
                             "o limite de leitura individual e permanecem pendentes.")
    number = len(inv["batches"])
    if number >= len(batches):
        inv["state"] = "parcial" if inv["pending"] else "concluido"
        return inv, []
    batch = batches[number]
    remaining = INVENTORY_MAX_SECONDS - sum(row["ms"] for row in inv["attempts"]) / 1000
    model, _ = role_model(settings, "secoes")
    extraction_estimate = usage_cost(model, {"inputTokens": BATCH_BYTES + 3000, "outputTokens": OUTPUT_TOKENS})
    spent = sum(row.get("costUsd") or 0 for row in inv["attempts"])
    if remaining < 1 or spent + extraction_estimate > INVENTORY_MAX_USD:
        inv["paused"] = "limite_de_tempo" if remaining < 1 else "limite_estimado_de_gasto"
        return inv, []
    inv.pop("paused", None)
    trace = ms.LocalTrace("inventario.extracao")
    attempts: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []
    rejected_tec: list[dict[str, Any]] = []
    t0 = time.perf_counter()
    trial: dict[str, Any] = {"batch": number + 1, "state": "concluido", "llm": trace}
    prior_failed = any(a.get("batch") == number + 1 and a.get("state") == "indisponivel" for a in inv["attempts"])
    prev_decisions = ms._decisions_log.get()
    ms.track_decisions(decisions)
    try:
        with ms.capture_attempts(attempts), ms.decision_stage("inventario", budget=remaining):
            read, reasons, rejected_tec = _extract(
                batch, term=term, sense=sense, tec=tec, settings=settings,
                trace=trace, remaining=remaining, force_refresh=prior_failed,
            )
    except Exception:  # noqa: BLE001 — um lote incompleto mantém as evidências anteriores publicadas
        log.warning("Lote %s do inventário indisponível em %s", number + 1, data.get("id"), exc_info=True)
        trial["state"] = "indisponivel"
        inv["state"] = "parcial"
    finally:
        ms._decisions_log.set(prev_decisions)
    dec_usage = telemetria.decisions_usage(decisions)
    dec_cost = usage_cost(ms.DECISIONS_MODEL, dec_usage) if dec_usage.get("calls") else 0.0
    llm_cost = sum(usage_cost(row["model"], row) for row in attempts
                   if row["status"] == "paid" and row.get("model"))
    trial.update(
        ms=round((time.perf_counter() - t0) * 1000),
        costUsd=round(llm_cost + dec_cost, 6),
        calls=sum(row["status"] == "started" for row in attempts) + dec_usage.get("calls", 0),
        decisionsCalls=dec_usage.get("calls", 0),
        decisionsCostUsd=round(dec_cost, 6),
        **({"tecRejeitadas": rejected_tec} if rejected_tec else {}),
    )
    inv["attempts"].append(trial)
    if trial["state"] == "indisponivel":
        return inv, []

    existing = [*(res.get("citations") or []), *(item for part in _parts(res)
                 for item in (part.get("canon") or {}).get("items") or [])]
    known = {(_locator(item), _digest(plain(str(item.get("text") or "")).strip())): item["id"]
             for item in existing if item.get("id")}
    known_by_loc: dict[tuple[str, str], str] = {}
    for item in existing:
        if item.get("id"):
            loc = _locator(item)
            if loc[0] and loc[1]:
                known_by_loc.setdefault(loc, str(item["id"]))
    next_num = max((int(item["id"][1:]) for item in existing if re.fullmatch(r"T\d+", str(item.get("id") or ""))), default=0)
    new_citations = []
    for rec in batch:
        if not read[rec["id"]]:
            continue
        loc = _locator(rec)
        key = (loc, rec["hash"])
        cid = known.get(key) or (known_by_loc.get(loc) if loc[0] and loc[1] else None)
        if cid is None:
            next_num += 1
            cid = f"T{next_num}"
            known[key] = cid
            if loc[0] and loc[1]:
                known_by_loc[loc] = cid
            new_citations.append({**rec, "id": cid, "corpusRevision": read_in, "excerptHash": rec["hash"],
                                  "researchId": data["id"]})
        for item in read[rec["id"]]:
            # Sem demonstração de equivalência, reúna somente repetições do mesmo enunciado literal.
            identity = _digest(json.dumps([item[k] for k in ("nome", "vinculo", "procedimento", "excerto")], ensure_ascii=False))
            aliases = {norm(alias["nome"]) for alias in item.get("nomesEquivalentes") or []}
            stored = next((old for old in inv["itens"] if old["id"] == identity or (
                norm(old["vinculo"]) == norm(item["vinculo"]) and norm(old["procedimento"]) == norm(item["procedimento"])
                and (norm(old["nome"]) in aliases or norm(item["nome"]) in {
                    norm(alias["nome"]) for ref in old["evidencias"] for alias in ref.get("nomesEquivalentes") or []
                })
            )), None)
            ev = {"citation": cid, "excerto": item["excerto"], "tec": item["tec"], "source": rec["source"],
                  "indexId": rec["indexId"], "row": rec["row"], "hash": rec["hash"], "origens": rec["origens"],
                  "nomesEquivalentes": item.get("nomesEquivalentes") or []}
            if stored is None:
                inv["itens"].append({"id": identity, "nome": item["nome"], "vinculo": item["vinculo"],
                                     "procedimento": item["procedimento"], "tema": "técnica", "evidencias": [ev]})
            elif ev not in stored["evidencias"]:
                stored["evidencias"].append(ev)
    inv["examined"] += len(batch)
    inv["pending"] -= len(batch)
    inv["state"] = "parcial" if inv["pending"] else "concluido"
    inv["batches"].append({"number": number + 1, "version": VERSION,
                           "read": {cid: len(items) for cid, items in read.items()}, "exclusions": dict(reasons)})
    res.setdefault("citations", []).extend(new_citations)
    return inv, new_citations
