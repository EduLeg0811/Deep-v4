"""Exportação dos insumos do artigo a partir da pesquisa salva."""
from __future__ import annotations

from typing import Any

from . import acepcao, artigo, schema
from .catalogo import POR_ID
from .citations import ids_in, verify
from .exportacao_pesquisa import dimensoes_md, forma_md, item_bloco_md, sentido_md, taxonomia_md, texto_citado
from .receitas import RECEITAS


def _bloco_md(bid, bloco) -> str:
    partes = [bloco.get("sintese") or "", bloco.get("markdown") or ""]
    partes.extend(item_bloco_md(item) for item in bloco.get("itens") or [])
    corpo = "\n\n".join(filter(None, partes))
    nome = POR_ID[bid].nome if bid in POR_ID else bloco.get("nome") or bid
    return f"##### {nome}\n\n{corpo}" if corpo else ""


def _cards_md(blocos, sinteses) -> str:
    secoes = []
    vistos = set()
    for card in RECEITAS:
        sintese = sinteses.get(card.id) or {}
        partes = [texto_citado(sintese.get("texto") or "", sintese.get("citacoes") or [])]
        for bid in card.blocos:
            if bid in blocos and bid not in vistos:
                partes.append(_bloco_md(bid, blocos[bid]))
                vistos.add(bid)
        if corpo := "\n\n".join(filter(None, partes)):
            secoes.append(f"#### {card.titulo}\n\n{corpo}")
    secoes.extend(_bloco_md(bid, b) for bid, b in blocos.items() if bid not in vistos)
    return "\n\n".join(filter(None, secoes))


def _neologia_md(slot, canon_ids) -> str:
    neo = slot.get("neologia") or {}
    etimologia = neo.get("etymology") or {}
    grupos = (neo.get("locutions") or {}).get("groups") or []
    assoc = (slot.get("modules") or {}).get("termos_associados") or {}
    linhas = []
    if etimologia.get("content"):
        linhas.append(texto_citado(etimologia["content"], etimologia.get("citations") or []))
    if definicoes := neo.get("definitions"):
        linhas.append("### Definições no corpus")
        for d in definicoes:
            enunciado = d.get("synth") or d.get("excerpt") or d.get("text") or ""
            fonte = artigo.formatar_citacao_bibliografica(d)["rotulo"]
            cid = d.get("cid")
            refs = [cid] if cid in canon_ids else []
            linhas.append(texto_citado(f"- **{fonte}.** {enunciado}", refs))
    for titulo, chave in (("Cronologia do termo", "chronology"), ("Cronologia das definições", "defChronology")):
        if cronologia := neo.get(chave):
            linhas.append(f"### {titulo}")
            for obra in cronologia:
                cid = obra.get("cid")
                dados = " · ".join(str(obra[k]) for k in ("year", "source", "edition") if obra.get(k))
                linhas.append(texto_citado(f"- {dados}", [cid] if cid in canon_ids else []))
    for titulo, formas in (
        ("Locuções", [f for g in grupos for f in g.get("items") or []]),
        ("Derivados", neo.get("derived") or []),
    ):
        if formas:
            linhas.extend((f"### {titulo}", "\n".join(forma_md(f, validas=canon_ids) for f in formas)))
    if assoc.get("content") or assoc.get("hits"):
        linhas.extend(("### Termos Associados", assoc.get("content") or ""))
        for termo, hits in (assoc.get("hits") or {}).items():
            if refs := [cid for cid in hits if cid in canon_ids]:
                linhas.append(texto_citado(f"- **{termo}**", refs))
    return "\n\n".join(filter(None, linhas))


def _relacao_md(relacao, conceitos) -> str:
    definicao = relacao.get("definologia") or {}
    linhas = [definicao.get("text") or definicao.get("resumo") or relacao.get("aviso") or ""]
    linhas.extend(_bloco_md(bid, b) for bid, b in (relacao.get("blocos") or {}).items() if artigo.bloco_aprovado(b))
    for tabela in relacao.get("tabelas") or []:
        linhas.append(f"### {tabela['titulo']}")
        for linha in tabela.get("linhas") or []:
            linhas.append(f"#### {linha['criterio']}")
            linhas.extend(f"- **{termo}.** {celula}" for termo, celula in zip(conceitos, linha["celulas"], strict=False))
    return "\n\n".join(filter(None, linhas))


def _inventario_md(inventarios) -> str:
    linhas = []
    for termo, inventario in inventarios.items():
        linhas.extend((f"### {termo}", inventario.get("limit") or ""))
        for item in inventario.get("itens") or []:
            refs = [e["citation"] for e in item.get("evidencias") or []]
            vinculo = texto_citado(item.get("vinculo") or "", refs)
            linhas.extend((f"#### {item['nome']}", vinculo, item.get("procedimento") or ""))
    return "\n\n".join(filter(None, linhas))


def _catalogo_md(pool) -> str:
    secoes = []
    for cid in sorted(pool, key=lambda cid: int(cid[1:])):
        trecho = pool[cid]
        ref = artigo.formatar_citacao_bibliografica(trecho)
        autor = ref["autor"] if trecho.get("indexId") == "ecwv" else trecho.get("author") or ref["autor"]
        local = ref["pagina"] or (f"nº {trecho['number']}" if trecho.get("number") else "")
        ano = ref["ano"] or trecho.get("date")
        dados = " · ".join(str(x) for x in (autor, ref["obra"], ano, ref["capitulo"], ref["secao"], local) if x)
        literal = str(trecho["text"]).replace("\r\n", "\n").replace("\r", "\n")
        transcricao = "\n".join(f"> {linha}" for linha in literal.split("\n"))
        secoes.append(f"### [{cid}]\n\n{dados}\n\n{transcricao}")
    return "\n\n".join(secoes)


def exportar(data: dict[str, Any]) -> str:
    res = data.get("result") or {}
    settings = data.get("settings") or {}
    canon = artigo.canon_pool(res, incluir_citacoes=False)
    if settings.get("researchMode") == "corpus" or not canon:
        raise artigo.ArtigoIndisponivel("A exportação requer uma pesquisa Deep Research com Base canônica.")
    pool = artigo.canon_pool(res)
    canon_ids = set(canon)
    termo = str(data.get("term") or "")
    conceitos = schema.conceitos(res, termo)
    nomes = (res.get("multi") or {}).get("parts") or [nome for nome, _ in conceitos]
    obras = {t["source"] for t in canon.values() if t.get("source")}
    linhas = [f"# Insumos do artigo · {termo}", f"**Base canônica.** {len(canon)} trechos em {len(obras)} obras."]
    if nomes != [termo]:
        linhas.append(f"**Conceitos.** {', '.join(nomes)}")
    for nome in nomes:
        if acepcao_texto := acepcao.resolved_sense(nome, settings, main_term=termo, result=res):
            linhas.append(f"**Acepção estudada · {nome}.** {acepcao_texto}")
    if especialidades := artigo.especialidades_atestadas(res):
        linhas.append(f"**Especialidades atestadas.** {', '.join(especialidades)}")
    linhas.append(
        "## Como usar\n\n"
        "Use a identidade e o Foco da Pesquisa para delimitar o artigo. Desenvolva as seções a partir dos blocos, "
        "das Dimensões, da Taxonomia e das demais análises disponíveis. A Relação e as Tabelas Comparativas "
        "mostram os pontos de comparação entre os conceitos.\n\n"
        "Cada citação [T#], isolada ou em grupo, remete ao trecho com o mesmo número no catálogo final. "
        "Confira se o texto da fonte sustenta a afirmação antes de citá-la e use somente os dados bibliográficos "
        "disponíveis. Entradas sem [T#] precisam de apoio em um trecho antes de serem usadas como evidência."
    )

    def secao(titulo: str, conteudo: str) -> None:
        if conteudo:
            linhas.append(f"## {titulo}\n\n{conteudo}")

    for nome, slot in conceitos:
        identidade = []
        defin = slot.get("definologia") or {}
        prim = (slot.get("glossary") or {}).get("primary") or {}
        if defin.get("text"):
            fonte = " · ".join(str(defin[k]) for k in ("verbete", "especialidade", "fonte", "autor") if defin.get(k))
            identidade.append(f"**Definologia.** {defin['text']}" + (f"\n\n{fonte}" if fonte else ""))
        elif prim.get("text"):
            identidade.append(f"**Definição do glossário.** {prim['text']}\n\n{prim.get('citation') or prim.get('source') or ''}")
        identidade.append(sentido_md(slot.get("sense") or {}))
        secao(f"Identidade e Sentido · {nome}", "\n\n".join(filter(None, identidade)))
        mods = slot.get("modules") or {}
        abertura = []
        for chave, label in (("etimologia", "Etimologia"), ("sinonimologia", "Sinonimologia"),
                             ("sinonimia", "Sinonímia"), ("antonimologia", "Antonimologia")):
            modulo = mods.get(chave) or {}
            if modulo.get("content"):
                abertura.append(f"**{label}.** {texto_citado(modulo['content'], modulo.get('citations') or [])}")
        secao(f"Insumos de abertura · {nome}", "\n\n".join(abertura))
        secao(f"Neologia e Termos Associados · {nome}", _neologia_md(slot, canon_ids))

    foco = res.get("focus") or {}
    secao("Foco da Pesquisa", "\n\n".join(filter(None, (foco.get("intencao"), foco.get("content")))))
    for nome, todos in (res.get("blocos") or {}).items():
        aprovados = {bid: b for bid, b in todos.items() if artigo.bloco_aprovado(b)}
        sinteses = (res.get("sinteses") or {}).get(nome) or {}
        secao(f"Cards e blocos · {nome}", _cards_md(aprovados, sinteses))
        secao(f"Dimensões · {nome}", dimensoes_md(aprovados))
    secao("Taxonomia", taxonomia_md(res.get("taxonomia") or {}))
    secao("Relação e Tabelas Comparativas", _relacao_md(res.get("relation") or {}, nomes))
    secao("Inventário de Técnicas", _inventario_md(res.get("inventarios") or {}))

    # Confere as marcas das análises. O texto literal das fontes é transcrito sem edição.
    analises, _, _ = verify("\n\n".join(linhas), set(pool))
    adicionais = {cid: pool[cid] for cid in ids_in(analises) - canon_ids}
    fim = ["## Catálogo da Base canônica", _catalogo_md({cid: pool[cid] for cid in canon})]
    if adicionais:
        fim.extend(("## Outros trechos citados na pesquisa", _catalogo_md(adicionais)))
    return "\n\n".join([analises, *fim]) + "\n"
