"""Tudo o que depende do domínio (Conscienciologia, português) fica aqui."""
from __future__ import annotations

# o endereço do MainServer e o arquivo do tesauro vêm do config do app (as variáveis de ambiente só se leem lá)
from ..config import MAINSERVER_URL as MAINSERVER_URL, THESAURUS_PATH as THESAURUS_PATH

# Pares que não valem como sinônimo, revisados à mão («termo = forma», um por linha).
RELACOES_PATH = THESAURUS_PATH.with_name("thesaurus_relacoes.json")  # os vereditos da IA sobre cada par
DONO_PATH = THESAURUS_PATH.with_name("thesaurus_decisoes_dono.txt")  # as decisões da pessoa, que prevalecem

# Fontes cujos títulos de entrada viram termos-cabeça.
TITLE_SOURCES = ("ecwv", "lo-tab", "dac")
# Fontes com seção "Sinonímia" confiável (nas demais os grupos numerados são sinônimos de palavras soltas).
SYNONYM_SOURCES = ("projeciologia", "proj1986", "tnp", "prox", "dupla", "dac", "book-700-exp", "tea", "tc")
# Origens "fracas": incluem palavras do dia a dia, não são jargão do campo. O tesauro guarda termos, não posições:
# um arquivo construído antes do catálogo oficial ainda traz a origem "lo", que vale como "lo-tab".
WEAK_ORIGINS = ("lo-tab", "lo-intro", "lo")

MIN_TERM_CHARS = 3
MAX_TERM_WORDS = 5
MIN_STEM = 5
MIN_PREFIXED_WHOLE_HEAD = 4
MAX_COMPOUNDS_PER_TERM = 30
MAX_SYNONYM_ITEMS = 40
MAX_RELATED = 40  # expressões relacionadas (não sinônimas) guardadas por termo

# Sigla -> expansão (normalizadas). Entram sempre, mesmo com poucas ocorrências.
ACRONYM_SEEDS = {
    "ev": "estado vibracional",
    "tenepes": "tarefa energetica pessoal",
    "proexis": "programacao existencial",
}
ACRONYM_MIN_COUNT = 2
ACRONYM_MIN_COUNT_SHORT = 5   # siglas com até 2 letras
ACRONYM_MAX_CONTENT_WORDS = 6

KNOWN_SUFFIXES = (
    "s es is a as o os ista istas ismo ismos istico istica isticos isticas ologia ologias ologo ologa "
    "ologos ologas ologico ologica ologicos ologicas ico ica icos icas idade idades ario aria arios arias "
    "al ais avel aveis ivo iva ivos ivas ia ias ncia ncias mente ar izar izacao izacoes"
).split()

PREFIXES = (
    "auto hetero para mega mini maxi neo anti macro micro multi pre pos super ultra hiper extra intra "
    "inter contra proto cosmo holo pseudo semi trans omni poli mono re "
    "retro pro des sub sobre infra bio psico socio tele onto orto pato crono cronos grafo magno quadri "
    "ante morfo gino andro"
).split()

ALIAS_REJECT_PREFIXES = ("da ", "do ", "de ", "das ", "dos ")
SYNONYM_REJECT_PREFIXES = ("eis ", "na ordem ", "expressoes ")

STOPWORDS = frozenset((
    "a o as os um uma uns umas de da do das dos em na no nas nos por para pelo pela pelos pelas com sem sob "
    "sobre entre ate ao aos e ou mas que se como quando onde qual quais cujo cuja este esta estes estas "
    "esse essa esses essas aquele aquela isto isso aquilo ser sao foi era eh ha ja nao mais menos muito "
    "tambem so apenas seu sua seus suas meu minha nosso nossa lhe lhes me te vos ele ela eles elas "
    "outro outra outros outras mesmo mesma cada todo toda todos todas tal tais num numa nuns numas"
).split())

# Prioridade de exibição das formas.
KIND_ORDER = ("expansion", "alias", "variant", "synonym", "prefixed", "compound")

# Camadas da expansão da consulta: nome -> (peso, ligada por padrão).
LAYERS = {
    "exact": (1.0, True),
    "expansion": (0.9, True),
    "alias": (0.8, True),
    "variant": (0.9, True),
    "prefixed": (0.7, True),
    "synonym": (0.6, True),
    "related": (0.4, False),
    "compound": (0.5, False),
}
MAX_FORMS_PER_LAYER = 25
MAX_CONCEPTS = 4
QUESTION_WORDS = frozenset(
    "o que qual quais quem quando onde como porque por quanto quantos quantas existe existem e".split()
) - {"o", "e"}

# Mapa de relações
REL_MAX_PARAGRAPHS = 4000
REL_MIN_CO = 3
REL_MIN_DOCS = 10
REL_MIN_LIFT = 2.0
REL_MIN_CHARS = 4
REL_EXCLUDE = frozenset(
    "definologia sinonimologia fatologia parafatologia exemplologia etimologia bibliografia especialidade "
    "enciclopedia conscienciologia conscin consciex conscins consciexes consciencia pensene pensenes "
    "autor obra tema area exemplo vide ver consciencies coisa vida poder tempo forma homem mulher ano".split()
)
