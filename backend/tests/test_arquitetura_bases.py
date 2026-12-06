"""Guarda da regra das três bases (docs/adr/0001-tres-bases-sem-excecoes.md, «A regra»).

O app lê o corpus de quatro modos, e só quatro: leitura de conteúdo (só na formação da base de entrada), leitura da
língua (vocabulário: formas, contagens, sinônimos; nunca entrega trecho a card, tela ou citação), leitura de apoio
(o entorno ou o verbete inteiro de um trecho da canônica) e consulta livre (a Busca Corpus, à parte da pesquisa;
emenda de 06/12/2026). Cada módulo que consulta o corpus está numa categoria,
com as consultas que faz. Um módulo novo, ou uma consulta nova num módulo da lista, faz este teste falhar: antes de
pôr na lista, decida com o usuário em que categoria ele está.
"""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"

# as consultas ao corpus do cliente do MainServer (mainserver.py)
SEARCH = {"occurrences", "occurrences_all", "occurrences_multi", "occurrences_ordered", "occurrences_forms",
          "boolean_search", "semantic_overview", "term_context", "verbete_full", "paragraphs"}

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
        "speller.py": {"occurrences", "term_context", "llm(rag=True)"},  # a Porteira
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

# o cliente de contagens do tesauro local (thesaurus.service._corpus): leitura da língua, e a formação da base de
# entrada (as contagens do Panorama) e o total de registros do corpus (metadado, no grafo)
CORPUS_CLIENT = {"contagens.py", "speller.py", "run_lexical.py", "graph.py", "thesaurus/service.py",
                 "thesaurus/hyphen.py"}


def _allowed() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for mods in CATEGORIES.values():
        for m, calls in mods.items():
            out.setdefault(m, set()).update(calls)
    return out


def _calls() -> tuple[dict[str, set[str]], set[str]]:
    found: dict[str, set[str]] = {}
    client: set[str] = set()
    for f in sorted(APP.rglob("*.py")):
        rel = f.relative_to(APP).as_posix()
        if rel == "mainserver.py":
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute):
                continue
            if isinstance(n.func.value, ast.Name) and n.func.value.id == "ms":
                if n.func.attr in SEARCH:
                    found.setdefault(rel, set()).add(n.func.attr)
                if n.func.attr == "llm" and any(k.arg == "rag" and isinstance(k.value, ast.Constant) and k.value.value is True
                                                for k in n.keywords):
                    found.setdefault(rel, set()).add("llm(rag=True)")
            if n.func.attr == "_corpus":
                client.add(rel)
    return found, client


def test_cada_modulo_que_le_o_corpus_tem_categoria():
    found, _ = _calls()
    allowed = _allowed()
    extra = {m: sorted(fs - allowed.get(m, set())) for m, fs in found.items() if fs - allowed.get(m, set())}
    assert not extra, f"consulta ao corpus sem categoria (conteúdo, língua ou apoio): {extra}"


def test_nenhum_modulo_em_duas_categorias():
    seen: dict[str, str] = {}
    for cat, mods in CATEGORIES.items():
        for m in mods:
            assert m not in seen, f"{m} em «{seen[m]}» e em «{cat}»"
            seen[m] = cat


def test_o_cliente_de_contagens_so_nos_lugares_previstos():
    _, client = _calls()
    assert client <= CORPUS_CLIENT, f"contagem no corpus fora de contagens.py: {sorted(client - CORPUS_CLIENT)}"


def test_ninguem_fala_com_o_mainserver_por_fora_do_cliente():
    """As funções internas do cliente (`ms._session`, `ms._url`, `ms._check`) escapariam da lista acima."""
    fora = sorted(f.relative_to(APP).as_posix() for f in APP.rglob("*.py") if f.name != "mainserver.py"
                  for n in ast.walk(ast.parse(f.read_text(encoding="utf-8")))
                  if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "ms"
                  and n.attr in ("_session", "_url", "_check"))
    assert not fora, f"chamada ao MainServer por fora do cliente: {fora}"
