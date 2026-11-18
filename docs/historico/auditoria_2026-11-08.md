# Auditoria técnica — 08/11/2026

Base: versão 1.4.177 (`496be37`). Escopo: `backend/app`, `frontend/src`, `scripts/`. Só diagnóstico: nenhum
arquivo de código foi alterado. A auditoria anterior (`AUDITORIA_2026-11.md`) foi feita na 1.4.82; desde então
vieram 95 versões, +11 mil / −3,8 mil linhas em 97 arquivos.

Critérios: os princípios karpathy (simplicidade primeiro, mudanças cirúrgicas, nada especulativo, metas
verificáveis). Prioridade = (impacto + risco) × (6 − esforço), notas de 1 a 5 (método da skill tech-debt).

**Ponto de partida (medido):** 425 testes do backend passando (58 s); `tsc` e ESLint limpos; ruff com 2 erros;
vulture e knip rodados como triagem, com cada achado conferido à mão por busca.

## Resumo executivo

1. **O código está saudável:** testes passam, tipos e lint limpos, nenhum arquivo órfão no frontend, e só 3
   módulos do backend sem teste direto (todos exercitados pelo pipeline).
2. **O custo continua concentrado na Decisions API:** na pesquisa *Técnica da Recéxis* (08/11), ela custou
   US$ 0,115 de US$ 0,146 (**78%**), com 1,15 M tokens de entrada. Três alavancas ainda não foram medidas: a
   cópia do hedging (≈12 de 109 chamadas pagas), as duas perguntas por trecho do funil e a falta de cache em disco
   da Decisions.
3. **A maior dívida nova são 25 Ajustes "aposentados":** saíram do menu e o frontend apaga o valor salvo,
   mas o backend ainda carrega os dois caminhos (padrão e alternativo) de cada um. Só o `benchmark.py --set`
   alcança o caminho alternativo.
4. **O código morto confirmado é pouco:** 5 funções/constantes, 1 Ajuste fantasma (`bridgeModel`) e 2 avisos
   do ruff.
5. **Há duplicações miúdas:** 3 funções idênticas em módulos diferentes, 2 rotinas de nota da Decisions que se
   sobrepõem, 4 listas de stopwords divergentes e o modelo `"gpt-6-luna"` fixo como fallback em 12 lugares
   (5 arquivos).
6. **Duas buscas próprias contrariam a regra de 06/11** ("cards leem os encontrados"): as vitrines e o reforço da
   Sistematização. Mantê-las ou não é decisão sua.

## Tabela de achados

Confiança: **certo** = verificado por busca, sem chamada dinâmica possível; **suspeito** = depende de chamada
dinâmica, de uso externo (script, benchmark) ou de um cenário que não foi reproduzido. **Fato** e **opinião**
vêm separados na descrição quando os dois aparecem.

### A. Código morto

| ID | Arquivo:linha | Descrição | Evidência | Impacto | Esforço | Risco da mudança | Confiança | Prior. |
|---|---|---|---|---|---|---|---|---|
| A1 | `app/mainserver.py:309` | `etymology()` (etimologia de dicionário externo) não é chamada pelo app; a Etimologia atual é `neology.etymology_card` | 0 chamadas em `app/`; só `tests/test_pipeline_offline.py:39` a substitui por um mock | baixo | P | baixo | certo | 10 |
| A2 | `app/config.py:50` | `SOURCE_YEARS` nunca é lida | 0 ocorrências fora da definição | baixo | P | baixo | certo | 10 |
| A3 | `app/citations.py:145` | `CitationBank.compact()` só é usada nos testes | só `tests/test_citations.py:29,33` | baixo | P | baixo | certo | 10 |
| A4 | `app/thesaurus/corpus_stats.py:63` | `doc_count()` (singular) nunca é chamada; todos usam `doc_counts()` | 0 chamadas | baixo | P | baixo | certo | 10 |
| A5 | `app/compound.py:47` | `compound_parts()` só é usada nos testes; o app usa `reading()` e `_thesaurus_parts()` | só `test_compound.py:28-30` e `test_cohesion.py:57-58` | baixo | P | médio (os testes a usam como porta de entrada para `_thesaurus_parts`) | certo | 8 |
| A6 | `app/bridge.py:53` | Ajuste fantasma: lê `st.get("bridgeModel")`, mas o campo não existe em `ResearchRequest` nem em `DEFAULTS`; o Pydantic descarta campos desconhecidos (sem `model_config`), então vale sempre `"gpt-6-luna"` | `grep bridgeModel`: só essa linha | baixo | P | baixo | certo | 10 |
| A7 | `app/run_multi.py:20`, `app/run_concept.py:19/25` | ruff: import sem uso (`_multi_query`); `log` importado de `run_common` e redefinido logo depois (o logger de `run_concept` passa a se chamar `app.run_concept`, e não `deepresearch.pipeline`) | `ruff check` | baixo | P | baixo | certo | 10 |

### B. Ajustes aposentados (caminhos que só o benchmark alcança)

| ID | Arquivo:linha | Descrição | Evidência | Impacto | Esforço | Risco da mudança | Confiança | Prior. |
|---|---|---|---|---|---|---|---|---|
| B1 | `frontend/src/lib/settings.ts:93-96` e os leitores no backend | **Fato:** 25 Ajustes saíram do menu e a migração apaga o valor salvo (o comentário diz: "empate no juiz cego, padrão sem alternativa melhor…"). Exemplos de caminho alternativo que ainda existe: `compSplit` (`steps.py:583`), `effortFloor` (`steps.py:333`), `defFirst` (`run_concept.py:128`, `prompts.py:341`), `compDedupe` (`run_concept.py:156`), `sistReforco`/`sistFileSearch` (`sistematizacao.py:586,607`), `hybridDedupe`/`semanticLiteral` (`run_side.py:41-42`), `thesaurusFunnel` (`run_lexical.py:59`, `run_multi.py:129,240`), `lexiconLayers` (5 leitores), `orchestratorAi` (`research.py:201`). **Opinião:** o caminho que perdeu o teste é complexidade sem uso. | sem controle no `SettingsPanel`; `scripts/benchmark.py:211` (`--set CHAVE=VALOR`) é a única entrada | médio | M (por Ajuste: P) | médio (cada remoção muda o que o benchmark consegue comparar) | certo quanto ao app; **depende de você** quanto ao benchmark | 15 |

### C. Vias duplicadas ou redundantes

| ID | Arquivo:linha | Descrição | Evidência | Impacto | Esforço | Risco da mudança | Confiança | Prior. |
|---|---|---|---|---|---|---|---|---|
| C1 | `app/interpret.py:193`, `app/orchestrator.py:209` | `_clean(text, limit)` idêntica nos dois módulos | corpo idêntico (AST) | baixo | P | baixo | certo | 10 |
| C2 | `app/citations.py:44`, `app/rerank.py:115` | `_excerpt()` idêntica; `EXCERPT_MAX` e `PASSAGE_CHARS` valem os dois 900 | corpo idêntico, só muda o nome da constante | baixo | P | baixo | certo | 10 |
| C3 | `app/textutil.py:10`, `app/thesaurus/text.py:19` | `strip_accents()` idêntica | corpo idêntico | baixo | P | baixo | certo | 10 |
| C4 | `app/rerank.py:120`, `app/funnel.py:53` | **Fato:** `rate_passages` e `rate_and_tag(..., aspects=False)` fazem a mesma pergunta "score" à Decisions; diferem no prazo (30 s contra `DECISIONS_FAST` = 8 s) e no formato do retorno. Usos: vitrines e semântica (`steps.py:803`) / funil, foco, relação. **Opinião:** uma função só, com o prazo como parâmetro. | leitura dos dois corpos | baixo | P | médio (o prazo é diferente de propósito?) | certo | 12 |
| C5 | `app/sistematizacao.py:357,402,439,485,551`; `graph.py:375,721,1076`; `main.py:769,793`; `bridge.py:53`; `run_focus.py:119` | **Fato:** o modelo `"gpt-6-luna"` está fixo como fallback em 12 lugares (5 arquivos), apesar de `job.settings` já vir mesclado com `DEFAULTS` (`pipeline.py:84`): na pesquisa, esses fallbacks nunca valem. Em `graph.py` e `main.py`, eles leem as configurações de pesquisas salvas, onde o fallback pode valer para relatórios antigos. Dois deles fixam o esforço em `"low"`, ignorando `sistEffort` (`sistematizacao.py:357,485`). **Opinião:** usar `DEFAULTS[...]` (ou nada); se mudar o padrão em `config.py`, essas linhas não acompanham. | `grep '"gpt-'` fora de `config.py` | baixo | P | baixo | certo | 20 |
| C6 | `textutil.norm`, `thesaurus/text.normalize`, `normalize_for_match`, `neology.fold`, `casing._norm` | **Fato:** cinco normalizações. `neology.fold` (`neology.py:120`) só chama `norm`, e `casing._norm` (`casing.py:18`) só chama `normalize_for_match`: são apelidos. `norm` mantém o hífen; `normalize_for_match` o troca por espaço. **Opinião:** chaves de módulos diferentes podem não casar em termo com hífen; nenhum defeito foi reproduzido. | leitura; contagem: `norm` 234 usos, `normalize_for_match` 54 | baixo | P (só os apelidos) | baixo | certo (apelidos) / suspeito (hífen) | 10 |
| C7 | `associations.py:42`, `funnel.py:112`, `neology.py:48`, `thesaurus/config.py:51` | Quatro listas de stopwords (138, 117, 138 e 105 palavras); cada par compartilha 74–89 palavras e nenhuma é igual a outra | comparação dos conjuntos | baixo | M | **alto** (muda o que entra e sai das listas) | suspeito (pode ser de propósito) | 9 |
| C8 | `app/main.py:118,293,315,400` | O validador `_case` (`normalize_term`) aparece 4 vezes, e os campos `glossaryMode`/`glossaryVersion`/`porteiraMode`/`lexicalMatch` repetem tipo e padrão em 2–3 modelos | linhas repetidas | baixo | P | baixo | certo | 8 |
| C9 | frontend: `fmt` ×5, `WORD_CARDS` ×2 (+ `bridge.CARDS` no backend), `CopyButton` ×2, `wideScreen` ×2, `cap` ×2 | Auxiliares miúdos copiados entre componentes (ex.: `ReportView.tsx:9`, `TermMatch.tsx:8`, `CanonView.tsx:24`, `results/audits.ts:8`) | busca por nome | baixo | P | baixo | certo | 10 |

### D. Otimização (custo e latência)

Dados da pesquisa `20261108-104608-3e81b8` (*Técnica da Recéxis*, padrões atuais): total US$ 0,146; Decisions
US$ 0,115 (109 chamadas pagas, 1.145.923 tokens de entrada); o LLM, 29 chamadas, US$ 0,032. Registro da Decisions:
97 chamadas esperadas, 7 lentas, maior espera 4,2 s.

| ID | Arquivo:linha | Descrição | Evidência | Impacto | Esforço | Risco da mudança | Confiança | Prior. |
|---|---|---|---|---|---|---|---|---|
| D1 | `app/funnel.py:53-69` | **Fato:** o funil faz duas perguntas por trecho (nota + aspecto), cada uma com o trecho de até 900 caracteres; as duas vão no mesmo lote. O aspecto só é usado nos trechos que entram na base (`pick_balanced`, `pick_for_section`, `idea_pairs`). **Opinião:** perguntar o aspecto só aos trechos acima do piso cortaria parte dos tokens, em troca de uma segunda rodada (~1 s). O ganho real precisa ser medido. | leitura; memória de 03/11 (cada trecho vai duas vezes) | **alto** | M | médio (latência; a cota por aspecto depende disso) | certo (fato) / a medir (ganho) | 21 |
| D2 | `app/mainserver.py:100,364` | **Fato:** o hedging dispara a cópia (o lote em duas metades) depois de 2,5 s, com lotes de até 400 perguntas; as duas chamadas são pagas. Nesta pesquisa: 7 lentas → ~12 chamadas pagas a mais (109 contra 97). **Opinião:** um prazo proporcional ao tamanho do lote evitaria cópias de lotes grandes que estão só lentos, sem estarem travados. | `decisions` e `llm.byStep` do `result.json`; constantes | médio | P | médio (os picos de ~21 s voltam a pesar) | certo (fato) / a medir (tokens) | 20 |
| D3 | `app/mainserver.py:324` | **Fato:** `llm()` tem cache em disco (`_cache_get`/`_cache_put`); `decide()`, não. Pesquisas repetidas (há 3× *cadeira*, 2× *estado mundial* e 2× *técnica da recéxis* em `reports/`) e as rodadas de benchmark pagam a Decisions de novo. **Opinião:** um cache com a mesma chave (entrada + perguntas + modelo) e o mesmo `llmCache`. | leitura | médio | M | baixo (desligável) | certo | 18 |
| D4 | `app/showcase.py:45-90`, `app/sistematizacao.py:512` | **Fato:** as vitrines fazem uma busca híbrida própria (BM25 + semântica + RRF + nota da Decisions) em EC e LO, e o reforço da Sistematização faz busca semântica própria. A regra de 06/11 diz que cards leem os encontrados, sem base paralela. **Decisão sua:** é exceção aceita ou deve ler os encontrados? | leitura; memória `cards-use-encontrados-base` | médio | G | alto | certo | 12 |

### E. Riscos

| ID | Arquivo:linha | Descrição | Evidência | Impacto | Esforço | Risco da mudança | Confiança | Prior. |
|---|---|---|---|---|---|---|---|---|
| E1 | `app/run_context.py:132,136`, `run_lexical.py:223`, `run_focus.py:134` | **Fato:** os mixins do `ResearchRun` compartilham estado por atributos criados fora do `__init__` e lidos com `getattr(self, "lex_done", None)`, `"sense_rows"`, `"rare_future"` e `"label_by_index"`. **Opinião:** se um nome mudar, a etapa segue em silêncio com o valor padrão. Declarar esses atributos no `__init__` resolve. | leitura | médio | P | baixo | certo | 20 |
| E2 | `app/prompts.py:810` | `legacy_modules` renomeia `sinonimia` para `sinonimologia` sempre que a segunda falta. O comentário diz que é só para pesquisas anteriores à 1.4.56, mas as pesquisas de hoje também gravam `sinonimia` (o card da Terminologia). Hoje elas sempre têm `sinonimologia` (inclusive com erro, `run_concept.py:397`); se algum dia não tiverem, a Sinonímia aparece como Sinonimologia. | 8 de 10 relatórios salvos têm as duas chaves; os 2 restantes são de relação, sem nenhuma | baixo | P | baixo | suspeito (cenário não reproduzido) | 15 |
| E3 | `backend/app` (todos) | `except Exception`: 181 (eram 143 na 1.4.82). Os 17 sem log foram revistos um a um: são fallbacks de propósito ("sem Thesaurus, vale o caminho normal"; "o erro já foi registrado na coleta"). Cinco repetem o padrão "pega o Thesaurus, normaliza, `resolve`" (`speller.py:157,291,663`, `interpret.py:144`, `graph.py:252`). | AST: 181 amplos, 17 sem rastro | baixo | P | baixo | certo | 8 |
| E4 | `frontend/src/components/Results.tsx` | Voltou a crescer: 647 linhas na 1.4.88, 828 hoje | `wc -l` | baixo | M | médio | certo | 6 |

### Falsos positivos (conferidos e descartados)

- **vulture em `main.py`:** rotas FastAPI e campos Pydantic; o FastAPI os chama por decorador.
- **`porteiraMode` e `porteiraReason`** (nenhuma leitura no backend): vão para `result.settings` e o frontend os
  exibe (`ReportView.tsx:281`, `SearchTerms.tsx:200`).
- **`thesaurus/builder.read_glossary`:** é usada por `scripts/build_thesaurus.py:29`.
- **Os três `_stem`** (`compound`, `family`, `associations`): regras diferentes de propósito (gênero e número;
  vogal final; prefixo para busca).
- **knip: 18 exports "sem uso" no frontend:** todos são usados no próprio arquivo; sobra só a palavra `export`.
- **vulture em `report_docx.py`/`megacons.py`:** atribuições de formatação do python-docx.

## Lotes de refatoração (para a Fase 2)

Cada lote é pequeno, independente e verificável; um commit e uma versão por lote. Para todos, a linha de base é
425 testes passando, `tsc`/ESLint limpos e ruff com 2 erros.

**L1 — Limpeza certa (A1–A4, A7, C1–C3).** Remover `etymology` (e o mock correspondente no teste), `SOURCE_YEARS`,
`compact` (e as 2 asserções dele), `doc_count`, o import sem uso e a redefinição de `log`; deixar uma só cópia de
`_clean`, `_excerpt` e `strip_accents`.
*Sucesso:* ruff sem erros; vulture sem esses nomes; testes passando (menos as asserções removidas); nenhuma mudança
de comportamento (só remoções e troca de import).

**L2 — Modelos e Ajuste fantasma (A6, C5).** Trocar os `"gpt-6-luna"` de fallback por `DEFAULTS[...]` e decidir o
`bridgeModel`: ele vira um Ajuste de verdade ou sai.
*Antes, pergunto a você:* o esforço `"low"` fixo em `sistematizacao.py:357,485` é de propósito?
*Sucesso:* nenhum literal `"gpt-…"` fora de `config.py` (salvo as constantes nomeadas: `interpret.MODEL`,
`orchestrator.MODEL`, `speller.MATCH_*`, `rare.SYN_MODEL`); testes passando; o Relatório de uma pesquisa mostra os
mesmos modelos de antes.

**L3 — Estado dos mixins (E1).** Declarar `lex_done`, `sense_rows`, `rare_future` e `label_by_index` no `__init__`
do `ResearchRun` e ler sem `getattr`.
*Sucesso:* testes passando; uma pesquisa real conclui com os mesmos cards.

**L4 — Guarda do `legacy_modules` (E2).** Teste que reproduz "`sinonimia` sem `sinonimologia` numa pesquisa
atual" e a condição que a distingue de uma pesquisa antiga (pela versão gravada).
*Sucesso:* o teste novo passa; os relatórios antigos continuam abrindo com a Sinonimologia.

**L5 — Medir antes de otimizar (D1–D3).** Sem mudar o app: rodar o script de medição da memória de 03/11 em 3
termos e separar (a) os tokens das perguntas de aspecto, (b) os tokens pagos pelas cópias do hedging e (c) quanto
um cache economizaria numa repetição.
*Sucesso:* uma tabela de números. Com ela você decide D1, D2 e D3, e cada um vira um lote próprio, conferido com o
benchmark e o juiz.

**L6 — Ajustes aposentados (B1), um por vez.** Para cada Ajuste que você confirmar como encerrado: tirar o caminho
alternativo e a chave de `DEFAULTS`, `ResearchRequest` e `settings.ts`.
*Sucesso por Ajuste:* testes passando (os que testavam o caminho alternativo saem junto); `benchmark.py --set` com
a chave removida avisa em vez de ignorar em silêncio.

**L7 — Miúdos do frontend e do `main.py` (C6 apelidos, C8, C9).** Opcional.
*Sucesso:* `tsc`, ESLint e Vitest limpos; a tela não muda.

## O que não vale mexer (agora)

- **Renomear os 55 nomes "privados" que `steps.py` exporta:** muita mudança, nenhum comportamento muda.
- **Unificar as 4 listas de stopwords (C7) sem benchmark:** cada lista decide o que entra em associados,
  semelhança de ideias e Neologia; mexer nelas muda os resultados.
- **Juntar as 4 funções `occurrences*` do `mainserver.py`:** são pequenas, cada uma com um formato de pedido.
- **Quebrar de novo `Results.tsx`, `FamilyView.tsx` e `GraphView.tsx` (E4):** a última divisão rendeu pouco; só
  vale se uma mudança de funcionalidade passar por lá.
- **Os 17 `except` sem log (E3):** são fallbacks comentados; um auxiliar para o Thesaurus só se L2/L3 já passarem
  por esses arquivos.
- **A busca do caderno no Word (`report_docx.py:1039`)** completa a lista com parágrafos BM25 quando faltam os
  guardados; é intencional e documentado.
- **Os 3 `_stem`:** regras diferentes de propósito.

## Decisões que dependem de você

1. **B1:** quais Ajustes aposentados ainda servem ao benchmark e quais podem perder o caminho alternativo?
2. **D4:** vitrines e reforço da Sistematização: exceção aceita ou devem ler os encontrados?
3. **L2:** o esforço `"low"` fixo em duas chamadas da Sistematização é de propósito?
4. **Ordem:** a sugerida é L1 → L3 → L2 → L4 → L5 (medição) → L6 → L7.

## Situação (Fase 2, 08/11/2026)

Decisões do usuário: (1) os Ajustes aposentados ficam a meu critério; (2) vitrines e Sistematização leem os
encontrados, **sem exceções**; (3) a Sistematização segue o esforço do Ajuste, e um bloco novo «Modelos e esforços»
reúne todos os papéis de IA. Aprovadas também: tirar a interpretação editorial (CONSTECA); manter a Cronologia, as
contagens e a consulta do verbete pelo título.

| Versão | Lote | O que mudou |
|---|---|---|
| 1.4.178 | Modelos (com L2, A6, C5) | `config.AI_ROLES` + `role_model`: 12 papéis de IA com modelo e esforço nos Ajustes (bloco «Modelos e esforços», botões «Tudo em luna · baixo» e «Padrões indicados»); orquestrador, leitura da consulta, corretor, ponte, sinônimos do conceito raro, grafo e a 2ª tentativa da conferência deixaram de ser fixos; `bridgeModel` passou a valer; a Sistematização segue o esforço do Ajuste em todas as chamadas; a validação recusa modelo ou esforço inválido em qualquer papel; os seletores espalhados saíram da Redação; a opção «o mesmo» do raciocínio saiu (o servidor já a trocava pelo padrão). |
| 1.4.179 | D4, encontrados | Vitrines escolhem verbetes e pensatas entre os encontrados (`showcase.from_found`), sem busca própria nem nota nova; Remissiologia idem; saíram o reforço semântico dos blocos (`run_concept.reinforce`) e da Sistematização, a busca nos arquivos (`file_search`) e a interpretação editorial (CONSTECA). |
| 1.4.180 | L6 (B1) | Os 20 Ajustes aposentados saíram do código (servidor, padrões, tipos, Relatório e Word); `benchmark.py --set` avisa chave desconhecida (`/api/options` informa `settingsKeys`). Voltaram ao menu, no bloco de modelos: `effort`, `compEffort`, `sistEffort`, `porteiraMatchModel`, `porteiraMatchEffort`. |
| 1.4.181 | L1 | Saíram `mainserver.etymology`, `SOURCE_YEARS`, `CitationBank.compact`, `CorpusStats.doc_count`, o import sem uso e a redefinição de `log`; `_clean`, `_excerpt` e `strip_accents` com uma cópia só. ruff limpo. |
| 1.4.182 | L3 (E1) | O estado que as etapas compartilham (`label_by_index`, `lex_done`, `sense_rows`, `rare_future`, `layer_future`, `part_syn`, `sem_raw_future`, `sem_payload`, `show_closed/stored`) é declarado no `__init__`; nenhum `getattr(self, …)` nas etapas. |
| 1.4.183 | L4 (E2) | `legacy_modules` só renomeia a Sinonímia antiga (a que citava [T#]); teste novo. |
| 1.4.184 | L7 (C6, C8, C9) | Apelido `neology.fold` removido; validador do termo como tipo `Term` (era repetido em 4 pedidos); `fmt`, `cap`, `wideScreen` e `WORD_CARDS` com uma cópia só no frontend. Os dois `CopyButton` ficam (estilos diferentes). |
| 1.4.185 | correção | Na relação, as vitrines ficavam vazias (os conceitos não têm base própria): passaram a ler os encontrados da relação; teste de regressão. |
| 1.4.186 | D3 | Cache da Decisions por pergunta (entrada + pergunta, sem o nome posicional), em SQLite ao lado do cache do LLM, com o mesmo Ajuste «Respostas em cache» e a mesma validade; recusas e erros não ficam guardados. O Relatório mostra quantas respostas vieram do cache. |
| 1.4.187 | revisão (graves) | /code-review high: vitrine desiste quando a pesquisa termina com erro; a porteira pede os sinônimos com o modelo dos Ajustes; o Ajuste de cache vale na Decisions também fora da pesquisa (porteira, grafo); «o mesmo» do raciocínio volta a ser o modelo das seções. |
| 1.4.188 | revisão (demais) | Cache da Decisions: chave com o modelo que o MainServer informa, limpeza do vencido, uma conexão por thread, Relatório sem contar chamadas só do cache; Sinonímia antiga sem citações reconhecida; duração das vitrines sem a espera pela base; nota 0 ≠ sem nota; banco de citações sem ramos mortos; comentários e Relatório (papéis por id) acertados. |
| 1.4.189 | desenho, item 1 | Entregas entre as etapas (`app/handoff.py`): encontrados, pool, bases numeradas e lista da Neologia; quem espera desiste se a pesquisa acabar. |
| 1.4.190 | desenho, itens 1 e 4 | As duas últimas esperas feitas à mão (léxica para o Sentido; semântica para a relação) viram entregas; campos de modelo/esforço gerados de `AI_ROLES` e teste que confere backend × frontend. |
| 1.4.191 | grafia | Formas coladas de 3 e 4 palavras voltam com hífen («reurbexofiextransmigrex» → «reurbex-ofiex-transmigrex»; +195 na tabela, versão 2); a pesquisa gravada recalcula a grafia exibida ao abrir. |
| 1.4.192 | citações | O mesmo parágrafo com a posição escrita de dois jeitos (glossário «2187:0-353», Sentido pelo corpus «2187») ganhava dois números (T1 e T349 na pesquisa da Reurbex): o banco reconhece o trecho também pela obra e pelo texto. |
| 1.4.193 | interface | Cards com mais de um bloco (Locuções, Cronologias, Definologia): título de bloco com ícone e contagem, respiro e linha fina entre os blocos. |

Verificação: 415 testes no backend e 45 no frontend; ruff, tsc e ESLint limpos. Pesquisas reais no backend de
verificação (porta 8021): *recéxis* e *proéxis* (12 verbetes, 12 pensatas, Sistematização com 10 seções e
Remissiologia, sem avisos) e *Recin e Recéxis* em relação (12 verbetes e 12 pensatas depois da correção). O bloco
«Modelos e esforços» foi conferido na tela (padrões e os dois botões).

### L5 — medição da Decisions API (1.4.185, padrões atuais, obras LO + DAC + EC)

Interceptação de `mainserver._session.post` numa pesquisa real (script fora do repositório; nada mudou no app).
Tokens de entrada da Decisions; aspecto e nota rateados pelos caracteres de cada pergunta.

| Pesquisa | Chamadas | Tokens | Perguntas de aspecto | Perguntas de nota (funil) | Cópias do hedging |
|---|---|---|---|---|---|
| Cosmoética | 114 | 1.625.612 | 285.283 (18%) | 333.841 (21%) | 574 (0,04%) |
| Tenepes | 121 | 1.548.189 | 214.443 (14%) | 287.723 (19%) | 598 (0,04%) |
| Cadeira | 50 | 296.722 | 7.372 (2%) | 12.497 (4%) | 0 |

Repetição (Cadeira duas vezes seguidas): **288.132 de 298.287 tokens (97%)** da 2ª rodada repetiam pedidos idênticos
da 1ª.

Conclusões:
- **D2 (hedging): não vale mexer.** As cópias custaram menos de 0,05% dos tokens; o registro de 08/11 (12 chamadas a
  mais) foi um pico.
- **D1 (aspecto só acima do piso): ganho limitado.** As perguntas de aspecto são 14–18% dos tokens nos termos com muito
  corpus, e parte delas continuaria (os trechos que entram na base). Economia realista: menos de 10%, com uma rodada a
  mais de latência.
- **D3 (cache da Decisions): o maior ganho para repetições.** Repetir um termo (refazer a pesquisa, rodadas de benchmark)
  repaga ~97% dos tokens. Não reduz a 1ª pesquisa de um termo.
  *Feito em 1.4.186.* «cadeira» 4 vezes seguidas: 1ª com 675 perguntas e 69 s de espera; 2ª com 570 do cache e 1,3 s
  (o resto eram respostas que tinham faltado na 1ª, nos picos); 3ª e 4ª com todas do cache, 0 s e 0 tokens.
  O benchmark segue com o cache desligado (`llmCache: False`), de propósito.
- **~60% dos tokens não são o funil de notas.** Vêm das outras perguntas (triagem por bloco, mesma ideia, apoio das
  citações, distribuição da Sistematização, Neologia…). Antes de otimizar, convém medir por etapa.
