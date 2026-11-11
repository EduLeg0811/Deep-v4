"""Imagem do grafo no Word (graph_image.py): o layout em anéis, os rótulos sem sobreposição e o PNG gravado."""
import math

import numpy as np

from app import graph_image as gi


def _graph(n1=6, n2=4):
    nodes = [{"id": "r", "label": "Recin", "level": 0, "aliases": ["recins"]}]
    nodes += [{"id": f"a{i}", "label": f"vizinho {i}", "level": 1, "cluster": i % 2, "degree": 3} for i in range(n1)]
    nodes += [{"id": f"b{i}", "label": f"externo {i}", "level": 2, "parent": "a0", "cluster": 0} for i in range(n2)]
    links = [{"source": "r", "target": f"a{i}", "weight": 0.8} for i in range(n1)]
    links += [{"source": "a0", "target": f"b{i}", "weight": 0.4, "type": "semântico"} for i in range(n2)]
    links += [{"source": "a1", "target": "a2", "type": "cruzada"}, {"source": "a1", "target": "fora"}]  # ligação sem nó: ignorada
    return {"nodes": nodes, "links": links, "clusters": [{"id": 0, "name": "Tema A"}, {"id": 1, "name": "Tema B"}]}


def test_layout_em_aneis_com_o_centro_fixo():
    g = _graph()
    pos = gi._layout(g["nodes"], g["links"])
    assert np.allclose(pos["r"], [0, 0])  # o termo central não se move
    r1 = [math.hypot(*pos[f"a{i}"]) for i in range(6)]
    r2 = [math.hypot(*pos[f"b{i}"]) for i in range(4)]
    assert min(r2) > max(r1) * 0.9  # o anel externo fica por fora do primeiro
    again = gi._layout(g["nodes"], g["links"])
    assert all(np.allclose(pos[k], again[k]) for k in pos)  # a mesma imagem a cada vez


def test_rotulos_nao_se_sobrepoem():
    g = _graph(12, 6)
    pos = gi._layout(g["nodes"], g["links"])
    nodes = g["nodes"]
    boxes = [gi._label_box(n) for n in nodes]
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            (xi, yi), (xj, yj) = pos[nodes[i]["id"]], pos[nodes[j]["id"]]
            apart_x = abs(xi - xj) >= (boxes[i][0] + boxes[j][0]) / 2 - 1e-6
            apart_y = abs(yi - yj) >= (boxes[i][1] + boxes[j][1]) / 2 - 1e-6
            assert apart_x or apart_y, (nodes[i]["label"], nodes[j]["label"])


def test_cores_por_tema_e_tamanhos():
    assert gi._tone(None) == gi._tone(0) and gi._tone(len(gi.TONES)) == gi._tone(0)
    assert gi._font_size({"level": 0}) > gi._font_size({"level": 1}) > gi._font_size({"level": 2})
    assert gi._radius({"level": 1, "degree": 100}) <= 0.042 + 0.03  # o grau aumenta o nó, até um limite


def test_png_gravado(tmp_path):
    out = gi.render_graph_png(_graph(), tmp_path / "sub" / "grafo.png")
    data = out.read_bytes()
    assert out.name == "grafo.png" and data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    assert (width, height) == (2000, 2000)  # 10 × 10 pol a 200 dpi
    assert not list((tmp_path / "sub").glob("*.tmp*"))  # o temporário não fica para trás


def test_png_so_com_o_termo_central(tmp_path):
    out = gi.render_graph_png({"nodes": [{"id": "r", "label": "Recin", "level": 0}], "links": []}, tmp_path / "g.png")
    assert out.stat().st_size > 0
