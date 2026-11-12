"""As correções da auditoria de «Paracérebro» (1.4.219), sem rede."""
from app import bases, blocks
from app.config import DEFAULTS
from app.prompts import DOSSIE_TASK, MODULES, RELATION_TYPES, ANALOGIAS_BLOCKS
from app.run_common import specialty_form


def test_nome_da_especialidade_e_da_familia_nao_flexao():
    assert specialty_form("Paracérebro", "paracerebrologia")
    assert specialty_form("Paracérebro", "paracerebrologica")
    assert specialty_form("consciência", "conscienciologia")
    assert not specialty_form("Paracérebro", "paracerebral")
    assert not specialty_form("Paracérebro", "paracerebros")
    assert not specialty_form("Paracerebrologia", "paracerebrologico")  # o termo já é a especialidade


def _e(text, score):
    return {"item": {"text": text, "level": None}, "score": score}


def test_tematica_geral_deixa_o_aforismo_curto_de_nota_baixa_por_ultimo(monkeypatch):
    monkeypatch.setattr(bases.funnel, "score10", lambda e: e["score"])
    monkeypatch.setattr(bases.funnel, "pick_balanced", lambda es, k, term="": es[:k])
    monkeypatch.setattr(bases.funnel, "_order", lambda es: sorted(es, key=lambda e: -e["score"]))
    longs = [_e("L" * 200, 5.0) for _ in range(bases.GERAL_MAX - 2)]
    shorts = [_e("curto", 4.0), _e("curto bom", 6.0), _e("curto ótimo", 8.0), _e("curto 3", 3.0)]
    got = bases.geral(longs + shorts, "x")
    assert len(got) == bases.GERAL_MAX
    texts = [e["item"]["text"] for e in got]
    assert "curto ótimo" in texts  # nota alta: concorre como os demais
    assert "curto bom" in texts and "curto" not in texts and "curto 3" not in texts  # só a melhor das curtas fracas


def test_teto_dos_blocos_da_compreensao_e_40():
    for k in ("desambiguacao", "analogias_parafatos", "analogias_atributos"):
        assert blocks.BLOCKS[k]["max"] == 40


def test_dossie_vai_direto_ao_conteudo_e_le_a_analogia_da_essencia():
    assert "não narre as fontes" in DOSSIE_TASK and "não sinonímia estrita" in DOSSIE_TASK
    assert "derivado conceitual" in RELATION_TYPES and "derivado" not in RELATION_TYPES
    assert not ({"antônimo", "sinônimo", "contexto"} & set(RELATION_TYPES))
    assert "autocognição" in DOSSIE_TASK  # o efeito na consciência é atributo, não característica


def test_desambiguacao_e_parafatos():
    assert "FORMAS CANDIDATAS" in MODULES["desambiguacao"]["system"]
    assert "{termo}, {termo afim 1}" not in MODULES["desambiguacao"]["markdown"]
    assert "Um fenômeno por item" in ANALOGIAS_BLOCKS["analogias_parafatos"][1]  # e as nuances (1.4.222)
    assert blocks.CARDS["desambiguacao"]["extras"] == ("relations", "near")


def test_hibrida_por_padrao():
    assert DEFAULTS["searchType"] == "hybrid"


# --- 1.4.220: os pontos da medição real da 1.4.219 ---------------------------------------------------------------

def test_dossie_sem_distincoes_que_ficam_na_desambiguacao():
    """1.4.223: as Distinções importantes saíram do dossiê e foram para a Desambiguação (na 1.4.221 eram unidas às
    Relações; os dois cards tratavam as mesmas noções vizinhas). O JSON antigo com «distincoes» não gera a seção."""
    from app.prompts import DOSSIE_FIELDS, DOSSIE_SECTION_NAMES, dossie_markdown, dossie_schema

    assert "distincoes" not in DOSSIE_FIELDS and "Distinções importantes" not in DOSSIE_SECTION_NAMES
    assert "distincoes" not in dossie_schema()["properties"]
    md = dossie_markdown({"definicao": "O *paracérebro* é x. [T1]", "caracteristicas": [], "contextos": [],
                          "relacoes": [{"termo": "Holomemória", "tipo": "inclui", "explicacao": "abriga [T39]"}],
                          "distincoes": [{"termo": "Mentalsoma", "texto": "não é o mesmo [T7]"}]})
    assert "Distinç" not in md and "- **Holomemória:** **inclui** — abriga [T39]" in md
    assert "«Desambiguação»" in DOSSIE_TASK and "distingue-se de" in DOSSIE_TASK  # a definição não diz o que não é


def test_texto_do_item_sem_o_termo_em_negrito_no_comeco():
    from app.prompts import dossie_markdown

    md = dossie_markdown({"definicao": "", "caracteristicas": [{"sintese": "Órgão da razão",
                          "texto": "**paracérebro** funciona como órgão da razão. [T11]"}],
                          "contextos": [], "relacoes": [], "distincoes": []})
    assert "- **Órgão da razão:** funciona como órgão da razão. [T11]" in md


def test_refaz_so_as_secoes_apontadas(monkeypatch):
    from app import steps

    old = ("### Definição nuclear\n**Definição.** O *paracérebro* é x. [T1]\n\n"
           "### Características\n- **A:** a [T2]\n\n### Relações conceituais\n- **B:** b [T3]")
    asked = []

    def part(term, canon, st, trace, i, nuclear="", composite="", techs=None, said="", current=""):
        asked.append((i, nuclear))
        assert "- **B:** b [T3]" in said and "- **A:**" not in said  # 1.4.222: as seções que ficam, para não repeti-las
        assert current == "### Características\n- **A:** a [T2]"  # 1.4.225: a versão atual, para não cortar o resto
        return f"### {steps.DOSSIE_SECTION_NAMES[i]}\n- **Novo:** n [T4]"

    monkeypatch.setattr(steps, "_dossie_part", part)
    monkeypatch.setattr(steps, "_checked", lambda text, bank: (text, {}))
    got = steps._dossie_redo_parts("Paracérebro", "sys", {}, [], old, ["Características"])
    assert [i for i, _ in asked] == [1] and "O *paracérebro* é x" in asked[0][1]  # a definição atual é o eixo
    assert "- **Novo:** n [T4]" in got and "- **A:**" not in got and "- **B:** b [T3]" in got
    assert got.startswith("### Definição nuclear")
    assert steps._dossie_redo_parts("x", "s", {}, [], old, []) == ""  # sem seção: nada (a revisão refaz tudo)


def test_revisao_passa_as_secoes_ao_dossie(monkeypatch):
    import json
    import threading
    from types import SimpleNamespace

    from app import mainserver as ms, review

    monkeypatch.setattr(ms, "llm", lambda *a, **k: json.dumps({"cards": [
        {"card": "dossie", "veredito": "refazer", "motivo": "m", "instrucao": "i", "secoes": ["Relações conceituais"]}]}))
    run = SimpleNamespace(st={}, term="P", r={}, feed_lock=threading.Lock(), warnings=None, tagged=lambda *a, **k: None)
    got = []

    def redo(instr, secs=None):
        got.append((instr, secs))

    redo.by_section = True
    review.run_review(run, "P", "", {"dossie": {"content": "x [T1]"}}, {"dossie": redo}, "")
    assert got == [("i", ["Relações conceituais"])]
    assert run.r["cardRuns"]["dossie"]["review"]["secoes"] == ["Relações conceituais"]
    assert "secoes" in review.SCHEMA["properties"]["cards"]["items"]["required"]


def test_contextos_sem_o_nome_da_obra_e_cards_sem_bastidor():
    assert "citando a obra em itálico" not in DOSSIE_TASK
    assert "a base não fornece" in MODULES["desambiguacao"]["system"] and "palavra-base" in MODULES["desambiguacao"]["system"]
    assert "age SOBRE o conceito" in ANALOGIAS_BLOCKS["analogias_atributos"][1]
    assert bases.GERAL_MAX == 200


# --- 1.4.222: a medição da 1.4.221 e a observação do usuário sobre as nuances ------------------------------------

def test_nuances_entre_proximos_sao_preservadas():
    from app import review

    para = ANALOGIAS_BLOCKS["analogias_parafatos"][1]
    assert "Fenômenos próximos não são" in para and "o PRÓPRIO trecho os iguala" in para
    assert "Conceitos e" in review.SYSTEM and "não são repetição" in review.SYSTEM
    assert "não peça para pôr nela o que as listas" in review.SYSTEM
    des = MODULES["desambiguacao"]["system"]
    assert "NUANCES" in des and "VIÉS" in des and "Não iguale a priori" in des


def test_desambiguacao_mostra_o_vies():
    from app.prompts import JSON_CARDS

    card = JSON_CARDS["desambiguacao"]
    assert "vies" in card["schema"]["properties"]["acepcoes"]["items"]["properties"]["termos"]["items"]["properties"]
    md = card["render"]({"acepcoes": [{"descricao": "acepção técnica", "contraste": "c", "termos": [
        {"termo": "paracérebro", "diferenca": "o cérebro extrafísico [T1]", "vies": ""},
        {"termo": "mentalsoma", "diferenca": "o veículo do discernimento [T7]", "vies": "tomar o veículo pela sede"}]}]})
    assert "- **Mentalsoma:** o veículo do discernimento [T7] *Viés:* tomar o veículo pela sede" in md
    assert "- **Paracérebro:** o cérebro extrafísico [T1]\n" in md  # sem viés no termo consultado


def test_muitas_secoes_apontadas_refazem_em_paralelo():
    from app import run_concept

    assert run_concept.SECTIONS_WHOLE >= 5  # todas as seções apontadas com `secs` usam refação paralela por seção


def test_desambiguacao_absorve_as_distincoes():
    """1.4.223: em cada termo próximo, o que o termo não é, a nuance e o viés; o bloco «Sentido» antes dos termos."""
    from app.prompts import JSON_CARDS

    card = JSON_CARDS["desambiguacao"]
    props = card["schema"]["properties"]["acepcoes"]["items"]["properties"]
    assert "sentido" in props and "nao_e" in props["termos"]["items"]["properties"]
    md = card["render"]({"acepcoes": [{"descricao": "órgão extrafísico", "sentido": "não é o cérebro somático [T6]",
                                       "contraste": "c", "termos": [
        {"termo": "paracérebro", "nao_e": "", "diferenca": "o cérebro do psicossoma [T1]", "vies": ""},
        {"termo": "psicossoma", "nao_e": "não é o paracérebro: é o veículo [T3]", "diferenca": "continência [T3]",
         "vies": "tomar o veículo pelo órgão"},
        {"termo": "vazio", "nao_e": "", "diferenca": "", "vies": "x"}]}]})
    assert "**Sentido:** não é o cérebro somático [T6]" in md
    assert ("- **Psicossoma:** não é o paracérebro: é o veículo [T3] *Nuance:* continência [T3] "
            "*Viés:* tomar o veículo pelo órgão") in md
    assert "- **Paracérebro:** o cérebro do psicossoma [T1]\n" in md and "Vazio" not in md
    assert md.index("**Sentido:**") < md.index("**Termos próximos:**")
    from app import blocks as b
    assert len(b.BLOCKS["desambiguacao"]["questions"]) == 3 and "vizinho" in b.BLOCKS["desambiguacao"]["questions"][2]


def test_medicao_da_1_4_224():
    """1.4.225: a refação não corta o que a revisão não apontou; o dossiê é largo; a nuance sempre com [T#]."""
    from app import review, steps
    from app.prompts import MODULES

    asked = []
    steps_llm = steps.ms.llm
    try:
        steps.ms.llm = lambda system, user, **k: (asked.append(user), '{"relacoes": []}')[1]
        steps._dossie_part("P", "sys", {}, [], 3, "def", current="### Relações conceituais\n- **X:** y [T1]",
                           said="### Características\n- **A:** a")
    finally:
        steps.ms.llm = steps_llm
    assert "mude só o que a instrução da revisão pede" in asked[0] and "- **X:** y [T1]" in asked[0]
    assert "não é motivo para cortar" in asked[0]
    assert "a visão ampla é LARGA" in DOSSIE_TASK and "é estreito, e isso é defeito" in review.SYSTEM
    des = MODULES["desambiguacao"]["system"]
    assert "SEMPRE com a citação [T#]" in des and "não se repete como termo próximo" in des
