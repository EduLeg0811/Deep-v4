# 0008 — A Taxonomia substitui o bloco Taxologia

**Data:** 06/12/2026 · **Estado:** aceita

## Contexto

Dois caminhos diziam «que tipos o conceito tem»:

- o **bloco Taxologia** da Compreensão (ADR 0004 e 0005), redigido nos lotes com a base que a ficha do trecho dá a
  ele, dentro do card «Tipos e limites»;
- a **aba Taxonomia** (`taxonomia.py`, 05/12), que lê a base canônica inteira, descobre de 4 a 8 agrupamentos
  próprios do tema (LLM), classifica cada trecho neles (Decisions) e redige uma síntese por agrupamento, com
  subgrupos e os Aportes Singulares.

A Taxonomia chamava os seus agrupamentos de «blocos», o mesmo nome da unidade da Compreensão (`CONTEXT.md`).
Segundo o dono, ela dá respostas muito boas.

## Decisão

1. **Fica a Taxonomia, sai a Taxologia.** O bloco `taxologia` sai do catálogo (`catalogo.BLOCOS`), dos lotes
   (`bloco.LOTES`) e da cobertura de classificações nomeadas (`bloco._NOMEADOS`). O card-receita `tipos_limites`
   passa a se chamar «Limites» (Desambiguação e Antonimologia); o id fica, porque os Ajustes e os resultados salvos o
   usam.
2. **Grupo, não bloco.** Os agrupamentos da Taxonomia chamam-se **grupos taxonômicos** (subdivisões: subgrupos), nos
   prompts, na tela e no código. Os dados já usavam `grupos`/`subgrupos`, então os resultados salvos continuam
   legíveis.
3. **O aspecto «taxologia» dos trechos fica.** A nota da base de entrada ainda marca o aspecto `taxologia` (tipos,
   escalas, classificações) de cada trecho, e a busca continua protegendo parágrafos de classificação; isso alimenta a
   base canônica que a Taxonomia lê.

## Consequências

- Os tipos e as classificações do conceito saem só na aba Taxonomia; ela continua opcional nos Ajustes (Abas).
- Resultados antigos com um bloco `taxologia` ainda são exibidos como foram gravados; pesquisas novas não o produzem.
- `docs/catalogo_blocos.md` deixa de listar a Taxologia como bloco ativo.
