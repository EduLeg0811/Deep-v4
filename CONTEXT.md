# DeepResearch

Pesquisa conscienciológica sobre o corpus de obras do MainServer: a consulta do usuário vira um conjunto de termos, os trechos encontrados passam por bases sucessivas e cada card monta a sua resposta a partir da sua base.

## Linguagem

### Corpus e consulta

**Corpus**:
As obras disponíveis no MainServer; a única fonte de trechos.
_Evitar_: PDFs, originais, acervo

**Seleta**:
A Enciclopédia da Conscienciologia no corpus oficial (`ecwv`), editada por Waldo Vieira; os blocos dela não têm autor
próprio.
_Evitar_: EC-WV, Enciclopédia dos demais autores

**Trecho**:
Um parágrafo de uma obra do corpus, com obra, número e texto.
_Evitar_: passagem, entrada, registro

**Porteira**:
A leitura da consulta por IA que extrai a intenção de pesquisa e monta os termos de busca.
_Evitar_: interpretador, parser

**Sinônimo**:
Outro nome do mesmo conceito: trocado pelo termo numa frase, o assunto continua o mesmo. Entra na busca.
_Evitar_: chamar de sinônimo o item da «Sinonimologia» de um livro sem o teste

**Expressão relacionada**:
Expressão ligada ao termo que não nomeia o mesmo conceito, como a maioria dos itens das seções «Sinonimologia» dos
livros. Fica fora da busca, salvo se a pessoa a incluir. A «Antonimologia» lista termos divergentes, não antônimos.
_Evitar_: sinônimo, sinônimo canônico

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
O subconjunto da base canônica selecionado para cada card ou bloco; desde a 1.6.003, os blocos relacionais (`Desambiguação`, `Antonimologia`, `Autopesquisa`) saem da Etapa 1 da ficha (`ficha.RELACIONAIS`), os demais blocos saem da Etapa 2 (`ficha.blocos_llm`) e `tematica.py` atende apenas às Relações Interdisciplinares (`especialidades`).
_Evitar_: bloco ideativo (o nome antigo, até 18/11/2026)

**Bloco**:
A unidade de conteúdo da Compreensão (ADR 0004 e 0005): os itens de um aspecto do conceito (Definologia, Atributologia, Criteriologia…), redigidos com a base que a ficha do trecho dá a ele (com diversidade MMR quando excede o teto); um card é uma receita de blocos.
_Evitar_: bloco no sentido da triagem (isso é a base temática); bloco no sentido da Taxonomia (isso é o grupo)

**Grupo taxonômico**:
Um dos 4 a 8 conjuntos de trechos da base canônica que a aba Taxonomia descobre por afinidade de conteúdo, com critério, síntese e, quando denso, subgrupos; o que não forma grupo vai para os Aportes Singulares. Substitui o antigo bloco Taxologia (ADR 0008).
_Evitar_: bloco (na Taxonomia), categoria, estrato

**Base da conversa**:
Os trechos que o Modo BOT busca por conta própria no corpus para responder a uma pergunta (ADR 0006). Não é a base canônica de nenhuma pesquisa e não dá número [T#].
_Evitar_: Mini Base Canônica, canônica do BOT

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

**Conferência dos blocos**:
A verificação, no fim, de cada citação de cada item dos blocos (a que não sustenta sai), dos itens repetidos entre blocos e dos que pertencem a outro bloco («fronteira?»), com uma nota por bloco; o bloco reprovado é refeito uma vez. Substituiu a revisão do Orquestrador (saiu na 1.6.000, ADR 0005).
_Evitar_: revisão do Orquestrador (o nome antigo)

**Acepção**:
Um dos sentidos técnicos distintos em que o corpus usa o termo («consciência»: o ser × a lucidez). A Porteira propõe a acepção estudada e a pessoa confirma; os cards e os blocos a leem, e a nota da base não muda.
_Evitar_: sentido (no plano da Porteira, é o que a moldura de uma relação pede), aspecto

**Síntese**:
O card de blocos que redige, no topo da Compreensão, um texto corrido só com os [T#] dos seus blocos (id `sintese`; até a 1.6.002, «Dossiê», `dossie_blocos`).
_Evitar_: dossiê (o texto redigido à parte, que saiu na 1.6.000)

**Foco da pesquisa**:
A resposta ao foco da consulta, escrita sobre os itens dos blocos do conceito, depois da síntese (1.6.003); não lê a base de novo.

