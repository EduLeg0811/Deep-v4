# Leitura da consulta pela IA (02/11/2026)

`interpret.read` (gpt-6-luna, esforço baixo, JSON) e `interpret.plan` (conferência no Thesaurus e na consulta,
coesão do corpus) em entradas variadas. «Busca» é o que a pesquisa procura; «—» = sem plano (porteira de antes).

**Busca certa: 27 de 28** · tipo certo: 25 de 28 · tempo da IA: média 2.5 s, máximo 3.6 s

| consulta | esperado | busca | tipo lido | conceitos da IA | coesão | ok |
|---|---|---|---|---|---|---|
| interação recin-recéxis | relacao · Recin e Recéxis | Recin e Recéxis | relacao | Recin, Recéxis | concepts | ✓ |
| binômio admiração-discordância | conceito · — | — | — | — | — | ✓ |
| crescendo recéxis-recin | relacao · Recéxis e Recin | Recéxis e Recin | relacao | Recéxis, Recin | concepts | ✓ |
| sinergismo tenepes-ofiex | relacao · Tenepes e Ofiex | Tenepes e Ofiex | relacao | Tenepes, Ofiex | concepts | ✓ |
| trinômio motivação-trabalho-lazer | conceito · — | — | relacao | Motivação, Trabalho, Lazer | locution | ✓ |
| relação entre tenepes e ofiex | relacao · Tenepes e Ofiex | Tenepes e Ofiex | relacao | Tenepes, Ofiex | concepts | ✓ |
| recin-recéxis | relacao · Recin e Recéxis | Recin e Recéxis | relacao | Recin, Recéxis | — | ✓ |
| como a cosmoética se relaciona com o paradireito | relacao · Cosmoética e Paradireito | Cosmoética e Paradireito | relacao | Cosmoética, Paradireito | concepts | ✓ |
| recin × recéxis | contraponto · Recin e Recéxis | Recin e Recéxis | contraponto | Recin, Recéxis | concepts | ✓ |
| diferença entre tenepes e ofiex | contraponto · Tenepes e Ofiex | Tenepes e Ofiex | contraponto | Tenepes, Ofiex | concepts | ✓ |
| assistência versus assistencialismo | contraponto · Assistência e Assistencialismo | Assistência e Assistencialismo | contraponto | Assistência, Assistencialismo | concepts | ✓ |
| antagonismo lucidez-robotização | contraponto · Lucidez e Robotização | Lucidez e Robotização | contraponto | Lucidez, Robotização | concepts | ✓ |
| recin segundo a Psicologia | area · Recin | Recin | area | Recin | concepts | ✓ |
| a tenepes na Experimentologia | area · Tenepes | Tenepes | area | Tenepes | concepts | ✓ |
| autocrítica sob o enfoque da Cosmoeticologia | area · Autocrítica | Autocrítica | area | Autocrítica | concepts | ✓ |
| recin na dupla evolutiva | contexto · Recin e Dupla Evolutiva | Recin e Dupla Evolutiva | contexto | Recin, Dupla Evolutiva | concepts | ✓ |
| tenepes na terceira idade | contexto · Tenepes | Tenepes | contexto | Tenepes | concepts | ✓ |
| proéxis do pesquisador | contexto · Proéxis|Proéxis e Pesquisador | — | conceito | Proéxis do Pesquisador | concepts | ✗ |
| como começar a recin? | pergunta · Recin | Recin | pergunta | Recin | concepts | ✓ |
| por que a recéxis falha? | pergunta · Recéxis | Recéxis | pergunta | Recéxis | concepts | ✓ |
| o que é a tenepes | pergunta · Tenepes | Tenepes | conceito | Tenepes | — | ✓ |
| como a tenepes leva à ofiex? | pergunta · Tenepes e Ofiex | Tenepes e Ofiex | relacao | Tenepes, Ofiex | concepts | ✓ |
| personalidade antigargalo | conceito · — | — | conceito | Personalidade Antigargalo | locution | ✓ |
| livro dos credores | conceito · — | — | conceito | Livro dos Credores | locution | ✓ |
| Comunex de Paraprocedência | conceito · — | — | conceito | Comunex de Paraprocedência | concepts | ✓ |
| conscin lúcida | conceito · — | — | conceito | Conscin | locution | ✓ |
| código pessoal de cosmoética | conceito · — | — | — | — | — | ✓ |
| Público-Alvo | conceito · — | — | — | — | — | ✓ |

## Leituras

- **interação recin-recéxis** → Estudar como a recin e a recéxis se influenciam mutuamente. *Moldura:* interação (influência mútua, nos dois sentidos).
- **crescendo recéxis-recin** → Estudar a progressão da Recéxis à Recin. *Moldura:* crescendo (progressão da Recéxis à Recin, nessa ordem).
- **sinergismo tenepes-ofiex** → Estudar o efeito conjunto da Tenepes e da Ofiex. *Moldura:* sinergismo (efeito conjunto maior que a soma das partes).
- **relação entre tenepes e ofiex** → Estudar a relação entre Tenepes e Ofiex. *Moldura:* relação (ligação em geral).
- **recin-recéxis** → Estudar a relação entre Recin e Recéxis.
- **como a cosmoética se relaciona com o paradireito** → Estudar como a Cosmoética se relaciona com o Paradireito. *Moldura:* relação (ligação em geral).
- **recin × recéxis** → Estudar as diferenças entre Recin e Recéxis. *Moldura:* × (distinção e oposição).
- **diferença entre tenepes e ofiex** → Estudar as diferenças entre Tenepes e Ofiex. *Moldura:* diferença (distinção entre os conceitos).
- **assistência versus assistencialismo** → Contrapor Assistência e Assistencialismo. *Moldura:* versus (oposição e distinção).
- **antagonismo lucidez-robotização** → Estudar a oposição entre lucidez e robotização. *Moldura:* antagonismo (oposição).
- **recin segundo a Psicologia** → Estudar a Recin segundo a Psicologia. *Recorte:* Psicologia.
- **a tenepes na Experimentologia** → Estudar a Tenepes sob a perspectiva da Experimentologia. *Recorte:* Experimentologia.
- **autocrítica sob o enfoque da Cosmoeticologia** → Estudar a Autocrítica sob o enfoque da Cosmoeticologia. *Recorte:* Cosmoeticologia.
- **recin na dupla evolutiva** → Estudar a recin no contexto da dupla evolutiva.
- **tenepes na terceira idade** → Estudar a tenepes no contexto da terceira idade. *Recorte:* terceira idade.
- **como começar a recin?** → Estudar como começar a recin.
- **por que a recéxis falha?** → Investigar por que a recéxis pode falhar.
- **o que é a tenepes** → Estudar o conceito de Tenepes.
- **como a tenepes leva à ofiex?** → Estudar como a tenepes pode levar à ofiex.
