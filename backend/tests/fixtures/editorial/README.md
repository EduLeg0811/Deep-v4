# Casos gravados para regressão editorial

Os três JSONs contêm um recorte do [aceite da pesquisa por subpergunta](../../../../benchmarks/aceite_subperguntas_2026-11-20.md),
executado em 20/11/2026 com o Deep-v3 1.7.020. O replay usa respostas gravadas da leitura, geração e revisão,
vereditos da Decisions, notas salvas da seleção de fontes e as passagens com seus identificadores. As respostas
editoriais publicadas e as tabelas conferidas servem de referência. Um veredito de cobertura que estava ausente
no cache de Maxiproéxis é representado como indisponível.

| Caso | Comportamento protegido |
| --- | --- |
| Consciência, Soma, Energossoma, Conscin e Consciex | Preserva os cinco alvos e as três subperguntas, recupera a fonte direta do critério dimensional e separa as citações por pergunta. A variante com revisão vazia conserva o aviso de resposta parcial no Word. |
| Código Pessoal e Código Grupal de Cosmoética | Preserva os dois alvos e a política de citação das células. Confere a ordem dos conceitos e o conteúdo de cada linha exportada. |
| Maxiproéxis | Publica a resposta apoiada no corpus e declara a falta de evidência para o estudo fictício MX-261120. |

Execute `python -m pytest -q tests/test_editorial_replay.py` dentro de `backend`. O teste usa as rotinas
locais de planejamento, ordenação por pergunta, verificação de afirmações, montagem de tabelas e exportação.
As chamadas de geração e as notas de relevância são substituídas por respostas gravadas. A suíte não precisa
de MainServer, credenciais, cache de execução ou arquivos de `benchmarks/`. A leitura e o transporte do
corpus fora desses recortes ficam a cargo dos demais testes.

Uma decisão solicitada com uma entrada que não consta da gravação gera uma falha com a etapa e o começo da
pergunta. Ao alterar deliberadamente um contrato editorial, revise a evidência pertinente antes de atualizar
as gravações. Este replay verifica a publicação com saídas conhecidas. Uma nova geração exige avaliação própria.
