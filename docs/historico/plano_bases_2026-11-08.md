# Plano: três bases, sem exceções

08/11/2026 · versão de partida 1.4.193 (commit a73cb87) · decisões em docs/adr/0001-tres-bases-sem-excecoes.md ·
nomes em CONTEXT.md · achados A01–A20 em docs/auditoria_bases_2026-11-08.md.

**Estado: decisões fechadas (rodadas 1–4); Fase 2 aguarda aprovação.** Nenhum código foi mudado.

## Fluxo alvo

```
consulta ─► Porteira ─► termos de busca (por conceito)
                │
                ▼  (único ponto que lê o corpus)
        ┌───────────────────────────────────────────────────────────┐
        │ BASE DE ENTRADA  (bases.py: Entrada.form)                 │
        │  léxica por obra + camadas do Thesaurus + semântica       │
        │  + trechos fixos (verbete, glossário) + totais por obra   │
        │  cada trecho: nota 0–10 + aspecto (Decisions, uma vez)    │
        │  cada trecho: marca do(s) conceito(s)                     │
        └───────────────────────────────────────────────────────────┘
                │  corte 3, sem repetidos, cotas, teto 800
                ▼
        ┌───────────────────────────────────────────────────────────┐
        │ BASE CANÔNICA  (Canonica.build) — dá o [T#] e fecha o banco│
        └───────────────────────────────────────────────────────────┘
                │  Decisions por card (pré-ordem: nota, aspecto, BM25)
                ▼
        BASE TEMÁTICA de cada card (Tematica.select) ─► resposta do card
```

Fora das bases só fica o que não escolhe trechos: a Porteira (antes de haver bases) e a leitura de apoio («ver contexto», verbete inteiro nas Vitrines e no MEGACONS), sempre a partir de um trecho da canônica.

## Lotes

Cada lote sobe a versão do app e roda os testes offline. Os lotes 1–3 são um só redesenho; a ordem é para manter o
app funcionando entre um e outro.

### Lote 0 — limites e nomes (P, risco baixo)

- config.py / main.py: `aiPool` 2000 (máx. 5000); `aiTotal` novo Ajuste, 15000 (máx. 30000) no lugar de `AI_TOTAL`;
  `aiCanon` 800 (máx. 2000); `aiCanonCut` 3. Atualizar os seus Ajustes salvos (hoje corte 0 e canônica 400).
- Tela e Relatório: «Encontrados» → «Base de entrada» (CanonView.tsx e textos do backend).
- **Sucesso:** os Ajustes mostram os valores novos; nenhum texto visível diz «Encontrados».

### Lote 1 — o ponto único (`bases.py`) (G, risco médio) — **feito em 1.4.195**, exceto o marcado «→ lote 3»

Feito: `bases.py` (Entrada, build_canonica, temática geral de 200, entregas `entrada` e `canonica` no lugar de
`found`/`pool`), nota única da semântica (pergunta, escala e aspecto da léxica; a base de entrada recebe todos os
avaliados), banco selado depois das canônicas em **modo de observação** (`outsideCanon`, `citedOutside`), corte num
lugar só para a canônica e a relação. Pesquisa real (reurbex, 09/11): canônica 281, temática geral 200, 46 trechos
semânticos na base e todos com aspecto, pedido da Compreensão de 146 mil para 91 mil caracteres; 24 números
nascidos fora da canônica (Neologia, Foco, Sistematização), com 21 citações: o que o lote 3 tira.
→ lote 3: a conferência que recusa número de fora (hoje só conta), os nomes `ai_entries`/`sense_rows`, o escopo de
obras único.


- `Entrada.form(conceitos)`: junta o que hoje está em run_lexical (núcleo, camadas, raro), run_side (semântica),
  run_context/steps (verbete e glossário como trechos fixos) e o total de ocorrências por obra (`totalFound`).
  Todos os trechos recebem a nota com aspecto pela mesma pergunta (`rate_and_tag`); a semântica deixa de usar
  `rate_passages` (A07). Repetidos léxico/semântico juntam-se aqui (A14).
- `Canonica.build(entrada, ajustes)`: o único lugar do corte, do teto e das cotas (hoje run_concept.canon +
  funnel.build_canon, A13). Numera [T#] e **fecha o banco**: depois dela `CitationBank` recusa número novo.
- `Tematica.select(card, canonica, critério)`: Decisions do card, com pré-ordem por nota, aspecto, conceito e BM25.
  Base curta: baixa o corte do card até o da canônica; se faltar, devolve o aviso «base insuficiente para este card».
  Guarda os ids lidos para a conferência (`verify` só aceita esses, A06).
- Entregas renomeadas: `entrada` e `canonica` no lugar de `found`, `pool`, `numerada`; somem `ai_entries`,
  `canon.rated`, `sense_rows` como nomes soltos (A12). Escopo de obras único, `self.selected` (A18).
- **Sucesso:** numa pesquisa de termo único, (a) toda chamada `ms.*` de trechos sai de `bases.py`; (b) a Decisions
  avalia cada parágrafo uma vez; (c) nenhum T# citado fica fora da canônica; (d) testes offline passam.

### Lote 2 — vários conceitos (G, risco médio) — **feito em 1.4.196**, exceto o marcado «→ lote 3»

Feito: em «cada um», a base de entrada de cada conceito é a da busca léxica (já com nota e aspecto), sem nova busca
nem nova nota; a relação lê a definição de cada conceito dessa mesma base; na relação pura, a lista da aba Busca
léxica deixa de pagar notas que ninguém lia. Glossário e verbete de cada conceito pedidos uma vez. Numeração em
ordem fixa: o 1º conceito, o 2º, …, e a relação por último (o banco sela depois dela); as obras ordenadas pela
lista, não pela ordem em que respondem. Pesquisa real («reurbex e recin», 09/11): reurbex T1–T213, recin
T214–T474, relação com 68 trechos; US$ 0,31.
→ lote 3: a paridade da base de um conceito com a do termo sozinho (família, vizinhança, semântica: reurbex teve
340 candidatos em «cada um» e 518 sozinho), e a canônica única com cotas por conceito, que ficou como uma canônica
por conceito numerada em sequência no mesmo banco.

Plano original:

- Uma base de entrada e uma canônica para a consulta inteira, com marca de conceito e cotas por conceito.
  A busca conjunta da relação (os conceitos com E) e os verbetes do par entram na formação da entrada.
- `part_job` e `relation_job` deixam de buscar e avaliar (A01, A02); leem a canônica pela marca.
- Verbete e glossário pedidos uma vez por conceito, numerados em ordem fixa (A16, A17).
- **Sucesso:** «reurbex» sozinho e dentro de «reurbex e recin» dá a mesma entrada para reurbex; a Decisions avalia
  cada parágrafo uma vez; a numeração não muda entre duas execuções iguais.

### Lote 3 — os consumidores (M, risco baixo a médio)

**3a — trechos e citações, feito em 1.4.197.** O banco selado recusa número de fora das canônicas (o trecho não vai
ao modelo). Neologia: definições, Cronologia e Cronologia das Definições só com trechos da canônica (a obra cujo
primeiro parágrafo não está nela fica com o ano e o total, sem o trecho); na relação, lê a base de entrada (sem
`matching_texts`). Foco: filtro na canônica, e sem trecho sugere nova pesquisa. Sistematização e Remissiologia: só a
canônica. Termos Associados, Neologia (locuções, derivados, formas) e «Refazer»: a canônica (o «Refazer» lê a
gravada). Vitrines: a canônica (na relação, a base dela). Caderno: sem busca extra (os guardados, como a aba Busca
léxica). Sentido pelo corpus: sem busca léxica nem semântica própria (booleana: alterna as obras da base de entrada;
vários conceitos: a canônica de cada um). Sinônimos do termo raro: sem a busca nos arquivos. Pesquisa real
(reurbex, 09/11): 281 números citados, nenhum fora da canônica (eram 21 citações a 24 números na 1.4.195).

**3b — contagens, Grafo e guarda, feito em 1.4.198.** `contagens.py`: as contagens da base de entrada (por forma e
obra, o total de um candidato nas obras selecionadas, a posição do primeiro parágrafo de cada obra), que a Neologia,
a família e os Termos Associados leem (sem a sessão privada do cliente, A20). Termos Associados sem busca própria e
sem «corpus inteiro»; o «Refazer» lê a canônica gravada. Grafo: monta, refaz e expande sobre a base canônica gravada
(Q16 b), sem «Ampliar para o corpus inteiro»; termo fora dela volta com `outside`. Guarda:
`tests/test_arquitetura_bases.py` falha se um módulo fora da lista buscar no corpus. Pesquisa real (reurbex, 09/11):
grafo de 38 nós sobre 135 trechos da canônica, expansão sobre ela, Neologia e Termos Associados normais.
O juízo de sinônimos (synonyms.py) é leitura da língua (regra reescrita em 09/11): pede ao corpus um trecho com os dois
termos lado a lado como evidência para a Decisions (sem ele, «ofiex» e «oficina extrafísica» deixam de se fundir).

**4 — vários conceitos, feito em 1.4.199.** Paridade (A02): a base de entrada de cada conceito é formada uma vez
(`concept_entrada`) como a do termo sozinho — léxica, núcleo, Família e Vizinhança, sinônimos, semântica do conceito e
a parte dele na semântica da pesquisa —, e a relação lê a mesma (sem a busca semântica em dobro). Canônica da
consulta: a cota de cada conceito é o teto dos Ajustes (decisão de 09/11: 800 por conceito, não 800 divididos); o
trecho de mais de um conceito tem um número só e a marca de todos (`concepts`, «também em …»).

**5 — nomes e escopo, feito em 1.4.200.** Nomes (A12): `ai_entries` → `entrada` e `sense_rows` → `entrada_raw` (a base
de entrada antes da nota). Escopo de obras (A18): semântica, Sentido pelo corpus, Grafo e Sistematização leem
`works()`, as obras escolhidas com uma Enciclopédia só (`selected`), como a léxica; sem escolha, todas. Ficam com
`st["sources"]` cru só as rotas depois da pesquisa (Grafo refeito e «Refazer» dos Termos Associados), que leem a
canônica gravada.


| Consumidor | Hoje | Passa a |
|---|---|---|
| Sentido pelo corpus | busca própria nos fallbacks (A08) | só a entrada |
| Neologia — definições | Sentido pelo corpus, `matching_texts` na relação (A09) | canônica |
| Neologia — Cronologia | `occurrences_ordered` no corpus (A03) | totais e datas da entrada; cita o primeiro parágrafo só se estiver na canônica |
| Foco | Encontrados com números novos (A04) | filtro na canônica; sem trechos, sugere nova pesquisa |
| Sistematização | até 150 abaixo do corte (A05) | só a canônica |
| Termos Associados e «Refazer» | `_collect` no corpus, `ms._session` (A09, A20) | canônica; totais da entrada |
| Vitrines | `found` + `verbete_full` | canônica; verbete inteiro como leitura de apoio |
| Caderno Word | busca extra por obra (A10) | só trechos da canônica |
| Termo raro — sinônimos | `rag=True` (A11) | sem busca nos arquivos |
| Panorama, «Termos da pesquisa», totais | `scoped_counts` no corpus | totais registrados na entrada |
| Grafo | busca própria em cada nó e na expansão | entrada; termo fora dela: «fora desta pesquisa» |
| Glossário parcial | número dobrado (A15) | casa pelo parágrafo |

- **Sucesso:** a tabela 1 da auditoria fica toda «sim»; o teste de arquitetura (lote 4) passa.

### Lote 4 — guarda e medição (P–M)

- Teste que falha se algum módulo fora de `bases.py` (e da Porteira e do «ver contexto») chamar busca de trechos no
  `ms.*`, e se o banco der número depois de fechado.
- Pesquisa comparada antes/depois: reurbex, um termo comum (ex.: «consciência») e uma relação. Medir custo da
  Decisions, tamanho de cada base, cards com «base insuficiente», tempo.
- **Sucesso:** os números da comparação ficam num relatório em reports/; você decide se os limites precisam de ajuste.

## Fronteiras decididas

Cronologia, leitura de apoio e Porteira: ver a seção «Fronteiras (rodada 4)» do ADR 0001.
