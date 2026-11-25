# Plano Mestre de Ajuste Integral — DeepResearch (`Deep-v3`)

> **Status:** Aceito e em execução integral (24/11/2026)  
> **Fontes de verdade:** Confronto linha a linha com o código-fonte de `d:/APPS/SIMPLE/Deep-v3`, integração real com `d:/APPS/SIMPLE/MainServer` e suítes automatizadas (`pytest`, `ruff`, `tsc`, `eslint`, `vitest`). Consolida integralmente os diagnósticos de **Auditoria Técnica e Estratégica (`auditoria_arquitetura_deep_v3.md`)** e **Auditoria da Estratégia Epistêmica (`auditoria_estrategia_bases_tec_cards.md`)**, assumindo como decisões firmadas todas as recomendações da seção **«6. Sugestões Francas de Mudança e Otimização Estratégica» (E1–E6)**.

---

## 1. Decisões Estratégicas Firmadas (E1 a E6 + Arquitetura P0–P2)

1. **E1 — Fim dos 3 estrangulamentos silenciosos dos Blocos:**
   - Substituir o corte cego `ETAPA2_MAX = 150` em `backend/app/blocos_run.py` por teto elástico acompanhando a Base Canônica (`max(150, min(400, len(trechos)))`) com **seleção estratificada** por aspecto preliminar e intercalação entre obras, impedindo que aspectos gerais monopolizem a Etapa 2 em conceitos densos.
   - Aplicar seleção com diversidade semântico-lexical (`MMR`) em `bloco.bases_da_ficha` e `bloco.bases_relacionais` quando o número de candidatos exceder o teto do bloco, preservando 100% dos trechos abaixo do teto e mantendo o trecho mais forte na cabeça.
   - Remover imediatamente as pistas chumbadas de caso particular (`"direito cosmico"`, `"direito multidimensional"` etc.) em `run_concept.py:synonym_base`, liberar a camada `"sinonimos"` em `ficha.RELACIONAIS` (alinhada a `tematica.accepted_layers`, preservando a exclusão de `"vizinhanca"` validada pelos testes de contrato) e propagar `lenses` do Orquestrador para todos os conceitos de pesquisas multi-conceito (`parts`).

2. **E2 — Unificação do julgamento `Entrada → Canônica → Ficha` e eliminação de trabalho órfão:**
   - Reaproveitar na Etapa 1 de `blocos_run.run_ficha` a avaliação já paga à Decisions API na Base de Entrada (`ratingStatus == "avaliado"` sem piso artificial `relevanceRaw`), convertendo a nota contínua `0–10` para a escala `0–4` da Ficha e consultando a Decisions na Etapa 1 apenas para trechos ainda não avaliados pela IA (fixos, pisos editoriais ou chamadas diretas) e para os blocos `relacionais` pedidos.
   - Não instanciar pool nem disparar `themes_fut` (`tematica.triagem`) quando nenhum card temático (`especialidades` / `interdisciplinar`) estiver ativo na pesquisa, e evitar a formatação ansiosa da string gigante `base["text"]` (`GERAL_MAX = 200`) quando não houver card leitor ativo (mantendo a estatística leve `canon["geral"]` e o módulo `tematica.py` como contrato compatível para `especialidades` e suíte de testes).

3. **E3 — Integração do TEC ao pipeline e alinhamento de `inventario.py` à ADR 0001:**
   - Reaproveitar IDs `[T#]` já existentes por localizador `(indexId, row)` na Base Canônica/citações antes de cunhar novos IDs, eliminando duplicatas `[T#]` quando o texto canônico foi clusterizado ou podado.
   - Corrigir o loop infinito em lotes cacheados de `inventario.py`: distinguir vereditos epistêmicos individuais (`"incerto"` rejeita apenas o candidato sem derrubar o lote inteiro) de indisponibilidade real da API (`{"indisponivel", "recusado"}`), forçando `cache="refresh"` ao retentar lote marcado como `"indisponivel"`.
   - Suportar escopo explícito (`"canon"` restrito à Base Canônica conforme ADR 0001 vs `"all"` para varredura expandida das buscas, com `"auto"` priorizando a Canônica e mantendo retrocompatibilidade com fixtures sem canônica) e permitir disparar a extração de **Funções TEC** diretamente na aba `TEC` (`TecView.tsx`) sem obrigar navegação manual até o Caderno.

4. **E4 — Desatar a pertinência prematura (`planejador.pertinencia`):**
   - Confiar na classificação da Etapa 2 (`gpt-6.1-terra`) quando um bloco já reunir **≥ 3 trechos fortes (`rel >= 3.0`)** atribuídos diretamente ao bloco, dispensando a chamada redundante (e propensa a falso negativo por ler só 3 excertos truncados) a `planejador.pertinencia`, que passa a julgar apenas bases pequenas (`1–2` trechos) ou limítrofes/relacionais.

5. **E5 — Polimento de `BlocosView.tsx`, expansão da aba `Dimensões` e contratos de Cards:**
   - Corrigir `groupItems` em `frontend/src/components/BlocosView.tsx`: elevar `GROUP_MAX` para `5` (cobrindo os 5 veículos da Holossomatologia e os 5 papéis de Técnicas) e trocar `distinct.every(count > 1)` por `distinct.some(count > 1)`, evitando que um único item em um grupo desmanche o agrupamento do bloco inteiro.
   - Incluir `caracterologia` (*Qualificadores*, *Funções*) e `tecnicas_conscienciologia` (*É a técnica*, *Finalidade*, *Etapa ou componente*, *Instrumento*, *Condição de aplicação*) em `frontend/src/lib/dimensoes.ts` sem gastar 1 token extra.
   - Permitir que `arranjos.markdown` leia fallback direto de `modules`/`neologia`/`verbetes`/`pensatas` quando o slot Markdown não estiver duplicado, preservando os contratos públicos testados em `cards.py` e `bloco.py`.

6. **E6 — `Foco da Pesquisa` em consultas Multi-Conceito e alinhamento de `form_entrada`:**
   - Habilitar `FocusSteps.focus_on` (`backend/app/run_focus.py`) também em `multi_mode in ("each", "relation")` sempre que `queryPlan` tiver `tipo in FOCUS_KINDS` e `intencao`, consolidando itens conferidos dos blocos de todos os conceitos + blocos da relação e citações canônicas de `parts` + `relation`.
   - Alinhar `run_lexical.rate_concept_items` e `run_multi.form_entrada` para aplicar o foco da consulta (`self.focused(sense)`) também na avaliação de relevância por conceito em consultas multi-conceito.

---

## 2. Roteiro Detalhado de Execução por Camada e Arquivo

### Bloco A — Higiene de Repositório, Script Local e Restauração de Rotas/Testes (P0)
- **`.gitignore` + índice Git:** ignorar `data/ontology*.sqlite3*` e `data/bot_benchmark_log.jsonl`; remover do índice com `git rm --cached` preservando os arquivos locais.
- **`DeepResearch.ps1`:** alinhar `Get-FrontendUrl` para `http://127.0.0.1:$Port/`, evitando timeout de healthcheck em máquinas onde `localhost` resolve para IPv6 (`::1`).
- **`backend/app/routes_template.py`, `routes_graph.py`, `routes_caderno.py`, `main.py`:**
  - Unificar `JobId` usando `pipeline.JOB_ID_PATTERN` em todos os routers.
  - Resolver `REPORTS_DIR`, `replace_atomic` e `_refresh_outputs` dinamicamente (sem captura por valor no import) e expor `replace_atomic` e `_graph_saver` em `main.py`, zerando as **5 falhas de `pytest` em `HEAD`**.
- **`backend/app/mainserver.py` + routers HTTP:**
  - Fazer `ms.cache_decisions(mode)` normalizar `bool` (`True -> "use"`, `False -> "refresh"`) e retornar um gerenciador de contexto reversível (`reset(token)` no `__exit__`) que também funciona como chamada direta.
  - Envolver chamadas de rotas síncronas (`main.py`, `routes_caderno.py`, `routes_graph.py`) com `with ms.cache_decisions(...):` para eliminar envenenamento das worker threads do FastAPI/AnyIO.

### Bloco B — Fronteira `ec_wv` / `ec_authors` e Concorrência SQLite / HTTP (P0)
- **`backend/app/mainserver.py` (`vectors`, `paragraphs`):** traduzir `ec_wv`/`ec_authors` → `"ec"` ao falar com `/api/semantic/vectors` e `/api/lexical/paragraphs`, remapeando de volta para `(src, row)` solicitado pelo chamador.
- **`backend/app/corpus_context.py`:** normalizar a chave interna de `_first` para a obra física (`"ec"`) e aceitar `sourceId in (None, source, actual)` nas leituras de entorno e `fetch_paragraphs`.
- **`backend/app/bot/mini_funnel.py`:** traduzir `ec_wv`/`ec_authors` → `"ec"` nas chamadas a `occurrences_multi` e `semantic_overview`, filtrando o retorno de `"ec"` por `encyclopedia.in_division(row, div)` e remapeando `indexId` para a divisão selecionada.
- **`backend/app/bot/ontology.py`:** unificar `_LOCK` (`RLock`) entre leitores e escritores e ativar `PRAGMA journal_mode=WAL` + `PRAGMA synchronous=NORMAL` em `_connection`.
- **`backend/app/thesaurus/corpus_stats.py` e `service.py`:** isolar `requests.Session` por thread (`threading.local()`), proteger caches (`_vocab`, `_counts`, `_total`) com `Lock` e retornar a contagem total diretamente junto com os textos para evitar corrida em `self.last_total`.

### Bloco C — Rigor Epistêmico, Conferência, Modo BOT, Inventário/TEC e UI (P0/P1 + E3)
- **`backend/app/bot/engine.py` + `bot/prompts.py` + `bot/context.py` + `bot/routes.py`:**
  - Inspecionar citações por frase **antes** da limpeza de IDs inválidos: sentenças factuais ancoradas apenas em `[T#]` inexistente (`[T999]`) são descartadas como sem evidência (`removed_factual += 1`), impedindo publicação como `"respondida"`.
  - Suportar pesquisas multi-conceito (`parts` + `relation`), `focus` e nota `"score"` (`0–10`) em `bot/context.py`.
  - Preservar `ctx.static_text` de pesquisas anexadas no Modo Aberto, repassar `session.get("acepcao")` ao `run_mini_funnel`, corrigir o cabeçalho do prompt quando só há Ontologia Viva, enviar `prompt_cache_key` por `chat_id` e cancelar cooperativamente threads SSE desconectadas (`ms.set_cancel_check`).
  - Filtrar `ms.term_context` com `glossary.admit` em `bot/mini_funnel.py` e `thesaurus/service.py`.
- **`backend/app/conferencia.py`:** separar o orçamento da 1ª auditoria (`budget=60`), executar `bloco.produce_new` fora do relógio da Decisions e abrir novo orçamento (`budget=45`) para a reauditoria; nunca aprovar automaticamente bloco refeito cuja nota de `novoPortao` não tenha sido confirmada (`>= PORTAO_MIN`).
- **`backend/app/inventario.py`:** deduplicar citações por `(indexId, row)`, separar `"incerto"` de indisponibilidade real, renovar cache em retentativa de lote `"indisponivel"` e suportar `scope` (`"auto"`, `"canon"`, `"all"`).
- **`backend/app/arranjos.py` + `main.py`:** passar `canon=canon` em `render_focus` durante `gerarBlocos`, devolver `focus` atualizado na resposta da rota e reindexar a pesquisa na Ontologia Viva (`ingest_after_done`).
- **Frontend (`CitationPane.tsx`, `Results.tsx`, `ResearchBotPane.tsx`, `OpenBotView.tsx`, `TecView.tsx`, `TechniqueInventoryView.tsx`, `App.tsx`):**
  - Corrigir `mismatch` em `CitationPane.tsx` para parágrafos unidos (`contextRows`) e listas podadas (`[…]`).
  - Habilitar `CitationPane` em `Results.tsx` quando `botOpen` estiver ativo em qualquer aba.
  - Enviar `model` e `effort` de `useBotSettings()` em `ResearchBotPane.tsx`; abortar requisições pendentes (chat + compare) ao trocar/fechar conversa em `OpenBotView.tsx`.
  - Permitir extração direta de TEC na aba `TEC` (`TecView.tsx`) e escolha de escopo (`Base Canônica` vs `Todas as buscas`) em `TechniqueInventoryView.tsx`.
  - Reconectar automaticamente em `App.tsx` caso haja pesquisa `"running"` ao abrir/recarregar na Home.

### Bloco D — Custo, Latência, Semântica, Estratégia E1–E6, Estado Tipado e Documentação (P1/P2)
- **`backend/app/mainserver.py` + `run_side.py`:**
  - Expor `prompt_cache_key` em `ms.llm()` e conectá-lo em `ficha.blocos_llm`, `bloco.produce_new`, `arranjos.sintese` e `bot/engine.py`.
  - Implementar leitura/gravação em lote (`_json_cache_get_many` / `_json_cache_put_many`) em transação única SQLite para `ms.vectors()` e `ms.embed()`.
  - Escalonar `HEDGE_LLM_AFTER` automaticamente pelo `effort` (`none`/`low`/`medium`/`high`) quando não especificado explicitamente.
  - Reconectar `(self.r.get("glossary") or {}).get("context")` em `run_side.py:deep_semantic_query` e ativar a calibração por obra (`ignoreBaseCalibration=False`, `minScore=None`) quando `semanticMinScore` estiver no valor padrão.
- **`backend/app/blocos_run.py`, `bloco.py`, `ficha.py`, `planejador.py`, `run_concept.py`, `run_focus.py`, `run_lexical.py`, `bases.py`:** aplicar integralmente **E1, E2, E4, E5 e E6**.
- **`backend/app/run_state.py`, `research.py`, `pipeline.py`, `main.py`, `interdisciplinar.py`, `frontend/src/lib/api.ts`:**
  - Formalizar todos os campos dinâmicos restantes (`blocos_futures`, `nucleos`, `part_field`, `search_ids`, `scope_info`) em `run_state.py` com descritores em `ResearchRun` (zero injeções avulsas em `self.__dict__`).
  - Adicionar suporte a eventos SSE incrementais (`event: delta`) para mutações parciais de `result` durante a execução, mantendo snapshot completo na abertura e no encerramento.
  - Desabilitar por padrão o scraping HTTP direto em `interdisciplinar.py` (`interDirectFetch=False`), mantendo a fronteira de rede restrita ao `MainServer`.
- **Governança de `docs/` e `CONTEXT.md`:** atualizar `CONTEXT.md` e docstrings defasadas (`blocos_run.py`, `bloco.py`), marcar os itens parciais/históricos em `docs/PLANO_BASE_SEMANTICA.md` e `docs/PLANO_MODO_BOT_ONTOLOGICO.md` com notas reais de status pós-ajuste.

---

## 3. Critérios Objetivos de Verificação (Gate de Aceite)

1. `ruff check app tests` em `backend/` → **0 avisos/erros**.
2. `pytest backend/tests` → **100% verde** (os 5 testes quebrados restaurados + zero regressão nos 713 existentes + novos testes cobrindo `ContextVar`, `ec_wv` em `vectors`/`corpus_context`/`mini_funnel`, bypass `[T999]` do BOT, `conferencia` fora de budget, `inventario` sem loop/duplicata, batching SQLite, `promptCacheKey`, seleção estratificada Etapa 2, MMR nos blocos, `pertinencia`, `Foco` multi-conceito e SSE incremental).
3. `tsc -b && npx eslint src && npx vitest run` em `frontend/` → **100% verde** (incluindo novos testes para `CitationPane` com `contextRows`/`[…]`, `groupItems` em `BlocosView` e novos eixos em `dimensoes.ts`).
4. `git status` → sem bancos `.sqlite3` ou `.jsonl` rastreados no índice Git.
