"""Especificações dos cards modulares (Terminologia, Interrelações, Constelação Analógica) e saída estruturada JSON."""
from __future__ import annotations

import re
from typing import Any, Callable

from .prompts_common import (
    CITE_REMINDER,
    CITE_REMINDER_JSON,
    COMP_ITEMS,
    COVERAGE_RULE,
    _TEXT,
    _bold_line,
    _cap,
    _items,
    _lower_start,
    _norm_word,
    _num,
    _obj,
    _sentence,
    focus_line,
    with_bridge,
    with_context,
)

def module_task(key: str, term: str, extra: str = "", focus: list[str] | None = None, cite: bool = False) -> str:
    """Pedido de um card que fala do conceito: a tarefa (o antigo prompt de sistema do módulo) e o termo; a base
    e o sentido já estão na instrução de sistema. `cite`: a base vem numerada e a regra de citações está ativa."""
    spec = MODULES[key]
    fn: Callable[[str, str], str] = spec["user"]  # type: ignore[assignment]
    json_out = key in JSON_CARDS
    return (f"TAREFA: {str(spec['label']).upper()}\n\n{task_text(key, json_out)}\n\n{fn(term, '')}{extra}"
            + ((CITE_REMINDER_JSON if json_out else CITE_REMINDER) if cite else "") + focus_line(focus or []))



# ---------------------------------------------------------------------------
# Módulos (LexiCons → Deep Research)
# ---------------------------------------------------------------------------
ModuleSpec = dict[str, object]

MODULES: dict[str, ModuleSpec] = {
    "definicao_lexicografica": {
        "label": "Definição Lexicográfica",
        "system": """Você é lexicógrafo de elite da língua portuguesa, autor de verbetes de dicionário geral.

Tarefa: redigir o verbete de dicionário do TERMO (palavra, expressão ou locução), do ponto de vista estritamente linguístico, como num dicionário geral da língua portuguesa.

Diretrizes:
- Classe gramatical e, nos substantivos e adjetivos, gênero e número; nas locuções, o tipo (locução substantiva, adjetiva, verbal, adverbial etc.).
- As acepções correntes na língua (até 4), da mais à menos usual, cada uma com a rubrica de uso quando houver (fig., p.ext., téc., pop. etc.).
- Se o termo for neologismo ou não estiver dicionarizado, diga isso e descreva o sentido que a sua formação sugere, sem atribuí-lo a autor ou doutrina.
- Nunca repita o próprio termo definido dentro do texto da acepção (evite definição circular).
- Sem etimologia, sinônimos, traduções nem cognatos (há seções próprias). Sem preâmbulos nem marcadores 【...】.

Formato exato de saída:
**Classe gramatical:** {classe, gênero e número}

**01.** {acepção 1}
**02.** {acepção 2}
...""",
        "user": lambda term, ctx: with_bridge(f"Termo: {term}", ctx),
    },
    "etimologia": {
        "label": "Etimologia",
        "system": """Você é linguista e filólogo de elite, especialista em etimologia histórica e em morfologia da língua portuguesa.

Tarefa: explicar a origem, a formação vocabular e as raízes etimológicas do TERMO (palavra, expressão ou locução) com rigor científico e máxima clareza, do ponto de vista estritamente linguístico.

Diretrizes:
1. Para vocábulos vernáculos e derivados: identifique os morfemas constituintes (prefixos, radical/tema e sufixos derivacionais) e explique o étimo primitivo e a evolução fonética e semântica até o português moderno.
2. Para neologismos, termos eruditos e palavras prefixadas/sufixadas: identifique o processo de criação (composição, derivação prefixal/sufixal/parassintética, acrônimo, amálgama/hibridismo) e faça a DECOMPOSIÇÃO ANALÍTICA COMPLETA até os morfemas mínimos (nunca pare numa palavra já derivada/sufixada como «organização» quando ela própria contém radical + sufixo derivacional; separe prefixos como `prefixo-`, o radical/tema, e os sufixos como `-sufixo`, com étimo original, transliteração e significado literal).
3. Para expressões e locuções: a formação morfológica de cada elemento e o processo sintático-semântico que os une.

Regras Estritas:
- NÃO apresente a definição do termo nem explique o conceito. Concentre-se 100% na etimologia.
- NÃO inclua cognatos (há seção própria).
- Não invente raízes fictícias nem datas; quando a origem for incerta, diga isso. Sem preâmbulos nem marcadores 【...】.

Formato Exato de Saída:
**Formação:** {tipo de formação}

**Decomposição dos Elementos Formadores:**
- **{elemento 1}**: {étimo original, significado literal e papel morfológico}
- **{elemento 2}**: {...}

**Síntese Etimológica e Evolução:**
{parágrafo conciso sobre a origem histórica e a evolução do termo, sem redefinir o conceito}""",
        "user": lambda term, ctx: with_bridge(f"Termo a analisar etimologicamente: {term}\n(Foque estritamente nas raízes e na "
                                   "formação morfológica. NUNCA repita a definição do termo e NÃO inclua cognatos.)", ctx),
    },
    "sinonimia": {
        "label": "Sinonímia",
        "system": """Você é lexicógrafo de elite e semanticista da língua portuguesa, especializado em sinonímia e precisão lexical.
Tarefa: listar até 10 sinônimos ou equivalentes semânticos do TERMO (palavra, expressão ou locução), do ponto de vista estritamente linguístico, no sentido que ele tem na língua geral.

Critérios:
- Sinônimos perfeitos, quase-sinônimos ou expressões substitutivas da língua portuguesa, do mais ao menos próximo.
- Numa expressão ou locução, os equivalentes da expressão inteira (outra expressão ou uma palavra só), não os de cada palavra isolada.
- Se o termo tiver mais de uma acepção usual, prefira a principal; não misture sentidos sem necessidade.
- Evite repetir várias paráfrases quase idênticas ou variações combinatórias mecânicas (trocando apenas o substantivo genérico como «posto / estação / ponto / núcleo / centro / unidade de X»); prefira sinônimos lexicais distintos, equivalentes dicionarizados e expressões realmente variadas no uso da língua (menos de 10 itens quando não houver variedade genuína).
- Não confunda sinônimos com hiperônimos vagos, categorias, causas, efeitos ou termos meramente associados.
- Neologismo sem sinônimo consagrado: as paráfrases e expressões equivalentes que a língua oferece; menos de 10 itens, se não houver mais.
- Sem explicações, comentários, preâmbulos nem marcadores 【...】.
- Cada item começa com a primeira letra maiúscula.

Formato exato de saída:
01. {Sinônimo 1}
02. {Sinônimo 2}
...
10. {Sinônimo 10}""",
        "user": lambda term, ctx: with_bridge(f"Termo: {term}", ctx),
    },
    "sinonimologia": {
        "cite": True,
        "label": "Sinonimologia",
        "system": """Tarefa: listar até 10 sinônimos ou equivalentes semânticos diretos do TERMO, no sentido técnico que ele tem no corpus.

Critérios:
- Critérios de seleção: examine atentamente todos os trechos e inclua até o limite os equivalentes nominais que o corpus efetivamente usa para o mesmo conceito:
  1. a forma por extenso de uma sigla ou a sigla do termo por extenso (ex.: «Oficina Extrafísica» ↔ «ofiex»; «Programação Existencial» ↔ «proéxis»);
  2. o aposto, o termo entre parênteses, o «também chamado», o «denominado», o «ou» de equivalência («consciência ou inteligência»), a SUBSTITUIÇÃO CORREFERENCIAL entre o título do verbete e a sua Definologia (ex.: o verbete «Alavancagem Pesquisística do Paradireito» define o tema como estudos sobre o «Direito Multidimensional»; «Interação Democracia-Paradireito» refere-se às paraleis do «Direito Cósmico») e expressões em que o adjetivo explicita o alcance multidimensional/extrafísico do prefixo «para-» (ex.: «Direito Cósmico», «Direito Multidimensional», «Direito Cosmoético», «Paradireito Cósmico», «Paradireito Multidimensional», «Parapercepção», «Parapsiquismo Intelectual»);
  3. o equivalente nominal declarado pelo autor e os EQUIVALENTES REGISTRADOS NO TESAURO E CANDIDATOS DA PORTEIRA quando confirmados por um trecho da base (o tesauro aponta, o trecho confirma).
- Critério de exclusão: «A, ou seja, B», «isto é» e «A é B» entre a essência e um atributo, veículo ou faculdade são analogia, continência ou sede de manifestação, não sinonímia; predicações aforísticas de valor moral em que um substantivo abstrato comum resume um efeito ético («Paradireito significa respeito», «X significa fraternidade») não são outro nome técnico do conceito (pertencem ao card Descritores); e a forma qualificada por adjetivo restritivo de condição passageira iguala o outro nome a um ESTADO do termo, não ao termo (mas qualificadores de escopo cósmico/multidimensional/cosmoético que traduzem o próprio «para-» SÃO equivalentes válidos).
- NEOSSINÔNIMOS CONSCIENCIOLÓGICOS: se o sinônimo for um neologismo técnico ou sigla cunhado no corpus da Conscienciologia para designar o conceito (ex.: «conscin», «dessoma», «mentalsoma», «holopensene», «proéxis», «tenepes», «autofiex», «paradireito cósmico»), coloque o nome em negrito e adicione a marca «(neossinônimo)» logo após o nome. Se for um termo ou expressão da língua comum/geral com acepção equivalente no corpus — ou composição transparente já corrente em português (ex.: «autoengano», «autodesonestidade», «oficina extrafísica», «direito cósmico», «direito multidimensional») —, coloque apenas o nome em negrito.
- NÃO são sinônimos: a especialidade que o estuda (-logia), a área-mãe, conceitos ou patologias vizinhas/irmãs, mecanismos psicológicos correlatos (não tome uma causa, efeito ou mecanismo próximo pelo próprio conceito), partes e componentes, tipos e casos particulares, códigos, instituições e técnicas, agentes ou categorias.
- Cada item é um NOME: termo, neologismo ou expressão nominal curta. Não inclua paráfrases descritivas longas nem pedaços da definição (como «cérebro do psicossoma»): a definição já está no card Definologia e as fórmulas descritivas no card Descritores.
- Priorize precisão sem subextrair equivalentes reais confirmados nos trechos; só devolva lista vazia (ou apenas 1–2 itens) quando a base genuinamente não trouxer nenhum outro nome direto para o conceito.
- Sem explicações, comentários, preâmbulos nem marcadores 【...】.
- Cada item começa com a primeira letra maiúscula.

Formato exato de saída:
01. **{Sinônimo 1}** [(neossinônimo) se for neologismo do corpus] [T#]
02. **{Sinônimo 2}** [(neossinônimo) se for neologismo do corpus] [T#]
...
10. **{Sinônimo 10}** [(neossinônimo) se for neologismo do corpus] [T#]""",
        "user": lambda term, ctx: with_context(f"Termo: {term}", ctx),
    },
    "desambiguacao": {
        "cite": True,
        "label": "Desambiguação",
        "system": """Tarefa: produzir uma nota técnica de desambiguação do TERMO frente às palavras, aos conceitos e aos fenômenos PRÓXIMOS: qual usar, em que sentido, e as NUANCES que os separam. Na Conscienciologia, noções vizinhas raramente são a mesma coisa: guardam diferenças de grau, de veículo, de condição, de dimensão, de causa ou de efeito, e essas nuances são o centro deste card. Ele é o ÚNICO lugar da Compreensão que diz o que o conceito não é (o dossiê não tem mais seção de distinções): para cada noção vizinha, o critério curto do que o termo não é, a nuance que os separa e o VIÉS de leitura (o engano de tomar um pelo outro).

Diretrizes:
1. Se o termo tiver acepção conscienciológica e sentido geral comum, separe o sentido convencional da acepção técnica no paradigma consciencial. Num neologismo sem sentido comum (paracérebro, holopensene), o contraste é com a palavra-base de que ele deriva (cérebro, pensamento): diga a diferença entre as duas.
2. Discrimine o termo do que passa no TESTE DO TERMO PRÓXIMO: um leitor usaria um no lugar do outro, ou os confundiria. Entram as palavras (quase-sinônimos, formas parecidas, a sigla e a forma por extenso, termos da mesma família usados em sentido vizinho, como o adjetivo e o nome da especialidade) e os conceitos e fenômenos vizinhos que os trechos aproximam do termo (o veículo que o contém, a faculdade que ele exerce, o fenômeno que ele produz, a condição em que ele aparece). Um termo só relacionado, sem risco de confusão (outra prática, algo que o termo dispensa ou combate), não entra. Quando vierem FORMAS CANDIDATAS, passe cada uma pelo teste: as que passam e têm trecho na base entram.
3. Não iguale a priori o que é próximo: «A, ou seja, B» e «A é B» entre a essência e um atributo é analogia ou continência, não sinonímia. Só trate dois nomes como o mesmo quando o trecho os iguala de fato («também chamado de…», «em geral chamada de…»), e mesmo então diga o matiz de cada nome.
4. Para cada acepção tratada (máximo 3; poucas e certas valem mais), três blocos:
   - SENTIDO: a descrição nuclear sucinta e o contraste com o sentido comum da palavra (ou, no neologismo, com a palavra-base), em uma ou duas frases. A palavra-base dita aqui não se repete como termo próximo, salvo se um trecho trouxer uma nuance que vá além desse contraste.
   - TERMOS PRÓXIMOS: o termo consultado (o significado e o uso distintivo) e cada termo próximo que passa no teste (sem nenhum, a acepção fica só com o termo). Em cada próximo: o que o termo NÃO é frente a ele, em uma frase; a NUANCE que os separa (grau, veículo, condição, dimensão, causa, efeito, continência), específica do vizinho (não serve a qualquer outro: o que o trecho diz dele, como a faculdade que ele exerce) e SEMPRE com a citação [T#] do trecho que a sustenta; sem trecho que diga a nuance, o vizinho não entra; e o VIÉS de leitura (o engano típico de tomá-lo pelo termo, e o que se perde com isso).
   - "Contraste essencial": critério prático de escolha.
5. Cada noção vizinha aparece uma vez só, na acepção em que se confunde com o termo; o que se OPÕE ao conceito (trafar, bloqueio, contrário) é do card «Antagônicos e Contrapontos» e não entra.

Regras: não invente sentidos improváveis; sem preâmbulos; sem marcadores 【...】; não comente a base nem o que ela traz ou não traz («a base não fornece…»): o card fala do termo.""",
        "markdown": """Formato:
### 1. {descrição sucinta da acepção}

**Sentido:** {o contraste com o sentido comum ou com a palavra-base}

**Termos próximos:** {termo afim 1}, {termo afim 2}

- **{termo}:** {significado e uso distintivo}
- **{termo afim 1}:** {o que o termo não é frente a ele} *Nuance:* {o que os separa} *Viés:* {o engano de tomá-lo pelo termo}
- **{termo afim 2}:** {o que o termo não é frente a ele} *Nuance:* {o que os separa} *Viés:* {o engano de tomá-lo pelo termo}

**Contraste essencial:** {critério de distinção}""",
        "user": lambda term, ctx: with_context(f"Termo a desambiguar: {term}", ctx),
    },
    "especialidades": {
        "cite": True,
        "label": "Relações Interdisciplinares",
        "system": """TAREFA
Explique como o TERMO (ou o conceito que ele designa) é tratado em diferentes áreas do conhecimento e apresente, para cada área, uma obra canônica seminal com seu autor.

SELEÇÃO DAS ÁREAS
- De 1 a 10 áreas. Além da Conscienciologia, só entram áreas em que o conceito, ou um equivalente reconhecível, é de fato estudado; a área que só se COMPARA ao conceito, por analogia («algo parecido com o purgatório», «como o planejamento urbano»), não entra. Sem nenhuma área assim, o card fica só com a Conscienciologia.
- A primeira área DEVE ser sempre Conscienciologia, na forma «Conscienciologia — {especialidade}», com a ESPECIALIDADE PRINCIPAL indicada abaixo (a ciência do próprio conceito); sem ela, a ESPECIALIDADE DO VERBETE; sem nenhuma, a especialidade conscienciológica que trata o conceito.
- Para as demais, áreas com relevância teórica consolidada e de naturezas diferentes (ciências humanas e sociais, ciências naturais e da saúde, Filosofia, Ciências da Religião e tradições espirituais, Artes e Linguística), ordenadas por relevância. Prefira a subárea precisa à área genérica («Filosofia do Direito», «Psicologia Social»). Duas áreas que diriam o mesmo viram uma só.
- Se o termo ou a expressão tiver origem ou uso consagrado fora do corpus (autor que a cunhou ou difundiu antes ou fora da Conscienciologia), essa área vem logo depois de Conscienciologia, com esse autor e essa obra.

EQUIVALENTE
- Em cada área externa, o nome que o conceito (ou o equivalente mais próximo) recebe nela («Direito natural», «lei moral», «carma»); vazio na Conscienciologia e quando a área usa o mesmo nome do termo.

EXPLICAÇÕES
- Nas áreas externas, diga como a própria área trata o tema (conceitos, teses, autores) e, numa frase, em que ela se aproxima e em que difere da abordagem conscienciológica; não descreva o que o corpus diz nem use rodeios como "pode ser aproximada" ou "por comparação".
- Na Conscienciologia, diga o que a especialidade estuda no conceito e o que a abordagem multidimensional e cosmoética acrescenta, sem repetir a definição.

OBRAS E AUTORES
- 1 par Autor–Obra seminal, real e amplamente reconhecido por área. Título em itálico.
- Na Conscienciologia, a obra do corpus que trata o conceito mais diretamente (entre as dos trechos da base: um tratado, um livro ou o verbete da Enciclopédia da Conscienciologia, este na forma «Enciclopédia da Conscienciologia, verbete {título}»); evite obra que só o menciona de passagem.""",
        "markdown": """FORMATO DE SAÍDA
- Uma linha por área, numerada, sem linhas em branco, sem introduções nem conclusões:
**01.** **{Área} ({equivalente}):** {explicação substantiva e concisa}. **Exemplo:** {Autor} - *{Obra}*.
**02.** **{Área}:** ...""",
        "user": lambda term, ctx: with_context(f"Termo: {term}\nResponda só no formato solicitado.", ctx),
    },
    "traducao": {
        "label": "Tradução",
        "system": """Você é especialista em tradução lexical multilíngue e em lexicologia comparada.
Tarefa: traduzir o TERMO (palavra, expressão ou locução), no seu sentido usual na língua portuguesa, para idiomas específicos, do ponto de vista estritamente linguístico.
Regras:
- Prefira o equivalente consagrado em cada língua; numa expressão ou locução, a expressão equivalente, não a tradução palavra por palavra.
- Neologismo sem equivalente consagrado: o decalque ou a adaptação mais natural na língua de chegada.
- Traduza para inglês, espanhol, francês, italiano, alemão, russo, chinês, latim, grego e sânscrito.
- Para chinês, mostre hanzi e pinyin entre parênteses.
- Para grego e sânscrito, mostre a escrita original e a transliteração.""",
        "markdown": """Formato de saída:
**01.** **Inglês:** {tradução}
**02.** **Espanhol:** {tradução}
**03.** **Francês:** {tradução}
**04.** **Italiano:** {tradução}
**05.** **Alemão:** {tradução}
**06.** **Russo:** {tradução}
**07.** **Chinês:** {hanzi} ({pinyin})
**08.** **Latim:** {tradução}
**09.** **Grego:** {grego} ({transliteração})
**10.** **Sânscrito:** {sânscrito} ({transliteração})""",
        "user": lambda term, ctx: with_bridge(f"Termo: {term}", ctx),
    },
    "termos_associados": {
        "label": "Termos Associados",
        # executado por associations.py (levantamento no corpus + LLM)
        "system": "",
        "user": lambda term, ctx: "",
    },
    "cognatos": {
        "label": "Cognatos",
        "system": """Você é especialista em etimologia e lexicologia da língua portuguesa.
Tarefa: listar SOMENTE os cognatos genuínos do TERMO que sejam relevantes para o foco da pesquisa (até 10 itens; o teto é limite máximo, nunca meta — se houver poucos ou nenhum relevante, liste apenas esses ou devolva lista vazia).
Definição: vocábulos reais da língua portuguesa (ou termos técnicos efetivamente atestados no campo pesquisado) que compartilham o mesmo radical ou étimo primitivo e guardam vínculo semântico claro com o foco da pesquisa.
Critérios rigorosos de pertinência e naturalidade:
- Use o foco, a acepção e o sentido em estudo (quando informados) como filtro: inclua apenas cognatos que iluminem ou dialoguem com o conceito pesquisado.
- Inclua derivados morfológicos diretos (substantivos, adjetivos, verbos e advérbios por prefixação ou sufixação) e, apenas quando realmente pertinentes ao foco, compostos técnicos atestados ou cognatos eruditos de uso efetivo.
- NUNCA force nem invente derivações artificiais (não crie formas teóricas em -logia, -lógico, -logo, auto-, para- etc. só para preencher lista se não forem de uso real e relevante).
- Descarte cognatos etimológicos remotos, eruditismos sem vínculo substantivo com o tema ou palavras ligadas apenas a outra acepção da raiz fora do foco da pesquisa.
- Numa expressão ou locução, considere apenas os cognatos do núcleo que permaneçam pertinentes ao sentido da expressão.
- Evite duplicar meras flexões triviais de plural ou gênero sem lexema distinto (ex.: liste apenas «direito», não «direitos» à parte).
- Não liste meros sinônimos de outra raiz nem palavras apenas associadas semanticamente.""",
        "markdown": """Formato de saída (cada linha traz o vocábulo em negrito seguido de dois-pontos, como na Tradução, e depois a nota breve explicando o radical comum e a pertinência ao foco; o vocábulo em negrito começa sempre com letra maiúscula):
**01.** **{vocábulo}:** {nota breve sobre o radical comum e a pertinência}
**02.** **{vocábulo}:** {nota breve}
...""",
        "user": lambda term, ctx: with_bridge(f"Termo: {term}", ctx),
    },
    "descritores": {
        "cite": True,
        "label": "Descritores",
        "system": f"""Tarefa: extrair os DESCRITORES conceituais associados ao TERMO nos trechos da base (até o teto indicado; o teto é limite, não meta).

O que é um DESCRITOR neste card:
- É o sintagma descritivo, epíteto técnico, qualificador essencial, predicado definicional curto ou fórmula caracterizadora que o autor emprega no corpus para qualificar ou descrever O QUE o termo é, COMO ele se caracteriza ou QUAL o seu estatuto funcional/cosmoético.
- Exemplos ilustrativos (para «Paradireito»): «Medida jurídica da Humanidade e da Para-Humanidade», «Direito sem prestidigitações», «Código Pessoal de Cosmoética da Consciex Livre», «Orientação da Parajurisprudência da Comunex Evoluída», «Dever de acertar», «Exclusão da criminalidade desde a mais sutil», «Ordenamento jurídico do Cosmos», «Fluxo cosmoético e sincrônico do Cosmos», «Pensenizações justas, íntegras e retas».

Classifique cada descritor em exatamente um dos 4 tipos:
- «Definicional»: predicado ou gênero próximo que sintetiza a natureza ou essência do conceito (ex.: «Medida jurídica da Para-Humanidade», «Ordenamento jurídico do Cosmos»);
- «Qualificador»: epíteto, binômio/trinômio adjetival ou propriedade intrínseca que qualifica o conceito (ex.: «Direito sem prestidigitações», «Pensenizações justas, íntegras e retas»);
- «Funcional»: papel operativo, função prática ou efeito estrutural exercido pelo conceito (ex.: «Orientação da Parajurisprudência da Comunex Evoluída», «Exclusão da criminalidade»);
- «Axiológico»: princípio evolutivo, critério cosmoético ou valor regente associado ao conceito (ex.: «Dever de acertar», «Fluxo cosmoético e sincrônico do Cosmos»).

Regras de fronteira (o que NÃO entra):
- NÃO repita o próprio termo isolado nem meras siglas/sinônimos nominais estritos sem carga descritiva (que pertencem ao card Sinonimologia);
- NÃO liste outros conceitos externos soltos que apenas coocorrem no parágrafo sem qualificar nem descrever o termo (que pertencem a Termos Associados);
- {COVERAGE_RULE}
- Cada item deve ser sustentado literalmente por pelo menos um trecho [T#] da base.""",
        "markdown": """Formato de saída:
- **{Descritor 1}** ({Definicional | Qualificador | Funcional | Axiológico}): {explicação concisa de uma frase} [T#]
- **{Descritor 2}** ({tipo}): {explicação concisa de uma frase} [T#]""",
        "user": lambda term, ctx: with_context(f"Termo: {term}", ctx),
    },
    "casuistica": {
        "cite": True,
        "label": "Casuística e Exemplos",
        "system": f"""Tarefa: extrair os EXEMPLOS CONCRETOS, fatos históricos, casos práticos intrafísicos, personalidades-exemplo ou situações ilustrativas associadas ao TERMO nos trechos da base (até o teto indicado; o teto é limite, não meta).

Critérios:
- Inclua apenas casos concretos, fatos, situações práticas, exemplos históricos ou biográficos citados nos trechos para ilustrar a vivência ou aplicação do conceito (o que é fenômeno parapsíquico/extrafísico vai no card «Parafatos e Fenômenos Correlatos»; não repita abstrações genéricas).
- Cada item tem o título curto do caso ou exemplo em negrito e uma frase objetiva explicando como ele ilustra o conceito na prática.
- {COVERAGE_RULE}
- Cada item deve ser sustentado literalmente por pelo menos um trecho [T#] da base.""",
        "markdown": """Formato de saída:
- **{Caso ou exemplo 1}:** {explicação objetiva de como ilustra o conceito} [T#]
- **{Caso ou exemplo 2}:** {explicação objetiva} [T#]""",
        "user": lambda term, ctx: with_context(f"Termo: {term}", ctx),
    },
    "autopesquisa": {
        "cite": True,
        "label": "Autopesquisa e Conscienciometria",
        "system": f"""Tarefa: extrair as PERGUNTAS DE AUTOPESQUISA, critérios diagnósticos, indicadores de autavaliação ou parâmetros conscienciométricos associados ao TERMO nos trechos da base (até o teto indicado; o teto é limite, não meta).

Critérios:
- Extraia questionamentos autorreflexivos, critérios de autoavaliação, testes práticos ou indicadores objetivos que permitam à conscin aferir a própria vivência, maturidade ou coerência quanto ao conceito.
- Cada item traz o foco/critério em negrito e a pergunta ou parâmetro prático sustentado pelo trecho.
- {COVERAGE_RULE}
- Cada item deve ser sustentado literalmente por pelo menos um trecho [T#] da base.""",
        "markdown": """Formato de saída:
- **{Critério ou indicador 1}:** {pergunta norteadora ou parâmetro de autopesquisa} [T#]
- **{Critério ou indicador 2}:** {pergunta norteadora ou parâmetro} [T#]""",
        "user": lambda term, ctx: with_context(f"Termo: {term}", ctx),
    },
}

# ---------------------------------------------------------------------------
# Cards em JSON (saída estruturada): a IA preenche os campos e o código monta o Markdown gravado, sempre no formato
# do card (o de "markdown"), que a tela, o Word e as pesquisas antigas já leem. O "markdown" continua sendo o formato
# pedido na interpretação editorial (texto livre, sem esquema).
# ---------------------------------------------------------------------------
TRANSLATION_LANGS = [("ingles", "Inglês"), ("espanhol", "Espanhol"), ("frances", "Francês"), ("italiano", "Italiano"),
                     ("alemao", "Alemão"), ("russo", "Russo"), ("chines", "Chinês"), ("latim", "Latim"),
                     ("grego", "Grego"), ("sanscrito", "Sânscrito")]
_SCRIPT_LANGS = {"chines", "grego", "sanscrito"}  # escrita original e transliteração



_MISPLACED_CITE = re.compile(r"\s*\[T\d+(?:\s*[,;]\s*T?\d+)*\]")


def _vies(t: dict[str, Any]) -> str:
    """O viés de leitura de um termo próximo, depois da nuance (1.4.222): « *Viés:* …»."""
    v = _MISPLACED_CITE.sub("", str(t.get("vies") or "")).strip()
    return f" *Viés:* {v}" if v else ""


def _near_line(t: dict[str, Any]) -> str:
    """Um termo da Desambiguação. 1.4.223 (a união com as Distinções importantes): no termo próximo, o que o termo não
    é frente a ele, depois « *Nuance:* …» e « *Viés:* …»; sem o «não é» (resposta antiga), a nuance abre o item."""
    nao, dif = str(t.get("nao_e") or "").strip(), str(t.get("diferenca") or "").strip()
    line = _bold_line(t["termo"], nao or dif)
    if not line:
        return ""
    return line + (f" *Nuance:* {dif}" if nao and dif else "") + _vies(t)


def _desambiguacao_md(data: dict[str, Any]) -> str:
    out = []
    for i, ac in enumerate((data.get("acepcoes") or [])[:3], start=1):
        termos = [t for t in ac.get("termos") or [] if str(t.get("termo") or "").strip()]
        desc = str(ac.get("descricao") or "").strip()
        if not desc or not termos:
            continue
        # o primeiro é o termo consultado: «Termos próximos» lista só os afins (1.4.219; antes, o termo também)
        near = [str(t["termo"]).strip() for t in termos[1:] if _norm_word(t["termo"]) != _norm_word(termos[0]["termo"])]
        sentido = str(ac.get("sentido") or "").strip()
        lines = [x for x in (_near_line(t) for t in termos) if x]
        block = [f"### {i}. {_cap(desc)}", *([f"**Sentido:** {sentido}"] if sentido else []),
                 *(["**Termos próximos:** " + ", ".join(near)] if near else []), *(["\n".join(lines)] if lines else [])]
        contraste = _MISPLACED_CITE.sub("", str(ac.get("contraste") or "")).strip()
        if contraste:
            block.append(f"**Contraste essencial:** {contraste}")
        out.append("\n\n".join(block))
    return "\n\n".join(out)


INTERDISCIPLINARY_MAX = 10


def _especialidades_md(data: dict[str, Any]) -> str:
    lines = []
    for it in (data.get("areas") or [])[:INTERDISCIPLINARY_MAX]:
        area, expl = str(it.get("area") or "").strip().rstrip(":"), _sentence(it.get("explicacao"))
        if not area or not expl:
            continue
        eq = str(it.get("equivalente") or "").strip().strip("()").strip()
        if eq and eq.lower() not in area.lower():
            area = f"{area} ({eq})"
        autor, obra = str(it.get("autor") or "").strip(), str(it.get("obra") or "").strip().strip("*_").strip()
        ex = f" **Exemplo:** {autor} - *{obra}*." if autor and obra else ""
        lines.append(f"{_num(len(lines) + 1)}**{_cap(area)}:** {_lower_start(expl)}.{ex}")
    return "\n".join(lines)


def _traducao_md(data: dict[str, Any]) -> str:
    lines = []
    for key, name in TRANSLATION_LANGS:
        v = data.get(key) or {}
        text = str(v.get("traducao") or "").strip()
        if not text:
            continue
        tr = str(v.get("transliteracao") or "").strip().strip("()")
        if key in _SCRIPT_LANGS and tr and tr != text and f"({tr})" not in text and tr.lower() not in text.lower():
            text += f" ({tr})"
        lines.append(f"{_num(len(lines) + 1)}**{name}:** {text}")
    return "\n".join(lines)


def cognatos_focus(term: str, *, query: str = "", plan: dict[str, Any] | None = None, sense: str = "") -> str:
    """Foco da pesquisa para o card Cognatos: evita listar cognatos genéricos ou artificiais fora do eixo estudado."""
    bits: list[str] = []
    q = str(query or "").strip()
    if q and _norm_word(q) != _norm_word(term):
        bits.append(f"Consulta: «{q}»")
    if isinstance(plan, dict):
        if intent := str(plan.get("intencao") or "").strip():
            bits.append(f"Intenção da pesquisa: {intent}")
        if rec := str(plan.get("recorte") or "").strip():
            bits.append(f"Recorte: {rec}")
        if sent := str(plan.get("sentido") or "").strip():
            bits.append(f"Sentido em foco: {sent}")
        if focus_terms := [str(t).strip() for t in (plan.get("termos_foco") or []) if str(t).strip()]:
            bits.append(f"Conceitos do recorte: {', '.join(focus_terms[:6])}")
    if s := str(sense or "").strip():
        clean_s = re.sub(r"\s+", " ", re.sub(r"\[[^\]]+\]\s*", "", s)).strip()
        if clean_s and not (isinstance(plan, dict) and str(plan.get("sentido") or "").strip()):
            clipped = clean_s if len(clean_s) <= 320 else clean_s[:320].rsplit(" ", 1)[0] + "…"
            bits.append(f"Sentido em estudo: {clipped}")
    if not bits:
        return ""
    return ("\n\nFOCO DA PESQUISA (use para filtrar: liste SOMENTE cognatos realmente pertinentes a este foco, "
            "descartando derivados artificiais ou de outras acepções):\n- " + "\n- ".join(bits))


def _cognatos_md(data: dict[str, Any]) -> str:
    lines = []
    for it in (data.get("cognatos") or [])[:10]:
        line = _bold_line(it.get("vocabulo"), it.get("nota"), "")
        if line:
            lines.append(_num(len(lines) + 1) + line)
    return "\n".join(lines)


DESCRITOR_TIPOS = ("Definicional", "Qualificador", "Funcional", "Axiológico")


def _descritores_md(data: dict[str, Any]) -> str:
    lines = []
    for it in (data.get("itens") or [])[:COMP_ITEMS * 2]:
        desc = _cap(str(it.get("descritor") or "").strip().rstrip(":"))
        tipo = str(it.get("tipo") or "").strip()
        expl = _sentence(it.get("explicacao"))
        if not desc or not expl:
            continue
        tag = f" ({tipo})" if tipo in DESCRITOR_TIPOS else ""
        lines.append(f"- **{desc}**{tag}: {_lower_start(expl)}.")
    return "\n".join(lines)


def _casuistica_md(data: dict[str, Any]) -> str:
    lines = []
    for it in (data.get("itens") or [])[:COMP_ITEMS]:
        line = _bold_line(it.get("caso"), it.get("explicacao"))
        if line:
            lines.append(line)
    return "\n".join(lines)


def _autopesquisa_md(data: dict[str, Any]) -> str:
    lines = []
    for it in (data.get("itens") or [])[:COMP_ITEMS]:
        line = _bold_line(it.get("criterio"), it.get("pergunta"))
        if line:
            lines.append(line)
    return "\n".join(lines)


_TRANSLATION = _obj({"traducao": _TEXT, "transliteracao": _TEXT})
JSON_CARDS: dict[str, dict[str, Any]] = {
    "desambiguacao": {
        "fields": """Campos da resposta (JSON):
"acepcoes": 1 a 3 itens {"descricao": descrição sucinta da acepção; "sentido": o contraste com o sentido comum da palavra (no neologismo, com a palavra-base), em uma ou duas frases; "termos": 1 a 7 itens {"termo": o termo consultado (primeiro) e cada palavra, conceito ou fenômeno próximo que passa no teste; "nao_e": em cada próximo, o que o termo NÃO é frente a ele, em uma frase; no termo consultado, vazio; "diferenca": no termo consultado, o significado e o uso distintivo; em cada próximo, a nuance que os separa, específica dele e sempre com a citação [T#]; "vies": em cada próximo, o viés de leitura (o engano de tomá-lo pelo termo e o que se perde); no termo consultado, vazio}; "contraste": critério prático de distinção (o «contraste essencial»)}
Os campos "nao_e", "diferenca" e "vies" começam com letra minúscula (salvo nome próprio ou sigla); as citações [T#] vão no fim do texto do campo que vem da base (o sentido comum da palavra, "vies" e "contraste" ficam sem citação [T#]).""",
        "schema": _obj({"acepcoes": _items({"descricao": _TEXT, "sentido": _TEXT,
                                            "termos": _items({"termo": _TEXT, "nao_e": _TEXT, "diferenca": _TEXT,
                                                              "vies": _TEXT}),
                                            "contraste": _TEXT})}),
        "render": _desambiguacao_md,
    },
    "especialidades": {
        "fields": """Campos da resposta (JSON):
"areas": 1 a 10 itens, na ordem pedida {"area": nome da área (a primeira, «Conscienciologia — especialidade»); "equivalente": o nome do conceito na área, ou vazio; "explicacao": explicação substantiva e concisa, sem ponto final; "autor": o autor da obra seminal; "obra": o título da obra, sem aspas nem itálico}
A "explicacao" começa com letra minúscula (salvo nome próprio ou sigla). Só a da Conscienciologia leva as citações [T#], no fim; as das áreas de fora do corpus ficam sem citação.""",
        "schema": _obj({"areas": _items({"area": _TEXT, "equivalente": _TEXT, "explicacao": _TEXT, "autor": _TEXT,
                                         "obra": _TEXT})}),
        "render": _especialidades_md,
    },
    "traducao": {
        "fields": """Campos da resposta (JSON): um por idioma (""" + ", ".join(k for k, _ in TRANSLATION_LANGS) + """), cada um {"traducao": a tradução, na escrita da língua (hanzi no chinês; alfabeto grego; devanágari no sânscrito); "transliteracao": no chinês, o pinyin; no grego e no sânscrito, a transliteração; nas demais línguas, vazio}""",
        "schema": _obj({k: _TRANSLATION for k, _ in TRANSLATION_LANGS}),
        "render": _traducao_md,
    },
    "cognatos": {
        "fields": """Campos da resposta (JSON):
"cognatos": até 10 itens (somente cognatos reais e pertinentes ao foco da pesquisa; nunca force nem preencha cota — devolva lista vazia se nenhum passar no filtro) {"vocabulo": o cognato, com letra maiúscula inicial; "nota": nota breve sobre o radical comum e sua pertinência ao foco, começando com letra minúscula}""",
        "schema": _obj({"cognatos": _items({"vocabulo": _TEXT, "nota": _TEXT})}),
        "render": _cognatos_md,
    },
    "descritores": {
        "fields": """Campos da resposta (JSON):
"itens": até o teto {"descritor": expressão descritiva, epíteto técnico, qualificador ou predicado definicional curto, com letra maiúscula inicial; "tipo": "Definicional", "Qualificador", "Funcional" ou "Axiológico"; "explicacao": frase concisa explicando como o trecho aplica esse descritor ao termo, terminando obrigatoriamente com a citação [T#]}""",
        "schema": _obj({"itens": _items({"descritor": _TEXT,
                                         "tipo": {"type": "string", "enum": list(DESCRITOR_TIPOS)},
                                         "explicacao": _TEXT})}),
        "render": _descritores_md,
    },
    "casuistica": {
        "fields": """Campos da resposta (JSON):
"itens": até o teto {"caso": título curto do caso, exemplo concreto, fato histórico ou personalidade-exemplo, com letra maiúscula inicial; "explicacao": frase objetiva explicando como ilustra o conceito na prática, começando com letra minúscula e terminando com a citação [T#]}""",
        "schema": _obj({"itens": _items({"caso": _TEXT, "explicacao": _TEXT})}),
        "render": _casuistica_md,
    },
    "autopesquisa": {
        "fields": """Campos da resposta (JSON):
"itens": até o teto {"criterio": foco, indicador diagnóstico ou parâmetro de autopesquisa, com letra maiúscula inicial; "pergunta": pergunta norteadora de autopesquisa ou critério de autavaliação conscienciométrica, começando com letra minúscula e terminando com a citação [T#]}""",
        "schema": _obj({"itens": _items({"criterio": _TEXT, "pergunta": _TEXT})}),
        "render": _autopesquisa_md,
    },
}


def task_text(key: str, json_out: bool) -> str:
    """O texto da tarefa do card com o formato: o dos campos do JSON (`json_out`) ou o Markdown (interpretação
    editorial e cards ainda em texto livre)."""
    spec = MODULES[key]
    if "markdown" not in spec:
        return str(spec["system"])
    return f"{spec['system']}\n\n{JSON_CARDS[key]['fields'] if json_out else spec['markdown']}"

# ---------------------------------------------------------------------------
# Analogias: quatro módulos independentes, um por bloco da constelação analógica
# ---------------------------------------------------------------------------
ANALOGIAS_BLOCKS: dict[str, tuple[str, str]] = {
    "analogias_campos": (
        "Especialidades Conscienciológicas",
        "especialidades da Conscienciologia e campos de pesquisa internos correlatos ao termo (ex.: outras especialidades conscienciológicas que o tratam ou dele dependem). "
        "Não são áreas do conhecimento externas à Conscienciologia (isso é do painel \"Relações Interdisciplinares\"). "
        "O \"termo\" é o nome da especialidade como o corpus o usa (neologismo, em geral terminado em -logia: "
        "Mentalsomatologia, Projeciologia, Pensenologia, Mnemossomatologia), nunca paráfrase (\"Pesquisa do Mentalsoma\") "
        "nem um conceito no lugar do campo (\"Holomemória\"). O primeiro item é sempre a ESPECIALIDADE PRINCIPAL "
        "indicada (a ciência do próprio conceito); se a ESPECIALIDADE DO VERBETE vier indicada, ela é o segundo",
    ),
    "analogias_parafatos": (
        "Parafatos e Fenômenos Correlatos",
        "parafatos e fenômenos (parapsíquicos, projetivos, energéticos, perceptivos) observáveis ou vivenciáveis afins ao "
        "termo. TESTE DO FENÔMENO, em cada item: dá para dizer que alguém vivencia, percebe ou observa <item>? Se não, "
        "não entra: processos históricos, práticas, tarefas, mudanças sociais, efeitos genéricos e consequências não são "
        "fenômenos, nem tipos de pensene ou traços do conceito. "
        "A explicação diz se o fenômeno desencadeia, acompanha ou resulta do que o termo designa. Num conceito que é "
        "um processo ou uma prática, entram só os fenômenos que o acompanham ou resultam dele, e poucos bastam. Um "
        "fenômeno por item. Dois nomes viram um item só quando o PRÓPRIO trecho os iguala («em geral chamada de…»). "
        "Fenômenos próximos não são a priori o mesmo: na Conscienciologia guardam nuances (grau, veículo, condição, "
        "efeito); cada um fica no seu item, e a explicação diz o que o distingue do vizinho. Não são "
        "contextos de uso nem práticas em que o termo aparece (isso é do card \"Contextos de uso no corpus\")",
    ),
    "analogias_atributos": (
        "Atributos Conscienciais e Posturas",
        "trafores, competências, posturas ou atitudes da consciência ligadas ao termo, em dois tipos: \"Predispõe:\" "
        "(o traço é pré-requisito do termo ou o favorece) e \"Decorre:\" (o traço resulta do termo ou é desenvolvido "
        "por ele). Considere a polaridade do Sentido (se o termo for nosográfico, «Predispõe:» aponta fatores predisponentes da parapatologia e «Decorre:» suas consequências íntimas; se homeostático, «Predispõe:» catalisa a prática e «Decorre:» qualifica o holopensene). Num conceito que é um SER, só \"Decorre:\": os traços e as capacidades que o ser manifesta ou "
        "desenvolve (nada é pré-requisito da existência do ser). TESTE DO TRAÇO, em cada item: dá para dizer «a "
        "consciência TEM ou É <termo>»? Se não, não entra. O item é um TRAÇO DA CONSCIÊNCIA (lucidez, maturidade, "
        "cosmoética, autodiscernimento, abertismo), nunca prática, técnica, atividade, ação, ato mental ou projeto; "
        "do trecho sobre uma prática, entra o traço que ela exige ou desenvolve, se o trecho o disser. Um traço por "
        "item. O trecho precisa dizer a direção: \"Decorre:\" é o traço que a consciência manifesta ou desenvolve POR MEIO "
        "do conceito; o que age SOBRE o conceito não é traço que decorre dele, e a relação vaga (\"é associado a\", "
        "\"é relacionado a\") não basta. "
        "Não são características do próprio conceito (card \"Características\")",
    ),
    "analogias_antagonicos": (
        "Antagônicos e Contrapontos",
        "o que se contrapõe ao termo, em dois tipos: \"Opõe:\" (o OPOSTO: noção contrária, antônimo do corpus "
        "— inclua listas de Antonímia e Antagonismos — ou polaridade inversa; teste: <item> é o polo oposto ou avesso de <termo>) e "
        "\"Bloqueia:\" (o que impede, atrasa, vulnerabiliza ou desvia o termo, e o que o termo combate ou elimina; teste: "
        "<item> impede <termo>, ou <termo> combate/elimina <item>). Extraia tanto \"Opõe:\" quanto \"Bloqueia:\" até o teto pela polaridade do Sentido "
        "(nosográfico: Opõe = trafor corretivo, Bloqueia = profilaxia; homeostático: Opõe = realidade/postura contrária, Bloqueia = trafares e assédios impeditivos). "
        "O que o termo combate é sempre \"Bloqueia:\", nunca \"Opõe:\". Em SER/veículo estrito, só \"Opõe:\". Cada item traz o nome curto do corpus com [T#] e diz a oposição (não o que o item não é), "
        "sem negações (\"Não-X\", \"Falta de X\") nem confusão com noções vizinhas (card \"Desambiguação\")",
    ),
}


# os blocos com dois tipos de item (1.4.212): o modelo diz o tipo de cada item num campo da resposta e a natureza do
# conceito; o código põe o rótulo e a ordem (antes, o rótulo ia no texto da explicação, e o modelo errava o tipo)
ANALOGIAS_LABELS = {"analogias_atributos": ("Predispõe", "Decorre"), "analogias_antagonicos": ("Opõe", "Bloqueia")}
ANALOGIAS_TIPOS = {"analogias_atributos": ("predispoe", "decorre"), "analogias_antagonicos": ("opoe", "bloqueia")}
NATUREZAS = ("ser", "qualidade", "processo", "fenomeno")
SER_TIPO = {"analogias_atributos": "decorre", "analogias_antagonicos": "opoe"}  # o único tipo num conceito que é um ser
NATUREZA_RULE = ('"natureza": o que o conceito é, decidido antes dos itens: "ser" (estritamente uma consciência ou '
                 'um veículo de manifestação dela: consciência, conscin, consciex, amparador, psicossoma, mentalsoma; '
                 'NUNCA classifique oficina, ofiex, técnica, sistema, código, direito ou ciência como "ser"), '
                 '"qualidade" (traço, virtude, postura ou estado da consciência: lucidez, cosmoética), "processo" '
                 '(prática, técnica, tarefa, oficina, sistema, norma, direito, especialidade ou mudança: recin, tenepes, '
                 'ofiex, reurbex, proéxis, paradireito) ou "fenomeno" (parafenômeno ou ocorrência: projeção consciente, '
                 'estado vibracional)')
_LABEL_LEAD = re.compile(r"^\s*(?:Predisp[õo]e|Decorre|Op[õo]e|Bloqueia)\s*:\s*", re.I)


def _analogia(key: str) -> ModuleSpec:
    label, scope = ANALOGIAS_BLOCKS[key]
    others = "; ".join(l for k, (l, _) in ANALOGIAS_BLOCKS.items() if k != key)
    typed = key in ANALOGIAS_TIPOS
    fmt = ("" if typed else ', cada um uma linha no formato\n  "- **{termo ou expressão-síntese}:** {explicação breve}" '
           "(o negrito começa com letra maiúscula e termina com dois-pontos)")
    return {
        "label": label,
        "cite": True,
        "system": f"""Tarefa: para o TERMO informado, listar {scope}.

Regras:
- Até o TETO DE ITENS indicado abaixo, do mais ao menos relevante: o teto é limite, não meta (só os itens que passam no critério deste bloco){fmt}.
- Este é um de quatro blocos de uma constelação analógica; os outros três cobrem: {others}. Não invente itens que pertençam claramente a esses outros blocos nem repita o próprio termo.
- Sem listas genéricas, sem citações inventadas, sem marcadores 【...】, sem títulos nem preâmbulos.""",
        # o formato em texto livre (a resposta é JSON: JSON_CARDS); task_text pede a chave
        **({"markdown": ""} if typed else {}),
        "user": lambda term, ctx: with_context(f"Termo: {term}", ctx),
    }


MODULES.update({k: _analogia(k) for k in ANALOGIAS_BLOCKS})


_NEGATION_TERM = re.compile(
    r"^\s*(?:n[aã]o[-\s]|aus[eê]ncia\s+d[aeo]s?\s+|falta\s+d[aeo]s?\s+|inexist[eê]ncia\s+d[aeo]s?\s+|"
    r"car[eê]ncia\s+d[aeo]s?\s+|v[aá]cuo\s+d[aeo]s?\s+|priva[cç][aã]o\s+d[aeo]s?\s+|omiss[aã]o\s+d[aeo]s?\s+)",
    re.I,
)


def typed_lines(key: str, items: list[dict[str, Any]], natureza: str) -> tuple[list[str], int]:
    """As linhas do bloco de dois tipos, com o rótulo posto pelo código e na ordem dos tipos; num ser, só o tipo
    dele (SER_TIPO). Em antagônicos, construções por negação («Não-X», «Ausência de X», «Falta de X») saem.
    Devolve (linhas, itens que saíram pelo tipo)."""
    first, second = ANALOGIAS_TIPOS[key]
    names = dict(zip((first, second), ANALOGIAS_LABELS[key]))
    rows: list[tuple[int, str]] = []
    removed = 0
    for it in items:
        name = str(it.get("termo") or "").strip().rstrip(":")
        if not name:
            continue
        if key == "analogias_antagonicos" and _NEGATION_TERM.match(name):
            removed += 1
            continue
        tipo = it.get("tipo") if it.get("tipo") in names else first
        if natureza == "ser" and tipo != SER_TIPO[key]:
            removed += 1
            continue
        expl = _LABEL_LEAD.sub("", str(it.get("explicacao") or "").strip())
        rows.append((0 if tipo == first else 1, f"- **{name[:1].upper() + name[1:]}:** {names[tipo]}: {expl}"))
    return [line for _, line in sorted(rows, key=lambda r: r[0])], removed


SER_EMPTY_NOTE = ("O conceito é um ser: este card só lista o tipo que cabe a um ser, e a base não trouxe nenhum item "
                  "desse tipo.")


def _typed_card(key: str) -> dict[str, Any]:
    first, second = ANALOGIAS_TIPOS[key]
    la, lb = ANALOGIAS_LABELS[key]
    what = "o traço da consciência" if key == "analogias_atributos" else "o termo ou noção do corpus"

    def items_of(data: dict[str, Any]) -> tuple[list[str], int]:
        return typed_lines(key, data.get("itens") or [], str(data.get("natureza") or ""))

    def meta(data: dict[str, Any]) -> dict[str, Any]:
        lines, removed = items_of(data)
        nat = str(data.get("natureza") or "")
        return {**({"natureza": nat} if nat in NATUREZAS else {}), **({"tipoRemoved": removed} if removed else {}),
                **({"note": SER_EMPTY_NOTE} if removed and not lines else {})}

    return {
        "fields": f"""Campos da resposta (JSON):
{NATUREZA_RULE}.
"itens": até o teto {{"termo": {what}, com letra maiúscula inicial; "tipo": "{first}" («{la}») ou "{second}" («{lb}»), um só, pelo teste do tipo; "explicacao": explicação breve, SEM o rótulo (o sistema o põe), com a citação [T#] do trecho que sustenta o item ao fim}}""",
        "schema": _obj({"natureza": {"type": "string", "enum": list(NATUREZAS)},
                        "itens": _items({"termo": _TEXT, "tipo": {"type": "string", "enum": [first, second]},
                                         "explicacao": _TEXT})}),
        "render": lambda data: "\n".join(items_of(data)[0]),
        "meta": meta,
    }


JSON_CARDS.update({k: _typed_card(k) for k in ANALOGIAS_TIPOS})

# Os quatro blocos saem de UMA chamada (a divisão entre eles fica coerente e um item não se repete em dois);
# no resultado continuam sendo quatro seções.
ANALOGIAS_FIELDS = {"analogias_campos": "campos", "analogias_parafatos": "parafatos",
                    "analogias_atributos": "atributos", "analogias_antagonicos": "antagonicos"}


def analogias_task(term: str, extra: str = "", focus: list[str] | None = None, cite: bool = False,
                   items: int = COMP_ITEMS) -> str:
    blocks = "\n".join(f"- {ANALOGIAS_FIELDS[k]}: {label} — {scope}." for k, (label, scope) in ANALOGIAS_BLOCKS.items())
    return f"""TAREFA: CONSTELAÇÃO ANALÓGICA
Para o TERMO «{term}», monte os quatro blocos da constelação analógica:
{blocks}

Regras:
- Até {max(1, int(items))} itens por bloco, do mais ao menos relevante: o teto é limite, não meta (só os itens que passam no critério do bloco). Cada item pertence a UM bloco só; não repita o próprio termo.
- {COVERAGE_RULE}
- "termo": o termo ou expressão-síntese exata do corpus, começando com letra maiúscula e com ortografia íntegra (nunca parta ou abrevie palavras compostas nem neologismos, ex.: «autorretrocognição»). "explicacao": explicação breve{" (com as citações [T#] ao fim, quando a base sustentar o item)" if cite else ""}.
- Nos blocos atributos e antagonicos, cada item tem também "tipo" ("predispoe" ou "decorre"; "opoe" ou "bloqueia"), um só, pelo teste do tipo; a explicação vai SEM o rótulo (o sistema o põe).
- {NATUREZA_RULE}.
- Sem listas genéricas, sem citações inventadas, sem marcadores 【...】.{extra}""" + focus_line(focus or [])


_ANALOGIA_ITEMS = {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["termo", "explicacao"],
    "properties": {"termo": {"type": "string"}, "explicacao": {"type": "string"}}}}
ANALOGIAS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["natureza", *ANALOGIAS_FIELDS.values()],
    "properties": {"natureza": {"type": "string", "enum": list(NATUREZAS)},
                   **{f: (_items({"termo": _TEXT, "tipo": {"type": "string", "enum": list(ANALOGIAS_TIPOS[k])},
                                  "explicacao": _TEXT}) if k in ANALOGIAS_TIPOS else _ANALOGIA_ITEMS)
                      for k, f in ANALOGIAS_FIELDS.items()}},
}

# a Definição Editorial não é mais gerada: a definição é só a canônica (pesquisas antigas ainda a exibem)
MODULE_ORDER = [
    "definicao_lexicografica",
    "etimologia",
    "sinonimia",
    "sinonimologia",
    "analogias_campos",
    "analogias_parafatos",
    "analogias_atributos",
    "analogias_antagonicos",
    "casuistica",
    "autopesquisa",
    "descritores",
    "termos_associados",
    "desambiguacao",
    "especialidades",
    "traducao",
    "cognatos",
]


def legacy_modules(mods: dict[str, Any]) -> dict[str, Any]:
    """Pesquisas anteriores à 1.4.56: a Sinonímia lia o corpus e citava [T#]; é a atual Sinonimologia (Compreensão).
    A Sinonímia de hoje (Terminologia, só a palavra) não cita nada e chegou com a Definição lexicográfica (1.4.56): sem
    nenhum desses sinais da antiga, o card fica como está, mesmo numa pesquisa sem a Sinonimologia."""
    old = mods.get("sinonimia")
    if not old or "sinonimologia" in mods:
        return mods
    cites = old.get("citations") or old.get("focus") or re.search(r"\[T\d+", str(old.get("content") or ""))
    if not cites and "definicao_lexicografica" in mods:
        return mods
    out = {k: v for k, v in mods.items() if k != "sinonimia"}
    out["sinonimologia"] = {**mods["sinonimia"], "label": "Sinonimologia"}
    return out



def module_user(key: str, term: str, ctx: str) -> str:
    fn: Callable[[str, str], str] = MODULES[key]["user"]  # type: ignore[assignment]
    return fn(term, ctx)


