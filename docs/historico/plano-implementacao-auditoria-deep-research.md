# Plano de implementação da auditoria do Deep Research

Implemente as etapas abaixo em `D:\APPS\SIMPLE\Deep-v3`. O objetivo é preservar a acepção e a origem de cada afirmação desde a busca até a leitura na interface e no Word, verificar a qualidade editorial com casos comparáveis e reduzir o acoplamento entre recuperação, redação e apresentação. A referência é [Auditoria do Deep Research](auditoria-deep-research-2026-11-23.md).

## 0. Fixar a linha de base

- Registre o commit, as alterações locais relevantes e o resultado das suítes antes de editar. Preserve o trabalho existente. Verifique se **Saída → TEC** já está disponível no modo profundo e se o inventário continua sendo produzido no Caderno por lotes.
- Leia `docs/PIPELINE.md`, `CONTEXT.md` e os ADRs das bases e dos cards. Identifique os consumidores dos campos que serão alterados, incluindo histórico, exportação, BOT e verificação de citações.
- Use uma cópia ou fixture das pesquisas salvas. Guarde os resultados de cada etapa para comparar antes e depois. Comece pelos casos em `backend/tests/fixtures/editorial` e por *Consciência* `20261123-001729-cc3fd7`, especialmente “Percepção Cosmoética” e seu trecho T2. As 11 pesquisas profundas examinadas na auditoria servem como regressão histórica. A cobertura de termos é concentrada e o conjunto exige complementação para medir qualidade.

## 1. Unificar a resolução de acepção e escopo

**Pontos de entrada.** `backend/app/acepcao.py`, `run_context.py`, `run_concept.py`, `run_multi.py`, `inventario.py` e `schema.py`. Rastreie também os consumidores de acepção no BOT e a impressão dos metadados no Word.

1. Implemente um resolvedor puro, com precedência explícita. Use primeiro a acepção escolhida em `settings.concepts[]` para o termo correspondente. Use a acepção global quando o conceito consultado for o termo principal. Na ausência de escolha, preserve o valor ausente. A intenção da consulta pode continuar sendo usada como contexto separado. Reaproveite a normalização de termos existente e mantenha o rótulo original na apresentação.
2. Resolva o escopo efetivo com as regras atuais de seleção de obras e exclusão. Na pós-edição, dê precedência às obras registradas na pesquisa. Diferencie seleção vazia explícita de ausência de seleção em arquivos antigos. Faça os consumidores usarem os mesmos dados resolvidos, incluindo os prompts e o inventário. Em sessões independentes do BOT, use o escopo e a acepção próprios da sessão.
3. Persista o escopo e a acepção escolhida por conceito de forma aditiva. Na leitura antiga, derive dos ajustes salvos quando houver dados suficientes. Exiba o sentido usado no inventário e no Word. Mantenha distintas a acepção confirmada pelo usuário e as descrições inferidas do corpus.
4. Versione a identidade de retomada do inventário de forma explícita. Inspecione `advance` e a rota `/inventario/tecnicas`. Atualmente, uma divergência da impressão digital pode reinicializar o inventário do termo. Se o contrato novo mudar a acepção ou a base de um levantamento existente, preserve a versão anterior e exija uma ação explícita para iniciar uma nova. Se o resultado puder ser retomado com identidade equivalente, preserve os lotes, as citações e a seção existente no Caderno. Use o bloqueio e a revisão já disponíveis na rota.

**Aceite.** Exercite pesquisa de um conceito, consulta composta com dois sentidos escolhidos, pesquisa sem acepção, seleção explícita sem obras e abertura de histórico. Em uma composta, a triagem, a redação, o inventário e o Word devem conservar o sentido de cada parte. Simule uma falha e uma retomada de lote. Verifique que nenhum lote confirmado, ID de citação ou seção do Caderno desaparece ou é duplicado.

## 2. Registrar a revisão das fontes

1. Em `run_context.start_context`, aproveite o contrato de proveniência já gravado em `result.provenance`. Inspecione a resposta de saúde do MainServer e os manifestos léxicos e semânticos efetivamente usados. Persista os identificadores de revisão fornecidos pela origem, por índice quando disponíveis. Registre informações de versão distintas quando uma pesquisa combinar índices de revisões diferentes.
2. Preserve `catalogFingerprint` e `evidenceFingerprint` com suas finalidades atuais. A revisão do índice deve vir de um identificador autoritativo ou de configuração explícita. Em arquivos antigos sem informação recuperável, apresente “revisão desconhecida” no relatório e na exportação. Quando houver identidade de passagem, preserve obra, posição e hash do excerto.
3. Reaproveite `corpus_integrity.py`, `research_compare.py` e `CitationPane.tsx` para verificar a origem. Se a posição atual divergir, mantenha a citação histórica ligada ao excerto salvo. Compare passagens entre pesquisas pela identidade disponível, com IDs locais como `T3` restritos ao próprio resultado.

**Aceite.** Exercite revisão conhecida, revisão ausente, revisões distintas em obras diferentes e índice atualizado após a pesquisa. Nos quatro casos, o relatório e o Word devem descrever a revisão registrada e a citação deve recuperar o texto original quando necessário.

## 3. Aplicar as regras editoriais à Síntese e aos TEC

### Definologia

- Em `bloco.py`, explicite no contrato de geração a pergunta “o que é o conceito nesta acepção?”. Limite a síntese nuclear a afirmações que ajudem a definir o conceito. Preserve modalidade, atribuição e referências nas partes que permanecerem.
- Em `conferencia.py`, trate sustentação e enquadramento como decisões distintas. Reaproveite `sustentacao`, `fronteira` e `mover_fronteiras`. Mova um item para outro bloco quando cumprir os controles existentes de pertinência, escopo e citações. Quando o destino estiver indisponível ou a confirmação editorial faltar, preserve o item e sua evidência sob um subtítulo de aspectos complementares. Mantenha a redação original do histórico.
- Aplique a mesma interpretação dos campos em `BlocosView.tsx` e nos renderizadores do Word chamados por `report_docx.py`. Inclua a Síntese adiantada e a regeneração por card na revisão de entradas. Garanta que a definição provisória seja identificável se for publicada antes da conferência final.

**Aceite.** No caso congelado de *Consciência*, a frase “Percepção Cosmoética” sai da lista de definições e conserva o texto e T2 em Atributologia ou nos aspectos complementares, conforme a decisão de destino. A definição nuclear continua legível na tela e no Word. Um item com apoio indisponível conserva esse estado. Uma cobertura adicional deve incluir a ausência legítima de definição.

### Inventário TEC

- Em `inventario._extract`, escreva critérios operacionais e exemplos de fronteira para as oito funções existentes. Inclua pares mínimos de relação e causalidade, definição e caracterização, composição e classificação, processo e exemplificação. Uma classificação pode ser múltipla se cada função tiver excerto que a sustente.
- Acrescente verificação por ocorrência de **técnica, função e excerto**. Faça a conferência da função usar seu excerto específico e preservar a modalidade. Registre apoio, incerteza e indisponibilidade em estados distintos. Mantenha a conferência já aplicada à técnica, ao vínculo e ao procedimento. Uma função rejeitada pode ser mantida no registro de auditoria da tentativa para revisão.
- Versione a classificação nova e preserve leitura de `tec/1`. Alinhe `TecView.tsx`, `TechniqueInventoryView.tsx`, `types.ts` e `report_docx.py` para que o mesmo estado tenha o mesmo significado. Mantenha um card por categoria em **Saída → TEC** e inclua uma apresentação limitada por categoria se testes com levantamentos extensos mostrarem necessidade. Registre chamadas e consumo da conferência dentro das tentativas e do orçamento do inventário.

**Aceite.** Use uma pesquisa composta com duas técnicas, uma ocorrência multirrótulo, uma associação sem causalidade textual, uma classificação incerta e uma indisponibilidade de verificação. Compare nome, categoria, estado, excerto e citação na API, na aba e no Word. Confirme que abrir a aba TEC continua sendo uma operação de leitura e que o inventário existente abre normalmente.

## 4. Medir qualidade e custo antes de promover mudanças editoriais

1. Amplie os casos congelados com termo raro, polissemia, relação entre conceitos, distinção, técnicas nomeadas e ausência legítima de evidência. Registre para cada pergunta a acepção, as obras, as ideias esperadas, as passagens aceitáveis e as inferências proibidas. Separe calibração e aceite por conceito e passagem. Use os pareceres aprovados do BOT como regressões, com sua modalidade separada do Deep Research.
2. Estenda `scripts/evolucao.py` e as capturas já usadas pelo repositório para registrar a passagem por recuperação, fusão, canônica, base temática e redação quando cada estágio existir. Para cada ideia esperada, identifique onde ela se perdeu. Para o texto publicado, conte ideias cobertas, afirmações fora da acepção, erros de modalidade, itens no bloco errado, técnicas indevidas, categorias TEC incorretas e estados indisponíveis. Informe numeradores, denominadores, casos excluídos e divergências entre revisores.
3. Compare linha de base e variante na mesma pergunta, revisão e seleção de obras, com os mesmos tetos de candidatos e de trechos finais. Registre modelos, versões, cache, tempo, tokens, chamadas e custo. Separe medidas de cache frio e quente. Rode a comparação offline primeiro. Faça a rodada com serviços ativos quando houver capturas comparáveis e orçamento disponível.
4. Dê aos revisores versões sem identificação para julgar resposta direta, sustentação, acepção, enquadramento e classificação TEC. Inclua uma tarefa de uso no Word que peça localizar a resposta, distinguir definição de característica e recuperar a fonte. Fixe os limites quantitativos de aceite antes de abrir a avaliação reservada. Proponha como critérios mínimos zero citação órfã, zero troca de acepção nos casos críticos e nenhuma perda das ideias críticas anotadas.

**Aceite.** Entregue um relatório reproduzível por pergunta com as ideias novas e perdidas, as diferenças de custo e latência e o resultado das revisões. Se a revisão independente ainda estiver pendente, registre a implementação e o resultado offline como validados tecnicamente e mantenha a avaliação editorial pendente.

## 5. Consolidar a navegação e separar a orquestração

- No frontend, consolide as declarações hoje espalhadas por `Results.tsx`, `results/shared.tsx`, `TabBar.tsx` e `TabHeader.tsx`. Cada aba deve ter uma declaração tipada para rótulo, grupo, ordem, ícone, tom, introdução, modos e política de citações. Mantenha disponibilidade e contagens que dependem da execução próximas aos componentes responsáveis. Preserve o contrato com `backend/app/cards.py` e regenere `frontend/src/lib/registro.gerado.ts` com `python -m tools.exportar_registro` a partir de `backend` quando alterar o registro do backend. Teste a ordem, o estado das abas vazias, as configurações históricas e a presença da aba TEC somente no modo profundo.
- No backend, extraia do caminho de `MultiSteps.relation_job` helpers puros de preparação de consultas, seleção de evidências e montagem de respostas verificadas. Use as regressões que já importam `_question_queries`, `_relacao_verificada`, `derived_definologia` e `shared_canon` como mapa de dependências. Preserve a ordem dos resultados, os limites, o escopo, a identidade das citações e os eventos de progresso. Mantenha concorrência, cancelamento, estados e persistência no orquestrador. Faça cada extração com mudança de comportamento identificável separadamente.
- Divida as rotas de `main.py` por responsabilidade depois de estabilizar os contratos de aplicação. Comece por inventário e Caderno se a extração reduzir dependências. Preserve URL, códigos HTTP, formato das respostas, bloqueios de geração e tratamento de revisão concorrente. Reuse a infraestrutura de rotas existente.

**Aceite.** Faça replay de pesquisa simples, composta, cancelada, parcialmente concluída e reaberta do histórico. Compare resultados, citações, custos e eventos relevantes antes e depois da refatoração. Rode o contrato de cards, os testes de modos e uma navegação real de **Saída → TEC → Caderno → citação** em computador e celular.

## Verificação e entrega

Use uma sessão separada para rodar o backend offline no Windows. O `TestClient` precisa de acesso ao loopback. Registre separadamente os testes que dependem do MainServer.

```powershell
Set-Location backend
$env:MAINSERVER_URL = 'http://127.0.0.1:1'
python -m pytest -q -rs
python -m ruff check app tests
Set-Location ../frontend
npm.cmd run check
npm.cmd run build
```

Entregue as alterações em etapas revisáveis, com fixtures específicas para os defeitos corrigidos, comandos de reprodução e os resultados da avaliação. Gere um Word de pesquisa simples e outro de pesquisa composta com TEC. Verifique abertura, localização da definição e destino das citações. Documente como abrir e recuperar inventários da versão anterior e como desativar uma mudança editorial recém-promovida preservando resultados já gravados.
