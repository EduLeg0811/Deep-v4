# Operação, Recuperação de Inventários e Rollback Editorial

Este guia documenta a abertura/recuperação de inventários de versões anteriores e como desativar mudanças editoriais preservando resultados já gravados em `reports/`.

## 1. Abertura e recuperação de inventários anteriores

- **Leitura de `tec/1` e `tec/2`:** A aba **Saída → TEC** (`TecView.tsx`), o painel do Caderno (`TechniqueInventoryView.tsx`) e o renderizador do Word (`report_docx.py`) leem tanto inventários antigos (`tec/1`, sem o campo `estado`) quanto os novos (`tec/2`, com `estado ∈ {"conferida", "incerta", "indisponivel"}`). Abrir a aba **TEC** é sempre operação somente leitura.
- **Conflito de identidade na retomada (`HTTP 409`):** A identidade do inventário (`IDENTITY_VERSION = 2`) inclui versão do extrator, `TEC_VERSION`, revisão do corpus, acepção resolvida e escopo efetivo. Ao tentar retomar um inventário já iniciado com identidade diferente:
  - O backend retorna **HTTP 409** (`code: "inventory_identity_conflict"`) sem apagar lotes confirmados, citações `[T#]` nem a seção do Caderno.
  - Na interface, aparece o botão **"Iniciar nova versão (preservando a anterior)"**, que envia `restart: true` para `POST /api/research/{job_id}/inventario/tecnicas`.
  - A versão anterior é arquivada em `result.inventariosHistorico[termo]` e a seção `inventario:tecnicas@{termo}` no Caderno não é duplicada.
- **Recuperação manual (se necessário):** Para restaurar um inventário arquivado, basta copiar o item desejado de `result.inventariosHistorico[termo][-1]` de volta para `result.inventarios[termo]` no `result.json` da pesquisa e regenerar o `.docx` pela aba Caderno.

## 2. Como desativar uma mudança editorial preservando resultados já gravados

Resultados já concluídos em `reports/<id>/result.json` são imutáveis quanto à redação salva e continuam abrindo normalmente na interface e no Word. Para reverter ou pausar uma regra editorial em novas execuções:

1. **Conferência / enquadramento de blocos (`conferencia.py`):**
   - Por pesquisa: desligue **Ajustes → Redação → Conferência dos blocos** (`blocosConferencia: false`). Os blocos continuam sendo gerados sem a etapa de conferência/fronteira.
   - Em código: para desativar apenas a separação de `Aspectos complementares` na Definologia sem tocar em dados salvos, basta retornar `0` em `conferencia.enquadrar_definologia` (`backend/app/conferencia.py`). Itens antigos sem o campo `enquadramento` continuam sendo exibidos normalmente.
2. **Classificação TEC (`inventario.py`):**
   - Por pesquisa: desmarque **"Incluir funções TEC"** ao iniciar o inventário no Caderno (`tec: false`). O inventário de técnicas continua funcionando com sustentação e equivalências, sem chamadas extras de classificação TEC.
   - Em código: para voltar ao comportamento de revisão anterior ou ajustar limiares sem perder inventários já gravados, os inventários existentes permanecem legíveis em `result.inventarios` e `result.inventariosHistorico`.
3. **Revisão do corpus (`run_context.py`):**
   - Pesquisas antigas sem `corpusRevision` exibem explicitamente **"revisão desconhecida"** no Relatório e no Word, sem bloquear leitura ou exportação.
   - É possível fixar uma revisão autoritativa explícita via variável de ambiente `DEEPRESEARCH_CORPUS_REVISION` quando o MainServer não fornecer `sourceRevision`/`corpusRevision`.

## 3. Comandos de reprodução e verificação offline

```powershell
# Avaliação comparativa offline (Etapa 4)
python scripts/evolucao.py comparacao backend/tests/fixtures/editorial/avaliacao_auditoria.json

# Backend offline (Windows)
Set-Location backend
$env:MAINSERVER_URL = 'http://127.0.0.1:1'
python -m pytest -q -rs
python -m ruff check app tests

# Frontend
Set-Location ../frontend
npm.cmd run check
npm.cmd run build
```
