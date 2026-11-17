# 0003 — Porteira: um plano só, por conceito, com triagem dos candidatos

**Data:** 17/11/2026 · **Estado:** aceita (etapas 1 a 5 feitas, 1.5.038)

## Contexto

A Porteira faz duas coisas de natureza diferente:

1. **Entender o que estudar** — a intenção, os conceitos, a acepção. Só a pessoa confirma.
2. **Montar os termos de busca** — variantes, família, sinônimos. Trabalho técnico, que o sistema faz melhor.

Hoje a segunda ocupa a tela (as órbitas) e a primeira fica num canto (a acepção). A análise de 17/11 achou:

- **O anel das variantes não é escolha.** O funil sempre lê as formas do núcleo (`run_lexical.form_items`, grupo
  `nucleo`); marcar não acrescenta nada, só desmarcar tira (`fieldOff`). Na porteira em Auto o mesmo anel tem outro
  efeito: as marcadas entram por OU na consulta principal (`steps.chosen_query`).
- **Família e campo não passam por filtro de sentido.** A família do Thesaurus entra como «mesmo sentido» sem
  pergunta; só os lemas que o corpus conhece e o Thesaurus não conhece são conferidos (`radical.check_sense`). O corte
  de ruído é só de frequência (≥ 5× os documentos do termo e ≥ 300): pega o comum demais, não o sem relação.
- **O funil já filtra o trecho.** Todo parágrafo da base de entrada recebe a nota da Decisions, venha da forma que
  vier, e cada camada auxiliar tem teto na canônica (`LAYER_SHARE`). A forma ruim custa perguntas pagas, a cota da
  camada e sinônimos ruins nos cards — raramente chega à canônica.
- **Cada entrada segue um caminho.** Termo isolado: órbitas em 3 passos e 3 anéis. Relação e «cada conceito»: sem
  órbitas; a IA escolhe os sinônimos de cada parte durante a pesquisa (`run_multi`). Pergunta: leitura da IA e, se
  não for relação, órbitas. Três modos da porteira (grafia, variantes, auto) × três escopos (perguntar, campo,
  literal), até oito telas.

## Decisão

**Uma consulta, qualquer que seja a forma, vira um plano com N conceitos; cada conceito ganha o seu campo pela mesma
função; a pessoa confirma o que estudar, não monta a busca.**

1. **Entender (uma chamada, sempre).** Grafia e plano da consulta (tipo, conceitos, moldura, perguntas). Termo
   isolado é um plano com um conceito, sem LLM.
2. **Expandir (por conceito, a mesma função).** Candidatos (Thesaurus: núcleo, família, vizinhança; radical;
   glossário; sinônimos da IA) → filtro de frequência (zero ocorrência, ruído) → **triagem na Decisions**, uma
   passada por conceito, cada pergunta com um trecho do corpus do candidato e o sentido do termo (acepção):
   - **mesmo** — o mesmo conceito (grafia, flexão, sigla, sinônimo): núcleo da busca;
   - **vizinho** — outro conceito útil ao estudo (tipo, parte, derivado, causa, contraponto): apoio no funil;
   - **fora** — outro assunto, homônimo, palavra comum: nem aparece;
   - **incerto** (sem trecho ou sem resposta) — vai como apoio: o funil ainda filtra o trecho.
   As flexões do termo são «mesmo» sem pergunta.
3. **Confirmar (uma tela).** «Vamos estudar: X, na acepção Y»; «também buscando:» só os termos mesmo e vizinho que
   não são flexões, cada um removível; uma chave «só o termo / a ideia». Relação: uma linha por conceito e a moldura.
   Pergunta: o mesmo, com as perguntas. As órbitas viram visualização opcional («ver o campo»).

**Contrato com a pesquisa:** `conceitos[i] = {cabeça, acepção, núcleo, apoio, fora}`. A pesquisa não pede sinônimos
de novo quando a porteira os deu, em nenhum modo.

**Ficam** as ambiguidades que só a pessoa resolve: termo ausente com equivalentes, «frase junta ou separada?» e a
acepção. **Saem** a porteira em Auto (semântica e lista próprias) e os três passos das órbitas (viram uma chave).

## Etapas

1. **Triagem em sombra** — `triagem.py`, chamada no `term-field` com a IA; o resultado vai na resposta (`triage`) e
   no log, sem mudar a tela nem a busca. Serve para medir a concordância com os anéis atuais.
2. **Medição** — as 3 consultas de referência (`scripts/benchmark.py`) antes de qualquer mudança no funil.
3. **Tela nova** no lugar das órbitas, para o termo isolado, lendo a triagem.
4. **Mesma função** para relação, «cada conceito» e pergunta; contrato por conceito na pesquisa.
5. **Limpeza** — porteira em Auto, passos das órbitas, código sem uso.

## Leituras da triagem (17/11, 1.5.031 → 1.5.034)

**1ª rodada (1.5.031, tudo perguntado, um trecho por candidato).** Barata (0,4–1 s), acertava homônimos («decantada»,
«recinto», «cerebral»), mas: punha «conscienciologia» e «anticosmoeticologia» fora; dividia as flexões de um lema
(«proexológicos» mesmo × «proexológico» vizinho); fazia de «autoproéxis» e «maxiproexologia» o mesmo conceito;
perguntava o plural do núcleo («tarefas energéticas pessoais» vizinho); e um trecho só enganava («depuração» lida na
depuração das espécies). No radical, a mesma forma mudava de classe de uma rodada para outra.

**Ajustes (1.5.032).**
- **contido** — o candidato que contém o termo ou uma forma do núcleo em palavras inteiras («sua programação
  existencial», «consecução da programação existencial»): a busca do termo já o traz; não se pergunta nem se mostra.
- **flexão do núcleo** — também numa locução, palavra por palavra: «mesmo» sem pergunta.
- **família do Thesaurus** — «vizinho» por regra (derivação nunca é sinônimo).
- **radical** — reaproveita o sentido já conferido (`radical.check_sense`: same → vizinho, other → fora,
  unknown → incerto), sem pergunta nova.
- **dois trechos** por candidato: primeiro o que traz o termo junto, depois o mais característico.

A pergunta fica só onde há dúvida real: a vizinhança do Thesaurus e os sinônimos da IA.

**2ª rodada (1.5.032, obras padrão, 7 termos).** 174 candidatos → **27 perguntas** (antes, 165), 1 a 6 por termo.
mesmo 29 · vizinho 133 · contido 6 · fora 6 · incerto 0.

| termo | fora | contido | sinônimos/vizinhança «mesmo» |
|---|---|---|---|
| proéxis | — | 5 | epopeia autobiográfica |
| decantação | decantada, decantare | — | depuração, extração |
| cosmoética | cosmoetificador (radical) | — | moral cósmica, moral cósmica multidimensional |
| tenepes | — | 1 | técnica / prática interassistencial |
| paracérebro | matriz | — | cérebro extrafísico, ultressência consciencial, locus da megalopsiquia, núcleo do holopensene |
| recin | recinto | — | renovação íntima, autorrenovação, renovação cerebral |
| consciência | autoconscienciometrológico (radical) | — | você, ser pensante, personalidade, princípio consciencial |

**Conferência do radical (1.5.033).** Os dois «fora» errados da 2ª rodada vinham da conferência do radical
(`radical.check_sense`), não da triagem, e por duas causas — não por falta de trecho:
- **a pergunta exigia «o mesmo significado, só em outra classe»**, e o derivado legítimo não passava
  («silêncio cosmoetificador»: o que torna cosmoético);
- **o trecho não continha a palavra**: a busca acha a forma também pelos metadados do parágrafo, e
  «autoconscienciometrológico» era julgado por «primeiro sentido.».

Agora a conferência lê até dois trechos que trazem a forma no texto (o primeiro com o termo junto; sem nenhum, a
forma fica «não conferida») e pergunta pelo **campo de ideia**: «ignore a grafia e a etimologia; o significado
pertence ao mesmo campo de ideia do termo (a ação, quem a faz, o que a produz, a sua falta, o seu estudo)?». Uma
redação intermediária («formada a partir da mesma ideia… com sufixo») aprovava o homônimo pela grafia («decantada»,
exaltada). Medida em 7 casos conhecidos, a redação final acertou todos; nas 8 consultas seguintes: homônimos fora
(decantada, decantare, recinto) e derivados dentro (cosmoetificador, autoconscienciometrológico, interassistencialmente,
amparo, desamparo, amparagogia…). A leitura de dois trechos fica em `radical.snippets`, usada também pela triagem.
Isto já melhora a porteira atual: a forma do radical que começava desmarcada por engano agora começa marcada.

**Estabilidade e ruído (1.5.034).**
- **Veredito pelas probabilidades**, não pela escolha seca: a Decisions devolve a probabilidade de cada opção, e entre
  «mesmo» e «vizinho» perto de meio a meio a escolha virava de uma rodada para outra («personalidade», «extração»).
  Agora: «fora» só com p ≥ 0,5 (é a única classe que tira a forma da busca); «mesmo» só com p ≥ 0,6; o resto é
  «vizinho» (fica na busca, como apoio). Em 3 rodadas com respostas novas (cache desligado), 5 termos e 22 formas
  perguntadas: nenhuma mudou de classe. As probabilidades vão na resposta (`probs`), para medir.
- **Corte de ruído antes da pergunta** (o mesmo da tela: ≥ 5× os documentos do termo e ≥ 300) e **palavra comum da
  língua** (`rerank.common_words`, só nas palavras soltas da vizinhança e dos sinônimos): «fora» sem pergunta, listadas
  em `noise`. Saem «você» (consciência), «extração» e «seleção» (decantação); ficam «personalidade», «ego», «matriz»,
  «reciclagem», «depuração».

## Medição (etapa 2, 17/11)

`scripts/benchmark.py run <rótulo> --porteira todos|triagem` passa cada termo pelo `term-field` (com a IA, cache
ligado, os mesmos candidatos nas duas rodadas) e manda à pesquisa o que a porteira mandaria: todos os sinônimos, ou
sem as formas «fora» da triagem (`fieldOff`). Sem `triage` na resposta (backend antigo), a rodada «triagem» para.

Nas 3 consultas de referência a triagem **não muda o funil**:
- **Proéxis** (31 candidatos, 2 perguntas, 0,3 s) e **Cosmoética** (25, 3, 0,4 s): nenhuma forma «fora». O campo
  delas é o do Thesaurus, já curado: mesmo 3/5, vizinho 23/20, contido 5/0.
- **Holomemória** (21, 4, 0,7 s): «fora» memória (ruído: 350 documentos × 66), memorando e comemoração (homônimos).
  As três são do radical, camada que o funil só lê quando a tela a manda (`familyForms`); a pesquisa sem porteira não
  as lê, e a tela atual já as começa desmarcadas (ruído e sentido «other»).

A rodada «todos» (`benchmarks/p-todos`) fica como linha de base do funil atual: 275–316 s, 3,1–4,5 milhões de tokens de
entrada por termo. **Leitura:** nos termos bem cobertos pelo Thesaurus, a triagem não poupa o funil, porque não há o que
cortar; o ganho dela é na tela (decidir menos e com sentido) e nos termos de campo pouco curado (decantação,
consciência, recin: a 2ª rodada acima), onde corta homônimos e palavras comuns. A medição do funil para esses fica na
etapa 3, com a tela nova mandando núcleo e apoio.

## Tela nova (etapa 3, 1.5.036)

O termo isolado (`FieldChoice`) abre numa tela só (`porteira/ConceptConfirm.tsx`): o termo e a acepção, a chave
«a ideia» / «só o termo» e «também buscando:» em dois grupos de pílulas removíveis — **o mesmo conceito** (formas do
núcleo que não são flexão e os «mesmo» da triagem) e **conceitos vizinhos** (o resto, «incerto» incluído). Flexões e
«contido» não aparecem. «ver os deixados de fora (n)» lista o que está fora da busca com o porquê (frequente demais,
homônimo, fora do assunto, tirado por você), e um toque devolve. «ver o campo» abre as órbitas com o mesmo estado (é
o mesmo `useOrbit`), e «voltar ao resumo» volta.

- **Começa fora só o «fora»** da triagem (`concept.triageOff`); o radical «não conferido» passa a ir como apoio. Sem a
  triagem (IA fora do ar), vale a regra anterior.
- **Contrato inalterado:** a tela manda o que o passo «Campo Semântico» das órbitas mandava (`fieldForms`,
  `familyForms`, `fieldOff`). «mesmo» e «vizinho» só agrupam; o «mesmo» no núcleo da busca é a etapa 4.
- A porteira em Auto e o `TermChoice` continuam nas órbitas até as etapas 4 e 5.
- Conferido no navegador com Holomemória: memória (ruído), memorando e comemoração (homônimos) em «deixados de fora»;
  o envio levou `fieldOff` = essas três.

## Mesma função para todas as entradas (etapa 4, 1.5.037)

**Na pesquisa (4a).** Cada conceito de uma relação ou de «cada conceito» passa pela triagem
(`triagem.concept_field`), com a intenção do plano como sentido: os sinônimos da IA e a Família e a Vizinhança do
Thesaurus. O que sair «fora» deixa de ser lido no funil daquele conceito (`MultiSteps.concept_off`: o `fieldOff` da
porteira mais o «fora» dele); o registro vai em `result.conceptField`. Uma chamada à Decisions por conceito, em
paralelo, no mesmo futuro dos sinônimos; sem a Decisions, o conceito segue como antes.

**Contrato por conceito.** `concepts: [{termo, acepcao, apoio, fora}]` no pedido. O conceito que chega assim usa o que
a pessoa confirmou (apoio = os sinônimos da IA que ficaram; fora = tudo o que ficou fora da busca, de qualquer
camada), sem pedir sinônimos nem triar de novo; o que não chega passa pela 4a.

**Na porteira (4b).** Relação, «cada conceito» e a leitura da IA de uma relação, com «a ideia», abrem
`porteira/ConceptsConfirm`: um bloco por conceito (o `term-field` com a IA, em paralelo), com a acepção, o resumo do
que entra e, aberto, os mesmos grupos da etapa 3. O botão funciona desde o início; o conceito que não carregou vai sem
contrato. A pergunta sobre um conceito abre a tela da etapa 3 (antes, as órbitas).

**Conferência.** Na porteira, «Paradireito e Cosmoética» (cada um): o envio levou `concepts` com o apoio de cada um e
nenhum «fora». Na pesquisa, a triagem de cada conceito: Paradireito, Cosmoética e Recin, nada fora; Consciência, «você»;
Decantação, «sedimentação» (o sentido químico). Como na etapa 2, nos termos bem curados a triagem não muda o funil; por
isso não rodei o benchmark de «Paradireito e Cosmoética» (sairia igual).

**Fica para depois.** O «mesmo» no núcleo da busca (a soma por OU na consulta principal) muda o funil e pede medição
com termos de campo pouco curado antes.

## Limpeza (etapa 5, 1.5.038)

**Saiu a porteira em Auto**, ponta a ponta: `speller.auto_terms` e as auxiliares dele, o campo `searchTerms` do pedido
e `steps.chosen_query`; no frontend, `TermSetChoice`, `AutoOrbitChoice`, `pickSet` e o estado `choice.auto`. O
backend ainda aceita `porteiraMode: "auto"` (Ajustes antigos, «Refazer» de pesquisa salva) e o trata como
«variantes»; os Ajustes salvos com «auto» passam a «variantes» ao carregar. Os relatórios antigos seguem mostrando a
porteira e os termos escolhidos.

**Saíram os três passos das órbitas.** As órbitas são só «ver o campo», a partir da tela de resumo, e seguem a chave
dela (a ideia: os três anéis; só o termo: o núcleo). A Família sem os sinônimos é tirar o anel dos sinônimos. Saíram
também `resolveDefaultStep`, a navegação por setas, o botão «Ficar na Família Léxica» do aviso de ruído, a prop
`simple` (virou o comportamento único) e o `core` da resposta, que só o Auto lia.

**Conferência.** No navegador: Decantação (resumo → órbitas sem seletor → resumo), uma pergunta de relação («Como a
tenepes ajuda na proéxis?»: a confirmação por conceito, com `concepts` no envio) e uma pergunta sobre um conceito
(«Para que serve a cosmoética no dia a dia?»: a tela de resumo com a leitura da IA).

## Consequências

- A pessoa decide menos e o que decide muda o resultado; o que é automático (flexões) não aparece como escolha.
- Uma passada a mais na Decisions por conceito (dezenas de perguntas, < 2 s); em troca, menos formas inúteis no
  funil (milhares de perguntas por pesquisa).
- A acepção passa a pesar mais: ela orienta a triagem.
- Risco: a Decisions errar em neologismos. Mitigação: trecho do corpus na pergunta, «incerto» vai como apoio, e o
  painel «editar» devolve qualquer forma.
- A leitura da triagem é **leitura da língua** (ADR 0001): os trechos vão só à Decisions, para a decisão sobre o
  vocabulário; nada chega a card, tela ou citação.
