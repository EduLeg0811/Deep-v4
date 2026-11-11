# Auditoria das bases de trechos — 08/11/2026 (versão 1.4.193)

FASE 1: só diagnóstico. Nenhuma linha de código foi alterada. Os números de linha são do commit `a73cb87`.

Nomes usados (definitivos):
- **Corpus**: as obras do MainServer.
- **Encontrados** (base ampla): no código, `ai_entries`, `canon.rated`, as entregas `found` e `pool`, e `sense_rows`.
- **Base canônica**: fixos + nota ≥ `aiCanonCut`, até `aiCanon`, numerada [T#].
- **Base temática**: uma por bloco ideativo, tirada da canônica.

Pesquisa gravada usada como prova: `reports/20261108-214022-f663ed`. Termo «reurbex», um conceito só, busca híbrida, `aiCanon` 400, `aiCanonCut` 0, gravada às 21:40, antes do commit da 1.4.192/193 (22:02).

---

## 1. Resumo

O caminho do **termo único** segue a filosofia quase inteiro. Os Encontrados se formam numa etapa só (léxica + camadas do Thesaurus + semântica). Deles sai a canônica (`run_concept.canon`), e dela as temáticas (`themes`). Dossiê, cards, vitrines, Remissiologia, Foco e Termos Associados leem esse fluxo. Na pesquisa gravada, nenhum card nem a Sistematização cita fora do que leu.

Os desvios estão em quatro lugares:

1. **Consulta de vários conceitos.** A busca léxica geral avalia os parágrafos e descarta as notas. Depois cada conceito (`part_job`) e a relação (`relation_job`) **buscam e avaliam de novo** no MainServer. Resultado: a Decisions é paga duas vezes, e a aba Busca léxica mostra notas diferentes das da Canônica (A01). A base de um conceito em «cada um» também não tem as camadas que o mesmo termo teria sozinho: família, vizinhança, semântica e «além do top» (A02).
2. **Numeração [T#] fora da canônica.** Neologia, Foco e Sistematização numeram trechos que não estão na base. Na pesquisa gravada são T349 (definição da Neologia, o mesmo parágrafo que o T1) e T350 (Cronologia). Além disso, a conferência das citações aceita qualquer número do banco, não só os que o card leu (A03–A06).
3. **Buscas paralelas que sobraram.** São elas:
   - o Sentido pelo corpus (fallback na busca booleana e semântica própria na pesquisa só léxica);
   - os definidores da Neologia em vários conceitos;
   - a Neologia e os Termos Associados na relação e no «Refazer»;
   - o Caderno Word, que completa a lista com uma busca nova sem nota;
   - uma **busca nos arquivos (vector store)** que ficou nos sinônimos do termo raro (A08–A11).
4. **A semântica entra na canônica com outra escala de nota e sem aspecto.** Na pesquisa gravada, 98 dos 348 trechos da base não têm aspecto e ficam fora das cotas por aspecto (A07).

Proposta central (lote 3): **um ponto único de acesso às bases** (`bases.py`). Ele guardaria os Encontrados de cada conceito e a canônica numerada, e cada consumidor declararia o que lê. A conferência [T#] passaria a valer contra o conjunto lido. Isso fecha A01, A03–A06 e A11 de uma vez. Os lotes 1 e 2 são correções locais que não dependem dele.

---

## 2. Diagrama do fluxo

```
                         ┌──────────────────────────── CORPUS (MainServer) ─────────────────────────────┐
                         │  léxica por obra · booleana · semântica · contagens · verbete pelo título    │
                         └──────────────────────────────────────────────────────────────────────────────┘
   EXCEÇÕES APROVADAS ◄──┤ Grafo (graph.py) · Cronologia (neology.first_in) · contagens/totais ·
                         │ verbete/glossário pelo título (fixos) · Porteira (antes da pesquisa)
                         │
   FORA DO PADRÃO   ◄────┤ Sentido pelo corpus: fallback e semântica própria (A08) · definidores da
                         │ Neologia em vários conceitos (A08) · Neologia/Associados na relação e no
                         │ «Refazer» (A09) · Caderno Word: parágrafos extras (A10) · sinônimos do raro com
                         │ busca nos arquivos (A11) · «cada um»/relação: segunda busca e nota (A01)
                         ▼
 ┌──────────────── ENCONTRADOS (base ampla, nota 0–10 + aspecto) ─────────────────┐
 │ núcleo (termo + variantes) · família · vizinhança · sinônimos · irmãs ·          │
 │ «além do top» · semântica (com OUTRA escala, sem aspecto: A07)                   │
 │ código: self.ai_entries · handoffs "found" (sem fixos) e "pool" (com fixos, [T#])│
 └──────────────────────────────────────────────────────────────────────────────────┘
   │ leem direto: Sentido pelo corpus (sense_rows, antes da nota) · Foco (nova nota pela intenção) ·
   │ Vitrines (found) · Remissiologia (found) · Neologia: locuções/derivados/formas (pool) ·
   │ Termos Associados (pool) · Sistematização: até 150 «abaixo/fora» (A05) · aba Busca léxica
   ▼
 ┌──────── BASE CANÔNICA [T#] (fixos + fórmulas + nota ≥ corte, até o teto, cotas) ─┐
 │ run_concept.canon → funnel.build_canon · CitationBank: verbete T1, glossário T2…, │
 │ depois os trechos na ordem de leitura                                            │
 └──────────────────────────────────────────────────────────────────────────────────┘
   │ leem direto: Dossiê (Compreensão) · Sinonimologia (+ foco) · Sistematização · Tabelas (relação)
   ▼
 ┌──────── BASES TEMÁTICAS (uma por bloco: triagem Decisions sobre a canônica) ──────┐
 │ Desambiguação · Especialidades · Campos · Parafatos · Atributos · Antagônicos     │
 └───────────────────────────────────────────────────────────────────────────────────┘

 Não leem trechos: Orquestrador · Terminologia (só a palavra) · ponte (bridge)
 Leem o resultado gravado: Relatório Word, Caderno (+ busca extra: A10), MEGACONS (+ verbete pelo título)

 Numeram [T#] FORA da canônica: Neologia (definições, Cronologia) · Foco · Sistematização (abaixo do corte)
```

---

## 3. Tarefa 1: cada etapa, o que lê e onde escreve

| Etapa | arquivo:linha | Lê de | Escreve em | Segue o padrão? |
|---|---|---|---|---|
| Porteira (leitura, grafia, frase composta) | interpret.py:125; speller.py:160–760; compound.py:91–476 | Corpus: glossário, contagens, amostras BM25 de 1 a 200; LLM (speller.py:682 com busca nos arquivos) | `settings` (queryPlan, searchTerms, familyForms, asPhrase) | exceção aprovada (antes da pesquisa: contagens e consultas pontuais) |
| Orquestrador | research.py:214–231; orchestrator.py:288 | queryPlan + tabela | `r.orchestration` (lentes, consulta semântica, perguntas) | sim (não lê trechos) |
| Contexto / glossário | run_context.py:280–290, 321–357; glossary.py:76–103 | Corpus: `term_context` | fixos da canônica (`gl_pinned`), CitationBank T2… | exceção aprovada (fixo) |
| Definologia (verbete) | run_context.py:359–366; steps.py:200–236 | Corpus: `occurrences(título, ec, 60)` | fixo T1 (`definologia_entry`) | exceção aprovada (verbete pelo título) |
| Sentido pelo corpus | run_context.py:373–421; corpus_sense.py:93–126 | Encontrados antes da nota (`sense_rows`); fallback `occurrences_multi`; `semantic_overview` própria se só léxica | `r.corpusSense` (lente das notas e definições da Neologia) | sim; **não** no fallback e na semântica própria (A08) |
| Léxica (núcleo) | run_lexical.py:287–332, 335–371 | Corpus por obra (até 2×fetch_n, mais os que definem além do top) | Encontrados (`ai_entries`) + aba Busca léxica | sim (formação) |
| Camadas do Thesaurus | run_lexical.py:170–195, 228–284 | Corpus (formas do núcleo, família, vizinhança, sinônimos, irmãs) | Encontrados (`via`/`layer`) | sim (formação) |
| Termo raro / campo semântico | run_lexical.py:198–225; rare.py:83, 99, 119 | Corpus (12 trechos BM25 para o prompt, semântica do termo); **busca nos arquivos** na IA dos sinônimos | Encontrados (camada sinônimos, via semantic) | sim na semântica; **não** na busca nos arquivos (A11) |
| Semântica | run_side.py:27–96; steps.py:702–767 | Corpus: `semantic_overview` | aba Semântica + `pool` → Encontrados (run_concept.py:333–341) | sim, mas com outra escala de nota e sem aspecto (A07) |
| Funil → canônica | run_concept.py:77–118; funnel.py:365–407 | Encontrados + fixos | Base canônica [T#]; entregas `found`, `pool`, `numerada` | sim |
| Blocos (temáticas) | run_concept.py:141–186; blocks.py:152 | Canônica (sem os fixos, que entram em todas) | Bases temáticas + marcas por trecho na aba Canônica | sim |
| Dossiê (Compreensão) | run_concept.py:121–130, 404; steps.py:521–554 | Canônica inteira | `r.dossie` | sim |
| Cards temáticos (Desambiguação, Especialidades, 4 analogias) | run_concept.py:229–240, 251–268 | Base temática (fixos + escolhidos) | `r.modules` | sim (prova: nenhuma citação fora do lido na pesquisa gravada) |
| Sinonimologia e cards citáveis sem bloco | run_concept.py:279–293 | Canônica inteira + foco (`pick_for_section`) | `r.modules` | sim |
| Terminologia + ponte | run_concept.py:272–278; bridge.py:55 | só o termo (LLM) | `r.modules` | sim (não lê trechos) |
| Interrelações: termos vizinhos | run_side.py:383–406; thesaurus/service.py:107, 132 | coocorrências do Thesaurus (contagem) | bloco no prompt, não citável | exceção aprovada (contagem) |
| Termos Associados | run_side.py:349–380; associations.py:224–238 | `pool` (Encontrados + fixos); totais nas obras | `r.modules.termos_associados` | sim; **não** na relação e no «Refazer» (A09) |
| Neologia | run_neology.py:95–223; neology.py:150–175 | `pool` (locuções, derivados, formas); `corpusSense` (definições); Corpus (Cronologia, contagens, `verbete_full`) | `r.neologia` + T# fora da canônica | parcial (A03, A08, A09) |
| Vitrines | run_side.py:261–298; showcase.py:49–147 | `found` (Encontrados sem fixos); `verbete_full` pelo título | `r.verbetes`, `r.pensatas` | sim (+ exceção do título) |
| Sistematização | run_focus.py:113–138; sistematizacao.py:196–202, 480–522 | Canônica + até 150 avaliados abaixo do corte ou fora do teto (nota ≥ 1,5) | `r.sistematizacao`, T# | parcial (A05) |
| Remissiologia | sistematizacao.py:425–445 | `found` | seção da Sistematização | sim |
| Foco | run_focus.py:30–104 | Encontrados (`ai_entries`), cópias com nova nota pela intenção | `r.focus`, T# | sim (aprovado na 1.4.145); numeração: A04 |
| Busca léxica (aba) e Panorama | run_lexical.py:374–490 | Encontrados exibidos; contagens (`scoped_counts`, `rare.counts`) | `r.lexical`, `r.stats` | sim; **não** em «cada um» (as notas da aba não são as da base: A01) |
| «Cada um»: base de cada conceito | run_multi.py:91–184 | **Corpus de novo** (`occurrences`/`boolean_search` com aiPool), + núcleo + sinônimos | canônica do conceito, `found`, `pool` | **não** (A01, A02) |
| «Cada um» e relação: Terminologia por conceito | run_multi.py:193–215 | só o termo | `r.parts[i].modules` | sim |
| Relação | run_multi.py:309–553; steps.py:249–279 | Corpus (os conceitos juntos com E, cada um sozinho, verbetes do par, semântica) | Encontrados da relação (`found`), base da relação [T#] | sim como formação própria; **duplica** a léxica geral (A01) |
| Tabelas comparativas | run_multi.py:557–576; steps.py:481–518 | `rel_excerpts` + dossiê de cada conceito | `r.relation.tabelas` | sim |
| Grafo | run_side.py:119–191; graph.py:103–1082 | Corpus próprio | `r.graph` | exceção aprovada (não mexer) |
| Conferência de citações | citations.py:60–106; steps.py:691–699 | CitationBank **inteiro** | o texto de cada card | parcial (A06) |
| Relatório Word / Caderno | report_docx.py:1037–1059, 1426 | `result.json`; o Caderno faz **busca extra** | `.docx` | **não** no Caderno (A10) |
| MEGACONS | megacons.py:136–141, 193–198 | verbete pelo título | `.docx` | exceção aprovada (consulta pontual) |
| Refazer Termos Associados | main.py:768–787 | Corpus (`associations._collect`) | `modules.termos_associados` | **não** (A09) |

---

## 4. Tarefa 2: chamadas ao MainServer fora da formação dos Encontrados

Fora da lista, por serem a formação dos Encontrados:
- run_lexical.py:178–179, 298–300;
- run_side.py:45;
- rare.py:119;
- run_multi.py:347, 367 (e steps.py:266–268, os verbetes do par na relação);
- `decide` e `llm` sem busca, que não buscam trechos.

| Chamada | arquivo:linha | Classe | Observação |
|---|---|---|---|
| `health`, `lexical_sources` | run_context.py:324–325; main.py:174, 187, 780 | metadado | — |
| `term_context` (glossário) | run_context.py:286; run_multi.py:96 (via `safe_context`) | consulta pontual | fixos da canônica. Em vários conceitos, chamado **duas vezes** por conceito (run_context.py:331 e run_multi.py:96): A16 |
| `occurrences(título, ec, 60)` (verbete) | steps.py:213 | consulta pontual (aprovada) | repetida até 3× por conceito: run_multi.py:97, 391; run_neology.py:110 (A17) |
| `verbete_full` | run_neology.py:112; showcase.py:125; megacons.py:196 | consulta pontual (aprovada) | — |
| `occurrences(título, EC, 60)` (MEGACONS) | megacons.py:138 | consulta pontual | verbete pelo título, na exportação |
| `semantic_overview` (Sentido pelo corpus) | run_context.py:383 | **base paralela — suspeito** | dinâmica: só quando a pesquisa é só léxica; os trechos dela podem virar definições citadas na Neologia |
| `occurrences_multi` (Sentido pelo corpus) | corpus_sense.py:118 | **base paralela — suspeito** | fallback: consulta booleana (BM25 = 0) ou vários conceitos (run_neology.py:228) |
| `matching_texts` (corpus local) | run_neology.py:152–153 | **base paralela — suspeito** | quando não há `pool` (relação, erro) |
| `occurrences_all` (Termos Associados) | associations.py:215 (via 241) | **base paralela — suspeito** | sem `found`: «Refazer» (main.py:785) e fallback |
| `occurrences_all` / `boolean_search` (Caderno) | report_docx.py:1045–1046 | **base paralela — suspeito** | dinâmica: completa a obra com parágrafos sem nota, que não estão na pesquisa |
| `llm(..., rag=True)` (sinônimos do termo raro) | rare.py:99 | **base paralela — suspeito** | busca nos arquivos (vector store, 8 resultados: mainserver.py:589–591), que a 1.4.179 dizia ter tirado |
| `occurrences_multi(termo, n=12)` | rare.py:83 | consulta pontual | contexto do prompt dos sinônimos; não citável |
| `occurrences_ordered` (Cronologia) | neology.py:171 | exceção aprovada | o parágrafo ganha [T#] fora da base (A03) |
| `scoped_counts` / `rare.counts` | run_lexical.py:124, 460; neology.py:156–160; family.py:316 | contagem | — |
| `boolean_search(q, 1)` (total da união) | run_lexical.py:359 | contagem | — |
| `_corpus_total` (sessão privada) | associations.py:180–186 | contagem | usa `ms._session` direto: sem o cache e o registro do cliente (A20) |
| `occurrences_multi(x y, 1)` | synonyms.py:98 | contagem | — |
| `occurrences_forms` / `term_context` (Thesaurus) | thesaurus/service.py:107, 132; thesaurus/hyphen.py:126 | contagem | formas, coocorrências, amostra de gênero |
| `boolean_search`/`occurrences` na porteira | compound.py:131, 184, 323, 434, 476; speller.py:160–760 | contagem / consulta pontual | antes da pesquisa; as irmãs (compound.py:434) entram no funil como formas |
| `occurrences`, `occurrences_multi`, `boolean_search` | graph.py:103, 110, 352, 624 | exceção aprovada | Grafo |

---

## 5. Tarefa 3: numeração [T#]

**Quem registra, e em que ordem** (termo único). O `CitationBank` dá o número na ordem de chegada (citations.py:108–134):

1. o verbete (`definologia_entry`), em run_context.py:342–345: **T1**;
2. as definições literais do glossário, em `glossary.cited_context` (glossary.py:89–101), chamado por `glossary_slot` (run_context.py:308): T2…;
3. a canônica, na ordem de leitura, em `_entries_text(chosen)` (run_concept.py:97; steps.py:669–688). Os fixos voltam com o mesmo número (`cid`);
4. depois da entrega `numerada` (run_neology.py:31–37, 145), em paralelo:
   - **Neologia**: definições, Cronologia, Cronologia das Definições (run_neology.py:169–201);
   - **Foco**: `_entries_text` dos escolhidos nos Encontrados (run_focus.py:81);
   - **Sistematização**: `_entries_text` dos grupos (sistematizacao.py:356, 407).

Os da canônica reaparecem com o mesmo número; os outros recebem números novos, a partir de T(canônica + 1).

Só os números citados vão para o resultado (pipeline.py:203).

**Prova na pesquisa gravada.** A canônica tem 348 trechos, T1–T348. Há 165 citações, das quais 2 ficam fora da base:
- **T349**: definição da Neologia (`neologia.definitions`, `defChronology`, citada na Etimologia). É **o mesmo parágrafo que o T1**: hsr, registro 2187, mesmo texto de 353 caracteres. O T1 entrou pelo glossário com a chave `2187:0-353`; o Sentido pelo corpus trouxe o mesmo parágrafo como `2187`. A chave por texto da 1.4.192 (citations.py:112–122) junta os dois quando o texto é idêntico, o que é o caso aqui, mas a pesquisa é anterior a ela.
- **T350**: Cronologia (`neologia.chronology`): o primeiro parágrafo do termo no *Dicionário de Argumentos* (nº 35). Ele não está nos Encontrados, porque a busca BM25 não o põe entre os primeiros. A Etimologia lê as 4 primeiras obras da Cronologia (run_neology.py:196), então pode citá-lo.

Os cards temáticos, a Sinonimologia, o dossiê e a Sistematização não citam nada fora do que leram.

**Deveria acontecer?**
- **Cronologia (T350)**: é exceção aprovada (conta no corpus). Ter número para abrir no painel é aceitável, mas hoje o número nasce no mesmo banco e na mesma faixa da canônica, sem nenhuma marca, e a IA da Etimologia pode citá-lo. Proposta: marcar a origem no banco (`scope: "cronologia"`) e mostrar «fora da base canônica» no painel.
- **Definições da Neologia (T349)**: vêm do Sentido pelo corpus, que lê os Encontrados; então quase sempre têm número na canônica. Um número novo só deveria nascer se o trecho ficou abaixo do corte, como repetido ou fora do teto. Com a 1.4.192, o caso T1/T349 se resolve. Sobra o glossário com trecho **parcial** do parágrafo (`quote_start` > 0): os textos diferem e o número dobra (A15).
- **Foco e Sistematização**: leem os Encontrados por decisão já tomada. Hoje numeram como se fosse a canônica. A04 e A05 pedem uma decisão.
- **Na consulta de vários conceitos** o T1 não é o verbete. O glossário de cada conceito é numerado em `context_job` (run_context.py:335) antes de o `part_job` numerar o verbete (run_multi.py:99–100). E os conceitos numeram em paralelo, então a ordem muda de uma execução para outra (A16).

---

## 6. Achados

Esforço: P (horas), M (1 dia), G (vários dias). Risco: chance de quebrar algo ao corrigir. Confiança: em quanto o achado está confirmado.

| ID | Categoria | arquivo:linha | Descrição | Evidência | Impacto | Esforço | Risco | Confiança |
|---|---|---|---|---|---|---|---|---|
| A01 | base paralela / custo | run_lexical.py:336–363; run_multi.py:110–124, 152–156, 347, 367, 434–440 | Vários conceitos: a busca léxica geral avalia os parágrafos com a Decisions e **descarta** as notas. Em «cada um», `rated` vira `_` (linha 344); na relação, vai a `ai_entries`, que ninguém lê. Depois `part_job` e `relation_job` buscam no corpus e avaliam **de novo**, com outra lente (`sense_input(part, …)`) | Na relação, `dossie_and_modules` não roda (research.py:177–180) e o Foco exige um conceito só (run_focus.py:27): `ai_entries` fica sem leitor | Decisions paga duas vezes (o custo que domina); a aba Busca léxica mostra notas que não são as da Canônica para o mesmo parágrafo | M | M | alta |
| A02 | inconsistência | run_multi.py:110–157 × run_lexical.py:57–69, 244–284, 314–318; run_concept.py:333–341 | A base de um conceito em «cada um» não tem o que o mesmo termo teria sozinho: família, vizinhança, irmãs, semântica, «além do top». O teto é aiPool por BM25 | comparar `part_job` com `fetch` e `form_items` | o mesmo termo, sozinho e dentro de «A e B», tem Encontrados e canônica diferentes | G (some com o lote 3) | M | alta |
| A03 | numeração | run_neology.py:169–201 | A Neologia numera definições e Cronologia fora da canônica, sem marca de origem; a Etimologia pode citá-los | T349, T350 na pesquisa gravada | o leitor não distingue o trecho da base do trecho de fora | P | B | alta |
| A04 | numeração | run_focus.py:62–81 | O Foco escolhe entre os Encontrados (o que é aprovado) e os numera no mesmo banco, na mesma faixa da canônica | código | números «da base» que não estão na aba Canônica | P | B | alta |
| A05 | trecho que pula o corte | sistematizacao.py:60–61, 196–202 | A Sistematização distribui e cita até 150 trechos **abaixo do corte** `aiCanonCut` ou fora do teto (piso fixo 1,5, não o corte do usuário) | código; na pesquisa gravada (corte 0, teto 400) não houve efeito: só 53 «abaixo», todos < 1,5 | com o padrão (corte 3, teto 200), cita trechos que a canônica recusou | P | B | alta |
| A06 | rastreabilidade | citations.py:101–106; steps.py:691–699 | `verify` aceita **qualquer** número do banco: um card pode citar um trecho que não leu (outra base temática, a Neologia, outro conceito). A conferência de apoio só tira os fracos (< 0,2) | código; na pesquisa gravada, 0 casos | o verso do card («o que leu») pode não bater com as citações | P–M | B | alta (mecanismo); ocorrência não observada |
| A07 | escala de nota | steps.py:752–762; run_concept.py:333–341; funnel.py:291–308, 465–468 | Os trechos semânticos chegam à canônica com a nota de `rate_passages` (SEMANTIC_Q, RELEVANCE_LEVELS: «trata do tema») e **sem aspecto**. O mesmo corte compara escalas diferentes; sem aspecto, ficam fora das cotas por aspecto e do `pick_for_section`. Na relação, a nota é refeita (run_multi.py:266, relevance None + `rate_and_tag`) | pesquisa gravada: 98 dos 348 trechos da base são semânticos, os 98 sem aspecto | base desbalanceada nos aspectos; o termo único e a relação tratam a semântica de modos diferentes | M | M | alta |
| A08 | base paralela | run_context.py:380–384; corpus_sense.py:109–126; run_neology.py:225–233 | O Sentido pelo corpus busca por conta própria em três casos: a semântica, se a pesquisa é só léxica; a léxica, se a consulta é booleana (BM25 = 0); e sempre, em vários conceitos (definidores da Neologia) | código | parágrafos de fora do fluxo viram a lente das notas e definições citadas | M | M | alta |
| A09 | base paralela | run_neology.py:148–156; associations.py:239–241; main.py:768–787; run_multi.py:496–497 | Na relação não há a entrega `pool`: a Neologia lê `matching_texts` do corpus. O «Refazer» dos Termos Associados busca de novo no corpus (`_collect`) | código | listas que não saem dos Encontrados | P–M | B | alta |
| A10 | base paralela | report_docx.py:1037–1059 | O Caderno completa cada obra com parágrafos **buscados na hora**, sem nota, que não estão na pesquisa | código | o Word mostra trechos que o app nunca avaliou nem mostrou | P | B | alta |
| A11 | base paralela oculta | rare.py:96–100; mainserver.py:589–591 | Os sinônimos do termo raro pedem à IA com **busca nos arquivos** (`rag=True` → vectorStores, 8 resultados), embora a 1.4.179 dissesse que ela tinha saído | código | a camada «sinônimos» dos Encontrados depende de trechos que ninguém vê | P | B | alta |
| A12 | nomes | run_concept.py:81, 100–101; steps.py:766; sistematizacao.py:505, 522; research.py:160 | Duas entregas para os mesmos Encontrados com conteúdo diferente: `found` (sem fixos, Entry) e `pool` (com fixos, (T#/r<i>, texto)). «pool» também nomeia o executor, a reserva da semântica e um contador da Sistematização. `neo_pools` (citado na memória) não existe mais | grep | confunde quem lê o código e quem audita | P | B | alta |
| A13 | cortes duplicados | run_concept.py:83–94, 113–115; funnel.py:383–390; run_multi.py:456–457; sistematizacao.py:61; run_focus (FOCUS_MIN 0,5 na escala 0–1) | O corte `max(cut, MENTION_FLOOR)` é calculado em 4 lugares; aiCanon/aiCanonCut são lidos duas vezes em `canon`; `_head` é aplicado antes e dentro de `build_canon`; o `if` dos sinônimos (run_concept.py:93–94) é redundante, porque LAYER_SHARE já os inclui | código | mudar o corte num lugar e esquecer outro | P | B | alta |
| A14 | duplicidade | run_side.py:38; steps.py:713–720; run_concept.py:341 | Na semântica pura, `dedupe` é False, e a comparação com a léxica usa só os **exibidos** (`s["items"]`), não todos os Encontrados. O mesmo parágrafo entra duas vezes, léxico e semântico, com notas diferentes. A canônica tira um como «repetido», mas o Foco, as vitrines e os totais os contam duas vezes | código | contagens infladas; o mesmo parágrafo com duas notas | P | B | média |
| A15 | duplicidade de número | glossary.py:91–96; citations.py:112–122 | Glossário com trecho **parcial** do parágrafo (`quote_start` > 0): a chave por texto não casa com o parágrafo inteiro vindo dos Encontrados ou do Sentido pelo corpus, e o mesmo parágrafo ganha dois números | T1/T349 (aqui o texto era o mesmo e a 1.4.192 resolve; o caso parcial continua) | duas citações para o mesmo parágrafo | P | B | média |
| A16 | numeração / custo | run_context.py:330–339; run_multi.py:96–105 | Vários conceitos: o glossário é numerado antes do verbete, e os conceitos numeram em paralelo (ordem que varia); o glossário de cada conceito é pedido duas vezes | código | o T# muda entre execuções; uma chamada a mais por conceito | P | B | alta |
| A17 | custo | run_multi.py:97, 391; run_neology.py:110 | O verbete do conceito é procurado até 3× por conceito | código | chamadas repetidas | P | B | alta |
| A18 | escopo de obras | run_side.py:48; run_context.py:383, 396; run_side.py:133; run_focus.py:132 × run_context.py:327 | A semântica, o Sentido pelo corpus, o Grafo e a Sistematização usam `st["sources"]` cru; a léxica, o Thesaurus e a Neologia usam `self.selected`, que tem uma Enciclopédia só | código | a mesma Enciclopédia por dois índices (a deduplicação por texto quase sempre resolve) | P | B | média |
| A19 | nota que pula (consciente) | funnel.py:381–397; run_focus.py:73 | Sem a Decisions, o trecho sem nota fica na base; até 10 fórmulas «Termo: …» entram com qualquer nota | comentário e testes | queda planejada; já há aviso | — | — | alta |
| A20 | acesso | associations.py:180–186 | O total no corpus usa `ms._session` e `ms._url` direto | código | fora do cache e do registro de uso do cliente | P | B | alta |

---

## 7. Lotes priorizados

**Lote 1: fechar as buscas paralelas pequenas** (A09, A10, A11, A20). Esforço P, risco baixo.
- Na relação, entregar `pool` por conceito a partir de `rated_all` (ao lado do `found`, em run_multi.py:496).
- No «Refazer», ler `canon.rated` da pesquisa gravada como `found`. Se o usuário pedir «corpus inteiro», a busca vira uma exceção declarada.
- No Caderno, usar só `items + more`. Se precisar de mais, gravar mais reserva na pesquisa.
- Nos sinônimos do raro, `rag=False` (os 12 trechos BM25 já vão no prompt).
- `_corpus_total` passa a usar um método público do cliente.
- **Sucesso**: com cada modo (termo, cada um, relação) e o «Refazer» rodados, um registro das chamadas `ms.*` mostra que só as do quadro «aprovadas» saem da formação dos Encontrados. Além disso, o teste `test_cards_audit` ganha um caso para cada um desses caminhos.

**Lote 2: numeração e conferência** (A03, A04, A05, A06, A15, A16). Esforço P–M, risco baixo.
- O banco grava a origem de cada número: `canon`, `neologia`, `cronologia`, `foco`, `sistematizacao`. O painel diz «fora da base canônica».
- `_checked(text, bank, allowed=ids_lidos)`: cada card só cita o que leu.
- A Sistematização usa o corte do usuário (`aiCanonCut`) no lugar do piso fixo, ou passa a ler só a canônica. É uma decisão sua (ver abaixo).
- Na chave do glossário, casar também pelo parágrafo que contém o trecho (`row` sem `:start-end`).
- Em vários conceitos: verbete e glossário numerados no `part_job`, com os conceitos em ordem fixa.
- **Sucesso**: numa pesquisa de termo e numa de relação, todo T# citado ou está na canônica ou tem origem declarada; nenhum card cita fora do que leu (o script da seção 5 dá 0); o mesmo parágrafo não tem dois números.

**Lote 3: ponto único de acesso às bases** (A01, A02, A07, A08, A12, A13, A14, A18). Esforço G, risco médio. Um módulo `bases.py` com:
- `Encontrados.form(conceito)`: a única formação (léxica + camadas + semântica, uma nota e um aspecto para todos, com a mesma pergunta e a mesma escala). Em «cada um», cada conceito passa por ela, e a busca geral deixa de avaliar.
- `Canonica.build(encontrados, cortes)`: um só lugar para corte, teto e cotas (o que hoje está em `run_concept.canon` e `funnel.build_canon`).
- `Leitura(conceito, base, ids)`: o que cada consumidor leu, para o verso do card e para `allowed` do lote 2.
- Entregas renomeadas: `encontrados:<conceito>` (Entry, com os fixos marcados) no lugar de `found`/`pool`.
- Escopo de obras único (`self.selected`).
- **Sucesso**: (a) a Decisions avalia cada parágrafo uma vez por conceito (contagem no Relatório); (b) «reurbex» sozinho e dentro de «reurbex e recin» (cada um) dá os mesmos Encontrados para reurbex; (c) toda etapa da tabela 1 aparece como «sim» ou «exceção aprovada»; (d) os testes offline passam.

**Ordem sugerida**: o lote 1 já; o lote 2 junto; o lote 3 depois, em pesquisa comparada (benchmark), porque mexe nas notas da base.

**Decisões que dependem de você**:
1. Sistematização: só a canônica, ou os Encontrados com o corte do usuário?
2. Foco: manter os números novos (marcados), ou exigir que o Foco escolha só dentro da canônica?
3. «Refazer» dos Termos Associados no corpus inteiro: exceção aprovada ou não?

---

## 8. O que não vale mexer

- **Grafo**: exceção aprovada; tem as próprias buscas e o próprio cache.
- **Cronologia do Termo**: precisa do corpus na ordem das obras; os Encontrados (ordenados por BM25) não acham o primeiro parágrafo (T350 é o exemplo). Só marcar a origem do número (lote 2).
- **Contagens e totais** (Panorama, «Termos da pesquisa», especificidade dos Termos Associados, Thesaurus): contam no corpus por natureza.
- **Verbete e glossário pelo título**: são os fixos, a entrada da canônica. Só tirar a repetição (A17).
- **Porteira**: roda antes da pesquisa e escolhe *o que* buscar. Não é base de trechos.
- **Quedas sem a Decisions** (A19): base pela ordem BM25, aviso ao usuário. Planejadas e testadas.
- **Fórmulas «Termo: …» com vaga reservada**: a escala pune a brevidade; é uma correção de propósito.
- **«Triagem»** como nome da escolha das bases temáticas (blocks.py, CanonView): está de acordo com a definição 3. O nome antigo a evitar era a *base* de triagem intermediária, que não existe mais.
- **A relação ter formação própria** (os conceitos juntos com E, cada um sozinho, verbetes do par): o problema é só a duplicata com a léxica geral (A01), não a busca da relação em si.

---

## Método e limites

- Leitura de research.py, run_*.py, funnel.py, citations.py, handoff.py, corpus_sense.py, associations.py, showcase.py, sistematizacao.py, neology.py (trechos), steps.py (trechos), report_docx.py e megacons.py (trechos), e um grep de toda chamada `ms.*`.
- Uma pesquisa gravada (termo único, híbrida). Não havia pesquisa gravada de «cada um» nem de relação: A01, A02, A09 e A16 vêm só do código.
- Os efeitos de custo de A01 não foram medidos em reais. O cache da Decisions (1.4.186) talvez atenue a segunda nota, mas o texto-base muda (lente do conceito × da consulta), e é provável que o cache não sirva.
