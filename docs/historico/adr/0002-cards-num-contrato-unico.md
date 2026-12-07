# 0002 — Cards num contrato único, sob o Orquestrador

**Data:** 09/11/2026 · **Estado:** aceita (rodadas 1 e 2) · em parte substituída pela ADR 0005 (06/12/2026: `review.py` e o Lote 4 saíram na
1.6.000; o contrato dos cards segue)

## Contexto

Só 13 seções seguiam um registro comum (`blocks.CARDS`) e um executor (`run_concept.cards`), e mesmo elas liam de
quatro jeitos. Dossiê da Compreensão, Definologia, Foco, Sistematização, Neologia, Vitrines, Relação e tabelas
comparativas tinham código próprio: cada um escolhia trechos, montava o prompt e conferia o resultado à sua maneira.
A Compreensão e a Sinonimologia liam a «temática geral», um caso à parte. O Orquestrador só dava instruções no começo
(9 abas) e nunca via o que os cards escreviam; a qualidade era conferida por regras avulsas de cada card. Cada regra
nova (como a das três bases, ADR 0001) precisava ser aplicada card a card.

## Decisão

1. **Linha de base antes do código:** a medição (reurbex, «consciência», «reurbex e recin») com os textos de todos os
   cards guardados, para comparar depois de cada lote.
2. **Card** é o que aparece na tela; **etapa** é o que alimenta os cards (Sentido pelo corpus, ponte, notas,
   triagem). Entram no contrato: as 13 seções, dossiê, Definologia, Foco, Sistematização, cards da Neologia, Vitrines,
   Relação, tabelas comparativas, Panorama, Família e Grafo.
3. **Categorias:** conteúdo, língua, apoio, visualização/contagem — todas pelo mesmo executor; muda só o que o card lê.
4. **Dossiê:** a regra de seleção é a das vagas por aspecto (a antiga temática geral), declarada no contrato.
5. **Sinonimologia:** seleção por formas — os trechos da canônica com as formas candidatas (sinônimos da Porteira,
   vizinhança do Thesaurus, sinônimos do conceito) e algumas vagas de definição; até 120.
6. **Relação:** os parágrafos que reúnem os conceitos e os verbetes do par entram na base de entrada (marca
   «relação»); a canônica os inclui e o card da Relação escolhe ali a sua base temática. `aiRelation` e
   `aiRelationDef` saem dos Ajustes e viram mínimo e máximo do card. No modo «só a relação», nada muda.
7. **Conferências** iguais para todo card de conteúdo: citação válida, card vazio, base insuficiente, tipo de item.
   Repetição entre cards diferentes só é sinalizada à revisão; dentro de um grupo (analogias) continua removida.
8. **Revisão do Orquestrador:** uma chamada (terra) no fim, sobre o resumo de cada card (conteúdo encurtado, trechos
   usados, alertas): aprova ou manda refazer, com instrução; uma rodada, até 3 cards, que voltam pelas conferências.
   Em vários conceitos, uma revisão por conceito e uma da Relação.
9. **Quem decide o que roda:** os Ajustes ligam e desligam; o Orquestrador dá a lente de cada card de conteúdo e pode
   pular um card irrelevante para a consulta, com o motivo mostrado no card.

## Detalhes (rodada 2)

10. **Refazer:** a instrução do Orquestrador vai ao prompt e a base temática do card pode ser ampliada uma vez
    (corte mais baixo, até o da canônica).
11. **A revisão lê só os cards de conteúdo.**
12. **Onde aparece:** no verso de cada card («aprovado» ou «refeito: motivo»); o card refeito leva uma marca discreta.
13. **Card pulado:** aparece recolhido, com o motivo e «gerar mesmo assim».
14. **Ajuste:** «Revisão do Orquestrador», ligada por padrão.
15. **Lotes:** 0 linha de base · 1 registro com todos os cards (sem mudar o que fazem; executor único para língua,
    apoio e visualização) · 2 cards de conteúdo no executor, com as conferências · 3 Relação como base temática ·
    4 revisão, cards pulados e Ajuste, com a medição final. Cada lote é comparado com a linha de base.

## Andamento

- **Lote 0 (09/11):** linha de base em `reports/linha_base_2026-11-09/` (`backend/tools/medir.py`). Revelou o teto de
  200 da busca booleana do MainServer (corrigido lá: até 5000 e o total real na busca de uma obra) e a perda da nota de
  uma obra inteira quando um lote da Decisions falhava (1.4.201: o lote é repetido e os outros ficam).
- **Lote 1 (1.4.202):** `backend/app/cards.py`, o registro com os 38 cards das abas (categoria, leitura, seleção,
  mínimo e máximo, produtor, extras, conferências, Ajuste). Relatório e Caderno ficam fora (documentos que reúnem os
  cards); o dossiê é um produtor de várias seções. `cards.execute` roda os cards do backend de língua, apoio e
  visualização (Terminologia, Neologia, Vitrines, Grafo) com o mesmo registro de tempo, estado e erro
  (`result.cardRuns`); o que cada um produz não mudou. Guarda: `tests/test_cards_registro.py`.
- **Lote 2 (1.4.203):** os cards de conteúdo pelo executor (dossiê, blocos, Sinonimologia, Termos Associados, Foco,
  Sistematização, tabelas comparativas). Conferências em todos (`cards.alerts`: erro, vazio, sem citação, citações
  removidas, base insuficiente; o tipo de item na Sinonimologia), no card (`alerts`) e em `cardRuns`; a repetição
  entre cards de grupos diferentes é só sinalizada (`repete:<card>`). A Sinonimologia lê a sua base por formas
  (até 120: os trechos com um outro nome, depois 20 que definem). Medição em `reports/medicao_lote2_2026-11-09/`.
- **Lote 3 (1.4.204):** em «cada um», a canônica da relação traz todos os parágrafos conjuntos que passam no corte
  (sem repetidos, até o teto da canônica), e o card da Relação escolhe ali a sua base temática: os verbetes, até 10
  trechos de cada conceito tirados da canônica dele (os mesmos [T#] da aba do conceito) e até 60 parágrafos
  conjuntos. `aiRelation` e `aiRelationDef` saíram dos Ajustes: são o máximo do card no registro (mínimo 4, para a
  conferência «base insuficiente»). O card passa pelo executor. Em «só a relação», a base continua a do card.
  Guarda: `tests/test_bases.py` (`test_relacao_le_a_sua_base_tematica_na_canonica`). Medição em
  `reports/medicao_lote3_2026-11-09/`.
- **Lote 4 (1.4.205):** `backend/app/review.py`. No fim dos cards de cada conceito (e da Relação com as tabelas),
  uma chamada ao Orquestrador lê o resumo de cada card de conteúdo e aprova ou manda refazer; até 3 cards refeitos,
  pelo executor. Refazem-se os blocos (com a base temática ampliada até o corte da canônica), a Sinonimologia, os
  demais cards de conteúdo dos `modules`, o dossiê e a Relação; o Foco, a Sistematização, os Termos Associados e as
  tabelas só ficam «apontados». O veredito e as conferências aparecem no verso (`cardRuns`); o card refeito leva a
  marca «refeito pelo Orquestrador». O diretor ganhou `cards.pular` (só a Sinonimologia, a Desambiguação, as
  Especialidades e as analogias; até 4, com o motivo): o card pulado aparece recolhido, e «gerar mesmo assim» refaz
  a pesquisa com `forceCards` e o cache ligado. Ajuste «Revisão do Orquestrador» (`orchestratorReview`), ligado.
  Guarda: `tests/test_review.py`. Medição em `reports/medicao_lote4_2026-11-09/`.

## Consequências

- Uma regra nova vale para todos os cards de uma vez, no executor.
- A «temática geral» deixa de existir como nome: é a regra de seleção do dossiê.
- A revisão acrescenta uma chamada ao Orquestrador por conceito e até 3 cards refeitos: custo e tempo a medir.
- O risco está na Compreensão e na Sinonimologia, afinadas por benchmark: por isso a linha de base vem antes.
