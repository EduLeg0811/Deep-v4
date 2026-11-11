"""Auditoria de 03/11: especialidade principal, Sinonimologia conferida, Relações Interdisciplinares e epígrafes."""
from app import synonyms
from app.prompts import JSON_CARDS, specialty_line
from app.sistematizacao import _head
from app.steps import lead_specialties, main_specialty


def test_especialidade_principal_pelo_tesauro():
    assert main_specialty("paradireito") == "Paradireitologia"
    assert main_specialty("Proéxis") == "Proexologia"
    assert main_specialty("Paradireitologia") == "Paradireitologia"  # o termo já é a especialidade


def test_especialidades_conscienciologicas_comecam_pela_principal():
    content = "- **Cosmoeticologia:** cotejada [T16]\n- **Traforologia:** campo associado [T88]"
    out = lead_specialties(content, "paradireito", "Paradireitologia", "Cosmoeticologia").splitlines()
    assert out[0].startswith("- **Paradireitologia:**")  # a IA não trouxe: entra com explicação curta
    assert out[1] == "- **Cosmoeticologia:** cotejada [T16]"  # a do verbete, em segundo, com o texto da IA
    assert len(out) == 3
    # a principal igual à do verbete não se repete
    assert len(lead_specialties("", "cosmoética", "Cosmoeticologia", "Cosmoeticologia").splitlines()) == 1


def test_linha_da_especialidade():
    line = specialty_line("Cosmoeticologia", "Paradireitologia")
    assert "PRINCIPAL (a ciência do próprio conceito): Paradireitologia" in line and "VERBETE" in line
    assert "VERBETE" not in specialty_line("Proexologia", "Proexologia")


def test_interdisciplinares_ate_dez_com_equivalente():
    areas = [{"area": "Conscienciologia — Paradireitologia", "equivalente": "", "explicacao": "x", "autor": "W. Vieira",
              "obra": "*Homo sapiens reurbanisatus *"},
             {"area": "Filosofia do Direito", "equivalente": "Direito natural", "explicacao": "y", "autor": "A",
              "obra": "B"}] + [{"area": f"Área {i}", "equivalente": "", "explicacao": "z", "autor": "A", "obra": "B"}
                               for i in range(12)]
    md = JSON_CARDS["especialidades"]["render"]({"areas": areas}).splitlines()
    assert len(md) == 10
    assert md[0].endswith("*Homo sapiens reurbanisatus*.")  # sem o espaço antes do fecho do itálico
    assert md[1].startswith("**02.** **Filosofia do Direito (Direito natural):**")


def test_sinonimologia_conferida(monkeypatch):
    def decide(_input, questions, **k):
        keep = ("Direito Cósmico", "Direito Multidimensional")
        return [{"probability": 0.5 if any(f"«{x}»" in q["instructions"] for x in keep) else 0.9} for q in questions]

    monkeypatch.setattr(synonyms.ms, "decide", decide)
    content = "01. Maxifraternidade [T12]\n02. Direito Cósmico [T37]\n03. Politicologia [T6]\n04. Direito Multidimensional [T13]"
    out, gone = synonyms.check_card("paradireito", content)
    assert out == "01. Direito Cósmico [T37]\n02. Direito Multidimensional [T13]"
    assert gone == ["Maxifraternidade", "Politicologia"]

    def boom(*a, **k):
        raise RuntimeError("fora do ar")

    monkeypatch.setattr(synonyms.ms, "decide", boom)
    assert synonyms.check_card("paradireito", content) == (content, [])  # sem a API, fica como veio


def test_equivalencia_declarada_pelo_autor_fica(monkeypatch):
    """1.4.215 (auditoria dos prompts, achado 5): o nome que o autor liga ao termo («X ou Y», «X (Y)») não passa pelo
    veto, mesmo quando, fora do corpus, seria só uma faculdade do conceito."""
    assert synonyms.declared("consciência", "Inteligência", "A consciência, ou inteligência, é o princípio")
    assert synonyms.declared("recin", "reciclagem intraconsciencial", "a recin (reciclagem intraconsciencial)")
    assert not synonyms.declared("consciência", "memória", "a consciência e a memória")
    monkeypatch.setattr(synonyms.ms, "decide", lambda _i, qs, **k: [{"probability": 0.95} for _ in qs])
    content = "01. Inteligência [T4]\n02. Holomemória [T9]"
    out, gone = synonyms.check_card("consciência", content, "[T4] A consciência ou inteligência evolui.")
    assert out == "01. Inteligência [T4]" and gone == ["Holomemória"]


def test_parafatos_e_desambiguacao_com_teste_do_item():
    """1.4.215 (achados 3 e 4): o teste do fenômeno, o do termo próximo, e a Desambiguação no modelo das seções."""
    from app.prompts import JSON_CARDS, MODULES
    from app.steps import card_model

    assert "TESTE DO FENÔMENO" in MODULES["analogias_parafatos"]["system"]
    assert "TESTE DO TERMO PRÓXIMO" in MODULES["desambiguacao"]["system"]
    assert "1 a 7 itens" in JSON_CARDS["desambiguacao"]["fields"]  # 1.4.222: com os conceitos e fenômenos próximos
    st = {"model": "gpt-6-luna", "reasoningModel": "gpt-6.1-terra"}
    assert card_model("desambiguacao", st)[0] == "gpt-6-luna" and card_model("relacao", st)[0] == "gpt-6.1-terra"


def test_epigrafe_so_a_primeira_maiuscula():
    assert _head({"sintese": "**Metas Interassistenciais.**"}) == {"head": "Metas interassistenciais"}
    assert _head({"sintese": "objeto"}) == {"head": "Objeto"}
    assert _head({"sintese": "Técnica EV"}) == {"head": "Técnica EV"}


def test_base_das_especialidades_por_variedade():
    from app import blocks

    def e(text):
        return {"item": {"text": text}}

    own = [e(f"A **Paradireitologia** pune {i}.") for i in range(14)]  # notas altas, só a própria
    others = [e("O cotejo Paradireitologia-Cosmoeticologia."), e("A Paradireitologia constitui a Traf***o***rologia."),
              e("**Definologia.** A Evoluciologia e a Cosmoeticologia.")]
    entries = own + others
    scores = [9.0] * 14 + [6.0, 5.5, 5.2]
    chosen, _ = blocks.thematic(entries, scores, "analogias_campos", ("Paradireitologia", "paradireito"))
    assert len(chosen) == 12 and all(x in chosen for x in others)  # as outras especialidades chegam ao card
    assert chosen[0] is own[0]  # do melhor ao pior
    support = blocks.specialty_counts(entries, ("Paradireitologia",))
    assert support == {"Cosmoeticologia": 2, "Traforologia": 1, "Evoluciologia": 1}  # sem a rubrica Definologia
    from app.prompts import specialties_line
    assert "Cosmoeticologia (2), Evoluciologia (1)" in specialties_line(sorted(support.items(), key=lambda x: (-x[1], x[0])))
    assert specialties_line([]) == ""


def test_texto_das_notas_com_os_dois_conceitos():
    from app.rerank import SENSE_CHARS, sense_input
    recin = "**Definologia**. A *recin* é a reciclagem intraconsciencial. " + "Mais sobre a recin. " * 80
    sense = (f"Recin: {recin}\nFonte: [T1] Waldo Vieira · EC · Recin\n\n**Definição.** Outra.\nFonte: [T2] Obra\n\n"
             "Recéxis: **Definição.** A *recéxis* é a reciclagem existencial.\nFonte: [T4] Obra")
    out = sense_input("Recin e Recéxis", sense, ["Recin", "Recéxis"])
    assert "Fonte" not in out and "Recéxis: Definição. A recéxis é a reciclagem existencial." in out
    assert out.split("Sentido técnico de referência: ")[1].startswith("Recin: Definologia. A recin")
    assert len(out) < 200 + 2 * SENSE_CHARS + 40  # cada conceito com o limite inteiro
    one = sense_input("Recin", "A recin é a reciclagem.\nFonte: [T1] Obra\n\nOutra definição.")
    assert "Fonte" not in one and one.endswith("A recin é a reciclagem.\n\nOutra definição.")


def test_palavras_comuns_saem_dos_relacionados(monkeypatch):
    from app import rerank
    asked = []

    def decide(_input, questions, **k):
        asked.extend(questions)
        return [{"probability": 0.9 if "«Efeito»" in q["instructions"] or "«Assim»" in q["instructions"] else 0.0}
                for q in questions]

    monkeypatch.setattr(rerank, "_common_seen", {})
    monkeypatch.setattr(rerank.ms, "decide", decide)
    assert rerank.common_words(["Efeito", "Policarma", "Assim", "Tacon"]) == {"Efeito", "Assim"}
    assert rerank.common_words(["Efeito", "Tacon"]) == {"Efeito"} and len(asked) == 4  # já perguntadas: sem nova chamada

    def boom(*a, **k):
        raise RuntimeError("fora do ar")

    monkeypatch.setattr(rerank.ms, "decide", boom)
    assert rerank.common_words(["Meio"]) is None


def test_grafo_hifen_conta_as_partes():
    from app.graph import _keystr
    ks = _keystr("O ciclo recéxis-recin acelera a evolução.")
    assert " recexis-recin " in ks and " recin " in ks and " recexi" in ks


def test_relacao_le_os_trechos_semanticos_com_os_dois_conceitos():
    from concurrent.futures import Future
    from types import SimpleNamespace

    from app.run_multi import MultiSteps

    fut: Future = Future()
    fut.set_result(({}, {"items": [
        {"indexId": "lo", "source": "LO", "text": "As megarrecéxis e as megarrecins aplicadas ao mesmo tempo."},
        {"indexId": "lo", "source": "LO", "text": "A reciclagem intraconsciencial exige lucidez."},
        {"indexId": "dac", "source": "DAC", "text": "A reciclagem intraconsciencial antecede a reciclagem existencial."}]}))
    from app.handoff import Handoffs

    run = SimpleNamespace(do_sem=True, sem_raw_future=object(), handoffs=Handoffs())
    run.handoffs.put("semantica", "", fut)
    forms = {"Recin": ["Recin", "reciclagem intraconsciencial"], "Recéxis": ["Recéxis", "reciclagem existencial"]}
    got, one = MultiSteps.relation_semantic(run, forms)
    assert [x["item"]["text"][:10] for x in got] == ["As megarre", "A reciclag"]
    assert all(x["item"]["via"] == "semantic" and x["item"]["relevance"] is None for x in got)  # a nota é a da relação
    # o que cita um conceito só vai à definição dele
    assert [x["item"]["text"][:10] for x in one["Recin"]] == ["A reciclag"] and "Recéxis" not in one
    assert MultiSteps.relation_semantic(SimpleNamespace(do_sem=False), forms) == ([], {})


def test_base_da_relacao_na_aba_canonica():
    from types import SimpleNamespace

    from app.report_docx import _canon_bases
    from app.run_multi import MultiSteps

    def e(row, rel=None, title="T"):
        item = {"row": row, "title": title, "text": f"A recin e a recéxis {row}.", "meta": [{"label": "Pág.", "value": "9"}],
                **({"relevance": rel} if rel is not None else {})}
        return {"source": "700EXP", "indexId": "700exp", "item": item}

    verb = e(1, title="Recin")
    verb["item"]["concept"] = "Recin"
    entries = [e(2, 0.9), e(3, 0.6), e(4, 0.1), e(5, 0.5)]
    entries[0]["item"]["pair"] = True
    chosen = [verb, entries[0], entries[1]]
    run = SimpleNamespace(bank=object())  # 1.4.188: a pesquisa sempre numera os trechos [T#]
    stats = {"candidates": 4, "canon": 3, "pinned": 1}
    base = MultiSteps.relation_base(run, "Recin e Recéxis", chosen, ["T1", "T2", "T3"], entries, 1, 3.0, stats, 80, 3)
    assert base["kind"] == "relation" and base["cut"] == 3 and base["max"] == 80 and base["stats"] is stats
    assert [x["id"] for x in base["items"]] == ["T1", "T2", "T3"]
    assert base["items"][0]["pinned"] and base["items"][0]["concept"] == "Recin" and not base["items"][1].get("pinned")
    assert base["items"][1]["pair"]  # o verbete do par entra com nota, como os demais
    # abaixo do corte (nota 1,0 < 3): «abaixo»; acima, mas sem vaga: «fora»
    assert [r["status"] for r in base["rated"]] == ["base", "base", "abaixo", "fora"] and base["rated"][0]["ref"] == "T2"
    res = {"relation": {"canon": base}, "parts": [{"term": "Recin"}]}
    assert _canon_bases(res) == [("Recin e Recéxis", base)]  # o Word também a traz


def test_lote_c_uma_persona_e_limpeza():
    """1.4.216 (auditoria dos prompts, achados 6 a 8): o card do conceito começa pela tarefa (a persona é a da base);
    sem a chave "rag" sem uso; a Etimologia conscienciológica só cita data quando a formação precisa."""
    from app import neology, prompts

    for key, spec in prompts.MODULES.items():
        assert "rag" not in spec
        if spec.get("cite"):
            assert not str(spec["system"]).startswith("Você é"), key
    assert "Você é" not in prompts.analogias_task("x")
    assert prompts.MODULES["analogias_campos"]["user"]("Reurbex", "").startswith("Termo: Reurbex")
    assert prompts.MODULES["cognatos"]["markdown"].count("Formato de saída") == 1
    assert "cautela" not in neology.ETYM_SYSTEM and "não narre a trajetória" in neology.ETYM_SYSTEM


def test_card_de_conteudo_vazio_leva_aviso():
    """1.4.217: o card de conteúdo que sai vazio, sem erro nem aviso, diz que ficou vazio; o alerta «vazio» fica."""
    import threading
    from types import SimpleNamespace

    from app import cards

    run = SimpleNamespace(feed_lock=threading.Lock(), r={})
    out = cards.execute(run, "analogias_atributos", lambda: {"label": "Atributos", "content": "", "error": None})
    assert out["note"] == cards.EMPTY_NOTE and "vazio" in out["alerts"]
    kept = cards.execute(run, "analogias_atributos", lambda: {"label": "A", "content": "", "note": "Outro aviso."})
    assert kept["note"] == "Outro aviso."
    failed = cards.execute(run, "analogias_atributos", lambda: {"label": "A", "content": "", "error": "x"})
    assert "note" not in failed
    full = cards.execute(run, "analogias_atributos", lambda: {"label": "A", "content": "- **X:** y [T1]"})
    assert "note" not in full
