# 0001 — Três bases, sem exceções

**Data:** 08/11/2026 · **Estado:** aceita · emendada em 06/12/2026 (quarto modo, ver «Emenda»)

## Contexto

A auditoria de 08/11 (docs/historico/auditoria_bases_2026-11-08.md) achou cards e etapas que buscavam no corpus por conta
própria: Foco, «Refazer» dos Termos Associados, Sistematização abaixo do corte, Caderno, Cronologia, Grafo, buscas de
reserva do Sentido pelo corpus. Cada um deles criava trechos com outra nota, sem aspecto ou com numeração [T#] fora
da base canônica, e alguns pagavam a Decisions de novo.

## Decisão

A **base canônica** sai só da **base de entrada**; cada **base temática** sai só da base canônica. A nota e o aspecto
de cada trecho são dados uma vez, na base de entrada, numa escala só. Uma consulta com vários conceitos tem uma base
de entrada e uma canônica, com cada trecho marcado pelo conceito que atende.

**A regra (09/11; reescrita para não haver exceções, só categorias).** O app lê o corpus de três modos, e só três:

1. **Leitura de conteúdo** — todo trecho que um card lê para redigir, que aparece na tela ou que é citado vem da base
   temática do card, dentro da canônica, que sai da base de entrada. Para conteúdo, o corpus só é consultado na
   formação da base de entrada (busca léxica, busca semântica, verbete e glossário como trechos fixos).
2. **Leitura da língua** — o que o corpus diz sobre o vocabulário: quais formas um termo tem, quantas vezes cada uma
   aparece e onde, que uma sigla e o nome por extenso são o mesmo termo. É o que fazem a Porteira, o Thesaurus, as
   contagens (contagens.py) e o juízo de sinônimos (synonyms.py).
3. **Leitura de apoio** — o entorno («ver contexto») ou o verbete inteiro de um trecho que já está na canônica.

**A fronteira.** A leitura da língua nunca entrega trecho a um card, à tela ou ao banco de citações: devolve só
formas, números, posições e decisões («são o mesmo termo»). Quando ela mostra um trecho a um modelo (o juízo de
sinônimos manda à Decisions um parágrafo com os dois termos lado a lado), é só para a decisão sobre o vocabulário,
nunca para redigir. A linha é de propósito, não de origem: trazer conteúdo de fora «como vocabulário» viola a regra.
A leitura de apoio não cria trecho nem número [T#].

O teste `backend/tests/test_arquitetura_bases.py` lista, por categoria, os módulos que consultam o corpus; um módulo
novo nessa lista é uma decisão a tomar com o usuário.

**A porta (06/12/2026).** Toda leitura do corpus passa por `backend/app/corpus_gate.py`, e a chamada diz a categoria
(`corpus_gate.conteudo.occurrences(...)`, `corpus_gate.apoio.paragraphs(...)`). Cada categoria só tem as leituras que
a regra lhe permite: a de apoio não faz busca nova, a consulta livre não lê verbete. O teste falha se um módulo fora da
porta chamar as leituras do cliente do MainServer.

## Emenda (06/12/2026)

Decidida pelo usuário depois da auditoria estratégica de 06/12 (`docs/historico/auditoria-estrategica-2026-12-06.md`), que achou
cinco módulos lendo o corpus fora das categorias e o teste desta ADR vermelho.

1. **Quarto modo, consulta livre.** A Busca Corpus (`routes_corpus.py`) é uma ferramenta à parte da pesquisa: mostra
   o que o usuário buscou (`boolean_search`, `occurrences`) e nunca cria trecho da canônica, número [T#] nem base de
   card. Fica fora das três bases de propósito.
2. **Vitrines independentes.** Com `showcaseMode="independent"` (padrão de 05/12 a 06/12; desde então, opção nos
   Ajustes e padrão da Busca Corpus), as abas Verbetes e Pensatas
   fazem busca própria (semântica e léxica, `run_side.py`) em vez de ler a base de entrada. Elas mostram verbetes e
   pensatas e não citam [T#]; a exceção é aceita como leitura de conteúdo. `showcaseMode="canon"` continua lendo a
   base de entrada.
3. **Motor unificado da Porteira = leitura da língua.** `semantic_query.py` lê o verbete homônimo
   (`homonymous_verbete`, que `rare.py` usa para candidatos a sinônimo e a definição-âncora) e os parágrafos com o termo
   (`occurrences_multi`) para montar o vetor da consulta e a âncora de sentido da Decisions. Devolvem formas, vetores e
   decisões, nunca trechos a card, tela ou citação. `rare.py` fica só na leitura de conteúdo (um módulo, uma
   categoria).
4. **Modo BOT.** O Mini-Funil (`bot/mini_funnel.py`) também lê os verbetes-âncora da Enciclopédia (`verbete_full`) e
   fica na leitura de conteúdo, como as outras consultas dele. O BOT sai **desligado no padrão**
   (`DEEPRESEARCH_BOT_ENABLED=1` liga) até ter a sua própria ADR.

A regra passa a ter quatro modos; o teste `test_arquitetura_bases.py` lista o quarto como «consulta livre».

## Consequências

- A numeração [T#] é sempre a da canônica; não há T349 «de fora».
- Um card que precise de trecho ausente da canônica fica sem ele; a saída é refazer a pesquisa com outra consulta.
- Foco, «Refazer» e Sistematização perdem material que hoje buscam fora; o tamanho da canônica passa a pesar mais.
- Cronologia e totais deixam de ver o corpus inteiro: só o que a base de entrada trouxe.

## Detalhes (rodada 2)

- **Base temática:** cada card escolhe na canônica com a Decisions, porque a seleção muitas vezes é semântica; nota,
  aspecto, marca de conceito e BM25 servem de pré-ordem.
- **Base temática curta:** o card baixa o seu corte até o da canônica; se ainda faltar, mostra o que tem com o aviso
  «base insuficiente para este card».
- **Totais e Cronologia:** leem o total de ocorrências por obra que a busca devolve, registrado na base de entrada.
- **Foco e «Refazer»:** filtros sobre a canônica; sem trechos, o card diz isso e sugere uma nova pesquisa.
- **Grafo:** ~~a partir da base de entrada~~ — revisto na rodada 5: a base canônica gravada.
- **Ver contexto:** mostrar os parágrafos vizinhos de um trecho da canônica é leitura de apoio; não cria trecho nem
  número [T#].

## Limites (rodada 3)

> **Padrões vigentes (calibrados em 11/11, `config.DEFAULTS`):** 1000 trechos por obra, 6000 na base de entrada, 400
> na canônica, corte 2. Os máximos dos Ajustes continuam os abaixo (5000, 30000, 2000). Onde esta ADR fala em «800»
> na canônica, leia o padrão vigente; a regra (o teto é do usuário, não do Orquestrador) não mudou.

- Base de entrada: até 2000 trechos por obra (máximo 5000 nos Ajustes) e 15000 no total (vira Ajuste, máximo 30000).
  A busca semântica fica em 200, o teto do MainServer.
- Base canônica: até 800 trechos (máximo 2000), corte 3.
- Os limites são só do usuário, nos Ajustes; o Orquestrador decide quais cards rodam e o que cada um procura, nunca o
  tamanho nem o corte das bases. Assim a mesma consulta dá as mesmas bases e o custo fica previsível.

## Fronteiras (rodada 4)

- **Cronologia:** obras, datas e totais saem da base de entrada; o primeiro parágrafo de uma obra só é citado se
  já estiver na canônica (não vira trecho fixo).
- **Leitura de apoio:** abrir o entorno de um trecho («ver contexto») ou o verbete inteiro de um trecho (Vitrines,
  MEGACONS) é permitido quando parte de um trecho da canônica; não cria trecho nem número.
- **Porteira:** lê o corpus antes de haver bases (contagens, amostras, grafia) para decidir *o que* buscar: é leitura
  da língua, porque não escolhe trechos.

## Temática geral (lote 1)

- A Compreensão, a Sinonimologia e os cards sem triagem leem a **temática geral**: os fixos e até 200 trechos da
  canônica, com vagas por aspecto. A canônica de 800 é a fonte de onde cada card escolhe, não o texto que ele lê.

## Contagens, Grafo e corpus inteiro (rodada 5)

- **Contagens:** quantos parágrafos de cada forma (termo, variantes, família, derivados) há em cada obra, o total de
  um candidato nas obras escolhidas e a posição do primeiro parágrafo com o termo em cada obra — só números e
  posições, sem trazer trechos (leitura da língua, contagens.py). Neologia, família e Termos Associados leem daí.
- **Grafo:** monta e expande a partir da base canônica gravada na pesquisa (até 800 trechos), para ser refeito
  depois dela sem gravar a base de entrada; a expansão de um termo fica limitada à canônica («fora desta pesquisa»).
  Isto revê a Q11 (que dizia base de entrada).
- **Corpus inteiro:** saem o «Ampliar» do Grafo e o «Refazer no corpus inteiro» dos Termos Associados; para o
  corpus inteiro, a pesquisa escolhe todas as obras.

## Vários conceitos (lote 4, 09/11)

- **Paridade:** a base de entrada de cada conceito de «cada um» é formada como a do termo sozinho (busca léxica,
  núcleo, Família e Vizinhança do Thesaurus, sinônimos, busca semântica do conceito e a parte dele na semântica da
  pesquisa), uma vez; o conceito e a relação leem a mesma.
- **Canônica da consulta:** a união das canônicas dos conceitos. A cota de cada conceito é o teto dos Ajustes
  (800), o mesmo que ele teria sozinho; não se divide o teto entre os conceitos. Um trecho que atende a mais de um
  conceito tem um número [T#] só e a marca de todos («também em …» na aba Canônica).
