# Prompt: implementar um Tesauro de variantes para busca em corpus

Implemente neste projeto um **tesauro de variantes** para melhorar a busca em um corpus de texto. A ideia vem do projeto ConsSearch (Conscientiologia, português), mas aqui deve ficar **genérico**: tudo o que depende do domínio entra por configuração.

## Restrições
- **Python, sem venv.** Rodar com o Python global. Usar **apenas a biblioteca padrão** (`re`, `json`, `unicodedata`, `collections`, `dataclasses`, `pathlib`, `argparse`, `bisect`, `math`). Não criar `requirements.txt` com dependências e não instalar nada com pip.
- Se algum dia for preciso uma dependência externa, **pare e me pergunte** antes.
- O corpus **só é lido**, nunca alterado.
- Em qualquer dúvida sobre o formato do corpus, o domínio ou decisões de projeto, **me pergunte** em vez de supor.

## O que o tesauro faz
Dado um **termo-cabeça** (ex.: `tenepes`), ele guarda todas as **formas** que a busca deve tratar como o mesmo conceito, cada uma com sua contagem de parágrafos no corpus e um **tipo**. Tudo é verificado contra o corpus: **forma que não aparece no texto é descartada**.

Tipos de forma, em ordem de exibição:
1. `expansion`: sigla ↔ nome completo (`ev` ↔ `estado vibracional`), nos dois sentidos.
2. `alias`: nomes alternativos vindos do glossário.
3. `variant`: flexões e derivados com a mesma raiz (`tenepes` → `tenepessista`, `tenepessismo`, `tenepessologia`).
4. `synonym`: itens das seções "Sinonímia" dos próprios livros.
5. `prefixed`: o termo com prefixo (`proexis` → `autoproexis`, `miniproexis`).
6. `compound`: cunhagens mais longas na mesma raiz (`tenepessografologia`). **Desligado por padrão.**

Ordenar as formas de cada termo por (ordem do tipo, `-docs`, forma).

## Interface de acesso ao corpus (a definir comigo)
O formato do corpus deste projeto ainda é desconhecido. **Antes de codar, inspecione o corpus e me pergunte o que não estiver claro.** Crie uma classe `CorpusStats` com esta interface, escondendo o formato por trás dela:

- `total_docs: int`: número de parágrafos.
- `vocab() -> dict[str, int]`: palavra normalizada → número de parágrafos que a contêm (em cache).
- `words_with_prefix(prefix) -> list[str]`: palavras do vocabulário que começam com o prefixo (usar lista ordenada + `bisect`).
- `doc_count(forma) -> int`: parágrafos que contêm a palavra ou a frase exata (em cache).
- `iter_texts()` → `(source_id, title, text)` para cada parágrafo.
- Para o mapa de relações: `rowids_matching(formas, limit)` e `normalized_texts(rowids)`.

Se o corpus for SQLite com FTS5, o vocabulário sai de uma tabela `fts5vocab(..., 'row')`; caso contrário, calcule o vocabulário em uma passada e guarde em cache.

## Normalização de texto (`text.py`)
- Remover caracteres invisíveis e normalizar espaços.
- Remover acentos (NFD, descartando a categoria `Mn`), pôr em minúsculas.
- `normalize_for_match`: igual, mas **pontuação vira espaço** (`Ano-Base` → `ano base`), para casar com o tokenizador do corpus.
- Lista `STOPWORDS` (palavras funcionais do idioma) configurável.
- `contains_form(texto_normalizado, forma)`: contenção por palavra inteira, com `(?<!\w)forma(?!\w)`.

## Construção (script offline `build_thesaurus`)
Entrada: o corpus e, opcionalmente, um glossário em NDJSON (`{"termo": "...", "aliases": [...]}` por linha). Saída: `data/thesaurus.json`. Imprimir o resumo (termos, pares de siglas, tamanho, tempo). Rodar com `python scripts/build_thesaurus.py [--glossary CAMINHO] [--corpus ... ] [--out ...]`.

### 1. Termos-cabeça
- Entradas do glossário (campo `termo`) e **títulos de entrada** de fontes configuráveis (no original: `ec`, `lo`, `dac`), sem numeração inicial (`^\d+\.\s*`).
- Normalizar com `normalize_for_match`. Descartar: menos de 3 caracteres, stopword, só dígitos, mais de 5 palavras.
- Guardar para cada cabeça: texto original (`display`) e o conjunto de `origins`.

### 2. Variantes por raiz
Só para cabeças de **uma palavra com 5 ou mais letras** (`MIN_STEM = 5`).
- **Raízes** a testar: o próprio termo; se termina em `is`/`es`, o termo sem essas 2 letras; se termina em vogal, o termo sem a última letra (sempre mantendo ao menos `MIN_STEM` letras).
- Para cada palavra do vocabulário que começa com a raiz, classificar o resto (`_suffix_kind`):
  - igual à raiz → `variant`;
  - resto começa com a última letra da raiz (consoante dobrada: `tenepes` + `sista` → `tenepessista`) e o resto sem essa letra é um sufixo conhecido → `variant`;
  - resto é um sufixo conhecido → `variant`;
  - resto com 4 ou mais letras → `compound`;
  - senão, ignorar.
- Sufixos conhecidos (regex `^(...)$`), configuráveis: `s es is a as o os ista istas ismo ismos istico istica isticos isticas ologia ologias ologo ologa ologos ologas ologico ologica ologicos ologicas ico ica icos icas idade idades ario aria arios arias al ais avel aveis ivo iva ivos ivas ia ias ncia ncias mente ar izar izacao izacoes`.
- Um `compound` que **é ele mesmo um termo-cabeça** não entra como forma (é outro conceito).
- Para cabeças de **várias palavras**, gerar só o plural da frase (`_phrase_plural`: pluraliza cada palavra que não seja stopword — `ao`→`oes`; `al/el/ol`→`is`; `m`→`ns`; `r/z`→`+es`; termina em `s` fica; senão `+s`) e manter se aparecer no corpus.

### 3. Prefixados
Em **uma única varredura** do vocabulário. Para cada palavra e cada prefixo de `auto hetero para mega mini maxi neo anti macro micro multi pre pos super ultra hiper extra intra inter contra proto cosmo holo pseudo semi trans omni poli mono re`:
- exigir que o resto tenha 5 ou mais letras;
- procurar cortes do resto (do maior ao menor, mínimo `MIN_STEM`) que sejam uma raiz de cabeça (índice `stem → cabeças`);
- aceitar se `_suffix_kind` do resto for `variant` e a palavra **não** for ela mesma um termo-cabeça;
- registrar como `prefixed` na cabeça, sem duplicar.

### 4. Aliases do glossário
Para cada entrada, anexar cada alias (normalizado) como `alias`, **só se aparecer no corpus**. Descartar aliases que começam com `da `, `do `, `de `, `das `, `dos ` (são rótulos de capítulo, não nomes alternativos).

### 5. Sinônimos das seções "Sinonímia"
Só para fontes configuráveis (no original: `proj proj1986 tnp proexis dupla dac 700exp 200teat temas`; em outras fontes os grupos numerados são sinônimos de palavras soltas do título, e portanto errados).
- Detectar o bloco com `\*\*(?:Sinon[íi]mia|Sinonimologia)\b` e remover o cabeçalho.
- **Termo-alvo**: o título do parágrafo sem numeração, cortado em ` ou `. Se houver uma frase de abertura (`^([^:]{0,250}?(?:express|sin[oô]nim|equivalent|termos|eis )[^:]{0,250}?):`) cujo final seja `d[aeo]s? / a / à / ao + <termo>` com até 4 palavras, esse termo vira o alvo e o corpo passa a começar depois dos dois-pontos.
- Remover parênteses (atribuições) e quebrar a lista por `;`, `|`, numeração (`\b\d{1,3}[.)]\s+`) e letras (`\b[A-Z]\.\s+`).
- Normalizar cada item; descartar os com menos de 3 caracteres, mais de 5 palavras, repetidos, ou que comecem com `eis `, `na ordem `, `expressoes `, ou contenham `ordem funcional`.
- Ignorar alvos com mais de 5 palavras e usar no máximo 40 itens por bloco. Anexar como `synonym`, só se aparecerem no corpus.

### 6. Siglas
- **Sementes fixas** configuráveis (no original: `ev`→`estado vibracional`, `tenepes`→`tarefa energetica pessoal`, etc.).
- **Mineração do texto**: normalizar, manter só `[a-z() ]`, e achar `nome completo (sigla)` (`((?:[a-z]+ ){0,6}[a-z]+) ?\(([a-z]{2,12})\)`) e `sigla (nome completo)` (`\b([a-z]{2,12}) ?\(((?:[a-z]+ ){1,6}[a-z]+)\)`).
- Para o primeiro padrão, testar os sufixos da frase (da direita para a esquerda), sem começar em stopword e com ao menos 2 palavras, e ficar com o primeiro que passar em `_acronym_fits`.
- `_acronym_fits(sigla, palavras)`: ignorando stopwords, no máximo 6 palavras de conteúdo; a sigla deve ser formada por **letras iniciais de cada palavra, na ordem**, consumindo de 1 a N letras por palavra (busca recursiva), começando pela inicial da primeira palavra.
- `_plausible_acronym`: rejeitar sigla que seja stopword e rejeitar quando `len(sigla) > 0.6 * len(expansão sem stopwords juntas)` (corta divisões etimológicas como `pro exis`).
- Limiar de ocorrências: **2**, ou **5** quando a sigla tem até 2 letras.
- Sementes entram sempre (contagem mínima igual ao limiar). Registrar as duas direções (`sigla → expansão` e `expansão → sigla`) como `expansion`, com o campo `evidence` = contagem.

## Formato do JSON
```json
{
  "meta": {"corpus_db": "...", "corpus_paragraphs": 0, "head_terms": 0, "acronyms": 0, "glossary": "...", "built_at": "..."},
  "terms": {
    "tenepes": {
      "term": "Tenepes", "docs": 123, "origins": ["glossary", "dac"],
      "forms": [{"form": "tenepessista", "docs": 40, "kind": "variant"}]
    }
  }
}
```
Gravar com `ensure_ascii=False` e `separators=(",", ":")`, em UTF-8.

## Leitura (`class Thesaurus`)
- `Thesaurus.load(path)`: se o arquivo não existir, devolver um tesauro vazio.
- `terms`, `meta`, `get(norm)`, `__contains__`, `max_words` (maior número de palavras de uma chave).
- `head_of`: mapa de cada forma `variant` (que não seja cabeça) para sua cabeça, para que `amparadores` conte como `amparador`.
- `is_field_term(norm)`: verdadeiro se alguma origem do termo for diferente de uma origem "fraca" configurável (no original, `lo`, que inclui palavras do dia a dia).

## Expansão da consulta (`expand.py`)
- **Camadas e padrão ligado/desligado**: `exact` (1.0, ligado), `expansion` (0.9, ligado), `alias` (0.8, ligado), `variant` (0.9, ligado), `prefixed` (0.7, ligado), `synonym` (0.6, ligado), `related` (0.4, **desligado**), `compound` (0.5, **desligado**). Forma com `docs == 0` fica sempre desligada. Máximo de 25 formas por camada. Para formas que não sejam `exact`, ignorar as que contêm dígitos (erros de OCR como `tenepes11`).
- **Achar conceitos** (`find_concepts`): se a consulta inteira é um termo, é ele. Senão, casamento guloso do **mais longo para o mais curto** sobre as palavras (até `max_words`). Palavras soltas que não sejam stopword e tenham mais de 2 letras vão para `free_words`. Se não achou nenhum conceito e há exatamente uma palavra solta, ela vira o conceito. Frases entre aspas viram conceito próprio. Usar no máximo 4 conceitos.
- **Classificar** (`classify`): `phrase` (só texto entre aspas), `question` (termina em `?`, começa com palavra interrogativa ou tem mais de 6 palavras), `relation` (2 ou mais conceitos), `term`.

## Mapa de relações (`relations.py`)
Para um conceito (todas as formas ligadas): pegar até 4000 parágrafos que contenham alguma forma, e para cada um contar **uma vez por parágrafo** os termos-cabeça que também aparecem (n-gramas de 1 a 4 palavras, resolvendo flexões por `head_of`). Excluir as formas do próprio conceito, cabeças com 3 letras ou menos, termos com palavras todas contidas no conceito, termos fora de `is_field_term` e uma lista configurável de títulos de seção e palavras genéricas. Filtrar `co >= 3`, `docs >= 10` e `lift >= 2.0`, onde `lift = (co / n_conceito) / (docs / total_docs)`. Ordenar por `score = co * ln(lift)` e devolver `term`, `display`, `together`, `docs`, `lift`, `score`, mais `paragraphs` e `capped`.

## Configuração
Tudo o que for do domínio deve ficar em um arquivo de configuração (ou constantes no topo de um módulo): stopwords, sufixos, prefixos, siglas semente, fontes de títulos-cabeça, fontes com seção de sinonímia, origens "fracas" e lista de termos a excluir do mapa de relações.

## Testes (`pytest`, só funções puras)
Cobrir: `normalize_for_match` (`"Cosmoética, Proéxis!"` → `"cosmoetica proexis"`), `contains_form` por palavra inteira, `_acronym_fits` (`ev` com `estado vibracional` sim; ordem trocada não), `_plausible_acronym` (`proexis` com `pro exis` não), `mine_acronyms` nos dois formatos, `parse_synonym_block` com frase de abertura, `classify`.

## Entregáveis
1. Módulos `text.py`, `corpus_stats.py`, `thesaurus.py`, `expand.py`, `relations.py` e a configuração.
2. `scripts/build_thesaurus.py` e um exemplo de execução.
3. Testes.
4. Um `README` curto explicando como rodar **sem venv**.

Antes de começar, me diga o que você encontrou no corpus e quais dúvidas tem.
