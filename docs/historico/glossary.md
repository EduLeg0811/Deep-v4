# Glossário do MainServer no DeepResearch

Atualização de 23–24/10/2026.

O modo padrão é **Canônicas**. Ele solicita ao MainServer a definição literal do
termo, com evidência e citação, e recusa textos sem essa comprovação. Uma etiqueta
antiga `canonica` ou um tipo desconhecido não bastam. A consulta procura também
o verbete exato do corpus quando uma redação antiga do glossário não é elegível.
Uma entrada apenas relacionada não substitui o conceito pesquisado; aliases
herdados precisam de equivalência comprovada para esse uso.

Em **Ajustes avançados → Leitura da IA → Versão do glossário**, escolher:

- **Ativa no MainServer:** acompanha a versão padrão selecionada pelo servidor.
- **Novo · todos os autores:** fixa a nova família de releases do corpus ampliado.
- **Anterior · 08/10/2026:** usa a cópia preservada do glossário anterior.

A seleção vale para as próximas pesquisas e para a consulta de termo que prepara
a pesquisa. O modo **Completo** permite o conteúdo disponível na versão escolhida,
inclusive redações de IA da versão anterior. Na nova versão, editoriais herdadas
ainda não verificadas permanecem no histórico, fora da definição publicada.

As definições literais carregam autoria, obra, localização, evidências, versão e
identificador da release. Elas recebem números no banco de citações da pesquisa.
A seleção de trechos e os prompts consideram todos os autores do corpus; uma
síntese gerada pela IA permanece editorial. O texto literal verificado não é
apagado apenas porque uma avaliação semântica do modelo discordou dele; essa
divergência fica registrada.

O tesauro continua sendo um índice de termos e formas de busca. Sua presença
não certifica uma definição nem uma equivalência semântica. As referências das
pesquisas salvas permanecem nos resultados já gravados.

No MainServer, consultar `docs/glossary-v2.md` para reprodução, API e rollback, e
`docs/glossary-completion-plan.md` para o plano de continuidade automática.
