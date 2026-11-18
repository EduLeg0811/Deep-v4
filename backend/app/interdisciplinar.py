"""Relações Interdisciplinares (card `especialidades`): mapeamento dinâmico por afinidade + pesquisa paralela por área.

Em duas etapas:
1. Curadoria das áreas: com base no termo, na acepção confirmada, no sentido e na base temática da Conscienciologia,
   seleciona dinamicamente de 3 a 6 áreas externas distribuídas por quatro eixos de afinidade (disciplinas-núcleo,
   filosofia/tradições sapienciais, ciências correlatas e fronteiras), sem repetir a Conscienciologia como card à parte.
2. Aprofundamento em paralelo (padrão: `gpt-6.1-terra`, esforço `high`, `web_search` ativo):
   cada área externa investiga conceitos análogos, aproximações e distinções em face da Conscienciologia, principais
   autores, obras (título e ano) e citações ipsis litteris verificadas.
"""
from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import as_completed
from typing import Any

from . import mainserver as ms
from .citations import CitationBank
from .config import DEFAULTS, role_model
from .prompts_common import focus_line
from .steps import NO_EVIDENCE_NOTE, _cache_mode, _checked

log = logging.getLogger("deepresearch.interdisciplinar")

MIN_AREAS = 3  # 1.6.000: de 7–14 para 3–6 (era a maior parte do custo da pesquisa)
MAX_AREAS = 6

EXTERNAL_MACRODOMAINS = (
    "direito_etica",
    "filosofia",
    "psicologia_mente",
    "neuro_saude",
    "ciencias_sociais",
    "educacao",
    "espiritualidade",
    "ciencias_exatas_sistemas",
    "artes_linguagem",
    "interdisciplinar",
)

MACRODOMAINS = (
    "conscienciologia",
    *EXTERNAL_MACRODOMAINS,
)

EXTERNAL_AXES = (
    "nucleo",
    "filosofia_tradicoes",
    "ciencias_humanas_naturais",
    "fronteiras",
)

AXES = (
    "conscienciologia",
    *EXTERNAL_AXES,
)

AXIS_LABELS: dict[str, str] = {
    "conscienciologia": "Paradigma Consciencial",
    "nucleo": "Disciplina-núcleo",
    "filosofia_tradicoes": "Filosofia e Tradições",
    "ciencias_humanas_naturais": "Ciências Correlatas",
    "fronteiras": "Fronteiras Contemporâneas",
}

_PAREN_URL_LINK_RE = re.compile(r"\s*\(\[[^\]]+\]\(https?://[^)]+\)\)")
_URL_LINK_RE = re.compile(r"\[([^\]]+)\]\(https?://[^)]+\)")
_PAREN_DOMAIN_RE = re.compile(
    r"\s*\((?:https?://)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\."
    r"(?:com|org|net|edu|gov|info|io|int|mil|sci|med|health|br|pt|uk|de|fr|es|it|nl|ch|ca|au|jp|app|dev|site|online|wiki|blog)"
    r"(?:/[^)\s]*)?\)"
)
_BARE_UTM_RE = re.compile(r"\s*\(?\bhttps?://\S+\)?")
_CITE_BRACKET_RE = re.compile(r"【[^】]*】")
_STRIP_QUOTES = ' "\'«»“”'


def _clean_text(s: Any) -> str:
    text = str(s or "").strip()
    if not text:
        return ""
    text = _CITE_BRACKET_RE.sub("", text)
    # Remove citações web_search inteiras entre parênteses `([dominio](https://...))` antes de desempacotar links inline
    text = _PAREN_URL_LINK_RE.sub("", text)
    text = _URL_LINK_RE.sub(r"\1", text)
    text = _PAREN_DOMAIN_RE.sub("", text)
    if "utm_source=" in text or "http://" in text or "https://" in text:
        text = _BARE_UTM_RE.sub("", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


MAP_SYSTEM = """Você é pesquisador enciclopédico encarregado de planejar o painel «Relações Interdisciplinares» de um conceito em estudo na Conscienciologia.

TAREFA (ETAPA 1 — CURADORIA DAS ÁREAS)
Dado o TERMO (e, quando houver, sua acepção confirmada, síntese de sentido, vizinhos e trechos da base temática), defina dinamicamente o conjunto de áreas do conhecimento que dialogam de modo substantivo com esse conceito — evitando listas fixas e evitando analogias frouxas ou metafóricas.

REGRAS DE SELEÇÃO E QUANTIDADE
- Selecione de 3 a 6 áreas EXTERNAS do conhecimento (o teto é 6; prefira menos áreas se o termo for muito restrito, nunca preencha com comparações superficiais).
- NÃO inclua a Conscienciologia (nem nenhuma especialidade da Conscienciologia) na lista: todas as áreas selecionadas já serão comparadas à Conscienciologia nos cards.
- Se o termo ou expressão tiver origem ou uso consagrado fora da Conscienciologia, essa área de origem vem em primeiro lugar.
- Distribua as áreas externas pelos 4 eixos de afinidade (escolhendo apenas os que trazem diálogo real para ESTE termo):
  1. "nucleo": disciplinas e subáreas que estudam diretamente o mesmo fenômeno, problema ou objeto;
  2. "filosofia_tradicoes": escolas filosóficas, tradições éticas ou sistemas sapienciais/espirituais com constructo equivalente reconhecido;
  3. "ciencias_humanas_naturais": ciências empíricas, humanas, sociais, cognitivas, biomédicas ou sistêmicas com pesquisa consolidada correlata;
  4. "fronteiras": campos interdisciplinares ou contemporâneos emergentes onde o tema ganha formulação moderna.
- Prefira sempre a subárea precisa à área genérica (ex.: «Filosofia do Direito» ou «Direito Cosmopolita» em vez de apenas «Direito»; «Neurofenomenologia» ou «Psicologia Moral» em vez de apenas «Psicologia»).
- Sem redundância: duas subáreas que diriam essencialmente a mesma coisa viram uma só.
- Para cada área planejada, preencha:
  - "area": nome claro da área/subárea;
  - "eixo": um dos 4 eixos externos;
  - "macrodominio": categoria temática mais próxima para ícones;
  - "equivalente": conceito(s) equivalente(s) ou análogo(s) naquela área (vazio se usar exatamente o mesmo termo);
  - "foco": recorte específico em 1 frase do que investigar nessa área em relação ao termo;
  - "conceitos_alvo": 2 a 4 constructos, teses ou correntes-chave daquela área a examinar.

Responda exclusivamente no JSON do esquema."""

MAP_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["areas"],
    "properties": {
        "areas": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["area", "eixo", "macrodominio", "equivalente", "foco", "conceitos_alvo"],
                "properties": {
                    "area": {"type": "string"},
                    "eixo": {"type": "string", "enum": list(EXTERNAL_AXES)},
                    "macrodominio": {"type": "string", "enum": list(EXTERNAL_MACRODOMAINS)},
                    "equivalente": {"type": "string"},
                    "foco": {"type": "string"},
                    "conceitos_alvo": {"type": "string"},
                },
            },
        },
    },
}

AREA_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "area",
        "equivalente",
        "sintese",
        "conceitos_analogos",
        "convergencias",
        "divergencias",
        "autores",
        "obras",
        "citacoes",
        "pontes",
    ],
    "properties": {
        "area": {"type": "string"},
        "equivalente": {"type": "string"},
        "sintese": {"type": "string"},
        "conceitos_analogos": {"type": "string"},
        "convergencias": {"type": "string"},
        "divergencias": {"type": "string"},
        "autores": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["nome", "contribuicao"],
                "properties": {
                    "nome": {"type": "string"},
                    "contribuicao": {"type": "string"},
                },
            },
        },
        "obras": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["titulo", "ano"],
                "properties": {
                    "titulo": {"type": "string"},
                    "ano": {"type": "string"},
                },
            },
        },
        "citacoes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["texto", "autor", "obra_ano"],
                "properties": {
                    "texto": {"type": "string"},
                    "autor": {"type": "string"},
                    "obra_ano": {"type": "string"},
                },
            },
        },
        "pontes": {"type": "string"},
    },
}

def _is_conscienciologia_area(spec: dict[str, Any]) -> bool:
    area = _clean_text(spec.get("area")).lower()
    return spec.get("eixo") == "conscienciologia" or area.startswith("conscienciolog")

EXTERNAL_AREA_SYSTEM = """Você é pesquisador interdisciplinar sênior comparando uma área específica do conhecimento ao conceito estudado na Conscienciologia.

TAREFA
Pesquise com rigor histórico e bibliográfico a área designada e produza UM bloco analítico denso, preciso e verificável sobre como essa área aborda o tema e como ela conversa e diverge da Conscienciologia.

USO DE BUSCA WEB E REGRA RÍGIDA ANTI-ALUCINAÇÃO
- Quando a busca web estiver ativa, consulte fontes acadêmicas e bibliográficas confiáveis para conferir: (1) nomes exatos e anos de publicação das obras; (2) formulações exatas dos autores; (3) trechos literais IPSIS LITTERIS publicados pelos autores da área.
- CITAÇÕES IPSIS LITTERIS ("citacoes"): SÓ inclua uma citação se o trecho literal exato estiver comprovadamente verificado (preferencialmente encontrado nos resultados da busca web nesta chamada). É PROIBIDO fabricar aspas, parafrasear como se fosse literal ou citar "de cabeça" sem certeza. Se não houver verificação literal segura, devolva `citacoes: []`.
- OBRAS ("obras"): informe APENAS "titulo" e "ano" (ex.: `"titulo": "A Paz Perpétua", "ano": "1795"`). Sem subtítulos extensos, sem editora, sem página, sem URL.
- NUNCA coloque URLs, links Markdown `[texto](http...)`, tags de domínio entre parênteses como `(pubmed.ncbi.nlm.nih.gov)` ou `(doi.org)`, `utm_source` ou marcadores 【...】 em nenhum campo do JSON (inclusive em `obra_ano` e `contribuicao`).
- NÃO invente citações `[T#]` do corpus da Conscienciologia; ao mencionar a Conscienciologia nas aproximações e distinções, apoie-se no resumo da base fornecido no pedido.

INSTRUÇÕES POR CAMPO (JSON)
- "area": nome da área/subárea.
- "equivalente": nome do(s) conceito(s) equivalente(s) ou análogo(s) na área (ou vazio se coincidir).
- "sintese": síntese objetiva em 1 frase curta (máximo ~25 palavras) resumindo qual é a principal conexão/analogia dessa área com o termo.
- "conceitos_analogos": 1 parágrafo denso apresentando os conceitos/teses dessa área que conversam com o termo e como a própria disciplina os define.
- "convergencias": 1 parágrafo analítico explicitando onde há convergência conceitual, estrutural ou prática com a Conscienciologia (sem rodeios vagos).
- "divergencias": 1 parágrafo analítico explicitando onde divergem (pressupostos ontológicos, método, reducionismo fisicalista ou normativo vs. paradigma consciencial, holossoma, multidimensionalidade, cosmoética, seriéxis).
- "autores": 2 a 5 autores-chave da área que estudaram essa ideia, com 1 frase sobre a contribuição específica de cada um.
- "obras": 2 a 5 obras seminais ou específicas que tratam dessa ideia (APENAS título e ano).
- "citacoes": 1 ou 2 trechos literais verificados (`texto` sem aspas externas — o sistema põe aspas —, `autor`, `obra_ano`), ou `[]` se não verificado literalmente.
- "pontes": 1 parágrafo curto sobre desdobramentos teóricos ou investigativos desse cruzamento interdisciplinar (ou "" se redundante)."""


def _sanitize_area(raw: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any] | None:
    area = _clean_text(raw.get("area") or meta.get("area")).rstrip(":")
    conceitos = _clean_text(raw.get("conceitos_analogos"))
    aprox = _clean_text(raw.get("convergencias") or raw.get("aproximacoes"))
    dist = _clean_text(raw.get("divergencias") or raw.get("distincoes"))
    if not area or not (conceitos or aprox or dist):
        return None
    eq = _clean_text(raw.get("equivalente") or meta.get("equivalente")).strip("()").strip()
    if eq.lower() == area.lower():
        eq = ""
    autores = []
    for a in raw.get("autores") or []:
        nome = _clean_text((a or {}).get("nome"))
        contrib = _clean_text((a or {}).get("contribuicao"))
        if nome:
            autores.append({"nome": nome, "contribuicao": contrib})
    obras = []
    for o in raw.get("obras") or []:
        titulo = _clean_text((o or {}).get("titulo")).strip("*_").strip()
        ano = _clean_text((o or {}).get("ano")).strip("()").strip()
        if titulo:
            obras.append({"titulo": titulo, "ano": ano})
    citacoes = []
    for c in raw.get("citacoes") or []:
        texto = _clean_text((c or {}).get("texto")).strip(_STRIP_QUOTES)
        autor = _clean_text((c or {}).get("autor"))
        obra_ano = _clean_text((c or {}).get("obra_ano"))
        if texto and len(texto) >= 12:
            citacoes.append({"texto": texto, "autor": autor, "obra_ano": obra_ano})
    eixo = str(meta.get("eixo") or ("conscienciologia" if area.lower().startswith("conscienciolog") else "nucleo"))
    if eixo not in AXES:
        eixo = "nucleo"
    macro = str(meta.get("macrodominio") or ("conscienciologia" if eixo == "conscienciologia" else "interdisciplinar"))
    if macro not in MACRODOMAINS:
        macro = "interdisciplinar"
    return {
        "area": area,
        "eixo": eixo,
        "macrodominio": macro,
        "equivalente": eq,
        "sintese": _clean_text(raw.get("sintese")),
        "conceitos_analogos": conceitos,
        "aproximacoes": aprox,
        "distincoes": dist,
        "autores": autores[:6],
        "obras": obras[:6],
        "citacoes": citacoes[:3],
        "pontes": _clean_text(raw.get("pontes")),
    }


def render_areas_md(areas: list[dict[str, Any]]) -> str:
    """Converte blocos interdisciplinares estruturados em Markdown limpo (compatível com Word DOCX e modo texto)."""
    blocks: list[str] = []
    for i, it in enumerate(areas[:MAX_AREAS], start=1):
        area = str(it.get("area") or "").strip()
        if not area:
            continue
        eq = str(it.get("equivalente") or "").strip()
        head = f"### {i:02d}. {area}" + (f" — *{eq}*" if eq else "")
        parts = [head]
        if it.get("conceitos_analogos"):
            parts.append(f"**Conceitos análogos:** {it['conceitos_analogos']}")
        if it.get("aproximacoes"):
            parts.append(f"**Aproximações com a Conscienciologia:** {it['aproximacoes']}")
        if it.get("distincoes"):
            parts.append(f"**Distinções paradigmáticas:** {it['distincoes']}")
        if it.get("autores"):
            lines = [
                f"- **{a['nome']}**" + (f": {a['contribuicao']}" if a.get("contribuicao") else "")
                for a in it["autores"]
            ]
            parts.append("**Principais autores:**\n" + "\n".join(lines))
        if it.get("obras"):
            obras_txt = "; ".join(
                f"*{o['titulo']}*" + (f" ({o['ano']})" if o.get("ano") else "")
                for o in it["obras"]
            )
            parts.append(f"**Principais obras:** {obras_txt}.")
        if it.get("citacoes"):
            c_lines = []
            for c in it["citacoes"]:
                src = ", ".join(x for x in (c.get("autor"), c.get("obra_ano")) if x)
                c_lines.append(f"- «{c['texto']}»" + (f" — {src}" if src else ""))
            parts.append("**Citações *ipsis litteris*:**\n" + "\n".join(c_lines))
        if it.get("pontes"):
            parts.append(f"**Pontes de pesquisa:** {it['pontes']}")
        blocks.append("\n\n".join(parts))
    return "\n\n".join(blocks)


def _check_area_citations(area: dict[str, Any], bank: CitationBank | None, stats: dict[str, Any]) -> None:
    if bank is None:
        return

    def check_val(text: str) -> str:
        cleaned, meta = _checked(text, bank)
        for cid in meta.get("citations") or []:
            if cid not in stats["cited"]:
                stats["cited"].append(cid)
        stats["removed"] += int(meta.get("citationsRemoved") or 0)
        stats["weak"] += int(meta.get("citationsWeak") or 0)
        return cleaned

    for field in ("conceitos_analogos", "aproximacoes", "distincoes", "pontes"):
        val = str(area.get(field) or "")
        if val:
            area[field] = check_val(val)
    for a in area.get("autores") or []:
        if a.get("contribuicao"):
            a["contribuicao"] = check_val(a["contribuicao"])
    for c in area.get("citacoes") or []:
        for k in ("texto", "obra_ano"):
            if c.get(k):
                c[k] = check_val(c[k])


def run(
    term: str,
    st: dict[str, Any],
    llm_trace: list[dict[str, Any]],
    *,
    canon: str = "",
    sense: str = "",
    extra: str = "",
    focus: list[str] | None = None,
    bank: CitationBank | None = None,
    no_evidence: bool = False,
    th_text: str = "",
    thematic_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Executa o fluxo em 2 etapas do card Relações Interdisciplinares (`especialidades`)."""
    label = "Relações Interdisciplinares"
    if no_evidence:
        return {"label": label, "content": "", "note": NO_EVIDENCE_NOTE, "error": None, "ms": 0}
    t0 = time.perf_counter()
    model, effort = role_model(st, "interdisciplinar")
    use_web = bool(st.get("interWebSearch", DEFAULTS["interWebSearch"]))
    cache = _cache_mode(st)
    mark = {
        k: v for k, v in (thematic_meta or {}).items()
        if k in ("thematic", "focus", "thematicWeak", "widened")
    }
    try:
        # Etapa 1: Curadoria dinâmica das áreas (usa `canon` uma vez só para preservar o contrato das bases temáticas)
        plan_user = (
            f"{MAP_SYSTEM}\n\n"
            f"Termo em estudo: {term}\n"
            + (f"Síntese de sentido no corpus: {sense}\n" if sense else "")
            + f"{extra}"
            + focus_line(focus or [])
        )
        plan_sys = canon or "Você planeja o mapeamento interdisciplinar do conceito em estudo."
        plan_effort = "medium" if effort == "high" else effort
        raw_plan = ms.llm(
            plan_sys,
            plan_user,
            model=model,
            effort=plan_effort,
            verbosity="medium",
            rag=False,
            response_schema=MAP_SCHEMA,
            trace=llm_trace,
            cache=cache,
        )
        # Remove eventual bloco redundante da Conscienciologia (todas as áreas já se comparam a ela)
        planned = [
            p for p in ((json.loads(raw_plan) or {}).get("areas") or [])
            if not _is_conscienciologia_area(p)
        ][:MAX_AREAS]

        if not planned:
            return {"label": label, "content": "", "error": None, "ms": round((time.perf_counter() - t0) * 1000), **mark}

        corpus_ctx = (th_text or "")[:12000]
        sense_brief = f"Sentido do termo «{term}» na Conscienciologia: {sense}\n" if sense else ""

        def research_one(pos: int, spec: dict[str, Any]) -> tuple[int, dict[str, Any] | None]:
            area_name = _clean_text(spec.get("area"))
            eq = _clean_text(spec.get("equivalente"))
            foco = _clean_text(spec.get("foco"))
            alvo = _clean_text(spec.get("conceitos_alvo"))
            user_msg = (
                f"Termo em estudo na Conscienciologia: {term}\n"
                + sense_brief
                + f"Área a investigar: {area_name}\n"
                + (f"Equivalente inicial sugerido: {eq}\n" if eq else "")
                + (f"Foco analítico sugerido: {foco}\n" if foco else "")
                + (f"Conceitos/correntes-alvo: {alvo}\n" if alvo else "")
                + (f"\nTrechos de referência do corpus (apenas para situar a Conscienciologia com precisão):\n{corpus_ctx[:3500]}"
                   if corpus_ctx else "")
            )
            raw = ms.llm(
                EXTERNAL_AREA_SYSTEM,
                user_msg,
                model=model,
                effort=effort,
                verbosity="medium",
                rag=False,
                tools=[{"type": "web_search"}] if use_web else None,
                response_schema=AREA_SCHEMA,
                trace=llm_trace,
                cache=cache,
            )
            parsed = json.loads(raw)
            return pos, _sanitize_area(parsed, spec)

        # Etapa 2: Aprofundamento em paralelo por área
        results: dict[int, dict[str, Any]] = {}
        errors: list[str] = []
        workers = max(1, min(len(planned), 8))
        with ms.ContextPool(max_workers=workers, thread_name_prefix="dr-inter-") as pool:
            futs = [pool.submit(research_one, idx, item) for idx, item in enumerate(planned)]
            for fut in as_completed(futs):
                try:
                    idx, area_obj = fut.result()
                    if area_obj is not None:
                        results[idx] = area_obj
                except Exception as exc:  # noqa: BLE001
                    errors.append(str(exc)[:180])
                    log.warning("Falha em uma área de Relações Interdisciplinares (%s): %s", term, exc)

        areas = [results[i] for i in sorted(results)]
        if not areas and errors:
            raise RuntimeError(errors[0])

        # Conferência final de citações [T#] sobre os campos antes de montar o Markdown
        cite_stats: dict[str, Any] = {"cited": [], "removed": 0, "weak": 0}
        for a in areas:
            _check_area_citations(a, bank, cite_stats)
        md = render_areas_md(areas)
        cites_meta: dict[str, Any] = {}
        if bank is not None:
            cites_meta = {
                "citations": cite_stats["cited"],
                **({"citationsRemoved": cite_stats["removed"]} if cite_stats["removed"] else {}),
                **({"citationsWeak": cite_stats["weak"]} if cite_stats["weak"] else {}),
            }
        return {
            "label": label,
            "content": md,
            "interAreas": areas,
            "webSearch": use_web,
            "error": None,
            "ms": round((time.perf_counter() - t0) * 1000),
            **mark,
            **cites_meta,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "label": label,
            "content": "",
            "error": str(exc)[:300],
            "ms": round((time.perf_counter() - t0) * 1000),
            **mark,
        }
