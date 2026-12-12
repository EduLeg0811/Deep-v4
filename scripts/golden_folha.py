"""A folha de anotação do golden set editorial (benchmarks/golden.json; STATUS, item 18).

    python scripts/golden_folha.py exportar [--por-termo 40]
    python scripts/golden_folha.py importar benchmarks/golden-folha/golden-folha.xlsx

`exportar` monta uma planilha com uma aba por termo do banco. Os candidatos vêm da pesquisa gravada mais recente do
termo (a base canônica, com a nota da IA, os fixos primeiro) ou, sem pesquisa gravada, da busca léxica do MainServer
nas obras padrão (ranqueada por BM25, sem custo de IA). O dono marca «x» nas colunas «Canônica» e «Citado».

`importar` lê as marcas e grava no golden.json: as chaves marcadas em «naCanonica» e «citados» e «anotado»: true nos
termos com alguma marca. Termos sem marca ficam como estão.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from benchmark import GOLDEN, OUT, passage_key, passage_keyer  # noqa: E402

FOLHA = OUT / "golden-folha" / "golden-folha.xlsx"  # benchmarks/*/ fica fora do git
FONTES_LEXICAS = ["ec_wv", "lo", "dac"]  # as obras padrão da pesquisa (config.DEFAULTS["sources"])
COLUNAS = ["Chave", "Obra", "Título", "Trecho", "Nota IA", "Na canônica", "Citado", "Canônica (dono)",
           "Citado (dono)", "Observação"]
COL_CANON, COL_CITADO = COLUNAS.index("Canônica (dono)"), COLUNAS.index("Citado (dono)")
MARCAS = {"x", "s", "sim", "1", "✔", "✓"}
COMO_ANOTAR = [
    "Uma aba por termo. Cada linha é um trecho candidato, identificado pela chave obra/parágrafo.",
    "Canônica (dono): marque x se uma boa pesquisa do termo PRECISA ter este trecho na base canônica.",
    "Citado (dono): marque x se os textos da pesquisa PRECISAM citar este trecho como [T#].",
    "Deixe em branco o que não é obrigatório. Não é preciso marcar todos: 5 a 15 trechos por termo bastam.",
    "Na canônica / Citado: o que a pesquisa gravada trouxe (— quando o candidato veio só da busca léxica).",
    "Observação vai para a «nota» do termo no golden.json.",
    "Depois: python scripts/golden_folha.py importar " + str(FOLHA.relative_to(ROOT)).replace("\\", "/"),
]


def _limpo(texto: str) -> str:
    return re.sub(r"\*+", "", texto or "").strip()


def _pesquisas_gravadas() -> dict[str, tuple[str, Path]]:
    """A pesquisa gravada mais recente de cada termo, em benchmarks/ e reports/, com base canônica."""
    achadas: dict[str, tuple[str, Path]] = {}
    caminhos = list(OUT.glob("**/*.json")) + list((ROOT / "reports").glob("*/result.json"))
    for caminho in caminhos:
        if caminho.stat().st_size < 20_000 or caminho.name.endswith(".porteira.json"):
            continue
        try:
            dado = json.loads(caminho.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if not isinstance(dado, dict) or not isinstance(dado.get("result"), dict):
            continue
        if not any(it.get("row") is not None for it in _canon(dado)):  # formato antigo, sem o parágrafo
            continue
        termo, quando = str(dado.get("term") or ""), str(dado.get("finishedAt") or dado.get("createdAt") or "")
        if termo and quando >= achadas.get(termo, ("", caminho))[0]:
            achadas[termo] = (quando, caminho)
    return achadas


def _canons(dado: dict[str, Any]) -> list[dict[str, Any]]:
    result = dado.get("result") or {}
    canons = [c["canon"] for c in result.get("parts") or [result] if isinstance(c, dict) and c.get("canon")]
    if relation := (result.get("relation") or {}).get("canon"):
        canons.append(relation)
    return canons


def _canon(dado: dict[str, Any]) -> list[dict[str, Any]]:
    return [it for c in _canons(dado) for it in c.get("items") or []]


def candidatos_da_pesquisa(dado: dict[str, Any], limite: int) -> list[dict[str, Any]]:
    """Os itens da base canônica: os fixos primeiro, depois pela nota da IA. Uma linha por chave."""
    chave_de = passage_keyer(_canons(dado))
    citados = {chave_de(c) for c in (dado.get("result") or {}).get("citations") or []}
    itens = sorted(_canon(dado), key=lambda it: (not it.get("pinned"), -float(it.get("score") or 0)))
    linhas, vistas = [], set()
    for it in itens:
        chave = chave_de(it)
        if not chave or chave in vistas:
            continue
        vistas.add(chave)
        linhas.append({"chave": chave, "obra": it.get("source") or it.get("indexId"), "titulo": it.get("title") or "",
                       "trecho": _limpo(it.get("text") or ""), "nota": it.get("score"), "canon": "sim",
                       "citado": "sim" if chave in citados else "não"})
        if len(linhas) >= limite:
            break
    return linhas


def candidatos_lexicos(termo: str, limite: int) -> list[dict[str, Any]]:
    """Sem pesquisa gravada: a busca léxica do MainServer nas obras padrão (cada parte de «A e B» à parte)."""
    sys.path.insert(0, str(ROOT / "backend"))
    from app import mainserver as ms

    partes = [p.strip() for p in re.split(r"\s+e\s+", termo)] if " e " in termo else [termo]
    por_parte = max(1, limite // len(partes))
    linhas, vistas = [], set()
    for parte in partes:
        novos = 0
        for r in _ocorrencias(ms, parte, por_parte):
            chave = passage_key(r.get("sourceId"), r.get("row"))
            if not chave or chave in vistas:
                continue
            vistas.add(chave)
            linhas.append({"chave": chave, "obra": r.get("sourceLabel") or r.get("sourceId"),
                           "titulo": r.get("title") or "", "trecho": _limpo(r.get("text") or ""), "nota": None,
                           "canon": "—", "citado": "—"})
            novos += 1
            if novos >= por_parte:
                break
    return linhas[:limite]


def _ocorrencias(ms: Any, parte: str, quantos: int) -> list[dict[str, Any]]:
    """As obras padrão primeiro; o corpus inteiro se elas trazem pouco. Sem a expressão exata no corpus, a 1ª palavra,
    filtrada pelas outras («Comunex de Paraprocedência» → «Comunex» com «paraproced…»)."""
    achados = list(ms.occurrences_multi(parte, FONTES_LEXICAS, page_size=quantos * 2).get("results") or [])
    if len(achados) < quantos:
        achados += ms.occurrences_multi(parte, [], page_size=200).get("results") or []
    if achados:
        return achados
    palavras = [w for w in re.findall(r"\w+", parte) if len(w) > 3]
    if len(palavras) < 2:
        return []
    radicais = [w.lower()[:7] for w in palavras[1:]]
    soltos = ms.occurrences_multi(palavras[0], [], page_size=200).get("results") or []
    return [r for r in soltos if all(rad in str(r.get("text") or "").lower() for rad in radicais)]


def _aba(termo: str, usados: set[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\]", "", termo)[:31]
    nome, i = base, 2
    while nome in usados:
        nome = f"{base[:28]} {i}"
        i += 1
    usados.add(nome)
    return nome


def exportar(por_termo: int, destino: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    gravadas = _pesquisas_gravadas()
    livro = Workbook()
    guia = livro.active
    guia.title = "Como anotar"
    guia.column_dimensions["A"].width = 120
    for linha in COMO_ANOTAR:
        guia.append([linha])
    guia.append([])
    guia.append(["Termo", "Origem dos candidatos"])
    usados = {"Como anotar"}
    for termo in golden["termos"]:
        if termo in gravadas:
            quando, caminho = gravadas[termo]
            linhas = candidatos_da_pesquisa(json.loads(caminho.read_text(encoding="utf-8")), por_termo)
            origem = f"pesquisa gravada de {quando[:10]} ({caminho.relative_to(ROOT).as_posix()})"
        else:
            linhas = candidatos_lexicos(termo, por_termo)
            origem = ("busca léxica do MainServer (" + ", ".join(FONTES_LEXICAS)
                      + "; o corpus inteiro quando essas trazem pouco), sem pesquisa gravada")
        guia.append([termo, origem])
        aba = livro.create_sheet(_aba(termo, usados))
        aba.append(["Termo:", termo, "", origem])
        aba.append(COLUNAS)
        for celula in aba[2]:
            celula.font = Font(bold=True)
            celula.fill = PatternFill("solid", fgColor="DDE6F0")
        for linha in linhas:
            aba.append([linha["chave"], linha["obra"], linha["titulo"], linha["trecho"], linha["nota"],
                        linha["canon"], linha["citado"], "", "", ""])
        for col, largura in zip("ABCDEFGHIJ", [12, 18, 22, 90, 8, 11, 8, 15, 13, 30]):
            aba.column_dimensions[col].width = largura
        for row in aba.iter_rows(min_row=3):
            for celula in row:
                celula.alignment = Alignment(wrap_text=True, vertical="top")
        marca = DataValidation(type="list", formula1='"x"', allow_blank=True)
        aba.add_data_validation(marca)
        if linhas:
            marca.add(f"H3:I{len(linhas) + 2}")
        aba.freeze_panes = "A3"
        print(f"{termo}: {len(linhas)} candidatos · {origem}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    livro.save(destino)
    print(f"\nFolha: {destino}")


def marcas_da_folha(abas: dict[str, list[list[Any]]]) -> dict[str, dict[str, Any]]:
    """As marcas do dono por termo, a partir das linhas de cada aba (a 1ª traz o termo; a 2ª, os cabeçalhos)."""
    marcadas: dict[str, dict[str, Any]] = {}
    for linhas in abas.values():
        if len(linhas) < 2 or not linhas[0] or linhas[0][0] != "Termo:":
            continue
        termo = str(linhas[0][1])
        canon, citados, notas = [], [], []
        for linha in linhas[2:]:
            linha = list(linha) + [None] * (len(COLUNAS) - len(linha))
            chave = str(linha[0] or "").strip()
            if not chave:
                continue
            if str(linha[COL_CANON] or "").strip().lower() in MARCAS:
                canon.append(chave)
            if str(linha[COL_CITADO] or "").strip().lower() in MARCAS:
                citados.append(chave)
            if obs := str(linha[COLUNAS.index("Observação")] or "").strip():
                notas.append(f"{chave}: {obs}")
        if canon or citados:
            marcadas[termo] = {"naCanonica": canon, "citados": citados, "nota": "; ".join(notas)}
    return marcadas


def aplicar(golden: dict[str, Any], marcadas: dict[str, dict[str, Any]]) -> list[str]:
    """Grava as marcas nos termos do golden set. Devolve os termos atualizados."""
    feitos = []
    for termo, marca in marcadas.items():
        if termo not in golden["termos"]:
            raise SystemExit(f"«{termo}» não está no golden.json")
        golden["termos"][termo] = {"anotado": True, **marca}
        feitos.append(termo)
    return feitos


def importar(folha: Path) -> None:
    from openpyxl import load_workbook

    livro = load_workbook(folha, read_only=True, data_only=True)
    abas = {aba.title: [list(r) for r in aba.iter_rows(values_only=True)] for aba in livro.worksheets}
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    feitos = aplicar(golden, marcas_da_folha(abas))
    GOLDEN.write_text(json.dumps(golden, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for termo in feitos:
        e = golden["termos"][termo]
        print(f"{termo}: {len(e['naCanonica'])} na canônica, {len(e['citados'])} citados")
    print(f"{len(feitos)} termo(s) anotado(s) em {GOLDEN.relative_to(ROOT).as_posix()}" if feitos
          else "Nenhuma marca na folha: o golden.json ficou como estava.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("exportar", help="monta a folha de candidatos")
    ex.add_argument("--por-termo", type=int, default=40)
    ex.add_argument("--saida", type=Path, default=FOLHA)
    im = sub.add_parser("importar", help="grava no golden.json as marcas da folha")
    im.add_argument("folha", type=Path, nargs="?", default=FOLHA)
    args = ap.parse_args()
    if args.cmd == "exportar":
        exportar(args.por_termo, args.saida)
    else:
        importar(args.folha)


if __name__ == "__main__":
    main()
