# 0007 — O Catálogo Global TEC é um produto à parte, opcional

**Data:** 06/12/2026 · **Estado:** aceita

## Contexto

O Catálogo Global TEC (`backend/app/tec/`, frontend `components/tec/`) reúne as técnicas encontradas nas pesquisas
concluídas num banco SQLite próprio (`data/tec_catalog*.sqlite3`), com uma tela aberta pelo ícone no rodapé do painel
lateral. Até aqui ele ficava sempre ligado: ao fim de **toda** pesquisa, gravava as técnicas dela, e apagar o
histórico ou uma pesquisa mexia no catálogo.

## Decisão

1. **Produto à parte.** O catálogo não é etapa da pesquisa: lê o resultado gravado depois que ela termina e não
   altera nada nela.
2. **Opcional, desligado no padrão.** `DEEPRESEARCH_TEC_ENABLED=1` liga, de uma vez: as rotas `/api/tec`, a
   ingestão de cada pesquisa concluída (e depois de gerar blocos sob demanda), a limpeza ao apagar pesquisas e o ícone
   no rodapé do painel lateral (`options.features.tec`).
3. **O que fica fora.** A aba TEC de cada pesquisa (o Inventário de Técnicas, rota `inventario/tecnicas`) é da
   pesquisa e continua como está.

## Consequências

- Com o catálogo desligado, o banco existente não é apagado nem atualizado; ao religar, o botão «reconstruir» da
  tela refaz o catálogo a partir das pesquisas salvas.
- Os testes ligam o catálogo (`tests/conftest.py`) para cobrir as rotas.
