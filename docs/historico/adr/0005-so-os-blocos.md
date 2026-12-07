# 0005 — Só os blocos: um caminho para a Compreensão

**Data:** 18/11/2026 · **Estado:** implementada na 1.6.000 · Substitui o convívio dos dois caminhos da ADR 0004

## Contexto

Na 1.5.052 a pesquisa tinha dois caminhos depois da base canônica: o dos cards de hoje (Dossiê, triagem de 9 bases
temáticas, Analogias, Descritores, Casuística, Autopesquisa, Desambiguação, Sistematização e a revisão do
Orquestrador) e o dos blocos (ADR 0004), atrás da aba «Compreensão (blocos)». Os dois liam a mesma canônica e
redigiam o mesmo território, e o caminho dos blocos ainda rodava parte dos cards de hoje como fonte. Isso custava
leituras repetidas da base, camadas que se sobrepunham (a revisão do Orquestrador e a conferência dos blocos; a
Sistematização e os blocos), dois esquemas de dados e uma tela com um ramo por caminho. As Relações
Interdisciplinares (de 7 a 14 áreas, uma chamada com busca na web por área, esforço alto) eram a etapa mais cara.

## Decisão

1. **Os blocos são a Compreensão.** Saem os cards `dossie` (o Dossiê redigido à parte), `analogias_atributos`,
   `analogias_parafatos`, `analogias_campos`, `analogias_antagonicos`, `casuistica`, `autopesquisa`,
   `desambiguacao`, `descritores` e `sistematizacao` (`cards.SAIRAM`), e os módulos `sistematizacao.py`,
   `review.py` e `descriptors.py`. Saem as abas Dossiê, Sistematização e «Compreensão (blocos)»; a aba Compreensão
   é o arranjo `compreensao_blocos` e sai sempre. O Mapa didático lê os blocos (`resultadoParaMapa`).
2. **Blocos relacionais com fonte própria.** Desambiguação, Antonimologia e Autopesquisa são redigidos nos lotes,
   como os demais, mas a base vem da triagem temática (`bloco.bases_relacionais`), porque a ficha quase não marca
   trechos para eles. A triagem roda só se um card pedido os usa.
3. **Uma conferência só.** A revisão do Orquestrador sai; a conferência dos blocos (citações, repetição, fronteira,
   nota, refazer uma vez) é a única camada de controle.
4. **Produção por card.** Os cards da Compreensão escolhem-se um a um nos Ajustes (vazio = todos; o Dossiê
   sempre); o planejador só redige os blocos dos cards pedidos e pertinentes.
5. **Perfis.** Econômico, Padrão e Profundo, no topo dos Ajustes, ajustam de uma vez os cards, as abas, os modelos,
   os esforços, a conferência e as Relações Interdisciplinares.
6. **Relações Interdisciplinares desligadas no padrão.** Ligam-se nos Ajustes (grupo Compreensão) ou pelo perfil
   Profundo; de 3 a 6 áreas (`interdisciplinar.MIN_AREAS`, `MAX_AREAS`), esforço médio. Ligadas, os itens vão ao
   bloco Campos, como externos, e à aba Interrelações.
7. **Esquema do resultado com versão.** `result.json` passa à versão 2 (`schema.py`): `sombra` vira
   `ficha{conceitos, versao}` e `blocosNovos` vira `blocosProducao`. As pesquisas antigas são migradas na leitura
   (`pipeline.load_saved`); a tela mostra, para elas, o dossiê e os cards de antes, com um aviso.
8. **Ajustes que saíram:** `sistematizacao`, `orchestratorReview`, `fichaSombra`, `blocosNovos`, `compModel`,
   `compEffort`, `sistModel`, `sistEffort` (o frontend os apaga na migração `dr.migr.blocos16`). A API ainda aceita
   os ids antigos de aba em `tabs`, para os clientes antigos, e os ignora.

## Consequências

- Uma leitura da canônica por bloco, em vez de uma por card e outra por bloco; menos chamadas por pesquisa.
- O padrão deixa de pagar as buscas na web das Relações Interdisciplinares.
- Perde-se a Sistematização em 12 seções e os Descritores como cards; o conteúdo deles está nos blocos (Taxologia,
  Criteriologia, Efeitologia…).
- As pesquisas antigas continuam abertas, mas não se refazem por partes: para ter a Compreensão em blocos, é preciso
  pesquisar de novo.
- **1.6.002:** a Relação «A e B», as Tabelas comparativas e o Grafo voltam a ter a definição nuclear e as relações
  tipadas, agora lidas do núcleo dos blocos (publicado assim que o lote dele volta); a triagem dos relacionais corre
  em paralelo à ficha, e a base fraca deles desce ao corte da canônica. Saíram as instruções das Analogias e do
  Dossiê (`prompts_cards`, `prompts_dossie`); ficam os rótulos e o que lê as pesquisas antigas.
- **1.6.003:** um plano só — o Orquestrador não pula mais cards (saíram o «pular» e o «gerar mesmo assim») e dá as
  lentes dos blocos relacionais, que vão ao cabeçalho de cada bloco no lote. O Foco passa a ser uma síntese sobre os
  itens dos blocos; as Tabelas começam por «Os conceitos lado a lado», montada pelo código; a Relação lê o núcleo.
  Nomes: a etapa `dossie` vira `canonica`, o card `dossie_blocos` vira `sintese` (Síntese), as abas `aprof`, `inter`,
  `cosmo` e `lexexp` viram `compreensao`, `interrelacoes`, `terminologia` e `expandida` (esquema 3, migrado na
  leitura). A aba Interrelações só sai com as Relações Interdisciplinares ou com vários conceitos. O legado do
  frontend fica num componente só de leitura (`results/legado.tsx`).
- **1.6.004:** sai o legado. As pesquisas de esquema anterior ao 3 não entram no histórico nem abrem (os arquivos
  ficam no disco; «Apagar todas» os remove); saíram as migrações na leitura (`schema.py` só confere a versão), os
  leitores do dossiê, da Sistematização, das Analogias e dos cards pulados, no backend e no frontend
  (`results/legado.tsx`), e os testes deles. Ficam as migrações dos Ajustes guardados no navegador (`lib/settings.ts`).
- **1.6.005:** um formato e um registro. A Relação «A e B» é gravada em blocos (`relation.blocos`), como a
  Compreensão, e a tela a mostra com os mesmos itens (`RelacaoView`); o Mapa didático monta os eixos direto dos itens
  dos blocos. Saíram o `DossieView`, o adaptador `resultadoParaMapa`, os leitores do Dossiê no mapa,
  `prompts_dossie.py` (a instrução da expressão composta, que já não chegava a nenhum pedido) e os nomes `dossie`,
  `dossieNote`, `dossieComposite` e `dossieData` (agora `aviso` e `composto`; esquema 4). O registro dos cards
  (`cards.py`) passa a ter a apresentação (título, tom, ícone, resumo do pedido) e a ordem dos cards de seção; a tela
  (`lib/registro.gerado.ts`) e o Caderno derivam dele, em vez de tabelas próprias. Fica o nome do Ajuste
  `dossieEffort` (o contrato dos Ajustes guardados).
- **1.6.006:** um núcleo por conceito, três níveis de modelo e a aba Formas. (a) O sentido de cada conceito
  (natureza e polaridade pela Decisions, as notas da base, o artigo) sai de um só método, `concept_sense`, na pesquisa
  única e em cada conceito de «A e B» (antes, duas cópias que divergiam: a de vários conceitos só chamava a Decisions
  se a regra local falhasse). A gravação única em `conceitos[]` (a pesquisa de um termo como `parts[0]`, esquema 5)
  ficou para depois: são cerca de 120 leituras dos campos do conceito no topo do resultado, em 30 arquivos, e a
  maioria das fixtures; sem uma pesquisa ao vivo para conferir, o risco é maior que o ganho agora. (b) Os 11 pares
  modelo/esforço por papel viraram 3 níveis (rápido, raciocínio, web; `config.PAPEIS` diz o nível de cada papel e o
  esforço próprio que ele guarda, para o custo de antes); os 16 Ajustes antigos saem dos guardados. Muda: a 2ª
  conferência no corpus passa do gpt-6.1-sol ao modelo de raciocínio (terra · baixo). (c) Thesaurus e Família
  Léxica numa aba só, «Formas» (ids antigos traduzidos); a Neologia deixou de repetir os derivados e as formas (os
  cards `neo_derivados` e `neo_formas` e as seções do Caderno saíram; os dados ficam em `neologia` para os Termos
  Associados não repetirem).
- **1.6.007:** decidido não mover a gravação para `conceitos[]` (esquema 5). Análise: o conceito já tem o mesmo
  formato nos dois lugares (as mesmas chaves no topo da pesquisa de um termo e em cada `parts[i]`); a tela já lê por
  um adaptador só (`useMultiSelection` monta `r` da parte escolhida); só 2 leitores no backend e 4 na tela
  procuravam a parte à mão. Mover a gravação mexeria em cerca de 120 leituras e na maioria das fixtures sem mudar
  nenhum resultado. Feito no lugar: o contrato do formato (`schema.CHAVES_CONCEITO`, conferido nos dois escritores
  por `tests/test_conceito.py`) e um acessor único (`schema.conceito`/`conceitos`; na tela `lib/conceito.ts`,
  `partOf`). A divergência que importa não é de gravação, é de caminho: a base de entrada do conceito tem dois
  construtores (`run_lexical` para um termo, `run_multi.form_entrada` para cada conceito de vários), e o Caderno de
  vários conceitos sai em blocos por conceito, sem o catálogo de cards da pesquisa de um termo. Unir a base de
  entrada muda o que entra na canônica e só se decide com medição ao vivo.
- **1.6.008:** a barra de abas em dois níveis, com os grupos na ordem do pipeline: Bases (Visão geral, Léxica,
  Léxica expandida, Semântica, Canônica), Termo (Formas, Terminologia, Grafos), Verpon (Neologia), Vitrines
  (Verbetes, Pensatas), Blocos (Compreensão, Interrelações), Saída (Mapa, Relatório, Caderno). As Formas antes da
  Terminologia porque saem do Thesaurus, sem esperar a canônica; as Vitrines antes dos Blocos porque leem a base de
  entrada, e os blocos são a última redação.
- **1.6.009:** a Compreensão saiu da barra: cada card-receita é uma aba do grupo Blocos (ids = os dos cards), e cada
  bloco dentro dele é um card separado. Os ids salvos `compreensao` (exibição por aba) passam a `sintese`. Na relação
  «A e B», só a Síntese tem conteúdo (os blocos da relação não correspondem às receitas); as outras abas de card
  ficam esmaecidas com o motivo.
- **1.6.010:** o rótulo do item só vale nos blocos que o catálogo pede; fora deles a IA copiava a pergunta do bloco
  («Com que técnicas?») ou inventava uma categoria («exemplos», «fenômenos»). O prompt diz isso e o código descarta o
  resto. Na tela, o rótulo fica alinhado à margem direita do item, em vez de subtítulo de grupo.
- **1.6.011:** aba Dimensões no grupo Blocos: uma leitura transversal dos itens pelo rótulo (o que o conceito exige,
  mobiliza, favorece, impede; benefícios e prejuízos), em eixos declarados no frontend. Os rótulos de um bloco só
  (veículo, tipo de relação, especialidade, natureza) ficam fora: dariam cards de um bloco, repetindo as abas dos cards.
- **1.6.012:** nas Dimensões, um eixo por rótulo (Favorece ≠ Desenvolve, Impede ≠ Compromete, mais Efeitos neutros)
  e os cinco veículos da Holossomatologia; só o «Exige» junta dois blocos. Sem IA nova.
- **1.6.013:** marcas de citação que não abriam: os trechos citados só pelos blocos ou pelas sínteses dos cards não
  entravam em `result.citations` (a conferência deles é fora do banco). O snapshot passou a exportar todo [T#] citado
  no resultado, e o «Gerar» sob demanda grava e devolve os trechos novos. As pesquisas já gravadas não se recuperam
  (os textos desses trechos não foram salvos).
- **1.6.014:** os blocos podem ser desligados (Ajustes › Compreensão › Nenhum): sem ficha, sem lotes, sem sínteses.
  Antes, a Síntese era fixa e a lista vazia queria dizer «todos», e uma pesquisa só de vitrines pagava o núcleo.
- **1.6.015:** nos Ajustes, o grupo «Compreensão» virou «Blocos» (o nome do grupo na barra), com o cabeçalho do Ajuste
  «Abas» (contagem e Todos / Nenhum); a lista das abas «sempre» não traz mais a Compreensão.
- **1.6.016:** pesquisa só de vitrines com Blocos › Nenhum (paracérebro, 19/11): a etapa Seções saía como erro
  («0/0 seções», nenhuma seção a fazer) e a dos blocos dizia «sem base canônica». Agora: Seções «pulada» com o motivo,
  e os blocos «desligados nos Ajustes». A etapa «Compreensão» do painel de progresso virou «Blocos».
- **1.6.017:** o card «Sentido» passou da Canônica para a Visão geral: é a lente da pesquisa, montada antes da base
  (nota da léxica, seleção da semântica, repetidos), e não um recorte dela. A lista de quem o lê (`sentido.READERS`)
  ainda citava o Dossiê, as Analogias e a Sistematização (saíram na 1.6.000): agora traz a ficha, os blocos e o Foco.
- **Não verificado ao vivo** na implementação (por decisão, sem custo de medição): só os testes de unidade (na 1.6.003:
  backend 607, frontend 97) e o `tsc`/`eslint`/`ruff`. A próxima medição deve conferir custo, tempo e qualidade dos blocos
  relacionais com a triagem.
