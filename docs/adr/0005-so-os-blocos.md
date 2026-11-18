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
- **Não verificado ao vivo** na implementação (por decisão, sem custo de medição): só os testes de unidade (na 1.6.003:
  backend 607, frontend 97) e o `tsc`/`eslint`/`ruff`. A próxima medição deve conferir custo, tempo e qualidade dos blocos
  relacionais com a triagem.
