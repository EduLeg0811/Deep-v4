"""Nome de modelo de IA só em app/config.py (STATUS, item 19): trocar um modelo é mudar uma linha, e o Relatório,
o custo e o .docx leem o mesmo nome."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELO = re.compile(r"\b(gpt-\d|o\d-|claude-|gemini-)", re.I)


def test_nenhum_nome_de_modelo_fora_do_config():
    achados = []
    for pasta in ("backend/app", "backend/tools", "scripts"):
        for path in sorted((ROOT / pasta).rglob("*.py")):
            if path == ROOT / "backend/app/config.py":
                continue
            for n, linha in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if MODELO.search(linha):
                    achados.append(f"{path.relative_to(ROOT).as_posix()}:{n}: {linha.strip()}")
    assert not achados, "nome de modelo fora de app/config.py:\n" + "\n".join(achados)


def test_os_nomes_de_modelo_da_tela_estao_em_dia():
    """Se falhar, rode python -m tools.exportar_registro (na pasta backend)."""
    from app import config

    assert (ROOT / config.MODELOS_TS).read_text(encoding="utf-8") == config.modelos_ts()


def test_nenhum_nome_de_modelo_na_tela_fora_do_arquivo_gerado():
    achados = []
    for path in sorted((ROOT / "frontend/src").rglob("*.ts*")):
        if ".test." in path.name or path.name.endswith(".gerado.ts"):
            continue  # os testes da tela fixam nomes como dados; o gerado vem do config
        for n, linha in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if MODELO.search(linha):
                achados.append(f"{path.relative_to(ROOT).as_posix()}:{n}: {linha.strip()}")
    assert not achados, "nome de modelo na tela fora de lib/modelos.gerado.ts:\n" + "\n".join(achados)


def test_todo_modulo_que_pede_a_ia_tem_versao_de_prompt():
    """Mudar um prompt muda a versão da família dele (usage.PROMPT_VERSIONS), que cada pesquisa grava. O Modo BOT
    (app/bot) fica fora: não grava pesquisa. corpus_gate só repassa a chamada."""
    from app.usage import _PROMPT_FAMILIES

    registrados = {m for familia in _PROMPT_FAMILIES.values() for m in familia}
    pede = re.compile(r"\bms\.(llm|decide)\(|^[A-Z_]*SYSTEM[A-Z_]* = ", re.M)
    fora = [p.stem for p in sorted((ROOT / "backend/app").glob("*.py"))
            if p.stem not in registrados | {"corpus_gate"} and pede.search(p.read_text(encoding="utf-8"))]
    assert not fora, f"módulos que pedem à IA sem família em usage._PROMPT_FAMILIES: {fora}"
