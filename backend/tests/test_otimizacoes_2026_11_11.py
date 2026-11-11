"""Testes das otimizações arquiteturais de 11/11/2026 (Etapas 1 a 6 do plano), sem rede."""
from __future__ import annotations

import json
import threading
from types import SimpleNamespace

from app import blocks, funnel, mainserver as ms, prompts, review, sentido, steps, usage
from app.storage import write_json_atomic


def test_etapa1_modulo_usage_desacoplado_e_reexportado():
    """Etapa 1: a contabilização de uso/custos vive em usage.py e continua acessível por steps.py."""
    assert steps._llm_summary is usage._llm_summary
    assert steps._by_card is usage._by_card
    assert steps.add_graph_usage is usage.add_graph_usage


def test_etapa2_natureza_ontologica_generalista_pelo_sentido():
    """Etapa 2: inferência generalista da natureza ontológica pelo termo e pelo gênero próximo da definição."""
    assert sentido.infer_natureza("consciência", "A consciência é o próprio ser intrafísico ou extrafísico.") == "ser"
    assert sentido.infer_natureza("Paracérebro", "O paracérebro é o cérebro extrafísico do psicossoma.") == "ser"
    assert sentido.infer_natureza("recin", "A recin é a reciclagem intraconsciencial dos trafares.") == "processo"
    assert sentido.infer_natureza("reurbex", "**Definição.** A *reurbex,* ou *reurb*anização *ex*trafísica, é a mudança para melhor.") == "processo"
    assert sentido.infer_natureza("tenepes", "A tenepes é a tarefa energética pessoal diária.") == "processo"
    assert sentido.infer_natureza("cosmoeticidade", "A cosmoeticidade é a qualidade ou atributo evolutivo.") == "qualidade"
    assert sentido.infer_natureza("clarividência viajora", "A clarividência viajora é o fenômeno parapsíquico.") == "fenomeno"
    note = sentido.natureza_note("Paracérebro", "ser")
    assert "NATUREZA DO CONCEITO («Paracérebro»): ser" in note and "Decorre:" in note and "Opõe:" in note
    # o Grafo Relacional figura entre os leitores do Sentido de base
    base_readers = next(g["items"] for g in sentido.READERS if g["group"] == "base")
    assert any(r["name"] == "Grafo relacional" for r in base_readers)


def test_etapa3_funil_deduplica_trechos_antes_da_decisions(monkeypatch):
    """Etapa 3: parágrafos repetidos na mesma chamada de rate_and_tag não são tarifados em duplicidade."""
    asked: list[dict] = []

    def fake_decide(_input, questions, **k):
        asked.extend(questions)
        return [{"name": q["name"], "type": q["type"], "score": 3,
                 "probabilities": [{"value": "definicao", "probability": 0.9}]} for q in questions]

    monkeypatch.setattr(funnel.ms, "decide", fake_decide)
    texts = [
        "A tenepes é a tarefa energética pessoal diária assistencial.",
        "A tenepes é a tarefa energética pessoal diária assistencial.",  # duplicata exata
        "Outro parágrafo distinto sobre a tenepes.",
    ]
    out = funnel.rate_and_tag("base", "Pergunta?", texts, aspects=True)
    # 2 textos únicos × 2 perguntas (score + aspect) = 4 perguntas enviadas (e não 6)
    assert len(asked) == 4
    assert out is not None and len(out) == 3
    assert out[0] == out[1] and out[0]["relevance"] == 0.75


def test_etapa3_triagem_ignora_camadas_nao_aceitas_pelo_bloco(monkeypatch):
    """Etapa 3: a triagem de blocos não cobra Decisions API por camadas que o bloco descarta (ex.: vizinhança)."""
    asked: list[dict] = []

    def fake_decide(_input, questions, **k):
        asked.extend(questions)
        return [{"name": q["name"], "type": "score", "score": 4} for q in questions]

    monkeypatch.setattr(blocks.ms, "decide", fake_decide)
    entries = [
        {"source": "LO", "indexId": "lo", "item": {"row": 1, "text": "Trecho do núcleo.", "layer": "nucleo"}},
        {"source": "LO", "indexId": "lo", "item": {"row": 2, "text": "Trecho da família.", "layer": "familia"}},
        {"source": "LO", "indexId": "lo", "item": {"row": 3, "text": "Trecho da vizinhança.", "layer": "vizinhanca"}},
    ]
    got = blocks.triage("base", "Proéxis", entries, ["especialidades", "analogias_atributos"])
    assert got is not None
    # especialidades só aceita 'nucleo' (índice 0); analogias_atributos aceita 'nucleo' e 'familia' (índices 0 e 1);
    # 'vizinhanca' (índice 2) não é perguntada em nenhum bloco
    names = {q["name"] for q in asked}
    assert names == {"especialidades|0|0", "analogias_atributos|0|0", "analogias_atributos|0|1"}
    assert got["especialidades"] == [10.0, None, None]
    assert got["analogias_atributos"] == [10.0, 10.0, None]


def test_etapa5_antagonicos_filtra_construcoes_por_negacao_e_usa_natureza_do_sentido(monkeypatch):
    """Etapa 5: construções por negação («Não-X», «Ausência de X», «Falta de X») saem determinísticamente em
    typed_lines, e a natureza «ser» do Sentido prevalece mesmo em chamada isolada do card."""
    items = [
        {"termo": "Não-consciência", "tipo": "opoe", "explicacao": "negação artificial [T1]"},
        {"termo": "Ausência de lucidez", "tipo": "opoe", "explicacao": "outra negação [T2]"},
        {"termo": "Falta de cosmoética", "tipo": "bloqueia", "explicacao": "mais uma negação [T3]"},
        {"termo": "Matéria bruta", "tipo": "opoe", "explicacao": "oposto real no corpus [T4]"},
    ]
    lines, removed = prompts.typed_lines("analogias_antagonicos", items, "processo")
    assert lines == ["- **Matéria bruta:** Opõe: oposto real no corpus [T4]"]
    assert removed == 3

    # Em _module_payload, se o Sentido já define o conceito como «ser», mesmo que o modelo diga «processo», vale «ser»
    monkeypatch.setattr(ms, "llm", lambda *a, **k: json.dumps({
        "natureza": "processo",
        "itens": [
            {"termo": "Dispersão", "tipo": "bloqueia", "explicacao": "impede [T1]"},
            {"termo": "Subconsciência", "tipo": "opoe", "explicacao": "oposto [T2]"},
        ],
    }))
    payload = steps._module_payload(
        "analogias_antagonicos", "Paracérebro", {}, [], canon="sys",
        sense="O paracérebro é o cérebro extrafísico do psicossoma.",
    )
    assert payload["natureza"] == "ser"
    assert payload["content"] == "- **Subconsciência:** Opõe: oposto [T2]"
    assert payload["tipoRemoved"] == 1


def test_etapa5_revisor_passa_versao_atual_e_impede_regressao_vazia(monkeypatch):
    """Etapa 5: a instrução de refação inclui a versão atual do card, e se o redo voltar vazio/com erro quando havia
    conteúdo válido, preserva-se a 1ª versão."""
    instr = review.instruction("Remova o item X.", "- **Item Y:** válido [T1]")
    assert review.CURRENT_CARD_RULE in instr and "- **Item Y:** válido [T1]" in instr

    monkeypatch.setattr(ms, "llm", lambda *a, **k: json.dumps({
        "cards": [{"card": "analogias_antagonicos", "veredito": "refazer", "motivo": "m", "instrucao": "i"}],
    }))
    run = SimpleNamespace(st={}, term="Consciência", r={}, feed_lock=threading.Lock(), warnings=SimpleNamespace(add=lambda _: None),
                          tagged=lambda *a, **k: None)
    cards = {"analogias_antagonicos": {"label": "Antagônicos", "content": "- **Energia:** Opõe: x [T1]", "error": None, "ms": 0}}
    # Redo que regressa para vazio (sem nota de domínio): a versão anterior é preservada
    review.run_review(run, "Consciência", "", cards,
                      {"analogias_antagonicos": lambda _i: {"label": "Antagônicos", "content": "", "error": None, "ms": 0}}, "")
    assert cards["analogias_antagonicos"]["content"] == "- **Energia:** Opõe: x [T1]"
    assert cards["analogias_antagonicos"]["review"]["status"] == "refeito"


def test_etapa6_prefixo_invariante_no_canon_system_e_cache_sqlite(tmp_path, monkeypatch):
    """Etapa 6: o prefixo de canon_system até o fim do SENTIDO DO TERMO é idêntico entre a base canônica e as bases
    temáticas (favorecendo o Prompt Caching da OpenAI), e o cache do LLM grava em SQLite WAL com migração de .json."""
    sense = "A proéxis é a programação existencial."
    sys_canon = prompts.canon_system("Proéxis", sense, "[T1]\nTexto 1", 1, True, thematic=False)
    sys_them = prompts.canon_system("Proéxis", sense, "[T2]\nTexto 2", 1, True, thematic=True, weak=True)
    cut = sys_canon.index(sense) + len(sense)
    assert sys_canon[:cut] == sys_them[:cut]

    # Teste de migração de arquivo .json legado para o SQLite WAL
    payload = {"model": "m", "systemPrompt": "s", "messages": [{"role": "user", "content": "u"}]}
    legacy_path = ms._cache_path(payload)
    write_json_atomic(legacy_path, {"content": "do json legado", "model": "m", "effort": "low"})
    got = ms._cache_get(payload)
    assert got and got["content"] == "do json legado"
    legacy_path.unlink()
    # Mesmo após remover o .json legado, a resposta já está no SQLite WAL
    got_sqlite = ms._cache_get(payload)
    assert got_sqlite and got_sqlite["content"] == "do json legado"


def test_fase2_tag_aspects_cobra_apenas_elegiveis_sem_aspecto(monkeypatch):
    """Fase 2 (Passo 2): tag_aspects classifica apenas os trechos que passaram ao funil canônico e ainda não têm
    aspecto, deduplicando textos repetidos."""
    asked: list[dict] = []

    def fake_decide(input_text, questions, **k):
        asked.extend(questions)
        return [{"name": q["name"], "type": "choice",
                 "probabilities": [{"value": "definicao", "probability": 0.9}]} for q in questions]

    monkeypatch.setattr(ms, "decide", fake_decide)
    entries = [
        {"source": "LO", "indexId": "lo", "item": {"text": "A proéxis é a programação existencial."}},
        {"source": "DAC", "indexId": "dac", "item": {"text": "A proéxis é a programação existencial."}},
        {"source": "EC", "indexId": "ec", "item": {"text": "Já tem aspecto.", "aspects": {"contextos": 0.8}}},
    ]
    funnel.tag_aspects("base", entries)
    # Apenas 1 pergunta enviada (o 3º já tinha aspecto, e o 1º e 2º têm o mesmo texto)
    assert len(asked) == 1 and asked[0]["type"] == "choice"
    assert entries[0]["item"]["aspects"] == {"definicao": 0.9}
    assert entries[1]["item"]["aspects"] == {"definicao": 0.9}
    assert entries[2]["item"]["aspects"] == {"contextos": 0.8}


def test_auditoria2_sentido_estreito_e_dedupe_interno_dossie():
    """1.5.013 (Ajustes 1 e 3): _def_head só dá prioridade de cabeçalho canônico se o título do verbete (quando
    informado) for o próprio termo ou flexão dele; e dedupe_into deduplica apenas entre as seções internas do dossiê,
    sem podar itens que apareçam em cards irmãos da aba Interrelações."""
    from app import corpus_sense
    from app.run_concept import ConceptSteps

    assert corpus_sense._def_head("**Definologia.** A *depuração* é o ato de depurar.")
    assert corpus_sense._def_head("**Definologia.** A *depuração* é o ato.", "Depuração", "depuração")
    assert corpus_sense._def_head("**Definologia.** As *depurações* são atos.", "Depurações", "depuração")
    assert not corpus_sense._def_head("**Definologia.** A *decantação de saberes* é a depuração.",
                                      "Decantação de Saberes", "decantação")
    assert "locução composta mais restrita" in corpus_sense._def_q("decantação")

    slot = {
        "dossie": (
            "### Definição nuclear\nDefinição [T1].\n\n"
            "### Características\n- **Autodiscernimento:** traço citado no dossiê [T2]\n- **Cosmoética:** eixo [T3]\n\n"
            "### Relações conceituais\n- **Cosmoética:** repetida na segunda lista do próprio dossiê [T3]\n"
            "- **Tenepes:** veículo [T4]"
        ),
        "modules": {
            "analogias_atributos": {"content": "- **Autodiscernimento:** Decorre: amplia [T2]"},
        },
    }
    ConceptSteps.dedupe_into(SimpleNamespace(), slot)
    # Autodiscernimento permanece no dossiê mesmo estando em analogias_atributos; Cosmoética sai da 2ª seção interna
    assert "**Autodiscernimento:**" in slot["dossie"]
    assert slot["dossie"].count("**Cosmoética:**") == 1
    assert slot["dossieDeduped"] == 1


def test_auditoria2_esforco_cards_conceito_e_orquestrador_low(monkeypatch):
    """1.5.013 (Ajustes 4 e 5): orquestrador usa effort low por padrão; cards conceituais em _module_payload e
    _analogias_payload sobem de low para medium quando st usa o esforço padrão, mantendo Terminologia em low."""
    from app.config import DEFAULTS, role_model

    assert DEFAULTS["orchestratorEffort"] == "low"
    assert role_model({}, "orquestrador") == ("gpt-6.1-terra", "low")

    efforts: list[tuple[str, str]] = []

    def fake_llm(sys_p, user_p, *, model, effort, **kw):
        efforts.append((model, effort))
        return json.dumps({"natureza": "processo", "itens": []}) if "response_schema" in kw else "- **Item:** ok [T1]"

    monkeypatch.setattr(ms, "llm", fake_llm)
    # Card conceitual (cite=True) com effort padrão ("low") sobe para "medium"
    steps._module_payload("analogias_atributos", "Recin", {}, [], canon="sys")
    # Card lexical/Terminologia (cite=False) permanece em "low"
    steps._module_payload("etimologia", "Recin", {}, [])
    assert efforts[0] == ("gpt-6-luna", "medium")
    assert efforts[1] == ("gpt-6-luna", "low")


def test_auditoria3_sentido_traits_fallback_natureza_sem_definicao_e_palavra_partida():
    """1.5.014: sense_text usa até 2 traits quando definers==0; infer_natureza deduz natureza pelo próprio termo quando
    sense_text está vazio; term_regexes e own_term reconhecem palavra com prefixo partido («de puração»)."""
    from app import corpus_sense
    from app.run_common import own_term
    from app.textutil import contains_term, term_regexes

    # 1) Fallback de traits em corpus_sense.sense_text quando items está vazio
    cs = {
        "items": [],
        "definers": 0,
        "more": [
            {"source": "DAC", "page": "120", "text": "**Definologia.** A *decantação de saberes* é a depuração.", "trait": True},
            {"source": "LO", "page": "450", "text": "A decantação das parapatologias exige teática.", "trait": True},
            {"source": "LO", "page": "900", "text": "Terceiro traço excedente.", "trait": True},
        ],
    }
    stext = corpus_sense.sense_text(cs)
    assert stext.startswith("(Traços ou aplicações do termo no corpus")
    assert "[DAC, p. 120]" in stext and "[LO, p. 450]" in stext and "[LO, p. 900]" not in stext

    # 2) infer_natureza mesmo com sense_text vazio
    assert sentido.infer_natureza("decantação", "") == "processo"
    assert sentido.infer_natureza("autodecantação", "") == "processo"
    assert sentido.infer_natureza("Paradireitologia", "") == "processo"
    assert sentido.infer_natureza("cosmoeticidade", "") == "qualidade"
    assert sentido.infer_natureza("clarividência viajora", "") == "fenomeno"

    # 3) Palavra partida por quebra tipográfica («de puração» -> «depuração»)
    pats = term_regexes("depuração")
    assert contains_term("A catarse cosmoética é a de puração intencional da consciência.", pats)
    rows = [{"text": "A catarse cosmoética é a de puração intencional da consciência.", "layer": "sinonimos",
             "via": "sinonimo", "form": "purificação"}]
    own_term(rows, "depuração")
    assert rows[0] == {"text": rows[0]["text"], "form": "depuração"}




