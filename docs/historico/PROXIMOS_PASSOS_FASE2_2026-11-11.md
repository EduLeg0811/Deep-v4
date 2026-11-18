# Plano de Próximos Passos (Fase 2) — Deep-Gemini (11/11/2026)

Este documento registra os **3 próximos passos recomendados** após a conclusão das 6 etapas do plano de auditoria e otimização ([`docs/PLANO_AUDITORIA_E_OTIMIZACAO_2026-11-11.md`](./PLANO_AUDITORIA_E_OTIMIZACAO_2026-11-11.md)).

---

## Passo 1 — Rodada de Medição Real Comparativa (Contra o Lote 4) — *Prioridade 1*

### Objetivo
Comparar diretamente, em execução real com o MainServer (`llmCache: "refresh"`), os resultados antes e depois das 6 etapas usando exatamente as 3 consultas de referência de `reports/medicao_lote4_2026-11-09/README.md`:
1. `reurbex` (conceito único, médio porte)
2. `consciência` (conceito amplo, teste de estresse do funil e da revisão)
3. `reurbex e recin` (`multiMode: "each"`, dois conceitos + relação)

### O que medir e conferir
- **Decisions API (`result.llm.byStep.decisoes` e `result.decisions`):**
  - Queda no total de perguntas e no custo em dólares (efeito da deduplicação em `funnel.rate_and_tag` e do filtro prévio de camadas léxicas em `blocks.triage`).
- **Prompt Caching da OpenAI (`result.llm`):**
  - Aumento de `cachedTokens` nas chamadas dos cards temáticos e de revisão (efeito do prefixo invariante em `prompts.CANON_SYSTEM`).
- **Qualidade dos Cards e Revisão (`result.reviews` e `result.modules`):**
  - Verificar se `analogias_atributos` e `analogias_antagonicos` passam de primeira com a ancoragem de `natureza` (`sentido.infer_natureza`) e o filtro `_NEGATION_TERM` (`prompts.typed_lines`).
  - Confirmar em `consciência` que `analogias_antagonicos` não sofre mais regressão para 0 itens após a revisão (`review.run_review` + `_keep_if_valid`).

---

## Passo 2 — Separar Pontuação (`s{i}`) e Aspectos (`a{i}`) na Base de Entrada — *Prioridade 2*

### Diagnóstico
Em `funnel.rate_and_tag`, cada parágrafo da `Base de Entrada` (até `aiPool = 2000` por obra) ainda recebe **2 perguntas** na Decisions API:
- `s{i}`: poder explicativo (escala 1–5)
- `a{i}`: aspecto principal do conceito (`definicao`, `caracteristicas`, `contextos`, `relacoes`, `contrapontos`, `fenomenos`, `atributos`)

Como **70% a 85%** dos parágrafos da `Base de Entrada` têm nota `< aiCanonCut` (3) e são descartados antes de entrar na `Base Canônica`, a pergunta `a{i}` é paga sem necessidade para a grande maioria dos trechos.

### Roteiro de Implementação
1. **Fase de Entrada (`run_lexical.py`, `run_multi.py`, `steps.py`):**
   - Passar `aspects=False` nas chamadas de `funnel.rate_and_tag` que pontuam a `Base de Entrada` bruta (cortando pela metade o número de perguntas dessa etapa).
2. **Fase Canônica (`bases.py` / `funnel.py`):**
   - Criar `funnel.tag_aspects(input_text, entries)` para classificar `aspects` **apenas** nos parágrafos aprovados no corte (`level >= cut`) e já deduplicados por shingles (`funnel.dedupe`), antes de `idea_pairs` e `pick_balanced`.
   - Alternativamente, reutilizar diretamente as notas de `blocks.triage` para popular os aspectos dos trechos da `Base Canônica`.

---

## Passo 3 — Avaliação Cega com Juiz (`scripts/benchmark.py` + `scripts/judge.py`) — *Prioridade 3*

### Objetivo
Medir de forma cega (com inversão de posição A/B para eliminar viés de ordem) a qualidade textual do Dossiê e dos Cards antes e depois das mudanças.

### Comandos de Execução
```powershell
# 1. Rodar o banco de comparação (com backend na porta 8020 e MainServer ativo)
python scripts/benchmark.py run pos-auditoria-2026-11-11

# 2. Comparar métricas estruturais (citações, itens, tempo, custo) contra uma rodada anterior
python scripts/benchmark.py compare <rotulo-anterior> pos-auditoria-2026-11-11

# 3. Rodar o juiz cego para a Compreensão (Dossiê) e para os Cards
python scripts/judge.py <rotulo-anterior> pos-auditoria-2026-11-11 --what dossie
python scripts/judge.py <rotulo-anterior> pos-auditoria-2026-11-11 --what cards
```


---

## Status de Execução da Fase 2 (Concluída em 11/11/2026)

Todos os 3 passos acima foram executados e validados:
1. **Passo 2 implementado:** `funnel.tag_aspects` (`backend/app/funnel.py`), `bases.build_canonica` (`backend/app/bases.py`), `run_lexical.py` e `run_multi.py` agora separam a pontuação `s{i}` (na `Base de Entrada`, com `aspects=False`) da classificação de aspectos `a{i}` (aplicada apenas aos trechos aprovados para a `Base Canônica`).
2. **Passo 1 executado:** As 3 consultas de referência (`reurbex`, `consciência` e `reurbex e recin` em modo `each`) foram medidas sem cache e gravadas em [`reports/medicao_pos_auditoria_2026-11-11/`](../reports/medicao_pos_auditoria_2026-11-11/README.md).
3. **Passo 3 executado:** O Juiz Cego (`gpt-6.1-sol`, `high`) avaliou `reurbex` e `consciência` (Dossiê e Cards) contra o Lote 4 (tanto pelo protocolo padrão de `scripts/judge.py` quanto com resolução das citações `[T#]` próprias de cada rodada), com resultados detalhados em [`reports/medicao_pos_auditoria_2026-11-11/README.md`](../reports/medicao_pos_auditoria_2026-11-11/README.md).
4. **Refinamentos adicionais pós-medição:**
   - `sentido.infer_natureza`: remoção de prefixo `**Definição.**` / `**Definologia.**` (`_DEF_LEAD`) e inclusão de `mudança / transformação / renovação` em `processo`.
   - `run_concept.py` (`thematic`): ampliação automática imediata (`widen_theme`) quando um bloco temático retorna vazio na 1ª chamada e há mais trechos disponíveis no corte da `Base Canônica`.
