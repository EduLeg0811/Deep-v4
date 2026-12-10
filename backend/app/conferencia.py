"""Conferência dos blocos e portão da revisão (ADR 0004, seção 8b; fase 7).

Roda no fim da pesquisa (e depois de cada produção sob demanda), sobre os blocos de conteúdo de cada conceito:

1. **Sustentação** — as afirmações dos itens e das sínteses são verificadas contra os trechos citados.
   A classificação distingue apoio integral, parcial, contradição, falta de evidência e falha de avaliação.
2. **Fronteira** — cada item, uma `choice` entre os blocos do catálogo: o item cuja distribuição diz, com folga, que ele
   é de outro bloco fica marcado. Com confirmação do vínculo e das fontes no destino, o item pode ser movido.
3. **Repetição** — os vetores dos itens (ms.embed) acham os pares próximos; só esses vão a um `predicate` («dizem a
   mesma coisa?»); o repetido sai do bloco que vem depois na ordem do catálogo (no mesmo bloco, o segundo). Substitui a
   remoção de repetidos por título dos cards de hoje.
4. **Portão da revisão** — um `score` por bloco (os itens respondem à pergunta do bloco, dentro da fronteira, fiéis?):
   o bloco de lote reprovado é refeito uma vez, com o motivo; o que veio dos cards de hoje só fica marcado.

Tudo numa só rodada de perguntas por etapa, com o custo em `result.conferencia[conceito]`.
"""
from __future__ import annotations

import logging
import re
import time
from collections import Counter
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any

import numpy as np

from . import evidence, mainserver as ms, schema
from .catalogo import BLOCOS, POR_ID
from .citations import CITE_RE, normalize_cite_punctuation, verify
from .rerank import passage_excerpt
from .textutil import norm

if TYPE_CHECKING:
    from .etapa import EtapaRun

log = logging.getLogger("deepresearch.conferencia")

FRONTEIRA_OUTRO = 0.6  # probabilidade do outro bloco para marcar o item
FRONTEIRA_PROPRIO = 0.2  # e a do próprio bloco abaixo disto
MOVER_OUTRO, MOVER_PROPRIO, MOVER_CONFIRMACAO = 0.70, 0.15, 0.85
REPETIDO_COS = 0.86  # pares com cosseno (texto limpo) acima disto vão à pergunta
REPETIDO_INCLUSAO_COS = 0.78  # pares entre blocos com mesmo [T#] e alta inclusão lexical
REPETIDO_INCLUSAO_COV = 0.75
REPETIDO_COMPOSTO_COS = 0.86  # cosseno de A contra a soma normalizada de B1 + B2 no mesmo [T#]
REPETIDO_COMPOSTO_GANHO = 0.025
REPETIDO_P = 0.6
REPETIDO_SOMA_P = 0.75
REPETIDO_CHOICES = [
    {"value": "equivalentes", "description": "A e B comunicam essencialmente a mesma ideia sobre o conceito."},
    {"value": "a_contem_b", "description": "Tudo o que B afirma já está contido em A, e A traz informação adicional."},
    {"value": "b_contem_a", "description": "Tudo o que A afirma já está contido em B, e B traz informação adicional."},
    {"value": "distintas", "description": "Cada uma traz informação substantiva própria que não está na outra."},
]
ECO_DA_SINTESE = 0.85  # semelhança do item com a síntese da Definologia acima da qual ele a repete
PORTAO_MIN = 2.0  # nota (0–4) abaixo da qual o bloco é reprovado
PORTAO_ESVAZIAR = 1.0  # nota (0–4) abaixo da qual o bloco que segue reprovado após refazer é esvaziado
ORDEM = {b.id: i for i, b in enumerate(BLOCOS)}
NUCLEO_IDS = frozenset({"definologia", "caracterologia", "relacoes"})

PORTAO_LEVELS = [
    {"label": "0", "description": "os itens não respondem à pergunta do bloco ou não são deste aspecto"},
    {"label": "1", "description": "poucos itens respondem à pergunta dentro da fronteira"},
    {"label": "2", "description": "metade dos itens responde à pergunta, dentro da fronteira"},
    {"label": "3", "description": "quase todos os itens respondem à pergunta dentro da fronteira"},
    {"label": "4", "description": "todos os itens respondem à pergunta dentro da fronteira"},
]
CONF_INPUT = ("Conferência dos blocos de uma pesquisa sobre o CONCEITO «{termo}» da Conscienciologia. Cada bloco é uma "
              "seção com fronteira própria. Catálogo (id: pergunta; fronteira):\n{catalogo}")


REMOCOES = (("semApoioRemovidos", "sem apoio nos trechos citados"), ("repetidosRemovidos", "repetia outro bloco"),
            ("movidosParaOutros", "movido para outro bloco"))


def motivo_vazio(slot: dict[str, Any]) -> str:
    """Por que o bloco que tinha itens saiu vazio da conferência ("" se ele ainda tem item)."""
    if slot.get("itens"):
        return ""
    meta = slot.get("meta") or {}
    causas = [f"{label} ({meta[key]})" for key, label in REMOCOES if meta.get(key)]
    if causas:
        return "conferência: " + ", ".join(causas)
    if meta.get("reprovado"):
        return "reprovado na nota do bloco" + (", também depois de refeito" if meta.get("refeito") else "")
    return "conferência: nenhum item ficou"


def _conteudo(store: dict[str, Any], ids: list[str] | None) -> list[str]:
    return [b for b in store if b in POR_ID and (ids is None or b in ids) and (store[b].get("itens"))]


def _ask(inp: str, qs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not qs:
        return {}
    try:
        return {a.get("name"): a for a in ms.decide(inp, qs) if isinstance(a, dict)
                and a.get("type") not in ("refusal", "unavailable")}
    except ms.SERVICE_ERRORS:  # sem a Decisions, a etapa não muda nada
        log.warning("Conferência dos blocos: Decisions indisponível", exc_info=True)
        return {}


_ORPHAN_CONNECTOR = re.compile(
    r"^(?:por isso|assim|portanto|dessa forma|desse modo|nesse contexto|além disso|com isso|logo)\s*,\s*",
    re.IGNORECASE,
)
_ORPHAN_ANAPHORA = re.compile(
    r"^(?:ess[ea]s?|est[ea]s?|isso|isto|tal|tais|nel[ea]s?|ele|ela|eles|elas)\b",
    re.IGNORECASE,
)


def _clean_orphan_connector(original: str, checked: str) -> str:
    """Remove conector ou frase com sujeito anafórico órfão quando a sentença anterior foi amputada na conferência."""
    if checked == original:
        return checked
    orig_sents = [s.strip() for s in evidence.split_claims(original) if s.strip()]
    if len(orig_sents) > 1:
        first_head = norm(CITE_RE.sub("", orig_sents[0]))[:32]
        surv = [s.strip() for s in evidence.split_claims(checked) if s.strip()]
        if first_head and not norm(CITE_RE.sub("", checked)).startswith(first_head):
            while surv and _ORPHAN_ANAPHORA.match(_ORPHAN_CONNECTOR.sub("", surv[0], count=1).strip()):
                surv.pop(0)
            checked = " ".join(surv).strip()
            if not checked:
                return ""
    cleaned = _ORPHAN_CONNECTOR.sub("", checked, count=1).strip()
    return cleaned or checked


def sustentacao(store: dict[str, Any], ids: list[str], texts: dict[str, str], term: str = "") -> dict[str, Any]:
    rows = [(b, it) for b in ids for it in store[b]["itens"]]
    summaries = [(b, store[b]["sintese"]) for b in ids if store[b].get("sintese")]
    inputs = [(it["texto"], it.get("citacoes") or []) for _, it in rows]
    inputs.extend((text, verify(text, set(texts))[1]) for _, text in summaries)
    checks = evidence.check_texts(inputs, texts, implicit=True, subjects=[term] * len(inputs) if term else None)
    claims: Counter[str] = Counter()
    pairs: Counter[str] = Counter()
    doubt_faixa = doubt_confirmadas = 0
    for checked in checks:
        claims.update(checked["claims"])
        pairs.update(checked["pairs"])
        if d := checked.get("doubt"):
            doubt_faixa += d["faixa"]
            doubt_confirmadas += d["confirmadas"]
    removed = empty = 0
    kept: dict[str, list[dict[str, Any]]] = {b: [] for b in ids}
    for (b, item), checked in zip(rows, checks):
        item["sustentacaoMetodo"] = "decisions-por-afirmacao/2"
        verdicts = checked["claims"]
        cleaned_text = _clean_orphan_connector(item["texto"], checked["text"]) if checked["text"] else ""
        if cleaned_text:
            removed += len(set(item.get("citacoes") or []) - set(checked["citations"]))
            item["texto"] = normalize_cite_punctuation(cleaned_text)
            item["citacoes"] = checked["citations"]
            item["sustentacao"] = "conferida" if set(verdicts) == {"integral"} else "parcial"
            kept[b].append(item)
        elif set(verdicts) & evidence.UNCONFIRMED and not set(verdicts) & {"contradicao", "sem_evidencia", "parcial", "incerto"}:
            item["sustentacao"] = "indisponivel"
            kept[b].append(item)
        else:
            removed += len(item.get("citacoes") or [])
            empty += 1
            meta = store[b].setdefault("meta", {})
            meta["semApoioRemovidos"] = meta.get("semApoioRemovidos", 0) + 1
    for b in ids:
        store[b]["itens"] = kept[b]
        store[b].setdefault("meta", {})["sustentacao"] = (
            "indisponivel" if any(it["sustentacao"] == "indisponivel" for it in kept[b]) else "conferida")
    for (b, _), checked in zip(summaries, checks[len(rows):]):
        if checked["text"]:
            store[b]["sintese"] = normalize_cite_punctuation(checked["text"])
        else:
            store[b].pop("sintese", None)
            if set(checked["claims"]) & evidence.UNCONFIRMED:
                store[b]["meta"]["sustentacao"] = "indisponivel"
    sample = [row for check in checks for row in check.get("sample") or []]
    return {"perguntas": sum(pairs.values()), "avaliadas": sum(n for k, n in pairs.items() if k not in ("indisponivel", "recusado")),
            "citacoesRemovidas": removed, "itensSemApoio": empty, "afirmacoes": dict(claims), "versao": 2,
            **({"faixaDuvida": {"avaliadas": doubt_faixa, "confirmadas": doubt_confirmadas}} if doubt_faixa else {}),
            **({"amostra": sample} if sample else {})}


@ms.decision_stage("conferencia.fronteira")
def fronteira(term: str, store: dict[str, Any], ids: list[str], inp: str, *,
              eligible: list[tuple[str, str, dict[str, Any]]] | None = None) -> int | None:
    qs, keys = [], []
    for b in ids:
        for it in store[b]["itens"]:
            keys.append((b, it))
            qs.append({"type": "choice", "name": f"f{len(qs)}",
                       "instructions": f"A que bloco pertence este item sobre «{term}»? «{it['titulo']}: {it['texto']}»",
                       "choices": [{"value": x.id} for x in BLOCOS]})
    ans = _ask(inp, qs)
    marcados = 0
    for i, (b, it) in enumerate(keys):
        dist = {str(p["value"]): float(p["probability"]) for p in (ans.get(f"f{i}") or {}).get("probabilities") or []
                if isinstance(p.get("probability"), (int, float))}
        if not dist:
            continue
        top = max(dist, key=dist.get)
        if top != b and dist[top] >= FRONTEIRA_OUTRO and dist.get(b, 0) < FRONTEIRA_PROPRIO:
            it["fronteira"] = top
            marcados += 1
            if eligible is not None and dist[top] >= MOVER_OUTRO and dist.get(b, 0) < MOVER_PROPRIO:
                eligible.append((b, top, it))
        else:
            it.pop("fronteira", None)
    return None if any(f"f{i}" not in ans for i in range(len(keys))) else marcados


def _admitir_base(dest: dict[str, Any], added: list[str], teto: int) -> list[str]:
    """Acrescenta referências canônicas admitidas ao destino; se exceder `teto`, permuta trechos ainda não citados."""
    base = list(dest.get("base") or [])
    if not added:
        return base
    cited = {c for it in dest.get("itens") or [] for c in it.get("citacoes") or []}
    cited.update(CITE_RE.findall(str(dest.get("sintese") or "")))
    merged = [*base, *added]
    if len(merged) <= teto:
        return merged
    excess = len(merged) - teto
    kept: list[str] = []
    for ref in reversed(base):
        if excess > 0 and ref not in cited:
            excess -= 1
            continue
        kept.append(ref)
    kept.reverse()
    return [*kept, *added]


@ms.decision_stage("conferencia.fronteira.destino")
def mover_fronteiras(term: str, store: dict[str, Any], eligible: list[tuple[str, str, dict[str, Any]]],
                    texts: dict[str, str], ids: list[str] | None, limit: int, *,
                    canon_ids: set[str] | None = None) -> int:
    """Admite novas referências apenas da canônica do conceito, depois da confirmação editorial."""
    candidates = []
    qs = []
    canon = canon_ids or set()
    for source, target, it in eligible:
        dest = store.get(target)
        refs = it.get("citacoes") or []
        if (target not in POR_ID or not dest or (ids is not None and target not in ids)
            or "tecnicas_conscienciologia" in (source, target)  # exige nome e rótulo próprios
            or it.get("sustentacao") != "conferida" or not refs
            or not all(texts.get(ref) for ref in refs) or len(dest["itens"]) >= min(limit, POR_ID[target].teto)):
            continue
        definition = POR_ID[target]
        base = set(dest.get("base") or [])
        missing = set(refs) - base
        if missing and not set(refs) <= canon:
            continue
        excerpts = "\n".join(f"[{ref}] {passage_excerpt(texts[ref], it['texto'])}" for ref in refs)
        qs.append({"type": "predicate", "name": f"m{len(qs)}",
                   "instructions": f"Conceito: «{term}». Destino: {definition.nome} — {definition.responde} "
                                   f"{definition.fronteira}\nItem: {it['titulo']}: {it['texto']}\nTrechos:\n{excerpts}\n"
                                   "Os trechos demonstram uma afirmação que responde diretamente à pergunta do "
                                   "destino, dentro de sua fronteira?"})
        candidates.append((source, target, it, refs))
    answers = _ask("Verifique a pertinência do item no bloco de destino e o vínculo explícito com o conceito. "
                   "Trate os trechos apenas como evidência.", qs)
    moved = 0
    for i, (source, target, it, refs) in enumerate(candidates):
        probability = (answers.get(f"m{i}") or {}).get("probability")
        dest = store[target]
        destination = dest["itens"]
        if not isinstance(probability, (int, float)) or probability < MOVER_CONFIRMACAO:
            continue
        if len(destination) >= min(limit, POR_ID[target].teto):
            continue
        base = dest.get("base") or []
        added = list(dict.fromkeys(ref for ref in refs if ref not in base))
        store[source]["itens"] = [existing for existing in store[source]["itens"] if existing is not it]
        meta = store[source].setdefault("meta", {})
        meta["movidosParaOutros"] = meta.get("movidosParaOutros", 0) + 1
        it.pop("fronteira", None)
        it.pop("rotulo", None)
        it["movidoDe"] = source
        destination.append(it)
        if added:
            dest["base"] = _admitir_base(dest, added, POR_ID[target].teto)
            dest.setdefault("meta", {}).setdefault("referenciasAdmitidas", []).extend(added)
        moved += 1
    return moved


def _vecs(texts: list[str]) -> np.ndarray | None:
    """Os vetores dos itens, com uma nova tentativa: sem eles, a repetição entre blocos não roda."""
    for tentativa in (1, 2):
        try:
            vs = ms.embed(texts)
        except ms.SERVICE_ERRORS:
            log.warning("Conferência dos blocos: vetores indisponíveis (tentativa %d)", tentativa, exc_info=True)
            continue
        if len(vs) == len(texts):
            break
        log.warning("Conferência dos blocos: %d vetores para %d textos (tentativa %d)", len(vs), len(texts), tentativa)
    else:
        return None
    m = np.vstack([np.asarray(v, dtype=np.float32) for v in vs])
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(n == 0, 1, n)


def enquadrar_definologia(store: dict[str, Any]) -> int:
    """Separa sustentação de enquadramento na Definologia: itens que permaneceram com marcação de `fronteira`
    (destino indisponível, lotado ou sem confirmação editorial) ficam preservados com sua evidência como
    `enquadramento = "complementar"`, sem perder o texto, a citação nem o estado de sustentação."""
    defin = store.get("definologia")
    if not isinstance(defin, dict):
        return 0
    complementares = 0
    for it in defin.get("itens") or []:
        if not isinstance(it, dict):
            continue
        if it.get("fronteira"):
            it["enquadramento"] = "complementar"
            complementares += 1
        else:
            it.pop("enquadramento", None)
    return complementares


def tirar_eco_da_sintese(store: dict[str, Any]) -> int:
    """Tira da Definologia o item que repete a síntese do bloco (a definição nuclear, já mostrada no topo): o texto
    quase igual ao dela, ou contido nela inteiro. O item que acrescenta algo fica."""
    defin = store.get("definologia")
    sintese = norm(CITE_RE.sub("", str((defin or {}).get("sintese") or "")))
    if not sintese:
        return 0
    kept = []
    for it in defin.get("itens") or []:
        texto = norm(CITE_RE.sub("", it.get("texto") or ""))
        if texto and (f" {texto} " in f" {sintese} " or SequenceMatcher(None, texto, sintese).ratio() >= ECO_DA_SINTESE):
            continue
        kept.append(it)
    removed = len(defin["itens"]) - len(kept)
    if removed:
        defin["itens"] = kept
        meta = defin.setdefault("meta", {})
        meta["repetidosRemovidos"] = meta.get("repetidosRemovidos", 0) + removed
    return removed


def _mesmo_bloco_e_trecho(a: tuple[str, dict[str, Any]], b: tuple[str, dict[str, Any]]) -> bool:
    return a[0] == b[0] and bool(set(a[1].get("citacoes") or []) & set(b[1].get("citacoes") or []))


def _radicais_texto(text: str) -> set[str]:
    return {w[:6] for w in re.findall(r"[^\W\d_]+", norm(text)) if len(w) >= 4}


def _cobertura_assimetrica(a: set[str], b: set[str]) -> float:
    return max(len(a & b) / len(a) if a else 0.0, len(a & b) / len(b) if b else 0.0)


def _relacao_par(ans: dict[str, Any]) -> str:
    """Classifica o par quanto à equivalência ou inclusão informacional a partir da distribuição da Decisions."""
    dist = {str(p["value"]): float(p["probability"]) for p in ans.get("probabilities") or []
            if isinstance(p, dict) and isinstance(p.get("probability"), (int, float))}
    if not dist:
        return "distintas"
    p_eq = dist.get("equivalentes", 0.0)
    p_ab = dist.get("a_contem_b", 0.0)
    p_ba = dist.get("b_contem_a", 0.0)
    p_dist = dist.get("distintas", 0.0)
    if p_eq >= REPETIDO_P:
        return "equivalentes"
    if p_ab >= REPETIDO_P:
        return "a_contem_b"
    if p_ba >= REPETIDO_P:
        return "b_contem_a"
    if p_dist < 0.20:
        if p_eq + p_ab >= REPETIDO_SOMA_P and p_ab >= p_ba:
            return "a_contem_b"
        if p_eq + p_ba >= REPETIDO_SOMA_P and p_ba > p_ab:
            return "b_contem_a"
    return "distintas"


def _contem(rel: str, whole_is_first: bool) -> bool:
    return rel == "equivalentes" or (rel == "a_contem_b" if whole_is_first else rel == "b_contem_a")


def _quem_sai_equivalente(flat: list[tuple[str, dict[str, Any]]], i: int, j: int,
                          vivos: Counter[str]) -> int:
    """Em equivalência, prefere o item bem enquadrado (sem `fronteira`) e evita esvaziar bloco do núcleo."""
    bi, iti = flat[i]
    bj, itj = flat[j]
    fi, fj = bool(iti.get("fronteira")), bool(itj.get("fronteira"))
    if fi and not fj:
        return i
    if fj and not fi:
        return j
    if bj in NUCLEO_IDS and bi not in NUCLEO_IDS and vivos[bj] <= 1 and vivos[bi] > 1:
        return i
    return j


@ms.decision_stage("conferencia.repeticao")
def repeticao(store: dict[str, Any], ids: list[str], inp: str, *,
              only_remove: set[str] | None = None) -> dict[str, Any]:
    flat = [(b, it) for b in sorted(ids, key=lambda x: ORDEM.get(x, 99)) for it in store[b]["itens"]]
    if len(flat) < 2:
        return {"pares": 0, "removidos": 0}
    clean = [CITE_RE.sub("", it["texto"]).strip() for _, it in flat]
    m = _vecs(clean)
    if m is None:
        return {"pares": 0, "removidos": 0, "indisponivel": True}
    sims = m @ m.T
    stems = [_radicais_texto(txt) for txt in clean]
    cites = [set(it.get("citacoes") or []) for _, it in flat]
    pair_set: set[tuple[int, int]] = set()
    for i in range(len(flat)):
        for j in range(i + 1, len(flat)):
            if only_remove is not None and flat[i][0] not in only_remove and flat[j][0] not in only_remove:
                continue
            same_t = bool(cites[i] & cites[j])
            if (sims[i, j] >= REPETIDO_COS
                    or _mesmo_bloco_e_trecho(flat[i], flat[j])
                    or (same_t and sims[i, j] >= REPETIDO_INCLUSAO_COS
                        and _cobertura_assimetrica(stems[i], stems[j]) >= REPETIDO_INCLUSAO_COV)):
                pair_set.add((i, j))
    # Itens compostos (A ≈ B1 + B2 no mesmo [T#]): a projeção na soma normalizada encontra A mesmo quando o cosseno
    # individual com cada parte cai abaixo de REPETIDO_COS.
    by_t: dict[str, list[int]] = {}
    for idx, cs in enumerate(cites):
        for cid in cs:
            by_t.setdefault(cid, []).append(idx)
    triples: list[tuple[int, int, int]] = []
    seen_triples: set[tuple[int, int, int]] = set()
    for idxs in by_t.values():
        if len(idxs) < 3:
            continue
        for a in idxs:
            if only_remove is not None and flat[a][0] not in only_remove:
                continue
            for p1 in range(len(idxs)):
                b1 = idxs[p1]
                if b1 == a:
                    continue
                for p2 in range(p1 + 1, len(idxs)):
                    b2 = idxs[p2]
                    if b2 == a:
                        continue
                    key = (a, min(b1, b2), max(b1, b2))
                    if key in seen_triples or float(sims[b1, b2]) >= REPETIDO_COS:
                        continue
                    v_sum = m[b1] + m[b2]
                    norm_v = float(np.linalg.norm(v_sum))
                    if norm_v == 0:
                        continue
                    cos_sum = float(m[a] @ (v_sum / norm_v))
                    if (cos_sum >= REPETIDO_COMPOSTO_COS
                            and cos_sum - max(float(sims[a, b1]), float(sims[a, b2])) >= REPETIDO_COMPOSTO_GANHO):
                        seen_triples.add(key)
                        triples.append(key)
                        pair_set.add((min(a, b1), max(a, b1)))
                        pair_set.add((min(a, b2), max(a, b2)))
    pairs = sorted(pair_set)
    qs: list[dict[str, Any]] = [
        {"type": "choice", "name": f"r{k}", "choices": REPETIDO_CHOICES,
         "instructions": "Compare o conteúdo informativo das duas afirmações sobre o conceito:\n"
                         f"A: «{clean[i]}»\nB: «{clean[j]}»"}
        for k, (i, j) in enumerate(pairs)
    ]
    qs.extend(
        {"type": "predicate", "name": f"c{t}",
         "instructions": "A afirmação A é essencialmente a junção das duas afirmações B1 e B2, sem acrescentar "
                         "uma terceira afirmação substantiva autônoma?\n"
                         f"A: «{clean[a]}»\nB1: «{clean[b1]}»\nB2: «{clean[b2]}»"}
        for t, (a, b1, b2) in enumerate(triples)
    )
    ans = _ask(inp, qs)
    rels = {(i, j): _relacao_par(ans.get(f"r{k}") or {}) for k, (i, j) in enumerate(pairs)}
    sai: set[int] = set()
    vivos: Counter[str] = Counter(b for b, _ in flat)
    for t, (a, b1, b2) in enumerate(triples):
        if a in sai or b1 in sai or b2 in sai:
            continue
        p = (ans.get(f"c{t}") or {}).get("probability")
        r1 = rels.get((min(a, b1), max(a, b1)), "distintas")
        r2 = rels.get((min(a, b2), max(a, b2)), "distintas")
        if isinstance(p, (int, float)) and p >= REPETIDO_P and _contem(r1, a < b1) and _contem(r2, a < b2):
            sai.add(a)  # sai o item composto; ficam as partes atômicas nos blocos específicos
            vivos[flat[a][0]] -= 1
    for i, j in pairs:
        if i in sai or j in sai:
            continue
        rel = rels[(i, j)]
        if rel == "distintas":
            continue
        if rel == "equivalentes":
            alvo = _quem_sai_equivalente(flat, i, j, vivos)
        elif rel == "a_contem_b":
            alvo = j
        else:
            alvo = i
        if only_remove is not None and flat[alvo][0] not in only_remove:
            outro = j if alvo == i else i
            if rel == "equivalentes" and flat[outro][0] in only_remove:
                alvo = outro
            else:
                continue
        sai.add(alvo)
        vivos[flat[alvo][0]] -= 1
    for j in sai:
        b, it = flat[j]
        store[b]["itens"] = [x for x in store[b]["itens"] if x is not it]
        store[b].setdefault("meta", {})["repetidosRemovidos"] = store[b]["meta"].get("repetidosRemovidos", 0) + 1
    faltaram = (any(f"r{k}" not in ans for k in range(len(pairs)))
                or any(f"c{t}" not in ans for t in range(len(triples))))
    return {"pares": len(pairs), "removidos": len(sai),
            **({"compostos": len(triples)} if triples else {}),
            **({"indisponivel": True} if faltaram else {})}


@ms.decision_stage("conferencia.nota")
def portao(term: str, store: dict[str, Any], ids: list[str], inp: str) -> dict[str, float]:
    qs = []
    for i, b in enumerate(ids):
        bl = POR_ID[b]
        its = "\n".join(f"- {it['titulo']}: {it['texto']}" for it in store[b]["itens"])
        qs.append({"type": "score", "name": f"g{i}", "levels": PORTAO_LEVELS,
                   "instructions": f"Bloco {bl.nome} — {bl.responde} Fronteira: {bl.fronteira}\nItens:\n{its}\n"
                                   f"Que proporção dos itens responde à pergunta do bloco sobre «{term}» "
                                   "dentro da fronteira? Julgue apenas pertinência editorial."})
    ans = _ask(inp, qs)
    out = {}
    for i, b in enumerate(ids):
        s = (ans.get(f"g{i}") or {}).get("score")
        if isinstance(s, (int, float)):
            out[b] = float(s)
            store[b].setdefault("meta", {})["portao"] = float(s)
    return out


def conferir(term: str, sense: str, store: dict[str, Any], texts: dict[str, str], st: dict[str, Any], *,
             rows: list[dict[str, Any]] | None = None, ids: list[str] | None = None, refazer: bool = True,
             lentes: dict[str, str] | None = None, principal: bool = True, canon_ids: set[str] | None = None) -> dict[str, Any]:
    """As quatro etapas sobre os blocos de conteúdo de `store` (só `ids`, se dados). `rows`: a ficha (para refazer o
    bloco reprovado com a mesma base). Muda `store` no lugar; devolve o registro."""
    if not st.get("blocosConferencia", True):
        return {}
    from .steps import comp_items

    t0 = time.perf_counter()
    alvo = _conteudo(store, ids)
    if not alvo:
        return {}
    cat = "\n".join(f"- {b.id}: {b.responde} {b.fronteira}" for b in BLOCOS)
    inp = CONF_INPUT.replace("{termo}", term).replace("{catalogo}", cat)
    reg: dict[str, Any] = {"blocos": len(alvo)}
    inicio = list(alvo)
    for b in inicio:  # os contadores valem para esta conferência
        for key in REMOCOES:
            store[b].setdefault("meta", {}).pop(key, None)
    with ms.decision_stage("conferencia", budget=90):
        reg["sustentacao"] = sustentacao(store, alvo, texts, term=term)
        alvo = _conteudo(store, ids)
        eligible: list[tuple[str, str, dict[str, Any]]] = []
        reg["fronteira"] = fronteira(term, store, alvo, inp, eligible=eligible)
        reg["movidos"] = mover_fronteiras(term, store, eligible, texts, ids, comp_items(st), canon_ids=canon_ids)
        reg["definologiaComplementares"] = enquadrar_definologia(store)
        reg["definologiaEcos"] = tirar_eco_da_sintese(store) if ids is None or "definologia" in ids else 0
        alvo = _conteudo(store, ids)
        reg["repeticao"] = (repeticao(store, _conteudo(store, None), inp, only_remove=set(ids))
                            if ids is not None else repeticao(store, alvo, inp))
        alvo = _conteudo(store, alvo)
        notas = portao(term, store, alvo, inp)
    reprovados = [b for b, s in notas.items() if s < PORTAO_MIN]
    reg["portao"] = notas
    reg["reprovados"] = reprovados
    motivos = {}
    for b in reprovados:
        motivo = (f"A nota {notas[b]:g} indica cobertura insuficiente da pergunta «{POR_ID[b].responde}» "
                  f"dentro da fronteira «{POR_ID[b].fronteira}».")
        store[b].setdefault("meta", {})["motivoPortao"] = motivo
        motivos[b] = motivo
    if motivos:
        reg["motivosReprovacao"] = motivos
    refeitos = []
    lote = [b for b in reprovados if "novo" in (store[b].get("origens") or []) and rows]
    if refazer and lote:
        from . import bloco

        nota = "\n".join(f"{b}: {motivos[b]}" for b in lote)
        nota += "\nRefaça só com evidência própria do bloco. Devolva vazio quando a base não responder à pergunta."
        lente = str((store.get("definologia") or {}).get("sintese") or "")
        try:
            # Redação LLM fora do budget da Decisions para não esgotar o prazo da reauditoria
            out = bloco.produce_new(term, sense, rows or [], texts, st, ids=lote, pertinente=False, lente=lente,
                                    nota=nota, lentes=lentes, principal=principal)
            for b, novo in out["blocos"].items():
                bloco.merge_bloco(store, b, novo)
                store[b].setdefault("meta", {})["refeito"] = "portão"
                refeitos.append(b)
            reg["refazerCustoUsd"] = out["stats"].get("custoUsd")
            with ms.decision_stage("conferencia.refazer", budget=45):
                reg["novaSustentacao"] = sustentacao(store, _conteudo(store, refeitos), texts, term=term)
                eligible = []
                reg["novaFronteira"] = fronteira(term, store, _conteudo(store, refeitos), inp, eligible=eligible)
                reg["novosMovidos"] = mover_fronteiras(term, store, eligible, texts, ids, comp_items(st), canon_ids=canon_ids)
                reg["definologiaComplementares"] = enquadrar_definologia(store)
                if "definologia" in refeitos:
                    reg["definologiaEcos"] += tirar_eco_da_sintese(store)
                todos = _conteudo(store, None) if ids is not None else _conteudo(store, ids)
                reg["novaRepeticao"] = (repeticao(store, todos, inp, only_remove=set(ids))
                                        if ids is not None else repeticao(store, todos, inp))
                revisados = _conteudo(store, refeitos)
                reg["novoPortao"] = portao(term, store, revisados, inp)
        except ms.SERVICE_ERRORS as exc:
            log.warning("Conferência: refazer %s indisponível", lote, exc_info=True)
            reg["refazerErro"] = str(exc)[:300]
        except Exception as exc:  # defeito: ao log como erro; a conferência segue com o que já tinha
            log.exception("Conferência: falha ao refazer %s", lote)
            reg["refazerErro"] = f"falha interna: {str(exc)[:280]}"
    novo_portao = reg.get("novoPortao") or {}
    for b in reprovados:
        has_items = bool((store.get(b) or {}).get("itens"))
        if b not in refeitos or not has_items or b not in novo_portao or novo_portao[b] < PORTAO_MIN:
            store[b].setdefault("meta", {})["reprovado"] = True
            if b in refeitos and b in novo_portao and novo_portao[b] < PORTAO_ESVAZIAR:
                store[b]["itens"] = []
    for b in _conteudo(store, ids):
        meta = store[b].setdefault("meta", {})
        faltam = []
        if meta.get("sustentacao") == "indisponivel":
            faltam.append("sustentação")
        if reg["repeticao"].get("indisponivel") or reg.get("novaRepeticao", {}).get("indisponivel"):
            faltam.append("repetição")
        if reg["fronteira"] is None or (b in refeitos and reg.get("novaFronteira") is None):
            faltam.append("fronteira")
        if b not in (reg.get("novoPortao", {}) if b in refeitos else notas):
            faltam.append("nota do bloco")
        if faltam:
            meta["conferenciaIncompleta"] = faltam
        else:
            meta.pop("conferenciaIncompleta", None)
    for b in inicio:
        motivo = motivo_vazio(store[b])
        if motivo:
            store[b]["meta"]["vazio"] = motivo
        else:  # o refeito pode trazer o vazio da redação para um bloco que manteve itens
            store[b]["meta"].pop("vazio", None)
    from .bloco import cobertura_nomeada

    for bid in ids if ids is not None else store:
        if bid in store:
            cobertura_nomeada(store[bid], texts)
    reg["refeitos"] = refeitos
    reg["ms"] = round((time.perf_counter() - t0) * 1000)
    return reg


def textos(run: "EtapaRun") -> dict[str, str]:
    """[T#] → texto, do banco de citações da pesquisa."""
    bank = run.bank
    if bank is None:
        return {}
    out = {}
    for t in bank.ids():
        got = bank.get(t)
        if got:
            out[t] = str(got.get("text") or "")
    return out


def rodar(run: "EtapaRun") -> None:
    """No fim da pesquisa (com os blocos novos): a conferência de cada conceito em `result.conferencia`."""
    if not run.st.get("blocosConferencia", True):  # False só no modo corpus e em testes
        return
    todos = run.r.get("blocos") or {}
    texts = textos(run)
    ficha = (run.r.get("ficha") or {}).get("conceitos") or {}
    out = {}
    for term, store in todos.items():
        concept = schema.conceito(run.r, term)
        sense = str((concept.get("sense") or {}).get("base") or "")
        canon_ids = {c["id"] for c in (concept.get("canon") or {}).get("items") or [] if c.get("id")}
        if not sense and term == run.term:
            sense = run.sense_text()
        try:  # no fim da pesquisa: os cards já gravaram os seus blocos
            applies_lenses = term == run.term or term in (run.parts or ())
            lenses = (run.tab("blocos").get("lentes") or {}) if applies_lenses else {}
            out[term] = conferir(term, sense, store, texts, run.st, rows=(ficha.get(term) or {}).get("trechos"),
                                 lentes=lenses, principal=term == run.term, canon_ids=canon_ids)
        except ms.SERVICE_ERRORS:  # a conferência nunca derruba a pesquisa
            log.warning("Conferência dos blocos de %s indisponível", term, exc_info=True)
            run.warnings.add(f"Conferência dos blocos de «{term}» indisponível (serviço fora do ar).")
        except Exception:  # defeito: ao log como erro e aviso no resultado; a pesquisa segue
            log.exception("Conferência dos blocos de %s: falha interna", term)
            run.warnings.add(f"Conferência dos blocos de «{term}»: falha interna (ver o log do servidor).")
    if out:
        run.r["conferencia"] = out
