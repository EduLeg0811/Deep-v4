# Pipeline da pesquisa — do termo às abas

**Estado:** 19/11/2026, versão 1.6.017. Este é o documento de referência do fluxo; quando ele e o código divergirem,
vale o código (os arquivos estão citados em cada etapa). Decisões e motivos: `docs/adr/`. Vocabulário: `CONTEXT.md`.

Há um tronco comum até a base canônica e, depois dela, os blocos (ADR 0004; desde a 1.6.000, ADR 0005, o único
caminho da Compreensão).

```
porteira ─► busca léxica + semântica ─► base de entrada (notas da Decisions) ─► base canônica [T#]
                                                                                     │
                 planejador · ficha do trecho · bases relacionais (triagem) ◄────────┘
                 · lotes de blocos · conferência · síntese · cards-receita
                                         │
                                         ▼
                       abas, Caderno (Word), MEGACONS
```

Em paralelo a tudo isso, sem depender da canônica: Neologia, Thesaurus, Família Léxica, Grafo e as vitrines (que
leem a base de entrada).

## 1. Porteira (antes da pesquisa)

`speller.py`, `interpret.py`, `acepcao.py`, `rare.py`, frontend `components/porteira/`.

- Corrige a grafia (Decisions e, se houver o que corrigir, o LLM).
- Lê a consulta (gpt-6-luna): um conceito, uma relação («A e B»), um contraponto, um conceito visto por uma área ou
  num contexto, uma pergunta.
- Propõe a acepção, quando o corpus usa o termo em mais de um sentido.
- Abre os níveis do «O que estudar» (Ajustes): termo literal → Família Léxica → Campo Semântico. A pessoa confirma as
  formas da família e os sinônimos (os marcados vão à busca; os desmarcados ficam fora).

## 2. Lançamento da pesquisa

`pipeline.py` (a fila, as etapas puladas pelos Ajustes) e `research.py` (`ResearchRun.run`, a ordem de tudo).

- O **Orquestrador** (`orchestrator.py`, gpt-6.1-terra) corre logo no início, em paralelo. Ele decide **o que** cada
  aba estuda, nunca **quais** abas existem: o objetivo que serve de lente às notas, a frase da busca semântica, as
  perguntas da pesquisa e as lentes dos blocos relacionais e das Especialidades (desde a 1.6.003, um plano só: não
  pula cards). O código confere cada escolha; o que não passa volta à tabela
  de regras.
- **Contexto** (`run_context.py`): glossário, verbete homônimo da Enciclopédia e o **sentido pelo corpus**
  (`corpus_sense.py`: a Decisions escolhe os parágrafos das obras que definem o termo; o texto fica literal).

## 3. Busca: léxica e semântica vetorial

`run_lexical.py`, `run_side.py`, `rare.py`, `compound.py`.

**Léxica** (MainServer, por obra, BM25):
- o termo literal e as variantes dele;
- com o Campo Semântico, as camadas: **Família** (derivados do mesmo radical, do Thesaurus; até `familyMax` = 12
  formas), **vizinhança** (sinônimos que o Thesaurus registra), **sinônimos do campo** (os da porteira; sem eles, os
  que a IA sugere e o corpus confirma) e as **expressões irmãs** (locuções que compartilham palavras com o termo);
- frase sem ocorrência exata: os termos juntos no mesmo parágrafo, depois com variações, depois separados.

**Semântica** (MainServer, embeddings): a frase do Orquestrador (ou o termo), acima da similaridade mínima (0,45).
Na busca **híbrida** (o padrão), entram só os trechos **sem** o termo literal (os com ele já vieram da léxica).

Tudo isso, mais os **trechos fixos** (o verbete e o glossário), forma a **base de entrada** (`bases.Entrada`).

## 4. Notas da Decisions e base canônica

`run_lexical.py` (as notas), `funnel.py` e `bases.build_canonica` (a canônica).

1. **Nota**: cada trecho da entrada recebe da Decisions API, uma vez, uma nota contínua de 0 a 10 (quanto acrescenta
   sobre o conceito), com o objetivo do Orquestrador como lente. Teto: `aiPool` = 1.000 trechos por obra e
   `aiTotal` = 6.000 somados (acima disso, os primeiros pelo BM25 e, mais fundo, os que trazem o termo no título, em
   negrito ou na Definologia).
2. **Base canônica** — o único lugar de corte e de teto:
   - os fixos entram sempre, e também as fórmulas «Termo: …»;
   - os demais, acima do corte (`aiCanonCut` = 2; abaixo de 1,5 o trecho só menciona o termo e sai sempre), até o
     teto (`aiCanon` = 400);
   - os elegíveis recebem o **aspecto** (definição, características, tipos, contextos, relações, contrapontos,
     fenômenos, atributos), e há mínimo por obra e por aspecto e cotas por camada (Família 25%, vizinhança 15%,
     sinônimos 25%);
   - paráfrases saem: cada vaga vale a nota menos a semelhança com o que já entrou;
   - os trechos são numerados **[T#]**; é por esse número que todo card e todo bloco cita, e cada citação é conferida
     contra o banco de citações (`citations.py`).

## 5. Compreensão: os blocos (ADR 0004 e 0005)

`blocos_run.py`, `ficha.py`, `planejador.py`, `bloco.py`, `tematica.py`, `conferencia.py`, `arranjos.py`; contrato
de cada bloco em `docs/catalogo_blocos.md`. Desde a 1.6.000 é o único caminho: não há mais Dossiê redigido à parte,
Analogias, Descritores, Casuística, Sistematização nem revisão do Orquestrador. A etapa da base é `canonica` (até a
1.6.002, `dossie`).

1. **Planejador**: os cards escolhidos nos Ajustes (Compreensão › cards; a Síntese sempre; vazio = todos) dão os
   blocos a redigir. Antes, uma pergunta de pertinência por bloco (Decisions); abaixo de 0,25 o bloco fica «não
   pertinente» e não é redigido (a Definologia nunca é pulada).
2. **Ficha do trecho**, assim que a canônica fica pronta, em segundo plano, só sobre os trechos da canônica (os
   únicos que podem entrar na base de um bloco; até a 1.6.000 lia também o resto da base de entrada):
   - 1ª etapa: a Decisions dá a cada trecho a relevância (0–4) e diz se ele define o termo;
   - 2ª etapa: o gpt-6.1-terra (esforço baixo) diz a quais blocos servem os trechos de relevância ≥ 2 (até 150), só
     entre os blocos do plano (menos os relacionais).
3. **Base de cada bloco**: os trechos de relevância ≥ 2,5 marcados para ele; abaixo do mínimo do bloco, completa com
   os de ≥ 2.
4. **Blocos relacionais** (Desambiguação, Antonimologia, Autopesquisa): a ficha quase não marca trechos para eles,
   então a base vem da **triagem temática** (`tematica.triagem`: a Decisions faz a pergunta do bloco a todos os
   trechos da canônica, com escala própria e a lente do Orquestrador, que vai também ao cabeçalho do bloco no lote;
   `bloco.bases_relacionais`). Só rodam se um card
   pedido os usa, e correm em paralelo à ficha. Abaixo do mínimo do bloco, a base desce ao corte da canônica (como
   nas bases temáticas); se ainda faltar, o bloco fica marcado «fraca».
5. **Lotes** (modelo das Seções; o esforço baixo sobe a médio): o núcleo (Definologia, Caracterologia, Relações)
   primeiro; a definição nuclear vai de lente aos outros lotes, em paralelo. O bloco que volta vazio com base de 3
   ou mais é pedido de novo, sozinho. Assim que o lote do núcleo volta, ele é publicado (`blocos_run.nucleo`, até
   120 s de espera): a Relação «A e B» lê a definição nuclear de cada conceito, as Tabelas comparativas também as
   características e as relações, e o Grafo as relações tipadas do bloco Relações.
6. **Fontes sem chamada nova**: os cards de língua, a Sinonimologia, a Etimologia conscienciológica (Neologia) e as
   vitrines viram blocos em Markdown. Com as Relações Interdisciplinares ligadas, os itens delas vão ao bloco Campos,
   como externos.
7. **Conferência dos blocos** (Ajuste ligado no padrão): cada citação de cada item é conferida (a que não sustenta
   sai; item sem citação sai), os repetidos entre blocos saem do bloco de depois, o item de outro bloco fica marcado
   «fronteira?», e cada bloco recebe uma nota; o bloco reprovado é refeito uma vez.
8. **Síntese**: o card que a pede (a Síntese, gpt-6-luna) recebe um texto que só cita os [T#] dos seus blocos.
9. **Foco da pesquisa** (`run_focus.py`, desde a 1.6.003): depois da síntese, uma chamada que lê os itens dos blocos
   do conceito (até 8 por bloco) e responde ao foco da consulta, só com os [T#] desses itens. Sem blocos, uma nota.

Um bloco não pedido ou não pertinente pode ser **gerado depois**, na própria aba (`POST /api/research/{id}/blocos`).

**Outros cards que continuam** (`cards.py`): na consulta «A e B», a Relação (sobre a definição nuclear e as
características dos blocos de cada conceito) e as Tabelas comparativas (modelo do Raciocínio): a primeira tabela,
«Os conceitos lado a lado», é montada pelo código com o núcleo de cada conceito (Definição, Características,
Relações); a IA acrescenta só as comparações (semelhanças e diferenças, articulação, contextos). Desde a 1.6.005
a Relação é gravada em blocos (`relation.blocos`: natureza, contatos, distinções, estudo; `prompts_multi.relacao_blocos`),
no mesmo formato da Compreensão, e o texto corrido (`blocos_markdown`) só se monta para o Caderno e as Tabelas; os cards de língua (Terminologia) e a Sinonimologia e a Etimologia (Neologia);
os Termos Associados. As **Relações Interdisciplinares** (`interdisciplinar.py`: de 3 a 6 áreas, uma chamada com
busca na web por área, gpt-6.1-terra · médio) são desligadas no padrão: é a etapa mais cara, e liga-se nos Ajustes.

## 6. Em paralelo, com fontes próprias

- **Neologia** (`neology.py`, `run_neology.py`): o termo no corpus — cronologia, locuções, derivados, formas,
  definições (do sentido pelo corpus), quase sem IA.
- **Vitrines** (`showcase.py`): verbetes e pensatas escolhidos da base de entrada pela nota da Decisions.
- **Thesaurus e Família Léxica**: sem IA.
- **Grafo** (`graph.py`, aba Grafos): anéis de termos associados no corpus; o LLM só nomeia temas e descreve.

## 7. Dos cards às abas

- **Barra de abas** (1.6.008, `results/TabBar.tsx`, `TAB_GROUPS`): dois níveis, na ordem do pipeline. A 1ª linha tem
  os grupos; a 2ª, as abas do grupo da aba ativa (voltar a um grupo volta à última aba vista nele). **Bases**: Visão
  geral, Léxica, Léxica expandida, Semântica, Canônica · **Termo**: Formas, Terminologia, Grafos · **Verpon**:
  Neologia · **Vitrines**: Verbetes, Pensatas · **Blocos**: uma aba por card-receita (1.6.009: Síntese, Tipos e limites, Funcionamento, Manifestação, A
  consciência, Prática, Valores, Campos), Dimensões (1.6.011), Interrelações · **Saída**: Mapa, Relatório, Caderno. Grupo sem aba presente
  nesta pesquisa não aparece; um teste confere que toda aba está num grupo.
- **Abas dos cards** (1.6.009, `BLOCO_TABS` em `results/shared.tsx` = `BLOCO_CARDS`; `BlocosDoCard`): a antiga
  Compreensão virou uma aba por card, e cada bloco do card é um card próprio (a síntese do card no topo; o bloco vazio
  com o motivo e «Gerar» quando dá). O número da aba conta os blocos com conteúdo. O Foco abre a Síntese; card
  desligado nos Ajustes fica esmaecido. Na relação «A e B», os blocos da relação (natureza, contatos, distinções,
  estudo) e as tabelas ficam na Síntese: eles não são os mesmos dos cards-receita.
- **Rótulo do item** (1.6.010): só nos blocos em que o catálogo o define (`catalogo._LIMITES`: Atributologia exige/
  mobiliza/desenvolve/compromete, Criteriologia, Efeitologia, Caracterologia, Holossomatologia, Relações…); nos outros,
  `bloco.produce_new` o descarta. Na tela, ele vai à margem direita de cada item; os itens seguem ordenados pelo
  rótulo, sem subtítulo (só «Áreas externas» nos Campos).
- **Dimensões** (1.6.011, `lib/dimensoes.ts` `DIMENSOES`, `DimensoesView`): os itens dos blocos reunidos pelo rótulo,
  entre blocos, em eixos fixos (1.6.012: um por rótulo): Exige (Atributologia e Criteriologia), Mobiliza, Favorece,
  Desenvolve, Impede, Compromete, Benefícios, Prejuízos, Efeitos neutros (Efeitologia) e os veículos (Holossomatologia:
  Soma, Energossoma, Psicossoma, Mentalsoma, Paracérebro). Sem IA nova; eixo vazio sai; à direita, o bloco de origem. Só por
  conceito (na relação «A e B», não).
- **Citações dos blocos** (1.6.013): os blocos e as sínteses dos cards conferem os [T#] contra a base deles (`verify`),
  fora do banco; por isso `result.citations` (no snapshot) é `bank.cited` mais todo [T#] citado no resultado
  (`citations.ids_in`). O «Gerar» sob demanda acrescenta os trechos que só ele cita (`arranjos.citacoes_novas`) e a
  tela os soma ao mapa (`useAddCitations`). Sem isso, a marca de um trecho citado só pelos blocos saía como texto.
- **Blocos desligados** (1.6.014, Ajustes › Blocos › Todos / Nenhum; 1.6.015: o grupo «Compreensão» virou «Blocos», com o
  cabeçalho igual ao das Abas): `cardsBlocos` = `["nenhum"]`
  (`planejador.NENHUM`) dá um plano vazio; `blocos_run.start` então não roda a ficha nem os lotes e publica o núcleo
  vazio na hora (o Grafo e a Relação não esperam). As abas dos cards e Dimensões ficam esmaecidas. O Foco e o Mapa
  ficam sem os blocos; o «Gerar» sob demanda não existe (sem ficha). Na relação «A e B», a Síntese de cada conceito
  sai mesmo assim (a Relação e as Tabelas leem o núcleo).
- **Card «Sentido»** (1.6.017): na Visão geral, logo abaixo dos termos buscados (por conceito, depois do seletor; a
  relação «A e B» não tem). Saiu da Canônica: é a lente montada antes dela (nota da léxica, seleção da semântica,
  repetidos) e lida depois pelos blocos, pela ficha e pela conferência. A lista de quem o lê é `sentido.READERS`.

- **Cards do registro** (`cards.py`): cada card declara aba, tipo, o que lê, a seleção, o executor, as conferências
  e o Ajuste, e (1.6.005) a apresentação: título, tom, ícone e o resumo do pedido. É a fonte única: a ordem dos cards
  de seção (`MODULOS`), os rótulos do Caderno e a tela saem dele. A tela lê `frontend/src/lib/registro.gerado.ts`,
  gravado por `python -m tools.exportar_registro` (na pasta backend); um teste falha se o arquivo ficar para trás. Um card só é produzido se a aba dele está marcada nos Ajustes; as essenciais (Visão geral,
  Compreensão, Busca léxica, Léxica expandida, Busca semântica, Canônica, Formas, Relatório)
  saem sempre; as Interrelações, com as Relações Interdisciplinares ligadas ou numa consulta de vários conceitos; e
  na consulta «A e B» a Relação e as Tabelas comparativas também. Ids das abas desde a 1.6.003: `compreensao`,
  `interrelacoes`, `terminologia`, `expandida` (antes `aprof`, `inter`, `cosmo`, `lexexp`; traduzidos na entrada).
- **Cards de blocos**: são receitas (`arranjos.CARDS`), listas de blocos — «Tipos e limites» = Taxologia +
  Desambiguação + Antonimologia. A aba Compreensão é o arranjo `compreensao_blocos`: a tela junta os blocos de cada
  receita, põe o Foco e a síntese no topo e recolhe os vazios numa linha, com o motivo e o botão «Gerar». O Mapa
  didático lê os itens dos blocos direto (1.6.005; sem o Dossiê montado de antes). Pesquisas salvas: só as do esquema de hoje (`schema.VERSAO`, 4) entram no histórico e
  abrem; as anteriores ficam no disco, sem migração nem leitura (1.6.004). Mudou um nome gravado, sobe a versão.
- **Caderno (Word)** (`report_docx*.py`): o catálogo de seções sai dos cards produzidos; as seções dos blocos entram
  sempre (`caderno_blocos`). **MEGACONS** (`megacons.py`): documento próprio, com as
  vitrines e a busca; o arranjo `megacons` está só declarado.
- **Relatório**: tempo, chamadas, tokens e o custo por etapa (`usage.py`; preços em `config.PRICES`, com as buscas na
  web e o contexto longo).

## 8. Ajustes que mudam o caminho

- **Perfis** (topo dos Ajustes): Econômico, Padrão e Profundo ajustam de uma vez os cards, as abas, os modelos e os
  esforços.
- **Compreensão**: os cards um a um, as Relações Interdisciplinares (desligadas no padrão) e a conferência dos
  blocos.
- **Abas**: o que mais é produzido (Mapa, Caderno, Neologia, Terminologia, Verbetes, Pensatas, Grafos).
- **O que estudar**, **Fontes**, **Tipo de busca**: o que entra na base de entrada.
- **Base canônica**: `aiPool`, `aiTotal`, `aiCanonCut`, `aiCanon`.
- **Redação**: itens por lista (teto de cada bloco) e tabelas.
- **Modelos e esforços** (1.6.006): três níveis (`config.AI_ROLES`): **rápido** (`model`/`effort`: lotes dos blocos,
  cards, porteira, ponte, sinônimos, grafo), **raciocínio** (`reasoningModel`/`dossieEffort`: Foco, Relação, Tabelas,
  Orquestrador, 2ª conferência no corpus) e **web** (`interModel`/`interEffort`: Relações Interdisciplinares). Cada
  papel de IA (`config.PAPEIS`) segue um nível; o Orquestrador e a 2ª conferência guardam o esforço baixo, e o
  corretor, «sem raciocínio» (`role_model`). A ficha e a síntese dos blocos têm modelo fixo, calibrado na medição.
