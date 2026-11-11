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

| Etapa | Rota do MainServer |
| :-- | :-- |
| Sentido técnico rápido (glossário) | `GET /api/cons/termo_contexto` |
| Definologia (Enciclopédia) e busca léxica por obra, com BM25, parágrafo completo e metadados | `POST /api/lexical/occurrences` |
| Lista de obras | `GET /api/lexical/sources` |
| Busca semântica em todo o corpus, com consulta expandida por RAG e exclusão de duplicatas léxicas | `POST /api/semantic/overview` |
| Etimologia de referência (dicionário online) | `GET /api/dictionary/external/etimologia` |
| LLM (gpt-6) com file search no corpus (CONS_LIBRARY) | `POST /api/llm` |

### Pipeline (`backend/app/pipeline.py` → `research.py` e as etapas em `run_*.py`, auxiliares em `steps.py`)

1. **Contexto** — saúde do MainServer, obras, glossário.
2. **Definologia** — verbete homônimo da Enciclopédia (fonte, especialidade, tema, autor, nº, data, definição literal).
3. **Busca léxica** — N parágrafos por obra com o termo literal + total por obra (panorama). Critério dos N
   (Ajustes): **IA** (padrão) — os 30 melhores por BM25 de cada obra recebem nota da IA (1–5, "define ou explica
   o conceito?") e ficam os N mais explicativos; **BM25**; ou **Início** (primeiros da obra). A ordem por nota
   também decide os trechos lidos pela compreensão profunda. Parágrafos muito longos (listas e transcrições)
   são recortados em torno do termo, com `[…]`.
   **Frase sem ocorrência exata** (`backend/app/compound.py`): a busca tenta, nesta ordem, os termos juntos no
   mesmo parágrafo, os termos juntos com variações (`termo*`) e cada termo separado, e diz qual usou (com o total
   no corpus inteiro, se as obras selecionadas forem poucas). **Expressão composta** — a frase não é termo do
   Thesaurus nem do glossário, mas junta conceitos que são («Comunex de Paraprocedência»): a compreensão
   profunda recebe o sentido de cada conceito no glossário e os parágrafos em que aparecem juntos, e a
   definição sai identificada como *composta*. Se os termos nem aparecem juntos, ela é recusada.
4. **Compreensão profunda** — o LLM lê até 48 trechos reais (top-4 por obra) + definologia + glossário, consulta o acervo e redige um *dossiê conceitual* (definição nuclear, atributos, contextos de uso, relações, distinções).
5. **Seções** (abas Compreensão, Interrelações e Terminologia) — sem evidência para o dossiê, as seções sobre o conceito (as que citam o corpus) também
   não são redigidas; as da Terminologia seguem. A Terminologia é análise lexicológica pura: Definição Lexicográfica, Etimologia,
   Sinonímia, Tradução e Cognatos leem só o termo, sem o sentido do corpus, sem a base e sem a busca de arquivos. A Sinonimologia
   (Compreensão) lê o corpus e cita os trechos.
   **Termos Associados** (`backend/app/associations.py`) é levantado no corpus antes do LLM: nos parágrafos
   com o termo (até 400 por obra), conta por parágrafo os derivados do mesmo radical (maxiproéxis…), as
   locuções (proéxis grupal…) e os destaques em negrito/itálico do autor; agrupa flexões; pontua por
   coocorrência × √(coocorrência ÷ total do candidato no corpus), o que favorece termos frequentes *e*
   específicos. Usa as obras selecionadas e amplia para o corpus inteiro se houver poucos candidatos. Antes do
   LLM, saem os sinônimos do mesmo conceito e o ruído (palavras comuns ou genéricas demais, ver abaixo). O LLM
   escolhe até 10 dentre os 30 melhores candidatos e escreve a descrição de cada um.
6. **Busca semântica** (em paralelo às etapas 4–5) — 2×M candidatos de maior similaridade em todo o corpus, sem
   os que contêm o termo literal ou que já apareceram nas listas léxicas; cada um recebe nota da IA ("trata do
   conceito ou só tangencia?"). Os de nota baixa são descartados e os M restantes ordenados por
   0,7 × nota + 0,3 × similaridade.
7. **Relatório Word** — `backend/app/report_docx.py` abre o template (`backend/templates/caderno_template.docx`), preserva estilos, cabeçalhos (STYLEREF/PAGE) e quebras de seção, e reconstrói o corpo. O sumário é atualizado ao abrir no Word.

Resultados e `.docx` ficam em `reports/<id>/`.

### Grafos (`backend/app/graph.py` + `frontend/src/components/GraphView.tsx`)

Aba que mapeia a constelação de termos do corpus em torno do termo pesquisado, gerada na primeira
abertura (≈ 30–60 s) e salva em `reports/<id>/graph.json`:

1. **Anel 1** — termos mais associados ao termo central (mesmo levantamento dos Termos Associados, com
   cotas por tipo: família ≤ 8, destaques ≤ 8, locuções ≤ 4) + vizinhos semânticos (títulos de
   verbetes/ortopensatas similares e termos da expansão RAG, descartando os muito genéricos).
2. **Anel 2** — os 8 principais nós do anel 1 recebem levantamento próprio no corpus inteiro.
3. **Ligações cruzadas** — coocorrência de cada par de termos nos ~2.500 parágrafos lidos (cosseno).
4. **Temas** — o LLM nomeia 3–6 temas (cores) e a Decisions API põe cada termo no seu tema (~0,5 s); ao mesmo
   tempo, lotes paralelos de 8 termos recebem as descrições (com consulta ao acervo).

**Tempo:** a primeira fase (parágrafos do termo e associações do anel 1) começa junto com o dossiê, em paralelo;
depois da busca semântica restam ≈ 30 s. Totais no corpus ficam em cache enquanto o backend está no ar (o
MainServer atende essas consultas em fila, ~35 ms cada).

Visualização com `react-force-graph-2d` (d3-force): anéis radiais, termo central pulsante, partículas
nas ligações, destaque de vizinhança ao passar o mouse, painel de detalhes ao clicar, lista de termos à
esquerda (pills por tema, com busca sem acento; clicar centraliza o termo, passar o mouse o destaca), **Expandir
vizinhança** (busca ao vivo `POST /api/graph/expand`), nova pesquisa a partir de um nó, filtro por tema,
força mínima das ligações, densidade (quantos termos mostrar: anel 1 antes do anel 2; dentro do anel, mais
ligações e coocorrências primeiro; termo do anel 2 só com o de origem visível), rótulos, pausa e regeneração.

**Sinônimos (`backend/app/synonyms.py`):** o mesmo conceito nunca ocupa dois nós (nem duas linhas dos
Termos Associados). Usa a **OpenAI Decisions API** via MainServer (`POST /api/decisions`; perguntas
fechadas, ~1 s, sem tokens de saída): (1) uma pergunta de escolha por termo aponta candidatos; (2) o padrão
"termo (equivalente)" do próprio corpus acrescenta candidatos; (3) cada par é verificado com critério
estrito e a evidência do corpus (quantas vezes os dois aparecem lado a lado) — limite 0,75 com 3+
ocorrências, 0,85 com 1–2, 0,97 sem nenhuma; (4) contraprova "parte/subtipo/instância" veta a fusão; termo
que contém o outro inteiro (autoproéxis ⊃ proéxis) é derivação e nunca é fundido. Fica a forma canônica (o
termo central, se for o caso, ou a mais frequente); as demais aparecem como "também" no painel, na imagem e
no Word.

**Ruído:** no anel 1, no anel 2 e em *Expandir vizinhança*, cada candidato passa por uma pergunta à Decisions
API — "é termo técnico, conceitualmente ligado ao termo?" — e sai abaixo de 0,35 (ex.: "maior mal", "rotinas",
"líder", "Causa-efeito", locuções truncadas como "proexológica conjunto"). Roda em paralelo à verificação de
sinônimos, sem custo de tempo perceptível.

### Decisions API (`backend/app/rerank.py`)

Perguntas fechadas (nota, escolha, sim/não) vão à OpenAI Decisions API pelo MainServer (`POST /api/decisions`),
não à geração de texto: ~0,3–1,5 s por lote de até 400 perguntas, sem tokens de saída. Usada para: escolher os N
trechos léxicos, filtrar e reordenar a busca semântica, limpar o ruído de grafo e Termos Associados, e detectar
sinônimos. Tudo é refinamento: se a API falhar, cada etapa segue com a ordem e a lista originais. O que gera
texto (dossiê, seções, descrições, temas) continua no `/api/llm`. Quando um refinamento não pôde ser aplicado, a pesquisa
registra um aviso (`result.warnings`, `graph.meta.warnings`), mostrado como "N avisos" sob o título e na aba Grafos.

**No relatório Word:** com a opção *Incluir grafo relacional* ligada (Ajustes › Relatório Word, padrão
desligado, ≈ +30 s), a pesquisa ganha a etapa "Grafo relacional", que gera `graph.json` e uma imagem
`graph.png` (`backend/app/graph_image.py`, matplotlib, mesma paleta da interface, layout radial com
separação de rótulos). O Caderno recebe a seção **Grafo Relacional** após a Estatística das Fontes:
imagem + temas com seus termos, descrições, frequência no corpus e número de conexões. Gerar ou regerar o
grafo pela aba Grafos atualiza a imagem e o `.docx` automaticamente.

### Desempenho

- **Termos Associados** não depende da compreensão profunda: começa logo após a busca léxica, em paralelo.
- **Seções** aparecem assim que ficam prontas (antes, uma seção lenta segurava as já terminadas).
- **Chamada em duplicata** (`mainserver._hedged`): se uma chamada passa do tempo normal (Decisions 4 s, LLM
  35 s, compreensão profunda 60 s), dispara-se uma cópia e fica a primeira resposta — corta os picos de
  latência da OpenAI (20–100 s) pagando em dobro só as chamadas lentas.
- **MainServer:** o inicializador sobe com `HEAVY_REQUEST_CONCURRENCY=6` (o padrão 1, pensado para o Render,
  serializa busca semântica, léxica e glossário no servidor inteiro). A busca semântica usa o cache de texto
  normalizado (branch `perf/semantic-match-text-cache`): ~4 s sem a expansão por IA, ~10 s com ela.

Referência (20/10/2026): Cosmoética, 1 obra, sem grafo — 26 s (antes ~88 s); Proéxis, todas as obras, com
grafo — 61 s (antes 91–103 s).

### Citações do corpus (`backend/app/citations.py`)

Os trechos que o modelo lê recebem um número único na pesquisa (T1, T2…). Dossiê, Definição Editorial,
Sinonimologia, Analogias, Desambiguação, Especialidades, Relação e as células das tabelas comparativas citam
`[T#]` o trecho que sustenta cada afirmação. Antes de exibir, cada número é conferido contra os trechos
lidos: citação a número inexistente sai do texto (e é contada em `citationsRemoved`). Na interface, a
marca abre o parágrafo (obra, título, página); no Word, vira sobrescrito e a seção **Trechos Citados**
lista cada um. Desligável em Ajustes › *Citar os trechos do corpus*.

### Robustez, fila e cache

- Uma obra, o glossário ou a relação fora do ar viram aviso; a pesquisa só falha se todas as obras caírem.
- `result.json`, `graph.json`, `.docx`, `graph.png` e `thesaurus.json` são gravados de forma atômica
  (temporário + troca), e o histórico só relê o `result.json` que mudou.
- No máximo 2 pesquisas rodam ao mesmo tempo (as demais aparecem *na fila*) e no máximo 16 chamadas ao
  LLM correm em paralelo no backend inteiro.
- Respostas do LLM ficam em cache em disco (`.cache/llm`, 60 dias), pela pergunta inteira (prompt, modelo,
  esforço, esquema): repetir uma pesquisa não paga de novo. Ajustes › *Usar respostas em cache* desligado
  pede tudo outra vez. Cada pesquisa registra chamadas, tokens, chamadas do cache e a versão dos prompts.

### Reaproveitado do LexiCons

`lexicons_ref/` guarda a cópia das especificações originais (`prompts.ts`, `api.ts`, `types.ts`).
Os prompts dos módulos foram portados para `backend/app/prompts.py`, ajustados para receber o
dossiê do corpus como âncora do sentido técnico. As chamadas que no LexiCons iam ao MainServer
continuam indo ao MainServer.

## Configuração

Variáveis de ambiente opcionais (backend): `MAINSERVER_URL`, `DEEPRESEARCH_TEMPLATE`,
`DEEPRESEARCH_REPORTS`, `DEEPRESEARCH_VECTOR_STORE_ID` / `_LABEL`,
`DEEPRESEARCH_MAX_JOBS` (2), `DEEPRESEARCH_LLM_CONCURRENCY` (16), `DEEPRESEARCH_LLM_CACHE` (`.cache/llm`),
`DEEPRESEARCH_LLM_CACHE_DAYS` (60). Padrões em `backend/app/config.py`.

Checagens: `cd backend; python -m pytest -q; python -m ruff check app tests` (com
`DEEPRESEARCH_CHECK_REPORTS=1`, o teste de invariantes inclui as pesquisas locais em `reports/`) e
`cd frontend; npm run check` (tipos, ESLint e Vitest). Os testes da API pedem `pytest` e `httpx2` (o cliente
HTTP que o `TestClient` do Starlette 1.x usa).

Padrões: N = 10 por obra, M = 10 semânticos, obras Léxico de Ortopensatas e Dicionário de Argumentos da
Conscienciologia, grafo no Word desligado; leitura em 85% com entrelinha 1,5.
Parâmetros por pesquisa (botão **Ajustes** na interface): N por obra, M semânticos, similaridade
mínima, modelo, esforço de raciocínio, critério de escolha dos N trechos, ordem de exibição,
expressão léxica avançada e seleção de obras.

Expressão léxica: um termo simples ou locução usa `/api/lexical/occurrences` (frase exata, BM25). Com sintaxe
booleana — `&` / `AND`, `|` / `OR`, `!` / `NOT`, `"frase"`, `curinga*` — passa a usar o motor booleano
`/api/lexical/search` (nesse caso os N trechos são os primeiros da obra).

Para trocar o template, substitua `backend/templates/caderno_template.docx` (mantendo os estilos
Heading 1–4 e List Paragraph). Um relatório já salvo pode ser regerado com
`POST /api/research/<id>/docx/rebuild`.
