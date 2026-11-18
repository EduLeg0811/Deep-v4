"""Blocos em JSON (ADR 0004, fase 4): o formato comum, os adaptadores dos cards de hoje e o produtor dos blocos novos.

Formato comum de um bloco (`result.blocos[conceito][bloco]`):

    {"bloco": id, "nome": …, "itens": [{"titulo", "texto", "tipo", "citacoes", "rotulo"?, "origem"}],
     "sintese"?: …, "base": [T#…], "fraca": bool, "origens": [card ou «novo»], "meta": {…}}

- `tipo` ∈ definicao, descricao, orientacao, interpretacao; `citacoes`: os [T#] do item, conferidos contra o banco da
  pesquisa (os blocos novos: contra a base do próprio bloco); item sem citação válida sai.
- **4a** (`capture`): os cards de conteúdo que já pedem JSON ao LLM guardam esse JSON (`_json` no payload); aqui ele
  vira bloco, sem chamada nova. Vários cards podem alimentar o mesmo bloco (Campos: as analogias e as Especialidades;
  os Descritores se dividem pelo tipo).
- **4b** (`produce_new`): os blocos que ainda não têm card, redigidos em lotes (os do catálogo) a partir da base que a
  ficha do trecho (fase 3, em sombra) dá a cada bloco. Só com o Ajuste `blocosNovos`; nada disso vai para a tela.
"""
from __future__ import annotations

import json
import re
import time
from typing import TYPE_CHECKING, Any

from . import mainserver as ms
from .catalogo import POR_ID
from .citations import verify
from .config import DEFAULTS, effort_for, usage_cost

if TYPE_CHECKING:
    from .research import ResearchRun

TIPOS_ITEM = ("definicao", "descricao", "orientacao", "interpretacao")
INTERPRETACAO_MAX = 2
_CITE = re.compile(r"\[(T\d+)\]")


def on(st: dict[str, Any]) -> bool:
    """Os blocos novos (e a ficha que lhes dá a base): o Ajuste `blocosNovos` ou a aba «Compreensão (blocos)» marcada
    no Ajuste «Abas» (fase 6; sem `tabs`, as pesquisas e clientes antigos, não liga)."""
    return bool(st.get("blocosNovos") or "blocos" in (st.get("tabs") or []))


def _cap(s: Any) -> str:
    s = str(s or "").strip().rstrip(":")
    return s[:1].upper() + s[1:]


def item(titulo: Any, texto: Any, tipo: str, origem: str, valid: set[str] | None, rotulo: Any = "") -> dict | None:
    """Um item no formato comum, com as citações conferidas; None se ficar sem citação válida (ou sem texto)."""
    text = str(texto or "").strip()
    if valid is not None:
        text, cited, _ = verify(text, valid)
    else:
        cited = _CITE.findall(text)
    if not text or not cited:
        return None
    out = {"titulo": _cap(titulo), "texto": text, "tipo": tipo if tipo in TIPOS_ITEM else "descricao",
           "citacoes": list(dict.fromkeys(cited)), "origem": origem}
    if str(rotulo or "").strip():
        out["rotulo"] = str(rotulo).strip()
    return out


# -- 4a: o JSON de cada card de hoje → (bloco, item) -------------------------------------------------------------
def _from_card(key: str, data: dict[str, Any], valid: set[str] | None) -> list[tuple[str, dict[str, Any]]]:
    rows: list[tuple[str, dict[str, Any] | None]] = []
    its = data.get("itens") or []
    if key == "casuistica":
        rows = [("exemplologia", item(x.get("caso"), x.get("explicacao"), "descricao", key, valid)) for x in its]
    elif key == "autopesquisa":
        rows = [("autopesquisa", item(x.get("criterio"), x.get("pergunta"), "orientacao", key, valid)) for x in its]
    elif key == "descritores":
        dest = {"Definicional": ("definologia", "definicao"), "Qualificador": ("caracterologia", "descricao"),
                "Funcional": ("caracterologia", "descricao"), "Axiológico": ("cosmoeticologia", "descricao")}
        for x in its:
            b, tipo = dest.get(str(x.get("tipo")), ("caracterologia", "descricao"))
            rot = {"Qualificador": "qualificador", "Funcional": "função"}.get(str(x.get("tipo")), "")
            rows.append((b, item(x.get("descritor"), x.get("explicacao"), tipo, key, valid, rot)))
    elif key == "desambiguacao":
        for ac in data.get("acepcoes") or []:
            for t in (ac.get("termos") or [])[1:]:  # o primeiro é o próprio termo consultado
                txt = " ".join(x for x in (str(t.get("nao_e") or "").strip(), str(t.get("diferenca") or "").strip()) if x)
                rows.append(("desambiguacao", item(t.get("termo"), txt, "descricao", key, valid, t.get("termo"))))
    elif key == "especialidades":
        for x in data.get("areas") or []:
            rows.append(("campos", item(x.get("area"), x.get("explicacao"), "descricao", key, valid, "externo")))
    elif key in ("analogias_atributos", "analogias_parafatos", "analogias_campos", "analogias_antagonicos"):
        for x in its:
            tipo = str(x.get("tipo") or "")
            if key == "analogias_atributos":
                b, rot = "atributologia", {"predispoe": "exige", "decorre": "desenvolve"}.get(tipo, "")
            elif key == "analogias_parafatos":
                b, rot = "parafatologia", ""
            elif key == "analogias_campos":
                b, rot = "campos", _cap(x.get("termo"))
            else:  # o que bloqueia sai da Antonimologia (catálogo): uma condição que impede, na Criteriologia
                b, rot = ("criteriologia", "impede") if tipo == "bloqueia" else ("antonimologia", "")
            rows.append((b, item(x.get("termo"), x.get("explicacao"), "descricao", key, valid, rot)))
    return [(b, it) for b, it in rows if it is not None]


def _slot(store: dict[str, Any], bid: str) -> dict[str, Any]:
    b = POR_ID.get(bid)
    return store.setdefault(bid, {"bloco": bid, "nome": b.nome if b else bid, "itens": [], "base": [], "fraca": False,
                                  "origens": [], "meta": {}})


# os cards que saem em Markdown simples («- **Termo:** explicação [T#]»): o bloco lê as linhas do conteúdo
MD_CARDS = frozenset({"analogias_campos", "analogias_parafatos"})
_MD_ITEM = re.compile(r"^\s*[-*]\s+\*\*(.+?):?\*\*:?\s*(.+)$", re.M)


# -- 6d: os blocos de língua e de apoio (sem itens nem citações conferidas: o texto do card de hoje, em Markdown) ----
EXTRA: dict[str, tuple[str, str]] = {
    "definicao_lexicografica": ("Definição lexicográfica", "lingua"), "etimologia": ("Etimologia", "lingua"),
    "etimologia_cons": ("Etimologia conscienciológica", "lingua"), "sinonimia": ("Sinonímia", "lingua"),
    "traducao": ("Tradução", "lingua"), "cognatos": ("Cognatos", "lingua"),
    "sinonimologia": ("Sinonimologia", "conteudo"),
    "verbetes_afins": ("Verbetes afins", "apoio"), "pensatas_afins": ("Pensatas afins", "apoio"),
}
MD_BLOCOS = frozenset({"definicao_lexicografica", "etimologia", "sinonimia", "traducao", "cognatos", "sinonimologia"})
APOIO_MAX = 10


def _md_slot(store: dict[str, Any], bid: str, text: str, origem: str) -> None:
    nome, tipo = EXTRA[bid]
    store[bid] = {"bloco": bid, "nome": nome, "tipo": tipo, "markdown": text.strip(), "itens": [], "base": [],
                  "fraca": False, "origens": [origem], "meta": {}}


def capture(run: "ResearchRun", term: str, key: str, payload: dict[str, Any]) -> None:
    """4a: tira o JSON do payload do card (`_json`, que não vai para a tela) e o junta aos blocos do conceito. 6d: os
    cards de língua (e a Sinonimologia) entram como bloco em Markdown."""
    if key in MD_BLOCOS and not payload.get("error") and str(payload.get("content") or "").strip():
        with run.feed_lock:
            _md_slot(run.r.setdefault("blocos", {}).setdefault(term, {}), key, str(payload["content"]), key)
    data = payload.pop("_json", None)
    if data is None and key in MD_CARDS and not payload.get("error"):
        data = {"itens": [{"termo": m.group(1), "explicacao": m.group(2)}
                          for m in _MD_ITEM.finditer(str(payload.get("content") or ""))]}
    if not isinstance(data, dict) or payload.get("error"):
        return
    try:
        valid = run.bank.ids() if getattr(run, "bank", None) is not None else None
        rows = _from_card(key, data, valid)
    except Exception:  # noqa: BLE001 — o bloco é registro: o card já está pronto
        return
    with run.feed_lock:
        store = run.r.setdefault("blocos", {}).setdefault(term, {})
        for slot in store.values():  # o card refeito (revisão) substitui os itens que deu antes
            slot["itens"] = [x for x in slot["itens"] if x.get("origem") != key]
        for bid, it in rows:
            slot = _slot(store, bid)
            slot["itens"].append(it)
            if key not in slot["origens"]:
                slot["origens"].append(key)
            slot["base"] = list(dict.fromkeys([*slot["base"], *(payload.get("focus") or [])]))


# -- 4b: os blocos novos, em lotes ---------------------------------------------------------------------------------
LOTES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("nucleo", ("definologia", "caracterologia", "relacoes")),
    ("dinamica", ("criteriologia", "efeitologia")),
    ("manifestacao", ("holossomatologia",)),
    ("pratica", ("paratecnologia",)),
    ("valores", ("terapeuticologia", "cosmoeticologia", "interassistenciologia")),
    ("isolados", ("taxologia",)),
)
REL_BASE = 2.5  # relevância (0–4) mínima de um trecho na base de um bloco novo
REL_COMPLETA = 2.0  # a que completa a base fraca (fase 8)
REFAZ_VAZIO = 3  # bloco que volta vazio com ao menos esta base é pedido de novo, sozinho (o modelo às vezes devolve [])

SYSTEM = """Você redige blocos de uma pesquisa sobre o CONCEITO «{termo}» da Conscienciologia, a partir de trechos do
corpus numerados [T#]. Cada bloco é uma seção com fronteira própria: só entra o que é daquele aspecto.

SENTIDO DE REFERÊNCIA:
{sentido}

Regras:
- Cada item diz algo que os trechos da BASE DAQUELE BLOCO dizem sobre o conceito, com as citações [T#] (só desses
  trechos) no fim do "texto". Nada de conhecimento de fora, nada inventado.
- "titulo": expressão curta (2 a 8 palavras), com letra maiúscula inicial; "texto": uma ou duas frases, começando com
  letra minúscula; "tipo": "definicao", "descricao", "orientacao" ou "interpretacao" (no máximo 2 por bloco);
  "rotulo": o que o bloco pede (dito abaixo), ou vazio.
- Até {itens} itens por bloco, do mais ao menos importante: o teto é limite, não meta. Vazio é melhor que fraco: sem
  nada próprio do bloco na base, devolva a lista vazia.
- Um item não se repete em dois blocos.
- "sintese": só na definologia, a definição nuclear do conceito em um parágrafo (com [T#]); nos outros blocos, vazio."""


def _schema(ids: list[str]) -> dict[str, Any]:
    it = {"type": "object", "additionalProperties": False, "required": ["titulo", "texto", "tipo", "rotulo"],
          "properties": {"titulo": {"type": "string"}, "texto": {"type": "string"},
                         "tipo": {"type": "string", "enum": list(TIPOS_ITEM)}, "rotulo": {"type": "string"}}}
    blk = {"type": "object", "additionalProperties": False, "required": ["itens", "sintese"],
           "properties": {"itens": {"type": "array", "items": it}, "sintese": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False, "required": ids, "properties": {i: blk for i in ids}}


def bases_from_shadow(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    """A base de cada bloco pela ficha: os trechos da canônica (com [T#]) de relevância ≥ REL_BASE marcados com o
    bloco, do mais relevante ao menos (empate: a nota de hoje), até o teto do catálogo. A base fraca (abaixo do mínimo
    do bloco) é completada com os de relevância ≥ REL_COMPLETA (fase 0: «a 2 só completa base fraca»)."""
    out: dict[str, list[tuple[float, float, str]]] = {}
    for r in rows:
        if not r.get("T") or (r.get("rel") or 0) < REL_COMPLETA:
            continue
        for b in r.get("blocos") or []:
            out.setdefault(b, []).append((-(r.get("rel") or 0), -float(r.get("nota") or 0), r["T"]))
    bases = {}
    for b, v in out.items():
        if b not in POR_ID:
            continue
        v.sort()
        forte = [t for rel, _, t in v if -rel >= REL_BASE]
        minimo = max(1, POR_ID[b].minimo)
        if len(forte) < minimo:
            forte = [t for *_, t in v][:minimo]
        if forte:
            bases[b] = forte[:POR_ID[b].teto]
    return bases


LOTE_IDS = frozenset(b for _, bs in LOTES for b in bs)
# fase 8: os blocos que hoje vêm dos cards (4a) também em lotes, quando a aba «Compreensão (blocos)» substitui os cards
LOTES_CARDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("consciencia", ("atributologia", "parafatologia")),
    ("casos", ("exemplologia",)),
    ("ligacoes", ("campos",)),
)
LOTE_CARDS_IDS = frozenset(b for _, bs in LOTES_CARDS for b in bs)
# os cards de hoje que os blocos substituem (fase 8): não são produzidos com a aba marcada. Desambiguação,
# Antonimologia e Autopesquisa ficam com os cards (e chegam aos blocos pelos adaptadores): a ficha quase nunca marca
# trechos para elas — vizinhos, opostos e perguntas não estão no texto do trecho (medição de 2026-11-18)
SUBSTITUIDOS = frozenset({"descritores", "analogias_atributos", "analogias_parafatos", "analogias_campos",
                          "casuistica", "sistematizacao"})


def substitui(st: dict[str, Any]) -> bool:
    """Fase 8: com a aba «Compreensão (blocos)» marcada, os blocos substituem os cards de conteúdo de hoje (e a
    Sistematização); só com o Ajuste `blocosNovos` (medição, sombra), os cards seguem e os blocos ficam ao lado."""
    return "blocos" in (st.get("tabs") or [])
LENTE = """

DEFINIÇÃO NUCLEAR (a lente: o que o conceito é, já redigido no bloco Definologia; não a repita, use-a para decidir o
que é próprio do conceito):
{lente}"""


def produce_new(term: str, sense: str, rows: list[dict[str, Any]], texts: dict[str, str], st: dict[str, Any],
                *, ids: list[str] | None = None, pertinente: bool = True, lente: str = "", nota: str = "",
                workers: int = 4) -> dict[str, Any]:
    """4b e fase 6: redige os blocos do plano (`ids`; sem eles, os blocos de lote que o planejador pede) com a base que
    a ficha deu a cada um. O núcleo vai antes e a definição nuclear dele é a lente dos outros lotes (ou `lente`, sob
    demanda). Com `pertinente`, a Decisions reprova antes os blocos que não cabem ao conceito. Devolve
    {"blocos": {id: bloco}, "stats": {...}}. `texts`: [T#] → texto."""
    from . import planejador
    from .steps import _cache_mode, card_model, comp_items

    t0 = time.perf_counter()
    if ids is None:
        lotaveis = LOTE_IDS | (LOTE_CARDS_IDS if substitui(st) else frozenset())
        ids = [b for b in planejador.plano(st)["blocos"] if b in lotaveis]
    ids = [b for b in dict.fromkeys(ids) if b in POR_ID]
    bases = {b: v for b, v in bases_from_shadow(rows).items() if b in ids}
    pert = planejador.pertinencia(term, sense, bases, texts) if pertinente else {}
    model, effort = card_model("descritores", st)
    if effort == DEFAULTS["effort"]:
        effort = effort_for(model, "medium")
    system0 = (SYSTEM.replace("{termo}", term).replace("{itens}", str(comp_items(st)))
               .replace("{sentido}", (sense or "(não informado)").strip()[:2500]))
    if nota:  # fase 7: o bloco reprovado no portão volta com o motivo
        system0 += f"\n\nREVISÃO: {nota}"
    trace: list[dict[str, Any]] = []
    blocos: dict[str, Any] = {}
    falhas: list[str] = []
    lens = {"texto": lente}

    def lote(nome: str, bids: tuple[str, ...], extra: str = "") -> None:
        ids_on = []
        for b in bids:
            p = pert.get(b)
            if not bases.get(b):
                blocos[b] = {**_slot({}, b), "origens": ["novo"], "meta": {"lote": nome, "vazio": "sem base"}}
            elif p is not None and p < planejador.PERT_MIN:
                blocos[b] = {**_slot({}, b), "base": bases[b], "origens": ["novo"],
                             "meta": {"lote": nome, "vazio": "não pertinente", "pertinencia": p}}
            else:
                ids_on.append(b)
        if not ids_on:
            return
        parts = []
        for b in ids_on:
            bl = POR_ID[b]
            lines = "\n".join(f"[{t}] {texts.get(t, '')}" for t in bases[b])
            parts.append(f"BLOCO {b} — {bl.responde} Fronteira: {bl.fronteira}"
                         + (f" Rótulo: {bl.rotulo}." if bl.rotulo else "") + f"\nBASE DO BLOCO:\n{lines}")
        system = system0 + (LENTE.replace("{lente}", lens["texto"]) if lens["texto"] and nome != planejador.NUCLEO else "")
        system += extra
        try:
            raw = ms.llm(system, "\n\n".join(parts), model=model, effort=effort, verbosity="medium", rag=False,
                         trace=trace, response_schema=_schema(ids_on), cache=_cache_mode(st))
            data = json.loads(raw)
        except Exception as exc:  # noqa: BLE001 — registro: o lote que falha fica marcado
            falhas.append(f"{nome}: {str(exc)[:120]}")
            return
        for b in ids_on:
            got = data.get(b) or {}
            valid = set(bases[b])
            its = [x for x in (item(i.get("titulo"), i.get("texto"), str(i.get("tipo")), "novo", valid, i.get("rotulo"))
                               for i in got.get("itens") or []) if x]
            interp = [x for x in its if x["tipo"] == "interpretacao"][INTERPRETACAO_MAX:]
            its = [x for x in its if x not in interp]
            meta = {"lote": nome, "modelo": model, "esforco": effort}
            if b in pert:
                meta["pertinencia"] = pert[b]
            slot = {**_slot({}, b), "itens": its, "base": bases[b], "fraca": len(bases[b]) < POR_ID[b].minimo,
                    "origens": ["novo"], "meta": meta}
            sint = verify(str(got.get("sintese") or "").strip(), valid)[0] if got.get("sintese") else ""
            if sint:
                slot["sintese"] = sint
            blocos[b] = slot

    plan = planejador.lotes(ids)
    first = [x for x in plan if x[0] == planejador.NUCLEO]
    for nome, bids in first:  # o núcleo antes: a definição nuclear é a lente dos outros lotes
        lote(nome, bids)
    if not lens["texto"]:
        lens["texto"] = str((blocos.get("definologia") or {}).get("sintese") or "")
    rest = [x for x in plan if x[0] != planejador.NUCLEO]
    if rest:
        with ms.ContextPool(max(1, workers)) as pool:
            list(pool.map(lambda kv: lote(*kv), rest))
    vazios = [b for b, v in blocos.items() if not v.get("itens") and not v.get("meta", {}).get("vazio")
              and len(bases.get(b) or []) >= REFAZ_VAZIO]
    for b in vazios:  # uma segunda chance, sozinho: a base tem trechos que a ficha marcou para ele
        lote(f"de novo:{b}", (b,), f"\n\nATENÇÃO: a base deste bloco tem {len(bases[b])} trechos que um avaliador "
                                   "marcou como próprios dele; liste o que eles dizem deste aspecto sobre o conceito.")
        blocos[b].setdefault("meta", {})["deNovo"] = True
    tok = {k: sum(int(t.get(k) or 0) for t in trace)
           for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens")}
    return {"blocos": blocos, "stats": {"lotes": sum(1 for _ in trace), "falhas": falhas, "modelo": model,
                                        "esforco": effort, "ms": round((time.perf_counter() - t0) * 1000), **tok,
                                        "custoUsd": round(usage_cost(model, tok), 5), "blocos": ids,
                                        "pertinencia": pert, "lente": bool(lens["texto"])}}


def _verbetes_md(items: list[dict[str, Any]]) -> str:
    out = []
    for v in items[:APOIO_MAX]:
        meta = "; ".join(x for x in (str(v.get("area") or ""), str(v.get("author") or ""),
                                     f"nº {v['number']}" if v.get("number") else "") if x)
        defin = re.sub(r"\s+", " ", str(v.get("definition") or "")).strip()
        out.append(f"- **{v.get('title') or ''}**" + (f" ({meta})" if meta else "") + (f": {defin[:400]}" if defin else ""))
    return "\n".join(out)


def _pensatas_md(items: list[dict[str, Any]]) -> str:
    out = []
    for p in items[:APOIO_MAX]:
        text = re.sub(r"\s+", " ", str(p.get("text") or "")).strip()
        where = f" (LO, p. {p['page']})" if p.get("page") else ""
        out.append(f"- {text[:500]}{where}")
    return "\n".join(out)


def capture_finais(run: "ResearchRun") -> None:
    """6d, no fim da pesquisa: a Etimologia conscienciológica (da Neologia) e o apoio (S2 verbetes afins, S3 pensatas
    afins, das vitrines) como blocos de cada conceito."""
    from .neology import split_etymology

    r = run.r
    slots = [(str(p.get("term") or ""), p) for p in r.get("parts") or []] or [(run.term, r)]
    for term, src in slots:
        if not term:
            continue
        with run.feed_lock:
            store = r.setdefault("blocos", {}).setdefault(term, {})
            etym = split_etymology(str(((src.get("neologia") or {}).get("etymology") or {}).get("content") or ""))[0]
            if etym.strip():
                _md_slot(store, "etimologia_cons", etym, "neologia")
            if r.get("verbetes"):
                _md_slot(store, "verbetes_afins", _verbetes_md(r["verbetes"]), "vitrine_verbetes")
            if r.get("pensatas"):
                _md_slot(store, "pensatas_afins", _pensatas_md(r["pensatas"]), "vitrine_pensatas")


def scrub(r: dict[str, Any]) -> None:
    """Tira o `_json` que algum card tenha guardado sem passar por `capture` (nunca vai para a tela)."""
    slots = [r, *(r.get("parts") or [])]
    for slot in slots:
        for payload in (slot.get("modules") or {}).values():
            if isinstance(payload, dict):
                payload.pop("_json", None)

