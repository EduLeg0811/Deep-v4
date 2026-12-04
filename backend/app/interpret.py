"""Leitura da consulta pela IA, na porteira: o que a pessoa quer estudar, num plano de campos fixos.

«interação recin-recéxis» não são três conceitos: «interação» diz o tipo de relação que se quer estudar entre recin e
recéxis. As formas de pedir não têm fim (relação, contraponto, um conceito visto por uma área ou num contexto, uma
pergunta…), mas o que a pesquisa faz com elas é pouco: quais conceitos buscar e como (um só, ou os parágrafos que
os reúnem), mais o foco, que segue com a pesquisa. A IA (Luna, em JSON) lê a consulta; o código confere cada conceito
no Thesaurus e na própria consulta e decide a busca. Qualquer falha devolve None: a porteira segue como antes.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from . import mainserver as ms
from .config import MAX_QUERY_LENGTH, role_model
from .textutil import is_boolean, norm

log = logging.getLogger("deepresearch.interpret")

MODEL, EFFORT = role_model({}, "leitura")
DEADLINE = 20.0  # s: a porteira não espera a leitura além disso
MAX_CONCEPTS = 6
MAX_QUESTION_CONCEPTS = 4
MAX_QUESTIONS = 4

KINDS = ("conceito", "relacao", "contraponto", "area", "contexto", "pergunta")
# estes tipos, num conceito só, ganham o card «Foco da pesquisa» (research.focus_job), que busca com os termos do foco
FOCUS_KINDS = ("area", "contexto", "pergunta")
MAX_FOCUS_TERMS = 8
# com dois conceitos ou mais, estes tipos buscam os parágrafos que os reúnem (a relação entre eles)
JOINT_KINDS = ("relacao", "contraponto", "contexto", "pergunta")

SYSTEM = """Você interpreta a consulta digitada numa pesquisa sobre a Conscienciologia (obra de Waldo Vieira e demais autores), antes da busca no corpus. Diga o que a pessoa quer estudar e quais conceitos a busca deve procurar.

Tipos de consulta:
- conceito: um conceito só, mesmo com várias palavras ou com hífen («recin», «dupla evolutiva», «público-alvo», «personalidade antigargalo»). Um conceito determinado por outro com «de», «do» ou «da» também é um conceito só («comunex de paraprocedência», «código pessoal de cosmoética»).
- relacao: como dois ou mais conceitos se ligam. Pode vir com a moldura que a Enciclopédia usa nos títulos seguida do par com hífen («interação recin-recéxis», «binômio admiração-discordância»), ou numa frase («relação entre tenepes e ofiex», «tenepes e ofiex»).
- contraponto: o que distingue ou opõe conceitos («recin × recéxis», «diferença entre tenepes e ofiex», «assistência versus assistencialismo»).
- area: um conceito visto por uma área do saber ou especialidade («recin segundo a Psicologia», «a tenepes na Experimentologia»).
- contexto: um conceito numa situação, fase ou grupo («recin na dupla evolutiva», «tenepes na terceira idade»).
- pergunta: uma pergunta ou pedido em frase livre («como começar a recin?», «por que a recéxis falha?»).

Molduras de relação usadas nos títulos da Enciclopédia, com o sentido de cada uma:
interação (influência mútua, nos dois sentidos); binômio (dupla complementar que atua junta); trinômio (três elementos que atuam juntos); sinergismo (efeito conjunto maior que a soma das partes); crescendo (progressão de um ao outro, nessa ordem); ciclo (retroalimentação entre os elementos); cotejo (comparação ponto a ponto); antagonismo (oposição); interrelação ou relação (ligação em geral); paradoxo (convivência de opostos).

Campos:
- tipo: um dos tipos acima.
- conceitos: os conceitos a buscar no corpus, na grafia da Conscienciologia, sem a moldura, sem a área e sem as palavras da pergunta. No contexto, o contexto entra como segundo conceito só se for, ele mesmo, um conceito da Conscienciologia («dupla evolutiva»); senão, vai em «recorte». Na área, a área vai em «recorte». Os verbos e as palavras comuns da pergunta (começar, falhar, falha, levar, funcionar) não são conceitos: o que se pergunta vai na intenção e nas perguntas («como começar a recin?» busca só Recin; «por que a recéxis falha?», só Recéxis). Prefira os nomes da lista CONCEITOS RECONHECIDOS quando servirem. Nunca acrescente um conceito que não está na consulta.
  Para cada menção plausível retorne {"termo": o nome, "papel": "alvo", "condicao", "fonte" ou "auxiliar"}. Só «alvo» será pesquisado como conceito. É alvo cada objeto independente sobre o qual se pede uma definição, análise ou comparação. Marque «condicao» para uma circunstância de uma subpergunta, «fonte» para livro, estudo ou documento consultado, «auxiliar» para palavras genéricas, critérios, resultados, acepções candidatas e identificadores. Preserve as condições e os demais detalhes nas perguntas, inclusive quando possam não ter resposta.
  «Qual a diferença entre dois estados e a hipnose permite passar de um a outro?» pesquisa os dois estados, com hipnose como condição. «Como o tratado de autopesquisa define a prática e que resultado sua obra atribui ao ensaio Z?» pesquisa Autopesquisa, com o tratado como fonte, e mantém as duas perguntas. «No verbete Código Pessoal de Cosmoética, qual o sentido de pessoal?» pesquisa Código Pessoal de Cosmoética, com «pessoal» como auxiliar. «Compare o Código Pessoal de Cosmoética com a Cosmoética como um todo» pesquisa os dois.
  Resolva referências como «a prática», «a técnica», «o processo» ou «o fenômeno» pelo antecedente técnico da consulta. Se o único antecedente estiver no título da obra usada como fonte, preserve separadamente o tema da obra como alvo. Prefira o termo técnico escrito por inteiro a uma palavra genérica contida nele.
  Quando a pergunta nomeia os membros da categoria que quer examinar, trate o rótulo geral como auxiliar, salvo se a própria categoria também for objeto de uma pergunta. Por exemplo, «Como a organização se distingue dos seus órgãos, conselho e diretoria?» tem três alvos: organização, conselho e diretoria.
- moldura: a palavra da consulta que diz o tipo de relação ou de contraponto («interação», «diferença»); vazio se não houver.
- sentido: o que a moldura pede, em poucas palavras («influência mútua, nos dois sentidos»); vazio se não houver moldura.
- recorte: a área ou o contexto; vazio se não houver.
- intencao: uma frase curta, começando por verbo no infinitivo, que diz o que estudar («Estudar como a recin e a recéxis se influenciam mutuamente.»).
- perguntas: enumere os pedidos na ordem em que aparecem. Para cada um use {"texto": a pergunta, "alvos": os nomes dos conceitos que precisam ser pesquisados para respondê-la}. Inclua todos os alvos explícitos. Quando houver referência a uma pergunta anterior, repita no campo alvos os conceitos retomados. Agrupe apenas pedidos que dependam dos mesmos conceitos. Preserve recortes, condições e identificadores explícitos. Não acrescente perguntas.
- termos_foco: na área, no contexto e na pergunta, 3 a 8 palavras ou expressões curtas que um parágrafo do corpus usaria ao tratar do foco, além do conceito: a própria palavra do recorte, flexões e vizinhas de sentido (área Psicologia: «psicologia», «psicológico», «psique»; terceira idade: «terceira idade», «idoso», «velhice», «maturidade»; «por que a recéxis falha?»: «fracasso», «falha», «insucesso», «malogro»). Lista vazia nos demais tipos.
- sugestoes: quando a consulta for uma pergunta, frase maior ou descrição em linguagem comum (mesmo sem citar termos técnicos exatos, ex.: «lembrar de vidas passadas de repente» → Retrocognição; «evitar ser afetado por energias negativas no trabalho» → Autodefesa Energética + Assédio Interconsciencial, Estado Vibracional), ofereça de 2 a 3 caminhos concretos de busca no corpus da Conscienciologia. Cada sugestão tem: «titulo» (rótulo curto e claro), «conceitos» (1 a 3 termos técnicos reais da Conscienciologia — aqui PODE traduzir a descrição do usuário para o vocabulário técnico do corpus), «modo» ("single" para 1 conceito ou "relation" para cruzar 2–3 conceitos) e «motivo» (1 frase curta dizendo por que esse caminho responde ao que o usuário pediu). Em relações simples com termos já explícitos, pode deixar vazio ou sugerir 1 ângulo complementar.

Regras: português culto; nomes de conceito com inicial maiúscula; sem preâmbulos."""

_TEXT = {"type": "string"}
SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False,
    "required": ["tipo", "conceitos", "moldura", "sentido", "recorte", "intencao", "perguntas", "termos_foco", "sugestoes"],
    "properties": {
        "tipo": {"type": "string", "enum": list(KINDS)},
        "conceitos": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                     "required": ["termo", "papel"], "properties": {"termo": _TEXT,
                     "papel": {"type": "string", "enum": ["alvo", "condicao", "fonte", "auxiliar"]}}}},
        "moldura": _TEXT, "sentido": _TEXT, "recorte": _TEXT, "intencao": _TEXT,
        "perguntas": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                      "required": ["texto", "alvos"],
                      "properties": {"texto": _TEXT, "alvos": {"type": "array", "items": _TEXT}}}},
        "termos_foco": {"type": "array", "items": _TEXT},
        "sugestoes": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                      "required": ["titulo", "conceitos", "modo", "motivo"],
                      "properties": {"titulo": _TEXT, "conceitos": {"type": "array", "items": _TEXT},
                                     "modo": {"type": "string", "enum": ["single", "relation"]}, "motivo": _TEXT}}},
    },
}

_PAIR = re.compile(r"\w[-–—×]\w|\s[×x+]\s", re.I)  # «recin-recéxis», «recin × recéxis»
_WORD = re.compile(r"[^\W\d_]+")
_ARTICLE = re.compile(r"\bverbetes?\s+", re.I)
_COMPARISON = re.compile(r"\b(?:compar\w*|contrast\w*|diferen\w*|difer\w*|distingu\w*|distin\w*|versus)\b", re.I)


def _thesaurus():
    from .thesaurus import service

    th = service.current()
    return th if len(th) else None


def wants(term: str) -> bool:
    """A consulta pede leitura: várias palavras, um par com hífen ou ×, ou uma pergunta; e a frase inteira não é,
    ela mesma, um termo do Thesaurus («Público-Alvo», «Interação Disciplina-Autopesquisa»)."""
    raw = (term or "").strip()
    if not raw or len(raw) > MAX_QUERY_LENGTH or is_boolean(raw):
        return False
    if len(raw.split()) < 2 and not _PAIR.search(raw) and "?" not in raw:
        return False
    try:
        from .thesaurus.text import normalize_for_match

        th = _thesaurus()
        return not (th and th.resolve(normalize_for_match(raw)))
    except Exception:  # noqa: BLE001  (sem Thesaurus, a IA lê assim mesmo)
        return True


def heads(term: str) -> list[str]:
    """Os termos do Thesaurus escritos na consulta, na grafia dele (a IA prefere estes nomes). Atenção: vêm também
    palavras comuns que são título de algum registro («Começo», «Falha», «Segundo», «Interação»); nem a origem no
    Thesaurus nem o glossário as separam dos conceitos (Recéxis e Lucidez têm a mesma origem), então quem decide o
    que é conceito é a leitura da IA, não esta lista."""
    try:
        from .thesaurus.expand import find_concepts

        th = _thesaurus()
        if not th:
            return []
        found, _free = find_concepts(term, th)
        return [th.terms[h]["term"] if h in th.terms else h for h in found]
    except Exception:  # noqa: BLE001
        log.warning("Termos do Thesaurus indisponíveis para a leitura de %r", term, exc_info=True)
        return []


def _named_articles(query: str) -> list[str]:
    """Resolva o maior título reconhecido imediatamente após a referência a um verbete."""
    from .thesaurus.text import normalize_for_match

    markers = list(_ARTICLE.finditer(query))
    th = _thesaurus() if markers else None
    if not th:
        return []
    found = []
    for marker in markers:
        words = normalize_for_match(re.split(r"[,;:.?!]", query[marker.end():], maxsplit=1)[0]).split()
        for size in range(min(th.max_words, len(words)), 0, -1):
            key = " ".join(words[:size])
            if key in th.terms:
                found.append(th.terms[key]["term"])
                break
    return list(dict.fromkeys(found))


def read(term: str, model: str = MODEL, effort: str = EFFORT) -> dict[str, Any] | None:
    """A resposta da IA, como veio (sem conferir); None se falhar."""
    known = heads(term)
    user = f"CONSULTA: {term.strip()}"
    if known:
        user += "\nCONCEITOS RECONHECIDOS NA CONSULTA (Thesaurus): " + ", ".join(known)
    try:
        text = ms.llm(SYSTEM, user, model=model, effort=effort, verbosity="low", response_schema=SCHEMA,
                      hedge_after=6)
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        log.warning("Leitura da consulta %r indisponível", term, exc_info=True)
        return None


def _canonical(concept: str) -> str:
    """O nome do conceito na grafia do Thesaurus; sem entrada, como a IA escreveu (com inicial maiúscula)."""
    c = re.sub(r"\s+", " ", concept or "").strip(" .,;:«»\"'")
    try:
        from .thesaurus.text import normalize_for_match

        th = _thesaurus()
        h = th.resolve(normalize_for_match(c)) or th.resolve_expansion(normalize_for_match(c)) if th else None
        if h and h in th.terms:
            return th.terms[h]["term"]
    except Exception:  # noqa: BLE001
        pass
    return c[:1].upper() + c[1:]


def _anchored(concept: str, typed: str, known: list[str]) -> bool:
    """O conceito está na consulta: é um dos termos do Thesaurus escritos nela, ou cada palavra dele começa como uma
    palavra digitada (tolera a grafia e a flexão: «recex» ~ «Recéxis»). Barra o conceito que a IA acrescentou."""
    if norm(concept) in {norm(k) for k in known}:
        return True
    from .thesaurus.text import is_stopword

    typed_words = [norm(w) for w in _WORD.findall(typed)]
    words = [norm(w) for w in _WORD.findall(concept) if len(w) > 2 and not is_stopword(norm(w))]

    def near(a: str, b: str) -> bool:
        n = min(4, len(a), len(b))
        return a == b or (n >= 4 and a[:n] == b[:n])

    return bool(words) and all(any(near(w, t) for t in typed_words) for w in words)


def _glued(intent: str, typed: str, concepts: list[str]) -> list[str]:
    """Os conceitos da área que a intenção cita, que a conferência não aceitou e que estão escritos colados a outra
    palavra da consulta, no começo ou no fim dela («interaçãorecin - recéxis» → Recin)."""
    have = {norm(c) for c in concepts}
    tokens = [norm(w) for w in _WORD.findall(typed)]
    out = []
    for h in heads(intent):
        k = norm(h).replace(" ", "")
        if norm(h) in have or len(k) < 4:
            continue
        if any(t != k and (t.startswith(k) or t.endswith(k)) for t in tokens):
            out.append(h)
            have.add(norm(h))
    return out


def _focus_terms(terms: Any, concepts: list[str]) -> list[str]:
    """As formas do foco que a busca soma ao conceito: curtas, sem repetir o conceito nem umas às outras."""
    out: list[str] = []
    skip = {norm(c) for c in concepts}
    for t in terms or []:
        t = _clean(t, 40).strip(" .,;:«»\"'").lower()
        if t and len(t) > 2 and len(t.split()) <= 3 and norm(t) not in skip and norm(t) not in {norm(x) for x in out}:
            out.append(t)
    return out[:MAX_FOCUS_TERMS]


def _in_thesaurus(concept: str) -> str | None:
    """Resolve um conceito sugerido pela IA no Thesaurus do corpus; None se não existir nele (evita alucinação)."""
    c = re.sub(r"\s+", " ", concept or "").strip(" .,;:«»\"'")
    if not c:
        return None
    try:
        from .thesaurus.text import normalize_for_match

        th = _thesaurus()
        if not th:
            return None
        h = th.resolve(normalize_for_match(c)) or th.resolve_expansion(normalize_for_match(c))
        if h and h in th.terms:
            return th.terms[h]["term"]
    except Exception:  # noqa: BLE001
        return None
    return None


def _clean_suggestions(raw: Any) -> list[dict[str, Any]]:
    """Valida as sugestões de busca da leitura profunda: só entram termos reais do Thesaurus."""
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        cs: list[str] = []
        for c in item.get("conceitos") or []:
            resolved = _in_thesaurus(str(c))
            if resolved and norm(resolved) not in {norm(x) for x in cs}:
                cs.append(resolved)
        cs = cs[:3]
        if not cs:
            continue
        modo = "relation" if len(cs) >= 2 and item.get("modo") == "relation" else "single"
        if modo == "single":
            cs = cs[:1]
        key = (modo, tuple(norm(x) for x in cs))
        if key in seen:
            continue
        seen.add(key)
        titulo = _clean(item.get("titulo"), 80) or (" + ".join(cs) if modo == "relation" else cs[0])
        motivo = _clean(item.get("motivo"), 220)
        out.append({"titulo": titulo, "conceitos": cs, "modo": modo, "motivo": motivo})
        if len(out) >= 3:
            break
    return out


def _clean(text: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def question_groups(plan: dict[str, Any]) -> list[tuple[str, ...]]:
    """Grupos de recuperação distintos do alvo único ou da comparação global."""
    concepts = plan.get("conceitos") or []
    full = frozenset(concepts)
    groups = list(dict.fromkeys(tuple(part for part in concepts if part in row["alvos"])
                                for row in (plan.get("escopos") or {}).values() if row["alvos"]))
    groups = [group for group in groups if group]
    return groups if any(frozenset(group) != full for group in groups) else []


def scoped_only(plan: dict[str, Any]) -> bool:
    groups = question_groups(plan)
    return bool(groups) and plan.get("tipo") not in ("relacao", "contraponto") and tuple(plan["conceitos"]) not in groups


def plan(data: dict[str, Any] | None, typed: str, cohesion: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """O plano conferido: os conceitos que estão na consulta, na grafia do Thesaurus, e a busca que eles pedem
    (`term`, `mode`). None quando não muda nada (um conceito só, igual ao digitado), quando o corpus usa a frase como
    locução (`cohesion`) ou quando nenhum conceito se sustenta."""
    if not data:
        return None
    if cohesion and cohesion.get("kind") == "locution" and not cohesion.get("borderline"):
        return None  # o corpus diz que a frase é uma unidade («livro dos credores»)
    kind = data.get("tipo") if data.get("tipo") in KINDS else "conceito"
    known = heads(typed)
    articles = _named_articles(typed)
    concepts: list[str] = []
    scoped_out: set[str] = set()
    for c in data.get("conceitos") or []:
        if isinstance(c, dict):
            name = str(c.get("termo") or "")
            if c.get("papel") != "alvo":
                scoped_out.add(norm(_canonical(name)))
                continue
            c = name
        name = _canonical(str(c))
        if name and _anchored(str(c), typed, known) and norm(name) not in {norm(x) for x in concepts}:
            concepts.append(name)
    glued = [c for c in _glued(_clean(data.get("intencao"), 300), typed, concepts) if norm(c) not in scoped_out]
    if glued:  # citado na intenção e escrito colado na consulta («interaçãorecin»): volta, na ordem digitada
        flat = norm(typed).replace(" ", "")

        def at(c: str) -> int:
            i = flat.find(norm(c).replace(" ", "")[:5])
            return i if i >= 0 else len(flat)

        concepts = sorted(concepts + glued, key=at)
    raw_questions = data.get("perguntas") or []
    named_only = False
    if articles and raw_questions:
        if len(articles) == 1 and not _COMPARISON.search(norm(typed)):
            concepts = articles
            kind = "pergunta"
            named_only = True
        else:
            concepts = list(dict.fromkeys([*articles, *concepts]))
    questions: list[str] = []
    requested: dict[str, list[str]] = {}
    dropped_questions: list[str] = []
    for raw in raw_questions:
        question = _clean(raw.get("texto") if isinstance(raw, dict) else raw, MAX_QUERY_LENGTH)
        if not question or question in questions:
            continue
        if len(questions) >= MAX_QUESTIONS:
            dropped_questions.append(question)
            continue
        questions.append(question)
        if isinstance(raw, dict):
            local = []
            if not named_only:
                for name in raw.get("alvos") or []:
                    name = _canonical(name)
                    if name and norm(name) not in scoped_out and _anchored(name, typed, known):
                        if name not in local:
                            local.append(name)
                        if name not in concepts:
                            concepts.append(name)
            requested[f"q{len(questions)}"] = local or (articles if named_only else [])
    available = []
    # Uma alocação em rodadas reserva lugar para as perguntas do fim da consulta.
    groups = [names[:MAX_QUESTION_CONCEPTS] for names in requested.values()]
    priority = [group[i] for i in range(MAX_QUESTION_CONCEPTS) for group in groups if i < len(group)]
    for name in dict.fromkeys([*priority, *concepts]):
        if len(available) < MAX_CONCEPTS and len(" e ".join([*available, name])) <= MAX_QUERY_LENGTH:
            available.append(name)
    omitted = [name for name in concepts if name not in available]
    concepts = [name for name in concepts if name in available]
    suggestions = _clean_suggestions(data.get("sugestoes"))
    translated = False
    if not concepts:
        if not suggestions:
            return None
        top = suggestions[0]
        concepts = list(top["conceitos"])
        translated = True
        mode = "relation" if len(concepts) >= 2 and top["modo"] == "relation" else "single"
    else:
        mode = "relation" if len(concepts) >= 2 and kind in JOINT_KINDS else "single"
    term = " e ".join(concepts) if mode == "relation" else concepts[0]
    if not translated and kind == "conceito" and (len(concepts) > 1 or norm(term) == norm(typed)):
        return None  # um conceito só, como digitado; ou a IA o dividiu em palavras (a coesão decide, como antes)
    active = concepts if mode == "relation" else concepts[:1]
    scopes = {}
    for key, names in requested.items():
        use = [name for name in names[:MAX_QUESTION_CONCEPTS] if name in active]
        missing = [name for name in names if name not in use]
        if use or missing:
            scopes[key] = {"alvos": use, "omitidos": missing}
    return {
        "tipo": kind, "conceitos": active,
        "moldura": _clean(data.get("moldura"), 60), "sentido": _clean(data.get("sentido"), 200),
        "recorte": _clean(data.get("recorte"), 120), "intencao": _clean(data.get("intencao"), 300),
        "perguntas": questions,
        **({"escopos": scopes} if scopes else {}),
        **({"alvosOmitidos": omitted} if omitted else {}),
        **({"perguntasOmitidas": dropped_questions} if dropped_questions else {}),
        **({"sugestoes": suggestions} if suggestions else {}),
        **({"translated": True} if translated else {}),
        "termos_foco": _focus_terms(data.get("termos_foco"), concepts) if kind in FOCUS_KINDS else [],
        "term": term, "mode": mode,
    }


TOGETHER_FEW = 5  # na relação, abaixo de tantos parágrafos com os conceitos juntos a porteira avisa


def together(concepts: list[str], sources: list[str]) -> int | None:
    """Parágrafos com todos os conceitos (com variações) nas obras dadas (vazio = todas): a base da relação, mostrada
    na porteira. None se a contagem falhar."""
    from . import compound

    try:
        q = " & ".join(compound._piece(c, prefix=True) for c in concepts)
        ids = list(sources) or compound._all_ids()
        with ms.ContextPool(max_workers=16) as ex:
            return sum(ex.map(lambda sid: compound.count(q, sid), ids))
    except Exception:  # noqa: BLE001
        log.warning("Contagem da relação %r indisponível", concepts, exc_info=True)
        return None
