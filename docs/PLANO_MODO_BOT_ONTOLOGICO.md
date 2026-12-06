# Plano Arquitetural — Modo BOT e Ontologia Viva (`Deep-v3`)

**Data:** 23/11/2026  
**Status:** Implementação parcial — documento de referência histórica/proposta (confronte sempre com `backend/app/bot/` e [PLANO_MESTRE_AJUSTE_INTEGRAL_2026-11-24.md](historico/PLANO_MESTRE_AJUSTE_INTEGRAL_2026-11-24.md): `promptCacheKey` ativo em `ms.llm`, Ontologia em `data/ontology-v2.sqlite3` com WAL e match exato por `term_key`, `edges` ainda sem travessia multi-hop, histórico em `data/chats/` com janela deslizante, sem tool-loop).  
**Escopo:** Evolução do DeepResearch (`Deep-v3`) para incluir um **Modo BOT Analítico/Ontológico** (além de *Busca Corpus* e *Deep Research*), reaproveitando a infraestrutura de bases, citações verificadas (`[T#]`), blocos conscienciológicos e grafo já existentes.  
**Plano complementar:** [PLANO_BASE_SEMANTICA.md](historico/PLANO_BASE_SEMANTICA.md) (encerrado em 06/12/2026) (otimização dos índices vetoriais do `MainServer`, `/api/semantic/vectors` e preservação integral de recall nas Bases Canônicas).

---

## 1. Visão e Princípios Inegociáveis

O objetivo não é acoplar "mais um chatbot com RAG" ao projeto, mas criar um **Consultor Ontológico Conscienciológico** capaz de responder perguntas complexas, fazer análises comparativas, discutir hipóteses evolutivas e cruzar conceitos **sem alucinar citações** e **com profundidade muito superior a um chatbot ou NotebookLM comum**.

### Por que o Deep-v3 já resolve 85% do problema
Chatbots genéricos falham por recuperação ruidosa, ausência de estrutura conceitual e falta de verificação. O Deep-v3 já possui:
- **Porteira e vocabulário:** `interpret.py`, `speller.py`, `acepcao.py`, `thesaurus/`, `family.py`.
- **Três bases e rastreabilidade (ADR 0001):** `funnel.py`, `CitationBank` (`citations.py`), `corpus_context.py`.
- **Estrutura ontológica conscienciológica (ADR 0004/0005):** catálogo de 19 blocos (`catalogo.py`), ficha por aspecto (`ficha.py`), grafo relacional (`graph.py`).
- **Disciplina epistêmica:** `evidence.py` (`integral`, `parcial`, `contradicao`, `sem_evidencia`) e distinção `documentada` / `inferida` / `insuficiente` (`prompts_multi.py`).

### Os 5 princípios do Modo BOT
1. **Respeito à ADR 0001 (Leitura de conteúdo só pelas bases):** todo trecho citado pelo BOT recebe um identificador `[T#]` válido no `CitationBank` da sessão (originado de uma pesquisa salva, da Ontologia Viva ou do Mini-Funil canônico da conversa). Nunca inventar obra, número ou citação.
2. **Separação explícita em 3 camadas epistemológicas:**
   - **Documentado no corpus `[T#]`:** o que os trechos efetivamente afirmam.
   - **Articulação / Análise ontológica:** cruzamentos, sínteses e aplicações formulados pela IA *a partir* dos trechos citados — marcados visualmente como análise/hipótese, nunca disfarçados de citação literal.
   - **Lacunas declaradas:** quando a base não cobre parte da pergunta, o BOT declara explicitamente o limite.
3. **Fluidez sem mutilação:** diferente dos blocos enciclopédicos do Deep Research, o BOT **não** aplica a "tesoura frase-a-frase" de `evidence.py` que pode quebrar a coesão do raciocínio. Em vez disso, valida todos os `[T#]` via `citations.verify` e aplica verificação leve de apoio nas citações (sinalizando ou corrigindo citações frágeis sem amputar o texto).
4. **Latência conversacional (streaming obrigatório):** o usuário precisa ver progresso imediato (*"Consultando 28 trechos…"* → *streaming* de tokens em 2–6 segundos), jamais ficar 60–90s esperando em silêncio.
5. **Isolamento total e desligamento seguro (*feature flag*):** o Modo BOT é 100% plugável e **não altera** contratos, rotas, esquema de `result.json`, testes editoriais nem fluxos de *Busca Corpus* e *Deep Research*. Uma única chave (`DEEPRESEARCH_BOT_ENABLED`, exposta em `/api/options`) liga ou desliga o módulo inteiro (rotas `/api/bot`, *hook* da Ontologia em `AFTER_DONE` e interface lazy-loaded), permitindo desativá-lo a qualquer momento sem resquícios.

---

## 2. Arquitetura Geral

```mermaid
flowchart LR
    U["Usuário (Chat / Análise)"] --> R["Roteador do BOT\n(backend/app/bot/)"]
    R -->|"Fase 1: Pesquisa(s) salva(s)"| RS["reports/<id>/result.json\n(Blocos + Base Canônica + Grafo)"]
    R -->|"Fase 2: Consulta aberta"| MF["Mini-Funil Orientado à Pergunta\n(Porteira leve + Híbrida + 30–60 trechos)"]
    R -->|"Fase 3: Memória acumulada"| ONT["Ontologia Viva\n(data/ontology.sqlite3)"]
    RS --> CTX["Montador de Contexto + CitationBank [T#]"]
    MF --> CTX
    ONT --> CTX
    CTX --> LLM["MainServer /api/llm\n(gpt-6.1-terra / sol · Prompt Caching)"]
    LLM --> VER["Verificador Leve de Citações\n(verify + normalize_cite_punctuation)"]
    VER --> SSE["Stream SSE → Frontend\n(Chat + CitationPane clicável)"]
```

---

## 3. Roadmap Incremental em 3 Fases

### Fase 1 — BOT sobre Pesquisas Salvas (*NotebookLM Conscienciológico*)
**Objetivo:** permitir conversar, questionar e cruzar dados sobre **1 ou mais pesquisas já concluídas** em `reports/`, com custo mínimo e entrega rápida.

#### Como funciona
- **Entrada:** 1 pesquisa aberta (nova aba ou painel lateral *"Conversar / Analisar"*) ou um conjunto de 2 a 5 pesquisas selecionadas no histórico (*"Caderno de Conversa"*).
- **Contexto estruturado (com Prompt Caching):**
  - **Prefixo fixo (cacheável na OpenAI):** sínteses, definições nucleares, acepções, catálogo de blocos preenchidos e resumo do grafo das pesquisas selecionadas (~6k–18k tokens).
  - **Recuperação sob demanda na Base Canônica (`[T#]`):** a cada pergunta do usuário, o backend rankeia os trechos da `canon` salva (combinando cosseno por embedding + BM25 lexical simples + filtro pelos blocos relevantes à pergunta) e injeta os **15 a 25 trechos mais pertinentes** com seus `[T#]` originais.
  - Em conversas multi-pesquisa (ex.: *Recin* + *Tenepes*), um mapa de remapeamento determinístico atribui IDs únicos na sessão (`[T1..Tn]`) mantendo o rastreio exato para `(researchId, originalId, source, row)`.
- **Persistência:** conversas salvas atomicamente (`storage.write_json_atomic`) em:
  - `reports/<job_id>/chats.json` (quando vinculada a uma única pesquisa); ou
  - `data/chats/<chat_id>.json` (quando cruza múltiplas pesquisas ou no Modo BOT Aberto).
- **Botão de escape:** *"Buscar mais no corpus"* (permite disparar uma busca complementar sob demanda se o usuário perceber lacuna na base canônica salva).

#### Valor imediato da Fase 1
- Zero alterações no pipeline atual de Deep Research.
- Reaproveita 100% do `CitationPane` e `corpus-context` já prontos no frontend.
- Valida prompts analíticos, UX de camadas epistemológicas e custos reais antes de construir o Mini-Funil e a Ontologia.

---

### Fase 2 — Modo BOT Aberto (`researchMode = "bot"`)
**Objetivo:** adicionar o **3º modo** no seletor principal (`Busca Corpus` · `Deep Research` · `BOT`), para perguntas novas (sem relação com nenhuma pesquisa prévia), perguntas simples do dia a dia ou análises complexas — sem precisar rodar um Deep Research completo antes.

#### Roteamento adaptativo por complexidade (funciona bem do simples ao profundo)
1. **Leitura leve da pergunta (Porteira silenciosa — ~0,8–1,5s):**
   - Reaproveita `interpret.py` em modo rápido (`gpt-6-luna`, `effort="low"`):
     - Extrai os **conceitos nucleares** (até 4).
     - Classifica a **complexidade** (`followup`, `simples`, `analitica`) e o **tipo de pedido** (`explicacao`, `comparacao`, `analise_caso`, `aplicacao_pratica`, `desambiguacao`, `autopesquisa`).
     - Seleciona os **aspectos do catálogo** relevantes (ex.: `["criteriologia", "tecnicas_conscienciologia", "desambiguacao"]`).
2. **Três caminhos automáticos conforme o turno:**
   - **Caminho A — Follow-up na mesma conversa** (*"resuma em 3 bullets"*, *"explique mais simples"*): **zero nova busca** no corpus; responde quase instantaneamente sobre o contexto já em *prompt cache*.
   - **Caminho B — Pergunta simples / direta** (*"O que é pen?"*, *"Diferença rápida entre trafar e trafor?"*, *"3 exemplos de paracérebro na Enciclopédia"*): pula o Mini-Funil pesado; consulta direto `termo_contexto` / `verbetes/search` + top 5–10 trechos léxicos/semânticos, respondendo em **1–3 segundos** (`gpt-6-luna` ou `gpt-6.1-terra` em `low`, ~US\$ 0,001).
   - **Caminho C — Pergunta nova complexa / analítica (Mini-Funil ao vivo, ~3–8s):**
     - Funciona **100% ao vivo** mesmo para temas jamais pesquisados antes no app.
     - Se algum conceito da pergunta já existir na **Ontologia Viva** (Fase 3) ou no histórico salvo, combina a memória local com a busca ao vivo; para temas inéditos, busca tudo ao vivo.
     - Expande termos via **Thesaurus local** (flexões + núcleo), executa busca híbrida em paralelo (`occurrences_multi` + `semantic_overview`) nas obras selecionadas e seleciona **30 a 50 trechos canônicos de alta densidade**, numerados `[T1..Tn]` no `CitationBank` da conversa.
3. **Expansão sob demanda (*tool loop* controlado — máx. 2 rodadas):**
   - No Caminho C, o modelo pode solicitar uma consulta adicional antes de responder (ex.: `search_corpus(query, sources)` ou `get_verbete(term)`), com limite rígido de 2 chamadas por turno para manter previsibilidade de tempo e custo.
4. **Ponte para o Deep Research:**
   - Em qualquer resposta do BOT, oferecer ações diretas de 1 clique:
     - **"Aprofundar em Deep Research"** (abre a pesquisa completa já preenchida com os conceitos e acepção discutidos no chat).
     - **"Exportar conversa para Word (.docx)"** (reaproveitando `report_docx_base.py`).

---

### Fase 3 — Ontologia Viva (`data/ontology.sqlite3`)
**Objetivo:** transformar o conhecimento auditado de todas as pesquisas Deep Research em uma **base ontológica acumulativa e navegável**, elevando o BOT acima de qualquer ferramenta baseada apenas em texto plano.

#### Como a Ontologia é alimentada (zero trabalho manual)
Um *hook* registrado em `pipeline.AFTER_DONE` (ao lado de `_prefetch_graph`) indexa automaticamente cada pesquisa concluída com `status == "done"` e `schema >= 4`:
- Só entram afirmações com `sustentacao in ("conferida", "parcial")` e citações `[T#]` válidas.
- Cada registro guarda a `corpus_revision` e o `job_id` de origem. Se uma pesquisa for apagada ou o corpus mudar de revisão, os registros correspondentes podem ser atualizados ou filtrados.

#### Esquema proposto (`data/ontology.sqlite3`, WAL mode)
```sql
CREATE TABLE concepts (
    id TEXT PRIMARY KEY,              -- slug normalizado (ex.: "estado-vibracional")
    term TEXT NOT NULL,               -- forma canônica exibida ("Estado Vibracional")
    acepcao TEXT NOT NULL DEFAULT '', -- acepção estudada, se houver
    definologia TEXT,                 -- definição nuclear verificada
    last_job_id TEXT NOT NULL,
    corpus_revision TEXT,
    updated_at REAL NOT NULL
);

CREATE TABLE assertions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    block_id TEXT NOT NULL,           -- definologia, criteriologia, tecnicas_conscienciologia...
    titulo TEXT NOT NULL,
    texto TEXT NOT NULL,
    tipo TEXT NOT NULL,               -- definicao | descricao | orientacao | interpretacao
    rotulo TEXT DEFAULT '',           -- benefico | exige | soma | etapa ou componente...
    sustentacao TEXT NOT NULL,        -- conferida | parcial
    job_id TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_concept TEXT NOT NULL,     -- conceito origem (slug)
    relation_type TEXT NOT NULL,      -- e_tipo_de | distingue_de | opoe_se_a | exige | impede | produz | atua_em | aplica_via | relaciona_com
    target_label TEXT NOT NULL,       -- conceito/técnica/veículo alvo
    target_concept TEXT,              -- slug se existir em concepts
    description TEXT NOT NULL,
    job_id TEXT NOT NULL
);

CREATE TABLE evidence_refs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_type TEXT NOT NULL,         -- 'assertion' | 'edge' | 'concept'
    owner_id INTEGER NOT NULL,
    source_id TEXT NOT NULL,          -- indexId da obra (ec_wv, dac, lo...)
    row_id TEXT NOT NULL,             -- linha/parágrafo no MainServer
    cite_label TEXT,                  -- ex.: "EC · Verbete X"
    excerpt TEXT NOT NULL             -- trecho preservado para consulta imediata
);

CREATE INDEX idx_assertions_concept_block ON assertions(concept_id, block_id);
CREATE INDEX idx_edges_source ON edges(source_concept, relation_type);
CREATE INDEX idx_edges_target ON edges(target_concept);
CREATE INDEX idx_evidence_owner ON evidence_refs(owner_type, owner_id);
```

#### O que a Ontologia Viva destrava para o BOT
1. **Navegação multi-salto (multi-hop reasoning):** ao perguntar sobre *A* e *C*, o BOT pode percorrer `A --(exige)--> B --(aplica_via)--> C` no grafo ontológico em < 10 ms, trazendo os trechos reais de cada aresta.
2. **Detecção automática de contrapontos e confusões:** ao falar de um conceito, o BOT já recebe sua *Desambiguação* e *Antonimologia* consolidadas, evitando erros conceituais sutis.
3. **Memória cumulativa auditável:** quanto mais o pesquisador usa o Deep-v3, mais rica fica sua enciclopédia ontológica pessoal, 100% ancorada em obra e parágrafo.

---

## 4. Contratos de API e Organização de Código

### Novos módulos sugeridos no Backend (`backend/app/bot/`)
Mantendo o padrão limpo de `backend/app/thesaurus/`:
- `backend/app/bot/__init__.py`
- `backend/app/bot/store.py` — persistência atômica de sessões de chat (`chats.json`, histórico, citações da sessão, revisão).
- `backend/app/bot/context.py` — seleção de contexto (pesquisas salvas + busca na base canônica + consulta à Ontologia).
- `backend/app/bot/mini_funnel.py` — Mini-Funil rápido para o Modo BOT Aberto (Fase 2).
- `backend/app/bot/ontology.py` — ingestão, consulta e manutenção de `data/ontology.sqlite3` (Fase 3).
- `backend/app/bot/prompts.py` — prompts do sistema por estilo de resposta (*Analítico*, *Direto/Enciclopédico*, *Autopesquisa/Socrático*), regras das 3 camadas e formatação.
- `backend/app/bot/engine.py` — orquestração do turno, chamadas ao MainServer (com *prompt caching*), verificação leve pós-geração e emissão de eventos SSE.
- `backend/app/bot/routes.py` — `APIRouter` montado condicionalmente em `main.py` sob `/api/bot/...` quando `DEEPRESEARCH_BOT_ENABLED` estiver ativo.

### Isolamento e *Feature Flag*
- Variável de ambiente: `DEEPRESEARCH_BOT_ENABLED` (exposta em `GET /api/options` como `features.bot: boolean`).
- Quando `false`: o router `/api/bot` não é montado, o *hook* de ingestão da Ontologia não é registrado em `pipeline.AFTER_DONE` e o frontend oculta completamente os pontos de entrada do BOT. Os modos *Busca Corpus* e *Deep Research* permanecem 100% inalterados.

### Endpoints REST + SSE
| Método e Rota | Finalidade |
| :--- | :--- |
| `POST /api/bot/sessions` | Cria sessão vinculada a `researchIds: string[]` (Fase 1) ou aberta `mode: "open"` (Fase 2), com `sources`, `model`, `effort`, `style`. |
| `GET /api/bot/sessions` | Lista sessões salvas (com filtro opcional por `researchId`). |
| `GET /api/bot/sessions/{chat_id}` | Retorna histórico completo, fontes anexadas, `citations` acumuladas e telemetria de custo. |
| `DELETE /api/bot/sessions/{chat_id}` | Remove sessão. |
| `POST /api/bot/sessions/{chat_id}/messages` | Envia turno do usuário e retorna `StreamingResponse` (`text/event-stream`) com eventos: `status` (etapa atual), `sources` (trechos selecionados), `delta` (texto em streaming), `done` (mensagem final com `[T#]` validados, camadas e custo). |
| `POST /api/bot/sessions/{chat_id}/expand` | Força busca complementar no corpus para um ponto específico da conversa. |
| `GET /api/ontology/stats` | Estatísticas da Ontologia Viva (conceitos, afirmações, arestas, última atualização) — Fase 3. |
| `POST /api/ontology/rebuild` | Reindexa `data/ontology.sqlite3` a partir de todas as pesquisas concluídas em `reports/` — Fase 3. |

> **Nota sobre streaming no MainServer:** verificar se `MainServer` (`POST /api/llm`) já expõe streaming SSE ou apenas resposta completa. Se o `MainServer` ainda retornar apenas JSON completo, a Fase 1 pode iniciar emitindo eventos SSE de etapa (`status`: *"Selecionando trechos da base canônica…"*, *"Redigindo análise…"*, *"Conferindo citações…"*) e entregar o texto final em seguida — e habilitar *token streaming* real assim que `/api/llm/stream` existir no MainServer.

---

## 5. Experiência do Usuário (UX / Interface)

### Onde o BOT vive na interface
1. **Dentro de uma pesquisa concluída (Fase 1):**
   - Botão/aba discreta **"Conversar"** (ou painel lateral retrátil ao lado dos resultados), permitindo fazer perguntas enquanto lê os blocos.
   - Sugestões clicáveis iniciais geradas a partir da própria pesquisa (ex.: *"Quais os principais pontos de atenção na autopesquisa deste conceito?"*, *"Compare as técnicas citadas"*, *"O que ainda falta esclarecer?"*).
2. **Na tela inicial (Fase 2):**
   - Seletor de modo no topo: **`Deep Research`** · **`Busca Corpus`** · **`BOT Ontológico`**.
   - Seletor opcional de **"Anexar pesquisas salvas"** (pílulas de pesquisas do histórico que entram imediatamente como base da conversa) + seletor de obras do corpus.

### Estilo de resposta configurável (1 clique no chat)
- **Enciclopédico / Estrito:** máxima aderência literal aos trechos `[T#]`, ideal para escrita de verbetes e artigos.
- **Analítico (padrão):** articula trechos, compara conceitos e responde situações complexas, separando visualmente *Base no corpus* de *Análise/Síntese*.
- **Autopesquisa (Socrático):** além de fundamentar no corpus, devolve perguntas diagnósticas e critérios de autavaliação ancorados em `autopesquisa` / `criteriologia`.

### Apresentação visual das 3 camadas (chave anti-alucinação)
- Citações `[T#]` usam o **mesmo componente clicável** já existente (`citations.tsx` → `CitationPane` com contexto de ±5 parágrafos na obra).
- Trechos de **Análise / Hipótese** (quando a IA conecta premissas ou aplica a um caso pessoal) recebem um bloco/borda lateral discreto (*"Articulação sobre os trechos"*), deixando cristalino ao leitor o que é texto de Waldo Vieira / corpus e o que é raciocínio assistido.
- Rodapé discreto por mensagem: `14 trechos consultados · 2 pesquisas · gpt-6.1-terra · US$ 0,008` + botões **"Copiar"**, **"Aprofundar em Deep Research"** e **"Ver trechos lidos"**.

---

## 6. Modelos, Custo e Performance

| Operação | Modelo sugerido | Esforço | Custo estimado / turno | Latência alvo |
| :--- | :--- | :--- | :--- | :--- |
| Roteamento / Porteira leve (Fase 2) | `gpt-6-luna` | `low` | ~US\$ 0,0005 | ~1s |
| Resposta do BOT (padrão) | `gpt-6.1-terra` | `low` ou `medium` | ~US\$ 0,004 – 0,012 (com cache) | 3–6s |
| Análise profunda (sob demanda) | `gpt-6.1-sol` | `medium` | ~US\$ 0,015 – 0,035 | 6–12s |
| Verificação leve de citações | `decisions` (`gpt-6-luna`) | — | ~US\$ 0,0005 | ~1s |

**Estratégias de controle de custo:**
- **Prompt Caching ativo:** o bloco estático da(s) pesquisa(s) / ontologia fica sempre no início das mensagens (`developer`), com `prompt_cache_key` por `chat_id`, garantindo desconto de ~90–95% nos tokens de entrada a partir do 2º turno.
- **Janela deslizante com resumo:** após 8–10 turnos na mesma sessão, turnos antigos são compactados num resumo estruturado (mantendo os `[T#]` ativos), evitando crescimento quadrático de tokens.
- **Reaproveitamento total do `llmCache`:** perguntas idênticas sobre a mesma base continuam a custo zero.

---

## 7. Testes, Invariantes e Critérios de Aceite

Antes de considerar cada fase pronta, manter o padrão rigoroso do projeto:
1. **Testes offline obrigatórios (`backend/tests/test_bot_*.py`):**
   - **Zero citação inventada:** toda resposta passa por `citations.verify` contra o `CitationBank` da sessão; `[T#]` inexistente é removido e contabilizado.
   - **Isolamento de fontes (ADR 0001):** nenhum trecho fora das obras selecionadas (ou fora das pesquisas anexadas na Fase 1) pode ser citado.
   - **Separação de camadas:** testes com perguntas fora do corpus (ex.: dados fictícios) devem acionar declaração de lacuna, sem inventar suporte.
   - **Concorrência e persistência:** gravação atômica de `chats.json`, `JobId`/`ChatId` validado por regex contra *path traversal*, uso exclusivo de `ms.ContextPool` (propagando cancelamento e telemetria).
   - **Ontologia (Fase 3):** reindexação idempotente, remoção limpa ao deletar pesquisa e filtro por `corpus_revision`.
2. **Testes de Frontend (`frontend/src/components/bot/*.test.tsx`):**
   - Renderização das citações `[T#]` abrindo o `CitationPane`.
   - Cancelamento de turno em andamento e recuperação de erro de rede/SSE.
   - Lazy-loading completo da UI do BOT (`React.lazy`) para não inflar o bundle principal (`index-*.js`).

---

## 8. Checklist de Execução (Quando Decidir Implementar)

- [x] **Pré-requisito:** confirmar se o `MainServer` suporta streaming em `/api/llm` (suporta `stream: true`; Fase 1 iniciada com SSE de progresso + resposta completa) e adicionar a *feature flag* `DEEPRESEARCH_BOT_ENABLED` em `config.py` + `/api/options`.
- [x] **Fase 1 (MVP — NotebookLM sobre pesquisas salvas):**
  - [x] Criar `backend/app/bot/{store,context,prompts,engine,routes}.py`.
  - [x] Implementar seleção de trechos da `canon` salva por relevância à pergunta + *prompt caching*.
  - [x] Adicionar painel/aba **"Conversar"** no frontend (`Results.tsx`) com `CitationPane` integrado e `React.lazy`.
  - [x] Cobrir com testes offline (backend + frontend).
- [x] **Fase 2 (Modo BOT Aberto):**
  - [x] Implementar `mini_funnel.py` (Porteira leve + busca híbrida focada em 30–50 trechos).
  - [x] Adicionar 3º modo `BOT` na barra inicial + seleção de pesquisas do histórico como contexto opcional.
  - [x] Implementar botão **"Aprofundar em Deep Research"** e exportação da conversa para `.docx`.
- [x] **Fase 3 (Ontologia Viva):**
  - [x] Criar `backend/app/bot/ontology.py` (`data/ontology.sqlite3`) e registrar *hook* em `pipeline.AFTER_DONE` + limpeza em `DELETE`.
  - [x] Integrar consulta ontológica multi-salto no `context.py`/`engine.py` do BOT.
  - [x] Adicionar indicador discreto da Ontologia na interface (estatísticas + botão *"Reindexar pesquisas"*).
- [ ] **Opcional futuro:** evoluir SSE de etapas para *token streaming* palavra por palavra via `/api/llm` (`stream: true`).
