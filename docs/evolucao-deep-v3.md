# Evolução do Deep-v3

## Linha de base

O checkout usado foi `7a9b1d162e1d7a4d6bbe945864d7f42ae9d15579`, com frontend `1.7.029` e backend
`1.7.021`. A leitura seguiu o README, o CONTEXT e as decisões sobre base e blocos em `docs/adr`.
As pesquisas do Caderno continuam organizadas por subpergunta.

| Controle | Configuração de referência |
| --- | --- |
| Escopo padrão do BOT | `ec_wv`, `lo`, `dac` |
| Modelos padrão | `gpt-6-luna` para seções, `gpt-6.1-terra` para raciocínio |
| Mini-Funil | 18 ou 36 candidatos antes de expandir, 12 ou 24 trechos finais |
| Pesquisa profunda | Base de entrada até 1.000 trechos por obra e 6.000 no total. Base canônica até 400 por conceito. |
| Cache | LLM local com retenção padrão de 60 dias. O modo de cache acompanha a pesquisa. |
| Proveniência | Obras e impressão digital do catálogo por pesquisa quando gravadas. Revisão do corpus explícita quando conhecida. |
| Contrato no MainServer | `GET /api/lexical/sources`, `GET /api/lexical/paragraphs`, `GET /api/semantic/indexes`, `POST /api/lexical/occurrences`, `POST /api/semantic/overview`. |
| Prompts desta entrega | Memória derivada `bot-ontology/2`, resposta do BOT `bot/2`, Técnicas `tecnicas/1` e TEC opcional `tec/1`. |

O MainServer na porta 8000 recusou a conexão durante a verificação. O checkout irmão descreve o contrato de
manifestos. As revisões dos índices ativos ficaram sem confirmação. Os 12 testes rápidos da referência passaram
em uma cópia temporária do commit original. Antes das alterações no frontend, passaram 115 testes e o build.

A importação antiga, repetida duas vezes em SQLite temporário, contou 409 itens conferidos e 4 parciais.
O conjunto original continha 435 itens em 11 pesquisas. A importação corrigida observou os estados abaixo
em duas reconstruções independentes com as mesmas entradas.

| Identificador da pesquisa | Conferida | Desconhecida | Indisponível | Parcial |
| --- | ---: | ---: | ---: | ---: |
| 20261122-205646-8f5118 | 0 | 22 | 0 | 0 |
| 20261122-210920-cde9c9 | 0 | 26 | 0 | 0 |
| 20261122-234443-534938 | 0 | 60 | 0 | 0 |
| 20261123-000746-562e22 | 0 | 14 | 0 | 0 |
| 20261123-000746-be3545 | 90 | 0 | 11 | 2 |
| 20261123-000917-4ab683 | 75 | 0 | 5 | 1 |
| 20261123-001729-aca068 | 0 | 8 | 0 | 0 |
| 20261123-001729-cc3fd7 | 75 | 0 | 5 | 1 |
| 20261123-003518-fc5d78 | 0 | 11 | 0 | 0 |
| 20261123-004040-8bb1ce | 0 | 11 | 0 | 0 |
| 20261123-083336-045b1d | 17 | 0 | 1 | 0 |
| Total | 257 | 152 | 22 | 4 |

Ao todo o novo índice derivado tem cinco pares de conceito e acepção, 257 itens elegíveis e 219 relações candidatas.
O método de verificação fica preenchido nos itens novos que passam pela conferência. Os itens históricos sem essa
informação conservam o campo vazio. O apoio do BOT é reconferido contra os trechos efetivamente apresentados.

Os casos reais congelados para o replay editorial continuam em `backend/tests/fixtures/editorial`. Os casos de
distinção de acepção, comparação entre códigos e lacuna sobre maxiproéxis preservam consultas, fontes e decisões
gravadas. Eles exercitam o Caderno. A medição do Mini-Funil exige capturas próprias e anotação de ideias.

## Reprodução e operação

```powershell
python scripts/evolucao.py memoria
Set-Location backend
python -m pytest -q -rs
python -m ruff check app tests
Set-Location ../frontend
npm.cmd run check
npm.cmd run build
```

Em uma execução offline no Windows, `TestClient` precisa de socket de loopback para o próprio loop de eventos.
Use `MAINSERVER_URL=http://127.0.0.1:1` numa sessão de validação para evitar chamadas reais aos modelos.
Os testes que exigem MainServer são pulados nessa configuração. O custo externo da validação offline é US$ 0.
Na entrega, passaram 700 testes de backend e 116 testes de frontend. Foram pulados os nove casos de backend
que exigem o MainServer. Os 31 casos da rodada de regressão passaram no checkout final. Ruff e build passaram.
O lint do frontend conservou o aviso preexistente de dependência de `setStyle` em `OpenBotView.tsx`.

- A opção **Reindexar** do BOT reconstrói o SQLite temporário, verifica integridade e chaves estrangeiras e publica
  a base fechada. O destino padrão é `data/ontology-v2.sqlite3`. Uma reindexação guarda a versão ativa em
  `ontology-v2.sqlite3.previous`. Para recuperar uma versão anterior, pare o backend, preserve a base atual,
  restaure a cópia `.previous` e confira `GET /api/bot/ontology/stats`. Para voltar ao código anterior, use a
  revisão anterior com seu banco legado `data/ontology.sqlite3`. O índice v2 pode ser refeito dos relatórios.
- No **Caderno**, **Começar levantamento** lê um lote da pesquisa salva. Cada lote é confirmado separadamente.
  Depois da interrupção, a próxima ação retoma o primeiro lote pendente. A seção do Word usa o inventário salvo
  e suas citações levam ao excerto preservado. `DEEPRESEARCH_INVENTORY_MAX_SECONDS` controla o tempo acumulado e
  `DEEPRESEARCH_INVENTORY_MAX_USD` controla a admissão de novos lotes por estimativa. O limite em dólares é uma
  estimativa de aplicação. O Relatório da Pesquisa conserva a contabilidade das tentativas.
- **Sinalizar problema** vincula a frase e sua evidência ao pedido original do BOT. A revisão local usa
  `GET /api/bot/editorial` e `PATCH /api/bot/editorial/{id}`. O parecer aprovado registra o caso de regressão,
  preservando a versão original e o histórico de pareceres. A equipe usa o caso para corrigir e verificar nova
  pesquisa. A aprovação do parecer, por si só, não reescreve resultados.
- **Integridade por obra**, em Corpus, mostra registros legíveis, páginas desconhecidas e disponibilidade
  do índice vetorial. `GET /api/corpus/integridade` aceita `afterId` e `researchId` para examinar páginas
  adicionais e confrontar citações salvas. O painel da citação mostra o texto salvo quando a posição atual diverge.
- **Comparar pesquisas salvas**, no Caderno, usa obra, posição, revisão quando conhecida e texto da evidência.
  A numeração local das citações pode mudar entre as execuções. O resultado mantém links aos dois documentos.

## Avaliação experimental

`run_mini_funnel` aceita `retrieval="lexica"`, `"semantica"`, `"atual"`, `"fusao"` e `"aspecto"`.
A opção `audit` registra as listas por origem, a fusão, a triagem e os tetos de candidatos e resultados. A variante
por aspecto usa os termos de foco e a acepção quando fornecida. Em comparações, fixe `candidate_budget` e
`result_limit` para todas as variantes da pergunta. O BOT mantém a fusão de referência no uso normal.

`python scripts/evolucao.py recuperacao captura.json` calcula cobertura anotada, precisão no top 10 e o primeiro
estágio de perda. Cada caso precisa ter `id`, `modality`, `split`, `type`, `concepts`, `sources`,
`ideas` (mapa de uma ideia para alternativas `obra:parágrafo`) e `runs` (lista por variante). Cada execução
fornece `retrieval` (listas por origem), `fusion`, `screened`, `written`, `candidateLimit`,
`finalLimit`, `cache`, `ms`, `calls`, `tokens` e `costUsd`. Os dados do BOT e da pesquisa profunda
ficam em modalidades independentes. O avaliador rejeita cruzamento de conceitos e passagens entre partições e
orçamentos desiguais por pergunta. A anotação de paráfrases equivalentes cabe à revisão de domínio.

`python scripts/evolucao.py proposicoes captura.json` avalia proposições e vetores previamente capturados.
O piloto aceita apenas extrações de apoio integral e revisão idêntica à do corpus. O ranking volta aos
parágrafos de origem e mantém o escopo. O caso sintético verifica a exclusão de uma proposição que troca
uma possibilidade atribuída por causalidade. O piloto fica fora do índice de produção.

O inventário implementa Técnicas sobre os trechos guardados, com sinais de técnica que independem da nota geral,
e registra limites, exclusões, trechos examinados e pendentes. TEC é opcional na mesma chamada e seus rótulos
têm excerto próprio. A comparação com e sem TEC exige o mesmo conjunto congelado e avaliação de revisores.
A extensão para Definologia depende do aceite de cobertura e inclusões indevidas de Técnicas.

Permanecem pendentes a anotação dos casos reservados, o orçamento para chamadas reais, os critérios de promoção
e a avaliação de usabilidade com pesquisadores. A suíte offline verifica comportamento e regressões. As métricas
do piloto ainda não sustentam uma comparação de qualidade, custo ou latência com o corpus ativo.
