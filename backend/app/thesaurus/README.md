# Tesauro de variantes

Para cada termo-cabeça (glossário + títulos de `ec`, `lo`, `dac`) guarda as formas verificadas no corpus,
com contagem de parágrafos e tipo: `expansion`, `alias`, `variant`, `synonym`, `prefixed`, `compound`.
Forma que não aparece no corpus é descartada. A aba **Thesaurus** (depois de "Busca semântica") mostra as
formas do termo pesquisado, agrupadas por tipo.

## Gerar (sem venv, Python global, só biblioteca padrão + `requests`, que o backend já usa)

Com o MainServer no ar (precisa das rotas `/api/lexical/vocab`, `/counts` e `/paragraphs`, adicionadas nele):

    python scripts/build_thesaurus.py [--glossary CAMINHO] [--corpus http://127.0.0.1:8000] [--out data/thesaurus.json]

Leva cerca de 20 s. O corpus é só lido. Refazer quando o corpus ou o glossário mudar.

## Módulos

- `config.py`: tudo do domínio (fontes, sufixos, prefixos, siglas-semente, stopwords, origens fracas).
- `text.py`: normalização (`normalize_for_match`, `contains_form`).
- `corpus_stats.py`: `CorpusStats`, a única parte que conhece o formato do corpus (hoje, via HTTP no MainServer).
- `expand.py`: conceitos da consulta -> formas por camada com peso (`GET /api/thesaurus/expand?q=`).
- `relations.py`: termos que coocorrem com o conceito acima do esperado (lift); `&related=true` no endpoint acima.
- `builder.py`: construção; `thesaurus.py`: leitura (`Thesaurus`); `service.py`: consulta usada por `GET /api/thesaurus?term=`.

Testes: `cd backend; python -m pytest -q tests/test_thesaurus.py`.
