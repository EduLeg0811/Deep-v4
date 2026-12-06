# Auditoria estratégica independente — Deep-v4 (DeepResearch · Conscienciologia)

**Data:** 06/12/2026 · **HEAD auditado:** `c3acd7e` ("allok", 05/12) · **Versão declarada:** 1.7.032 (`frontend/package.json`)
**Escopo:** só leitura. Nenhum código foi alterado.

**Legenda:** **[F]** é um fato verificado (comando ou arquivo citado). **[I]** é uma inferência, com o raciocínio. **[H]** é uma hipótese ainda a verificar.

**O que foi rodado:**

| Verificação | Resultado |
|---|---|
| `python -m pytest -q` (backend) | **5 falhas, 743 aprovados**, 86 s |
| `ruff check app tests` | 4 erros F401 |
| `ruff --select C901` | 121 funções acima de complexidade 10 |
| git log, shortlog e diffstat | 94 commits |
| grafo de imports (AST) | um ciclo de 47 módulos |
| `wc -l` por módulo | ver as métricas abaixo |

**O que não pôde ser rodado:** `tsc`, `eslint` e `vitest`. O `frontend/node_modules` não existe nesta cópia, e `npm install` escreveria no disco. Por isso o estado do frontend não está verificado.

**Ressalva técnica:** nos tracebacks do pytest aparecem caminhos `..\Deep-v3\...` e `..\Deep-Gemini\...`. Isso vem dos `__pycache__` copiados junto com a pasta. O código executado é o do Deep-v4: `app.__file__` resolve para `Deep-v4\backend\app`, e o teste da ADR 0001 foi reaplicado por AST diretamente no Deep-v4, com as mesmas 5 violações.

---

## 1. Veredito executivo

O núcleo do produto é tecnicamente sério:
- há um único cliente de LLM, com cache, *hedging* e custo por etapa;
- a escrita é atômica, com controle de revisão;
- são cerca de 760 testes offline e um portão editorial por *replay*.

O processo, porém, deixou de proteger esse núcleo. Desde 23/11:
- a suíte está vermelha;
- o teste-guardião da ADR 0001 falha;
- os 16 commits seguintes têm mensagens como "ok", "go" e "okkkkk", inclusive mudanças de 900 a 1.500 linhas;
- quatro frentes novas (Modo BOT, TEC, Taxonomia, Busca Corpus/"motor unificado"), somando mais de 5 mil linhas, entraram sem ADR e sem constar no `PIPELINE.md`.

As auditorias se acumulam: são 14 documentos de auditoria ou plano em 4 semanas, e nenhum foi fechado contra o seu próprio critério de aceite.

**A trajetória atual não é sustentável.** O problema não é a qualidade do código de cada parte. É que nada impede a parte seguinte de quebrar uma decisão anterior sem ninguém perceber.

**Primeira mudança:** fazer os portões (pytest, ruff, `npm run check`) valerem automaticamente e congelar o escopo até a suíte voltar ao verde e as frentes novas serem decididas. A refatoração vem depois.

---

## 2. Scorecard (0–10)

| Dim. | Nota | Justificativa | Evidência |
|---|---|---|---|
| A. Arquitetura | **4** | O núcleo das 3 bases e dos blocos está bem definido no domínio. O código, porém, forma um único ciclo de 47 módulos, e `ResearchRun` é uma classe-deus montada por 7 *mixins*. | [F] grafo AST: o ciclo inclui `research`, `pipeline`, `run_*`, `cards`, `bloco`, `graph*`, `report_docx*` e outros. `research.py:46` declara `ResearchRun(ContextSteps, LexicalSteps, SideSteps, ConceptSteps, FocusSteps, MultiSteps, NeologySteps)`, com *fan-out* de 36. `rare.py` tem 14 imports dentro de funções e `arranjos.py` tem 9, para contornar o ciclo. |
| B. Coerência entre fontes | **3** | A ADR 0001 é violada e o teste dela falha. O `PIPELINE.md` parou na 1.7.000. As frentes novas estão ausentes de toda a documentação. | [F] `test_arquitetura_bases.py` falha. `PIPELINE.md:3` diz "1.7.000", o código está na 1.7.032. "BOT", "TEC", "Taxonomia" e "Busca Corpus" aparecem 0 vezes no PIPELINE e no README. A ADR 0002 continua "aceita", embora a ADR 0005 tenha removido `review.py`. |
| C. Sintomas multi-LLM | **3** | O linter é silenciado em vez de o código ser corrigido. Comentários narram versões em vez de descrever o código. Prompts e utilitários estão repetidos. | [F] 266 `except Exception` e 253 `# noqa: BLE001`. 352 marcas de versão `1.x.yyy` em comentários (194 no backend, 158 no frontend). Cerca de 53 prompts fora de `prompts*.py`. `_connection`, `clear_all` e `remove_research` estão quase idênticos em `bot/ontology.py:86-120` e `tec/catalog.py:88-135`. A flag morta `bloco.on()` sempre retorna True (`bloco.py:65`). |
| D. Núcleo de IA | **5** | O cliente único (`mainserver.llm`/`decide`), o cache SQLite com TTL, o *hedging*, o custo e o `PROMPTS_VERSION` são bons. Mas os prompts não têm registro único, há modelos fixados no código e a avaliação está defasada. | [F] O cache usa chave SHA-256 do payload (`mainserver.py:1141`). Há nomes de modelo fixos fora do `config` (`mainserver.py:275`, `ficha.py:323`, `arranjos.py:87`…). O último benchmark é de 20/11 (v1.7.020), 12 versões atrás. O README admite que os limiares 0,70/0,10 estão "à espera de avaliação". |
| E. Confiabilidade e operação | **6** | Escrita atômica, `RevisionConflict`, filas por semáforo, *bind* local. Restam falhas silenciosas e *pools* criados *ad hoc*. | [F] `storage.py` usa `os.replace` com 8 tentativas no Windows. `research_store` tem 64 *locks*. `MAX_JOBS=2` e `LLM=16`. Cerca de 45 `ContextPool` criados no meio do código. 32 handlers são só `pass`. Duas escritas não são atômicas (`durations.py:45`, `thesaurus/hyphen.py:186`). |
| F. Testes | **5** | O volume e o desenho são bons (fakes, *replay* editorial). Mas a suíte está vermelha, não há CI, as rotas HTTP não têm teste e 14 arquivos testam texto do código-fonte. | [F] 5 falhas em HEAD. Não existe `.github/` nem *pre-commit*. Os módulos `routes_caderno`, `routes_corpus`, `routes_graph`, `routes_template` e `bot.routes` não são importados por nenhum teste. `test_modularization_track_bc.py:158` só verifica contagem de linhas. |
| G. Frontend | **5** | Toda chamada HTTP passa por `lib/api.ts` (63 `fetch`), e o TS está em `strict`. Por outro lado, há componentes de mais de 1.100 linhas, `App.tsx` tem 32 `useState` e os tipos do resultado são escritos à mão, sem contrato com o backend. | [F] `FamilyView.tsx` tem 1294 linhas e `Results.tsx` 1167. `types.ts` (1151 linhas, 97 tipos) é manual e `schema.py` só tem `dict`. Há tipos homônimos com sentidos diferentes (`Step`, `Tone`). [I] Os checks do frontend não foram verificados nesta cópia. |
| H. Processo e governança | **2** | Mensagens de commit vagas em mudanças estruturais, auditorias em série sem fechamento, portões que ninguém executa e duas cópias de trabalho do mesmo repositório. | [F] 25 de 94 commits têm 3 palavras ou menos, e isso vale para todos os 16 desde 23/11. São 14 documentos de auditoria ou plano. `Deep-v3` e `Deep-v4` estão no mesmo HEAD e no mesmo *remote* (`Deep-Gemini.git`). O `Deep-v4` foi criado em 06/12 às 12:02. |
| I. Segurança básica | **8** | Proporcional a um app local: *bind* em 127.0.0.1, *middleware* que barra Host e Origin não locais, ids validados por regex, nenhum segredo no código. | [F] `main.py:64-82`, `DeepResearch.ps1:227-243`, `JobId` (`main.py:99`). Ponto menor: há caminho absoluto fixo do MainServer em `thesaurus/config.py:11`, e `.sqlite3` e `.jsonl` passaram pelo histórico do git (removidos em `fc30dab`). |

---

## 3. Hipóteses H1–H8

**H1 — "89 módulos planos sem camadas, famílias duplicadas." → PARCIAL.**

O que se confirma:
- [F] São 85 módulos no topo de `app/`, mais os subpacotes `bot/` (3.282 linhas), `tec/` (598) e `thesaurus/` (1.634). No total, 112 arquivos e 36.144 linhas.
- [F] Não há camadas. Há um ciclo único de 47 módulos, e `cards → research`, `steps → blocos_run` e `report_docx → megacons → report_docx` são arestas de retorno.

O que não se confirma: as famílias não são, em geral, cópias.
- `run_*.py` são *mixins* de uma única classe. O problema é o tamanho da classe, não duplicação.
- `prompts.py` é só uma reexportação de 76 linhas.
- `report_docx_sections` e `_renders` têm fronteira borrada: as duas têm `_render_*`.

A duplicação real está em outros lugares:
- `bot/ontology.py` e `tec/catalog.py`;
- `cards.card_units`/`group_members`, repetidos em `tematica.py:80,90`;
- `JobId`, redefinido em 4 arquivos de rotas.

**H2 — "Codinomes indicam gerações paralelas; código morto ou legado ativo." → PARCIAL (os codinomes não estão no código; as gerações paralelas, sim).**

- [F] "Carbon", "Argon" e "Astra" aparecem 0 vezes no código; o único resultado é "projeção astral", em `bridge.py:39`. Os codinomes estão só nos commits: `8012c70` "New order v4 do Astra", `b6dabcb` "Carbon - Argon", `b3ef663`, `20b937f`.
- [F] Código morto: `proposition_pilot.py` não é importado por nenhum módulo do app (só por `scripts/evolucao.py` e por um teste). `showcase.py` está vivo, chamado por `run_side`. Há flags mortas: `bloco.on()` e `graphPrefetch` "legado" (`config.py:135`), ainda lido em `pipeline.py:70`.
- [F] Gerações convivendo:
  - "bloco" passou a ter dois sentidos: os blocos do catálogo e os "blocos reais de afinidade" de `taxonomia.py:1-10` (05/12), que tem LLM e Decisions próprios e se sobrepõe à Taxologia;
  - há uma terceira "base canônica", a "Mini Base Canônica" de `bot/mini_funnel.py:10`;
  - a Porteira tem três ramos de tela (`TermChoice.tsx:124-130`: `RelationChoice`, `TermOrbit`, `TermTree`);
  - existem dois registros chamados `CARDS` (`cards.py:148` e `arranjos.py:49`);
  - convivem dois formatos de resultado (`schema.legado`) e dois caches (JSON e SQLite, ligados por `migrate_legacy_cache`).

**H3 — "Vocabulário do CONTEXT.md desrespeitado." → CONFIRMADA, inclusive na UI e no Word.**

[F] Termos a evitar que aparecem para o usuário:
- "Diretor de IA" (`OrchestrationCard.tsx:22`) e "O diretor (IA) lê a consulta" (`cards.py:144`, que vai a `registro.gerado.ts:96`);
- " (diretor)" escrito no .docx (`report_docx_sections.py:257`);
- "Dossiê" em `ReportView.tsx:20` e no .docx (`report_docx_base.py:64`);
- o rótulo "Revisão do Orquestrador" (`lib/audit.ts:63`);
- "acervo" (`Drawer.tsx:173`) e "Passagem" (`EditorialReport.tsx:54`).

Na API: `fonte: "tabela" | "diretor"` (`types.ts:578`) e o ajuste `dossieEffort`.

**H4 — "ADRs 0001–0005 não são seguidos integralmente." → CONFIRMADA.**

[F] ADR 0001: há 5 módulos com leitura do corpus fora de qualquer categoria. São `routes_corpus.py` (`boolean_search`, `occurrences`), `run_side.py` (`occurrences`), `semantic_query.py` (`occurrences_multi`), `rare.py` (`verbete_full`) e `bot/mini_funnel.py` (`verbete_full`). Além disso, `rare.py:289` chama `ms._session.post(...)` diretamente, por fora do cliente, e isso escapa ao próprio teste.
- [F] Origem: as leituras de `rare.py` e `semantic_query.py` entraram em `db8e04f` "new mottor" e `20b937f` (04/12). A de `bot/mini_funnel.py` entrou em `2bf00ef` "bot" (26/11).
- [F] Os tetos citados na ADR 0001 estão defasados (2000/15000/800/3 contra 1000/6000/400/2 em `config.py:150-153`).

[F] ADR 0002: não está marcada como substituída.

[F] ADR 0004: `cards.py:43` ainda guarda `aba` em cada card.

[F] ADR 0005:
- um novo card de conteúdo, `taxonomia`, existe fora dos blocos;
- `prompts_cards.py` continua existindo, embora a ADR o liste entre os removidos;
- `PERFIS` continua em `settings.ts:344`, mas a barra de perfis saiu da UI em `138b963`.

**H5 — "Os testes não protegem o pipeline crítico; não há CI." → PARCIAL. A cobertura existe; o que falta é a proteção ser aplicada.**

[F] Os testes cobrem o pipeline:
- `test_pipeline_offline` (18 testes, com FakeMS);
- `test_editorial_replay`, com a rede bloqueada;
- `funnel` aparece em 11 arquivos de teste e `pipeline` em 34.

[F] O que falta:
- não há CI;
- a suíte está vermelha;
- as rotas HTTP não têm teste;
- 14 arquivos verificam texto do código-fonte (`inspect.getsource`), e não o comportamento;
- o *golden set* da Porteira é pulado em silêncio quando o Thesaurus local está vazio (`test_porteira_golden.py:22`).

[I] 4 das 5 falhas vêm de *fakes* de LLM que não acompanharam a mudança do esquema da Relação (`KeyError: 'items'`). `run_multi.py` e `prompts_multi.py` foram alterados pela última vez em `8012c70` (23/11), então a suíte provavelmente está vermelha desde então.

**H6 — "Ciclo auditar → planejar → implementar parcialmente → nova auditoria, sem critério de encerramento." → CONFIRMADA, com nuance.**

[F] São 14 documentos ou mais, entre 20/10 e 24/11. Os planos têm critérios de aceite, mas ninguém os verifica:
- O Plano Mestre de 24/11 exige ruff 0 e pytest 100% (§3). Hoje há 4 erros e 5 falhas.
- O plano de 11/11 declara "Todas as 6 etapas foram implementadas", mas `bases.title_floor` e `sentido.synonym_note` continuam chamados (`bases.py:109,136`; `run_concept.py:424`).
- O Plano Mestre cita duas auditorias que não estão no repositório e ainda tem o título "(`Deep-v3`)".

**H7 — "A disciplina de commits degradou." → CONFIRMADA.**

[F] 63 de 94 commits usavam prefixo convencional até 23/11. Os 16 seguintes não usam. As próprias implementações das auditorias foram para commits vagos:

| Commit | Tamanho | O que contém |
|---|---|---|
| `8012c70` "New order v4 do Astra" | +2365/−512 | implementa a auditoria de 23/11 |
| `b6dabcb` "ok New overall restructrure Carbon - Argon" | +1137/−335 | implementa o Plano Mestre |
| `9d477a9` "taxonomia" | +1562 | |
| `2d3a12c` "okkkkk" | +891/−386 | altera `mainserver.py` |

Os *trailers* `Co-Authored-By` existem só entre 17 e 19/11 (12 commits). Hoje não há como saber qual modelo fez o quê.

**H8 — "Acoplamento ao MainServer e ao provedor sem isolamento nem contrato." → PARCIAL.**

[F] Bom: todo LLM e toda Decisions passam por `mainserver.py` (`llm()`:1305, `decide()`:836). Nenhum módulo importa `openai`. Há cache, timeout, *hedging* e custo.

[F] Ruim:
- há desvios do cliente: `rare.py:289` usa `ms._session`; `thesaurus/corpus_stats.py:37-49` tem uma `requests.Session` própria; `thesaurus/config.py:9` redefine `MAINSERVER_URL` e fixa um caminho absoluto do disco do MainServer;
- o contrato é só a tabela do README. Não há versão de API nem teste de contrato: o único teste real, `test_ai.py`, é pulado sem o servidor;
- `mainserver.py` tem 1.432 linhas e mistura transporte, dois caches, telemetria, *hedging* e regras de Decisions.

[H] Uma mudança de resposta no MainServer só seria percebida em produção. Para verificar: comparar os campos que `mainserver.py` lê com os que o MainServer devolve hoje.

---

## 4. Top 10 problemas (impacto × urgência)

**1. Portões de qualidade inexistentes na prática (urgente)**
- **Sintoma:** HEAD vermelho (5 testes), ruff com 4 erros, nenhuma CI.
- **Evidência:** [F] saída do pytest e do ruff acima; não existe `.github/`. [I] Vermelho desde 23/11, pelo menos.
- **Causa raiz:** a verificação depende de alguém lembrar de rodar, e os modelos de LLM declaram "pronto" sem rodar.
- **Se nada for feito:** cada mudança nova se apoia numa base que ninguém sabe se funciona, e as falhas se misturam até ficarem indistinguíveis.
- **Recomendação:**
  - corrigir as 5 falhas e os 4 F401;
  - criar o workflow do GitHub Actions no repositório `Deep-Gemini`: `pytest -q`, `ruff check` e `npm ci && npm run check`;
  - adicionar um *hook* local `pre-push` que rode o mesmo.
- **Esforço:** P.

**2. A ADR 0001 (decisão central de domínio) foi violada sem decisão**
- **Sintoma:** 5 leituras do corpus fora das categorias; o teste-guardião falha.
- **Evidência:** [F] §3/H4. Entrou em `db8e04f`, `20b937f` e `2bf00ef`.
- **Causa raiz:** as frentes novas (Busca Corpus, motor unificado, BOT) foram feitas sem consultar as ADRs, e o guardião não bloqueia nada porque não há CI.
- **Se nada for feito:** voltam as notas e os [T#] fora da canônica, exatamente o problema que motivou a ADR em 08/11.
- **Recomendação:** para cada um dos 5 módulos, decidir se ele entra numa categoria existente, se vira uma nova categoria (com emenda à ADR) ou se sai. Hipóteses: Busca Corpus provavelmente é "leitura de apoio" ou uma nova "consulta livre"; o mini-funil do BOT precisa de uma decisão explícita. Depois, fechar o desvio `ms._session`.
- **Esforço:** M.

**3. Expansão de escopo sem decisão registrada**
- **Sintoma:** BOT (3.282 linhas, ligado por padrão: `config.py:231`), TEC (598), Taxonomia (608), Busca Corpus (311) e a nova Porteira de relação.
- **Evidência:** [F] 0 menções no PIPELINE e no README; nenhuma ADR; a Taxonomia cria um novo sentido de "bloco".
- **Causa raiz:** novas ideias viram código antes de virar decisão. Cada sessão de LLM começa uma frente.
- **Se nada for feito:** o produto passa a ter três pipelines (pesquisa, BOT, taxonomia) sobre três "canônicas", e a manutenção se divide.
- **Recomendação:** o dono decide o status de cada frente (núcleo, experimento ou remover). Experimentos ficam atrás de uma flag desligada por padrão e num diretório `experimentos/`. Uma frente que vira núcleo ganha ADR e uma seção no PIPELINE.
- **Esforço:** P para decidir, M para executar.

**4. Ciclo de auditorias sem fechamento**
- **Sintoma:** 14 documentos de auditoria ou plano; dois declaram "concluído" com itens abertos.
- **Evidência:** [F] H6.
- **Causa raiz:** uma auditoria nova é mais barata para um LLM do que verificar a anterior, e não há um registro único de pendências.
- **Se nada for feito:** perde-se o fio do que já foi decidido, e cada auditoria passa a contradizer a anterior.
- **Recomendação:**
  - mover para `docs/historico/` os planos substituídos (ver a lista no fim);
  - criar um único `docs/STATUS.md`, com pendências numeradas, cada uma com um critério verificável e o commit que a fecha;
  - nenhuma auditoria nova enquanto o STATUS tiver item P0 aberto.
- **Esforço:** P.

**5. Rastreabilidade de commits perdida**
- **Sintoma, evidência e consequência:** H7. Fica impossível usar `git bisect` ou `revert` com segurança e saber qual modelo introduziu um defeito.
- **Recomendação:**
  - Conventional Commits com escopo do domínio (por exemplo `feat(porteira):`, `fix(bases):`);
  - um commit por intenção, com teto indicativo de cerca de 400 linhas alteradas;
  - *trailer* `Modelo: <nome>` obrigatório, já que o dono usa vários LLMs.
- **Esforço:** P.

**6. Grafo de dependências em nó único**
- **Sintoma:** um ciclo de 47 módulos; `ResearchRun` com 7 *mixins* e *fan-out* de 36; imports dentro de funções para não quebrar o ciclo.
- **Evidência:** [F] A e H1.
- **Causa raiz:** cada modelo acrescentou um atalho (`cards → research`, `steps → blocos_run`) em vez de inverter a dependência.
- **Se nada for feito:** nenhuma mudança fica local, e o custo de contexto para o próprio LLM cresce, porque ele precisa ler metade do app para mexer em um card.
- **Recomendação:** introduzir duas costuras (*seams*) profundas, sem reescrever o resto:
  - `corpus_gate`: o único módulo que lê o corpus, cada função declarando a sua categoria da ADR 0001. Ele substitui as chamadas diretas a `ms.occurrences` e `verbete_full` e torna o guardião trivial.
  - Um contrato de resultado tipado (ver o problema 7), que permita `cards`, `report_docx` e `arranjos` lerem o resultado sem importar `research`.
  - Meta de "pronto": as arestas `cards → research` e `report_docx ↔ megacons` deixam de existir, e o ciclo encolhe de forma mensurável (relatar o tamanho a cada onda).
- **Esforço:** G.

**7. Sem contrato de dados entre o backend e o frontend**
- **Sintoma:** `schema.py` tem 65 linhas e só lida com `dict`; `types.ts` tem 1.151 linhas escritas à mão.
- **Evidência:** [F] G.
- **Causa raiz:** cada LLM acrescenta um campo dos dois lados, de cabeça.
- **Se nada for feito:** a tela e o resultado divergem em silêncio, e o leitor de histórico multiplica os casos de "legado".
- **Recomendação:** repetir o padrão que já funciona no projeto (`registro.gerado.ts`, exportado por `tools.exportar_registro` e com teste de defasagem). Definir o resultado em *TypedDict* ou pydantic e gerar os tipos TS do resultado.
- **Esforço:** M.

**8. Erros engolidos em massa**
- **Sintoma:** 266 `except Exception`, 253 deles com o linter silenciado e 32 só com `pass`.
- **Evidência:** [F] os mais concentrados são `speller` (17), `rare` (16), `run_side` (15) e `run_multi` (12).
- **Causa raiz:** o estilo defensivo típico de LLM ("nunca quebrar"), somado a `noqa` para passar no ruff.
- **Se nada for feito:** pesquisas pagas terminam "bem-sucedidas" com abas vazias e sem causa registrada. O README já descreve estados de "indisponível" que só existem porque os erros são absorvidos.
- **Recomendação:**
  - proibir novos `noqa: BLE001` (contagem como *ratchet* na CI: o número só pode cair);
  - nos módulos do caminho crítico (`funnel`, `bases`, `bloco`, `blocos_run`, `conferencia`), trocar por exceções tipadas e por um campo `avisos` no resultado.
- **Esforço:** M.

**9. Qualidade do texto (o produto) sem avaliação atual**
- **Sintoma:** o último benchmark e o último aceite são de 20/11 (1.7.020). O juiz é um LLM avaliando LLM. Os limiares de conferência (0,70/0,10) nunca foram calibrados. Os prompts estão espalhados por cerca de 35 arquivos.
- **Evidência:** [F] D; `benchmarks/` (ignorado no git); README.
- **Causa raiz:** as mudanças são validadas pela leitura de uma pesquisa, não por um conjunto fixo.
- **Se nada for feito:** as regressões editoriais (o que o usuário realmente consome) passam despercebidas entre versões.
- **Recomendação:**
  - um *golden set* pequeno anotado pelo dono (5 termos × itens julgados);
  - `benchmark.py replay` obrigatório, sem custo, a cada mudança em prompt ou em limiar;
  - `run` pago só a cada release;
  - prompts reunidos sob um registro com id e versão (o `PROMPTS_VERSION` já existe e serve de base).
- **Esforço:** M.

**10. Duas cópias de trabalho e documentos herdados do v3**
- **Sintoma:** `D:\APPS\SIMPLE\Deep-v3` e `Deep-v4` estão no mesmo HEAD e no mesmo *remote*. Os `__pycache__` e os documentos ainda dizem "Deep-v3".
- **Evidência:** [F] `git -C` nas duas pastas; o Plano Mestre e o `evolucao-deep-v3.md`.
- **Causa raiz:** o versionamento é feito copiando pastas, e não com branches ou tags.
- **Se nada for feito:** um LLM (ou o dono) edita a cópia errada, e os testes importam *bytecode* de outra árvore.
- **Recomendação:** escolher uma única pasta canônica, arquivar a outra fora de `D:\APPS\SIMPLE` e marcar marcos com `git tag`, como já foi feito com `v1.7.021`.
- **Esforço:** P.

---

## 5. O que eu pararia de fazer imediatamente

1. **Encomendar auditoria nova antes de fechar a anterior.** Este documento deve ser o último até o `STATUS.md` zerar os itens P0.
2. **Commitar com "ok", "go", "allok" ou com codinomes de sessão** ("Carbon", "Astra"). O codinome não diz nada ao `git log`.
3. **Abrir frente nova (BOT, TEC, Taxonomia…) sem uma linha no PIPELINE e sem decidir antes a categoria de leitura do corpus.**
4. **Aceitar o "pronto" de um LLM sem a saída do `pytest` e do `npm run check` colada na resposta.**
5. **Silenciar o linter (`noqa`) para fazer o ruff passar.**
6. **Escrever histórico em comentário** ("desde a 1.6.003…"). São 352 ocorrências. O histórico pertence ao git e às ADRs; o comentário deve dizer o que o código faz.
7. **Copiar a pasta do projeto para "começar uma versão nova".**

## 6. O que está bom e deve ser preservado

- **O modelo de domínio (`CONTEXT.md`, as 3 bases, os blocos).** É raro um projeto ter um glossário com termos "a evitar". É ele que torna a auditoria possível.
- **O teste-guardião `test_arquitetura_bases.py`.** É uma ADR verificável por código. Ele detectou a violação; só faltou alguém executá-lo. Vale replicar a ideia em outras ADRs.
- **O cliente único `mainserver.llm`/`decide`,** com cache SQLite, *hedging* e custo por etapa (`usage.py`, `config.usage_cost`). Os desvios devem ser corrigidos, mas o desenho deve ficar.
- **O padrão de geração de código `registro.gerado.ts`, com teste de defasagem.** É o modelo para o contrato de resultado (problema 7).
- **O portão editorial por *replay* com a rede bloqueada** (`test_editorial_replay.py`). É barato, determinístico e testa o que importa.
- **`storage.py` e `research_store.py`:** escrita atômica, `RevisionConflict` e *locks* listrados.
- **A postura de segurança local:** *bind* em 127.0.0.1, verificação de Host e Origin, ids validados por regex.
- **`lib/api.ts` como único ponto de HTTP no frontend.**

## 7. Riscos estratégicos (3–6 meses, se nada mudar)

- **Esvaziamento das ADRs.** Com 3 a 5 violações por mês, as ADRs viram documentação histórica, e as três bases deixam de garantir a citabilidade dos [T#], que é o diferencial do produto.
- **Custo de contexto crescente para os LLMs.** O ciclo de 47 módulos, as funções com complexidade 69 (`run_multi.relation_job`) e 57 (`graph.build_graph`) e os 36 mil linhas sem camadas significam sessões mais caras, mais alucinação de API interna e mais "consertos" que quebram outra coisa. [I]
- **Divergência entre o produto e os testes.** Com a suíte vermelha "normalizada", a próxima falha real não se distingue das cinco atuais.
- **Dependência de um MainServer sem contrato.** Uma mudança no MainServer (que é outro projeto do mesmo dono) quebra o Deep em silêncio, porque os erros são engolidos. [H]
- **Fragmentação do produto.** Pesquisa, BOT e Taxonomia, cada um com a sua "canônica", e o dono como única pessoa capaz de dizer qual está certa.
- **Perda de reversibilidade.** Sem commits atômicos e descritivos, o primeiro defeito grave em produção exigirá uma reversão manual de semanas de trabalho.

## 8. Roteiro em 3 ondas

**Onda 1 — Estabilizar (cerca de 1 semana; escopo congelado)**
1. Corrigir as 5 falhas e os 4 F401.
2. Instalar `node_modules` e confirmar `npm run check`.
3. Criar a CI no GitHub Actions (pytest, ruff, `npm run check`) e um *hook* `pre-push`.
4. Decidir os 5 casos da ADR 0001 (emenda ou correção) e eliminar o `ms._session` em `rare.py`.
5. Ter uma única pasta canônica e apagar os `__pycache__` herdados.
6. Criar `docs/STATUS.md`. Mover para `docs/historico/` os planos e auditorias substituídos.
7. Adotar o padrão de commit (§9).

**Critério de pronto da Onda 1:**
- CI verde em `main` em 5 pushes seguidos;
- `ruff` com 0 erros;
- teste da ADR 0001 verde;
- `docs/` com só os documentos vigentes (README, CONTEXT, PIPELINE, ADRs, catálogo, BASES_TEMATICAS, STATUS, esta auditoria);
- `PIPELINE.md` com a versão atual e uma linha de status para BOT, TEC, Taxonomia e Busca Corpus.

**Onda 2 — Consolidar (2 a 4 semanas)**
1. Decidir e registrar (ADR) o status do BOT, da TEC e da Taxonomia. Experimentos ficam desligados por padrão. Resolver o duplo sentido de "bloco" (Taxonomia) e a "Mini Base Canônica".
2. Criar o módulo `corpus_gate` (problema 6) e migrar todos os leitores do corpus para ele.
3. Criar o contrato de resultado tipado, com geração de `types` do resultado no padrão do `registro.gerado.ts`.
4. Fazer o *ratchet* de `except Exception`/`noqa` e tipar os erros em `funnel`, `bases`, `bloco`, `blocos_run` e `conferencia`.
5. Remover o morto: `bloco.on()`, `graphPrefetch`, `proposition_pilot.py` (se o piloto acabou), `prompts.py` (a reexportação) e o `_items` repetido. Unificar a persistência SQLite de `bot/ontology` e `tec/catalog`.
6. Limpar o vocabulário da UI e do .docx: "Diretor", "Dossiê", "Revisão do Orquestrador", "acervo", "Passagem".
7. Substituir os testes que leem código-fonte por testes de comportamento. Fazer o *golden* da Porteira falhar, em vez de pular, quando faltar o Thesaurus.

**Critério de pronto da Onda 2:**
- `grep` dos termos a evitar em textos visíveis = 0;
- nenhum módulo fora de `corpus_gate` chama as funções de leitura do corpus (teste);
- `types` do resultado gerados, com teste de defasagem;
- `noqa: BLE001` ≤ 150 e 0 no caminho crítico;
- as arestas `cards → research` e `report_docx ↔ megacons` deixam de existir;
- teste de rota para cada `routes_*.py`.

**Onda 3 — Evoluir (contínua)**
1. *Golden set* editorial anotado pelo dono, com `benchmark replay` na CI e `run` pago por release.
2. Registro de prompts (id e versão) e modelos só no `config`.
3. Teste de contrato do MainServer: os campos lidos, gravados como *fixture* e conferidos contra o servidor quando ele estiver no ar.
4. Dividir as funções com complexidade acima de 30 (`relation_job` 69, `build_graph` 57, `thesaurus.builder.build` 54, `routes_corpus.build_router` 43) só quando forem tocadas.
5. Só então retomar novas frentes de produto.

**Critério de pronto da Onda 3:** cada release tem a comparação `replay` contra o *golden set* anexada à tag, sem regressão acima de uma tolerância definida pelo dono.

## 9. Protocolo de trabalho com LLMs

**Contexto mínimo obrigatório em toda sessão** (colocar em `CLAUDE.md` ou `AGENTS.md` na raiz, curto):
- `CONTEXT.md`, `docs/PIPELINE.md` e o índice das ADRs (uma linha por ADR);
- `docs/STATUS.md`;
- a regra: "toda leitura do corpus passa por `corpus_gate` e declara a categoria da ADR 0001; módulo novo que lê o corpus é decisão do dono".

**Definição de pronto.** Um trabalho só está pronto quando:
- `pytest -q` e `ruff check app tests` estão verdes, com a saída colada;
- `npm run check` está verde, se o trabalho tocou o frontend;
- o `PIPELINE.md` foi atualizado, se o trabalho mudou uma etapa, uma aba ou um ajuste;
- há ADR nova ou emenda, se o trabalho muda uma regra de ADR;
- não há novo `noqa`, novo `except Exception` sem tipo nem comentário de histórico de versão;
- nenhum termo "a evitar" do `CONTEXT.md` foi introduzido em texto visível.

**Padrão de commit:**
- formato `tipo(escopo): resumo no imperativo`, com escopo do domínio (`porteira`, `bases`, `blocos`, `caderno`, `bot`, `tec`, `mainserver`, `ui`);
- corpo com o porquê;
- *trailer* `Modelo: <nome-do-modelo>`;
- um commit por intenção; acima de cerca de 400 linhas, dividir;
- proibidos: `ok`, `go`, `all`, `new` e codinomes de sessão.

**Revisão:**
- toda mudança em `mainserver.py`, `bases.py`, `funnel.py`, `cards.py` ou `config.DEFAULTS` passa por uma segunda sessão de LLM, de outro modelo, em modo revisão, que lê só o diff mais o `CONTEXT.md` e as ADRs;
- uma sessão não audita o que ela mesma fez.

**Auditorias:**
- não há documento novo de auditoria;
- os achados entram como itens no `STATUS.md`, com critério e responsável;
- uma auditoria só é encomendada quando o STATUS está sem P0.

**Uma frente por vez:**
- uma sessão de LLM recebe um item do STATUS, não um "melhore o sistema";
- frente nova só com ADR rascunhada e aprovada pelo dono antes do código.

## 10. Perguntas abertas ao dono do produto

1. **BOT, TEC e Taxonomia:** são parte do produto, experimentos ou devem sair? O BOT está ligado por padrão (`config.py:231`).
2. **A Busca Corpus (`routes_corpus.py`) é um quarto modo de ler o corpus?** Se for, a ADR 0001 deve ser emendada para "quatro modos". Se não for, a busca deve passar a ler só a canônica.
3. **Taxonomia:** os "blocos reais de afinidade" substituem a Taxologia do catálogo, complementam-na ou devem ser renomeados?
4. **Qual pasta é a canônica:** `Deep-v3` ou `Deep-v4`? E o repositório `Deep-Gemini` é privado? Ele pode ter GitHub Actions?
5. **Quem anota o *golden set* editorial e com qual tolerância de regressão?** Só o dono pode julgar a qualidade conscienciológica.
6. **Qual é o teto de custo por pesquisa (perfil Padrão)** que deve virar alarme no Relatório?
7. **A numeração 1.7.0xx significa algo** (compatibilidade dos resultados salvos?) ou pode ser substituída por tags git de release?
8. **Quais modelos de LLM você vai continuar usando,** para o *trailer* `Modelo:` e para a regra de revisão cruzada?

---

## Documentos que esta auditoria substitui (como plano vigente)

Recomenda-se mover estes documentos para `docs/historico/`; isso fica para depois e não foi feito nesta sessão:

- `docs/auditoria-deep-research-2026-11-23.md`
- `docs/plano-implementacao-auditoria-deep-research.md`
- `docs/operacao-auditoria-deep-research.md`
- `docs/PLANO_MESTRE_AJUSTE_INTEGRAL_2026-11-24.md`
- `docs/PLANO_BASE_SEMANTICA.md`. As fases 2 e 3, ainda abertas, migram para o `STATUS.md`, se o dono as mantiver.
- `docs/PLANO_MODO_BOT_ONTOLOGICO.md`. Ver a pergunta 1.
- `docs/evolucao-deep-v3.md` e `docs/Plano de evolucao do Deep-v3.docx`
- Já em `docs/historico/` (confirma-se que estão superados): `AUDITORIA.md`, `AUDITORIA_2026-11.md`, `auditoria_2026-11-08.md`, `auditoria_bases_2026-11-08.md`, `plano_bases_2026-11-08.md`, `PLANO_AUDITORIA_E_OTIMIZACAO_2026-11-11.md`, `PROXIMOS_PASSOS_FASE2_2026-11-11.md`.

Continuam vigentes: `README.md`, `CONTEXT.md`, `docs/PIPELINE.md` (a atualizar na Onda 1), `docs/adr/*` (com as emendas das Ondas 1 e 2), `docs/catalogo_blocos.md` e `docs/BASES_TEMATICAS.md`.
