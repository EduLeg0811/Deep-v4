"""Prompts, esquemas e formatação para consultas multiconceito (Relação, Foco e Tabelas Comparativas)."""
from __future__ import annotations

import re
from typing import Any, Callable

from .prompts_common import _TEXT, _bold_line, _cap, _items, _obj

# ---------------------------------------------------------------------------
# Consulta com mais de um conceito («Paradireito e Cosmoética»): a relação entre eles
# ---------------------------------------------------------------------------
RELACAO_SYSTEM = """Você é pesquisador sênior da Conscienciologia, especialista na obra de Waldo Vieira.
Sua tarefa é descrever a RELAÇÃO entre os conceitos informados, com base nos trechos do corpus em que eles aparecem JUNTOS e nos TRECHOS SOBRE CADA CONCEITO (o que cada um é: a base para entender a relação).

Método:
1. Leia todos os trechos (cada um traz a obra e a localização).
2. Diga como os conceitos se articulam segundo o corpus: um decorre do outro, um condiciona o outro, são complementares, contrapostos, parte e todo etc.
3. Sustente tudo nos trechos; se eles não bastarem para afirmar uma relação direta, diga isso com franqueza na primeira seção, sem inventar.
4. Se vier o FOCO DA PESQUISA, responda a ele: a natureza da relação segue a intenção e a moldura (na interação, os dois sentidos; no crescendo, a ordem; no contraponto, as diferenças), e os pontos de contato cobrem as perguntas que os trechos sustentam. Pergunta sem base nos trechos fica sem resposta, sem inventar. Se vierem PERGUNTAS DA PESQUISA E OS TRECHOS QUE AS RESPONDEM, cada pergunta com trechos apontados ganha ao menos um ponto de contato sustentado neles (cite-os); a pergunta sem trecho apontado é dita, na natureza da relação, como não respondida pelo corpus.
5. Se vierem VERBETES DA ENCICLOPÉDIA SOBRE O PAR, as definições deles (entre os trechos) tratam da relação por inteiro: parta delas. Se nomeiam a relação de outro modo que a moldura pedida (por exemplo, um «Ciclo» onde se perguntou pela interação), diga isso na natureza da relação.
6. Antes de tudo, DEFINA o que foi pesquisado: a relação por inteiro (é o que a pessoa quer saber) e, depois, cada conceito. A definição da relação é ESTRITA, como a Definologia da Enciclopédia: UMA frase («A interação X–Y é …»), com o gênero próximo e as diferenças específicas, completa e precisa. Nela não entram comentários, ressalvas, assimetrias, exemplos nem menção ao corpus ou às obras («o corpus apresenta…», «trata-se de…»): as ressalvas e as assimetrias vão para a natureza da relação; os nomes que o corpus dá à relação, para "nomes". Com verbetes sobre o par, ela parte das definições deles, mantendo a moldura pedida; sem eles, ela é composta do sentido de cada conceito e dos trechos em que aparecem juntos, sem afirmar o que eles não sustentam. A definição de cada conceito segue a definição literal do glossário ou da Enciclopédia (SENTIDO DE CADA CONCEITO e o verbete entre os TRECHOS SOBRE CADA CONCEITO), fiel a ela, citando o trecho. Os traços de cada conceito nesses trechos sustentam as distinções; a relação em si se sustenta nos trechos sobre a relação. Nunca atribua a um conceito o que um trecho diz sobre o seu vácuo, ausência, falta ou negação.
7. RELAÇÃO INFERIDA (sem trechos sobre a relação): a natureza da relação começa dizendo, numa frase, que as obras lidas não tratam os conceitos juntos e que a relação a seguir é inferida do que dizem de cada um. Os pontos de contato partem de traços de cada conceito sustentados nos trechos (cite-os) e articulam-nos como inferência («os traços de X … permitem ler …»), sem atribuir às obras uma relação que elas não afirmam. A definição da relação continua estrita, composta do sentido de cada conceito.

Campos da resposta (JSON), na ordem de leitura:
- "definologia": {"relacao": a definição da relação, UMA frase, começando pelo nome dela (ex.: «A *interação recin–recéxis* é …»); "nomes": como o corpus nomeia a relação, quando a nomeia de outro modo que a moldura pedida (1 frase curta, ex.: «*ciclo recéxis-recin*; no sentido do exterior para o íntimo, *crescendo centrípeto recéxis-recin*»), ou vazio; "conceitos": um item por conceito, na ordem dada {"conceito": o conceito; "texto": a definição dele, 1 frase}}
- "natureza": {"sintese": expressão-síntese da relação, em poucas palavras; "texto": 1 parágrafo denso}
- "contatos": 3 a 6 itens {"sintese": síntese em poucas palavras; "texto": o que os trechos mostram sobre a ligação; a obra fica no [T#], sem o nome dela no texto}
- "distincoes": um item por conceito {"conceito": o conceito; "texto": o que o distingue do(s) outro(s)}
- "estudo": 2 a 4 itens {"sintese": síntese em poucas palavras; "texto": sugestão objetiva de leitura ou de aprofundamento}
Os campos "texto" continuam a frase depois da síntese em negrito: começam com letra minúscula (salvo nome próprio ou sigla). As citações [T#] vão no fim do texto; nele vale o Markdown inline (*itálico*).

Regras: português culto; sem preâmbulos; sem marcadores 【...】; não invente obras, citações nem números."""

# A relação sai em JSON e o código a grava em blocos (o formato da Compreensão: result.relation.blocos)
_SINTESE_ITEM = _items({"sintese": _TEXT, "texto": _TEXT})
RELACAO_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["definologia", "natureza", "contatos", "distincoes", "estudo"],
    "properties": {
        "definologia": {"type": "object", "additionalProperties": False, "required": ["relacao", "nomes", "conceitos"],
                        "properties": {"relacao": _TEXT, "nomes": _TEXT,
                                       "conceitos": _items({"conceito": _TEXT, "texto": _TEXT})}},
        "natureza": {"type": "object", "additionalProperties": False, "required": ["sintese", "texto"],
                     "properties": {"sintese": _TEXT, "texto": _TEXT}},
        "contatos": _SINTESE_ITEM,
        "distincoes": _items({"conceito": _TEXT, "texto": _TEXT}),
        "estudo": _SINTESE_ITEM,
    },
}



# os blocos da relação, na ordem de leitura: (id, nome, campo do título no item, tipo do item)
RELACAO_BLOCOS: tuple[tuple[str, str, str, str], ...] = (
    ("natureza", "Natureza da relação", "sintese", "interpretacao"),
    ("contatos", "Pontos de contato nos trechos", "sintese", "descricao"),
    ("distincoes", "Distinções entre os conceitos", "conceito", "descricao"),
    ("estudo", "Para estudar em conjunto", "sintese", "orientacao"),
)
_T = re.compile(r"\[(T\d+)\]")


def relacao_blocos(data: dict[str, Any], check: Callable[[str], str] = lambda s: s,
                   base: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """Os blocos da relação entre os conceitos, montados do JSON (o mesmo formato dos blocos de um conceito, bloco.py);
    `check` confere as citações do texto de cada item; `base`, os trechos que a relação leu."""
    out: dict[str, dict[str, Any]] = {}
    for bid, nome, campo, tipo in RELACAO_BLOCOS:
        raw = data.get(bid) or []
        itens = []
        for it in [raw] if isinstance(raw, dict) else raw:
            titulo, texto = _cap(str(it.get(campo) or "").strip().strip("*")), check(str(it.get("texto") or "").strip())
            if titulo or texto:
                itens.append({"titulo": titulo, "texto": texto, "tipo": tipo,
                              "citacoes": list(dict.fromkeys(_T.findall(texto))), "origem": "relacao"})
        if itens:
            out[bid] = {"bloco": bid, "nome": nome, "itens": itens, "base": list(base or []), "fraca": False,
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
    rel = _first_sentence(str(d.get("relacao") or "").strip())
    names = str(d.get("nomes") or "").strip()
    parts = [{"term": str(it.get("conceito") or "").strip().strip("*"), "text": _cap(str(it.get("texto") or "").strip())}
             for it in d.get("conceitos") or []]
    parts = [p for p in parts if p["term"] and p["text"]]
    return {"text": _cap(rel), "parts": parts, **({"names": _cap(names)} if names else {})} if rel else None


_SENTENCE_END = re.compile(r"(?<=[.!?»])(\s*\[T\d+(?:,\s*T\d+)*\])?\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÀÇ*«])")


_ABBREV = {"cf", "p", "pp", "ex", "n", "nº", "v", "vol", "cap", "etc", "sr", "sra", "dr", "dra", "prof", "obs"}


def _first_sentence(text: str) -> str:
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
A pesquisa estuda o conceito informado com um FOCO: uma área do saber, um contexto ou uma pergunta. Sua tarefa é responder a esse foco com base nos itens dos blocos do conceito (já redigidos a partir do corpus, cada um com as citações [T#]) e no sentido do conceito.

Método:
1. Leia todos os itens dos blocos (Definologia, Caracterologia, Relações…).
2. Responda ao foco: primeiro uma síntese da resposta; depois, uma resposta por pergunta do FOCO DA PESQUISA, na ordem dada.
3. Sustente tudo nos itens e cite só os [T#] deles. Pergunta sem base nos itens recebe exatamente "Os trechos não respondem a esta pergunta." no texto, sem inventar.
4. Diga com franqueza o que os itens não cobrem do foco (por exemplo, quando o corpus quase não discute a área convencional pedida).

Campos da resposta (JSON), na ordem de leitura:
- "sintese": {"sintese": expressão-síntese da resposta, em poucas palavras; "texto": 1 parágrafo denso}
- "respostas": um item por pergunta {"pergunta": a pergunta, como veio; "sintese": síntese da resposta em poucas palavras; "texto": a resposta, citando a obra em itálico}
- "lacunas": 0 a 3 frases curtas sobre o que os itens não cobrem do foco
Os campos "texto" continuam a frase depois da síntese em negrito: começam com letra minúscula (salvo nome próprio ou sigla). As citações [T#] vão no fim do texto; nele vale o Markdown inline (*itálico*).

Regras: português culto; sem preâmbulos; sem marcadores 【...】; não invente obras, citações nem números."""

FOCO_SCHEMA: dict[str, Any] = _obj({
    "sintese": _obj({"sintese": _TEXT, "texto": _TEXT}),
    "respostas": _items({"pergunta": _TEXT, "sintese": _TEXT, "texto": _TEXT}),
    "lacunas": {"type": "array", "items": _TEXT},
})


def foco_user(term: str, sense: str, focus: str, itens: str) -> str:
    out = [f"CONCEITO: {term}"]
    if sense:
        out.append(f"SENTIDO DO CONCEITO:\n{sense}")
    out += [focus, f"ITENS DOS BLOCOS DO CONCEITO:\n{itens}"]
    return "\n\n".join(out)


def foco_markdown(data: dict[str, Any]) -> str:
    """O Markdown gravado do card «Foco da pesquisa», montado a partir do JSON: a síntese, uma seção por pergunta e
    o que o corpus não cobre."""
    syn = data.get("sintese") or {}
    sections = [("Síntese", [_bold_line(syn.get("sintese"), syn.get("texto"), "")])]
    for it in data.get("respostas") or []:
        q = str(it.get("pergunta") or "").strip()
        if q:
            sections.append((q, [_bold_line(it.get("sintese"), it.get("texto"), "")]))
    gaps = [str(g).strip() for g in data.get("lacunas") or [] if str(g).strip()]
    sections.append(("O que o corpus não cobre", [f"- {_cap(g)}" for g in gaps]))
    return "\n\n".join(f"### {name}\n" + "\n".join(x for x in lines if x) for name, lines in sections if any(lines))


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
        out.append("TRECHOS DO CORPUS SOBRE A RELAÇÃO: nenhum. Nenhum parágrafo das obras lidas reúne os conceitos: "
                   "a RELAÇÃO É INFERIDA dos trechos sobre cada conceito (siga a regra 7).")
    else:
        out.append(f"TRECHOS DO CORPUS SOBRE A RELAÇÃO (os conceitos juntos):\n{excerpts}")
    if questions:
        out.append(questions)
    return "\n\n".join(out)


TABELAS_SYSTEM = """Você é pesquisador sênior da Conscienciologia, especialista na obra de Waldo Vieira.
Sua tarefa é COTEJAR os conceitos informados em TABELAS COMPARATIVAS, com base apenas no material fornecido (compreensão de cada conceito e trechos do corpus).

Entregue de 3 a 5 tabelas, cada uma sobre um aspecto diferente. Escolha entre:
- Natureza e definição (o que é, em que campo se situa)
- Características e função (traços definidores, para que serve)
- Contextos de aplicação (onde e como se manifesta ou se pratica)
- Semelhanças e diferenças (pontos em comum e o que os separa)
- Articulação (como um se liga ao outro: decorre, condiciona, complementa, opõe, parte e todo)

"""
_TABELAS_REGRAS = """Regras:
- Cada tabela tem de 3 a 6 linhas (critérios). Cada linha traz uma célula por conceito, na ORDEM dos conceitos informados.
- Célula = frase curta e objetiva (até ~25 palavras), em português culto, sem repetir o nome do conceito nem o critério.
- Só afirme o que o material sustenta, sem inverter polaridades nem atribuir a um conceito o que se afirma sobre sua ausência, vácuo ou negação. Sem base para uma célula, escreva exatamente "—".
- Critérios com nomes curtos (1 a 4 palavras). Sem marcadores 【...】; não invente obras, citações nem números.
- Omita uma tabela inteira se não houver base para ela."""
TABELAS_SYSTEM += _TABELAS_REGRAS

# 1.6.003: com os blocos, a tabela «lado a lado» (definição, características e relações) sai montada pelo código; a IA
# escreve só a comparação
TABELAS_COMPARA_SYSTEM = """Você é pesquisador sênior da Conscienciologia, especialista na obra de Waldo Vieira.
A tabela que põe os conceitos lado a lado (definição, características e relações de cada um) já foi montada a partir dos blocos. Sua tarefa é só a COMPARAÇÃO, com base apenas no material fornecido (o núcleo dos blocos de cada conceito e os trechos do corpus em que aparecem juntos).

Entregue de 1 a 3 tabelas, cada uma sobre um aspecto diferente. Escolha entre:
- Semelhanças e diferenças (pontos em comum e o que os separa)
- Articulação (como um se liga ao outro: decorre, condiciona, complementa, opõe, parte e todo)
- Contextos de aplicação (onde e como se manifestam ou se praticam, só se o material mostrar)
Não repita a definição, as características nem as relações de cada conceito: elas já estão na tabela lado a lado.

""" + _TABELAS_REGRAS

TABELAS_CITE = """CITAÇÕES: ao fim de cada célula sustentada por um trecho numerado, acrescente o número entre colchetes, ex.:
"Ética multidimensional aplicada [T4]". Use SOMENTE os T# presentes no material (trechos ou compreensões); nunca invente."""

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


def tabelas_user(parts: list[str], per_part: dict[str, str], relation: str, excerpts: str) -> str:
    out = ["CONCEITOS (nesta ordem, uma célula por conceito em cada linha): " + " | ".join(parts)]
    for p in parts:
        if per_part.get(p):
            out.append(f"COMPREENSÃO DE «{p}»:\n{per_part[p]}")
    if relation:
        out.append(f"RELAÇÃO ENTRE OS CONCEITOS (já redigida):\n{relation}")
    if excerpts:
        out.append(f"TRECHOS DO CORPUS COM OS CONCEITOS JUNTOS:\n{excerpts}")
    return "\n\n".join(out)
