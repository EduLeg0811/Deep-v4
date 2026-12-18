"""Compilação, planejamento, redação e conferência de artigo no formato conscienciológico.

Opera exclusivamente sobre o resultado já salvo de uma pesquisa concluída (`Base canônica` e artefatos derivados),
sem realizar novas leituras no corpus (ADR 0001). Pipeline em 4 etapas:
1. Compilação temática adaptativa dos insumos (aproveita `Blocos`, `Taxonomia`, `Relação` e `Sentido` quando existem,
   ou estratifica os melhores trechos da `Base canônica` por aspecto e obra quando os blocos vieram desligados).
2. Plano editorial estruturado: escolha de especialidade real atestada, definição de subtítulos de seções e alocação
   de epígrafes únicas e trechos `[T#]` por parágrafo.
3. Redação conscienciológica: abertura obrigatória com `Definologia.` e parágrafos iniciados por epígrafe-síntese em
   negrito seguida de ponto final, em 3ª pessoa impessoal.
4. Conferência de prosa fluida (`evidence.check_texts`) com reparo seletivo de coesão nos parágrafos que sofreram corte
   e formatação determinística das citações bibliográficas `(Livro, capítulo, seção, página)`.
"""
from __future__ import annotations

import contextvars
import datetime as dt
import json
import logging
import re
import time
from collections.abc import Callable
from typing import Any

from . import citations as cit_mod
from . import config, evidence, mainserver as ms
from .textutil import norm, plain
from .usage import add_step_usage

log = logging.getLogger("deepresearch.artigo")

EXTENSOES: dict[str, dict[str, int]] = {
    "conciso": {"secoes": 3, "pars_min": 2, "pars_max": 2, "pool": 36, "refs_par": 6},
    "padrao": {"secoes": 4, "pars_min": 2, "pars_max": 3, "pool": 56, "refs_par": 6},
    "aprofundado": {"secoes": 5, "pars_min": 3, "pars_max": 4, "pool": 80, "refs_par": 6},
    "completo": {"secoes": 8, "pars_min": 3, "pars_max": 5, "pool": 160, "refs_par": 8},
}

ENFOQUES: dict[str, str] = {
    "teatico": (
        "Equilíbrio teático (teoria + prática): articule fundamentação conceitual, mecanismo/parafisiologia, "
        "critérios e aplicação evolutiva proporcionalmente à massa real dos trechos."
    ),
    "teorico": (
        "Teórico-conceitual: priorize precisão definicional, propriedades constitutivas, distinções fronteiriças, "
        "tipologias, atributos conscienciais e relações conceituais."
    ),
    "paratecnologico": (
        "Paratecnológico e aplicado: priorize procedimentos, técnicas, autopesquisa, indicadores diagnósticos, "
        "condições de execução e efeitos práticos documentados nos trechos."
    ),
    "assistencial": (
        "Cosmoético e interassistencial: priorize qualificação evolutiva, princípios cosmoéticos, profilaxia/autoterapia "
        "e repercussões interassistenciais sustentadas pelos trechos."
    ),
}

# Especialidades clássicas atestadas na Enciclopédia da Conscienciologia (unidas às especialidades reais encontradas
# nos próprios verbetes e trechos da pesquisa, impedindo invenção de neologismos fictícios).
ESPECIALIDADES_CANONICAS: tuple[str, ...] = (
    "Autodiscernimentologia",
    "Autopesquisologia",
    "Autorrecexologia",
    "Comunicologia",
    "Conscienciografia",
    "Conscienciometrologia",
    "Consciencioterapia",
    "Conviviologia",
    "Cosmoeticologia",
    "Cosmovisiologia",
    "Desassediologia",
    "Duplologia",
    "Energossomatologia",
    "Evoluciologia",
    "Experimentologia",
    "Extrafisicologia",
    "Gesconologia",
    "Grupocarmologia",
    "Holomemoriologia",
    "Holossomatologia",
    "Homeostaticologia",
    "Interassistenciologia",
    "Intermissiologia",
    "Intrafisicologia",
    "Invexologia",
    "Lucidologia",
    "Macrossomatologia",
    "Maxiproexologia",
    "Mentalsomatologia",
    "Nosografiologia",
    "Paracerebrologia",
    "Paradireitologia",
    "Parafatologia",
    "Parafenomenologia",
    "Parapercepciologia",
    "Paraprocedenciologia",
    "Parapsiquismologia",
    "Parassociologia",
    "Paratecnologia",
    "Paraterapeuticologia",
    "Pensenologia",
    "Perfilologia",
    "Proexologia",
    "Projeciologia",
    "Psicossomatologia",
    "Recexologia",
    "Recinologia",
    "Reurbanologia",
    "Seriexologia",
    "Somatologia",
    "Taristicologia",
    "Teaticologia",
    "Tenepessologia",
    "Verponologia",
    "Voliciologia",
)

_EPIGRAFES_BANIDAS = frozenset({
    "definologia",
    "introducao",
    "desenvolvimento",
    "conclusao",
    "consideracoes",
    "consideracoes finais",
    "contexto",
    "resumo",
    "visao geral",
    "aspectos gerais",
    "importancia",
    "fechamento",
    "abertura",
})

_SUBTITULOS_BANIDOS = frozenset({
    "introducao",
    "desenvolvimento",
    "conclusao",
    "consideracoes finais",
    "aspectos gerais",
    "visao geral",
    "outros aspectos",
})

_LEAD_EPIGRAPH_RE = re.compile(r"^\s*\*\*([^*\n]{2,55}?)\.?\*\*\s*\.?\s*")
_TITLE_SPLIT_RE = re.compile(r"\s*(?:·|—|–|/|>|\|)\s*")
_DEF_OR_CAUSAL_RE = re.compile(
    r"\b(?:define-se|é definido|consiste em|causa|provoca|decorre de|depende de|gera necessariamente)\b",
    re.I,
)
_ORPHAN_START_RE = re.compile(
    r"^\s*(?:isso|isto|esse|essa|esses|essas|tal|tais|ele|ela|eles|elas|assim sendo|nesse sentido)\b",
    re.I,
)
_ARTIGO_DISTINCTION_RULE = (
    " Quando dois conceitos são descritos com naturezas ou funções distintas nos respectivos trechos, "
    "isso sustenta a distinção entre eles; relações causais, de hierarquia ou de dependência exigem apoio explícito."
)

PLAN_SYSTEM = """Você é um autor e editor sênior de artigos técnico-científicos da Conscienciologia (gescons).
A partir do dossiê temático compilado de uma pesquisa no corpus conscienciológico, monte o PLANO EDITORIAL estruturado
do artigo antes da redação.

Regras estritas do plano:
1. `especialidade`: escolha EXATAMENTE UMA especialidade da lista permitida fornecida no pedido, priorizando a mais
   aderente ao núcleo temático dos resultados (ou a especialidade fixada pelo pesquisador, quando indicada).
2. `definologia_refs`: escolha de 1 a 5 identificadores `[T#]` (apenas números existentes no dossiê, como "T1", "T4")
   que definam diretamente o tema (ou o binômio/relação, nas consultas de múltiplos conceitos).
3. `secoes`: organize o corpo do artigo em seções temáticas coesas, nascidas EXCLUSIVAMENTE do material com massa real
   nos trechos. Se faltar evidência para um eixo teórico, NÃO crie seção para ele.
   - `subtitulo`: título substantivo, técnico e específico (2 a 7 palavras, sem numeração no texto e PROIBIDO usar
     rótulos genéricos como «Introdução», «Desenvolvimento», «Aspectos Gerais» ou «Conclusão»).
   - Progressão lógica recomendada conforme o material disponível: fundamentos/natureza → mecanismo, critérios ou
     parafisiologia/holossoma → tipologias, fronteiras ou relações conceituais → aplicação paratecnológica/autopesquisa
     → qualificação cosmoética, interassistencial e síntese evolutiva.
4. Em cada seção, planeje os `paragrafos`:
   - `epigrafe`: palavra-síntese ou expressão nominal curta (1 a 3 palavras substantivas, sem ponto final e sem
     asteriscos) que sintetiza a ideia central daquele parágrafo no padrão conscienciológico (ex.: «Mecanismo»,
     «Holossoma», «Autodiscernimento», «Profilaxia», «Interassistência», «Binômio», «Teática»).
   - TODAS as epígrafes do artigo devem ser ÚNICAS entre si. PROIBIDO usar «Definologia» (reservada à abertura),
     «Introdução», «Contexto», «Desenvolvimento» ou «Conclusão».
   - `foco`: 1 frase objetiva indicando a tese/ideia que o parágrafo desenvolverá e como se encadeia ao anterior.
   - `refs`: de 2 a 6 IDs `"T#"` reais do dossiê que sustentam diretamente esse parágrafo. Distribua os trechos entre
     os parágrafos para evitar repetição."""

PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["especialidade", "definologia_refs", "secoes"],
    "properties": {
        "especialidade": {"type": "string"},
        "definologia_refs": {"type": "array", "items": {"type": "string"}},
        "secoes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["subtitulo", "paragrafos"],
                "properties": {
                    "subtitulo": {"type": "string"},
                    "paragrafos": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["epigrafe", "foco", "refs"],
                            "properties": {
                                "epigrafe": {"type": "string"},
                                "foco": {"type": "string"},
                                "refs": {"type": "array", "items": {"type": "string"}},
                            },
                        },
                    },
                },
            },
        },
    },
}

WRITE_SYSTEM = """Você redige um artigo técnico-científico completo no estilo conscienciológico clássico, seguindo o
PLANO EDITORIAL aprovado e apoiando-se EXCLUSIVAMENTE nos trechos `[T#]` fornecidos.

Regras formais e estilísticas inegociáveis:
1. Voz: 3ª pessoa, impessoal, técnica, sóbria, precisa e direta. Nunca use 1ª pessoa («vemos», «neste artigo»),
   adjetivação promocional vazia nem referências meta-textuais («segundo os trechos», «conforme a pesquisa»).
2. `definologia` (1º parágrafo do artigo, fora das seções):
   - Escreva APENAS o corpo da Definologia (sem escrever `**Definologia.**` no início, pois o sistema já antepõe esse
     rótulo automaticamente).
   - Fórmula conscienciológica clássica em período único denso (ou parágrafo único rigoroso): comece nomeando o termo
     (ou o binômio/relação) em itálico seguido do verbo definidor (`O *<termo>* é...`, `A *<locução>* consiste em...`,
     `O binômio *<A>–<B>* expressa a relação...`), enunciando gênero próximo, diferença específica, mecanismo/atributos
     centrais e finalidade evolutiva atestados nos trechos, encerrando com as citações `[T#]` antes do ponto final.
3. `secoes` e `paragrafos`:
   - Preserve os subtítulos e a sequência do plano.
   - Em cada parágrafo, devolva `epigrafe` (1 a 3 palavras substantivas, sem ponto nem asteriscos; o sistema formatará
     `**Epígrafe.**` no início do parágrafo) e `texto` (o corpo do parágrafo logo após a epígrafe, começando com letra
     maiúscula e sem repetir a epígrafe).
   - Construa PROSA FLUIDA E COESA: cada parágrafo deve desenvolver entre 2 e 4 frases bem articuladas, progredindo
     conceptualmente em relação ao parágrafo anterior, sem virar lista de tópicos disfarçada.
4. Citações e fidelidade estrita ao corpus:
   - Use somente identificadores `[T#]` presentes nos trechos fornecidos (ex.: `... [T3].` ou `... [T4, T11].`).
   - Cada afirmação factual, propriedade, técnica, relação causal ou distinção DEVE trazer ao final da frase os `[T#]`
     que a sustentam. Uma frase breve de articulação lógica dentro de um parágrafo citado não pode acrescentar fatos
     externos nem extrapolar o grau de certeza da fonte.
   - Nunca invente conceitos, neologismos, estatísticas, obras ou relações causais ausentes dos trechos."""

WRITE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["definologia", "secoes"],
    "properties": {
        "definologia": {"type": "string"},
        "secoes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["subtitulo", "paragrafos"],
                "properties": {
                    "subtitulo": {"type": "string"},
                    "paragrafos": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["epigrafe", "texto"],
                            "properties": {
                                "epigrafe": {"type": "string"},
                                "texto": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
    },
}

REPAIR_SYSTEM = """Você é um revisor editorial conscienciológico. Alguns parágrafos do artigo tiveram frases sem
sustentação cortadas na conferência. Reescreva APENAS cada parágrafo listado para restaurar a coesão, resolver pronomes
sem referente e manter a fluidez em 3ª pessoa impessoal.

Regras estritas:
- Trabalhe SOMENTE com as informações e os `[T#]` que já estão no texto sobrevivente de cada parágrafo.
- Não recupere ideias cortadas, não acrescente fatos novos e não troque nem remova os `[T#]` sobreviventes.
- Devolva apenas o corpo `texto` de cada item (sem repetir a epígrafe no início)."""

REPAIR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["itens"],
    "properties": {
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["idx", "texto"],
                "properties": {
                    "idx": {"type": "integer"},
                    "texto": {"type": "string"},
                },
            },
        },
    },
}


class ArtigoIndisponivel(ValueError):
    """A pesquisa não possui base canônica suficiente ou modo compatível para redigir o artigo."""


def _clean_epigrafe(raw: str, fallback: str = "Síntese") -> str:
    txt = re.sub(r"[*_`#]+", "", str(raw or "")).strip().strip(".:;,-–— ")
    words = txt.split()
    if len(words) > 4:
        txt = " ".join(words[:4]).rstrip(",;:")
    if not txt:
        txt = fallback
    return txt[:1].upper() + txt[1:]


def _strip_leading_epigrafe(texto: str, epigrafe: str) -> str:
    body = str(texto or "").strip()
    m = _LEAD_EPIGRAPH_RE.match(body)
    if m and (norm(m.group(1)) == norm(epigrafe) or norm(m.group(1)) == "definologia"):
        body = body[m.end():].strip()
    plain_prefix = re.compile(rf"^\s*{re.escape(epigrafe)}\s*[.:—–-]\s*", re.I)
    body = plain_prefix.sub("", body).strip()
    return (body[:1].upper() + body[1:]) if body else ""


def _human_title(raw: str) -> str:
    """Converte títulos em caixa-alta do corpus («05. LEIS RACIONAIS DA PROÉXIS») em forma editorial legível."""
    txt = plain(str(raw or "")).strip()
    if not txt:
        return ""
    letters = [c for c in txt if c.isalpha()]
    if not letters or sum(1 for c in letters if c.isupper()) / len(letters) < 0.75:
        return txt
    small = {"de", "da", "do", "das", "dos", "e", "em", "na", "no", "nas", "nos", "a", "o", "as", "os", "com", "por", "para"}
    roman = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "EC", "LO", "DAC", "CPC", "EV", "CI"}
    parts = txt.split()
    out: list[str] = []
    for idx, word in enumerate(parts):
        clean_w = word.strip("()[].,;:-")
        if clean_w in roman:
            out.append(word)
        elif idx > 0 and clean_w.lower() in small and not parts[idx - 1].endswith((".", ":")):
            out.append(word.lower())
        else:
            out.append(word.capitalize())
    return " ".join(out)


def _extract_section_from_text(text: str, chapter: str) -> str:
    m = _LEAD_EPIGRAPH_RE.match(str(text or ""))
    if not m:
        return ""
    cand = plain(m.group(1)).strip().strip(".:;,- ")
    if not cand or len(cand) > 48:
        return ""
    if norm(cand) == norm(chapter):
        return ""
    return _human_title(cand)


def formatar_citacao_bibliografica(cit: dict[str, Any]) -> dict[str, str]:
    """Extrai `(nome do livro, capítulo, seção, página)` de um trecho citado de modo determinístico."""
    obra = str(cit.get("source") or "").strip() or "Corpus da Conscienciologia"
    raw_title = str(cit.get("title") or "").strip()
    capitulo = ""
    secao = ""
    if raw_title and norm(raw_title) != norm(obra):
        pieces = [p.strip() for p in _TITLE_SPLIT_RE.split(raw_title) if p.strip()]
        if len(pieces) >= 2:
            capitulo = _human_title(pieces[0])
            secao = _human_title(" — ".join(pieces[1:]))
        else:
            capitulo = _human_title(raw_title)
    if not secao:
        secao = _extract_section_from_text(str(cit.get("text") or ""), capitulo)
    raw_page = str(cit.get("page") or "").strip()
    raw_num = str(cit.get("number") or "").strip()
    if raw_page:
        pagina = raw_page if raw_page.lower().startswith("p.") else f"p. {raw_page}"
    elif raw_num and str(cit.get("indexId") or "").lower() in ("ecwv", "ec_wv", "ec"):
        pagina = f"nº {raw_num}"
    else:
        pagina = ""
    slots = [x for x in (obra, capitulo, secao, pagina) if x]
    return {
        "id": str(cit.get("id") or ""),
        "obra": obra,
        "capitulo": capitulo,
        "secao": secao,
        "pagina": pagina,
        "rotulo": ", ".join(slots),
    }


def montar_referencias_corpus(cids: list[str], pool: dict[str, dict[str, Any]]) -> list[str]:
    """Monta a lista alfabética de obras do corpus efetivamente citadas no artigo, com ano e unidades consultadas."""
    by_obra: dict[str, dict[str, Any]] = {}
    for cid in cids:
        item = pool.get(cid)
        if not item:
            continue
        obra = str(item.get("source") or "").strip()
        if not obra:
            continue
        idx = str(item.get("indexId") or "").lower()
        year = config.SOURCE_EDITIONS.get(idx, (999, 0))[1]
        slot = by_obra.setdefault(obra, {"indexId": idx, "year": year, "chapters": [], "pages": []})
        bib = formatar_citacao_bibliografica(item)
        if bib["capitulo"] and bib["capitulo"] not in slot["chapters"]:
            slot["chapters"].append(bib["capitulo"])
        if bib["pagina"] and bib["pagina"] not in slot["pages"]:
            slot["pages"].append(bib["pagina"])

    refs: list[str] = []
    for obra in sorted(by_obra, key=norm):
        info = by_obra[obra]
        idx = info["indexId"]
        year_str = f" ({info['year']})" if info["year"] else ""
        is_ec = idx in ("ecwv", "ec_wv", "ec") or "enciclopédia" in norm(obra)
        author_prefix = "VIEIRA, Waldo (Ed.). " if is_ec else "VIEIRA, Waldo. " if idx in config.SOURCE_EDITIONS else ""
        chaps = info["chapters"][:5]
        more = f" (+{len(info['chapters']) - 5})" if len(info["chapters"]) > 5 else ""
        unit_label = "Verbetes citados" if is_ec else "Unidades citadas"
        units_part = f" {unit_label}: {'; '.join(chaps)}{more}." if chaps else ""
        pages = info["pages"][:6]
        pages_part = f" ({', '.join(pages)})" if pages and not is_ec else ""
        refs.append(f"{author_prefix}*{obra}*{year_str}.{units_part}{pages_part}".strip())
    return refs


def _canon_pool(res: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Todos os trechos numerados `[T#]` disponíveis na pesquisa (conceito único, conceitos separados e relação)."""
    pool: dict[str, dict[str, Any]] = {}
    buckets: list[list[dict[str, Any]]] = []
    if isinstance(res.get("canon"), dict):
        buckets.append(res["canon"].get("items") or [])
    for part in res.get("parts") or []:
        if isinstance(part, dict) and isinstance(part.get("canon"), dict):
            buckets.append(part["canon"].get("items") or [])
    rel = res.get("relation")
    if isinstance(rel, dict) and isinstance(rel.get("canon"), dict):
        buckets.append(rel["canon"].get("items") or [])
    buckets.append(res.get("citations") or [])
    for items in buckets:
        for it in items:
            if not isinstance(it, dict):
                continue
            cid = str(it.get("id") or "").strip()
            if not cid or not re.fullmatch(r"T\d+", cid) or not str(it.get("text") or "").strip():
                continue
            if cid not in pool:
                pool[cid] = dict(it)
            else:
                # Completa metadados eventualmente ausentes num dos registros (ex.: score/aspect da canônica + recordId da citação).
                merged = dict(it)
                merged.update({k: v for k, v in pool[cid].items() if v not in (None, "", [])})
                pool[cid] = merged
    return pool


def _clean_specialty_name(raw: str) -> str:
    txt = plain(str(raw or "")).strip().strip(".:;,-()[] ")
    if not txt or len(txt) > 42 or " " in txt:
        return ""
    if not norm(txt).endswith(("logia", "grafia", "metria", "terapia")):
        return ""
    return txt[:1].upper() + txt[1:].lower()


def especialidades_disponiveis(res: dict[str, Any]) -> list[str]:
    """Lista fechada de especialidades reais para a pesquisa: primeiro as atestadas diretamente nos resultados dela,
    seguidas das especialidades canônicas do corpus."""
    attested: list[str] = []

    def add(raw: Any) -> None:
        sp = _clean_specialty_name(str(raw or ""))
        if sp and norm(sp) not in {norm(x) for x in attested}:
            attested.append(sp)

    slots = [res, *(p for p in (res.get("parts") or []) if isinstance(p, dict))]
    for slot in slots:
        if isinstance(slot.get("definologia"), dict):
            add(slot["definologia"].get("especialidade"))
        neo = slot.get("neologia")
        if isinstance(neo, dict) and isinstance(neo.get("verbete"), dict):
            add(neo["verbete"].get("especialidade"))
        for v in [*(slot.get("verbetes") or []), *(slot.get("verbetesMore") or [])]:
            if isinstance(v, dict):
                add(v.get("area"))
    for concept_blocks in (res.get("blocos") or {}).values():
        if isinstance(concept_blocks, dict):
            campos = concept_blocks.get("campos")
            if isinstance(campos, dict):
                for it in campos.get("itens") or []:
                    if isinstance(it, dict):
                        add(it.get("rotulo"))
                        add(it.get("titulo"))

    out = list(attested)
    seen = {norm(x) for x in out}
    for sp in ESPECIALIDADES_CANONICAS:
        if norm(sp) not in seen:
            out.append(sp)
            seen.add(norm(sp))
    return out


def _titulo_artigo(data: dict[str, Any], res: dict[str, Any]) -> tuple[str, bool, list[str]]:
    """(título editorial, é_binomio, conceitos)."""
    raw_term = str(data.get("term") or "").strip()
    multi = res.get("multi")
    parts = [str(p).strip() for p in (multi.get("parts") or []) if str(p).strip()] if isinstance(multi, dict) else []
    if len(parts) >= 2:
        # Preserva o título da consulta quando já exprime a relação; senão compõe o binômio.
        title = raw_term if raw_term else " e ".join(parts)
        return title[:1].upper() + title[1:], True, parts
    defin = res.get("definologia")
    if isinstance(defin, dict) and defin.get("verbete"):
        v_title = _human_title(str(defin["verbete"]))
        if norm(v_title) == norm(raw_term):
            return v_title, False, [v_title]
    title = raw_term[:1].upper() + raw_term[1:] if raw_term else "Pesquisa Conscienciológica"
    return title, False, [title]


def _select_diverse_trechos(pool: dict[str, dict[str, Any]], keep_ids: set[str], budget: int) -> list[str]:
    """Seleciona até `budget` trechos `[T#]` priorizando os já referenciados em blocos/taxonomia, os fixos/fórmulas
    e o equilíbrio entre aspectos e obras."""
    def sort_key(cid: str) -> tuple[int, float, int]:
        it = pool[cid]
        pinned = 1 if (it.get("pinned") or it.get("formula")) else 0
        score = float(it.get("score") if it.get("score") is not None else (it.get("level") or 0) * 2)
        num = int(cid[1:]) if cid[1:].isdigit() else 9999
        return (-pinned, -score, num)

    ordered = sorted(pool, key=sort_key)
    chosen: list[str] = []
    seen: set[str] = set()

    for cid in ordered:
        if cid in keep_ids and len(chosen) < budget:
            chosen.append(cid)
            seen.add(cid)

    # Primeira rodada de diversidade: garante pelo menos 2 por aspecto e por obra entre os de maior nota.
    by_aspect: dict[str, int] = {}
    by_source: dict[str, int] = {}
    for cid in chosen:
        asp = str(pool[cid].get("aspect") or "geral")
        src = str(pool[cid].get("source") or "")
        by_aspect[asp] = by_aspect.get(asp, 0) + 1
        by_source[src] = by_source.get(src, 0) + 1

    for cid in ordered:
        if len(chosen) >= budget:
            break
        if cid in seen:
            continue
        asp = str(pool[cid].get("aspect") or "geral")
        src = str(pool[cid].get("source") or "")
        if by_aspect.get(asp, 0) < 3 or by_source.get(src, 0) < 2:
            chosen.append(cid)
            seen.add(cid)
            by_aspect[asp] = by_aspect.get(asp, 0) + 1
            by_source[src] = by_source.get(src, 0) + 1

    for cid in ordered:
        if len(chosen) >= budget:
            break
        if cid not in seen:
            chosen.append(cid)
            seen.add(cid)
    return chosen


def compilar_insumos(
    data: dict[str, Any],
    pool: dict[str, dict[str, Any]],
    *,
    budget: int,
) -> tuple[str, list[str], list[str]]:
    """Organiza os resultados da pesquisa em dossiê temático enxuto para o Planejador Editorial.
    Devolve `(texto_dossie, ids_selecionados, ids_definicionais)`."""
    res = data.get("result") or {}
    lines: list[str] = []
    priority_ids: set[str] = set()
    def_ids: list[str] = []

    # 1. Âncoras definicionais (Definologia da Seleta, Sentido, blocos de Definologia e trechos fixos/definicionais)
    for cid, it in sorted(pool.items(), key=lambda kv: int(kv[0][1:])):
        if it.get("pinned") or it.get("formula") or it.get("aspect") == "definicao" or it.get("layer") == "definicao":
            if cid not in def_ids:
                def_ids.append(cid)
                priority_ids.add(cid)
            if len(def_ids) >= 10:
                break

    # 2. Sínteses já conferidas de Blocos (quando a pesquisa rodou com blocos ligados)
    exaustivo = budget >= 120
    itens_por_bloco = 8 if exaustivo else 4
    blocos_teto = 40 if exaustivo else 18
    rel_teto = 24 if exaustivo else 12
    tax_teto = 12 if exaustivo else 8
    snippet_chars = 360 if exaustivo else 280

    blocos_all = res.get("blocos") or {}
    blocos_lines: list[str] = []
    for concept, store in blocos_all.items():
        if not isinstance(store, dict):
            continue
        for bid, blk in store.items():
            if not isinstance(blk, dict):
                continue
            itens = blk.get("itens") or []
            sint = str(blk.get("sintese") or "").strip()
            if not itens and not sint:
                continue
            cites = [c for it in itens if isinstance(it, dict) for c in (it.get("citacoes") or []) if c in pool]
            cites.extend(c for c in cit_mod.ids_in(sint) if c in pool)
            uniq_cites = list(dict.fromkeys(cites))
            if not uniq_cites:
                continue
            priority_ids.update(uniq_cites[: 10 if exaustivo else 6])
            if bid == "definologia":
                for c in uniq_cites[:4]:
                    if c not in def_ids:
                        def_ids.insert(0, c)
            resumo_itens = "; ".join(
                f"{it.get('titulo')}: {plain(str(it.get('texto') or ''))[:160 if exaustivo else 140]} [{', '.join(c for c in (it.get('citacoes') or []) if c in pool)}]"
                for it in itens[:itens_por_bloco]
                if isinstance(it, dict) and any(c in pool for c in (it.get("citacoes") or []))
            )
            head = f"[{concept} · {bid}]" if len(blocos_all) > 1 else f"[Bloco {bid}]"
            blocos_lines.append(f"- {head} {sint[:220 if exaustivo else 180]} | {resumo_itens}".strip(" |"))

    if blocos_lines:
        lines.append("BLOCOS TEMÁTICOS JÁ CONFERIDOS NA PESQUISA:")
        lines.extend(blocos_lines[:blocos_teto])
        lines.append("")

    # 3. Relação A × B (quando consulta de múltiplos conceitos)
    rel_blocos = ((res.get("relation") or {}).get("blocos") or {}) if isinstance(res.get("relation"), dict) else {}
    rel_lines: list[str] = []
    for bid, blk in rel_blocos.items():
        if not isinstance(blk, dict):
            continue
        for it in (blk.get("itens") or [])[:itens_por_bloco]:
            if not isinstance(it, dict):
                continue
            cites = [c for c in (it.get("citacoes") or []) if c in pool]
            if cites:
                priority_ids.update(cites)
                rel_lines.append(f"- [Relação · {bid}] {it.get('titulo')}: {plain(str(it.get('texto') or ''))[:180 if exaustivo else 160]} [{', '.join(cites)}]")
    if rel_lines:
        lines.append("SÍNTESES DA RELAÇÃO ENTRE OS CONCEITOS:")
        lines.extend(rel_lines[:rel_teto])
        lines.append("")

    # 4. Grupos Taxonômicos (quando a aba Taxonomia rodou)
    tax = res.get("taxonomia")
    if isinstance(tax, dict) and (tax.get("groups") or []):
        lines.append("GRUPOS TAXONÔMICOS DESCOBERTOS NA CANÔNICA:")
        for grp in (tax.get("groups") or [])[:tax_teto]:
            if not isinstance(grp, dict) or grp.get("id") == "singular":
                continue
            g_ids = [c for c in (grp.get("items") or []) if c in pool]
            if not g_ids:
                continue
            priority_ids.update(g_ids[: 8 if exaustivo else 5])
            lines.append(
                f"- {grp.get('title')}: {plain(str(grp.get('synthesis') or grp.get('criteria') or ''))[:220 if exaustivo else 180]} "
                f"(trechos: {', '.join(g_ids[: 12 if exaustivo else 8])})"
            )
        lines.append("")

    # 5. Seleção diversificada de trechos da Base Canônica agrupados por aspecto/eixo
    selected_ids = _select_diverse_trechos(pool, priority_ids, budget)
    if not def_ids:
        def_ids = selected_ids[:3]

    by_aspect: dict[str, list[str]] = {}
    aspect_names = {
        "definicao": "Definição e Natureza",
        "caracteristicas": "Propriedades e Caracterologia",
        "atributos": "Atributos e Faculdades da Consciência",
        "tipos": "Tipologias e Modalidades",
        "contextos": "Condições, Procedimentos e Aplicação",
        "fenomenos": "Parafatos, Holossoma e Efeitos",
        "relacoes": "Relações Conceituais e Interassistência",
        "contrapontos": "Distinções, Antônimos e Profilaxia",
    }
    for cid in selected_ids:
        it = pool[cid]
        key = "definicao" if (it.get("pinned") or it.get("formula")) else str(it.get("aspect") or "caracteristicas")
        by_aspect.setdefault(key, []).append(cid)

    lines.append("TRECHOS DA BASE CANÔNICA AGRUPADOS POR EIXO TEMÁTICO:")
    for asp_key, cids in by_aspect.items():
        label = aspect_names.get(asp_key, asp_key.capitalize())
        lines.append(f"### Eixo: {label}")
        for cid in cids:
            it = pool[cid]
            concept_tag = f" · conceito={it['concept']}" if it.get("concept") else ""
            snippet = plain(str(it.get("text") or "")).replace("\n", " ")[:snippet_chars]
            title_tag = f" ({_human_title(str(it.get('title') or ''))})" if it.get("title") else ""
            lines.append(f"[{cid} · {it.get('source')}{title_tag}{concept_tag}] {snippet}")
        lines.append("")

    return "\n".join(lines).strip(), selected_ids, def_ids[:5]


def _fallback_plan(
    especialidade: str,
    selected_ids: list[str],
    def_ids: list[str],
    pool: dict[str, dict[str, Any]],
    n_secoes: int,
) -> dict[str, Any]:
    """Plano determinístico de reserva caso o JSON do planejador volte incompleto."""
    buckets: dict[str, list[str]] = {}
    for cid in selected_ids:
        asp = str(pool[cid].get("aspect") or "caracteristicas")
        buckets.setdefault(asp, []).append(cid)
    titles = {
        "definicao": ("Fundamentos e Natureza Conceitual", ("Natureza", "Demarcação")),
        "caracteristicas": ("Propriedades e Dinâmica Constitutiva", ("Propriedades", "Mecanismo")),
        "atributos": ("Atributos e Mobilização Consciencial", ("Atributologia", "Autolucidez")),
        "contextos": ("Aplicação e Qualificação Teática", ("Paratecnologia", "Casuística")),
        "fenomenos": ("Repercussões Holossomáticas e Parafatos", ("Holossoma", "Efeitos")),
        "relacoes": ("Interações Conceituais e Evolutivas", ("Convergências", "Interassistência")),
        "contrapontos": ("Fronteiras Diagnósticas e Profilaxia", ("Distinção", "Profilaxia")),
        "tipos": ("Modalidades e Expressões", ("Tipologia", "Gradiente")),
    }
    secoes: list[dict[str, Any]] = []
    for asp, cids in sorted(buckets.items(), key=lambda kv: -len(kv[1])):
        if len(secoes) >= n_secoes or len(cids) < 2:
            continue
        sub, epigrafes = titles.get(asp, ("Análise Temática", ("Síntese", "Desdobramento")))
        mid = max(1, len(cids) // 2)
        pars = [{"epigrafe": epigrafes[0], "foco": f"Sintetizar {sub.lower()}.", "refs": cids[:min(5, mid + 1)]}]
        if len(cids) >= 3:
            pars.append({"epigrafe": epigrafes[1], "foco": f"Desdobrar implicações de {sub.lower()}.", "refs": cids[max(1, mid - 1):min(8, len(cids))]})
        secoes.append({"subtitulo": sub, "paragrafos": pars})
    if not secoes:
        secoes.append({
            "subtitulo": "Fundamentos e Implicações Conscienciológicas",
            "paragrafos": [{"epigrafe": "Fundamentação", "foco": "Sintetizar os achados centrais da base.", "refs": selected_ids[:5]}],
        })
    return {"especialidade": especialidade, "definologia_refs": def_ids or selected_ids[:3], "secoes": secoes}


def validar_plano(
    raw_plan: dict[str, Any],
    *,
    pool: dict[str, dict[str, Any]],
    selected_ids: list[str],
    def_ids: list[str],
    candidatas: list[str],
    especialidade_fixa: str,
    n_secoes: int,
    pars_max: int,
    refs_par: int = 6,
) -> dict[str, Any]:
    """Garante especialidade real, epígrafes únicas e não banidas, subtítulos substantivos e `[T#]` válidos."""
    by_norm = {norm(c): c for c in candidatas}
    if especialidade_fixa and norm(especialidade_fixa) in by_norm:
        esp = by_norm[norm(especialidade_fixa)]
    else:
        picked = norm(str(raw_plan.get("especialidade") or ""))
        esp = by_norm.get(picked) or candidatas[0]

    valid_def = [r.strip() for r in (raw_plan.get("definologia_refs") or []) if str(r).strip() in pool]
    for d in def_ids:
        if d in pool and d not in valid_def:
            valid_def.append(d)
    valid_def = valid_def[:6] or selected_ids[:3]

    used_epigrafes: set[str] = {"definologia"}
    used_subtitulos: set[str] = set()
    reserva_epigrafes = (
        "Fundamentação", "Mecanismo", "Propriedades", "Dinâmica", "Critérios", "Atributologia",
        "Holossoma", "Parafisiologia", "Distinção", "Convergências", "Teática", "Paratecnologia",
        "Autopesquisa", "Profilaxia", "Cosmoética", "Interassistência", "Qualificação", "Evolutividade",
        "Tipologia", "Casuística", "Parafatos", "Autolucidez", "Discernimento", "Maxiproéxis",
        "Grupocarma", "Desassédio", "Energossoma", "Mentalsoma", "Paracérebro", "Recin",
        "Completismo", "Autorreflexão", "Exemplologia", "Homeostase", "Sinergia", "Síntese",
    )

    clean_secoes: list[dict[str, Any]] = []
    for sec in (raw_plan.get("secoes") or [])[: n_secoes + 1]:
        if not isinstance(sec, dict):
            continue
        sub = re.sub(r"^\s*\d+[.)–—-]\s*", "", plain(str(sec.get("subtitulo") or "")).strip()).strip(".:; ")
        if not sub or norm(sub) in _SUBTITULOS_BANIDOS or norm(sub) in used_subtitulos:
            continue
        clean_pars: list[dict[str, Any]] = []
        for par in (sec.get("paragrafos") or [])[: pars_max + 1]:
            if not isinstance(par, dict):
                continue
            refs = list(dict.fromkeys(str(r).strip() for r in (par.get("refs") or []) if str(r).strip() in pool))[:refs_par]
            if not refs:
                continue
            ep = _clean_epigrafe(str(par.get("epigrafe") or ""), fallback="Síntese")
            if norm(ep) in _EPIGRAFES_BANIDAS or norm(ep) in used_epigrafes:
                ep = next((cand for cand in reserva_epigrafes if norm(cand) not in used_epigrafes), f"Eixo {len(used_epigrafes)}")
            used_epigrafes.add(norm(ep))
            clean_pars.append({
                "epigrafe": ep,
                "foco": plain(str(par.get("foco") or "")).strip()[:240],
                "refs": refs,
            })
        if clean_pars:
            used_subtitulos.add(norm(sub))
            clean_secoes.append({"subtitulo": sub, "paragrafos": clean_pars[:pars_max]})
        if len(clean_secoes) >= n_secoes:
            break

    if not clean_secoes:
        return _fallback_plan(esp, selected_ids, valid_def, pool, n_secoes)
    return {"especialidade": esp, "definologia_refs": valid_def, "secoes": clean_secoes}


def _format_full_trechos(cids: list[str], pool: dict[str, dict[str, Any]]) -> str:
    blocks: list[str] = []
    for cid in cids:
        it = pool.get(cid)
        if not it:
            continue
        title = _human_title(str(it.get("title") or ""))
        header = " · ".join(x for x in (cid, str(it.get("source") or ""), title, f"p. {it['page']}" if it.get("page") else "") if x)
        blocks.append(f"[{header}]\n{str(it.get('text') or '').strip()}")
    return "\n\n".join(blocks)


def _conferir_rascunho(
    draft: dict[str, Any],
    plano: dict[str, Any],
    pool: dict[str, dict[str, Any]],
    *,
    model: str,
    cache_mode: str,
    trace: list[dict[str, Any]],
    emit: Callable[..., None] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], str, int]:
    """Aplica a conferência de prosa fluida sobre a Definologia e os parágrafos das seções.
    Devolve `(definologia_obj, secoes_conferidas, avisos, estado_conferencia, frases_cortadas)`."""
    t_conf = time.perf_counter()
    allowed_all = set(pool)
    texts = {cid: str(it.get("text") or "") for cid, it in pool.items()}

    # Estrutura linear de parágrafos: índice 0 = Definologia; demais = (sec_idx, par_idx, subtitulo, epigrafe, texto_bruto)
    raw_def = _strip_leading_epigrafe(str(draft.get("definologia") or ""), "Definologia")
    raw_units: list[tuple[int, int, str, str, str]] = [(-1, 0, "Definologia", "Definologia", raw_def)]

    draft_secs = draft.get("secoes") or []
    plan_secs = plano.get("secoes") or []
    for s_idx, sec in enumerate(draft_secs):
        if not isinstance(sec, dict):
            continue
        p_sec = plan_secs[s_idx] if s_idx < len(plan_secs) else {}
        sub = plain(str(sec.get("subtitulo") or p_sec.get("subtitulo") or "")).strip().strip(".:; ")
        if not sub:
            continue
        p_pars = p_sec.get("paragrafos") or []
        for p_idx, par in enumerate(sec.get("paragrafos") or []):
            if not isinstance(par, dict):
                continue
            ep_fallback = p_pars[p_idx]["epigrafe"] if p_idx < len(p_pars) else "Síntese"
            ep = _clean_epigrafe(str(par.get("epigrafe") or ep_fallback), fallback=ep_fallback)
            body = _strip_leading_epigrafe(str(par.get("texto") or ""), ep)
            if body:
                raw_units.append((s_idx, p_idx, sub, ep, body))

    # Quebra cada parágrafo em frases para separar afirmações explícitas e pontes que herdam os [T#] do parágrafo.
    parsed_units: list[list[str]] = []
    factual_jobs: list[tuple[int, int, str, list[str]]] = []
    inherited_jobs: list[tuple[int, int, str, list[str]]] = []
    verdicts: dict[tuple[int, int], tuple[str, str, list[str]]] = {}
    dropped_count = 0

    for u_idx, (_s_idx, _p_idx, _sub, _ep, body) in enumerate(raw_units):
        fragments = [f.strip() for f in evidence.split_claims(body) if f.strip()]
        sents: list[str] = []
        for f_idx, frag in enumerate(fragments):
            had_cite = bool(cit_mod.CITE_RE.search(frag))
            cleaned, explicit, _ = cit_mod.verify(frag, allowed_all)
            clean_no_cite = re.sub(r"\s+([.,;:!?])", r"\1", cit_mod.CITE_RE.sub("", cleaned)).strip()
            sents.append(clean_no_cite)
            if not clean_no_cite:
                verdicts[(u_idx, f_idx)] = ("drop", "", [])
            elif explicit:
                factual_jobs.append((u_idx, f_idx, clean_no_cite, explicit))
            elif had_cite:
                # Citava apenas [T#] inexistente: corta.
                verdicts[(u_idx, f_idx)] = ("drop", "", [])
                dropped_count += 1

        para_refs = list(dict.fromkeys(r for (ui, _fi, _st, rs) in factual_jobs if ui == u_idx for r in rs))
        if u_idx == 0 and not para_refs and fragments:
            # Se o modelo omitiu a marca [T#] na Definologia, testa contra os definologia_refs do plano.
            fallback_refs = [r for r in (plano.get("definologia_refs") or []) if r in allowed_all][:4]
            if fallback_refs and sents[0]:
                factual_jobs.append((0, 0, sents[0], fallback_refs))
                para_refs = fallback_refs

        cited_indices = {fi for (ui, fi, _st, _rs) in factual_jobs if ui == u_idx}
        for f_idx, sent in enumerate(sents):
            if f_idx in cited_indices or (u_idx, f_idx) in verdicts:
                continue
            if para_refs:
                inherited_jobs.append((u_idx, f_idx, sent, para_refs))
            else:
                verdicts[(u_idx, f_idx)] = ("drop", "", [])
                dropped_count += 1
        parsed_units.append(sents)

    batch_inputs: list[tuple[str, list[str]]] = [
        *((f"{sent} [{', '.join(refs)}]", refs) for _ui, _fi, sent, refs in factual_jobs),
        *((f"{sent} [{', '.join(refs)}]", refs) for _ui, _fi, sent, refs in inherited_jobs),
    ]
    if emit:
        emit(
            "conferencia",
            "running",
            f"Verificando {len(factual_jobs)} afirmações citadas e {len(inherited_jobs)} pontes argumentativas na Decisions API…",
            details={"verificadas": len(factual_jobs), "pontes": len(inherited_jobs)},
        )
    checks = (
        evidence.check_texts(
            batch_inputs,
            texts,
            joint=True,
            extra_rules=_ARTIGO_DISTINCTION_RULE,
            stage="artigo.sustentacao",
        )
        if batch_inputs
        else []
    )
    n_fac = len(factual_jobs)
    fac_checks = checks[:n_fac]
    inh_checks = checks[n_fac:]

    notices: list[dict[str, Any]] = []
    any_unconfirmed = False
    confirmed_any = False
    integrais_count = 0

    for (u_idx, f_idx, sent, refs), chk in zip(factual_jobs, fac_checks):
        c_keys = set(chk["claims"])
        if "contradicao" in c_keys:
            verdicts[(u_idx, f_idx)] = ("drop", "", [])
            dropped_count += 1
        elif chk["text"]:
            kept_refs = chk["citations"] or refs
            verdicts[(u_idx, f_idx)] = ("keep", sent, kept_refs)
            confirmed_any = True
            integrais_count += 1
        elif c_keys & {"parcial", "incerto"}:
            st_key = "parcial" if "parcial" in c_keys else "incerto"
            verdicts[(u_idx, f_idx)] = (st_key, sent, refs)
            confirmed_any = True
            _, _, sub, ep, _ = raw_units[u_idx]
            notices.append({"secao": sub, "epigrafe": ep, "trecho": sent[:180], "status": st_key, "citacoes": refs})
        elif c_keys & evidence.UNCONFIRMED:
            any_unconfirmed = True
            verdicts[(u_idx, f_idx)] = ("indisponivel", sent, refs)
            _, _, sub, ep, _ = raw_units[u_idx]
            notices.append({"secao": sub, "epigrafe": ep, "trecho": sent[:180], "status": "indisponivel", "citacoes": refs})
        else:
            verdicts[(u_idx, f_idx)] = ("drop", "", [])
            dropped_count += 1

    for (u_idx, f_idx, sent, refs), chk in zip(inherited_jobs, inh_checks):
        c_keys = set(chk["claims"])
        if "contradicao" in c_keys:
            verdicts[(u_idx, f_idx)] = ("drop", "", [])
            dropped_count += 1
        elif c_keys & evidence.UNCONFIRMED:
            any_unconfirmed = True
            verdicts[(u_idx, f_idx)] = ("keep", sent, [])
        elif "sem_evidencia" in c_keys and _DEF_OR_CAUSAL_RE.search(sent):
            verdicts[(u_idx, f_idx)] = ("drop", "", [])
            dropped_count += 1
        else:
            # Frase de articulação argumentativa sem contradição dentro de parágrafo citado segue limpa.
            verdicts[(u_idx, f_idx)] = ("keep", sent, [])

    # Reconstrói cada parágrafo e identifica quais sofreram corte parcial para reparo coesivo.
    rebuilt: list[dict[str, Any] | None] = []
    needs_repair: list[tuple[int, str, list[str]]] = []

    for u_idx, sents in enumerate(parsed_units):
        s_idx, p_idx, sub, ep, _ = raw_units[u_idx]
        kept_pieces: list[str] = []
        para_cites: list[str] = []
        cut_here = False
        for f_idx, _orig in enumerate(sents):
            status, sent_clean, refs = verdicts.get((u_idx, f_idx), ("drop", "", []))
            if status == "drop" or not sent_clean:
                cut_here = True
                continue
            if cut_here and not kept_pieces and _ORPHAN_START_RE.match(sent_clean):
                # Primeira frase sobrevivente abria com anáfora dependente da frase cortada.
                dropped_count += 1
                continue
            if refs:
                punct = sent_clean[-1] if sent_clean[-1] in ".!?;:" else "."
                core = sent_clean[:-1].rstrip() if sent_clean[-1] in ".!?;:" else sent_clean
                piece = f"{core} [{', '.join(refs)}]{punct}"
                for r in refs:
                    if r not in para_cites:
                        para_cites.append(r)
            else:
                piece = sent_clean if sent_clean[-1] in ".!?;:" else f"{sent_clean}."
            kept_pieces.append(cit_mod.normalize_cite_punctuation(piece))

        if not kept_pieces or not para_cites:
            rebuilt.append(None)
            continue
        joined = " ".join(kept_pieces).strip()
        rebuilt.append({
            "s_idx": s_idx,
            "p_idx": p_idx,
            "subtitulo": sub,
            "epigrafe": ep,
            "texto": joined,
            "citacoes": para_cites,
        })
        if cut_here and len(sents) > 1:
            needs_repair.append((u_idx, joined, para_cites))

    if emit:
        emit(
            "conferencia",
            "done",
            f"Conferência concluída: {integrais_count} integrais, {len(notices)} nuance(s) preservada(s), {dropped_count} corte(s).",
            stage_ms=round((time.perf_counter() - t_conf) * 1000),
            details={
                "verificadas": len(factual_jobs),
                "pontes": len(inherited_jobs),
                "integrais": integrais_count,
                "nuances": len(notices),
                "cortadas": dropped_count,
            },
        )

    # Reparo seletivo em lote único apenas nos parágrafos sobreviventes que tiveram corte interno.
    if needs_repair:
        t_rep = time.perf_counter()
        payload_lines = [
            f"[{u_idx}] Epígrafe: {rebuilt[u_idx]['epigrafe']} | Texto sobrevivente: {txt}"  # type: ignore[index]
            for u_idx, txt, _refs in needs_repair
            if rebuilt[u_idx] is not None
        ]
        repaired_ok = 0
        if payload_lines:
            if emit:
                emit(
                    "reparo",
                    "running",
                    f"Ajustando a fluidez de {len(payload_lines)} parágrafo(s) após cortes e reconferindo na Decisions API…",
                    details={"tentados": len(payload_lines)},
                )
            try:
                raw_rep = ms.llm(
                    REPAIR_SYSTEM,
                    "PARÁGRAFOS PARA AJUSTE COESIVO:\n" + "\n\n".join(payload_lines),
                    model=model,
                    effort=config.effort_for(model, "low"),
                    verbosity="low",
                    rag=False,
                    trace=trace,
                    cache=cache_mode,
                    response_schema=REPAIR_SCHEMA,
                )
                rep_data = json.loads(raw_rep or "{}")
                candidates: list[tuple[int, str, list[str]]] = []
                for row in rep_data.get("itens") or []:
                    idx = int(row.get("idx", -1))
                    if 0 <= idx < len(rebuilt) and rebuilt[idx] is not None:
                        allowed_para = set(rebuilt[idx]["citacoes"])  # type: ignore[index]
                        rep_clean, rep_refs, invalid = cit_mod.verify(
                            _strip_leading_epigrafe(str(row.get("texto") or ""), rebuilt[idx]["epigrafe"]),  # type: ignore[index]
                            allowed_para,
                        )
                        if rep_clean and rep_refs and not invalid:
                            candidates.append((idx, cit_mod.normalize_cite_punctuation(rep_clean), rep_refs))
                if candidates:
                    rep_checks = evidence.check_texts(
                        [(txt, refs) for _idx, txt, refs in candidates],
                        texts,
                        joint=True,
                        extra_rules=_ARTIGO_DISTINCTION_RULE,
                        stage="artigo.reparo",
                    )
                    for (idx, txt, refs), chk in zip(candidates, rep_checks):
                        if "contradicao" not in chk["claims"] and "sem_evidencia" not in chk["claims"]:
                            rebuilt[idx]["texto"] = txt  # type: ignore[index]
                            rebuilt[idx]["citacoes"] = refs  # type: ignore[index]
                            repaired_ok += 1
            except (ms.SERVICE_ERRORS, ValueError, KeyError, TypeError):
                log.debug("Artigo: reparo coesivo indisponível; preservando frases aprovadas", exc_info=True)
        if emit:
            emit(
                "reparo",
                "done",
                f"{repaired_ok} de {len(payload_lines)} parágrafo(s) recomposto(s) e reconferido(s).",
                stage_ms=round((time.perf_counter() - t_rep) * 1000),
                details={"reparados": repaired_ok, "tentados": len(payload_lines)},
            )
    elif emit:
        emit(
            "reparo",
            "skipped",
            "Nenhum parágrafo precisou de reparo — prosa aprovada na primeira passada.",
            stage_ms=0,
            details={"reparados": 0, "tentados": 0},
        )

    # Garante a Definologia na abertura: se caiu por completo, monta síntese fiel direta sobre o 1º trecho definicional.
    def_obj = rebuilt[0]
    if def_obj is None:
        anchor_cid = next((r for r in (plano.get("definologia_refs") or []) if r in pool), next(iter(pool)))
        anchor_txt = plain(str(pool[anchor_cid].get("text") or "")).strip()
        first_sent = evidence.split_claims(anchor_txt)[0].strip().rstrip(".!?;")
        first_sent = _strip_leading_epigrafe(first_sent, "Definologia").rstrip(".!?;")
        def_obj = {
            "texto": f"{first_sent} [{anchor_cid}].",
            "citacoes": [anchor_cid],
        }
    else:
        def_obj = {"texto": def_obj["texto"], "citacoes": def_obj["citacoes"]}

    sec_map: dict[int, dict[str, Any]] = {}
    for item in rebuilt[1:]:
        if item is None:
            continue
        slot = sec_map.setdefault(item["s_idx"], {"subtitulo": item["subtitulo"], "paragrafos": []})
        slot["paragrafos"].append({
            "epigrafe": item["epigrafe"],
            "texto": item["texto"],
            "citacoes": item["citacoes"],
        })
    secoes_finais = [sec_map[k] for k in sorted(sec_map) if sec_map[k]["paragrafos"]]

    if any_unconfirmed and not confirmed_any:
        estado = "indisponivel"
    elif notices or any_unconfirmed:
        estado = "parcial"
    else:
        estado = "conferido"

    return def_obj, secoes_finais, notices, estado, dropped_count


def montar_markdown(titulo: str, especialidade: str, definologia: dict[str, Any], secoes: list[dict[str, Any]]) -> str:
    """Versão linear em Markdown conscienciológico com `[T#]` para auditoria e leitura."""
    lines = [f"# {titulo}", f"*{especialidade}*", "", f"**Definologia.** {definologia['texto']}", ""]
    for idx, sec in enumerate(secoes, 1):
        lines.append(f"## {idx}. {sec['subtitulo']}")
        lines.append("")
        for par in sec["paragrafos"]:
            lines.append(f"**{par['epigrafe']}.** {par['texto']}")
            lines.append("")
    return "\n".join(lines).strip()


def citacoes_novas_artigo(res: dict[str, Any], pool: dict[str, dict[str, Any]], cids: list[str]) -> list[dict[str, Any]]:
    """Devolve os trechos da canônica citados pelo artigo que ainda não constavam em `result.citations`."""
    have = {str(c.get("id") or "") for c in (res.get("citations") or []) if isinstance(c, dict)}
    added: list[dict[str, Any]] = []
    for cid in cids:
        if cid not in have and cid in pool:
            it = pool[cid]
            added.append({
                "id": cid,
                "source": str(it.get("source") or ""),
                "indexId": str(it.get("indexId") or ""),
                "row": it.get("row"),
                "title": plain(str(it.get("title") or "")),
                "page": str(it.get("page") or ""),
                "number": str(it.get("number") or ""),
                "text": str(it.get("text") or ""),
                **({"trimmed": bool(it["trimmed"])} if "trimmed" in it else {}),
                **({"contextRows": list(it["contextRows"])} if isinstance(it.get("contextRows"), list) else {}),
                **({"leadRow": it["leadRow"]} if it.get("leadRow") is not None else {}),
                **({"recordId": str(it["recordId"])} if it.get("recordId") else {}),
                **({"corpusRevision": (res.get("provenance") or {}).get("corpusFingerprint")}
                   if (res.get("provenance") or {}).get("corpusFingerprint") else {}),
            })
            have.add(cid)
    return added


def gerar(
    data: dict[str, Any],
    params: dict[str, Any],
    *,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Gera e confere o artigo conscienciológico sobre `data`, grava em `data['result']['artigo']` e soma o uso de IA
    em `data['result']['llm']` (etapa `artigo`). Devolve `(artigo, novas_citacoes)`."""
    trace: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []

    def _run() -> tuple[dict[str, Any], list[dict[str, Any]]]:
        ms.sink_llm(trace)
        ms.track_decisions(decisions)
        return _gerar_interno(data, params, trace, decisions, on_event=on_event)

    artigo_res, novas = contextvars.copy_context().run(_run)
    if trace or decisions:
        llm = data.setdefault("result", {}).setdefault("llm", {})
        add_step_usage(llm, "artigo", trace, decisions)
    return artigo_res, novas


def _gerar_interno(
    data: dict[str, Any],
    params: dict[str, Any],
    trace: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
    *,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    t0 = time.perf_counter()

    def emit(
        stage: str,
        status: str,
        message: str,
        *,
        stage_ms: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        if on_event is None:
            return
        payload: dict[str, Any] = {
            "type": "stage",
            "stage": stage,
            "status": status,
            "message": message,
            "elapsedMs": round((time.perf_counter() - t0) * 1000),
        }
        if stage_ms is not None:
            payload["stageMs"] = stage_ms
        if details:
            payload["details"] = details
        on_event(payload)

    st = data.get("settings") or {}
    if st.get("researchMode") == "corpus":
        raise ArtigoIndisponivel("A redação de artigo conscienciológico está disponível apenas nas pesquisas do Deep Research.")

    emit("insumos", "running", "Lendo a Base Canônica e compilando os eixos temáticos da pesquisa…")
    t_ins = time.perf_counter()
    res = data.setdefault("result", {})
    pool = _canon_pool(res)
    if len(pool) < 3:
        raise ArtigoIndisponivel("A base canônica desta pesquisa tem menos de 3 trechos avaliados, insuficiente para sustentar um artigo.")

    model = str(params.get("model") or st.get("reasoningModel") or config.DEFAULTS["reasoningModel"])
    if model not in config.MODELS:
        model = config.DEFAULTS["reasoningModel"]
    raw_effort = str(params.get("effort") or st.get("dossieEffort") or "medium")
    effort = config.effort_for(model, raw_effort if raw_effort in ("low", "medium", "high") else "medium")

    ext_key = str(params.get("extensao") or "padrao")
    if ext_key not in EXTENSOES:
        ext_key = "padrao"
    spec = EXTENSOES[ext_key]

    enfoque_key = str(params.get("enfoque") or "teatico")
    if enfoque_key not in ENFOQUES:
        enfoque_key = "teatico"

    citacao_word = str(params.get("citacaoWord") or "bibliografico")
    if citacao_word not in ("bibliografico", "numerado"):
        citacao_word = "bibliografico"

    esp_fixa = str(params.get("especialidade") or "").strip()
    direcionamento = plain(str(params.get("direcionamento") or "")).strip()[:240]
    # Quando o usuário regenera na aba, atualiza a chamada principal para refletir novos parâmetros/criatividade.
    cache_mode = "refresh" if params.get("regenerar") else ("use" if st.get("llmCache", True) else "refresh")

    titulo, is_binomio, conceitos = _titulo_artigo(data, res)
    candidatas = especialidades_disponiveis(res)
    dossie_texto, selected_ids, def_ids = compilar_insumos(data, pool, budget=spec["pool"])
    obras_pool = len({str(pool[cid].get("source") or "") for cid in selected_ids if pool[cid].get("source")})
    eixos_labels = [
        line.removeprefix("### Eixo:").strip()
        for line in dossie_texto.splitlines()
        if line.startswith("### Eixo:")
    ]
    blocos_count = sum(
        1
        for store in (res.get("blocos") or {}).values()
        if isinstance(store, dict)
        for blk in store.values()
        if isinstance(blk, dict) and ((blk.get("itens") or []) or str(blk.get("sintese") or "").strip())
    )
    tax_count = len((res.get("taxonomia") or {}).get("grupos") or []) if isinstance(res.get("taxonomia"), dict) else 0
    emit(
        "insumos",
        "done",
        f"Dossiê temático compilado: {len(selected_ids)} trechos de {obras_pool} obra(s) em {len(eixos_labels)} eixo(s).",
        stage_ms=round((time.perf_counter() - t_ins) * 1000),
        details={
            "canonTotal": len(pool),
            "selecionados": len(selected_ids),
            "obras": obras_pool,
            "blocosUsados": blocos_count,
            "taxonomiaUsada": tax_count,
            "eixos": eixos_labels,
            "definicionais": def_ids[:5],
            "especialidadesCandidatas": candidatas[:5],
        },
    )

    n_secoes = min(spec["secoes"], max(2, len(selected_ids) // 3))
    acepcao_line = f"Acepção delimitada na pesquisa: {st['acepcao']}\n" if st.get("acepcao") else ""
    binomio_line = (
        f"Natureza da consulta: BINÔMIO / RELAÇÃO entre os conceitos {', '.join(f'«{c}»' for c in conceitos)}. "
        "O artigo e a Definologia devem tratar diretamente a interação, convergências, distinções e complementaridade "
        "entre esses conceitos.\n"
        if is_binomio
        else f"Natureza da consulta: conceito «{titulo}».\n"
    )
    esp_instruction = (
        f"Especialidade fixada pelo pesquisador (mantenha exatamente esta): {esp_fixa}\n"
        if esp_fixa and norm(esp_fixa) in {norm(c) for c in candidatas}
        else f"Especialidades reais permitidas (escolha UMA): {', '.join(candidatas[:36])}\n"
    )
    dir_line = (
        f"Direcionamento editorial opcional do pesquisador (atenda apenas no que os trechos sustentarem): «{direcionamento}»\n"
        if direcionamento
        else ""
    )

    exaustivo_line = (
        "MODO COMPLETO (COBERTURA MÁXIMA): explore ao máximo TODAS as ideias, dimensões, propriedades, critérios, "
        "técnicas, efeitos, atributos, parafatos, distinções e relações presentes no dossiê do Deep Research. "
        "Estruture um artigo de fôlego amplo e abrangente, com parágrafos densos (3 a 5 frases articuladas cada) "
        "e máxima diversidade de trechos [T#] sem repetição.\n"
        if ext_key == "completo"
        else ""
    )

    plan_user = (
        f"TÍTULO DO ARTIGO: {titulo}\n"
        f"{binomio_line}"
        f"{acepcao_line}"
        f"{esp_instruction}"
        f"META ESTRUTURAL: {n_secoes} seções temáticas, com {spec['pars_min']} a {spec['pars_max']} parágrafos por seção.\n"
        f"ENFOQUE EDITORIAL: {ENFOQUES[enfoque_key]}\n"
        f"{exaustivo_line}"
        f"{dir_line}\n"
        f"DOSSIÊ TEMÁTICO DA PESQUISA:\n{dossie_texto}"
    )

    t_plan = time.perf_counter()
    emit(
        "plano",
        "running",
        f"Estruturando {n_secoes} seções temáticas, especialidade e mapa de epígrafes com {model}…",
        details={"model": model, "metaSecoes": n_secoes},
    )
    try:
        raw_plan_str = ms.llm(
            PLAN_SYSTEM,
            plan_user,
            model=model,
            effort=config.effort_for(model, "low"),
            verbosity="low",
            rag=False,
            trace=trace,
            cache=cache_mode,
            response_schema=PLAN_SCHEMA,
        )
        parsed_plan = json.loads(raw_plan_str or "{}")
    except (ms.SERVICE_ERRORS, ValueError, TypeError):
        log.warning("Artigo: falha ao gerar plano estruturado; usando plano determinístico", exc_info=True)
        parsed_plan = {}

    plano = validar_plano(
        parsed_plan,
        pool=pool,
        selected_ids=selected_ids,
        def_ids=def_ids,
        candidatas=candidatas,
        especialidade_fixa=esp_fixa,
        n_secoes=n_secoes,
        pars_max=spec["pars_max"],
        refs_par=spec["refs_par"],
    )
    total_plan_pars = sum(len(s["paragrafos"]) for s in plano["secoes"])
    emit(
        "plano",
        "done",
        f"Especialidade «{plano['especialidade']}» definida · {len(plano['secoes'])} seções e {total_plan_pars} epígrafes únicas validadas.",
        stage_ms=round((time.perf_counter() - t_plan) * 1000),
        details={
            "especialidade": plano["especialidade"],
            "definologiaRefs": plano["definologia_refs"],
            "secoes": [
                {
                    "subtitulo": s["subtitulo"],
                    "epigrafes": [p["epigrafe"] for p in s["paragrafos"]],
                    "refsCount": len({r for p in s["paragrafos"] for r in p["refs"]}),
                }
                for s in plano["secoes"]
            ],
        },
    )

    # Reúne os textos completos de todos os [T#] alocados no plano (+ folga dos mais bem avaliados) para a redação.
    plan_cids: list[str] = list(plano["definologia_refs"])
    for sec in plano["secoes"]:
        for par in sec["paragrafos"]:
            for r in par["refs"]:
                if r not in plan_cids:
                    plan_cids.append(r)
    for extra_cid in selected_ids:
        if len(plan_cids) >= spec["pool"]:
            break
        if extra_cid not in plan_cids:
            plan_cids.append(extra_cid)

    write_user = (
        f"TÍTULO DO ARTIGO: {titulo}\n"
        f"ESPECIALIDADE ESCOLHIDA: {plano['especialidade']}\n"
        f"{binomio_line}"
        f"{acepcao_line}"
        f"ENFOQUE EDITORIAL: {ENFOQUES[enfoque_key]}\n"
        f"{exaustivo_line}"
        f"{dir_line}\n"
        f"PLANO EDITORIAL APROVADO (siga os subtítulos, epígrafes e `[T#]` indicados):\n"
        f"{json.dumps(plano, ensure_ascii=False, indent=2)}\n\n"
        f"TEXTO INTEGRAL DOS TRECHOS `[T#]` DISPONÍVEIS:\n"
        f"{_format_full_trechos(plan_cids, pool)}"
    )

    effort_pt = {"low": "baixo", "medium": "médio", "high": "alto"}.get(effort, effort)
    t_write = time.perf_counter()
    emit(
        "redacao",
        "running",
        f"Redigindo Definologia e {total_plan_pars} parágrafos epigrafados com {model} (esforço {effort_pt}) sobre {len(plan_cids)} trechos…",
        details={"model": model, "effort": effort, "trechosLidos": len(plan_cids), "paragrafosAlvo": total_plan_pars + 1},
    )
    raw_write_str = ms.llm(
        WRITE_SYSTEM,
        write_user,
        model=model,
        effort=effort,
        verbosity="high" if ext_key in ("aprofundado", "completo") else "medium",
        rag=False,
        trace=trace,
        cache=cache_mode,
        response_schema=WRITE_SCHEMA,
        timeout=240 if ext_key == "completo" else config.LLM_TIMEOUT,
    )
    try:
        draft = json.loads(raw_write_str or "{}")
    except ValueError as exc:
        raise ArtigoIndisponivel("O modelo devolveu uma estrutura inválida ao redigir o artigo.") from exc

    draft_secs = draft.get("secoes") or []
    draft_pars = 1 + sum(len(s.get("paragrafos") or []) for s in draft_secs if isinstance(s, dict))
    draft_words = len(plain(str(draft.get("definologia") or "")).split()) + sum(
        len(plain(str(p.get("texto") or "")).split())
        for s in draft_secs
        if isinstance(s, dict)
        for p in (s.get("paragrafos") or [])
        if isinstance(p, dict)
    )
    emit(
        "redacao",
        "done",
        f"Rascunho concluído: {len(draft_secs)} seções, {draft_pars} parágrafos e ~{draft_words} palavras.",
        stage_ms=round((time.perf_counter() - t_write) * 1000),
        details={
            "secoes": len(draft_secs),
            "paragrafos": draft_pars,
            "palavras": draft_words,
            "trechosLidos": len(plan_cids),
            "model": model,
            "effort": effort,
        },
    )

    definologia_obj, secoes_finais, avisos, estado_conf, cortadas = _conferir_rascunho(
        draft,
        plano,
        pool,
        model=model,
        cache_mode=cache_mode,
        trace=trace,
        emit=emit,
    )
    if not secoes_finais:
        raise ArtigoIndisponivel("A conferência no corpus não encontrou afirmações suficientes para sustentar as seções do artigo.")

    t_bib = time.perf_counter()
    emit(
        "bibliografia",
        "running",
        "Formatando citações (Livro, capítulo, seção, página) e montando Referências do Corpus…",
    )
    all_cited: list[str] = list(definologia_obj["citacoes"])
    for sec in secoes_finais:
        for par in sec["paragrafos"]:
            for r in par["citacoes"]:
                if r not in all_cited:
                    all_cited.append(r)

    bib_map = {cid: formatar_citacao_bibliografica(pool[cid]) for cid in all_cited if cid in pool}
    referencias = montar_referencias_corpus(all_cited, pool)
    md = montar_markdown(titulo, plano["especialidade"], definologia_obj, secoes_finais)

    # Custo desta geração específica (LLM + Decisions).
    llm_cost = sum(config.usage_cost(t["model"], t, one_call=True) for t in trace)
    from . import mainserver_telemetria as telemetria

    dec_usage = telemetria.decisions_usage(telemetria.snapshot_decisions(decisions))
    dec_cost = config.usage_cost(config.DECISIONS_MODEL, dec_usage) if dec_usage.get("calls") else 0.0

    total_pars = 1 + sum(len(s["paragrafos"]) for s in secoes_finais)
    palavras = len(plain(cit_mod.CITE_RE.sub("", md)).split())
    obras_citadas = len({bib_map[c]["obra"] for c in bib_map if bib_map[c]["obra"]})

    artigo_payload: dict[str, Any] = {
        "titulo": titulo,
        "especialidade": plano["especialidade"],
        "binomio": is_binomio,
        "definologia": definologia_obj,
        "secoes": secoes_finais,
        "markdown": md,
        "citacoes": all_cited,
        "citacoesBibliografia": bib_map,
        "referencias": referencias,
        "estadoConferencia": estado_conf,
        "avisosConferencia": avisos,
        "especialidadesDisponiveis": candidatas[:40],
        "params": {
            "model": model,
            "effort": effort,
            "extensao": ext_key,
            "enfoque": enfoque_key,
            "especialidade": esp_fixa,
            "direcionamento": direcionamento,
            "citacaoWord": citacao_word,
        },
        "stats": {
            "secoes": len(secoes_finais),
            "paragrafos": total_pars,
            "palavras": palavras,
            "trechosCitados": len(all_cited),
            "obrasCitadas": obras_citadas,
            "frasesCortadas": cortadas,
            "ms": round((time.perf_counter() - t0) * 1000),
            "custoUsd": round(llm_cost + dec_cost, 5),
            "geradoEm": dt.datetime.now().isoformat(timespec="seconds"),
        },
    }

    novas = citacoes_novas_artigo(res, pool, all_cited)
    if novas:
        res.setdefault("citations", []).extend(novas)
    res["artigo"] = artigo_payload
    emit(
        "bibliografia",
        "done",
        f"{len(all_cited)} trechos mapeados em {obras_citadas} obra(s) · {len(referencias)} referência(s) bibliográfica(s).",
        stage_ms=round((time.perf_counter() - t_bib) * 1000),
        details={
            "trechosCitados": len(all_cited),
            "obrasCitadas": obras_citadas,
            "referencias": len(referencias),
            "custoUsd": round(llm_cost + dec_cost, 5),
        },
    )
    return artigo_payload, novas
