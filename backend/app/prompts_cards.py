"""Especificações dos cards modulares (Terminologia, Interrelações, Constelação Analógica) e saída estruturada JSON."""
from __future__ import annotations

import re
from typing import Any, Callable

from .prompts_common import (
    CITE_REMINDER,
    CITE_REMINDER_JSON,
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


_TRANSLATION = _obj({"traducao": _TEXT, "transliteracao": _TEXT})
JSON_CARDS: dict[str, dict[str, Any]] = {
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
}


def task_text(key: str, json_out: bool) -> str:
    """O texto da tarefa do card com o formato: o dos campos do JSON (`json_out`) ou o Markdown (interpretação
    editorial e cards ainda em texto livre)."""
    spec = MODULES[key]
    if "markdown" not in spec:
        return str(spec["system"])
    return f"{spec['system']}\n\n{JSON_CARDS[key]['fields'] if json_out else spec['markdown']}"

# Os cards que saíram na 1.6.000 (ADR 0005; cards.SAIRAM): o conteúdo deles sai dos blocos. Ficam só os rótulos,
# para ler as pesquisas antigas.
SAIRAM_LABELS: dict[str, str] = {
    "desambiguacao": "Desambiguação",
    "descritores": "Descritores",
    "casuistica": "Casuística e Exemplos",
    "autopesquisa": "Autopesquisa e Conscienciometria",
    "analogias_campos": "Especialidades Conscienciológicas",
    "analogias_parafatos": "Parafatos e Fenômenos Correlatos",
    "analogias_atributos": "Atributos Conscienciais e Posturas",
    "analogias_antagonicos": "Antagônicos e Contrapontos",
}
MODULES.update({k: {"label": v, "cite": True, "system": "", "user": lambda term, ctx: with_context(f"Termo: {term}", ctx)}
                for k, v in SAIRAM_LABELS.items()})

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


