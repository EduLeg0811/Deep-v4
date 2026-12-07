# 0006 — O Modo BOT é uma ferramenta à parte

**Data:** 06/12/2026 · **Estado:** aceita

## Contexto

O Modo BOT (`backend/app/bot/`, frontend `components/bot/`) entrou a partir de 26/11 sem ADR. Ele conversa sobre o
corpus de dois jeitos: sobre as pesquisas anexadas (lê a base canônica gravada delas) e no Modo BOT Aberto, em que o
Mini-Funil (`bot/mini_funnel.py`) busca no corpus por conta própria (léxica, semântica, glossário e os verbetes-âncora
da Enciclopédia) e monta uma base para responder. Essa base se chamava «Mini Base Canônica», como se fosse uma
terceira canônica ao lado da da pesquisa. A auditoria de 06/12 apontou o risco: três pipelines (pesquisa, BOT,
Taxonomia) sobre três «canônicas», e o dono como única pessoa capaz de dizer qual está certa.

## Decisão

1. **Ferramenta à parte, como a Busca Corpus.** O BOT não é etapa da pesquisa: não cria trecho da canônica, número
   [T#] de pesquisa, base temática nem item de bloco. O que ele lê do corpus no Modo Aberto é «consulta livre» no
   sentido da ADR 0001 (emenda de 06/12), mesmo estando listado em «conteúdo» no teste dessa ADR.
2. **Base da conversa.** A base que o Mini-Funil monta chama-se **base da conversa** (`CONTEXT.md`), não «canônica».
3. **Sobre pesquisas anexadas, só leitura.** Com pesquisas anexadas, o BOT lê a base canônica gravada delas e não
   a altera.
4. **Desligado no padrão.** `DEEPRESEARCH_BOT_ENABLED=1` liga as rotas `/api/bot`, a Ontologia Viva e a tela.

## Consequências

- A pesquisa não depende do BOT; desligado, nada muda nela.
- O BOT pode buscar no corpus com regras próprias sem violar a ADR 0001, desde que não grave nada na pesquisa.
- Uma resposta do BOT não é citável como a pesquisa: os números que ele mostra são da base da conversa.
