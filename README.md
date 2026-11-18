# Deep Research · Conscienciologia

Pesquisa profunda de um termo no Corpus da Conscienciologia, com relatório final
("Caderno de Estudos") gerado no template Word fornecido.

## Como usar

Dê duplo clique em **`Iniciar DeepResearch.bat`** (ou rode `.\DeepResearch.ps1`).
O inicializador:

1. encerra instâncias antigas (portas 8000, 8020, 5190 e PIDs salvos em `.run/`);
2. instala dependências na primeira execução (pip / npm);
3. sobe o **MainServer** (8000), o **backend DeepResearch** (8020) e o **frontend** (5190);
4. espera cada um responder e abre `http://localhost:5190`.

Para encerrar: **`Parar DeepResearch.bat`** (ou `.\DeepResearch.ps1 -Stop`). Logs em `logs/`.

## Arquitetura

```
frontend/  (Vite 7 + React 19 + TS + Tailwind 4 + Motion)  :5190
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
| Lista de obras | `GET /api/lexical/sources` |
| Busca semântica, vetores e embeddings | `POST /api/semantic/overview`, `/api/semantic/vectors`, `/api/semantic/embed` |
| Perguntas fechadas (notas, escolhas, sim/não), sem gerar texto | `POST /api/decisions` (OpenAI Decisions API, gpt-6-luna) |
| Geração de texto (com busca na web ou nos arquivos, quando pedida) | `POST /api/llm` (OpenAI Responses API) |

## Documentação

- **[`docs/PIPELINE.md`](docs/PIPELINE.md)** — o fluxo da pesquisa, do termo às abas: porteira, busca, base de
  entrada, base canônica, os blocos da Compreensão, as abas, o Caderno e os Ajustes. É o documento
  de referência.
- [`CONTEXT.md`](CONTEXT.md) — o vocabulário do projeto (base de entrada, canônica, temática, bloco, card…).
- [`docs/adr/`](docs/adr/) — as decisões de arquitetura (0001 três bases; 0002 contrato dos cards; 0003 porteira e
  plano único; 0004 blocos, cards e arranjos; 0005 só os blocos).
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
- Chamada em duplicata (`mainserver._hedged`): a chamada que passa do tempo normal (Decisions 6 s, LLM 35 s) ganha
  uma cópia, e fica a primeira resposta. Chamadas com ferramenta (busca na web) não ganham cópia.
- O custo de cada pesquisa (aba Relatório) soma o LLM, a Decisions, o grafo, as buscas na web (US$ 10 por mil) e o
  contexto longo, pelos preços de `backend/app/config.py` (`PRICES`). O painel da OpenAI soma tudo o que usa a mesma
  chave, inclusive outros apps.

## Configuração

Variáveis de ambiente opcionais (backend): `MAINSERVER_URL`, `DEEPRESEARCH_TEMPLATE`,
`DEEPRESEARCH_REPORTS`, `DEEPRESEARCH_VECTOR_STORE_ID` / `_LABEL`,
`DEEPRESEARCH_MAX_JOBS` (2), `DEEPRESEARCH_LLM_CONCURRENCY` (16), `DEEPRESEARCH_LLM_CACHE` (`.cache/llm`),
`DEEPRESEARCH_LLM_CACHE_DAYS` (60). Padrões em `backend/app/config.py`.

Checagens: `cd backend; python -m pytest -q; python -m ruff check app tests` (com
`DEEPRESEARCH_CHECK_REPORTS=1`, o teste de invariantes inclui as pesquisas locais em `reports/`) e
`cd frontend; npm run check` (tipos, ESLint e Vitest). Os testes da API pedem `pytest` e `httpx2` (o cliente
HTTP que o `TestClient` do Starlette 1.x usa).

Os padrões e os limites de cada ajuste estão em `backend/app/config.py` (`DEFAULTS`) e
`frontend/src/lib/settings.ts` (`DEFAULT_SETTINGS`), conferidos um contra o outro pelos testes.

Expressão léxica: um termo simples ou locução usa `/api/lexical/occurrences` (frase exata, BM25). Com sintaxe
booleana — `&` / `AND`, `|` / `OR`, `!` / `NOT`, `"frase"`, `curinga*` — passa a usar o motor booleano
`/api/lexical/search` (nesse caso os N trechos são os primeiros da obra).

Para trocar o template, substitua `backend/templates/caderno_template.docx` (mantendo os estilos
Heading 1–4 e List Paragraph). Um relatório já salvo pode ser regerado com
`POST /api/research/<id>/docx/rebuild`.
