"""Prompts, esquemas JSON e renderização Markdown da etapa de Dossiê conceitual."""
from __future__ import annotations

import re
from typing import Any

from .prompts_common import (
    COMP_ITEMS,
    COVERAGE_RULE,
    _TEXT,
    _cap,
    _items,
    _lower,
    _lower_start,
    article_of,
    items_line,
)

DOSSIE_MAX_ITEMS = 8  # teto enxuto do Dossiê: síntese estrutural densa sem invadir a Sistematização

# ---------------------------------------------------------------------------
# Dossiê conceitual (etapa de síntese estrutural inicial)
# ---------------------------------------------------------------------------
DOSSIE_TASK = """TAREFA: DOSSIÊ CONCEITUAL
COMPREENDA PROFUNDAMENTE o termo a partir da base canônica e redija um dossiê conceitual rigoroso, denso e abrangente.

Método:
1. Percorra TODOS os trechos da base canônica (não apenas os primeiros) e aproveite ao máximo a riqueza conceitual deles, reunindo múltiplos [T#] complementares em cada item quando mais de um trecho sustentar ou detalhar o mesmo ponto.
2. Identifique o sentido próprio e técnico que o termo assume no corpus (não o sentido corrente da língua geral, salvo para contraste).
3. Sintetize com densidade informativa, sem inventar: tudo deve ser sustentado pelos trechos da base.
4. Ancoragem no Sentido canônico: quando o Sentido contiver verbete homônimo ou definição clássica da Enciclopédia/Glossário, a Definição nuclear do Dossiê deve dialogar com essa formulação, preservando rigorosamente o gênero próximo consagrado (ex.: se o verbete define como «veículo de manifestação», «qualidade íntima» ou «técnica aplicada», a Definição nuclear deve manter esse gênero próximo e desdobrar com densidade seus atributos essenciais). Priorize as definições literais DO TERMO. A definição de uma locução com o termo define uma aplicação particular dele: entra nas listas como modalidade ou contexto, sem tomar o lugar da definição geral do termo, que diz o que é comum a todas. Definições que se complementam somam-se numa só formulação.
5. Vá direto ao conteúdo: não narre as fontes («a definição de tal obra o situa…», «o corpus apresenta…», «é descrito como…»). As citações [T#] no fim de cada parágrafo ou item já dizem de onde vem cada afirmação.
6. Respeite a hermenêutica do corpus: «A, ou seja, B» ou «A é B» entre a essência e um atributo, veículo ou conteúdo dela é analogia, continência ou sede de manifestação, não sinonímia estrita. Explicite a relação substantiva que o trecho sustenta (contém, abriga, é sede de, produz). E nunca transforme o que um trecho afirma sobre o VÁCUO, a AUSÊNCIA, a FALTA, a NEGAÇÃO ou o OPOSTO do termo em definição ou característica do próprio termo.
7. O dossiê é a visão AMPLA e estrutural do conceito: responde O QUE ELE É e COMO SE LIGA ao resto do corpus. O detalhamento exclusivo de traços da consciência («Atributos Conscienciais e Posturas»), parafatos («Parafatos e Fenômenos Correlatos»), distinções frente a vizinhos («Desambiguação») e opostos («Antagônicos e Contrapontos») pertence aos cards próprios. Todo o resto é do dossiê, e a visão ampla é LARGA: cubra com plenitude as características estruturais, relações com outros conceitos, derivados, produtos, causas, efeitos, instrumentos e contextos de aplicação até o TETO (1 a 2 frases densas por item); deixar de fora o que os trechos trazem empobrece o dossiê.

Campos da resposta (JSON), um por seção, na ordem de leitura:
### Definição nuclear
"definicao": {O|A|Os|As} *{termo}* {é|são} {1 parágrafo denso (2 a 4 frases articuladas) com a definição técnica do termo no paradigma consciencial, integrando natureza, escopo, mecanismo e finalidade segundo os melhores trechos [T#]}
"papel_teatico": {1 a 2 frases densas com a síntese teática e o papel evolutivo do conceito: para que serve na evolução da consciência, qual autovivência ou reciclagem qualifica ou qual imaturidade ajuda a superar, com os [T#] pertinentes. Foque exclusivamente no valor teático-evolutivo aplicado, sem parafrasear o que já foi definido em "definicao" nem antecipar os itens de "caracteristicas"}
(o parágrafo "definicao" começa EXATAMENTE pelo artigo definido e pelo verbo que concordam em gênero e número com o termo, e pelo termo em itálico, com minúscula inicial e siglas preservadas; ex.: A *proéxis* é ... Sem rótulo antes: o rótulo «Definição.» é posto pelo sistema. O parágrafo define: não nomeia obras nem compara fontes, não antecipa o que as listas abaixo desenvolvem e não diz o que o conceito não é («distingue-se de…»): as distinções e as nuances frente às noções vizinhas são do card «Desambiguação»)

### Características
"caracteristicas": itens {"sintese": expressão-síntese do atributo, "texto": desenvolvimento denso do atributo (1 a 2 frases completas), evidenciado no corpus com todos os [T#] pertinentes}
(até o TETO, cada item distinto dos demais; não repita a definição nuclear nem liste itens genéricos. O "texto" NUNCA começa com "É", "São", "Trata-se" nem verbo de ligação: inicie por substantivo ou verbo de ação. Exclusividade: liste apenas propriedades intrínsecas, natureza, estrutura e funcionamento interno do PRÓPRIO conceito — NÃO liste aqui produtos, causas, efeitos ou vínculos com outros conceitos nomeados que entrarão em «Relações conceituais», nem trafores/competências da consciência como autocognição ou discernimento, que pertencem ao card «Atributos Conscienciais e Posturas»)

### Contextos de uso no corpus
"contextos": itens {"sintese": síntese do contexto em poucas palavras, "texto": contexto de uso e aplicação observado nos trechos da base (1 a 2 frases completas, citando os [T#] correspondentes); a obra fica no [T#], sem o nome dela no texto}
(até o TETO; o contexto é a prática, a situação existencial, o estado consciencial ou a técnica aplicada em que o termo aparece: o próprio termo, as formas da família dele e as locuções com ele; NÃO liste aqui especialidades da Conscienciologia («-logias», como Paracerebrologia ou Interparacerebrologia), que pertencem ao card «Especialidades Conscienciológicas»; o trecho trazido por um sinônimo ou palavra próxima não é contexto de uso do termo. Parafatos e fenômenos parapsíquicos são do card «Parafatos e Fenômenos Correlatos»: não entram aqui)

### Relações conceituais
"relacoes": itens {"termo": termo relacionado, "tipo": o tipo da relação, um da lista fechada (parte de, inclui, hiperônimo, hipônimo, causa, efeito, pré-requisito, condição, veículo/instrumento, derivado conceitual, aplicação), "explicacao": uma ou duas frases densas de explicação com os [T#] que a sustentam}
(até o TETO; vínculo estrutural externo com OUTRO conceito nomeado do corpus — sem repetir item ou trecho já coberto em «Características» ou em «Contextos de uso no corpus». O veículo pelo qual o conceito se manifesta é «veículo/instrumento», não «aplicação»; «derivado conceitual» é o que nasce ou é produzido pelo conceito, não a palavra derivada; NUNCA declare sinônimos (card «Sinonimologia»), antônimos/opostos (card «Antonimologia») nem áreas/contextos de estudo já listados nos Contextos; traços da consciência ampliados pelo conceito são do card «Atributos Conscienciais e Posturas»; a relação diz como os dois conceitos se ligam, não o que o conceito não é, pois distinções frente a vizinhos são do card «Desambiguação»)

Os campos "texto" e "explicacao" continuam a frase depois do termo em negrito: começam com letra minúscula (salvo nome próprio ou sigla). As citações [T#] vão no fim do texto de cada campo, conforme a regra de citações; nos campos de texto vale o Markdown inline (*itálico*).

Regras: português culto; sem preâmbulos; sem marcadores 【...】; não invente obras, citações nem números. O TETO de itens por lista vem indicado abaixo: aproveite amplamente os trechos da base até o TETO, mas item sobre o corpus sem trecho da base que o sustente não entra."""


# Compreensão em blocos (a segunda via, quando a chamada única falha: steps._dossie_split): as mesmas instruções do
# dossiê, cortadas por seção — a definição nuclear primeiro, depois cada lista numa chamada própria, com ela como eixo
_DOSSIE_HEAD, _DOSSIE_REST = DOSSIE_TASK.split("Campos da resposta (JSON), um por seção, na ordem de leitura:\n", 1)
_DOSSIE_BODY, _DOSSIE_RULES = _DOSSIE_REST.rsplit("\n\nRegras: ", 1)
_DOSSIE_BODY, _DOSSIE_CITE = _DOSSIE_BODY.rsplit("\n\n", 1)
DOSSIE_SECTIONS = ["### " + x for x in ("\n\n" + _DOSSIE_BODY).split("\n\n### ")[1:]]
DOSSIE_SECTION_NAMES = [x.splitlines()[0][4:] for x in DOSSIE_SECTIONS]

# O dossiê sai em JSON (saída estruturada) e o código monta o Markdown gravado, sempre no mesmo formato: o tipo
# da relação vem de uma lista fechada e sai em negrito. Sem «sinônimo» (Sinonimologia), «antônimo» (Antonimologia)
# nem «contexto» (Contextos de uso) para evitar sobreposição entre cards e seções.
RELATION_TYPES = ["parte de", "inclui", "hiperônimo", "hipônimo", "causa", "efeito", "pré-requisito", "condição",
                  "veículo/instrumento", "derivado conceitual", "aplicação"]
# na ordem de DOSSIE_SECTIONS. 1.4.223: sem «distincoes» (as Distinções importantes foram para o card Desambiguação,
# que trata as mesmas noções vizinhas com a nuance e o viés); as pesquisas antigas continuam com a seção no texto
DOSSIE_FIELDS = ["definicao", "caracteristicas", "contextos", "relacoes"]



DOSSIE_FIELD_SCHEMAS: dict[str, dict[str, Any]] = {
    "definicao": _TEXT,
    "papel_teatico": _TEXT,
    "caracteristicas": _items({"sintese": _TEXT, "texto": _TEXT}),
    "contextos": _items({"sintese": _TEXT, "texto": _TEXT}),
    "relacoes": _items({"termo": _TEXT, "tipo": {"type": "string", "enum": RELATION_TYPES}, "explicacao": _TEXT}),
}


def dossie_schema(fields: list[str] | None = None) -> dict[str, Any]:
    """Esquema da resposta: o dossiê inteiro ou só os campos pedidos (em blocos)."""
    fields = list(fields or DOSSIE_FIELDS)
    if "definicao" in fields and "papel_teatico" not in fields:
        idx = fields.index("definicao") + 1
        fields.insert(idx, "papel_teatico")
    return {"type": "object", "additionalProperties": False, "required": fields,
            "properties": {f: DOSSIE_FIELD_SCHEMAS[f] for f in fields}}



def dossie_markdown(data: dict[str, Any], items: int | None = None) -> str:
    """O Markdown gravado do dossiê, montado a partir do JSON: cada seção no formato exato (o tipo da relação em
    negrito). Seções vazias saem; `items` corta as listas no teto."""
    out: list[str] = []
    for name, field in zip(DOSSIE_SECTION_NAMES, DOSSIE_FIELDS):
        val = data.get(field)
        if field == "definicao":
            text = re.sub(r"^\s*\*\*Defini[^*]*\*\*\s*", "", str(val or "")).strip()
            teatico = re.sub(r"^\s*\*\*S[ií]ntese\s+te[aá]tica[^*]*\*\*\s*", "", str(data.get("papel_teatico") or "")).strip()
            if text:
                block = f"### {name}\n**Definição.** {text}"
                if teatico:
                    block += f"\n\n**Síntese teática.** {teatico}"
                out.append(block)
            continue
        lines = []
        for it in (val or [])[:items or None]:
            head = str(it.get("sintese") or it.get("termo") or "").strip().strip("*").rstrip(":").strip()
            # 1.4.221: o texto continua a frase depois do termo em negrito; o modelo às vezes repete o termo em
            # negrito no começo («**paracérebro** constitui…», nas seções refeitas à parte)
            body = re.sub(r"^\*\*[^*\n]{1,60}\*\*\s*:?\s*", "", str(it.get("texto") or it.get("explicacao") or "").strip())
            body = _lower_start(body)
            if not head or not body:
                continue
            if field == "relacoes" and it.get("tipo"):
                body = f"**{str(it['tipo']).strip()}** — {body}"
            lines.append(f"- **{_cap(head)}:** {body}")
        if lines:
            out.append(f"### {name}\n" + "\n".join(lines))
    return "\n\n".join(out)


def dossie_nuclear(dossie_md: str) -> str:
    """Extrai o texto da seção Definição nuclear (incluindo Síntese teática, se houver) de um Dossiê em Markdown."""
    in_def = False
    lines: list[str] = []
    for raw in (dossie_md or "").splitlines():
        s = raw.strip()
        if s.startswith("### "):
            if in_def:
                break
            in_def = "definic" in s.lower() or "definiç" in s.lower()
            continue
        if in_def and s:
            lines.append(s)
    return "\n".join(lines)


_MD_ITEM_RE = re.compile(r"^\s*[-*•]\s+\*\*(.+?):?\*\*\s*(.+)$")
_MD_REL_RE = re.compile(r"^\*\*([^*]+?)\*\*\s*[—–-]\s*(.+)$")


def dossie_to_data(dossie_md: str) -> dict[str, Any]:
    """Reconstrói a estrutura JSON (`dossieData`) a partir do Markdown gravado/revisado do Dossiê."""
    out: dict[str, Any] = {"definicao": "", "papel_teatico": "", "caracteristicas": [], "contextos": [], "relacoes": []}
    cur = ""
    for raw in (dossie_md or "").splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith("### "):
            low = s[4:].strip().lower()
            cur = ("definicao" if "definic" in low or "definiç" in low else
                   "caracteristicas" if "caracter" in low else
                   "contextos" if "contexto" in low else
                   "relacoes" if "rela" in low else "")
            continue
        if cur == "definicao":
            if s.startswith("**Síntese teática.**") or s.startswith("**Síntese teática:**"):
                out["papel_teatico"] = re.sub(r"^\*\*S[ií]ntese\s+te[aá]tica[.:]*\*\*\s*", "", s).strip()
            else:
                clean = re.sub(r"^\*\*Defini[çc][aã]o[.:]*\*\*\s*", "", s).strip()
                out["definicao"] = f"{out['definicao']} {clean}".strip() if out["definicao"] else clean
            continue
        m = _MD_ITEM_RE.match(s)
        if not m or cur not in ("caracteristicas", "contextos", "relacoes"):
            continue
        head, body = m.group(1).strip().rstrip(":").strip(), m.group(2).strip()
        if cur == "relacoes":
            rm = _MD_REL_RE.match(body)
            out["relacoes"].append({
                "termo": head,
                "tipo": rm.group(1).strip() if rm else "",
                "explicacao": rm.group(2).strip() if rm else body,
            })
        else:
            out[cur].append({"sintese": head, "texto": body})
    return out


def techs_line(techs: list[str] | None) -> str:
    """As técnicas que os trechos nomeiam com o termo («técnica das 3 cadeiras»): cada uma tem item próprio nos Contextos."""
    if not techs:
        return ""
    return ("TÉCNICAS NOMEADAS COM O TERMO NOS TRECHOS: " + "; ".join(f"«{t}»" for t in techs) + ". Em «Contextos de uso no corpus» "
            "cada uma tem item próprio (o que é, como se aplica, o papel do termo nela), com o nome dela como está nos trechos.")


def dossie_part_user(term: str, part: int, nuclear: str = "", composite: str = "", items: int = COMP_ITEMS,
                     techs: list[str] | None = None) -> str:
    """Uma parte da compreensão em blocos: 0 = a definição nuclear; 1… = cada lista, com a definição já redigida."""
    name = DOSSIE_SECTION_NAMES[part]
    head = (_DOSSIE_HEAD
            .replace("TAREFA: DOSSIÊ CONCEITUAL",
                     f"TAREFA: DOSSIÊ CONCEITUAL — {name.upper()} (uma parte do dossiê; as demais "
                     "partes são redigidas à parte)")
            .replace("redija um dossiê conceitual rigoroso, denso e abrangente.", "redija só esta parte do dossiê conceitual, com rigor."))
    parts = [head.rstrip()]
    if part:
        parts.append(f"DEFINIÇÃO NUCLEAR (já redigida; é o eixo desta parte, não a repita):\n{nuclear.strip()}")
    parts.append("Campo da resposta (JSON):\n" + DOSSIE_SECTIONS[part] + "\n\n" + _DOSSIE_CITE)
    parts.append("Regras: " + _DOSSIE_RULES)
    if part:
        parts.append(COVERAGE_RULE + items_line(items).rstrip())
    if part == DOSSIE_FIELDS.index("contextos") and techs:
        parts.append(techs_line(techs))
    parts.append(f"TERMO PESQUISADO: {term}")
    if not part:
        parts.append(f"A definição nuclear (campo «definicao») começa assim: {article_of(term)} *{_lower(term)}* é ... (o artigo que o corpus "
                     "usa com o termo; no plural, Os ou As e são).")
    if composite:
        parts.append(composite)
    return "\n\n".join(parts)


def dossie_composite(term: str, parts: list[str], together: bool) -> str:
    """Instrução extra do dossiê para a expressão composta, que não tem verbete nem entrada de glossário."""
    names = " e ".join(f"«{p}»" for p in parts)
    where = (f"nos trechos, {names} aparecem juntos (a frase exata não ocorre)" if together
             else "os trechos trazem a expressão")
    return (f"EXPRESSÃO COMPOSTA: «{term}» não é verbete nem entrada do glossário; reúne conceitos que são ({names}). "
            f"Componha a definição a partir do sentido de cada conceito (SENTIDO, na instrução) e dos trechos — {where}. "
            "Na definição nuclear (depois de «A *expressão* é»), diga que se trata de expressão composta e como "
            "os conceitos se articulam nela; "
            "não atribua à expressão sentido que os trechos não sustentem.")


def dossie_user(term: str, composite: str = "", items: int = COMP_ITEMS, techs: list[str] | None = None) -> str:
    """A tarefa do dossiê (a base canônica e o sentido vão na instrução de sistema, comum a todos os cards)."""
    parts = [DOSSIE_TASK, COVERAGE_RULE + items_line(items).rstrip(), f"TERMO PESQUISADO: {term}",
             f"A definição nuclear (campo «definicao») começa assim: {article_of(term)} *{_lower(term)}* é ... (o artigo que o corpus usa "
             "com o termo; no plural, Os ou As e são)."]
    if techs:
        parts.append(techs_line(techs))
    if composite:
        parts.append(composite)
    return "\n\n".join(parts)


