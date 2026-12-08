# STATUS — pendências vigentes

O registro único do que falta. Origem: a auditoria estratégica de 06/12/2026, fechada em 07/12 (os achados ainda
abertos são os itens daqui; o documento está em [`historico/`](historico/auditoria-estrategica-2026-12-06.md), com os
planos e auditorias anteriores).

**Regras.** Cada item tem um critério verificável. Ele só sai daqui com o commit que cumpre o critério. Um achado
novo entra aqui como item, não como documento de auditoria. Enquanto houver item **P0** aberto, não se encomenda
auditoria nova nem se abre frente nova de produto.

Prioridade: **P0** protege o que existe, **P1** consolida, **P2** evolui.

## Abertos

| # | P | Item | Critério de pronto |
| :-- | :-- | :-- | :-- |
| 1 | P0 | CI verde em `main`. Pronto: `.github/workflows/checks.yml` (o ruff confere também `tools` e `scripts`), que passa num clone limpo sem MainServer (06/12: 777 testes do backend e 138 da tela). Falta: o dono conferir na aba Actions do GitHub (repositório privado) | `.github/workflows/checks.yml` verde em 5 pushes seguidos |
| 18 | P2 | *Golden set* editorial anotado pelo dono. Pronto: o arquivo [`benchmarks/golden.json`](../benchmarks/golden.json) com os 13 termos do banco e a conferência `benchmark.py golden`, com teste. Falta: o dono anotar os trechos de cada termo e a CI (item 1) rodar a conferência | termos anotados no `golden.json` e `benchmark.py golden` na CI contra eles |
| 22 | P2 | Classificação dos blocos pelo melhor pedaço do parágrafo (*max-pooling*), não pela média: rota no MainServer e uso em `ficha.py` (plano da base semântica, 2.1) | `benchmark.py compare` antes e depois: cobertura da canônica e notas dos blocos iguais ou maiores, menos trechos na «fronteira» |
| 23 | P2 | Piloto do `text-embedding-3-large` (1536 dimensões) em `ec` e `dac` contra o índice atual (plano da base semântica, Fase 3) | comparação registrada (calibração dos escores e `benchmark.py compare` em 5 termos) e decisão do dono sobre reindexar as 17 obras |
| 24 | P2 | Um construtor só para a base de entrada: hoje `run_lexical` forma a de um termo e `run_multi.form_entrada` a de cada conceito de vários, e a paridade da regra 9 do `DECISOES.md` é intenção, não fato. Unificar muda o que entra na canônica. Medido em 07/12 (Recin e Reurbex, Paradireito e Cosmoética, Proéxis e Tenepes): faltava ao conceito a etapa semântica do termo sozinho, agora em `run_multi.concept_semantic`. Falta: o vetor semântico e a pergunta da nota diferem dos do termo sozinho (o mesmo parágrafo muda ~0,4 de nota), e num termo muito frequente (Cosmoética) cada caminho lê outro recorte da léxica | `benchmark.py compare` em 3 consultas de vários conceitos antes e depois, com as diferenças da canônica explicadas, e decisão do dono |
| 25 | P1 | O glossário lido direto do disco do MainServer: `glossary.py` abre `thesaurus/config.GLOSSARY_PATH` (`D:\APPS\SIMPLE\MainServer\data\glossary\…`), contra a regra 1 do `DECISOES.md` | o glossário vem por uma rota do MainServer (em `mainserver_contrato.json`), ou o dono registra a exceção na regra 1 |
| 26 | P1 | Duas escritas não atômicas: `durations.py` e `thesaurus/hyphen.py` gravam com `write_text` direto, e uma queda no meio deixa o JSON truncado | as duas gravam pelo caminho atômico de `storage.py`, com teste |
| 27 | P2 | A Porteira tem três telas de confirmação (`TermChoice.tsx`: `RelationChoice`, `TermOrbit`, `TermTree`), e a regra 11 diz «confirmar numa tela só» | o dono decide: a regra passa a descrever as três formas, ou elas viram uma |
| 28 | P2 | Duplicações: `card_units` e `group_members` em `cards.py` e `tematica.py`; `JobId` em 4 arquivos de rotas; `_connection`, `clear_all` e `remove_research` quase iguais em `bot/ontology.py` e `tec/catalog.py`; dois registros chamados `CARDS` (`cards.py`, `arranjos.py`) | uma definição de cada (o segundo `CARDS` com outro nome) e a suíte verde |
| 29 | P2 | Ciclo de imports: `cards → research` virou só tipo (`TYPE_CHECKING`), mas `report_docx ↔ megacons` continua (com import dentro de função), e o tamanho do ciclo (47 módulos em 06/12) não foi medido de novo | o tamanho do ciclo medido e registrado aqui; `report_docx ↔ megacons` sem a aresta de volta |
| 30 | P2 | Histórico de versões em comentário: 211 marcas `1.x.yyy` no backend e 151 na tela (194 e 158 em 06/12); o `AGENTS.md` proíbe novas, mas nada confere | catraca como a do `noqa: BLE001`: um teste com o teto, que só pode baixar |
| 31 | P2 | Os limiares da conferência (0,70 de apoio, margem 0,10) nunca foram calibrados; a ferramenta existe (`benchmark.py calibrate`) e espera amostras anotadas pelo dono | amostras anotadas, `calibrate` com validação separada e os limiares escolhidos registrados no `config.py` |
| 32 | P2 | Duas perguntas da auditoria sem resposta: o teto de custo por pesquisa (perfil Padrão) que vira alerta no Relatório; e se a numeração 1.7.0xx significa algo ou vira tag git de release | as duas respondidas pelo dono e registradas no `DECISOES.md` ou no `PIPELINE.md` |

## Fechados

| # | Item | Commit |
| :-- | :-- | :-- |
| — | Suíte do backend verde (5 falhas) e `ruff` sem erros (4 F401) | `824bd7f` |
| — | ADR 0001: os 5 módulos fora das categorias decididos (emenda de 06/12/2026) | `824bd7f` |
| — | BOT desligado no padrão até a sua ADR | `824bd7f` |
| — | `rare.py` sem chamada ao MainServer por fora do cliente (`ms._session`), com teste-guardião | Onda 1, parte 2 |
| — | `npm run check` verde (2 erros de `react-hooks/set-state-in-effect` na Porteira) | Onda 1, parte 2 |
| — | Planos e auditorias substituídos movidos para `historico/` | Onda 1, parte 2 |
| — | Uma única pasta canônica: `Deep-v4` (o `Deep-v3` foi arquivado fora de `D:\APPS\SIMPLE` pelo dono, 06/12) | — |
| — | `PIPELINE.md` na 1.7.032, com a seção 9 (status de BOT, TEC, Taxonomia, Busca Corpus e motor da Porteira) | Onda 1, parte 2 |
| — | Vocabulário a evitar nos textos visíveis da UI e do .docx (os valores da API, `"diretor"` e `"dossie"`, ficam: os resultados salvos os usam) | Onda 1, parte 3 |
| — | ADR 0001 com os padrões vigentes dos tetos; ADR 0002 marcada como em parte substituída pela 0005 | Onda 1, parte 3 |
| — | `bloco.on()` e `blocos_run.on()` (sempre verdadeiros) removidos | Onda 1, parte 3 |
| — | ESLint sem avisos (o BOT usava ajustes antigos no envio: dependências do `useCallback`) | Onda 1, parte 3 |
| — | Catraca de `noqa: BLE001` e testes das rotas sem cobertura | Onda 1, parte 3 |
| 6 | BOT, TEC e Taxonomia decididos: ADR 0006 (BOT à parte), 0007 (TEC opcional, desligado), 0008 (Taxonomia no lugar da Taxologia) | Onda 2, parte 1 |
| 7 | «Grupo taxonômico» e «base da conversa» no `CONTEXT.md`, código e prompts renomeados | Onda 2, parte 1 |
| 11 | `prompts.py` (reexportação) removido: imports diretos de `prompts_common`, `prompts_cards` e `prompts_multi`; `proposition_pilot.py` saiu do app para `backend/tools/` (só `scripts/evolucao.py` o usa). `graphPrefetch` não é morto: um perfil dos Ajustes, o card Grafo e as rotas do grafo o leem | Onda 2, parte 2 |
| 14 | Teste de `POST /api/research/{id}/inventario/tecnicas` (e a rota deixa de alimentar o TEC com o catálogo desligado) | Onda 2, parte 2 |
| 13 | Testes que procuravam texto no código (`inspect.getsource`, contagem de linhas) trocados por testes de comportamento (`tests/test_fiacao_comportamento.py`, pesquisa offline com espiões); o *golden* da Porteira falha sem o Thesaurus. Ficam os guardiões que leem o código de propósito: ADR 0001, catraca de erros, defasagem do registro e contrato dos Ajustes | Onda 2, parte 3 |
| 10 | Erros engolidos: `noqa: BLE001` de 253 para 145 no app (teto da catraca baixado), 0 no caminho crítico. Falha do serviço (`mainserver.SERVICE_ERRORS`) vira aviso; defeito vai ao log como erro (`log.exception`) e, no caminho crítico, aos avisos do resultado. Ficam os que repassam o erro de um *future* já registrado. Os *fakes* dos testes passaram a simular a queda do serviço com `MainServerError`, e os de assinatura velha (que o `except Exception` escondia) foram corrigidos | Onda 2, parte 4 |
| 8 | `corpus_gate`: as 22 leituras do corpus passam pela porta, com a categoria da ADR 0001 na chamada (`corpus_gate.conteudo.occurrences(...)`); cada categoria só expõe as leituras que a regra permite; `test_arquitetura_bases.py` falha com leitura por fora da porta (inclui `ms.llm(rag=True)`). Fica de fora o cliente de contagens do tesauro local (`thesaurus.service._corpus`), com o seu próprio guardião | Onda 2, parte 5 |
| 9 | Contrato tipado do resultado: `app/contrato.py` (`TypedDict`) é a fonte de `frontend/src/lib/resultado.gerado.ts` (os ~54 tipos do resultado saíram de `types.ts` escritos à mão), com teste de defasagem e conferência da pesquisa offline contra `ResearchResult`. A conferência achou ~40 chaves que o backend gravava sem estar nos tipos da tela (proveniência, uso do LLM, glossário, `ratingStatus`…) e a Etimologia, que não tem o `label` de um card: agora declaradas | Onda 2, parte 6 |
| 16 | Padrões mudados sem registro em 05/12, decididos pelo dono: `showcaseMode` volta a `"canon"` (backend e tela); `comparisonTables=False` e `cardsBlocos=["nenhum"]` confirmados. Registrados em `PIPELINE.md` §8 | Onda 2, parte 7 |
| 19 | Nome de modelo só em `config.py`: os fixos (Decisions, síntese, blocos da ficha, referência) saíram de `arranjos`, `ficha`, `graph`, `mainserver`, do .docx e dos scripts; a tela lê `lib/modelos.gerado.ts`, gerado do config. Registro dos prompts: `inventario`, `taxonomia` e `relation_helpers` entraram nas famílias de `usage.PROMPT_VERSIONS`. Guardião: `tests/test_modelos_no_config.py` | Onda 2, parte 8 |
| 20 | Contrato do MainServer: `backend/tests/fixtures/mainserver_contrato.json` com as 15 rotas chamadas (as do Thesaurus incluídas), um pedido de exemplo e os campos lidos de cada resposta; `tests/test_mainserver_contrato.py` acusa rota fora do contrato e, com o servidor no ar, confere os campos (as duas pagas com `DEEPRESEARCH_CONTRATO_PAGO=1`). Conferido no ar em 06/12/2026 | Onda 2, parte 9 |
| 2 | *Hook* `.githooks/pre-push` com os portões da CI (ruff, pytest e `npm run check`), ativado com `git config core.hooksPath .githooks` | Onda 3, parte 1 |
| 5 | Padrão de commit e protocolo das sessões de IA em `AGENTS.md` (vocabulário, regras do código, pronto, commits, revisão), lido pelo `CLAUDE.md` | Onda 3, parte 1 |
| 21 | Plano da base semântica encerrado pelo dono: 2.1 vira o item 22 e a Fase 3 o item 23; o resgate dos blocos fracos (2.2) é descartado por contrariar a ADR 0001; o plano foi para `historico/` | Onda 3, parte 1 |
| — | Auditoria estratégica de 06/12 fechada: cada achado conferido no código; os resolvidos estão acima, os abertos viraram os itens 25 a 32, e o documento foi para `historico/` | — |
