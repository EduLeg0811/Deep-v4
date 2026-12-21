"""O download preserva a numeração da pesquisa, inclusive quando há várias bases."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import artigo_insumos, main, pipeline
from app import mainserver as ms
from app.citations import ids_in

JOB = "20261218-120000-abcdef"


@pytest.mark.parametrize("varios", [False, True], ids=["conceito", "relacao"])
def test_insumos_encontram_as_fontes_no_catalogo(tmp_path, monkeypatch, varios):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    t1 = {"id": "T1", "source": "Obra A", "title": "Capítulo A", "page": "12", "text": "Primeiro parágrafo."}
    t2 = {"id": "T2", "source": "Obra B", "text": "Segunda fonte.\nCom a última linha."}
    t3 = {"id": "T3", "source": "Obra C", "text": "Fonte consultada na relação."}
    t4 = {"id": "T4", "source": "Obra D", "text": "Fonte adicional do inventário."}
    longo = "Uma análise integral. " * 40 + "Fim da análise."
    res = {
        "schema": 4,
        "canon": {"items": [t1, t2], "rated": [{"text": "Trecho rejeitado"}]},
        "citations": [{**t1, "text": "Texto abreviado."}, t4],
        "sense": {"base": "Sentido delimitado [T1]."},
        "neologia": {"derived": [{"form": "Autoproéxis", "gloss": "Glosa", "hits": ["T2", "T99", "r3", "T4"]}]},
        "taxonomia": {"grupos": [{"titulo": "Grupo de estudo", "items": ["T1", "T2"]}]},
        "blocos": {"Proéxis": {
            "atributologia": {"itens": [{"titulo": "Atributo", "rotulo": "exige",
                                       "texto": longo + " [T1, 99].", "citacoes": ["T1"]}]},
            "relacoes": {"meta": {"portao": 1.5}, "itens": [
                {"titulo": "Bloco fraco", "texto": "Não entra [T1].", "citacoes": ["T1"]},
            ]},
        }},
        "inventarios": {"Proéxis": {"itens": [
            {"nome": "Técnica de estudo", "vinculo": "Vínculo", "evidencias": [{"citation": "T4"}]},
        ]}},
    }
    if varios:
        res["multi"] = {"mode": "each", "parts": ["Proéxis", "Tenepes"]}
        res["parts"] = [
            {"term": "Proéxis", "canon": {"items": [t1]}, "sense": res.pop("sense"),
             "neologia": res.pop("neologia")},
            {"term": "Tenepes", "canon": {"items": [t2]}},
        ]
        res.pop("canon")
        res["relation"] = {"canon": {"items": [t1, t3]}, "tabelas": [{
            "titulo": "Quadro", "linhas": [{"criterio": "Uso", "celulas": ["Uso A [T1].", "Uso B [T3]."]}],
        }]}
    pasta = tmp_path / JOB
    pasta.mkdir()
    arquivo = pasta / "result.json"
    original = json.dumps({"id": JOB, "term": "Proéxis", "status": "done", "settings": {}, "result": res})
    arquivo.write_text(original, encoding="utf-8")

    response = TestClient(main.app).get(f"/api/research/{JOB}/artigo/insumos.md")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/markdown; charset=utf-8"
    assert response.headers["content-disposition"].endswith(".md")
    assert arquivo.read_text(encoding="utf-8") == original
    texto = response.text
    analises, catalogo = texto.split("## Catálogo da Base canônica", 1)
    ids = re.findall(r"^### \[(T\d+)\]$", catalogo, re.M)
    assert ids == (["T1", "T2", "T3", "T4"] if varios else ["T1", "T2", "T4"])
    assert ids_in(analises) == set(ids)
    assert "T99" not in texto and "r3" not in texto
    assert "Glosa [T2]" in analises and "Vínculo [T4]" in analises
    assert "Bloco fraco" not in texto and "Trecho rejeitado" not in texto
    assert longo in analises and "### Exige" in analises
    assert "### [T1]\n\n- **Obra:** [O1] Obra A\n- **Capítulo:** Capítulo A\n- **Página:** 12\n\n> Primeiro parágrafo." in catalogo
    assert "> Segunda fonte.\n> Com a última linha." in catalogo
    assert "## Outros trechos citados na pesquisa\n\n### [T4]" in catalogo


def test_insumos_sem_pesquisa_ou_sem_base(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    client = TestClient(main.app)
    url = f"/api/research/{JOB}/artigo/insumos.md"
    assert client.get(url).status_code == 404
    pasta = tmp_path / JOB
    pasta.mkdir()
    (pasta / "result.json").write_text(json.dumps({"status": "done", "result": {"schema": 4}}), encoding="utf-8")
    assert client.get(url).status_code == 422


def _exportar(itens, *, citacoes=(), **res):
    return artigo_insumos.exportar({
        "id": JOB, "term": "paraprocedência", "settings": {},
        "result": {"canon": {"items": itens}, "citations": list(citacoes), **res},
    })


def _trecho(texto, cid):
    return texto.split(f"### [{cid}]\n", 1)[1].split("\n### [", 1)[0]


def _item(cid, texto, index="zf", row=1, **campos):
    return {"id": cid, "source": "Zéfiro", "indexId": index, "row": row, "title": "", "page": "", "number": "",
            "text": texto, **campos}


def test_cabecalho_identifica_formato_e_pesquisa():
    texto = _exportar([_item("T1", "Texto.")])
    cabecalho = texto.split("---\n")[1]
    assert texto.startswith("---\nformato: insumos-deepresearch\nversao: 2\n")
    assert 'termo: "paraprocedência"' in cabecalho and f'pesquisa: "{JOB}"' in cabecalho
    assert "trechos: 1" in cabecalho and "obras: 1" in cabecalho


def test_catalogo_traz_todos_os_paragrafos_lidos_e_marca_os_saltos():
    item = _item("T1", "Segundo.", row=6, contextRows=[5, 6, 9])
    texto = _exportar([item], citacoes=[{**item, "text": "Primeiro.\n\nSegundo.\n\nTerceiro."}])
    trecho = _trecho(texto, "T1")
    assert "> Primeiro.\n>\n> Segundo.\n>\n> […]\n>\n> Terceiro." in trecho
    assert "- **Parágrafos:** 5, 6 (principal), 9" in trecho


def test_contexto_que_nao_foi_salvo_e_declarado():
    trecho = _trecho(_exportar([_item("T1", "Só o principal.", row=6, contextRows=[5, 6])]), "T1")
    assert "- **Parágrafos:** 6 (principal); contexto não salvo: 5" in trecho


def test_trecho_cortado_pelo_limite_e_declarado():
    trecho = _trecho(_exportar([_item("T1", "Texto longo", trimmed=True)]), "T1")
    assert "- **Texto:** cortado no limite de caracteres da pesquisa" in trecho


def test_ficha_da_obra_vem_do_catalogo_do_corpus(monkeypatch):
    monkeypatch.setattr(ms, "lexical_catalog", lambda: {"documents": [{"index_id": "zf", "metadata": {
        "title": "Zéfiro", "record_model": "book", "credits": [{"role": "author", "name": "Mabel Teles"}],
        "edition": "2ª edição, 2019", "year": 2019, "publisher": "Associação Internacional Editares",
    }}]})
    texto = _exportar([_item("T1", "Um."), _item("T2", "Dois.", row=2)])
    obra = texto.split("### [O1] Zéfiro\n", 1)[1].split("\n## ", 1)[0]
    assert "- **Autor:** Mabel Teles" in obra and "VIEIRA" not in texto
    assert "- **Edição pesquisada:** 2ª edição, 2019" in obra and "- **Ano:** 2019" in obra
    assert "- **Editora:** Associação Internacional Editares" in obra
    assert "- **1ª publicação:** 2014" in obra and "- **Trechos:** [T1] [T2]" in obra


def test_versoes_da_enciclopedia_na_mesma_obra():
    texto = _exportar([
        _item("T1", "Um.", index="ecwv", source="Enciclopédia - Seleta WV"),
        _item("T2", "Dois.", index="ec", source="Enciclopédia da Conscienciologia"),
    ])
    assert "obras: 1" in texto and "### [O2]" not in texto
    assert "- **Organizador:** Waldo Vieira" in texto


def test_catalogo_fora_do_ar_nao_inventa_autoria(monkeypatch):
    def fora():
        raise ms.MainServerError("fora do ar")

    monkeypatch.setattr(ms, "lexical_catalog", fora)
    texto = _exportar([_item("T1", "Texto.")])
    assert "- **Autor:** não consta" in texto and "VIEIRA" not in texto
    assert "ficha das obras não pôde ser lida" in texto


def test_data_do_registro_vem_da_pesquisa_salva():
    lexica = {"sources": [
        {"indexId": "quest", "items": [{"row": 27, "meta": [{"key": "date", "value": "2012-11-09"}]}]},
        {"indexId": "ecwv", "items": [{"row": 5, "meta": [{"key": "date", "value": "2006-04-28"},
                                                          {"key": "number", "value": "220"}]}]},
    ]}
    texto = _exportar([
        _item("T1", "Texto.", index="quest", source="Questões da Minitertúlia", row=27),
        _item("T2", "Texto.", index="ecwv", source="Enciclopédia", row=9, number="220", title="PARARREALIDADE"),
        _item("T3", "Texto.", index="quest", source="Questões da Minitertúlia", row=99),
    ], lexical=lexica)
    assert "- **Data:** 09.11.2012" in _trecho(texto, "T1")
    assert "- **Data:** 28.04.2006" in _trecho(texto, "T2")
    assert "- **Verbete:** Pararrealidade" in _trecho(texto, "T2")
    assert "- **Data:** não consta" in _trecho(texto, "T3")


def test_minitertulia_separa_pergunta_e_resposta():
    base = {"index": "quest", "source": "Questões da Minitertúlia"}
    texto = _exportar([_item("T1", "O que define a base?\nSim.", **base),
                       _item("T2", "[…]\nResposta sem a pergunta.", row=2, **base)])
    assert "**Pergunta**\n\n> O que define a base?\n\n**Resposta**\n\n> Sim." in _trecho(texto, "T1")
    assert "**Pergunta**" not in _trecho(texto, "T2") and "> […]\n> Resposta sem a pergunta." in _trecho(texto, "T2")


def test_pertinencia_e_trechos_que_repetem_paragrafos():
    a = _item("T1", "Um.\n\nDois.", row=1, contextRows=[1, 2], level=4)
    b = _item("T2", "Dois.\n\nTrês.", row=3, contextRows=[2, 3], level=2)
    texto = _exportar([a, b, _item("T3", "Outro.", row=8)])
    assert "- **Pertinência:** 4 de 4" in _trecho(texto, "T1")
    assert "- **Repete parágrafos de:** [T2]" in _trecho(texto, "T1")
    assert "Repete parágrafos" not in _trecho(texto, "T3")
    assert "- **4 de 4**, o trecho é sobre o conceito (o conceito é o assunto principal): [T1]" in texto
    assert "- **Sem nota:** [T3]" in texto


def test_enunciado_comum_de_lista_nao_conta_como_repeticao():
    a = _item("T1", "Lista:\n\nUm.", row=5, contextRows=[1, 5], leadRow=1)
    b = _item("T2", "Lista:\n\nDois.", row=9, contextRows=[1, 9], leadRow=1)
    assert "**Repete parágrafos de:**" not in _exportar([a, b])


def test_definologia_verdadeira_no_lugar_de_outra_secao_do_verbete():
    boa = "**Definologia**. A *paraprocedência* é a base extrafísica."
    outra = "**Exemplologia:** *mini*paraprocedência = a Baratrosfera."
    texto = _exportar(
        [_item("T1", outra), _item("T2", boa, row=2)],
        definologia={"text": outra, "verbete": "PARAPROCEDÊNCIA"},
        glossary={"primary": {"text": boa}},
        sense={"base": "Exemplologia: miniparaprocedência = a Baratrosfera.", "natureza": "qualidade"},
    )
    identidade = texto.split("## Identidade e Sentido", 1)[1].split("\n## ", 1)[0]
    assert "A paraprocedência é a base extrafísica. [T2]" in identidade
    assert "Exemplologia" not in identidade and "**Natureza.** qualidade" in identidade


def test_instrucoes_internas_viram_listas_de_trechos():
    nota = ("TRECHOS PELOS SINÔNIMOS NA BASE: «parafisiopodium» (T1, T2). Neles a palavra é outra, próxima de "
            "«paraprocedência»: citado pelo [T#].")
    texto = _exportar(
        [_item("T1", "Um."), _item("T2", "Dois.", row=2)],
        sense={"base": "Base.", "notes": [
            {"key": "sinonimos", "label": "Trechos pelos sinônimos", "text": nota},
            {"key": "natureza", "label": "Natureza ontológica", "text": "NATUREZA DO CONCEITO: nos Atributos mantêm-se."},
        ]},
    )
    assert "**Trechos pelos sinônimos.** «parafisiopodium» [T1, T2]" in texto
    assert "NATUREZA DO CONCEITO" not in texto and "Neles a palavra" not in texto


def test_neologia_sai_sem_marcacao_quebrada_nem_repeticao():
    texto = _exportar(
        [_item("T1", "Um.")],
        neologia={"locutions": {"groups": [{"items": [
            {"form": "**parafatologia:** a para*procedência*", "hits": ["T1"]},
            {"form": "raízes da para*procedência*", "hits": ["T1"]},
        ]}]}},
        modules={"sinonimia": {"content": "Origem do além"},
                 "termos_associados": {"content": "**01.** **Ofiex** — Relação.", "hits": {"ofiex": ["T1"], "Tenepes": ["T1"]}}},
    )
    assert "- **raízes da paraprocedência.** [T1]" in texto and "parafatologia" not in texto
    assert "Origem do além" not in texto
    assert "**01.** **Ofiex** — Relação. [T1]" in texto and "- **ofiex**" not in texto and "- **Tenepes** [T1]" in texto


def test_dimensoes_remetem_aos_blocos_sem_repetir_o_texto():
    texto = _exportar([_item("T1", "Um.")], blocos={"X": {"atributologia": {"itens": [
        {"titulo": "Atributo", "rotulo": "exige", "texto": "Análise inteira.", "citacoes": ["T1"]}]}}})
    assert texto.count("Análise inteira.") == 1
    assert "### Exige (requisitos e atributos)\n\n- Atributo [T1]" in texto


def test_guia_diz_que_registros_podem_ser_citados():
    guia = _exportar([_item("T1", "Um.")]).split("## Como usar", 1)[1].split("\n## ", 1)[0]
    assert "Anotações pessoais (EDU) são só pista" in guia
    assert "Minitertúlia só se cita com a data" in guia
