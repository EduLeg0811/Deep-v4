# Avaliação da versão 1.3 (26/10/2026)

Quatro rodadas com os mesmos 4 termos (Proéxis, Tenepes, Cosmoética, Holomemória), cache desligado, compreensão em
gpt-6-luna com esforço médio. Juiz cego: gpt-6.1-sol, esforço alto, com a base completa, cada par julgado nas duas
ordens (notas de 1 a 10, média de fidelidade, profundidade, cobertura, concisão e coerência).

| rodada | teto da base | compreensão em blocos | esforço mínimo e repetição |
|---|---|---|---|
| r-a | 150 | não | como antes |
| r-b | 200 | não | como antes |
| r-c | 200 | sim | como antes |
| r-d | 200 | sim | sem esforço mínimo; compreensão sem o item dos blocos irmãos |

## Resultado do juiz

| comparação | média | vitórias (das 8 ordens) | decisão |
|---|---|---|---|
| cards, base 150 × 200 (r-a × r-b) | 6,67 → 6,95 | 2 × 6 | **teto 200** vira padrão |
| compreensão inteira × em blocos (r-b × r-c) | 7,85 → 7,97 | 3 × 5 | empate: blocos com mais profundidade e cobertura, menos concisão e fidelidade um pouco menor (8,1 → 7,9); fica como **opção, desligada** |
| cards com × sem esforço mínimo (r-c × r-d) | 7,03 → 7,00 | 4 × 4 | empate, com as seções ~30% mais rápidas: **sem esforço mínimo** vira padrão |
| compreensão com × sem o item dos blocos irmãos (r-c × r-d) | 7,90 → 7,88 | 4 × 4 | empate, e só 0 a 4 itens saíram por termo: fica **desligado** |

Ressalvas: a diferença entre duas rodadas iguais (Holomemória tem a mesma base de 42 trechos em r-a e r-b) chega a
0,3 ponto, então diferenças menores que isso são ruído. Em r-c, a triagem de Tenepes falhou por um instante da
Decisions API (os cards leram a base inteira); a triagem agora tenta de novo.

## Tempo

Com o gpt-6-luna, a compreensão inteira é escrita em 28 a 34 s (com o gpt-6.1-sol, cerca de 85 s), no mesmo tempo
das seções; em blocos, cerca de 27 s. O ganho que motivou a compreensão em blocos veio da troca de modelo.

Detalhes: `comparacao_r-a__r-b.md`, `comparacao_r-b__r-c.md`, `comparacao_r-c__r-d.md` e `juiz_*.md`.
