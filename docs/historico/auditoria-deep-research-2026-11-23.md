# Auditoria do Deep Research · 23 de novembro de 2026

O sistema já permite voltar de uma afirmação ao parágrafo que lhe deu origem. A prioridade editorial agora é verificar se a afirmação responde à pergunta, preserva a acepção e ocupa a seção correta. A prioridade de engenharia é tornar essas decisões reutilizáveis na pesquisa simples, na pesquisa composta, no BOT e na exportação.

## Base da avaliação

Examinei o fluxo descrito em `docs/PIPELINE.md`, o código de orquestração, inventário, interface e exportação, e os arquivos `reports/20*/result.json` do checkout. Eram 13 pesquisas concluídas, 11 profundas e duas em modo Corpus. As profundas cobrem quatro termos: sete execuções de *cadeira*, duas de *Consciência*, uma de *Autopesquisa* e uma de *cosmoética*. São execuções repetidas e concentradas. A amostra serve para localizar defeitos e preparar regressões. Uma estimativa de qualidade para o corpus inteiro exigiria amostragem independente.

Nos 435 registros de `result.blocos[conceito][bloco].itens` das pesquisas profundas, verifiquei o campo de sustentação, a existência de citações e a resolução dos IDs no catálogo salvo de cada pesquisa. O total conta registros, inclusive os de execuções repetidas. A leitura editorial abaixo é qualitativa. A contagem de marcações é automatizada.

| Observação | Resultado | Interpretação |
| --- | ---: | --- |
| Itens com citações que resolvem no resultado | 435 de 435 | O leitor consegue localizar a evidência salva. |
| Estado de sustentação | 257 conferidos, 4 parciais, 22 indisponíveis, 152 sem estado | São estados gravados pelo pipeline. A eficácia do verificador requer revisão independente. |
| Itens com indicação de fronteira entre blocos | 32 | Formam uma fila de revisão editorial. Cada caso precisa ser lido antes de propor sua realocação. |
| Pesquisas profundas com revisão do corpus identificada em `result.corpusRevision` ou `result.provenance.corpusRevision` | 0 de 11 | A identificação do texto salvo continua possível. Reproduzir a busca sobre o mesmo índice requer registrar sua revisão. |
| Pesquisas profundas com inventário TEC salvo | 0 de 11 | A aba pôde ser validada com dados controlados. A precisão por categoria em produção continua em aberto. |

## Achados e decisões

**1. Uma frase fiel pode cumprir a função editorial errada.** No resultado de Consciência `20261123-001729-cc3fd7`, a Definologia inclui “Percepção Cosmoética”. O trecho T2 efetivamente descreve a aplicação do senso cosmoético. O item está conferido, tem tipo `descricao` e aponta `atributologia` como fronteira. O leitor encontra uma característica entre as definições. Eu reservaria a definição principal à resposta direta a “o que é?” e apresentaria características em seu bloco ou sob um subtítulo explícito. Critério de aceite: dois revisores devem conseguir identificar, a partir do texto e da fonte, a acepção, a afirmação nuclear e a função de cada item da síntese.

**2. O sentido pode se perder entre etapas.** Em `run_multi.py`, a triagem lê a acepção de cada conceito em `settings.concepts`. Em `inventario.advance`, apenas o termo igual ao termo global recebe `settings.acepcao`. Um componente de pesquisa composta pode, portanto, chegar à extração com “acepção não informada” apesar de ter acepção explícita na pesquisa. Eu centralizaria a resolução de termo, acepção e obras, com teste de uma consulta composta que atribui sentidos distintos aos componentes. Essa mudança afeta também a impressão digital usada na retomada dos lotes e deve preservar os inventários históricos.

**3. A classificação TEC precisa de aferição própria.** Em `inventario._extract`, a conferência semântica cobre nome, vínculo e procedimento. Para a função TEC, o código exige categoria permitida e excerto literal presente no parágrafo. Um trecho autêntico ainda pode receber “causalidade” quando descreve mera associação. Eu revisaria amostras por categoria, incluindo classificações incertas e parágrafos sem técnica, registrando confusões entre relação e causalidade, caracterização e definição. A aba preserva o excerto específico da classificação e a incerteza informada pelo extrator.

**4. A separação das três bases é uma boa decisão.** Recuperação ampla, seleção canônica e seleção temática têm objetivos distintos. Isso permite investigar onde uma ideia relevante desapareceu. O próximo investimento seria rotular ideias esperadas por pergunta e medir em qual estágio cada uma se perde. Uma busca que recupera mais parágrafos pode continuar omitindo a única passagem que responde à pergunta. Usaria casos de termo raro, termo ambíguo, relação entre conceitos e ausência legítima de resposta, além dos termos já frequentes na amostra.

**5. As fronteiras mais caras atravessam módulos.** A classe `MultiSteps` coordena concorrência, recuperação por conceito e formação da base relacional. `main.py` reúne rotas de pesquisa, corpus, inventário, documentos e modelos de Word. No frontend, acrescentar uma aba envolve o tipo de aba, o grupo da barra, a introdução, o componente central de resultados e o teste de cobertura. Eu começaria por um registro tipado das abas com grupo, modos aceitos, apresentação e política de citações. No backend, extrairia a resolução da acepção antes de mover rotas. O teste de uma mesma entrada nos diferentes consumidores protegeria uma regra relevante para o leitor.

**6. A publicação do conteúdo tem dois destinos.** O Caderno Word e o painel precisam conservar a mesma redação, evidência e incerteza. O teste de inventário já exercita retomada após falha e destino dos links do Word. Eu o ampliaria com uma pesquisa de dois conceitos e verificaria se relatório, painel e exportação associam cada classificação ao mesmo excerto e à mesma obra. Para o BOT, usaria os pareceres editoriais aprovados como regressões e mediria a recuperação separadamente da pesquisa profunda, pois os orçamentos de leitura são diferentes.

## Ordem de execução proposta

**Leitura da entrega final.** O Word salvo de *Consciência* contém 3.095 elementos de parágrafo no corpo do documento, incluindo tabelas e parágrafos vazios. Nele reaparece “Percepção Cosmoética”, com a marca 2. A decisão editorial tomada no bloco chega ao documento que o pesquisador leva consigo. Eu usaria esse Caderno como caso de aceitação: abrir o arquivo, localizar a resposta à pergunta focal, distinguir definição de característica e recuperar a fonte. Cronometrar essas três tarefas com pesquisadores daria uma medida de utilidade que o volume de texto deixa em aberto.

| Prioridade | Entrega | Evidência para aceitar |
| --- | --- | --- |
| Primeira | Contrato de acepção por conceito e corpus versionado | A mesma consulta preserva termo, acepção, escopo e revisão da busca até o Word. Revisões desconhecidas ficam explícitas ao reabrir o histórico. |
| Segunda | Conjunto editorial reservado com revisão independente | Por pergunta, publicar cobertura de ideias, respostas fora de acepção, perda de modalidade, enquadramento editorial e inclusão indevida de técnicas. Fixar os limites de aceite antes de comparar versões. |
| Terceira | Comparação de versões com o mesmo orçamento | Registrar tempo, custo, cache, trechos lidos e ideias sustentadas em cada modalidade. Inspecionar as ideias perdidas mesmo quando a média melhora. |
| Quarta | Modularização incremental da navegação e orquestração | Cada extração preserva a leitura de resultados antigos e passa pelo fluxo simples, composto, parcialmente concluído e exportado. |

## Entrega da interface

Em **Deep Research → Saída → TEC**, cada categoria encontrada ganha um card. Ocorrências de diferentes conceitos conservam o termo, a técnica e a fonte. A tela apresenta o progresso por inventário e oferece acesso ao Caderno para iniciar ou continuar o levantamento. A classificação usa os dados salvos pelo piloto `tec/1`. Abrir a aba não inicia uma chamada ao modelo.
