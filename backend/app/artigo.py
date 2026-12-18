"""Compilação integral, planejamento, redação em lotes e conferência de artigo conscienciológico.

Opera exclusivamente sobre o resultado já salvo de uma pesquisa concluída (`Base canônica` e artefatos derivados),
sem realizar novas leituras no corpus (ADR 0001). Pipeline em 4 etapas:
1. Compilação integral dos artefatos do Deep Research: aproveita `Definologia`, `Sentido`, `Sínteses`, todos os `Blocos`
   aprovados agrupados por Card-Receita e `Dimensões` transversais, `Taxonomia` (`grupos`, `subgrupos`, `itemNotes` e
   `singulares`), `Foco da pesquisa`, `Orquestração`, `Neologia` (etimologia, locuções, derivados), `Sinonimologia`,
   `Inventário de técnicas`, `Termos Associados` e `Relação` + `Tabelas comparativas` (ou estratifica a `Base canônica`
   por aspecto e obra quando os blocos vieram desligados).
2. Plano editorial estruturado: escolha de especialidade real atestada, faixas de abertura (`Etimologia`,
   `Sinonimologia`, `Antonimologia`), progressão de seções temáticas alternando parágrafos curtos de ideia única com
   enumerações conscienciológicas numeradas, seção/unidade de Autopesquisa/Questionologia e quadro comparativo opcional.
3. Redação conscienciológica em lotes de seções (com memória editorial acumulada anti-repetição): abertura com
   `Definologia.`, parágrafos concisos (1 ideia central por parágrafo) iniciados por epígrafe-síntese em negrito e
   enumerações numeradas (`1.`..`9.` até 9 itens; `01.`..`NN.` a partir de 10 itens), em 3ª pessoa impessoal.
4. Conferência na Decisions API (`evidence.check_texts`) sobre `Definologia`, faixas da abertura, parágrafos, itens das
   enumerações (com sincronização determinística da contagem no enunciado) e linhas de quadros comparativos, seguida de
   reparo seletivo de coesão e formatação bibliográfica `(Livro, capítulo, seção, página)`.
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
from .catalogo import POR_ID as BLOCOS_CATALOGO
from .receitas import RECEITAS, SEM_PRODUCAO
from .textutil import norm, plain
from .usage import add_step_usage

log = logging.getLogger("deepresearch.artigo")

EXTENSOES: dict[str, dict[str, int]] = {
    "conciso": {
        "secoes": 3,
        "pars_min": 2,
        "pars_max": 4,
        "pool": 60,
        "refs_par": 6,
        "refs_enum": 12,
        "lote_secoes": 3,
        "itens_bloco": 8,
    },
    "padrao": {
        "secoes": 5,
        "pars_min": 3,
        "pars_max": 5,
        "pool": 115,
        "refs_par": 6,
        "refs_enum": 16,
        "lote_secoes": 2,
        "itens_bloco": 14,
    },
    "aprofundado": {
        "secoes": 7,
        "pars_min": 4,
        "pars_max": 6,
        "pool": 190,
        "refs_par": 7,
        "refs_enum": 20,
        "lote_secoes": 2,
        "itens_bloco": 20,
    },
    "completo": {
        "secoes": 10,
        "pars_min": 4,
        "pars_max": 7,
        "pool": 320,
        "refs_par": 8,
        "refs_enum": 26,
        "lote_secoes": 2,
        "itens_bloco": 32,
    },
}

ENFOQUES: dict[str, str] = {
    "teatico": (
        "Equilíbrio teático (teoria + prática): articule fundamentação conceitual, mecanismo/holossoma, "
        "tipologias/taxonomia, critérios, técnicas/autopesquisa e qualificação evolutiva proporcionalmente aos achados."
    ),
    "teorico": (
        "Teórico-conceitual: priorize precisão definicional, propriedades constitutivas, distinções fronteiriças, "
        "grupos taxonômicos, atributos conscienciais e rede de relações conceituais."
    ),
    "paratecnologico": (
        "Paratecnológico e aplicado: priorize técnicas nomeadas, procedimentos, criteriologia operacional, "
        "autopesquisa/questionologia, indicadores diagnósticos e efeitos práticos documentados nos trechos."
    ),
    "assistencial": (
        "Cosmoético e interassistencial: priorize qualificação evolutiva, princípios cosmoéticos, terapeuticologia, "
        "profilaxia/autoterapia, grupocarma e repercussões interassistenciais sustentadas pelos trechos."
    ),
}

# Especialidades clássicas atestadas na Enciclopédia da Conscienciologia (unidas às especialidades reais encontradas
# nos próprios verbetes e trechos da pesquisa, impedindo invenção de neologismos fictícios).
ESPECIALIDADES_CANONICAS: tuple[str, ...] = (
    "Autodiscernimentologia",
    "Autopesquisologia",
    "Autorrecexologia",
    "Autorrevezamentologia",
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
    "Holocarmologia",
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
    "Morexologia",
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

_DIMENSOES_EIXOS: tuple[tuple[str, tuple[tuple[str, tuple[str, ...]], ...]], ...] = (
    ("Exige (requisitos e atributos)", (("atributologia", ("exige",)), ("criteriologia", ("exige",)))),
    ("Mobiliza", (("atributologia", ("mobiliza",)),)),
    ("Favorece", (("criteriologia", ("favorece",)),)),
    ("Desenvolve", (("atributologia", ("desenvolve",)),)),
    ("Impede / Bloqueia", (("criteriologia", ("impede",)),)),
    ("Compromete", (("atributologia", ("compromete",)),)),
    ("Benefícios evolutivos", (("efeitologia", ("beneficio",)),)),
    ("Prejuízos / Desvios", (("efeitologia", ("prejuizo",)),)),
    ("Efeitos neutros", (("efeitologia", ("neutro",)),)),
    ("Veículos holossomáticos", (("holossomatologia", ("soma", "energossoma", "psicossoma", "mentalsoma", "paracerebro")),)),
    ("Qualificadores constitutivos", (("caracterologia", ("qualificador",)),)),
    ("Funções constitutivas", (("caracterologia", ("funcao",)),)),
    ("Papel em técnicas nomeadas", (("tecnicas_conscienciologia", ("e a tecnica", "finalidade", "etapa ou componente", "instrumento", "condicao de aplicacao")),)),
)

_EPIGRAFES_BANIDAS = frozenset({
    "definologia",
    "etimologia",
    "sinonimologia",
    "antonimologia",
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

_ABERTURA_ROTULOS: dict[str, str] = {
    "etimologia": "Etimologia",
    "sinonimologia": "Sinonimologia",
    "antonimologia": "Antonimologia",
}

_LEAD_EPIGRAPH_RE = re.compile(r"^\s*\*\*([^*\n]{2,55}?)\.?\*\*\s*\.?\s*")
_LEAD_ENUM_NUM_RE = re.compile(r"^\s*(?:\d{1,2}\s*[.):–—-]|\([0-9]{1,2}\)|[-•▪])\s*")
_TITLE_SPLIT_RE = re.compile(r"\s*(?:·|—|–|/|>|\|)\s*")
_DEF_OR_CAUSAL_RE = re.compile(
    r"\b(?:define-se|é definido|consiste em|causa|provoca|decorre de|depende de|gera necessariamente)\b",
    re.I,
)
_ORPHAN_START_RE = re.compile(
    r"^\s*(?:isso|isto|esse|essa|esses|essas|tal|tais|ele|ela|eles|elas|assim sendo|nesse sentido)\b",
    re.I,
)
_COUNT_TOKEN_PAT = (
    r"(?:\d{1,2}|dois|duas|tr[êe]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze|quinze|dezesseis|dezessete|dezoito|dezenove|vinte)"
)
_ENUM_COUNT_AFTER_CUE_RE = re.compile(
    rf"(\b(?:eis|destacam-se|enumeram-se|listam-se|apresentam-se|identificam-se|distinguem-se|reúnem-se|sintetizam-se|observam-se|verificam-se)\b[^:\d]{{0,55}}?\b){_COUNT_TOKEN_PAT}\b",
    re.I,
)
_ENUM_COUNT_BEFORE_NOUN_RE = re.compile(
    rf"\b{_COUNT_TOKEN_PAT}(\s+(?:principais\s+|distintos\s+|distintas\s+|específicos\s+|específicas\s+|centrais\s+)?(?:itens|aspectos|efeitos|critérios|criterios|modalidades|tipos|categorias|atributos|veículos|veiculos|procedimentos|técnicas|tecnicas|exemplos|casos|questões|questoes|perguntas|indicadores|fatores|elementos|propriedades|características|caracteristicas|condições|condicoes|distinções|distincoes|formas|etapas|eixos|pilares|princípios|principios|repercussões|repercussoes|variáveis|variaveis|sinais|traços|tracos)\b)",
    re.I,
)

_ARTIGO_DISTINCTION_RULE = (
    " Quando dois conceitos são descritos com naturezas ou funções distintas nos respectivos trechos, "
    "isso sustenta a distinção entre eles; relações causais, de hierarquia ou de dependência exigem apoio explícito."
)

PLAN_SYSTEM = """Você é um autor e editor sênior de artigos técnico-científicos da Conscienciologia (gescons).
A partir do mapa temático integral compilado de uma pesquisa do Deep Research (com Blocos conferidos, Dimensões,
Grupos Taxonômicos, Aportes Singulares, Foco, Neologia, Relações e trechos `[T#]` da Base Canônica), projete o
PLANO EDITORIAL completo do artigo conscienciológico.

Diretrizes arquiteturais obrigatórias:
1. `especialidade`: escolha EXATAMENTE UMA especialidade da lista permitida fornecida no pedido, priorizando a mais
   aderente ao núcleo temático dos resultados (ou a especialidade fixada pelo pesquisador, quando indicada).
2. `definologia_refs`: escolha de 2 a 6 identificadores `"T#"` que definam diretamente o conceito (ou o binômio/relação).
3. `abertura`: planeje de 0 a 3 faixas complementares da abertura enciclopédica/gesconográfica logo após a Definologia,
   SOMENTE para as que tiverem evidência real com `[T#]` nos insumos:
   - rótulos permitidos: `"Etimologia"`, `"Sinonimologia"`, `"Antonimologia"`;
   - indique em `refs` os `"T#"` correspondentes. Se não houver base clara para uma faixa, omita-a.
4. `secoes`: estruture o artigo aproveitando AO MÁXIMO toda a riqueza analítica do Deep Research (todos os cards/blocos
   com itens, grupos taxonômicos, relações, técnicas, exemplologia, valores e autopesquisa). Se faltar evidência para um
   eixo, NÃO invente seção sem massa real.
   - `subtitulo`: título substantivo, técnico e específico (2 a 7 palavras, sem numeração e PROIBIDO usar rótulos
     escolares como «Introdução», «Desenvolvimento», «Aspectos Gerais» ou «Conclusão»).
   - Progressão conscienciológica recomendada (adaptada ao material disponível e ao enfoque):
     a) Demarcação conceitual, origens/neologia, propriedades constitutivas e fronteiras/desambiguações (PROIBIDO repetir a Definologia!);
     b) Tipologias, grupos taxonômicos, modalidades e expressões no corpus;
     c) Criteriologia, mecanismos funcionais, requisitos e fatores facilitadores ou restritivos;
     d) Atributologia, dinâmica holossomática (veículos) e parafatologia/fenômenos;
     e) Efeitologia (benefícios e desvios), patologias e terapeuticologia/profilaxia;
     f) Paratecnologia, técnicas nomeadas e exemplologia/casuística;
     g) Autopesquisa, questionologia diagnóstica e qualificação teática (SEMPRE inclua quando houver itens de autopesquisa/prática nos blocos!);
     h) Cosmoeticologia, interassistenciologia e síntese evolutiva/proexológica.
5. Alternância estilística conscienciológica dentro de cada seção (`paragrafos`):
   - A escrita conscienciológica combina **parágrafos curtos de ideia única** (`tipo: "paragrafo"`) com **enumerações
     numeradas** (`tipo: "enumeracao"`).
   - Planeje `tipo: "enumeracao"` com frequência (pelo menos 35% a 55% das seções, ou sempre que o eixo reunir 3 ou mais
     propriedades, tipos, critérios, atributos, veículos, efeitos, técnicas, exemplos, distinções ou questões de
     autopesquisa!). Uma enumeração aproveita de uma só vez de 3 a 15 itens conferidos dos blocos/taxonomia!
   - Planeje `tipo: "paragrafo"` para abrir/fechar seções, sintetizar mecanismos, articular nexos ou expor aportes
     singulares — mantendo **UMA ÚNICA ideia central por parágrafo** (`refs`: 1 a 6 `"T#"`).
   - Nas unidades `tipo: "enumeracao"`, aloque TODOS os `"T#"` pertinentes aos itens daquela listagem (de 3 até 22 `"T#"`).
   - `epigrafe`: palavra-síntese ou expressão nominal curta (1 a 3 palavras substantivas, sem ponto e sem asteriscos,
     ex.: «Caracterologia», «Tipologia», «Mecanismo», «Criteriologia», «Holossoma», «Efeitologia», «Paratecnologia»,
     «Exemplologia», «Questionologia», «Profilaxia», «Interassistência», «Binômio»). TODAS as epígrafes do artigo
     devem ser ÚNICAS entre si e nunca usar «Definologia», «Etimologia», «Sinonimologia» ou «Antonimologia».
   - `blocos_fonte`: IDs dos blocos do Deep Research aproveitados naquela unidade (ex.: `["efeitologia"]`,
     `["criteriologia", "atributologia"]`, `["autopesquisa"]`; ou `[]` quando vier só da canônica/taxonomia).
   - `foco`: 1 frase objetiva definindo a ideia única do parágrafo OU o critério e o universo de itens da enumeração.
6. Quadro comparativo (`incluir_quadro`, `quadro_foco`, `quadro_refs` na seção mais adequada):
   - Ative `incluir_quadro: true` em **NO MÁXIMO 1 seção** do artigo quando a pesquisa for um **binômio/relação A × B**
     (aproveitando as tabelas comparativas/distinções) OU quando houver **modalidades polares / desambiguações densas**
     com pelo menos 3 critérios contrastáveis nos trechos. Caso contrário, deixe `incluir_quadro: false`, `quadro_foco: ""` e `quadro_refs: []`."""

PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["especialidade", "definologia_refs", "abertura", "secoes"],
    "properties": {
        "especialidade": {"type": "string"},
        "definologia_refs": {"type": "array", "items": {"type": "string"}},
        "abertura": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["rotulo", "refs"],
                "properties": {
                    "rotulo": {"type": "string"},
                    "refs": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "secoes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["subtitulo", "paragrafos", "incluir_quadro", "quadro_foco", "quadro_refs"],
                "properties": {
                    "subtitulo": {"type": "string"},
                    "paragrafos": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["epigrafe", "tipo", "foco", "blocos_fonte", "refs"],
                            "properties": {
                                "epigrafe": {"type": "string"},
                                "tipo": {"type": "string", "enum": ["paragrafo", "enumeracao"]},
                                "foco": {"type": "string"},
                                "blocos_fonte": {"type": "array", "items": {"type": "string"}},
                                "refs": {"type": "array", "items": {"type": "string"}},
                            },
                        },
                    },
                    "incluir_quadro": {"type": "boolean"},
                    "quadro_foco": {"type": "string"},
                    "quadro_refs": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
}

_SECAO_WRITE_ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["subtitulo", "paragrafos", "tabela_titulo", "tabela_cabecalhos", "tabela_linhas"],
    "properties": {
        "subtitulo": {"type": "string"},
        "paragrafos": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["epigrafe", "texto", "enumeracao"],
                "properties": {
                    "epigrafe": {"type": "string"},
                    "texto": {"type": "string"},
                    "enumeracao": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["titulo", "texto"],
                            "properties": {
                                "titulo": {"type": "string"},
                                "texto": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
        "tabela_titulo": {"type": "string"},
        "tabela_cabecalhos": {"type": "array", "items": {"type": "string"}},
        "tabela_linhas": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["criterio", "colunas"],
                "properties": {
                    "criterio": {"type": "string"},
                    "colunas": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
}

WRITE_SYSTEM = """Você redige um artigo técnico-científico de excelência no estilo conscienciológico clássico (padrão de
gescons, verbetes avançados e periódicos da Conscienciologia), seguindo estritamente o PLANO EDITORIAL do lote e
apoiando-se EXCLUSIVAMENTE nos itens já conferidos dos blocos e nos trechos integrais `[T#]` fornecidos.

Regras formais e estilísticas inegociáveis:
1. Voz: 3ª pessoa, impessoal, técnica, sóbria, precisa e direta. Nunca use 1ª pessoa («vemos», «neste artigo»),
   adjetivação promocional vazia nem referências meta-textuais («segundo os trechos», «conforme a pesquisa»).
2. `definologia` (apenas no lote inicial, fora das seções):
   - Escreva APENAS o corpo da Definologia (sem `**Definologia.**` no início; o sistema antepõe automaticamente).
   - Fórmula conscienciológica rigorosa em período único: nomeie o termo (ou binômio) em itálico seguido de verbo
     definidor (`O *<termo>* é...`, `A *<locução>* consiste em...`, `O binômio *<A>–<B>* expressa...`), indicando gênero
     próximo, diferença específica, mecanismo/atributos centrais e finalidade evolutiva atestados nos `[T#]`, encerrando
     com `[T#]` antes do ponto final.
3. `abertura` (apenas no lote inicial):
   - Para cada faixa planejada (`"Etimologia"`, `"Sinonimologia"` ou `"Antonimologia"`), redija `texto` conciso no padrão
     conscienciológico (sem repetir o rótulo no início):
     * `Sinonimologia` / `Antonimologia`: numere internamente em linha corrida com ponto e vírgula, termos em itálico e
       citações (ex.: `1. *moréxis*; *complemento de vida intrafísica* [T1]; 2. *maximoréxis* [T17].`).
     * `Etimologia`: exponha os elementos formadores atestados com `[T#]`.
   - Se o plano tiver `abertura: []` ou faltar apoio explícito nos `[T#]`, devolva `[]`.
4. Parágrafos curtos de ideia única (`tipo: "paragrafo"` → devolva `enumeracao: []`):
   - Cada parágrafo analítico deve conter **APENAS UMA ideia central**, desenvolvida em **1 a 3 frases curtas, diretas e
     bem articuladas** (tipicamente 35 a 75 palavras).
   - PROIBIDO escrever parágrafos longos multifocais e PROIBIDO repetir na Seção 1 a mesma definição já dada na
     `Definologia.` ou ideias já expostas em seções anteriores (consulte a Memória Editorial Acumulada!).
   - Devolva `epigrafe` (1 a 3 palavras substantivas, sem ponto e sem asteriscos) e `texto` (começando com maiúscula,
     sem repetir a epígrafe).
5. Enumerações conscienciológicas (`tipo: "enumeracao"` → preencha `texto` + `enumeracao` com 3 a 15 itens):
   - Recurso central da escrita conscienciológica! Aproveite AO MÁXIMO todos os itens conferidos dos blocos e os `[T#]`
     alocados naquela unidade, sem desperdiçar achados relevantes.
   - Em `texto` (enunciado da enumeração): escreva **1 frase formal concisa terminada em dois-pontos `:`**, anunciando a
     ótica/critério de ordenação e o número exato `N` de itens que compõem `enumeracao` (ex.: `Sob a ótica da
     Proexologia, eis, por exemplo, em ordem funcional, 6 efeitos evolutivos associados à prática regular:` ou `Na
     autopesquisa conscienciométrica, destacam-se 5 questões diagnósticas prioritárias para aferição pessoal:`).
   - Em `enumeracao`: devolva exatamente os `N` itens:
     * `titulo`: expressão nominal concisa e substantiva (1 a 5 palavras, SEM número no início, SEM asteriscos e SEM
       dois-pontos finais — o sistema numera automaticamente `1..9` ou `01..10+` e formata o negrito).
     * `texto`: explicação técnica enxuta e precisa (1 a 2 frases curtas; na Questionologia/Autopesquisa, formule a
       indagação diagnóstica impessoal/direta ou o indicador objetivo de aferição), encerrando OBRIGATORIAMENTE com os
       `[T#]` que sustentam aquele item antes do ponto final (ou ponto de interrogação, ex.: `...? [T14].` ou `... [T14]?`).
6. Quadro comparativo (`incluir_quadro: true` na seção):
   - Quando a seção pedir quadro comparativo, preencha `tabela_titulo` (título substantivo do quadro),
     `tabela_cabecalhos` (1ª coluna `"Critério"`, seguida das 2 ou 3 colunas comparadas, ex.: `["Critério", "Tenepes", "Proéxis"]`)
     e `tabela_linhas` (3 a 7 linhas, cada uma com `criterio` curto e `colunas` concisas trazendo `[T#]` nas afirmações).
   - Quando `incluir_quadro: false`, devolva `tabela_titulo: ""`, `tabela_cabecalhos: []`, `tabela_linhas: []`.
7. Fidelidade radical ao corpus:
   - Use SOMENTE identificadores `[T#]` existentes nos trechos fornecidos (ex.: `[T3]` ou `[T4, T11]`).
   - Toda afirmação factual, item enumerado, propriedade, relação causal ou célula comparativa DEVE citar os `[T#]` que
     a sustentam. Nunca invente conceitos, neologismos, dados, obras ou relações causais fora dos trechos."""

WRITE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["definologia", "abertura", "secoes"],
    "properties": {
        "definologia": {"type": "string"},
        "abertura": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["rotulo", "texto"],
                "properties": {
                    "rotulo": {"type": "string"},
                    "texto": {"type": "string"},
                },
            },
        },
        "secoes": {
            "type": "array",
            "items": _SECAO_WRITE_ITEM_SCHEMA,
        },
    },
}

WRITE_BATCH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["secoes"],
    "properties": {
        "secoes": {
            "type": "array",
            "items": _SECAO_WRITE_ITEM_SCHEMA,
        },
    },
}

REPAIR_SYSTEM = """Você é um revisor editorial conscienciológico. Alguns parágrafos curtos do artigo tiveram frases sem
sustentação cortadas na conferência. Reescreva APENAS cada parágrafo listado para restaurar a coesão, resolver pronomes
sem referente e manter uma única ideia central concisa em 3ª pessoa impessoal.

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


def formatar_numero_item(idx: int, total: int) -> str:
    """Padrão numérico das enumerações conscienciológicas: `1.`..`9.` até 9 itens e `01.`..`NN.` a partir de 10."""
    return f"{idx:02d}." if total >= 10 else f"{idx}."


def sincronizar_enunciado_enumeracao(enunciado: str, n_itens: int, epigrafe: str = "") -> str:
    """Sincroniza deterministicamente o quantitativo anunciado no enunciado com `n_itens` sobreviventes e garante `:`."""
    body = _strip_leading_epigrafe(enunciado, epigrafe) if epigrafe else str(enunciado or "").strip()
    body = body.rstrip(" .;").strip()
    if not body:
        return f"Destacam-se, em ordem lógica, {n_itens} aspectos documentados:"
    had_colon = body.endswith(":")
    core = body[:-1].rstrip() if had_colon else body
    updated, count = _ENUM_COUNT_AFTER_CUE_RE.subn(rf"\g<1>{n_itens}", core, count=1)
    if count == 0:
        updated, _ = _ENUM_COUNT_BEFORE_NOUN_RE.subn(rf"{n_itens}\g<1>", core, count=1)
    return f"{updated.rstrip('. ;:')}:"


def _clean_epigrafe(raw: str, fallback: str = "Síntese") -> str:
    txt = re.sub(r"[*_`#]+", "", str(raw or "")).strip().strip(".:;,-–— ")
    words = txt.split()
    if len(words) > 4:
        txt = " ".join(words[:4]).rstrip(",;:")
    if not txt:
        txt = fallback
    return txt[:1].upper() + txt[1:]


def _clean_enum_titulo(raw: str, fallback: str = "Aspecto") -> str:
    txt = re.sub(r"[*_`#]+", "", str(raw or "")).strip()
    txt = _LEAD_ENUM_NUM_RE.sub("", txt).strip().strip(".:;—–- ")
    words = txt.split()
    if len(words) > 8:
        txt = " ".join(words[:8]).rstrip(",;:")
    if not txt:
        txt = fallback
    return txt[:1].upper() + txt[1:]


def _strip_leading_epigrafe(texto: str, epigrafe: str) -> str:
    body = str(texto or "").strip()
    m = _LEAD_EPIGRAPH_RE.match(body)
    if m and (norm(m.group(1)) == norm(epigrafe) or norm(m.group(1)) in {"definologia", "etimologia", "sinonimologia", "antonimologia"}):
        body = body[m.end():].strip()
    if epigrafe:
        plain_prefix = re.compile(rf"^\s*{re.escape(epigrafe)}\s*[.:—–-]\s*", re.I)
        body = plain_prefix.sub("", body).strip()
    return (body[:1].upper() + body[1:]) if body else ""


def _norm_rotulo_dimensao(raw: Any) -> str:
    s = norm(str(raw or "")).strip("«»\"'.,;:()[] ")
    return re.sub(r"^(?:o|a|no|na)\s+", "", s)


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
    idx = str(cit.get("indexId") or "").lower()
    year = config.SOURCE_EDITIONS.get(idx, (999, 0))[1]
    is_ec = idx in ("ecwv", "ec_wv", "ec") or "enciclopédia" in norm(obra)
    autor = "VIEIRA, Waldo (Ed.)" if is_ec else ("VIEIRA, Waldo" if idx in config.SOURCE_EDITIONS else "")
    texto = str(cit.get("text") or "").strip()
    return {
        "id": str(cit.get("id") or ""),
        "obra": obra,
        "capitulo": capitulo,
        "secao": secao,
        "pagina": pagina,
        "rotulo": ", ".join(slots),
        "autor": autor,
        "ano": str(year) if year else "",
        "texto": texto,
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
        chaps = info["chapters"][:6]
        more = f" (+{len(info['chapters']) - 6})" if len(info["chapters"]) > 6 else ""
        unit_label = "Verbetes citados" if is_ec else "Unidades citadas"
        units_part = f" {unit_label}: {'; '.join(chaps)}{more}." if chaps else ""
        pages = info["pages"][:8]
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
        title = raw_term if raw_term else " e ".join(parts)
        return title[:1].upper() + title[1:], True, parts
    defin = res.get("definologia")
    if isinstance(defin, dict) and defin.get("verbete"):
        v_title = _human_title(str(defin["verbete"]))
        if norm(v_title) == norm(raw_term):
            return v_title, False, [v_title]
    title = raw_term[:1].upper() + raw_term[1:] if raw_term else "Pesquisa Conscienciológica"
    return title, False, [title]


def _bloco_aprovado(blk: dict[str, Any]) -> bool:
    """Respeita o portão da conferência dos blocos: exclui blocos esvaziados ou reprovados abaixo de 2,0."""
    meta = blk.get("meta")
    if isinstance(meta, dict):
        if meta.get("reprovado"):
            return False
        portao = meta.get("portao")
        if isinstance(portao, (int, float)) and not isinstance(portao, bool) and float(portao) < 2.0:
            return False
    return True


def _select_diverse_trechos(pool: dict[str, dict[str, Any]], keep_ids: set[str], budget: int) -> list[str]:
    """Seleciona até `budget` trechos `[T#]` priorizando todos os citados nos artefatos conferidos, os fixos/fórmulas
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
        if by_aspect.get(asp, 0) < 4 or by_source.get(src, 0) < 3:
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


def _coletar_contexto_estruturado(
    data: dict[str, Any],
    pool: dict[str, dict[str, Any]],
    *,
    itens_por_bloco: int,
) -> dict[str, Any]:
    """Extrai e indexa todas as construções do Deep Research ancoradas em `[T#]` para o Planejador e para os Lotes de Redação."""
    res = data.get("result") or {}
    priority_ids: set[str] = set()
    def_ids: list[str] = []

    # 1. Âncoras definicionais na canônica
    for cid, it in sorted(pool.items(), key=lambda kv: int(kv[0][1:])):
        if it.get("pinned") or it.get("formula") or it.get("aspect") == "definicao" or it.get("layer") == "definicao":
            if cid not in def_ids:
                def_ids.append(cid)
                priority_ids.add(cid)
            if len(def_ids) >= 12:
                break

    # 2. Identidade, Verbete da Seleta, Sentido e Sínteses conferidas
    ident_lines: list[str] = []
    slots_conceito: list[tuple[str, dict[str, Any]]] = []
    if isinstance(res.get("parts"), list) and res["parts"]:
        for p in res["parts"]:
            if isinstance(p, dict) and p.get("term"):
                slots_conceito.append((str(p["term"]), p))
    else:
        slots_conceito.append((str(data.get("term") or ""), res))

    for c_name, slot in slots_conceito:
        prefix = f"[{c_name}] " if len(slots_conceito) > 1 else ""
        defin = slot.get("definologia")
        if isinstance(defin, dict) and defin.get("text"):
            meta_bits = [x for x in (defin.get("especialidade"), defin.get("tema"), defin.get("data")) if x]
            meta_str = f" ({' · '.join(str(x) for x in meta_bits)})" if meta_bits else ""
            ident_lines.append(f"- {prefix}Verbete na Seleta «{defin.get('verbete') or c_name}»{meta_str}: {plain(str(defin['text']))[:360]}")
        sense = slot.get("sense")
        if isinstance(sense, dict) and sense.get("base"):
            pol_bits = [x for x in (sense.get("natureza"), sense.get("polaridade")) if x]
            pol_str = f" [{' · '.join(str(x) for x in pol_bits)}]" if pol_bits else ""
            ident_lines.append(f"- {prefix}Sentido consolidado{pol_str}: {plain(str(sense['base']))[:320]}")

    for c_name, sint_map in (res.get("sinteses") or {}).items():
        if not isinstance(sint_map, dict):
            continue
        for card_id, sint_obj in sint_map.items():
            if not isinstance(sint_obj, dict) or not str(sint_obj.get("texto") or "").strip():
                continue
            s_cites = [c for c in (sint_obj.get("citacoes") or cit_mod.ids_in(str(sint_obj["texto"]))) if c in pool]
            if s_cites:
                priority_ids.update(s_cites)
                tag = f"[{c_name} · Síntese {card_id}]" if len(slots_conceito) > 1 else f"[Síntese {card_id}]"
                ident_lines.append(f"- {tag} {plain(str(sint_obj['texto']))[:420]}")

    # 3. Foco da pesquisa e Orquestração
    foco_lines: list[str] = []
    focus = res.get("focus")
    if isinstance(focus, dict) and (focus.get("respostas") or focus.get("content")):
        if focus.get("intencao"):
            foco_lines.append(f"- Intenção da consulta: {plain(str(focus['intencao']))[:240]}")
        for resp in focus.get("respostas") or []:
            if not isinstance(resp, dict) or not str(resp.get("texto") or "").strip():
                continue
            f_cites = [c for c in cit_mod.ids_in(str(resp["texto"])) if c in pool]
            if f_cites:
                priority_ids.update(f_cites)
                foco_lines.append(f"- Pergunta «{plain(str(resp.get('pergunta') or ''))}» ({resp.get('estado')}): {plain(str(resp['texto']))[:360]}")
        if not foco_lines and focus.get("content"):
            f_cites = [c for c in cit_mod.ids_in(str(focus["content"])) if c in pool]
            priority_ids.update(f_cites)
            foco_lines.append(f"- Síntese do foco: {plain(str(focus['content']))[:420]}")

    orch = res.get("orchestration")
    if isinstance(orch, dict) and isinstance(orch.get("abas"), dict):
        comp_orch = orch["abas"].get("compreensao") or orch["abas"].get("blocos") or {}
        if isinstance(comp_orch, dict) and comp_orch.get("objetivo"):
            foco_lines.append(f"- Objetivo do Orquestrador: {plain(str(comp_orch['objetivo']))[:260]}")

    # 4. Todos os Blocos aprovados organizados por Card-Receita + índice de itens por bloco e por [T#]
    blocos_all = res.get("blocos") or {}
    cards_lines: list[str] = []
    itens_por_bloco_id: dict[str, list[str]] = {}
    itens_por_cid: dict[str, list[str]] = {}
    abertura_candidatos: dict[str, list[tuple[str, list[str]]]] = {
        "etimologia": [],
        "sinonimologia": [],
        "antonimologia": [],
    }
    autopesquisa_cids: list[str] = []
    blocos_ativos_count = 0
    itens_blocos_total = 0

    card_of_bloco = {
        bid: (card.id, card.titulo)
        for card in RECEITAS
        if card.id not in SEM_PRODUCAO
        for bid in card.blocos
    }

    for concept, store in blocos_all.items():
        if not isinstance(store, dict):
            continue
        c_tag = f"{concept} · " if len(blocos_all) > 1 else ""

        # Abertura: Etimologia, Sinonimologia e Antonimologia presentes nos blocos
        for ab_bid, ab_key in (("etimologia_cons", "etimologia"), ("sinonimologia", "sinonimologia"), ("antonimologia", "antonimologia")):
            ab_blk = store.get(ab_bid)
            if not isinstance(ab_blk, dict) or not _bloco_aprovado(ab_blk):
                continue
            for it in ab_blk.get("itens") or []:
                if not isinstance(it, dict):
                    continue
                cites = [c for c in (it.get("citacoes") or []) if c in pool]
                if cites:
                    priority_ids.update(cites)
                    abertura_candidatos[ab_key].append((f"{it.get('titulo')}: {plain(str(it.get('texto') or ''))[:180]}", cites))
            md_ab = str(ab_blk.get("markdown") or "").strip()
            if md_ab:
                md_cites = [c for c in cit_mod.ids_in(md_ab) if c in pool]
                if md_cites:
                    priority_ids.update(md_cites)
                    abertura_candidatos[ab_key].append((plain(md_ab)[:260], md_cites))

        # Agrupamento pelos Cards-Receita da Compreensão
        seen_bids: set[str] = set()
        ordered_bids = [
            *(bid for card in RECEITAS if card.id not in SEM_PRODUCAO for bid in card.blocos if bid in store),
            *(bid for bid in store if bid not in card_of_bloco),
        ]
        current_card_title = ""
        for bid in ordered_bids:
            if bid in seen_bids:
                continue
            seen_bids.add(bid)
            blk = store.get(bid)
            if not isinstance(blk, dict) or not _bloco_aprovado(blk):
                continue
            itens = [
                it for it in (blk.get("itens") or [])
                if isinstance(it, dict) and any(c in pool for c in (it.get("citacoes") or []))
            ]
            sint = str(blk.get("sintese") or "").strip()
            sint_cites = [c for c in cit_mod.ids_in(sint) if c in pool] if sint else []
            if not itens and not sint_cites:
                continue

            blocos_ativos_count += 1
            itens_blocos_total += len(itens)
            _, card_titulo = card_of_bloco.get(bid, ("outros", " Apoio e Língua"))
            if card_titulo != current_card_title:
                current_card_title = card_titulo
                cards_lines.append(f"### Card {c_tag}{card_titulo.strip()}")

            cat_def = BLOCOS_CATALOGO.get(bid)
            b_nome = cat_def.nome if cat_def else str(blk.get("nome") or bid)
            b_perg = f" ({cat_def.responde})" if cat_def and cat_def.responde else ""

            all_blk_cites = list(dict.fromkeys([
                *sint_cites,
                *(c for it in itens for c in (it.get("citacoes") or []) if c in pool),
            ]))
            priority_ids.update(all_blk_cites)
            if bid == "definologia":
                for c in all_blk_cites[:6]:
                    if c not in def_ids:
                        def_ids.insert(0, c)
            if bid in ("autopesquisa", "paratecnologia", "tecnicas_conscienciologia"):
                for c in all_blk_cites:
                    if c not in autopesquisa_cids:
                        autopesquisa_cids.append(c)

            cards_lines.append(f"- **Bloco {c_tag}{b_nome}** [`{bid}`, {len(itens)} itens]{b_perg}:")
            if sint and sint_cites:
                cards_lines.append(f"  * Síntese nuclear: {plain(sint)[:300]}")
            for it in itens[:itens_por_bloco]:
                cites = [c for c in (it.get("citacoes") or []) if c in pool]
                rot = f" 〈{plain(str(it['rotulo']))}〉" if it.get("rotulo") else ""
                item_line = f"{plain(str(it.get('titulo') or 'Item'))}{rot}: {plain(str(it.get('texto') or ''))[:280]} [{', '.join(cites)}]"
                cards_lines.append(f"  * {item_line}")
                itens_por_bloco_id.setdefault(bid, []).append(f"[{c_tag}{b_nome}] {item_line}")
                for c in cites:
                    slot_c = itens_por_cid.setdefault(c, [])
                    entry_c = f"[{c_tag}{b_nome}] {item_line}"
                    if entry_c not in slot_c:
                        slot_c.append(entry_c)

    # 5. Dimensões Transversais (mesmos eixos da aba Dimensões da interface)
    dimensoes_lines: list[str] = []
    for concept, store in blocos_all.items():
        if not isinstance(store, dict):
            continue
        c_prefix = f"[{concept}] " if len(blocos_all) > 1 else ""
        for eixo_titulo, fontes_eixo in _DIMENSOES_EIXOS:
            coletados: list[str] = []
            for bid, rotulos_alvo in fontes_eixo:
                blk = store.get(bid)
                if not isinstance(blk, dict) or not _bloco_aprovado(blk):
                    continue
                for it in blk.get("itens") or []:
                    if not isinstance(it, dict):
                        continue
                    r_norm = _norm_rotulo_dimensao(it.get("rotulo"))
                    if r_norm in rotulos_alvo:
                        cites = [c for c in (it.get("citacoes") or []) if c in pool]
                        if cites:
                            detalhe_rot = f" ({plain(str(it.get('rotulo')))})" if len(rotulos_alvo) > 1 else ""
                            coletados.append(f"{plain(str(it.get('titulo') or ''))}{detalhe_rot} [{', '.join(cites)}]")
            if len(coletados) >= 2:
                dimensoes_lines.append(f"- {c_prefix}**{eixo_titulo}** ({len(coletados)}): {'; '.join(coletados[:14])}")

    # 6. Taxonomia Emergente (corrigindo leitura de `grupos`, `subgrupos`, `itemNotes` e `singulares`)
    tax_lines: list[str] = []
    tax = res.get("taxonomia")
    tax_grupos_raw = (tax.get("grupos") or tax.get("groups") or []) if isinstance(tax, dict) else []
    tax_singulares_raw = (tax.get("singulares") or []) if isinstance(tax, dict) else []
    if isinstance(tax, dict) and (tax_grupos_raw or tax_singulares_raw):
        if tax.get("criterioGeral"):
            tax_lines.append(f"- Critério taxonômico geral: {plain(str(tax['criterioGeral']))[:260]}")
        for grp in tax_grupos_raw[:12]:
            if not isinstance(grp, dict) or grp.get("id") == "singular":
                continue
            g_ids = [c for c in (grp.get("items") or []) if c in pool]
            if not g_ids:
                continue
            priority_ids.update(g_ids[:12])
            g_titulo = plain(str(grp.get("titulo") or grp.get("title") or "Grupo"))
            g_sint = plain(str(grp.get("sintese") or grp.get("synthesis") or grp.get("criterio") or grp.get("criteria") or ""))[:320]
            tax_lines.append(f"- **Grupo «{g_titulo}»** ({len(g_ids)} trechos: {', '.join(g_ids[:14])}): {g_sint}")
            for sub in (grp.get("subgrupos") or [])[:5]:
                if not isinstance(sub, dict):
                    continue
                s_ids = [c for c in (sub.get("items") or []) if c in pool]
                if s_ids:
                    priority_ids.update(s_ids[:6])
                    tax_lines.append(
                        f"  * Subgrupo «{plain(str(sub.get('titulo') or ''))}»: {plain(str(sub.get('descricao') or ''))[:180]} [{', '.join(s_ids[:8])}]"
                    )
            item_notes = grp.get("itemNotes")
            if isinstance(item_notes, dict):
                for cid_n, note_obj in list(item_notes.items())[:8]:
                    if cid_n in pool and isinstance(note_obj, dict) and note_obj.get("sintese"):
                        ep_n = plain(str(note_obj.get("epigrafe") or "Nota"))
                        st_n = plain(str(note_obj.get("sintese") or ""))[:180]
                        itens_por_cid.setdefault(cid_n, []).append(f"[Taxonomia · {g_titulo}] {ep_n}: {st_n} [{cid_n}]")

        sing_validos = [
            s for s in tax_singulares_raw
            if isinstance(s, dict) and str(s.get("id") or "") in pool and (s.get("rotulo") or s.get("nota"))
        ]
        if sing_validos:
            for s in sing_validos[:12]:
                cid_s = str(s["id"])
                priority_ids.add(cid_s)
                itens_por_cid.setdefault(cid_s, []).append(
                    f"[Aporte Singular] {plain(str(s.get('rotulo') or ''))}: {plain(str(s.get('nota') or ''))[:180]} [{cid_s}]"
                )
            resumo_sing = "; ".join(
                f"{plain(str(s.get('rotulo') or 'Singular'))}: {plain(str(s.get('nota') or ''))[:110]} [{s['id']}]"
                for s in sing_validos[:10]
            )
            tax_lines.append(f"- **Aportes Singulares da Canônica** ({len(sing_validos)} ângulos únicos): {resumo_sing}")

    # 7. Neologia, Sinonimologia, Termos Associados e Inventário de Técnicas (apenas o que ancora em `[T#]` do pool)
    neo_lines: list[str] = []
    for c_name, slot in slots_conceito:
        c_prefix = f"[{c_name}] " if len(slots_conceito) > 1 else ""
        neo = slot.get("neologia")
        if isinstance(neo, dict):
            etym = neo.get("etymology")
            if isinstance(etym, dict) and etym.get("content"):
                e_cites = [c for c in (etym.get("citations") or cit_mod.ids_in(str(etym["content"]))) if c in pool]
                if e_cites:
                    priority_ids.update(e_cites)
                    abertura_candidatos["etimologia"].append((plain(str(etym["content"]))[:260], e_cites))
                    neo_lines.append(f"- {c_prefix}Etimologia conscienciológica: {plain(str(etym['content']))[:280]}")
            loc_entries: list[str] = []
            for grp_loc in ((neo.get("locutions") or {}).get("groups") or []) if isinstance(neo.get("locutions"), dict) else []:
                if not isinstance(grp_loc, dict):
                    continue
                for loc in (grp_loc.get("items") or [])[:10]:
                    if not isinstance(loc, dict):
                        continue
                    l_hits = [h for h in (loc.get("hits") or []) if h in pool]
                    if l_hits:
                        priority_ids.update(l_hits[:2])
                        gloss = f" — {plain(str(loc['gloss']))[:110]}" if loc.get("gloss") else ""
                        loc_entries.append(f"*{loc.get('form')}*{gloss} [{', '.join(l_hits[:2])}]")
            if loc_entries:
                neo_lines.append(f"- {c_prefix}Locuções atestadas nos trechos: {'; '.join(loc_entries[:10])}")

            der_entries: list[str] = []
            for der in (neo.get("derived") or [])[:12]:
                if not isinstance(der, dict):
                    continue
                d_hits = [h for h in (der.get("hits") or []) if h in pool]
                if d_hits:
                    priority_ids.update(d_hits[:2])
                    gloss = f" — {plain(str(der['gloss']))[:110]}" if der.get("gloss") else ""
                    der_entries.append(f"*{der.get('form')}*{gloss} [{', '.join(d_hits[:2])}]")
            if der_entries:
                neo_lines.append(f"- {c_prefix}Derivados neológicos nos trechos: {'; '.join(der_entries[:10])}")

        mods = slot.get("modules") or {}
        if isinstance(mods, dict):
            sin_mod = mods.get("sinonimologia")
            if isinstance(sin_mod, dict) and sin_mod.get("content"):
                s_cites = [c for c in (sin_mod.get("citations") or cit_mod.ids_in(str(sin_mod["content"]))) if c in pool]
                if s_cites:
                    priority_ids.update(s_cites[:6])
                    abertura_candidatos["sinonimologia"].append((plain(str(sin_mod["content"]))[:280], s_cites[:6]))
                    neo_lines.append(f"- {c_prefix}Sinonimologia no corpus: {plain(str(sin_mod['content']))[:320]}")
            assoc_mod = mods.get("termos_associados")
            if isinstance(assoc_mod, dict) and isinstance(assoc_mod.get("hits"), dict):
                assoc_pairs: list[str] = []
                for a_term, a_hits in list(assoc_mod["hits"].items())[:14]:
                    c_hits = [h for h in (a_hits or []) if h in pool]
                    if c_hits:
                        assoc_pairs.append(f"{a_term} [{', '.join(c_hits[:2])}]")
                if assoc_pairs:
                    neo_lines.append(f"- {c_prefix}Termos fortemente coocorrentes na canônica: {'; '.join(assoc_pairs[:12])}")

    for c_name, inv in (res.get("inventarios") or {}).items():
        if not isinstance(inv, dict):
            continue
        inv_items: list[str] = []
        for t_it in (inv.get("itens") or [])[:10]:
            if not isinstance(t_it, dict):
                continue
            t_cites = [c for c in (t_it.get("citacoes") or cit_mod.ids_in(json.dumps(t_it, ensure_ascii=False))) if c in pool]
            if t_cites:
                priority_ids.update(t_cites[:4])
                nome_tec = plain(str(t_it.get("nome") or t_it.get("titulo") or "Técnica"))
                prop_tec = plain(str(t_it.get("proposito") or t_it.get("descricao") or t_it.get("texto") or ""))[:160]
                inv_items.append(f"**{nome_tec}**: {prop_tec} [{', '.join(t_cites[:4])}]")
        if inv_items:
            neo_lines.append(f"- Inventário de Técnicas ({c_name}): {'; '.join(inv_items)}")

    # 8. Relação A × B, Distinções e Tabelas Comparativas
    rel_lines: list[str] = []
    tabelas_prontas: list[dict[str, Any]] = []
    rel = res.get("relation")
    if isinstance(rel, dict):
        rel_def = rel.get("definologia")
        if isinstance(rel_def, dict) and rel_def.get("text"):
            rd_cites = [c for c in cit_mod.ids_in(str(rel_def["text"])) if c in pool]
            priority_ids.update(rd_cites)
            rel_lines.append(f"- Definição da relação: {plain(str(rel_def['text']))[:360]}")
        for pv in (rel.get("pairVerbetes") or [])[:6]:
            if isinstance(pv, dict) and pv.get("title"):
                rel_lines.append(f"- Verbete-ponte na Seleta: «{plain(str(pv['title']))}»")
        rel_blocos = rel.get("blocos") or {}
        if isinstance(rel_blocos, dict):
            for bid, blk in rel_blocos.items():
                if not isinstance(blk, dict):
                    continue
                for it in (blk.get("itens") or [])[:itens_por_bloco]:
                    if not isinstance(it, dict):
                        continue
                    cites = [c for c in (it.get("citacoes") or []) if c in pool]
                    if cites:
                        priority_ids.update(cites)
                        r_line = f"[Relação · {bid}] {plain(str(it.get('titulo') or ''))}: {plain(str(it.get('texto') or ''))[:260]} [{', '.join(cites)}]"
                        rel_lines.append(f"- {r_line}")
                        itens_por_bloco_id.setdefault(f"relacao_{bid}", []).append(r_line)
                        for c in cites:
                            itens_por_cid.setdefault(c, []).append(r_line)
        parts_names = [str(p) for p in ((res.get("multi") or {}).get("parts") or []) if str(p).strip()]
        for tb in (rel.get("tabelas") or [])[:3]:
            if not isinstance(tb, dict) or not (tb.get("linhas") or []):
                continue
            tb_cites: list[str] = []
            tb_summary_rows: list[str] = []
            for row in (tb.get("linhas") or [])[:8]:
                if not isinstance(row, dict):
                    continue
                cells = [str(cel) for cel in (row.get("celulas") or [])]
                row_c = [c for cel in cells for c in cit_mod.ids_in(cel) if c in pool]
                if row_c:
                    tb_cites.extend(c for c in row_c if c not in tb_cites)
                    priority_ids.update(row_c)
                    tb_summary_rows.append(f"{plain(str(row.get('criterio') or ''))}: {' × '.join(plain(x)[:110] for x in cells)}")
            if tb_summary_rows:
                tabelas_prontas.append({"titulo": tb.get("titulo") or "Cotejo Conceitual", "parts": parts_names, "cites": tb_cites})
                rel_lines.append(f"- Tabela comparativa «{plain(str(tb.get('titulo') or 'Cotejo'))}»: {' | '.join(tb_summary_rows[:5])}")

    return {
        "priority_ids": priority_ids,
        "def_ids": def_ids,
        "ident_lines": ident_lines,
        "foco_lines": foco_lines,
        "cards_lines": cards_lines,
        "dimensoes_lines": dimensoes_lines,
        "tax_lines": tax_lines,
        "neo_lines": neo_lines,
        "rel_lines": rel_lines,
        "itens_por_bloco_id": itens_por_bloco_id,
        "itens_por_cid": itens_por_cid,
        "abertura_candidatos": abertura_candidatos,
        "autopesquisa_cids": autopesquisa_cids,
        "tabelas_prontas": tabelas_prontas,
        "blocos_ativos_count": blocos_ativos_count,
        "itens_blocos_total": itens_blocos_total,
    }


def compilar_insumos(
    data: dict[str, Any],
    pool: dict[str, dict[str, Any]],
    *,
    budget: int,
    itens_por_bloco: int = 16,
    _ctx: dict[str, Any] | None = None,
) -> tuple[str, list[str], list[str]]:
    """Organiza todas as análises da pesquisa em mapa temático estruturado para o Planejador Editorial.
    Devolve `(texto_mapa_tematico, ids_selecionados, ids_definicionais)`."""
    ctx = _ctx or _coletar_contexto_estruturado(data, pool, itens_por_bloco=itens_por_bloco)
    lines: list[str] = []

    if ctx["ident_lines"]:
        lines.append("IDENTIDADE CONCEITUAL, SENTIDO E SÍNTESES CONFERIDAS:")
        lines.extend(ctx["ident_lines"])
        lines.append("")

    ab_lines: list[str] = []
    for ab_key, label in _ABERTURA_ROTULOS.items():
        entries = ctx["abertura_candidatos"].get(ab_key) or []
        if entries:
            cites_u = list(dict.fromkeys(c for _txt, cs in entries for c in cs))[:8]
            sample = " | ".join(txt for txt, _cs in entries[:4])
            ab_lines.append(f"- **{label}** (refs: {', '.join(cites_u)}): {sample}")
    if ab_lines:
        lines.append("INSUMOS ATESTADOS PARA FAIXAS DE ABERTURA (ETIMOLOGIA / SINONIMOLOGIA / ANTONIMOLOGIA):")
        lines.extend(ab_lines)
        lines.append("")

    if ctx["foco_lines"]:
        lines.append("FOCO DA PESQUISA E DIRECIONAMENTO DO ORQUESTRADOR:")
        lines.extend(ctx["foco_lines"])
        lines.append("")

    if ctx["cards_lines"]:
        lines.append("CARDS E BLOCOS TEMÁTICOS CONFERIDOS NO DEEP RESEARCH:")
        lines.extend(ctx["cards_lines"])
        lines.append("")

    if ctx["dimensoes_lines"]:
        lines.append("DIMENSÕES TRANSVERSAIS (AGRUPAMENTOS IDEAIS PARA ENUMERAÇÕES CONSCIENCIOLÓGICAS):")
        lines.extend(ctx["dimensoes_lines"])
        lines.append("")

    if ctx["rel_lines"]:
        lines.append("ANÁLISE DE RELAÇÃO, DISTINÇÕES E QUADROS COMPARATIVOS:")
        lines.extend(ctx["rel_lines"])
        lines.append("")

    if ctx["tax_lines"]:
        lines.append("TAXONOMIA EMERGENTE E APORTES SINGULARES DA BASE CANÔNICA:")
        lines.extend(ctx["tax_lines"])
        lines.append("")

    if ctx["neo_lines"]:
        lines.append("NEOLOGIA, LOCUÇÕES, DERIVADOS, TÉCNICAS E TERMOS ASSOCIADOS:")
        lines.extend(ctx["neo_lines"])
        lines.append("")

    selected_ids = _select_diverse_trechos(pool, ctx["priority_ids"], budget)
    def_ids = list(ctx["def_ids"]) or selected_ids[:4]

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
    snippet_chars = 340 if budget >= 150 else 280
    for cid in selected_ids:
        it = pool[cid]
        key = "definicao" if (it.get("pinned") or it.get("formula")) else str(it.get("aspect") or "caracteristicas")
        by_aspect.setdefault(key, []).append(cid)

    lines.append("CATÁLOGO DE TRECHOS DA BASE CANÔNICA AGRUPADOS POR EIXO:")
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

    return "\n".join(lines).strip(), selected_ids, def_ids[:6]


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
        "definicao": ("Fundamentos e Demarcação Conceitual", ("Natureza", "Demarcação")),
        "caracteristicas": ("Propriedades e Dinâmica Constitutiva", ("Caracterologia", "Mecanismo")),
        "atributos": ("Atributos e Mobilização Consciencial", ("Atributologia", "Autolucidez")),
        "contextos": ("Aplicação Paratecnológica e Autopesquisa", ("Paratecnologia", "Autopesquisa")),
        "fenomenos": ("Repercussões Holossomáticas e Efeitos", ("Holossoma", "Efeitologia")),
        "relacoes": ("Interações Conceituais e Interassistência", ("Convergências", "Interassistência")),
        "contrapontos": ("Fronteiras Diagnósticas e Profilaxia", ("Distinção", "Profilaxia")),
        "tipos": ("Tipologia e Modalidades de Expressão", ("Tipologia", "Gradiente")),
    }
    secoes: list[dict[str, Any]] = []
    for asp, cids in sorted(buckets.items(), key=lambda kv: -len(kv[1])):
        if len(secoes) >= n_secoes or len(cids) < 2:
            continue
        sub, epigrafes = titles.get(asp, ("Análise Temática", ("Síntese", "Desdobramento")))
        if len(cids) >= 4:
            pars = [
                {
                    "epigrafe": epigrafes[0],
                    "tipo": "paragrafo",
                    "foco": f"Estabelecer a ideia central de {sub.lower()}.",
                    "blocos_fonte": [],
                    "refs": cids[:3],
                },
                {
                    "epigrafe": epigrafes[1],
                    "tipo": "enumeracao",
                    "foco": f"Enumerar os elementos e desdobramentos documentados em {sub.lower()}.",
                    "blocos_fonte": [],
                    "refs": cids[: min(14, len(cids))],
                },
            ]
        else:
            pars = [
                {
                    "epigrafe": epigrafes[0],
                    "tipo": "paragrafo",
                    "foco": f"Sintetizar {sub.lower()}.",
                    "blocos_fonte": [],
                    "refs": cids[:3],
                }
            ]
        secoes.append({
            "subtitulo": sub,
            "paragrafos": pars,
            "incluir_quadro": False,
            "quadro_foco": "",
            "quadro_refs": [],
        })
    if not secoes:
        secoes.append({
            "subtitulo": "Fundamentos e Implicações Conscienciológicas",
            "paragrafos": [
                {
                    "epigrafe": "Fundamentação",
                    "tipo": "paragrafo",
                    "foco": "Sintetizar os achados centrais da base.",
                    "blocos_fonte": [],
                    "refs": selected_ids[:5],
                }
            ],
            "incluir_quadro": False,
            "quadro_foco": "",
            "quadro_refs": [],
        })
    return {
        "especialidade": especialidade,
        "definologia_refs": def_ids or selected_ids[:3],
        "abertura": [],
        "secoes": secoes,
    }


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
    refs_enum: int = 18,
    ctx: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Garante especialidade real, epígrafes únicas, enumerações com amplo orçamento de `[T#]` e quadro único."""
    by_norm = {norm(c): c for c in candidatas}
    if especialidade_fixa and norm(especialidade_fixa) in by_norm:
        esp = by_norm[norm(especialidade_fixa)]
    else:
        picked = norm(str(raw_plan.get("especialidade") or ""))
        esp = by_norm.get(picked) or candidatas[0]

    valid_def = [str(r).strip() for r in (raw_plan.get("definologia_refs") or []) if str(r).strip() in pool]
    for d in def_ids:
        if d in pool and d not in valid_def:
            valid_def.append(d)
    valid_def = valid_def[:6] or selected_ids[:3]

    # Valida faixas de abertura opcionais (Etimologia, Sinonimologia, Antonimologia)
    clean_abertura: list[dict[str, Any]] = []
    seen_ab: set[str] = set()
    for ab in (raw_plan.get("abertura") or [])[:3]:
        if not isinstance(ab, dict):
            continue
        r_key = norm(str(ab.get("rotulo") or "")).rstrip(".")
        if r_key not in _ABERTURA_ROTULOS or r_key in seen_ab:
            continue
        ab_refs = list(dict.fromkeys(str(r).strip() for r in (ab.get("refs") or []) if str(r).strip() in pool))[:10]
        if not ab_refs and ctx:
            cand_entries = (ctx.get("abertura_candidatos") or {}).get(r_key) or []
            ab_refs = list(dict.fromkeys(c for _t, cs in cand_entries for c in cs if c in pool))[:8]
        if ab_refs:
            seen_ab.add(r_key)
            clean_abertura.append({"rotulo": _ABERTURA_ROTULOS[r_key], "refs": ab_refs})

    if ctx:
        for r_key, r_label in _ABERTURA_ROTULOS.items():
            if r_key in seen_ab:
                continue
            cand_entries = (ctx.get("abertura_candidatos") or {}).get(r_key) or []
            ab_refs = list(dict.fromkeys(c for _t, cs in cand_entries for c in cs if c in pool))[:8]
            if ab_refs:
                seen_ab.add(r_key)
                clean_abertura.append({"rotulo": r_label, "refs": ab_refs})

    used_epigrafes: set[str] = {"definologia", "etimologia", "sinonimologia", "antonimologia"}
    used_subtitulos: set[str] = set()
    reserva_epigrafes = (
        "Fundamentação", "Caracterologia", "Mecanismo", "Propriedades", "Dinâmica", "Criteriologia",
        "Atributologia", "Holossoma", "Parafisiologia", "Distinção", "Convergências", "Teática",
        "Paratecnologia", "Exemplologia", "Autopesquisa", "Questionologia", "Profilaxia", "Cosmoética",
        "Interassistência", "Qualificação", "Evolutividade", "Tipologia", "Casuística", "Parafatos",
        "Efeitologia", "Autolucidez", "Discernimento", "Maxiproéxis", "Grupocarma", "Desassédio",
        "Energossoma", "Mentalsoma", "Paracérebro", "Recin", "Completismo", "Autorreflexão",
        "Homeostase", "Sinergia", "Taxonomia", "Fronteiras", "Terapeuticologia", "Síntese",
    )

    quadro_assigned = False
    clean_secoes: list[dict[str, Any]] = []
    for sec in (raw_plan.get("secoes") or [])[: n_secoes + 2]:
        if not isinstance(sec, dict):
            continue
        sub = re.sub(r"^\s*\d+[.)–—-]\s*", "", plain(str(sec.get("subtitulo") or "")).strip()).strip(".:; ")
        if not sub or norm(sub) in _SUBTITULOS_BANIDOS or norm(sub) in used_subtitulos:
            continue
        clean_pars: list[dict[str, Any]] = []
        for par in (sec.get("paragrafos") or [])[: pars_max + 1]:
            if not isinstance(par, dict):
                continue
            raw_tipo = str(par.get("tipo") or "paragrafo").strip().lower()
            tipo = "enumeracao" if raw_tipo == "enumeracao" else "paragrafo"
            max_r = refs_enum if tipo == "enumeracao" else refs_par
            blocos_f = [
                str(b).strip()
                for b in (par.get("blocos_fonte") or [])
                if str(b).strip()
            ][:6]
            raw_refs = [str(r).strip() for r in (par.get("refs") or []) if str(r).strip() in pool]

            # Enriquece enumerações com citações dos blocos declarados em `blocos_fonte` para não desperdiçar itens
            if tipo == "enumeracao" and ctx and blocos_f:
                itens_blk_map = ctx.get("itens_por_bloco_id") or {}
                for b_id in blocos_f:
                    for line_b in itens_blk_map.get(b_id) or []:
                        for cid_b in cit_mod.ids_in(line_b):
                            if cid_b in pool and cid_b not in raw_refs and len(raw_refs) < max_r:
                                raw_refs.append(cid_b)

            refs = list(dict.fromkeys(raw_refs))[:max_r]
            if not refs:
                continue
            if tipo == "enumeracao" and len(refs) < 2 and len(pool) >= 4:
                # Com apenas 1 trecho curto, só mantém enumeração se o trecho ou bloco tiver múltiplos itens
                has_multi_items = bool(ctx and len((ctx.get("itens_por_cid") or {}).get(refs[0]) or []) >= 2)
                if not has_multi_items and len(str(pool[refs[0]].get("text") or "")) < 260:
                    tipo = "paragrafo"

            ep = _clean_epigrafe(str(par.get("epigrafe") or ""), fallback="Síntese")
            if norm(ep) in _EPIGRAFES_BANIDAS or norm(ep) in used_epigrafes:
                ep = next((cand for cand in reserva_epigrafes if norm(cand) not in used_epigrafes), f"Eixo {len(used_epigrafes)}")
            used_epigrafes.add(norm(ep))
            clean_pars.append({
                "epigrafe": ep,
                "tipo": tipo,
                "foco": plain(str(par.get("foco") or "")).strip()[:280],
                "blocos_fonte": blocos_f,
                "refs": refs,
            })

        if clean_pars:
            inc_q = bool(sec.get("incluir_quadro")) and not quadro_assigned
            q_refs = list(dict.fromkeys(str(r).strip() for r in (sec.get("quadro_refs") or []) if str(r).strip() in pool))[:16]
            if inc_q and not q_refs:
                q_refs = list(dict.fromkeys(r for p in clean_pars for r in p["refs"]))[:12]
            if inc_q and len(q_refs) >= 2:
                quadro_assigned = True
                q_foco = plain(str(sec.get("quadro_foco") or f"Quadro comparativo sobre {sub.lower()}.")).strip()[:240]
            else:
                inc_q = False
                q_foco = ""
                q_refs = []

            used_subtitulos.add(norm(sub))
            clean_secoes.append({
                "subtitulo": sub,
                "paragrafos": clean_pars[:pars_max],
                "incluir_quadro": inc_q,
                "quadro_foco": q_foco,
                "quadro_refs": q_refs,
            })
        if len(clean_secoes) >= n_secoes:
            break

    if not clean_secoes:
        return _fallback_plan(esp, selected_ids, valid_def, pool, n_secoes)

    # Em estudos com tabelas comparativas já calculadas na Relação, garante quadro comparativo se o plano esqueceu
    if not quadro_assigned and ctx and (ctx.get("tabelas_prontas") or []):
        tb0 = ctx["tabelas_prontas"][0]
        tb_cites = [c for c in (tb0.get("cites") or []) if c in pool][:16]
        if len(tb_cites) >= 2:
            target_sec = clean_secoes[min(1, len(clean_secoes) - 1)]
            target_sec["incluir_quadro"] = True
            target_sec["quadro_foco"] = f"Sintetizar o cotejo comparativo «{tb0.get('titulo')}» entre os conceitos."
            target_sec["quadro_refs"] = tb_cites

    return {
        "especialidade": esp,
        "definologia_refs": valid_def,
        "abertura": clean_abertura,
        "secoes": clean_secoes,
    }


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


def _format_insumos_do_lote(
    secoes_lote: list[dict[str, Any]],
    abertura_plan: list[dict[str, Any]],
    ctx: dict[str, Any],
    *,
    is_first_batch: bool,
) -> str:
    """Reúne todos os itens analíticos já conferidos dos Blocos/Taxonomia/Relação pertinentes às seções deste lote."""
    lines: list[str] = []
    if is_first_batch and abertura_plan:
        lines.append("INSUMOS CONFERIDOS PARA AS FAIXAS DE ABERTURA:")
        for ab in abertura_plan:
            r_key = norm(ab["rotulo"])
            for txt, cs in ((ctx.get("abertura_candidatos") or {}).get(r_key) or [])[:6]:
                lines.append(f"- [{ab['rotulo']}] {txt} [{', '.join(cs)}]")
        lines.append("")

    seen_items: set[str] = set()
    batch_items: list[str] = []
    by_blk = ctx.get("itens_por_bloco_id") or {}
    by_cid = ctx.get("itens_por_cid") or {}

    for sec in secoes_lote:
        for par in sec.get("paragrafos") or []:
            for bid in par.get("blocos_fonte") or []:
                for item_str in (by_blk.get(bid) or [])[:24]:
                    if item_str not in seen_items:
                        seen_items.add(item_str)
                        batch_items.append(f"- {item_str}")
            for cid in par.get("refs") or []:
                for item_str in (by_cid.get(cid) or [])[:6]:
                    if item_str not in seen_items:
                        seen_items.add(item_str)
                        batch_items.append(f"- {item_str}")
        for cid in sec.get("quadro_refs") or []:
            for item_str in (by_cid.get(cid) or [])[:4]:
                if item_str not in seen_items:
                    seen_items.add(item_str)
                    batch_items.append(f"- {item_str}")

    if batch_items:
        lines.append("ITENS ANALÍTICOS JÁ CONFERIDOS NO DEEP RESEARCH PARA ESTE LOTE (aproveite-os ao máximo, especialmente nas enumerações):")
        lines.extend(batch_items[:90])
        lines.append("")

    if any(sec.get("incluir_quadro") for sec in secoes_lote) and ctx.get("rel_lines"):
        lines.append("SÍNTESES COMPARATIVAS E DE RELAÇÃO DISPONÍVEIS PARA O QUADRO:")
        lines.extend((ctx.get("rel_lines") or [])[:18])
        lines.append("")

    return "\n".join(lines).strip()


def _resumir_memoria_acumulada(definologia_raw: str, secoes_escritas: list[dict[str, Any]]) -> str:
    """Resumo compacto das teses e epígrafes já redigidas nos lotes anteriores para impedir repetição entre seções."""
    lines: list[str] = []
    if definologia_raw:
        lines.append(f"- Definologia já redigida (NÃO repita esta fórmula): {plain(definologia_raw)[:260]}")
    for idx, sec in enumerate(secoes_escritas, 1):
        if not isinstance(sec, dict):
            continue
        eps: list[str] = []
        for p in sec.get("paragrafos") or []:
            if not isinstance(p, dict):
                continue
            ep = str(p.get("epigrafe") or "").strip()
            enum_n = len(p.get("enumeracao") or [])
            tag = f"{ep} (enumeração: {enum_n} itens)" if enum_n else ep
            if tag:
                eps.append(tag)
        lines.append(f"- Seção {idx} «{sec.get('subtitulo')}» já cobriu: {', '.join(eps)}")
    return "\n".join(lines)


def _conferir_rascunho(
    draft: dict[str, Any],
    plano: dict[str, Any],
    pool: dict[str, dict[str, Any]],
    *,
    model: str,
    cache_mode: str,
    trace: list[dict[str, Any]],
    emit: Callable[..., None] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], str, int]:
    """Aplica a conferência na Decisions API sobre Definologia, Abertura, Parágrafos, Enumerações e Quadros.
    Devolve `(definologia_obj, abertura_conferida, secoes_conferidas, avisos, estado_conferencia, frases_cortadas)`."""
    t_conf = time.perf_counter()
    allowed_all = set(pool)
    texts = {cid: str(it.get("text") or "") for cid, it in pool.items()}

    # 1. Faixas de abertura (Etimologia, Sinonimologia, Antonimologia)
    abertura_jobs: list[tuple[str, str, list[str]]] = []
    seen_ab_out: set[str] = set()
    dropped_count = 0
    for ab_raw in draft.get("abertura") or []:
        if not isinstance(ab_raw, dict):
            continue
        r_key = norm(str(ab_raw.get("rotulo") or "")).rstrip(".")
        if r_key not in _ABERTURA_ROTULOS or r_key in seen_ab_out:
            continue
        rotulo = _ABERTURA_ROTULOS[r_key]
        body_ab = _strip_leading_epigrafe(str(ab_raw.get("texto") or ""), rotulo)
        cleaned_ab, ab_refs, _ = cit_mod.verify(body_ab, allowed_all)
        cleaned_ab = cit_mod.normalize_cite_punctuation(cleaned_ab).strip()
        if cleaned_ab and ab_refs:
            seen_ab_out.add(r_key)
            abertura_jobs.append((rotulo, cleaned_ab, ab_refs))
        elif body_ab:
            dropped_count += 1

    # 2. Unidades lineares: índice 0 = Definologia; demais = unidades das seções (parágrafos curtos ou enumerações)
    raw_def = _strip_leading_epigrafe(str(draft.get("definologia") or ""), "Definologia")
    raw_units: list[dict[str, Any]] = [
        {
            "s_idx": -1,
            "p_idx": 0,
            "subtitulo": "Definologia",
            "epigrafe": "Definologia",
            "body": raw_def,
            "enum_raw": [],
        }
    ]

    draft_secs = draft.get("secoes") or []
    plan_secs = plano.get("secoes") or []
    tabelas_jobs: list[dict[str, Any]] = []
    sec_titles: dict[int, str] = {}

    for s_idx, sec in enumerate(draft_secs):
        if not isinstance(sec, dict):
            continue
        p_sec = plan_secs[s_idx] if s_idx < len(plan_secs) else {}
        sub = plain(str(sec.get("subtitulo") or p_sec.get("subtitulo") or "")).strip().strip(".:; ")
        if not sub:
            continue
        sec_titles[s_idx] = sub
        p_pars = p_sec.get("paragrafos") or []
        for p_idx, par in enumerate(sec.get("paragrafos") or []):
            if not isinstance(par, dict):
                continue
            ep_fallback = p_pars[p_idx]["epigrafe"] if p_idx < len(p_pars) else "Síntese"
            ep = _clean_epigrafe(str(par.get("epigrafe") or ep_fallback), fallback=ep_fallback)
            body = _strip_leading_epigrafe(str(par.get("texto") or ""), ep)
            enum_raw = [x for x in (par.get("enumeracao") or []) if isinstance(x, dict)]
            if body or enum_raw:
                raw_units.append({
                    "s_idx": s_idx,
                    "p_idx": p_idx,
                    "subtitulo": sub,
                    "epigrafe": ep,
                    "body": body,
                    "enum_raw": enum_raw,
                })

        # Quadro comparativo opcional da seção
        tb_linhas = [x for x in (sec.get("tabela_linhas") or []) if isinstance(x, dict)]
        tb_cabs = [plain(str(h)).strip() for h in (sec.get("tabela_cabecalhos") or []) if plain(str(h)).strip()]
        tb_titulo = plain(str(sec.get("tabela_titulo") or "")).strip().strip(".:; ")
        if tb_linhas and len(tb_cabs) >= 3:
            n_cols = len(tb_cabs) - 1
            valid_rows: list[dict[str, Any]] = []
            for r_obj in tb_linhas[:10]:
                crit = plain(str(r_obj.get("criterio") or "")).strip().strip(".:; ")
                raw_cols = [str(c).strip() for c in (r_obj.get("colunas") or [])]
                if not crit or len(raw_cols) != n_cols:
                    continue
                clean_cols: list[str] = []
                row_refs: list[str] = []
                for col_txt in raw_cols:
                    c_clean, c_refs, _ = cit_mod.verify(col_txt, allowed_all)
                    clean_cols.append(cit_mod.normalize_cite_punctuation(c_clean).strip() or "—")
                    for r in c_refs:
                        if r not in row_refs:
                            row_refs.append(r)
                if row_refs:
                    claim_str = f"{crit}: " + " | ".join(
                        f"{tb_cabs[i + 1]}: { cit_mod.CITE_RE.sub('', clean_cols[i]).strip() }"
                        for i in range(n_cols)
                    )
                    valid_rows.append({"criterio": crit, "colunas": clean_cols, "refs": row_refs, "claim": claim_str})
                else:
                    dropped_count += 1
            if len(valid_rows) >= 2:
                tabelas_jobs.append({
                    "s_idx": s_idx,
                    "titulo": tb_titulo or f"Quadro Comparativo — {sub}",
                    "cabecalhos": tb_cabs,
                    "rows": valid_rows,
                })

    # 3. Separa trabalhos de verificação para uma única chamada em lote à Decisions API
    parsed_units: list[list[str]] = []
    factual_jobs: list[tuple[int, int, str, list[str]]] = []
    inherited_jobs: list[tuple[int, int, str, list[str]]] = []
    enum_item_jobs: list[tuple[int, int, str, str, list[str]]] = []
    verdicts: dict[tuple[int, int], tuple[str, str, list[str]]] = {}

    for u_idx, unit in enumerate(raw_units):
        body = unit["body"]
        enum_raw = unit["enum_raw"]

        if u_idx > 0 and enum_raw:
            # Unidade de enumeração: `body` é o enunciado; cada item numerado é conferido individualmente
            parsed_units.append([])
            for e_idx, e_item in enumerate(enum_raw):
                e_tit = _clean_enum_titulo(str(e_item.get("titulo") or ""), fallback=f"Item {e_idx + 1}")
                raw_e_txt = _strip_leading_epigrafe(str(e_item.get("texto") or ""), e_tit)
                raw_e_txt = _LEAD_ENUM_NUM_RE.sub("", raw_e_txt).strip()
                cleaned_e, explicit_e, _ = cit_mod.verify(raw_e_txt, allowed_all)
                clean_no_cite = re.sub(r"\s+([.,;:!?])", r"\1", cit_mod.CITE_RE.sub("", cleaned_e)).strip()
                if clean_no_cite and explicit_e:
                    enum_item_jobs.append((u_idx, e_idx, e_tit, clean_no_cite, explicit_e))
                else:
                    dropped_count += 1
            continue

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
                verdicts[(u_idx, f_idx)] = ("drop", "", [])
                dropped_count += 1

        para_refs = list(dict.fromkeys(r for (ui, _fi, _st, rs) in factual_jobs if ui == u_idx for r in rs))
        if u_idx == 0 and not para_refs and fragments:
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

    tabela_row_jobs: list[tuple[int, int, str, list[str]]] = [
        (t_idx, r_idx, r_obj["claim"], r_obj["refs"])
        for t_idx, tb in enumerate(tabelas_jobs)
        for r_idx, r_obj in enumerate(tb["rows"])
    ]

    batch_inputs: list[tuple[str, list[str]]] = [
        *((f"{sent} [{', '.join(refs)}]", refs) for _ui, _fi, sent, refs in factual_jobs),
        *((f"{sent} [{', '.join(refs)}]", refs) for _ui, _fi, sent, refs in inherited_jobs),
        *((f"{tit}: {txt} [{', '.join(refs)}]", refs) for _ui, _ei, tit, txt, refs in enum_item_jobs),
        *((f"{rot}: { cit_mod.CITE_RE.sub('', txt).strip() } [{', '.join(refs)}]", refs) for rot, txt, refs in abertura_jobs),
        *((f"{claim} [{', '.join(refs)}]", refs) for _ti, _ri, claim, refs in tabela_row_jobs),
    ]
    total_afirmacoes = len(factual_jobs) + len(enum_item_jobs) + len(abertura_jobs) + len(tabela_row_jobs)
    if emit:
        emit(
            "conferencia",
            "running",
            f"Verificando {total_afirmacoes} afirmações/itens citados e {len(inherited_jobs)} pontes na Decisions API…",
            details={
                "verificadas": total_afirmacoes,
                "itensEnumerados": len(enum_item_jobs),
                "pontes": len(inherited_jobs),
            },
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

    c0 = len(factual_jobs)
    c1 = c0 + len(inherited_jobs)
    c2 = c1 + len(enum_item_jobs)
    c3 = c2 + len(abertura_jobs)
    fac_checks = checks[:c0]
    inh_checks = checks[c0:c1]
    enum_checks = checks[c1:c2]
    ab_checks = checks[c2:c3]
    tb_checks = checks[c3:]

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
            unit = raw_units[u_idx]
            notices.append({"secao": unit["subtitulo"], "epigrafe": unit["epigrafe"], "trecho": sent[:180], "status": st_key, "citacoes": refs})
        elif c_keys & evidence.UNCONFIRMED:
            any_unconfirmed = True
            verdicts[(u_idx, f_idx)] = ("indisponivel", sent, refs)
            unit = raw_units[u_idx]
            notices.append({"secao": unit["subtitulo"], "epigrafe": unit["epigrafe"], "trecho": sent[:180], "status": "indisponivel", "citacoes": refs})
        else:
            verdicts[(u_idx, f_idx)] = ("drop", "", [])
            dropped_count += 1

    for (u_idx, f_idx, sent, _refs), chk in zip(inherited_jobs, inh_checks):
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
            verdicts[(u_idx, f_idx)] = ("keep", sent, [])

    # Conferência individual dos itens de cada enumeração
    enum_kept_by_unit: dict[int, list[dict[str, Any]]] = {}
    for (u_idx, _e_idx, e_tit, e_txt, refs), chk in zip(enum_item_jobs, enum_checks):
        c_keys = set(chk["claims"])
        unit = raw_units[u_idx]
        if "contradicao" in c_keys:
            dropped_count += 1
            continue
        if chk["text"]:
            kept_refs = chk["citations"] or refs
            confirmed_any = True
            integrais_count += 1
        elif c_keys & {"parcial", "incerto"}:
            st_key = "parcial" if "parcial" in c_keys else "incerto"
            kept_refs = refs
            confirmed_any = True
            notices.append({
                "secao": unit["subtitulo"],
                "epigrafe": unit["epigrafe"],
                "trecho": f"{e_tit}: {e_txt}"[:180],
                "status": st_key,
                "citacoes": refs,
            })
        elif c_keys & evidence.UNCONFIRMED:
            any_unconfirmed = True
            kept_refs = refs
            notices.append({
                "secao": unit["subtitulo"],
                "epigrafe": unit["epigrafe"],
                "trecho": f"{e_tit}: {e_txt}"[:180],
                "status": "indisponivel",
                "citacoes": refs,
            })
        else:
            dropped_count += 1
            continue

        punct = e_txt[-1] if e_txt[-1] in ".!?;:" else "."
        if punct in ";:":
            punct = "."
        core = e_txt[:-1].rstrip() if e_txt[-1] in ".!?;:" else e_txt
        formatted_item_txt = cit_mod.normalize_cite_punctuation(f"{core} [{', '.join(kept_refs)}]{punct}")
        enum_kept_by_unit.setdefault(u_idx, []).append({
            "titulo": e_tit,
            "texto": formatted_item_txt,
            "citacoes": list(dict.fromkeys(kept_refs)),
        })

    # Conferência das faixas de abertura
    abertura_final: list[dict[str, Any]] = []
    for (rotulo, txt_ab, refs), chk in zip(abertura_jobs, ab_checks):
        c_keys = set(chk["claims"])
        if "contradicao" in c_keys:
            dropped_count += 1
            continue
        if chk["text"]:
            confirmed_any = True
            integrais_count += 1
            abertura_final.append({"rotulo": rotulo, "texto": txt_ab, "citacoes": list(dict.fromkeys(chk["citations"] or refs))})
        elif c_keys & {"parcial", "incerto"}:
            st_key = "parcial" if "parcial" in c_keys else "incerto"
            confirmed_any = True
            notices.append({"secao": "Abertura", "epigrafe": rotulo, "trecho": txt_ab[:180], "status": st_key, "citacoes": refs})
            abertura_final.append({"rotulo": rotulo, "texto": txt_ab, "citacoes": list(dict.fromkeys(refs))})
        elif c_keys & evidence.UNCONFIRMED:
            any_unconfirmed = True
            notices.append({"secao": "Abertura", "epigrafe": rotulo, "trecho": txt_ab[:180], "status": "indisponivel", "citacoes": refs})
            abertura_final.append({"rotulo": rotulo, "texto": txt_ab, "citacoes": list(dict.fromkeys(refs))})
        else:
            dropped_count += 1

    # Conferência das linhas de quadros comparativos
    tb_kept_rows: dict[int, list[dict[str, Any]]] = {}
    for (t_idx, r_idx, _claim, refs), chk in zip(tabela_row_jobs, tb_checks):
        c_keys = set(chk["claims"])
        tb_obj = tabelas_jobs[t_idx]
        row_obj = tb_obj["rows"][r_idx]
        sec_sub = sec_titles.get(tb_obj["s_idx"], "Quadro Comparativo")
        if "contradicao" in c_keys:
            dropped_count += 1
            continue
        if chk["text"]:
            confirmed_any = True
            integrais_count += 1
            tb_kept_rows.setdefault(t_idx, []).append(row_obj)
        elif c_keys & {"parcial", "incerto"}:
            st_key = "parcial" if "parcial" in c_keys else "incerto"
            confirmed_any = True
            notices.append({"secao": sec_sub, "epigrafe": tb_obj["titulo"][:45], "trecho": row_obj["claim"][:180], "status": st_key, "citacoes": refs})
            tb_kept_rows.setdefault(t_idx, []).append(row_obj)
        elif c_keys & evidence.UNCONFIRMED:
            any_unconfirmed = True
            notices.append({"secao": sec_sub, "epigrafe": tb_obj["titulo"][:45], "trecho": row_obj["claim"][:180], "status": "indisponivel", "citacoes": refs})
            tb_kept_rows.setdefault(t_idx, []).append(row_obj)
        else:
            dropped_count += 1

    tabelas_por_secao: dict[int, dict[str, Any]] = {}
    for t_idx, tb_obj in enumerate(tabelas_jobs):
        rows_ok = tb_kept_rows.get(t_idx) or []
        if len(rows_ok) >= 2:
            tb_cites = list(dict.fromkeys(r for r_o in rows_ok for r in r_o["refs"]))
            tabelas_por_secao[tb_obj["s_idx"]] = {
                "titulo": tb_obj["titulo"],
                "cabecalhos": tb_obj["cabecalhos"],
                "linhas": [{"criterio": r_o["criterio"], "colunas": r_o["colunas"]} for r_o in rows_ok],
                "citacoes": tb_cites,
            }

    # 4. Reconstrói parágrafos curtos e enumerações sincronizadas
    rebuilt: list[dict[str, Any] | None] = []
    needs_repair: list[tuple[int, str, list[str]]] = []

    for u_idx, unit in enumerate(raw_units):
        s_idx = unit["s_idx"]
        p_idx = unit["p_idx"]
        sub = unit["subtitulo"]
        ep = unit["epigrafe"]

        if u_idx > 0 and unit["enum_raw"]:
            surviving_enum = enum_kept_by_unit.get(u_idx) or []
            if len(surviving_enum) >= 2:
                lead_clean, lead_cites, _ = cit_mod.verify(unit["body"], allowed_all)
                lead_no_bad_cites = cit_mod.normalize_cite_punctuation(lead_clean).strip()
                enunciado_sync = sincronizar_enunciado_enumeracao(lead_no_bad_cites, len(surviving_enum), ep)
                all_enum_cites = list(dict.fromkeys([
                    *lead_cites,
                    *(r for it_e in surviving_enum for r in it_e["citacoes"]),
                ]))
                rebuilt.append({
                    "s_idx": s_idx,
                    "p_idx": p_idx,
                    "subtitulo": sub,
                    "epigrafe": ep,
                    "texto": enunciado_sync,
                    "citacoes": all_enum_cites,
                    "enumeracao": surviving_enum,
                })
            elif len(surviving_enum) == 1:
                # Se restou apenas 1 item aprovado, converte em parágrafo curto coeso (nunca enumeração de 1 item)
                only = surviving_enum[0]
                folded = f"{only['titulo']}: {only['texto'][:1].lower() + only['texto'][1:]}" if only["texto"] else only["titulo"]
                rebuilt.append({
                    "s_idx": s_idx,
                    "p_idx": p_idx,
                    "subtitulo": sub,
                    "epigrafe": ep,
                    "texto": folded,
                    "citacoes": only["citacoes"],
                })
            else:
                rebuilt.append(None)
            continue

        sents = parsed_units[u_idx]
        kept_pieces: list[str] = []
        para_cites: list[str] = []
        cut_here = False
        for f_idx, _orig in enumerate(sents):
            status, sent_clean, refs = verdicts.get((u_idx, f_idx), ("drop", "", []))
            if status == "drop" or not sent_clean:
                cut_here = True
                continue
            if cut_here and not kept_pieces and _ORPHAN_START_RE.match(sent_clean):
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
                "verificadas": total_afirmacoes,
                "itensEnumerados": len(enum_item_jobs),
                "pontes": len(inherited_jobs),
                "integrais": integrais_count,
                "nuances": len(notices),
                "cortadas": dropped_count,
            },
        )

    # 5. Reparo seletivo em lote único apenas nos parágrafos analíticos que sofreram corte interno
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
                    if 0 <= idx < len(rebuilt) and rebuilt[idx] is not None and not rebuilt[idx].get("enumeracao"):  # type: ignore[union-attr]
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
            "Nenhum parágrafo precisou de reparo — texto aprovado na primeira passada.",
            stage_ms=0,
            details={"reparados": 0, "tentados": 0},
        )

    # 6. Garante a Definologia na abertura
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
        par_payload: dict[str, Any] = {
            "epigrafe": item["epigrafe"],
            "texto": item["texto"],
            "citacoes": item["citacoes"],
        }
        if item.get("enumeracao"):
            par_payload["enumeracao"] = item["enumeracao"]
        slot["paragrafos"].append(par_payload)

    for s_idx, tb_payload in tabelas_por_secao.items():
        if s_idx in sec_map and sec_map[s_idx]["paragrafos"]:
            sec_map[s_idx]["tabela"] = tb_payload

    secoes_finais = [sec_map[k] for k in sorted(sec_map) if sec_map[k]["paragrafos"]]

    if any_unconfirmed and not confirmed_any:
        estado = "indisponivel"
    elif notices or any_unconfirmed:
        estado = "parcial"
    else:
        estado = "conferido"

    return def_obj, abertura_final, secoes_finais, notices, estado, dropped_count


def montar_markdown(
    titulo: str,
    especialidade: str,
    definologia: dict[str, Any],
    secoes: list[dict[str, Any]],
    *,
    abertura: list[dict[str, Any]] | None = None,
) -> str:
    """Versão linear em Markdown conscienciológico com `[T#]`, enumerações numeradas e quadros comparativos."""
    lines = [f"# {titulo}", f"*{especialidade}*", "", f"**Definologia.** {definologia['texto']}", ""]
    for ab in abertura or []:
        rot = str(ab.get("rotulo") or "").strip().rstrip(".")
        txt = str(ab.get("texto") or "").strip()
        if rot and txt:
            lines.append(f"**{rot}.** {txt}")
            lines.append("")
    for idx, sec in enumerate(secoes, 1):
        lines.append(f"## {idx}. {sec['subtitulo']}")
        lines.append("")
        for par in sec["paragrafos"]:
            ep = str(par.get("epigrafe") or "Síntese").strip().rstrip(".")
            lines.append(f"**{ep}.** {par['texto']}")
            enum_items = par.get("enumeracao") or []
            if enum_items:
                lines.append("")
                total_e = len(enum_items)
                for e_idx, it_e in enumerate(enum_items, 1):
                    num_lbl = formatar_numero_item(e_idx, total_e)
                    tit_e = str(it_e.get("titulo") or f"Item {e_idx}").strip().rstrip(":")
                    sep = "" if tit_e.endswith(("?", "!")) else ":"
                    lines.append(f"{num_lbl} **{tit_e}{sep}** {it_e.get('texto') or ''}".strip())
            lines.append("")
        tb = sec.get("tabela")
        if isinstance(tb, dict) and (tb.get("cabecalhos") or []) and (tb.get("linhas") or []):
            cabs = [str(c).replace("|", "/") for c in tb["cabecalhos"]]
            if tb.get("titulo"):
                lines.append(f"### {tb['titulo']}")
                lines.append("")
            lines.append("| " + " | ".join(cabs) + " |")
            lines.append("| " + " | ".join("---" for _ in cabs) + " |")
            for row in tb["linhas"]:
                crit = str(row.get("criterio") or "").replace("|", "/")
                cols = [str(c).replace("|", "/") for c in (row.get("colunas") or [])]
                lines.append("| " + " | ".join([f"**{crit}**", *cols]) + " |")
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

    emit("insumos", "running", "Compilando Base Canônica, Blocos, Dimensões, Taxonomia e demais análises da pesquisa…")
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
    incluir_trechos_ref = bool(params.get("incluirTrechosRef", True))

    esp_fixa = str(params.get("especialidade") or "").strip()
    direcionamento = plain(str(params.get("direcionamento") or "")).strip()[:240]
    cache_mode = "refresh" if params.get("regenerar") else ("use" if st.get("llmCache", True) else "refresh")

    titulo, is_binomio, conceitos = _titulo_artigo(data, res)
    candidatas = especialidades_disponiveis(res)
    ctx = _coletar_contexto_estruturado(data, pool, itens_por_bloco=spec["itens_bloco"])
    mapa_texto, selected_ids, def_ids = compilar_insumos(
        data,
        pool,
        budget=spec["pool"],
        itens_por_bloco=spec["itens_bloco"],
        _ctx=ctx,
    )
    obras_pool = len({str(pool[cid].get("source") or "") for cid in selected_ids if pool[cid].get("source")})
    eixos_labels = [
        line.removeprefix("### Eixo:").strip()
        for line in mapa_texto.splitlines()
        if line.startswith("### Eixo:")
    ]
    blocos_count = int(ctx["blocos_ativos_count"])
    itens_blocos_total = int(ctx["itens_blocos_total"])
    tax_obj = res.get("taxonomia") if isinstance(res.get("taxonomia"), dict) else {}
    tax_count = len((tax_obj.get("grupos") or tax_obj.get("groups") or []))
    singulares_count = len(tax_obj.get("singulares") or [])

    emit(
        "insumos",
        "done",
        f"Insumos compilados: {len(selected_ids)} trechos de {obras_pool} obra(s), {blocos_count} blocos ({itens_blocos_total} itens) e {tax_count} grupo(s) taxonômico(s).",
        stage_ms=round((time.perf_counter() - t_ins) * 1000),
        details={
            "canonTotal": len(pool),
            "selecionados": len(selected_ids),
            "obras": obras_pool,
            "blocosUsados": blocos_count,
            "itensBlocos": itens_blocos_total,
            "taxonomiaUsada": tax_count,
            "singularesUsados": singulares_count,
            "eixos": eixos_labels,
            "definicionais": def_ids[:5],
            "especialidadesCandidatas": candidatas[:5],
        },
    )

    # Ajusta meta de seções de acordo com a massa real da pesquisa
    richness_floor = max(2, len(selected_ids) // 2)
    if ext_key == "completo" and (blocos_count >= 12 or len(selected_ids) >= 120):
        n_secoes = min(12, max(spec["secoes"], min(12, blocos_count // 2 + 3)))
    else:
        n_secoes = min(spec["secoes"], richness_floor)

    acepcao_line = f"Acepção delimitada na pesquisa: {st['acepcao']}\n" if st.get("acepcao") else ""
    binomio_line = (
        f"Natureza da consulta: BINÔMIO / RELAÇÃO entre os conceitos {', '.join(f'«{c}»' for c in conceitos)}. "
        "O artigo, a Definologia e um Quadro Comparativo devem tratar diretamente a interação, convergências, "
        "distinções e complementaridade entre esses conceitos.\n"
        if is_binomio
        else f"Natureza da consulta: conceito «{titulo}».\n"
    )
    esp_instruction = (
        f"Especialidade fixada pelo pesquisador (mantenha exatamente esta): {esp_fixa}\n"
        if esp_fixa and norm(esp_fixa) in {norm(c) for c in candidatas}
        else f"Especialidades reais permitidas (escolha UMA): {', '.join(candidatas[:40])}\n"
    )
    dir_line = (
        f"Direcionamento editorial opcional do pesquisador (atenda apenas no que os trechos sustentarem): «{direcionamento}»\n"
        if direcionamento
        else ""
    )
    autopesq_line = (
        f"AUTOPESQUISA / QUESTIONOLOGIA E TEÁTICA: há base conferida nos blocos práticos/autopesquisa "
        f"(trechos {', '.join(ctx['autopesquisa_cids'][:12])}). Inclua seção ou enumeração dedicada à aplicação teática "
        "e à autopesquisa/questionologia diagnóstica.\n"
        if ctx["autopesquisa_cids"]
        else ""
    )
    exaustivo_line = (
        "COBERTURA PROFUNDA DO DEEP RESEARCH: aproveite ao máximo TODOS os cards/blocos com itens, dimensões transversais, "
        "grupos taxonômicos, aportes singulares, relações, técnicas, exemplologia e valores presentes no mapa temático. "
        "Combine parágrafos curtos e incisivos (1 única ideia central por parágrafo) com enumerações conscienciológicas "
        "completas (de 4 a 15 itens numerados nas seções densas) para absorver amplamente os achados sem repetição.\n"
        if ext_key in ("aprofundado", "completo")
        else (
            "ESTILO CONSCIENCIOLÓGICO: combine parágrafos curtos (1 ideia central por parágrafo) com enumerações "
            "numeradas nos eixos com 3 ou mais itens paralelos.\n"
        )
    )

    plan_user = (
        f"TÍTULO DO ARTIGO: {titulo}\n"
        f"{binomio_line}"
        f"{acepcao_line}"
        f"{esp_instruction}"
        f"META ESTRUTURAL: {n_secoes} seções temáticas, com {spec['pars_min']} a {spec['pars_max']} unidades "
        f"(parágrafos curtos + enumerações numeradas) por seção.\n"
        f"ENFOQUE EDITORIAL: {ENFOQUES[enfoque_key]}\n"
        f"{autopesq_line}"
        f"{exaustivo_line}"
        f"{dir_line}\n"
        f"MAPA TEMÁTICO INTEGRAL DA PESQUISA:\n{mapa_texto}"
    )

    plan_effort = config.effort_for(model, "low" if raw_effort == "low" else "medium")
    t_plan = time.perf_counter()
    emit(
        "plano",
        "running",
        f"Projetando arquitetura de {n_secoes} seções, enumerações conscienciológicas e epígrafes com {model}…",
        details={"model": model, "metaSecoes": n_secoes},
    )
    try:
        raw_plan_str = ms.llm(
            PLAN_SYSTEM,
            plan_user,
            model=model,
            effort=plan_effort,
            verbosity="medium" if ext_key in ("aprofundado", "completo") else "low",
            rag=False,
            trace=trace,
            cache=cache_mode,
            response_schema=PLAN_SCHEMA,
            timeout=180 if ext_key == "completo" else config.LLM_TIMEOUT,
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
        refs_enum=spec["refs_enum"],
        ctx=ctx,
    )
    total_plan_pars = sum(len(s["paragrafos"]) for s in plano["secoes"])
    total_plan_enums = sum(1 for s in plano["secoes"] for p in s["paragrafos"] if p.get("tipo") == "enumeracao")
    emit(
        "plano",
        "done",
        f"Especialidade «{plano['especialidade']}» · {len(plano['secoes'])} seções, {total_plan_pars} unidades ({total_plan_enums} enumerações) planejadas.",
        stage_ms=round((time.perf_counter() - t_plan) * 1000),
        details={
            "especialidade": plano["especialidade"],
            "definologiaRefs": plano["definologia_refs"],
            "abertura": [a["rotulo"] for a in plano.get("abertura") or []],
            "enumeracoesPlanejadas": total_plan_enums,
            "secoes": [
                {
                    "subtitulo": s["subtitulo"],
                    "epigrafes": [
                        f"{p['epigrafe']} (enum.)" if p.get("tipo") == "enumeracao" else p["epigrafe"]
                        for p in s["paragrafos"]
                    ],
                    "refsCount": len({r for p in s["paragrafos"] for r in p["refs"]}),
                }
                for s in plano["secoes"]
            ],
        },
    )

    # Divide as seções em lotes focados para eliminar a compressão de chamada única e preservar riqueza máxima
    lote_size = max(1, spec["lote_secoes"])
    plan_secoes = plano["secoes"]
    batches: list[list[dict[str, Any]]] = [
        plan_secoes[i : i + lote_size]
        for i in range(0, len(plan_secoes), lote_size)
    ]

    effort_pt = {"low": "baixo", "medium": "médio", "high": "alto"}.get(effort, effort)
    t_write = time.perf_counter()
    draft_definologia = ""
    draft_abertura: list[dict[str, Any]] = []
    draft_secoes_all: list[dict[str, Any]] = []
    all_read_cids: set[str] = set()

    for b_idx, batch_secs in enumerate(batches):
        is_first = b_idx == 0
        sec_start = b_idx * lote_size + 1
        sec_end = sec_start + len(batch_secs) - 1
        batch_cids: list[str] = []
        if is_first:
            for r in plano["definologia_refs"]:
                if r not in batch_cids:
                    batch_cids.append(r)
            for ab in plano.get("abertura") or []:
                for r in ab.get("refs") or []:
                    if r not in batch_cids:
                        batch_cids.append(r)
        for sec in batch_secs:
            for par in sec["paragrafos"]:
                for r in par["refs"]:
                    if r not in batch_cids:
                        batch_cids.append(r)
            for r in sec.get("quadro_refs") or []:
                if r not in batch_cids:
                    batch_cids.append(r)

        # Completa o lote com folga moderada de trechos vizinhos relevantes sem inflar desnecessariamente
        folga_teto = min(len(batch_cids) + 12, spec["pool"])
        for extra_cid in selected_ids:
            if len(batch_cids) >= folga_teto:
                break
            if extra_cid not in batch_cids and extra_cid not in all_read_cids:
                batch_cids.append(extra_cid)
        all_read_cids.update(batch_cids)

        insumos_lote = _format_insumos_do_lote(batch_secs, plano.get("abertura") or [], ctx, is_first_batch=is_first)
        memoria_txt = _resumir_memoria_acumulada(draft_definologia, draft_secoes_all) if not is_first else ""
        memoria_block = (
            f"MEMÓRIA EDITORIAL ACUMULADA (seções já redigidas — mantenha continuidade e NÃO repita ideias nem definições abaixo):\n{memoria_txt}\n\n"
            if memoria_txt
            else ""
        )
        insumos_block = f"{insumos_lote}\n\n" if insumos_lote else ""

        lote_plan_payload: dict[str, Any] = (
            {
                "especialidade": plano["especialidade"],
                "definologia_refs": plano["definologia_refs"],
                "abertura": plano.get("abertura") or [],
                "secoes": batch_secs,
            }
            if is_first
            else {"secoes": batch_secs}
        )

        write_user = (
            f"TÍTULO DO ARTIGO: {titulo}\n"
            f"ESPECIALIDADE ESCOLHIDA: {plano['especialidade']}\n"
            f"LOTE DE REDAÇÃO: {b_idx + 1} de {len(batches)} (Seções {sec_start} a {sec_end} de {len(plan_secoes)})\n"
            f"{binomio_line}"
            f"{acepcao_line}"
            f"ENFOQUE EDITORIAL: {ENFOQUES[enfoque_key]}\n"
            f"{exaustivo_line}"
            f"{dir_line}\n"
            f"{memoria_block}"
            f"PLANO DESTE LOTE (respeite subtítulos, `tipo` de cada unidade — parágrafo curto vs. enumeração —, epígrafes e `[T#]`):\n"
            f"{json.dumps(lote_plan_payload, ensure_ascii=False, indent=2)}\n\n"
            f"{insumos_block}"
            f"TEXTO INTEGRAL DOS TRECHOS `[T#]` DISPONÍVEIS NESTE LOTE:\n"
            f"{_format_full_trechos(batch_cids, pool)}"
        )

        batch_subs = " · ".join(s["subtitulo"] for s in batch_secs)
        emit(
            "redacao",
            "running",
            (
                f"Redigindo lote {b_idx + 1}/{len(batches)} ({batch_subs}) com {model} (esforço {effort_pt}, {len(batch_cids)} trechos)…"
                if len(batches) > 1
                else f"Redigindo Definologia, abertura e {total_plan_pars} unidades com {model} (esforço {effort_pt}) sobre {len(batch_cids)} trechos…"
            ),
            details={
                "model": model,
                "effort": effort,
                "loteAtual": b_idx + 1,
                "totalLotes": len(batches),
                "trechosLidos": len(all_read_cids),
                "paragrafosAlvo": total_plan_pars + 1,
            },
        )

        raw_write_str = ms.llm(
            WRITE_SYSTEM,
            write_user,
            model=model,
            effort=effort,
            verbosity="high" if ext_key in ("padrao", "aprofundado", "completo") else "medium",
            rag=False,
            trace=trace,
            cache=cache_mode,
            response_schema=WRITE_SCHEMA if is_first else WRITE_BATCH_SCHEMA,
            timeout=240 if ext_key in ("aprofundado", "completo") else config.LLM_TIMEOUT,
        )
        try:
            batch_draft = json.loads(raw_write_str or "{}")
        except ValueError as exc:
            raise ArtigoIndisponivel("O modelo devolveu uma estrutura inválida ao redigir o artigo.") from exc

        if is_first:
            draft_definologia = str(batch_draft.get("definologia") or "")
            draft_abertura = [x for x in (batch_draft.get("abertura") or []) if isinstance(x, dict)]
        batch_out_secs = [x for x in (batch_draft.get("secoes") or []) if isinstance(x, dict)]
        for local_i, p_sec in enumerate(batch_secs):
            if local_i < len(batch_out_secs):
                sec_item = dict(batch_out_secs[local_i])
                sec_item["subtitulo"] = p_sec["subtitulo"]
                draft_secoes_all.append(sec_item)

    draft = {
        "definologia": draft_definologia,
        "abertura": draft_abertura,
        "secoes": draft_secoes_all,
    }

    draft_pars = 1 + sum(len(s.get("paragrafos") or []) for s in draft_secoes_all)
    draft_enums = sum(
        1
        for s in draft_secoes_all
        for p in (s.get("paragrafos") or [])
        if isinstance(p, dict) and (p.get("enumeracao") or [])
    )
    draft_words = (
        len(plain(draft_definologia).split())
        + sum(len(plain(str(a.get("texto") or "")).split()) for a in draft_abertura)
        + sum(
            len(plain(str(p.get("texto") or "")).split())
            + sum(
                len(plain(str(it_e.get("titulo") or "")).split()) + len(plain(str(it_e.get("texto") or "")).split())
                for it_e in (p.get("enumeracao") or [])
                if isinstance(it_e, dict)
            )
            for s in draft_secoes_all
            for p in (s.get("paragrafos") or [])
            if isinstance(p, dict)
        )
    )
    emit(
        "redacao",
        "done",
        f"Rascunho concluído em {len(batches)} lote(s): {len(draft_secoes_all)} seções, {draft_pars} unidades ({draft_enums} enumerações) e ~{draft_words} palavras.",
        stage_ms=round((time.perf_counter() - t_write) * 1000),
        details={
            "secoes": len(draft_secoes_all),
            "paragrafos": draft_pars,
            "enumeracoes": draft_enums,
            "lotes": len(batches),
            "palavras": draft_words,
            "trechosLidos": len(all_read_cids),
            "model": model,
            "effort": effort,
        },
    )

    definologia_obj, abertura_final, secoes_finais, avisos, estado_conf, cortadas = _conferir_rascunho(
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
    for ab in abertura_final:
        for r in ab["citacoes"]:
            if r not in all_cited:
                all_cited.append(r)
    for sec in secoes_finais:
        for par in sec["paragrafos"]:
            for r in par["citacoes"]:
                if r not in all_cited:
                    all_cited.append(r)
        tb = sec.get("tabela")
        if isinstance(tb, dict):
            for r in tb.get("citacoes") or []:
                if r not in all_cited:
                    all_cited.append(r)

    bib_map = {cid: formatar_citacao_bibliografica(pool[cid]) for cid in all_cited if cid in pool}
    referencias = montar_referencias_corpus(all_cited, pool)
    md = montar_markdown(titulo, plano["especialidade"], definologia_obj, secoes_finais, abertura=abertura_final)

    llm_cost = sum(config.usage_cost(t["model"], t, one_call=True) for t in trace)
    from . import mainserver_telemetria as telemetria

    dec_usage = telemetria.decisions_usage(telemetria.snapshot_decisions(decisions))
    dec_cost = config.usage_cost(config.DECISIONS_MODEL, dec_usage) if dec_usage.get("calls") else 0.0

    total_pars = 1 + sum(len(s["paragrafos"]) for s in secoes_finais)
    total_enums = sum(1 for s in secoes_finais for p in s["paragrafos"] if p.get("enumeracao"))
    total_enum_items = sum(len(p.get("enumeracao") or []) for s in secoes_finais for p in s["paragrafos"])
    total_tabelas = sum(1 for s in secoes_finais if s.get("tabela"))
    palavras = len(plain(cit_mod.CITE_RE.sub("", md)).split())
    obras_citadas = len({bib_map[c]["obra"] for c in bib_map if bib_map[c]["obra"]})

    artigo_payload: dict[str, Any] = {
        "titulo": titulo,
        "especialidade": plano["especialidade"],
        "binomio": is_binomio,
        "definologia": definologia_obj,
        **({"abertura": abertura_final} if abertura_final else {}),
        "secoes": secoes_finais,
        "markdown": md,
        "citacoes": all_cited,
        "citacoesBibliografia": bib_map,
        "referencias": referencias,
        "estadoConferencia": estado_conf,
        "avisosConferencia": avisos,
        "especialidadesDisponiveis": candidatas[:45],
        "params": {
            "model": model,
            "effort": effort,
            "extensao": ext_key,
            "enfoque": enfoque_key,
            "especialidade": esp_fixa,
            "direcionamento": direcionamento,
            "citacaoWord": citacao_word,
            "incluirTrechosRef": incluir_trechos_ref,
        },
        "stats": {
            "secoes": len(secoes_finais),
            "paragrafos": total_pars,
            "enumeracoes": total_enums,
            "itensEnumerados": total_enum_items,
            "tabelas": total_tabelas,
            "lotesRedacao": len(batches),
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
