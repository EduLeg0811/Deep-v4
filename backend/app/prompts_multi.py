"""Prompts, esquemas e formatação para consultas multiconceito (Relação, Foco e Tabelas Comparativas)."""
from __future__ import annotations

import re
from typing import Any, Callable

from . import citations
from .prompts_common import TEXT, cap_first, schema_items, schema_obj

_AFIRMACOES = schema_items({"texto": TEXT, "fontes": {"type": "array", "items": TEXT}})

# ---------------------------------------------------------------------------
# Consulta com mais de um conceito («Paradireito e Cosmoética»): a relação entre eles
# ---------------------------------------------------------------------------
RELACAO_SYSTEM = """Você é pesquisador sênior da Conscienciologia, especialista na obra de Waldo Vieira.
Sua tarefa é descrever a RELAÇÃO entre os conceitos informados, com base nos trechos do corpus em que eles aparecem JUNTOS e nos TRECHOS SOBRE CADA CONCEITO (o que cada um é: a base para entender a relação).

Método:
1. Leia todos os trechos (cada um traz a obra e a localização).
2. Quando houver base suficiente, diga como os conceitos se articulam. Em bases curtas, prefira a formulação dos próprios trechos. Uma afirmação sustentada basta; preserve o escopo e os qualificadores da fonte.
3. Sustente as afirmações nos trechos. Registre a insuficiência de base no estado da relação; nesse caso, deixe os campos relacionais vazios.
4. Preserve a intenção e a moldura do foco. Use os trechos sugeridos por pergunta como candidatos; cite-os somente se de fato responderem à pergunta. Limite as conclusões ao material selecionado.
5. Se vierem VERBETES DA ENCICLOPÉDIA SOBRE O PAR, as definições deles (entre os trechos) tratam da relação por inteiro: parta delas. Se nomeiam a relação de outro modo que a moldura pedida (por exemplo, um «Ciclo» onde se perguntou pela interação), diga isso na natureza da relação.
6. Defina cada conceito quando houver fonte e defina a relação por inteiro apenas se documentada. A definição da relação é ESTRITA, como a Definologia da Enciclopédia: UMA frase («A interação X–Y é …»), com o gênero próximo e as diferenças específicas, completa e precisa. Nela não entram comentários, ressalvas, assimetrias, exemplos nem menção ao corpus ou às obras («o corpus apresenta…», «trata-se de…»): as ressalvas e as assimetrias vão para a natureza da relação; os nomes que o corpus dá à relação, para "nomes". Com verbetes sobre o par, ela parte das definições deles, mantendo a moldura pedida; sem eles, ela é composta do sentido de cada conceito e dos trechos em que aparecem juntos, sem afirmar o que eles não sustentam. A definição de cada conceito segue a definição literal do glossário ou da Enciclopédia (SENTIDO DE CADA CONCEITO e o verbete entre os TRECHOS SOBRE CADA CONCEITO), fiel a ela, citando o trecho. Os traços de cada conceito nesses trechos sustentam as distinções; a relação em si se sustenta nos trechos sobre a relação. Nunca atribua a um conceito o que um trecho diz sobre o seu vácuo, ausência, falta ou negação.
7. ESTADO DA RELAÇÃO. Use documentada somente se os trechos sobre o par afirmarem a ligação. Use inferida se uma ligação defensável puder ser deduzida de traços sustentados dos conceitos; rotule a ligação como hipótese no texto e cite ao menos dois trechos distintos que sustentem as premissas sobre conceitos diferentes. Só preencha definologia.relacao e nomes para relação documentada. Se faltar base também para uma inferência, use insuficiente e deixe natureza, contatos e estudo vazios. Mesmo nesse estado, são permitidas definições e distinções individuais sustentadas.
8. Responda diretamente a cada pergunta identificada por q1, q2 etc. em «respostas». Cubra cada parte expressa da pergunta dentro desse campo, mesmo que a definição ou outro campo já trate dela. Explicite condições, direções, ordem, agentes e qualificadores pedidos quando estiverem na fonte. Se a pergunta oferece alternativas, enuncie primeiro, em uma afirmação independente, o critério ou a alternativa que a fonte diz explicitamente. Só exclua outra alternativa em uma afirmação separada e com apoio próprio. Se a pergunta pede sim ou não, dê a conclusão explícita em frase completa com o sujeito e a condição. Separe fatos, complementos e definições em afirmações independentes, cada uma com apenas as fontes que a sustentam. Distinga a pergunta sobre uma condição específica da descrição da relação em geral. Quando faltar evidência, devolva a lista de afirmações vazia para o ID correspondente.

Campos da resposta (JSON), na ordem de leitura:
- "estado": "documentada", "inferida" ou "insuficiente", conforme a regra 7.
- "definologia": {"relacao": a definição da relação, UMA frase, começando pelo nome dela (ex.: «A *interação recin–recéxis* é …»); "nomes": como o corpus nomeia a relação, quando a nomeia de outro modo que a moldura pedida (1 frase curta, ex.: «*ciclo recéxis-recin*; no sentido do exterior para o íntimo, *crescendo centrípeto recéxis-recin*»), ou vazio; "conceitos": um item por conceito, na ordem dada {"conceito": o conceito; "texto": a definição dele, 1 frase}}
- "natureza": {"sintese": expressão-síntese em poucas palavras; "texto": uma ou mais frases sobre a relação, com suas fontes}. Se o trecho estabelece a ligação, mas não fornece uma definição, descreva-a aqui e deixe definologia.relacao vazia.
- "contatos": até 6 itens, nenhum quando faltar evidência, {"sintese": síntese em poucas palavras; "texto": o que os trechos mostram sobre a ligação; a obra fica no [T#], sem o nome dela no texto}
- "distincoes": um item por conceito {"conceito": o conceito; "texto": o que o distingue do(s) outro(s)}
- "estudo": até 4 itens, nenhum quando faltar evidência, {"sintese": síntese em poucas palavras; "texto": sugestão objetiva de leitura ou de aprofundamento}
- "respostas": uma entrada por ID informado, {"id": ID da pergunta; "afirmacoes": lista de {"texto": uma afirmação sem marcas de citação; "fontes": lista de IDs T#}}. Sem perguntas identificadas, devolva lista vazia.
O sistema formata os títulos. Use títulos descritivos e não os repita no campo texto. Escreva uma afirmação por frase. Inclua citações [T#] em todas as afirmações, inclusive em definologia.relacao e definologia.nomes quando esses campos forem preenchidos. Os campos sem base ficam vazios.

Regras: português culto; sem preâmbulos; sem marcadores 【...】; não invente obras, citações nem números."""

# A relação sai em JSON e o código a grava em blocos (o formato da Compreensão: result.relation.blocos)
_SINTESE_ITEM = schema_items({"sintese": TEXT, "texto": TEXT})
RELACAO_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False,
    "required": ["definologia", "estado", "natureza", "contatos", "distincoes", "estudo", "respostas"],
    "properties": {
        "estado": {"type": "string", "enum": ["documentada", "inferida", "insuficiente"]},
        "definologia": {"type": "object", "additionalProperties": False, "required": ["relacao", "nomes", "conceitos"],
                        "properties": {"relacao": TEXT, "nomes": TEXT,
                                       "conceitos": schema_items({"conceito": TEXT, "texto": TEXT})}},
        "natureza": {"type": "object", "additionalProperties": False, "required": ["sintese", "texto"],
                     "properties": {"sintese": TEXT, "texto": TEXT}},
        "contatos": _SINTESE_ITEM,
        "distincoes": schema_items({"conceito": TEXT, "texto": TEXT}),
        "estudo": _SINTESE_ITEM,
        "respostas": schema_items({"id": TEXT, "afirmacoes": _AFIRMACOES}),
    },
}



# os blocos da relação, na ordem de leitura: (id, nome, campo do título no item, tipo do item)
RELACAO_BLOCOS: tuple[tuple[str, str, str, str], ...] = (
    ("natureza", "Natureza da relação", "sintese", "interpretacao"),
    ("contatos", "Pontos de contato nos trechos", "sintese", "descricao"),
    ("distincoes", "Distinções entre os conceitos", "conceito", "descricao"),
    ("estudo", "Para estudar em conjunto", "sintese", "orientacao"),
)
def relacao_blocos(data: dict[str, Any], check: Callable[[str], str] = lambda s: s,
                   base: list[str] | None = None, *,
                   bases: dict[str, list[str]] | None = None) -> dict[str, dict[str, Any]]:
    """Os blocos da relação entre os conceitos, montados do JSON (o mesmo formato dos blocos de um conceito, bloco.py);
    `check` confere as citações do texto de cada item; `base`, os trechos que a relação leu."""
    out: dict[str, dict[str, Any]] = {}
    for bid, nome, campo, tipo in RELACAO_BLOCOS:
        raw = data.get(bid) or []
        itens = []
        scope = bases.get(bid, []) if bases is not None else base
        for it in [raw] if isinstance(raw, dict) else raw:
            titulo = cap_first(str(it.get(campo) or "").strip().strip("*"))
            texto = check(str(it.get("texto") or "").strip())
            texto, refs, _ = citations.verify(texto, citations.ids_in(texto) if scope is None else set(scope))
            if texto and refs:
                itens.append({"titulo": titulo, "texto": texto, "tipo": tipo,
                              "citacoes": refs, "origem": "relacao"})
        if itens:
            out[bid] = {"bloco": bid, "nome": nome, "itens": itens, "base": list(scope or []), "fraca": False,
                        "origens": ["relacao"], "meta": {}}
    return out


def blocos_markdown(blocos: dict[str, Any] | None) -> str:
    """Os blocos em Markdown, para quem lê texto (o Caderno, as Tabelas comparativas, as conferências do card)."""
    parts = []
    for b in (blocos or {}).values():
        linhas = [f"- **{i.get('titulo')}:** {i.get('texto')}" if i.get("titulo") else f"- {i.get('texto')}"
                  for i in b.get("itens") or []]
        if linhas:
            parts.append(f"### {b.get('nome') or b.get('bloco')}\n" + "\n".join(linhas))
    return "\n\n".join(parts)


def relacao_definition(data: dict[str, Any]) -> dict[str, Any] | None:
    """A definição da relação (card Definologia da aba Compreensão): a da relação inteira, estrita (só a primeira
    frase, com as citações dela: o que vem depois é comentário, e a natureza da relação já o traz), os nomes que o
    corpus dá à relação e a definição de cada conceito."""
    d = data.get("definologia") or {}
    rel = first_sentence(str(d.get("relacao") or "").strip())
    names = str(d.get("nomes") or "").strip()
    parts = [{"term": str(it.get("conceito") or "").strip().strip("*"), "text": cap_first(str(it.get("texto") or "").strip())}
             for it in d.get("conceitos") or []]
    parts = [p for p in parts if p["term"] and p["text"]]
    return {"text": cap_first(rel), "parts": parts, **({"names": cap_first(names)} if names else {})} if rel or parts else None


_SENTENCE_END = re.compile(r"(?<=[.!?»])(\s*\[T\d+(?:,\s*T\d+)*\])?\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÀÇ*«])")


_ABBREV = {"cf", "p", "pp", "ex", "n", "nº", "v", "vol", "cap", "etc", "sr", "sra", "dr", "dra", "prof", "obs"}


def first_sentence(text: str) -> str:
    """A primeira frase do texto, com as citações [T#] que a fecham (o ponto de «cf.», «p.» não fecha a frase)."""
    for m in _SENTENCE_END.finditer(text):
        word = re.split(r"[\s(*«]", text[:m.start()].rstrip(".!?»*"))[-1].lower()
        if word in _ABBREV or len(word) == 1:
            continue
        return (text[:m.start()] + (m.group(1) or "")).strip()
    return text


# ---------------------------------------------------------------------------
# Foco da pesquisa: o conceito visto por uma área, num contexto, ou a pergunta feita (a leitura da consulta)
# ---------------------------------------------------------------------------
FOCO_SYSTEM = """Você é pesquisador sênior da Conscienciologia, especialista na obra de Waldo Vieira e dos demais autores.
A pesquisa estuda o conceito informado com um FOCO: uma área do saber, um contexto ou uma pergunta. Responda ao foco com base nos itens dos blocos do conceito e nos trechos complementares do corpus, quando fornecidos.

Método:
1. Para cada pergunta, examine primeiro a definição literal, quando apresentada, e a passagem que enuncia a resposta. Use os itens dos blocos para complementar o que estiver sustentado na fonte.
2. Responda a cada ID da lista de perguntas, usando o ID original, uma vez por pergunta.
3. Escreva cada afirmação como uma frase independente, com sujeito explícito e um único fato. Separe fatos que dependem de fontes diferentes. Use uma lista vazia quando os itens não responderem à pergunta.
4. Comece pela resposta direta e cubra cada parte expressamente pedida dentro da resposta àquela pergunta, mesmo que já apareça na síntese ou nos blocos. Quando a fonte explicitar o critério de distinção, agente, ordem, condição, finalidade ou alternativa pedida, escreva-o com o mesmo alcance e grau de certeza. Para definições literais, prefira as palavras da própria passagem quando forem claras. Dê até seis afirmações centrais por pergunta. Exclua reformulações, detalhes periféricos e explicações causais que a fonte não dê. Deixe a síntese vazia se ela não puder ser sustentada.

Campos da resposta (JSON), na ordem de leitura:
- "sintese": lista curta de afirmações sustentadas.
- "respostas": itens com "id" e "afirmacoes", uma lista de unidades independentes que respondem diretamente à pergunta.
- Em ambas as listas, cada unidade tem "texto", sem marcas de citação, e "fontes", os identificadores T# que comprovam aquela afirmação. Se a fonte comprovar apenas parte, escreva só a parte comprovada.

Regras: português culto; sem preâmbulos; sem marcadores 【...】; não invente obras, citações nem números."""

FOCO_SCHEMA: dict[str, Any] = schema_obj({
    "sintese": _AFIRMACOES,
    "respostas": schema_items({"id": TEXT, "afirmacoes": _AFIRMACOES}),
})


def foco_user(term: str, sense: str, focus: str, itens: str, sources: dict[str, str] | None = None, *,
              fixed: set[str] | None = None) -> str:
    out = [f"CONCEITO: {term}"]
    if sense:
        out.append(f"SENTIDO DO CONCEITO:\n{sense}")
    out.append(focus)
    if sources:
        for heading, pinned in (("TRECHOS FIXOS DA BASE CANÔNICA", True), ("TRECHOS COMPLEMENTARES DO RECORTE", False)):
            selected = [f"[{cid}] {text}" for cid, text in sources.items() if (cid in (fixed or set())) == pinned]
            if selected:
                out.append(f"{heading}:\n" + "\n".join(selected))
    if itens:
        out.append(f"ITENS DOS BLOCOS DO CONCEITO:\n{itens}")
    return "\n\n".join(out)


def plan_objective(plan: dict[str, Any] | None) -> str:
    """Uma linha com o que a pesquisa quer (a leitura da consulta confirmada na porteira, interpret.py); vazia sem ela.
    Vai no texto-base das notas da IA, para que elas pesem o trecho pelo objetivo e não só pelo termo."""
    if not plan or not plan.get("intencao"):
        return ""
    out = f"Objetivo da pesquisa: {plan['intencao']}"
    if plan.get("moldura"):
        out += f" Moldura: {plan['moldura']}" + (f" ({plan['sentido']})." if plan.get("sentido") else ".")
    if plan.get("recorte"):
        out += f" Recorte: {plan['recorte']}."
    return out


def plan_focus(plan: dict[str, Any] | None, typed: str = "") -> str:
    """O bloco FOCO DA PESQUISA dos pedidos à IA: a intenção, a moldura, o recorte e as perguntas a responder."""
    if not plan or not plan.get("intencao"):
        return ""
    out = ["FOCO DA PESQUISA" + (f" (consulta digitada: «{typed}»)" if typed else "") + ":", f"Intenção: {plan['intencao']}"]
    if plan.get("moldura"):
        out.append(f"Moldura: {plan['moldura']}" + (f" — {plan['sentido']}" if plan.get("sentido") else ""))
    if plan.get("recorte"):
        out.append(f"Recorte: {plan['recorte']}")
    if plan.get("perguntas"):
        out.append("Perguntas a responder:\n" + "\n".join(f"- {q}" for q in plan["perguntas"]))
    return "\n".join(out)


def relacao_user(parts: list[str], glossary: str, excerpts: str, focus: str = "", pair: list[str] | None = None,
                 definition: str = "", definitions: str = "", questions: str = "", inferred: bool = False,
                 dossie_defs: str = "") -> str:
    out = ["CONCEITOS: " + " | ".join(parts)]
    if definition:
        out.append(f"DEFINIÇÃO PEDIDA (orquestrador): {definition}")
    if focus:
        out.append(focus)
    if pair:
        out.append("VERBETES DA ENCICLOPÉDIA SOBRE O PAR (as definições estão entre os trechos): " + "; ".join(pair))
    if glossary:
        out.append(f"SENTIDO DE CADA CONCEITO (glossário / Enciclopédia):\n{glossary}")
    if dossie_defs:
        out.append(f"DEFINIÇÕES NUCLEARES DE CADA CONCEITO (dos blocos):\n{dossie_defs}")
    if definitions:
        out.append(f"TRECHOS SOBRE CADA CONCEITO (o verbete e a definição e as características de cada um):\n{definitions}")
    if inferred:
        out.append("TRECHOS DO CORPUS SOBRE A RELAÇÃO: nenhum foi incluído. "
                   "Avalie se os trechos sobre os conceitos permitem inferência sustentada; "
                   "use o estado insuficiente quando não permitirem (regra 7).")
    else:
        out.append(f"TRECHOS DO CORPUS SOBRE A RELAÇÃO (os conceitos juntos):\n{excerpts}")
    if questions:
        out.append(questions)
    return "\n\n".join(out)


TABELAS_SYSTEM = """Você é pesquisador sênior da Conscienciologia, especialista na obra de Waldo Vieira.
Sua tarefa é COTEJAR os conceitos informados em TABELAS COMPARATIVAS, com base apenas no material fornecido (compreensão de cada conceito e trechos do corpus).

Entregue até 5 tabelas, cada uma sobre um aspecto diferente. Comece pelos critérios centrais à consulta. Escolha entre:
- Natureza e definição (o que é, em que campo se situa)
- Características e função (traços definidores, para que serve)
- Contextos de aplicação (onde e como se manifesta ou se pratica)
- Semelhanças e diferenças (pontos em comum e o que os separa)
- Articulação (como um se liga ao outro: decorre, condiciona, complementa, opõe, parte e todo)

"""
_TABELAS_REGRAS = """Regras:
- Cada tabela tem até 6 linhas (critérios). Cada linha traz uma célula por conceito, na ORDEM dos conceitos informados.
- Inclua linhas somente para critérios que permitam um cotejo sustentado de todos os conceitos. Reserve efeitos compartilhados à relação em prosa se não for possível atribuir um papel documentado a cada conceito.
- Célula = frase curta e objetiva (até ~25 palavras), em português culto, sem repetir o nome do conceito nem o critério.
- Só afirme o que o material sustenta, sem inverter polaridades nem atribuir a um conceito o que se afirma sobre sua ausência, vácuo ou negação. Omita a linha quando faltar base para qualquer célula.
- Critérios com nomes curtos (1 a 4 palavras). Sem marcadores 【...】; não invente obras, citações nem números.
- Omita uma tabela inteira se não houver base para ela."""
TABELAS_SYSTEM += _TABELAS_REGRAS

# 1.6.003: com os blocos, a tabela «lado a lado» (definição, características e relações) sai montada pelo código; a IA
# escreve só a comparação
TABELAS_COMPARA_SYSTEM = """Você é pesquisador sênior da Conscienciologia, especialista na obra de Waldo Vieira.
A tabela que põe os conceitos lado a lado (definição, características e relações de cada um) já foi montada a partir dos blocos. Sua tarefa é só a COMPARAÇÃO, com base apenas no material fornecido (o núcleo dos blocos de cada conceito e os trechos do corpus em que aparecem juntos).

Entregue até 3 tabelas, cada uma sobre um aspecto diferente. Comece pelos critérios centrais à consulta. Escolha entre:
- Semelhanças e diferenças (pontos em comum e o que os separa)
- Articulação (como um se liga ao outro: decorre, condiciona, complementa, opõe, parte e todo)
- Contextos de aplicação (onde e como se manifestam ou se praticam, só se o material mostrar)
Não repita a definição, as características nem as relações de cada conceito: elas já estão na tabela lado a lado.

""" + _TABELAS_REGRAS

TABELAS_CITE = """Escreva cada célula como uma unidade completa e curta que faça sentido sozinha, com o nome do conceito ou sujeito inequívoco.
Antes de produzir uma linha, atribua o papel de cada conceito usando inclusive os trechos citados nas outras colunas. Não deixe lacuna se o mesmo trecho descrever os dois papéis. Cada afirmação precisa de T# do material fornecido.
Preserve o agente, o meio, a direção e as ressalvas da fonte."""

TABELAS_SCHEMA = {
    "type": "object",
    "properties": {
        "tabelas": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "titulo": {"type": "string"},
                "linhas": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "criterio": {"type": "string"},
                        "celulas": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["criterio", "celulas"], "additionalProperties": False}},
            },
            "required": ["titulo", "linhas"], "additionalProperties": False}},
    },
    "required": ["tabelas"],
    "additionalProperties": False,
}


def tabelas_user(parts: list[str], per_part: dict[str, str], relation: str, excerpts: str, focus: str = "") -> str:
    out = ["CONCEITOS (nesta ordem, uma célula por conceito em cada linha): " + " | ".join(parts)]
    if focus:
        out.append(focus)
    for p in parts:
        if per_part.get(p):
            out.append(f"COMPREENSÃO DE «{p}»:\n{per_part[p]}")
    if relation:
        out.append(f"RELAÇÃO ENTRE OS CONCEITOS (já redigida):\n{relation}")
    if excerpts:
        out.append(f"TRECHOS DO CORPUS COM OS CONCEITOS JUNTOS:\n{excerpts}")
    return "\n\n".join(out)
