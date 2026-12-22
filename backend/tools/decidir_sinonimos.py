"""Página local para a pessoa decidir os pares em dúvida do Thesaurus.

Uso (com o MainServer no ar):

    python -X utf8 backend/tools/decidir_sinonimos.py [--port 8031]

Abre http://127.0.0.1:8031. Lê os pares de data/thesaurus_decisoes_dono.txt e grava cada decisão na mesma linha, na hora
(dá para parar e retomar). O par e o seu inverso são uma decisão só. Nada sai da máquina.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from app import config as app_config  # noqa: E402
from app.storage import replace_atomic, temp_beside  # noqa: E402
from app.textutil import plain  # noqa: E402
from app.thesaurus import builder, config, equivalencia, service  # noqa: E402
from app.thesaurus.corpus_stats import CorpusStats  # noqa: E402
from app.thesaurus.text import normalize_for_match  # noqa: E402

LINHA = re.compile(r"^(# \?|\+|-) ([^=#]+?) = ([^=#]+?)(\s*#.*)?$")
SINAIS = {"sim": "+", "nao": "-", "aberto": "# ?"}
ESTADOS = {v: k for k, v in SINAIS.items()}
GRUPOS = (("Formas frequentes", "frequentes"), ("Pares em que os dois", "divergentes"))
EXEMPLOS, TRECHO = 3, 360


def ler_pares(texto: str) -> list[dict[str, Any]]:
    """Os pares do arquivo, um por dupla de formas: {a, b, estado, grupo}."""
    out: dict[frozenset[str], dict[str, Any]] = {}
    grupo = "outros"
    for linha in texto.splitlines():
        if m := LINHA.match(linha):
            chave = frozenset((m[2], m[3]))
            par = out.setdefault(chave, {"a": m[2], "b": m[3], "estado": ESTADOS[m[1]], "grupo": grupo})
            if grupo == "frequentes":  # o grupo que mais pesa na busca vale para o par
                par["grupo"] = grupo
        elif linha.startswith("# "):
            grupo = next((g for inicio, g in GRUPOS if linha[2:].startswith(inicio)), "outros")
    return list(out.values())


def decidir(texto: str, a: str, b: str, estado: str) -> str | None:
    """O arquivo com a decisão nas linhas do par e do seu inverso; None se o par não está nele."""
    linhas, achou = texto.splitlines(), False
    for i, linha in enumerate(linhas):
        m = LINHA.match(linha)
        if m and {m[2], m[3]} == {a, b}:
            linhas[i], achou = f"{SINAIS[estado]} {m[2]} = {m[3]}{m[4] or ''}", True
    return "\n".join(linhas) + "\n" if achou else None


def recorte(texto: str, forma: str) -> str:
    """O trecho em volta da forma, com ela entre ⟦ ⟧."""
    texto = plain(texto).strip()
    palavras = [re.escape(p) for p in forma.split()]
    alvo = re.compile(r"\b" + r"[\W_]+".join(palavras) + r"\b")
    # a posição se acha sem acento, letra a letra, para valer também no texto original
    simples = "".join(normalize_for_match(c)[:1] or (" " if not c.isalnum() else c.lower()) for c in texto)
    m = alvo.search(simples)
    if not m:
        return texto[:TRECHO]
    ini, fim = max(0, m.start() - TRECHO // 2), min(len(texto), m.end() + TRECHO // 2)
    return (("…" if ini else "") + texto[ini:m.start()] + "⟦" + texto[m.start():m.end()] + "⟧" + texto[m.end():fim]
            + ("…" if fim < len(texto) else ""))


class Dados:
    def __init__(self) -> None:
        self.stats = CorpusStats()
        self.trava = threading.Lock()
        self.definicoes = equivalencia.definicoes_do_glossario(builder.read_glossary(app_config.THESAURUS_GLOSSARY), limite=600)
        self.vereditos = equivalencia.ler(config.RELACOES_PATH)
        self.termos = service.current().terms
        self.detalhes: dict[tuple[str, str], dict[str, Any]] = {}

    def pares(self) -> list[dict[str, Any]]:
        pares = ler_pares(config.DONO_PATH.read_text(encoding="utf-8"))
        docs = self.stats.doc_counts({x for p in pares for x in (p["a"], p["b"])})
        ordem = {"frequentes": 0, "divergentes": 1, "outros": 2}
        pares.sort(key=lambda p: (ordem[p["grupo"]], -docs[p["b"]]))
        grafia = equivalencia.grafia_do_corpus
        return [{**p, "termo": grafia(p["a"]), "forma": grafia(p["b"])}
                for p in pares]

    def _exemplos(self, forma: str, outra: str) -> list[dict[str, str]]:
        """Trechos só com a forma, de obras diferentes: os que a busca ganharia."""
        res = requests.post(f"{app_config.MAINSERVER_URL}/api/lexical/occurrences", timeout=30, json={
            "term": forma, "variants": [], "ordering": "source_order", "pageSize": 200, "cursor": "", "sourceIds": []})
        res.raise_for_status()
        linhas = [r for r in res.json().get("results") or [] if outra not in normalize_for_match(r.get("text") or "")]
        por_obra: dict[str, list[dict[str, Any]]] = {}
        for r in linhas:
            por_obra.setdefault(r["sourceId"], []).append(r)
        escolhidos = [rs[len(rs) // 2] for rs in por_obra.values()][:EXEMPLOS]
        escolhidos += [r for r in linhas if r not in escolhidos][:EXEMPLOS - len(escolhidos)]
        return [{"obra": r.get("sourceLabel") or r["sourceId"], "titulo": plain(r.get("title") or "")[:90],
                 "texto": recorte(r.get("text") or "", forma)} for r in escolhidos]

    def detalhe(self, a: str, b: str) -> dict[str, Any]:
        if (a, b) not in self.detalhes:
            # a mesma contagem nos três casos: a da busca, e não a do vocabulário
            so_a, so_b, juntos = (self.stats.matching_texts_with_total(f, limit=1)[1] for f in ([a], [b], [a, b]))
            v = self.vereditos.get((a, b)) or self.vereditos.get((b, a))
            self.detalhes[(a, b)] = {
                "definicaoTermo": self.definicoes.get(a, ""), "definicaoForma": self.definicoes.get(b, ""),
                "docsTermo": so_a, "docsForma": so_b,
                "ganhoTermo": juntos - so_a if a in self.termos else None,
                "ganhoForma": juntos - so_b if b in self.termos else None,
                "exemplos": self._exemplos(b, a), "ia": {"relacao": v["r"], "nota": v["p"]} if v else None}
        return self.detalhes[(a, b)]

    def gravar(self, a: str, b: str, estado: str) -> bool:
        with self.trava:
            novo = decidir(config.DONO_PATH.read_text(encoding="utf-8"), a, b, estado)
            if novo is not None:
                tmp = temp_beside(config.DONO_PATH)
                tmp.write_text(novo, encoding="utf-8", newline="\n")  # o fim de linha do arquivo não muda com o sistema
                replace_atomic(tmp, config.DONO_PATH)
            return novo is not None


def make_handler(dados: Dados, port: int) -> type[BaseHTTPRequestHandler]:
    origens = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_: Any) -> None:  # sem o log de cada pedido no terminal
            pass

        def _send(self, code: int, body: bytes, kind: str = "application/json; charset=utf-8") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: Any, code: int = 200) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self._send(200, (HERE / "decidir_sinonimos.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/pares":
                self._json(dados.pares())
            else:
                self._json({"error": "não encontrado"}, 404)

        def do_POST(self) -> None:
            if self.headers.get("Origin") not in origens:  # só a própria página grava
                return self._json({"error": "origem recusada"}, 403)
            try:
                pedido = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
                a, b, estado = str(pedido["a"]), str(pedido["b"]), str(pedido.get("estado") or "")
            except (ValueError, KeyError, TypeError):
                return self._json({"error": "pedido inválido"}, 400)
            if self.path == "/api/detalhe":
                try:
                    return self._json(dados.detalhe(a, b))
                except requests.RequestException:
                    return self._json({"error": "O MainServer não respondeu."}, 502)
            if self.path == "/api/decidir" and estado in SINAIS:
                return self._json({"ok": True}) if dados.gravar(a, b, estado) else self._json({"error": "par fora do arquivo"}, 404)
            self._json({"error": "não encontrado"}, 404)

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="Página local para decidir os sinônimos em dúvida")
    ap.add_argument("--port", type=int, default=8031)
    port = ap.parse_args().port
    print(f"Decisões em http://127.0.0.1:{port} (arquivo {config.DONO_PATH})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), make_handler(Dados(), port)).serve_forever()


if __name__ == "__main__":
    main()
