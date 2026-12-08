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
| 23 | P2 | Piloto do `text-embedding-3-large` (1536 dimensões) em `ec` e `dac` contra o índice atual (plano da base semântica, Fase 3) | comparação registrada (calibração dos escores e `benchmark.py compare` em 5 termos) e decisão do dono sobre reindexar as 17 obras |
| 31 | P2 | Os limiares da conferência (0,70 de apoio, margem 0,10) nunca foram calibrados; a ferramenta existe (`benchmark.py calibrate`) e espera amostras anotadas pelo dono | amostras anotadas, `calibrate` com validação separada e os limiares escolhidos registrados no `config.py` |

## Fechados

| # | Item | Commit |
| :-- | :-- | :-- |
| 22 | Fechado sem fazer, por obsoleto (decisão do dono em 08/12): o *max-pooling* trocaria a média dos vetores no pré-filtro de blocos da ficha (`ficha(blocos=True, k_vet)`), mas a pesquisa não usa esse caminho desde que os blocos passaram ao LLM (`blocos_llm`, que lê o trecho inteiro); a 1ª etapa (`run_ficha`) não lê vetores. Os outros usos da média (a diversidade do funil e o centróide da consulta semântica) comparam parágrafo com parágrafo, e a busca semântica do MainServer já é por pedaço. O caminho morto saiu: `K_VET`, `prototipos`, `vetores` e as perguntas `b`, `t` e `s` da ficha, com `tools/ficha_avaliar.py` e os testes dele | — |
| 24 | Cada conceito de «cada um» é buscado e avaliado como seria sozinho (regra 9 do `DECISOES.md`, decisão do dono em 08/12: calcular o sentido pelo corpus de cada conceito). Ele busca a mesma consulta, com as variantes do Thesaurus (`ResearchRun.term_query`). Tem o seu sentido pelo corpus (`concept_corpus_sense`, só sem verbete homônimo) e é avaliado com a pergunta do termo sozinho (`concept_rate_input`); os candidatos do sentido seguem a ordem das obras, não a de chegada das buscas. Medido em 08/12 (`benchmarks/comparacao_item24-antes__item24-depois3.md`), nos 6 conceitos de Recin e Reurbex, Paradireito e Cosmoética e Proéxis e Tenepes: a nota do mesmo parágrafo é igual à do termo sozinho (diferença 0,00, antes ~0,4). Os parágrafos da léxica são os mesmos; o que difere na base de entrada vem só da semântica. A canônica do termo sozinho está quase toda na do conceito (Cosmoética 195 → 371 de 400, Reurbex e Tenepes inteiras). Custo: +13 a 26% por consulta | — |
| 32 | As duas perguntas da auditoria respondidas pelo dono em 08/12: sem teto de custo por pesquisa (regra 3 do `DECISOES.md`); a numeração 1.x.yyy é contador interno, sem tag de release (regra 25) | — |
| 27 | A Porteira mostra uma tela por consulta, em três formas conforme a entrada (`RelationChoice`, `TermOrbit`, `TermTree` de reserva): decisão do dono em 08/12, a regra 11 do `DECISOES.md` passa a descrevê-las | — |
| 28 | Duplicações desfeitas: `card_units` e `group_members` só em `cards.py`; `JobId` em `routes_common.py`; a conexão, `clear_all` e `remove_research` do BOT e do TEC em `sqlite_db.Banco`; as receitas dos arranjos passam a se chamar `arranjos.RECEITAS` | — |
| 29 | `megacons` não importa mais `report_docx` (o `render_item` foi para `report_docx_item.py`), e `report_docx` importa `megacons` no topo. O maior ciclo, medido por `tests/test_ciclo_imports.py` (imports do topo e de dentro de funções, sem os só de tipo), tem 17 módulos em 08/12 (32 contando os só de tipo); o teste é uma catraca com esse teto e proíbe a volta de `megacons → report_docx` e `cards → research` | — |
| 30 | Catraca das marcas de versão `1.x.yyy`: `tests/test_ratchet_versoes.py`, com teto de 216 no `backend/app` e 159 no `frontend/src` (08/12) | — |
| 25 | O tipo da entrada do glossário vem do campo `kind` de `/api/cons/termo_contexto`; `glossary.py` não abre mais o disco do MainServer, e o campo entrou em `mainserver_contrato.json` | — |
| 26 | `durations.py` e `thesaurus/hyphen.py` gravam por `storage.write_text_atomic`; teste em `test_durations.py` | — |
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
