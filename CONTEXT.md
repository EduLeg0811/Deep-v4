# DeepResearch

Pesquisa conscienciológica sobre o corpus de obras do MainServer: a consulta do usuário vira um conjunto de termos, os trechos encontrados passam por bases sucessivas e cada card monta a sua resposta a partir da sua base.

## Linguagem

### Corpus e consulta

**Corpus**:
As obras disponíveis no MainServer; a única fonte de trechos.
_Evitar_: PDFs, originais, acervo

**Trecho**:
Um parágrafo de uma obra do corpus, com obra, número e texto.
_Evitar_: passagem, entrada, registro

**Porteira**:
A leitura da consulta por IA que extrai a intenção de pesquisa e monta os termos de busca.
_Evitar_: interpretador, parser

**Termos de busca**:
Os termos nucleares da consulta com as suas variantes, locuções e sinônimos, montados pela Porteira.
_Evitar_: query expandida, palavras-chave

**Orquestrador**:
A IA supervisora que decide, para cada aba e card, o que a pesquisa faz.
_Evitar_: diretor, coordenador

### As três bases

**Base de entrada**:
Todos os trechos que a busca léxica e semântica encontrou no corpus com os termos de busca.
_Evitar_: Encontrados, base ampla, pool, found

**Base canônica**:
Os trechos da base de entrada escolhidos para a pesquisa, sem repetidos, redundantes ou irrelevantes; é ela que dá o número único [T#] de cada trecho.
_Evitar_: pool numerado, base principal

**Base temática**:
O subconjunto da base canônica que um card escolhe para o seu propósito; cada card tem a sua.
_Evitar_: base do bloco, seleção do card

**Trecho fixo**:
Trecho do verbete ou do glossário do termo, lido pelo título; entra na base de entrada e sempre passa para a canônica.
_Evitar_: fixos soltos, trecho obrigatório

**Nota**:
A avaliação 0–10 de relevância de um trecho para a consulta, com o seu aspecto, dada uma vez na base de entrada.
_Evitar_: score, rating, peso

**Conceito**:
Cada termo nuclear de uma consulta com mais de um; os trechos das bases levam a marca do conceito que atendem. Cada conceito tem a base de entrada e a cota da canônica que teria sozinho; um trecho que atende a mais de um conceito tem um número só e a marca de todos.
_Evitar_: parte, termo da relação

### Modos de ler o corpus

**Leitura de conteúdo**:
Ler trechos para redigir, mostrar ou citar; só pelas bases (base temática ← canônica ← entrada).
_Evitar_: busca própria, base paralela

**Leitura da língua**:
Ler o corpus para saber do vocabulário (formas, contagens, sinônimos); devolve formas, números e decisões, nunca trechos a um card, à tela ou às citações.
_Evitar_: exceção, consulta pontual

**Leitura de apoio**:
Mostrar o entorno ou o verbete inteiro de um trecho que já está na canônica, sem criar trecho nem número.
_Evitar_: exceção, consulta extra

### Cards

**Card**:
O que aparece na tela, numa aba, como resultado da pesquisa; todo card segue o mesmo contrato e é produzido pelo mesmo executor.
_Evitar_: seção especial, módulo avulso

**Etapa**:
O que alimenta os cards sem aparecer como card (Sentido pelo corpus, ponte, notas, triagem).
_Evitar_: card interno

**Contrato do card**:
O que o card declara: a aba, a categoria, como escolhe a sua base temática (com mínimo e máximo), o prompt e as conferências depois da redação.
_Evitar_: caso especial, configuração solta

**Categoria do card**:
Conteúdo (redige a partir da base temática), língua (lê só a palavra), apoio (verbete inteiro ou entorno de um trecho da canônica) ou visualização/contagem (mostra a canônica ou números, sem redigir).
_Evitar_: exceção, card especial

**Conferências**:
As verificações fixas, iguais para todo card de conteúdo: citação válida, card vazio, base insuficiente, tipo de item listado e repetição entre cards (só sinalizada).
_Evitar_: pós-processamento, ajuste do card

**Revisão do Orquestrador**:
Uma leitura, no fim, do resumo de todos os cards de conteúdo, que aprova ou manda refazer até 3 cards com uma instrução, numa rodada só. O card que não pode ser refeito (Foco, Sistematização, Termos Associados, tabelas) fica **apontado**: o motivo vai ao verso.
_Evitar_: controle de qualidade por card, revisão por IA de cada card

**Acepção**:
Um dos sentidos técnicos distintos em que o corpus usa o termo («consciência»: o ser × a lucidez). A Porteira propõe a acepção estudada e a pessoa confirma; os cards e a revisão a leem, e a nota da base não muda.
_Evitar_: sentido (no plano da Porteira, é o que a moldura de uma relação pede), aspecto

**Card pulado**:
Card de conteúdo que o Orquestrador, no começo, julga irrelevante para a consulta: aparece recolhido, com o motivo, e pode ser gerado depois («gerar mesmo assim»).
_Evitar_: card desligado (o que os Ajustes desligam), card vazio

