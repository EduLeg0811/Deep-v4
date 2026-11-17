"""Rotulagem do conjunto de referência (ADR 0004, fase 0): um servidor local, só da biblioteca padrão.

Uso:

    python backend/tools/rotular.py [reports/referencia_2026-11] [--port 8030]

Abre http://127.0.0.1:8030. Lê os conjuntos que backend/tools/amostrar.py gravou na pasta (<conceito>.json) e grava
os rótulos ao lado, em <conceito>.labels.json, a cada mudança (dá para parar e retomar). Nada sai da máquina.
"""
from __future__ import annotations

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SLUG = re.compile(r"^[\w-]+$")


def make_handler(folder: Path) -> type[BaseHTTPRequestHandler]:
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

        def _slug(self, prefix: str) -> str | None:
            slug = self.path[len(prefix):].split("?")[0]
            from urllib.parse import unquote
            slug = unquote(slug)
            return slug if SLUG.match(slug) else None

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/index.html"):
                self._send(200, (HERE / "rotular.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/conjuntos":
                out = []
                for f in sorted(folder.glob("*.json")):
                    if f.name.endswith(".labels.json"):
                        continue
                    data = json.loads(f.read_text(encoding="utf-8"))
                    lab = folder / f"{f.stem}.labels.json"
                    done = len(json.loads(lab.read_text(encoding="utf-8"))) if lab.exists() else 0
                    out.append({"slug": f.stem, "term": data.get("term"), "total": len(data.get("items") or []),
                                "done": done})
                self._json(out)
            elif self.path.startswith("/api/conjunto/"):
                slug = self._slug("/api/conjunto/")
                f = folder / f"{slug}.json"
                if not slug or not f.exists():
                    return self._json({"error": "conjunto não encontrado"}, 404)
                data = json.loads(f.read_text(encoding="utf-8"))
                for it in data.get("items") or []:
                    it.pop("meta", None)  # a nota e a origem não vão à tela: o rótulo não deve se guiar por elas
                self._json(data)
            elif self.path.startswith("/api/rotulos/"):
                slug = self._slug("/api/rotulos/")
                f = folder / f"{slug}.labels.json"
                if not slug:
                    return self._json({"error": "nome inválido"}, 400)
                self._json(json.loads(f.read_text(encoding="utf-8")) if f.exists() else {})
            else:
                self._json({"error": "não encontrado"}, 404)

        def do_PUT(self) -> None:  # noqa: N802
            if not self.path.startswith("/api/rotulos/"):
                return self._json({"error": "não encontrado"}, 404)
            slug = self._slug("/api/rotulos/")
            if not slug or not (folder / f"{slug}.json").exists():
                return self._json({"error": "conjunto não encontrado"}, 404)
            size = int(self.headers.get("Content-Length") or 0)
            try:
                labels = json.loads(self.rfile.read(size).decode("utf-8"))
                assert isinstance(labels, dict)
            except Exception:  # noqa: BLE001
                return self._json({"error": "rótulos inválidos"}, 400)
            target = folder / f"{slug}.labels.json"
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(target)  # gravação atômica: um corte no meio não estraga o arquivo
            self._json({"ok": True, "done": len(labels)})

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?", default=str(ROOT / "reports" / "referencia_2026-11"))
    ap.add_argument("--port", type=int, default=8030)
    a = ap.parse_args()
    folder = Path(a.folder)
    folder.mkdir(parents=True, exist_ok=True)
    print(f"Rotulagem em http://127.0.0.1:{a.port} (pasta {folder})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(folder)).serve_forever()


if __name__ == "__main__":
    main()
