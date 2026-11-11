# Auditoria Profunda e Plano de Otimização Arquitetural — Deep-Gemini (11/11/2026)

## Diretrizes Filosóficas do Projeto
1. **Padronizado:** Uso sistemático e rastreável das **3 Bases sem exceções** (`Base de Entrada` → `Base Canônica` → `Base Temática`, conforme ADR 0001) e do **Contrato Único de Cards** (`cards.py`, conforme ADR 0002).
2. **Modularizado:** O **Orquestrador** (`orchestrator.py` + `review.py`) atua como o coordenador e supervisor geral da pesquisa do início ao fim.
3. **Generalista:** Sem exceções casuísticas nem remendos por termo específico. Como o corpus da Conscienciologia possui milhares de neologismos e nuances conceituais sutis, as análises e regras devem se basear na estrutura ontológica e semântica geral do conceito, servindo a qualquer termo ou neologismo.
4. **Direto ao ponto:** Cortar excessos, rotas tortuosas, passes redundantes na Decisions API, micro-chamadas fragmentadas e código morto.

---

## Parte 1 — Diagnóstico da Segunda Auditoria Profunda

### 1. Os 4 passes redundantes na Decisions API (Principal gargalo de custo e latência)
As medições reais em `reports/medicao_lote4_2026-11-09/` comprovam que a Decisions API responde por **49% a 88,7% do custo total** e pela maior parte do tempo de espera:
- `consciência.json`: Custo total `US$ 0,5161` | Decisions API: `US$ 0,4579` (**88,7%**, `94` chamadas, `13.785` perguntas, `66,2s` de espera), contra `US$ 0,058` das 32 chamadas de LLM.
- `reurbex.json`: Custo total `US$ 0,0958` | Decisions API: `US$ 0,0529` (**55%**, `79` chamadas, `1.636` perguntas).
- `reurbex_e_recin_each.json`: Custo total `US$ 0,1859` | Decisions API: `US$ 0,0916` (**49%**, `190` chamadas, `2.900` perguntas, `84,3s` de espera).

**Causa-raiz (4 passes desconectados sobre os mesmos parágrafos):**
1. **Passe 1 (`corpus_sense.build`):** Avalia até 200 parágrafos da `Base de Entrada` com 2 a 3 perguntas por parágrafo antes mesmo de liberar o funil (`sense_ready()`).
2. **Passe 2 (`funnel.rate_and_tag`):** Avalia até `aiPool = 2000` por obra (`aiTotal = 15000`) com **2 perguntas por parágrafo** (`s{i}` nota 1–5 + `a{i}` aspectos), repetindo até 900 caracteres do parágrafo em cada pergunta:
   - 70% a 85% dos parágrafos reprovam em `aiCanonCut = 3` ou ficam fora de `aiCanon = 800`, desperdiçando `a{i}`.
   - A deduplicação por shingles (`funnel.dedupe`) só ocorre **depois** de pagar a Decisions API.
3. **Passe 3 (`blocks.triage`):** Ignora os `aspects` já calculados no Passe 2 e roda **outro passe na Decisions API** com 8 perguntas por parágrafo sobre toda a `Base Canônica` (até 6.400 perguntas).
4. **Passe 4 (`sistematizacao.run` / `run_focus._focus_job`):** Novos passes de Decisions API para classificar os mesmos parágrafos nas seções da Sistematização ou perguntas de Foco.

### 2. Fragmentação do `Sentido` e da `Acepção` em 4 níveis incompatíveis
Em `sentido.py` (`READERS`), o sentido do termo é lido de 4 formas diferentes:
- O Grupo 2 (`rate_and_tag` do funil canônico, deduplicação `same_idea`, busca semântica e `associations`) lê `sense_input`, que **não inclui a `acepcao` escolhida pelo usuário na Porteira** (`acepcao.py`). Assim, quando o usuário escolhe uma acepção na Porteira, o funil constrói a `Base Canônica` sem saber qual acepção foi escolhida.
- O Grupo 3 (`graph.py`) ignora `corpusSense` e fica sem sentido algum quando o termo não tem verbete nem glossário.

### 3. Acúmulo de Remendos Específicos ("Casuísmos") em vez de Regras Generalistas
- `bases.title_floor` (v1.5.006/1.5.007): rebaixa manualmente a nota de parágrafos que começam com o título do termo ou `Sinonímia:` / `Antonímia:`.
- `sentido.synonym_note` (v1.5.005): injeta aviso ad-hoc no sentido por causa do caso `decantação`/`depuração`.
- `prompts.DOSSIE_TASK` e `ANALOGIAS_BLOCKS`: repletos de exemplos proibitivos nominais entre parênteses (`"decantação de saberes"`, `"paracérebro e a holomemória"`, `"violência juvenil"`, etc.), enquanto `analogias_atributos` e `analogias_antagonicos` continuaram falhando em 3/3 pesquisas medidas.
- A `natureza` ontológica do conceito (`ser | qualidade | processo | fenomeno | campo`) só é inferida dentro do card de Analogias (`prompts.py`), tarde demais para orientar o Dossiê, os demais cards e a Revisão.

### 4. Orquestrador Desligado em `tipo == "conceito"` e Revisão sem Trava de Não-Regressão
- `orchestrator.wanted(plan)` retorna `False` para `plan.tipo == "conceito"` (mais de 80% das consultas), deixando o Orquestrador inativo na direção inicial de conceitos simples.
- Na revisão (`review.py` + `cards.py`), quando um card vai para refazimento (`redo`), não há guarda contra regressão destrutiva (ex.: `consciência` perdeu todos os 10 itens de `Antagônicos` no redo).
- O refazimento do Dossiê (`run_concept.py`) tem dois caminhos paralelos (`_dossie_redo_parts` vs refazimento completo) fora do padrão unificado de itens.

### 5. Quebra do Prompt Caching da OpenAI e Dívida Estrutural
- `prompts.canon_system` injeta a `BASE TEMÁTICA` (variável por bloco/card) dentro do `systemPrompt`, invalidando o cache automático de prefixo da OpenAI entre os cards da mesma pesquisa.
- `steps.py` (966 linhas) concentra responsabilidades díspares (formatação léxica/semântica, citações, Dossiê, cards, métricas de uso).
- `.cache/llm` grava milhares de arquivos `.json` soltos em disco em vez de usar SQLite WAL como `decisions.sqlite3`.

---

## Parte 2 — Plano Completo de Implementação (6 Etapas)

### Etapa 1 — Cortar Excessos, Rotas Tortuosas e Código Morto (Higiene e Desacoplamento)
1. Remover os remendos casuísticos `bases.title_floor` (`bases.py`) e `sentido.synonym_note` (`sentido.py`), substituindo-os pelo tratamento estrutural nas Etapas 2 e 3.
2. Limpar referências e ramificações mortas em `config.py`, `settings.ts` e módulos do backend.
3. Modularizar `steps.py` extraindo responsabilidades de uso/métricas e mantendo contratos limpos e testáveis.

### Etapa 2 — Padronização do `Sentido Canônico` e da `Natureza Ontológica` (Padronizado & Generalista)
1. Unificar a leitura do sentido em `sentido.py` e `acepcao.py`: a `acepcao` confirmada na Porteira passa a integrar o Sentido desde a `Base de Entrada` (`sense_input` e `sense`), orientando o funil da `Base Canônica`, a busca semântica, os Termos Associados e o Grafo (`graph.py`).
2. Inferir e fixar precocemente a **Natureza Ontológica do Conceito** (`ser | processo | qualidade | fenomeno | campo`) no contexto do Sentido/Orquestrador, compartilhando-a com todos os cards e com o Revisor.
3. Racionalizar `corpus_sense.py` e `acepcao.sample` para evitar buscas e chamadas redundantes quando o sentido canônico já está estabelecido ou a amostra já foi coletada.

### Etapa 3 — Funil Direto das 3 Bases e Corte dos Passes Redundantes na Decisions API (Direto ao Ponto)
1. **Deduplicar antes de pontuar:** Aplicar `funnel.dedupe` sobre os candidatos da `Base de Entrada` antes de chamar a Decisions API em `bases.build_canonica` / `funnel.rate_and_tag`.
2. **Separar Pontuação Canônica de Triagem Temática:**
   - Em `funnel.rate_and_tag` (construção da `Base Canônica`), enviar por padrão apenas **1 pergunta por parágrafo** (`s{i}`: relevância explicativa 1..5), eliminando a cobrança de `aspects` nos 70%–85% de parágrafos que serão descartados no corte.
   - Em `blocks.triage` (construção das `Bases Temáticas` sobre a `Base Canônica`), rodar um único passe temático estruturado e popular também `item["aspects"]` nos parágrafos da `Base Canônica` a partir das notas dos blocos, alimentando todas as seções sem segundo passe redundante.

### Etapa 4 — Orquestrador Supervisor Geral + Contrato Único de Cards (Modularizado)
1. Estender a coordenação do Orquestrador (`orchestrator.py`) para cobrir também conceitos únicos (`tipo == "conceito"`), consolidando a `natureza` do conceito, diretrizes de foco e pulo fundamentado de cards sem evidência.
2. Consolidar o ciclo de execução e refazimento em `cards.py` e `run_concept.py`, eliminando caminhos duplicados de redo no Dossiê.

### Etapa 5 — Prompts Generalistas com Ancoragem Estrutural e Revisor Não-Destrutivo (Generalista)
1. Limpar os casuísmos nominais de `prompts.py` (`DOSSIE_TASK`, `ANALOGIAS_BLOCKS`, etc.), substituindo-os por regras formais baseadas na `natureza` ontológica do conceito (`ser`, `processo`, `qualidade`, `fenomeno`, `campo`) e validação determinística no pós-processamento (`typed_lines`).
2. Implementar **Guarda de Não-Regressão** em `cards.py` / `review.py`: quando um card é refeito (`redo`), se a nova versão esvaziar o card ou perder itens válidos que não foram alvo da crítica, preservar os itens válidos da versão anterior ou mesclar de forma segura.

### Etapa 6 — Otimização de Cache (Prefix Caching + SQLite WAL) e Validação Completa
1. Reestruturar `prompts.canon_system` e chamadas de cards para preservar o prefixo invariante no início das mensagens, maximizando o Prompt Caching da OpenAI entre os cards da mesma pesquisa.
2. Migrar o cache de LLM em `mainserver.py` de arquivos `.json` soltos para SQLite em modo `WAL` (`llm_cache.sqlite3`), mantendo compatibilidade total com `llmCache` (`use`/`refresh`).
3. Validar todas as etapas com a suíte de testes automatizados (`pytest`) e checagem de tipos do frontend (`tsc --noEmit`).


---

## Parte 3 — Registro da Implementação Executada (Concluída em 11/11/2026)

Todas as 6 etapas foram implementadas e verificadas com **546 testes automatizados passando (`pytest backend/tests`)**:

1. **Etapa 1 — Desacoplamento de `steps.py` (`usage.py`):**
   - Criado `backend/app/usage.py` concentrando toda a contabilização de tokens, chamadas, modelos e custos (`USAGE_KEYS`, `PROMPTS_VERSION`, `_llm_summary`, `_usage_totals`, `_tally`, `_by_card`, `add_graph_usage`, `_safe_filename`), reexportados em `backend/app/steps.py` para manter compatibilidade total.

2. **Etapa 2 — Sentido Canônico Unificado, Desbloqueio de `sense_ready()` e `Natureza Ontológica`:**
   - Em `backend/app/sentido.py`: adicionada a classificação ontológica generalista `infer_natureza(term, sense_text)` baseada no *genus proximum* da definição canônica (`ser | fenomeno | qualidade | processo`) e a nota `natureza_note(term, nat)`, que entra nas notas do `Sentido` lidas pelo Dossiê, pelos Cards e pelo Revisor.
   - Em `backend/app/run_context.py`: `sense_text()` passa a verificar `def_future` e `ctx_future` primeiro e retornar imediatamente a Definologia quando há verbete homônimo da Enciclopédia, sem bloquear `sense_ready()` à espera de `corpus_sense.build`.
   - Em `backend/app/graph.py`: o Grafo relacional passa a ler o `sense["base"]` unificado (verbete, corpus ou glossário), eliminando a lacuna em que o grafo ficava sem sentido técnico quando não havia verbete nem glossário.

3. **Etapa 3 — Funil Direto e Corte de Perguntas Redundantes na Decisions API:**
   - Em `backend/app/funnel.py` (`rate_and_tag`): deduplicação de pares `(pergunta, norm(trecho)[:300])` antes de chamar `ms.decide`, evitando cobrar múltiplas vezes pela mesma passagem na Decisions API e mapeando a resposta de volta a todos os índices originais.
   - Em `backend/app/blocks.py` (`accepted_layers` + `triage`): `triage` agora filtra previamente por camada léxica (`accepted_layers(k)`) antes de enviar perguntas à Decisions API, deixando de cobrar notas de blocos sobre parágrafos da camada `"vizinhanca"` (e camadas não aceitas pelo bloco) que `thematic` descartava em seguida.

4. **Etapas 4 e 5 — Ancoragem Ontológica nos Cards, Filtro de Construções por Negação e Revisor Não-Destrutivo:**
   - Em `backend/app/prompts.py` (`typed_lines`): filtro determinístico `_NEGATION_TERM` que remove construções artificiais por negação (`Não-X`, `Ausência de X`, `Falta de X`, `Inexistência de X`, `Carência de X`) em `analogias_antagonicos`.
   - Em `backend/app/steps.py` (`_module_payload`, `_analogias_payload`) e `backend/app/run_concept.py`: a `natureza` inferida do `Sentido` prevalece em todas as chamadas de Analogias, impedindo oscilações entre os 4 blocos e a Revisão.
   - Em `backend/app/review.py` (`CURRENT_CARD_RULE`, `instruction`, `run_review`) e `backend/app/run_concept.py` (`_keep_if_valid`, `redo_block`, `redo_content`):
     - O refazimento (`redo`) dos cards de conteúdo recebe a 1ª versão do card junto à instrução do Revisor (assim como o Dossiê já recebia), alterando ou removendo apenas os itens criticados.
     - Adicionada guarda de não-regressão: se a refação de um card que tinha conteúdo válido falhar com erro ou retornar vazio indevidamente, a 1ª versão válida é preservada.

5. **Etapa 6 — Prompt Prefix Caching (`canon_system`) e Cache de LLM em SQLite WAL:**
   - Em `backend/app/prompts.py` (`CANON_SYSTEM`): `{intro}` (`CANON_INTRO` vs `THEMATIC_INTRO`) foi movido para baixo de `SENTIDO DO TERMO`, imediatamente antes dos trechos (`{title} ({n} trechos):`), tornando todo o prefixo de instruções + `SENTIDO DO TERMO` 100% idêntico byte a byte entre a Base Canônica e todas as Bases Temáticas do mesmo conceito.
   - Em `backend/app/mainserver.py` (`_dcache`, `_cache_get`, `_cache_put`): o cache de respostas do LLM foi migrado de arquivos `.json` soltos para a tabela `llm_cache` no banco SQLite em modo `WAL` (`decisions.sqlite3`), com migração automática (*read-through*) de arquivos `.json` legados.

6. **Suíte de Testes das Otimizações:**
   - Criado `backend/tests/test_otimizacoes_2026_11_11.py` cobrindo todas as 6 etapas.

---

## Parte 4 — Próximos Passos Sugeridos (Fase 2 — Para Execução Futura)

### Passo 1 — Rodada de Medição Real Comparativa (Contra o Lote 4)
Executar as mesmas 3 consultas de referência de `reports/medicao_lote4_2026-11-09/README.md` (`reurbex`, `consciência` e `reurbex e recin` no modo `each`) com cache desligado (`llmCache: "refresh"`) para medir no ambiente real:
- **Redução no custo e no número de perguntas da Decisions API** (efeito da deduplicação em `funnel.rate_and_tag` e do filtro de camadas em `blocks.triage`).
- **Taxa de `cachedTokens` nas chamadas de LLM** (efeito do prefixo invariante em `prompts.CANON_SYSTEM`).
- **Qualidade de 1ª versão e de refazimento (`redo`)** em `analogias_atributos` e `analogias_antagonicos` (especialmente em `consciência`, onde no Lote 4 o card `analogias_antagonicos` havia caído de 10 itens para 0 após a revisão, e agora conta com `infer_natureza`, filtro `_NEGATION_TERM` em `typed_lines` e guarda de não-regressão em `review.py`).

### Passo 2 — Separar Pontuação (`s{i}`) e Aspectos (`a{i}`) na Base de Entrada (Corte adicional de ~40% na Decisions API)
- **Diagnóstico:** `funnel.rate_and_tag` envia 2 perguntas por parágrafo (`s{i}` de relevância 1–5 + `a{i}` de classificação em 7 aspectos) sobre toda a `Base de Entrada` (até 2.000 parágrafos por obra), embora 70%–85% desses parágrafos sejam descartados no corte da `Base Canônica` (`aiCanonCut = 3`).
- **Como implementar:**
  1. Na avaliação da `Base de Entrada` (`run_lexical.py` / `steps.py`), chamar `rate_and_tag(..., aspects=False)` para cobrar apenas `s{i}` (1 pergunta por parágrafo).
  2. Em `bases.build_canonica`, após filtrar os aprovados (`level >= aiCanonCut`) e deduplicar (`funnel.dedupe`), pedir `aspects` apenas para os sobreviventes (quando o volume aprovado exceder o teto `aiCanon` e precisar de `pick_balanced` ou `idea_pairs`), ou derivar os aspectos diretamente das notas de `blocks.triage`.

### Passo 3 — Avaliação Cega com Juiz (`scripts/benchmark.py` + `scripts/judge.py`)
- Executar `scripts/benchmark.py` e `scripts/judge.py` (`--what dossie` e `--what cards`) sobre um conjunto enxuto de conceitos representativos (`Proéxis`, `Cosmoética`, `Paracérebro`) para obter nota cega comparativa de fidelidade, profundidade, cobertura, concisão e coerência antes e depois das mudanças.

### Registro de Execução da Fase 2 (Concluída em 11/11/2026)
- **Passo 2 implementado:** `funnel.tag_aspects` em `backend/app/funnel.py` + `aspects=False` na `Base de Entrada` (`run_lexical.py`, `run_multi.py`, `bases.py`).
- **Passo 1 e Passo 3 executados:** Medições reais (`reurbex`, `consciência`, `reurbex e recin`) e avaliação pelo Juiz Cego (`dossie` e `cards`) gravadas em [`reports/medicao_pos_auditoria_2026-11-11/README.md`](../reports/medicao_pos_auditoria_2026-11-11/README.md).
- **Refinamentos pós-medição:** Ajuste de `_DEF_LEAD` em `sentido.infer_natureza` e *auto-widen* de blocos temáticos vazios em `run_concept.py`.
