"""Imagem estática do grafo relacional (PNG) para o relatório Word.

Layout radial próprio (numpy): termo central fixo, anel 1 agrupado por tema em setores,
anel 2 junto do nó de origem; depois um relaxamento por forças (repulsão, molas nas
ligações e atração ao raio do anel). Cores e estilo seguem a paleta da interface.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # sem janela: renderização em arquivo
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch  # noqa: E402

from .storage import replace_atomic, temp_beside  # noqa: E402

# Mesmos tons do frontend (styles.css, tema claro): (cor forte, fundo suave)
TONES = [
    ("#3d6fa0", "#eaf2fa"),  # sky
    ("#4f7542", "#edf3ea"),  # sage
    ("#6a56a8", "#f1eef9"),  # lav
    ("#9a6a12", "#fcf3e1"),  # amber
    ("#a8475e", "#fbedf0"),  # rose
    ("#2f7c72", "#e7f4f2"),  # teal
    ("#8a4b8a", "#f6edf6"),  # plum
    ("#4553a3", "#eceffb"),  # indigo
    ("#6b7029", "#f2f3e4"),  # olive
]
ROOT = ("#d97757", "#fbeee8")
INK = "#1f1e1c"
RING = [0.0, 1.0, 1.8, 2.4]
FONT = "Calibri"


def _tone(cluster: int | None) -> tuple[str, str]:
    return TONES[(cluster or 0) % len(TONES)]


def _layout(nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> dict[str, np.ndarray]:
    idx = {n["id"]: i for i, n in enumerate(nodes)}
    level = np.array([min(int(n.get("level") or 0), 3) for n in nodes])
    pos = np.zeros((len(nodes), 2))

    # anel 1: setores por tema (termos do mesmo tema ficam vizinhos)
    ring1 = sorted((n for n in nodes if n.get("level") == 1), key=lambda n: (n.get("cluster") or 0, n["label"]))
    for k, n in enumerate(ring1):
        a = 2 * math.pi * k / max(len(ring1), 1)
        pos[idx[n["id"]]] = [RING[1] * math.cos(a), RING[1] * math.sin(a)]
    # anéis externos: em leque, na direção do nó de origem
    children: dict[str, list[dict[str, Any]]] = {}
    for n in nodes:
        if (n.get("level") or 0) >= 2:
            children.setdefault(n.get("parent") or "", []).append(n)
    rng = np.random.default_rng(7)
    for parent, kids in children.items():
        base = pos[idx[parent]] if parent in idx else rng.normal(0, 0.5, 2)
        a0 = math.atan2(base[1], base[0]) if np.linalg.norm(base) > 1e-6 else rng.uniform(0, 2 * math.pi)
        for j, n in enumerate(kids):
            a = a0 + (j - (len(kids) - 1) / 2) * 0.22
            r = RING[min(int(n.get("level") or 2), 3)]
            pos[idx[n["id"]]] = [r * math.cos(a), r * math.sin(a)]

    edges = [(idx[l["source"]], idx[l["target"]], float(l.get("weight") or 0.5), l.get("type"))
             for l in links if l["source"] in idx and l["target"] in idx]
    fixed = level == 0
    for it in range(450):
        cool = 1 - it / 450
        delta = pos[:, None, :] - pos[None, :, :]
        dist = np.linalg.norm(delta, axis=-1) + np.eye(len(nodes))
        rep = (delta / dist[..., None] ** 3).sum(axis=1) * 0.012           # repulsão
        force = rep
        for a, b, w, kind in edges:                                       # molas
            if kind == "cruzada":
                continue
            d = pos[b] - pos[a]
            L = np.linalg.norm(d) + 1e-9
            target = 0.8 if level[a] != level[b] else 0.5
            f = (L - target) * 0.03 * (0.5 + w) * d / L
            force[a] += f
            force[b] -= f
        r = np.linalg.norm(pos, axis=1) + 1e-9                             # atração ao anel
        want = np.array([RING[l] for l in level])
        force -= ((r - want) * 0.25)[:, None] * pos / r[:, None]
        force[fixed] = 0
        step = np.clip(force, -0.08, 0.08) * (0.4 + cool)
        pos += step
    _separate_labels(nodes, pos)
    return {n["id"]: pos[idx[n["id"]]] for n in nodes}


def _font_size(n: dict[str, Any]) -> float:
    # Tamanhos pensados para a imagem reduzida a 15 cm no Word.
    return 17 if n.get("level") == 0 else 10 if n.get("level") == 1 else 8.2


# Unidades do gráfico por polegada: o layout ocupa ≈ 2 × (anel externo + margem) em ~9,8 pol.
_UNITS_PER_INCH = 2 * (RING[3] + 0.45) / 9.8


def _label_box(n: dict[str, Any]) -> tuple[float, float]:
    """Largura/altura (em unidades do gráfico) do nó somado ao rótulo abaixo dele."""
    size = _font_size(n)
    char_w = 0.56 * size / 72 * _UNITS_PER_INCH   # largura média de um caractere
    line_h = 1.45 * size / 72 * _UNITS_PER_INCH
    return max(len(n["label"]) * char_w, 2 * _radius(n)) + 0.02, line_h + 2 * _radius(n) + 0.03


def _separate_labels(nodes: list[dict[str, Any]], pos: np.ndarray) -> None:
    """Empurra horizontalmente (e um pouco na vertical) os pares cujos rótulos se sobrepõem."""
    boxes = [_label_box(n) for n in nodes]
    movable = [n.get("level") != 0 for n in nodes]
    for _ in range(400):
        moved = False
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                dx = pos[j, 0] - pos[i, 0]
                dy = pos[j, 1] - pos[i, 1]
                ox = (boxes[i][0] + boxes[j][0]) / 2 - abs(dx)
                oy = (boxes[i][1] + boxes[j][1]) / 2 - abs(dy)
                if ox <= 0 or oy <= 0:
                    continue
                moved = True
                # separa pelo eixo de menor sobreposição
                if ox / max(boxes[i][0], boxes[j][0]) < oy / max(boxes[i][1], boxes[j][1]):
                    shift = np.array([math.copysign(ox / 2 + 0.004, dx or 1), 0.0])
                else:
                    shift = np.array([0.0, math.copysign(oy / 2 + 0.004, dy or 1)])
                wi, wj = movable[i], movable[j]
                if wi and wj:
                    pos[i] -= shift / 2
                    pos[j] += shift / 2
                elif wj:
                    pos[j] += shift
                elif wi:
                    pos[i] -= shift
        if not moved:
            break


def _radius(n: dict[str, Any]) -> float:
    if n.get("level") == 0:
        return 0.085
    base = 0.042 if n.get("level") == 1 else 0.03
    return base + min(0.03, math.sqrt(n.get("degree") or 1) * 0.007)


def render_graph_png(graph: dict[str, Any], path: Path) -> Path:
    nodes = graph.get("nodes") or []
    links = graph.get("links") or []
    clusters = graph.get("clusters") or []
    pos = _layout(nodes, links)
    by_id = {n["id"]: n for n in nodes}

    plt.rcParams["font.family"] = [FONT, "DejaVu Sans"]
    fig, ax = plt.subplots(figsize=(10, 10), dpi=200)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_aspect("equal")
    ax.axis("off")

    # halo suave atrás do centro e anéis-guia
    for r, a in ((0.55, 0.06), (0.35, 0.08)):
        ax.add_patch(Circle((0, 0), r, color=ROOT[0], alpha=a, lw=0, zorder=0))
    for r in RING[1:3]:
        ax.add_patch(Circle((0, 0), r, fill=False, ls=(0, (1, 4)), lw=0.6, color="#d9d5c8", zorder=0))

    # ligações
    for l in sorted(links, key=lambda l: l.get("type") != "cruzada"):
        a, b = by_id.get(l["source"]), by_id.get(l["target"])
        if not a or not b:
            continue
        (x1, y1), (x2, y2) = pos[a["id"]], pos[b["id"]]
        w = float(l.get("weight") or 0.5)
        tgt = b if (b.get("level") or 0) >= (a.get("level") or 0) else a
        color = ROOT[0] if tgt.get("level") == 0 else _tone(tgt.get("cluster"))[0]
        if l.get("type") == "cruzada":
            ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), connectionstyle="arc3,rad=0.22", arrowstyle="-",
                                         lw=0.4 + w * 1.2, color=color, alpha=0.18, zorder=1))
        else:
            ax.plot([x1, x2], [y1, y2], color=color, lw=0.6 + w * 2.2, alpha=0.5, zorder=2,
                    ls=(0, (3, 3)) if l.get("type") == "semântico" else "-", solid_capstyle="round")

    # nós (esfera: halo + corpo + brilho) e rótulos
    for n in sorted(nodes, key=lambda n: -(n.get("level") or 0)):
        x, y = pos[n["id"]]
        r = _radius(n)
        fg, bg = ROOT if n.get("level") == 0 else _tone(n.get("cluster"))
        ax.add_patch(Circle((x, y), r * 1.9, color=fg, alpha=0.10, lw=0, zorder=3))
        if n.get("level") == 0:
            for k in (1.45, 1.8):
                ax.add_patch(Circle((x, y), r * k, fill=False, color=fg, alpha=0.35 / k, lw=1.2, zorder=3))
        ax.add_patch(Circle((x, y), r, facecolor=fg, edgecolor="white", lw=1.2, zorder=4))
        ax.add_patch(Circle((x - r * 0.3, y + r * 0.32), r * 0.38, color=bg, alpha=0.55, lw=0, zorder=5))
        size = _font_size(n)
        ax.text(x, y - r - 0.035, n["label"], ha="center", va="top", fontsize=size, zorder=6,
                color=fg if n.get("level") == 0 else INK, fontweight="bold" if n.get("level") == 0 else "normal",
                bbox=dict(boxstyle="round,pad=0.25,rounding_size=0.6", fc="white", ec="none", alpha=0.82))
        if n.get("level") == 0 and n.get("aliases"):  # sinônimos fundidos no termo central
            ax.text(x, y - r - 0.035 - size * 0.0135, "também: " + " · ".join(n["aliases"]), ha="center",
                    va="top", fontsize=size * 0.55, style="italic", color="#7a776f", zorder=6)

    xs = np.array([p[0] for p in pos.values()])
    ys = np.array([p[1] for p in pos.values()])
    pad = 0.45
    ax.set_xlim(xs.min() - pad, xs.max() + pad)
    ax.set_ylim(ys.min() - pad - 0.1, ys.max() + pad)

    handles = [Line2D([0], [0], marker="o", ls="", markersize=11, markerfacecolor=_tone(c["id"])[0],
                      markeredgecolor="white", label=c["name"]) for c in clusters]
    if handles:
        fig.legend(handles=handles, loc="lower center", ncol=min(len(handles), 3), frameon=False,
                   fontsize=12, handletextpad=0.4, columnspacing=1.6)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.07)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_beside(path)
    try:
        fig.savefig(tmp, facecolor="white", format="png")
    finally:
        plt.close(fig)
    replace_atomic(tmp, path)
    return path
