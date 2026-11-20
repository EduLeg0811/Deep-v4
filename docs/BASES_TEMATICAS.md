# Bases temáticas e seleção dos blocos relacionais

Versão 1.7.000. Veja o [fluxo completo](PIPELINE.md) e o [catálogo de blocos](catalogo_blocos.md).

A base temática seleciona, dentro da canônica, os trechos que atendem a uma pergunta específica. Os blocos relacionais
e as Relações Interdisciplinares usam perguntas próprias.

## Blocos relacionais

Desambiguação, Antonimologia e Autopesquisa recebem notas de 0 a 4 na primeira etapa da ficha. A ficha restringe as
perguntas às camadas admitidas para cada bloco e aplica a lente da pesquisa quando disponível. A seleção usa a nota
do bloco, a relevância do trecho e a nota da canônica. Quando falta material, ela pode completar a base com a faixa
inferior da nota do bloco. O mínimo e o teto vêm do catálogo.

A pesquisa inicial, a geração sob demanda e a revisão passam pelo mesmo produtor, que seleciona a base em
`bloco.bases_relacionais`. A geração sob demanda complementa as notas da ficha para os blocos fora do plano inicial.

## Relações Interdisciplinares

A triagem de `tematica.py` pontua a pertinência dos trechos da canônica a áreas externas. O card admite a camada do
núcleo, usa corte 5 na escala de 0 a 10 e lê até 10 trechos selecionados. A pesquisa na web é opcional. Se a Decisions
ficar indisponível, o card usa o recorte de fallback por aspecto.

A seleção dos blocos fica nas bases de cada bloco e na ficha salva. A triagem interdisciplinar aparece na aba
Canônica com as chaves `blocks` e `blockScores`.
