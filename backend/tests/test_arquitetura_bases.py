"""Guarda da regra das três bases (docs/DECISOES.md, 0001).

O app lê o corpus de quatro modos, e só quatro: leitura de conteúdo (só na formação da base de entrada), leitura da
língua (vocabulário: formas, contagens, sinônimos; nunca entrega trecho a card, tela ou citação), leitura de apoio
(o entorno ou o verbete inteiro de um trecho da canônica) e consulta livre (a Busca Corpus, à parte da pesquisa;
emenda de 06/12/2026). Cada módulo que consulta o corpus está numa categoria,
com as consultas que faz. Um módulo novo, ou uma consulta nova num módulo da lista, faz este teste falhar: antes de
pôr na lista, decida com o usuário em que categoria ele está.

Toda leitura passa por `app/corpus_gate.py` (STATUS, item 8): a chamada diz a categoria
(`corpus_gate.conteudo.occurrences(...)`), e nenhum módulo fora da porta chama as leituras do cliente (`ms.*`).
"""
import ast
from pathlib import Path

import pytest

from app import corpus_gate

APP = Path(__file__).resolve().parents[1] / "app"

# as consultas ao corpus do cliente do MainServer (mainserver.py); `llm` só com rag=True
SEARCH = corpus_gate.LEITURAS - {"llm"}
# o nome da categoria na chamada (corpus_gate.<atributo>.<leitura>)
ATTR = {"conteúdo": "conteudo", "língua": "lingua", "apoio": "apoio", "consulta livre": "consulta_livre"}

CATEGORIES: dict[str, dict[str, set[str]]] = {
    # 1. leitura de conteúdo: a formação da base de entrada (a busca léxica e semântica, o verbete e o glossário como
    # trechos fixos, a relação, o termo raro)
    "conteúdo": {
        "run_lexical.py": {"occurrences", "boolean_search"},
        # as vitrines independentes (showcaseMode="independent"): busca própria de verbetes e pensatas, sem [T#]
        # (emenda de 06/12/2026 à ADR 0001)
        "run_side.py": {"semantic_overview", "occurrences"},
        "run_multi.py": {"occurrences", "boolean_search"},  # a relação; o conceito só sem a léxica (só semântica)
        "rare.py": {"occurrences_multi", "semantic_overview"},
        "steps.py": {"occurrences", "boolean_search"},  # o verbete pelo título e os verbetes do par: fixos
        "run_context.py": {"term_context"},  # o glossário: fixo
        # Mini-Funil do Modo BOT Aberto, com os verbetes-âncora da Enciclopédia (o BOT sai desligado no padrão)
        "bot/mini_funnel.py": {"occurrences_multi", "semantic_overview", "term_context", "verbete_full"},
    },
    # 2. leitura da língua: formas, contagens e sinônimos (devolve formas, números, posições e decisões)
    "língua": {
        "speller.py": {"occurrences", "term_context", "llm"},  # a Porteira
        "compound.py": {"occurrences", "boolean_search", "term_context"},  # a Porteira
        "thesaurus/service.py": {"occurrences_forms", "term_context"},
        "thesaurus/hyphen.py": {"occurrences_forms"},
        "contagens.py": {"occurrences_ordered"},  # a posição do primeiro parágrafo de cada obra (sem o trecho)
        # o juízo de sinônimos: o parágrafo com os dois termos lado a lado vai só à Decisions, para a decisão
        "synonyms.py": {"occurrences_multi"},
        # a acepção na Porteira (1.4.211): os parágrafos vão só à IA, que devolve rótulos e descrições
        "acepcao.py": {"occurrences"},
        # a família pelo radical na Porteira (1.5.000): um parágrafo por lema vai só à Decisions, para o sentido
        "radical.py": {"occurrences_multi"},
        # o motor unificado da Porteira (06/12/2026): o verbete homônimo (homonymous_verbete, que rare.py usa) dá
        # candidatos a sinônimo e a definição-âncora; os parágrafos com o termo dão o vetor da consulta e a âncora de
        # sentido da Decisions. Devolvem formas, vetores e decisões, nunca trechos a card, tela ou citação.
        "semantic_query.py": {"occurrences_multi", "verbete_full", "occurrences_ordered"},  # e o índice de Sinonímia
    },
    # 3. leitura de apoio: o entorno e o verbete inteiro de um trecho da canônica (sem trecho nem número novos)
    "apoio": {
        "clusters.py": {"paragraphs"},
        "corpus_context.py": {"paragraphs"},
        "showcase.py": {"verbete_full"},
        "megacons.py": {"occurrences", "verbete_full"},
        "run_neology.py": {"verbete_full"},
    },
    # 4. consulta livre (emenda de 06/12/2026): a Busca Corpus, ferramenta à parte da pesquisa; mostra o que o
    # usuário buscou, sem criar trecho da canônica, número [T#] nem base de card
    "consulta livre": {
        "routes_corpus.py": {"boolean_search", "occurrences"},
    },
}

# o cliente de contagens do tesauro local (thesaurus.service.corpus_stats): leitura da língua, e a formação da base de
# entrada (as contagens do Panorama) e o total de registros do corpus (metadado, no grafo)
CORPUS_CLIENT = {"contagens.py", "speller.py", "run_lexical.py", "graph.py", "thesaurus/service.py",
                 "thesaurus/hyphen.py"}


def _allowed() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for mods in CATEGORIES.values():
        for m, calls in mods.items():
            out.setdefault(m, set()).update(calls)
    return out


def _walk():
    for f in sorted(APP.rglob("*.py")):
        rel = f.relative_to(APP).as_posix()
        if rel in ("mainserver.py", "corpus_gate.py"):
            continue
        yield rel, ast.walk(ast.parse(f.read_text(encoding="utf-8")))


def _calls() -> tuple[dict[str, dict[str, set[str]]], set[str]]:
    """{módulo: {categoria: leituras}} das chamadas `corpus_gate.<categoria>.<leitura>(...)`, e os módulos que usam
    o cliente de contagens do tesauro local."""
    found: dict[str, dict[str, set[str]]] = {}
    client: set[str] = set()
    for rel, nodes in _walk():
        for n in nodes:
            if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute):
                continue
            cat = n.func.value
            if (isinstance(cat, ast.Attribute) and isinstance(cat.value, ast.Name) and cat.value.id == "corpus_gate"):
                found.setdefault(rel, {}).setdefault(cat.attr, set()).add(n.func.attr)
            if n.func.attr == "corpus_stats":
                client.add(rel)
    return found, client


def test_ninguem_le_o_corpus_por_fora_da_porta():
    fora = sorted({rel for rel, nodes in _walk() for n in nodes
                   if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                   and isinstance(n.func.value, ast.Name) and n.func.value.id == "ms"
                   and (n.func.attr in SEARCH or (n.func.attr == "llm" and any(
                       k.arg == "rag" and isinstance(k.value, ast.Constant) and k.value.value is True
                       for k in n.keywords)))})
    assert not fora, f"leitura do corpus por fora de corpus_gate: {fora}"


def test_cada_modulo_que_le_o_corpus_tem_categoria():
    found, _ = _calls()
    expected = {m: (ATTR[cat], calls) for cat, mods in CATEGORIES.items() for m, calls in mods.items()}
    errado = {m: sorted(cats) for m, cats in found.items() if m not in expected or set(cats) != {expected[m][0]}}
    assert not errado, f"leitura do corpus noutra categoria que a do módulo (ou sem categoria): {errado}"
    extra = {m: sorted(cats[expected[m][0]] - expected[m][1]) for m, cats in found.items()
             if cats[expected[m][0]] - expected[m][1]}
    assert not extra, f"consulta nova ao corpus num módulo da lista: {extra}"
    assert set(found) == set(expected), f"módulos na lista que já não leem o corpus: {sorted(set(expected) - set(found))}"


def test_cada_categoria_so_tem_as_leituras_que_a_regra_permite():
    for cat, mods in CATEGORIES.items():
        gate = getattr(corpus_gate, ATTR[cat])
        for m, calls in mods.items():
            assert calls <= gate.leituras, (cat, m, sorted(calls - gate.leituras))
    with pytest.raises(AttributeError):
        corpus_gate.apoio.semantic_overview  # o apoio não faz busca nova
    with pytest.raises(AttributeError):
        corpus_gate.consulta_livre.verbete_full


def test_a_porta_chama_o_cliente_na_hora(monkeypatch):
    """Quem troca `ms.occurrences` (os testes, com o FakeMS) troca a leitura de todos os módulos."""
    seen = []
    monkeypatch.setattr(corpus_gate.ms, "occurrences", lambda *a, **k: seen.append((a, k)) or {"ok": 1})
    monkeypatch.setattr(corpus_gate.ms, "llm", lambda *a, **k: k)
    assert corpus_gate.conteudo.occurrences("Proéxis", ["lo"], limit=3) == {"ok": 1}
    assert seen == [(("Proéxis", ["lo"]), {"limit": 3})]
    assert corpus_gate.lingua.llm("s", "u", model="m")["rag"] is True


def test_nenhum_modulo_em_duas_categorias():
    seen: dict[str, str] = {}
    for cat, mods in CATEGORIES.items():
        for m in mods:
            assert m not in seen, f"{m} em «{seen[m]}» e em «{cat}»"
            seen[m] = cat


def test_o_cliente_de_contagens_so_nos_lugares_previstos():
    _, client = _calls()
    assert client, "nenhum uso de thesaurus.service.corpus_stats achado: o nome mudou?"
    assert client <= CORPUS_CLIENT, f"contagem no corpus fora de contagens.py: {sorted(client - CORPUS_CLIENT)}"


def test_ninguem_fala_com_o_mainserver_por_fora_do_cliente():
    """As funções internas do cliente (`ms._session`, `ms._url`, `ms._check`) escapariam da lista acima."""
    fora = sorted(f.relative_to(APP).as_posix() for f in APP.rglob("*.py") if f.name != "mainserver.py"
                  for n in ast.walk(ast.parse(f.read_text(encoding="utf-8")))
                  if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "ms"
                  and n.attr in ("_session", "_url", "_check"))
    assert not fora, f"chamada ao MainServer por fora do cliente: {fora}"


# Regra 1 do DECISOES.md: o app fala com o corpus e com a IA só pelo MainServer. Um cliente de rede ou de provedor de
# IA importado fora destes módulos faz o teste falhar.
CLIENTES_DE_REDE = ("requests", "httpx", "urllib.request", "urllib3", "aiohttp", "http.client", "openai", "anthropic")
CLIENTES_PERMITIDOS = {
    "mainserver.py": {"requests"},  # o cliente do MainServer
    "thesaurus/corpus_stats.py": {"requests"},  # as contagens do corpus para o construtor do tesauro
    "interdisciplinar.py": {"http.client"},  # confere o trecho na página web que a IA citou; não chama IA
}


def _clientes(tree: ast.AST) -> set[str]:
    nomes = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom) and not n.level and n.module:
            mods = [n.module, *(f"{n.module}.{a.name}" for a in n.names)]  # também `from urllib import request`
        else:
            continue
        for m in mods:
            nomes |= {c for c in CLIENTES_DE_REDE if m == c or m.startswith(c + ".")}
    return nomes


def test_nenhum_cliente_de_rede_ou_de_ia_fora_do_mainserver():
    achados = {}
    for f in sorted(APP.rglob("*.py")):
        rel = f.relative_to(APP).as_posix()
        fora = _clientes(ast.parse(f.read_text(encoding="utf-8"))) - CLIENTES_PERMITIDOS.get(rel, set())
        if fora:
            achados[rel] = sorted(fora)
    assert not achados, f"cliente de rede ou de IA fora do MainServer (regra 1 do DECISOES.md): {achados}"


def test_o_guardiao_da_regra_1_acusa_um_cliente_novo():
    assert _clientes(ast.parse("import openai\nfrom httpx import Client\nfrom urllib import request")) == \
        {"openai", "httpx", "urllib.request"}
    assert not _clientes(ast.parse("from urllib.parse import quote\nfrom .requests import x"))
