"""Casos de referência das decisões da IA (Decisions API via MainServer, ~1 s por caso).

Protegem os acertos já validados: sinônimos fundidos, derivações e partes não fundidas, ruído removido,
termos técnicos mantidos e notas de trechos. Se um limite (rerank.py, synonyms.py) for alterado, rode:
    python -m pytest tests -q
"""
import pytest

from app.rerank import LEVELS, TERM_MIN, rate_passages, relevant_terms, sense_input
from app.synonyms import find_synonyms

pytestmark = pytest.mark.usefixtures("mainserver")

# (rótulos, termo-raiz, grupos que DEVEM ser fundidos, pares que NÃO podem ser fundidos)
SYNONYM_CASES = [
    (["Proéxis", "programação existencial", "autoproéxis", "maxiproéxis", "compléxis"], "Proéxis",
     [{"Proéxis", "programação existencial"}],
     [("Proéxis", "autoproéxis"), ("Proéxis", "maxiproéxis"), ("Proéxis", "compléxis")]),
    (["Serenão", "Homo sapiens serenissimus", "Serenologia", "serenismo"], None,
     [{"Serenão", "Homo sapiens serenissimus"}],
     [("Serenão", "Serenologia")]),
    (["ofiex", "oficina extrafísica", "Extrafisicologia", "tenepes"], None,
     [{"ofiex", "oficina extrafísica"}],
     [("ofiex", "tenepes"), ("ofiex", "Extrafisicologia")]),
    (["Evoluciólogo", "Homo sapiens evolutiologus", "evoluciólogo extrafísico", "Evoluciologia"], "Evoluciólogo",
     [{"Evoluciólogo", "Homo sapiens evolutiologus"}],
     [("Evoluciólogo", "evoluciólogo extrafísico"), ("Evoluciólogo", "Evoluciologia")]),
    (["Tenepes", "tarefa energética pessoal", "tenepessista", "ofiex", "passes para o escuro"], "Tenepes",
     [{"Tenepes", "tarefa energética pessoal"}],
     [("Tenepes", "tenepessista"), ("Tenepes", "ofiex")]),
    (["minipeça lúcida", "Maximecanismo", "maxiproéxis", "miniproéxis"], None,
     [],
     [("minipeça lúcida", "Maximecanismo"), ("maxiproéxis", "miniproéxis")]),
]


@pytest.mark.parametrize("labels,root,merged,separate", SYNONYM_CASES, ids=[c[0][0] for c in SYNONYM_CASES])
def test_sinonimos(labels, root, merged, separate):
    canon = find_synonyms(labels, root=root)["canonical"]
    for group in merged:
        heads = {canon[x] for x in group}
        assert len(heads) == 1, f"deveriam ser fundidos: {group} → {heads}"
        if root and root in group:
            assert heads == {root}, "o termo-raiz deve ser o canônico"
    for a, b in separate:
        assert canon[a] != canon[b], f"não deveriam ser fundidos: {a} ~ {b}"


# (termo, ruído, técnicos); candidatos podem levar o contexto do corpus, como no fluxo real
RELEVANCE_CASES = [
    ("Proéxis",
     ["maior mal", "rotinas", "líder", "Causa-efeito", "consciência", "Tratado"],
     ["maxiproéxis", "compléxis", "proéxis grupal", "recéxis", "Curso Intermissivo", "completismo"]),
    ("Tenepes",
     ["pessoas", "dia", "horário",
      {"term": "Manual", "snippet": "objetivando as leituras adicionais sobre a tenepes, existe o pequeno livro "
                                    "\"Manual da Tenepes\"."}],
     ["tenepessista", "ofiex", "epicon", "amparador", "energias",
      {"term": "passes para o escuro", "snippet": "Definição. Passes para o escuro: transmissão energética do "
                                                  "encarnado, incorporado por entidade extrafísica"}]),
]


@pytest.mark.parametrize("term,noise,technical", RELEVANCE_CASES, ids=[c[0] for c in RELEVANCE_CASES])
def test_ruido_e_termos_tecnicos(term, noise, technical):
    probs = relevant_terms(term, noise + technical)
    assert probs, "Decisions API não respondeu"
    name = lambda c: c["term"] if isinstance(c, dict) else c  # noqa: E731
    noisy_kept = [name(c) for c in noise if probs[name(c)] >= TERM_MIN]
    technical_lost = [name(c) for c in technical if probs[name(c)] < TERM_MIN]
    assert not noisy_kept, f"ruído mantido: {noisy_kept}"
    assert not technical_lost, f"termos técnicos removidos: {technical_lost}"


def test_nota_de_trechos():
    notes = rate_passages(
        sense_input("proéxis"),
        "Quanto este trecho DEFINE ou EXPLICA o conceito «proéxis», em vez de apenas mencioná-lo?",
        [
            "A proéxis é a programação existencial: o planejamento da vida intrafísica, feito antes do "
            "renascimento, com as tarefas evolutivas que a consciência se propõe a cumprir.",
            "Ontem, no curso, alguém comentou a proéxis de passagem antes do intervalo do café.",
        ],
        levels=LEVELS,
    )
    assert notes and notes[0] >= 0.7 and notes[1] <= 0.3, notes
