"""Pesquisa inteira sem rede: o MainServer é simulado. Garante que uma obra (ou o glossário) fora do ar
vira aviso em vez de derrubar a pesquisa, e serve de rede de segurança para refatorações do pipeline."""
import hashlib
import json
import re
import threading

import pytest

from app.catalogo import POR_ID
from app import pipeline, run_side
from app.thesaurus import service as th_service
from app import mainserver_cache as ms_cache

SOURCES = [{"indexId": "lo-tab", "id": "lo-tab", "label": "Lexico de Ortopensatas"},
           {"indexId": "dac", "id": "dac", "label": "Dicionario de Argumentos da Conscienciologia"}]


def _row(sid: str, i: int, term: str) -> dict:
    return {"id": f"{sid}:{i}", "row": i, "title": f"Título {i}", "page": str(i),
            "text": f"A {term} é o tema do parágrafo {i} da obra {sid}, com texto suficiente para contar.",
            "metadata": {"title": f"Título {i}", "page": str(i)}}


class FakeMS:
    def __init__(self, down: set[str] | None = None, glossary_down: bool = False):
        self.down = down or set()
        self.glossary_down = glossary_down
        self.llm_calls: list[str] = []
        self.lock = threading.Lock()

    def install(self, mp):
        ms = pipeline.ms
        mp.setattr(ms, "health", lambda: {"ok": True})
        mp.setattr(ms, "lexical_sources", lambda: SOURCES)
        mp.setattr(ms, "term_context", self.term_context)
        mp.setattr(ms, "occurrences", self.occurrences)
        mp.setattr(ms, "boolean_search", self.boolean_search)
        mp.setattr(ms, "occurrences_multi", self.occurrences_multi)
        mp.setattr(ms, "semantic_overview", lambda *a, **k: {"groups": []})
        mp.setattr(ms, "semantic_indexes", lambda: [])
        mp.setattr(ms, "llm", self.llm)
        mp.setattr(ms, "decide", self.decide)
        # sem rede: as contagens do corpus (thesaurus/corpus_stats) respondem como o MainServer fora do ar; com ele no
        # ar, a chamada real deixava cada pesquisa de teste em 13 s ou mais, e o resultado dependia do corpus
        from app.thesaurus import corpus_stats

        def offline(self, path, **params):
            raise ConnectionError(f"teste sem rede: {path}")

        mp.setattr(corpus_stats.CorpusStats, "_get", offline)
        mp.setattr(run_side, "associated_terms", lambda *a, **k: {"content": "termos", "items": []})
        from app import orchestrator
        mp.setattr(orchestrator, "neighbors", lambda concepts: {})  # o mapa de relações lê o corpus
        mp.setattr(th_service, "lookup", lambda *a, **k: {"available": False, "found": False})
        # aba Neologia: as contagens, a ordem das obras e a família leem o corpus (aqui, vazios)
        from app import family as fam_mod, neology
        mp.setattr(neology, "counts_by_source", lambda forms, sources: {})
        mp.setattr(neology, "locutions", lambda *a, **k: {"groups": [], "scanned": 0, "total": 0})
        mp.setattr(fam_mod, "build", lambda *a, **k: {})
        mp.setattr(ms, "verbete_full", lambda *args, **kwargs: None)
        mp.setattr(ms, "vectors", lambda *a, **k: {})
        mp.setattr(ms, "occurrences_ordered", lambda *a, **k: {"totalFound": 0, "results": []})
        from app.thesaurus import hyphen
        mp.setattr(hyphen, "table", lambda th: {})  # a tabela de grafias lê o corpus
        mp.setattr(ms, "embed", lambda texts: [_vec(t) for t in texts])  # a repetição entre blocos (conferência)

    def term_context(self, t, **kwargs):
        if self.glossary_down:
            raise pipeline.ms.MainServerError("glossário fora do ar")
        return {"has_cons_meaning": True, "context": f"{t}: sentido técnico.", "matched_term": t}

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        if sid in self.down:
            raise pipeline.ms.MainServerError(f"{sid} fora do ar")
        if sid == "ecwv":
            return {"totalFound": 0, "results": []}
        return {"totalFound": 3, "results": [_row(sid, i, term) for i in range(1, 4)]}

    def occurrences_multi(self, term, sids, size=200, ordering="bm25"):
        rows = [dict(_row(sid, i, term), sourceId=sid) for sid in sids if sid not in self.down for i in range(1, 4)]
        return {"totalFound": len(rows), "results": rows}

    def boolean_search(self, q, sid, limit):
        return self.occurrences(q, sid, limit)

    def decide(self, input_text, questions, **k):
        """Nota 3 para todos; aspecto alternando entre definição e contrapontos."""
        out = []
        for q in questions:
            if q["type"] == "score":
                out.append({"name": q["name"], "type": "score", "score": 3})
            elif q["type"] == "choice" and SEM_APOIO in str(q.get("instructions") or ""):
                out.append({"name": q["name"], "type": "choice", "choice": "sem_evidencia",
                            "probabilities": [{"value": c["value"], "probability": 0.9 if c["value"] == "sem_evidencia"
                                               else 0.01} for c in q["choices"]]})
            elif q["type"] == "choice":
                i = int(q["name"][1:])
                top = ("integral" if any(c["value"] == "integral" for c in q["choices"])
                       else "definicao" if i % 2 == 0 else "contrapontos")
                out.append({"name": q["name"], "type": "choice", "choice": top,
                            "probabilities": [{"value": c["value"], "probability": 0.9 if c["value"] == top else 0.01}
                                              for c in q["choices"]]})
            else:
                out.append({"name": q["name"], "type": "predicate", "probability": 0.9})
        return out

    def llm(self, system, user, **k):
        with self.lock:
            self.llm_calls.append(system[:40])
        if k.get("response_schema"):
            props = k["response_schema"].get("properties") or {}
            item = ((props.get("itens") or {}).get("items") or {}).get("properties") or {}
            if {"n", "blocos", "tipo"} <= set(item):  # a 2ª etapa da ficha: um bloco do catálogo para cada trecho
                ids = item["blocos"]["items"]["enum"]
                return json.dumps({"itens": [{"n": int(n), "blocos": [ids[int(n) % len(ids)]], "tipo": item["tipo"]["enum"][0]}
                                             for n in re.findall(r"\[n=(\d+)\]", user)]})
            if props and all({"itens", "sintese"} <= set(v.get("properties") or {}) for v in props.values()):
                return json.dumps({b: _bloco(b, user) for b in props})  # a redação dos blocos
            if "campos" in props:  # as quatro analogias numa chamada
                return json.dumps({f: [{"termo": "item", "explicacao": "explicação breve."}] for f in props})
            # a compreensão (ou uma parte dela), em JSON
            if {"definicao", "caracteristicas", "contextos", "relacoes", "distincoes"} & set(props):
                # campos que não são listas de itens (os objetos e o estado da Relação) seguem o esquema
                return json.dumps({f: "Texto gerado." if f in ("definicao", "papel_teatico") else [
                    {p: "pré-requisito" if p == "tipo" else f"item de {f}" for p in props[f]["items"]["properties"]}]
                    if props[f].get("type") == "array" else _fill(props[f])
                    for f in props})
            if "tabelas" in props:
                return '{"tabelas": []}'
            out = _fill(k["response_schema"])  # os cards em JSON: um exemplo de cada campo
            if "natureza" in out:  # 1.4.212: um processo (num ser, os Atributos não teriam o item de «predispoe»)
                out["natureza"] = "processo"
                for it in out.get("itens") or []:  # um termo por bloco (o repetido entre blocos sai)
                    it["termo"] = f"Item {it['tipo']}"
            return json.dumps(out)
        if "escreve a síntese de um card" in system:  # nomeia o conceito; cita um [T#] dos itens e um que o card não tem
            cites = re.findall(r"\[T\d+\]", user)
            term = (re.search(r"CONCEITO «([^»]+)»", system) or re.search("()", "")).group(1)
            return f"A síntese de {term} {cites[0]}. Uma frase de fora [T999]." if cites else "Sem citação."
        return "### Definição nuclear\nTexto gerado."


SEM_APOIO = "SEM APOIO"  # a afirmação de bloco que a conferência (a Decisions) não sustenta


def _vec(text: str) -> list[float]:
    """Um vetor estável por texto: textos diferentes ficam longe (nada se repete entre blocos)."""
    h = hashlib.sha256(text.encode("utf-8")).digest()
    return [b / 255 - 0.5 for b in h[:16]]


def _bloco(bloco: str, user: str) -> dict:
    """Os itens de um bloco, os dois citando o primeiro [T#] da base dele: um sustentado e um que a conferência
    reprova (SEM_APOIO)."""
    sec = user.split(f"BLOCO {bloco} ", 1)[1].split("\nBLOCO ", 1)[0] if f"BLOCO {bloco} " in user else ""
    cites = re.findall(r"\[T\d+\]", sec)[:1]
    itens = [{"titulo": f"Item {bloco} {k}", "texto": f"{texto} do bloco {bloco} {c}.", "tipo": "descricao", "rotulo": ""}
             for c in cites for k, texto in enumerate(("afirmação sustentada", f"afirmação {SEM_APOIO}"))]
    return {"itens": itens, "sintese": f"Síntese da {bloco} {cites[0]}." if bloco == "definologia" and cites else ""}


def _fill(schema):
    """Um exemplo que cumpre o esquema (o primeiro valor de cada enum, um item por lista)."""
    if "enum" in schema:
        return schema["enum"][0]
    t = schema.get("type")
    if t == "object":
        return {k: _fill(v) for k, v in (schema.get("properties") or {}).items()}
    if t == "array":
        return [_fill(schema["items"])]
    return "Texto gerado"


SETTINGS = {"searchType": "lexical", "ordering": "bm25", "showcaseTotal": 0,
            "sources": ["lo-tab", "dac"], "lexicalPerSource": 2}


def _run(tmp_path, monkeypatch, fake: FakeMS, term="Proéxis", **extra):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    fake.install(monkeypatch)
    job = pipeline.Job(term, {**SETTINGS, **extra})
    pipeline._run(job)
    return job


def test_os_blocos_citam_so_a_canonica_e_a_conferencia_tira_o_sem_apoio(tmp_path, monkeypatch):
    """DECISOES, regras 5, 13, 14 e 15, de ponta a ponta (STATUS, item 34): com os blocos ligados, os itens saem; todo
    [T#] dos itens e das sínteses é da base canônica; a afirmação que a Decisions não sustenta não chega ao resultado;
    a síntese não cita o que os blocos dela não citam; e o resultado cumpre o contrato."""
    from app import contrato

    job = _run(tmp_path, monkeypatch, FakeMS(), cardsBlocos=[])
    assert job.status == "done", job.error
    r = job.result
    canon = {x["id"] for x in [*(r["canon"].get("items") or []), *(r["canon"].get("rated") or [])] if x.get("id")}
    blocos = r["blocos"]["Proéxis"]
    itens = [it["texto"] for b in blocos.values() for it in b.get("itens") or []]
    assert itens, "nenhum bloco com itens: o FakeMS deixou de responder à 2ª etapa da ficha ou à redação"
    sinteses = [s["texto"] for s in (r.get("sinteses") or {}).get("Proéxis", {}).values() if s.get("texto")]
    assert sinteses
    textos = [*itens, *sinteses, *(b.get("sintese") or "" for b in blocos.values())]
    citados = {c for t in textos for c in re.findall(r"T\d+", t)}
    assert citados and citados <= canon, sorted(citados - canon)
    assert not any(SEM_APOIO in t for t in itens)
    sem_motivo = [b for b, v in blocos.items() if b in POR_ID and not v.get("itens") and not v.get("sintese")
                  and not (v.get("meta") or {}).get("vazio")]
    assert not sem_motivo, sem_motivo  # STATUS, item 63: todo bloco vazio diz por quê
    assert r["conferencia"]["Proéxis"]["sustentacao"]["afirmacoes"].get("sem_evidencia")
    assert not contrato.conferir(r), contrato.conferir(r)


def test_pesquisa_completa_sem_rede(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, FakeMS(), cardsBlocos=[])
    assert job.status == "done", job.error
    r = job.result
    assert r["lexical"]["totalFound"] == 6 and len(r["lexical"]["sources"]) == 2
    assert "dossie" not in r and "blocos" in r  # 1.6.000: a Compreensão sai dos blocos
    assert all(not m["error"] for m in r["modules"].values())
    assert any(s["id"] == "blocos" and s["status"] == "done" for s in job.steps)
    assert r["docx"] and (tmp_path / job.id / r["docx"]).is_file()
    assert not r["warnings"]


@pytest.mark.parametrize("kind", ["hybrid", "lexical", "semantic"])
def test_busca_corpus_pula_redacao_e_gera_megacons(tmp_path, monkeypatch, kind):
    from docx import Document

    from app.report_docx import caderno_megacons, catalog, initial_plan

    calls = []

    class CorpusMS(FakeMS):
        def install(self, mp):
            super().install(mp)
            mp.setattr(pipeline.ms, "semantic_overview", self.semantic)

        def semantic(self, term, limit, threshold, *, use_rag, source_ids, exclude_lexical, vector=None):
            calls.append((use_rag, tuple(sorted(source_ids)), exclude_lexical))
            return {"groups": [{"matches": [{
                "text": "Um trecho recuperado exclusivamente pela proximidade semântica da consulta nas obras.",
                "index_id": "lo-tab", "score": 0.8, "metadata": {"number": 10},
            }]}]}

        def decide(self, *args, **kwargs):
            if kind == "lexical":
                pytest.fail("Busca Corpus puramente léxica com BM25 não aciona a Decisions API")
            return super().decide(*args, **kwargs)

    upstream = CorpusMS()
    job = _run(tmp_path, monkeypatch, upstream, researchMode="corpus", searchType=kind,
               tabs=["neo", "grafo"], interdisciplinar=True, termScope="campo")
    assert job.status == "done", job.error
    assert not upstream.llm_calls
    assert job.settings["tabs"] == ["caderno"]
    assert job.settings["porteiraMode"] == "variantes" and job.settings["termScope"] == "campo"
    assert not job.settings["interdisciplinar"]
    assert job.result["modules"] == {} and "canon" not in job.result and "blocos" not in job.result
    assert all(step["status"] != "pending" for step in job.steps)
    assert bool(job.result["lexical"]["sources"]) == (kind != "semantic")
    assert bool(job.result["semantic"]["items"]) == (kind != "lexical")
    assert calls == ([] if kind == "lexical" else [(False, ("dac", "lo-tab"), kind == "hybrid")])
    snapshot = job.snapshot()
    assert caderno_megacons(snapshot)
    assert not caderno_megacons({**snapshot, "caderno": {"sections": ["semantica"], "megacons": False}})
    plan = initial_plan(snapshot, catalog(snapshot))
    assert ("semantica" in plan) == (kind != "lexical")
    assert ("lex:lo-tab" in plan) == (kind != "semantic")
    assert not job.result.get("docx")
    assert any(step["id"] == "relatorio" and step["status"] == "done" and "Sob demanda" in step["detail"] for step in job.steps)
    out_docx = tmp_path / job.id / "megacons-sob-demanda.docx"
    from app.report_docx import build_report
    build_report(snapshot, out_docx)
    doc = Document(out_docx)
    if kind != "lexical":
        assert any("trecho recuperado exclusivamente" in p.text for p in doc.paragraphs)


def test_busca_corpus_consulta_as_duas_fontes_da_enciclopedia(tmp_path, monkeypatch):
    selected = ["ecwv", "ec-all"]
    catalog = [{"indexId": sid, "id": sid, "label": sid} for sid in [*selected, "lo-tab"]]
    lexical_calls = []
    semantic_calls = []

    class EncyclopediaMS(FakeMS):
        def install(self, mp):
            super().install(mp)
            mp.setattr(pipeline.ms, "lexical_sources", lambda: catalog)
            mp.setattr(pipeline.ms, "semantic_overview", self.semantic)

        def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
            lexical_calls.append(sid)
            return {"totalFound": 1, "results": [_row(sid, 1, term)]}

        def semantic(self, term, limit, threshold, *, source_ids, **kwargs):
            semantic_calls.append(source_ids)
            return {"groups": [{"matches": [
                {"index_id": sid, "lexical_row": 2, "score": 0.85,
                 "text": f"Uma comparação entre fatos e parafatos que fundamenta a análise das experiências registradas na fonte {sid}."}
                for sid in source_ids
            ]}]}

    job = _run(tmp_path, monkeypatch, EncyclopediaMS(), sources=selected, researchMode="corpus", searchType="hybrid", tabs=["caderno"])
    assert job.status == "done", job.error
    assert set(lexical_calls) == set(selected)
    assert semantic_calls == [selected]
    assert {s["indexId"] for s in job.result["lexical"]["sources"]} == set(selected)
    assert {s["indexId"] for s in job.result["semantic"]["items"]} == set(selected)


def test_busca_corpus_sem_aviso_falso_de_teto_da_ia(tmp_path, monkeypatch):
    class BigCorpusMS(FakeMS):
        def occurrences(self, term, source_id, page_size, ordering="bm25", whole=0, variants=None):
            term = " | ".join([term, *variants]) if variants else term
            return {
                "totalFound": 2500,
                "results": [{"row": i, "text": f"Proéxis no parágrafo {i} com conteúdo suficiente.", "title": "Cap"} for i in range(1, 31)],
            }

    job = _run(tmp_path, monkeypatch, BigCorpusMS(), researchMode="corpus", searchType="lexical",
               aiPool=1000, aiTotal=1200)
    assert job.status == "done", job.error
    assert not any("Leitura da IA" in w for w in job.result.get("warnings") or [])


def test_busca_corpus_porteira_unificado_e_separado(tmp_path, monkeypatch):
    class PorteiraCorpusMS(FakeMS):
        def __init__(self):
            super().__init__()
            self.bool_queries: list[str] = []

        def boolean_search(self, query, source_id, page_size, whole=0):
            self.bool_queries.append(query)
            return {
                "totalFound": 2,
                "results": [
                    {"row": 10, "text": "A maxiproexis amplia a programação existencial grupal.", "title": "Verbete A"},
                    {"row": 11, "text": "A missao existencial orienta a vida intrafisica.", "title": "Verbete B"},
                ],
            }

        def occurrences(self, term, source_id, page_size, ordering="bm25", whole=0, variants=None):
            if variants or " " in term:  # as formas de uma camada: os parágrafos que a busca booleana delas traria
                return self.boolean_search(" | ".join([term, *(variants or [])]), source_id, page_size)
            return {
                "totalFound": 1,
                "results": [{"row": 1, "text": "A proexis e a programacao existencial.", "title": "Verbete P"}],
            }

    from app import rare as rare_mod
    monkeypatch.setattr(rare_mod, "counts", lambda forms, srcs: {f: 5 for f in forms})

    # 1. Modo unificado: variantes da raiz + sinônimos entram na mesma consulta OR da Busca léxica
    ms_uni = PorteiraCorpusMS()
    job_uni = _run(
        tmp_path, monkeypatch, ms_uni,
        researchMode="corpus", searchType="lexical", termScope="campo",
        corpusExpandView="unified",
        familyForms=["maxiproexis", "descartado"],
        fieldForms=["missao existencial"],
        fieldOff=["descartado"],
    )
    assert job_uni.status == "done", job_uni.error
    lex_uni = job_uni.result["lexical"]
    assert "maxiproexis" in lex_uni["query"]
    assert "missao existencial" in lex_uni["query"]
    assert "descartado" not in lex_uni["query"]
    assert "maxiproexis" in (lex_uni.get("thesaurusForms") or [])
    assert "missao existencial" in (lex_uni.get("thesaurusForms") or [])
    assert not lex_uni.get("alsoRead")

    # 2. Modo separado: termo literal na Busca léxica; variantes da raiz + sinônimos em alsoRead (Léxica expandida)
    ms_sep = PorteiraCorpusMS()
    job_sep = _run(
        tmp_path, monkeypatch, ms_sep,
        researchMode="corpus", searchType="lexical", termScope="campo",
        corpusExpandView="separated",
        familyForms=["maxiproexis", "descartado"],
        fieldForms=["missao existencial"],
        fieldOff=["descartado"],
    )
    assert job_sep.status == "done", job_sep.error
    lex_sep = job_sep.result["lexical"]
    assert "maxiproexis" not in lex_sep["query"]
    assert "missao existencial" not in lex_sep["query"]
    assert lex_sep.get("alsoRead"), "Esperava trechos expandidos em alsoRead no modo separado"
    assert "maxiproexis" in (lex_sep.get("layerForms") or {}).get("familia", [])
    assert any(s["form"] == "missao existencial" for s in (lex_sep.get("field") or {}).get("synonyms", []))


def test_corpus_lexical_more_paginacao_real(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app import mainserver as ms

    rows = [{"row": i, "text": f"Ocorrência literal de proéxis no parágrafo {i}.", "title": f"Cap {i}"} for i in range(1, 51)]
    monkeypatch.setattr(ms, "occurrences", lambda q, src, limit, ordering="bm25": {"totalFound": 50, "results": rows[:limit]})
    client = TestClient(app)
    res = client.post("/api/corpus/lexical-more", json={
        "indexId": "lo-tab",
        "query": "proéxis",
        "term": "proéxis",
        "ordering": "bm25",
        "offset": 30,
        "limit": 10,
        "excludeRows": list(range(1, 31)),
    })
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 50
    assert body["hasMore"] is True
    assert [it["row"] for it in body["items"]] == list(range(31, 41))


def test_corpus_lexical_more_aceita_a_consulta_longa_da_locucao(monkeypatch):
    """A locução junta as formas por «|»: a consulta passa dos 300 caracteres e o «Mostrar mais» tem de valer."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app import mainserver as ms

    forms = [f'"recuperação dos cons {i}"' for i in range(20)]
    query = " | ".join(forms)
    assert len(query) > 300
    seen = []
    monkeypatch.setattr(ms, "boolean_search", lambda q, src, limit: seen.append(q) or {"totalFound": 1, "results": [
        {"row": 7, "text": "A recuperação dos cons 3 no parágrafo.", "title": "Cap"}]})
    res = TestClient(app).post("/api/corpus/lexical-more", json={"indexId": "lo-tab", "query": query, "term": "recuperação de cons",
                                                                 "offset": 10, "limit": 10})
    assert res.status_code == 200, res.text
    assert seen and [it["row"] for it in res.json()["items"]] == [7]


def test_corpus_refine_reaproveita_semantica_e_lexica(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    lex_calls = []
    sem_calls = []

    class TrackMS(FakeMS):
        def install(self, mp):
            super().install(mp)
            mp.setattr(pipeline.ms, "semantic_overview", self.semantic)

        def occurrences(self, term, source_id, page_size, ordering="bm25", whole=0, variants=None):
            term = " | ".join([term, *variants]) if variants else term
            lex_calls.append((term, source_id, ordering))
            return super().occurrences(term, source_id, page_size, ordering, whole)

        def boolean_search(self, query, source_id, limit):
            lex_calls.append((query, source_id, "bool"))
            return {"totalFound": 1, "results": [{"row": 7, "text": "Proéxis com correspondência booleana.", "title": "Cap"}]}

        def semantic(self, term, limit, threshold, *, use_rag, source_ids, exclude_lexical, vector=None):
            sem_calls.append((term, exclude_lexical))
            return {"groups": [{"matches": [{
                "text": "Trecho semântico guardado para reaproveitamento no refinamento.",
                "index_id": "lo-tab", "score": 0.78, "metadata": {"number": 42},
            }]}]}

    upstream = TrackMS()
    job = _run(tmp_path, monkeypatch, upstream, researchMode="corpus", searchType="lexical")
    assert len(lex_calls) == 2 and len(sem_calls) == 0

    client = TestClient(app)

    # 1. Léxica -> Híbrida: roda apenas semântica (0 novas chamadas léxicas)
    lex_before = len(lex_calls)
    r1 = client.post(f"/api/research/{job.id}/corpus-refine", json={"searchType": "hybrid"})
    assert r1.status_code == 200, r1.text
    assert len(lex_calls) == lex_before
    assert len(sem_calls) == 1
    assert len(r1.json()["result"]["semantic"]["items"]) == 1

    # 2. Híbrida -> Léxica -> Semântica -> Híbrida: nenhuma léxica nova; a semântica se refaz a cada troca entre
    # híbrida (sem os trechos da léxica) e só semântica (com eles)
    for stype in ("lexical", "semantic", "hybrid"):
        r2 = client.post(f"/api/research/{job.id}/corpus-refine", json={"searchType": stype})
        assert r2.status_code == 200, r2.text
    assert len(lex_calls) == lex_before
    assert [ex for _, ex in sem_calls] == [True, False, True]

    # 3. Híbrida + mudança de filtro léxico (Prefixo*): refaz a léxica e a semântica sobre ela
    r3 = client.post(f"/api/research/{job.id}/corpus-refine", json={"lexicalStem": True})
    assert r3.status_code == 200, r3.text
    assert len(lex_calls) > lex_before
    assert len(sem_calls) == 4 and sem_calls[-1][1] is True
    assert len(r3.json()["result"]["semantic"]["items"]) == 1


def test_busca_corpus_gera_so_a_vitrine_marcada(tmp_path, monkeypatch):
    calls = []

    class CorpusMS(FakeMS):
        def install(self, mp):
            super().install(mp)
            mp.setattr(pipeline.ms, "semantic_overview", self.semantic)

        def semantic(self, term, limit, threshold, use_rag, model, effort, *, source_ids, exclude_lexical):
            calls.append((use_rag, source_ids))
            return {"groups": []}

    job = _run(tmp_path, monkeypatch, CorpusMS(), researchMode="corpus", tabs=["pensatas"], showcaseTotal=12)
    assert job.status == "done", job.error
    assert calls == [(False, ["lo-tab"])]
    assert "pensatas" in job.result and "verbetes" not in job.result
    assert any(step["id"] == "vitrines" and step["status"] == "done" for step in job.steps)


@pytest.mark.parametrize("scenario", ["verified", "disabled", "editorial", "other_entry", "embedding_error"])
def test_busca_corpus_contextualiza_apenas_definicao_verificada(tmp_path, monkeypatch, scenario):
    import numpy as np

    text = "A proéxis é a programação existencial."
    embeds = []
    queries = []

    class GlossaryMS(FakeMS):
        def install(self, mp):
            super().install(mp)
            mp.setattr(pipeline.ms, "semantic_overview", self.semantic)
            mp.setattr(pipeline.ms, "embed", self.embed)

        def term_context(self, t, **kwargs):
            return {
                "has_cons_meaning": True, "context": text,
                "matched_term": "Maxiproéxis" if scenario == "other_entry" else t,
                "kind": "ia" if scenario == "editorial" else "canonica",
                "verification": "exact",
                "definitions": [{
                    "id": "glossario-proexis", "text": text, "citation": "Waldo Vieira, p. 18",
                    "source": {"work_title": "Enciclopédia", "source_id": "ecwv", "record_index": 18},
                }],
            }

        def embed(self, texts):
            embeds.append(texts)
            if scenario == "embedding_error":
                raise ConnectionError("embeddings indisponíveis")
            return [np.array([2.0, 0.0]), np.array([0.0, 3.0])]

        def semantic(self, term, limit, threshold, *, use_rag, source_ids, exclude_lexical, vector=None):
            queries.append((term, use_rag, exclude_lexical, vector))
            return {"groups": []}

    monkeypatch.setattr(pipeline.ms, "vectors", lambda *a, **k: {})
    job = _run(tmp_path, monkeypatch, GlossaryMS(), researchMode="corpus", searchType="hybrid",
               tabs=["caderno"], glossaryMode="full", semanticGlossaryContext=scenario != "disabled")
    assert job.status == "done", job.error
    assert len(queries) == 1
    term, use_rag, exclude_lexical, vector = queries[0]
    assert term == "Proéxis" and not use_rag and exclude_lexical
    assert embeds == ([["Proéxis", f"Proéxis: {text}"]] if scenario in ("verified", "embedding_error") else [])
    if scenario == "verified":
        expected = np.array([0.35, 0.65])
        assert np.allclose(vector, expected / np.linalg.norm(expected))
    else:
        assert vector is None
    expected_status = {"verified": "used", "disabled": None, "embedding_error": "fallback"}
    assert job.result["semantic"].get("glossaryContext") == expected_status.get(scenario, "unavailable")


def test_obra_fora_do_ar_vira_aviso(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, FakeMS(down={"dac"}))
    assert job.status == "done", job.error
    assert [s["indexId"] for s in job.result["lexical"]["sources"]] == ["lo-tab"]
    assert any("Dicionário de Argumentos" in w for w in job.result["warnings"])


@pytest.mark.parametrize("term,kw", [("Proéxis", {}), ("Paradireito e Cosmoética", {"multiMode": "each"})],
                         ids=["um", "each"])
def test_a_obra_fora_do_ar_nao_segura_o_sentido_pelo_corpus(tmp_path, monkeypatch, term, kw):
    """STATUS, item 36: a obra que falha conta como buscada, e as entregas da léxica (a do termo e a de cada
    conceito) saem sem esperar o prazo do Sentido pelo corpus."""
    import time

    from app import handoff, run_context

    monkeypatch.setattr(run_context, "SENSE_LEX_WAIT", 60.0)
    entregas: list[tuple[str, str]] = []
    real = handoff.Handoffs.put

    def put(self, name, key, value):
        entregas.append((name, key))
        return real(self, name, key, value)

    monkeypatch.setattr(handoff.Handoffs, "put", put)
    t0 = time.perf_counter()
    job = _run(tmp_path, monkeypatch, FakeMS(down={"dac"}), term=term, **kw)
    assert job.status == "done", job.error
    assert time.perf_counter() - t0 < 10  # bem abaixo do prazo de 60 s
    assert ("lexica", "") in entregas
    if kw:
        assert {k for n, k in entregas if n == "lexica_conceito"} == {"Paradireito", "Cosmoética"}


def test_todas_as_obras_fora_do_ar_e_erro(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, FakeMS(down={"lo-tab", "dac"}))
    assert job.status == "error" and "todas as obras" in job.error


def test_glossario_fora_do_ar_vira_aviso(tmp_path, monkeypatch):
    job = _run(tmp_path, monkeypatch, FakeMS(glossary_down=True))
    assert job.status == "done", job.error
    assert any("Glossário" in w for w in job.result["warnings"])


@pytest.mark.parametrize("mode", ["each", "relation"])
def test_varios_conceitos_com_obra_fora_do_ar(tmp_path, monkeypatch, mode):
    job = _run(tmp_path, monkeypatch, FakeMS(down={"dac"}), term="Paradireito e Cosmoética", multiMode=mode)
    assert job.status == "done", job.error
    rel = job.result["relation"]
    assert rel["done"] and [s["indexId"] for s in rel["sources"]] == ["lo-tab"]
    if mode == "each":
        assert all(not p.get("error") for p in job.result["parts"])


class RejectingMS(FakeMS):
    """O corpus não confirma a definição do glossário (pergunta g#)."""

    def decide(self, input_text, questions, **k):
        out = super().decide(input_text, questions, **k)
        return [dict(a, probability=0.05) if a["name"].startswith("g") else a for a in out]


@pytest.mark.parametrize("mode", ["canonical", "full", "off"])
def test_glossario_conferido_pelo_corpus(tmp_path, monkeypatch, mode):
    from app import glossary
    monkeypatch.setattr(glossary, "REVIEW_PATH", tmp_path / "revisao.json")
    job = _run(tmp_path, monkeypatch, RejectingMS(), glossaryMode=mode)
    assert job.status == "done", job.error
    r = job.result
    assert r["corpusSense"]["evaluated"] == 6 and r["corpusSense"]["items"]
    if mode in ("off", "canonical"):
        assert not r["glossary"]["found"] and "check" not in r["glossary"]
        assert not glossary.review_list()
        return
    assert r["glossary"]["check"]["status"] == "rejected" and glossary.review_list()
    if mode == "canonical":
        assert r["glossary"]["context"] == "" and r["glossary"]["rejected"]
    else:
        assert r["glossary"]["context"] and any("Completo" in w for w in r["warnings"])






def test_sem_evidencia_as_secoes_sobre_o_conceito_nao_sao_redigidas(tmp_path, monkeypatch):
    class EmptyMS(FakeMS):
        def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
            term = " | ".join([term, *variants]) if variants else term
            return {"totalFound": 0, "results": []}

        def occurrences_multi(self, term, sids, size=200, ordering="bm25"):
            return {"totalFound": 0, "results": []}

    job = _run(tmp_path, monkeypatch, EmptyMS(glossary_down=True), term="Xyzologia")
    r = job.result
    assert not r.get("dossie") and not r["modules"]["sinonimologia"].get("content")
    assert r["modules"]["sinonimologia"].get("note") and not r["modules"]["sinonimologia"].get("content")


class FormsMS(FakeMS):
    """As formas do Thesaurus trazem parágrafos próprios (outras linhas)."""

    def occurrences(self, term, sid, size, ordering="bm25", whole=0, variants=None):
        term = " | ".join([term, *variants]) if variants else term
        out = super().occurrences(term, sid, size, ordering)
        if "paradireitologia" in term and out["results"]:
            out = {"totalFound": 3, "results": [dict(r, row=r["row"] + 100, id=f"{r['id']}f") for r in out["results"]]}
        return out


def test_varios_conceitos_leem_as_formas_do_thesaurus(tmp_path, monkeypatch):
    from app import run_multi

    monkeypatch.setattr(run_multi, "thesaurus_funnel_forms",
                        lambda term, ids, *a: ["paradireitologia"] if term == "Paradireito" and not a else [])
    job = _run(tmp_path, monkeypatch, FormsMS(), term="Paradireito e Cosmoética", multiMode="each")
    assert job.status == "done", job.error
    para, cosmo = job.result["parts"]
    assert para["funnelForms"] == ["paradireitologia"] and para["reading"]["thesaurusExtra"] > 0
    # os parágrafos das formas concorrem à base do conceito (aqui, quase iguais aos do termo, saem como repetidos)
    assert para["canon"]["stats"]["candidates"] == cosmo["canon"]["stats"]["candidates"] + para["reading"]["thesaurusExtra"]
    assert "funnelForms" not in cosmo


def test_busca_por_obra_pagina_acima_de_200(monkeypatch):
    from app import mainserver

    pages = []

    class Res:
        def __init__(self, body):
            self.status_code, self._body = 200, body

        def json(self):
            return self._body

    def post(url, json=None, timeout=None):
        pages.append(json)
        start = int(json.get("cursor") or 0)
        rows = [{"row": i} for i in range(start, min(start + json["pageSize"], 450))]
        nxt = str(start + len(rows)) if start + len(rows) < 450 else None
        return Res({"totalFound": 450, "results": rows, "nextCursor": nxt})

    monkeypatch.setattr(mainserver._session, "post", post)
    monkeypatch.setattr(mainserver, "_check", lambda res, what: res.json())
    got = mainserver.occurrences("x", "lo-tab", 500)
    assert len(got["results"]) == 450 and len(pages) == 3 and all(p["pageSize"] <= 200 for p in pages)
    assert len(mainserver.occurrences("x", "lo-tab", 120)["results"]) == 120
    assert len(mainserver.occurrences("x", "lo-tab", 120, whole=1000)["results"]) == 450  # a obra cabe: vêm todos
    assert len(mainserver.occurrences("x", "lo-tab", 120, whole=300)["results"]) == 120  # não cabe: só os primeiros


class LiteralMS(FakeMS):
    """O glossário com a definição literal conferida (a que o modo canônico aceita)."""

    def term_context(self, t, **kwargs):
        text = f"A {t.lower()} é o sentido técnico."
        return {"has_cons_meaning": True, "context": text, "matched_term": t, "kind": "canonica",
                "verification": "exact", "source_name": "Glossário",
                "definitions": [{"id": f"g-{t}", "text": text, "citation": f"Obra · {t} · p. 1",
                                 "source": {"work_title": "Obra", "author": "Autor"}}]}


def test_cada_conceito_segue_o_caminho_do_termo_simples(tmp_path, monkeypatch):
    """No modo «cada conceito», cada um tem a definição principal do glossário e a retirada dos itens repetidos,
    como a pesquisa de um conceito só."""
    job = _run(tmp_path, monkeypatch, LiteralMS(), term="Paradireito e Cosmoética", multiMode="each")
    assert job.status == "done", job.error
    para, cosmo = job.result["parts"]
    assert para["glossary"]["primary"] == {"text": "A paradireito é o sentido técnico.", "source": "Obra — Autor",
                                           "citation": "Obra · Paradireito · p. 1"}
    assert "_other" not in para["glossary"] and para["glossary"]["mode"]
    assert set(job.result.get("blocos") or {}) <= {"Paradireito", "Cosmoética"} and cosmo["glossary"]




def test_so_vitrines_e_sem_blocos_nao_marca_erro(tmp_path, monkeypatch):
    """1.6.016: sem Terminologia e Neologia, as Seções ficam sem nada a fazer (não é erro); com Blocos › Nenhum, a
    etapa dos blocos diz que foram desligados (não «sem base»)."""
    job = _run(tmp_path, monkeypatch, FakeMS(), tabs=["verbetes", "pensatas"], cardsBlocos=["nenhum"])
    assert job.status == "done", job.error
    st = {s["id"]: s for s in job.steps}
    assert st["modulos"]["status"] == "skipped", st["modulos"]
    assert st["blocos"]["status"] == "skipped" and "Nenhum" in st["blocos"]["detail"]
    assert not any((job.result.get("blocos") or {}).values())


def test_a_rota_de_refinar_nao_monta_as_etapas_a_mao():
    import ast
    import inspect
    import textwrap
    from app import routes_corpus

    src = textwrap.dedent(inspect.getsource(routes_corpus.build_router))
    rota = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "corpus_refine")
    chamadas = {n.func.attr for n in ast.walk(rota) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert "rebuscar" in chamadas
    assert not {c for c in chamadas if c.startswith(("start_", "collect_"))}


def test_refinar_respeita_o_cache_desligado_dos_ajustes(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    modos: list[str] = []

    class CacheMS(FakeMS):
        def occurrences(self, term, source_id, page_size, ordering="bm25", whole=0, variants=None):
            term = " | ".join([term, *variants]) if variants else term
            modos.append(ms_cache.decisions_cache.get())
            return super().occurrences(term, source_id, page_size, ordering, whole)

    job = _run(tmp_path, monkeypatch, CacheMS(), researchMode="corpus", searchType="lexical", llmCache=False)
    assert modos and set(modos) == {"refresh"}
    modos.clear()
    ms_cache.cache_decisions("use")  # o modo que a pesquisa deixou não vale para a rota
    r = TestClient(app).post(f"/api/research/{job.id}/corpus-refine", json={"lexicalStem": True})
    assert r.status_code == 200, r.text
    assert modos and set(modos) == {"refresh"}
