# Como trabalhar neste repositório (qualquer modelo de IA)

DeepResearch: pesquisa no corpus da Conscienciologia. Backend FastAPI em `backend/app`, tela Vite/React/TS em
`frontend/src`, o MainServer (porta 8000) como único cliente de corpus e IA.

## Leia antes de mexer

- [`CONTEXT.md`](CONTEXT.md): o vocabulário. Os termos «a evitar» não entram em texto visível.
- [`docs/PIPELINE.md`](docs/PIPELINE.md): o fluxo da pesquisa, do termo às abas.
- [`docs/STATUS.md`](docs/STATUS.md): as pendências. Uma sessão trabalha num item dele, não em «melhore o sistema».
- [`docs/DECISOES.md`](docs/DECISOES.md): as decisões de arquitetura vigentes, agrupadas pelo número da ADR de origem
  (0001 a 0008). O texto completo das ADRs fica em `docs/historico/adr/`, só como registro.

## Regras do código

- Toda leitura do corpus passa por `backend/app/corpus_gate.py` e diz a sua categoria da ADR 0001. Um módulo novo
  que lê o corpus é decisão do dono (`tests/test_arquitetura_bases.py`).
- Nome de modelo de IA só em `backend/app/config.py`. A tela lê `frontend/src/lib/modelos.gerado.ts`.
- O resultado da pesquisa é declarado em `backend/app/contrato.py`. A tela lê `frontend/src/lib/resultado.gerado.ts`.
  Depois de mudar o contrato, o registro dos cards ou os modelos, rode `python -m tools.exportar_registro` (em
  `backend`).
- Um campo novo lido do MainServer entra em `backend/tests/fixtures/mainserver_contrato.json`; com o MainServer no
  ar, regrave as respostas: `python -m tools.gravar_respostas` (em `backend`).
- Sem `except Exception` novo nem `# noqa: BLE001` novo (há uma catraca). A falha do serviço é
  `mainserver.SERVICE_ERRORS`.
- Comentário diz o que o código faz, não a história das versões: a história fica no git e no histórico das ADRs.

## Pronto

Um trabalho só está pronto com:

- `python -m ruff check app tests tools ../scripts` e `python -m pytest -q` verdes, em `backend`;
- `npm run check` verde, em `frontend`, se a tela foi tocada;
- `docs/PIPELINE.md` em dia, se mudou etapa, aba ou ajuste;
- `docs/DECISOES.md` em dia, se mudou ou entrou uma decisão de arquitetura;
- o item do `STATUS.md` fechado com o critério dele cumprido.

O hook `.githooks/pre-push` roda os mesmos portões da CI. Ative-o uma vez por cópia de trabalho:

```
git config core.hooksPath .githooks
```

## Commits

- Formato: `tipo(escopo): resumo`, em português.
  - Tipos: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`.
  - O escopo é do domínio: `porteira`, `bases`, `blocos`, `caderno`, `bot`, `tec`, `mainserver`, `ui`, `config`,
    `contrato`, `benchmark`.
- Corpo: o porquê. Se fecha um item do STATUS, diga qual.
- Um commit por intenção. Acima de cerca de 400 linhas alteradas, divida.
- O último parágrafo identifica o modelo que fez o trabalho: `Co-Authored-By: <Modelo> <e-mail>` ou
  `Modelo: <nome>`.
- Proibidos como mensagem: `ok`, `go`, `all`, `new` e codinomes de sessão.
- Sem commit nem push sem o pedido do dono.

## Revisão e auditorias

- Mudança em `mainserver.py`, `mainserver_cache.py`, `mainserver_telemetria.py`, `bases.py`, `funnel.py`, `cards.py`
  ou `config.DEFAULTS` passa por uma segunda sessão, de outro modelo, que lê só o diff, o `CONTEXT.md` e o
  `docs/DECISOES.md`. Uma sessão não revisa o que ela mesma fez.
- Não se escreve documento novo de auditoria. Um achado entra no `STATUS.md` como item, com critério verificável.
