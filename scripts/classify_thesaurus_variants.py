"""Classifica semanticamente os itens `kind='variant'` de data/thesaurus.json usando a OpenAI Decisions API.

Separa:
- 'flexao': exatamente o mesmo vocábulo/conceito flexionado em número, gênero ou grau (ex.: paradireito -> paradireitos)
- 'derivado': outra palavra, classe gramatical, especialidade ou especialista da mesma família (ex.: paradireitóloga, consciencial)
- 'ruido': palavra distinta sem relação conceitual direta apesar do radical inicial comum (ex.: pessoa -> pessoal, poder -> poderia)

Cada par recebe duas perguntas (a das definições e a das quatro relações), e vale a média das probabilidades: em 120 pares
de referência, 103 acertos contra 90 da primeira sozinha.

Uso:
    python scripts/classify_thesaurus_variants.py [--dry-run] [--reclassify]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import mainserver as ms  # noqa: E402
from app.storage import write_text_atomic  # noqa: E402
from app.textutil import is_inflection, norm  # noqa: E402
from app.thesaurus import config as cfg  # noqa: E402
from app.thesaurus.equivalencia import grafia_do_corpus  # noqa: E402

SYSTEM_INPUT = "Classificação lexical e morfossemântica do português e da terminologia da Conscienciologia."
CHOICES = [{"value": "flexao"}, {"value": "derivado"}, {"value": "ruido"}]
RELACOES = [
    {"value": "flexao", "description": "a mesma palavra em outro número, gênero ou grau"},
    {"value": "derivado", "description": "outra palavra da mesma família e do mesmo assunto: adjetivo, verbo, "
                                         "especialidade, especialista, praticante"},
    {"value": "outro_sentido", "description": "palavra parecida, de origem comum ou não, usada hoje em outro sentido"},
    {"value": "erro", "description": "erro de digitação ou de leitura, palavra que não existe"},
]
RUIDO_MIN = 0.40  # média de ruído a partir da qual a forma é «ruido»


def is_unambiguous_plural(head: str, form: str) -> bool:
    """True apenas para pluralização regular ou grau inequívoco (evita pares -o/-a ambíguos como ensino/ensina)."""
    a, b = norm(head), norm(form)
    if not a or not b or a == b:
        return False
    wa, wb = a.split(), b.split()
    if len(wa) != len(wb):
        return False

    def pair_ok(x: str, y: str) -> bool:
        if x == y:
            return True
        if x[:-1] == y[:-1] and ((x.endswith("o") and y.endswith("a")) or (x.endswith("a") and y.endswith("o"))):
            return False  # pares -o/-a podem ser mudança de classe (cosmoética/cosmoético) ou homônimos (direito/direita)
        return is_inflection(x, y) or is_inflection(y, x)

    return all(pair_ok(x, y) for x, y in zip(wa, wb)) and any(x != y for x, y in zip(wa, wb))


def _prompt(head_disp: str, form: str) -> str:
    return (
        f"Termo-base: «{head_disp}». Forma candidata: «{form}». Classifique a relação:\n"
        "flexao = exatamente o mesmo vocábulo/conceito apenas flexionado em singular/plural, gênero masculino/feminino "
        "(quando ambos são do mesmo substantivo ou adjetivo, ex.: amparador/amparadora, conscienciólogo/consciencióloga) "
        "ou grau (ex.: consciencia/consciencias, mulher/mulheres, organizadores/organizadora);\n"
        "derivado = palavra derivada ou cognata da mesma família semântica/conceitual no português ou na "
        "Conscienciologia, incluindo mudança de classe gramatical (substantivo<->adjetivo/advérbio/verbo, ex.: "
        "consciencia/consciencial, cosmoetica/cosmoetico, ensino/ensina), especialidade (-logia) ou especialista "
        "frente ao conceito (ex.: paradireito/paradireitologia, paradireito/paradireitologo, paradireito/paradireitologa, "
        "tenepes/tenepessista);\n"
        "ruido = palavra com sentido distinto ou não redutível ao conceito do termo-base apesar de compartilhar letras "
        "iniciais (ex.: pessoa/pessoal, poder/poderia, objeto/objetivo, maiores/maioria, direito/direita, "
        "baratrosfera/baratrosfero)."
    )


def _probs(answer: dict[str, Any]) -> dict[str, float]:
    return {str(p["value"]): float(p["probability"]) for p in answer.get("probabilities") or []}


def decide_class(definicao: dict[str, Any], relacao: dict[str, Any]) -> str | None:
    """A classe pela média das duas respostas; None se faltou alguma (a forma segue sem marca nova)."""
    a, b = _probs(definicao), _probs(relacao)
    if not a or not b:
        return None
    if (a.get("ruido", 0.0) + b.get("outro_sentido", 0.0) + b.get("erro", 0.0)) / 2 >= RUIDO_MIN:
        return "ruido"
    return max(("flexao", "derivado"), key=lambda k: a.get(k, 0.0) + b.get(k, 0.0))


def classify_thesaurus(path: Path, *, reclassify: bool = False, dry_run: bool = False, batch_size: int = 1200) -> dict[str, int]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    terms: dict[str, dict[str, Any]] = raw.get("terms") or {}

    auto_count = 0
    to_ask: list[tuple[str, str, str]] = []  # (head_key, head_disp, form)
    seen_pairs: dict[tuple[str, str], str] = {}

    for hkey, entry in terms.items():
        hdisp = entry.get("term") or hkey
        for f in entry.get("forms") or []:
            if f.get("kind") != "variant":
                continue
            if not reclassify and f.get("semantic") in ("flexao", "derivado", "ruido"):
                continue
            form = f.get("form") or ""
            if is_unambiguous_plural(hkey, form):
                if not dry_run:
                    f["semantic"] = "flexao"
                auto_count += 1
                continue
            pair = (hkey, form)
            if pair not in seen_pairs:
                seen_pairs[pair] = ""
                to_ask.append((hkey, hdisp, form))

    print(f"Plurais/flexões inequívocas (sem API): {auto_count}")
    print(f"Pares únicos enviados à Decisions API: {len(to_ask)}")
    if dry_run or not to_ask:
        return {"auto_flexao": auto_count, "asked": len(to_ask), "flexao": 0, "derivado": 0, "ruido": 0}

    t0 = time.perf_counter()
    for start in range(0, len(to_ask), batch_size):
        chunk = to_ask[start:start + batch_size]
        qs = [q for i, (_h, hdisp, form) in enumerate(chunk) for q in (
            {"type": "choice", "name": f"d{i}", "choices": CHOICES, "instructions": _prompt(hdisp, grafia_do_corpus(form))},
            {"type": "choice", "name": f"r{i}", "choices": RELACOES,
             "instructions": f"Qual é a relação da palavra «{grafia_do_corpus(form)}» com o termo «{hdisp}»?"})]
        answers = ms.decide(SYSTEM_INPUT, qs, timeout=60)
        for i, (hkey, _hdisp, form) in enumerate(chunk):
            seen_pairs[(hkey, form)] = decide_class(answers[2 * i], answers[2 * i + 1]) or ""
        done = min(start + batch_size, len(to_ask))
        print(f"  progresso: {done}/{len(to_ask)} ({time.perf_counter() - t0:.1f} s)", flush=True)

    counts = {"flexao": 0, "derivado": 0, "ruido": 0}
    for hkey, entry in terms.items():
        for f in entry.get("forms") or []:
            if f.get("kind") != "variant":
                continue
            val = seen_pairs.get((hkey, f.get("form") or ""))
            if val:
                f["semantic"] = val
            sem = f.get("semantic")
            if sem in counts:
                counts[sem] += 1

    meta = raw.setdefault("meta", {})
    meta["variant_semantic_classified_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    write_text_atomic(path, json.dumps(raw, ensure_ascii=False, separators=(",", ":")))
    print(f"Gravado em {path} ({time.perf_counter() - t0:.1f} s): {counts}")
    return {"auto_flexao": auto_count, "asked": len(to_ask), **counts}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--path", type=Path, default=cfg.THESAURUS_PATH)
    ap.add_argument("--reclassify", action="store_true", help="Reclassificar itens já marcados")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    classify_thesaurus(args.path, reclassify=args.reclassify, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
