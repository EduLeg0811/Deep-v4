# 0004 — Blocos, cards e arranjos: o conteúdo em peças independentes

**Data:** 17/11/2026 · **Estado:** implementada (fases 0–8, 17–18/11/2026; 1.5.041–1.5.048), atrás da aba
«Compreensão (blocos)» do Ajuste «Abas»; desde a 1.6.000, o único caminho (ADR 0005, que substitui o convívio dos dois
caminhos descrito aqui)

## Contexto

Hoje o card é ao mesmo tempo a base que lê, a chamada à IA, o texto e o lugar na tela (`cards.py`: cada card tem a
sua `aba`). O «bloco» de `blocks.py` não é conteúdo: é o jogo de perguntas da triagem que monta a base temática de um
card só. Três produtores fogem da regra «um card, uma chamada»: o Dossiê (quatro seções numa chamada), a Neologia
(sete cards de uma vez) e as analogias (quatro cards numa chamada). A tela tem um ramo por aba (`Results.tsx`) e o
Caderno, a sua própria ordem (`MODULE_ORDER`, `DOSSIE_ORDER`).

A análise de 17/11 (15 pesquisas guardadas em `reports/`) achou:

- **Duas divisões do mesmo território.** A Sistematização (12 seções em -logia, com distribuição, roteiro e uma
  redação por seção) cita de novo 57% a 80% dos trechos de cada card de conteúdo (Descritores 80%, Autopesquisa,
  Desambiguação e Campos 69%, Dossiê 68%, Casuística 66%, Antagônicos 62%).
- **Cards sobrepostos.** Descritores × Dossiê 49% dos trechos em comum; Antagônicos × Desambiguação 50%. A
  Desambiguação aparece em quase todos os alertas `repete:`. O tipo «Funcional» dos Descritores mistura função e
  efeito; o card Atributos força «pré-requisito ou efeito» onde o corpus traz um traço que o conceito manifesta
  («gato»: Curiosidade, Fidelidade e Afetividade saíram como «Decorre»).
- **Cards que falham.** A Sinonimologia saiu vazia em 5 de 14 pesquisas. As Especialidades externas são pesquisa
  na web (7 a 14 áreas, uma chamada «terra» por área) e não citam [T#].
- **Lacunas.** Taxologia, Holossomatologia, Paratecnologia, Criteriologia, Efeitologia, Cosmoeticologia,
  Terapeuticologia e Interassistenciologia só existem dentro da Sistematização.
- **Dados em duplicata.** Neologismos derivados = Família Léxica; Formas, grafias e siglas = Thesaurus; Termos
  associados = primeiro anel do Grafo (o mesmo levantamento de `associations.py`).
- **Busca semântica sem destino.** Ela é 30% a 60% da base canônica, mas uma parte menor do que os cards citam
  (Holomemória: 47% da canônica, 16% das citações dos `modules`). É uma consulta só, genérica; a nota de similaridade
  só serve de corte e é descartada. O MainServer tem os vetores dos parágrafos (`embeddings.npy`), mas nenhuma rota
  os devolve.
- **Decisions com a entrada invertida.** Em `blocks.triage` a entrada é o sentido (curto) e cada pergunta repete o
  trecho: um trecho triado para 9 blocos vai 9 vezes, e a entrada fica abaixo dos 1.024 tokens do cache (cache
  aproveitado: 0 em 3 de 4 pesquisas recentes). São cerca de 20 pontos de chamada com desenho próprio, e o mesmo trecho
  é julgado em até cinco rodadas (nota do funil, aspecto, bloco, distribuição da Sistematização, definição). O custo
  é de centavos; o que pesa é o tempo (100+ requisições, rodadas em série, requisições de até 15 s).

## Decisão

**O conteúdo passa a ser produzido em blocos independentes; o card só monta blocos (com síntese própria, se
precisar); a aba e o Caderno só arrumam cards. Um planejador sobe do que está na tela até os blocos e roda só o
necessário.**

```
corpus → base de entrada → base canônica                    (ADR 0001, sem mudança de princípio)
                │
        ficha do trecho (uma passada na Decisions)          → canônica, definições, base de cada bloco
                │
        BLOCOS (catálogo)  — produzidos uma vez, JSON tipado, cache, conferência e revisão próprios
                │
        CARDS (receitas)   — reúnem blocos; síntese opcional, que lê só os blocos
                │
        ARRANJOS           — abas, Caderno, MEGACONS: listas declaradas de cards
                ▲
        PLANEJADOR         — dos arranjos ativos: cards → blocos → perguntas de triagem e consultas
```

### 1. Bloco

Unidade de produção, de cache e de revisão. Seção inteira (não item a item). Declarado no código:

- escopo e **fronteira** («cobre / não cobre»), uma frase de escopo para a busca semântica (versionada);
- seleção da base (perguntas da ficha do trecho, mínimo, teto), dependências (a Definologia antes, como lente);
- saída em JSON: itens `{titulo, texto, tipo, citacoes}`, com `tipo` ∈ definição, descrição, orientação,
  interpretação (os tipos da Sistematização) e um teto de interpretações; o Markdown só nasce na tela e no Word;
- conferências, versão do prompt, modelo e esforço.

**Bloco é estrutura; lote é execução.** O planejador pode juntar blocos numa chamada (coerência, custo) sem que eles
deixem de ser independentes no cache e no refazer.

### 2. Cinco tipos de bloco, num catálogo só

| Tipo | Fonte | Conferência |
|:--|:--|:--|
| Conteúdo | corpus, pela ficha do trecho | [T#] sustentado |
| Língua | conhecimento da IA sobre a língua comum (com a ponte) | sem citação |
| Dados | contagens e tesauro, sem IA | números conferíveis |
| Apoio | seleção literal, sem redação | obra e página |
| Externo | web | fonte externa verificada |

### 3. Catálogo

**Conteúdo (21)**

| | Bloco | Fronteira |
|:--|:--|:--|
| **A. O que é** | 1 Definologia | definição nuclear e papel teático; as formulações definicionais vêm das definições literais (S1) |
| | 2 Caracterologia | traços próprios do conceito: qualificadores e funções constitutivas (a função é permanente; o efeito, contingente) |
| | 3 Taxologia | tipos, variantes, modalidades |
| **B. Onde termina** | 4 Sinonimologia | outros nomes do mesmo conceito (seleção a refazer) |
| | 5 Desambiguação | noções vizinhas com que se confunde e o critério que as separa |
| | 6 Antonimologia | o contrário (o «bloqueia» de hoje sai daqui) |
| **C. Como funciona** | 7 Criteriologia | condições e requisitos objetivos; bloqueios que não são traço da consciência |
| | 8 Efeitologia | resultados e consequências que não são desenvolvimento de traço |
| | 9 Holossomatologia | manifestação nos veículos |
| | 10 Parafatologia | fenômenos parapsíquicos e multidimensionais |
| **D. A consciência e a prática** | 11 Atributologia | faculdades e traços da consciência que o conceito exige, mobiliza, desenvolve ou compromete (inclusive o trafar que bloqueia) |
| | 12 Paratecnologia | técnicas e procedimentos |
| | 13 Exemplologia | casos, fatos, personalidades (absorve os Contextos de uso) |
| | 14 Autopesquisa | indicadores de autavaliação |
| | 15 Terapeuticologia | desvios, profilaxia, autoterapia |
| | 16 Cosmoeticologia | valores, limites, qualificação cosmoética (absorve os descritores axiológicos) |
| | 17 Interassistenciologia | assistência, tenepes, grupocarma |
| **E. Com o que se liga** | 18 Relações conceituais | relação dita com outro conceito nomeado, com o tipo (parte de, causa, inclui…) |
| | 19 Campos | especialidades da Conscienciologia; as áreas externas (E1) como subseção na tela |
| | 20 Relação A × B | o que liga dois conceitos |
| | 21 Historiologia do termo | como o termo nasceu e evoluiu no corpus (a atual Etimologia conscienciológica) |

**Língua (5):** Definição lexicográfica, Etimologia, Sinonímia, Tradução, Cognatos.
**Dados (6):** D1 Formas (Thesaurus + Formas, grafias e siglas), D2 Família léxica (Família + Neologismos derivados),
D3 Locuções, D4 Cronologia do termo, D5 Cronologia das definições, D6 Distribuição nas obras (Panoramas).
**Apoio (3):** S1 Definições literais (verbete, glossário, Sentido pelo corpus), S2 Verbetes afins, S3 Pensatas
afins (S2 + S3 = Remissiologia).
**Externo (1):** E1 Interdisciplinaridade, sob demanda.

**Fora do catálogo:** as vistas das bases (Busca léxica, expandida, semântica, Canônica: cards de dados que leem as
bases); as etapas-lente (Foco, Acepção, Ponte, Sentido pelo corpus); o registro da pesquisa (Orquestração, Termos da
pesquisa).

### 4. O que sai

- **Sistematização** como card e como produção (distribuição, roteiro, 11 redações). Ficam: os nomes e a ordem das
  -logias no catálogo, os tipos de item, a ideia «cada trecho a uma seção» na ficha do trecho, a Remissiologia nas
  vitrines e um arranjo sistemático opcional.
- **Descritores**, repartidos pelo tipo: definicional → S1/Definologia; qualificador e funcional → Caracterologia;
  axiológico → Cosmoeticologia.
- **Atributos** como card de analogia (vira o bloco 11, com outra pergunta).
- **Neologia** como produtor: os seus cards vão para os tipos de bloco acima.
- **A remoção de repetidos depois** (`compDedupe`, `repeated` por título): as fronteiras e a conferência de fronteira
  tomam o lugar; a repetição fica só como alarme.
- **A aba fixa no card** (`aba=` no registro).
- **O nome «bloco» para a triagem** de `blocks.py`. *Feito (18/11; 1.5.052):* o módulo virou `tematica.py` e o nome,
  «base temática» (`TEMATICAS`, `triagem`); «bloco» fica só para os blocos desta ADR. As chaves gravadas nas pesquisas
  (`blocks`, `blockScores`, `blocos` no Orquestrador) não mudaram, para as pesquisas antigas abrirem como antes.

### 5. Cards e arranjos

Card: blocos que reúne, ordem, síntese opcional (lê só os blocos e só cita [T#] que eles citam), título. Arranjo:
lista de cards (abas, Caderno, MEGACONS). Um componente genérico mostra qualquer card de conteúdo a partir do JSON.

Primeira proposta, **a discutir**:

| Card | Blocos |
|:--|:--|
| Dossiê | Definologia + Caracterologia + Relações conceituais, com síntese |
| Etimologia | Etimologia (língua) + Historiologia do termo |
| Sinônimos | Sinonímia (língua) + Sinonimologia |
| Campos | Campos + E1 |
| Remissiologia | S2 + S3, com a indicação por bloco (V3) |
| Tabelas comparativas | os blocos dos dois conceitos, com síntese |
| Termos associados | levantamento de vizinhança, com descrição leve |
| Grafo, Mapa didático | blocos e levantamento de vizinhança; os grupos do U9 dão os temas |

### 6. Planejador e produção sob demanda

Dos arranjos ativos o planejador tira os cards, os blocos, as dependências, as perguntas da ficha do trecho e as
consultas semânticas. O Ajuste «Abas» passa a ser só isso. Os blocos das abas secundárias podem nascer quando a aba é
aberta (como o Caderno desde a 1.5.039). O Orquestrador decide a pertinência de cada bloco por uma pergunta à
Decisions (ver 8), no lugar de `cards.pular`.

### 7. Busca semântica

**Rota nova no MainServer** (exceção autorizada à regra de não mexer nele): `POST /api/semantic/vectors` (vetores de
uma lista de parágrafos), `POST /api/semantic/embed` (vetor de textos curtos, mesmo modelo) e `search` aceitando um
vetor. As rotas atuais não mudam.

| | Uso |
|:--|:--|
| U1 | uma consulta por bloco (termo + escopo); os trechos entram marcados pelo bloco que os pediu |
| U3 / R1 | ponte A × B: trechos próximos dos dois centros ao mesmo tempo |
| U4 | a nota semântica fica no trecho da base de entrada |
| U5 | a expansão RAG uma vez por pesquisa, guardada como dado |
| U6 | sinal de lacuna: bloco cuja consulta traz pouco |
| U7 | busca pelo sentido: o vetor das definições literais é o centro do conceito; protótipo do bloco = centro + escopo |
| U8 | diversidade na base temática de cada bloco |
| U9 | agrupamento por ideia na canônica: cobertura do catálogo, temas do Mapa e do Grafo, amostragem do Dossiê |
| U10 | pré-filtro da ficha do trecho: só os pares trecho × bloco com afinidade |
| P1–P3 | Porteira: candidatos por sentido; o trecho mais próximo do sentido como evidência da triagem; acepções pelos grupos de parágrafos |
| V1–V3 | Vitrines: ordem pela afinidade, diversidade, Remissiologia por bloco |
| R2–R3 | A × B: o que distingue (perto de um, longe do outro); os conceitos intermediários |

**Depois:** U2 (quadrantes coocorrência × semântica para Sinonimologia, Desambiguação e Relações).

### 8. Decisions

Princípios da documentação (`POST /v1/decisions`, `gpt-6-luna`): paga só a entrada; até 400 perguntas sobre a
mesma entrada; cache da entrada a partir de 1.024 tokens (`prompt_cache_key`); `choice` devolve a distribuição
inteira; `input_json`; decisões dependentes exigem requisições separadas; cortes calibrados com exemplos rotulados.

**a) Ficha do trecho: uma passada no lugar de cinco.** Entrada: parte fixa em cache (sentido, acepção, catálogo com
as fronteiras) + o trecho (ou um grupo pequeno) em `input_json`. Perguntas: trata do conceito (`score`); acepção
(`choice`, se houver mais de uma); é definição (`predicate`); a que blocos serve (uma `choice` entre os blocos e
«nenhum»); quanto serve aos 3 a 5 blocos mais prováveis pela escolha e pelos vetores (`score`); que tipo de item
sustenta (`choice`). Substitui a nota do funil, os aspectos, a triagem por bloco, a distribuição da Sistematização e
as perguntas do Sentido pelo corpus sobre a base.

**b) Conferência dos blocos.** Sustentação (o trecho como entrada, os itens que o citam como perguntas); fronteira
(`choice` entre os blocos); repetição (vetores, e `predicate` só para os pares próximos); portão da revisão
(`score` por bloco: só os reprovados vão ao Orquestrador).

**c) Planejamento e vocabulário.** Pertinência de cada bloco (`predicate`, com o sentido e o U6); uma passada de
vocabulário (Porteira, polaridade e locuções da Neologia, radical) com o mesmo formato.

Rodadas em série: de 7 ou mais para 4 (vocabulário → Sentido pelo corpus → ficha do trecho → conferência).

## Fases

Cada fase é medida contra uma linha de base antes da seguinte (como na ADR 0002).

0. **Linha de base e conjunto de referência** (feita, 17/11). Medição com `backend/tools/medir.py` em 5 consultas;
   300 trechos rotulados por LLM com régua escrita (`backend/tools/rotular_ia.py`).
1. **Catálogo no papel** (rascunho, 17/11: `docs/catalogo_blocos.md`). Fronteiras, frases de escopo e perguntas de
   cada bloco; revisão do usuário.
2. **Rota de vetores no MainServer**, com testes próprios (feita, 17/11; 1.5.041). `POST /api/semantic/vectors`
   (vetor de cada parágrafo: média normalizada dos pedaços; rows da léxica por padrão), `POST /api/semantic/embed`
   (até 64 textos, cache em memória), `vector` em `search` e `overview` (sem vetorizar nem expandir a consulta) e
   `lexical_row` nos resultados semânticos. Achado: o row semântico é o léxico + 1 nas obras indexadas de planilha
   e igual nas de JSON (ec, proj1986, zefiro); o MainServer mede o deslocamento por índice comparando os textos com
   os registros da fonte. Cliente: `ms.vectors`, `ms.embed`, `ms.semantic_overview(vector=…)`.
3. **Ficha do trecho em sombra.** Roda ao lado da triagem atual e só registra; compara bases temáticas, tempo e
   cortes (1, 5 e 10 trechos por requisição). *Avaliação feita (17/11; 1.5.042;
   `reports/ficha_sombra_2026-11/README.md`):* `app/catalogo.py` (o catálogo declarado), `app/ficha.py` (a ficha na
   Decisions, com a parte fixa em mensagem `developer` e `prompt_cache_key`) e `tools/ficha_avaliar.py`. A relevância
   da ficha concorda com a referência em 0,83 (Spearman; a nota de hoje, 0,63), 5 trechos por requisição, 1–2 s por
   conceito. **Os blocos não saem bem da Decisions** (F1 ≈ 0,45; o juiz contra ele mesmo, 0,74) e o pré-filtro por
   vetores cobre só 44% dos blocos; o `gpt-6.1-terra` em esforço baixo, com a régua escrita, chega a 0,70.
   **Decisão (17/11): a ficha em duas etapas** — Decisions para relevância e definição de todos os candidatos;
   `gpt-6.1-terra` (esforço baixo, a régua do juiz com o catálogo) para os blocos dos trechos com relevância ≥ 2,5.
   *Modo sombra (1.5.043):* Ajuste `fichaSombra` (desligado; o `medir.py` liga), `app/sombra.py` disparado em
   `bases.build_canonica` e coletado no fim da pesquisa em `result.sombra` (custo à parte). Ao vivo (Holomemória,
   `reports/sombra_ao_vivo_2026-11-17`): 296 candidatos em 20 s por US$ 0,04 (Decisions US$ 0,016, cache 42%; terra
   US$ 0,028 em 77 trechos); dos 223 trechos da canônica, 133 com relevância < 2 — 119 dos 138 semânticos e 12 dos 17
   do Thesaurus, contra 2 dos 65 léxicos; blocos vazios: Antonimologia, Cosmoeticologia, Desambiguação, Taxologia.
4. **Blocos em JSON pelo executor atual, com cache**, sem mudar a tela. Primeiro os blocos que já existem como card,
   depois os novos. *Feita (17/11; 1.5.044; `app/bloco.py`):* formato comum em `result.blocos[conceito][bloco]`
   (itens com título, texto, tipo, citações conferidas e rótulo; base; fraca; origens). **4a:** o JSON que os cards
   já pediam (Casuística, Autopesquisa, Descritores divididos pelo tipo, Desambiguação, Especialidades, Atributos,
   Antagônicos — o que «bloqueia» vai à Criteriologia) e o Markdown simples de Campos e Parafatos viram blocos sem
   chamada nova; o card refeito substitui os seus itens. **4b:** Ajuste `blocosNovos` (o `medir.py` liga): os lotes
   do catálogo (núcleo, dinâmica, manifestação, prática, valores, isolados) redigidos com a base que a ficha dá a
   cada bloco (canônica, relevância ≥ 2,5, até o teto). Ao vivo (Holomemória, `reports/blocos_ao_vivo_2026-11-17`):
   os 18 blocos, 16 com itens, 2 vazios por falta de base (Cosmoeticologia, Taxologia); 5 lotes por US$ 0,005
   (`gpt-6-luna`, médio); a tela e os cards iguais.
5. **Cards como receitas e arranjos** (abas, Caderno, MEGACONS); componente genérico na tela; leitura das pesquisas
   antigas (Markdown por card) mantida. *Feita (17/11; 1.5.045; `app/arranjos.py`):* oito cards declarados (Dossiê =
   Definologia + Caracterologia + Relações, com síntese; Tipos e limites; Como funciona; Manifestação; A consciência;
   Prática; Valores; Campos) e três arranjos (`compreensao_blocos`, `caderno_blocos`, `megacons`, este só declarado),
   servidos por `GET /api/arranjos`. Na tela, `BlocosView`/`BlocoCard` montam qualquer card do JSON (síntese, blocos
   como subseções, itens agrupados pelo rótulo quando ele classifica, base fraca marcada, vazios recolhidos) na aba
   nova «Compreensão (blocos)», que só aparece nas pesquisas com `result.blocos`; as abas de hoje não mudam. A síntese
   (`gpt-6-luna`, Ajuste `blocosNovos`) lê só os itens dos blocos do card e só cita os [T#] deles
   (`result.sinteses[conceito][card]`). No Caderno, uma seção opcional por card com item (fora do caderno padrão).
6. **Planejador e produção sob demanda.** *Feita (18/11; 1.5.046; `app/planejador.py`):* a aba «Compreensão (blocos)»
   entra no Ajuste «Abas» e liga o caminho dos blocos; dela o planejador tira os cards e os blocos (sem ela, com
   `blocosNovos`, só o Dossiê; `cardsBlocos` escolhe à mão). A 2ª etapa da ficha classifica só os blocos do plano; o
   lote do núcleo roda antes e a definição nuclear vai como lente aos outros; a pertinência de cada bloco com base é
   uma `predicate` na Decisions (abaixo de 0,25, o bloco não é redigido e fica «não pertinente»; a Definologia vale
   sempre). Sob demanda: `POST /api/research/{id}/blocos` redige depois da pesquisa, com a ficha e os textos
   guardados, e refaz a síntese; na tela, «Gerar» no bloco não pertinente ou não pedido e «Gerar este card». 6d: os
   blocos de língua (Definição lexicográfica, Etimologia, Etimologia conscienciológica, Sinonímia, Tradução,
   Cognatos), a Sinonimologia e o apoio (verbetes e pensatas afins, das vitrines) entram em Markdown, sem chamada
   nova, nos cards Etimologia, Sinônimos, Terminologia e Remissiologia. *Medição* (`reports/planejador_2026-11-18`):
   ficha + lotes + síntese custam de US$ 0,03 a 0,07 por conceito; restringir o catálogo da 2ª etapa a 3 blocos
   **não** baratou (o custo segue o número de trechos com relevância ≥ 2,5); a pertinência pulou a
   Holossomatologia de «encapsulamento energético» (0,15); o núcleo antes soma ~30 s ao fundo, fora do caminho
   crítico. Fica para depois: U1 (consulta semântica por bloco), quando a canônica for montada pela ficha.
7. **Conferência dos blocos e portão da revisão.** *Feita (18/11; 1.5.047; `app/conferencia.py`):* no fim da pesquisa
   (e depois de cada produção sob demanda), sobre os blocos de conteúdo: sustentação (cada citação de cada item, a
   pergunta de apoio das citações; a que não sustenta sai e o item sem citação sai), repetição (vetores dos itens;
   os pares com cosseno ≥ 0,86 vão a uma `predicate`; o repetido sai do bloco que vem depois no catálogo), fronteira
   (uma `choice` entre os blocos; o item que é claramente de outro fica marcado «fronteira?») e portão (`score` 0–4
   por bloco; abaixo de 2, o bloco de lote é refeito uma vez com o motivo e o que veio de card fica marcado).
   Registro em `result.conferencia[conceito]`.
8. **Limpeza.** *Feita (18/11; 1.5.048–1.5.049):* com a aba «Compreensão (blocos)» marcada, os blocos **substituem**
   os cards de conteúdo de hoje — Descritores, Atributos, Parafatos, Campos, Casuística — e a Sistematização
   (`cards.enabled` os desliga; `bloco.SUBSTITUIDOS`); os blocos que vinham deles ganham lotes próprios
   (`bloco.LOTES_CARDS`) e saem pela ficha. Desambiguação, Antonimologia e Autopesquisa **seguem com os cards** (e
   chegam aos blocos pelos adaptadores): na medição a ficha não marcou trecho nenhum para elas — vizinhos, opostos e
   perguntas de autopesquisa não estão no texto do trecho. *Medição* (`reports/blocos_final_2026-11-18`, Holomemória e
   Encapsulamento energético): a 1ª rodada (1.5.048) saiu ~30% mais barata que a pesquisa de hoje, mas perdeu
   conteúdo — esses três blocos sem base, Exemplologia com 1 item, Atributologia e Parafatologia vazias com base de 9
   e 15 trechos. Correções (1.5.049): a base fraca é completada com os trechos de relevância ≥ 2 até o mínimo do
   bloco (`bloco.REL_COMPLETA`; a 2ª etapa da ficha passa a ver os de ≥ 2), o bloco que volta vazio com base ≥ 3 é
   pedido de novo, sozinho (`meta.deNovo`), e a produção sob demanda lê os textos da canônica. Na 2ª rodada,
   Atributologia 0 → 6, Parafatologia 0 → 10, Exemplologia 1 → 12 itens, e o custo voltou para perto do de hoje
   (Holomemória US$ 0,86 contra 0,96; Encapsulamento 0,67–0,72 contra 0,69; o Interdisciplinar, ~US$ 0,6–0,7, é a
   maior parte e varia de uma rodada a outra): a economia da 1ª rodada vinha em boa parte do conteúdo perdido. A 3ª
   rodada (Encapsulamento, com os três cards de volta) trouxe a Desambiguação e a Autopesquisa pelos cards. A
   repetição entre cards
   (`repeated`, `dedupe_analogias`) deixa de ter o que conferir e a conferência de fronteira e de repetição dos
   blocos toma o lugar; as seções dos blocos entram no Caderno padrão. **Decisões:** o código dos cards substituídos
   fica — é o caminho sem a aba (o padrão do app, que não muda) e a leitura das pesquisas antigas; a Neologia segue
   como produtora, porque os blocos de língua leem dela (6d); o Dossiê de hoje (aba Dossiê) segue ao lado do Dossiê
   de blocos até a comparação dos dois. Remover o código antigo é passo à parte, quando a aba nova virar o padrão.
   **Ajustes (1.5.051):** liga-se e desliga-se por **aba** e, na aba dos blocos, por **card de conteúdo** — não por bloco:
   o bloco é produzido em lote com os vizinhos, a pertinência já pula o que não cabe ao conceito e o bloco não pedido
   pode ser gerado depois. O Dossiê de blocos sai sempre (é a lente); as fontes de um card de blocos (Desambiguação,
   Antonimologia, Autopesquisa) saem se o card foi pedido (`bloco.FONTES`), e com a aba a Sistematização fica
   desabilitada. Saíram do menu os ajustes que repetiam a aba (Grafo em segundo plano, Gerar cards
   interdisciplinares; o `sistematizacao` já não tinha controle): ficam no backend só para as pesquisas antigas.
   Entrou a «Conferência dos blocos» (`blocosConferencia`). A aba dos blocos segue fora do padrão das abas.

## Fase 0: o que a medição mudou (17/11)

Linha de base em `reports/linha_base_2026-11-17/` (10 execuções, todas as abas); conjunto de referência em
`reports/referencia_2026-11/` (300 trechos rotulados pelo `gpt-6.1-sol` com régua escrita; o usuário preferiu os
rótulos da LLM aos seus). O catálogo detalhado da fase 1 está em `docs/catalogo_blocos.md`.

- **O card interdisciplinar (web) é de 50% a 70% do custo de toda pesquisa.** E1 sob demanda deixa de ser só
  cuidado: é a maior economia do desenho.
- **Cache da Decisions: 0 em todas as execuções** (74 a 256 requisições, até 9.538 perguntas).
- **A Sistematização cita 121 trechos em média e cobre de 57% a 83% do que os outros cards citam.**
- **A busca semântica traz sobretudo ruído** (relevância média 0,93 contra 2,83 da léxica). Corrige a leitura da
  seção 7: os usos U1, U7 e U10 são, antes de tudo, filtros de precisão; volume semântico sem foco piora a base.
- **Um corte fixo não serve a todo conceito:** em «encapsulamento energético» 34 de 59 trechos da canônica não tratam
  do conceito; em «Holomemória» 11 de 16 abaixo do corte têm relação clara com ele. Decisão: os blocos de conteúdo
  leem relevância ≥ 3 (a 2 só completa base fraca), e o corte do bloco é por posição, com piso.
- **O aspecto «definição» é frouxo** (113 de 300 contra 4 da referência): S1 ganha pergunta estrita na ficha.
- **A triagem por bloco no corte 5 deixa passar demais** (precisão de 0,08 a 0,17 em Desambiguação, Campos,
  Casuística, Autopesquisa; 0,75 em Atributos).
- **Relações conceituais estreitada** para «relação dita, com conceito nomeado e tipo»: na referência ela virava
  depósito dos trechos de relevância 2.

## Em aberto

- Cards e abas: a tabela da seção 5 é só um ponto de partida.
- Quantos trechos por requisição na ficha do trecho (fase 3).
- O nome do bloco 11 e a lista fechada das relações (exige, mobiliza, desenvolve, compromete).
- **Para depois:** o bloco Lacunas e controvérsias (U6 e a cobertura do U9); o U2.

## Consequências

- Uma regra, uma conferência ou uma correção vale no bloco, e todo card que o usa a recebe.
- Mudar um card de aba, ou o Caderno de ordem, é configuração.
- Menos produções (de cerca de 25, os 13 cards e as 12 seções, para os blocos que o planejador pede) e menos rodadas
  na Decisions; mais consultas semânticas (baratas) e mais trechos na entrada (por isso o pré-filtro).
- Risco maior no Dossiê e na Sinonimologia, afinados por benchmark: o Dossiê muda de forma; os cortes mudam de escala
  com as perguntas novas. Por isso a fase 0 e a sombra da fase 3.
- Blocos novos de base fraca (Holossomatologia, Interassistenciologia) sairão vazios com frequência: correto pela
  regra «vazio é melhor que fraco»; na tela, recolhidos.
- Pesquisas antigas precisam de leitura de compatibilidade.
- O MainServer muda pela primeira vez neste projeto.
