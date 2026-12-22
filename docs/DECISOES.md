# Decisões vigentes

As regras de arquitetura que valem hoje: o que o sistema nunca deve fazer, com o motivo e o teste que o garante. O
*como* fica em [`PIPELINE.md`](PIPELINE.md); a história de cada decisão, em [`historico/adr/`](historico/adr/) e no git.

Os grupos mantêm o número da ADR de origem, porque o código cita «ADR 0001», «ADR 0005» etc.

**Como usar.** Uma decisão nova entra aqui como item: a regra, o porquê e o guardião. Mudar uma regra é decisão do
dono. *Sem guardião* quer dizer que nada falha se a regra for quebrada: é ali que a revisão precisa olhar.

## Princípios

1. **O MainServer é o único cliente de corpus e de IA.** O backend não lê arquivo do corpus, não chama provedor de
   IA direto e não reimplementa o que o MainServer já faz.
   *Por quê:* um lugar só para índices, modelos, custo e cache; o DeepResearch é o orquestrador.
   *Guardião:* `test_mainserver_contrato.py` (as rotas chamadas e os campos lidos), `test_arquitetura_bases.py` (as
   leituras do corpus e, em `test_nenhum_cliente_de_rede_ou_de_ia_fora_do_mainserver`, o cliente de rede ou de
   provedor de IA importado fora do `mainserver.py`).
2. **Decisions para perguntas fechadas, LLM para redação.** Notas, escolhas e sim/não vão à Decisions; o texto, ao
   LLM.
   *Por quê:* a Decisions cobra só a entrada, responde centenas de perguntas sobre a mesma entrada e devolve
   probabilidades, que viram cortes calibrados.
   *Sem guardião.*
3. **O padrão é barato; o caro é opcional.** Blocos, Relações Interdisciplinares, Tabelas comparativas e Catálogo
   TEC vêm desligados. Ligar é escolha do usuário, nos Ajustes ou por variável de ambiente.
   Não há teto de custo por pesquisa nem alerta de custo no Relatório (decisão do dono, 08/12/2026): o custo se
   controla pelo que vem desligado no padrão.
   *Por quê:* a busca na web e os blocos são a maior parte do custo e do tempo; a pesquisa padrão entrega as bases,
   as vitrines e as abas do termo.
   *Guardião:* `test_decisoes_guardioes.py` (blocos, Relações Interdisciplinares, Tabelas comparativas e TEC),
   `test_settings_contract.py` (os padrões da tela iguais aos do backend).

## 0001 · Bases e leitura do corpus

4. **Três bases, nessa ordem.** A base canônica sai só da base de entrada; cada base temática, só da canônica. A nota
   e o aspecto de cada trecho são dados uma vez, na base de entrada.
   *Por quê:* antes, cards buscavam no corpus por conta própria, com notas em escalas diferentes e trechos fora da
   canônica.
   *Guardião:* `test_bases.py`.
5. **O [T#] é sempre o da canônica.** Um card sem o trecho de que precisa fica sem ele; a saída é refazer a pesquisa.
   *Por quê:* toda citação tem de abrir o trecho certo, na tela e no Word.
   *Guardião:* `test_bases.py` (o banco selado recusa trecho de fora).
6. **Quatro modos de ler o corpus.**
   - *Conteúdo:* o que um card redige, mostra ou cita.
   - *Língua:* formas, contagens, posições e juízo de sinônimos. Nunca entrega trecho a card, tela ou citação.
   - *Apoio:* o entorno ou o verbete inteiro de um trecho que já está na canônica. Não cria trecho nem [T#].
   - *Consulta livre:* ferramentas fora da pesquisa (Busca Corpus, Modo BOT), que não gravam nada nela.

   *Por quê:* a fronteira é de propósito, não de origem: trazer conteúdo «como vocabulário» viola a regra.
7. **Uma porta só.** Toda leitura do corpus pelo cliente do MainServer passa por `backend/app/corpus_gate.py`, que só
   expõe a cada categoria as leituras que ela permite. A exceção é o cliente de contagens do Thesaurus local
   (`thesaurus.service._corpus`): leitura da língua, com a lista dos módulos que o usam no mesmo guardião. O Mini-Funil
   do BOT usa a porta de conteúdo, que tem as leituras de que ele precisa; o que o separa da pesquisa são as regras 20 e 22.
   Um módulo novo que lê o corpus é decisão do dono.
   *Por quê:* a regra 6 só vale se a categoria estiver na chamada, e não num comentário.
   *Guardião:* `test_arquitetura_bases.py`.
8. **Os limites das bases são do usuário**, nos Ajustes (padrões em `config.DEFAULTS`). O Orquestrador nunca decide o
   tamanho nem o corte.
   *Por quê:* a mesma consulta dá as mesmas bases, e o custo fica previsível.
   *Guardião:* `test_decisoes_guardioes.py` (o diretor do Orquestrador não tem tamanho nem corte no esquema, e o que manda além
   das lentes é ignorado).
9. **Vários conceitos.** Cada conceito tem a sua base de entrada e a cota inteira da canônica; a canônica da consulta
   é a união. Um trecho que serve a mais de um conceito tem um [T#] só e a marca de todos.
   Em «cada um», cada conceito é buscado e avaliado como seria sozinho: a mesma consulta léxica (com as variantes),
   o seu sentido pelo corpus quando não tem verbete homônimo, e a pergunta das notas do termo sozinho. Na base de entrada,
   os parágrafos que cada obra traz além dos do termo têm um construtor: o termo e cada conceito montam o seu
   `PlanoEntrada` (formas, camadas, sinônimos, a busca semântica do termo raro) e leem cada obra por
   `extras_da_obra` (`run_lexical`), que dá as notas no lote da obra. O resto segue em dois caminhos: a léxica do
   termo em `run_lexical.fetch`, e a do conceito, a etapa semântica dele (`concept_semantic`) e a junção
   (`merge_concept_candidates`) em `run_multi.form_entrada`. Só a locução pesquisada sozinha tem as expressões
   irmãs, e só o conceito tem os trechos dele na semântica da consulta inteira (STATUS item 50).
   *Por quê:* comparar conceitos exige que cada um seja pesquisado como seria sozinho.
   *Guardião:* `test_bases.py` (um número, as marcas de todos), `test_conceito.py` (o mesmo formato nos dois
   caminhos), `test_fiacao_comportamento.py` (as formas entram nos dois caminhos; a pergunta das notas e a consulta
   do conceito são as do termo sozinho), `test_plano_entrada.py` (o termo e cada conceito passam por
   `extras_da_obra`; a semântica do conceito raro é lida por obra,
   sem repetir texto, com os padrões da consulta dele, mesmo sem forma nenhuma).
10. **Exceção aceita:** as Vitrines independentes (`showcaseMode="independent"`, opção nos Ajustes e padrão da Busca
    Corpus) fazem busca própria. Mostram verbetes e pensatas e não citam [T#].
    *Guardião:* `test_arquitetura_bases.py`, `test_showcase.py`.
29. **As fontes são as do catálogo léxico do MainServer** (`/api/lexical/sources`: `sources[].indexId`,
    `documents[].metadata`, `corpusFingerprint`), lido por `mainserver.lexical_catalog` e descrito por `fontes.py`.
    Toda chamada léxica confere os IDs antes de sair (`mainserver.check_sources`) e as rotas respondem 422 com o
    motivo (`fontes.SelecaoFontes`). Há três casos, distintos: *todas* de propósito (lista vazia nas contagens e no
    Thesaurus), *nenhuma* de propósito (`__none__`, a pesquisa só com o glossário) e *inválida* (vazia onde a fonte é
    obrigatória, ID fora do catálogo ou fonte retirada). Os documentos só de inventário não entram no seletor. Os IDs
    antigos de correspondência clara trocam-se pelos oficiais uma vez (`fontes.LEGADO`, nas preferências da tela e
    nas conversas do BOT); a pesquisa salva guarda os IDs e as posições com que foi feita. A data de 1ª publicação
    fica em `config.SOURCE_EDITIONS`; a edição pesquisada, no catálogo.
    *Por quê:* o MainServer aceita em silêncio um ID desconhecido nas ocorrências (o `ec` antigo dava zero trechos
    com o total do corpus inteiro e um cursor): sem a conferência, a aba sai vazia com um número falso.
    *Guardião:* `test_corpus_oficial.py`, `test_rotas_http.py`.
30. **Seleção independente das fontes da Enciclopédia.** O catálogo oferece Enciclopédia - Seleta WV (`ecwv`, EC-WV)
    e Enciclopédia - Todos autores (`ec-all`, EC-ALL), compilada da Verbetoteca e com os verbetes de Waldo Vieira
    retirados. O bloco Enciclopédia permite marcar cada fonte ou ambas. A Léxica e a Semântica consultam as
    fontes selecionadas.
    O verbete reúne os parágrafos por `metadata.entry_id`, dentro da obra. `metadata.kind` identifica a seção.
    A leitura de apoio recupera as seções da mesma obra pelo índice do corpus, preservando a identidade da citação.
    Os IDs `ec` e `ec_authors` continuam legados e pedem nova seleção.
    *Por quê:* os acervos foram separados e podem ser consultados juntos, preservando a origem de cada trecho.
    *Guardião:* `test_corpus_oficial.py`, `test_showcase.py`, `test_bot_phase2.py`.
31. **Posição só vale na revisão.** O `corpusFingerprint` vai à proveniência da pesquisa e às chaves dos caches que
    guardam posições (vetores, totais, contagens do Thesaurus, Clusters); o derivado que guarda posições, de outra
    revisão, fica indisponível até ser refeito. O ID nativo do trecho é `data.id` na busca booleana e `recordId` nos parágrafos; o
    entorno de uma citação só abre se a obra e a revisão conferem e, quando a citação tem ID nativo, se o parágrafo
    daquela posição tem o mesmo; sem revisão, não abre. A revisão atual que decide isso é confirmada no MainServer
    (`mainserver.confirmed_fingerprint`), não tirada do catálogo em cache: o entorno a confere antes e depois da
    leitura, e o tesauro e as leituras internas aceitam uma confirmação de até 5 s. O texto citado continua à vista. As citações da pesquisa, do
    levantamento e do BOT levam a revisão em que foram lidas (`corpusRevision`). O tesauro (`data/thesaurus.json`)
    guarda a revisão em que foi construído (`meta.corpusFingerprint`). Com outra, segue em uso, com o motivo em
    `meta.outdated` e um aviso na pesquisa (`service.aviso`), até `scripts/build_thesaurus.py` (decisão do dono em
    21/12/2026).
    *Por quê:* `row` e `paragraph` mudam quando o corpus muda; o [T#] não pode abrir outro texto. O tesauro guarda
    formas, não posições, e as contagens nas obras escolhidas são refeitas a cada consulta: desligá-lo tirava as
    variantes e os sinônimos de todas as pesquisas quando uma obra entrava no corpus.
    *Guardião:* `test_corpus_context.py`, `test_corpus_oficial.py`, `test_thesaurus.py`.
32. **Sem índice semântico, a recuperação semântica pula sem travar.** O inventário (`/api/semantic/indexes`) é
    consultado antes; com zero índices, a pesquisa não pede overview, vetores nem o embedding da consulta, a etapa
    termina com o motivo e a proveniência marca `semanticUnavailable`. A léxica e o BOT seguem; a pesquisa só
    semântica responde 409 e o BOT só semântico avisa.
    *Por quê:* o corpus oficial ainda não tem índice semântico; cada chamada falharia ou voltaria vazia.
    *Guardião:* `test_corpus_oficial.py`.

## 0003 · Porteira

11. **Plano único para qualquer entrada.** Termo, relação ou pergunta: entender a consulta numa chamada, expandir cada
    conceito pela mesma função, com triagem na Decisions (mesmo, vizinho, fora, incerto), e confirmar numa tela só por
    consulta, com um clique. A forma da tela depende da entrada (`TermChoice.tsx`): vários conceitos, relação ou
    leituras sugeridas pela IA em `RelationChoice`; um termo em `TermOrbit`; e `TermTree` como caminho de reserva,
    quando a leitura da IA não chega ou os Ajustes não perguntam o que estudar. Ajustar variantes e sinônimos é
    opcional, a pedido. A pessoa confirma o que estudar; não monta a busca.
    *Por quê:* antes eram até oito telas em sequência, e a escolha nas órbitas mudava pouco ou nada na busca. O que a
    regra limita é o número de passos, não o de componentes.
    *Guardião:* `test_triagem.py`, `test_porteira_golden.py`.
12. **Contrato por conceito:** `{termo, acepção, apoio, família, fora}` (a família só a Busca Corpus lê). A pesquisa não pede sinônimos de novo quando a
    porteira os deu. A triagem é leitura da língua.
    *Por quê:* o que a pessoa confirmou é o que a pesquisa usa.
    *Guardião:* `test_term_field.py::test_sinonimos_da_porteira_valem` e
    `::test_sinonimos_de_cada_conceito_uma_vez_para_todos` (os sinônimos da porteira valem, sem novo pedido),
    `test_porteira_corpus.py` (a Busca Corpus aplica o campo de cada conceito),
    `test_arquitetura_bases.py` (a triagem na categoria língua).

    **A família é a do termo com o prefixo dele (decisão do dono em 21/12/2026).** A forma ou expressão da família que
    não contém o radical do termo com o prefixo («ressoma», «soma» e «Macrossoma Idiota» em «dessoma») entra na triagem
    como «relacionado»: começa desmarcada, e a pessoa pode incluí-la. O oposto que contém o radical («anticosmoética»)
    continua marcado. A locução não passa por esta regra.
    *Por quê:* em 100 termos sorteados, 44% das formas da família que iam à busca eram de outro conceito. Em 100 termos
    fora do ajuste, a regra tira 71% delas e perde 4% das boas; a pergunta à IA tirava mais, com 12% de perda ou mais.
    *Guardião:* `test_radicais.py::test_da_familia_separa_a_familia_do_termo_da_palavra_sem_o_prefixo`,
    `test_triagem.py::test_forma_so_da_palavra_sem_o_prefixo_comeca_desmarcada`.

## 0004 + 0005 · Blocos

Opcionais e desligados no padrão (regra 3). Quando ligados:

13. **Bloco, card, arranjo.** O bloco é a unidade de produção, cache e conferência, com fronteira declarada. O card é
    uma receita de blocos; a síntese dele só cita os [T#] desses blocos. O arranjo (abas, Caderno) é uma lista de
    cards. O registro dos cards (`cards.py`) é a fonte que a tela e o Caderno leem.
    *Por quê:* uma regra ou correção vale no bloco, e todo card que o usa a recebe; mudar um card de aba é
    configuração.
    *Guardião:* `test_cards_registro.py`, `test_arranjos.py`.
14. **Os blocos leem a canônica só pela ficha do trecho** (`ficha.py`). Uma passada classifica cada trecho; cada bloco
    redige com a base que a ficha lhe dá.
    *Por quê:* antes, o mesmo trecho era julgado em até cinco rodadas.
    *Guardião:* `test_ficha.py` (a passada), `test_bloco.py::test_bases_pela_ficha_so_com_T_e_relevancia_e_no_teto` e
    `::test_ficha_pontua_os_relacionais_na_primeira_etapa` (a base de cada bloco sai da ficha),
    `test_arquitetura_bases.py` (`bloco`, `blocos_run` e `ficha` não leem o corpus).
15. **A conferência segue os blocos.** Sempre que há blocos, a conferência roda: sustentação das citações,
    repetição, fronteira e portão, com o bloco reprovado refeito uma vez. Não é Ajuste da tela. Vazio é melhor que
    fraco.
    *Por quê:* é a única camada que impede um item de chegar à tela com uma citação que não o sustenta.
    *Guardião:* `test_arranjos.py`, `test_auditoria_integral.py`, `test_settings_contract.py` (não há Ajuste que a desligue).
16. **O Orquestrador só dá lentes.** Não pula cards nem define tamanhos.
    *Por quê:* um plano só; o que roda é o que a pessoa pediu.
    *Guardião:* `test_orchestrator.py` (as lentes), `test_decisoes_guardioes.py` (nem card nem tamanho).

## 0002 + 0005 · Contrato e modelos

17. **Um contrato do resultado**, em `backend/app/contrato.py`, com a versão do esquema em `schema.VERSAO`. A tela lê
    `frontend/src/lib/resultado.gerado.ts`. Pesquisas de esquema anterior abrem só em leitura legada.
    *Por quê:* o backend e a tela divergiam em silêncio, com dezenas de chaves gravadas sem tipo na tela.
    *Guardião:* `test_contrato.py` (o contrato e o `resultado.gerado.ts` iguais),
    `test_api.py::test_old_research_can_be_read_but_not_regenerated` (o esquema anterior só em leitura).
18. **Nome de modelo só em `config.py`.** Os papéis de IA seguem três níveis escolhidos nos Ajustes (rápido,
    raciocínio, web). Os modelos calibrados por medição são fixos e não seguem os Ajustes: o da Decisions, o da
    síntese, o da 2ª etapa da ficha (`BLOCOS_MODEL`) e o rotulador das referências.
    *Por quê:* trocar um modelo calibrado muda os cortes medidos; trocá-lo é refazer a medição.
    *Guardião:* `test_modelos_no_config.py`, `test_settings_contract.py`.
19. **Relações Interdisciplinares:** opcionais, até 6 áreas, com busca na web.
    *Por quê:* eram de 50% a 70% do custo de cada pesquisa.
    *Guardião:* `test_decisoes_guardioes.py` (desligadas no padrão; um plano de 10 áreas vira 6 buscas).

## 0006 · Modo BOT

20. **Ferramenta à parte, de consulta livre.** A base que o Mini-Funil monta é a *base da conversa*, não uma
    canônica, e as respostas não são citáveis como a pesquisa.
    *Por quê:* evita uma terceira «canônica» concorrendo com a da pesquisa.
    *Guardião:* `test_bot_phase1.py`, `test_bot_phase2.py` (o comportamento do BOT).
21. **Ligado no padrão** (`DEEPRESEARCH_BOT_ENABLED=0` desliga as rotas e a tela). Ele só gasta IA quando se
    conversa com ele (decisão do dono, 12/12/2026).
    *Guardião:* `test_decisoes_guardioes.py` (sem a variável, as rotas existem; com 0, não).
22. **Só o modo aberto.** O BOT responde com o que o Mini-Funil acha no corpus a cada pergunta e não lê pesquisa
    salva: não há pesquisa nem Busca Corpus anexada, nem memória das pesquisas concluídas (a Ontologia Viva saiu).
    As conversas antigas sobre pesquisas anexadas ficam em `data/chats/`, fora da lista (decisão do dono, 13/12/2026).
    *Por quê:* um caminho só no turno; a memória só achava o termo idêntico, nunca lia as relações que gravava e
    trazia trechos que o Mini-Funil já acha; e o BOT deixa de depender do ciclo das pesquisas.
    *Guardião:* `test_decisoes_guardioes.py` (nenhum módulo de `app/bot/` lê pesquisa salva; a rota ignora a
    pesquisa anexada e a conversa nasce aberta).
28. **A conferência do BOT corta só o desvio e mantém a prosa limpa.** A frase citada sai se os trechos a
    contradizem ou não a sustentam de forma alguma (`sem_evidencia`); a parcial e a incerta ficam. A frase sem
    [T#] dentro de um parágrafo citado herda a citação mais próxima no mesmo parágrafo (seguinte ou anterior,
    permitindo pontes e fechamentos didáticos) e só sai se contradisser; transição, pergunta, abertura de lista
    e sugestão marcada («Para começar», «Exemplo hipotético») não são conferidas. Nuances de apoio em afirmações
    citadas (`parcial`, `incerto`, `unavailable`) e em definições sem citação própria (`sem_evidencia`) são
    gravadas em `verificationNotices` e exibidas de modo discreto na interface, sem poluir o texto corrido;
    frases de articulação didática sem `[T#]` dentro de parágrafo citado passam em lote único e só caem por
    contradição (atualizado em 16/12/2026).
    *Por quê:* escrita mais fluida e agradável, sem abrir mão da conferência nem esconder limitações de apoio.
    *Guardião:* `test_auditoria_integral.py` (a frase sem [T#] herda a citação no parágrafo e só cai se contradiz).
    Uma afirmação sem citação própria nem outra citação no mesmo parágrafo sai. A abertura de outro
    parágrafo não empresta evidência à anterior. A seção demarcada «### Contexto complementar» (permitida nos
    estilos não enciclopédicos) dispensa [T#], só sobrevive quando há base citada na resposta e tem cada frase
    verificada contra contradição ao corpus. A Porteira do BOT sugere termos, nunca evidências.
    Só trechos recuperados nas obras selecionadas chegam à redação como base (agrupados por obra).
    Cada frase que herda uma citação tem parecer próprio. A definição pedida exige fundamento próprio. Se apenas
    a relação com outro conceito tiver apoio, a redação explicita o limite e cita a relação. O BOT não consulta
    o tesauro na coesão, na leitura da pergunta nem nas variantes. As flexões das locuções continuam vindo do
    corpus.
    A resposta precisa de pelo menos uma afirmação com citação válida. Se a conferência falhar, cada frase
    afetada entra em `verificationNotices` (e, em falha total, a mensagem exibe o aviso de indisponibilidade).
    O acompanhamento usa só a base da resposta imediatamente anterior. Sem ela, avisa e encerra o turno.
    *Guardião:* `test_bot_grounded.py`.
    O juiz da comparação A/B é cego: recebe «Resposta X» e «Resposta Y» em ordem sorteada, sem dizer qual é o BOT, e
    o placar volta com os nomes (`test_bot_phase2.py`).

## 0007 · Catálogo TEC

23. **Produto opcional, desligado no padrão** (`DEEPRESEARCH_TEC_ENABLED=1`). Lê as pesquisas concluídas e não
    altera nada nelas. A aba TEC de cada pesquisa é da pesquisa e fica como está.
    *Por quê:* antes, toda pesquisa gravava no catálogo, e apagar uma pesquisa mexia nele.
    *Guardião:* `test_decisoes_guardioes.py` (sem a variável, as rotas não existem), `test_rotas_http.py` (desligado, o
    inventário não alimenta o catálogo), `test_tec_catalog.py`.

## 0008 · Taxonomia

24. **A Taxonomia substitui o bloco Taxologia.** Os agrupamentos dela são *grupos taxonômicos* (e subgrupos), não
    blocos. O aspecto `taxologia` dos trechos continua na nota da base de entrada.
    *Por quê:* dois caminhos diziam «que tipos o conceito tem», e a Taxonomia responde melhor.
    *Guardião:* `test_taxonomia.py`.

## Sem ADR · Versão do app

25. **A numeração 1.x.yyy é um contador interno.** O número em `backend/app/__init__.py` (`__version__`) e em
    `frontend/package.json` sobe com as mudanças e não vira tag git nem release. A história fica no git; o código não
    cita versões em comentário (`AGENTS.md`).
    *Por quê:* decisão do dono, 08/12/2026 (pergunta aberta da auditoria de 06/12).
    *Guardião:* `test_ratchet_versoes.py` (as marcas de versão em comentário só podem cair).

26. **Apoio integral a partir de 0,50, numa só pergunta (calibrado em 11/12/2026).** A conferência
    (`evidence.check_texts`, `choice` de 4 classes) aceita uma citação quando «integral» é a classe do topo com
    `P(integral) ≥ 0,50` (`SUPPORT_MIN`); as classes somam 1, então o topo já é a maioria, e só o empate exato fica
    «incerto». Não há faixa de dúvida nem segunda opinião. Veredito `"incerto"` nunca equivale a falha operacional
    (`"indisponivel"`): só erro de serviço ou recusa da API marcam apoio indisponível e conferência incompleta.
    *Por quê:* dois juízes de IA (um externo e o `REFERENCIA_MODEL`, 94% de concordância entre si, kappa 0,78)
    rotularam 200 afirmações de 14 pesquisas (`benchmarks/calibracao-31/`, `tools/apoio_juiz.py`). Entre 0,50 e 0,70
    eles deram «integral» a 93% a 95%; a segunda opinião antiga, nessa faixa, perdia 14 de 57 afirmações boas para
    barrar 1 ou 2. Nas 1.634 afirmações, o corte em 0,50 sobe o recall de 92% para 97% com a precisão em 98%.
    A regra anterior (corte 0,70 e segunda opinião entre 0,50 e 0,70, de 09/12/2026) fica no histórico do git.
    *Guardião:* `test_conferencia.py`, `test_editorial_replay.py`.

## Sem ADR · Leitura de várias palavras

27. **A locução do corpus é uma unidade (calibrado em 12/12/2026).** Uma frase de várias palavras fora do Thesaurus
    é lida pela coesão no **corpus todo** (`compound._cohesion`): os parágrafos com a frase **em qualquer das suas
    formas** (flexões e a preposição com ou sem artigo, `compound.unit_forms`) ÷ os parágrafos com as partes juntas.
    É locução com a coesão a partir de 0,45 (0,25 com «de/do/dos…» entre as palavras), ou, a partir de 0,15, se a
    frase aparece em 40 parágrafos ou mais ou se um termo do glossário a contém inteira (presunção de unidade). As
    obras marcadas dão só os números que a porteira mostra. A locução busca as suas formas na léxica, e a porteira a
    mostra como uma expressão, com as partes a um clique; separar é escolha da pessoa, ou um conector que ela digita.
    O termo do Thesaurus de várias palavras («bagulho energético») também é locução.
    **A locução não busca pedaços de si.** Nenhuma palavra solta dela nem derivada de uma palavra dela («recuperados»,
    «bagulhos») entra na busca, de nenhuma camada (`compound.is_fragment`, `LexicalSteps.unit_filter`). A Família da
    locução são expressões com ela inteira (`compound.locution_family`: um derivado do núcleo e o complemento em
    qualquer das suas formas, como «recuperar os cons» e «recuperação de megacons»), não o radical do núcleo. O campo
    semântico sai também dos trechos vizinhos pela busca vetorial que não trazem a expressão: a IA lê esses trechos,
    cada candidata é contada no corpus e passa pela triagem. A porteira sugere a busca Híbrida quando o Tipo é só
    léxico.
    *Por quê:* «recuperação de cons» nas obras de um usuário dava 18 de 182 parágrafos e virava «dois conceitos»; o
    corpus escreve mais «recuperação dos cons», e no corpus todo, com as formas, são 302 de 362. Medidas em
    `benchmarks/coesao.md`: as 25 locuções do Thesaurus ficam locução, e nenhum dos 30 pares de conceitos. A
    Família pelo radical da primeira palavra levava «recuperados» à busca, e trechos sobre bagulhos «recuperados» pela
    exteriorização de energias entravam na pesquisa da locução.
    *Guardião:* `test_cohesion.py`.

## Sem ADR · Sinônimos

33. **A seção de sinonímia propõe, não prova (decisão do dono em 21/12/2026).** A «Sinonimologia» (ou «Sinonímia») dos
    livros lista expressões relacionadas ao termo, e a «Antonimologia», termos divergentes: não são listas de sinônimos
    nem de antônimos. Um sinônimo só entra no Thesaurus, na porteira ou no card Sinonimologia se passa no teste de mesmo
    conceito. No Thesaurus e na porteira, o teste é a Decisions API (`equivalencia.julgar`: a relação do par nos dois
    sentidos, sem e com a definição, corte 0,45). O par entre 0,40 e 0,50 espera a pessoa, fora da busca; a forma frequente
    (300 parágrafos ou mais) espera também até 0,60, porque muda muito a busca. O sinônimo que só a IA propôs
    exige mais: nota de 0,60 (0,75 se a forma é frequente) e o «sim» de um segundo modelo (`propor.conferir`); o que não
    passa vira expressão relacionada. A decisão da
    pessoa (`data/thesaurus_decisoes_dono.txt`) prevalece sobre a IA. A expressão relacionada aparece na porteira
    desmarcada. Sem a Decisions, nada das seções entra.
    *Por quê:* da «Sinonímia» que o Thesaurus absorvia, a IA confirmou como sinônimos cerca de 3 em cada 10. Em 132 pares
    em que dois rótulos concordam (`benchmarks/sinonimos/referencia.tsv`), a pergunta acerta 124, com precisão de 98% e
    cobertura de 86%.
    *Guardião:* `test_thesaurus.py`, `test_triagem.py::test_expressao_de_secao_de_sinonimia_so_entra_julgada`.
