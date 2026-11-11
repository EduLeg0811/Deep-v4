# Avaliação das etapas 2 e 3 (26/10/2026)

Quatro rodadas com os mesmos 4 termos (Proéxis, Tenepes, Cosmoética, Holomemória), cache desligado, padrões da
versão 1.3.1 (compreensão em gpt-6-luna médio, base de 200). Juiz cego: gpt-6.1-sol, esforço alto, base completa,
cada par julgado nas duas ordens.

| rodada | o que muda |
|---|---|
| e2-base | os padrões da 1.3.1 |
| e2-cam | camadas do léxico: Família (prefixadas, compostas) e Vizinhança (sinônimos) no funil |
| e2-camdef | camadas + definição primeiro (lente dos blocos e das listas da compreensão) |
| e2-desluna | os padrões, com a Desambiguação em gpt-6-luna (em vez de gpt-6.1-sol) |

## Resultado

| comparação | média do juiz | vitórias (8 ordens) | decisão |
|---|---|---|---|
| cards: base × camadas | 6,42 → 6,92 | 2 × 6 | **camadas ligadas** (padrão) |
| cards: camadas × camadas + definição primeiro | 6,80 → 6,70 | 4 × 4 | empate, seções 10–18 s mais lentas: **definição primeiro fica como opção** |
| compreensão: camadas × camadas + definição primeiro | 7,72 → 7,90 | 3 × 5 | leve vantagem em profundidade e cobertura, menos concisão |
| cards: Desambiguação em sol × luna | 7,17 → 6,65 | 8 × 0 | **Desambiguação segue em gpt-6.1-sol** |

As camadas trouxeram de 0 a 12 trechos da Família por termo (nenhum da Vizinhança nesses 4 termos: os sinônimos
quase não ocorrem no LO e no DAC). O ganho veio de Cosmoética: 12 trechos da Família, itens nos cards 45 → 59,
trechos citados 49 → 60. Parafatos quase não mudou (Proéxis 7 → 8, Cosmoética 3 → 4): o que falta nesse bloco não
é a forma do termo, é trecho que trate do assunto.

Ressalva sobre o ruído: as mesmas respostas de e2-base receberam 6,42 num juiz e 7,17 em outro. Só a Desambiguação
(8 × 0) e, em menor grau, as camadas (6 × 2) passam claramente do ruído.

## Etapa 3

O orquestrador dos cards passou a seguir um registro declarativo (`blocks.CARDS`: o que cada card lê e o que
recebe além disso); sem mudança de comportamento, coberto pelos testes.

Detalhes: `comparacao_e2-*.md` e `juiz_e2-*.md`.
