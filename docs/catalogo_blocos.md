# Catálogo de blocos (ADR 0004, fase 1)

**Data:** 17/11/2026 · **Estado:** contrato da fase 1, implementado nas fases 2–8 (18/11/2026, até a 1.5.052); desde a 1.6.000
(ADR 0005), o único caminho da Compreensão · Base:
ADR 0004, linha de base (`reports/linha_base_2026-11-17/`) e conjunto de referência (`reports/referencia_2026-11/`).

> **O que a implementação mudou deste contrato** (vale o código; fluxo em `docs/PIPELINE.md`):
> - **Base do bloco:** os trechos de relevância **≥ 2,5** marcados para ele, completada com os de ≥ 2 até o mínimo
>   (`bloco.REL_BASE`, `bloco.REL_COMPLETA`), não ≥ 3. Mínimo e teto de cada bloco: `catalogo._LIMITES`.
> - **A que blocos o trecho serve:** a 2ª etapa da ficha é um LLM (gpt-6.1-terra, esforço baixo) sobre os trechos de
>   relevância ≥ 2, não a `choice`/`score` da Decisions (a avaliação da fase 3 mostrou blocos ruins pela Decisions).
> - **Frase de escopo e busca semântica por bloco (U1):** não implementadas.
> - **Saída:** cada item tem `titulo`, `texto`, `tipo`, `rotulo` e `citacoes`; a definição nuclear vai na `sintese` da
>   Definologia (não em `extra`).
> - **Desambiguação, Antonimologia e Autopesquisa** (os relacionais) são redigidos nos lotes, mas a base vem da
>   triagem temática (`bloco.bases_relacionais`), não da ficha: a ficha quase não marca trechos para eles.
> - **Antes de redigir**, uma pergunta de pertinência por bloco (Decisions); **depois**, a conferência dos blocos
>   (sustentação, repetição, fronteira, portão).

Este documento é o contrato de cada bloco antes do código: o que responde, a fronteira (cobre / não cobre e para onde
vai o que não cobre), a frase de escopo da busca semântica, a pergunta da ficha do trecho, a base e a saída.

## Regras comuns

**Relevância antes do bloco.** Todo trecho passa primeiro pela pergunta de relevância da ficha do trecho (0–4, a régua
de `backend/tools/rotular_ia.py`):

| Nível | Régua |
|:--|:--|
| 4 | o trecho é sobre o conceito |
| 3 | diz algo substantivo sobre o conceito, embora o assunto principal seja outro |
| 2 | relação clara com o conceito (vizinho, parte, efeito), sem dizer nada próprio dele |
| 1 | cita o termo de passagem, ou trata de outro conceito de nome parecido |
| 0 | não fala do conceito |

- **Blocos de conteúdo leem trechos de relevância ≥ 3.** O nível 2 só completa a base de um bloco abaixo do mínimo
  (marcada como fraca), e entra na Desambiguação e nas Relações conceituais quando o vizinho é o assunto.
  Motivo: na referência, a semântica tem relevância média 0,93 e só 8 de 108 trechos ≥ 3; a canônica de
  «encapsulamento energético» tinha 34 de 59 trechos abaixo de 2.
- **Corte do bloco por conceito, não fixo.** A nota do bloco (0–10) entra por posição: os melhores até o teto, com um
  piso absoluto (5) e a regra «vazio é melhor que fraco». Motivo: o corte 5 de hoje deixa passar de 83% a 92% de
  trechos que não servem ao bloco em Desambiguação, Campos, Casuística e Autopesquisa.
- **Um trecho pode servir a até 3 blocos.** A ficha pergunta a distribuição entre os blocos (`choice`) e dá nota
  (`score`) só aos 3 a 5 mais prováveis pela escolha e pelos vetores.
- **Fixos:** o verbete do termo e as definições literais (S1) entram como lente em todo bloco de conteúdo; não contam
  no teto.
- **Saída comum:** `{"itens": [{"titulo", "texto", "tipo", "citacoes"}]}`, com `tipo` ∈ definição, descrição,
  orientação, interpretação; no máximo 2 itens de interpretação por bloco; toda afirmação com [T#] de trecho da base
  do bloco. Campos próprios de cada bloco vão em `extra` (tabela abaixo).
- **Frase de escopo:** a consulta semântica do bloco (U1, não implementada; o protótipo do vetor que pré-filtrava os blocos da ficha saiu em 08/12/2026, STATUS item 22). `{termo}` é o termo;
  `{sentido}` é a primeira definição literal. Versionada com o bloco.

## Blocos de conteúdo

### A. O que é

**1. Definologia** — *O que o conceito é e para que serve?*
- **Cobre:** a definição nuclear (gênero próximo, natureza, mecanismo, finalidade) e o papel teático (para que serve
  na evolução).
- **Não cobre:** traços e funções → Caracterologia; tipos → aba Taxonomia; o que não é → Desambiguação.
- **Base:** S1 (definições literais, fixas) + trechos com `definicao = true` ou relevância 4; mín. 1, teto 30.
- **Pergunta da ficha:** `predicate` «O trecho define o PRÓPRIO conceito (diz o que ele é)? Definir um derivado, uma
  locução ou um vizinho não conta.» (na referência: 4 em 300; o aspecto «definição» de hoje marcava 113).
- **Frase de escopo:** «o que é {termo}: definição, natureza e finalidade».
- **Saída:** `extra.nuclear` (1 parágrafo), `extra.papel` (1–2 frases), `itens` = formulações literais do S1.
- **Depende de:** nada. É a lente dos demais.
- **Vem de:** Definição nuclear e papel teático do Dossiê; Descritores do tipo definicional.

**2. Caracterologia** — *Como o conceito é?*
- **Cobre:** propriedades e qualificadores do próprio conceito; funções constitutivas (o que ele faz por natureza:
  permanente).
- **Não cobre:** o que resulta de vivê-lo (contingente) → Efeitologia; traços da consciência → Atributologia;
  valores → Cosmoeticologia; manifestação nos veículos → Holossomatologia.
- **Pergunta:** «O trecho atribui ao conceito uma propriedade, qualificador ou função que lhe é própria?»
  Níveis: nenhuma · qualificação vaga · propriedade sugerida · propriedade dita · propriedade dita e explicada.
- **Frase de escopo:** «características, propriedades e funções de {termo}».
- **Base:** mín. 3, teto 40. **Saída:** `extra.natureza` ∈ qualificador, função.
- **Vem de:** Características do Dossiê; Descritores qualificadores e funcionais; Caracterologia da Sistematização.

**3. Taxologia** — *Que tipos ele tem?* **Retirado em 06/12/2026 (ADR 0008):** os tipos saem na aba
Taxonomia, em grupos taxonômicos. O texto abaixo fica como registro.
- **Cobre:** tipos, variantes, modalidades, graus, classificações do conceito.
- **Não cobre:** conceitos vizinhos (não são tipos dele) → Desambiguação ou Relações.
- **Pergunta:** «O trecho distingue tipos, variantes, graus ou modalidades do conceito?»
- **Frase de escopo:** «tipos, modalidades e classificação de {termo}».
- **Base:** mín. 0, teto 20. **Saída:** `extra.criterio` (o critério da classificação, quando dito).
- **Vem de:** Taxologia da Sistematização (novo como bloco).

### B. Onde termina

**4. Sinonimologia** — *Que outros nomes ele tem?*
- **Cobre:** outros nomes do mesmo conceito no corpus (sinônimos, siglas, formas por extenso), cada um com o trecho que
  o mostra.
- **Não cobre:** vizinhos → Desambiguação; termos associados → card de Termos associados.
- **Base:** por formas (como hoje: os trechos com as formas «mesmo» da Porteira e do Thesaurus) + 20 de definição;
  teto 120. Sem pergunta de bloco na ficha.
- **Conferência:** `predicate` por item «este nome designa o mesmo conceito?» (substitui o tipo de item de hoje).
- **Vem de:** Sinonimologia (vazia em 2 de 8 execuções da linha de base; o U2, depois, traz candidatos).

**5. Desambiguação** — *Com o que se confunde, e o que separa?*
- **Cobre:** noções vizinhas com que o conceito é confundido, e o critério que os separa.
- **Não cobre:** o oposto → Antonimologia; a relação sem contraste → Relações conceituais.
- **Pergunta:** «O trecho distingue o conceito de outra noção, dizendo a diferença?» Níveis: nenhum contraste · outra
  noção citada · contraste implícito · diferença dita · critério de distinção explícito. (Uma pergunta só: hoje são
  três, e a de «noções vizinhas» deixava passar quase tudo.)
- **Frase de escopo:** «diferença entre {termo} e noções semelhantes».
- **Base:** aceita relevância 2 quando o vizinho é o assunto; mín. 0, teto 25. **Saída:** `extra.vizinho`.
- **Vem de:** Desambiguação (precisão de 0,13 no corte 5 na referência).

**6. Antonimologia** — *O que é o contrário?*
- **Cobre:** o oposto, o avesso do conceito.
- **Não cobre:** o que bloqueia → Criteriologia (condição) ou Atributologia (trafar).
- **Pergunta:** «O trecho aponta o OPOSTO do conceito (a noção contrária)?»
- **Frase de escopo:** «o oposto de {termo}».
- **Base:** mín. 0, teto 15. **Vem de:** Antagônicos, só «Opõe».

### C. Como funciona

**7. Criteriologia** — *Em que condições ocorre?*
- **Cobre:** condições, requisitos e circunstâncias objetivas (ambiente, momento, energia, técnica prévia); bloqueios
  que não são traço da consciência.
- **Não cobre:** traços e faculdades → Atributologia; resultados → Efeitologia.
- **Pergunta:** «O trecho diz uma condição, requisito ou circunstância para o conceito ocorrer, ou o que o impede (sem
  ser um traço da consciência)?»
- **Frase de escopo:** «condições e requisitos para {termo}».
- **Base:** mín. 0, teto 25. **Saída:** `extra.sentido` ∈ favorece, exige, impede.

**8. Efeitologia** — *O que resulta dele?*
- **Cobre:** resultados, consequências, benefícios e prejuízos de viver ou aplicar o conceito.
- **Não cobre:** o desenvolvimento de um traço → Atributologia; função constitutiva → Caracterologia.
- **Pergunta:** «O trecho diz um resultado ou consequência do conceito?»
- **Frase de escopo:** «efeitos e consequências de {termo}».
- **Base:** mín. 0, teto 25. **Saída:** `extra.valencia` ∈ benefício, prejuízo, neutro.

**9. Holossomatologia** — *Como se manifesta nos veículos?*
- **Cobre:** soma, energossoma, psicossoma, mentalsoma, paracérebro.
- **Pergunta:** «O trecho liga o conceito a um veículo de manifestação da consciência?»
- **Frase de escopo:** «{termo} no soma, no energossoma, no psicossoma e no mentalsoma».
- **Base:** mín. 0, teto 20. **Saída:** `extra.veiculo`.

**10. Parafatologia** — *Que fenômenos o acompanham?*
- **Cobre:** fenômenos parapsíquicos, projetivos, energéticos, perceptivos; vivências multidimensionais.
- **Pergunta:** a de hoje (`analogias_parafatos`), que teve precisão de 0,61 no corte 5.
- **Frase de escopo:** «fenômenos parapsíquicos ligados a {termo}».
- **Base:** mín. 0, teto 30.

### D. A consciência e a prática

**11. Atributologia** — *Que traços da consciência ele envolve?*
- **Cobre:** faculdades (lucidez, memória, atenção, discernimento) e traços (trafores, trafares, posturas) que o
  conceito exige, mobiliza, desenvolve ou compromete.
- **Não cobre:** condições objetivas → Criteriologia; outros resultados → Efeitologia.
- **Pergunta:** «O trecho liga o conceito a uma faculdade ou traço da consciência, dizendo se o conceito o exige,
  mobiliza, desenvolve ou compromete?»
- **Frase de escopo:** «faculdades e traços da consciência envolvidos em {termo}».
- **Base:** mín. 0, teto 30. **Saída:** `extra.relacao` ∈ exige, mobiliza, desenvolve, compromete.
- **Vem de:** Atributos (a melhor triagem de hoje: precisão 0,75), sem o «pré-requisito ou efeito».

**12. Paratecnologia** — *Como se aplica na prática?*
- **Cobre:** procedimentos, exercícios e modos de aplicar o conceito com ação própria.
- **Pergunta:** «O trecho descreve um procedimento ou exercício aplicado ao conceito, independente de técnica nomeada?»
- **Frase de escopo:** «procedimentos e exercícios para aplicar {termo}».
- **Base:** mín. 0, teto 20.

**Técnicas da Conscienciologia** — *Que técnicas nomeadas se ligam ao conceito?*
- **Cobre:** técnicas, métodos e protocolos nomeados nas fontes da Conscienciologia com relação demonstrável com o conceito estudado.
- **Unidade:** um item por técnica, com o nome da fonte como título. Propósito, vínculo com o conceito, etapas e componentes documentados aparecem no corpo do item.
- **Pergunta:** «O trecho nomeia uma técnica da Conscienciologia e mostra como o conceito se liga a ela?»
- **Vínculo:** indique se o conceito é a técnica, sua finalidade, etapa ou componente, instrumento ou condição de aplicação. Explique o vínculo na descrição com citação.
- **Frase de escopo:** «técnicas nomeadas da Conscienciologia que usam, ensinam ou incluem {termo}».
- **Base:** mín. 0, teto 20.

**13. Exemplologia** — *Em que casos aparece?*
- **Cobre:** casos, fatos, episódios, personalidades e situações concretas.
- **Pergunta:** «O trecho traz um caso, fato ou situação concreta do conceito?»
- **Frase de escopo:** «exemplos e casos de {termo}».
- **Base:** mín. 0, teto 20 (raro na referência: 2 em 300).

**14. Autopesquisa** — *Como a pessoa se avalia?*
- **Cobre:** perguntas, indicadores e critérios para a pessoa aferir a própria vivência do conceito.
- **Pergunta:** a de hoje, mais estrita: «O trecho dá uma pergunta, indicador ou critério para a pessoa avaliar a si
  mesma quanto ao conceito?» (precisão de hoje: 0,17).
- **Frase de escopo:** «como avaliar a própria vivência de {termo}».
- **Base:** mín. 0, teto 15.

**15. Terapeuticologia** — *Que desvios e que remédio?*
- **Cobre:** patologias, desvios, assédios ligados ao conceito; profilaxia e autoterapia.
- **Pergunta:** «O trecho trata de um desvio ou patologia ligada ao conceito, ou da prevenção e terapia dele?»
- **Frase de escopo:** «patologias, profilaxia e terapia de {termo}».
- **Base:** mín. 0, teto 20.

**16. Cosmoeticologia** — *Que valores e limites?*
- **Cobre:** valores, princípios, limites e qualificação cosmoética do conceito.
- **Pergunta:** «O trecho qualifica o conceito por um valor, princípio ou limite cosmoético?»
- **Frase de escopo:** «a dimensão cosmoética de {termo}».
- **Base:** mín. 0, teto 20.
- **Vem de:** Descritores axiológicos; Cosmoeticologia da Sistematização.

**17. Interassistenciologia** — *Como serve à assistência?*
- **Cobre:** assistência, tenepes, grupocarma, ressarcimento.
- **Pergunta:** «O trecho liga o conceito à assistência a outras consciências (tenepes, grupocarma, ressarcimento)?»
- **Frase de escopo:** «{termo} na interassistência e na tenepes».
- **Base:** mín. 0, teto 20.

### E. Com o que se liga

**18. Relações conceituais** — *Com que conceitos se liga, e como?*
- **Cobre:** relação **dita** entre o conceito e outro conceito **nomeado**, com o tipo da lista fechada (parte de,
  inclui, hiperônimo, hipônimo, causa, efeito, pré-requisito, condição, instrumento…).
- **Não cobre:** trecho que só é vizinho do tema, sem dizer a relação (na referência, a LLM pôs 103 trechos aqui,
  quase todos de relevância 2: a fronteira de antes era larga demais).
- **Pergunta:** «O trecho diz que tipo de relação o conceito tem com outro conceito nomeado?» Níveis: nenhum · outro
  conceito ao lado · relação sugerida · relação dita · relação dita e tipificada.
- **Frase de escopo:** «relação de {termo} com outros conceitos».
- **Base:** aceita relevância 2 quando a relação é dita; mín. 3, teto 40. **Saída:** `extra.conceito`, `extra.tipo`.

**19. Campos** — *Em que especialidades se situa?*
- **Cobre:** especialidades da Conscienciologia em que o conceito é tratado. As áreas externas (E1) aparecem como
  subseção na tela, mas são outro bloco.
- **Pergunta:** a de hoje, com as vagas por especialidade (`diverse`).
- **Frase de escopo:** «{termo} nas especialidades da Conscienciologia».
- **Base:** mín. 0, teto 12.

**20. Relação A × B** — só na consulta de dois conceitos. Base de hoje (ADR 0002, lote 3) mais a ponte por vetor (R1);
  as distinções (R2) alimentam as Tabelas comparativas.

**21. Historiologia do termo** — *Como o termo nasceu e evoluiu?*
- **Base:** D4 (cronologia), D5 (cronologia das definições) e o primeiro parágrafo de cada obra, sem a ficha.
- **Vem de:** Etimologia conscienciológica da Neologia.

## Língua, dados, apoio e externo

| Bloco | Tipo | Entrada | Saída | Vem de |
|:--|:--|:--|:--|:--|
| Definição lexicográfica, Etimologia, Sinonímia, Tradução, Cognatos | língua | o termo e a ponte | como hoje | Terminologia |
| D1 Formas | dados | Thesaurus | formas por tipo, com contagem | Thesaurus + Formas, grafias e siglas |
| D2 Família léxica | dados | tesauro e contagens | derivados por prefixo e sufixo, com o ano | Família + Neologismos derivados |
| D3 Locuções | dados | contagens | locuções e parágrafos | Neologia |
| D4 Cronologia do termo | dados | contagens | obras pela data, 1º parágrafo | Neologia |
| D5 Cronologia das definições | dados | S1 + datas | definições pela data | Neologia |
| D6 Distribuição nas obras | dados | contagens | parágrafos por obra | Panoramas |
| S1 Definições literais | apoio | verbete, glossário, ficha (`definicao`) | trechos literais | Sentido pelo corpus |
| S2 Verbetes afins / S3 Pensatas afins | apoio | vitrines + vetores (V1–V3) | itens com a ligação | Vitrines |
| E1 Interdisciplinaridade | externo | web | áreas, autores, obras | Especialidades (50% a 70% do custo da pesquisa: sob demanda) |

## Grupos de produção (lotes)

Blocos que o planejador pode redigir numa chamada, porque dividem trechos (rótulos da referência: pares que mais se
repetem):

| Lote | Blocos |
|:--|:--|
| Núcleo | Definologia → (depois) Caracterologia + Relações conceituais |
| Dinâmica | Criteriologia + Efeitologia + Atributologia |
| Manifestação | Holossomatologia + Parafatologia |
| Prática | Técnicas da Conscienciologia + Paratecnologia + Exemplologia + Autopesquisa |
| Valores | Terapeuticologia + Cosmoeticologia + Interassistenciologia |
| Fronteiras | Desambiguação + Antonimologia |
| Isolados | Sinonimologia, Campos, Historiologia |

Cada bloco do lote continua com a sua base, o seu cache e o seu refazer.

## Conferência com a referência (estimativa)

Trechos de relevância ≥ 3 na amostra de 75 e os blocos que a LLM deu a eles:

| Conceito | Relevância ≥ 3 (semânticos) | Blocos mais servidos |
|:--|:--|:--|
| consciência | 33 (0) | Atributologia 17, Caracterologia 11, Holossomatologia 10, Parafatologia 8 |
| Paradireito | 30 (0) | Relações 14, Cosmoeticologia 11, Caracterologia 8, Efeitologia 6 |
| Holomemória | 22 (4) | Relações 11, Caracterologia 8, Parafatologia 7, Atributologia 5 |
| encapsulamento energético | 14 (4) | Efeitologia 7, Interassistenciologia 5, Parafatologia 5 |

Levado à canônica inteira, um conceito estreito como «encapsulamento energético» teria por volta de 20 a 25 trechos
de relevância ≥ 3 para todos os blocos: a maior parte dos blocos sai vazia ou fraca. É o comportamento pedido («vazio
é melhor que fraco»), mas mostra duas coisas para a fase 3: a consulta por bloco (U1) tem de trazer trechos novos
**relevantes** (não mais volume), e o nível 2 como complemento precisa ser medido conceito a conceito. O peso de cada
bloco também varia muito com o conceito (Cosmoeticologia é o 2º em Paradireito e quase nada em Holomemória): o
planejador decide pela pertinência (ADR 0004, seção 8c), não por uma lista fixa.

## Para conferir na fase 3 (ficha em sombra)

- As perguntas novas contra os rótulos da referência: precisão e cobertura por bloco, com o corte por posição.
- Relevância ≥ 3 como entrada: quantos blocos ficam abaixo do mínimo em conceitos de base estreita.
- A pergunta estrita de definição: concordância com os 4 trechos de definição da referência e com o S1 de hoje.
