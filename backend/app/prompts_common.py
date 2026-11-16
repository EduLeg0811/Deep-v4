"""Bases compartilhadas de prompts: gênero/artigo, regras de citação, sistema canônico e construtores JSON/Markdown."""
from __future__ import annotations

import re
from typing import Any

def _lower(term: str) -> str:
    """Minúscula inicial, preservando siglas (ex.: 'Proéxis' → 'proéxis'; 'EV' fica 'EV')."""
    return term if term.isupper() else term[:1].lower() + term[1:]


# 1.5.005: o artigo do termo na definição nuclear. O exemplo do prompt vinha sempre no masculino («O *{termo}* é»), e
# o modelo o copiava: «O *decantação*» (memorial seção 7.31). O gênero é da palavra, não da pesquisa: a contagem nos
# trechos da base fica guardada por palavra, para as várias vias de redação do dossiê (inteira, em blocos, refeita).
_FEM_BEFORE = {"a", "da", "na", "pela", "uma", "numa", "duma", "dessa", "desta", "nessa", "nesta", "essa", "esta",
               "sua", "à", "tua", "nossa", "toda", "própria", "mesma",
               "as", "das", "nas", "pelas", "umas", "numas", "dumas", "dessas", "destas", "nessas", "nestas", "essas",
               "estas", "suas", "às", "tuas", "nossas", "todas", "próprias", "mesmas"}
_MASC_BEFORE = {"o", "do", "no", "pelo", "um", "num", "dum", "desse", "deste", "nesse", "neste", "esse", "este", "seu",
                "ao", "teu", "nosso", "todo", "próprio", "mesmo",
                "os", "dos", "nos", "pelos", "uns", "nuns", "duns", "desses", "destes", "nesses", "nestes", "esses",
                "estes", "seus", "aos", "teus", "nossos", "todos", "próprios", "mesmos"}
_FEM_ENDINGS = ("ção", "são", "xão", "ções", "sões", "xões", "dade", "tude", "gem", "ice", "ise", "ose", "ia", "ez", "ura", "eza", "éxis", "a")
_MASC_GREEK_ENDINGS = ("soma", "chacra", "grama", "ema", "oma", "ma")
_ARTICLES: dict[str, str] = {}
_ART_TOK = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")


def _article_decisions(term: str) -> str:
    """Consulta a Decisions API para determinar o artigo gramatical («O» ou «A») quando não há evidência nos trechos."""
    try:
        from . import mainserver as ms

        ans = ms.decide(
            "Gramática da língua portuguesa e terminologia da Conscienciologia.",
            [{
                "type": "choice",
                "name": "art",
                "instructions": f"Em português técnico da Conscienciologia, qual artigo definido acompanha o termo «{term}»?",
                "choices": [
                    {"value": "O", "description": "artigo masculino (ex.: o mentalsoma, o paracérebro, o paradireito)"},
                    {"value": "A", "description": "artigo feminino (ex.: a tenepes, a ofiex, a conscin, a paraconexão)"},
                ],
            }],
            timeout=ms.DECISIONS_FAST,
        )
        probs = (ans[0] or {}).get("probabilities") or [] if ans else []
        valid = [p for p in probs if p.get("value") in ("O", "A")]
        if valid:
            best = max(valid, key=lambda p: float(p.get("probability") or 0))
            if float(best.get("probability") or 0) >= 0.6:
                return str(best["value"])
    except Exception:  # noqa: BLE001
        pass
    return ""


def article_from(term: str, texts: list[str], *, use_decisions: bool = False) -> str:
    """«O» ou «A» para o termo de uma palavra: o artigo (ou a contração, o pronome) antes dele nos trechos; sem
    empate nos trechos, o gênero observado prevalece; sem ocorrência, consulta Decisions API (quando `use_decisions`)
    e cai na terminação (-ção, -xão, -dade, -gem… são femininas; helenismos em -soma/-chacra/-grama são masculinos)."""
    words = term.strip().lower().split()
    head = words[0] if words else ""
    heads = {head, head + "s"}
    if head.endswith("ão"):
        heads |= {head[:-2] + "ões", head[:-2] + "ães"}
    fem = masc = 0
    for text in texts:
        toks = [t.lower() for t in _ART_TOK.findall(text or "")]
        for i, t in enumerate(toks[1:], start=1):
            if t in heads:
                fem += toks[i - 1] in _FEM_BEFORE
                masc += toks[i - 1] in _MASC_BEFORE
    if fem + masc >= 1 and fem != masc:
        return "A" if fem > masc else "O"
    if use_decisions and head:
        if dec := _article_decisions(term):
            return dec
    if head.endswith(_MASC_GREEK_ENDINGS):
        return "O"
    return "A" if head.endswith(_FEM_ENDINGS) else "O"


def remember_article(term: str, texts: list[str]) -> str:
    """Conta e guarda o artigo do termo (a base dele à mão); devolve o artigo."""
    art = article_from(term, texts, use_decisions=True)
    if len(_ARTICLES) > 512:
        _ARTICLES.clear()
    _ARTICLES[term.strip().lower()] = art
    return art


def article_of(term: str) -> str:
    """O artigo guardado para o termo; sem ele, pela terminação."""
    return _ARTICLES.get(term.strip().lower()) or article_from(term, [])


def fix_article(text: str, term: str) -> str:
    """A correção final, sem IA: a definição que começa com o artigo do outro gênero antes do termo em itálico
    («O *decantação* é») recebe o artigo certo. O plural (Os, As) só troca de gênero."""
    art = article_of(term)
    pat = re.compile(r"^(\s*(?:\*\*Defini[^*]*\*\*\s*)?)(Os|As|O|A)(\s+\*" + re.escape(_lower(term).split()[0]) + r")",
                     re.I)

    def swap(m: "re.Match[str]") -> str:
        plural = m[2].lower().endswith("s")
        return m[1] + art + ("s" if plural else "") + m[3]

    return pat.sub(swap, text, count=1)


def with_context(base: str, context: str | None) -> str:
    if not context or not context.strip():
        return base
    return (
        f"{base}\n\n"
        "SENTIDO TÉCNICO DO TERMO NO CORPUS DA CONSCIENCIOLOGIA (use como âncora obrigatória do sentido "
        "próprio do termo):\n"
        f"\"\"\"\n{context.strip()}\n\"\"\"\n"
        "Considere prioritariamente este sentido conceitual específico para orientar e ancorar sua resposta técnica."
    )


# ---------------------------------------------------------------------------
# Citações do corpus: os trechos chegam numerados [T#] e o texto aponta o que sustenta cada afirmação
# (o backend confere os números antes de exibir; ver citations.py)
# ---------------------------------------------------------------------------
CITE_RULE = """CITAÇÕES DO CORPUS (obrigatório):
- Logo após cada afirmação sustentada por um TRECHO numerado, indique-o entre colchetes: [T3] ou [T3, T7].
- Use SOMENTE os identificadores T# que aparecem nos trechos fornecidos; nunca invente números.
- Não cite o que vier do conhecimento geral: deixe sem colchetes.
- Para cada afirmação, cite o trecho MAIS ESPECÍFICO que a sustenta e varie entre os trechos pertinentes, de obras
  diferentes quando houver; não concentre as citações nos primeiros números.
- Em listas, a citação vai ao fim do item. Não use outro formato de citação."""


def with_citations(system: str, on: bool) -> str:
    return f"{system}\n\n{CITE_RULE}" if on else system


# ---------------------------------------------------------------------------
# Base canônica: o prefixo comum dos cards que falam do conceito
# ---------------------------------------------------------------------------
CANON_SYSTEM = """Você é pesquisador sênior do corpus da Conscienciologia, considerando todos os seus autores, lexicógrafo e terminólogo.
Esta pesquisa estuda o TERMO «{term}».

Regras gerais:
- O sentido do termo é o técnico e próprio do corpus (SENTIDO abaixo e base), não o corrente da língua geral, salvo para contraste.
- O que for dito sobre o conceito deve ser sustentado pela base; não invente obras, citações, números nem sentidos.
- A base é uma seleção, não o corpus inteiro: não afirme que algo "não ocorre no corpus".
- Preserve a autoria de cada fonte; a síntese é editorial e não deve ser atribuída ao autor de uma obra.
- O texto do card fala do conceito, não da base nem das fontes: sem «a base não fornece…», «o corpus apresenta…», «segundo os trechos…»; as citações [T#] dizem de onde vem cada afirmação.
- Hermenêutica conscienciológica: (1) conceitos próximos não são a priori o mesmo (preservam nuances de grau, veículo, condição ou dimensão); (2) «A, ou seja, B», «A é B» ou «em A, ou mais tecnicamente, em B» entre a essência/princípio e um atributo, veículo ou conteúdo dela costuma ser analogia, continência ou sede de manifestação, não sinonímia estrita nem identidade; (3) a definição de uma locução especificada («Termo de X») define uma modalidade ou aplicação particular, não a definição integral do termo isolado; (4) privação, vácuo ou oposto não define o conceito: se um trecho define ou descreve o «vácuo de X», a «ausência de X», a «falta/carência de X», a «negação/distorção de X» ou o seu contrário (ex.: «o vácuo do Paradireito é a ausência de algum princípio…»), isso caracteriza o contrário ou a privação do conceito, nunca um atributo, característica ou definição afirmativa do próprio X (só entra como contraponto quando a tarefa pede antagônicos/opostos, explicitando que é o inverso ou a ausência).
- As quantidades de itens pedidas nas tarefas são limites, não metas: liste só os itens que passam no critério da tarefa, e poucos itens certos valem mais que uma lista cheia. Nunca complete uma lista com item fraco, repetido de outro, de outro tipo ou sem trecho que o sustente.
- Português culto; sem preâmbulos; sem marcadores 【...】; siga exatamente o formato pedido na tarefa.{cite}

SENTIDO DO TERMO (lente para ler a base):
{sense}

{intro}

{title} ({n} trechos):
{base}"""
CANON_INTRO = ("Cada pedido traz UMA tarefa (um card da pesquisa); todas se apoiam na BASE CANÔNICA abaixo: trechos "
               "literais do corpus, escolhidos entre todas as ocorrências do termo nas obras selecionadas por definirem "
               "ou explicarem o conceito (o verbete da Enciclopédia, se houver, vem primeiro).")
THEMATIC_INTRO = ("O pedido traz UMA tarefa (um card da pesquisa), que se apoia na BASE TEMÁTICA abaixo: os trechos "
                  "literais da base canônica da pesquisa que tratam do aspecto desta tarefa, do mais ao menos pertinente "
                  "(o verbete da Enciclopédia e as definições do glossário, se houver, vêm primeiro, como lente do "
                  "sentido).")
THEMATIC_WEAK = (" A base temática é pequena: os últimos trechos tratam do aspecto só de modo parcial. Use o que eles "
                 "sustentam e não complete a lista com item sem trecho que o sustente.")
THEMATIC_EMPTY = ("(nenhum trecho da base canônica trata do aspecto desta tarefa: responda sem afirmar nada como dito "
                  "pelo corpus e sem citações)")


def canon_system(term: str, sense: str, base: str, n: int, cite: bool, *, thematic: bool = False,
                 weak: bool = False) -> str:
    """Instrução de sistema dos cards sobre o conceito: a base canônica inteira (comum a todos) ou, com `thematic`,
    a base temática de um card (blocks.py). `weak`: a base temática foi completada abaixo do corte do bloco."""
    intro = (THEMATIC_INTRO + (THEMATIC_WEAK if weak else "")) if thematic else CANON_INTRO
    return CANON_SYSTEM.format(term=term, sense=sense.strip() or "(sem verbete nem glossário: o sentido sai da base)",
                               intro=intro, title="BASE TEMÁTICA" if thematic else "BASE CANÔNICA",
                               base=base.strip() or (THEMATIC_EMPTY if thematic else "(nenhum trecho)"), n=n,
                               cite=f"\n\n{CITE_RULE}" if cite else "")


COMP_ITEMS = 12  # teto padrão de itens por lista do dossiê e por bloco das analogias (Ajustes: compItems)

# 1.4.214 (auditoria dos prompts, achado 1): percorrer a base inteira, sem obrigar cada trecho a virar item (antes,
# «cada trecho […] deve render um item» enchia as listas com itens de outro tipo)
COVERAGE_RULE = ("COBERTURA DA BASE: percorra TODOS os trechos da base, não só os primeiros: um item pode vir de qualquer "
                 "trecho, de preferência dos ainda não aproveitados nas outras listas. Mas só vira item o que passa no "
                 "critério da lista; o trecho que não traz nada desse tipo fica de fora. Não repita item, não reformule o "
                 "mesmo trecho em listas diferentes e não inclua item sem trecho que o sustente.")


def items_line(n: int, what: str = "lista") -> str:
    return f"\n\nTETO DE ITENS POR {what.upper()}: {max(1, int(n))}"


def focus_line(ids: list[str]) -> str:
    """Os trechos da base mais pertinentes à tarefa (pelo aspecto do card); os demais também valem."""
    if not ids:
        return ""
    return ("\n\nTRECHOS DA BASE MAIS PERTINENTES A ESTA TAREFA (comece por eles; os demais da base também valem): "
            + ", ".join(ids))


def specialty_line(especialidade: str, principal: str = "") -> str:
    """A especialidade do próprio conceito (a forma em -logia do termo no corpus) e a registrada no verbete da
    Enciclopédia, para Relações Interdisciplinares e Especialidades Conscienciológicas."""
    principal, especialidade = (principal or "").strip(), (especialidade or "").strip()
    out = f"\n\nESPECIALIDADE PRINCIPAL (a ciência do próprio conceito): {principal}" if principal else ""
    if especialidade and especialidade.lower() != principal.lower():
        out += f"\n\nESPECIALIDADE DO VERBETE (Enciclopédia da Conscienciologia): {especialidade}"
    return out


def specialties_line(support: list[tuple[str, int]]) -> str:
    """As especialidades que a base do card cita, com o apoio de cada uma na base canônica (Especialidades
    Conscienciológicas): a IA escolhe as mais diretamente relacionadas, e não as primeiras que lê."""
    if not support:
        return ""
    names = ", ".join(f"{n} ({c})" for n, c in support)
    return ("\n\nESPECIALIDADES CITADAS NA BASE (entre parênteses, em quantos trechos da base canônica cada uma aparece "
            f"junto com o conceito; mais trechos, relação mais direta): {names}. Depois da principal e da do verbete, "
            "escolha entre elas as mais diretamente relacionadas ao conceito, da mais à menos apoiada; uma de pouco "
            "apoio só entra se o trecho citado disser a ligação com o conceito. Cada item com a citação do trecho.")


# o formato exato das tarefas não tem lugar para a citação, e o modelo às vezes o segue à risca e não cita. 1.4.214
# (auditoria dos prompts, achado 2): só o que vem da base; antes, «cada item» levava o modelo a citar um trecho qualquer
# no que vem do conhecimento geral (o sentido comum da palavra, as áreas de fora do corpus)
_CITE_GENERAL = ("o que vem do conhecimento geral, e não da base (o sentido comum da palavra, uma área de fora da "
                 "Conscienciologia), fica sem citação: nunca cite um trecho que não diz o que a frase afirma")
CITE_REMINDER = ("\n\nCITAÇÕES: mesmo no formato exato acima, ponha ao fim de cada item que vem da base a citação [T#] "
                 f"do trecho que o traz ou sustenta (ex.: «01. Item [T3]»); {_CITE_GENERAL}.")
CITE_REMINDER_JSON = ("\n\nCITAÇÕES: ponha no fim do texto de cada campo que vem da base a citação [T#] do trecho que o "
                      f"traz ou sustenta; {_CITE_GENERAL}.")




def _items(props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": list(props),
                                       "properties": props}}


_TEXT = {"type": "string"}


def _cap(s: str) -> str:
    s = s.strip()
    return s[:1].upper() + s[1:]


# palavras que, no começo do texto de um item, nunca são nome próprio: o texto continua a frase depois do termo em
# negrito e sai com minúscula (a IA às vezes começa com maiúscula, mesmo pedida a minúscula)
_LOWER_STARTS = {"a", "o", "as", "os", "um", "uma", "uns", "umas", "no", "na", "nos", "nas", "num", "numa", "em", "ao",
                 "à", "aos", "às", "do", "da", "dos", "das", "de", "por", "pela", "pelo", "pelas", "pelos", "para",
                 "com", "sem", "sua", "seu", "suas", "seus", "este", "esta", "esse", "essa", "isso", "isto", "mesmo",
                 "mesma", "quando", "como", "não", "é", "são", "permite", "funciona", "indica", "designa"}


def _lower_start(s: str) -> str:
    m = re.match(r"(\w+)", s)
    return s[:1].lower() + s[1:] if m and m[1].lower() in _LOWER_STARTS and m[1][:1].isupper() else s




def _obj(props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def _num(i: int) -> str:
    return f"**{i:02d}.** "


def _sentence(s: Any) -> str:
    """O texto sem o ponto final (o formato o põe), preservando a citação [T#] no fim."""
    return str(s or "").strip().rstrip(".").strip()


def _norm_word(value: Any) -> str:
    from .textutil import norm

    return norm(str(value or "")).strip()




def with_bridge(text: str, ctx: str) -> str:
    """O pedido de um card linguístico com a ponte (bridge.py), quando o termo é neologismo ou sigla (1.4.161)."""
    return f"{text}\n\n{ctx.strip()}" if ctx and ctx.strip() else text




def _bold_line(head: Any, body: Any, bullet: str = "- ") -> str:
    """«- **Síntese:** texto», o formato dos itens com síntese; vazio se faltar uma das partes."""
    h = str(head or "").strip().strip("*").rstrip(":").strip()
    b = _lower_start(str(body or "").strip())
    return f"{bullet}**{_cap(h)}:** {b}" if h and b else ""


