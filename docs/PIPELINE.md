# Pipeline da pesquisa — do termo às abas

**Estado:** 21/12/2026, versão 1.7.086 (contador interno, regra 25 do `DECISOES.md`), com os itens do
`docs/STATUS.md` fechados até 08/12. Este é o documento de referência do fluxo; quando ele e o código divergirem,
vale o código (os arquivos estão citados em cada etapa). Decisões: `docs/DECISOES.md`. Vocabulário: `CONTEXT.md`.

Há um tronco comum até a base canônica e, depois dela, os blocos (ADR 0004; desde a 1.6.000, ADR 0005, o único
caminho da Compreensão).

```
porteira ─► busca léxica + semântica ─► base de entrada (notas da Decisions) ─► base canônica [T#]
                                                                                     │
                 planejador · ficha do trecho · bases relacionais (triagem) ◄────────┘
                 · lotes de blocos · conferência · síntese · cards-receita
                                         │
                                         ▼
                       abas, Artigo (.docx), Caderno (Word), MEGACONS
```

Em paralelo a tudo isso, sem depender da canônica: Neologia, Thesaurus, Família Léxica, Grafo e as vitrines (que
leem a base de entrada).

## 1. Porteira (antes da pesquisa)

`speller.py`, `interpret.py`, `acepcao.py`, `rare.py`, `radicais.py` (os sufixos de derivação e os cortes, que as
formas, a Família e o tesauro usam), frontend `components/porteira/` e `components/TermChoice.tsx`.

- Corrige a grafia (Decisions e, se houver o que corrigir, o LLM); a última palavra é do vocabulário do corpus
  (`speller._is_typo_fix`): o que os textos usam não é erro e não vira outra palavra parecida.
- Lê as várias palavras fora do Thesaurus pelo corpus todo (`compound.classify`, regra 27 do `DECISOES.md`): a
  locução («recuperação de cons», contada com «recuperação dos cons») é uma expressão só, que a busca léxica procura
  com as suas formas; a porteira oferece as partes separadas num link. Conceitos que só andam juntos («tenepes
  ofiex») abrem a escolha entre cada um, a relação e a frase. Na locução, a Família são expressões com ela inteira
  («recuperar os cons»), os sinônimos saem também dos trechos vizinhos pela busca vetorial, e nenhuma palavra solta
  dela entra na busca (também na Busca Corpus).
- Lê a consulta (gpt-6-luna): um conceito, uma relação («A e B»), um contraponto, um conceito visto por uma área ou
  num contexto, uma pergunta.
- Nas consultas compostas, associa cada subpergunta aos seus alvos. A pesquisa comporta até quatro perguntas,
  quatro alvos por pergunta e seis no conjunto. Os itens que excedem essas cotas geram avisos no aplicativo e no Caderno.
- Propõe a acepção, quando o corpus usa o termo em mais de um sentido.
- Abre os níveis do «O que estudar» (Ajustes): termo literal → Família Léxica → Campo Semântico. A pessoa confirma as
  formas da família e os sinônimos (os marcados vão à busca; os desmarcados ficam fora). «Perguntar» só pergunta com a
  porteira em Variantes; em Grafia ou Desligada, a pesquisa estuda o termo literal.
- A forma da família que não tem o radical do termo com o prefixo dele («ressoma» e «soma» em «dessoma») começa
  desmarcada, com o motivo (`radicais.da_familia`, na triagem); a pessoa pode incluí-la. As vagas da família ficam para
  as formas seguintes.
- Se as obras mudam com as órbitas abertas, as contagens, os sentidos e os sinônimos são lidos de novo nelas. As formas
  que a pessoa marcou ou tirou e a nuance ficam; o sentido volta ao sugerido.
- Na **Busca Corpus**, com vários conceitos, cada um leva o seu campo (`run_lexical._resolve_corpus_concepts`): em
  Unificados, as formas entram na consulta dele; em Separados, vão à Léxica expandida. O Prefixo das palavras não se
  aplica ao estudar a ideia: valem as formas da porteira, com aviso no resultado. Na busca só semântica as formas não
  entram, e a tela diz isso: valem o termo, a acepção e a nuance.
- Mostra uma tela de confirmação por consulta, numa de três formas conforme a entrada (regra 11 do `DECISOES.md`): a
  escolha da relação (`RelationChoice`), as órbitas do termo (`TermOrbit`) e, de reserva, a árvore (`TermTree`), em
  que um clique no galho confirma a consulta.
- As órbitas têm a vista «Anatomia e família» (`PorteiraFamilyMap`): o radical dissecado (ou a locução) no centro,
  Prefixados e Sufixados nas laterais, Mesmo conceito no alto, locuções embaixo; a espessura do fio diz os parágrafos.
  As duas vistas se animam enquanto os sinônimos e a família estão a caminho.

## 2. Lançamento da pesquisa

`pipeline.py` (a fila), `puladas.py` (as etapas que os Ajustes desligam: mostradas puladas na criação e consultadas por
cada `start_*` com `ResearchRun.pula`) e `research.py` (`ResearchRun.run`, a ordem de tudo).

- O **Orquestrador** (`orchestrator.py`, gpt-6.1-terra) corre logo no início, em paralelo. Ele decide **o que** cada
  aba estuda, nunca **quais** abas existem: o objetivo que serve de lente às notas, a frase da busca semântica, as
  perguntas da pesquisa e as lentes dos blocos relacionais e das Especialidades (desde a 1.6.003, um plano só: não
  pula cards). O código confere cada escolha; o que não passa volta à tabela
  de regras.
- **Contexto** (`run_context.py`): glossário, verbete homônimo da Enciclopédia e o **sentido pelo corpus**
  (`corpus_sense.py`: a Decisions escolhe os parágrafos das obras que definem o termo; o texto fica literal).

## 3. Busca: léxica e semântica vetorial

`run_lexical.py`, `run_side.py`, `rare.py`, `compound.py`.

**Fontes** (`fontes.py`, `mainserver.lexical_catalog`; regras 29 a 31 do `DECISOES.md`): as obras são as fontes
pesquisáveis do catálogo léxico do MainServer, pelo `indexId` oficial (a Enciclopédia oferece `ecwv` e `ec-all`,
selecionáveis individualmente ou juntas; o Léxico de Ortopensatas tem a tabela, `lo-tab`, e a introdução,
`lo-intro`). A rota confere a seleção antes de começar (422 com o
motivo) e cada chamada léxica confere os IDs de novo. O `corpusFingerprint` do catálogo vai à proveniência e às chaves
dos caches que guardam posições; o entorno de um trecho citado só abre na mesma revisão e com o mesmo ID nativo. O
tesauro guarda formas, não posições: se o corpus muda, ele segue em uso, com um aviso na pesquisa, até
`scripts/build_thesaurus.py` (cerca de 1 min). Um sinônimo só entra nele com o veredito da Decisions API sobre o par
(`thesaurus/equivalencia.py`, regra 33 do `DECISOES.md`) ou com a decisão da pessoa em
`data/thesaurus_decisoes_dono.txt` (a página local `backend/tools/decidir_sinonimos.py` mostra os pares em dúvida e grava
a escolha). As seções de sinonímia dos livros, o meio dos textos (`--minerar`) e a IA de texto
(`scripts/propor_sinonimos.py`) só propõem. Os vereditos ficam em `data/thesaurus_relacoes.json`, e a reconstrução
pergunta só sobre os pares novos. O que não é sinônimo fica como expressão relacionada (`related`), fora da busca: a
porteira a mostra desmarcada (classe «relacionado» da triagem), e a pessoa pode incluí-la. Cada
fonte tem um apelido (`frontend/src/lib/apelidos.ts`, pelo `indexId`), o nome dos lugares curtos: o card Fontes dos
Ajustes (um ícone alterna apelidos e nomes completos), as obras da tela inicial, a Taxonomia e as listas do BOT.
Nos Ajustes e nos cards de resultados, os nomes completos são «Enciclopédia - Autores» e «Enciclopédia - WV».
Os cards das duas fontes omitem a página. Na EC-WV, a linha de metadados mostra «Autor: Waldo Vieira» e a
especialidade com apenas a inicial maiúscula.

**Léxica** (MainServer, por obra, BM25):
- conta e pagina ocorrências no corpo do trecho. O nome do verbete serve de identificação no card.
- agrupa os trechos da aba Léxica por verbete ou capítulo, mesmo se o ranking intercalar partes distintas.
  A divisória horizontal aparece entre partes, e cada item de lista abre seu próprio trecho.
- ao exibir um relatório gravado da Busca Corpus, retira da lista os achados antigos que casaram só no título.
  O arquivo gravado permanece disponível com os dados da execução original.
- nos cards, o termo principal fica em amarelo, as formas da família léxica em verde e os sinônimos em violeta.
- o termo literal e as flexões dele, numa só busca ordenada por BM25, que pontua o termo e as flexões como um termo
  só; as formas de cada camada abaixo também (a consulta com E, NÃO, frase, curinga ou palavras diferentes por OU vai
  à busca booleana, que devolve os parágrafos na ordem da obra);
- com o Campo Semântico, as camadas: **Família** (derivados do mesmo radical, do Thesaurus; até `familyMax` = 12
  formas), **vizinhança** (sinônimos que o Thesaurus registra), **sinônimos do campo** (os da porteira; sem eles, os
  que a IA sugere e o corpus confirma) e as **expressões irmãs** (locuções que compartilham palavras com o termo);
- frase sem ocorrência exata: os termos juntos no mesmo parágrafo, cada um em qualquer das formas que o Thesaurus lhe
  dá (a própria, as variantes e as prefixadas: «comunexes», «autoparaprocedência»), depois com variações (prefixo),
  depois separados.

**Semântica** (MainServer, embeddings): a frase do Orquestrador (ou o termo), acima da similaridade mínima (0,40).
Na busca **híbrida** (o padrão), entram só os trechos **sem** o termo literal (os com ele já vieram da léxica): saem
os que a léxica mostrou e os que satisfazem a consulta léxica **inteira** (`textutil.query_matches`: `&` pede todas as
partes, `|` uma delas, `!` nega). Com o vetor do termo, o MainServer recebe essa consulta para tirar os repetidos antes
de escolher os candidatos (com o radical ligado, `recuperação* & de* & cons*`, e não só a frase do termo).
O vetor da busca (`semantic_query.py`) é a média de até 12 parágrafos-exemplo do termo (`pick_examples`: de preferência
com 150 caracteres ou mais, no máximo 2 por obra) somada ao sentido declarado (acepção, explicação, glossário), ou ao
termo sozinho, sem ele. Na Busca Corpus e nas vitrines independentes, a nota da IA recebe esse sentido e os 2 primeiros
exemplos. A aba Semântica da Busca Corpus só mostra trecho com nota de 0,4 ou mais (`steps.SEMANTIC_MIN`), ou o corte
da base canônica, se for maior.
Sem índice semântico no inventário do MainServer (`mainserver.semantic_available`, regra 32), a semântica não pede
overview, vetores nem o embedding da consulta: a etapa termina com «sem índice semântico no MainServer», a
proveniência marca `semanticUnavailable` e a léxica segue sozinha; a pesquisa só semântica é recusada (409).
O índice R3 acha unidades em três camadas: parte de um parágrafo (L0), o parágrafo ou item (L1) e parágrafos
consecutivos (L2). O trecho leva à tela a camada, os parágrafos dela e o que a situa (`steps.unit_fields`:
`unitLayer`, `unitSpans`, `unitContext`). O card mostra o trecho encontrado, com os indicadores de contexto abaixo
do texto. Em L0, «Recorte» indica parte de um parágrafo, destacada no parágrafo inteiro ao abrir o painel. Em L2,
«Bloco» indica que o painel abre a unidade completa. O card mostra o parágrafo da posição citada, ou o primeiro
quando a posição não identifica um parágrafo do bloco. A posição do trecho é o `lexical_row` (no R3 o
`metadata.number` é a numeração da própria obra, que segue no «Nº»).
Itens encontrados com o mesmo enunciado na obra aparecem juntos, na ordem da lista. Cada item abre seu
próprio trecho. Na Léxica, na Semântica e na Híbrida, a listagem mostra cada indicador uma só vez, em uma linha
no rodapé acima dos metadados comuns. O número do parágrafo identifica o trecho internamente e fica fora dos cards.
Na Léxica e na Semântica, o ID nativo do EC-ALL identifica o primeiro parágrafo de Definologia, Questionologia,
Fatologia e Parafatologia. O card exibe a epígrafe em negrito e, na Definologia, põe o título em itálico quando ele aparece no texto.
A formatação é feita na tela e preserva o texto citado e as posições dos recortes.

O trecho achado recebe os parágrafos ligados a ele pelas marcações do corpus (`clusters.enrich_items`), priorizando
os parágrafos anteriores em dependência estrita (`depends`, `continues`, `fragment`) e sendo mais seletivo em cadeias
longas de desenvolvimento (`develops`). Na leitura léxica (`steps.lexical_item`), os campos `continuity`, `dependency`,
`paragraphRole`, `list_intro_text` (fonte primária do **Enunciado** de listagens) e `question` vêm direto do
`metadata` do MainServer. Na **Busca Corpus**, a aba **Bases** abre inicialmente na sub-aba **Léxica** (exceto em
pesquisa exclusivamente semântica), o **Panorama por obra** recolhe inicialmente as obras zeradas em «N obras sem
resultados», e os cards distinguem dependência estrita de continuidade de ideia. O bloco semântico já reúne os seus
(`unitSpans`) e só recebe o começo da sequência, quando falta: nenhum parágrafo se repete.
O painel **Trecho no corpus** reúne o trecho, os parágrafos ligados e os textos de apoio guardados na pesquisa.
A mesma formatação do EC-ALL aparece nos parágrafos do painel, na Base Canônica, na prévia das citações [T#]
e nos trechos do Thesaurus, da Neologia e da Taxonomia quando o ID nativo identifica o parágrafo original.
Em qualquer parágrafo da Argumentologia, uma epígrafe inicial de uma só palavra seguida de ponto ou dois-pontos
é exibida em negrito com a pontuação original.
No recorte semântico do painel, os offsets são aplicados ao texto original antes da formatação visual.
O tamanho do texto, as entrelinhas e o espaço entre parágrafos seguem o controle de visualização da tela,
inclusive nas citações abertas pelo BOT.
Na tela de resultados, arraste a divisória para ajustar a largura do painel. O navegador guarda a nova largura,
e um duplo clique na divisória restaura a medida inicial.
O painel de citações do BOT Grounded usa a mesma divisória e guarda sua própria largura.
O parágrafo encontrado recebe fundo âmbar suave. Os associados usam o fundo da superfície e uma barra lateral.
Em tela estreita, abre na parte inferior da tela. Um item de lista com enunciado abre com entorno 0. O botão **+** mostra os
parágrafos vizinhos enquanto esse item está aberto. Para os demais trechos, o entorno segue a preferência de leitura,
com padrão 1. O enunciado e os parágrafos ligados por continuidade aparecem mesmo em entorno 0.

Tudo isso, mais os **trechos fixos** (o verbete e o glossário), forma a **base de entrada** (`bases.Entrada`).

O que cada obra traz além dos parágrafos do termo sai de um plano (`run_lexical.PlanoEntrada`): as formas do núcleo, as
camadas (Família, vizinhança), os sinônimos, as expressões irmãs e as linhas da busca semântica do termo raro. Cada
obra é lida por `extras_da_obra`, e os extras dela recebem a nota no lote daquela obra, em paralelo às outras. A obra
que falha conta como buscada (`fetch_counted`): o sentido pelo corpus não espera pela obra fora do ar.

**Vários conceitos, «cada um»** (regra 9 do `DECISOES.md`): cada conceito é buscado e avaliado como seria sozinho. Ele
busca a mesma consulta, com as variantes (`ResearchRun.term_query`), e tem o seu sentido pelo corpus, tirado dos
Encontrados dele (`concept_corpus_sense`; com verbete homônimo, não é calculado). A nota dos trechos dele usa a pergunta
que ele teria sozinho (`concept_rate_input`): o termo e o verbete dele, ou, sem verbete, o sentido pelo corpus e o
bloco dele no glossário. A base de entrada do conceito (`run_multi.form_entrada`) monta o seu `PlanoEntrada` e passa
pelo mesmo `extras_da_obra` do termo; a busca semântica do conceito raro também é lida por obra, só nas obras da
pesquisa. A busca semântica do conceito usa a consulta dele com as variantes do Thesaurus; na híbrida, saem os trechos
que citam o termo ou que a léxica já trouxe. Se o conceito é booleano decide a consulta digitada, não as variantes.

## 4. Notas da Decisions e base canônica

`run_lexical.py` (as notas), `funnel.py` e `bases.canonica` (a canônica, só o cálculo; as entregas ficam em
`run_concept.canon`).

1. **Nota**: cada trecho selecionado para avaliação recebe da Decisions API uma nota contínua de 0 a 10 (quanto acrescenta
   sobre o conceito), com o objetivo do Orquestrador como lente. Teto: `aiPool` = 1.000 trechos por obra e
   `aiTotal` = 6.000 somados (acima disso, os primeiros pelo BM25 e, mais fundo, os que trazem o termo no título, em
   negrito ou na Definologia). A busca começa com uma faixa por obra e só avalia as próximas quando a cobertura
   ainda é insuficiente. Recusas e respostas indisponíveis ficam com estados distintos; o lote que falha ou não
   responde no prazo vai ao log em nível de aviso, com a etapa e o número de perguntas.
2. **Base canônica** — o único lugar de corte e de teto:
   - os fixos entram sempre, e também as fórmulas «Termo: …»;
   - os demais, acima do corte (`aiCanonCut` = 2; abaixo de 1,5 o trecho só menciona o termo e sai sempre), até o
     teto (`aiCanon` = 400);
   - os elegíveis recebem o **aspecto** (definição, características, tipos, contextos, relações, contrapontos,
     fenômenos, atributos), e há mínimo por obra e por aspecto e cotas por camada (Família 25%, vizinhança 15%,
     sinônimos 25%);
   - paráfrases saem: cada vaga vale a nota menos a parte das palavras que o trecho tem em comum com o que já entrou
     (num trecho curto, só conta a mesma frase reescrita; os vetores não entram: dois trechos do mesmo tema ficam tão
     próximos quanto uma paráfrase);
   - os trechos são numerados **[T#]**; é por esse número que todo card e todo bloco cita, e cada citação é conferida
     contra o banco de citações (`citations.py`).
   - todo pedido à IA e à Decisions sai do cliente (`mainserver.llm`, `mainserver.decide`) com a palavra que a
     ênfase Markdown parte ao meio juntada (`textutil.sem_enfase_partida`: `autotraf*****o*****r` → `autotrafor`);
     o texto gravado do trecho, que a tela e o Caderno mostram, fica como está no corpus.

## 5. Compreensão: os blocos (ADR 0004 e 0005)

`blocos_run.py`, `ficha.py`, `planejador.py`, `bloco.py`, `tematica.py`, `conferencia.py`, `arranjos.py` (as
receitas dos cards em `receitas.py`); contrato de cada bloco em `docs/catalogo_blocos.md`. Depois da canônica,
`compreensao.finalizar` declara a ordem: blocos, conferência, síntese, tabelas (vários conceitos), Foco, Taxonomia,
captura final e limpeza. Desde a 1.6.000 é o único caminho: não há mais Dossiê redigido à parte,
Analogias, Descritores, Casuística, Sistematização nem revisão do Orquestrador. A etapa da base é `canonica` (até a
1.6.002, `dossie`).

1. **Planejador**: os cards escolhidos nos Ajustes (Compreensão › cards; a Síntese sempre; vazio = todos) dão os
   blocos a redigir. Antes, uma pergunta de pertinência por bloco (Decisions); abaixo de 0,25 o bloco fica «não
   pertinente» e não é redigido (a Definologia nunca é pulada).
2. **Ficha do trecho**, assim que a canônica fica pronta, em segundo plano, só sobre os trechos da canônica (os
   únicos que podem entrar na base de um bloco; até a 1.6.000 lia também o resto da base de entrada):
   - 1ª etapa: a Decisions dá a relevância (0–4) e as notas relacionais. O contexto da ficha é fixo entre lotes,
     com o trecho correspondente na pergunta.
   - 2ª etapa: fórmulas literais com relevância alta podem ir à Definologia por regra. O gpt-6.1-terra classifica os
     demais trechos de relevância ≥ 2 (até 150), só entre os blocos do plano (menos os relacionais).
3. **Base de cada bloco**: os trechos de relevância ≥ 2,5 marcados para ele; abaixo do mínimo do bloco, completa com
   os de ≥ 2.
4. **Blocos relacionais** (Desambiguação, Antonimologia, Autopesquisa) têm perguntas próprias na primeira etapa da
   ficha. A seleção em `bloco.bases_relacionais` vale também para revisão e geração sob demanda. Ao pedir um bloco
   fora do plano inicial, a geração complementa a ficha para o bloco pedido.
5. **Lotes** (modelo das Seções; o esforço baixo sobe a médio): o núcleo (Definologia, Caracterologia, Relações)
   primeiro; a definição nuclear vai de lente aos outros lotes, em paralelo. O bloco que volta vazio com base de 3
   ou mais é pedido de novo, sozinho. Assim que o lote do núcleo volta, ele é publicado como a entrega `NUCLEO` do
   catálogo das entregas entre etapas (`handoff.ENTREGAS`; quem lê espera por `blocos_run.nucleo`, até 120 s): a Relação «A e B» lê a definição nuclear de cada conceito, as Tabelas comparativas também as
   características e as relações, e o Grafo as relações tipadas do bloco Relações.
6. **Fontes sem chamada nova**: os cards de língua, a Sinonimologia, a Etimologia conscienciológica (Neologia) e as
   vitrines viram blocos em Markdown. Com as Relações Interdisciplinares ligadas, os itens delas vão ao bloco Campos,
   como externos.
7. **Conferência dos blocos** (roda sempre que há blocos; sem Ajuste próprio desde 07/12/2026): a Decisions classifica o apoio de cada citação a cada
   afirmação (com recorte por cobertura lexical em trechos longos, avaliação conjunta condicionada quando 2+ citações
   têm apoio parcial complementar e apoio integral a partir de `P(integral) ≥ 0,50`, calibrado por juízes de IA, regra
   26 do `DECISOES.md`). Só trechos com apoio integral passam às sínteses; `"incerto"` não equivale a
   serviço indisponível. Os repetidos entre blocos (achados por vetores do texto limpo, com uma nova tentativa se a
   chamada falha, soma vetorial para itens compostos no mesmo [T#], inclusões lexicais e, no mesmo bloco, todo par que
   cita o mesmo [T#]; a Decisions classifica equivalência ou inclusão informacional) removem o repetido (o subconjunto
   em inclusão 1-para-1, o item composto quando coberto pelas partes atômicas, ou o bloco posterior em equivalência); o
   item da Definologia que repete a síntese do bloco também sai. O item de outro bloco fica marcado «fronteira?» (e pode
   ser movido quando confirmado e há vaga de itens, admitindo a referência canônica), e cada bloco recebe uma nota. Um
   bloco reprovado pode ser refeito uma vez e passa novamente pela conferência; se seguir com nota abaixo de `1,0` é
   esvaziado, e entre `1,0` e `2,0` fica fora da Síntese e do Foco e recebe aviso no Word. A interface e o Caderno
   indicam quais verificações ficaram incompletas (apenas por falha ou recusa).
   Todo bloco do catálogo que fica sem item diz por quê em `meta.vazio`: «sem base», «não pertinente», «a redação
   não achou item na base» ou, se a conferência o esvaziou, as remoções contadas por causa (sem apoio nos trechos
   citados, repetia outro bloco, movido para outro bloco) ou a reprovação na nota. A aba mostra o motivo.
8. **Síntese**: o card que a pede (a Síntese, gpt-6-luna) recebe um texto que só cita os [T#] dos seus blocos. Com
   conferência ativa, as novas afirmações são verificadas contra os trechos citados antes de entrar na saída. Se a
   conferência cortou frases, uma reescrita recompõe as aprovadas; se ela não passa, o plano B
   (`arranjos._frases_autonomas`) publica só as frases aprovadas que se sustentam sozinhas: começam com maiúscula e
   nomeiam o conceito (as que o retomam por pronome ou sujeito oculto dependiam da frase cortada).
9. **Foco da pesquisa** (`run_focus.py`). A redação recebe até oito itens por bloco, os trechos fixos da base
   canônica e uma seleção de trechos distribuída entre as subperguntas. A Decisions verifica as afirmações
   de cada resposta contra as fontes citadas. Quando a primeira verificação deixa afirmações sem confirmação e
   há fonte canônica disponível, uma revisão em lote tenta recuperar os pontos pedidos. A substituição exige
   sustentação e cobertura. Uma afirmação confirmada pode entrar no exame de cobertura mesmo quando a revisão
   completa não é aceita. O Foco pode aproveitar uma afirmação de outro bloco ou subpergunta se ela acrescenta
   um ponto central e passa pela conferência para a pergunta de destino.

Um bloco não pedido ou não pertinente pode ser **gerado depois**, na própria aba (`POST /api/research/{id}/blocos`).

**Outros cards que continuam** (`cards.py`): na consulta «A e B», a Relação (sobre a definição nuclear e as
características dos blocos de cada conceito) e as Tabelas comparativas (`tabelas.py`, modelo do Raciocínio): a primeira tabela,
«Os conceitos lado a lado», é montada pelo código com o núcleo de cada conceito (Definição, Características,
Relações); a IA acrescenta só as comparações (semelhanças e diferenças, articulação, contextos). Desde a 1.6.005
a Relação é gravada em blocos (`relation.blocos`: natureza, contatos, distinções, estudo; `prompts_multi.relacao_blocos`;
cada conceito tem a sua distinção: a que falta vem da definição nuclear dele, já conferida, `relation_helpers._supre_distincoes`;
o `meta` do bloco registra as escritas, as cortadas com o veredito e as supridas),
no mesmo formato da Compreensão, e o texto corrido (`blocos_markdown`) só se monta para o Caderno e as Tabelas; os cards de língua (Terminologia) e a Sinonimologia e a Etimologia (Neologia);
os Termos Associados. As **Relações Interdisciplinares** (`interdisciplinar.py`) vêm desligadas por padrão.
Quando ativadas, planejam até seis áreas por pertinência e pesquisam duas em paralelo por vez. A pesquisa
avança para o lote seguinte quando o lote atual confirma ao menos uma área com conteúdo publicável.

Quando as subperguntas têm grupos de alvos diferentes, a Relação faz buscas curtas por grupo e por qualificadores da
pergunta. A Decisions ordena os trechos de cada grupo e confere a sustentação e a cobertura da resposta. A revisão de
lacunas usa apenas as fontes oferecidas para aquela pergunta. O aplicativo e o Caderno indicam a cobertura parcial.
As tabelas gerais ficam disponíveis quando há uma comparação explícita ou um grupo que reúne todos os alvos.

## 6. Em paralelo, com fontes próprias

- **Neologia** (`neology.py`, `run_neology.py`): o termo no corpus — cronologia, locuções, derivados, formas,
  definições (do sentido pelo corpus), quase sem IA.
- **Vitrines** (`showcase.py`, `run_side.py`): verbetes da versão escolhida (um por `entry_id`) e pensatas do
  Léxico. A leitura de apoio reúne as seções oficiais do mesmo verbete. A tela exibe a autoria disponível e
  usa negrito no rótulo da Definologia e itálico no título e nos termos que antecedem «=» na Exemplologia.
  No padrão (`showcaseMode="canon"`), os itens são escolhidos
  da base de entrada pela nota da Decisions; com `showcaseMode="independent"` (o padrão da Busca Corpus), fazem busca
  própria, semântica e léxica, sem citar [T#] (emenda de 06/12 à ADR 0001).
- **Thesaurus e Família Léxica**: sem IA.
- **Grafo** (`graph.py`, aba Grafos): anéis de termos associados no corpus; o LLM só nomeia temas e descreve.

## 7. Dos cards às abas

- **Barra de abas** (1.6.008, `results/TabBar.tsx`, `TAB_GROUPS`): dois níveis, na ordem do pipeline. A 1ª linha tem
  os grupos; a 2ª, as abas do grupo da aba ativa (voltar a um grupo volta à última aba vista nele). **Bases**: Visão
  geral, Léxica, Léxica expandida, Semântica, Canônica · **Termo**: Formas, Terminologia, Grafos · **Verpon**:
  Neologia · **Vitrines**: Verbetes, Pensatas · **Blocos**: uma aba por card-receita (1.6.009: Síntese, Limites, Funcionamento, Manifestação, A
  consciência, Prática, Valores, Campos), Dimensões (1.6.011), Interrelações · **Saída**: Mapa, TEC, Relatório, Artigo, Caderno. Grupo sem aba presente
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

- **Contrato do resultado** (`contrato.py`): os tipos do `result` que o backend grava e a tela lê, em `TypedDict`.
  É a fonte única: `python -m tools.exportar_registro` grava deles `frontend/src/lib/resultado.gerado.ts`, que
  `lib/types.ts` reexporta; um teste falha se o arquivo ficar para trás, e outro roda a pesquisa offline (um termo,
  «cada um» e relação) e falha com chave que o backend grave sem declarar, chave obrigatória ausente ou tipo trocado.

- **Cards do registro** (`cards.py`): cada card declara aba, tipo, o que lê, a seleção, o executor, as conferências
  e o Ajuste, e (1.6.005) a apresentação: título, tom, ícone e o resumo do pedido. É a fonte única: a ordem dos cards
  de seção (`MODULOS`), os rótulos do Caderno e a tela saem dele. A tela lê `frontend/src/lib/registro.gerado.ts`,
  gravado por `python -m tools.exportar_registro` (na pasta backend); um teste falha se o arquivo ficar para trás. Um card só é produzido se a aba dele está marcada nos Ajustes; as essenciais (Visão geral,
  Compreensão, Busca léxica, Léxica expandida, Busca semântica, Canônica, Formas, Relatório)
  saem sempre; as Interrelações, com as Relações Interdisciplinares ligadas ou numa consulta de vários conceitos; e
  na consulta «A e B» a Relação e as Tabelas comparativas também. Ids das abas desde a 1.6.003: `compreensao`,
  `interrelacoes`, `terminologia`, `expandida` (antes `aprof`, `inter`, `cosmo`, `lexexp`; traduzidos na entrada).
- **Cards de blocos**: são receitas (`arranjos.RECEITAS`), listas de blocos — «Limites» = Desambiguação +
  Antonimologia (os tipos estão na aba Taxonomia, ADR 0008). A aba Compreensão é o arranjo `compreensao_blocos`: a tela junta os blocos de cada
  receita, põe o Foco e a síntese no topo e recolhe os vazios numa linha, com o motivo e o botão «Gerar». O Mapa
  didático lê os itens dos blocos direto. O histórico abre os resultados de esquema 4 na interface atual e os
  anteriores no leitor de arquivo. O leitor mostra as seções reconhecidas e disponibiliza o JSON original e o
  Caderno, quando salvo.
- **Caderno (Word)** (`report_docx*.py`): o catálogo oferece os blocos produzidos (`caderno_blocos`) e seções
  selecionáveis de Sentido, Taxonomia (incluindo Aportes Singulares), Dimensões e Derivados da Neologia. No Deep
  Research, o plano inicial inclui Sentido, Taxonomia, Derivados, Base canônica e Trechos Citados quando disponíveis.
  Dimensões, buscas léxica, expandida, híbrida e semântica, Orquestração e Relatório ficam desmarcados no plano inicial.
  A seleção salva prevalece. Uma geração sob demanda atualiza o documento. **MEGACONS** (`megacons.py`): documento
  próprio, com as vitrines e a busca. O arranjo `megacons` está só declarado.
- **Insumos do Artigo (Markdown)** (`artigo_insumos.py`): o botão na aba Artigo baixa o arquivo já com a pesquisa
  concluída e numerada (`GET /api/research/{id}/artigo/insumos.md`). O formato tem versão no cabeçalho (`VERSAO`) e é
  lido também por outro programa. Traz o guia de uso, a ficha bibliográfica de cada obra `[O#]`, os trechos por
  pertinência, as análises (texto da IA) e o catálogo integral da Base canônica, com as referências `[T#]` conferidas
  contra os trechos exportados. Inclui também os trechos adicionais citados nas análises, como os do Inventário de
  Técnicas. Cada trecho sai com o texto inteiro que a IA leu, `[…]` onde faltam parágrafos, obra, verbete ou capítulo,
  seção, número, página, data e pertinência; dado ausente sai como «não consta». A exportação usa os dados salvos e
  dispensa a leitura do corpus e a IA; a ficha das obras vem do catálogo do MainServer e, sem ele, o arquivo avisa.
- **Artigo conscienciológico** (`artigo.py`, `artigo_docx.py`, aba `Artigo` no grupo `Saída` e botão de atalho no cabeçalho após concluir a pesquisa Deep Research): compilado sob demanda (`POST /api/research/{id}/artigo` e `/artigo/stream`) exclusivamente sobre a `Base canônica` e todas as construções já calculadas da pesquisa (`Definologia`, `Sentido`, `Sínteses`, todos os `Blocos` aprovados no portão agrupados por Card-Receita e `Dimensões` transversais, `Taxonomia` com `grupos`, `subgrupos`, `itemNotes` e `singulares`, `Foco da pesquisa`, `Orquestração`, `Neologia`, `Sinonimologia`, `Inventário de técnicas`, `Termos Associados` e `Relação` + `Tabelas comparativas`). Na própria aba o pesquisador escolhe modelo (`gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.2-sol`), esforço (`low`, `medium`, `high`), extensão (`conciso`, `padrao`, `aprofundado`, `completo` com até 12 seções), enfoque editorial, especialidade real atestada e direcionamento opcional. Redige em lotes de seções (com memória editorial acumulada anti-repetição e injeção direta dos itens conferidos dos blocos de cada lote): abertura com `**Definologia.**` seguida de faixas opcionais atestadas (`**Etimologia.**`, `**Sinonimologia.**`, `**Antonimologia.**`), seções temáticas numeradas combinando parágrafos curtos de ideia central única iniciados por `**Epígrafe.**` com **enumerações conscienciológicas** numeradas (`1.`..`9.` até 9 itens; `01.`..`NN.` a partir de 10 itens), seção/enumeração de `Autopesquisa / Questionologia` quando há base nos blocos e `Quadro Comparativo` opcional em binômios ou contrapontos densos. Todas as afirmações, faixas de abertura, itens enumerados e linhas de quadros passam por `evidence.check_texts` na Decisions API (com sincronização determinística da contagem no enunciado das enumerações e reparo coesivo seletivo nos parágrafos). Na tela alterna entre `[T#]` clicáveis, citações por obra `(Livro, capítulo, seção, p. N)` e referências numeradas `[1]`, e exporta em `.docx` próprio em `Calibri` com espaçamento simples (`1.0`), corpo em `11 pt`, números sobrescritos sem colchetes no estilo nativo `Footnote Reference` (modo numerado), *Styles* nativos do Word (`Artigo Definologia`, `Artigo Abertura`, `Artigo Enumeracao`, `Artigo Epigrafe`, `Artigo Citacao`, `Artigo Bibliografia`, `Artigo Bibliografia Trecho` em `Calibri 9` e tabelas formatadas) e opção nos ajustes para incluir ou omitir o texto completo dos parágrafos citados na lista de referências.
- **Relatório**: tempo, chamadas, tokens e o custo por etapa (`usage.py`; preços em `config.PRICES`, com as buscas na
  web e o contexto longo).

## 8. Ajustes que mudam o caminho

- **Controles dos Ajustes**: Deep Research, Busca Corpus e BOT Grounded compartilham os botões de abrir e recolher os
  cards, e as ações de fixar, restaurar ou desafixar os padrões no rodapé. Cada modo usa seus próprios padrões.

- **Blocos** (até a 1.6.015, «Compreensão»): os cards um a um e as Relações Interdisciplinares (desligadas no
  padrão). A conferência dos blocos não é Ajuste: segue os blocos. As etapas que os Ajustes desligam saem puladas
  desde a criação da pesquisa (`puladas.py`, §2).
- **Formato salvo**: os Ajustes guardados na tela têm uma versão (`dr.settings.v`); cada passo de `FORMAT_STEPS`
  leva de uma versão à seguinte e roda uma vez.
- **Abas**: o que mais é produzido (Mapa, Caderno, Neologia, Terminologia, Verbetes, Pensatas, Grafos).
- **O que estudar**, **Fontes**, **Tipo de busca**: o que entra na base de entrada. No card Fontes, obras do
  catálogo aparecem em blocos de afinidade recolhidos por padrão. O cabeçalho mostra o contador e permite marcar
  o bloco inteiro mesmo recolhido. Ao expandir, cada obra tem seleção individual. O agrupamento usa os `indexId`
  em `frontend/src/lib/sourceGroups.ts`; as obras
  sem bloco aparecem no fim, em «Outras obras». O card Fontes do BOT usa o mesmo seletor.
- **Base canônica**: `aiPool`, `aiTotal`, `aiCanonCut`, `aiCanon`.
- **Redação**: itens por lista (teto de cada bloco) e tabelas.
- **Modelos e esforços** (1.6.006): três níveis (`config.AI_ROLES`): **rápido** (`model`/`effort`: lotes dos blocos,
  cards, porteira, ponte, sinônimos, grafo), **raciocínio** (`reasoningModel`/`dossieEffort`: Foco, Relação, Tabelas,
  Orquestrador, 2ª conferência no corpus) e **web** (`interModel`/`interEffort`: Relações Interdisciplinares). Cada
  papel de IA (`config.PAPEIS`) segue um nível; o Orquestrador e a 2ª conferência guardam o esforço baixo, e o
  corretor, «sem raciocínio» (`role_model`). A ficha e a síntese dos blocos têm modelo fixo, calibrado na medição.
- **Padrões confirmados pelo dono (06/12/2026)**, depois de mudados sem registro em 05/12:
  - `showcaseMode="canon"`: as vitrines leem a base de entrada (a mudança para `"independent"` de 05/12 foi
    desfeita; a busca própria continua opção nos Ajustes e é o padrão da Busca Corpus);
  - `comparisonTables=False`: as Tabelas comparativas da consulta de vários conceitos só saem se ligadas (uma
    chamada ao modelo de raciocínio a menos por consulta);
  - `cardsBlocos=["nenhum"]`: os blocos de compreensão vêm desligados; a pesquisa sai mais barata e rápida, e os
    blocos se escolhem nos Ajustes › Blocos.

## 9. Frentes fora do tronco (status em 06/12/2026)

Entraram depois da 1.7.000. O status de cada uma foi decidido pelo dono em 06/12/2026 (ADR 0006 a 0008).

| Frente | Onde | Ligada no padrão? | Status |
| :-- | :-- | :-- | :-- |
| Modo BOT (Mini-Funil, conversa) | `app/bot/`, frontend `components/bot/` | sim (`DEEPRESEARCH_BOT_ENABLED=0` desliga) | ferramenta à parte (ADR 0006), só no modo aberto (regra 22): a cada pergunta, o Mini-Funil busca no corpus e a base dela é a base da conversa; a resposta cita os trechos por [T#], conferidos, e o [T#] abre o trecho. Na configuração D, a Porteira do BOT (`bot/planejamento.py`, papel `porteira_bot`, esforço `none`) sugere até três conceitos nucleares e até oito termos complementares para explicações, relações e aplicações. Se falhar, usa os termos da consulta. O BOT dispensa o tesauro também na coesão e nas variantes. Em uma execução, as buscas léxicas e as semânticas da pergunta e das dimensões rodam em paralelo nas obras selecionadas. Os tetos padrão são 120 por termo nuclear, 24 por complemento, 120 por consulta semântica e 200 candidatos avaliados. A seleção preserva o corte 3/10, prioriza parágrafos-âncora antes do teto de candidatos, lê até 2.800 caracteres por trecho na triagem, evita textos repetidos, reserva lugares por dimensão e equilibra obras pelo índice de importância (1–5, ajustável nos Ajustes do BOT), até 32 trechos e 32.000 caracteres de conteúdo. Os ajustes personalizados de recuperação permanecem. O Mini-Funil lê a frase curta pela coesão da Porteira: a locução é um conceito só e a léxica busca as formas dela, sem as palavras soltas (regra 27). O verbete-âncora da Seleta pode ser completado pela Verbetoteca, só quando é o mesmo verbete (título, autor e data): o trecho fica com a posição e o ID nativo da Seleta e mostra o complemento; o verbete que só a Verbetoteca tem não entra. O relatório guarda a nota e a via de cada recuperação do mesmo trecho, mantendo o [T#]. No acompanhamento, conta os trechos reutilizados separadamente e zera as contagens de busca, fusão e avaliação. O acompanhamento («resuma», «em tabela») usa só a última pergunta e resposta e os trechos dela. Se faltam trechos, o BOT avisa sem buscar nem redigir. Sem citação válida na resposta, informa que a base é insuficiente. Quando a conferência falha, a mensagem salva identifica cada frase sem conferência. Se nenhuma frase citada publicada pôde ser conferida, o estado é `indisponivel`. Se apenas parte ficou sem conferência, o estado é `parcial`. O prompt (`bot/prompts.py`) orienta o BOT a planejar e redigir na mesma chamada, com uma única execução do Mini-Funil. A explicação parte da dúvida do leitor, sem narrar a busca. Só os [T#] da mensagem fundamentam os fatos e as interpretações citam as premissas em conjunto. O pedido de aprofundamento vale mesmo na rota simples. O reparo editorial seletivo preserva a voz, o grau de certeza e as citações e passa pela mesma conferência. A pergunta de «como + verbo» (como recuperar, como fazer) vai para a analítica, que orienta a explicação dos meios e das condições de aplicação. A conferência corta a frase citada contradita ou sem apoio. A afirmação sem [T#] herda a citação mais próxima no mesmo parágrafo (seguinte ou anterior) e sai se o parágrafo não tiver citação. A frase que herda a citação só sai por contradição. Nuances de apoio (`parcial`, `incerto`, `sem_evidencia` herdada ou `unavailable`) vão para `verificationNotices` na interface, preservando a prosa limpa (regra 28). Os trechos chegam à redação agrupados por obra. Nos estilos não enciclopédicos, uma seção demarcada «### Contexto complementar» pode ampliar a visão geral quando há base citada, com checagem de contradição contra o corpus. Quando só uma relação está fundamentada, o BOT avisa que não pode definir o termo com precisão e explica a relação. O juiz da comparação A/B é cego, com ordem sorteada. O benchmark tem a grade 2×2 (`bot/grade.py`): a mesma pergunta respondida com Vector Store e com Mini-Funil, cada um com o prompt padrão e com o Grounded (o Grounded sobre o Vector Store usa os pedaços que o file search trouxe), mesmo modelo e esforço, notas do juiz cego e o efeito médio de cada eixo. Não lê pesquisa salva nem guarda memória delas |
| Catálogo Global TEC (técnicas das pesquisas concluídas) | `app/tec/`, `components/tec/`, rotas `/api/tec` | não (`DEEPRESEARCH_TEC_ENABLED=1` liga) | produto à parte, opcional (ADR 0007) |
| Taxonomia (grupos taxonômicos da canônica) | `taxonomia.py`, aba «Taxonomia» | não (aba opcional) | núcleo: substitui o bloco Taxologia (ADR 0008) |
| Busca Corpus (consulta livre) | `routes_corpus.py`; o refinamento refaz a léxica e/ou a semântica por `ResearchRun.rebuscar`, com o cache dos Ajustes e o cancelamento; a semântica se refaz também quando a léxica muda ou o tipo troca entre híbrida e só semântica; na tela, os parâmetros do card só valem ao clicar «Refazer a Busca»; na busca híbrida, a aba «Híbrida» (aberta primeiro) junta a léxica e a semântica sem repetição, pela fusão por posição, em blocos retráteis por obra como os da Léxica, e a aba «Semântica» mostra o mesmo panorama e os mesmos blocos por obra (`frontend/src/lib/hybrid.ts`, RRF com k = 60), e pede à léxica os parágrafos que faltam (até 500); o caderno tem a seção «Base Híbrida», a mesma fusão sobre os trechos guardados (`hibrida.py`) | sim | aceita: quarto modo da ADR 0001 (emenda de 06/12) |
| Motor unificado da Porteira (termo raro, vetor da consulta) | `rare.py`, `semantic_query.py` | sim | aceito: leitura da língua (emenda de 06/12 à ADR 0001) |
