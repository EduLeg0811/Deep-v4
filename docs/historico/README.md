# Histórico

Documentos antigos guardados só como registro: auditorias, planos, pilotos, fichas e rascunhos de outubro e novembro
de 2026. **Podem descrever o que já mudou** (nomes de arquivos, padrões, cards, a estrutura antes dos blocos).

O que vale hoje:

- `docs/PIPELINE.md` — o fluxo da pesquisa, do termo às abas;
- `CONTEXT.md` — o vocabulário;
- `docs/DECISOES.md` — as decisões de arquitetura vigentes;
- `docs/catalogo_blocos.md` e `docs/BASES_TEMATICAS.md` — os blocos e as bases temáticas;
- `docs/STATUS.md` — as pendências vigentes.

A auditoria estratégica de 06/12/2026 (`auditoria-estrategica-2026-12-06.md`, aqui desde o seu fechamento em 07/12) substituiu como plano vigente a
auditoria de 23/11 e os seus planos de implementação e operação, o Plano Mestre de 24/11 e o plano de evolução do
Deep-v3.

As auditorias e os planos antigos que nenhum documento vigente cita foram apagados em 07/12/2026 e continuam no git
(`git log --diff-filter=D -- docs/historico`). Ficam aqui só os que o código, as ADRs ou os documentos vigentes ainda
citam: `auditoria_bases_2026-11-08.md`, `design_2026-11-08.md`, `piloto_compreensao_2026-11-10.md`,
`PLANO_MESTRE_AJUSTE_INTEGRAL_2026-11-24.md` e `PLANO_BASE_SEMANTICA.md`.

`blocos_ideativos_2026-10.md` é o antigo `docs/BLOCOS_IDEATIVOS.md` (as bases temáticas, quando se chamavam blocos
ideativos).

`adr/` guarda o texto completo das ADRs 0001 a 0008 (contexto, rodadas, medições), consolidadas em 07/12/2026 em
`docs/DECISOES.md`, que é o que vale. `PLANO_MODO_BOT_ONTOLOGICO.md` é o plano de origem do Modo BOT, decidido na ADR
0006.
