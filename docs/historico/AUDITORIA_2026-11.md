# Auditoria de dívida técnica — 02/11/2026

Escopo: backend (`backend/app`), frontend (`frontend/src`) e dependências. Base: versão 1.4.82 (`d874d6a`).
Prioridade = (impacto + risco) × (6 − esforço), notas de 1 a 5. A auditoria anterior (`AUDITORIA.md`, 20–22/10)
tratou de defeitos e segurança; esta, da estrutura do código.

Ponto de partida: ruff, ESLint e tsc limpos; 330 testes no backend e 12 no frontend. Ao fim: 342 e 37, sem avisos.

## Itens

| # | Item | Prioridade | Situação |
|---|---|---|---|
| 1 | «Cada conceito» duplicava o fluxo do termo simples em `research.py` | 24 | Feito (1.4.83) |
| 2 | Testes do frontend quase inexistentes | 21 | Feito (1.4.85) |
| 3 | `fold()` repetida em 9 arquivos, com variações | 20 | Feito (1.4.84) |
| 4 | `graph_image.py` e `thesaurus/corpus_stats.py` sem teste | 16 | Feito (1.4.86) |
| 5 | Dependências atrasadas | 15 | Quase tudo (1.4.89–1.4.94, 1.4.96) |
| 6 | `research.py` monolítico (2037 linhas) | 14 | Feito (1.4.87) |
| 7 | `FamilyView.tsx`, `Results.tsx` e `App.tsx` grandes | 15 | Feito (1.4.85, 1.4.88, 1.4.100) |
| 8 | Código morto | 10 | Feito (1.4.84) |

**1. Fluxo duplicado.** `part_job` refazia o glossário, as formas do Thesaurus e a leitura da base, e já tinha
divergido: no modo «cada conceito» faltavam a definição principal do glossário (o card mostrava o glossário
inteiro), a regra do modo canônico, o mínimo de caracteres, a definição nuclear (`defFirst`) e a retirada dos itens
repetidos. Os dois modos usam agora `glossary_slot`, `form_rows`/`too_short`, `reading_of` e
`start_nuclear`/`write_dossie`/`dedupe_into`.

**2. Testes do frontend.** O cálculo do mapa da família saiu de `FamilyView.tsx` para `lib/familyLayout.ts`
(sem React), com testes de sobreposição, recolhimento, ordem e colunas pela proporção; também `semCitations`, as
pontes do par (`pickBridges`) e a definição literal do card Definologia.

**3. `fold()`.** Uma só, com `foldWords` para as chaves de forma, em `lib/text`.

**4. Backend sem teste.** `test_graph_image.py` (anéis, rótulos sem sobreposição, PNG) e `test_corpus_stats.py`
(paginação, cache, lotes, recorte por obra).

**5. Dependências.** Tailwind 4.3.4, typescript-eslint 8.72.1, Vite 8 (Rolldown; build de ~7,7 s para ~0,7 s),
plugin do React 6, Vitest 5 (os 2 alertas críticos do `npm audit` saíram), ESLint 10, react-hooks 7, react-refresh
0.5, globals 17, lucide 1.x, TypeScript 6.0, motion 14 (1.4.98, conferido na tela: abas, gaveta, barra
lateral, Ajustes e volta à página inicial); no backend, FastAPI 0.162, Starlette 1.10, Uvicorn 0.54 e `httpx2`
para os testes da API. O Python é o mesmo do MainServer e do CorpusCLEAN: `pip check` sem conflitos, e os testes
do MainServer deram o mesmo resultado nas versões antigas e nas novas.

**6. `research.py`.** A `ResearchRun` herda as etapas de `run_context`, `run_lexical`, `run_side`, `run_concept`,
`run_focus` e `run_multi`; constantes e auxiliares em `run_common`. `research.py` ficou com 216 linhas.

**7. Arquivos grandes.** `FamilyView.tsx` de 1433 para 1271 linhas; `Results.tsx` de 828 para 647 (cards de
definologia em `results/Definologia.tsx`, panoramas em `results/lexical.tsx`); `App.tsx` de 828 para 676 (padrões, migrações e
estado guardado dos Ajustes em `lib/settings.ts`, com testes).

**8. Código morto.** `REL_SECTIONS`, `default_plan`, `PORT` (a porta vem do `DeepResearch.ps1`) e `Panel`.

**Regras do React Compiler (1.4.99).** O ESLint passa a usar o conjunto recomendado do react-hooks 7. Dos 23
pontos: os que zeravam estado quando a pesquisa ou o termo mudava passam a fazê-lo na própria renderização; as três
buscas que limpavam o resultado antes de buscar usam `lib/useFetch` (o resultado guarda a chave de que veio); os
laços que reatribuíam variáveis dentro de `.map()` viraram `for`; os nós do grafo são criados novos em vez de
alterados. Ficam três exceções comentadas no `GraphView` (o force-graph exige mexer no nó e na marca de zoom) e a
regra `preserve-manual-memoization` desligada: ela só avisa que o compilador pularia o `Results`, e o projeto não
usa o compilador.

**Também:** dos 143 `except Exception` do backend, 31 não deixavam rastro; 17 passam a registrar a falha no log
(1.4.97). O card Definologia deixou de mostrar o rótulo «Definição.» do glossário e do corpus (1.4.95).

## Pendente

- **TypeScript 7:** o typescript-eslint ainda não o aceita (pede < 6.1).
- **Fluxo da porteira em `App.tsx`** (`start`, `gate`, `pick*`, `launch`, ~190 linhas): poderia virar um hook, mas
  compartilha muito estado com a página (risco médio, ganho pequeno). Fica onde está.
- **`Results.tsx`:** as demais abas ficam; são quase só ligação com o estado da página.
- **`npm audit`:** 12 alertas moderados, todos do `minimatch` nas ferramentas de lint, sem correção disponível.

## Fora do escopo

- **MainServer:** 3 testes falham também nas versões antigas dos pacotes (a contagem de obras e dois da campanha do
  PROJ); 5 só falham na suíte inteira (um teste interfere em outro).
