# Bases temáticas — a triagem dos blocos relacionais e das Relações Interdisciplinares

**Estado:** 18/11/2026, versão 1.6.000. Código: `backend/app/tematica.py` (`TEMATICAS`, `triagem`, `thematic`),
`bloco.bases_relacionais` e `run_concept.themes`. Fluxo completo: `docs/PIPELINE.md`.

A **base temática** é o pedaço da base canônica escolhido por uma pergunta própria da Decisions (ADR 0001: base de
entrada → canônica → temática). Até 18/11/2026 o código a chamava de «bloco ideativo» (`blocks.py`); «bloco» agora
quer dizer só os blocos da Compreensão (ADR 0004, `docs/catalogo_blocos.md`), que leem, em regra, a base que a ficha
do trecho dá. Desde a 1.6.000 (ADR 0005), a triagem só serve a quem a ficha não atende bem. As fichas antigas estão
em `docs/historico/blocos_ideativos_2026-10.md`.

## Quem tem triagem

| Quem | Onde | Corte | Mínimo | Teto | Camadas aceitas |
| :-- | :-- | --: | --: | --: | :-- |
| Desambiguação (bloco relacional) | Compreensão › Tipos e limites | 5 | 3 | 40 | núcleo, família |
| Antonimologia (`antonimologia`, bloco relacional) | Compreensão › Tipos e limites | 5 | 3 | 40 | núcleo, família |
| Autopesquisa (bloco relacional) | Compreensão › Casos | 5 | 0 | 25 | núcleo, família |
| Relações Interdisciplinares (`especialidades`, card) | Interrelações | 5 | 0 | 10 | núcleo |

Os três blocos relacionais são redigidos nos lotes como os demais; só a base muda. A triagem deles roda só se um card
pedido os usa. As Relações Interdisciplinares (desligadas no padrão) leem a sua base temática e pesquisam na web.

## Como funciona

1. **Triagem**: a Decisions API faz a pergunta de cada um (o texto em `TEMATICAS[chave]["questions"]`) a todos os
   trechos da canônica que não são fixos, em lotes paralelos, com a escala de 5 níveis; a nota de 0 a 10 é o valor
   esperado da escala. Só vão à pergunta os trechos de uma camada do léxico aceita e, em bases grandes, os de
   aspecto compatível. Com a lente do Orquestrador (um conceito visto por uma área, num contexto ou numa pergunta), a
   pergunta ganha «Nesta pesquisa, o bloco procura: …».
2. **Base temática**: os fixos (verbete, glossário) e os trechos no corte ou acima, do melhor ao pior, até o teto.
   Abaixo do mínimo, completa com os melhores logo abaixo do corte (até 2 pontos a menos, nunca abaixo de 3) e, se
   ainda faltar, desce ao corte da canônica; a base fica marcada como fraca.
3. **Sem a Decisions**: a triagem devolve None, e a base é a canônica inteira, com a dica por aspecto.

## Na tela e nos dados

Aba Canônica: «O que cada card leu», a sobreposição entre as bases temáticas e, em cada trecho, as bases em que entrou
com a nota. Nos dados gravados, as chaves seguem as antigas: `blocks` e `blockScores` em cada trecho da canônica,
`blocks` na canônica (a regra de cada triagem) e `blocos` no Orquestrador (as lentes).
