"""Exportação dos insumos do artigo a partir da pesquisa salva.

O arquivo é lido por outro programa (o Redactor do GhostWriter) e por pessoas. O formato tem versão no cabeçalho:
mudou um rótulo ou a ordem das partes, muda `VERSAO`. As partes são a ficha das obras, as análises (texto da IA) e o
catálogo (texto literal das fontes, com os campos de cada trecho). Dado que falta sai como «não consta».
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any

from . import acepcao, artigo, config, mainserver as ms, schema
from .catalogo import POR_ID
from .citations import ids_in, verify
from .corpus_context import parse_row
from .exportacao_pesquisa import (
    POLARIDADE,
    dimensoes,
    forma_md,
    item_bloco_md,
    marcas,
    taxonomia_md,
    texto_citado,
)
from .ficha import REL_LEVELS
from .receitas import RECEITAS
from .textutil import norm, plain

VERSAO = 2
NAO_CONSTA = "não consta"
ENCICLOPEDIAS = ("ecwv", "ec", "ec-all")
TIPOS = {
    "book": "livro", "structured_book": "livro em verbetes", "dictionary": "dicionário", "glossary": "glossário",
    "qa_sessions": "perguntas e respostas de minitertúlia (transcrição)", "interviews": "entrevista (transcrição)",
    "session_notes": "anotações pessoais de minitertúlias", "entry_notes": "anotações pessoais de verbetes",
}
#: Registros sem página, localizados pela data da sessão.
POR_DATA = ("qa_sessions", "interviews", "session_notes", "entry_notes")
CREDITOS = (("author", "Autor"), ("organizer", "Organizador"), ("editor", "Organizador"))
_NOTA_COM_TRECHOS = re.compile(r"«([^»]+)» \(([T\d, ]+)\)")
_ROTULO_SECAO = re.compile(r"[\W_]*(\w+logia)\b")


def _campos(pares) -> str:
    return "\n".join(f"- **{rotulo}:** {valor}" for rotulo, valor in pares if valor)


def _dicts(obj: Any, index: str = "") -> Iterator[tuple[str, dict[str, Any]]]:
    """Cada dicionário do resultado com o `indexId` dele ou o da lista que o contém."""
    if isinstance(obj, dict):
        index = str(obj.get("indexId") or index)
        yield index, obj
        obj = obj.values()
    elif not isinstance(obj, list):
        return
    for filho in obj:
        yield from _dicts(filho, index)


def _datas(res: dict[str, Any]) -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    """As datas dos registros já lidos pela pesquisa: por (fonte, parágrafo) e, na Enciclopédia, por nº do verbete."""
    linhas: dict[tuple[str, str], str] = {}
    verbetes: dict[str, str] = {}
    for index, item in _dicts(res):
        meta = item.get("meta")
        meta = {m.get("key"): m.get("value") for m in meta if isinstance(m, dict)} if isinstance(meta, list) else {}
        data = str(meta.get("date") or item.get("date") or "")
        if m := re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", data):
            data = f"{m[3]}.{m[2]}.{m[1]}"
        elif m := re.fullmatch(r"(\d\d)/(\d\d)/(\d{4})", data):
            data = f"{m[1]}.{m[2]}.{m[3]}"
        else:
            continue
        if item.get("row") is not None:
            linhas.setdefault((index, str(item["row"])), data)
        if index in ENCICLOPEDIAS and (numero := item.get("number") or meta.get("number")):
            verbetes.setdefault(str(numero), data)
    return linhas, verbetes


def _fichas() -> dict[str, dict[str, Any]] | None:
    """Os dados bibliográficos de cada obra no catálogo do MainServer; None se ele não responde."""
    try:
        documentos = ms.lexical_catalog()["documents"]
    except ms.SERVICE_ERRORS:
        return None
    fichas = {str(d.get("index_id")): dict(d.get("metadata") or {}) for d in documentos}
    # o glossário cita a Enciclopédia por um ID antigo, fora do catálogo
    fichas.setdefault("ec", fichas.get("ecwv") or {})
    return fichas


def _obras(pool, fichas) -> dict[str, dict[str, Any]]:
    """As obras dos trechos, numeradas na ordem do catálogo: {título: {numero, ficha, indexId, ids}}."""
    obras: dict[str, dict[str, Any]] = {}
    for cid, trecho in pool.items():
        index = str(trecho.get("indexId") or "")
        ficha = (fichas or {}).get(index) or {}
        titulo = str(ficha.get("title") or trecho.get("source") or "Corpus da Conscienciologia")
        obra = obras.setdefault(titulo, {"numero": f"O{len(obras) + 1}", "ficha": ficha, "indexId": index, "ids": []})
        obra["ids"].append(cid)
    return obras


def _obras_md(obras) -> str:
    secoes = []
    for titulo, obra in obras.items():
        ficha = obra["ficha"]
        creditos: dict[str, list[str]] = {}
        for papel, rotulo in CREDITOS:
            for credito in ficha.get("credits") or []:
                if credito.get("role") == papel and credito.get("name"):
                    creditos.setdefault(rotulo, []).append(credito["name"])
        publicada = config.SOURCE_EDITIONS.get(obra["indexId"], (0, 0))[1]
        campos = _campos((
            ("Tipo", TIPOS.get(ficha.get("record_model"), ficha.get("record_model"))),
            *((rotulo, "; ".join(nomes)) for rotulo, nomes in (creditos or {"Autor": [NAO_CONSTA]}).items()),
            ("Subtítulo", ficha.get("subtitle")),
            ("Edição pesquisada", ficha.get("edition") or NAO_CONSTA),
            ("Ano", ficha.get("year") or NAO_CONSTA),
            ("1ª publicação", publicada),
            ("Editora", ficha.get("publisher") or NAO_CONSTA),
            ("Cidade", ficha.get("publication_place") or NAO_CONSTA),
            ("ISBN", ficha.get("isbn")),
            ("Trechos", marcas(obra["ids"])),
        ))
        secoes.append(f"### [{obra['numero']}] {titulo}\n\n{campos}")
    return "\n\n".join(secoes)


def _pertinencia_md(pool) -> str:
    linhas = []
    for nota in range(len(REL_LEVELS) - 1, -1, -1):
        if ids := [cid for cid, t in pool.items() if t.get("level") == nota]:
            linhas.append(f"- **{nota} de 4**, {REL_LEVELS[nota]['description']}: {marcas(ids)}")
    if ids := [cid for cid, t in pool.items() if t.get("level") is None]:
        linhas.append(f"- **Sem nota:** {marcas(ids)}")
    return "\n".join(linhas)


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
        # a forma com dois-pontos é o rótulo de uma seção do verbete, não uma locução
        limpas = [{**f, "form": plain(f["form"]).strip(" .")} for f in formas if ":" not in f["form"]]
        if limpas:
            linhas.extend((f"### {titulo}", "\n".join(forma_md(f, validas=canon_ids) for f in limpas)))
    if assoc.get("content") or assoc.get("hits"):
        refs = {norm(termo): (termo, [cid for cid in hits if cid in canon_ids])
                for termo, hits in (assoc.get("hits") or {}).items()}
        linhas.append("### Termos Associados")
        for linha in str(assoc.get("content") or "").splitlines():
            termo = next((k for k in map(norm, re.findall(r"\*\*(.+?)\*\*", linha)) if k in refs), None)
            linhas.append(texto_citado(linha, refs.pop(termo)[1]) if termo else linha)
        linhas.extend(texto_citado(f"- **{termo}**", ids) for termo, ids in refs.values() if ids)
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


def _identidade_md(slot, pool, *, com_locucoes: bool) -> str:
    """Definição e Sentido do conceito. A Definologia vale quando é mesmo a Definologia do verbete; se a pesquisa
    guardou outra seção dele no lugar, entra a definição do glossário."""
    defin = slot.get("definologia") or {}
    prim = (slot.get("glossary") or {}).get("primary") or {}
    sense = slot.get("sense") or {}
    texto = str(defin.get("text") or "")
    rotulo = _ROTULO_SECAO.match(texto)
    outra_secao = bool(rotulo and norm(rotulo[1]) != "definologia" and prim.get("text"))
    if outra_secao or not texto:
        texto, fonte = str(prim.get("text") or ""), prim.get("citation") or prim.get("source") or ""
    else:
        fonte = " · ".join(str(defin[k]) for k in ("verbete", "especialidade", "fonte", "autor") if defin.get(k))
    linhas = []
    if texto:
        alvo = norm(texto)
        refs = [cid for cid, t in pool.items() if alvo and norm(t["text"]) == alvo][:1]
        corpo = re.sub(r"^\s*Definologia\s*[.:]\s*", "", plain(texto))
        linhas.append(f"**Definologia.** {texto_citado(corpo, refs)}")
        if fonte and not refs:
            linhas.append(fonte)
    base = str(sense.get("base") or "")
    if base and not (outra_secao and norm(base) == norm(defin["text"])):
        linhas.append(base)
    if natureza := sense.get("natureza"):
        linhas.append(f"**Natureza.** {natureza if natureza != 'fenomeno' else 'fenômeno'}")
    if polaridade := sense.get("polaridade"):
        linhas.append(f"**Polaridade.** {POLARIDADE.get(polaridade, polaridade)}")
    # as notas trazem instruções às etapas da pesquisa: aqui só entram as palavras e os trechos delas
    for nota in sense.get("notes") or []:
        if nota.get("key") == "locucoes" and not com_locucoes:
            continue
        if pares := _NOTA_COM_TRECHOS.findall(nota.get("text") or ""):
            itens = "; ".join(f"«{forma}» {marcas(re.findall(r'T[0-9]+', ids))}" for forma, ids in pares)
            linhas.append(f"**{nota['label']}.** {itens}")
    return "\n\n".join(linhas)


def _dimensoes_md(blocos) -> str:
    """As Dimensões como índice: o texto de cada item está nos Cards e blocos."""
    return "\n\n".join(
        f"### {titulo}\n\n" + "\n".join(
            texto_citado(f"- {item['titulo']}", [*_ids_em_ordem(item["texto"]), *(item.get("citacoes") or [])])
            for item in itens)
        for titulo, itens in dimensoes(blocos)
    )


def _ids_em_ordem(texto: str) -> list[str]:
    return sorted(ids_in(texto), key=lambda cid: int(cid[1:]))


def _com_contexto(pool, citacoes) -> dict[str, dict[str, Any]]:
    """Cada trecho com o texto inteiro que a IA leu. A Base canônica guarda o parágrafo principal; as citações, o
    bloco de parágrafos que o contém. `linhas` são as posições dos parágrafos presentes no texto."""
    inteiros = {str(c.get("id")): c for c in citacoes if isinstance(c, dict)}
    out = {}
    for cid, trecho in pool.items():
        salvo = inteiros.get(cid) or {}
        texto, cortado = str(trecho["text"]), bool(trecho.get("trimmed"))
        maior = str(salvo.get("text") or "")
        if len(maior) > len(texto) and norm(texto) in norm(maior):
            texto, cortado = maior, bool(salvo.get("trimmed"))
        principal = (parse_row(trecho.get("row")) or (None,))[0]
        lidas = [int(x) for x in trecho.get("contextRows") or []]
        partes = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n\n")
        linhas = [principal] if principal else []
        if len(lidas) > 1 and len(partes) == len(lidas):
            linhas = lidas
            texto = partes[0]
            for antes, depois, parte in zip(lidas, lidas[1:], partes[1:], strict=False):
                texto += ("\n\n[…]\n\n" if depois - antes > 1 else "\n\n") + parte
        out[cid] = {**trecho, "literal": texto, "cortado": cortado, "principal": principal, "linhas": linhas,
                    "faltam": [x for x in lidas if x not in linhas]}
    return out


def _citacao_md(texto: str) -> str:
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(f"> {linha}".rstrip() for linha in linhas)


def _literal_md(texto: str, modelo: str) -> str:
    if modelo == "qa_sessions" and "\n" in texto:
        pergunta, resposta = texto.split("\n", 1)
        if pergunta.rstrip().endswith("?"):
            return f"**Pergunta**\n\n{_citacao_md(pergunta)}\n\n**Resposta**\n\n{_citacao_md(resposta.strip())}"
    return _citacao_md(texto)


def _repetidos(trechos) -> dict[str, list[str]]:
    """Os trechos da mesma fonte que têm parágrafos em comum. O enunciado de uma lista não conta."""
    donos: dict[tuple[str, int], list[str]] = {}
    for cid, t in trechos.items():
        for linha in t["linhas"]:
            if linha != t.get("leadRow"):
                donos.setdefault((str(t.get("indexId")), linha), []).append(cid)
    out: dict[str, set[str]] = {}
    for ids in donos.values():
        for cid in ids:
            out.setdefault(cid, set()).update(x for x in ids if x != cid)
    return {cid: sorted(v, key=lambda x: int(x[1:])) for cid, v in out.items() if v}


def _catalogo_md(trechos, obras, datas, termos) -> str:
    por_id = {cid: (titulo, obra) for titulo, obra in obras.items() for cid in obra["ids"]}
    repetidos = _repetidos(trechos)
    linhas_datas, verbetes = datas
    secoes = []
    for cid in sorted(trechos, key=lambda cid: int(cid[1:])):
        t = trechos[cid]
        titulo, obra = por_id[cid]
        index, numero = str(t.get("indexId") or ""), str(t.get("number") or "")
        modelo = str(obra["ficha"].get("record_model") or "")
        verbete = index in ENCICLOPEDIAS
        ref = artigo.formatar_citacao_bibliografica(t)
        pagina = re.sub(r"^p\.\s*", "", str(t.get("page") or "").strip())
        data = linhas_datas.get((index, str(t.get("row")))) or (verbetes.get(numero) if verbete else "")
        paragrafos = ", ".join(f"{x} (principal)" if x == t["principal"] else str(x) for x in t["linhas"])
        if t["faltam"]:
            paragrafos += f"; contexto não salvo: {', '.join(map(str, t['faltam']))}"
        forma = plain(str(t.get("form") or ""))
        campos = _campos((
            ("Obra", f"[{obra['numero']}] {titulo}"),
            ("Autor", t.get("author")),
            ("Verbete" if verbete or modelo in ("dictionary", "glossary", "entry_notes") else "Capítulo", ref["capitulo"]),
            ("Seção", ref["secao"]),
            ("Número", numero),
            ("Página", pagina or ("" if verbete or modelo in POR_DATA else NAO_CONSTA)),
            ("Data", data or (NAO_CONSTA if verbete or modelo in POR_DATA else "")),
            ("Pertinência", f"{t['level']} de 4" if t.get("level") is not None else ""),
            ("Termo no trecho", forma if forma and norm(forma) not in termos else ""),
            ("Parágrafos", paragrafos if len(t["linhas"]) > 1 or t["faltam"] else ""),
            ("Repete parágrafos de", marcas(repetidos.get(cid) or [])),
            ("Texto", "cortado no limite de caracteres da pesquisa" if t["cortado"] else ""),
        ))
        secoes.append(f"### [{cid}]\n\n{campos}\n\n{_literal_md(t['literal'], modelo)}")
    return "\n\n".join(secoes)


COMO_USAR = """O arquivo tem três partes de valor diferente:

1. **Obras consultadas**: os dados bibliográficos da edição pesquisada, a mesma de onde vêm as páginas. O ano da 1ª publicação é só histórico.
2. **Análises da pesquisa**: texto escrito por IA. Serve de roteiro para achar temas, relações e lacunas. Não é fonte, não se cita e não se copia.
3. **Fontes**: a transcrição literal dos trechos. Só daqui sai citação.

Cada marca [T#] das análises remete ao trecho de mesmo número nas fontes, e cada [O#] do trecho, à obra. Antes de usar uma afirmação, confira no trecho se ele a sustenta. Afirmação sem [T#] não tem apoio conferido.

Anotações pessoais (EDU) são só pista: ajudam a procurar e não se citam. Minitertúlia só se cita com a data; se ela não consta, o trecho também é só pista.

Nos trechos, «[…]» marca texto omitido. A página e a seção são as do parágrafo principal. «Não consta» indica dado que falta na pesquisa: não o complete por suposição. Trechos ligados por «Repete parágrafos de» contam como uma fonte só. Em «Termo no trecho» está a palavra próxima que levou a ele, quando não é o próprio termo."""


def exportar(data: dict[str, Any]) -> str:
    res = data.get("result") or {}
    settings = data.get("settings") or {}
    canon = artigo.canon_pool(res, incluir_citacoes=False)
    if settings.get("researchMode") == "corpus" or not canon:
        raise artigo.ArtigoIndisponivel("A exportação requer uma pesquisa Deep Research com Base canônica.")
    pool = artigo.canon_pool(res)
    fichas = _fichas()
    canon_ids = set(canon)
    termo = str(data.get("term") or "")
    conceitos = schema.conceitos(res, termo)
    nomes = (res.get("multi") or {}).get("parts") or [nome for nome, _ in conceitos]
    linhas = []
    if nomes != [termo]:
        linhas.append(f"**Conceitos.** {', '.join(nomes)}")
    for nome in nomes:
        if acepcao_texto := acepcao.resolved_sense(nome, settings, main_term=termo, result=res):
            linhas.append(f"**Acepção estudada · {nome}.** {acepcao_texto}")
    if especialidades := artigo.especialidades_atestadas(res):
        linhas.append(f"**Especialidades atestadas.** {', '.join(especialidades)}")

    def secao(titulo: str, conteudo: str) -> None:
        if conteudo:
            linhas.append(f"## {titulo}\n\n{conteudo}")

    for nome, slot in conceitos:
        locucoes = ((slot.get("neologia") or {}).get("locutions") or {}).get("groups")
        secao(f"Identidade e Sentido · {nome}", _identidade_md(slot, canon, com_locucoes=not locucoes))
        mods = slot.get("modules") or {}
        abertura = []
        for chave, label in (("etimologia", "Etimologia"), ("sinonimologia", "Sinonimologia"),
                             ("antonimologia", "Antonimologia")):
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
        secao(f"Dimensões · {nome}", _dimensoes_md(aprovados))
    secao("Taxonomia", taxonomia_md(res.get("taxonomia") or {}))
    secao("Relação e Tabelas Comparativas", _relacao_md(res.get("relation") or {}, nomes))
    secao("Inventário de Técnicas", _inventario_md(res.get("inventarios") or {}))

    # Confere as marcas das análises. O texto literal das fontes é transcrito sem edição.
    analises, _, _ = verify("\n\n".join(linhas), set(pool))
    adicionais = {cid: pool[cid] for cid in ids_in(analises) - canon_ids}
    usados = _com_contexto({**{cid: pool[cid] for cid in canon}, **adicionais}, res.get("citations") or [])
    obras = _obras(usados, fichas)
    datas = _datas(res)
    termos = {norm(termo), *map(norm, nomes)}

    def catalogo(ids) -> str:
        return _catalogo_md({cid: usados[cid] for cid in ids}, obras, datas, termos)

    cabecalho = {
        "formato": "insumos-deepresearch", "versao": VERSAO, "termo": termo,
        **({"conceitos": list(nomes)} if list(nomes) != [termo] else {}),
        "pesquisa": str(data.get("id") or ""), "trechos": len(usados), "obras": len(obras),
    }
    partes = [
        "---\n" + "\n".join(
            f"{k}: {v if k in ('formato', 'versao') else json.dumps(v, ensure_ascii=False)}" for k, v in cabecalho.items()
        ) + "\n---",
        f"# Insumos do artigo · {termo}",
        f"## Como usar\n\n{COMO_USAR}",
        "**Atenção:** a ficha das obras não pôde ser lida, porque o servidor do corpus não respondeu. Exporte de novo "
        "com ele no ar." if fichas is None else "",
        f"## Obras consultadas\n\n{_obras_md(obras)}",
        f"## Trechos por pertinência\n\n{_pertinencia_md(usados)}",
        "# Análises da pesquisa",
        "Texto escrito por IA: roteiro, não fonte.",
        analises,
        "# Fontes",
        f"## Catálogo da Base canônica\n\n{catalogo(canon)}",
        f"## Outros trechos citados na pesquisa\n\n{catalogo(adicionais)}" if adicionais else "",
    ]
    return "\n\n".join(filter(None, partes)) + "\n"
