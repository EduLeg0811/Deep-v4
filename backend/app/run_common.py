"""O que as etapas da pesquisa (research.py e os run_*.py) compartilham: limites, perguntas da IA e auxiliares."""
from __future__ import annotations

import contextvars
import logging
import re
from concurrent.futures import Future
from typing import TYPE_CHECKING, Any

from . import funnel, glossary
from .citations import CitationBank
from .encyclopedia import EC_INDEXES
from .textutil import contains_term, is_inflection, norm, plain, term_regexes

if TYPE_CHECKING:
    pass

log = logging.getLogger("deepresearch.pipeline")

REL_Q = ("Quanto este trecho mostra a RELAÇÃO entre {parts} (como se articulam, um condiciona ou decorre do outro, "
         "semelhanças, diferenças), em vez de só mencioná-los juntos?")


def one_encyclopedia(ids: list[str]) -> list[str]:
    """Uma Enciclopédia só: a completa (`ec`) soma as outras duas, e juntas repetiam os parágrafos. Com mais de uma
    entre as obras, fica a completa, no lugar da primeira delas."""
    if sum(1 for i in ids if i in EC_INDEXES) <= 1:
        return ids
    out: list[str] = []
    for i in ids:
        if i not in EC_INDEXES:
            out.append(i)
        elif "ec" not in out:
            out.append("ec")
    return out
# card «Foco da pesquisa» (área, contexto, pergunta): parágrafos com o conceito e o foco, mais os da base, pela intenção
FOCUS_KINDS = ("area", "contexto", "pergunta")
FOCUS_PER_SOURCE = 30  # parágrafos com o conceito e os termos do foco lidos por obra
FOCUS_POOL = 120  # candidatos que recebem nota pela intenção
FOCUS_K = 20  # os que o card lê
FOCUS_MIN = 0.5  # nota mínima (0–1): abaixo disso o trecho não trata do foco
FOCUS_Q = "Quanto este trecho ajuda a responder ao foco desta pesquisa sobre «{term}» ({intent})?"
# com a leitura da consulta confirmada na porteira: a nota pesa o trecho pelo que se quer saber da relação
REL_Q_PLAN = ("Quanto este trecho ajuda a responder ao objetivo da pesquisa sobre {parts} ({intent}), mostrando como "
              "se articulam, em vez de só mencioná-los juntos?")

# base da relação: os aspectos que contam como definição e características de cada conceito, e quanto ela espera a
# busca semântica (os trechos dela que citam todos os conceitos também concorrem)
REL_DEF_ASPECTS = ("definicao", "caracteristicas")
REL_DEF_PREF_MIN = 4.0  # nota (0–10) para a definição e as características passarem à frente dos demais aspectos
REL_SEM_WAIT = 90.0
REL_DEF_Q = ("Quanto este trecho diz o que é o PRÓPRIO conceito «{term}» — definição, natureza, traços, funcionamento — "
             "e não um conceito derivado ou composto com o nome dele (como «{term} grupal» ou «mega{term}»), nem só o "
             "menciona ou usa?")

EARLY_GRAPHS: dict[str, Future] = {}  # grafo construído durante a pesquisa; o pós-pesquisa o recolhe

# Thesaurus no funil: formas que trazem parágrafos novos sem mudar o sentido (prefixadas, compostas e
# sinônimos ficam de fora: derivam mais). Os parágrafos delas não aparecem na aba Busca léxica.
FUNNEL_KINDS = ("variant", "alias", "expansion")
FUNNEL_FORMS = 8   # formas por pesquisa (as de mais ocorrências nas obras lidas)
# camadas do léxico além do núcleo (sempre ligadas quando se estuda a ideia): os tipos de forma do Thesaurus de cada uma, quantas formas,
# quantos parágrafos por obra e que parte do teto da base cada uma pode ocupar
LAYER_KINDS = {"familia": ("prefixed", "compound", "derived"), "vizinhanca": ("synonym",)}
LAYER_FORMS = 6
FAMILY_MAX = 12  # formas da Família da porteira que o funil lê como apoio (as mais frequentes)
LAYER_EXTRA = 30
LAYER_SHARE = {"familia": 0.25, "vizinhanca": 0.15, "sinonimos": 0.25}  # sinonimos: só no termo raro (rare.py)
SISTER_SHARE = 0.25  # expressão irmã que entra na pesquisa: ao menos esta fração dos parágrafos da própria locução
FUNNEL_EXTRA = 50  # parágrafos dessas formas por obra
EXTRA_RANK = 1000  # no empate de nota, o parágrafo do próprio termo vem antes

# Funil além do top do BM25: em termos frequentes, o parágrafo que melhor define pode ficar abaixo dos primeiros
# Mapa de relações do Thesaurus nas seções que situam o conceito entre outros
REL_TERMS = 15  # os mais fortes
REL_WAIT = 5.0  # s que as seções esperam o Thesaurus (ele roda desde o início, em paralelo)
SEM_POOL_MAX = 200  # candidatos da busca semântica (o teto do MainServer); os aprovados concorrem à base canônica
CANON_FOCUS = 20  # teto de trechos da base apontados a cada card como os mais pertinentes ao seu aspecto
CANON_FOCUS_SHARE = 0.4  # parte da base apontada a cada card (base pequena: cards com trechos diferentes)
CANON_FOCUS_MIN = 6
CANON_TEXT = 2200  # texto de cada trecho guardado na pesquisa (aba Canônica): o mesmo que o modelo lê
RATED_TEXT = 700  # texto de cada parágrafo avaliado que não entrou na base (aba Canônica, painel lateral)
BEYOND_MAX = 10000  # até onde a busca olha, além dos avaliados (acima de 200, o MainServer pagina); 2× aiPool máx.
BEYOND_TAKE = 40  # parágrafos com sinal de definição trazidos de lá, por obra
# Andamento das partes sem medida por dentro (Painel): duração típica de partida, até haver medições (durations)
GRAPH_TYPICAL_MS = 15_000
DOSSIE_TYPICAL_MS = 35_000  # a redação da compreensão (as notas da IA antes dela são medidas)
SEMANTIC_TYPICAL_MS = 20_000
MULTI_TYPICAL_MS = 60_000  # vários conceitos: compreensão de cada um, a relação e as tabelas
SECTIONS_TYPICAL_MS = 35_000  # as seções de um conceito (em paralelo)
SECTIONS_MULTI_TYPICAL_MS = 60_000  # as seções de cada conceito, numa consulta de vários
TABLES_TYPICAL_MS = 20_000  # as tabelas comparativas (vários conceitos)
SHOWCASE_TYPICAL_MS = 10_000  # as duas vitrines (verbetes e pensatas)
SIST_TYPICAL_MS = 60_000  # a sistematização de um conceito (distribuição, roteiro e seções em paralelo)
REVIEW_TYPICAL_MS = 18_000  # a revisão do Orquestrador sobre os cards e o dossiê
REPORT_TYPICAL_MS = 4_000  # consolidação final e geração do caderno .docx
PENSATAS_POOL = 50  # pensatas buscadas no mínimo (exibidas e «Mostrar mais»): o MEGACONS lista até 50
TABLES_SHARE = 0.8  # com tabelas, as seções vão até aqui no pill; as tabelas, daqui ao fim
NOTES_SHARE = 0.4  # parte do pill da Compreensão que vai para as notas da IA (o resto, a redação)
# fases que o grafo anuncia, com a fração do trabalho em que começam (medidas em tenepes e assédio)
GRAPH_MARKS = (("Lendo os parágrafos do termo", 0.0), ("Medindo associações", 0.02),
               ("Verificando sinônimos", 0.18), ("Expandindo", 0.27), ("Fundindo sinônimos", 0.62),
               ("Calculando coocorrências", 0.66), ("Organizando os termos em temas", 0.76))
THEMATIC_NONE_NOTE = ("Nenhum trecho da base canônica trata deste aspecto do conceito: o card não foi redigido "
                      "para não inventar.")
SYNONYMS_NONE_NOTE = ("Nenhum dos nomes que a base trouxe é outro nome do mesmo conceito (eram conceitos "
                      "vizinhos, especialidades ou casos particulares): o card ficou vazio para não confundir.")
_BOLD = re.compile(r"\*\*([^*]+)\*\*")


def _defines(it: dict[str, Any], pats) -> bool:
    """Sinal de que o parágrafo define o termo: ele no título ou em negrito, ou a seção Definologia."""
    text = it.get("text") or ""
    return (contains_term(plain(it.get("title") or ""), pats)
            or any(contains_term(b, pats) for b in _BOLD.findall(text))
            or plain(text).lstrip().lower().startswith("definologia"))


def _form_pats(forms: list[str]) -> list[tuple[str, list[Any]]]:
    return [(f, term_regexes(f'"{f}"' if " " in f else f)) for f in forms]


def _matched_form(it: dict[str, Any], pats: list[tuple[str, list[Any]]]) -> str:
    """A forma do léxico que trouxe o parágrafo (a primeira que ocorre no título ou no texto; a busca as junta num OU)."""
    t = norm(plain(f"{it.get('title') or ''} {it.get('text') or ''}"))
    return next((f for f, ps in pats if any(p.search(t) for p in ps)), pats[0][0] if pats else "")


def own_term(items: list[dict[str, Any]], term: str) -> None:
    """1.5.006: o parágrafo que traz o próprio termo é do núcleo, venha pela busca que vier. A busca do termo pega só
    os primeiros de cada obra; nas grandes, os demais chegavam pela busca dos sinônimos e da família com a camada
    delas, e a nota dos sinônimos dizia ao dossiê que não eram contextos do termo (memorial seção 7.33)."""
    pats = term_regexes(f'"{term}"' if " " in term else term)
    for it in items:
        if it.get("via") == "semantic" or not (it.get("layer") or it.get("via")):
            continue
        if contains_term(plain(f"{it.get('title') or ''} {it.get('text') or ''}"), pats):
            it.pop("layer", None)
            it.pop("via", None)
            it["form"] = term


_TITLE_LEAD = re.compile(r"^\W*([^.:\n]{1,60})[.:]")


def titled_by(it: dict[str, Any], term: str) -> bool:
    """1.5.006: o parágrafo tem por título o próprio termo («Depuração. A segunda dessoma constitui…», ou o campo
    título): o autor diz que o parágrafo trata dele."""
    own = norm(term)

    def same(x: str) -> bool:  # 1.5.007: também a flexão («Depurações.»), não o derivado
        x = norm(x).strip(" .:")
        return x == own or is_inflection(term, x)

    if same(plain(it.get("title") or "")):
        return True
    m = _TITLE_LEAD.match(plain(it.get("text") or ""))
    return bool(m) and same(m.group(1))


_LIST_LEAD = re.compile(r"^\W*(sinon[ií]mia|anton[ií]mia)\W*:", re.I)
_WORDS = re.compile(r"[^\W\d_]+")


def listed_in_synonymy(it: dict[str, Any], term: str) -> bool:
    """1.5.007: a lista «Sinonímia:» ou «Antonímia:» de um verbete que traz o termo ou uma locução com ele («3.
    Depuração holossomática; varredura energética profilática», em Paraprofilaxia): o autor diz que a locução é um
    dos nomes de outro conceito, ou o oposto dele. É relação, não sinonímia do termo (memorial seção 7.35)."""
    text = plain(it.get("text") or "")
    if not _LIST_LEAD.match(text):
        return False
    own = norm(term)
    if " " in own:
        return own in norm(text)
    return any(w == own or is_inflection(term, w) for w in (norm(x) for x in _WORDS.findall(text)))


_STRUCT_HEAD = (
    r"(?:taxologia|taxonomia|tipologia|classifica[çc][ãa]o|escala|graduologia|n[íi]veis|crit[ée]rios|"
    r"criteriologia|paratecnologia|t[ée]cnicas|holossomatologia|parafisiologia|patologia|parapatologia|"
    r"profilaxia|paraprofilaxia|terap[êe]utica|paraterap[êe]utica|enumerologia|binomiologia|trinomiologia|"
    r"tetranomiologia|polinomiologia|cosmoeticologia)"
)
_STRUCT_DOT_RE = re.compile(rf"^\W*{_STRUCT_HEAD}\b[^.\n]{{0,100}}\.", re.I)
_STRUCT_COLON_RE = re.compile(rf"^\W*{_STRUCT_HEAD}\b(?:[^.:\n]*\.){{0,1}}[^:\n]{{0,120}}:", re.I)


def structured_about(it: dict[str, Any], term: str) -> bool:
    """Parágrafo estruturado (Taxologia, Escala, Tipologia, Classificação, Criteriologia, Paratecnologia,
    Holossomatologia, Profilaxia, Enumerologia…) cujo cabeçalho inicial já nomeia o termo pesquisado (ex.:
    «Taxologia da depuração:», «Escala evolutiva de lucidez.»). Evita perder classificações e escalas curtas
    mesmo quando a pontuação contínua fica limítrofe."""
    text = plain(it.get("text") or "")
    if not text:
        return False
    m = _STRUCT_COLON_RE.match(text) or _STRUCT_DOT_RE.match(text)
    if not m:
        return False
    head = m.group(0)
    own = norm(term)
    if not own:
        return False
    if " " in own:
        return own in norm(head)
    return any(w == own or is_inflection(term, w) for w in (norm(x) for x in _WORDS.findall(head)))


class _Skipped(Exception):
    pass


# o conceito em que a chamada é feita (consulta «A e B», cada conceito em sua thread): o verso de cada card soma só
# as chamadas dele (as ContextPool levam o valor às threads que o conceito abre)
CARD_PART: contextvars.ContextVar[str] = contextvars.ContextVar("card_part", default="")
PROMPT_MAX = 400_000  # caracteres guardados de cada parte do pedido (o resto é cortado, com aviso)


def _clip(text: str) -> str:
    return text if len(text) <= PROMPT_MAX else text[:PROMPT_MAX] + f"\n\n[… cortado: {len(text) - PROMPT_MAX:,} caracteres]"


class StepTrace:
    """Visão do `trace` que acrescenta a etapa (e o conceito) a cada chamada; o MainServer usa `append` e, se houver
    onde guardar, `keep` (o pedido inteiro, lido no verso do card)."""

    def __init__(self, base: list[dict[str, Any]], step: str, prompts: list[dict[str, Any]] | None = None,
                 card: str | None = None) -> None:
        # `card`: o card da chamada quando a etapa tem vários (as analogias: uma etapa, um card por bloco)
        self.base, self.step, self.prompts, self.card = base, step, prompts, card

    def _tags(self) -> dict[str, str]:
        part = CARD_PART.get()
        return {"step": self.step, **({"part": part} if part else {}), **({"card": self.card} if self.card else {})}

    def append(self, item: dict[str, Any]) -> None:
        self.base.append({**item, **self._tags()})

    def keep(self, system: str, user: str, model: str, effort: str) -> None:
        if self.prompts is None:
            return
        self.prompts.append({**self._tags(), "model": model, "effort": effort,
                             "system": _clip(system or ""), "user": _clip(user or "")})


_SPECIALTY_ENDS = ("logia", "logias", "logico", "logica", "logicos", "logicas", "logista", "logistas", "logo", "loga", "logos", "logas")


def specialty_form(term: str, form: str) -> bool:
    """`form` é o nome da especialidade do termo ou um derivado dele («paracérebro» → «paracerebrologia»,
    «paracerebrológico»), e o próprio termo não é uma especialidade."""
    own, f = norm(term).replace(" ", ""), norm(form).replace(" ", "")
    if any(own.endswith(e) for e in _SPECIALTY_ENDS) or len(own) < 4:
        return False
    stem = own[:-1] if own[-1] in "aeo" else own
    return f.startswith(stem) and any(f.endswith(e) for e in _SPECIALTY_ENDS)


def variant_kind(term: str, form_entry: dict[str, Any], group_kind: str) -> str:
    """Resolve o tipo efetivo de uma forma do Thesaurus: quando o tesauro já traz a classificação semântica via IA
    (`semantic`: 'flexao' | 'derivado' | 'ruido'), derivados sobem para 'derived' (Família) e ruídos saem como 'noise';
    sem a marca (ex.: fixtures sintéticas), aplica `specialty_form` para mover especialidades para 'prefixed'."""
    if group_kind != "variant":
        return group_kind
    sem = form_entry.get("semantic")
    if sem == "derivado":
        return "derived"
    if sem == "ruido":
        return "noise"
    if sem == "flexao":
        return "variant"
    return "prefixed" if specialty_form(term, form_entry["form"]) else "variant"


def thesaurus_funnel_forms(term: str, source_ids: list[str], kinds: tuple[str, ...] = FUNNEL_KINDS,
                           limit: int = FUNNEL_FORMS) -> list[str]:
    """Variantes, siglas e expansões de `term` com ocorrência nessas obras (as mais frequentes primeiro):
    as formas que o funil lê além do termo. Também usada pela Porteira, para mostrar o que será buscado.
    `kinds`: outros tipos de forma (as camadas Família e Vizinhança do léxico)."""
    from .thesaurus import service

    try:
        look = service.lookup(term, source_ids)
    except Exception:  # noqa: BLE001  (sem tesauro, o funil segue só com o termo)
        log.warning("Formas do Thesaurus para o funil indisponíveis", exc_info=True)
        return []
    if not look.get("found"):
        return []
    own = norm(term)

    forms = [f for g in look.get("groups") or [] for f in g["forms"]
             if variant_kind(term, f, g["kind"]) in kinds and (f.get("docs") or 0) > 0
             and norm(f["form"]) != own and not any(c.isdigit() for c in f["form"])]
    forms.sort(key=lambda f: -(f.get("docs") or 0))
    # as formas movidas para a Família («derived» ou especialidade vinda do núcleo) não tiram a vaga de sempre
    moved = sum(1 for g in look.get("groups") or [] if g["kind"] == "variant" for f in g["forms"]
                if variant_kind(term, f, g["kind"]) in ("prefixed", "derived") and variant_kind(term, f, g["kind"]) in kinds
                and (f.get("docs") or 0) > 0)
    return [f["form"] for f in forms[:limit + moved]]


def reading_of(base: dict[str, Any], extra: int = 0, **more: Any) -> dict[str, Any]:
    """O que a base canônica de um conceito leu (o card «Base e leitura»): os números do funil, mais `more`; com
    `extra` parágrafos de formas do Thesaurus, quantos deles entraram na base."""
    chosen, stats = base["entries"], base["public"]["stats"]
    out = {"candidates": stats["candidates"], "rated": stats["rated"], "dossie": len(chosen), "canon": len(chosen),
           "belowMin": stats["belowMin"], "duplicates": stats["duplicates"], "sections": {}, **more}
    if extra:
        out.update(thesaurusExtra=extra,
                   thesaurusExtraRead=sum(1 for e in chosen if e["item"].get("via") == "thesaurus"))
    return out


def glossary_primary(ctx: dict[str, Any]) -> dict[str, str] | None:
    """A definição que o card Definologia mostra, uma só: a principal do glossário literal (a primeira que o
    MainServer ordena; as alternativas seguem na base canônica) ou, fora dele, o texto da entrada."""
    if not glossary.usable(ctx):
        return None
    if not glossary.literal_verified(ctx):
        return {"text": str(ctx.get("context") or ""), "source": str(ctx.get("source_name") or ""), "citation": ""}
    from .steps import _pretty_label

    d = ctx["definitions"][0]
    s = d["source"]
    label = _pretty_label(s.get("work_title") or ctx.get("source_name") or "Corpus")
    if s.get("author"):
        label += " — " + s["author"]
    return {"text": d["text"], "source": label, "citation": d.get("citation") or ""}


def _unlabeled(d: dict[str, str] | None) -> dict[str, str] | None:
    """A definição do glossário sem o rótulo da seção («**Definição.**», «**Definologia**.»), como o verbete."""
    if not d:
        return d
    return {**d, "text": re.sub(r"^\s*\*\*(Definição|Definologia)\.?\*\*\s*\.?\s*", "", d.get("text") or "")}


def definologia_entry(d: dict[str, Any]) -> funnel.Entry:
    """O verbete (seção Definologia) como trecho do funil: entra fixo na base canônica, como T1."""
    return {"source": d.get("fonte") or "Enciclopédia da Conscienciologia", "indexId": "ec",
            "item": {"text": d.get("text") or "", "title": d.get("verbete") or "", "row": f"verbete:{d.get('numero') or d.get('verbete')}",
                     "via": "verbete", "link": d.get("link") or None,
                     "meta": [{"label": "Nº", "value": str(d.get("numero") or "")}]}}


_CITED = re.compile(r"\[(T\d+)\]")


def bank_entries(text: str, bank: CitationBank | None) -> list[funnel.Entry]:
    """Os trechos já numerados que um texto cita (as definições literais do glossário, com «[T#] Fonte»), como
    trechos do funil: entram fixos na base canônica, logo depois do verbete, com o mesmo número."""
    if bank is None:
        return []
    out = []
    for cid in dict.fromkeys(_CITED.findall(text or "")):
        x = bank.get(cid)
        if x:
            out.append({"source": x["source"], "indexId": x["indexId"],
                        "item": {"cid": cid, "text": x["text"], "title": x["title"], "row": x["row"], "via": "glossary",
                                 "meta": [{"label": "Pág.", "value": x["page"]}, {"label": "Nº", "value": x["number"]}]}})
    return out


def by_source(es: list[dict[str, Any]], per_src: int) -> list[dict[str, Any]]:
    """Parágrafos do funil por obra (os de um conceito só, na relação; os lidos pela base por outras formas, no termo), no formato da Busca léxica: da maior nota da IA à menor (os da busca
    semântica e dos sinônimos também, marcados pelo `via`)."""
    by: dict[str, dict[str, Any]] = {}
    for e in es:
        s = by.setdefault(e["indexId"], {"indexId": e["indexId"], "code": e["indexId"], "label": e["source"], "all": []})
        s["all"].append(e["item"])
    out = []
    for s in by.values():
        items = sorted(s.pop("all"), key=lambda it: -(it.get("relevance") if isinstance(it.get("relevance"), (int, float)) else -1))
        out.append({**s, "total": len(items), "shown": min(per_src, len(items)), "items": items[:per_src],
                    "more": items[per_src:per_src * 3]})
    return sorted(out, key=lambda x: (-x["total"], x["label"]))
