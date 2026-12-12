# Calibração da coesão (30/10/2026)

A porteira lê uma consulta de várias palavras pela **coesão** no corpus: parágrafos com a frase exata ÷ parágrafos
com as palavras juntas (`compound.classify`). Para fixar os cortes, foram medidos no corpus inteiro (19 obras):

- **25 locuções conhecidas**: termos de duas palavras do Thesaurus, com 15 parágrafos ou mais (amostra aleatória);
- **30 pares de conceitos** que andam juntos no corpus (tenepes e ofiex, conscin e consciex, soma e psicossoma…).

## Resultado

| grupo | coesão mínima | coesão máxima | acima de 0,45 |
|---|---|---|---|
| locuções | 0,19 | 1,00 | 23 de 25 |
| pares de conceitos | 0,00 | 0,07 | 0 de 30 |

Os dois grupos não se sobrepõem. Cortes adotados:

- **locução**: coesão ≥ **0,45** e a frase em 3 parágrafos ou mais (antes: 0,5);
- **conceitos**: coesão < **0,15** (antes: 0,3);
- **entre os dois**: a porteira pergunta, com a frase digitada em primeiro lugar.

As locuções abaixo de 0,45 (Saúde Mental, Pan-Judaísmo) juntam palavras muito comuns, que aparecem lado a lado
também fora da locução; caem na faixa do meio, em que a porteira pergunta. Na prática são termos do Thesaurus, e a
porteira nem chega a classificá-las.

## Locuções

| termo | frase | juntos | coesão |
|---|---|---|---|
| Saúde Mental | 17 | 89 | 0.19 |
| Pan-Judaísmo | 20 | 54 | 0.37 |
| Assediador Interconsciencial | 28 | 59 | 0.47 |
| Atributo Consciencial | 41 | 86 | 0.48 |
| Autodomínio consciencial | 35 | 55 | 0.64 |
| Automimeses Dispensáveis | 68 | 104 | 0.65 |
| Energia Consciencial | 490 | 700 | 0.70 |
| Banho Energético | 33 | 47 | 0.70 |
| Princípios Cosmoéticos | 78 | 111 | 0.70 |
| Ataque Paraterapêutico | 54 | 72 | 0.75 |
| Possessões Interconscienciais | 15 | 19 | 0.79 |
| Mau-caratismo | 12 | 15 | 0.80 |
| Ponto Pacífico | 20 | 25 | 0.80 |
| Infiltrado Cosmoético | 28 | 34 | 0.82 |
| Clarividência Hipnopômpica | 17 | 20 | 0.85 |
| Vida Humana | 1814 | 2116 | 0.86 |
| Atacadismo Consciencial | 94 | 107 | 0.88 |
| Base Física | 470 | 525 | 0.90 |
| Autobilocação Consciencial | 97 | 108 | 0.90 |
| Dragona Parapsíquica | 39 | 43 | 0.91 |
| Estado Mundial | 355 | 375 | 0.95 |
| Cons Magnos | 145 | 153 | 0.95 |
| Bem-Estar | 340 | 348 | 0.98 |
| Atrator Ressomático | 99 | 100 | 0.99 |
| Palavra-Chave | 19 | 19 | 1.00 |

## Pares de conceitos

| par | frase | juntos | coesão |
|---|---|---|---|
| proéxis completismo | 0 | 59 | 0.00 |
| cosmoética paradireito | 0 | 99 | 0.00 |
| amparador tenepes | 0 | 251 | 0.00 |
| assédio desassim | 0 | 0 | 0.00 |
| holopensene grupocarma | 0 | 43 | 0.00 |
| parapsiquismo lucidez | 0 | 179 | 0.00 |
| projeção psicossoma | 0 | 452 | 0.00 |
| energia desassim | 0 | 14 | 0.00 |
| evolução megafraternidade | 0 | 58 | 0.00 |
| autopesquisa autocrítica | 0 | 13 | 0.00 |
| interassistência megafraternidade | 0 | 8 | 0.00 |
| holomemória ressoma | 0 | 11 | 0.00 |
| serenão megafraternidade | 0 | 17 | 0.00 |
| epicon tares | 0 | 13 | 0.00 |
| comunex paraprocedência | 0 | 49 | 0.00 |
| lucidez autocrítica | 0 | 41 | 0.00 |
| holopensene assédio | 0 | 42 | 0.00 |
| parapsiquismo energia | 1 | 237 | 0.00 |
| soma psicossoma | 2 | 427 | 0.01 |
| dessoma ressoma | 1 | 164 | 0.01 |
| assistência tares | 1 | 130 | 0.01 |
| mentalsoma holossoma | 1 | 85 | 0.01 |
| tenepes amparador | 3 | 251 | 0.01 |
| conscin consciex | 23 | 1357 | 0.02 |
| proéxis invéxis | 1 | 56 | 0.02 |
| assédio amparador | 1 | 52 | 0.02 |
| cosmoética megafraternidade | 2 | 84 | 0.02 |
| tacon tares | 4 | 156 | 0.03 |
| invéxis recéxis | 5 | 77 | 0.07 |
| tenepes ofiex | 15 | 204 | 0.07 |


# Revisão de 12/12/2026: a locução com as suas formas, no corpus todo

A coesão passou a contar a frase **com as suas formas** (flexões e a preposição com ou sem artigo: «recuperação de
cons» e «recuperação dos cons») e a se medir sempre no **corpus todo**: o que uma expressão é não depende das obras
marcadas. Entrou também a **presunção de unidade**: com a coesão a partir de 0,15, a frase é locução se aparece em
40 parágrafos ou mais (`UNIT_MIN`) ou se um termo do glossário a contém inteira («Efeito da Recuperação de Cons»).
Os cortes de 0,45, 0,25 (com preposição) e 0,15 ficam.

O caso que motivou a revisão: «recuperação de cons» nas 13 obras de um usuário dava 18 de 182 (0,10, «dois
conceitos»); o corpus escreve mais «recuperação dos cons». Com as formas, no corpus todo: 302 de 362 (0,83, locução).

| grupo | coesão mínima | coesão máxima | lidos como locução |
|---|---|---|---|
| locuções | 0.16 | 1.00 | 25 de 25 |
| pares de conceitos | 0.00 | 0.10 | 0 de 30 |

Saúde Mental (0,16) fica locução pela presunção: é termo do glossário. Os pares continuam abaixo de 0,15, e o maior
deles com a frase frequente (conscin consciex, 23 parágrafos) fica longe dos 40 do `UNIT_MIN`.

## Locuções (revisão)

| termo | frase | juntos | coesão | leitura | formas contadas |
|---|---|---|---|---|---|
| Saúde Mental | 17 | 107 | 0.16 | locução (glossário) | — |
| Pan-Judaísmo | 20 | 20 | 1.00 | locução | — |
| Assediador Interconsciencial | 68 | 74 | 0.92 | locução | assediadores interconscienciais, assediadora interconsciencial |
| Atributo Consciencial | 214 | 214 | 1.00 | locução | atributos conscienciais |
| Autodomínio consciencial | 38 | 79 | 0.48 | locução | — |
| Automimeses Dispensáveis | 70 | 108 | 0.65 | locução | — |
| Energia Consciencial | 1869 | 1869 | 1.00 | locução | energias conscienciais |
| Banho Energético | 54 | 54 | 1.00 | locução | banhos energéticos |
| Princípios Cosmoéticos | 103 | 120 | 0.86 | locução | princípio cosmoético |
| Ataque Paraterapêutico | 59 | 72 | 0.82 | locução | ataques paraterapêuticos |
| Possessões Interconscienciais | 16 | 22 | 0.73 | locução | — |
| Mau-caratismo | 13 | 18 | 0.72 | locução | — |
| Ponto Pacífico | 26 | 26 | 1.00 | locução | pontos pacíficos |
| Infiltrado Cosmoético | 39 | 39 | 1.00 | locução | infiltrada cosmoética, infiltrados cosmoéticos |
| Clarividência Hipnopômpica | 19 | 20 | 0.95 | locução | clarividências hipnopômpicas |
| Vida Humana | 2386 | 2646 | 0.90 | locução | vidas humanas, vida humanas |
| Atacadismo Consciencial | 98 | 117 | 0.84 | locução | atacadismos conscienciais |
| Base Física | 487 | 560 | 0.87 | locução | bases físicas |
| Autobilocação Consciencial | 100 | 112 | 0.89 | locução | — |
| Dragona Parapsíquica | 39 | 43 | 0.91 | locução | — |
| Estado Mundial | 360 | 385 | 0.94 | locução | — |
| Cons Magnos | 147 | 157 | 0.94 | locução | — |
| Bem-Estar | 347 | 557 | 0.62 | locução | — |
| Atrator Ressomático | 102 | 102 | 1.00 | locução | atratora ressomática, atratores ressomáticos |
| Palavra-Chave | 19 | 33 | 0.58 | locução | — |

## Pares de conceitos (revisão)

| termo | frase | juntos | coesão | leitura | formas contadas |
|---|---|---|---|---|---|
| proéxis completismo | 0 | 70 | 0.00 | conceitos | — |
| cosmoética paradireito | 0 | 101 | 0.00 | conceitos | — |
| amparador tenepes | 1 | 267 | 0.00 | conceitos | amparadores tenepes |
| assédio desassim | 0 | 1 | 0.00 | conceitos | — |
| holopensene grupocarma | 0 | 63 | 0.00 | conceitos | — |
| parapsiquismo lucidez | 0 | 201 | 0.00 | conceitos | — |
| projeção psicossoma | 0 | 804 | 0.00 | conceitos | — |
| energia desassim | 0 | 16 | 0.00 | conceitos | — |
| evolução megafraternidade | 0 | 71 | 0.00 | conceitos | — |
| autopesquisa autocrítica | 2 | 20 | 0.10 | conceitos | autopesquisas autocríticas |
| interassistência megafraternidade | 0 | 9 | 0.00 | conceitos | — |
| holomemória ressoma | 0 | 17 | 0.00 | conceitos | — |
| serenão megafraternidade | 0 | 19 | 0.00 | conceitos | — |
| epicon tares | 0 | 43 | 0.00 | conceitos | — |
| comunex paraprocedência | 0 | 51 | 0.00 | conceitos | — |
| lucidez autocrítica | 0 | 62 | 0.00 | conceitos | — |
| holopensene assédio | 0 | 46 | 0.00 | conceitos | — |
| parapsiquismo energia | 1 | 257 | 0.00 | conceitos | — |
| soma psicossoma | 3 | 439 | 0.01 | conceitos | — |
| dessoma ressoma | 1 | 186 | 0.01 | conceitos | — |
| assistência tares | 1 | 147 | 0.01 | conceitos | — |
| mentalsoma holossoma | 1 | 107 | 0.01 | conceitos | — |
| tenepes amparador | 3 | 267 | 0.01 | conceitos | — |
| conscin consciex | 23 | 1440 | 0.02 | conceitos | — |
| proéxis invéxis | 1 | 93 | 0.01 | conceitos | — |
| assédio amparador | 1 | 59 | 0.02 | conceitos | — |
| cosmoética megafraternidade | 3 | 104 | 0.03 | conceitos | — |
| tacon tares | 4 | 173 | 0.02 | conceitos | — |
| invéxis recéxis | 5 | 97 | 0.05 | conceitos | — |
| tenepes ofiex | 15 | 242 | 0.06 | conceitos | — |
