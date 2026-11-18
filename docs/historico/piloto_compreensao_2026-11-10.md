# Piloto da aba Compreensão — achados, conclusões e soluções (1.4.218 → 1.4.219)

Data: 10/11/2026. Termo auditado: **«Paracérebro»**, com a «Aba em foco» na Compreensão (`focusTab: "aprof"`).

Este documento é o **guia de referência** para ajustar as demais abas, uma por vez, como combinado: o que olhar, o
que encontramos, o que decidimos e por quê. Os números da auditoria estão na seção 2; a lista de verificação para as
próximas abas está na seção 6; a medição de cada versão, na seção 7.

> **Documento vivo (memorial).** A cada ajuste, medição ou descoberta nesta aba ou nas próximas, acrescente aqui o que
> mudou, o que foi medido e o que ficou a fazer, com a data e a versão. O histórico fica no fim (seção 9).

---

## 1. Método da auditoria (repetir em cada aba)

1. **Isolar a aba.** Em Ajustes › Avançado › Redação › «Aba em foco», escolher a aba. Ficam sempre ligadas a Visão
   geral, a Busca léxica, a Léxica expandida, a Busca semântica e a Base canônica. A porteira, a montagem das bases e
   o Orquestrador seguem funcionando.
2. **Rodar pela interface, desde a porteira** (não por `curl`): a porteira faz chamadas próprias (`/api/check-term`,
   `/api/term-field`) que um POST direto em `/api/research` pula.
3. **Guardar o resultado e os prompts:**
   - o resultado: `GET /api/research/{id}` (etapas, `result.llm`, `cardRuns`, `canon`, `reviews`, `reading`);
   - os pedidos inteiros enviados à IA: `reports/{id}/prompts.json` (ou `GET /api/research/{id}/prompts?step=…`).
4. **Ler cada etapa:** o que entrou, o que saiu, quantas chamadas, tempo e custo (`result.llm.byStep`, `byCard`).
5. **Conferir a fidelidade:** para cada item dos cards, abrir o texto do [T#] citado na base canônica
   (`result.canon.items`) e checar se o item diz o que o trecho diz.
6. **Atenção ao cache:** `llmCache` ligado devolve a resposta antiga quando o pedido é idêntico. Na auditoria, os três
   blocos vieram do cache (o texto vale, o tempo não). Para medir o tempo real, desligar o cache ou mudar o prompt.
7. **Hermenêutica** (ver 3.6): ler os textos como a Conscienciologia os escreve antes de chamar algo de erro.

---

## 2. A pesquisa auditada (1.4.218)

| Etapa | Resultado | Observação |
|---|---|---|
| Porteira | 186 documentos; «campo semântico» pré-marcado, 13 formas | 4 chamadas a `/api/term-field`; «paracerebrologia» como flexão; «consciência» (2487 documentos) entre os sinônimos sugeridos |
| Definologia | sem verbete; 3 definições fixas (T1–T3) | *700 Experimentos*, *Projeciologia*, *Dicionário de Argumentos* |
| Busca léxica | 197 ¶ + 59 do funil do Thesaurus | LO e DAC selecionados |
| Base de entrada | 256 candidatos | 44 abaixo do corte, 3 repetidos |
| Base canônica | 212 trechos [T#] | 61% do *Léxico de Ortopensatas*; 60 trechos com menos de 160 caracteres |
| Triagem por bloco | os 3 blocos bateram no teto de 15 | aprovados: 41 / 32 / 27 |
| Dossiê | 1 chamada, 47 s (caminho crítico), 24 mil tokens de entrada | cita 28 dos 212 trechos (13%) |
| Atributos | 4 itens «Decorre:» | repetem características do dossiê (T33) |
| Parafatos | 8 itens | consciência cósmica duas vezes (T27, T13) |
| Desambiguação | 1 acepção, 1 contraste («cérebro») | lista o próprio termo em «Termos próximos» |
| Revisão do Orquestrador | 1 chamada, 4 s, os 4 cards aprovados | via só os 800 primeiros caracteres de cada card e nenhum trecho |
| Total | 54 s, ~US$ 0,008 | isolamento por aba correto: Neologia, Vitrines, Sistematização e Grafo pulados |

**Conclusão geral.** A arquitetura (três bases, cards independentes, chave por aba) funcionou como esperado. A perda
de qualidade está no fim do fluxo: os cards são redigidos com cuidado, mas **nada os conferia de verdade**. A revisão
funcionava como um carimbo. Por isso, começamos por ela: sem uma revisão que veja os erros, os ajustes de prompt
ficam sem medida.

---

## 3. Achados, conclusões e soluções

### 3.1 Revisão do Orquestrador (o maior problema)
- **Achado:** recebia só o começo de cada card (800 caracteres) e nenhum texto da base. Não tinha como checar
  fidelidade nem repetição, e aprovava tudo. Para o dossiê, «trechos lidos» ia `null`.
- **Solução (`review.py`):**
  - o card inteiro (`SHOWN = 12000`);
  - o texto dos trechos citados (`passages_block`: até 120 trechos, 700 caracteres cada), passado pelos chamadores
    (`run_concept.review_concept`, `run_multi.review_relation`) com `passages` e `fixed`;
  - os trechos citados em comum por dois cards (`shared`; `trechosEmComum`), sem as definições fixas;
  - o prompt confere **fidelidade**, **repetição** (entre cards e dentro do mesmo card) e **tipo**, e já traz a regra
    de hermenêutica (3.6);
  - `MAX_REDO` 3 → 5; `hedge_after` 30 → 60 s;
  - o dossiê informa a base que leu (`focus` = ids da canônica);
  - a etapa «modulos» termina com o resumo (`verdict_line`: «revisão: 4 cards, todos aprovados»), em vez de ficar
    em «revisão do Orquestrador…».
- **Para as outras abas:** todo card de conteúdo deve chegar à revisão com o conteúdo inteiro e os trechos que cita.
  Cards fora de `modules` (dossiê, relação, Sistematização, Foco) precisam passar `focus` explicitamente.

### 3.2 Dossiê (a narração das fontes)
- **Achado:** a Definição nuclear virava comentário sobre as fontes («a definição de *700 Experimentos* o situa…,
  enquanto o *Dicionário*…»). A regra 4 («explicite a diferença e a fonte») provocava isso mesmo quando as definições
  se complementavam.
- **Decisão do usuário:** não narrar as fontes; ir direto ao conteúdo, porque as citações [T#] no fim já dizem a origem.
- **Solução (`prompts.DOSSIE_TASK`):**
  - regra 4: definições que se complementam viram uma só formulação; a diferença só entra quando há divergência real,
    e é dita em conteúdo, não em fontes;
  - regra 5 (nova): proibido «a definição de tal obra…», «o corpus apresenta…», «é descrito como…»;
  - a Definição nuclear «define: não nomeia obras nem compara fontes».
- **Outros achados do dossiê e as soluções:**
  - a Consciex Livre apareceu em três seções pelo mesmo trecho → Distinções só aceita uma noção já tratada em Relações
    se acrescentar o critério; Relações só repete um termo da definição se disser algo novo;
  - o tipo «derivado» era ambíguo (palavra ou conceito) → `RELATION_TYPES` usa «derivado conceitual» (o que nasce do
    conceito);
  - as Características invadiam os Atributos (autocognição, cosmovisão, discernimento) → o prompt diz que o efeito do
    conceito sobre a cognição ou a conduta da consciência é atributo, não característica.

### 3.3 Base temática geral (ruído e custo do dossiê)
- **Achado:** 80 mil caracteres de base para 28 citações. Muitos aforismos de uma frase («O paracérebro da CL não
  enverga nenhuma coroa»).
- **Solução (`bases.py`):** `GERAL_MAX` 200 → 120; o trecho curto (`SHORT_CHARS = 160`) com nota abaixo de
  `SHORT_KEEP = 7` só preenche as vagas que sobram. O curto de nota alta concorre normalmente.
- **Atenção:** os 200 tinham sido validados por benchmark em 26/10. Medir de novo numa pesquisa real (qualidade e
  tempo do dossiê) e reverter se a cobertura cair.

### 3.4 Triagem por bloco (o teto)
- **Achado:** os três blocos bateram no teto de 15 trechos com 41, 32 e 27 aprovados. A Desambiguação perdeu
  justamente os trechos sobre paracérebro × mentalsoma (T7, T92).
- **Decisão do usuário:** teto 40.
- **Solução (`blocks.BLOCKS`):** `max: 40` em desambiguacao, analogias_parafatos, analogias_atributos e
  analogias_antagonicos (o mesmo teto de 15).
- **Para as outras abas:** conferir em `canon.blocks` se `chosen == max` com `passed` muito acima. Se for, o teto
  está cortando.

### 3.5 Desambiguação e Parafatos
- **Desambiguação — achado:** um único contraste; o próprio termo em «Termos próximos»; faltaram as palavras da mesma
  família em sentido vizinho (paracerebral, paracerebrologia), a forma «cérebro extrafísico» e a holomemória, que o
  próprio prompt pede.
- **Solução:**
  - o renderizador (`prompts._desambiguacao_md`) lista em «Termos próximos» só os afins e omite a linha quando não há
    nenhum;
  - novo extra `"near"` (`blocks.CARDS`) e `run_concept.near_forms`: as formas candidatas (núcleo, Família, Vizinhança,
    sinônimos e forma por extenso; até `NEAR_MAX = 20`) vão ao pedido. O card passa cada uma pelo teste do termo
    próximo.
- **Parafatos — achado:** o mesmo fenômeno com dois nomes (consciência cósmica / projeção com o paracérebro isolado).
  **Solução:** regra «um fenômeno por item» em `ANALOGIAS_BLOCKS["analogias_parafatos"]`.
- **Ainda sem medida:** a repetição entre blocos e o dossiê por títulos diferentes (Atributos × Características) não
  é pega por `cards.repeated` (que compara títulos). Ficou a cargo da revisão, via `trechosEmComum`.

### 3.6 Hermenêutica (correção do usuário — importante para todas as abas)
- **Meu erro na auditoria:** chamei de contradição a distinção «o paracérebro não é sinônimo de holomemória», porque
  o T39 diz «na holomemória, ou seja, no paracérebro».
- **Correção do usuário:** a holomemória está **contida** no paracérebro. É estilo comum dos textos da
  Conscienciologia associar essência e atributos como analogia ou metáfora, não como sinônimo estrito.
- **Solução:** a regra entrou nas regras gerais de todos os cards (`canon_system`), no dossiê (regra 6) e na revisão.
  Está guardada também na memória do Claude.
- **Para as outras abas:** a Sinonimologia (Terminologia) é a que mais sofre com isso: «A é B» entre essência e
  atributo **não** faz de B um sinônimo de A.

### 3.7 Porteira
- **Especialidade como flexão:** o Thesaurus dá «paracerebrologia» (42 documentos) como variante. Ela somava por OU
  com o termo. **Solução:** `run_common.specialty_form` — a forma terminada em -logia, -lógico, -logista ou -logo do
  mesmo radical vai à Família (não ao núcleo), e a Família ganha as vagas que ela ocupa.
- **Ruído do campo ampliado:** «consciência» (2487 documentos contra 186 do termo) levaria a busca a ~2.777 parágrafos.
  **Solução (`FieldOrbit.tsx`, `isNoisy`):** quando uma forma marcada aparece em pelo menos 5 vezes mais parágrafos
  que o termo (e em no mínimo 300), a porteira mostra o aviso, a sugestão e os botões «Tirar «forma»» e «Ficar no
  Campo semântico».
- **Chamadas em dobro:** o modo de desenvolvimento do React (StrictMode) monta a tela duas vezes. **Solução:**
  `api.termField` compartilha o pedido idêntico em andamento.
- **Acentos:** as formas do Thesaurus vêm sem acento. **Solução:** `rare._accented` (com `family.display` e a flexão
  do próprio termo) envia `formDisplay`; `main._spelled` passou a somar as grafias em vez de substituí-las.

### 3.8 Configuração e dados
- **Busca semântica:** com `searchType: "lexical"` ela era pulada. **Decisão do usuário:** híbrida por padrão
  (`config.DEFAULTS`, `settings.ts`; migração única `dr.migr.hybrid`).
- **O mesmo nome de obra em duas grafias:** a busca léxica dava «Dicionário de Argumentos da Conscienciologia»; o
  glossário, «Dicionario de Argumentos da Conscienciologia — Waldo Vieira». Para o sistema eram duas obras (as
  contagens por obra se dividiam e o card podia citar qualquer dos nomes). **Solução:** o glossário usa
  `_pretty_label(título)`, o mesmo nome da busca; o autor vai a `meta` do trecho (`glossary.cited_context`,
  `run_common.glossary_primary`).

---

## 4. O que funcionou e deve ser mantido
- Chave por aba: só os cards da aba em foco chamam a IA; os outros saem «skipped» com o motivo.
- Independência dos cards: cada um lê a sua base; nenhum lê o resultado de outro.
- O plano do Orquestrador para um conceito simples vem da tabela, sem chamada à IA.
- A nota da IA na base canônica filtra bem: só 4 trechos traziam «paracerebrologia» sem «paracérebro».
- Os Parafatos e os Atributos passaram no teste de tipo (fenômeno, traço); o problema era de repetição, não de tipo.

## 5. Em aberto (medir na próxima pesquisa real)

> Os quatro primeiros itens foram medidos em 10/11/2026 (seção 7): a revisão passou a pedir refações úteis, o dossiê
> define direto, a Desambiguação recebeu as candidatas mas as usou mal, e o teto 40 não pesou no tempo dos blocos
> (8–10 s cada).

- Se a revisão com evidência passou a pedir refações úteis (e quantas), e o custo dela.
- Se o dossiê define direto, sem narrar as fontes, e se a base de 120 manteve a cobertura.
- Se a Desambiguação usa as formas candidatas sem inventar contrastes.
- Se o teto 40 aumenta o tempo dos blocos de forma aceitável.
- Pequenos detalhes vistos e não tratados: no contexto do glossário, «registro 1678» para o item nº 1677 (T1); nos
  Atributos, o texto começa com maiúscula depois do rótulo («Decorre: A expansão…»).
- Portão de saída da aba (combinado): suíte completa + uma pesquisa com todas as abas ligadas.
- **Pedido do usuário (10/11/2026, 1.4.230): melhorar, otimizar e tornar excelente o «Sentido»** (`sense_text`).
  - O que é: o verbete ou, sem ele, até 3 parágrafos que definem o termo, mais o glossário (seção 7.20).
  - Por quê: ele vai em quase todos os pedidos de um conceito e influi na qualidade de muitos cards.
  - Pontos de partida da futura auditoria:
    - quais parágrafos entram (`TAKE = 3`, `DEF_MIN`, `LEVEL_MIN`) e o corte de 450 caracteres;
    - o peso do verbete e o do glossário;
    - as formulações por traço;
    - o sentido na pesquisa de par (hoje os Termos Associados seguem sem ele).

## 6. Lista de verificação para as próximas abas
1. Isolar a aba e rodar pela interface, desde a porteira (seção 1).
2. As etapas fora de foco saíram «skipped», sem chamada à IA? (`result.llm.byStep`)
3. Cada card cumpre o tipo de item do seu objetivo? Abrir os [T#] e conferir a fidelidade.
4. Há repetição entre cards da aba e o dossiê (mesmo trecho, mesma ideia)?
5. Algum bloco bateu no teto da triagem com muitos aprovados acima dele?
6. O card narra as fontes em vez de dizer o conteúdo?
7. A leitura respeita a hermenêutica essência × atributo (3.6)?
8. A revisão do Orquestrador viu o que você viu? Se não, o que lhe faltou receber?
9. Os nomes das obras, os acentos e as contagens estão coerentes na tela?
10. Ao fim: atualizar a versão, rodar a suíte e anotar os achados num documento como este.

## 7. Medição da 1.4.219 (pesquisa real de «Paracérebro», 10/11/2026, `20261110-112059-f708de`)

Mesmo caminho da auditoria: porteira › Campo semântico (agora com 9 formas na Família, as 3 da especialidade
incluídas, e 3 flexões no núcleo), aba em foco na Compreensão, busca **híbrida** (o novo padrão). Nenhuma chamada
veio do cache, então tempos e custos são reais.

| | 1.4.218 | 1.4.219 |
|---|---|---|
| Tempo total | 54 s (blocos do cache) | 142 s |
| Custo | ~US$ 0,008 (blocos do cache) | ~US$ 0,044 |
| Candidatos / canônica | 256 / 212 | 447 / 214 (a semântica somou 192 candidatos; 2 entraram) |
| Obras na canônica | o DAC com dois nomes (80 + 1) | um nome só (81) |
| Triagem (aprovados / lidos) | 41/15 · 32/15 · 27/15 | 41/40 · 32/32 · 27/27 |
| Revisão | 4 s, 800 caracteres por card, tudo aprovado | 22 s, 27 mil caracteres com os trechos; **mandou refazer o dossiê** |
| Dossiê | 1 chamada, 47 s | 2 chamadas (a original e a refeita), 46 s cada |

**O que melhorou (confirmado):**
- **Revisão com evidência funciona.** Achou um item infiel ao trecho (o efeito que o T135 liga à expansão do
  paracérebro, atribuído à redação) e uma repetição (o neossoma no T8), e o dossiê foi refeito com essa instrução.
  É a primeira vez que a revisão pegou um erro de conteúdo.
- **Definição nuclear direta**, sem narrar as fontes: «O *paracérebro* é o cérebro extrafísico do psicossoma…».
- **Hermenêutica respeitada:** Relações traz «Holomemória — **inclui**: as informações da holomemória estão
  registradas no paracérebro, que a abriga sem ser sinônimo dela».
- **Atributos × Características separados:** autocognição e cosmovisão ficaram só nos Atributos.
- **Parafatos:** a consciência cósmica virou um item só (T27 + T13); entrou a telepatia interparacerebral.
- **«derivado conceitual»** usado no sentido certo (o texto escrito como produto do paracérebro, T48).

**O que piorou ou não resolveu (a tratar):**
1. **Tempo e custo.** A revisão com evidência mais o dossiê refeito somam ~68 s ao caminho crítico (o dossiê
   continua sendo a etapa mais longa, e a refação o repete inteiro). Opções: refazer só a seção apontada
   (`_dossie_split` já corta por seção) ou rodar a revisão com esforço menor.
2. **Busca híbrida de baixo rendimento em termo frequente.** A semântica levou 36 s (em paralelo) e ~US$ 0,017 de
   notas para 194 candidatos, dos quais entraram 2. Vale para termos raros; num termo com 186 documentos quase não
   acrescenta. Opção: ligar a semântica só quando a léxica traz pouco, ou cortar o lote de candidatos.
3. **Desambiguação perdeu o contraste com «cérebro».** As formas candidatas chegaram (sem acento), mas o card usou só
   «cérebro extrafísico» e escreveu uma frase de bastidor («A base não fornece uma acepção convencional distinta»). A
   revisão aprovou. Possíveis ajustes: enviar as candidatas com acento; dizer que, num neologismo sem sentido comum, o
   contraste é com a palavra-base («cérebro»); proibir comentários sobre a base no texto do card.
4. **Distinções ainda repetem Relações** (Holomemória, Psicossoma, Cérebro aparecem nas duas). A regra nova não bastou.
   Opção: conferência automática (o mesmo termo em Relações e Distinções) ou unir as duas listas no esquema.
5. **Características encolheram** de 8 para 3 itens (efeito provável da base de 120 e das regras de exclusão). Conferir
   em mais termos antes de mexer.
6. **Contextos de uso:** o nome da obra saiu solto depois do ponto («…paracerebral. *Dicionário de Argumentos…*.
   [T24]»), porque o prompt pede «citando a obra em itálico». Decidir: tirar a exigência (a obra vem do [T#]) ou pô-la
   no renderizador.
7. **Atributos ainda frouxos:** «Lucidez — a ortopensenidade amplia a lucidez do paracérebro» inverte o sentido (é um
   efeito sobre o paracérebro, não um traço que ele manifesta), e «Empatia» é fraca. A revisão aprovou: o teste do
   traço ainda não está no olhar dela.

### 7.1 O que a 1.4.220 fez com cada ponto (ainda sem medição real)

| Ponto | Decisão | Onde |
|---|---|---|
| 1. Tempo da refação | A revisão diz **quais seções** do dossiê refazer (`secoes` no esquema); só elas são redigidas de novo, em paralelo, com a definição atual como eixo. Sem seção apontada, refaz tudo como antes. | `review.SCHEMA`, `run_review`; `steps._dossie_redo_parts`, `dossie_sections`; `run_concept.redo_dossie` (`by_section`) |
| 2. Híbrida em termo frequente | **Mantida**, por decisão do usuário (a aba Busca semântica precisa dos trechos dela). O custo extra é o das notas dos candidatos semânticos, que alimentam essa aba. Fica registrado como custo conhecido; rever só se o usuário quiser a semântica condicional. | — |
| 3. Desambiguação | As candidatas vão com acento; num neologismo sem sentido comum, o contraste é com a palavra-base («cérebro»); o card não comenta a base. A regra «o texto fala do conceito, não da base nem das fontes» entrou também nas regras gerais de todos os cards. | `run_concept.near_forms`; `MODULES["desambiguacao"]`; `canon_system` (regras gerais) |
| 4. Distinções × Relações | Conferência no código: o termo que já está em Relações sai de Distinções. | `prompts.dossie_markdown` |
| 5. Características encolheram | **Causa confirmada:** com a temática geral de 120, o dossiê citou 17 trechos (antes 28) e as Características caíram de 8 para 3. `GERAL_MAX` **voltou a 200**; ficou só a regra que deixa o aforismo curto de nota baixa por último. | `bases.GERAL_MAX` |
| 6. Contextos com a obra solta | O pedido não manda mais citar a obra no texto: a obra fica no [T#]. O mesmo nos «contatos» da Relação. | `DOSSIE_TASK` (contextos); prompt da Relação |
| 7. Atributos frouxos | O card exige a direção («Decorre:» é o que a consciência manifesta por meio do conceito; o que age sobre o conceito e a relação vaga não entram). A revisão ganhou o teste do traço e a regra do texto sem bastidor. | `ANALOGIAS_BLOCKS["analogias_atributos"]`; `review.SYSTEM` |

**Lição para as outras abas:** a regra no pedido nem sempre basta (pontos 4 e 6). Quando a violação pode ser vista
mecanicamente (o mesmo termo em duas listas, o nome da obra no texto), a conferência no código é mais segura que mais
uma frase no prompt. E toda redução de base precisa ser medida em citações e itens antes de ficar (ponto 5).

**Para outras abas, já anotado:** o Foco (`respostas`) ainda pede «citando a obra em itálico»; tratar quando chegar a
vez dele.

### 7.2 Medição da 1.4.220 (`20261110-114631-60fe5c`) e correções da 1.4.221

| | 1.4.218 | 1.4.219 | 1.4.220 |
|---|---|---|---|
| Tempo total | 54 s (cache) | 142 s | **125 s** |
| Custo | ~US$ 0,008 (cache) | ~US$ 0,044 | ~US$ 0,043 |
| Trechos citados no dossiê | 28 | 17 | **28** |
| Itens: Características / Contextos / Relações / Distinções | 8 / 5 / 7 / 4 | 3 / 4 / 8 / 3 | 9 / 4 / 12 / **0** |
| Revisão | tudo aprovado | refez o dossiê inteiro | refez **3 seções** do dossiê e os Parafatos |

**Confirmado:**
- **Refação por seção funciona:** a revisão apontou Características, Contextos e Relações; as três foram refeitas em
  paralelo (~30 s na etapa, contra ~46 s do dossiê inteiro).
- **A base de 200 recuperou a cobertura:** 28 trechos citados e 9 Características.
- **A revisão pegou o que o card deixou passar:** a consciência cósmica repetida nos Parafatos (refeitos num item só)
  e um contexto sem vínculo com o paracérebro (T30).
- **Desambiguação:** contrasta com o cérebro somático, sem frase de bastidor.
- **Atributos:** «Lucidez» e «Empatia», que tinham a direção errada ou eram fracos, saíram.
- **Contextos:** sem o nome da obra no texto.

**Problemas novos e as correções da 1.4.221:**
1. **As Distinções ficaram vazias, com o título solto.** As Relações refeitas cobriram mentalsoma, cérebro, holomemória
   e psicossoma, e a deduplicação apagou todas as Distinções. **Correção:** a distinção do termo que já está nas
   Relações é **unida ao item da relação** («… [T39] Distinção: não é outro nome…»), em vez de sair; a seção que fica
   sem itens sai inteira (`steps.merge_distinctions`, `tidy_lists`; nos três caminhos: chamada única, em blocos e
   refação por seção).
2. **O termo em negrito no começo do texto** nas seções refeitas à parte («**paracérebro** constitui…»).
   **Correção:** `dossie_markdown` tira o negrito inicial do texto do item.
3. **A revisão pediu um tipo fora da lista** («classifique o autopensene como produto, não como derivado
   conceitual»). A refação manteve «derivado conceitual», que está certo pela definição. **Correção:** o objetivo do
   dossiê que a revisão lê traz a lista fechada dos tipos e a definição de «derivado conceitual».
4. **A refação levou «Autocognição e cosmovisão» às Relações** (T33), repetindo os Atributos. **Correção:** o
   pedido das Relações e o objetivo da revisão dizem que o traço da consciência que o conceito amplia é do card
   Atributos.

**Ainda a observar:**
- Um item das Características saiu sem [T#] («Núcleo do holopensene pessoal»); conferir se `_checked` o sinaliza.
- **A busca híbrida está no caminho crítico:** a base canônica espera a semântica (~29 s) antes do dossiê
  (`run_concept.dossie_and_modules`, `sem_future.result()`). Por isso a etapa do dossiê leva ~61 s. Opção a decidir:
  montar a base sem esperar a semântica num termo frequente, ou aceitar o custo.
- Os Parafatos refeitos trouxeram «atuação par cerebral» (grafia partida); ver se vem do trecho ou do modelo.

**Lição para as outras abas:** uma conferência no código que **apaga** pode esvaziar uma seção inteira quando outra
seção cresce. Prefira **unir** ao item que já trata do termo, e meça de novo depois de cada refação.

### 7.3 Medição da 1.4.221 (`20261110-115728-0f0f0e`)

| | 1.4.219 | 1.4.220 | 1.4.221 |
|---|---|---|---|
| Tempo total | 142 s | 125 s | 145 s |
| Custo | ~US$ 0,044 | ~US$ 0,043 | ~US$ 0,051 |
| Trechos citados no dossiê | 17 | 28 | **36** |
| Características / Contextos / Relações / Distinções | 3 / 4 / 8 / 3 | 9 / 4 / 12 / 0 | 8 / 6 / 11 / **4** |
| Revisão | refez o dossiê | refez 3 seções + Parafatos | refez as **5** seções + Parafatos + Atributos |

Os primeiros rascunhos dos Parafatos e dos Atributos vieram do cache da 1.4.220 (mesmo pedido). Por isso a revisão
repetiu as mesmas correções nesses dois cards.

**Confirmado:**
- **As Distinções voltaram (4 itens).** As já tratadas nas Relações foram unidas ao item da relação («Holomemória —
  inclui — … Distinção: não é o paracérebro em si, mas o registro mnêmico que ele abriga»).
- **Sem o negrito inicial** nos itens das seções refeitas.
- **Os tipos de relação** seguem a lista; «derivado conceitual» para pensenes e texto escrito.
- **A autocognição e a cosmovisão não voltaram às Relações.**
- **Maior cobertura até aqui:** 36 trechos citados.

**Problemas vistos (a tratar):**
1. **A revisão apontou as 5 seções do dossiê**, o que equivale a refazê-lo inteiro, só que em 5 chamadas. Cada uma
   reenvia a base toda (~60 mil caracteres), então ficou mais cara (US$ 0,025 só no dossiê) e quase tão lenta (~42 s)
   quanto uma chamada única. **Proposta:** com 4 ou mais seções apontadas, refazer numa chamada só.
2. **Repetição entre seções do dossiê** (o T8 em quatro lugares: Definição, Características, Contextos, Relações). Na
   refação em paralelo, cada seção só vê a definição, não o que as outras dizem. **Proposta:** cada seção refeita
   recebe o texto das seções que ficam como estão, com a instrução de não repeti-las.
3. **A Definição nuclear inchou.** A instrução da revisão («acrescente [T8, T39] ao acúmulo e à holomemória») levou o
   que já estava nas Características para a definição. **Proposta:** a revisão não pede para pôr na definição o que as
   listas já dizem; a definição é um parágrafo denso.
4. **Parafatos:** «Projeção com o paracérebro isolado» e «Cosmoconsciência» são o mesmo fenômeno que os trechos
   chamam de consciência cósmica (T27, T13, T23). A refação separou de outro jeito, e a revisão não viu.
   **Proposta:** dizer no pedido que nomes diferentes do mesmo parafenômeno (consciência cósmica, cosmoconsciência)
   são um item só.
5. **Atributos:** o item unido «Autodiscernimento» ficou confuso (junta T70 e T15 numa frase só).
6. **Tempo:** a etapa do dossiê continua esperando a semântica (~29 s), e a revisão com refações soma ~88 s.

**Lição para as outras abas:** a refação em paralelo por seção economiza tempo só quando poucas seções são
refeitas; com muitas, ela custa mais que a chamada única e perde a visão do conjunto (repetição entre seções). E o
cache dos primeiros rascunhos faz a revisão repetir a mesma correção a cada pesquisa: quando a revisão refaz um card
sempre do mesmo jeito, vale levar a correção ao pedido do card.

### 7.4 O que a 1.4.222 fez com as propostas da 7.3 (ainda sem medição real)

**Observação do usuário (importante para todas as abas):** conceitos e fenômenos próximos **não** devem ser
considerados a priori a mesma coisa. Na Conscienciologia há muitas nuances e particularidades entre noções vizinhas, e
elas devem ser preservadas para o aprofundamento. O lugar de explorá-las a fundo é a **Desambiguação**, destacando as
nuances e os vieses de leitura. Por isso, a proposta 4 da seção 7.3 («nomes diferentes do mesmo parafenômeno viram um
item só») foi **invertida**, e a revisão deixou de unir conceitos próximos (a união de «autodiscernimento» e
«discernimento» nos Atributos, na 1.4.221, foi um erro da revisão).

| Proposta da 7.3 | O que foi feito | Onde |
|---|---|---|
| 1. Muitas seções refeitas custam mais | Com 4 ou mais seções apontadas, o dossiê é refeito numa chamada só. | `run_concept.SECTIONS_WHOLE`, `redo_dossie` |
| 2. Repetição entre seções | Cada seção refeita recebe as seções que ficam como estão («JÁ DITO NAS OUTRAS SEÇÕES»), para não repeti-las. | `steps._dossie_part` (`said`), `_dossie_redo_parts` |
| 3. Definição inchada | A revisão não pede para pôr na definição o que as listas dizem; o pedido da definição diz que ela não antecipa as listas. | `review.SYSTEM`; `DOSSIE_TASK` |
| 4. Parafatos «em dobro» | **Invertida** pela observação do usuário: dois nomes viram um item só apenas quando o **próprio trecho** os iguala («em geral chamada de…»); fenômenos próximos ficam em itens separados, e a explicação diz o que distingue cada um do vizinho. | `ANALOGIAS_BLOCKS["analogias_parafatos"]` |
| 5. Item unido confuso | A revisão não pede mais para unir conceitos próximos; se um item não diz a nuance, ela pede que a diga. | `review.SYSTEM` (REPETIÇÃO) |
| 6. Tempo (semântica no caminho crítico) | Sem mudança: decisão pendente do usuário. | — |

**A Desambiguação foi redesenhada para as nuances:**
- O card trata o termo frente às **palavras, aos conceitos e aos fenômenos próximos**: o veículo que o contém, a
  faculdade que ele exerce, o fenômeno que ele produz, a condição em que ele aparece.
- Para cada próximo: a **nuance** (grau, veículo, condição, dimensão, causa, efeito), com o trecho, e o **viés de
  leitura** (o engano de tomá-lo pelo termo e o que se perde). O viés aparece no card como « *Viés:* …» (novo campo
  `vies` no esquema).
- «Não iguale a priori o que é próximo»: só quando o trecho iguala os dois nomes, e mesmo então com o matiz de cada um.
- Até 7 termos por acepção (antes 4).
- **Divisão com o dossiê:** «Distinções importantes» diz em uma frase o que o conceito não é; a Desambiguação
  aprofunda a nuance e o viés. Pode haver sobreposição de termos entre os dois; medir na próxima pesquisa.

**Lição para as outras abas:** na Conscienciologia, a proximidade entre conceitos é matéria de estudo, não ruído.
Conferências e revisões que «unem repetidos» precisam distinguir a repetição real (o mesmo trecho dizendo o mesmo)
da vizinhança conceitual (nomes próximos com nuances). Isso vale sobretudo para a Sinonimologia (Terminologia), a
Neologia e os Termos Associados.

### 7.5 A 1.4.223: as Distinções importantes unidas à Desambiguação (ainda sem medição real)

**A análise, feita na pesquisa da 1.4.221 (`20261110-115728-0f0f0e`):** o que o paracérebro *não é* aparecia em
**quatro lugares**: a Definição nuclear («distingue-se do cérebro somático…»), as Relações (o anexo «Distinção: …» em
Holomemória e Consciex Livre), as Distinções importantes (cérebro humano, psicossoma, mentalsoma, hemisférios) e a
Desambiguação, cujo contraste final repetia «não é o cérebro somático». O par cérebro × paracérebro foi dito três vezes.
Já a Desambiguação ficou pobre: o único «próximo» foi «cérebro extrafísico», um sinônimo descritivo, porque os
vizinhos de verdade estavam nas Distinções. Com o redesenho da 1.4.222, que manda a Desambiguação procurar o veículo,
a faculdade, o fenômeno e a condição, os dois cards passariam a tratar **os mesmos termos**, em duas profundidades e
em duas chamadas independentes, que não se leem.

**Decisão do usuário:** unir. A Desambiguação é o único lugar da Compreensão que diz o que o conceito não é.

| O quê | Como ficou | Onde |
|---|---|---|
| Dossiê | Sem a seção «Distinções importantes». São 4 seções, e o JSON não tem mais `distincoes`. As pesquisas antigas continuam com a seção no texto, e a tela e o Caderno ainda a mostram. | `prompts.DOSSIE_TASK`, `DOSSIE_FIELDS`, `DOSSIE_FIELD_SCHEMAS` |
| Definição nuclear | Não diz o que o conceito não é («distingue-se de…»). | `DOSSIE_TASK` |
| Relações | Dizem como os dois conceitos se ligam, não o que o conceito não é. A junção `merge_distinctions` (1.4.221) saiu. | `DOSSIE_TASK`; `steps.py` |
| Desambiguação | Cada acepção tem três blocos: **Sentido** (o contraste com o sentido comum ou com a palavra-base), **Termos próximos** e **Contraste essencial**. Cada termo próximo traz o que o termo não é, em uma frase (novo campo `nao_e`), depois « *Nuance:* …» e « *Viés:* …». Cada vizinho aparece uma vez só; o que se opõe ao conceito fica com os Antagônicos. | `MODULES["desambiguacao"]`, `JSON_CARDS["desambiguacao"]`, `_near_line` |
| Triagem da Desambiguação | Uma 3ª pergunta: o trecho aproxima o termo de um conceito ou fenômeno vizinho e diz o que os separa? | `blocks.BLOCKS["desambiguacao"]` |
| Revisão | O dossiê não tem distinções; a revisão as confere na Desambiguação. | `review.SYSTEM`, `GOALS["dossie"]` |
| Refação inteira | Com 3 ou mais seções apontadas, de 4. | `run_concept.SECTIONS_WHOLE` |

**O que medir na próxima pesquisa:**
- se a Desambiguação traz os vizinhos (psicossoma, mentalsoma, holomemória, Consciex Livre, hemisférios) com o «não
  é», a nuance e o viés, cada um com [T#];
- se a definição deixou de dizer o que o conceito não é;
- quanto custam a 3ª pergunta da triagem e o card maior, contra uma chamada a menos só na via em blocos (na chamada
  única, o dossiê só fica mais curto).

**Lição para as outras abas:** quando dois cards de uma aba respondem à mesma pergunta em profundidades diferentes,
a sobreposição não se resolve com regra de divisão nem com deduplicação no código, porque os cards são independentes
e não se leem. Resolve-se dando à pergunta um lugar só, com blocos dentro do card. Candidatos a conferir: a Sinonimologia
e a Antonimologia (Neologia) frente à Desambiguação e aos Antagônicos.

### 7.6 A 1.4.224: o critério do dossiê e a aba Dossiê

**O que é o dossiê, e por que é uma etapa à parte:** é a visão ampla do conceito, redigida numa chamada só a
partir da temática geral (até 200 trechos da canônica), em várias seções. Ele tem coisas que nenhum card tem:
- a segunda via em blocos;
- a refação por seção na revisão;
- a regra de não escrever sem evidência;
- a definição composta;
- a Definição nuclear como eixo da pesquisa;
- etapa e tempo próprios no painel.

Ele corre ao mesmo tempo que os cards especializados; no fim, o item repetido sai do dossiê e fica no card
(`dedupe_dossie`).

**O critério, agora escrito no pedido e na revisão:** o dossiê responde *o que o conceito é e como se liga*. O
aprofundamento *de um tipo* de item é dos cards especializados: os traços da consciência (Atributos), os parafatos
(Parafatos), o que o conceito não é e as nuances (Desambiguação), o que se lhe opõe (Antagônicos). Na revisão, o item do
dossiê que aprofunda o que é de um card é defeito de ESCOPO do dossiê, na seção em que está. Isso fica em
`DOSSIE_TASK`, regra 7 do método, e em `review.SYSTEM`, o item ESCOPO.

**A aba Dossiê (pedido do usuário):** logo após a Visão geral, com as seções do dossiê no formato de cards de sempre
(`DossieView`), a Definição nuclear primeiro. As decisões do usuário:
- **mover, não duplicar.** A Compreensão fica só com os cards especializados (Atributos, Parafatos, Desambiguação). A
  Interrelações fica com os Campos e as Especialidades. As Relações conceituais e a Definição nuclear estão no Dossiê.
- **sempre produzido.** O dossiê é uma das abas sempre ativas (`cards.ABAS_SEMPRE`), qualquer que seja a «Aba em
  foco». O registro do card passou para a aba `dossie`.

O Caderno ganhou o bloco «Dossiê» entre a Visão geral e a Compreensão, e a Definologia do Caderno não traz mais a
Definição nuclear. Na consulta só da relação («A e B»), a relação continua na Compreensão, e a aba Dossiê não aparece.
As pesquisas antigas abrem no formato novo: a aba Dossiê mostra as 5 seções, inclusive as Distinções. Conferido na
tela com a pesquisa `20261110-115728-0f0f0e`: as abas, as contagens, o painel de citações e o Caderno.

**Lição para as outras abas:** com o Dossiê numa aba própria, cada aba da IA passa a ser o lugar de um tipo de
aprofundamento. Ao ajustar a próxima aba, conferir primeiro se alguma seção do dossiê responde à mesma pergunta que um
card dela.

### 7.7 Medição da 1.4.224 (`20261110-165420-e34a23`, commit `6d59f76`)

Mesmos ajustes da pesquisa da 1.4.221: foram copiados dela e enviados direto à API, porque o painel do navegador
estava oculto e a porteira não se redesenhava.

| | 1.4.221 | 1.4.224 |
|---|---|---|
| Tempo total | 145 s | **113 s** |
| Chamadas à IA | 13 | **8** |
| Custo | US$ 0,051 | **US$ 0,045** |
| Revisão | refez o dossiê (5 seções), Atributos e Parafatos | aprovou os 3 cards; refez 2 seções do dossiê |
| Citações do dossiê | 36 | **20** |
| Citações distintas da aba (dossiê + cards) | 49 | **30** |
| Termos próximos na Desambiguação | 1 (sinônimo descritivo) | **4** (cérebro, psicossoma, mentalsoma, Consciex Livre) |

**O que melhorou:**
- **A Desambiguação virou o card que pedimos.** O bloco Sentido traz o contraste com a palavra-base. Cada um dos 4
  vizinhos tem «não é», *Nuance* e *Viés*. Psicossoma aparece como «o veículo que o contém» e Consciex Livre como
  «uma condição, não o termo». A revisão a aprovou sem impor sinonímia.
- **A definição ficou enxuta:** sem «distingue-se de…» e sem antecipar as listas.
- **A revisão parou de unir vizinhos.** Atributos e Parafatos foram aprovados («distinguem os fenômenos próximos»), e
  cinco chamadas foram poupadas.
- **Sem repetição entre o dossiê e a Desambiguação:** cérebro, psicossoma e Consciex Livre ficaram com o «não é» só
  na Desambiguação.

**O que piorou (atenção):**
- **O dossiê ficou estreito:** 20 citações, contra 36. A primeira redação já veio com 22. As Relações tinham 9 itens
  antes da revisão e ficaram com 5. A revisão pediu para tirar duas (Neossoma e as duplicadas das Características), e
  a refação tirou também Pensata, Consciência e Consciex Livre. Saíram do dossiê, sem ir a lugar nenhum: Neoverpons
  [T68], Interparacerebrologia [T24], Texto escrito [T48], Pesquisa grupal [T58, T76] e Tertúlias [T114].
- **Prováveis causas:**
  1. a regra 7 do dossiê («esses itens não entram») e a do «não é» deixaram o modelo mais conservador também no que
     é dele;
  2. a refação por seção, ao ler o «JÁ DITO», tira mais do que a instrução da revisão pede.
- **Pequenos pontos:**
  - na Desambiguação, o item Consciex Livre não tem [T#] na nuance (a citação ficou só no contraste);
  - o bloco Sentido e o item Cérebro dizem quase o mesmo;
  - a nuance do mentalsoma ficou genérica («veículo de manifestação»), sem o autodiscernimento [T7, T78, T92] da 1.4.221.

**Propostas (aguardam o usuário):**
1. **A refação mexe só no que a revisão apontou:** a seção refeita mantém os demais itens dela, e o «JÁ DITO» serve
   para não repetir, não para cortar.
2. **A cobertura no dossiê:** a regra 7 passa a dizer que o dossiê mantém tudo o que é visão ampla (relações,
   contextos, produtos do conceito), e a revisão confere também o que ficou de fora («deixou de fora o que os trechos
   claramente trazem» vale para o dossiê como visão ampla).
3. **Desambiguação:** a nuance sempre com [T#]; e, num neologismo, a palavra-base fica só no bloco Sentido, sem
   repetir-se como termo próximo.

### 7.8 O que a 1.4.225 fez com as propostas da 7.7 (ainda sem medição real)

| Proposta | O que foi feito | Onde |
|---|---|---|
| 1. A refação corta demais | Cada seção refeita recebe a **versão atual dela**, com a regra «mude só o que a instrução pede; os demais itens ficam, com os mesmos [T#]; um item só sai se a instrução mandar». O «JÁ DITO» ganhou a frase «isso não é motivo para cortar item desta seção que diga outra coisa». A refação inteira (3+ seções) recebe o dossiê atual com a mesma regra. | `steps.CURRENT_RULE`, `_dossie_part(current=…)`, `_dossie_redo_parts`; `run_concept.redo_dossie` |
| 2. Dossiê estreito | A regra 7 diz que a visão ampla é **larga**: as relações, os produtos e efeitos, as especialidades, as práticas e os contextos que um trecho sustenta entram, até o teto. Na revisão, o ESCOPO também cobra o dossiê estreito; ao pedir para tirar um repetido, a revisão diz onde ele fica e não corta o que só o dossiê diz. | `DOSSIE_TASK` (regra 7); `review.SYSTEM` (ESCOPO) |
| 3. Desambiguação | A nuance é específica do vizinho e vem **sempre com [T#]**; sem trecho que a diga, o vizinho não entra. A palavra-base dita no Sentido não se repete como termo próximo, salvo com uma nuance a mais. | `MODULES["desambiguacao"]`, `JSON_CARDS["desambiguacao"]` |

**O que medir:** as citações do dossiê (meta: perto das 36 da 1.4.221, sem as que agora são da Desambiguação) e as da
aba (49 na 1.4.221); se a refação mantém os itens não apontados; se a Desambiguação segue com os vizinhos, agora todos
com [T#].

### 7.9 Medição da 1.4.225 (`20261110-180709-1ba000`, commit `0f55ee2`)

| | 1.4.221 | 1.4.224 | 1.4.225 |
|---|---|---|---|
| Tempo total | 145 s | 113 s | 161 s |
| Chamadas à IA | 13 | 8 | 9 |
| Custo | US$ 0,051 | US$ 0,045 | **US$ 0,040** |
| Citações do dossiê | 36 | 20 | **38** |
| Citações distintas da aba | 49 | 30 | **49** |
| Itens do dossiê (Caract. / Contextos / Relações) | 8 / 6 / 11 (+4 Distinções) | 7 / 5 / 5 | **10 / 11 / 12** |
| Vizinhos na Desambiguação | 1 | 4 | **5, todos com [T#]** |

**O que as mudanças resolveram:**
- **A refação deixou de cortar.** A primeira redação teve 39 citações e 12/12/12 itens. Depois da revisão, que apontou 3
  seções e por isso refez o dossiê inteiro, ficaram 38 e 10/11/12. Voltaram Neoverpons, Interparacerebrologia, Pensata,
  Pesquisa grupal e a produção textual.
- **A cobertura da aba voltou às 49 citações da 1.4.221**, agora sem repetição entre o dossiê e a Desambiguação.
- **Desambiguação:** a revisão a refez («falta desenvolver o contraste com o cérebro e outras noções próximas»), e ela
  ficou com cérebro, holomemória (continência, não identidade), mentalsoma (a centralização [T7]: a nuance específica
  que faltava), soma e Consciex Livre. Cada nuance tem [T#].

**O que ainda merece atenção (pequeno):**
- **Tempo:** 161 s. A revisão refez três coisas (o dossiê inteiro, os Parafatos e a Desambiguação), mas custou menos
  que na 1.4.221.
- **Maiúscula no início do texto:** alguns itens das Características começam com maiúscula («Conserva», «Ocupa»).
  O `_lower_start` só corrige artigos, preposições e alguns verbos.
- **Repetição leve:** o Neossoma aparece nos Contextos e nas Relações, e a Consciex Livre na definição, nos Contextos e
  na Desambiguação.
- **Contextos genéricos:** dois são vagos («Vida intrafísica», «Trabalho intelectual: o escritório»).
- **Desambiguação:** o Cérebro ainda aparece como termo próximo além do Sentido, mas com uma nuance a mais
  (matriz × filial), que a regra permite.

**Avaliação:** com a 1.4.225, a aba Compreensão e o Dossiê cumprem o que o piloto buscava:
- cobertura no nível da 1.4.221;
- os vizinhos estudados com nuance e viés;
- a definição enxuta;
- a revisão sem unir vizinhos;
- custo menor.

O próximo passo do método é a **porta de saída da aba**: a suíte inteira e uma pesquisa com todas as abas ligadas.

### 7.10 Porta de saída da Compreensão (1.4.225, `20261110-185331-97fe59`) — aprovada

- **Suíte inteira:** 509 testes do backend passam. No frontend, `npm run check` passa: tipos, lint e 45 testes.
- **Pesquisa com todas as abas:** os mesmos ajustes das medições, sem aba em foco, com a Sistematização, o grafo e
  as vitrines ligados. As 12 etapas terminaram sem erro em 164 s, com 34 chamadas, por US$ 0,11.
  - Dossiê: 42 citações, nas 4 seções. Com todas as abas, ele cedeu 2 itens aos cards irmãos (`dossieDeduped`).
  - Todos os 13 cards saíram, sem erro.
  - Revisão: 10 cards; 4 refeitos (dossiê, Parafatos, Desambiguação, Campos) e 1 apontado (Termos Associados).
  - Sistematização em 9 seções; Neologia com 8 definições e 13 locuções; 12 pensatas; grafo com 27 termos.
  - Verbetes: 0, porque a Enciclopédia não estava entre as obras escolhidas; por isso também não há verbete homônimo.
- **Caderno:** o .docx saiu com os blocos na ordem do app: Visão Geral › **Dossiê** › Compreensão › Interrelações ›
  Terminologia › Neologia › obras › Busca Semântica › Trechos Citados › Pensatas › Thesaurus › Grafo › Canônica ›
  Relatório.

**Achados para as próximas abas (fora do piloto):**
- **Neologia › Termos Associados:** «Mentalsoma — é a denominação mais técnica do paracérebro». É justamente a
  sinonímia a priori que o usuário pediu para evitar (seção 7.4). A revisão o apontou, mas o card
  não tem refação: «apontado» só avisa. É o primeiro candidato da próxima aba.
- **Neologia › Sinonimologia:** só dois itens, «cérebro extrafísico» e «cérebro do psicossoma», ambos do mesmo trecho.
- **Neologia › Antonimologia:** um item só (o subcérebro abdominal). Pode ser o corpus, mas vale conferir a triagem.

**Conclusão:** a aba Compreensão, com o Dossiê, sai do piloto. O método e as lições das seções 3 a 7 valem para as
próximas abas; a Neologia é a candidata natural, pelos achados acima.

### 7.11 Neologia: auditoria (1.4.225, `20261110-185331-97fe59`, obras Léxico de Ortopensatas e DAC)

Esta é a primeira aba depois do piloto. Os 10 cards foram conferidos contra os trechos [T#], sem pesquisa nova. A aba
gastou 34 s e 3 chamadas de IA (Etimologia, glosas, Termos Associados), mais a Sinonimologia e a Antonimologia.

| Card | Achado | Gravidade |
|---|---|---|
| Termos Associados | O item 01 diz «Mentalsoma: é a denominação mais técnica do paracérebro». Em [T7], porém, o «mais tecnicamente» qualifica *onde* a centralização ocorre; o trecho não iguala os dois nomes. A revisão apontou, mas o card não tem refação. As descrições saem sem [T#], embora os trechos (`hits`) existam. O «mais» lista 4 candidatos crus, sem descrição: «cérebro» em minúscula, «Centrais Extrafísicas. \|» com sujeira de pontuação e «vontade». | alta |
| Definologia | Das 8 «definições», 7 são traços de pensata (`trait`): «órgão da razão», «acervo automnemônico», «parapsicoteca pessoal», «a consciência é o paracérebro». Pela hermenêutica (seção 3.6), são atributo, analogia ou continência, não definição. A contagem «8 definições» engana. | média |
| Cronologia das Definições | A 1ª definição do DAC é [T32], uma pensata que fecha um parágrafo sobre outro assunto. A Definologia do DAC ([T2]) fica de fora, porque a escolha é pela ordem da obra e ignora se o trecho define. | média |
| Etimologia | A frase «o corpus não explica explicitamente essa formação» é bastidor, e o próprio pedido manda dizê-la. Ela cita [T2], que não diz isso. «para-» é prefixo do corpus (extrafísico, como em [T1] e [T3]). | média |
| Locuções | «partir do paracérebro» (de «a partir do») é ruído. As locuções que o autor destaca saem por terem 1 parágrafo só (`LOC_MIN = 2`): *paracérebro purificado* [T2], **paracérebro solto** [T113], paracérebro isolado [T27] e paracérebro direto [T13]. «paracérebro da consciex / da conscin / da consciência» são combinações livres, aceitas pelo padrão «gratidão da conscin». | média |
| Derivados | Flexões aparecem como derivados à parte: paracerebrais (plural de paracerebral) e paracerebrologica (feminino). | baixa |
| Sinonimologia | «Cérebro do psicossoma» é pedaço da definição, contra a regra do próprio card; a revisão aprovou. «Cérebro extrafísico» fica, porque o tesauro o registra como sinônimo. | média |
| Antonimologia | Um item só (subcérebro abdominal, [T94]), correto. [T158] contrapõe a vontade (Paracerebrologia) às mãos (Cerebelologia), mas é contraponto de faculdades e não do conceito. Aceitável. | baixa |
| Formas, Cronologia do Termo | Corretas no escopo. «Desde 2014» vale para as 2 obras escolhidas; a Projeciologia ([T3]) é bem anterior. | — |

**Ponto de atenção (hermenêutica):** a regra da Sinonimologia («A EQUIVALÊNCIA QUE O AUTOR DECLARA vale como
sinônimo», 1.4.215) e o `synonyms.declared` aceitam «X ou Y». Em [T27], porém, «o mentalsoma, ou o paracérebro
isolado» é continência, não sinonímia (seção 3.6). Desta vez o modelo acertou e não o incluiu. A regra precisa
distinguir os dois casos antes que erre.

**Propostas:** seção 9, linha «auditoria da Neologia». Implementadas na 1.4.226 (seção 7.12).

### 7.12 A 1.4.226: as correções da Neologia (ainda sem medição real)

- **P1 · Termos Associados** (`associations.py`, `run_side.py`, `run_concept.py`, `review.py`):
  - o pedido ganhou a regra «Associado não é sinônimo»: «A, ou seja, B», «A é B», «A ou B» e «em A, ou mais
    tecnicamente, em B» são analogia, continência ou o lugar em que algo ocorre;
  - o card ganhou refação (`redo_assoc`), em que a instrução da revisão vai ao pedido (`extra`);
  - a revisão agora lê os trechos de cada item, que a tela mostra no pill (`trechosPorItem` e o texto desses trechos).
    O [T#] não entrou no texto, para não duplicar o pill;
  - o destaque com sujeira de pontuação («Centrais Extrafísicas. |») é limpo na coleta.
- **P2 · Definologia:** as formulações por traço não contam como definições, nem no Painel («1 definição · 7 por
  traço») nem no card. O bloco se chama «Formulações por traço» e, no Caderno, «formulação por traço».
- **P3 · Cronologia das Definições:** numa obra com definição de fato, o traço não abre a obra nem entra na contagem.
  A obra que só tem traços entra com eles, marcada (`trait`).
- **P4 · Etimologia:** saiu a ordem «diga que o corpus não a explica». O pedido traz agora os prefixos e sufixos
  consagrados do corpus (para-, auto-, hetero-, inter-, intra-, mega-/maxi-, mini-, -logia) e proíbe comentar a base.
  O [T#] vale só para o que o trecho diz.
- **P5 · Locuções:**
  - «a partir de» ficou barrado;
  - a locução destacada pelo autor em negrito ou itálico (*paracérebro purificado*, **paracérebro solto**) entra
    mesmo com 1 parágrafo, desde que seja frase nominal curta, sem verbo e sem artigo à frente;
  - «paracérebro isolado» e «paracérebro direto» continuam fora (1 parágrafo, sem destaque);
  - o padrão «termo da conscin» ficou como estava, à espera da decisão do usuário.
- **P6 · Sinonimologia:**
  - o pedido distingue a equivalência declarada («consciência ou inteligência» continua valendo) de «ou seja», «isto
    é» e da forma qualificada («o mentalsoma, ou o paracérebro isolado», um ESTADO do termo);
  - o pedaço da definição (o gênero com a diferença) só entra se o tesauro o registrar ou um trecho o usar no lugar do
    termo;
  - `synonyms.declared` deixou de isentar «ou seja», «isto é» e a forma qualificada.
- **P7 · Derivados:** a flexão de um derivado se junta a ele (`merge_inflections`: paracerebrais → paracerebral), com os
  trechos dos dois. As variantes também saem dos Termos Associados.
- **Testes:** `test_neologia_auditoria.py` (8). São 517 do backend e 45 do frontend passando. A tela não foi conferida,
  porque o painel do navegador estava oculto.

### 7.13 Medição da 1.4.226 (`20261110-204916-ae031f`, commit `48b67f4`, todas as abas, LO + DAC)

**Geral:** 157 s, 35 chamadas, US$ 0,056 (23 em cache), sem erro e sem aviso. A revisão olhou 10 cards e refez 5
(dossiê, Campos, Termos Associados, Antonimologia e Sinonimologia); nenhum ficou só «apontado». O Painel da Neologia
mostra «desde 2014 · 1 definição · 7 por traço · 19 locuções». A etapa levou 67 s, contra 34 s antes: são 3 chamadas,
com 4.174 tokens de saída (glosas de 19 locuções, antes 13), e a etapa não está no caminho crítico.

| Proposta | Resultado |
|---|---|
| P1 Termos Associados | Resolvido. Mentalsoma deixou de ser «denominação»; agora é «o veículo associado à centralização». A refação funcionou: a revisão pediu para tirar o que os trechos não dizem (Paratelepatia, paramicrochip) e o card refeito seguiu. «Centrais Extrafísicas» saiu limpo. |
| P2 Definologia | Resolvido: «1 definição · 7 por traço». |
| P3 Cronologia das Definições | Resolvido: o DAC abre com a Definologia [T2], não com a pensata [T32]. |
| P4 Etimologia | Resolvido o bastidor: «para-: indica o âmbito extrafísico [T2]». Ponto menor: o elemento «cérebro» foi descrito com traços do paracérebro ([T11], [T22]). |
| P5 Locuções | Em parte. Entraram *paracérebro purificado*, **paracérebro solto** e paracérebros conjugados, e «a partir do» saiu. Mas o destaque trouxe frases que não são locução: «paracérebros potencializam paracérebros» (tem verbo), «produtos diretos do paracérebro» e «utilização evoluída do paracérebro». |
| P6 Sinonimologia | Em parte. O 1º texto inventou 3 equivalentes (emocionalizador, segundo cérebro, autotransfigurador), que a revisão tirou na refação. Ficou «Cérebro do psicossoma», o pedaço da definição, apesar da regra nova no pedido. |
| P7 Derivados | Resolvido: paracerebrais entrou em paracerebral (24 trechos). |
| Antonimologia | A refação trocou «Subcérebro abdominal» por «Condições adstritas ao subcérebro abdominal», com o comentário «sem constituírem sinônimo do órgão». O nome ficou mais fiel ao trecho, mas longo, e o comentário é bastidor. |

**Propostas para a 1.4.227** (implementadas, seção 7.14):
- **Q1 · Locuções por destaque:** o destaque só dispensa o mínimo de 2 parágrafos nos formatos de locução que o
  extrator já conhece: termo + modificador («paracérebro solto»), «X de termo», «termo de X» e os -nômios. A frase
  destacada com verbo ou com mais palavras não entra.
- **Q2 · Sinonimologia:** uma conferência no código, além do pedido. O item que é trecho contínuo da definição
  canônica (o gênero com a diferença) sai, salvo se o tesauro o registrar como equivalente.
- **Q3 · Antonimologia e revisão:** a explicação não diz o que o item não é («sem constituir sinônimo»). A revisão não
  pede para alongar o nome do item quando o trecho o sustenta.

### 7.14 A 1.4.227: Q1 a Q3 (ainda sem medição real)

- **Q1 · Locuções** (`neology._loc_shape`): o destaque do autor dispensa o mínimo de 2 parágrafos só nos formatos de
  locução: termo + modificador, «X de termo» e «termo de X». Os -nômios já tinham caminho próprio.
  - Entram: «paracérebros conjugados», «depuração do paracérebro».
  - Saem: «paracérebros potencializam paracérebros», «produtos diretos do paracérebro», «utilização evoluída do
    paracérebro».
- **Q2 · Sinonimologia** (`synonyms.definition_piece`): o código tira o item cujas palavras estão todas nas 14
  primeiras depois de «o termo é o…» ou «Termo:» num parágrafo «Definição.»/«Definologia.» da base. Ficam o
  equivalente registrado no tesauro (`thesaurus_equivalents`) e o que o autor declara. A retirada vale mesmo sem a
  Decisions API. Assim, «cérebro do psicossoma» sai e «cérebro extrafísico» fica.
- **Q3 · Antonimologia e revisão:**
  - o item usa o nome curto do corpus, e a explicação diz a oposição, não o que o item não é;
  - a instrução da revisão não pede «sem ser sinônimo de…» nem troca um nome sustentado por uma paráfrase longa.
- **Testes:** 3 novos em `test_neologia_auditoria.py`. São 520 do backend passando.

### 7.15 Medição da 1.4.227 (`20261110-211458-f4fd14`, commit `795d96c`) e a correção da 1.4.228

**Geral:** 178 s, 34 chamadas, US$ 0,093 (7 em cache), sem erro e sem aviso. A revisão refez 5 cards (Termos
Associados, dossiê, Atributos, Campos e Especialidades), nenhum da Neologia além dos Termos Associados.

| Proposta | Resultado |
|---|---|
| Q1 Locuções | Resolvido. São 16 locuções: entraram *paracérebro purificado*, **paracérebro solto**, paracérebros conjugados e depuração do paracérebro, e as três frases que não eram locução saíram. |
| Q2 Sinonimologia | **Falhou na ligação.** «Cérebro do psicossoma» ficou. A conferência lia só a base temática (`syn["text"]`), e a definição ([T3], Projeciologia) vem no bloco do SENTIDO, antes da base. Sobre o pedido gravado, `definition_piece` acerta. **1.4.228:** a conferência passou a ler a base e o sentido. Há teste; falta medir. |
| Q3 Antonimologia | Resolvido: «Subcérebro abdominal», com o nome curto e sem «sem ser sinônimo»; a revisão aprovou. |
| P1–P7 | Mantidos: Definologia e Cronologia das Definições com [T2], Derivados unidos e Etimologia sem bastidor. |

**O que resta nos Termos Associados** (R1 a R3 implementados na 1.4.228, seção 7.16):
- **R1:** a sinonímia voltou por outro item. «Holossoma… termina no mentalsoma, mais apropriadamente denominado
  paracérebro» lê errado [T29] («acaba no mentalsoma, ou mais apropriadamente, no paracérebro»). O mesmo vale para
  «mentalsoma… o trecho apresenta a centralização neste como centralização naquele». A revisão refez o card, mas não
  apontou esses itens.
- **R2:** narração da fonte («segundo o trecho», «conforme o trecho», «o trecho apresenta»), o mesmo bastidor que o
  dossiê já evita. Proposta: no pedido, a regra «descreva o conceito sem narrar a fonte».
- **R3:** uma conferência no código, como a da Sinonimologia. A descrição que chama o termo de «denominação»,
  «denominado», «outro nome», «nome técnico» ou «mais apropriadamente…» sai, ou volta para a IA uma vez.

### 7.16 A 1.4.228: a Sinonimologia lê o sentido, e os Termos Associados são conferidos (ainda sem medição real)

- **Sinonimologia:** `check_card` lê a base e também o SENTIDO do card, onde vem a definição (seção 7.15).
- **Termos Associados** (`associations.py`):
  - **R2:** a regra «descreva o conceito diretamente, sem narrar a fonte» entrou no pedido.
  - **R1 e R3:** `flawed` confere cada descrição no código. Pega a que iguala o associado ao termo («denominação»,
    «denominado», «outro nome», «nome técnico», «mais apropriadamente», «mais tecnicamente», «também chamado»,
    «sinônimo») e a que narra a fonte («segundo / conforme o trecho», «o trecho apresenta»).
  - Os itens com defeito voltam uma vez à IA, numa chamada só com eles e com a nota «REESCREVA». Se o defeito
    continua, o item sai da lista descrita e fica no «Mostrar mais», sem descrição.
- **Testes:** 2 novos (13 em `test_neologia_auditoria.py`). São 522 do backend e 45 do frontend passando.

### 7.17 Medição da 1.4.228 (`20261110-214743-d92a84`, commit `d68efb7`)

**Geral:** 135 s, 35 chamadas, US$ 0,054 (25 em cache), sem erro e sem aviso. A revisão refez 5 cards (dossiê,
Sinonimologia, Desambiguação, Termos Associados e Atributos).

- **Termos Associados:** resolvido. Nenhuma descrição faz do associado um nome do termo nem narra a fonte. A
  conferência gastou 1 chamada a mais (3 no total, com a refação da revisão).
  - Holossoma: «culmina no mentalsoma, onde se situa o paracérebro». É continência, o que está de acordo com a
    hermenêutica.
  - Mentalsoma: «veículo… associado ao paracérebro».
- **Antonimologia:** continua certa, com «Subcérebro abdominal».
- **Sinonimologia:** «Cérebro do psicossoma» ficou, e **não é falha do código**. Reproduzi a conferência sobre o
  pedido gravado e ela acha o pedaço da definição. Mas o tesauro registra «cerebro do psicossoma» como equivalente de
  paracérebro, e a regra da 1.4.227 manda ficar o que o tesauro registra.
  - Corrijo o diagnóstico da seção 7.15: mesmo lendo o sentido, o item teria ficado pelo mesmo motivo.
  - A mesma lista do tesauro traz «emocionalizador», «segundo cérebro» e «autotransfigurador». O modelo os põe na 1ª
    versão, e a revisão os tira em toda pesquisa (Sinonimologia refeita nas 1.4.226 e 1.4.228).

**Decisão do usuário:** a (b), com ajuste (seção 7.18). A pergunta era: o que vale mais, o registro do tesauro ou o trecho da base?
- (a) Manter como está: o equivalente do tesauro entra.
- (b) O equivalente do tesauro só entra se algum trecho da base o usar. Os três estranhos não seriam propostos e a
  refação ficaria livre. «Cérebro do psicossoma» também sairia, porque a base só o traz dentro da definição.

### 7.18 A 1.4.229: o tesauro aponta, o trecho confirma (ainda sem medição real)

**Por que a (b):**
- A Sinonimologia exige [T#], e o equivalente sem trecho é sempre tirado pela revisão, que gasta uma refação nisso.
- O tesauro mistura vizinhos com sinônimos. «Emocionalizador» é epíteto do psicossoma, e «segundo cérebro» lembra o
  subcérebro, o antagônico. Aceitar o registro sem trecho seria igualar a priori conceitos próximos (seções 3.6 e 7.4).
- «O corpus manda» vale para o que o autor escreveu num trecho, não para o índice.

**O ajuste:** o tesauro continua dando os primeiros candidatos, mas não dá a prova.
- **No pedido** (`prompts.py`, Sinonimologia; `steps.equivalents_line`): o equivalente do tesauro só entra se um
  trecho da base usar o nome; sem trecho, não entra.
- **No código** (`synonyms.in_base`, `check_card`):
  - o registro do tesauro só livra o item da conferência do pedaço da definição quando a forma aparece inteira na
    base;
  - o registrado que nenhum trecho usa sai sem a pergunta à Decisions API.
  - Sobre o pedido gravado da 1.4.228: «Cérebro extrafísico» fica; «Cérebro do psicossoma», «Emocionalizador» e
    «Segundo cérebro» saem.
- **Testes:** 1 novo (14 em `test_neologia_auditoria.py`). São 523 do backend passando.

### 7.19 O contexto de cada card: quem recebe o sentido, quem não recebe (auditoria, 1.4.229)

**Pergunta do usuário:** que cards não recebem o contexto e poderiam ou deveriam receber? Conferido no código e nos
pedidos gravados de `20261110-214743-d92a84`.

**Dois contextos possíveis:**
- **O sentido** (`sense_text`: as definições do corpus, o verbete, o glossário). Fica pronto no começo da pesquisa.
- **O dossiê** (a visão ampla). Fica pronto no meio da pesquisa e é a segunda leitura independente que a revisão usa
  (seção 7.17 e a explicação ao usuário).

| Quem | Recebe hoje | Deveria? |
|---|---|---|
| Blocos da Compreensão e das Interrelações (Atributos, Parafatos, Desambiguação, Campos, Especialidades), Antonimologia, Sinonimologia | o sentido (`canon_system`) e a sua base temática | já está |
| Triagem por bloco, filtros de relevância do Grafo | o sentido (`sense_input`) | já está |
| Foco, Sistematização | o sentido (e o objetivo, no Foco) | já está |
| Etimologia e glosas da Neologia | as definições da Neologia (com as formulações por traço) | já está |
| Terminologia (5 cards) | só a palavra, e a ponte no neologismo | **não**, de propósito: é a língua comum, e o sentido técnico a contaminaria |
| Revisão do Orquestrador | os cards, o dossiê entre eles (com a Definição nuclear) e os trechos citados | já está |
| **Termos Associados** | **só os candidatos, cada um com um trecho curto** | **sim** (proposta 1.4.230) |
| **Termos Associados, filtro de ruído** (`relevant_terms`) | sem o sentido, embora aceite o parâmetro | **sim**, e é de graça |
| **Grafo, descrições dos vizinhos** (`_describe`) | **só o termo e os vizinhos com trecho**, o mesmo formato dos Termos Associados | **sim** |
| **Grafo, temas** (`_themes`) | só o termo e os termos | **sim**, menos urgente |
| Vitrines (Verbetes, Pensatas) | sem IA: escolhidas na canônica, pelo objetivo | — |

**Evidência do Grafo** (descrições gravadas):
- «holossoma… culmina no mentalsoma ou, mais precisamente, no paracérebro»: é a mesma leitura errada de [T29] que
  os Termos Associados tinham;
- «Consciex Livre… tecnicamente no mentalsoma»;
- bastidor e narração: «o trecho não explicita relação técnica» (Neuroléxico) e «segundo o corpus»;
- «psicossoma… seu correspondente cerebral extrafísico»: inverte a relação, porque o paracérebro é o cérebro do
  psicossoma.

**O dossiê como contexto:** nenhum card deveria recebê-lo.
- A revisão vale pelo contraste entre leituras independentes.
- Os fatos da Neologia não se interpretam.
- Esperar o dossiê atrasaria quem hoje roda em paralelo.
- O sentido dá o que falta (a definição) sem esses custos.

**Propostas para a 1.4.230** (implementadas, seção 7.20):
- **S1 · Termos Associados:** o pedido recebe o sentido, e o filtro de ruído também.
- **S2 · Grafo, descrições:** o pedido recebe o sentido, com a mesma regra «associado não é sinônimo, sem narrar a
  fonte», e passa pela mesma conferência `associations.flawed`. Aqui a conferência só tira a descrição; o nó fica,
  para não gastar uma chamada a mais.
- **S3 · Grafo, temas:** o pedido recebe o sentido.

### 7.20 A 1.4.230: o sentido nos Termos Associados e no Grafo (ainda sem medição real)

- **O que é o «sentido»** (explicação dada ao usuário): é a ficha de identificação do conceito, não uma mini canônica
  nem um resumo do dossiê.
  - Contém o verbete homônimo ou, sem ele, até 3 parágrafos que definem o termo (450 caracteres cada) mais o glossário.
  - É o mesmo texto para todos os pedidos de um conceito, fica pronto no começo e entra antes da base de cada card.
  - Os trechos dele também estão na canônica, fixos.
- **S1 · Termos Associados** (`associations.sense_block`, `run_side.run_associated`):
  - o pedido recebe o sentido, até 1.500 caracteres, antes dos candidatos, também na nova chamada da conferência;
  - o filtro de ruído (`relevant_terms`) também recebe o sentido;
  - num conceito de vários (pesquisa de par), segue sem o sentido, como antes.
- **S2 · Grafo, descrições** (`graph._describe`):
  - o pedido recebe o sentido e a regra «o vizinho é OUTRO conceito, não outro nome; sem narrar a fonte»;
  - a descrição que `flawed` acusa fica vazia e o nó continua, sem chamada a mais;
  - na expansão de um nó, o sentido não vai, porque a origem é outro termo.
- **S3 · Grafo, temas** (`graph._assign_themes`): o pedido recebe o sentido, também nos temas da relação.
- **Achado no teste:** o Grafo tinha escrito «mais precisamente», que a conferência não pegava; `flawed` passou a pegar
  também «mais precisamente» e «mais propriamente».
- **Testes:** 2 novos (16 em `test_neologia_auditoria.py`). São 525 do backend passando.

### 7.21 Porteira: a família pelo radical (avaliação, sem código; caso «decantação», `20261110-231031-81ec55`)

**Ideia do usuário:** a porteira isola o radical do termo e oferece as palavras do corpus formadas por ele (com
prefixos e sufixos), além das locuções e dos sinônimos. No caso de «decantação», escapou «decantar».

**O que existe hoje:**
- **Thesaurus:** só os termos-cabeça da Conscienciologia e as formas deles (variantes, prefixados, compostos). Para
  «decantação», trouxe só «autodecantação».
- **Família Léxica** (`family.py`): classifica por prefixo e sufixo, mas tem duas falhas.
  1. **O radical sai errado:** `root_of` tira só as vogais finais. «decantação» vira «decantac», e assim
     «decantar» não casa com ele.
  2. **O vocabulário é só o do tesauro:** palavras comuns como «decantar» e «decantado» não estão lá.
- **`lexicalStem`** (curinga «decant*» na busca léxica) existe, mas vem desligado e não filtra o sentido.

**No corpus** (vocabulário FTS5 do MainServer; a consulta pelo radical leva menos de 0,01 s, e a por infixo 0,18 s):

| Forma | Parágrafos | Sentido |
|---|---|---|
| decantação | 4 | o termo |
| decantar | 3 | o técnico: «Evoluir… é decantar o paracérebro» (700exp, 200teat, mini_arlindo) |
| decantada | 6 | **outro sentido**: «a tão decantada…», isto é, exaltada |
| decantados | 1 | **outro sentido** |
| decantare | 1 | latim, «Ad ravim decantare» |
| autodecantação | 1 | prefixado (já vinha) |

**Avaliação:** a ideia é boa e barata, e o ganho é maior nos termos raros (aqui, +3 parágrafos sobre 4). Mas ela não
pode ser só morfológica: o radical traz homônimos («decantada» = exaltada; «projeção» → «projeto»). A expansão precisa
de um filtro de sentido, para não trazer ruído.

**Proposta** (implementada na 1.5.000, seção 7.22; no módulo `family.py`, não no Thesaurus, que é o mapa técnico curado):
1. Radical pelo sufixo derivacional (-ção, -mento, -dor… → decant-), com um mínimo de letras.
2. O vocabulário do corpus inteiro (FTS5 vocab), por um endpoint do MainServer ou por leitura somente leitura.
   Prefixados pelo infixo, conferidos com a lista `PREFIXES`.
3. As flexões juntas num lema (decantada/decantados → decantado; decanta/decantou → decantar).
4. Filtro de sentido: uma pergunta à Decisions API por lema, com um trecho e a acepção escolhida na porteira. O lema
   de outro sentido aparece desmarcado, com o rótulo «outro sentido».
5. Na porteira, o grupo «Família pelo radical», com as caixas marcadas pelo filtro. As formas marcadas seguem para a
   busca (`familyForms`).
6. A mesma fonte alimenta a aba Família Léxica e os Neologismos derivados, que hoje também perdem «decantar».

### 7.22 A 1.5.000: a família pelo radical na porteira (ainda sem pesquisa real)

**O que mudou:**
- **Radical** (`family.root_of`, `derivational_root`): sem variante que o encurte, o radical sai pelo sufixo de
  derivação do catálogo. «decantação» → «decant», «projeção» → «proje», «amparador» → «ampar». «assédio» e «proéxis»
  continuam como antes.
- **Vocabulário do corpus** (`family._corpus_words`, `contagens.words_with_root`): entram até 30 palavras do
  vocabulário inteiro, as que começam pelo radical e as prefixadas, marcadas `fromCorpus`.
  - Não foi preciso mudar o MainServer: o tesauro já guarda o vocabulário em cache (`/api/lexical/vocab`).
  - Ao subir, o backend o carrega em segundo plano (`lifespan`, cerca de 10 s), para a primeira porteira não esperar.
- **Porteira** (`radical.py`; `rare._radical`, só na chamada com a IA):
  - os membros da família viram lemas: gênero e número juntos, e o latim «decantare» fica em grupo próprio;
  - o lema que só o corpus conhece passa pelo filtro de sentido. A Decisions API recebe o trecho do lema e o trecho
    de referência do termo, com a pergunta «Compare os SIGNIFICADOS…». A primeira pergunta («a mesma palavra em outra
    classe?») dava 0,80 para o homônimo «decantada»; a nova dá 0,00 para ele e 0,86 para «decantar»;
  - na tela, o anel da Família ganha as palavras pelo radical, com a nota «radical decant-». As de outro sentido, ou
    não conferidas, começam fora da busca e tracejadas, e a dica mostra o trecho. As flexões do lema vão à busca junto
    (`familyForms`).
- **Neologia:** os Neologismos derivados não recebem a palavra comum da mesma raiz («decantar», sufixo, só do
  corpus). A prefixada que só o corpus conhece entra, porque é neologismo (interparacerebralidade, proparacérebro).
- **Família Léxica (aba):** mostra também as palavras do corpus. Ali ainda não há filtro de sentido: a família é pela
  forma, e «decantada» aparece. Ponto em aberto.

**Conferido pela API** (`/api/term-field`, «decantação», 13 obras): radical «decant»; decantar 2 ¶ (mesmo sentido);
decantada 7 ¶, com decantados (outro sentido); decantare 1 ¶ (outro sentido); autodecantação, do tesauro. Para
«paracérebro» (LO e DAC): 16 lemas, entre eles interparacerebralidade, que a Decisions julgou de outro sentido (falso
negativo: fica visível e desmarcado, e a pessoa pode marcá-lo).

**Não conferido:** a porteira na tela (o painel do navegador estava oculto) e uma pesquisa real com a família pelo
radical.

**Testes:** `test_radical.py` (5) e `porteiraRadical.test.ts` (4); `test_family` sem o vocabulário real. São 530 do
backend e 49 do frontend passando.

### 7.23 Medição da 1.5.000 («decantação», `20261110-234809-a4776a`, commit `be53c5a`)

**Como foi rodada:** com as mesmas configurações de `20261110-231031-81ec55` (foco na Neologia, 13 obras) e as
escolhas que a porteira nova faz: `familyForms` com «decantar»; «decantada», «decantados» e «decantare» fora
(`fieldOff`). A pesquisa foi iniciada pela API, porque o painel do navegador estava oculto.

| | Antes (`…231031`) | 1.5.000 |
|---|---|---|
| Tempo · chamadas · custo | 126 s · 8 · US$ 0,057 | 53 s · 8 · US$ 0,051 |
| Canônica | 11 trechos | **13**: entraram T5 (200teat, «evoluir… é decantar o paracérebro») e T6 (700exp) |
| Homônimos («a tão decantada») | — | nenhum na base |
| Trechos citados nos cards | 6 | 4 |
| Dossiê | 3 contextos, entre eles a depuração das parapatologias | 2 contextos; **não usa T5 nem T6**, e perdeu as parapatologias |

**Leitura:**
- A família pelo radical cumpriu o papel na porteira e na busca: trouxe os dois trechos certos e deixou o homônimo de
  fora.
- O ganho parou na redação. O dossiê não leu «decantar o paracérebro» como parte do tema; provavelmente tomou o verbo
  como outra palavra. Faltou dizer aos cards que essas formas são a mesma ideia.
- A perda das parapatologias e o «O *decantação*» (gênero errado) são variação da redação, sem ligação com a família.

**Proposta para a 1.5.001** (implementada, seção 7.24):
- Uma nota no sentido, como a das expressões irmãs (`sisters_note`): «FORMAS DA MESMA FAMÍLIA NA BASE: decantar (2
  parágrafos): a mesma ideia em outra classe de palavra; os trechos delas fazem parte do tema; trate-as junto com o
  termo».
- A nota vai a todos que recebem o sentido (dossiê, blocos, Sinonimologia…), só com as formas da família que
  entraram na base.

### 7.24 A 1.5.001: a nota «formas da mesma família» no sentido (ainda sem medição real)

- **`radical.family_note`:** lê as formas da camada «familia» que entraram na base, com os parágrafos de cada uma, e
  separa dois casos:
  - **a que começa pelo radical** (decantar) é «a mesma ideia… em outra classe de palavra; trate os trechos como
    trechos do termo»;
  - **a prefixada** (autodecantação) é «da mesma família, com um prefixo que muda o alcance; dizendo a diferença
    quando o corpus a disser». Respeita a hermenêutica: o próximo não é, a priori, o mesmo.
- A nota entra no sentido (`run_concept`, junto da nota das expressões irmãs; `run_multi`, por conceito). Vai a todos
  que o recebem: dossiê, blocos, Sinonimologia, triagem, Termos Associados e Grafo.
- **Sobre a base real** de `20261110-234809-a4776a`: «FORMAS DA MESMA FAMÍLIA NA BASE: «decantar» (2 parágrafos): a
  mesma ideia de «decantação»…; «autodecantação» (1 parágrafo): da mesma família, com um prefixo…».
- **Testes:** 1 novo (6 em `test_radical.py`). São 531 do backend passando.

### 7.25 Medição da 1.5.001 («decantação», `20261110-235834-4b04e4`, sem commit)

**Como foi rodada:** com as mesmas configurações e escolhas da 7.23, pela API. A nota chegou ao sentido. Ela foi
recalculada sobre a canônica desta pesquisa e sai igual à da seção 7.24.

| | 1.5.000 (`…234809`) | 1.5.001 |
|---|---|---|
| Tempo · chamadas · custo | 53 s · 8 · US$ 0,051 | 82 s · 8 · US$ 0,052 (o dossiê refeito pela revisão: 3 chamadas) |
| Canônica | 13 trechos | 13: «decantar» em T5 e T7, «autodecantação» em T8 |
| Trechos citados no dossiê | — | **só T1 e T6** |

**Leitura:**
- A nota não mudou a redação. O dossiê continua sem T5 e T7 («decantar o paracérebro») e sem T8.
- O problema não é só a família. O dossiê também deixa de lado T4, T9 e T12, que trazem «decantação» com a mesma
  grafia. Ele se apoia na definição (T1) e em um contexto (T6), e a revisão ainda o enxugou («repete o enriquecimento…»).
- A causa parece estar na seletividade do dossiê, não na porteira nem na nota: ele lê 13 trechos e usa 2. A nota fica
  (ela é correta e barata), mas o próximo passo é entender por que o dossiê descarta trechos que tratam do termo.

**Próximo passo sugerido:** diagnosticar o dossiê (o prompt, a regra de «nuclear», o efeito da revisão), comparando a
primeira redação com a refeita.

### 7.26 Diagnóstico: o dossiê tomou uma locução pelo termo

**O que a pesquisa `20261110-235834-4b04e4` mostra:**
- O sentido chegou vazio, só com a nota da família. Não há verbete homônimo nem glossário, e a `corpusSense` não
  achou parágrafo que defina «decantação» sozinha. Ela descartou, com razão, o verbete «Decantação de Saberes».
- Na base, o único trecho de definição é T1, a Definologia do verbete **«decantação de saberes»**. A regra 4 do
  dossiê manda priorizar o verbete. O modelo tomou a definição da locução pela do termo: «A *decantação* é o ato… de
  depurar… informações úteis…» é a decantação de saberes.
- Com isso, o dossiê leu o resto da base por essa lente e deixou de fora o que não fala de saberes:
  - «decantação das parapatologias» (T4, T9);
  - «decantar o paracérebro» (T5, T7);
  - «autodecantação paragenética» (T8).
- A Neologia, na mesma pesquisa, já achou as três locuções: «decantação das parapatologias» (T4, T9), «decantação de
  saberes» (T1, T6) e «autodecantação paragenética» (T8). O dossiê só não sabe disso, porque roda antes e não a lê.
- A revisão não é a causa. Ela só tirou repetições, e a redação já se apoiava em T1 e T6.
- **Lateral:** T12 («Segunda dessoma», vinda pela semântica) não traz «decantação». É ruído na base.

**Proposta (1.5.002, aguardando o OK):**
1. Uma nota «LOCUÇÕES DO TERMO NA BASE» no sentido, como as das irmãs e da família. Ela sai da extração por regras
   da Neologia (`extract_locutions`, sem IA) sobre os trechos da canônica, com os [T#] de cada locução. A nota diz que
   cada locução aplica o termo a um objeto, que a definição de uma delas define essa aplicação e não o termo sozinho,
   e que a definição nuclear diz o que é comum a elas.
2. A regra 4 do dossiê passa a dizer: «priorize as definições literais **do termo**; a de uma locução com o termo
   define uma aplicação dele, que entra como uma das aplicações, sem tomar o lugar da definição do termo».

### 7.27 A 1.5.002: a nota das locuções e a regra 4 «do termo» (ainda sem medição real)

- **`neology.locutions_note(term, keyed)`:** roda a extração por regras da Neologia (`extract_locutions`) sobre os
  trechos da canônica. Junta as flexões e dá os [T#] de cada locução, até 6. A nota diz que cada locução aplica o
  termo a um objeto ou âmbito, que a definição de uma delas não é a do termo sozinho, e que a definição do termo diz o
  que é comum a elas. Fica vazia para o termo de mais de uma palavra ou sem locução com trecho.
- Ela entra no sentido, depois da nota da família, em `run_concept` e, por conceito, em `run_multi`. Chega a todos que
  o recebem.
- **Regra 4 do dossiê** (`DOSSIE_TASK`): «Priorize as definições literais DO TERMO…; a definição de uma locução com
  o termo… define uma aplicação dele: entra como uma das aplicações, sem tomar o lugar da definição do termo, que diz
  o que é comum a todas».
- **Sobre a base real** de `20261110-235834-4b04e4`: «LOCUÇÕES DO TERMO NA BASE: «decantação de saberes» (T1, T6);
  «decantação das parapatologias» (T4, T9). Cada uma aplica «decantação» a um objeto…».
- **Testes:** 1 novo (`test_nota_das_locucoes_do_termo_na_base`). São 532 do backend passando.

### 7.28 A 1.5.003: o card «Sentido» na aba Canônica

**Por que na Canônica:** a instrução de sistema dos cards é «Sentido + base canônica». A aba Canônica já mostra a
segunda metade, o que os cards leem; o Sentido é a primeira, a lente com que eles leem. Os trechos de onde ele vem já
entram fixos na base. Por isso o card abre a aba, antes do Raio-x. O Dossiê seria um lugar errado, porque é um leitor
do Sentido, não a fonte dele.

**O que o card mostra:**
- **De onde veio o Sentido de base:** do verbete, dos parágrafos do corpus que definem o termo, do glossário ou de
  nada. Sem nenhum, os cards tiram o sentido da própria base, como em «decantação».
- **O texto de base**, como os cards o recebem.
- **As notas que o completam:** expressões irmãs, formas da mesma família e locuções do termo.
- **Quem o lê,** em quatro grupos (lista em `sentido.READERS`, conferida no código):
  - **o Sentido inteiro, com as notas:** dossiê e revisão, cards sobre o conceito, triagem por bloco, conferência da
    Sinonimologia, Ponte da Terminologia, Sistematização e Foco;
  - **só o de base, sem as notas:** nota dos parágrafos da busca léxica, repetidos da canônica, seleção da busca
    semântica e Termos Associados;
  - **um sentido próprio:** o Grafo, que usa só o verbete ou o glossário. Sem eles, fica sem sentido;
  - **não leem:** a Neologia (os parágrafos definidores são fonte, não lente) e os cards linguísticos (só pela Ponte).

**Achados para a melhoria do Sentido (seção 5):**
- O Grafo não lê o Sentido do corpus nem as notas. Em «decantação», ficou sem sentido nenhum.
- Os leitores «só de base» não recebem as notas da família nem das locuções. A triagem da busca semântica e a dos
  repetidos julgam sem saber, por exemplo, que «decantar o paracérebro» é o mesmo tema.

**Gravação:** `r["sense"]` (e `slot["sense"]` na pesquisa de dois conceitos) com `{base, origins, notes, readers}`;
`run_context.sense_origins()`. As pesquisas antigas não têm o campo, e o card não aparece nelas.
**Testes:** 1 novo no backend (533 passando) e 2 no frontend (51 passando).

### 7.29 Medição da 1.5.002 e 1.5.003 («decantação», `20261111-002901-c95b8c`, commit `41ba53b`)

**Como foi rodada:** com as mesmas configurações da 7.23, pela API. A busca semântica falhou nesta pesquisa: o
MainServer cortou a conexão. Por isso a canônica tem 12 trechos, e T12 de antes («Segunda dessoma», ruído) saiu.

| | 1.5.001 (`…235834`) | 1.5.002 |
|---|---|---|
| Tempo · chamadas · custo | 82 s · 8 · US$ 0,052 | 91 s · 6 · US$ 0,025 |
| Trechos citados no dossiê | 2 (T1, T6) | **10 de 12** (T1, T4–T12) |
| Definição nuclear | a da decantação de saberes | geral: «depurar, selecionar ou extrair o aproveitável e remover excrescências, aplicado a diferentes objetos» |

**Leitura:**
- **A causa da 7.26 se confirmou.** Com a nota das locuções e a regra 4 «do termo», a definição nuclear passou a
  dizer o que é comum às aplicações. Os Contextos ganharam a evolução (decantar o paracérebro), a paragenética
  (autodecantação, decantação das parapatologias) e a Projeciologia. As Relações trazem a autodecantação como hipônimo
  e a teática dos princípios evolutivos como veículo.
- **O card «Sentido» aparece no topo da aba Canônica.** Mostra que o Sentido de base veio vazio, as duas notas
  (família e locuções) e os leitores.
- **Achados novos:**
  - **O dossiê agora inclui demais.** Os trechos da camada de sinônimos («depuração») entraram como usos de
    «decantação»: a «depuração idiomática» (T10, o Português como depuração do Espanhol) e o estado vibracional (T12).
    Próximo não é, a priori, o mesmo. O trecho de um sinônimo só serve ao termo quando diz algo do conceito.
  - **O gênero errado continua:** «O *decantação* é…». O modelo segue o «O|A» do molde sem concordar.

### 7.30 A 1.5.004: as abas sem material ficam esmaecidas na barra

- **`tabOff` (`TabBar.tsx`)** dá o motivo de cada aba esmaecida, que aparece ao passar o mouse:
  - **fora de foco**, quando a aba depende da IA e a pesquisa foi feita com outra aba em foco (Ajustes › Redação ›
    Aba em foco);
  - **a etapa falhou nesta pesquisa**, quando a aba está vazia porque a etapa dela deu erro (como a semântica acima);
  - **sem material nesta pesquisa**, quando o número da aba é zero.
- **Quais abas entram:** só as que têm número que diga o material. A Visão geral, o Relatório e o Caderno nunca
  esmaecem. A Família e o Thesaurus do conceito de uma consulta «A e B» só esmaecem depois de carregados, e o Grafo só
  quando foi pulado.
- **Durante a pesquisa**, só o foco conta: o resto ainda está chegando.
- **A aba esmaecida continua clicável**, para a pessoa ler o aviso de dentro dela (por exemplo, «Aba desativada nesta
  fase…»).
- **Na tela** (`…002901`): ficaram esmaecidas a Terminologia, a Compreensão, as Interrelações, os Verbetes, as
  Pensatas e os Grafos (fora de foco) e a Busca semântica (a etapa falhou).
- **Testes:** 1 arquivo novo (`tabOff.test.ts`). São 53 do frontend passando.

### 7.31 Diagnóstico e proposta: os trechos de sinônimo e o gênero (1.5.005, implementada na seção 7.32)

**Os trechos de sinônimo:**
- No termo raro, a canônica traz trechos achados pelos sinônimos do corpus (camada «sinonimos»: «depuração»,
  «extração»). Em «decantação», foram T2, T3 e T10–T12.
- O modelo não sabe disso. Cada trecho chega só com o cabeçalho [T#] e o texto (`steps._entries_text`), e nada diz que
  ali a palavra é outra. A regra dos Contextos fala em «a situação em que o termo aparece», mas o modelo tomou
  «depuração» pelo termo.
- **Proposta:**
  1. Uma nota no Sentido, como as outras: «TRECHOS PELOS SINÔNIMOS: T2 («extração»); T3, T10, T11, T12
     («depuração»). Neles a palavra é outra, próxima: entram só no que dizem do mesmo conceito; não são contextos de
     uso nem aplicações de «decantação». O que vale só para a palavra próxima fica de fora». Entram as camadas
     «sinonimos» e «vizinhanca» (sinônimos de outra raiz). A semântica fica fora, porque já foi escolhida pelo
     sentido.
  2. Os Contextos de uso dizem: «o termo, as formas da família e as locuções; o trecho de um sinônimo não é contexto de
     uso do termo».

**O gênero «O *decantação*»:**
- A causa está no próprio prompt. `dossie_user` e `dossie_part_user` dizem: «A definição nuclear começa assim:
  O *{termo}* é ... (ou A, Os, As…)». O exemplo já vem no masculino, e o modelo o copia. Erra em todo termo feminino.
- **Proposta:**
  1. Dar o artigo certo no exemplo. Ele sai da contagem do artigo antes do termo nos trechos da base («a/da/na/pela
     decantação» × «o/do/no/pelo…»). Na falta de contagem, sai da terminação (-ção, -dade, -gem, -ia… → A).
  2. Uma correção final, sem IA, na montagem do Markdown: se a definição começar com o artigo de outro gênero antes do
     termo em itálico, ele é trocado.

### 7.32 A 1.5.005: a nota dos trechos pelos sinônimos e o artigo pelo corpus (ainda sem medição real)

- **`sentido.synonym_note`:** dá os trechos da canônica das camadas «sinonimos» e «vizinhanca», sem os da semântica,
  com a palavra de cada um. A nota entra no Sentido depois da nota das locuções (`run_concept`, `run_multi`) e aparece
  no card «Sentido» como «Trechos pelos sinônimos». Sobre a base real de `20261111-002901-c95b8c`: «TRECHOS PELOS
  SINÔNIMOS NA BASE: «depuração» (T3, T10, T11, T12); «extração» (T2). Neles a palavra é outra, próxima de
  «decantação»: entram só no que dizem do mesmo conceito; não são contextos de uso nem aplicações de «decantação»…».
- **Contextos de uso** (`DOSSIE_TASK`): «o próprio termo, as formas da família dele e as locuções com ele; o trecho
  trazido por um sinônimo ou palavra próxima não é contexto de uso do termo».
- **O artigo** (`prompts.article_from`, `remember_article`, `article_of`):
  - conta o artigo, a contração ou o pronome antes do termo nos trechos da base;
  - com menos de 2 votos, decide pela terminação (-ção, -dade, -gem, -éxis… são femininas);
  - fica guardado por palavra, porque o gênero é da palavra e não da pesquisa. Assim vale para todas as vias de
    redação do dossiê: inteira, em blocos e refeita;
  - o exemplo do prompt passa a ser «A *decantação* é…».
- **Correção final** (`prompts.fix_article`, em `steps._dossie_text`): se a definição começar com o artigo do outro
  gênero antes do termo em itálico, ele é trocado. O plural só troca de gênero.
- **Teste antigo corrigido:** `test_compound` esperava «O *proéxis*», que era o próprio erro.
- **Testes:** 3 novos (`test_sentido_dossie.py`). São 536 do backend passando.

### 7.33 A 1.5.006: os trechos de «depuração» abaixo do corte (o núcleo, a régua e o título)

Na pesquisa de «depuração», ficaram abaixo do corte 3 trechos úteis, com notas de 2,6 a 2,9. Exemplos: «o duplismo é a
depuração das relações interconscienciais do passadão»; «Depuração. A segunda dessoma constitui a depuração…»; «completando
sua depuração íntima, acaba eliminando… 60 condições». A pesquisa não chegou a ser gravada em `reports`; a análise
partiu dos trechos e do código. Foram três causas:

1. **Rótulo errado.** A busca do termo traz só os primeiros parágrafos de cada obra; o resto entra só com sinal forte de
   definição. Nas obras grandes, os demais parágrafos com o termo chegavam pela busca dos sinônimos (ou da família), com
   a camada delas, e eram rotulados «sinônimo do corpus». Com a 1.5.005, a nota dos sinônimos passaria a dizer ao dossiê
   que eles não são contextos do termo, o contrário do certo. Correção: `run_common.own_term`, chamado em
   `run_lexical.form_items` e em `run_multi`. O trecho que traz o próprio termo (no título ou no texto) vai para o
   núcleo, com a forma do termo; os da semântica ficam como estão.
2. **A régua.** O nível 2 («usa o termo, mas nada diz sobre o conceito») recebia «X é a depuração de Y». Correção em
   `rerank.CONTRIB_LEVELS`: o nível 2 é a palavra no sentido comum ou de passagem, sem caso, traço nem efeito; o nível 3
   inclui o conceito aplicado a um caso ou objeto e o que ele produz. É a lógica das locuções (seção 7.27): uma aplicação
   do conceito.
3. **O título.** O parágrafo que abre com o próprio termo («Depuração.») ou o tem no campo título trata dele.
   Correção: `bases.title_floor`, com `run_common.titled_by`. Antes da triagem da canônica, esse parágrafo sobe ao
   corte, e a nota da IA fica em `relevanceRaw`.

O corte não mudou: baixá-lo traria junto as menções de passagem. Teste em `test_sentido_dossie.py`; 537 testes passando.
Falta medir com uma pesquisa real.

### 7.34 Medição da 1.5.006 (pesquisa real de «depuração», 11/11/2026, `20261111-005152-cbdbd7`)

Os Ajustes foram os da pesquisa de «decantação» (`20261110-231031-81ec55`), sem as escolhas da porteira, que eram de
«decantação». A pesquisa levou 132 s, fez 12 chamadas e custou US$ 0,076. A canônica ficou com 61 trechos; dos 428
avaliados, 358 ficaram abaixo do corte e 9 eram repetidos.

| Trecho (da seção 7.33) | Antes | Na 1.5.006 |
|---|---|---|
| «O duplismo… é a depuração das relações…» (LO) | abaixo do corte | T40, nota 4,8, núcleo; nos Contextos do dossiê |
| «A depuração do holopensene…» (LO) | 2,9, «sinônimo» | T43, nota 4,8, núcleo; nas Relações do dossiê |
| «Depuração. A segunda dessoma…» (Proj) | 2,8, «sinônimo» | nota 7,0; repetido do T3, o mesmo parágrafo na edição de 1986 (nota 7,1) |
| «…completando sua depuração íntima…» (700 Exp.) | 2,7, «sinônimo» | T35, nota 4,9; nas Características e nas Relações |
| «…as consréus necessitam depurar…» (HSR) | 2,6, «sinônimo» | T29, nota 5,2, núcleo |

- Nenhum trecho com «depuração» ficou na camada dos sinônimos: os 7 da canônica e os 136 abaixo do corte trazem só a
  palavra próxima («purificação», «refinamento»).
- A definição nuclear abre com «A *depuração*». O dossiê cita 22 dos 61 trechos, e a nota do Sentido traz as três notas
  (família, locuções, sinônimos).
- Abaixo do corte ficaram 13 trechos com «depuração». Dois casos merecem atenção:
  - «Depurações. Mesmo após a maior depuração…» (2,9): o título está no plural, e `titled_by` aceita só a forma exata;
  - as listas «Sinonímia: … 3. Depuração holossomática…» (2,4 a 2,6) e as enumerações longas («Eis 11 perguntas…»), em
    que o termo fica no fim, longe do começo que a IA lê.
  - O resto são menções de passagem, com notas de 0 a 1,8.

### 7.35 A 1.5.007: o título flexionado e a lista de Sinonímia sobem ao corte

São os dois casos que a medição da seção 7.34 deixou abaixo do corte. Antes, uma correção: os trechos das enumerações
têm menos de 900 caracteres e vão inteiros à IA. A nota baixa foi julgamento dela, não um corte do texto.

1. **Título flexionado.** «Depurações. Mesmo após a maior depuração…» ficou com 2,9 porque `titled_by` aceitava só a
   forma exata. Agora aceita a flexão de número, gênero ou grau (`is_inflection`); o derivado («Autodepuração.») fica
   de fora.
2. **Lista de Sinonímia.** «Sinonímia: 1. Método da depuração das rotinas…» (em Eliminação das Automimeses
   Dispensáveis) e «… 3. Depuração holossomática; varredura energética profilática…» (em Paraprofilaxia) tiveram notas
   de 2,4 a 2,6: a IA viu uma lista. O autor diz ali que a locução é um dos nomes de outro conceito. Pela hermenêutica
   da seção 3.6, isso é relação, não sinonímia do termo. Correção: `run_common.listed_in_synonymy`. O parágrafo que
   abre com «Sinonímia:» ou «Antonímia:» e traz o termo (ou uma flexão dele) sobe ao corte em `bases.title_floor`, e a
   nota da IA fica em `relevanceRaw`.
3. **As enumerações ficam onde estão.** Em «Eis 11 perguntas…», «Eis 100 condições…» e «9. Depuração gradativa…», o
   termo é um item entre muitos.

Teste em `test_sentido_dossie.py`; 538 testes passando. O `test_orchestrator.py::test_pesquisa_segue_o_diretor` falha
em algumas rodadas da suíte e passa sozinho; não é desta mudança.

### 7.36 Auditoria dos trechos abaixo do corte em «decantação» (`20261111-005928-4c32fb`) e proposta da 1.5.008

A canônica ficou com 15 dos 408 trechos avaliados (389 abaixo do corte de 3, 4 repetidos). Tudo o que veio pelos
sinônimos (150) e pela busca semântica (232) ficou abaixo, menos 7 da camada dos sinônimos.

- **Os relevantes perdidos são os de «depuração».** São 39 da camada dos sinônimos e 4 da semântica: 26 com nota de 2 a
  3 e 15 com nota de 1 a 2. Por exemplo: «as reurbanizações extrafísicas… depuram o holopensene» (1,9); «O desassédio do
  contrapensene é a depuração…» (2,1); «A catarse cosmoética é… a depuração intencional da consciência» (2,2); «A
  Cosmoética é o suprassumo da depuração da Lógica» (2,5); «a pangrafia somente ocorre com a depuração dos fatores
  místicos» (2,3).
- **Causa.** A pergunta da nota é a mesma para todos: «quanto este trecho acrescenta sobre o conceito «decantação»». O
  trecho diz «depuração», e a IA não sabe que a porteira tomou essa palavra como outro nome do conceito. Ela dá nota de
  menção. Os 7 que entraram (T9, T11 a T14, com notas de 3,1 a 4,0) passaram por pouco, pelo mesmo motivo.
- **«seleção» e «extração» ficaram abaixo com razão.** Dos 93 de «seleção», quase todos usam a palavra no sentido comum
  («seleção de referências», «escolha, seleção, eleição»).
- **A semântica é quase toda ruído.** Ela trouxe Definologias de outros verbetes (autodemissão de consciex, preparo para
  dessomas, convalescença), e as notas baixas estão certas.
- **Também observado:** a catarse cosmoética está no corpus como «de puração» (palavra partida na origem). Assim, nem a
  busca nem a regra do núcleo a reconhecem.

**Proposta da 1.5.008.**
1. O trecho da camada dos sinônimos recebe a pergunta com a palavra dele: «O trecho usa «depuração», que nesta pesquisa
   vale como outro nome de «decantação» (no Sentido dado). Quanto acrescenta sobre esse conceito…? Se usa «depuração»
   em outro sentido, é só menção.»
2. A semântica fica com a pergunta atual.
3. A palavra partida fica registrada aqui, sem correção nesta versão.

### 7.37 A 1.5.008: a pergunta da nota diz a palavra do sinônimo

Implementa a proposta da seção 7.36. `funnel.rate_and_tag` passa a aceitar uma pergunta por trecho. Em `steps.py`, a
nova `explain_questions` dá ao trecho da camada dos sinônimos a pergunta `EXPLAIN_SYN_Q`: «O trecho usa «depuração», que
nesta pesquisa vale como outro nome de «decantação», no sentido dado acima. Quanto acrescenta…? Se usa «depuração» em
outro sentido (o comum, ou o de outra área), é só menção.» Os demais trechos seguem com `EXPLAIN_Q`, e a semântica também.

A pergunta vale na busca léxica (`run_lexical.form_items`) e no conceito da consulta «A e B» (`run_multi`). O trecho
com o próprio termo já passou ao núcleo antes da nota (`own_term`, 1.5.006) e recebe a pergunta do termo. O custo não
muda: continua uma pergunta por trecho. Teste em `test_sentido_dossie.py`; 539 testes passando. Falta medir.

### 7.38 Medição da 1.5.008 (pesquisa real de «decantação», 11/11/2026, `20261111-073812-fac32a`)

Os Ajustes e as escolhas da porteira foram os da pesquisa `20261111-005928-4c32fb`.

| | 1.5.007 (`005928`) | 1.5.008 (`073812`) |
|---|---|---|
| Canônica | 15 de 408 | 87 de 408 |
| Pelos sinônimos na base | 7 | 79 (39 «seleção», 33 «depuração», 7 «extração») |
| Tempo · chamadas · custo | 64 s · 8 · US$ 0,054 | 87 s · 12 · US$ 0,073 |
| Trechos citados no dossiê | 2 | 2 (T1 e T52) |

- **O que deu certo.** Os trechos de «depuração» da seção 7.36 entraram: reurbanizações (T32, 5,4), desassédio do
  contrapensene (T45, 7,9), Cosmoética (T82, 3,3) e pangrafia (T26, 5,4). A catarse cosmoética seguiu de fora (2,2): ela
  vem pela semântica, por causa do «de puração» partido no corpus.
- **Problema 1: o ruído de «seleção».** A premissa da pergunta («vale como outro nome de «decantação»») fez a IA dar nota
  alta ao sentido comum. Exemplos: «Eis 34 termos técnicos…» (7,8), «Eis 13 questões didáticas…» (5,9), «Eis 100
  categorias de tecas…» (5,4), «A seleção consciencial é a escolha… decisão íntima» (8,4). A frase final («em outro
  sentido, é só menção») não segurou.
- **Problema 2: o dossiê não usa os trechos dos sinônimos.** Já era assim na 1.5.007: 2 citados de 15. Na 1.5.002,
  antes da nota dos sinônimos, eram 10 de 12. A nota da 1.5.005 diz «entram só no que dizem do mesmo conceito; não são
  contextos de uso nem aplicações». O modelo tira daí que deve deixar todos de fora. Com 79 dos 87 trechos nessa nota,
  o dossiê fica só com o T1, e as seções se reduzem às paráfrases do verbete.

**Proposta da 1.5.009.**
1. **O sentido conferido antes da nota.** Cada trecho da camada dos sinônimos ganha uma pergunta de escolha à parte:
   «Neste trecho, «seleção» tem o sentido de «decantação» dado acima?» Se a probabilidade de «sim» fica abaixo de 0,5,
   a nota cai para a de menção, qualquer que seja a nota dada. A pergunta da nota perde a premissa e passa a ser
   condicional: «se o trecho usa «X» no sentido de «decantação», quanto acrescenta…». Custo: mais uma pergunta da
   Decisions por trecho de sinônimo (cerca de 150 nesta pesquisa).
2. **A nota dos sinônimos reescrita para o dossiê.** O texto passa a dizer: «o sentido de cada um foi conferido: o que
   dizem do conceito entra nas Características, nas Relações, nos Fenômenos e nas demais seções, citado pelo [T#] e
   com a palavra do trecho («pela depuração…»). Só nos Contextos de uso eles não entram, porque contexto é o do termo.»
   Fica fora o que vale só para a palavra próxima (a «depuração idiomática» da seção 7.31).

## 8. Arquivos alterados na 1.4.219
`backend/app/review.py`, `run_concept.py`, `run_multi.py`, `prompts.py`, `blocks.py`, `bases.py`, `run_common.py`,
`rare.py`, `glossary.py`, `main.py`, `config.py`; `frontend/src/components/porteira/FieldOrbit.tsx`,
`frontend/src/lib/api.ts`, `frontend/src/lib/settings.ts`, `frontend/package.json`. Testes:
`backend/tests/test_review.py`, `test_json_cards.py` e o novo `test_auditoria_paracerebro.py` (499 testes passando).

## 9. Histórico
- **10/11/2026 · 1.4.218** — auditoria de «Paracérebro» com a aba em foco na Compreensão (seções 2 e 3).
- **10/11/2026 · 1.4.219** — soluções da seção 3 (commit `f1d6f4a`); medição real na seção 7, com 7 pontos a tratar.
- **10/11/2026 · 1.4.220** — respostas aos 7 pontos (seção 7.1): refação do dossiê por seção, Distinções sem repetir
  Relações, Desambiguação com a palavra-base, Atributos com a direção do traço, temática geral de volta a 200. 503
  testes passando (commit `e7294ea`).
- **10/11/2026 · 1.4.220 medida** — 125 s, 28 citações, refação por seção funcionando; Distinções vazias (seção 7.2).
- **10/11/2026 · 1.4.221** — Distinções unidas às Relações em vez de apagadas, sem o negrito inicial nos itens, tipos
  de relação na revisão, traços da consciência fora das Relações. 504 testes passando.
- **10/11/2026 · 1.4.221 medida** — 145 s, 36 citações, Distinções de volta; a revisão apontou as 5 seções do dossiê
  (mais caro), com repetição entre seções e a definição inchada; 6 propostas na seção 7.3.
- **10/11/2026 · 1.4.222** — refação do dossiê numa chamada com 4+ seções; seções refeitas sem repetir as que ficam;
  definição sem antecipar as listas; **nuances entre conceitos próximos preservadas** (observação do usuário):
  Parafatos só unem o que o trecho iguala, a revisão não une vizinhos, a Desambiguação aprofunda nuances e vieses.
  507 testes passando. Falta medir.
- **10/11/2026 · 1.4.223** — as Distinções importantes saíram do dossiê e foram unidas à Desambiguação, com os
  blocos Sentido, Termos próximos (não é, nuance, viés) e Contraste essencial (seção 7.5). 508 testes passando.
  Falta medir, junto com a 1.4.222.
- **10/11/2026 · 1.4.224** — o critério do dossiê («o que é e como se liga»; o aprofundamento por tipo é dos cards)
  no pedido e na revisão; **aba Dossiê** logo após a Visão geral, com o dossiê inteiro e sempre produzido. A
  Compreensão e a Interrelações ficaram só com os cards, e o Caderno ganhou o bloco Dossiê (seção 7.6). 508 testes do
  backend e 45 do frontend passando; conferido na tela com uma pesquisa gravada. Commit `6d59f76`.
- **10/11/2026 · 1.4.224 medida** — 113 s, 8 chamadas, US$ 0,045; Desambiguação com 4 vizinhos (não é, nuance,
  viés), revisão aprovou os 3 cards. Porém o dossiê caiu de 36 para 20 citações (49 → 30 na aba): 3 propostas na
  seção 7.7.
- **10/11/2026 · 1.4.225** — a refação corrige sem cortar o que a revisão não apontou; o dossiê como visão ampla e
  larga, na regra e na revisão; a nuance da Desambiguação sempre com [T#], e a palavra-base só no Sentido (seção 7.8).
  509 testes passando (commit `0f55ee2`).
- **10/11/2026 · 1.4.225 medida** — 161 s, 9 chamadas, US$ 0,040; dossiê com 38 citações e 49 na aba (como na
  1.4.221), refação sem cortes, Desambiguação com 5 vizinhos citados. Pontos pequenos e a porta de saída na seção 7.9.
- **10/11/2026 · porta de saída da Compreensão: aprovada** — suíte inteira passando; pesquisa com todas as abas em
  164 s, 34 chamadas, US$ 0,11, sem erro; Caderno com o bloco Dossiê. Achados para a Neologia na seção 7.10.
- **10/11/2026 · auditoria da Neologia** (sem pesquisa nova, sobre `20261110-185331-97fe59`) — 10 cards conferidos
  (seção 7.11). Os principais achados: a sinonímia a priori nos Termos Associados, que não têm refação nem [T#];
  traços de pensata contados como definições; a pensata como 1ª definição da cronologia; o bastidor na Etimologia;
  locuções destacadas pelo autor perdidas pelo mínimo de 2 parágrafos; um pedaço da definição na Sinonimologia.
  Propostas aguardando o OK.
- **10/11/2026 · 1.4.226** — as 7 correções da Neologia (seção 7.12):
  - Termos Associados com a regra «associado não é sinônimo», com refação e com a revisão lendo os trechos de cada item;
  - formulações por traço fora da contagem de definições e da abertura da cronologia;
  - Etimologia sem bastidor e com os prefixos do corpus;
  - locuções destacadas pelo autor e sem «a partir de»;
  - Sinonimologia com a hermenêutica;
  - flexões dos derivados unidas.

  517 testes do backend e 45 do frontend passando; falta a medição real.
- **10/11/2026 · 1.4.226 medida** — 157 s, 35 chamadas, US$ 0,056; 5 cards refeitos pela revisão, nenhum só
  apontado (seção 7.13).
  - Resolvidos: Termos Associados (sem a sinonímia, com refação), Definologia, Cronologia das Definições,
    Etimologia e Derivados.
  - Em parte: Locuções, porque o destaque trouxe frases que não são locução, e Sinonimologia, onde ficou «cérebro do
    psicossoma».
  - Q1 a Q3 aguardam o OK.
- **10/11/2026 · 1.4.227** — Q1 a Q3 (seção 7.14): o destaque só dispensa o mínimo nos formatos de locução; o
  pedaço da definição sai da Sinonimologia no código; a Antonimologia e a revisão não dizem o que o item não é. 520
  testes do backend passando; falta a medição real.
- **10/11/2026 · 1.4.227 medida e 1.4.228** — 178 s, 34 chamadas, US$ 0,093 (seção 7.15). Locuções e Antonimologia
  resolvidas. A Sinonimologia não tirou «cérebro do psicossoma» porque a conferência não lia o sentido, onde está a
  definição; a 1.4.228 corrige isso (521 testes passando, falta medir). Os Termos Associados ainda trazem sinonímia
  por outro item (holossoma/mentalsoma) e narração da fonte: R1 a R3 aguardam o OK.
- **10/11/2026 · 1.4.228 completa** — os Termos Associados ganharam conferência no código: a descrição que iguala o
  associado ao termo ou narra a fonte volta uma vez à IA e, se insistir, sai da lista descrita (R1 a R3, seção 7.16).
  522 testes passando; falta medir.
- **10/11/2026 · 1.4.228 medida** — 135 s, 35 chamadas, US$ 0,054 (seção 7.17). Termos Associados sem sinonímia
  nem narração; Antonimologia certa. «Cérebro do psicossoma» fica porque o tesauro o registra como equivalente. Em
  aberto: o tesauro ou o trecho da base?
- **10/11/2026 · 1.4.229** — na Sinonimologia, o tesauro aponta e o trecho confirma: o equivalente registrado só
  entra se a forma aparecer inteira num trecho da base; sem trecho, sai (seção 7.18). 523 testes passando; falta medir.
- **10/11/2026 · auditoria do contexto dos cards** (seção 7.19) — quem recebe o sentido e quem não recebe. Faltam os
  Termos Associados (e o filtro de ruído deles) e as descrições e os temas do Grafo, onde o erro do holossoma se
  repete. Nenhum card deve ler o dossiê. S1 a S3 aguardam o OK.
- **10/11/2026 · 1.4.230** — o sentido do termo nos Termos Associados (com o filtro de ruído) e nas descrições e nos
  temas do Grafo; as descrições do Grafo passam pela mesma conferência, que agora pega também «mais precisamente»
  (seção 7.20). 525 testes passando; falta medir.
- **10/11/2026 · anotação** — pedido do usuário: depois, melhorar, otimizar e tornar excelente o «Sentido», que influi
  em muitos cards (seção 5, em aberto).
- **10/11/2026 · porteira, família pelo radical** (seção 7.21) — avaliação da ideia do usuário. O radical de
  «decantação» sai «decantac», e o vocabulário da família é só o do tesauro; por isso «decantar» escapou. O FTS5 do
  corpus dá o vocabulário em milissegundos, mas o radical traz homônimos («a tão decantada»): a proposta tem filtro de
  sentido. Aguardando o OK.
- **10/11/2026 · 1.5.000** — a família pelo radical na porteira (seção 7.22): o radical pelo sufixo de derivação
  («decantação» → decant-), o vocabulário do corpus inteiro, os lemas e o filtro de sentido pela Decisions
  («decantar» entra; «a tão decantada» fica fora, desmarcada). 530 + 49 testes passando; falta conferir na tela e
  medir numa pesquisa real.
- **10/11/2026 · 1.5.000 medida («decantação»)** — a família pelo radical levou os 2 trechos de «decantar» à canônica
  (11 → 13) sem homônimos; mas o dossiê não os usou. Proposta: a nota «formas da mesma família» no sentido, como a das
  expressões irmãs (seção 7.23).
- **10/11/2026 · 1.5.001** — a nota «formas da mesma família na base» no sentido: a forma que só muda de classe é a
  mesma ideia; a prefixada é da família, com a diferença dita (seção 7.24). 531 testes passando; falta medir.
- **11/11/2026 · medição da 1.5.001** — a nota chega ao sentido, mas o dossiê cita só T1 e T6: deixa de lado
  «decantar» (T5, T7) e também trechos de «decantação» (T4, T9, T12). Falta diagnosticar a seletividade do dossiê
  (seção 7.25).
- **11/11/2026 · diagnóstico** — o dossiê tomou a definição da locução «decantação de saberes» (T1) pela do termo e
  leu a base por essa lente. Proposta da 1.5.002: a nota das locuções no sentido e a regra 4 «do termo» (seção 7.26).
- **11/11/2026 · 1.5.002** — a nota «locuções do termo na base» no sentido e a regra 4 do dossiê «do termo» (seção
  7.27). 532 testes passando; falta medir.
- **11/11/2026 · 1.5.003** — o card «Sentido» abre a aba Canônica: o texto de base, as notas e quem o lê. O Grafo e
  os leitores «só de base» ficam como achados para a melhoria do Sentido (seção 7.28).
- **11/11/2026 · medição da 1.5.002** — o dossiê cita 10 de 12 trechos (antes, 2), com a definição geral. Achados: os
  trechos de «depuração» entram como usos do termo, e o gênero «O *decantação*» continua errado (seção 7.29).
- **11/11/2026 · 1.5.004** — as abas sem material ficam esmaecidas na barra, com o motivo: fora de foco, etapa que
  falhou ou vazia (seção 7.30).
- **11/11/2026 · diagnóstico** — os trechos de sinônimo chegam ao modelo sem aviso, e o exemplo do prompt traz «O
  *{termo}*» no masculino. Proposta da 1.5.005: a nota dos trechos pelos sinônimos e o artigo pelo corpus (seção 7.31).
- **11/11/2026 · 1.5.005** — a nota «trechos pelos sinônimos na base», os Contextos só do termo e o artigo pelo corpus,
  com a correção final (seção 7.32). 536 testes passando; falta medir.
- **11/11/2026 · 1.5.006** — os trechos de «depuração» abaixo do corte: o trecho com o próprio termo vai para o núcleo,
  a régua da nota conta a aplicação do conceito a um caso e o título do termo sobe ao corte (seção 7.33). 537 testes
  passando; falta medir.
- **11/11/2026 · medição da 1.5.006** — «depuração» (`20261111-005152-cbdbd7`): os cinco trechos entram na base,
  todos no núcleo, com notas de 4,5 a 7,0, e o duplismo vira contexto de uso. Ficam por ver o título no plural e as
  listas de Sinonímia (seção 7.34).
- **11/11/2026 · 1.5.007** — o título flexionado («Depurações.») e a lista «Sinonímia:»/«Antonímia:» com o termo sobem
  ao corte; as enumerações seguem fora (seção 7.35). 538 testes passando; falta medir.
- **11/11/2026 · auditoria** — «decantação» (`20261111-005928-4c32fb`): os trechos de «depuração» ficam abaixo do corte
  porque a pergunta da nota não diz que a palavra é outro nome do termo. Proposta da 1.5.008: a pergunta com a palavra
  do sinônimo (seção 7.36).
- **11/11/2026 · 1.5.008** — a pergunta da nota do trecho de sinônimo diz a palavra dele e que ela vale como outro nome
  do termo; no outro sentido, é menção (seção 7.37). 539 testes passando; falta medir.
- **11/11/2026 · medição da 1.5.008** — «decantação» (`20261111-073812-fac32a`): os trechos de «depuração» entram e a
  canônica vai de 15 a 87 trechos. Mas entra ruído de «seleção», e o dossiê segue citando 2 trechos, porque a nota dos
  sinônimos o faz deixá-los de fora. Proposta da 1.5.009: o sentido conferido antes da nota e a nota reescrita
  (seção 7.38).
- **11/11/2026 · 1.5.012** — auditoria estrutural e otimizações arquiteturais (Etapas 1 a 6 + Fase 2 + hermenêutica das relações):
  1. Separação de pontuação explicativa contínua `s{i}` na Base de Entrada e classificação de aspectos `a{i}` só na Base Canônica (`funnel.tag_aspects`), reduzindo 25% do tempo de espera na Decisions API em conceitos amplos (`consciência`: 66s → 50s).
  2. Prompt Prefix Caching da OpenAI com prefixo invariante em `prompts.CANON_SYSTEM` (`cachedTokens`: 0 → 21.879 em `consciência`).
  3. Classificação ontológica generalista pelo *genus proximum* do Sentido (`sentido.infer_natureza`), filtro determinístico de negação em `analogias_antagonicos` e guarda de não-regressão na revisão (`review.py`), eliminando o colapso do card.
  4. Hermenêutica rigorosa das Relações (`prompts.DOSSIE_TASK` e `review.GOALS`): proibição da declaração rasa de conceitos conexos como meros «sinônimos» nas Relações do Dossiê, exigindo a explicitação do vínculo estrutural específico.
  5. 547 testes passando; medição real e juiz cego registrados em `reports/medicao_pos_auditoria_2026-11-11/README.md`.
- **11/11/2026 · 1.5.013** — segunda auditoria geral (prompts, modelos/esforços default e gargalos de síntese):
  1. **Desbloqueio do Dossiê (`prompts.DOSSIE_TASK` e `run_concept.dedupe_into`)**: instrução explícita de cobertura ampla de todos os eixos temáticos da base canônica com múltiplos `[T#]` complementares por item; `dedupe_into` passa a deduplicar apenas entre as seções internas do próprio Dossiê, sem cortar itens cujos títulos coincidam com cards da aba Interrelações.
  2. **Hermenêutica centralizada e sem exemplos casuísticos (`prompts.CANON_SYSTEM`, `MODULES`, `ANALOGIAS_BLOCKS`, `review.SYSTEM`)**: as 3 regras hermenêuticas da Conscienciologia (não-sinonímia a priori, continência/analogia entre essência e atributo/veículo, e locução composta como caso particular) ficam no tronco invariante `CANON_SYSTEM`, aproveitando o Prompt Caching e limpando exemplos casuísticos.
  3. **Correção do «Sentido estreito» na raiz (`corpus_sense.py` e `acepcao.py`)**: `_def_head` só prioriza cabeçalho `Definição.`/`Definologia.` quando o título do verbete é o próprio termo ou flexão dele (impedindo que verbetes compostos como «Decantação de Saberes» tomem o topo do sentido de «decantação»); `acepcao.SYSTEM` veta subdividir aplicações ou locuções do mesmo processo em acepções distintas.
  4. **Revisão do Orquestrador em paralelo e mais enxuta (`review.py`, `config.py`, `settings.ts`)**: refações (`todo`) executadas em paralelo via `ms.ContextPool`; `MAX_REDO` reduzido de `5` para `3`; `orchestratorEffort` padrão ajustado para `"low"` em `gpt-6.1-terra`.
  5. **Reequilíbrio de esforço dos cards conceituais (`steps.py`) e limpeza de `associations.py`**: cards conceituais que leem a base canônica (`concept=True` em `_module_payload` e `_analogias_payload`) operam em esforço `"medium"` por padrão, mantendo os cards puramente lexicais da Terminologia em `"low"`; removida a nota automática de `rootSynonyms` do corpo de `termos_associados`; atualizada `sentido.synonym_note` com a diretriz explícita de inclusão nas Características, Relações e Fenômenos. 549 testes passando.
- **11/11/2026 · medição da 1.5.013 (`reurbex` `20261111-150055-e30b34` e `decantação` `20261111-150333-86da80`)**:
  - **`reurbex` (`1.5.012` → `1.5.013`)**: tempo de parede caiu **20%** (`198 s → 158 s`); tempo da revisão do Orquestrador caiu **44%** (`90,0 s → 50,7 s`); cards refeitos caíram de `4` para `2` (`0` apontados); `cachedTokens` subiu de `0` para **`8.216`**; o Dossiê saltou de `5.005` para **`8.142` caracteres (+63%)** e de `15` para **`43` trechos `[T#]` distintos citados (+187%)**; `analogias_atributos` deixou de sair vazio (`175` chars, aprovado de 1ª) e `termos_associados` foi aprovado de 1ª sem falso-positivo de rodapé.
  - **`decantação` (`1.5.011` → `1.5.013`)**: concluída em `112 s` (`US$ 0,083`, `3.502` `cachedTokens`); `corpusSense` não foi sequestrado pelo verbete composto *Decantação de Saberes*; o Dossiê subiu de `~3.200` para **`4.898` caracteres (+53%)**, cobrindo saberes (`[T1]`), parapatologias (`[T19]`), autodecantação paragenética (`[T4]`), contrapensene (`[T14]`), paracérebro (`[T36]`), holopensene/materpensene (`[T17]`), emoções/sentimentos elevados (`[T26]`) e relações interconscienciais (`[T23, T24]`), sem nenhuma declaração indevida de «sinônimo» nas Relações.
- **11/11/2026 · 1.5.014** — fechamento das pendências do «Sentido a melhorar», palavra partida no corpus e determinismo de teste:
  1. **Sentido de apoio por traços/aplicações (`corpus_sense.sense_text`)**: quando nenhum parágrafo define o termo isolado (`definers == 0`, como em `decantação`), `sense_text` fornece até 2 parágrafos de `more` (`trait=True`, explicitude $\ge 4$), evitando que os leitores de base (`Nota dos parágrafos`, `Repetidos`, `Semântica`, `Termos Associados` e `Grafo`) rodem sem nenhum contexto.
  2. **Sentido completo no Grafo (`run_side.py` e `graph.py`)**: `start_graph_final` passa `corpusSense` e `sense` ao snapshot do Grafo, e `build_graph` lê `corpus_sense.sense_text(res.get("corpusSense"))`.
  3. **Natureza ontológica sem definição prévia (`sentido.infer_natureza`)**: quando `sense_text` está vazio ou sem cópula, infere a natureza pelo próprio termo quando morfologicamente inequívoco (`decantação`, `autodecantação`, `Paradireitologia` → `processo`; `cosmoeticidade` → `qualidade`).
  4. **Palavra partida na origem (`textutil._word_pat`)**: `term_regexes` tolera espaço ou hífen acidental após prefixos produtivos seguidos de radical $\ge 6$ letras (reconhecendo `«de puração»` em *Catarse Cosmoética* como `depuração` em `contains_term` e `own_term`).
  5. **Determinismo de `test_orchestrator.py::test_pesquisa_segue_o_diretor`**: `DirectorMS` ignora chamadas secundárias de `rare.semantic` (`use_rag=False`), eliminando a condição de corrida entre threads. 550 testes passando.
