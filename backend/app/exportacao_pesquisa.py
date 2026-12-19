"""Conteúdo de estudo compartilhado pelas exportações da pesquisa salva."""
from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from typing import Any

from .citations import ids_in
from .textutil import norm

POLARIDADE = {"homeostatico": "homeostática", "nosografico": "nosográfica", "neutro": "neutra"}

EIXOS_DIMENSOES = (
    ("Exige (requisitos e atributos)", (("atributologia", ("exige",)), ("criteriologia", ("exige",)))),
    ("Mobiliza", (("atributologia", ("mobiliza",)),)),
    ("Favorece", (("criteriologia", ("favorece",)),)),
    ("Desenvolve", (("atributologia", ("desenvolve",)),)),
    ("Impede / Bloqueia", (("criteriologia", ("impede",)),)),
    ("Compromete", (("atributologia", ("compromete",)),)),
    ("Benefícios evolutivos", (("efeitologia", ("beneficio",)),)),
    ("Prejuízos / Desvios", (("efeitologia", ("prejuizo",)),)),
    ("Efeitos neutros", (("efeitologia", ("neutro",)),)),
    ("Veículos holossomáticos", (("holossomatologia", ("soma", "energossoma", "psicossoma", "mentalsoma", "paracerebro")),)),
    ("Qualificadores constitutivos", (("caracterologia", ("qualificador",)),)),
    ("Funções constitutivas", (("caracterologia", ("funcao",)),)),
    ("Papel em técnicas nomeadas", (("tecnicas_conscienciologia",
      ("e a tecnica", "finalidade", "etapa ou componente", "instrumento", "condicao de aplicacao")),)),
)


def norm_rotulo_dimensao(raw: Any) -> str:
    s = norm(str(raw or "")).strip("«»\"'.,;:()[] ")
    return re.sub(r"^(?:o|a|no|na)\s+", "", s)


def marcas(ids: Iterable[str]) -> str:
    return " ".join(f"[{cid}]" for cid in dict.fromkeys(ids))


def texto_citado(texto: str, ids: Iterable[str] = ()) -> str:
    citados = ids_in(texto)
    refs = marcas(cid for cid in ids if cid not in citados)
    return " ".join(filter(None, (texto, refs)))


def sentido_md(sense: dict[str, Any]) -> str:
    linhas = [sense.get("base") or ""]
    if natureza := sense.get("natureza"):
        linhas.append(f"**Natureza.** {natureza if natureza != 'fenomeno' else 'fenômeno'}")
    if polaridade := sense.get("polaridade"):
        linhas.append(f"**Polaridade.** {POLARIDADE.get(polaridade, polaridade)}")
    linhas.extend(f"**{n['label']}.** {n['text']}" for n in sense.get("notes") or [] if n.get("text"))
    return "\n\n".join(filter(None, linhas))


def taxonomia_md(tax: dict[str, Any]) -> str:
    linhas = [tax.get("criterioGeral") or ""]
    for g in tax.get("grupos") or tax.get("groups") or []:
        if g.get("id") == "singular":
            continue
        linhas.append(f"### {g.get('titulo') or g.get('title') or 'Grupo taxonômico'}")
        linhas.extend((g.get("criterio") or g.get("criteria") or "", g.get("sintese") or g.get("synthesis") or ""))
        linhas.append(marcas(g.get("items") or []))
        for sub in g.get("subgrupos") or []:
            linhas.append(f"#### {sub['titulo']}")
            linhas.append(texto_citado(sub.get("descricao") or "", sub.get("items") or []))
        for cid, nota in (g.get("itemNotes") or {}).items():
            linhas.append(f"- {marcas([cid])} **{nota['epigrafe']}.** {nota['sintese']}")
    if singulares := tax.get("singulares"):
        linhas.append("### Aportes Singulares")
        linhas.extend(f"- {marcas([s['id']])} **{s['rotulo']}.** {s['nota']}" for s in singulares)
    return "\n\n".join(filter(None, linhas))


def forma_md(forma: dict[str, Any], *, validas: set[str] | None = None) -> str:
    hits = [cid for cid in forma.get("hits") or [] if cid.startswith("T") and (validas is None or cid in validas)]
    pol = forma.get("polarity") or ""
    return " ".join(filter(None, (
        f"- **{forma['form']}.**",
        forma.get("gloss"), f"({POLARIDADE.get(pol, pol)})" if pol else "", marcas(hits),
    )))


def item_bloco_md(item: dict[str, Any]) -> str:
    rotulo = f" ({item['rotulo']})" if item.get("rotulo") else ""
    return f"- **{item['titulo']}**{rotulo}. {texto_citado(item['texto'], item.get('citacoes') or [])}"


def dimensoes(blocos: dict[str, Any]) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    for titulo, fontes in EIXOS_DIMENSOES:
        itens = [
            item
            for bid, rotulos in fontes
            for item in (blocos.get(bid) or {}).get("itens") or []
            if norm_rotulo_dimensao(item.get("rotulo")) in rotulos
        ]
        if itens:
            yield titulo, itens


def dimensoes_md(blocos: dict[str, Any]) -> str:
    return "\n\n".join(
        f"### {titulo}\n\n" + "\n".join(item_bloco_md(item) for item in itens)
        for titulo, itens in dimensoes(blocos)
    )
