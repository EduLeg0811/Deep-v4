"""Renderizadores de cada seção do Caderno de Estudos (.docx)."""
from __future__ import annotations

import re
from typing import Any

from docx.shared import Pt, RGBColor

from .neology import def_chronology, split_etymology
from .report_docx_base import (
    ASPECT_PT,
    BLOCK_TITLES,
    BLUE,
    COSMO_LABELS,
    GRAY,
    GROUP_COLORS,
    META,
    SIST_KINDS,
    SMALL,
    STEP_LABELS,
    THESAURUS_KINDS,
    VIA_PT,
    Report,
    _meta_parts,
)
from .report_docx_sections import (
    _assoc_lines,
    _canon_bases,
    _render_editorial,
    _sem_by_source,
)


def _neo_where(x: dict[str, Any]) -> str:
    return " · ".join(v for v in (x.get("source"), x.get("title") if x.get("title") != x.get("source") else "",
                                  f"nº {x['number']}" if x.get("number") else "", f"p. {x['page']}" if x.get("page") else "",
                                  x.get("date") or "") if v)


def _render_neo(rep: Report, what: str, neo: dict[str, Any]) -> None:
    """Os cards da aba Neologia: definições do corpus, etimologia, cronologia do termo, locuções e derivados."""
    if what == "definicoes":
        for i, d in enumerate(neo.get("definitions") or [], 1):
            text = re.sub(r"^\s*\*\*(Definição|Definologia)\.?\*\*\s*\.?\s*", "", d.get("text") or "")
            rep.markdown_block(f"**{i:02d}.** {text}" + (f" [{d['cid']}]" if d.get("cid") else ""))
            p = rep.par()
            rep.run(p, ("verbete da Enciclopédia · " if d.get("verbete") else "formulação por traço · " if d.get("trait") else "")
                    + _neo_where(d), italic=True,
                    size=META, color=GRAY)
    elif what == "etimologia":
        etym = split_etymology((neo.get("etymology") or {}).get("content") or "")[0]
        if etym:
            rep.markdown_block(etym)
    elif what in ("cronologia", "defcrono"):  # a ordem do card: o registro mais antigo e a lista das obras
        dc = what == "defcrono"
        rows = (neo.get("defChronology") or def_chronology(neo.get("definitions") or [])) if dc else neo.get("chronology") or []
        oldest = next((r for r in rows if r.get("year")), None)
        if oldest:
            rep.label_only("A definição mais antiga nas obras indexadas" if dc else "O registro mais antigo nas obras indexadas")
            raw = oldest.get("text") or ""
            if raw:
                text = re.sub(r"^\s*\*\*(Definição|Definologia)\.?\*\*\s*\.?\s*", "", raw) if dc else raw
                rep.markdown_block(text + (f" [{oldest['cid']}]" if oldest.get("cid") else ""))
            else:  # 1.4.197 (ADR 0001): o primeiro parágrafo fora da canônica vem sem o texto (só obra, ano e total)
                rep.markdown_block("*O primeiro parágrafo desta obra não está na base canônica.*")
            p = rep.par()
            rep.run(p, _neo_where(oldest) + (f" · texto da {oldest['edition']}" if oldest.get("edition") else ""),
                    italic=True, size=META, color=GRAY)
        if rows:
            rep.label_only("Nas obras, pela 1ª publicação (" + ("parágrafos que definem o termo)" if dc else "parágrafos com o termo)"))
        for i, r in enumerate(rows, 1):
            ed = f" (no corpus: {r['edition']})" if r.get("edition") else ""
            n = (f"{r['docs']} {'definição' if r['docs'] == 1 else 'definições'}" if dc
                 else f"{r['docs']} {'parágrafo' if r['docs'] == 1 else 'parágrafos'}")
            rep.markdown_block(f"**{i:02d}.** {r.get('year') or 's/ano'} · {r['source']}{ed}: {n}"
                               + (f" [{r['cid']}]" if r.get("cid") else ""))
        p = rep.par()
        rep.run(p, "Ordem pela 1ª edição de cada obra; o texto é o da edição que está no corpus. A primeira ocorrência "
                   "é a primeira entre as obras indexadas.", italic=True, size=META, color=GRAY)
    elif what == "locucoes":
        for g in (neo.get("locutions") or {}).get("groups") or []:
            rep.label_only(g["label"])
            for x in g["items"]:
                _neo_row(rep, x["form"], "", x.get("gloss") or "expressão " + ", ".join(_NEO_VIA[v] for v in x["via"]),
                         x.get("docs") or 0)
    elif what == "derivados":
        for d in neo.get("derived") or []:
            how = f"{_NEO_KIND.get(d['kind'], d['kind'])}" + (f" ({'-'.join(d['prefixes'])}-)" if d.get("prefixes")
                                                              else f" (-{d['suffix']})" if d.get("suffix") else "")
            _neo_row(rep, d.get("term") or d["form"], f" (desde {d['year']})" if d.get("year") else "",
                     d.get("gloss") or how, d.get("docs") or 0)
    elif what == "formas":
        for f in neo.get("spellings") or []:
            _neo_row(rep, f["form"], "", f.get("gloss") or _NEO_SPELL.get(f["kind"], f["kind"]), f.get("docs") or 0)


_NEO_VIA = {"verbete": "da Fatologia do verbete", "tesauro": "do Thesaurus", "corpus": "repetida nos trechos"}
_NEO_KIND = {"prefixo": "derivado por prefixo", "sufixo": "derivado por sufixo", "composto": "composto"}
_NEO_SPELL = {"termo": "o próprio termo", "flexão": "flexão do termo", "sigla": "sigla", "expansão": "forma por extenso"}


def _neo_row(rep: Report, head: str, extra: str, gloss: str, docs: int) -> None:
    """Um item das listas da Neologia: o termo em negrito, a frase e quantos trechos dos encontrados o trazem."""
    gloss = gloss.strip().rstrip(".")
    gloss = gloss[:1].lower() + gloss[1:]
    n = f" ({docs} {'trecho' if docs == 1 else 'trechos'})" if docs else " (só no verbete)"
    rep.markdown_block(f"- **{head}**{extra}: {gloss}.{n}")


def _render_module(rep: Report, mod: dict[str, Any]) -> None:
    if mod.get("content"):
        rep.markdown_block(mod["content"])
    else:
        p = rep.par()
        rep.run(p, mod.get("note") or f"(indisponível{': ' + mod['error'] if mod.get('error') else ''})",
                italic=True, size=SMALL, color=GRAY)
        if mod.get("note"):
            _render_editorial(rep, mod)


def _render_panorama(rep: Report, res: dict[str, Any], listed: dict[str, int]) -> None:
    lexical = res.get("lexical") or {}
    if lexical.get("skipped"):  # só semântica: não há lista léxica, e a estatística é a dos trechos semânticos
        by = _sem_by_source(res)
        for label, n in by:
            rep.list_item(label, f": {n}")
        p = rep.par()
        p.paragraph_format.space_before = Pt(6)
        rep.run(p, "Total: ", bold=True, size=SMALL)
        rep.run(p, f"{sum(n for _l, n in by)} trechos da busca semântica em {len(by)} obras", size=SMALL)
        lit = lexical.get("literal")
        if lit:
            q = rep.par()
            rep.run(q, "Com o termo literal: ", bold=True, size=SMALL)
            rep.run(q, f"{lit.get('totalFound', 0)} parágrafos, lidos pela base canônica (sem lista: a busca era só "
                       "semântica)", size=SMALL)
        return
    sources = lexical.get("sources") or []
    for s in sources:
        n = listed.get(s["indexId"], s["shown"])
        shown = f"  (listados: {n})" if n < s["total"] else ""
        rep.list_item(s["label"], f": {s['total']}{shown}")
    zero = lexical.get("zeroSources") or []
    for z in zero:
        rep.list_item(z["label"], ": 0")
    p = rep.par()
    p.paragraph_format.space_before = Pt(6)
    rep.run(p, "Total: ", bold=True, size=SMALL)
    rep.run(p, f"{lexical.get('totalFound', 0)} parágrafos em {len(sources)} obras"
                  + (f" (de {len(sources) + len(zero)} selecionadas)" if zero else ""), size=SMALL)
    sem = res.get("semantic") or {}
    if sem.get("items") is not None and not sem.get("skipped"):  # a semântica não rodou: nada a contar
        q = rep.par()
        rep.run(q, "Busca semântica: ", bold=True, size=SMALL)
        rep.run(q, f"{len(sem.get('items') or [])} trechos inéditos de maior similaridade", size=SMALL)


def _lex_items(res: dict[str, Any], settings: dict[str, Any], s: dict[str, Any], n: int) -> list[dict[str, Any]]:
    """Os `n` parágrafos da obra no caderno: os guardados pela pesquisa (exibidos e reserva, na ordem da nota), como a
    aba Busca léxica os mostra. 1.4.197 (ADR 0001): sem busca extra no MainServer (antes, completava a obra com
    parágrafos sem nota que a pesquisa nunca leu)."""
    stored = sorted([*(s.get("items") or []), *(s.get("more") or [])], key=lambda it: it.get("rank") or 0)
    out = stored[:n]
    if settings.get("displayOrder", "source") == "source":
        out.sort(key=lambda it: it["row"])
    return out


def _render_source(rep: Report, s: dict[str, Any], items: list[dict[str, Any]]) -> None:
    """Uma obra da busca léxica: o título de cada item (verbete, capítulo, argumento) em Heading 2; no Léxico de
    Ortopensatas, as pensatas seguidas, com o verbete de abertura em azul."""
    is_lo = s.get("code") == "LO"
    last_title = None
    for it in items:
        title = it.get("title") or ""
        arg = next((m["value"] for m in it["meta"] if m["key"] == "argumento"), "")
        heading = f"{title} ({arg})" if arg else title
        if not is_lo and heading and heading != last_title:
            if last_title is not None:
                rep.trim()
                rep.blank(2)
            rep.heading(heading, 2)
            rep.blank()
            last_title = heading
        rep.corpus_paragraph(it["text"], lead_color=BLUE if is_lo else None, space=Pt(6) if is_lo else None)
        extra = ["(parágrafo resumido aos itens com o termo)"] if it.get("trimmed") else []
        meta = rep.meta_line(_meta_parts(s["label"], "" if not is_lo and heading else title,
                                         [m for m in it["meta"] if m["key"] != "argumento"], extra))
        if is_lo:
            meta.paragraph_format.space_after = Pt(6)
        else:
            rep.blank()


def _render_semantic(rep: Report, res: dict[str, Any], n: int | None) -> None:
    sem = res.get("semantic") or {}
    p = rep.par()
    rep.run(p, "Trechos das obras selecionadas que tratam do conceito sem conter o termo literal, ordenados pela relevância "
               "(nota da IA combinada à similaridade semântica). Foram descartados os trechos já presentes nas listas "
               "da busca léxica e os que apenas tangenciam o tema.", italic=True, size=SMALL, color=GRAY)
    rep.blank()
    pool = [*(sem.get("items") or []), *(sem.get("more") or [])]
    for i, it in enumerate(pool[:n or len(sem.get("items") or [])], start=1):
        p = rep.par()
        rep.run(p, f"{i:02d}. ", bold=True, color=BLUE)
        rep.md_runs(p, it["text"].split(" | ")[0])
        for extra in it["text"].split(" | ")[1:]:
            q = rep.par()
            q.paragraph_format.left_indent = Pt(14)
            rep.md_runs(q, extra, size=SMALL)
        rep.meta_line(_meta_parts(it["source"], it.get("title") or "", it.get("meta") or [],
                                  [f"Similaridade {it['score']:.3f}"]))
        rep.blank()


def _render_cited(rep: Report, res: dict[str, Any]) -> None:
    p = rep.par()
    rep.run(p, "Parágrafos do corpus que sustentam as afirmações das seções geradas pela IA, na numeração "
               "das citações (ex.: 3) usadas no texto.", italic=True, size=SMALL, color=GRAY)
    rep.blank()
    for c in res.get("citations") or []:
        p = rep.par()
        rep.run(p, f"{c['id'].removeprefix('T')}. ", bold=True, color=BLUE)
        rep.md_runs(p, c.get("text") or "")
        if c.get("trimmed"):
            rep.run(p, " […]", color=GRAY)
        loc = [f"Pág. {c['page']}" if c.get("page") else "", f"Nº {c['number']}" if c.get("number") else ""]
        rep.meta_line([c.get("source") or "", c.get("title") or ""] + loc)
        rep.blank()


def _render_canon(rep: Report, res: dict[str, Any]) -> None:
    """Apêndice: todos os trechos que os cards leram, com a nota da IA; os citados no texto vêm marcados."""
    cited = {c["id"] for c in res.get("citations") or []}
    for term, base in _canon_bases(res):
        st = base.get("stats") or {}
        if term:
            rep.heading(term[:1].upper() + term[1:], 2)
            rep.blank()
        # pesquisas antigas: nota mínima de 1 a 5; as novas, corte da nota contínua de 0 a 10
        rule = f"corte da nota {base['cut']} de 10" if "cut" in base else f"nota mínima {base.get('minLevel', 3)} de 5"
        p = rep.par()
        if base.get("kind") == "relation" and "cut" in base:
            rep.run(p, f"Os {len(base['items'])} trechos que a relação leu, entre {st.get('candidates', 0)} parágrafos "
                       "avaliados pela IA (cada conceito buscado com as suas formas do Thesaurus): o verbete de cada "
                       f"conceito (fixo), {st.get('definitions', 0)} de definição e características de cada um e "
                       f"{st.get('relation', 0)} sobre a relação, com {rule} e um mínimo por obra. * = citado no texto.",
                    italic=True, size=SMALL, color=GRAY)
            for n, q in enumerate(base.get("questions") or [], start=1):  # as perguntas do Orquestrador
                ids = [x["id"].removeprefix("T") for x in base["items"] if q["key"] in (x.get("blocks") or [])]
                p = rep.par()
                rep.run(p, f"Pergunta {n}: ", bold=True, size=SMALL)
                rep.run(p, f"{q['text']} — " + (f"trechos {', '.join(ids)}" if ids else "nenhum trecho a responde"),
                        size=SMALL)
        elif base.get("kind") == "relation":
            rep.run(p, f"Os {len(base['items'])} trechos que a relação leu: os parágrafos que reúnem os conceitos com "
                       f"maior nota da IA (o quanto mostram a relação), entre {st.get('candidates', 0)} avaliados, sem "
                       "corte de nota e com um mínimo por obra. Os verbetes cujo título reúne os conceitos entram "
                       "fixos, primeiro. * = citado no texto.", italic=True, size=SMALL, color=GRAY)
        else:
            rep.run(p, f"Os {len(base['items'])} trechos que a síntese e as seções sobre o conceito leram, escolhidos entre "
                   f"{st.get('candidates', 0)} parágrafos avaliados pela IA ({rule}; "
                   f"{st.get('belowMin', 0)} abaixo dela e {st.get('duplicates', 0)} repetidos ficaram de fora). "
                   "O verbete e as definições literais do glossário entram fixos, primeiro; depois, as fórmulas "
                   f"curtas «{base.get('term') or term}: …», com qualquer nota. * = citado no texto.",
                italic=True, size=SMALL, color=GRAY)
        rep.blank()
        for x in base["items"]:
            p = rep.par()
            rep.run(p, f"{x['id'].removeprefix('T')}{'*' if x['id'] in cited else ''}. ", bold=True, color=BLUE)
            rep.md_runs(p, x.get("text") or "")
            if x.get("trimmed"):
                rep.run(p, " […]", color=GRAY)
            loc = [f"Pág. {x['page']}" if x.get("page") else "", f"Nº {x['number']}" if x.get("number") else ""]
            info = [f"nota {x['level']}/5" if x.get("level") else "", ASPECT_PT.get(x.get("aspect") or "", ""),
                    VIA_PT.get(x.get("via") or "", ""), "fórmula" if x.get("formula") else ""]
            rep.meta_line([x.get("source") or "", x.get("title") or ""] + loc + info)
            rep.blank()


def _shown(res: dict[str, Any], key: str, n: int | None) -> list[dict[str, Any]]:
    """A vitrine (verbetes ou pensatas) com os `n` primeiros, a reserva do «Mostrar mais» incluída."""
    pool = [*(res.get(key) or []), *(res.get(key + "More") or [])]
    return pool[:n or len(res.get(key) or [])]


def _render_entries(rep: Report, res: dict[str, Any], n: int | None = None) -> None:
    color = RGBColor.from_string(GROUP_COLORS["selecoes"])
    for i, v in enumerate(_shown(res, "verbetes", n), start=1):
        p = rep.par()
        p.paragraph_format.keep_with_next = True
        rep.run(p, f"{i:02d}. ", bold=True, color=color)
        rep.run(p, v.get("title") or "", bold=True, size=Pt(11))
        rep.meta_line([v.get("area") and f"Especialidade: {v['area']}", v.get("theme") and f"Tema: {v['theme']}",
                       v.get("author") and f"Autor: {v['author']}", v.get("number") and f"Nº {v['number']}", v.get("date") or ""])
        if v.get("definition"):
            q = rep.par()
            rep.md_runs(q, v["definition"], size=SMALL)
        if v.get("link"):
            q = rep.par()
            rep.run(q, v["link"], size=META, color=GRAY)
        rep.blank()


def _render_thoughts(rep: Report, res: dict[str, Any], n: int | None = None) -> None:
    color = RGBColor.from_string(GROUP_COLORS["selecoes"])
    for i, t in enumerate(_shown(res, "pensatas", n), start=1):
        p = rep.par()
        rep.run(p, f"{i:02d}. ", bold=True, color=color)
        rep.md_runs(p, t.get("text") or "")
        rep.meta_line(["Léxico de Ortopensatas", t.get("title") or "", t.get("page") and f"Pág. {t['page']}",
                       t.get("number") and f"Nº {t['number']}"])
        rep.blank()


def _render_thesaurus(rep: Report, res: dict[str, Any], n: int | None = None) -> None:
    concepts = [c for c in ((res.get("thesaurus") or {}).get("expand") or {}).get("concepts") or [] if c.get("known")]
    color = RGBColor.from_string(GROUP_COLORS["explorar"])
    for c in concepts:
        if len(concepts) > 1:
            rep.subhead(c["term"])
        p = rep.par()
        rep.run(p, "Formas de uso", bold=True, size=Pt(10), color=color)
        for layer in c.get("layers") or []:
            forms = sorted(layer.get("forms") or [], key=lambda f: -(f.get("docs") or 0))
            if not forms:
                continue
            q = rep.par()
            q.paragraph_format.left_indent = Pt(12)
            rep.run(q, f"{THESAURUS_KINDS.get(layer['kind'], layer['kind'])}: ", bold=True, size=SMALL)
            rep.run(q, ", ".join(f"{f['form']} ({f.get('docs') or 0})" for f in forms), size=SMALL)
        related = (c.get("relations") or {}).get("related") or []
        if related:
            rep.blank()
            p = rep.par()
            rep.run(p, f"Termos que andam com {c['term']}", bold=True, size=Pt(10), color=color)
            q = rep.par()
            q.paragraph_format.left_indent = Pt(12)
            rep.run(q, " · ".join(f"{r.get('display') or r['term']} ({r.get('together', 0)})" for r in related[:n or 80]), size=SMALL)
            note = rep.par()
            rep.run(note, "Entre parênteses: parágrafos em que o termo aparece junto com o conceito.", italic=True, size=META, color=GRAY)
        rep.blank()


def _render_assoc(rep: Report, mod: dict[str, Any], n: int | None) -> None:
    """Termos Associados: os `n` primeiros (os descritos pela IA e, depois, os candidatos seguintes) e as notas."""
    notes = [x for x in (mod.get("content") or "").splitlines() if x.strip() and not re.match(r"^\**\s*\d", x.strip())]
    lines = _assoc_lines(mod)[:n or 20]
    hits = mod.get("hits")
    if hits is not None:  # desde a 1.4.143: quantos trechos dos encontrados trazem o termo (o pill do card)
        def with_n(line: str) -> str:
            m = re.match(r"^\**\s*\d{1,2}[.)]\s*\**\s*\*\*(.+?)\*\*", line)
            k = len(hits.get(m.group(1), [])) if m else 0
            return f"{line} *({k} {'trecho' if k == 1 else 'trechos'})*" if k else line
        lines = [with_n(x) for x in lines]
    rep.markdown_block("\n".join(lines + notes))


def _render_usage(rep: Report, snapshot: dict[str, Any]) -> None:
    from datetime import datetime

    from .config import PRICES, usage_cost

    res = snapshot.get("result") or {}
    llm = res.get("llm") or {}
    model = llm.get("requested") or (snapshot.get("settings") or {}).get("model") or ""
    by_model = llm.get("byModel") or {model: {"inputTokens": llm.get("inputTokens") or 0, "outputTokens": llm.get("outputTokens") or 0}}
    # pesquisas anteriores a 03/11/2026 não têm `cost`: só o LLM, pelo preço de cada modelo
    total = llm["cost"] if "cost" in llm else sum(usage_cost(m, r) for m, r in by_model.items())
    try:
        secs = (datetime.fromisoformat(snapshot["finishedAt"]) - datetime.fromisoformat(snapshot["createdAt"])).total_seconds()
    except (KeyError, TypeError, ValueError):
        secs = 0
    rows = [
        ("Tempo total", f"{secs:.0f} s" if secs else "—"),
        ("Chamadas à IA", f"{llm.get('calls', 0)}" + (f" ({llm['cachedCalls']} do cache)" if llm.get("cachedCalls") else "")),
        ("Tokens de entrada", f"{llm.get('inputTokens', 0):,}".replace(",", ".")),
        ("Tokens de saída", f"{llm.get('outputTokens', 0):,}".replace(",", ".")),
        ("Custo estimado", f"US$ {total:.4f}".replace(".", ",")),
    ]
    for k, v in rows:  # em lista (marcadores), não em quadro
        rep.list_item(f"{k}: ", v)
    steps = llm.get("byStep") or {}
    if steps:
        rep.blank()
        p = rep.par()
        rep.run(p, "Tokens por etapa", bold=True, size=Pt(10), color=RGBColor.from_string(GROUP_COLORS["relatorio"]))
        for k, r in sorted(steps.items(), key=lambda x: -(x[1]["inputTokens"] + x[1]["outputTokens"])):
            label = COSMO_LABELS.get(k[6:], k[6:]) if k.startswith("secao:") else STEP_LABELS.get(k, k)
            rep.list_item(label, f": {r['inputTokens'] + r['outputTokens']:,} tokens · {r['calls']} ".replace(",", ".")
                          + ("chamada" if r["calls"] == 1 else "chamadas")
                          + (f" · {r['webSearches']} buscas na web" if r.get("webSearches") else "")
                          + (f" · US$ {r['cost']:.4f}".replace(".", ",") if "cost" in r else ""))
    p = rep.par()
    p.paragraph_format.space_before = Pt(6)
    rep.run(p, "Preços da OpenAI por milhão de tokens: "
               + "; ".join(f"{m} US$ {v['input']} entrada (US$ {v['cached']} do cache do prompt) / US$ {v['output']} saída"
                           for m, v in PRICES.items())
               + ". A busca na web cobra também US$ 10 por mil buscas, e uma chamada com mais de 272 mil tokens de "
               "entrada paga o preço de contexto longo. A Decisions API cobra só a entrada, ao preço do gpt-6-luna. "
               "Respostas já guardadas pelo app não custam nada. A leitura da consulta na porteira, antes da pesquisa, "
               "não entra.", italic=True, size=META, color=GRAY)


def _render_pair_verbetes(rep: Report, verbetes: list[dict[str, Any]]) -> None:
    """Consulta de relação: verbetes cujo título reúne os conceitos."""
    for v in verbetes:
        line = f"- **{v.get('title') or ''}**"
        if v.get("link"):
            line += f" ({v['link']})"
        rep.markdown_block(line)


def _sist_section(res: dict[str, Any], sid: str) -> dict[str, Any] | None:
    """Resolve `sist:<key>` (conceito único) ou `sist:<i>:<key>` (consulta multi `each`)."""
    tail = sid[5:]
    if ":" in tail:
        idx_s, key = tail.split(":", 1)
        secs = ((res.get("parts") or [])[int(idx_s)].get("sistematizacao") or {}).get("sections") or []
    else:
        key = tail
        secs = (res.get("sistematizacao") or {}).get("sections") or []
    return next((s for s in secs if s.get("key") == key), None)


def _render_sist(rep: Report, sec: dict[str, Any]) -> None:
    """Uma seção da aba Sistematização (itens tipados e Remissiologia)."""
    if sec.get("focus"):
        p = rep.par()
        rep.run(p, sec["focus"], italic=True, size=SMALL, color=GRAY)
        rep.blank()
    if sec.get("fileSearch"):
        p = rep.par()
        rep.run(p, "Redigida com busca nos arquivos do corpus (sem trecho conferido; a obra aparece entre parênteses).",
                italic=True, size=SMALL, color=GRAY)
        rep.blank()
    if sec.get("error") and not (sec.get("items") or []):
        p = rep.par()
        rep.run(p, sec["error"], italic=True, size=SMALL, color=GRAY)
        return
    items = sec.get("items") or []
    if sec.get("key") == "remissiologia":
        for kind, title in (("verbetes", "Verbetes da Enciclopédia"), ("pensatas", "Pensatas do Léxico de Ortopensatas")):
            rows = [it for it in items if it.get("kind") == kind]
            if not rows:
                continue
            rep.label_only(title)
            for it in rows:
                head = str(it.get("title") or "").strip()
                body = str(it.get("text") or "").strip()
                rep.markdown_block(f"- **{head}**" + (f" — {body}" if body else ""))
            rep.blank()
        return
    facts = [it for it in items if it.get("kind") != "interpretacao"]
    inferred = [it for it in items if it.get("kind") == "interpretacao"]

    def draw_items(rows: list[dict[str, Any]]) -> None:
        for it in rows:
            head = f"**{it['head']}.** " if it.get("head") else ""
            kind = SIST_KINDS.get(it.get("kind") or "", "")
            tag = f" *({kind})*" if kind else ""
            src = f" *({it['source']})*" if sec.get("fileSearch") and it.get("source") else ""
            rep.markdown_block(f"- {head}{it.get('text') or ''}{tag}{src}")

    draw_items(facts)
    if inferred:
        if facts:
            rep.blank()
        rep.label_only("Inferências a partir dos trechos")
        draw_items(inferred)


def _lexexp_map(res: dict[str, Any], settings: dict[str, Any], plan: list[str],
                counts: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Fontes e parágrafos selecionados da aba Léxica expandida (`lexical.alsoRead`)."""
    also = {s["indexId"]: s for s in (res.get("lexical") or {}).get("alsoRead") or []}
    lexexp_items = {sid[7:]: _lex_items(res, settings, also[sid[7:]], counts[sid])
                    for sid in plan if sid.startswith("lexexp:") and sid[7:] in also}
    return also, lexexp_items


def _block(it: dict[str, Any]) -> tuple[str, str]:
    """(chave, título em Heading 1) do bloco do .docx em que a seção entra."""
    if it["tab"] == "lexica":
        return it["id"], it["label"]
    if it["tab"] == "expandida":
        return it["id"], f"Léxica Expandida · {it['label']}"
    return it["tab"], BLOCK_TITLES[it["tab"]]
