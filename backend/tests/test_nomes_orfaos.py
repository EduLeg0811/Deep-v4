"""Catraca do código morto: um nome do app que nenhum código lê.

Confere três espécies de nome: os do nível de módulo (função, classe, constante), os membros de classe (método,
atributo, campo de dataclass) e os atributos gravados em `self.x = …`. Um nome conta como usado quando o código do
app, de `tools/` ou de `scripts/` o lê: um `Name` ou `Attribute` em leitura; uma string idêntica ao nome passada
a uma chamada, usada como chave (`st["x"]`, `getattr(o, "x")`, `RunStateField("bucket", "x")`) ou comparada; um nome
numa anotação entre aspas (`run: "EtapaRun"`). A leitura de um apelido (`import x as y`) conta para o nome original.

Não contam: a própria definição, um `import` (a fachada que reexporta um nome sem leitor não o salva), uma docstring ou
comentário que o mencione, uma string dentro de uma coleção literal, a string que repete o nome que a recebe
(`x = RunStateField("bucket", "x")`). Os campos que a tela lê pelo JSON contam pelas palavras de `frontend/src`
(os `*.gerado.ts` incluídos). A conferência é por nome, não por dono: um nome igual em outra classe ou na tela o salva.

Os testes não contam como uso: um nome que só eles leem é código morto. Ficam de fora as funções registradas num
`router` ou no `app` (as rotas, que o FastAPI chama) e os nomes com `__`. `DECLARADOS` são os nomes que existem para
serem lidos de fora (pelos testes); a lista só pode encolher, salvo decisão do dono.
"""
from __future__ import annotations

import ast
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
FRONTEND = BACKEND.parent / "frontend" / "src"
PY_USUARIOS = [*APP.rglob("*.py"), *(BACKEND / "tools").rglob("*.py"), *(BACKEND.parent / "scripts").rglob("*.py")]

REGISTROS = {"router", "app"}
PAIS_DE_CHAVE = (ast.Call, ast.keyword, ast.Subscript, ast.Compare)

DECLARADOS = {
    "receitas.SEM_PRODUCAO",  # test_settings_contract: os cards da tela sem produção
    "cards.CATEGORIAS",  # test_cards_registro: o vocabulário do registro
    "cards.SELECOES",
    "cards.CONFERENCIAS",
    "clusters.invalidate_cache",  # test_clusters: limpa o cache do grafo entre casos
    "schema.CHAVES_CONCEITO",  # test_fiacao_comportamento: o formato de um conceito
}


def _arvores(arquivos: list[Path]) -> Iterator[tuple[Path, ast.Module]]:
    for f in arquivos:
        yield f, ast.parse(f.read_text(encoding="utf-8"))


def _usos() -> Counter[str]:
    usos: Counter[str] = Counter()
    apelidos: list[tuple[str, str]] = []
    for _, arvore in _arvores(PY_USUARIOS):
        pais = {filho: no for no in ast.walk(arvore) for filho in ast.iter_child_nodes(no)}
        anotacoes = {id(x) for no in ast.walk(arvore) for a in _anotacoes(no) for x in ast.walk(a)}
        for no in ast.walk(arvore):
            if isinstance(no, ast.alias) and no.asname:
                apelidos.append((no.name.rsplit(".", 1)[-1], no.asname))
            if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) in anotacoes:
                usos.update(re.findall(r"[A-Za-z_]\w*", no.value))
                continue
            if isinstance(no, ast.Name) and isinstance(no.ctx, (ast.Load, ast.Del)):
                usos[no.id] += 1
            elif isinstance(no, ast.Attribute) and isinstance(no.ctx, (ast.Load, ast.Del)):
                usos[no.attr] += 1
            elif isinstance(no, ast.AugAssign) and isinstance(no.target, ast.Attribute):
                usos[no.target.attr] += 1  # `self.x += 1` lê o x
            elif (isinstance(no, ast.Constant) and isinstance(no.value, str) and no.value.isidentifier()
                  and isinstance(pais.get(no), PAIS_DE_CHAVE) and no.value not in _recebe(no, pais)):
                usos[no.value] += 1
    for nome, apelido in apelidos:
        usos[nome] += usos[apelido]
    for f in FRONTEND.rglob("*.ts*"):
        usos.update(re.findall(r"[A-Za-z_]\w*", f.read_text(encoding="utf-8")))
    return usos


def _anotacoes(no: ast.AST) -> list[ast.expr]:
    if isinstance(no, ast.arg):
        return [no.annotation] if no.annotation else []
    if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return [no.returns] if no.returns else []
    if isinstance(no, ast.AnnAssign):
        return [no.annotation]
    return []


def _recebe(no: ast.AST, pais: dict[ast.AST, ast.AST]) -> set[str]:
    """Os nomes que recebem a atribuição em que `no` está."""
    while no in pais and not isinstance(no, ast.stmt):
        no = pais[no]
    return set(_alvos(no)) if isinstance(no, ast.stmt) else set()


def _livre(no: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for d in no.decorator_list:
        f = d.func if isinstance(d, ast.Call) else d
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in REGISTROS:
            return False
    return True


def _alvos(no: ast.stmt) -> list[str]:
    if isinstance(no, ast.Assign):
        return [t.id for t in no.targets if isinstance(t, ast.Name)]
    if isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name):
        return [no.target.id]
    return []


def _definidos(arvore: ast.Module) -> Iterator[tuple[str, str]]:
    """(rótulo, nome) de cada nome conferido num módulo: `nome`, `Classe.nome` ou `self.nome`."""
    for no in arvore.body:
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and _livre(no):
            yield no.name, no.name
        elif isinstance(no, ast.ClassDef):
            yield no.name, no.name
        for nome in _alvos(no):
            yield nome, nome
    for cls in (n for n in ast.walk(arvore) if isinstance(n, ast.ClassDef)):
        for no in cls.body:
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and _livre(no):
                yield f"{cls.name}.{no.name}", no.name
            for nome in _alvos(no):
                yield f"{cls.name}.{nome}", nome
    for no in ast.walk(arvore):
        alvos = no.targets if isinstance(no, ast.Assign) else [no.target] if isinstance(no, ast.AnnAssign) else []
        for alvo in alvos:
            for x in ast.walk(alvo):
                if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == "self":
                    yield f"self.{x.attr}", x.attr


def _orfaos() -> set[str]:
    usos = _usos()
    orfaos = set()
    for f, arvore in _arvores(list(APP.rglob("*.py"))):
        modulo = ".".join(f.relative_to(APP).with_suffix("").parts)
        for rotulo, nome in _definidos(arvore):
            if not nome.startswith("__") and not usos[nome]:
                orfaos.add(f"{modulo}.{rotulo}")
    return orfaos


def test_nenhum_nome_do_app_sem_uso():
    orfaos = _orfaos()
    assert not orfaos - DECLARADOS, f"nomes do app que nada lê (apague ou use): {sorted(orfaos - DECLARADOS)}"
    assert not DECLARADOS - orfaos, f"já lidos no app; tire de DECLARADOS: {sorted(DECLARADOS - orfaos)}"
