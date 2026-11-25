"""Relações Interdisciplinares (card `especialidades`): mapeamento dinâmico por afinidade + pesquisa paralela por área.

Em duas etapas:
1. Curadoria das áreas: com base no termo, na acepção confirmada, no sentido e na base temática da Conscienciologia,
   seleciona dinamicamente até 6 áreas externas distribuídas por quatro eixos de afinidade (disciplinas-núcleo,
   filosofia/tradições sapienciais, ciências correlatas e fronteiras), sem repetir a Conscienciologia como card à parte.
2. Aprofundamento em lotes por ordem de pertinência, ampliado quando o lote anterior confirma conteúdo publicável:
   cada área externa investiga conceitos análogos, aproximações e distinções em face da Conscienciologia, principais
   autores, obras (título e ano) e citações ipsis litteris verificadas.
"""
from __future__ import annotations

import http.client
import ipaddress
import json
import logging
import re
import socket
import ssl
import time
from concurrent.futures import as_completed
from typing import Any
from urllib.parse import quote, urlsplit

from lxml import html

from . import evidence, mainserver as ms
from .citations import CITE_RE, CitationBank, ids_in, normalize_cite_punctuation, prompt_ids, verify
from .config import DEFAULTS, role_model
from .prompts_common import _TEXT, _items, focus_line
from .steps import NO_EVIDENCE_NOTE, _cache_mode

log = logging.getLogger("deepresearch.interdisciplinar")

MAX_AREAS = 6
AREA_BATCH_SIZE = 2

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


def _source_link(url: str | None) -> str:
    if not url or not re.fullmatch(r"https://[^\s<>]+", url):
        return ""
    return f"[Fonte externa](<{quote(url, safe=':/?&=%#;+,@!$*[]-_.~')}>)"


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
- Ordene até 6 áreas EXTERNAS por pertinência e pela chance de obter fonte primária ou acadêmica verificável. Use menos quando houver poucas candidatas fortes.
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

AREA_FIELDS = ("conceitos_analogos", "convergencias", "divergencias", "pontes")
AREA_CLAIMS = _items({
    "campo": {"type": "string", "enum": list(AREA_FIELDS)},
    "texto": _TEXT,
    "fonte": _TEXT,
    "excerto_fonte": _TEXT,
    "fontes_corpus": {"type": "array", "items": _TEXT},
})

AREA_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "afirmacoes",
        "autores",
        "obras",
        "citacoes",
    ],
    "properties": {
        "afirmacoes": AREA_CLAIMS,
        "autores": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["nome", "fonte"],
                "properties": {
                    "nome": {"type": "string"},
                    "fonte": {"type": "string"},
                },
            },
        },
        "obras": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["titulo", "ano", "fonte"],
                "properties": {
                    "titulo": {"type": "string"},
                    "ano": {"type": "string"},
                    "fonte": {"type": "string"},
                },
            },
        },
        "citacoes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["texto", "autor", "obra_ano", "fonte", "localizador"],
                "properties": {
                    "texto": {"type": "string"},
                    "autor": {"type": "string"},
                    "obra_ano": {"type": "string"},
                    "fonte": {"type": "string"},
                    "localizador": {"type": "string"},
                },
            },
        },
    },
}

def _is_conscienciologia_area(spec: dict[str, Any]) -> bool:
    area = _clean_text(spec.get("area")).lower()
    return spec.get("eixo") == "conscienciologia" or area.startswith("conscienciolog")

EXTERNAL_AREA_SYSTEM = """Você é pesquisador interdisciplinar sênior comparando uma área específica do conhecimento ao conceito estudado na Conscienciologia.

TAREFA
Procure primeiro evidência acadêmica sobre a área designada. Só então proponha até seis afirmações curtas e independentes, cada uma com sua própria fonte. Retorne listas vazias se faltar evidência recuperada.

USO DE BUSCA WEB E REGRA RÍGIDA ANTI-ALUCINAÇÃO
- Quando a busca web estiver ativa, consulte fontes acadêmicas e bibliográficas confiáveis para conferir: (1) nomes exatos e anos de publicação das obras; (2) formulações exatas dos autores; (3) trechos literais IPSIS LITTERIS publicados pelos autores da área.
- Registre a URL HTTPS recuperada nesta chamada no campo "fonte" de cada autor, obra ou citação. Reserve URLs a esse campo.
- Citações literais exigem autor, obra, trecho exato e localizador (página, seção ou parágrafo) conferidos na fonte recuperada. Se algum desses elementos faltar, omita a citação.
- Sem comprovação suficiente, deixe vazias as listas pertinentes. Evite preencher com conhecimento de memória.
- NÃO invente citações `[T#]` do corpus da Conscienciologia; ao mencionar a Conscienciologia nas aproximações e distinções, apoie-se no resumo da base fornecido no pedido.

INSTRUÇÕES POR CAMPO (JSON)
- "afirmacoes": cada unidade tem um "campo", um "texto" factual com sujeito explícito, a URL recuperada em "fonte" e o trecho textual exato que sustenta a afirmação em "excerto_fonte". O trecho será conferido no documento.
- "campo": conceitos_analogos para conteúdo da área externa diretamente pertinente ao recorte, convergencias ou divergencias para contrastes demonstráveis, pontes para implicações diretamente sustentadas. Toda comparação deve nomear os dois lados e dizer em que convergem ou divergem numa unidade que se sustente por si. Forneça em "fontes_corpus" os IDs T# que sustentam a parte conscienciológica de toda comparação. Use lista vazia para afirmações que descrevam exclusivamente a área externa.
- "autores": autores verificados (até 5), com nome e fonte. Inclua eventual contribuição entre as afirmações sustentadas.
- "obras": obras verificadas (até 5), com título, ano quando confirmado e fonte.
- "citacoes": até 2 citações para exibição, com texto sem aspas externas, autor, obra_ano, fonte e localizador."""


def _read_public_source(url: str) -> str:
    """Lê texto de uma fonte HTTPS da busca, sem redirecionar nem acessar endereços privados."""
    try:
        uri = urlsplit(url)
        if uri.scheme != "https" or not uri.hostname or uri.username or uri.password or uri.port not in (None, 443):
            return ""
        hostname = uri.hostname.encode("idna").decode("ascii")
        addresses = [row[4][0] for row in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)]
        if not addresses or not all(ipaddress.ip_address(ip).is_global and not ipaddress.ip_address(ip).is_multicast
                                    for ip in addresses):
            return ""
        # Use o IP já conferido para a conexão, preservando o hostname para SNI e validação do certificado.
        with socket.create_connection((addresses[0], 443), timeout=4) as tcp:
            with ssl.create_default_context().wrap_socket(tcp, server_hostname=hostname) as tls:
                connection = http.client.HTTPConnection(hostname)
                connection.sock = tls
                target = uri.path or "/"
                if not target.startswith("/") or target.startswith("//"):
                    return ""
                if uri.query:
                    target += "?" + uri.query
                connection.request("GET", target, headers={"Accept": "text/html, text/plain", "Accept-Encoding": "identity"})
                response = connection.getresponse()
                kind = response.headers.get_content_type()
                if response.status != 200 or kind not in ("text/html", "text/plain"):
                    return ""
                deadline = time.monotonic() + 6
                body = bytearray()
                while len(body) < 512_000 and time.monotonic() < deadline:
                    chunk = response.read1(min(65_536, 512_000 - len(body)))
                    if not chunk:
                        break
                    body.extend(chunk)
        if kind == "text/plain":
            return body.decode(response.headers.get_content_charset() or "utf-8", errors="replace")
        page = html.fromstring(bytes(body))
        for node in page.xpath("//script|//style|//template|//noscript|//*[@hidden]"):
            node.drop_tree()
        return " ".join(page.itertext())
    except (ValueError, LookupError, OSError, http.client.HTTPException, html.etree.LxmlError):
        return ""


def _complete_documents(raw: dict[str, Any], documents: dict[str, list[str]]) -> None:
    candidates = {}
    for field in ("afirmacoes", "citacoes", "obras", "autores"):
        for item in raw.get(field) or []:
            url = str(item.get("fonte") or "").strip()
            if url in documents and not documents[url]:
                candidates[url] = None
    for url in list(candidates)[:3]:
        if text := _read_public_source(url):
            documents[url] = [text]


def _ground_area(raw: dict[str, Any], documents: dict[str, list[str]],
                 corpus: dict[str, str], *, topic: str = "") -> tuple[dict[str, Any], dict[str, int]]:
    """Uma fonte recuperada e um trecho literal são pré-requisitos para julgar cada afirmação."""
    material = dict(corpus)
    next_id = max((int(cid[1:]) for cid in corpus), default=0) + 1
    sources: dict[str, str] = {}
    pending = []
    inputs = []
    claims = (raw.get("afirmacoes") or [])[:6]
    for row in claims:
        field = row.get("campo")
        url = str(row.get("fonte") or "").strip()
        excerpt = " ".join(str(row.get("excerto_fonte") or "").split()).strip(_STRIP_QUOTES)
        text = CITE_RE.sub("", _clean_text(row.get("texto"))).strip()
        refs = list(dict.fromkeys(cid for cid in (row.get("fontes_corpus") or []) if cid in corpus))
        if (field not in AREA_FIELDS or not text or len(excerpt) < 12 or not re.fullmatch(r"https://[^\s<>]+", url)
                or not any(excerpt in " ".join(source.split()) for source in documents.get(url, []))
                or (field != "conceitos_analogos" and not refs)):
            continue
        cid = f"T{next_id}"
        next_id += 1
        material[cid] = excerpt
        sources[cid] = url
        refs = [cid, *refs]
        inputs.append((f"{text} [{', '.join(refs)}]", refs))
        pending.append(field)
    rendered: dict[str, list[str]] = {field: [] for field in AREA_FIELDS}
    summary = ""
    accepted = 0
    checks = evidence.check_texts(inputs, material, joint=True, whole=True, stage="interdisciplinar.sustentacao",
                                  prompts=[(f"No recorte «{topic}», " if topic else "") + (
                                               "que conteúdo verificável a área oferece diretamente sobre o tema?"
                                               if field == "conceitos_analogos" else "qual semelhança, diferença ou implicação concreta o texto estabelece "
                                                "entre a área externa e a Conscienciologia? Exija que ambos os lados "
                                                "e a ligação apareçam na unidade.") for field in pending])
    for field, checked in zip(pending, checks):
        if not checked["text"]:
            continue
        accepted += 1
        body, refs, _ = verify(checked["text"], set(corpus))
        body = normalize_cite_punctuation(body)
        urls = [sources[cid] for cid in checked["citations"] if cid in sources]
        links = " ".join(_source_link(url) for url in dict.fromkeys(urls))
        rendered[field].append(f"{body} {links}".strip())
        summary = summary or CITE_RE.sub("", body).strip()
    verified = {field: " ".join(value) for field, value in rendered.items()}
    verified.update({"sintese": summary, "obras": raw.get("obras"), "citacoes": raw.get("citacoes"),
                     "autores": [{"nome": a.get("nome"), "fonte": a.get("fonte")} for a in raw.get("autores") or []]})
    return verified, {"candidatas": len(claims), "comFonte": len(pending), "confirmadas": accepted,
                      "verificacoesInconclusivas": sum(bool(set(row["claims"]) & evidence.UNCONFIRMED) for row in checks)}


def _sanitize_area(raw: dict[str, Any], meta: dict[str, Any],
                   documents: dict[str, list[str]] | None = None) -> dict[str, Any] | None:
    documents = documents or {}

    def source(value: dict[str, Any]) -> tuple[str, list[str]]:
        url = str(value.get("fonte") or "").strip()
        snippets = (documents.get(url) or []) if re.fullmatch(r"https://[^\s<>]+", url) else []
        return url, [" ".join(s.split()) for s in snippets]

    area = _clean_text(raw.get("area") or meta.get("area")).rstrip(":")
    conceitos = str(raw.get("conceitos_analogos") or "").strip()
    aprox = str(raw.get("convergencias") or "").strip()
    dist = str(raw.get("divergencias") or "").strip()
    if not area or not (conceitos or aprox or dist):
        return None
    eq = _clean_text(raw.get("equivalente")).strip("()").strip()
    if eq.lower() == area.lower():
        eq = ""
    autores = []
    for a in raw.get("autores") or []:
        nome = _clean_text((a or {}).get("nome"))
        contrib = _clean_text((a or {}).get("contribuicao"))
        url, snippets = source(a)
        if nome and any(nome.casefold() in snippet.casefold() for snippet in snippets):
            autores.append({"nome": nome, "contribuicao": contrib, "fonte": url})
    obras = []
    for o in raw.get("obras") or []:
        titulo = _clean_text((o or {}).get("titulo")).strip("*_").strip()
        ano = _clean_text((o or {}).get("ano")).strip("()").strip()
        url, snippets = source(o)
        if titulo and any(titulo.casefold() in snippet.casefold() for snippet in snippets):
            ano = ano if any(re.search(rf"(?<!\d){re.escape(ano)}(?!\d)", s) for s in snippets) else ""
            obras.append({"titulo": titulo, "ano": ano, "fonte": url})
    citacoes = []
    for c in raw.get("citacoes") or []:
        texto = " ".join(str(c.get("texto") or "").split()).strip(_STRIP_QUOTES)
        autor = _clean_text(c.get("autor"))
        obra_ano = _clean_text(c.get("obra_ano"))
        localizador = _clean_text(c.get("localizador"))
        url, snippets = source(c)
        if (len(texto) >= 12 and autor and obra_ano and localizador
                and any(texto in s for s in snippets)
                and all(any(value.casefold() in s.casefold() for s in snippets)
                        for value in (autor, obra_ano, localizador))):
            citacoes.append({"texto": texto, "autor": autor, "obra_ano": obra_ano,
                             "fonte": url, "localizador": localizador})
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
        "pontes": str(raw.get("pontes") or "").strip(),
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
                " ".join(filter(None, (f"- **{a['nome']}**" + (f": {a['contribuicao']}" if a.get("contribuicao") else ""),
                                       _source_link(a.get("fonte")))))
                for a in it["autores"]
            ]
            parts.append("**Principais autores:**\n" + "\n".join(lines))
        if it.get("obras"):
            obras_txt = "; ".join(
                " ".join(filter(None, (f"*{o['titulo']}*" + (f" ({o['ano']})" if o.get("ano") else ""),
                                       _source_link(o.get("fonte")))))
                for o in it["obras"]
            )
            parts.append(f"**Principais obras:** {obras_txt}.")
        if it.get("citacoes"):
            c_lines = []
            for c in it["citacoes"]:
                src = ", ".join(x for x in (c.get("autor"), c.get("obra_ano"), c.get("localizador")) if x)
                link = _source_link(c.get("fonte"))
                if link:
                    src = " — ".join(filter(None, (src, link)))
                c_lines.append(f"- «{c['texto']}»" + (f" — {src}" if src else ""))
            parts.append("**Citações *ipsis litteris*:**\n" + "\n".join(c_lines))
        if it.get("pontes"):
            parts.append(f"**Pontes de pesquisa:** {it['pontes']}")
        blocks.append("\n\n".join(parts))
    return "\n\n".join(blocks)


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
    if not use_web:
        return {"label": label, "content": "", "note": "A busca externa está desativada nos Ajustes.",
                "interAreas": [], "webSearch": False, "error": None, "ms": 0}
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

        corpus_ctx = (th_text or "")[:3500]
        corpus = {item["id"]: item["text"] for item in bank.export(prompt_ids(corpus_ctx)) if item.get("text")} if bank else {}
        sense_brief = f"Sentido do termo «{term}» na Conscienciologia: {sense}\n" if sense else ""

        def research_one(pos: int, spec: dict[str, Any]) -> tuple[int, dict[str, Any] | None, dict[str, int]]:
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
                + (f"\nTrechos de referência do corpus (apenas para situar a Conscienciologia com precisão):\n{corpus_ctx}"
                   if corpus_ctx else "")
            )
            documents: dict[str, list[str]] = {}
            raw = ms.llm(
                EXTERNAL_AREA_SYSTEM,
                user_msg,
                model=model,
                effort=effort,
                verbosity="medium",
                rag=False,
                tools=[{"type": "web_search"}],
                web_documents=documents,
                response_schema=AREA_SCHEMA,
                trace=llm_trace,
                cache=cache,
            )
            parsed = json.loads(raw)
            if st.get("interDirectFetch", False):
                _complete_documents(parsed, documents)
            verified, stats = _ground_area(parsed, documents, corpus, topic=" — ".join(filter(None, (term, foco))))
            return pos, _sanitize_area(verified, spec, documents), stats

        # Etapa 2: Aprofundamento em paralelo nas áreas mais promissoras, ampliado conforme o rendimento.
        results: dict[int, dict[str, Any]] = {}
        errors: list[str] = []
        verification = {"candidatas": 0, "comFonte": 0, "confirmadas": 0, "verificacoesInconclusivas": 0}
        searched = 0
        workers = min(len(planned), AREA_BATCH_SIZE)
        with ms.ContextPool(max_workers=workers, thread_name_prefix="dr-inter-") as pool:
            for offset in range(0, len(planned), AREA_BATCH_SIZE):
                ms.check_cancelled()
                batch = planned[offset:offset + AREA_BATCH_SIZE]
                futs = [pool.submit(research_one, idx, item) for idx, item in enumerate(batch, offset)]
                searched += len(futs)
                prior = len(results)
                for fut in as_completed(futs):
                    try:
                        idx, area_obj, stats = fut.result()
                        for key, n in stats.items():
                            verification[key] += n
                        if area_obj is not None:
                            results[idx] = area_obj
                    except Exception as exc:  # noqa: BLE001
                        ms.check_cancelled()
                        errors.append(str(exc)[:180])
                        log.warning("Falha em uma área de Relações Interdisciplinares (%s): %s", term, exc)
                if len(results) == prior:
                    break

        areas = [results[i] for i in sorted(results)]
        if not areas and errors:
            raise RuntimeError(errors[0])

        md = render_areas_md(areas)
        cited = ids_in([area[field] for area in areas for field in ("conceitos_analogos", "aproximacoes", "distincoes", "pontes")])
        if bank:
            bank.check(md)
        return {
            "label": label,
            "content": md,
            "interAreas": areas,
            "webSearch": use_web,
            "error": None,
            "ms": round((time.perf_counter() - t0) * 1000),
            **mark,
            "citations": sorted(cited),
            "verificacao": {**verification, "areasPesquisadas": searched, "areasConfirmadas": len(areas),
                            **({"areasPlanejadas": len(planned)} if searched < len(planned) else {})},
            **({"note": ("As fontes externas ainda não puderam ser verificadas." if verification["verificacoesInconclusivas"] or errors
                         else "A busca externa não encontrou fontes suficientes para publicar comparações.")} if not areas else {}),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "label": label,
            "content": "",
            "error": str(exc)[:300],
            "ms": round((time.perf_counter() - t0) * 1000),
            **mark,
        }
