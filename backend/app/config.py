"""Configurações do DeepResearch (lidas do ambiente, com defaults locais)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
MAX_QUERY_LENGTH = 300  # limite da consulta digitada na API e na leitura da porteira

MAINSERVER_URL = os.getenv("MAINSERVER_URL", "http://127.0.0.1:8000").rstrip("/")

TEMPLATE_DOCX = Path(os.getenv("DEEPRESEARCH_TEMPLATE", BACKEND_DIR / "templates" / "caderno_template.docx"))
# Template enviado pela aba Caderno: quando existe, substitui o padrão (apagá-lo volta ao padrão)
CUSTOM_TEMPLATE = Path(os.getenv("DEEPRESEARCH_CUSTOM_TEMPLATE", BACKEND_DIR / "templates" / "custom" / "caderno_template.docx"))


# Template do MEGACONS (botão da aba Caderno): cabeçalho, Enciclopédia, Fontes Diversas, DAC e Léxico de Ortopensatas
MEGACONS_TEMPLATE = Path(os.getenv("DEEPRESEARCH_MEGACONS_TEMPLATE", BACKEND_DIR / "templates" / "megacons_template.docx"))


CUSTOM_MEGACONS_TEMPLATE = Path(os.getenv("DEEPRESEARCH_CUSTOM_MEGACONS_TEMPLATE",
                                     BACKEND_DIR / "templates" / "custom" / "megacons_template.docx"))


def active_template(kind: str = "caderno") -> Path:
    """O template em uso: o enviado na aba Caderno ou, sem ele, o padrão do projeto (`kind`: caderno ou megacons)."""
    if kind == "megacons":
        return CUSTOM_MEGACONS_TEMPLATE if CUSTOM_MEGACONS_TEMPLATE.is_file() else MEGACONS_TEMPLATE
    return CUSTOM_TEMPLATE if CUSTOM_TEMPLATE.is_file() else TEMPLATE_DOCX
# As obras do corpus pela ordem de publicação (planilha docs/Datas_Livros_Cons.xlsx): índice do MainServer →
# (ordem de publicação, ano da 1ª edição, edição que está no corpus). A aba Neologia ordena a cronologia do termo por aqui
# (a 1ª publicação da obra); a data de cada verbete da Enciclopédia fica como detalhe. O Questionário e a Minitertúlia
# não estão na planilha: valem as datas dos registros. Obra sem ano (o Zéfiro) vai para o fim.
SOURCE_EDITIONS: dict[str, tuple[int, int, str]] = {
    "proj1986": (1, 1986, "1ª ed., 1986"),
    "proj": (2, 1986, "11ª ed., 2009"),
    "700exp": (4, 1994, "3ª ed., 2013"),
    "tnp": (6, 1995, "3ª ed., 2011"),
    "ccg": (11, 1996, "1ª ed., 1996"),
    "proexis": (12, 1997, "6ª ed., 2017"),
    "200teat": (13, 1997, "1ª ed., 1997"),
    "dupla": (16, 1997, "3ª ed., 2012"),
    "temas": (17, 1997, "2ª ed., 1997"),
    "hsr": (18, 2003, "4ª ed., 2005"),
    "ec": (19, 2006, "10ª ed., 2023"), "ec_wv": (19, 2006, "10ª ed., 2023"), "ec_authors": (19, 2006, "10ª ed., 2023"),
    "hsp": (20, 2007, "3ª ed., 2007"),
    "dac": (23, 2014, "1ª ed., 2014"),
    "lo": (24, 2014, "2ª ed., 2019"),
}

REPORTS_DIR = Path(os.getenv("DEEPRESEARCH_REPORTS", ROOT_DIR / "reports"))
# os vínculos entre parágrafos (scripts/build_clusters.py)
CLUSTERS_PATH = Path(os.getenv("DEEPRESEARCH_CLUSTERS_PATH", ROOT_DIR / "data" / "paragraph_links.json"))
# o tesauro local (scripts/build_thesaurus.py) e o glossário que ele lê, nos dados do MainServer ao lado do Deep
THESAURUS_PATH = Path(os.getenv("THESAURUS_PATH", ROOT_DIR / "data" / "thesaurus.json"))
THESAURUS_GLOSSARY = Path(os.getenv("THESAURUS_GLOSSARY",
                                    ROOT_DIR.parent / "MainServer" / "data" / "glossary" / "glossario-cons.ndjson"))
# a revisão do corpus na proveniência, quando o MainServer não a informa
CORPUS_REVISION = os.getenv("DEEPRESEARCH_CORPUS_REVISION") or None
# grava o porquê de cada afirmação cortada pela conferência (evidence.py), para auditoria
DECISION_AUDIT = os.getenv("DEEPRESEARCH_DECISION_AUDIT") == "1"

# Vector store do corpus da Conscienciologia. O rótulo é resolvido pelo MainServer
# (VECTOR_STORES["CONS_LIBRARY"]); o id vai direto na busca semântica. Mantenha os dois coerentes.
VECTOR_STORE_LABEL = os.getenv("DEEPRESEARCH_VECTOR_STORE_LABEL", "CONS_LIBRARY")
VECTOR_STORE_ID = os.getenv("DEEPRESEARCH_VECTOR_STORE_ID", "vs_6a7f75cd0be48191b3f3960a518c6ff3")

MODELS = ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.1-sol"]
# Esforços que cada modelo aceita (documentação da OpenAI, 11/2026): o gpt-6.1-sol não aceita "none"
MODEL_EFFORTS = {
    "gpt-6-luna": ["none", "low", "medium", "high"],
    "gpt-6.1-terra": ["none", "low", "medium", "high"],
    "gpt-6.1-sol": ["low", "medium", "high"],
}
EFFORTS = ["none", "low", "medium", "high"]


def effort_ok(model: str, effort: str) -> bool:
    return effort in MODEL_EFFORTS.get(model, ())


def effort_for(model: str, effort: str) -> str:
    """O esforço pedido, ou o mais próximo que o modelo aceita (none → low no gpt-6.1-sol)."""
    allowed = MODEL_EFFORTS.get(model) or EFFORTS
    return effort if effort in allowed else ("low" if effort == "none" and "low" in allowed else "medium")

# Relatório: preço da OpenAI em US$ por 1 milhão de tokens (sem lote), conferido em developers.openai.com/api/docs/
# pricing em 18/11/2026: entrada, entrada lida do cache do prompt, escrita no cache (retenção de 30 min; a de 12 h custa
# o dobro) e saída. Acima de 272 mil tokens de entrada numa chamada vale o preço de contexto longo (entrada e cache 2×,
# saída 1,5×). Ferramentas: a busca na web cobra US$ 10 por mil buscas (o texto lido entra como tokens de entrada) e a
# file_search US$ 2,50 por mil. A Decisions API cobra só a entrada, aos preços do gpt-6-luna. Respostas do cache local
# (LLM_CACHE_DIR) não custam nada. USD_BRL é só uma cotação de referência para mostrar o valor em reais.
PRICES = {
    "gpt-6-luna": {"input": 0.10, "cached": 0.01, "cacheWrite": 0.125, "output": 0.50},
    "gpt-6.1-terra": {"input": 1.00, "cached": 0.05, "cacheWrite": 1.25, "output": 5.00},
    "gpt-6.1-sol": {"input": 2.00, "cached": 0.10, "cacheWrite": 2.50, "output": 10.00},
}
PRICES_CHECKED = "2026-11-18"

# Modelos fixos, fora dos Ajustes (calibrados na medição). Nome de modelo só aqui (STATUS, item 19;
# tests/test_modelos_no_config.py): o resto do app lê estes nomes, MODELS e os papéis de AI_ROLES.
DECISIONS_MODEL = "gpt-6-luna"  # o da Decisions no MainServer: a Decisions API cobra a entrada aos preços dele
SINTESE_MODEL = "gpt-6-luna"  # a síntese de cada card a partir dos itens dos blocos (arranjos.py)
BLOCOS_MODEL = "gpt-6.1-terra"  # a 2ª etapa da ficha: os blocos de cada trecho com a régua escrita (ficha.py)
BLOCOS_EFFORT = "low"
REFERENCIA_MODEL = "gpt-6.1-sol"  # o rotulador das referências de avaliação (tools/rotular_ia.py)
LONG_CONTEXT = 272_000  # tokens de entrada de uma chamada acima dos quais vale o preço de contexto longo
TOOL_PRICES = {"webSearches": 10.00 / 1000, "fileSearches": 2.50 / 1000}  # US$ por chamada da ferramenta


def usage_cost(model: str, row: dict, *, one_call: bool = False) -> float:
    """US$ de uma chamada (ou da soma delas): `inputTokens` já inclui os lidos do cache e os escritos nele
    (`cacheWrite12hTokens`: a parte escrita com retenção de 12 h). `one_call`: a linha é uma chamada só, e acima de
    LONG_CONTEXT vale o preço de contexto longo (numa soma não dá para saber)."""
    p = PRICES.get(model) or PRICES[DECISIONS_MODEL]
    inp = int(row.get("inputTokens") or 0)
    k_in, k_out = (2.0, 1.5) if one_call and inp > LONG_CONTEXT else (1.0, 1.0)
    cached, written = int(row.get("cachedTokens") or 0), int(row.get("cacheWriteTokens") or 0)
    w12 = min(written, int(row.get("cacheWrite12hTokens") or 0))
    plain = max(0, inp - cached - written)
    tokens = (k_in * (plain * p["input"] + cached * p["cached"] + (written - w12) * p["cacheWrite"]
                      + w12 * 2 * p["cacheWrite"]) + k_out * int(row.get("outputTokens") or 0) * p["output"]) / 1e6
    return tokens + sum(int(row.get(k) or 0) * v for k, v in TOOL_PRICES.items())
USD_BRL = float(os.getenv("DEEPRESEARCH_USD_BRL", "5.40"))

TABS_PADRAO = ("mapa", "caderno")  # Ajuste «Abas»: o padrão, além das essenciais (a Compreensão sai sempre, 1.6.000)

DEFAULTS = {
    "researchMode": "deep",
    "earlyCore": True,
    "adaptiveDecisions": True,
    "lexicalPerSource": 10,
    "semanticMinScore": 0.40,
    "semanticGlossaryContext": True,
    "model": "gpt-6-luna",
    "effort": "low",
    "dossieEffort": "medium",  # esforço dos cards de raciocínio (dossiê, relação, tabelas, foco)
    # modelo dos cards de raciocínio: Relação, Tabelas e Foco (a Desambiguação usa o das seções desde a 1.4.215) ("" = o modelo principal); o terra é o
    # indicado pela OpenAI para escrita a partir do material dado, pela metade do preço do sol (02/11)
    "reasoningModel": "gpt-6.1-terra",
    # Relações Interdisciplinares (curadoria + pesquisa paralela por área, com busca na web): a parte mais cara e
    # demorada da pesquisa; desligadas no padrão desde a 1.6.000 (ADR 0005), até 6 áreas e esforço médio
    "interdisciplinar": False,
    "interModel": "gpt-6.1-terra",
    "interEffort": "medium",
    "interWebSearch": True,  # busca na internet via Responses API (web_search) nas áreas externas
    "interDirectFetch": False,  # desliga sockets externos diretos por padrão (respeita fronteira com MainServer)
    "searchType": "hybrid",  # lexical | semantic | hybrid (1.4.219: híbrida por padrão, para a Busca semântica)
    "lexicalMatch": "auto",  # auto (como digitado) | all (todas as palavras) | any (qualquer uma) | phrase (frase exata)
    "lexicalStem": False,  # léxica: palavras do termo viram prefixos (projeç*)
    "ordering": "explain",  # explain (nota da IA sobre o top BM25) | bm25 | source_order
    "graphPrefetch": True,  # legado (fora dos Ajustes desde a 1.5.051): a aba Grafos decide
    "tabs": list(TABS_PADRAO),  # abas produzidas além das essenciais (cards.ABAS_ESCOLHA, cards.tab_on)
    "thesaurusRelated": 80,  # Thesaurus: quantos "termos que andam com" o conceito são calculados e entregues
    # porteira: grafia (só a correção) | variantes (grafia, sinônimos do corpus, glossário) | auto (tudo isso e a
    # lista completa de termos, em que o usuário escolhe o termo-cabeça e o conjunto de busca)
    "porteiraMode": "variantes",
    "corpusExpandView": "unified",  # Busca Corpus: unified (tudo na Busca léxica) | separated (aba Léxica expandida)
    "familyMax": 12,  # formas da Família Léxica (Porteira) que o funil do backend lê como apoio (<= ResearchRequest.familyForms)
    "glossaryMode": "canonical",  # off | canonical (só entradas canônicas, conferidas no corpus) | full (como antes)
    "comparisonTables": False,  # consulta com vários conceitos: tabelas comparativas na aba Relação (1 chamada extra à LLM)
    # Base canônica (funnel.py): a IA avalia os candidatos e os melhores formam a base que todos os cards leem
    # parágrafos avaliados por obra pela Decisions API (nota + aspecto): todos, se a obra tem até tantos; senão, os
    # primeiros por BM25 e, mais fundo, os que definem o termo (até 5.000; a busca pagina). Calibrado em 11/11:
    # 1.000/obra, 6.000 no total e 400 na canônica (2× GERAL_MAX=200) preservam diversidade e definidores profundos
    # sem explodir o volume da Decisions API em termos amplos.
    "aiPool": 1000,
    "aiTotal": 6000,  # teto da base de entrada somadas as obras (cada obra fica com até aiPool)
    "aiCanon": 400,  # trechos da base canônica (de cada conceito, se forem vários); o verbete entra fixo como T1.
    "aiCanonCut": 2,  # corte da nota contínua (0–10) para entrar na base (tolera limítrofes; filtros finos agem depois)
    # aiRelation e aiRelationDef (1.4.204, ADR 0002, decisão 6): viraram o máximo do card da Relação (cards.py)
    # o que a pesquisa estuda (1.4.123): «campo» = a ideia (o campo semântico do termo: o Thesaurus inteiro, os
    # sinônimos de mesmo sentido sugeridos pela IA e a busca semântica do termo) | «literal» = só o termo e as
    # variantes dele | «ask» = a porteira pergunta, com a ideia em destaque
    "termScope": "ask",
    "compItems": 12,  # teto de itens por lista do dossiê e por bloco das analogias (aba Compreensão)
    "cardsBlocos": ["nenhum"],  # produção dos blocos de compreensão desligada por padrão (["nenhum"] = off; [] = todos)
    # a conferência dos blocos (sustentação, repetição, fronteira, portão) segue os blocos: roda sempre que eles são
    # produzidos; não é Ajuste e `research_settings` ignora o valor do pedido (False só em testes que montam o `st`)
    "blocosConferencia": True,
    "llmCache": True,  # reaproveita respostas já pagas do LLM (mesma pergunta, modelo e esforço); desligado = pede de novo
    "showcaseTotal": 12,  # verbetes e pensatas sugeridos (abas Verbetes / Pensatas)
    "showcaseMode": "canon",  # canon (Base canônica) | independent (busca vetorial semântica própria)
    "showcaseCut": 5,  # nota mínima da IA (0–10) na Base canônica para entrar nas vitrines (5 = 0.50)
    "sources": ["ec_wv", "lo", "dac"],  # Enciclopédia WV, Léxico de Ortopensatas e Dicionário de Argumentos
}


def research_settings(settings: dict) -> dict:
    """Resolve os ajustes efetivos, inclusive para chamadas diretas à API."""
    st = {**DEFAULTS, **{k: v for k, v in settings.items() if v not in (None, "")}}
    st["blocosConferencia"] = True  # segue os blocos (DECISOES, regra 15): o pedido não a desliga
    if st["researchMode"] == "corpus":
        st.update(
            queryPlan=None,
            earlyCore=False, cardsBlocos=["nenhum"], blocosConferencia=False,
            interdisciplinar=False, interWebSearch=False, comparisonTables=False,
            graphPrefetch=False, showcaseMode="independent",
            ordering=settings.get("ordering") or "bm25",
            tabs=["caderno", *(t for t in settings.get("tabs") or [] if t in ("verbetes", "pensatas"))],
        )
    return st

# 1.6.006: três níveis de modelo nos Ajustes (Modelos e esforços), cada um com o modelo e o esforço dele; a tela
# (lib/settings.ts, AI_ROLES) tem o mesmo mapa
AI_ROLES: dict[str, tuple[str, str]] = {
    "rapido": ("model", "effort"),  # cards, blocos, porteira, ponte, sinônimos, grafo
    "raciocinio": ("reasoningModel", "dossieEffort"),  # Foco, Relação, Tabelas, Orquestrador, 2ª conferência
    "web": ("interModel", "interEffort"),  # Relações Interdisciplinares (com busca na web)
}
# cada papel de IA: o nível dele e, quando precisa de outro que o do nível, o esforço próprio (o custo de antes)
PAPEIS: dict[str, tuple[str, str | None]] = {
    "secoes": ("rapido", None),
    "leitura": ("rapido", None),  # porteira: a leitura da consulta (interpret.py)
    "leitura_pergunta": ("raciocinio", "low"),  # pedidos compostos, com subperguntas e condições
    "conferencia": ("rapido", None),  # porteira: o termo ausente das obras, a IA com busca nos arquivos
    "corretor": ("rapido", "none"),  # porteira: a grafia e os sinônimos do corpus (speller.py)
    "ponte": ("rapido", None),  # a ponte da Terminologia para neologismo e sigla (bridge.py)
    "raro": ("rapido", None),  # os sinônimos do conceito raro (rare.py)
    "grafo": ("rapido", None),  # temas e descrições (graph.py)
    "raciocinio": ("raciocinio", None),
    "orquestrador": ("raciocinio", "low"),  # o diretor (orchestrator.py)
    "conferencia2": ("raciocinio", "low"),  # a 2ª tentativa da conferência, se a 1ª não achou nada
    "interdisciplinar": ("web", None),
}


def role_model(st: dict, role: str) -> tuple[str, str]:
    """(modelo, esforço) de um papel de IA: o do nível dele nos Ajustes (ou o padrão) e o esforço próprio do papel,
    se tem um, acertado ao que o modelo aceita."""
    nivel, fixo = PAPEIS[role]
    mk, ek = AI_ROLES[nivel]
    if nivel == "raciocinio" and st.get(mk) == "":  # «o mesmo» das versões antigas: o modelo das seções
        model = st.get("model") or DEFAULTS["model"]
    else:
        model = st.get(mk) or DEFAULTS[mk]
    return model, effort_for(model, fixo or st.get(ek) or DEFAULTS[ek])


MODELOS_TS = "frontend/src/lib/modelos.gerado.ts"


def modelos_ts() -> str:
    """Os nomes de modelo que a tela usa (lib/modelos.gerado.ts): tools/exportar_registro.py grava, e um teste confere
    que o arquivo está em dia. Assim nenhum nome de modelo fica escrito fora deste módulo."""
    linhas = ["// Gerado por backend/tools/exportar_registro.py a partir de backend/app/config.py: não edite à mão.", "",
              "/** Os modelos que os Ajustes oferecem (config.MODELS). */",
              f"export const MODELOS = [{', '.join(f'{m!r}' for m in MODELS)}] as const;".replace("'", '"'), ""]
    for nivel, (mk, _) in AI_ROLES.items():
        linhas += [f"/** O modelo padrão do nível «{nivel}» (config.DEFAULTS[{mk!r}]). */".replace("'", '"'),
                   f'export const MODELO_{nivel.upper()} = "{DEFAULTS[mk]}";']
    linhas += ["/** O modelo da Decisions no MainServer: a Decisions API cobra a entrada aos preços dele. */",
               f'export const MODELO_DECISIONS = "{DECISIONS_MODEL}";', ""]
    return "\n".join(linhas)


LLM_TIMEOUT = 180

# Limites globais (todas as pesquisas somadas) e cache das respostas do LLM
MAX_CONCURRENT_JOBS = int(os.getenv("DEEPRESEARCH_MAX_JOBS", "2"))  # as demais esperam "na fila"
LLM_MAX_CONCURRENT = int(os.getenv("DEEPRESEARCH_LLM_CONCURRENCY", "16"))
DECISIONS_MAX_CONCURRENT = int(os.getenv("DEEPRESEARCH_DECISIONS_CONCURRENCY", "12"))
LLM_CACHE_DIR = Path(os.getenv("DEEPRESEARCH_LLM_CACHE", ROOT_DIR / ".cache" / "llm"))
LLM_CACHE_TTL_DAYS = int(os.getenv("DEEPRESEARCH_LLM_CACHE_DAYS", "60"))
HTTP_TIMEOUT = 120

# Modo BOT (docs/DECISOES.md, 0006): plugável e desligável sem afetar Busca Corpus nem Deep Research.
# Desligado no padrão até a ADR do BOT ser escrita (auditoria de 06/12/2026); DEEPRESEARCH_BOT_ENABLED=1 liga.
BOT_ENABLED = os.getenv("DEEPRESEARCH_BOT_ENABLED", "0").strip().lower() not in ("0", "false", "no", "off")
# Catálogo Global TEC (ADR 0007): produto à parte, opcional; desligado no padrão. DEEPRESEARCH_TEC_ENABLED=1 liga
# (as rotas /api/tec, o ícone no rodapé do painel lateral e a ingestão de cada pesquisa concluída).
TEC_ENABLED = os.getenv("DEEPRESEARCH_TEC_ENABLED", "0").strip().lower() not in ("0", "false", "no", "off")
BOT_CHATS_DIR = Path(os.getenv("DEEPRESEARCH_BOT_CHATS", ROOT_DIR / "data" / "chats"))
BOT_ONTOLOGY_DB = Path(os.getenv("DEEPRESEARCH_BOT_ONTOLOGY", ROOT_DIR / "data" / "ontology-v2.sqlite3"))
TEC_CATALOG_DB = Path(os.getenv("DEEPRESEARCH_TEC_CATALOG", ROOT_DIR / "data" / "tec_catalog.sqlite3"))
INVENTORY_MAX_SECONDS = float(os.getenv("DEEPRESEARCH_INVENTORY_MAX_SECONDS", "900"))
INVENTORY_MAX_USD = float(os.getenv("DEEPRESEARCH_INVENTORY_MAX_USD", "0.25"))
BOT_BENCHMARK_LOG = Path(os.getenv("DEEPRESEARCH_BOT_BENCHMARK_LOG", ROOT_DIR / "data" / "bot_benchmark_log.jsonl"))
