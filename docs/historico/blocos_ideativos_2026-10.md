# Bases temáticas — fichas e etapas

> Até 18/11/2026 este documento e o código chamavam as bases temáticas de «blocos ideativos» (`backend/app/blocks.py`,
> hoje `tematica.py`). «Bloco» ficou só para os blocos da ADR 0004 (`backend/app/bloco.py`). Abaixo, «bloco» no texto
> antigo quer dizer a base temática de um card.

Fichas da etapa 1 (26/10/2026), implementadas na versão 1.2; as etapas 2 e 3 estão no fim.

## Mapa atual dos cards (1.4.60)

As fichas abaixo são da etapa 1 (26/10/2026); este mapa diz onde cada card está hoje, o que ele lê e como sai.

| Aba | Card (ordem na aba) | Lê | Saída |
|:--|:--|:--|:--|
| Terminologia | Definição Lexicográfica, Etimologia, Sinonímia, Tradução, Cognatos | só o termo (`word`): análise linguística, sem o sentido do corpus, sem a base e sem a busca de arquivos | texto livre, sem [T#] |
| Compreensão | Definologia conscienciológica (com a Definição nuclear dentro) | a definição literal (verbete, glossário ou corpus) e a compreensão | a definição literal com o seu [T#]; a nuclear da compreensão |
| Compreensão | Sinonimologia (bloco 1) | base temática | lista numerada com [T#] |
| Compreensão | Características, Contextos de uso no corpus | a base inteira (compreensão) | JSON montado em Markdown pelo código |
| Compreensão | Atributos (6), Parafatos (5) | base temática | lista com [T#] |
| Compreensão | Desambiguação (2), Distinções importantes, Antagônicos (7) | base temática; as Distinções, a base inteira | lista com [T#] |
| Interrelações | Relações conceituais | a base inteira (compreensão) | JSON montado em Markdown; o tipo da relação vem de uma lista fechada e sai em negrito |
| Interrelações | Especialidades Conscienciológicas (4), Relações Interdisciplinares (3) | base temática | lista com [T#] |
| Thesaurus | Termos Associados | levantamento próprio no corpus (`corpus`) | lista com descrição |

O caderno Word segue as mesmas abas e a mesma ordem. Quando uma lista da compreensão (Características, Contextos,
Distinções) repete um item de um card especializado da aba, o item fica só no card especializado (`compDedupe`, ligado).

## O que a etapa 1 muda

**Hoje.** Todo card que cita o corpus lê a base canônica inteira (até 80 trechos) na instrução de sistema comum,
mais a dica "trechos mais pertinentes" (`focus_line`). A dica sai de uma única pergunta de escolha por trecho entre
7 aspectos genéricos (`funnel.ASPECTS`), ligados aos cards por `SECTION_ASPECTS`.

**Etapa 1.** A base canônica continua a mesma (mesmo funil, mesmo corte, mesma numeração [T#]). Muda o que cada
card lê:

1. **Triagem por bloco.** Cada bloco tem as suas perguntas fechadas. A Decisions faz essas perguntas a todos os
   trechos da base, numa rodada só (todos os blocos juntos, em lotes paralelos de até 400 perguntas).
2. **Base temática.** Cada bloco fica com os trechos que passam no seu corte, do melhor ao pior, entre um mínimo
   e um teto. Ele lê só esses trechos, não a base inteira.

**Fora da etapa 1:** camadas do léxico, base por cobertura, Definição nuclear primeiro e divisão do dossiê em
blocos (etapa 2); registro declarativo e orquestrador (etapa 3).

## Regras comuns a todos os blocos

**Escala.** Cada pergunta usa uma escala de 5 níveis, própria do bloco (abaixo). A nota de 0 a 10 é o valor
esperado da escala (como `funnel.score10`). Quando um bloco tem duas perguntas, vale a maior nota.

**Seleção da base temática.**
- Entram os trechos com nota ≥ **corte do bloco**, do melhor ao pior, até o **teto**.
- Abaixo do **mínimo**, o bloco completa com os melhores logo abaixo do corte, até 2 pontos a menos (nunca abaixo
  de 3), e o pedido avisa ao modelo que a base é fraca.
- Com zero trechos acima de 3, o bloco não é redigido e sai como "sem evidência" (o mesmo comportamento atual de
  `no_evidence`).

**Trechos fixos.** O verbete e as definições literais do glossário entram em toda base temática, como os primeiros
trechos (contam no teto). Eles são a lente do sentido.

**Numeração.** O [T#] é o da base canônica: o mesmo trecho tem o mesmo número em todos os cards, e a aba Canônica
mostra em quais bases temáticas cada trecho entrou.

**Sentido.** Todo bloco recebe o SENTIDO (verbete, glossário ou sentido pelo corpus), como hoje.

**Sem Decisions.** Se a triagem falhar, cada bloco volta ao comportamento atual (base inteira com a dica por
aspecto) e a pesquisa registra um aviso.

**Custo.** 80 trechos × 9 perguntas ≈ 720 perguntas, 2 lotes paralelos, ~2–3 s. A triagem começa assim que a base
fecha e não espera o dossiê.

## Blocos da etapa 1

São os cards que citam o corpus. Etimologia, Tradução e Cognatos (bloco **da palavra**), Termos Associados
(**estatístico**) e as vitrines (**seleção**) não mudam.

---

### 1. Sinonímia (desde a 1.4.56, Sinonimologia)

| | |
|:--|:--|
| **Aba** | Compreensão (até a 1.4.55, Terminologia, com o nome Sinonímia; a Sinonímia de hoje é linguística, sem o corpus) |
| **Propósito** | Quais outros nomes o corpus dá ao mesmo conceito? |
| **Papel semântico** | Conta: o trecho dá ao conceito outro nome, equivalência ou paráfrase nominal ("X, ou Y", "X (Y)", "X, também chamado Y", "X é o mesmo que Y", a definição que nomeia o conceito com outra expressão). **Não conta:** hiperônimo ("X é um tipo de…"), causa, efeito, parte ou termo só associado. |
| **Pergunta** | «Este trecho dá ao conceito «{termo}» OUTRO NOME ou expressão equivalente (sinônimo, paráfrase nominal, equivalência explícita), e não só uma categoria, causa, efeito ou termo associado?» |
| **Escala** | 1 nenhum outro nome · 2 só termos associados ou categorias · 3 uma expressão que funciona como paráfrase · 4 um equivalente claro · 5 equivalência explícita ("X ou Y", "X (Y)", "também chamado") |
| **Corte / mín. / teto** | 5 / 4 / 15 |
| **Camadas (etapa 2)** | Núcleo e Vizinhança |
| **Observação** | O modelo também usa o próprio saber da língua. A base temática ancora o que é do corpus, mas o card continua podendo trazer sinônimos sem trecho (sem [T#]), como hoje. |

### 2. Desambiguação

| | |
|:--|:--|
| **Aba** | Compreensão |
| **Propósito** | Com que o conceito se confunde e qual critério separa? |
| **Papel semântico** | Conta: o trecho distingue o conceito de outro termo ou noção, opõe o sentido técnico ao comum, diz o que o conceito NÃO é, ou compara dois termos vizinhos. **Não conta:** o antagonismo de valor (trafar × trafor, que é do bloco Antagônicos), a simples definição sem contraste. |
| **Perguntas** | (a) «Este trecho DISTINGUE «{termo}» de outro termo ou noção com que se confunde (diz a diferença, o que não é, ou compara os dois)?» (b) «Este trecho separa o sentido técnico de «{termo}» no corpus do sentido comum da palavra?» |
| **Escala** | 1 nenhum contraste · 2 menciona outro termo, sem comparar · 3 contraste implícito · 4 diferença dita · 5 critério de distinção explícito |
| **Corte / mín. / teto** | 5 / 3 / 15 |
| **Camadas (etapa 2)** | Núcleo e Família (os derivados são os termos mais confundidos) |

### 3. Relações Interdisciplinares

| | |
|:--|:--|
| **Aba** | Interrelações |
| **Propósito** | Como outras áreas do conhecimento tratam o conceito? |
| **Papel semântico** | O card fala sobretudo das áreas externas (com o saber do modelo). Do corpus, conta: o trecho liga o conceito a uma ciência, disciplina, autor ou teoria de fora da Conscienciologia, ou o compara com a visão convencional. **Não conta:** as especialidades internas (bloco 4). |
| **Pergunta** | «Este trecho relaciona «{termo}» a uma área do conhecimento, ciência, autor ou teoria de FORA da Conscienciologia, ou o compara com a visão da ciência convencional?» |
| **Escala** | 1 nenhuma · 2 menciona uma área de passagem · 3 aproxima o conceito de uma área · 4 compara com uma área · 5 trata o conceito na área externa |
| **Corte / mín. / teto** | 5 / 0 / 10 |
| **Camadas (etapa 2)** | Núcleo |
| **Observação** | Mínimo 0: sem trecho, o card sai como hoje (com o saber do modelo e a especialidade do verbete) e só deixa de citar. É o único bloco em que base vazia não significa "sem evidência". |

### 4. Especialidades Conscienciológicas

| | |
|:--|:--|
| **Aba** | Interrelações |
| **Propósito** | Quais especialidades da Conscienciologia estudam o conceito ou dependem dele? |
| **Papel semântico** | Conta: o trecho situa o conceito numa especialidade (-logia) ou campo de pesquisa interno, ou o próprio trecho é de verbete com especialidade indicada. **Não conta:** áreas externas (bloco 3) e conceitos que não são campos ("Holomemória"). |
| **Pergunta** | «Este trecho situa «{termo}» numa ESPECIALIDADE da Conscienciologia (neologismo em -logia, como Mentalsomatologia ou Projeciologia) ou campo de pesquisa interno?» |
| **Escala** | 1 nenhuma · 2 especialidade só citada, sem ligação · 3 ligação implícita · 4 ligação dita · 5 o conceito é tratado como objeto da especialidade |
| **Corte / mín. / teto** | 5 / 3 / 12 |
| **Camadas (etapa 2)** | Núcleo e Família |

### 5. Parafatos e Fenômenos Correlatos

| | |
|:--|:--|
| **Aba** | Compreensão |
| **Propósito** | Quais parafatos e fenômenos acompanham, desencadeiam ou resultam do conceito? |
| **Papel semântico** | Conta: fenômeno parapsíquico, projetivo, energético ou perceptivo, observável ou vivenciável, ligado ao conceito. **Não conta:** traço do conceito, tipo de pensene, efeito genérico ("melhora a vida"). |
| **Pergunta** | «Este trecho descreve um PARAFATO ou FENÔMENO que acompanha, desencadeia ou resulta de «{termo}»: parapsíquico, projetivo, energético ou perceptivo, ou uma vivência ou ocorrência extrafísica ou multidimensional (atuação de amparador ou de consciex, projeção, visita extrafísica, assédio, inspiração, sincronicidade)?» (ampliada na calibração: a primeira versão deixava de fora a interação extrafísica) |
| **Escala** | 1 nenhum · 2 fenômeno citado de passagem · 3 fenômeno ligado ao conceito · 4 fenômeno descrito · 5 fenômeno descrito com a ligação ao conceito |
| **Corte / mín. / teto** | 5 / 3 / 15 |
| **Camadas (etapa 2)** | Núcleo e Família |

### 6. Atributos Conscienciais e Posturas

| | |
|:--|:--|
| **Aba** | Compreensão |
| **Propósito** | Quais trafores, competências e posturas predispõem ao conceito ou decorrem dele? |
| **Papel semântico** | Conta: qualidade, competência, atitude ou postura **da consciência** que é pré-requisito ou consequência. **Não conta:** característica do próprio conceito, efeito impessoal, trafar (bloco 7). |
| **Pergunta** | «Este trecho aponta um TRAFOR, competência, postura ou atitude da consciência que PREDISPÕE a «{termo}» ou DECORRE dele?» |
| **Escala** | 1 nenhum · 2 atributo citado sem ligação · 3 ligação implícita · 4 atributo ligado ao conceito · 5 relação de pré-requisito ou decorrência explícita |
| **Corte / mín. / teto** | 7,5 / 3 / 15 (com corte 5, quase toda a base passava; com 7,5 ainda passam 30–40 trechos e o teto decide: a pergunta precisa ficar mais específica) |
| **Camadas (etapa 2)** | Núcleo e Família |

### 7. Antagônicos e Contrapontos

| | |
|:--|:--|
| **Aba** | Compreensão |
| **Propósito** | O que se opõe ao conceito, o bloqueia ou desvia dele? |
| **Papel semântico** | Conta: noção oposta, trafar contrastante, bloqueio, erro, desvio ou contraponto evolutivo, nomeado no corpus. **Não conta:** a simples negação ("falta de X") e a distinção entre termos vizinhos sem oposição (bloco 2). |
| **Pergunta** | «Este trecho aponta algo que se OPÕE a «{termo}», o bloqueia, desvia ou contraria (trafar, erro, bloqueio, noção oposta)?» |
| **Escala** | 1 nenhum · 2 oposição só sugerida · 3 contraponto implícito · 4 oposição dita · 5 antagonismo nomeado e explicado |
| **Corte / mín. / teto** | 5 / 3 / 15 |
| **Camadas (etapa 2)** | Núcleo e Família |

---

### Compreensão (dossiê) — fica com a base inteira na etapa 1

O dossiê é a síntese de todos os aspectos e já é o card que precisa ver tudo. Na etapa 1 ele continua lendo a
base inteira. Na etapa 2 ele se divide em blocos com fichas próprias:

| Bloco (etapa 2) | Pergunta de triagem (esboço) |
|:--|:--|
| Definição nuclear | Quanto o trecho define ou explica o que é «{termo}»? (a atual `EXPLAIN_Q`) |
| Características | Aponta traços, funcionamento, requisitos ou condições do próprio conceito? |
| Contextos de uso | Mostra o conceito aplicado: prática, exemplo, situação, onde e como se manifesta? |
| Relações conceituais | Liga o conceito a outro (parte, causa, efeito, pré-requisito, veículo, decorrência)? |
| Distinções | Coincide com Desambiguação: decidir na etapa 2 se viram um bloco só. |

## Como medir a etapa 1

Cinco pesquisas de referência (Proéxis, Tenepes, Cosmoética, Assédio, mais uma com termo raro), antes e depois,
no `benchmarks/`:

- **Repetição:** trechos citados em mais de um dos blocos 1–7, e itens iguais em blocos diferentes.
- **Cobertura:** trechos distintos citados no total.
- **Precisão:** citações removidas por falta de apoio (`citationsRemoved`).
- **Vazios:** blocos sem evidência ou abaixo do mínimo.
- **Custo:** tokens de entrada por card e tempo das seções.
- **Leitura:** você compara os cards lado a lado.

## Pontos para você revisar

1. **Analogias.** Hoje as quatro (blocos 4–7) saem de uma chamada só, para que nenhum item se repita em dois
   blocos. Com quatro bases temáticas, há duas saídas:
   - **(a)** manter uma chamada, com as quatro bases rotuladas no pedido. Preserva a divisão coerente, mas o
     modelo volta a ver muitos trechos.
   - **(b)** quatro chamadas, uma por bloco. Mais foco, mas há risco de repetição entre blocos; um passo final
     tira os repetidos.

   **Recomendo (b)**: a triagem já separa os papéis, e os repetidos são fáceis de detectar pelo termo.
2. **Trechos fixos em toda base temática.** Proponho que o verbete entre em todas, como lente. A alternativa é
   ele entrar só onde passa na triagem, e o sentido ir só no SENTIDO.
3. **Cortes, mínimos e tetos.** Os números acima são pontos de partida. Prefere tê-los nos Ajustes (um corte
   global da triagem) ou fixos no código até a calibração?
4. **Perguntas.** Revise a redação de cada uma. É o que mais pesa no resultado.

## Etapas 2 e 3 — implementadas (26/10/2026)

**Camadas do léxico** (ajuste «Família do termo» e «Vizinhança», ligados por padrão). Além do núcleo (o termo, as
variantes, as siglas e as expansões), o funil busca as formas da **Família** (prefixadas e compostas, até 6 formas e
30 parágrafos por obra) e da **Vizinhança** (sinônimos de outra raiz). Cada trecho guarda a camada; a Família ocupa até
25% do teto da base e a Vizinhança até 15%. Cada bloco declara as camadas que aceita (`blocks.BLOCKS[...]["layers"]`):

| bloco | camadas |
|:--|:--|
| Sinonimologia | Núcleo e Vizinhança |
| Desambiguação, Campos, Parafatos, Atributos, Antagônicos | Núcleo e Família |
| Relações Interdisciplinares | Núcleo |
| Compreensão | a base inteira |

**Base por cobertura.** Não virou uma pergunta nova: a nota da base (`EXPLAIN_Q`) já mede «quanto o trecho acrescenta
sobre o conceito — traços, relações, contextos, exemplos, fenômenos, contrastes», com corte baixo (3) e piso de menção
(1,5); na prática, já é cobertura. O teto subiu para 200 (máx. 250).

**Definição primeiro** (ajuste «Definição primeiro», desligado por padrão). A definição nuclear sai da sua base
temática (os fixos e os 15 trechos do núcleo de maior nota) e vira a lente dos blocos e das quatro listas da
compreensão, escritas em seguida em paralelo. No juiz cego empatou e deixou as seções mais lentas.

**Registro declarativo (etapa 3).** `blocks.CARDS` diz, para cada card, o que ele lê (`word`, `corpus` ou
`thematic`; até a 1.4.55, `sense` no lugar de `word`), o que recebe além disso (`relations`, `specialty`, `items`) e se é redigido em grupo
(as analogias). O orquestrador (`research.cards`) só segue o registro.

Avaliação: `benchmarks/avaliacao_1.3.md` e `benchmarks/avaliacao_etapa2.md`.
