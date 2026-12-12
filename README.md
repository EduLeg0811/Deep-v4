# Deep Research · Conscienciologia

Pesquisa profunda de um termo no Corpus da Conscienciologia, com relatório final
("Caderno de Estudos") gerado no template Word fornecido.

## Como usar

Dê duplo clique no atalho **Cosmovisão** da área de trabalho, ou em **`Iniciar DeepResearch (silencioso).vbs`**: os
serviços sobem sem nenhuma janela e o navegador abre quando estão prontos. Uma falha aparece numa caixa de mensagem, e
o registro fica em `logs/iniciador.log`. Com console, use **`Iniciar DeepResearch.bat`** (ou `.\DeepResearch.ps1`).
O atalho se recria com `.\DeepResearch.ps1 -CreateShortcut`.

O inicializador:

1. reabre a instância ativa, se ela está registrada em `.run/` e roda o código atual;
2. reinicia o serviço cujo código mudou depois de ele subir (um `.py` do backend ou do MainServer, o `.env` do
   MainServer, ou o `package.json`/`vite.config.ts` da tela), inclusive um MainServer que já estava no ar na porta 8000;
3. libera a porta padrão ocupada por uma instância antiga deste app, reconhecida pela resposta HTTP (MainServer,
   backend ou tela), em vez de pular para outra porta; uma porta ocupada por outro programa continua intocada, e o
   serviço vai para a próxima livre;
4. instala as dependências na primeira execução (pip / npm);
5. espera os serviços responderem e abre o navegador.

`.\DeepResearch.ps1 -Restart` reinicia os três serviços mesmo sem código novo. Para encerrar os serviços iniciados por
este projeto, use **`Parar DeepResearch.bat`** ou `.\DeepResearch.ps1 -Stop`; um MainServer reaproveitado continua
rodando. Os logs ficam em `logs/`.

## Arquitetura

```
frontend/  (Vite 8 + React 19 + TS + Tailwind 4 + Motion)  :5190
   │  /api  (proxy)
backend/   (FastAPI — orquestrador)                         :8020
   │  HTTP
MainServer (D:\APPS\SIMPLE\MainServer — serviços prontos)   :8000
```

O backend **não reimplementa** nada que o MainServer já faz; usa:

| Para quê | Rota do MainServer |
| :-- | :-- |
| Glossário e sentido técnico rápido | `GET /api/cons/termo_contexto` |
| Busca léxica por obra (BM25, parágrafo completo, metadados), booleana e verbetes | `POST /api/lexical/occurrences`, `/api/lexical/search`, `/api/lexical/verbetes/search`, `/api/lexical/paragraphs` |
| Lista de obras e índices semânticos | `GET /api/lexical/sources`, `/api/semantic/indexes` |
| Vocabulário e contagens do corpus (Thesaurus) | `GET /api/lexical/vocab`, `POST /api/lexical/counts` |
| Busca semântica, vetores e embeddings | `POST /api/semantic/overview`, `/api/semantic/vectors`, `/api/semantic/embed` |
| Perguntas fechadas (notas, escolhas, sim/não), sem gerar texto | `POST /api/decisions` (OpenAI Decisions API) |
| Geração de texto (com busca na web ou nos arquivos, quando pedida) | `POST /api/llm` (OpenAI Responses API) |

**O contrato.** [`backend/tests/fixtures/mainserver_contrato.json`](backend/tests/fixtures/mainserver_contrato.json)
lista cada rota acima com um pedido de exemplo e os campos da resposta que o backend lê. O teste
`tests/test_mainserver_contrato.py` falha se o app chamar uma rota fora do contrato. Com o MainServer no ar, ele
chama cada rota e confere os campos. As duas rotas pagas (`/api/decisions`, `/api/llm`) só rodam com
`DEEPRESEARCH_CONTRATO_PAGO=1`. Ao passar a ler um campo novo do MainServer, acrescente-o ao contrato.

## Documentação

- **[`docs/PIPELINE.md`](docs/PIPELINE.md)** — o fluxo da pesquisa, do termo às abas: porteira, busca, base de
  entrada, base canônica, os blocos da Compreensão, as abas, o Caderno e os Ajustes. É o documento
  de referência.
- [`AGENTS.md`](AGENTS.md) — como trabalhar no repositório (regras do código, o que é «pronto», commits); o
  `CLAUDE.md` o importa. Ative os portões locais com `git config core.hooksPath .githooks`.
- [`CONTEXT.md`](CONTEXT.md) — o vocabulário do projeto (base de entrada, canônica, temática, bloco, card…).
- [`docs/STATUS.md`](docs/STATUS.md) — as pendências vigentes, cada uma com o seu critério de pronto.
- [`docs/DECISOES.md`](docs/DECISOES.md) — as decisões de arquitetura vigentes (ADRs 0001 a 0008, consolidadas).
- [`docs/catalogo_blocos.md`](docs/catalogo_blocos.md) — o contrato de cada bloco da Compreensão.
- [`docs/BASES_TEMATICAS.md`](docs/BASES_TEMATICAS.md) — a triagem dos blocos relacionais e das Relações
  Interdisciplinares.
- [`docs/historico/`](docs/historico/) — auditorias, planos e pilotos antigos, guardados só como registro (podem
  descrever o que já mudou).

## Custo e desempenho

- Resultados, `.docx` e grafo ficam em `reports/<id>/`, gravados de forma atômica.
- No máximo 2 pesquisas ao mesmo tempo (as demais ficam *na fila*) e 16 chamadas ao LLM em paralelo no backend.
- Respostas do LLM (`.cache/llm`, 60 dias) e da Decisions ficam em cache local: repetir a mesma pergunta não paga de novo
  (Ajustes › Respostas em cache).
- A Decisions tem um prazo total por chamada e por etapa, incluindo fila e tentativas. O modo rápido usa uma
  tentativa por lote. O normal repete uma vez se o erro for transitório e sobrar prazo. Respostas tardias com
  consumo informado aparecem no Relatório da pesquisa em uma linha própria.
- A busca pontua uma faixa inicial por obra e amplia a leitura quando a cobertura fica abaixo do alvo. A fila
  conserva os destaques e as definições explícitas que apareceram abaixo do topo.
- O custo de cada pesquisa (aba Relatório) soma o LLM, a Decisions, o grafo, as buscas na web (US$ 10 por mil) e o
  contexto longo, pelos preços de `backend/app/config.py` (`PRICES`). O painel da OpenAI soma tudo o que usa a mesma
  chave, inclusive outros apps.

Na Visão geral, a definição antecipada pode aparecer com uma citação enquanto os demais resultados são produzidos.
O histórico inclui pesquisas antigas em modo somente leitura, com acesso ao resultado original e ao Caderno salvo.

### Comparar pesquisas

```powershell
python scripts/benchmark.py run sem-previa --only Consciência "Paradireito e Cosmoética" "Personalidade antigargalo" --set earlyCore=false
python scripts/benchmark.py run com-previa --only Consciência "Paradireito e Cosmoética" "Personalidade antigargalo" --set earlyCore=true
python scripts/benchmark.py compare sem-previa com-previa
```

`run` chama a IA. `replay NOME CAMINHO [CAMINHO...]` calcula as métricas a partir de pesquisas salvas. Ambos aceitam
`--references` com um JSON por termo, por exemplo `{"Consciência":{"excerpts":[{"indexId":"ec","row":123}]}}`.
Use os identificadores dos parágrafos selecionados para a avaliação. O relatório compara tempo, custo por etapa,
cobertura da canônica e sustentação registrada pelo pipeline. `scripts/judge.py --what blocos` faz uma avaliação
adicional com as evidências de cada rodada.

O comando `replay` opera inteiramente sobre arquivos já gravados. A métrica de
apoio integral por afirmação requer um resultado com a nova conferência.

**Golden set editorial.** [`benchmarks/golden.json`](benchmarks/golden.json) guarda, para cada termo do banco, os
trechos que o dono julga indispensáveis: os que a canônica tem de conter (`naCanonica`) e os que os textos têm de
citar (`citados`), cada um como `obra/parágrafo` (`ec/101`). Só os termos com `"anotado": true` entram na conferência.
`python scripts/benchmark.py golden benchmarks/RODADA/*.json` confere pesquisas gravadas, sem IA, e sai com erro
quando um termo perde mais trechos que a `tolerancia` do arquivo (ou `--tolerancia N`).

Para calibração offline, `python scripts/benchmark.py calibrate anotacoes.json` compara limiares e margens por
precisão, recall, aceites indevidos e abstenções. A entrada é uma lista de exemplos com `expected` e
`probabilities`. Os rótulos válidos são `integral`, `parcial`, `contradicao` e `sem_evidencia`.
Uma pesquisa com `DEEPRESEARCH_DECISION_AUDIT=1` guarda a distribuição e o trecho julgado em
`result.conferencia[conceito].sustentacao.amostra`, para anotação independente. Os limiares de 0,70 e margem de
0,10 são valores iniciais à espera de avaliação com um conjunto anotado.

Para validar um par escolhido na calibração, reserve exemplos de outras pesquisas antes de ajustar os limiares.
Inclua um `id` único por exemplo nos dois arquivos. O comando
`python scripts/benchmark.py calibrate treino.json --minimum 0.65 --margin 0.10 --validation validacao.json`
compara apenas o par escolhido e o padrão atual na amostra reservada. Use os falsos aceites observados na validação
para decidir se a mudança de limiares é aceitável.

## Configuração

Variáveis de ambiente opcionais (backend): `MAINSERVER_URL`, `DEEPRESEARCH_TEMPLATE`,
`DEEPRESEARCH_REPORTS`, `DEEPRESEARCH_VECTOR_STORE_ID` / `_LABEL`,
`DEEPRESEARCH_MAX_JOBS` (2), `DEEPRESEARCH_LLM_CONCURRENCY` (16), `DEEPRESEARCH_LLM_CACHE` (`.cache/llm`),
`DEEPRESEARCH_LLM_CACHE_DAYS` (60), `DEEPRESEARCH_BOT_ENABLED` (0: o Modo BOT sai desligado; 1 liga), `DEEPRESEARCH_TEC_ENABLED` (0: o Catálogo
Global TEC sai desligado; 1 liga). Padrões em
`backend/app/config.py`.

`DEEPRESEARCH_CORPUS_REVISION` registra a revisão do corpus quando o MainServer não informa uma. O resultado também
guarda as fontes selecionadas, a impressão digital do catálogo e os modelos efetivamente usados.

Checagens: `cd backend; python -m pytest -q; python -m ruff check app tests` (com
`DEEPRESEARCH_CHECK_REPORTS=1`, o teste de invariantes inclui as pesquisas locais em `reports/`) e
`cd frontend; npm run check` (tipos, ESLint e Vitest). As ferramentas das checagens estão em
`backend/requirements-dev.txt` (`pytest`, `httpx2`, o cliente HTTP que o `TestClient` do Starlette 1.x usa, e `ruff`).
A CI (`.github/workflows/checks.yml`) roda as mesmas checagens a cada push na `main` e em cada pull request.

Antes de publicar uma versão, execute `cd backend; python -m pytest -q tests/test_editorial_replay.py`.
O portão editorial também faz parte da suíte normal do backend. Ele reaplica a leitura, a seleção de fontes,
as regras de publicação e a exportação para Word com dados gravados. Os testes bloqueiam a rede durante
o replay. A [documentação dos casos](backend/tests/fixtures/editorial/README.md) registra a origem e
o alcance dessas verificações.

Os padrões e os limites de cada ajuste estão em `backend/app/config.py` (`DEFAULTS`) e
`frontend/src/lib/settings.ts` (`DEFAULT_SETTINGS`), conferidos um contra o outro pelos testes.

Expressão léxica: um termo simples ou locução usa `/api/lexical/occurrences` (frase exata, BM25). Com sintaxe
booleana — `&` / `AND`, `|` / `OR`, `!` / `NOT`, `"frase"`, `curinga*` — passa a usar o motor booleano
`/api/lexical/search` (nesse caso os N trechos são os primeiros da obra).

Para trocar o template, substitua `backend/templates/caderno_template.docx` (mantendo os estilos
Heading 1–4 e List Paragraph). Um relatório já salvo pode ser regerado com
`POST /api/research/<id>/docx/rebuild`.
