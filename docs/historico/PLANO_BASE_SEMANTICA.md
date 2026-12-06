# Plano Técnico — Aproveitamento Estratégico da Base Semântica (`MainServer` ↔ `Deep-v3`)

> **Encerrado em 06/12/2026 (STATUS, item 21), por decisão do dono.** A Fase 1 foi feita. Da Fase 2, o
> *max-pooling* por pedaço (2.1) virou o item 22 do STATUS, e o MMR na borda da canônica (2.3) já estava feito. O
> resgate semântico dos blocos fracos (2.2) foi **descartado**: ele buscaria no corpus depois de formada a base de
> entrada, o que a ADR 0001 proíbe. A Fase 3 (piloto do `text-embedding-3-large`) virou o item 23.

**Data:** 23/11/2026  
**Status:** Implementação parcial — documento de referência técnica (confronte sempre com `backend/app/mainserver.py`, `run_side.py`, `funnel.py` e [PLANO_MESTRE_AJUSTE_INTEGRAL_2026-11-24.md](historico/PLANO_MESTRE_AJUSTE_INTEGRAL_2026-11-24.md): `ms.vectors()` com suporte a `ec_wv`/`ec_authors` e batching SQLite ativo, glossário reconectado em `run_side.py`, calibração por obra ativada no limiar padrão e MMR ativo no funil e nos blocos; `ficha.py` segue em 2 etapas sem `vetores()`).  
**Escopo:** Otimizar o uso dos 17 índices semânticos pré-computados do `MainServer` (`83.187` parágrafos → `134.571` chunks, `394,3 MB` em `float16`) pelo `Deep-v3`, visando **maior precisão editorial, menor latência/custo e zero perda de recall na Base Canônica**.

---

## 1. Princípio Inegociável — Proteção Total da Base Canônica (Zero Perda de Recall)

A Base Canônica (`ADR 0001`) continua sendo o **pilar soberano de abrangência e rastreabilidade** da pesquisa profunda:

1. **Vetores nunca funcionam como "guilhotina" de descarte léxico:** nenhum parágrafo encontrado pela busca léxica abaixo do teto `aiPool` (1.000/obra) é descartado por cosseno baixo. Em um corpus técnico e conciso como o da Conscienciologia, uma pensata curta ou distinção rara pode ter similaridade vetorial moderada e ainda assim ser um trecho nota 9–10.
2. **A semântica atua de forma *aditiva*, *organizadora* e *substitutiva de custo*:**
   - **Substituição pura (zero risco ao recall):** reutilizar vetores já pré-computados no disco (`/api/semantic/vectors`) em vez de re-embedar na OpenAI; trocar `use_rag=True` remoto pelo vetor composto local (`termo + acepção`).
   - **Ganho líquido de recall:** resgate semântico dirigido para blocos que ficaram com base fraca (`fraca=True`) e *max-pooling* por chunk na `ficha.py` para não perder frases valiosas escondidas em parágrafos longos.
   - **Organização inteligente sob teto:** quando um termo muito amplo excede `aiPool` (ex.: 6.000+ ocorrências) ou quando a canônica empata na borda dos `aiCanon = 400`, usar vetores para **priorizar substantividade e diversidade (MMR suave)** — preservando sempre todos os trechos fixos, definidores profundos e notas de topo.

### Garantias explícitas para a Base Canônica
| Etapa | Regra garantida | Efeito no recall |
| :--- | :--- | :--- |
| **Abaixo de `aiPool` (≤ 1.000/obra)** | 100% dos candidatos léxicos vão para a Decisions API; **zero corte por cosseno**. | **Neutro (0% de perda)** |
| **Acima de `aiPool` (> 1.000/obra)** | Fila combinada (`BM25 + cosseno(termo+acepção) + definidores profundos`) escolhe quais 1.000 entram. | **Positivo** (mais trechos substantivos vs BM25 puro) |
| **Deduplicação pré-Decisions** | Apenas quase-cópias literais (`cos >= 0.96` + alta sobreposição textual). | **Neutro** (remove só duplicatas reais) |
| **Cota `aiCanon = 400`** | Fixos e notas altas (≥ 8/10) entram todos; MMR suave só desempata a borda intermediária. | **Positivo** (mais diversidade de aspectos) |
| **Blocos fracos (`fraca=True`)** | Resgate semântico dirigido **adiciona** trechos que a léxica não pegou, entrando via Base Canônica (`[T#]`). | **Positivo** (ganho líquido de recall) |
| **Roteamento da `ficha.py`** | *Max-pooling* por chunk impede diluição de frases valiosas em parágrafos longos. | **Positivo** (menos itens perdidos/fora de fronteira) |

> **Integração com o Modo BOT:** as melhorias deste plano (`ms.vectors()`, vetor composto `termo + acepção` e *max-pooling* por chunk) também aceleram diretamente o Mini-Funil e a recuperação de trechos do [PLANO_MODO_BOT_ONTOLOGICO.md](PLANO_MODO_BOT_ONTOLOGICO.md).

---

## 2. Diagnóstico Atual (Linha de Base)

| Ponto atual | O que ocorre hoje | Impacto |
| :--- | :--- | :--- |
| `ficha.py:vetores()` | Re-embeda até 400 parágrafos da canônica via `POST /api/semantic/embed` (OpenAI). | Custo e latência desnecessários; `ms.vectors()` (`/api/semantic/vectors`) existe em `mainserver.py` mas tem **0 chamadores**. |
| `run_side.py:semantic_raw()` | Chama `semantic_overview(..., use_rag=True)` no Deep Research. | Dispara 1 chamada LLM + `file_search` remoto no MainServer, **ignorando a acepção** confirmada na Porteira. |
| `ficha.py` (`K_VET = 4`) | Calcula cosseno contra 1 único vetor médio do parágrafo inteiro (até 1.800 chars). | Em parágrafos longos, 1 frase de *Terapeuticologia* ou *Desambiguação* se dilui na média → contribui para os ~16% de fronteira cruzada. |
| `config.py` (`semanticMinScore = 0.45`) | Valor fixo abaixo até da média aleatória (`0.49–0.53`); na prática o MainServer aplica `recommended_min_score` (`0.60–0.85`). | Interface dos Ajustes passa impressão imprecisa sobre o corte real por obra. |
| `MainServer/data/semantic/` | 17 obras em `text-embedding-3-small` (anisotropia alta: `p99` aleatório chega a `0.80–0.82` em `dupla`/`zefiro`). | Espaço vetorial comprimido dificulta separar sinal fino de vocabulário conscienciológico genérico. |

---

## 3. Fases de Implementação

### Fase 1 — Ganhos Rápidos, Seguros e Sem Risco ao Recall (`Deep-v3`)

#### 1.1 Ativar `/api/semantic/vectors` em `ficha.py`
- **Alvo:** `Deep-v3/backend/app/ficha.py` (`vetores()`), `Deep-v3/backend/app/blocos_run.py` (passar `sourceId` + `row` junto com os textos da canônica).
- **Como funciona:**
  1. Consultar `ms.vectors([(indexId, row), ...], row_base="lexical")` em lotes de até 500 (zero chamada à OpenAI).
  2. Para qualquer item que retornar `vector: None` (ex.: parágrafo expandido por cluster ou fonte sem índice semântico), aplicar *fallback* automático para `ms.embed()` apenas nos faltantes.
- **Resultado esperado:** economia de ~100% nas chamadas de embedding da ficha, redução de 1–3s por pesquisa e vetores 100% consistentes com os índices do MainServer.

#### 1.2 Substituir `use_rag=True` pelo vetor composto local (`termo + sentido/acepção`)
- **Alvo:** `Deep-v3/backend/app/run_side.py` (`semantic_raw()`).
- **Como funciona:**
  - Reutilizar a lógica já implementada em `corpus_semantic_query()` (`0.7 * embed(query) + 0.3 * embed(contexto)`), compondo o vetor com a **acepção confirmada na Porteira** + síntese de sentido local (`sense_ready()`).
  - Passar `vector=vector` e `use_rag=False` para `ms.semantic_overview(...)`.
  - Manter *fallback* para `use_rag=False` por texto puro se o embedding falhar.
- **Resultado esperado:** elimina 1 chamada LLM + `file_search` remoto por pesquisa, reduz latência da etapa semântica e faz a busca semântica respeitar a acepção escolhida pelo usuário.

#### 1.3 Clareza no ajuste `semanticMinScore` (UX + Config)
- **Alvo:** `Deep-v3/backend/app/config.py` e `Deep-v3/frontend/src/components/SettingsPanel.tsx`.
- **Como funciona:**
  - Exibir na UI que o corte respeita a **calibração por obra do MainServer** (`recommended_min_score`), ou oferecer perfis claros (*Calibrado por obra* / *Mais amplo* / *Mais estrito* via offset relativo ao `recommended_min_score`, em vez de um número absoluto `0.45` que fica inativo em 100% das obras).

---

### Fase 2 — Mais Recall e Precisão na Base Canônica e nos Blocos (`MainServer` + `Deep-v3`)

#### 2.1 *Max-pooling* por chunk na classificação de blocos (`ficha.py`)
- **Alvo:**
  - `MainServer/app/core/semantic_vectors.py` + `app/routers/semantic.py`: opção `mode: "mean" | "chunks"` em `/api/semantic/vectors` (ou endpoint `/api/semantic/score-chunks` que recebe `(items, prototypes)` e devolve diretamente a matriz `(N_paragrafos × N_blocos)` com o **máximo cosseno entre os chunks** de cada parágrafo, sem trafegar milhares de vetores pela rede!).
  - `Deep-v3/backend/app/ficha.py`: usar a matriz de max-pooling para escolher os `K_VET` blocos candidatos de cada trecho (e avaliar subir `K_VET` de `4` para `5` ou `6`).
- **Por que melhora a Base Canônica e os blocos:** nenhum parágrafo longo perde uma frase crucial de *Terapeuticologia*, *Criteriologia* ou *Desambiguação* por diluição na média.

#### 2.2 Resgate semântico aditivo para blocos fracos (`fraca=True`)
- **Alvo:** `Deep-v3/backend/app/blocos_run.py` / `Deep-v3/backend/app/bases.py`.
- **Como funciona (respeitando ADR 0001):**
  - Após a 1ª passagem da ficha, se algum bloco relevante ficar abaixo do mínimo (`fraca=True`), disparar uma busca semântica dirigida usando o vetor `0.5 * embed(termo + acepcao) + 0.5 * embed(bloco.escopo_de(termo))` nas mesmas obras selecionadas (top 15–20 candidatos novos).
  - Os candidatos novos entram **pela porta oficial**: passam pela avaliação da Decisions API e, se aprovados acima do corte, são incorporados à **Base Canônica** (recebendo `[T#]` único no `CitationBank` antes do selo final) e à base do bloco.
- **Resultado esperado:** aumento direto de cobertura em blocos que hoje ficam vazios/ralos em termos compostos, **sem jamais remover nada** que a busca léxica encontrou.

#### 2.3 Deduplicação segura e diversidade (MMR suave) na borda da Base Canônica
- **Alvo:** `Deep-v3/backend/app/funnel.py`.
- **Regras rígidas de preservação de recall:**
  1. **Deduplicação pré-Decisions apenas para quase-duplicatas** (`cos >= 0.96` com sobreposição textual alta — ex.: mesma pensata repetida em obras diferentes), preservando sempre o registro com melhor metadado/obra.
  2. **Abaixo de `aiPool` (1.000/obra): zero corte vetorial** — todos os parágrafos léxicos seguem para a Decisions API.
  3. **Acima de `aiPool` (termos ultra-frequentes como *Consciência*):** usar `BM25 + cosseno(conceito+acepção) + definidores profundos` para escolher os 1.000 candidatos da obra (substituindo BM25 puro no excedente).
  4. **MMR suave apenas na zona de empate da cota `aiCanon = 400`:** todos os trechos de nota máxima (ex.: ≥ 8/10) e todos os trechos fixos entram obrigatoriamente; apenas na faixa intermediária que compete pelas últimas vagas até 400 aplica-se penalidade leve por redundância vetorial (`cos > 0.90` com trecho já selecionado), garantindo que subtemas raros não sejam expulsos por 15 repetições do mesmo ponto.

---

### Fase 3 — Salto Estrutural nos Índices do `MainServer` (Benchmark Controlado)

#### 3.1 Experimento A/B: `text-embedding-3-small` vs `text-embedding-3-large` (1536d Matryoshka)
- **Hipótese:** `text-embedding-3-large` truncado nativamente via API para `dimensions=1536` ocupa **exatamente os mesmos 394,3 MB** em disco (`float16`), mas reduz a anisotropia no corpus homogêneo da Conscienciologia, abrindo a distância entre pares aleatórios (`p99`) e matches semânticos reais.
- **Protocolo de teste (baixo custo, < US\$ 0,30):**
  1. Reindexar em diretório paralelo de teste apenas **2 obras** (`ec` e `dac`) com `text-embedding-3-large` (`dimensions=1536`).
  2. Comparar `score_calibration` (`meanSimilarity`, `p95`, `p99`, `recommended_min_score`).
  3. Rodar `scripts/benchmark.py` em 5 termos de referência (incluindo termos com acepções como *Consciência* e compostos como *Ciclo Recéxis-Recin*) comparando recall na canônica e taxa de `fronteira` nos blocos.
  4. Só reindexar as 17 obras (~US\$ 2–3 de custo único) se o ganho no benchmark for mensurável e consistente.

---

## 4. Critérios de Validação e Aceite

Nenhuma fase entra em produção sem passar por:
1. **Suíte offline completa:** `pytest` (incluindo `test_editorial_replay.py`), `ruff`, `tsc -b`, `eslint`, `vitest`.
2. **Benchmark de não-regressão de recall (`scripts/benchmark.py compare`):**
   - Comparar *antes* vs *depois* nos termos de referência (`Consciência`, `Autopesquisa`, `Paradireito e Cosmoética`, `Ciclo Recéxis-Recin`, `Princípio da Descrença`).
   - **Critério obrigatório:** cobertura da Base Canônica e notas dos blocos ≥ linha de base; redução mensurável de latência/custo na Fase 1 e redução de `fronteira` na Fase 2.

---

## 5. Checklist de Execução

- [x] **Fase 1 (Deep-v3 — rápida, zero risco ao recall):**
  - [x] Integrar `ms.vectors()` em `ficha.py:vetores()` com *fallback* para `ms.embed()`.
  - [x] Substituir `use_rag=True` em `run_side.py:semantic_raw()` pelo vetor composto `termo + sentido/acepção`.
  - [x] Alinhar exibição/comportamento de `semanticMinScore` nos Ajustes com `recommended_min_score`.
  - [ ] Validar com `benchmark.py compare` em rodada ao vivo.
- [ ] **Fase 2 (MainServer + Deep-v3 — recall e fronteiras):**
  - [ ] Expor `score-chunks` (ou *max-pooling* por chunk) no `MainServer` e conectar em `ficha.py`.
  - [ ] Implementar resgate semântico aditivo para blocos `fraca=True` (entrando via Base Canônica + `CitationBank`).
  - [x] Adicionar MMR vetorial via `/api/semantic/vectors` na borda da cota `aiCanon` (sem descarte abaixo do teto).
  - [ ] Medir impacto em `fronteira`, blocos vazios e custo da Decisions API.
- [ ] **Fase 3 (MainServer — evolução do índice):**
  - [ ] Rodar piloto A/B `text-embedding-3-small` vs `text-embedding-3-large` (1536d) em `ec` e `dac`.
  - [ ] Decidir reindexação completa das 17 obras com base em dados reais.
