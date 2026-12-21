"""O contrato do resultado da pesquisa: os tipos do `result` que o backend grava e a tela lê.

É a fonte única dos tipos: `tools/exportar_registro.py` gera deles `frontend/src/lib/resultado.gerado.ts`
(`resultado_ts`), e um teste confere que o arquivo está em dia. Outro teste roda a pesquisa offline e confere o
resultado contra `ResearchResult` (`conferir`): uma chave nova que o backend grave sem declarar aqui faz o teste falhar.

Para mudar o formato do resultado: mude a classe aqui, rode `python -m tools.exportar_registro` e ajuste a tela.

As convenções do arquivo, que o gerador lê no código-fonte:
- uma `TypedDict` vira `interface`; `NotRequired[...]` vira o campo opcional (`campo?:`);
- `float` vira `number`, `Any` vira `unknown`; um `dict` com chave que não é `str` vira `Partial<Record<…>>`;
- a linha `#:` antes de um campo, de um tipo ou de um apelido vira o comentário `/** … */` da tela;
- uma `TypedDict` na forma funcional (`X = TypedDict("X", {...})`) serve para chave que é palavra reservada;
- `EXTERNOS` são tipos da tela fora do resultado (importados no arquivo gerado); `ABERTOS`, as classes que aceitam
  chaves além das declaradas.
"""
from __future__ import annotations

import ast
import types
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict, Union, get_args, get_origin, get_type_hints

RESULTADO_TS = "frontend/src/lib/resultado.gerado.ts"

# tipos da tela usados no resultado e declarados fora dele: o nome e o módulo de onde o arquivo gerado os importa
EXTERNOS = {"CardUsage": "./audit", "TechniqueInventory": "./types/inventory"}
CardUsage = dict[str, Any]
TechniqueInventory = dict[str, Any]

# classes que aceitam chaves além das declaradas (`[k: string]: unknown`)
ABERTOS = frozenset({"BlocoMeta"})


InterMacroDomain = Literal["conscienciologia", "direito_etica", "filosofia", "psicologia_mente", "neuro_saude", "ciencias_sociais", "educacao", "espiritualidade", "ciencias_exatas_sistemas", "artes_linguagem", "interdisciplinar"]

MultiMode = Literal["single", "each", "relation"]

GlossaryMode = Literal["off", "canonical", "full"]

#: Parágrafos em que os conceitos aparecem juntos e a síntese da relação entre eles.
OrchTab = Literal["terminologia", "neologia", "familia", "compreensao", "interrelacoes", "semantica", "vitrines", "perguntas", "blocos"]

#: A nota da IA para o trecho: dada, recusada pela Decisions ou indisponível (a Decisions fora do ar).
RatingStatus = Literal["avaliado", "recusado", "indisponivel"]

ThesaurusKind = Literal["expansion", "alias", "variant", "synonym", "prefixed", "compound"]


class Meta(TypedDict):
    key: str
    label: str
    value: str


class LexicalItem(TypedDict):
    id: str
    rank: float
    row: float
    title: str
    text: str
    trimmed: bool
    score: float
    link: NotRequired[str | None]
    #: Consulta com vários conceitos: a que conceito o trecho pertence.
    part: NotRequired[str]
    meta: list[Meta]
    #: O ID nativo do registro no corpus (`metadata.id`); sem ele, `row` só identifica o trecho na mesma revisão.
    recordId: NotRequired[str]
    #: Enciclopédia (Seleta): o verbete do bloco (`metadata.entry_id`) e a seção dele (`metadata.kind`).
    entryId: NotRequired[str]
    kind: NotRequired[str]
    #: Léxica expandida: a forma que trouxe o parágrafo e de onde veio (thesaurus, sinonimo, semantic).
    form: NotRequired[str]
    via: NotRequired[str]
    contextRows: NotRequired[list[float]]
    leadRow: NotRequired[float]
    #: Texto do enunciado da listagem quando o trecho é item dela (`list_intro_text` ou `leadRow != row`).
    leadText: NotRequired[str]
    #: Marcações estruturais e discursivas do corpus (`metadata.continuity`, `dependency`, `paragraph_role`, `question`).
    continuity: NotRequired[str]
    dependency: NotRequired[str]
    paragraphRole: NotRequired[str]
    question: NotRequired[str]
    #: A nota da IA normalizada pela maior (0–1; null sem nota) e o estado dela.
    relevance: NotRequired[float | None]
    ratingStatus: NotRequired[RatingStatus]
    #: A probabilidade de cada aspecto (definição, características…), dada pela mesma nota da IA.
    aspects: NotRequired[dict[str, float]]


class LexicalSource(TypedDict):
    indexId: str
    code: str
    label: str
    total: float
    shown: float
    items: list[LexicalItem]
    #: Reserva do "Mostrar mais".
    more: NotRequired[list[LexicalItem]]
    #: Consulta com vários conceitos: total de parágrafos de cada conceito nesta obra.
    partTotals: NotRequired[dict[str, float]]


#: A camada da unidade no índice semântico: L0 é parte de um parágrafo, L1 o parágrafo ou item inteiro, L2 parágrafos
#: consecutivos (uma seção de verbete, uma janela de diálogo).
UnitLayer = Literal["L0", "L1", "L2"]


class UnitSpan(TypedDict):
    #: O número do parágrafo na obra.
    row: float
    #: O recorte do parágrafo, em code points (os índices de string do Python): `start` incluído, `end` não.
    start: float
    end: float


class UnitContextPart(TypedDict):
    row: NotRequired[float]
    #: Até 600 caracteres, com a marcação do corpus.
    text: str


class UnitContext(TypedDict):
    #: A Definologia do verbete ou da seção.
    definition: NotRequired[UnitContextPart]
    #: O enunciado da lista a que o item pertence.
    intro: NotRequired[UnitContextPart]
    #: O subtítulo ou grupo dentro da lista.
    group: NotRequired[UnitContextPart]
    #: A pergunta, quando o trecho é a resposta.
    question: NotRequired[UnitContextPart]
    #: A resposta, quando o trecho é a pergunta.
    answer: NotRequired[UnitContextPart]


class SemanticItem(TypedDict):
    indexId: str
    source: str
    title: str
    text: str
    score: float
    semanticScore: float
    meta: list[Meta]
    #: ID nativo do parágrafo citado do EC-ALL.
    recordId: NotRequired[str]
    #: O número do parágrafo na obra (null se o MainServer não o deu).
    row: NotRequired[float | None]
    contextRows: NotRequired[list[float]]
    leadRow: NotRequired[float]
    leadText: NotRequired[str]
    relevance: NotRequired[float | None]
    ratingStatus: NotRequired[RatingStatus]
    unitLayer: NotRequired[UnitLayer]
    #: Os parágrafos da unidade na ordem do texto (L2: um por parágrafo, o texto os junta com uma linha em branco).
    unitSpans: NotRequired[list[UnitSpan]]
    unitContext: NotRequired[UnitContext]


class CardReview(TypedDict):
    status: Literal["aprovado", "refeito", "apontado", "falhou"]
    motivo: NotRequired[str]
    instrucao: NotRequired[str]
    error: NotRequired[str]


class CardRun(TypedDict):
    """O registro de um card na pesquisa (result.cardRuns, «conceito::card»)."""
    categoria: NotRequired[str]
    status: NotRequired[str]
    ms: NotRequired[float]
    error: NotRequired[str]
    alerts: NotRequired[list[str]]
    review: NotRequired[CardReview]


class InterAreaBlockAutores(TypedDict):
    nome: str
    contribuicao: str
    fonte: NotRequired[str]


class InterAreaBlockObras(TypedDict):
    titulo: str
    ano: str
    fonte: NotRequired[str]


class InterAreaBlockCitacoes(TypedDict):
    texto: str
    autor: str
    obra_ano: str
    fonte: NotRequired[str]
    localizador: NotRequired[str]


class InterAreaBlock(TypedDict):
    area: str
    eixo: NotRequired[str]
    macrodominio: NotRequired[InterMacroDomain | str]
    equivalente: NotRequired[str]
    sintese: NotRequired[str]
    conceitos_analogos: str
    aproximacoes: str
    distincoes: str
    autores: list[InterAreaBlockAutores]
    obras: list[InterAreaBlockObras]
    citacoes: list[InterAreaBlockCitacoes]
    pontes: NotRequired[str]


class ModuleResultBridge(TypedDict):
    read: str
    nature: str
    kind: NotRequired[Literal["bridge", "expansion"]]


class ModuleResult(TypedDict):
    label: str
    content: str
    error: str | None
    ms: float
    scope: NotRequired[str]
    paragraphs: NotRequired[float]
    #: Termos Associados ampliados para o corpus inteiro a pedido.
    wide: NotRequired[bool]
    #: Poucos candidatos nas obras selecionadas: vale oferecer ampliar.
    few: NotRequired[bool]
    #: Termos Associados: candidatos seguintes, sem descrição (o "Mostrar mais").
    contentMore: NotRequired[str]
    #: Termos Associados (desde a 1.4.143): termo → as chaves dos trechos dos encontrados que o trazem ([T#] ou «r<i>»).
    hits: NotRequired[dict[str, list[str]]]
    #: Trechos [T#] citados no texto (já conferidos pelo backend).
    citations: NotRequired[list[str]]
    #: Terminologia (1.4.161): neologismo ou sigla — o que o card leu no lugar do termo (o equivalente na língua comum
    #: ou a forma por extenso da sigla).
    bridge: NotRequired[ModuleResultBridge]
    #: Trechos da base canônica apontados ao card como os mais pertinentes ao seu aspecto; com `thematic`, a base
    #: temática que ele leu (além dos fixos).
    focus: NotRequired[list[str]]
    #: O card leu só a sua base temática (triagem), não a base canônica inteira.
    thematic: NotRequired[bool]
    #: A base temática foi completada com trechos logo abaixo do corte do card.
    thematicWeak: NotRequired[bool]
    #: Refeito pela revisão do Orquestrador com a base temática ampliada (o corte da canônica).
    widened: NotRequired[bool]
    #: Citações a números inexistentes, retiradas do texto.
    citationsRemoved: NotRequired[float]
    #: Citações cujo trecho não sustenta a frase.
    citationsWeak: NotRequired[float]
    #: Seção não redigida por falta de evidência no corpus (no lugar do texto).
    note: NotRequired[str]
    #: O veredito da revisão do Orquestrador (1.4.205).
    review: NotRequired[CardReview]
    #: As conferências do card (vazio, sem citação, base insuficiente, repete:<card>…).
    alerts: NotRequired[list[str]]
    #: Com o aviso: até 3 itens de interpretação editorial (acervo CONSTECA, sem citações), no formato do card.
    editorial: NotRequired[str]
    #: Relações Interdisciplinares: blocos completos por área (com citações, autores e obras).
    interAreas: NotRequired[list[InterAreaBlock]]
    #: Relações Interdisciplinares: se a pesquisa utilizou busca web via Responses API.
    webSearch: NotRequired[bool]
    #: Sinonimologia: como escolheu a base («formas») e quantos sinônimos nomeou.
    selection: NotRequired[str]
    named: NotRequired[float]
    #: Termos Associados: os itens (termo, sinônimos, descrição, coocorrências), os sinônimos do termo e os
    #: candidatos que concorreram.
    items: NotRequired[list[dict[str, Any]]]
    rootSynonyms: NotRequired[list[str]]
    candidates: NotRequired[list[dict[str, Any]]]


class Citation(TypedDict):
    """Trecho do corpus citado como [T#] nos textos gerados."""
    id: str
    source: str
    indexId: NotRequired[str]
    #: A revisão do corpus em que o trecho foi lido (`corpusFingerprint`): o entorno só abre na mesma revisão.
    corpusRevision: NotRequired[str | None]
    #: O ID nativo do registro, quando o corpus o tem.
    recordId: NotRequired[str]
    #: A outra base que completou o texto do trecho (na Seleta, a Verbetoteca); a posição segue a do trecho.
    complemento: NotRequired[str]
    excerptHash: NotRequired[str]
    researchId: NotRequired[str]
    #: Número do parágrafo na obra; nos livros, «402:0-398» (o parágrafo e o pedaço citado).
    row: NotRequired[float | str | None]
    title: str
    page: NotRequired[str]
    number: NotRequired[str]
    text: str
    trimmed: NotRequired[bool]
    contextRows: NotRequired[list[float]]
    leadRow: NotRequired[float]


class Definologia(TypedDict):
    fonte: str
    verbete: str
    especialidade: str
    tema: str
    autor: str
    numero: str
    data: str
    link: str
    text: str
    indexId: NotRequired[str]
    entryId: NotRequired[str]


class SuggestedEntry(TypedDict):
    id: str
    title: str
    definition: str
    area: str
    theme: str
    author: str
    date: str
    number: str
    link: str
    exemplologia: str
    emphatic: str
    questionologia: str
    fatologia: str
    parafatologia: str
    argumentologia: str
    score: float
    by: list[str]
    #: A forma do léxico que trouxe o verbete (o termo, uma forma do Thesaurus ou um sinônimo); sem ela, a semântica.
    form: NotRequired[str]
    #: Proveniência do complemento em pesquisas salvas que usaram uma base separada.
    complemento: NotRequired[str]


class SelectedThought(TypedDict):
    id: str
    title: str
    text: str
    page: str
    number: str
    score: float
    by: list[str]
    #: A forma do léxico que trouxe a pensata; sem ela, a busca semântica.
    form: NotRequired[str]


class GlossaryInfoPrimaryOpcao1(TypedDict):
    text: str
    source: str
    citation: str


class GlossaryInfoCheck(TypedDict):
    status: Literal["confirmed", "rejected", "unchecked"]
    checked: float
    support: float


class GlossaryInfoParts(TypedDict):
    term: str
    primary: GlossaryInfoPrimaryOpcao1 | None


class GlossaryInfo(TypedDict):
    """Sentido técnico do glossário do MainServer, já filtrado pelo modo e conferido com o corpus."""
    found: bool
    matchedTerm: str
    context: str
    source: str
    relatedTerms: list[str]
    #: A definição que o card mostra (a principal); `context` traz também as alternativas, com as citações.
    primary: NotRequired[GlossaryInfoPrimaryOpcao1 | None]
    mode: NotRequired[GlossaryMode]
    #: canonica | ia | contextual
    kind: NotRequired[str]
    #: Entrada da IA, deixada de fora em «Só canônicas».
    filtered: NotRequired[bool]
    check: NotRequired[GlossaryInfoCheck]
    #: A definição que o corpus não sustentou (fora do sentido e do dossiê).
    rejected: NotRequired[str]
    #: A versão e a edição do glossário do MainServer, e se a definição confere literalmente com a fonte.
    version: NotRequired[str | None]
    release: NotRequired[str | None]
    literalVerified: NotRequired[bool]
    #: As definições do glossário para o termo e os metadados da fonte, como o MainServer os devolve.
    definitions: NotRequired[list[Any]]
    sourceMetadata: NotRequired[dict[str, Any]]
    #: Consulta com vários conceitos: a definição literal de cada conceito (o card Definologia da relação).
    parts: NotRequired[list[GlossaryInfoParts]]


class CorpusSenseItem(TypedDict):
    indexId: str
    source: str
    title: str
    page: str
    text: str
    via: Literal["lexical", "semantic"]
    defines: float
    level: float
    #: O número do parágrafo na obra.
    row: NotRequired[float | None]
    #: O número do verbete ou da pensata e a data, quando a obra os tem.
    number: NotRequired[str]
    date: NotRequired[str]


class CorpusSense(TypedDict):
    items: list[CorpusSenseItem]
    more: NotRequired[list[CorpusSenseItem]]
    evaluated: float
    definers: float
    error: NotRequired[str]


class NeoParagraph(TypedDict):
    """Aba Neologia (1.4.135): o termo dentro do corpus."""
    indexId: str
    source: str
    title: NotRequired[str]
    page: NotRequired[str]
    number: NotRequired[str]
    row: NotRequired[float | str | None]
    date: NotRequired[str]
    author: NotRequired[str]
    text: str
    cid: NotRequired[str]


class NeoChronoRow(TypedDict):
    """`outsideCanon` (1.4.197): o primeiro parágrafo da obra não está na base canônica; a linha vem sem `text`."""
    indexId: str
    source: str
    title: NotRequired[str]
    page: NotRequired[str]
    number: NotRequired[str]
    row: NotRequired[float | str | None]
    date: NotRequired[str]
    author: NotRequired[str]
    cid: NotRequired[str]
    text: NotRequired[str]
    docs: float
    year: float | None
    edition: NotRequired[str]
    outsideCanon: NotRequired[bool]


class NeoDefinition(NeoParagraph):
    """`trait` (1.4.146): explica o essencial, mas não é a definição canônica (pensata, traço do conceito). */ /**
    `synth` e `excerpt` (1.4.152): a síntese do que o conceito é e o trecho do parágrafo que o define (da IA,
    conferido no parágrafo)."""
    verbete: NotRequired[bool]
    level: NotRequired[float]
    defines: NotRequired[float]
    trait: NotRequired[bool]
    synth: NotRequired[str]
    excerpt: NotRequired[str]


class NeoLocution(TypedDict):
    """`hits`: as chaves dos trechos dos encontrados da pesquisa com a forma ([T#] na base canônica, «r<i>» em
    canon.rated), desde a 1.4.142; `gloss`: a frase da IA sobre o que a expressão é."""
    form: str
    docs: float
    via: list[Literal["verbete", "tesauro", "corpus"]]
    group: str
    hits: NotRequired[list[str]]
    gloss: NotRequired[str]
    polarity: NotRequired[Literal["homeostatico", "nosografico", "neutro"]]


class NeoDerived(TypedDict):
    form: str
    term: str
    docs: float
    kind: str
    prefixes: list[str]
    suffix: NotRequired[str | None]
    year: NotRequired[float]
    firstSource: NotRequired[str]
    hits: NotRequired[list[str]]
    gloss: NotRequired[str]
    polarity: NotRequired[Literal["homeostatico", "nosografico", "neutro"]]


class NeologiaSpellings(TypedDict):
    form: str
    kind: Literal["termo", "flexão", "sigla", "expansão"]
    docs: float
    hits: NotRequired[list[str]]
    gloss: NotRequired[str]


class NeologiaDefChronology(NeoChronoRow):
    verbete: NotRequired[bool]


class NeologiaLocutionsGroups(TypedDict):
    key: str
    label: str
    items: list[NeoLocution]


class NeologiaLocutions(TypedDict):
    groups: list[NeologiaLocutionsGroups]
    scanned: float
    total: float


class NeologiaVerbete(TypedDict):
    verbete: NotRequired[str]
    numero: NotRequired[str]
    data: NotRequired[str]
    autor: NotRequired[str]
    especialidade: NotRequired[str]
    link: NotRequired[str]


class NeologiaEtymology(TypedDict):
    """O card Etimologia da Neologia: o texto com as citações conferidas, ou a nota de por que não há texto."""
    content: str
    error: NotRequired[str | None]
    ms: NotRequired[float]
    note: NotRequired[str]
    #: Os números [T#] citados e quantos saíram (inexistentes; sem sustentação no trecho).
    citations: NotRequired[list[str]]
    citationsRemoved: NotRequired[float]
    citationsWeak: NotRequired[float]


class Neologia(TypedDict):
    term: str
    nature: NotRequired[Literal["comum", "neologismo", "locucao", ""]]
    neossinonimo: NotRequired[str]
    forms: NotRequired[list[str]]
    #: O termo, as flexões, as siglas e as expansões (Thesaurus), com acento.
    spellings: NotRequired[list[NeologiaSpellings]]
    chronology: NotRequired[list[NeoChronoRow]]
    #: Cronologia das Definições (1.4.144): as obras com parágrafos que definem o termo; `docs` = definições na obra.
    defChronology: NotRequired[list[NeologiaDefChronology]]
    locutions: NotRequired[NeologiaLocutions]
    derived: NotRequired[list[NeoDerived]]
    definitions: NotRequired[list[NeoDefinition]]
    verbete: NotRequired[NeologiaVerbete]
    root: NotRequired[str]
    etymology: NotRequired[NeologiaEtymology]
    ms: NotRequired[float]
    error: NotRequired[str]


class PartResultFieldSynonyms(TypedDict):
    form: str
    docs: float
    reason: NotRequired[str]


class PartResult(TypedDict):
    """Um dos conceitos de uma consulta com vários («Paradireito e Cosmoética»): o que a pesquisa única tem em
    blocos/modules."""
    term: str
    #: Formas do Thesaurus (variantes, siglas, expansões) que o funil do conceito leu.
    funnelForms: NotRequired[list[str]]
    #: Os sinônimos de mesmo sentido que a base do conceito leu (estudando a ideia).
    fieldSynonyms: NotRequired[list[PartResultFieldSynonyms]]
    glossary: NotRequired[GlossaryInfo]
    definologia: NotRequired[Definologia | None]
    #: Aviso no lugar da compreensão (sem evidência para redigi-la).
    aviso: NotRequired[str]
    modules: dict[str, ModuleResult]
    neologia: NotRequired[Neologia]
    #: Pesquisa só da relação: o orquestrador deixou o conceito fora da Terminologia.
    skipped: NotRequired[bool]
    error: NotRequired[str]
    reading: NotRequired[Reading]
    canon: NotRequired[CanonBase]
    #: 1.5.003: o Sentido que os cards deste conceito leram (card da Visão geral).
    sense: NotRequired[SenseInfo]


class CanonItem(TypedDict):
    """Um trecho da base canônica: o que todos os cards sobre o conceito leram."""
    id: str
    source: str
    indexId: str
    title: str
    page: str
    number: str
    text: str
    trimmed: NotRequired[bool]
    #: Nota da IA (1–5); null sem nota (Decisions API indisponível).
    level: NotRequired[float | None]
    #: Nota contínua da IA, de 0 a 10 (média dos 5 níveis pela probabilidade); pesquisas antigas não têm.
    score: NotRequired[float]
    #: Aspecto do conceito que o trecho aborda (definicao, caracteristicas…).
    aspect: NotRequired[str]
    #: De onde veio: lexical, thesaurus, semantic, verbete ou glossary.
    via: NotRequired[str]
    #: Camada do léxico do trecho além do núcleo: familia ou vizinhanca; na base da relação, relacao ou definicao.
    layer: NotRequired[str]
    #: Base da relação: o conceito de que o trecho (o verbete, a definição) trata.
    concept: NotRequired[str]
    #: Base da relação: verbete da Enciclopédia cujo título reúne os conceitos (concorre com nota).
    pair: NotRequired[bool]
    #: «Cada um»: o trecho está na canônica de mais de um conceito (um número só); os conceitos, em ordem.
    concepts: NotRequired[list[str]]
    #: A forma do léxico que trouxe o trecho (o termo, uma variante, uma prefixada…); pesquisas antigas não têm.
    form: NotRequired[str]
    #: Veio de abaixo dos avaliados pelo BM25, por trazer sinal de definição.
    deep: NotRequired[bool]
    #: Verbete ou definição literal do glossário: entra fixo, antes dos demais.
    pinned: NotRequired[bool]
    #: Fórmula «Termo: …» do termo pesquisado: vaga reservada, logo após os fixos, com qualquer nota.
    formula: NotRequired[bool]
    link: NotRequired[str]
    #: Cards em cuja base temática o trecho entrou (a triagem; a chave gravada segue `blocks`).
    blocks: NotRequired[list[str]]
    #: Veio do reforço semântico da base temática que ficou sem trechos (o card dela).
    reinforced: NotRequired[str]
    #: Nota da triagem (0–10) de cada card para este trecho.
    blockScores: NotRequired[dict[str, float]]
    contextRows: NotRequired[list[float]]
    leadRow: NotRequired[float]
    #: O número do parágrafo na obra (como em Citation) e o estado da nota da IA.
    row: NotRequired[float | str | None]
    ratingStatus: NotRequired[RatingStatus]


class RatedItemOpcao1(TypedDict):
    status: Literal["base"]
    ref: str


class RatedItemOpcao2TwinOut(TypedDict):
    source: str
    title: str


class RatedItemOpcao2(TypedDict):
    status: Literal["abaixo", "repetido", "fora"]
    twin: NotRequired[str]
    twinOut: NotRequired[RatedItemOpcao2TwinOut]
    source: str
    indexId: str
    title: str
    page: str
    number: str
    text: str
    trimmed: NotRequired[bool]
    #: Nota da IA (1–5); null sem nota (Decisions API indisponível).
    level: NotRequired[float | None]
    #: Nota contínua da IA, de 0 a 10 (média dos 5 níveis pela probabilidade); pesquisas antigas não têm.
    score: NotRequired[float]
    #: Aspecto do conceito que o trecho aborda (definicao, caracteristicas…).
    aspect: NotRequired[str]
    #: De onde veio: lexical, thesaurus, semantic, verbete ou glossary.
    via: NotRequired[str]
    #: Camada do léxico do trecho além do núcleo: familia ou vizinhanca; na base da relação, relacao ou definicao.
    layer: NotRequired[str]
    #: Base da relação: o conceito de que o trecho (o verbete, a definição) trata.
    concept: NotRequired[str]
    #: Base da relação: verbete da Enciclopédia cujo título reúne os conceitos (concorre com nota).
    pair: NotRequired[bool]
    #: «Cada um»: o trecho está na canônica de mais de um conceito (um número só); os conceitos, em ordem.
    concepts: NotRequired[list[str]]
    #: A forma do léxico que trouxe o trecho (o termo, uma variante, uma prefixada…); pesquisas antigas não têm.
    form: NotRequired[str]
    #: Veio de abaixo dos avaliados pelo BM25, por trazer sinal de definição.
    deep: NotRequired[bool]
    #: Cards em cuja base temática o trecho entrou (a triagem; a chave gravada segue `blocks`).
    blocks: NotRequired[list[str]]
    #: Veio do reforço semântico da base temática que ficou sem trechos (o card dela).
    reinforced: NotRequired[str]
    #: Nota da triagem (0–10) de cada card para este trecho.
    blockScores: NotRequired[dict[str, float]]
    contextRows: NotRequired[list[float]]
    leadRow: NotRequired[float]
    #: O número do parágrafo na obra (como em Citation) e o estado da nota da IA.
    row: NotRequired[float | str | None]
    ratingStatus: NotRequired[RatingStatus]

#: Parágrafo avaliado pela IA e o seu destino na base: os da base só apontam o trecho (`ref`); os demais levam o texto
#: encurtado e, se repetidos, o trecho que ficou no lugar (`twin`; `twinOut` quando ele ficou fora da base).
RatedItem = RatedItemOpcao1 | RatedItemOpcao2


class CanonBaseStats(TypedDict):
    candidates: float
    rated: float
    belowMin: float
    duplicates: float
    canon: float
    pinned: float
    formulas: NotRequired[float]
    definitions: NotRequired[float]
    relation: NotRequired[float]
    relationCandidates: NotRequired[float]
    #: «Cada um»: trechos na canônica de mais de um conceito, e o tamanho da base da relação.
    shared: NotRequired[float]
    relationCanon: NotRequired[float]


class CanonBaseDefinition(TypedDict):
    ids: list[str]
    read: float


class CanonBaseQuestions(TypedDict):
    key: str
    text: str
    n: float


class CanonBaseCard(TypedDict):
    key: str
    read: float
    max: float
    defs: float


class CanonBase(TypedDict):
    term: str
    #: "relation": a base da relação «A e B»: o verbete e a definição de cada conceito e os parágrafos sobre a relação
    #: (desde a 1.4.116, com corte de nota; antes, só os parágrafos conjuntos de maior nota).
    kind: NotRequired[Literal["relation"]]
    items: list[CanonItem]
    #: Todos os parágrafos avaliados, com o destino de cada um (pesquisas antigas não têm).
    rated: NotRequired[list[RatedItem]]
    stats: CanonBaseStats
    max: float
    #: Corte da nota contínua (0–10) para entrar na base; pesquisas antigas guardam `minLevel` (1–5).
    cut: NotRequired[float]
    minLevel: NotRequired[float]
    #: Com citações ligadas, os trechos são numerados [T#] para o modelo.
    numbered: bool
    #: Com a definição primeiro: os trechos que a definição nuclear leu (além dos fixos).
    definition: NotRequired[CanonBaseDefinition]
    #: A triagem das bases temáticas: a regra de cada uma e quantos trechos passaram; sem ela, ausente.
    blocks: NotRequired[dict[str, BlockRule]]
    #: Perguntas do Orquestrador (base da relação): cada uma lê os trechos que a respondem (`blocks` p1, p2… nos itens).
    questions: NotRequired[list[CanonBaseQuestions]]
    #: «Cada um» (1.4.204): a base temática do card da Relação dentro desta canônica (`blocks` relacao nos itens); `max`
    #: parágrafos conjuntos e `defs` de cada conceito.
    card: NotRequired[CanonBaseCard]


class BlockRule(TypedDict):
    """Regra da base temática de um card: perguntas da triagem, corte (0–10), mínimo e teto, e o resultado nesta
    pesquisa."""
    questions: list[str]
    cut: float
    min: float
    max: float
    #: Fixos (verbete, glossário): entram em todas as bases temáticas.
    fixed: float
    #: Trechos da triagem que o card leu (passaram no corte, até o teto, ou completaram o mínimo).
    chosen: float
    #: Trechos com nota no corte ou acima (antes do teto).
    passed: float
    #: Completada abaixo do corte para chegar ao mínimo.
    weak: bool
    #: 1.4.210: abaixo do mínimo no corte da triagem, a base desceu a este corte (o da canônica).
    widenedTo: NotRequired[float]
    #: O que a base temática procurou nesta pesquisa (lente do Orquestrador).
    lens: NotRequired[str]
    #: Sem trechos na base: os da busca semântica voltada ao card que entraram e quantos ela trouxe.
    reinforced: NotRequired[float]
    searched: NotRequired[float]


class ComparisonTableLinhas(TypedDict):
    criterio: str
    celulas: list[str]


class ComparisonTable(TypedDict):
    titulo: str
    linhas: list[ComparisonTableLinhas]


class FocusResultRespostas(TypedDict):
    id: str
    pergunta: str
    estado: Literal["respondida", "parcial", "insuficiente", "indisponivel"]
    texto: str


class FocusResultReadingOpcao1(TypedDict):
    blocos: float
    citacoes: float


class FocusResultReadingOpcao2(TypedDict):
    literal: float
    candidates: float
    chosen: float


class FocusResult(TypedDict):
    """Card «Foco da pesquisa» (área, contexto ou pergunta da leitura da consulta): a resposta ao foco, pelo corpus."""
    intencao: str
    recorte: str
    perguntas: list[str]
    respostas: NotRequired[list[FocusResultRespostas]]
    #: Síntese, respostas sustentadas com citações [T#] e lacunas por pergunta.
    content: str
    #: No lugar do conteúdo: sem evidência, ou nenhum trecho trata do foco.
    note: str
    done: bool
    error: NotRequired[str]
    reading: NotRequired[FocusResultReadingOpcao1 | FocusResultReadingOpcao2]


class OrchInstruction(TypedDict):
    escopo: NotRequired[str]
    termos: NotRequired[list[str]]
    objetivo: NotRequired[str]
    #: Compreensão: o que ela define antes de tudo (regra fixa da tabela).
    definicao: NotRequired[str]
    prioridades: NotRequired[list[str]]
    consulta: NotRequired[str]
    foco: NotRequired[str]
    #: Perguntas: as que a pesquisa responde (cada uma escolhe os trechos da base que a respondem).
    lista: NotRequired[list[str]]
    #: Lentes das bases temáticas: o que cada uma procura nesta pesquisa (conceito com área, contexto ou pergunta).
    lentes: NotRequired[dict[str, str]]
    porque: NotRequired[str]
    origem: Literal["tabela", "diretor"]


class Orchestration(TypedDict):
    tipo: str
    fonte: Literal["tabela", "diretor"]
    modelo: NotRequired[str]
    ms: NotRequired[float]
    erro: NotRequired[str]
    abas: dict[OrchTab, OrchInstruction]


class RelationResultFieldSynonyms(TypedDict):
    form: str
    docs: float
    reason: NotRequired[str]


class RelationResultField(TypedDict):
    synonyms: list[RelationResultFieldSynonyms]


class RelationResultPairVerbetes(TypedDict):
    title: str
    link: NotRequired[str]


class RelationResultRareSynonyms(TypedDict):
    form: str
    docs: float
    reason: NotRequired[str]


class RelationResultRare(TypedDict):
    paragraphs: float
    synonyms: list[RelationResultRareSynonyms]


class RelationResult(TypedDict):
    query: str
    #: O campo semântico de cada conceito (estudando a ideia): os sinônimos de mesmo sentido lidos.
    field: NotRequired[dict[str, RelationResultField]]
    #: As formas de cada conceito na busca da relação (Thesaurus e, no conceito raro, os sinônimos do corpus).
    forms: NotRequired[dict[str, list[str]]]
    #: A base que a relação leu, no formato da aba Canônica (pesquisas antigas não têm).
    canon: NotRequired[CanonBase]
    reading: NotRequired[Reading]
    totalFound: float
    sources: list[LexicalSource]
    #: 1.6.005: a relação em blocos (natureza, contatos, distinções, estudo), o formato da Compreensão.
    blocos: NotRequired[dict[str, Bloco]]
    aviso: NotRequired[str]
    #: Tabelas de cotejo entre os conceitos (uma célula por conceito, na ordem de `multi.parts`).
    tabelas: NotRequired[list[ComparisonTable]]
    tabelasMs: NotRequired[float]
    tabelasError: NotRequired[str]
    tabelasNote: NotRequired[str]
    #: Verbetes da Enciclopédia cujo título reúne os conceitos («Ciclo Recéxis-Recin»): abrem a leitura da relação.
    pairVerbetes: NotRequired[list[RelationResultPairVerbetes]]
    estado: NotRequired[Literal["documentada", "inferida", "insuficiente", "indisponivel"]]
    #: Relação inferida dos trechos sobre os conceitos.
    inferred: NotRequired[bool]
    #: Conceitos raros nas obras lidas: quantos parágrafos tinham e os sinônimos do corpus que a busca leu também.
    rare: NotRequired[dict[str, RelationResultRare]]
    #: Nada reúne os conceitos: os parágrafos de cada um, por obra (aba Busca léxica).
    conceptSources: NotRequired[dict[str, list[LexicalSource]]]
    #: A definição da relação inteira (composta pela IA a partir dos verbetes do par ou do sentido de cada conceito) e a
    #: de cada conceito; `literal`: o verbete homônimo de cada conceito ou, sem ele, a principal do glossário.
    definologia: NotRequired[RelationDefinition]
    done: bool
    error: NotRequired[str]


class RelationDefinitionParts(TypedDict):
    term: str
    text: str


class RelationDefinitionLiteralGlossaryOpcao1(TypedDict):
    text: str
    source: str
    citation: str


class RelationDefinitionLiteral(TypedDict):
    term: str
    definologia: Definologia | None
    glossary: RelationDefinitionLiteralGlossaryOpcao1 | None


class RelationDefinition(TypedDict):
    text: str
    resumo: NotRequired[str]
    #: Como o corpus nomeia a relação, quando a nomeia de outro modo que a moldura pedida.
    names: NotRequired[str]
    parts: list[RelationDefinitionParts]
    literal: list[RelationDefinitionLiteral]
    pair: list[str]
    composite: bool


class Reading(TypedDict):
    """Quantos trechos o funil avaliou e quantos cada card leu."""
    candidates: float
    rated: NotRequired[float]
    #: Trechos da base canônica e os que ficaram de fora (nota baixa, repetidos).
    canon: float
    belowMin: NotRequired[float]
    duplicates: NotRequired[float]
    #: Trechos da base apontados a cada card como os mais pertinentes ao seu aspecto.
    sections: NotRequired[dict[str, float]]
    #: Base da relação: as definições fixas e os trechos da relação.
    definitions: NotRequired[float]
    relation: NotRequired[float]
    pair: NotRequired[float]
    #: Trechos que entraram pela busca semântica, pelas formas do Thesaurus e de além do topo do BM25, e quantos
    #: deles a base leu.
    semanticRead: NotRequired[float]
    thesaurusExtra: NotRequired[float]
    thesaurusExtraRead: NotRequired[float]
    beyondTop: NotRequired[float]
    beyondTopRead: NotRequired[float]


class SenseInfoOrigins(TypedDict):
    key: str
    label: str


class SenseInfoNotes(TypedDict):
    key: str
    label: str
    text: str


class SenseInfoReadersItems(TypedDict):
    name: str
    how: str


class SenseInfoReaders(TypedDict):
    group: Literal["completo", "base", "proprio", "nao"]
    label: str
    items: list[SenseInfoReadersItems]


class SenseInfo(TypedDict):
    """O «Sentido» (a ficha de identificação do termo): o de base, as notas que o completam e quem o lê."""
    base: str
    natureza: NotRequired[str]
    polaridade: NotRequired[str]
    confianca: NotRequired[dict[str, float]]
    origins: list[SenseInfoOrigins]
    notes: list[SenseInfoNotes]
    readers: list[SenseInfoReaders]


class BlocoItem(TypedDict):
    """ADR 0004, fase 4: um item de bloco (citações já conferidas). */ /** `fronteira` (fase 7): o bloco a que a
    conferência diz que o item pertence, quando não é o dele."""
    titulo: str
    texto: str
    tipo: Literal["definicao", "descricao", "orientacao", "interpretacao"]
    citacoes: list[str]
    rotulo: NotRequired[str]
    origem: str
    fronteira: NotRequired[str]
    enquadramento: NotRequired[Literal["nuclear", "complementar"]]
    sustentacao: NotRequired[Literal["conferida", "parcial", "indisponivel"]]
    sustentacaoMetodo: NotRequired[str]


class BlocoMeta(TypedDict):
    # aberto: aceita chaves além das declaradas
    vazio: NotRequired[str]
    pertinencia: NotRequired[float]
    portao: NotRequired[float]
    refeito: NotRequired[str]
    reprovado: NotRequired[bool]
    conferenciaIncompleta: NotRequired[list[str]]


class Bloco(TypedDict):
    """Um bloco de conteúdo de um conceito (`result.blocos[conceito][bloco]`). */ /** `tipo` «lingua»/«apoio» (fase
    6d): o texto vem em `markdown`, sem itens nem citações."""
    bloco: str
    nome: str
    itens: list[BlocoItem]
    sintese: NotRequired[str]
    base: list[str]
    fraca: bool
    origens: list[str]
    tipo: NotRequired[Literal["conteudo", "lingua", "apoio"]]
    markdown: NotRequired[str]
    meta: NotRequired[BlocoMeta]


class CardSintese(TypedDict):
    """A síntese de um card (fase 5), em `result.sinteses[conceito][card]`."""
    texto: str
    citacoes: list[str]
    removidas: NotRequired[float]
    nota: NotRequired[str]
    erro: NotRequired[str]
    custoUsd: NotRequired[float]
    modelo: NotRequired[str]
    ms: NotRequired[float]
    #: A conferência do texto: quantas afirmações em cada veredito, a versão da régua e o que ela mudou (a reescrita, as
    #: frases aprovadas no lugar dela, as afirmações do foco da consulta recuperadas).
    sustentacao: NotRequired[dict[str, float]]
    sustentacaoVersao: NotRequired[float]
    reescrita: NotRequired[bool]
    fallbackFrasesAprovadas: NotRequired[bool]
    afirmacoesDeFocoRecuperadas: NotRequired[float]


class ResearchResultProvenanceSources(TypedDict):
    indexId: str
    fileStem: NotRequired[str]
    recordCount: NotRequired[float]
    sourceRevision: NotRequired[str]
    edition: NotRequired[str]


class ResearchResultProvenanceSemanticIndexes(TypedDict):
    indexId: str
    sourceRevision: NotRequired[str]
    fingerprint: NotRequired[str]
    sourceRows: NotRequired[float]


class ResearchResultProvenance(TypedDict):
    version: NotRequired[str]
    mainServerVersion: NotRequired[str | None]
    corpusRevision: NotRequired[str | None]
    corpusRevisions: NotRequired[list[str]]
    #: A revisão do corpus lida (`corpusFingerprint` do catálogo léxico do MainServer).
    corpusFingerprint: NotRequired[str | None]
    #: Sem índice semântico no MainServer: a pesquisa rodou sem a recuperação semântica.
    semanticUnavailable: NotRequired[bool]
    catalogFingerprint: NotRequired[str]
    sources: NotRequired[list[ResearchResultProvenanceSources]]
    semanticIndexes: NotRequired[list[ResearchResultProvenanceSemanticIndexes]]
    #: Os modelos, o modelo de cada etapa e as versões dos prompts da pesquisa (cópia do resumo `llm`).
    models: NotRequired[list[str]]
    stepModels: NotRequired[dict[str, str]]
    promptsVersion: NotRequired[str]
    promptVersions: NotRequired[dict[str, str]]
    #: Hash dos trechos das bases canônicas: duas pesquisas com o mesmo valor leram a mesma evidência.
    evidenceFingerprint: NotRequired[str]


class ResearchResultScope(TypedDict):
    sources: list[str]
    explicitEmpty: NotRequired[bool]


class ResearchResultAcepcoes(TypedDict):
    acepcao: str | None
    outras: NotRequired[list[str]]


class ResearchResultDefinitionsPreview(TypedDict):
    text: str
    origin: Literal["corpus", "bloco"]
    provisional: NotRequired[bool]


class ResearchResultFicha(TypedDict):
    conceitos: NotRequired[dict[str, Any]]
    versao: NotRequired[str]


class ResearchResultReviews(TypedDict):
    scope: str
    cards: float
    redone: list[str]
    pointed: list[str]
    ms: NotRequired[float]
    error: NotRequired[str]


class ResearchResultMulti(TypedDict):
    mode: Literal["each", "relation"]
    parts: list[str]


class ResearchResultComposto(TypedDict):
    parts: list[str]
    note: str


class ResearchResultThesaurus(TypedDict):
    lookup: ThesaurusResult
    expand: ExpandResult


class ResearchResultLexicalZeroSources(TypedDict):
    indexId: str
    label: str


class ResearchResultLexicalFallback(TypedDict):
    kind: Literal["together", "together_prefix", "any", "apart"]
    note: str
    pieces: list[str]
    corpusTotal: float | None


class ResearchResultLexicalRareSynonyms(TypedDict):
    form: str
    docs: float
    reason: NotRequired[str]


class ResearchResultLexicalRare(TypedDict):
    rare: bool
    paragraphs: float
    all: float
    synonyms: NotRequired[list[ResearchResultLexicalRareSynonyms]]
    semanticRead: NotRequired[float]


class ResearchResultLexicalFieldSynonyms(TypedDict):
    form: str
    docs: float
    reason: NotRequired[str]


class ResearchResultLexicalFieldByLayer(TypedDict):
    familia: NotRequired[dict[str, float]]
    sinonimos: NotRequired[dict[str, float]]


class ResearchResultLexicalField(TypedDict):
    scope: Literal["campo", "literal"]
    synonyms: NotRequired[list[ResearchResultLexicalFieldSynonyms]]
    semanticRead: NotRequired[float]
    forms: NotRequired[list[str]]
    bySource: NotRequired[dict[str, float]]
    #: Os parágrafos por obra de cada camada, somadas as formas: a família e os sinônimos (1.4.134).
    byLayer: NotRequired[ResearchResultLexicalFieldByLayer]
    #: Radical técnico validado pelo backend (ex.: «intermiss» para «Curso Intermissivo»).
    rootDisplay: NotRequired[str]
    #: As flexões do termo entre as formas lidas (1.4.131).
    inflections: NotRequired[list[str]]


class ResearchResultLexicalLiteralSources(TypedDict):
    indexId: str
    label: str
    total: float


class ResearchResultLexicalLiteralZeroSources(TypedDict):
    indexId: str
    label: str


class ResearchResultLexicalLiteral(TypedDict):
    totalFound: float
    sources: list[ResearchResultLexicalLiteralSources]
    zeroSources: NotRequired[list[ResearchResultLexicalLiteralZeroSources]]


class ResearchResultLexical(TypedDict):
    totalFound: float
    sources: list[LexicalSource]
    perSource: float
    #: Obras selecionadas sem ocorrência do termo (o Panorama as mostra com 0).
    zeroSources: NotRequired[list[ResearchResultLexicalZeroSources]]
    ordering: str
    query: NotRequired[str]
    thesaurusForms: NotRequired[list[str]]
    skipped: NotRequired[bool]
    #: A frase exata não ocorre: a consulta alternativa usada (termos juntos, com variações ou separados).
    fallback: NotRequired[ResearchResultLexicalFallback]
    #: Formas do Thesaurus (núcleo) cujos parágrafos o funil leu além da busca.
    funnelForms: NotRequired[list[str]]
    #: Camadas do léxico que o funil leu (familia, vizinhanca).
    layerForms: NotRequired[dict[str, list[str]]]
    #: Parágrafos de cada termo nas obras lidas.
    termCounts: NotRequired[dict[str, float]]
    #: Termo raro nas obras lidas: os parágrafos dele (nelas e em todas), os sinônimos do corpus e os da semântica.
    rare: NotRequired[ResearchResultLexicalRare]
    #: O campo semântico (1.4.123): «campo» (a ideia) ou «literal»; os sinônimos lidos, os trechos da semântica que
    #: entraram e os parágrafos das formas além do termo em cada obra (somadas as formas).
    field: NotRequired[ResearchResultLexicalField]
    #: Os parágrafos que a base leu por outras formas (Thesaurus, sinônimos do corpus, busca semântica), por obra.
    alsoRead: NotRequired[list[LexicalSource]]
    #: Só semântica: a léxica correu sem lista, para a base canônica; aqui, a contagem literal por obra.
    literal: NotRequired[ResearchResultLexicalLiteral]


class ResearchResultStats(TypedDict):
    label: str
    code: str
    total: float
    shown: float


class ResearchResultSemanticQueryMeta(TypedDict):
    query: str
    composedVector: bool
    contextSources: list[str]
    minScore: float
    calibrated: NotRequired[bool]
    dedupe: bool


class ResearchResultSemanticRagContext(TypedDict):
    disambiguatedQuery: NotRequired[str]
    relatedTerms: NotRequired[list[str]]


class ResearchResultSemantic(TypedDict):
    items: list[SemanticItem]
    more: NotRequired[list[SemanticItem]]
    candidates: NotRequired[float]
    excludedLexical: NotRequired[float]
    #: Trechos abaixo da nota mínima da IA.
    discardedByAI: NotRequired[float]
    glossaryContext: NotRequired[Literal["used", "unavailable", "fallback"]]
    queryMeta: NotRequired[ResearchResultSemanticQueryMeta]
    error: NotRequired[str]
    skipped: NotRequired[bool]
    ragContext: NotRequired[ResearchResultSemanticRagContext]


class ResearchResultLlmAttempts(TypedDict):
    started: float
    paid: float
    failed: float
    unknown: float


class ResearchResultLlm(TypedDict):
    requested: str
    models: list[str]
    efforts: list[str]
    calls: float
    #: Respostas reaproveitadas do cache (sem custo).
    cachedCalls: NotRequired[float]
    #: Somados o LLM, a Decisions API e o grafo (pesquisas de 03/11/2026 em diante; antes, só o LLM).
    inputTokens: NotRequired[float]
    outputTokens: NotRequired[float]
    #: Custo em US$ calculado no servidor, com os preços de cada modelo e do cache do prompt (antes de 03/11/2026:
    #: ausente).
    cost: NotRequired[float]
    #: Hash dos prompts usados (pesquisas com o mesmo valor usaram as mesmas instruções).
    promptsVersion: NotRequired[str]
    promptVersions: NotRequired[dict[str, str]]
    mismatch: bool
    downgraded: bool
    #: Tokens por etapa (dossie, secao:<módulo>, associados…, decisoes, grafo) e por modelo: o Relatório.
    byStep: NotRequired[dict[str, LlmTally]]
    attempts: NotRequired[ResearchResultLlmAttempts]
    #: As tentativas pagas que entraram no resumo (e as do grafo, somadas depois), para não contar duas vezes.
    attemptIds: NotRequired[list[str]]
    graphAttemptIds: NotRequired[list[str]]
    #: Os totais da pesquisa: cache do prompt (lido, escrito, escrito com 12 h) e as buscas cobradas à parte.
    cachedTokens: NotRequired[float]
    cacheWriteTokens: NotRequired[float]
    cacheWrite12hTokens: NotRequired[float]
    webSearches: NotRequired[float]
    fileSearches: NotRequired[float]
    byModel: NotRequired[dict[str, LlmTally]]
    #: Modelo de cada etapa (dossie, secao:<módulo>…).
    stepModels: NotRequired[dict[str, str]]
    #: Verso dos cards: as chamadas de cada etapa por conceito («conceito|etapa»), com modelos, esforços e tempo
    #: (1.4.121).
    byCard: NotRequired[dict[str, CardUsage]]


class ResearchResultCitationStats(TypedDict):
    removed: float
    weak: float
    supportChecked: NotRequired[bool]


class ResearchResultDecisionsByStage(TypedDict):
    cost: float
    attempts: float
    paidResponses: float
    unavailable: float
    refused: float


class ResearchResultDecisions(TypedDict):
    calls: float
    waitMs: float
    maxMs: float
    openaiMs: float
    slow: float
    questions: NotRequired[float]
    cached: NotRequired[float]
    attempts: NotRequired[float]
    failedAttempts: NotRequired[float]
    pending: NotRequired[float]
    unavailable: NotRequired[float]
    refused: NotRequired[float]
    byStage: NotRequired[dict[str, ResearchResultDecisionsByStage]]


#: A triagem do campo de um conceito: de onde vieram os sinônimos (porteira, triagem ou «sem triagem»), as formas
#: deixadas fora da busca e quantas a IA julgou. (`from` é palavra reservada no Python: daí a forma funcional.)
ResearchResultConceptField = TypedDict("ResearchResultConceptField", {
    "from": str, "fora": list[str], "asked": float, "error": NotRequired[str],
})


class ResearchResult(TypedDict):
    provenance: NotRequired[ResearchResultProvenance]
    scope: NotRequired[ResearchResultScope]
    #: Consulta com vários conceitos: a triagem do campo de cada conceito.
    conceptField: NotRequired[dict[str, ResearchResultConceptField]]
    acepcoes: NotRequired[dict[str, ResearchResultAcepcoes]]
    inventarios: NotRequired[dict[str, TechniqueInventory]]
    inventariosHistorico: NotRequired[dict[str, list[TechniqueInventory]]]
    definitionsPreview: NotRequired[dict[str, ResearchResultDefinitionsPreview]]
    #: ADR 0004, fases 4 e 5: os blocos de cada conceito e as sínteses dos cards.
    blocos: NotRequired[dict[str, dict[str, Bloco]]]
    #: A ficha do trecho de cada conceito (até a 1.5.052, `sombra`; o servidor migra na leitura, backend schema.py); a
    #: produção sob demanda dos blocos precisa dela.
    ficha: NotRequired[ResearchResultFicha]
    #: Esquema do result.json (2 = 1.6.000).
    schema: NotRequired[float]
    sinteses: NotRequired[dict[str, dict[str, CardSintese]]]
    #: A conferência dos blocos de cada conceito (`conferencia.rodar`): sustentação, fronteira, repetição, portão e o
    #: que foi refeito; `sobDemanda` guarda a de cada produção depois da pesquisa. Registro: a tela não o lê.
    conferencia: NotRequired[dict[str, dict[str, Any]]]
    #: A produção dos blocos de cada conceito (lotes, falhas, modelo, tempo e custo; `sobDemanda`, as feitas depois
    #: da pesquisa). Registro: a tela não o lê.
    blocosProducao: NotRequired[dict[str, dict[str, Any]]]
    #: O registro de cada card (1.4.202): tempo, estado, conferências e, desde a 1.4.205, o veredito da revisão.
    cardRuns: NotRequired[dict[str, CardRun]]
    #: As revisões do Orquestrador (uma por conceito e uma da relação).
    reviews: NotRequired[list[ResearchResultReviews]]
    reading: NotRequired[Reading]
    #: Base canônica: os trechos que a síntese e as seções sobre o conceito leram.
    canon: NotRequired[CanonBase]
    #: Taxonomia emergente da Base Canônica: grupos por afinidade semântica + Aportes Singulares.
    taxonomia: NotRequired[TaxonomiaResult]
    #: Artigo conscienciológico redigido e conferido sob demanda após a conclusão da pesquisa.
    artigo: NotRequired[ArtigoResult]
    #: 1.5.003: o Sentido que a pesquisa usou e quem o lê (card da Visão geral).
    sense: NotRequired[SenseInfo]
    #: Trechos citados [T#] em blocos, seções, relação e tabelas.
    citations: NotRequired[list[Citation]]
    multi: NotRequired[ResearchResultMulti]
    parts: NotRequired[list[PartResult]]
    relation: NotRequired[RelationResult]
    focus: NotRequired[FocusResult]
    #: Orquestrador: o que cada aba estudou (a tabela de regras e, com a leitura da consulta, o diretor de IA).
    orchestration: NotRequired[Orchestration]
    #: Aviso no lugar da compreensão quando não havia evidência para redigi-la.
    aviso: NotRequired[str]
    #: Expressão composta («Comunex de Paraprocedência»): de onde veio a definição.
    composto: NotRequired[ResearchResultComposto]
    verbetes: NotRequired[list[SuggestedEntry]]
    verbetesMore: NotRequired[list[SuggestedEntry]]
    pensatas: NotRequired[list[SelectedThought]]
    pensatasMore: NotRequired[list[SelectedThought]]
    thesaurus: NotRequired[ResearchResultThesaurus]
    #: Refinamentos da IA que não puderam ser aplicados nesta pesquisa (a pesquisa seguiu sem eles).
    warnings: NotRequired[list[str]]
    glossary: NotRequired[GlossaryInfo]
    #: Sentido pelo corpus: parágrafos das obras que definem o termo, escolhidos pela Decisions API.
    corpusSense: NotRequired[CorpusSense]
    neologia: NotRequired[Neologia]
    #: Forma colada pelo vocabulário do MainServer → grafia exibida (hífen, parênteses, acentos): lib/forms.ts.
    formDisplay: NotRequired[dict[str, str]]
    definologia: NotRequired[Definologia | None]
    modules: dict[str, ModuleResult]
    lexical: NotRequired[ResearchResultLexical]
    stats: NotRequired[list[ResearchResultStats]]
    semantic: NotRequired[ResearchResultSemantic]
    docx: NotRequired[str]
    llm: NotRequired[ResearchResultLlm]
    #: Citações retiradas: número inexistente (removed) e trecho que não sustenta a frase (weak).
    citationStats: NotRequired[ResearchResultCitationStats]
    #: Chamadas à Decisions API: espera somada e maior (ms), tempo na OpenAI e quantas passaram de 4 s.
    decisions: NotRequired[ResearchResultDecisions]


class LlmTally(TypedDict):
    calls: float
    cachedCalls: float
    inputTokens: float
    outputTokens: float
    #: Parte da entrada lida do cache do prompt da OpenAI e a escrita nele (já contadas em inputTokens).
    cachedTokens: NotRequired[float]
    cacheWriteTokens: NotRequired[float]
    #: Buscas na web e na file_search, cobradas à parte (1.5.050 em diante).
    webSearches: NotRequired[float]
    fileSearches: NotRequired[float]
    #: A parte escrita no cache com retenção de 12 h (custa o dobro).
    cacheWrite12hTokens: NotRequired[float]
    #: US$ (pesquisas de 03/11/2026 em diante).
    cost: NotRequired[float]


class ThesaurusResultGroupsForms(TypedDict):
    form: str
    docs: float
    kind: ThesaurusKind
    evidence: NotRequired[float]


class ThesaurusResultGroups(TypedDict):
    kind: ThesaurusKind
    forms: list[ThesaurusResultGroupsForms]


class ThesaurusResultSuggestions(TypedDict):
    term: str
    docs: float


class ThesaurusResultMeta(TypedDict):
    built_at: NotRequired[str]
    head_terms: NotRequired[float]
    corpus_paragraphs: NotRequired[float]


class ThesaurusResult(TypedDict):
    available: bool
    found: bool
    query: NotRequired[str]
    head: NotRequired[str]
    term: NotRequired[str]
    docs: NotRequired[float]
    origins: NotRequired[list[str]]
    viaVariant: NotRequired[bool]
    scope: NotRequired[list[str]]
    hiddenForms: NotRequired[float]
    docsCorpus: NotRequired[float]
    groups: NotRequired[list[ThesaurusResultGroups]]
    suggestions: NotRequired[list[ThesaurusResultSuggestions]]
    meta: NotRequired[ThesaurusResultMeta]


class ExpandForm(TypedDict):
    form: str
    docs: float
    on: bool


class ExpandLayer(TypedDict):
    kind: Literal["exact", "related"] | ThesaurusKind
    weight: float
    default: bool
    forms: list[ExpandForm]


class ExpandConceptDefinitionOpcao1(TypedDict):
    context: str
    source: str


class ExpandConceptRelationsRelated(TypedDict):
    term: str
    display: str
    together: float
    docs: float
    lift: float
    score: float


class ExpandConceptRelations(TypedDict):
    paragraphs: float
    capped: bool
    related: list[ExpandConceptRelationsRelated]


class ExpandConcept(TypedDict):
    term: str
    head: str
    known: bool
    hiddenForms: NotRequired[float]
    inScope: NotRequired[float]
    layers: list[ExpandLayer]
    definition: NotRequired[ExpandConceptDefinitionOpcao1 | None]
    relations: NotRequired[ExpandConceptRelations]


class ExpandResultMeta(TypedDict):
    built_at: NotRequired[str]
    head_terms: NotRequired[float]
    corpus_paragraphs: NotRequired[float]


class ExpandResult(TypedDict):
    available: bool
    query: NotRequired[str]
    type: NotRequired[Literal["phrase", "question", "relation", "term"]]
    concepts: NotRequired[list[ExpandConcept]]
    freeWords: NotRequired[list[str]]
    scope: NotRequired[list[str]]
    meta: NotRequired[ExpandResultMeta]


class TaxonomiaSubgrupo(TypedDict):
    """Subdivisão interna de um grupo denso da Taxonomia."""
    titulo: str
    descricao: str
    items: list[str]


class TaxonomiaItemNote(TypedDict):
    """Nota sintética de um trecho [T#] na Taxonomia: epígrafe + frase sintética."""
    epigrafe: str
    sintese: str


class TaxonomiaGrupo(TypedDict):
    """Grupo emergente da Taxonomia da Base Canônica."""
    id: str
    titulo: str
    criterio: str
    sintese: str
    items: list[str]
    itemNotes: NotRequired[dict[str, TaxonomiaItemNote]]
    subgrupos: NotRequired[list[TaxonomiaSubgrupo]]


class TaxonomiaSingular(TypedDict):
    """Trecho único ou raro preservado em «Aportes Singulares», com microrrótulo individual."""
    id: str
    rotulo: str
    nota: str


class TaxonomiaResult(TypedDict):
    """Resultado completo da aba Taxonomia (estratificação emergente da Base Canônica)."""
    term: str
    totalItems: float
    criterioGeral: NotRequired[str]
    grupos: list[TaxonomiaGrupo]
    singulares: list[TaxonomiaSingular]
    note: NotRequired[str]
    error: NotRequired[str]
    ms: NotRequired[float]
    #: As conferências do card (cards.alerts).
    alerts: NotRequired[list[str]]


ArtigoExtensao = Literal["conciso", "padrao", "aprofundado", "completo"]

ArtigoEnfoque = Literal["teatico", "teorico", "paratecnologico", "assistencial"]

ArtigoCitacaoWord = Literal["bibliografico", "numerado"]

ArtigoConferenciaEstado = Literal["conferido", "parcial", "indisponivel"]


class ArtigoDefinologia(TypedDict):
    """Parágrafo de abertura do artigo no padrão da Definologia conscienciológica."""
    texto: str
    citacoes: list[str]


class ArtigoAberturaItem(TypedDict):
    """Faixa complementar da abertura conscienciológica (Etimologia, Sinonimologia, Antonimologia)."""
    rotulo: str
    texto: str
    citacoes: list[str]


class ArtigoEnumeracaoItem(TypedDict):
    """Item numerado de uma enumeração conscienciológica dentro de uma unidade da seção."""
    titulo: str
    texto: str
    citacoes: list[str]


class ArtigoParagrafo(TypedDict):
    """Unidade do artigo iniciada por epígrafe-síntese: parágrafo curto de ideia central ou enumeração numerada."""
    epigrafe: str
    texto: str
    citacoes: list[str]
    #: Itens numerados quando a unidade é uma enumeração conscienciológica (`texto` é o enunciado).
    enumeracao: NotRequired[list[ArtigoEnumeracaoItem]]


class ArtigoTabelaLinha(TypedDict):
    """Linha de um quadro sinótico ou comparativo do artigo."""
    criterio: str
    colunas: list[str]


class ArtigoTabela(TypedDict):
    """Quadro comparativo fundamentado nos trechos citados da pesquisa."""
    titulo: str
    cabecalhos: list[str]
    linhas: list[ArtigoTabelaLinha]
    citacoes: list[str]


class ArtigoSecao(TypedDict):
    """Seção temática numerada do artigo conscienciológico."""
    subtitulo: str
    paragrafos: list[ArtigoParagrafo]
    #: Quadro comparativo opcional da seção (binômios, relações A × B ou contrapontos estruturados).
    tabela: NotRequired[ArtigoTabela]


class ArtigoCitacaoBibliografia(TypedDict):
    """Metadados bibliográficos determinísticos `(obra, capítulo, seção, página, autor, ano, texto)` de um `[T#]` citado."""
    id: str
    obra: str
    capitulo: str
    secao: str
    pagina: str
    rotulo: str
    autor: NotRequired[str]
    ano: NotRequired[str]
    texto: NotRequired[str]


class ArtigoAvisoConferencia(TypedDict):
    """Nota discreta de apoio parcial, incerto ou conferência indisponível numa frase preservada."""
    secao: str
    epigrafe: str
    trecho: str
    status: Literal["parcial", "incerto", "indisponivel"]
    citacoes: list[str]


class ArtigoParams(TypedDict):
    """Parâmetros editoriais e de modelo usados na redação do artigo."""
    model: str
    effort: str
    extensao: ArtigoExtensao
    enfoque: ArtigoEnfoque
    especialidade: str
    direcionamento: str
    citacaoWord: NotRequired[ArtigoCitacaoWord]
    incluirTrechosRef: NotRequired[bool]


class ArtigoStats(TypedDict):
    """Contagens, tempo e custo da geração do artigo."""
    secoes: float
    paragrafos: float
    palavras: float
    trechosCitados: float
    obrasCitadas: float
    frasesCortadas: float
    ms: float
    custoUsd: float
    geradoEm: str
    enumeracoes: NotRequired[float]
    itensEnumerados: NotRequired[float]
    tabelas: NotRequired[float]
    lotesRedacao: NotRequired[float]


class ArtigoResult(TypedDict):
    """Artigo conscienciológico completo compilado e conferido a partir da pesquisa."""
    titulo: str
    especialidade: str
    binomio: bool
    definologia: ArtigoDefinologia
    #: Faixas complementares logo após a Definologia (Etimologia, Sinonimologia, Antonimologia).
    abertura: NotRequired[list[ArtigoAberturaItem]]
    secoes: list[ArtigoSecao]
    markdown: str
    citacoes: list[str]
    citacoesBibliografia: dict[str, ArtigoCitacaoBibliografia]
    referencias: list[str]
    estadoConferencia: ArtigoConferenciaEstado
    avisosConferencia: list[ArtigoAvisoConferencia]
    especialidadesDisponiveis: list[str]
    params: ArtigoParams
    stats: ArtigoStats


# ---- o arquivo da tela

_TS_NOMES = {"str": "string", "float": "number", "int": "number", "bool": "boolean", "None": "null", "Any": "unknown"}


def _ts(node: ast.expr) -> tuple[str, bool]:
    """A anotação em TypeScript e se o campo é opcional."""
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "NotRequired":
        return _ts(node.slice)[0], True
    return _tipo(node), False


def _tipo(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return _TS_NOMES.get(node.id, node.id)
    if isinstance(node, ast.Constant):
        return "null" if node.value is None else f'"{node.value}"' if isinstance(node.value, str) else str(node.value)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return f"{_tipo(node.left)} | {_tipo(node.right)}"
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
        args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        kind = node.value.id
        if kind == "Literal":
            return " | ".join(_tipo(a) for a in args)
        if kind == "list":
            inner = _tipo(args[0])
            return f"({inner})[]" if " | " in inner else f"{inner}[]"
        if kind == "dict":
            key, value = _tipo(args[0]), _tipo(args[1])
            return f"Record<{key}, {value}>" if key == "string" else f"Partial<Record<{key}, {value}>>"
    raise ValueError(f"anotação sem tradução para a tela: {ast.unparse(node)}")


def _comentario(linhas: list[str], fim: int, recuo: str) -> list[str]:
    """As linhas `#:` logo acima da linha `fim` (contada de 1), como comentário `/** … */`."""
    doc: list[str] = []
    i = fim - 2
    while i >= 0 and linhas[i].strip().startswith("#:"):
        doc.insert(0, linhas[i].strip()[2:].strip())
        i -= 1
    return _jsdoc(" ".join(doc), recuo)


def _jsdoc(texto: str, recuo: str) -> list[str]:
    return [f"{recuo}/** {texto} */"] if texto else []


def resultado_ts() -> str:
    """O contrato para a tela (lib/resultado.gerado.ts): tools/exportar_registro.py grava, e um teste confere que o
    arquivo está em dia com este módulo."""
    fonte = Path(__file__).read_text(encoding="utf-8")
    linhas = fonte.splitlines()
    out = ["// Gerado por backend/tools/exportar_registro.py a partir de backend/app/contrato.py: não edite à mão.", ""]
    for nome, mod in sorted(EXTERNOS.items(), key=lambda x: x[1]):
        out.append(f'import type {{ {nome} }} from "{mod}";')
    for node in ast.parse(fonte).body:
        if isinstance(node, ast.ClassDef) and node.name[0].isupper():
            bases = [b.id for b in node.bases if isinstance(b, ast.Name) and b.id != "TypedDict"]
            doc = ast.get_docstring(node)
            out += ["", *_jsdoc(" ".join(doc.split()) if doc else "", "")]
            out.append(f"export interface {node.name}{' extends ' + ', '.join(bases) if bases else ''} {{")
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    tipo, opcional = _ts(item.annotation)
                    out += _comentario(linhas, item.lineno, "  ")
                    out.append(f"  {item.target.id}{'?' if opcional else ''}: {tipo};")
            if node.name in ABERTOS:
                out.append("  [k: string]: unknown;")
            out.append("}")
        elif (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
              and isinstance(node.value.func, ast.Name) and node.value.func.id == "TypedDict"):
            campos = node.value.args[1]
            assert isinstance(campos, ast.Dict)
            out += ["", *_comentario(linhas, node.lineno, "")]
            out.append(f"export interface {node.targets[0].id} {{")  # type: ignore[attr-defined]
            for chave, anotacao in zip(campos.keys, campos.values):
                tipo, opcional = _ts(anotacao)
                out.append(f"  {chave.value}{'?' if opcional else ''}: {tipo};")  # type: ignore[union-attr]
            out.append("}")
        elif (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id[0].isupper() and node.targets[0].id not in EXTERNOS
              and isinstance(node.value, (ast.Subscript, ast.BinOp))):
            out += ["", *_comentario(linhas, node.lineno, "")]
            out.append(f"export type {node.targets[0].id} = {_tipo(node.value)};")
    return "\n".join(out) + "\n"


# ---- a conferência de um resultado gravado

def conferir(valor: Any, tipo: Any = None, onde: str = "result") -> list[str]:
    """Os desvios de `valor` em relação ao `tipo` (por padrão, `ResearchResult`): chave sem declaração, chave
    obrigatória ausente, tipo trocado. Lista vazia: o valor cumpre o contrato."""
    tipo = ResearchResult if tipo is None else tipo
    if tipo is Any:
        return []
    origem, args = get_origin(tipo), get_args(tipo)
    if origem in (Union, types.UnionType):
        tentativas = [conferir(valor, a, onde) for a in args]
        return [] if any(not t for t in tentativas) else min(tentativas, key=len)
    if origem is Literal:
        return [] if valor in args else [f"{onde}: {valor!r} fora de {list(args)}"]
    if tipo is type(None):
        return [] if valor is None else [f"{onde}: esperado null, veio {type(valor).__name__}"]
    if tipo is float:
        ok = isinstance(valor, (int, float)) and not isinstance(valor, bool)
        return [] if ok else [f"{onde}: esperado número, veio {type(valor).__name__}"]
    if tipo in (str, bool, int):
        return [] if isinstance(valor, tipo) else [f"{onde}: esperado {tipo.__name__}, veio {type(valor).__name__}"]
    if origem is list:
        if not isinstance(valor, list):
            return [f"{onde}: esperado lista, veio {type(valor).__name__}"]
        return [e for i, v in enumerate(valor) for e in conferir(v, args[0], f"{onde}[{i}]")]
    if origem is dict:
        if not isinstance(valor, dict):
            return [f"{onde}: esperado objeto, veio {type(valor).__name__}"]
        return [e for k, v in valor.items() for e in (*conferir(k, args[0], f"{onde}<chave>"),
                                                       *conferir(v, args[1], f"{onde}.{k}"))]
    if isinstance(tipo, type) and issubclass(tipo, dict):  # uma TypedDict
        if not isinstance(valor, dict):
            return [f"{onde}: esperado {tipo.__name__}, veio {type(valor).__name__}"]
        campos = get_type_hints(tipo, include_extras=True)
        erros = [f"{onde}.{k}: chave fora do contrato ({tipo.__name__})" for k in valor
                 if k not in campos and tipo.__name__ not in ABERTOS]
        for k, t in campos.items():
            opcional = get_origin(t) is NotRequired
            if opcional:
                t = get_args(t)[0]
            if k not in valor:
                if not opcional:
                    erros.append(f"{onde}.{k}: chave obrigatória ausente ({tipo.__name__})")
                continue
            erros += conferir(valor[k], t, f"{onde}.{k}")
        return erros
    raise TypeError(f"tipo sem conferência: {tipo!r}")
