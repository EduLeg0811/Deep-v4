# Problemas em aberto na conferência dos blocos (09/12/2026)

Briefing para outra LLM continuar o trabalho. O repositório é o DeepResearch (`D:\APPS\SIMPLE\Deep-v4`), em `main`
a partir do commit `4106f54`. Os problemas são os itens **68** e **70** do `docs/STATUS.md`, mais um resíduo do item
67. Os itens 18, 23 e 31 também estão abertos, mas dependem de anotação ou decisão do dono e não são para você.

## 1. Antes de começar

Leia, nesta ordem:

1. `AGENTS.md`: as regras do repositório. Ele vale sobre este briefing.
2. `CONTEXT.md`: o vocabulário. Os termos marcados «a evitar» não entram em texto visível.
3. `docs/PIPELINE.md` §7 e §8: os blocos e a conferência.
4. `docs/DECISOES.md`: as decisões vigentes.
5. `docs/STATUS.md`: os itens 31, 66 a 70, abertos e fechados.

Regras que mais pesam aqui:

- `config.DEFAULTS`, `bases.py`, `funnel.py`, `cards.py` e os `mainserver*.py` só mudam com revisão por uma segunda
  sessão, de outro modelo, que lê só o diff, o `CONTEXT.md` e o `docs/DECISOES.md`. Os limiares de
  `conferencia.py` e `evidence.py` são constantes de módulo, fora do `config.DEFAULTS`. Se você os levar para lá, cai
  nessa regra.
- O item 70 exige **decisão do dono** antes de mudar o comportamento. Traga números e uma proposta; não escolha
  sozinho.
- Sem `except Exception` novo e sem `# noqa: BLE001` novo. A falha do serviço é `mainserver.SERVICE_ERRORS`.
- Sem commit nem push sem pedido do dono. Formato do commit: `tipo(escopo): resumo`, em português, com o porquê no
  corpo e o item do STATUS que fecha.
- Um achado novo vira item no `STATUS.md`, com critério verificável, e não documento de auditoria.
- Pronto significa:
  - `python -m ruff check app tests tools ../scripts` e `python -m pytest -q` verdes, em `backend` (hoje: 892
    passaram, 2 pulados);
  - `docs/PIPELINE.md` e `docs/DECISOES.md` em dia, quando for o caso;
  - o item do STATUS fechado com o critério cumprido.

## 2. Como rodar uma pesquisa de verdade

- O MainServer (porta 8000) precisa estar no ar. Ele é o único cliente de corpus, de IA e da Decisions.
- Suba o backend de bancada pela configuração `backend-bench` do `.claude/launch.json` (porta 8023, com
  `MAINSERVER_URL=http://127.0.0.1:8000`). Não o suba pelo terminal.
- Para repetir uma pesquisa gravada com os mesmos ajustes, use `benchmarks/item69-distincoes/repetir.py`:
  - ele lê `settings` e `term` de um JSON de `benchmarks/auditoria-1.7.032/`;
  - posta duas vezes em `/api/research`;
  - grava `rodada1.json` e `rodada2.json`.
  - Troque o arquivo de origem e a pasta de destino conforme o caso. Rode com
    `python -X utf8 benchmarks/item69-distincoes/repetir.py D:/APPS/SIMPLE/Deep-v4`.
- Para a bateria: `DEEPRESEARCH_BENCH_API=http://127.0.0.1:8023/api python -X utf8 scripts/benchmark.py run <rótulo>`.
  Filtre com `--only "<termo>"`.
- Para perguntar à Decisions real sem rodar a pesquisa inteira (em `backend`, com
  `MAINSERVER_URL=http://127.0.0.1:8000`):

  ```python
  from app import evidence, config
  config.DECISION_AUDIT = True            # o resultado traz a distribuição em r["sample"]
  r = evidence.check_texts([("Afirmação [T1].", ["T1"])], {"T1": "texto do trecho"})[0]
  print(r["claims"], r["sample"])
  ```

- A pasta `benchmarks/` fica fora do git (`.gitignore`). As rodadas citadas abaixo estão nela.

## 3. Item 70: a faixa de dúvida em volta do limiar da Decisions (o problema de fundo)

### O que acontece

A conferência pergunta à Decisions (serviço do MainServer) se o trecho citado sustenta a afirmação. A resposta é uma
distribuição sobre `integral`, `parcial`, `contradicao` e `sem_evidencia`. Então
`evidence.classify_support` (`backend/app/evidence.py`) aplica um corte fixo:

- `SUPPORT_MIN = 0.70`: abaixo disso, o resultado é «incerto», e a frase sai.
- `SUPPORT_MARGIN = 0.10`: se o primeiro rótulo não abre essa margem sobre o segundo, também dá «incerto».

A nota oscila com a forma da frase, não só com o conteúdo, e uma nota logo abaixo do corte derruba texto correto.

### Evidências medidas (todas com o trecho no escopo e sustentando a afirmação)

**1. Proéxis** (rodada 1 de `benchmarks/item69-distincoes/`, `meta.cortadas` do bloco `distincoes`)

O trecho T236 diz: «A proéxis é a programação existencial, evolutiva e pessoal da conscin, estabelecida na dimensão
extrafísica, antes desta mesma conscin entrar no funil do restringimento da vida humana ou no renascimento na
intrafisicalidade.»

| Frase | Apoio integral |
| --- | --- |
| «Distingue-se como programação existencial pessoal estabelecida antes do renascimento intrafísico [T236].» | 0,69 → «incerto», cortada |
| «A proéxis distingue-se como …» | 0,92 |
| «Proéxis distingue-se como …» | 0,96 |
| «A proéxis é a programação existencial …» | 0,90 |

Uma segunda chamada deu as mesmas notas. Pode ter vindo do cache de decisões do MainServer, então isso não prova que a
Decisions seja determinística.

**2. Distinções gravadas no replay editorial** (`backend/tests/fixtures/editorial/`)

Pôr o conceito como sujeito muda o apoio integral nos dois sentidos:

| Distinção | Sem sujeito | Com «X:» | Com «X é …» |
| --- | --- | --- | --- |
| Consciência | 0,27 | 0,58 | 0,50 |
| Soma | 0,88 | 0,43 | 0,79 |
| Energossoma | 0,82 | 0,64 | 0,31 |
| Conscin | 0,62 | 0,86 | 0,81 |
| Consciex | 0,55 | 0,55 | 0,53 |

A distinção do Código Pessoal de Cosmoética, que começa com «Distingue-se…», fica «parcial» com ou sem sujeito: 0,79
e 0,91 de parcial.

**3. Efeito na tela**

- Na Relação «A e B», a distinção cortada é suprida pela definição nuclear do conceito (item 66,
  `relation_helpers._supre_distincoes`).
- A aba então mostra a definição, não o que distingue um conceito do outro.
- Nas duas rodadas de 09/12, 1 de 4 distinções foi cortada. No item 66, numa amostra anterior, foram 3 de 4.
- A taxa varia entre rodadas porque o modelo redige diferente a cada vez.

### O que já foi tentado e não serve

- **Pôr o conceito como sujeito em toda distinção antes de conferir.** Ajuda a Proéxis e a Conscin e derruba a Soma e
  o Energossoma. Foi descartado e não entrou no código.
- **Baixar o `SUPPORT_MIN` no escuro.** Pertence ao item 31, que pede amostras anotadas pelo dono e
  `benchmark.py calibrate` com validação separada.

### Caminhos a medir (proposta, não decisão)

- **Segunda opinião só na faixa de dúvida.** Por exemplo, apoio integral entre 0,55 e 0,70:
  - reperguntar com uma reformulação neutra da afirmação (com e sem sujeito) e ficar com a melhor, ou com a média;
  - ou reperguntar com o trecho inteiro em vez do recorte.
  - O custo cresce só com as frases da faixa.
- **Limiar por etapa.** A distinção da Relação (`stage="relacao.sustentacao"`) é paráfrase curta de uma definição.
  A etapa já está em `check_texts(..., stage=...)`.
- **Outra formulação da pergunta** para frases sem sujeito explícito, por exemplo dizendo de qual conceito a frase
  fala. Hoje a pergunta não diz.

### Critério de pronto (do STATUS)

- Uma decisão do dono sobre a faixa de dúvida, registrada no `docs/DECISOES.md`.
- Uma rodada da bateria medindo:
  - quantas afirmações caem na faixa;
  - o custo em perguntas a mais;
  - quantas mudam de veredito.
- Revisão por outra sessão se a mudança tocar `config.DEFAULTS`.

### Cuidados

- O replay editorial (`tests/test_editorial_replay.py`) usa decisões gravadas, chaveadas pelo texto exato da pergunta.
  Qualquer mudança no texto enviado à Decisions faz o teste falhar com «Decisão sem gravação».
- Não regrave as fixtures às cegas. O README de `tests/fixtures/editorial/` pede revisar a evidência antes. A
  regravação também muda as tabelas esperadas (`tabelas.py` reusa as distinções conferidas), então confira as
  `tabelas_esperadas`.
- O módulo `corpus_sense.py` tem outro `SUPPORT_MIN = 0.7`, com outro significado: o apoio do parágrafo ao sentido.
  Não misture os dois.

## 4. Item 68: a repetição não pega o item que junta outros dois

### O caso

Em `benchmarks/auditoria-1.7.032/paradireito-e-cosmoetica.json`, os blocos do conceito Cosmoética têm três itens que
citam o mesmo trecho, T150:

| Bloco | Título | Texto |
| --- | --- | --- |
| Definologia | Medida e norma | «a Cosmoética é unidade de medida da autoincorrupção e norma de discernimento para a consciência aplicar na própria conduta, dinamizando sua evolução [T150].» |
| Caracterologia | Medida da Autoincorrupção | «a Cosmoética funciona como unidade de medida da autoincorrupção [T150].» |
| Caracterologia | Norma de Discernimento | «a Cosmoética funciona como norma de discernimento para a consciência aplicar em sua conduta [T150].» |

O item da Definologia é a soma dos dois da Caracterologia. Os três foram publicados.

### Por que escapa

`conferencia.repeticao` (`backend/app/conferencia.py`) só leva um par à Decisions em dois casos:

- quando o cosseno dos vetores passa de `REPETIDO_COS = 0.86`;
- ou quando os dois itens são do mesmo bloco e citam o mesmo trecho (`_mesmo_bloco_e_trecho`, item 65).

Este par é entre blocos diferentes, e o cosseno de cada parte com o todo é 0,849.

Há um segundo motivo, que o item não registrava: mesmo que o par fosse perguntado, a pergunta é «As duas afirmações
dizem a mesma coisa sobre o conceito?». O todo não diz a mesma coisa que uma parte, então a resposta tende a ser não.
O caso pede uma pergunta de **inclusão**: «B já está dita em A?».

### Custo

- Levar à pergunta todo par entre blocos que cita o mesmo [T#] daria 181 pares nos 11 conceitos da auditoria, cerca
  de 16 perguntas a mais por conceito.
- Por isso não foi feito. Não implemente isso sem medir.

### Ideias a medir

- Restringir os pares entre blocos com o mesmo trecho a uma faixa de cosseno, por exemplo de 0,80 a 0,86, e medir
  quantos pares sobram.
- Para esses pares, uma pergunta de inclusão em vez de equivalência.
- Decidir o que sai:
  - o item que junta, deixando as partes no bloco mais específico;
  - ou as partes, deixando o todo.
  - Hoje a regra é que fica o primeiro na ordem do catálogo (`ORDEM`), e a Definologia vem antes.
  - Ver também `tirar_eco_da_sintese` (item 64), que já tira da Definologia o item que repete a síntese.

### Critério de pronto (do STATUS)

- Um teste com o caso do T150: o item que junta sai, ou as partes saem, sem levar à pergunta os pares distintos do
  mesmo trecho.
- O custo medido numa rodada da bateria.
- Testes parecidos já existem em `backend/tests/test_conferencia.py`, por exemplo
  `test_a_repeticao_pergunta_pelo_par_do_mesmo_bloco_que_cita_o_mesmo_trecho`, que usa vetores `np.eye` para
  controlar o cosseno.

## 5. Resíduo do item 67: a causa da falha dos vetores

- O item 67 está fechado. `conferencia._vecs` tenta de novo uma vez quando a chamada de vetores falha ou volta com
  vetores a menos, e o log diz qual dos dois aconteceu.
- A causa da falha original, em Paradireito, 09/12, não ficou registrada. Foi o único caso entre as 20 conferências
  gravadas em `benchmarks/`.
- Se reaparecer, o log `deepresearch.conferencia` agora diz o motivo. Investigue no MainServer e não aumente as
  tentativas sem causa.
- Não abra item por isso sem um caso novo.

## 6. Itens abertos que não são para você

| Item | Do que depende |
| --- | --- |
| 18 | O golden set precisa da anotação do dono. |
| 23 | O piloto de outro modelo de vetores precisa da decisão do dono sobre reindexar. |
| 31 | A calibração dos limiares precisa de amostras anotadas pelo dono. O item 70 é diferente: trata da faixa em volta do limiar, não do valor. |
