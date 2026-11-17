# 0004 — Blocos, cards e arranjos: o conteúdo em peças independentes

**Data:** 17/11/2026 · **Estado:** proposta (rascunho para discussão; nada implementado)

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
| **E. Com o que se liga** | 18 Relações conceituais | rede tipada (parte de, causa, inclui…) |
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
- **O nome «bloco» para a triagem** de `blocks.py` (passa a «seleção»).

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

0. **Linha de base e conjunto de referência.** Medição com `backend/tools/medir.py` em 4 ou 5 conceitos; cerca de 100
   trechos por conceito marcados pelo usuário (serve a que bloco? é definição?) para calibrar os cortes.
1. **Catálogo no papel.** Fronteiras, frases de escopo e perguntas de cada bloco; revisão do usuário.
2. **Rota de vetores no MainServer**, com testes próprios.
3. **Ficha do trecho em sombra.** Roda ao lado da triagem atual e só registra; compara bases temáticas, tempo e
   cortes (1, 5 e 10 trechos por requisição).
4. **Blocos em JSON pelo executor atual, com cache**, sem mudar a tela. Primeiro os blocos que já existem como card,
   depois os novos.
5. **Cards como receitas e arranjos** (abas, Caderno, MEGACONS); componente genérico na tela; leitura das pesquisas
   antigas (Markdown por card) mantida.
6. **Planejador e produção sob demanda.**
7. **Conferência dos blocos e portão da revisão.**
8. **Limpeza:** Sistematização, Descritores, analogias, Neologia como produtor, `compDedupe`, `repeated` por título.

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
