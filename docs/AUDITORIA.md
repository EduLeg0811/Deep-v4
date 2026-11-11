# Auditoria do DeepResearch — 20/10/2026

Escopo: backend (`backend/app`), frontend (`frontend/src`), integração com o MainServer e o LexiCons.
Base: commit `dfac753`. Cada achado indica como foi verificado.

## Alta

**A1. MainServer na `main` sem o recurso "modelo da expansão semântica".**
O commit `b89e990` (aceitar `contextModel`/`contextEffort` em `/api/semantic/overview`) está só na branch
`feat/semantic-context-model`; o MainServer em execução está na `main` (`6f1ddb6`). O DeepResearch continua
enviando os campos, que são ignorados em silêncio: a expansão RAG usa o modelo padrão do servidor, não o dos
Ajustes. A branch é fast-forward da `main` (3 arquivos de código, sem conflito).
*Verificado:* `git branch --contains b89e990` e `grep contextModel` na `main`.
*Resolvido:* a branch já estava mesclada na `main` (`3ceb212`); o MainServer foi reiniciado com ela.

**A2. Grafo regerado com o relatório aberto no Word aparece como erro.**
O Word bloqueia o `.docx` aberto. Ao gerar o grafo, `save()` grava `graph.json`, depois o PNG e então o `.docx`;
o `PermissionError` faz o job de grafo terminar em `error`, e `GET /graph` dá prioridade ao estado do job: a aba
mostra erro, embora o grafo tenha sido salvo. No `PUT` (expansões), a falha é só registrada no log e o `.docx`
fica desatualizado sem aviso. O botão "Abrir no Word" torna esse cenário comum.
*Verificado:* leitura de `main.py:215-227`, `graph.py:start_graph_job`, `main.py:264-276`.
*Corrigido:* o grafo conclui normalmente; o `.docx` bloqueado fica marcado e é regerado no próximo download ou
"Abrir no Word"; a aba Grafos avisa. Testado com bloqueio exclusivo real do arquivo.

**A3. ~~Grafo de outra pesquisa pode aparecer na aba atual.~~ Reclassificado: baixa.**
A suspeita (polling de `GraphView.load` sem cancelamento) não se confirmou como defeito visível: a área de
resultados é remontada a cada troca de pesquisa (`key={current.id}` em `App.tsx`), e o React ignora as
atualizações do componente desmontado. Efeito real: a carga antiga seguia consultando o servidor a cada 1,2 s
até o fim da geração, e duas cargas na mesma pesquisa (ex.: "Tentar novamente") podiam se sobrepor.
*Verificado:* reprodução no navegador e leitura de `App.tsx`. *Corrigido* com numeração das cargas.

## Média

**M1. CORS aberto a qualquer site, com credenciais.** `allow_origin_regex=".*"`: qualquer página aberta no
navegador pode iniciar pesquisas (gasto de IA), apagar pesquisas ou abrir arquivos no Word. O frontend usa o
proxy do Vite, então não precisa de CORS.
*Verificado:* `OPTIONS` com `Origin: https://exemplo-qualquer.com` foi aceito.
*Corrigido:* CORS e um filtro no servidor aceitam só origens locais (o filtro cobre também as requisições
"simples", que o CORS não bloqueia). Teste: `tests/test_api.py`.

**M2. Id de pesquisa aceita `..\` (path traversal).** `GET /api/research/..%5Creports%5C<id>` retorna 200: o id
entra direto no caminho. Leitura de `result.json` fora da pasta, gravação de `graph.json` e `os.startfile` de um
`.docx` indicado nele ficam ao alcance (agravado por M1).
*Verificado:* requisição real.
*Corrigido:* id validado nas rotas (422) e em `load_saved`/`delete_saved`. Teste: `tests/test_api.py`.

**M3. Gravações concorrentes do grafo e do Word.** Cada `PUT /graph` dispara uma thread que regera PNG e `.docx`
sem trava; duas expansões seguidas (ou expansão + regeneração) podem gravar o mesmo arquivo ao mesmo tempo.
*Corrigido:* trava por pesquisa; o `PUT` agora regrava imagem e Word antes de responder. Teste: `tests/test_api.py`.

**M4. Leituras sequenciais ao MainServer (desempenho).** — *Resolvido no item 4 (`git log`): leituras por obra em paralelo, pool HTTP de 32, cache de totais, fase 1 do grafo antecipada; grafo de 53 s para 33 s.* `associations._collect` (Termos Associados) e
`graph._paragraphs` (raiz e anel 2) consultam as 17 obras uma a uma — até ~34 requisições em série por termo.
Além disso, a sessão HTTP tem pool de 10 conexões para até ~20 threads.
*Correção proposta:* paralelizar por obra e ampliar o pool (ver item 4 do plano).

**M5. Falhas silenciosas da IA.** Se a Decisions API ou o LLM de temas falhar, a etapa segue sem filtro, sem
registro no resultado. A pesquisa sai pior e nada indica isso.
*Corrigido:* cada etapa que segue sem um refinamento registra um aviso (`result.warnings`; no grafo,
`meta.warnings`, inclusive em expansões). A interface mostra "N avisos" sob o título (expansível) e na barra do
grafo. Teste: `tests/test_warnings.py`.

## Baixa — todos corrigidos

- **B1.** Pontuação de candidatos duplicada → `associations.score_candidate`, usada por Termos Associados e grafo.
- **B2.** `JOBS` com todas as pesquisas em memória → a pesquisa concluída e salva sai da memória (leitura pelo
  `result.json`); quem acompanha pelo SSE recebe o estado final. Teste: `tests/test_lifecycle.py`.
- **B3.** Cancelamento sem descartar tarefas → `pool.shutdown(cancel_futures=True)` ao terminar (cancelada ou
  com erro): seções que ainda não começaram não rodam. Chamadas já em curso no MainServer terminam sozinhas.
  Teste: `tests/test_lifecycle.py`.
- **B4.** Expansão do grafo sem tratamento de erro → mensagem "não foi possível expandir" na barra do grafo.
- **B5.** Cliques rápidos no histórico → só a última pesquisa pedida é exibida.
- **B6.** Estado só em memória ao reiniciar o backend → a aba Grafos recomeça a geração sozinha (uma vez); uma
  pesquisa em andamento perdida aparece como "interrompida", em vez de "rodando" para sempre.
- **B7.** Limites calibrados com poucos termos → casos de referência ampliados (Tenepes: ruído e sinônimos). A
  ampliação revelou "Manual" (fragmento de "Manual da Tenepes") aceito como termo técnico: a pergunta do filtro
  passou a excluir partes de títulos de obras. Cosmoética × "moral cósmica" segue sem fusão (equivalência só
  definicional, sem evidência "A (B)" no corpus; limite de 0,97 mantido de propósito).

## Sem problemas encontrados

Persistência atômica o bastante para uso local; `delete_saved` já confere a pasta-mãe; o fluxo SSE fecha
corretamente; fallbacks de Decisions/LLM mantêm a pesquisa funcionando; os logs da última execução estão limpos.

---

# Auditoria do DeepResearch — 22/10/2026

Base: commit `15649c8`. Todos os achados foram corrigidos (commits `99b29c0` a `219dc1c`).

## Alta
- **Uma obra fora do ar derrubava a pesquisa** (`fut.result()` sem tratamento). *Corrigido:* obra, glossário e
  relação indisponíveis viram aviso; só falha se todas as obras caírem. Teste: `tests/test_pipeline_offline.py`.
- **Seções geradas sem rastreabilidade.** *Corrigido:* citações `[T#]` conferidas contra os trechos lidos, na
  interface (marca clicável) e no Word (sobrescrito + Trechos Citados). Teste: `tests/test_citations.py`.

## Média
- **Gravação não atômica e histórico relendo todos os JSONs.** *Corrigido:* `storage.py` (temporário + troca) e
  cache do histórico por data/tamanho. Teste: `tests/test_storage.py`.
- **Sem reaproveitamento nem versão de prompts.** *Corrigido:* cache em disco do LLM e `llm.promptsVersion`.
- **Sem limite global de concorrência nem registro de custo.** *Corrigido:* fila de 2 pesquisas, teto de 16
  chamadas ao LLM, tokens e chamadas do cache por pesquisa. Teste: `tests/test_queue_cache.py`.
- **Teste dependente dos dados locais.** *Corrigido:* pesquisas de exemplo em `tests/fixtures/reports`.

## Baixa
- **Arquivos grandes:** `_pipeline` virou `research.ResearchRun` (uma etapa por método); `Results.tsx` e
  `GraphView.tsx` divididos em `components/results/` e `components/graph/`.
- **Frontend:** proteção contra erro de exibição por aba, grafo carregado sob demanda, pacotes separados,
  ESLint e Vitest.
- **Configuração:** vector store por variável de ambiente; ruff limpo. O `thesaurus.json` registra
  `127.0.0.1:8099` como origem: era uma instância temporária do MainServer com o mesmo corpus (83.187
  parágrafos, conferido na porta 8000).
